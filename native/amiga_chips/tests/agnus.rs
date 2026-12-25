//! What the published hardware description says of Agnus's bus, on small scenes. The comparison with vAmiga is check/agnus.cpp.
use rr_amiga_chipset::agnus::{Agnus, Bus};

const LINE: usize = 227;
const FRAME: usize = LINE * 313;

fn put(ram: &mut [u8], at: usize, words: &[u16]) {
    for (n, word) in words.iter().enumerate() {
        ram[at + 2 * n..][..2].copy_from_slice(&word.to_be_bytes());
    }
}

/// Writes the registers four clocks apart at the top of two frames (the pointers move on), and stops at the start of `line` of the second.
fn at_line(ram: &mut [u8], registers: &[(u16, u16)], line: usize) -> Agnus {
    let mut agnus = Agnus::new();
    for clock in 0..FRAME + line * LINE - 1 {
        let n = clock % FRAME;
        if n % 4 == 0 && n / 4 < registers.len() {
            agnus.write(registers[n / 4].0, registers[n / 4].1);
        }
        agnus.clock(ram);
    }
    agnus
}

fn one_line(agnus: &mut Agnus, ram: &mut [u8]) -> Vec<Bus> {
    (0..LINE).map(|_| agnus.clock(ram)).collect()
}

fn clocks_of(line: &[Bus], owner: u8) -> Vec<usize> {
    (0..LINE).filter(|n| line[*n].owner == owner).collect()
}

const SCREEN: [(u16, u16); 6] = [
    (0x08e, 0x2c81),
    (0x090, 0x2cc1),
    (0x092, 0x0038),
    (0x094, 0x00d0),
    (0x100, 0x1200),
    (0x096, 0x8300),
];

#[test]
fn a_low_resolution_line_is_twenty_words_eight_clocks_apart() {
    let mut ram = vec![0; 0x10000];
    let mut agnus = at_line(&mut ram, &SCREEN, 100);
    let line = one_line(&mut agnus, &mut ram);
    assert_eq!(
        clocks_of(&line, 8),
        (0..20).map(|n| 0x3f + 8 * n).collect::<Vec<_>>()
    );
    assert_eq!(clocks_of(&line, 2).len(), 4);
    // Outside the window nothing is fetched.
    let mut agnus = at_line(&mut ram, &SCREEN, 0x2b);
    assert!(clocks_of(&one_line(&mut agnus, &mut ram), 8).is_empty());
    assert_eq!(clocks_of(&one_line(&mut agnus, &mut ram), 8).len(), 20);
}

#[test]
fn a_sprite_has_two_words_a_line_between_its_first_and_its_last() {
    let mut ram = vec![0; 0x10000];
    put(&mut ram, 0x2000, &[100 << 8, 110 << 8]);
    let sprite = [(0x120, 0), (0x122, 0x2000), (0x096, 0x8220)];
    for (line, clocks) in [
        (99, vec![]),
        (100, vec![0x15, 0x17]),
        (109, vec![0x15, 0x17]),
        (111, vec![]),
    ] {
        let mut agnus = at_line(&mut ram, &sprite, line);
        assert_eq!(
            clocks_of(&one_line(&mut agnus, &mut ram), 16),
            clocks,
            "line {line}"
        );
    }
}

#[test]
fn the_copper_waits_for_its_line_and_starts_a_blit() {
    let mut ram = vec![0; 0x10000];
    // Line 80: a copy of four words from $3000 to $4000; line 81: nothing until the end of the frame.
    let blit = [
        0x040,
        0x09f0,
        0x042,
        0,
        0x044,
        0xffff,
        0x046,
        0xffff,
        0x050,
        0,
        0x052,
        0x3000,
        0x054,
        0,
        0x056,
        0x4000,
        0x058,
        1 << 6 | 4,
    ];
    put(&mut ram, 0x1000, &[80 << 8 | 1, 0xfffe]);
    put(&mut ram, 0x1004, &blit);
    put(&mut ram, 0x1004 + 2 * blit.len(), &[0xffff, 0xfffe]);
    put(&mut ram, 0x3000, &[0x1111, 0x2222, 0x3333, 0x4444]);
    let mut agnus = at_line(
        &mut ram,
        &[(0x02e, 2), (0x080, 0), (0x082, 0x1000), (0x096, 0x82c0)],
        79,
    );
    assert!(clocks_of(&one_line(&mut agnus, &mut ram), 24).is_empty());
    let line = one_line(&mut agnus, &mut ram);
    let copper = clocks_of(&line, 24);
    assert_eq!(copper.len(), blit.len() + 2);
    assert!(copper.iter().all(|clock| clock % 2 == 0));
    assert_eq!(clocks_of(&line, 25).len(), 8);
    assert_eq!(ram[0x3000..0x3008], ram[0x4000..0x4008]);
}

#[test]
fn a_copy_of_the_state_goes_on_the_same_way() {
    let mut ram: Vec<u8> = (0..0x10000u32).map(|n| (n * 7 >> 3) as u8).collect();
    let mut agnus = at_line(&mut ram, &SCREEN, 100);
    agnus.clock(&mut ram);
    let (mut copy, mut copy_ram) = (agnus.clone(), ram.clone());
    for _ in 0..2 * FRAME {
        assert_eq!(agnus.clock(&mut ram), copy.clock(&mut copy_ram));
    }
    assert!(agnus == copy);
}

#[test]
fn interlace_takes_turns_between_long_and_short_frames() {
    let mut ram = vec![0; 0x8_0000];
    let mut agnus = Agnus::new();
    let mut lengths = |agnus: &mut Agnus| {
        [0; 4].map(|_| {
            let mut clocks = 0;
            loop {
                agnus.clock(&mut ram);
                clocks += 1;
                if (agnus.v, agnus.h) == (0, 0) {
                    return clocks / LINE;
                }
            }
        })
    };
    assert_eq!(lengths(&mut agnus), [313; 4]);
    agnus.write(0x100, 0x0004);
    assert_eq!(lengths(&mut agnus), [313, 312, 313, 312]);
    // VPOSW chooses the length of the frames once interlace is off.
    agnus.write(0x100, 0);
    agnus.write(0x02a, 0);
    assert_eq!(lengths(&mut agnus)[1..], [312; 3]);
}

#[test]
fn a_blit_that_ends_with_the_frame_is_still_told() {
    // Every moment of the frame's last clocks: whenever the blit ends, both interrupts come.
    for start in 0..40 {
        let mut ram = vec![0; 0x8_0000];
        let mut agnus = at_line(
            &mut ram,
            &[
                (0x096, 0x8240),
                (0x040, 0x0100),
                (0x054, 0),
                (0x056, 0x1000),
            ],
            312,
        );
        let mut told = 0;
        for clock in 0..LINE + 60 {
            if clock == LINE - 40 + start {
                agnus.write(0x058, 0x0041);
            }
            agnus.clock(&mut ram);
            told |= agnus.interrupts();
        }
        assert_eq!(told, 0x0060, "started {start}");
    }
}

/// Lines, and the clocks of the last two lines, of a frame after the registers were written.
fn frame_of(registers: &[(u16, u16)]) -> (u16, [u16; 2]) {
    let mut agnus = Agnus::new();
    let mut ram = vec![0; 1024];
    for (register, value) in registers {
        agnus.write(*register, *value);
    }
    let (mut frames, mut lines, mut last) = (0, 0, [0; 2]);
    let mut before = (0, 0);
    while frames < 4 {
        agnus.clock(&mut ram);
        if agnus.h == 0 {
            last = [last[1], before.1 + 1];
            if agnus.v == 0 {
                lines = before.0 + 1;
                frames += 1;
            }
        }
        before = (agnus.v, agnus.h);
    }
    last.sort_unstable();
    (lines, last)
}

/// The numbers are those a program counts on Amiberry's ECS, for frames of the same kind.
#[test]
fn the_beam_is_programmed_by_htotal_and_vtotal() {
    let vga = |beamcon0| frame_of(&[(0x1c0, 0x71), (0x1c8, 0x20c), (0x1dc, beamcon0)]);
    assert_eq!(vga(0x00a0), (525, [114, 114]));
    assert_eq!(vga(0x0080), (525, [114, 115]));
    assert_eq!(vga(0x0880), (525, [114, 114]));
    // Without VARBEAMEN the two registers say nothing.
    assert_eq!(vga(0x0020), (313, [227, 227]));
    assert_eq!(vga(0x0000), (263, [227, 228]));
}
