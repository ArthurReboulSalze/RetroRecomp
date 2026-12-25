//! A whole screen made by Agnus and Denise together, written as a BMP: `cargo run --release --example screen -- screen.bmp`.
//! Two playfields of three planes each (hills in front of a mountain, moved apart by the scroll registers), a Copper list that changes the
//! sky's colour line by line, a sun of four sprites side by side behind the hills, and a band of high resolution at the bottom.
use rr_amiga_chipset::{agnus::Agnus, denise::Denise};

const CLOCKS: usize = 227;
const LINES: usize = 313;
const LIST: usize = 0x1000;
const SPRITES: usize = 0x3000;
const PLANES: usize = 0x1_0000;
const PLANE: usize = 0x4000;
const ROW: usize = 40;
const TOP: usize = 0x2c;
const HEIGHT: usize = 256;
/// The first line of the high resolution band.
const BAND: usize = 208;

fn put(ram: &mut [u8], at: usize, words: &[u16]) -> usize {
    for (n, word) in words.iter().enumerate() {
        ram[at + 2 * n..][..2].copy_from_slice(&word.to_be_bytes());
    }
    at + 2 * words.len()
}

fn plot(ram: &mut [u8], playfield: usize, x: usize, y: usize, colour: usize) {
    for bit in 0..3 {
        if colour >> bit & 1 != 0 {
            ram[PLANES + (2 * bit + playfield) * PLANE + y * ROW + x / 8] |= 0x80 >> (x % 8);
        }
    }
}

fn wave(x: usize, length: f32, height: f32) -> f32 {
    (x as f32 / length).sin() * height
}

fn draw(ram: &mut [u8]) {
    for x in 0..320 {
        let hill = (150.0 + wave(x, 37.0, 14.0) + wave(x, 13.0, 4.0)) as usize;
        for y in hill..BAND {
            let grass = if y < hill + 3 {
                1
            } else if (x * 7 + y * 13) % 11 < 2 {
                3
            } else {
                2
            };
            plot(ram, 0, x, y, grass);
        }
        let peak = (100.0
            + (x as f32 - 90.0).abs().min((x as f32 - 230.0).abs() + 18.0) * 0.8
            + wave(x, 3.0, 2.0)) as usize;
        for y in peak..BAND {
            plot(
                ram,
                1,
                x,
                y,
                if y < 116 + x % 5 {
                    1
                } else if (x + y) % 9 < 4 {
                    2
                } else {
                    3
                },
            );
        }
    }
    // The band: 640 dots of one plane, thin upright lines.
    for y in BAND + 8..HEIGHT - 8 {
        for x in 0..640 {
            if x % (2 + x / 40) == 0 {
                ram[PLANES + 6 * PLANE + (y - BAND) * 2 * ROW + x / 8] |= 0x80 >> (x % 8);
            }
        }
    }
}

fn main() {
    let path = std::env::args()
        .nth(1)
        .unwrap_or_else(|| "screen.bmp".into());
    let mut ram = vec![0u8; 512 * 1024];
    draw(&mut ram);
    let mut at = LIST;
    for y in 0..BAND {
        let line = (TOP + y) as u16;
        let sky = [2 + y / 16, 4 + y / 24, (9 + y / 40).min(15)];
        at = put(
            &mut ram,
            at,
            &[
                line << 8 | 7,
                0xfffe,
                0x180,
                (sky[0].min(15) << 8 | sky[1].min(15) << 4 | sky[2]) as u16,
            ],
        );
    }
    let band = PLANES + 6 * PLANE;
    // High resolution fetches begin at $3C and end at $D4; the wait is early enough for the line before to be over.
    at = put(
        &mut ram,
        at,
        &[
            ((TOP + BAND - 1) as u16) << 8 | 0xdf,
            0xfffe,
            0x180,
            0x112,
            0x182,
            0xfd6,
            0x092,
            0x3c,
            0x094,
            0xd4,
            0x102,
            0,
        ],
    );
    at = put(
        &mut ram,
        at,
        &[
            0x100,
            0x9200,
            0x0e0,
            (band >> 16) as u16,
            0x0e2,
            band as u16,
        ],
    );
    put(&mut ram, at, &[0xffff, 0xfffe]);
    for n in 0..4 {
        // Every second sprite: a slice, 16 dots wide, of a disc of 32 dots radius.
        let mut at = SPRITES + 2 * n * 0x200;
        let (top, left) = (TOP + 70, 0x81 + 130 + 16 * n);
        at = put(
            &mut ram,
            at,
            &[
                (top << 8 | left >> 1) as u16,
                ((top + 64) << 8 | left & 1) as u16,
            ],
        );
        for y in 0..64i32 {
            let (mut a, mut b) = (0u16, 0u16);
            for x in 0..16 {
                let (dx, dy) = (16 * n as i32 + x - 32, y - 32);
                let distance = dx * dx + dy * dy;
                a |= u16::from(distance < 32 * 32) << (15 - x);
                b |= u16::from(distance < 26 * 26) << (15 - x);
            }
            at = put(&mut ram, at, &[a, b]);
        }
    }

    let mut writes = vec![
        (0x08e, 0x2c81),
        (0x090, 0x2cc1),
        (0x092, 0x38),
        (0x094, 0xd0),
        (0x100, 0x6600),
        (0x102, 0x0040),
        (0x108, 0),
        (0x10a, 0),
    ];
    // Sprites 0 and 1 of the list's order go behind both playfields' colours, before the sky.
    writes.extend([
        (0x104, 0x0000),
        (0x080, 0),
        (0x082, LIST as u16),
        (0x182, 0x7d3),
        (0x184, 0x383),
        (0x186, 0x262),
    ]);
    writes.extend([(0x192, 0xeef), (0x194, 0x667), (0x196, 0x556)]);
    for pair in 0..4 {
        writes.extend([
            (0x1a2 + 8 * pair, 0xfa3),
            (0x1a4 + 8 * pair, 0xff6),
            (0x1a6 + 8 * pair, 0xfe5),
        ]);
    }
    for plane in 0..6 {
        let from = PLANES + plane * PLANE;
        writes.extend([
            (0x0e0 + 4 * plane as u16, (from >> 16) as u16),
            (0x0e2 + 4 * plane as u16, from as u16),
        ]);
    }
    for n in 0..8 {
        writes.extend([
            (0x120 + 4 * n, 0),
            (0x122 + 4 * n, SPRITES as u16 + 0x200 * n),
        ]);
    }
    writes.push((0x096, 0x83a0));

    let (mut agnus, mut denise) = (Agnus::new(), Denise::new());
    let mut picture = vec![[0u16; 4]; CLOCKS * LINES];
    // Every frame begins with the same writes, since the pointers move on. The second frame is kept.
    for clock in 0..2 * CLOCKS * LINES {
        let n = clock % (CLOCKS * LINES);
        let bus = agnus.clock(&mut ram);
        if n % 4 == 0 && n / 4 < writes.len() {
            agnus.write(writes[n / 4].0, writes[n / 4].1);
            denise.write(writes[n / 4].0, writes[n / 4].1);
        }
        picture[agnus.v as usize * CLOCKS + agnus.h as usize] =
            denise.clock(agnus.h, bus.register, bus.data);
    }

    // The window with a little border; every line twice, since a high resolution dot is half as wide as a line is high.
    let (left, top, width, height) = (2 * 0x71, TOP - 12, 2 * 0x160, 2 * (HEIGHT + 24));
    let mut bmp = Vec::from(*b"BM");
    let (w, h) = (width as u32, height as u32);
    for value in [
        54 + w * h * 3,
        0,
        54,
        40,
        w,
        h,
        1 | 24 << 16,
        0,
        w * h * 3,
        2835,
        2835,
        0,
        0,
    ] {
        bmp.extend_from_slice(&value.to_le_bytes());
    }
    for y in (0..height).rev() {
        for x in left..left + width {
            let colour = picture[(top + y / 2) * CLOCKS + x / 4][x % 4];
            bmp.extend(
                [colour & 15, colour >> 4 & 15, colour >> 8 & 15].map(|part| part as u8 * 17),
            );
        }
    }
    std::fs::write(&path, bmp).expect("the picture could not be written");
    println!("{path}: {width} x {height}, one frame of Agnus and Denise");
}
