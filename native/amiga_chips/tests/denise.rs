//! What the published hardware description says of Denise, on small lines. The comparison with vAmiga is check/denise.cpp.
use rr_amiga_chipset::denise::{Denise, HALF, NO_REGISTER};

const CLOCKS: u16 = 227;

/// A Denise with a window from $81 to $1C1 and colours $001, $002...
fn denise(registers: &[(u16, u16)]) -> Denise {
    let mut denise = Denise::new();
    denise.write(0x08e, 0x2c81);
    denise.write(0x090, 0x2cc1);
    for n in 0..32 {
        denise.write(0x180 + 2 * n, n + 1);
    }
    line(&mut denise, registers);
    denise
}

/// One line: registers written at $20 and after, two clocks apart; the pixels by low resolution position (the first of the two).
fn line(denise: &mut Denise, registers: &[(u16, u16)]) -> Vec<u16> {
    words(denise, registers, 0x20)
}

fn words(denise: &mut Denise, registers: &[(u16, u16)], from: u16) -> Vec<u16> {
    let mut row = Vec::new();
    for h in 0..CLOCKS {
        let n = h.wrapping_sub(from) as usize;
        let (register, value) = if n % 2 == 0 && n / 2 < registers.len() {
            registers[n / 2]
        } else {
            (NO_REGISTER, 0)
        };
        let pixels = denise.clock(h, register, value);
        row.extend([pixels[0], pixels[2]]);
    }
    row
}

/// Planes 2 and 1 fetched so that they show from $81 on.
fn fetch(two: u16, one: u16) -> [(u16, u16); 2] {
    [(0x112, two), (0x110, one)]
}

#[test]
fn a_word_comes_out_left_to_right_and_the_scroll_delays_it() {
    let mut chip = denise(&[(0x100, 0x2200)]);
    let row = words(&mut chip, &fetch(0x8001, 0xc000), 0x3d);
    assert_eq!(
        row[0x81..0x92],
        [4, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3, 1]
    );
    // Three pixels for the odd planes only.
    line(&mut chip, &[(0x102, 0x0003)]);
    let row = words(&mut chip, &fetch(0x8001, 0xc000), 0x3d);
    assert_eq!(
        row[0x81..0x92],
        [3, 1, 1, 2, 2, 1, 1, 1, 1, 1, 1, 1, 1, 1, 1, 3, 1]
    );
}

#[test]
fn half_brite_and_hold_and_modify_need_six_planes() {
    let six = [
        (0x11a, 0x8000),
        (0x118, 0x4000),
        (0x116, 0),
        (0x114, 0),
        (0x112, 0),
        (0x110, 0xc000),
    ];
    let row = words(&mut denise(&[(0x100, 0x6200)]), &six, 0x35);
    // Colour 1 at half strength, then colour 17 at full.
    assert_eq!(row[0x81..0x84], [2 | HALF, 18, 1]);
    let row = words(&mut denise(&[(0x100, 0x6a00)]), &six, 0x35);
    // Red becomes 1, then blue becomes 1, then colour 0.
    assert_eq!(row[0x81..0x84], [0x101, 0x101, 1]);
}

#[test]
fn a_sprite_shows_at_its_position_until_its_control_word_is_written() {
    let screen = [
        (0x100, 0x1200),
        (0x140, 0x0050),
        (0x142, 0x0001),
        (0x146, 0x4000),
        (0x144, 0xc000),
    ];
    let mut chip = denise(&screen);
    let row = words(&mut chip, &fetch(0, 0), 0x3d);
    // Position $A1, one pixel after the counter: colours 17 and 19.
    assert_eq!(row[0xa1..0xa5], [1, 18, 20, 1]);
    let mut writes = vec![(0x142, 0)];
    writes.extend(fetch(0, 0));
    assert!(words(&mut chip, &writes, 0x3d)
        .iter()
        .all(|colour| *colour == 1));
}

#[test]
fn collisions_are_kept_until_they_are_read() {
    let screen = [
        (0x100, 0x1200),
        (0x140, 0x0050),
        (0x142, 0),
        (0x144, 0x8000),
        (0x150, 0x0050),
        (0x152, 0),
        (0x154, 0x8000),
    ];
    let mut chip = denise(&screen);
    chip.collisions();
    // Plane 1 has to be set for a playfield to count, and it is not.
    line(&mut chip, &[(0x098, 0x0041)]);
    words(&mut chip, &fetch(0, 0), 0x3d);
    let seen = chip.collisions();
    // Sprites 0 and 2 on each other, and both on the even planes, of which none was asked.
    assert_eq!(seen & 0x7fff, 1 << 9 | 1 << 5 | 1 << 6);
    assert_eq!(chip.collisions() & 0x7fff, 0);
}

#[test]
fn before_the_first_word_of_a_line_everything_is_border() {
    let mut chip = denise(&[
        (0x100, 0x1200),
        (0x140, 0x0050),
        (0x142, 0),
        (0x144, 0xffff),
    ]);
    assert!(line(&mut chip, &[]).iter().all(|colour| *colour == 1));
}

/// Four pixels of super high resolution to one of low; the colours are those Amiberry shows for the same registers.
#[test]
fn super_high_resolution_pixels_share_their_colour_registers() {
    let mut chip = Denise::new();
    chip.ecs = true;
    chip.write(0x08e, 0x2c81);
    chip.write(0x090, 0x2cc1);
    for n in 0..32 {
        chip.write(0x180 + 2 * n, (n * 0x357 + 0x123) & 0xfff);
    }
    let mut row = Vec::new();
    // Pixels 1, 2, 3, 1 and again; sprite 0 with pixels 3, 1, 2, 0 further on, and once more a quarter of a pixel later.
    let writes = [
        (0x20, 0x100, 0x2241),
        (0x22, 0x142, 0),
        (0x24, 0x140, 0x60),
        (0x26, 0x146, 0xa000),
        (0x28, 0x144, 0xc000),
    ];
    for h in 0..CLOCKS {
        let write = writes.iter().find(|w| w.0 == h).map(|w| (w.1, w.2));
        let (register, value) = write.unwrap_or(match h {
            0x3e => (0x112, 0x6666),
            0x3f => (0x110, 0xbbbb),
            _ => (NO_REGISTER, 0),
        });
        row.extend(chip.clock_fine(h, register, value));
    }
    let at = |pixel: usize| &row[4 * pixel..][..4];
    assert_eq!(at(0x81), [0xfaf, 0x50f, 0x00a, 0x5a5]);
    assert_eq!(at(0x90), [0x000, 0x000, 0x5af, 0x5af]);
    assert_eq!(at(0xc1), [0xff5, 0xff5, 0x5f0, 0x5f0]);
    assert_eq!(at(0xc2), [0xf50, 0xf50, 0x5af, 0x5af]);
}
