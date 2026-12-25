use rr_amiga_chipset::{Blitter, Registers, Slot};

fn word(ram: &[u8], at: usize) -> u16 {
    u16::from_be_bytes([ram[at], ram[at + 1]])
}

fn put(ram: &mut [u8], at: usize, data: u16) {
    ram[at..at + 2].copy_from_slice(&data.to_be_bytes());
}

fn run(registers: Registers, ram: &mut [u8]) -> (Blitter, usize) {
    let mut blitter = Blitter::new();
    blitter.registers = registers;
    blitter.start();
    let mut slots = 0;
    while blitter.running() {
        blitter.slot(ram, true);
        slots += 1;
    }
    (blitter, slots)
}

fn copy_a_to_d() -> Registers {
    Registers {
        con0: 0x09f0,
        first_mask: 0xffff,
        last_mask: 0xffff,
        pointer: [0x100, 0, 0, 0x200],
        width: 2,
        height: 2,
        ..Default::default()
    }
}

#[test]
fn copies_words_and_moves_the_pointers() {
    let mut ram = vec![0u8; 0x1000];
    for (n, data) in [0x1234, 0x5678, 0x9abc, 0xdef0].into_iter().enumerate() {
        put(&mut ram, 0x100 + 2 * n, data);
    }
    let (blitter, slots) = run(copy_a_to_d(), &mut ram);
    assert_eq!(
        (0..4)
            .map(|n| word(&ram, 0x200 + 2 * n))
            .collect::<Vec<_>>(),
        [0x1234, 0x5678, 0x9abc, 0xdef0]
    );
    assert_eq!(
        (blitter.registers.pointer[0], blitter.registers.pointer[3]),
        (0x108, 0x208)
    );
    assert!(!blitter.zero());
    // Two slots a word, and two for the last write.
    assert_eq!(slots, 10);
}

#[test]
fn the_shift_carries_bits_into_the_next_word_and_the_masks_cut_the_edges() {
    let mut ram = vec![0u8; 0x1000];
    put(&mut ram, 0x100, 0xffff);
    put(&mut ram, 0x102, 0xffff);
    let registers = Registers {
        con0: 0x49f0,
        first_mask: 0x0fff,
        last_mask: 0xff00,
        height: 1,
        ..copy_a_to_d()
    };
    run(registers, &mut ram);
    assert_eq!((word(&ram, 0x200), word(&ram, 0x202)), (0x00ff, 0xfff0));
}

#[test]
fn fills_between_two_dots_in_the_last_word_too_with_four_channels() {
    for (con0, exclusive) in [
        (0x09f0, false),
        (0x09f0, true),
        (0x0ff0, false),
        (0x0ff0, true),
    ] {
        let mut ram = vec![0u8; 0x1000];
        for n in 0..4 {
            put(&mut ram, 0x100 + 2 * n, 0x0110);
        }
        let con1 = if exclusive { 0x12 } else { 0x0a };
        let registers = Registers {
            con0,
            con1,
            pointer: [0x106, 0x300, 0x400, 0x206],
            width: 4,
            height: 1,
            ..copy_a_to_d()
        };
        run(registers, &mut ram);
        let expected = if exclusive { 0x00f0 } else { 0x01f0 };
        assert!(
            (0..4).all(|n| word(&ram, 0x200 + 2 * n) == expected),
            "{con0:04x} {con1:02x}"
        );
    }
}

#[test]
fn a_copy_of_the_state_resumes_the_same_blit() {
    let mut ram: Vec<u8> = (0..0x1000).map(|n| (n * 37 >> 3) as u8).collect();
    let mut blitter = Blitter::new();
    blitter.registers = Registers {
        con0: 0x3fca,
        con1: 0x500a,
        pointer: [0x180, 0x280, 0x380, 0x480],
        width: 5,
        height: 6,
        modulo: [4, 6, 8, 2],
        ..copy_a_to_d()
    };
    blitter.start();
    for _ in 0..37 {
        blitter.slot(&mut ram, true);
    }
    let (mut other, mut other_ram) = (blitter.clone(), ram.clone());
    while blitter.running() {
        assert_eq!(
            blitter.slot(&mut ram, true),
            other.slot(&mut other_ram, true)
        );
    }
    assert!(ram == other_ram && blitter == other);
}

#[test]
fn a_busy_bus_stops_it() {
    let mut ram = vec![0u8; 0x1000];
    let mut blitter = Blitter::new();
    blitter.registers = copy_a_to_d();
    blitter.start();
    assert_eq!(blitter.slot(&mut ram, false), Slot::Waiting);
    assert_eq!(
        blitter.slot(&mut ram, true),
        Slot::Read {
            address: 0x100,
            data: 0
        }
    );
}
