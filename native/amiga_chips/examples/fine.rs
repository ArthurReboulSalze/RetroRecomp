//! What the ECS Denise adds, written as a BMP: `cargo run --release --example fine -- fine.bmp`.
//! The same fan of thin rays three times, in low (320 dots a line), high (640) and super high resolution (1280, ECS only).
//! The border is black by BRDRBLNK, while the background is blue.
use rr_amiga_chipset::{agnus::Agnus, denise::Denise};

const CLOCKS: usize = 227;
const LINES: usize = 313;
const LIST: usize = 0x1000;
const PLANE: usize = 0x1_0000;
const TOP: usize = 0x2c;
/// Lines of a band.
const BAND: usize = 84;
/// Bytes: 1280 dots, and the 64 more that super high resolution fetches here.
const ROW: usize = 168;

fn put(ram: &mut [u8], at: usize, words: &[u16]) -> usize {
    for (n, word) in words.iter().enumerate() {
        ram[at + 2 * n..][..2].copy_from_slice(&word.to_be_bytes());
    }
    at + 2 * words.len()
}

fn main() {
    let path = std::env::args().nth(1).unwrap_or_else(|| "fine.bmp".into());
    let mut ram = vec![0u8; 512 * 1024];
    let mut at = LIST;
    for band in 0..3 {
        let dots = 320 << band;
        let from = PLANE + band * BAND * ROW;
        // The first 48 dots of super high resolution come before the window opens.
        let early = if band == 2 { 48 } else { 0 };
        for y in 0..BAND - 4 {
            for x in 0..dots {
                // Rays from the middle of the band's upper edge, one dot of the band's own resolution wide.
                let across = (x as f32 + 0.5) * 320.0 / dots as f32 - 160.0;
                let slope = across / (y as f32 + 8.0) * 6.0;
                let width = 6.0 * 320.0 / dots as f32 / (y as f32 + 8.0);
                if slope - slope.floor() < width {
                    ram[from + y * ROW + (x + early) / 8] |= 0x80 >> (x % 8);
                }
            }
        }
        let modulo = (ROW - dots / 8 - if early > 0 { 8 } else { 0 }) as u16;
        let control = [0x1201, 0x9201, 0x1241][band];
        let first = [[0x38, 0xd0], [0x3c, 0xd4], [0x38, 0xd8]][band];
        // Each colour register serves two super high resolution dots: high bits for the one, low bits for the other.
        let colours = if band == 2 {
            [0x005, 0xcc9, 0, 0, 0x336, 0xffa]
        } else {
            [0x005, 0xffa, 0, 0, 0, 0]
        };
        let line = (TOP + band * BAND) as u16;
        at = put(
            &mut ram,
            at,
            &[
                (line - 1) << 8 | 0xdf,
                0xfffe,
                0x100,
                control,
                0x092,
                first[0],
                0x094,
                first[1],
            ],
        );
        at = put(
            &mut ram,
            at,
            &[
                0x108,
                modulo,
                0x0e0,
                (from >> 16) as u16,
                0x0e2,
                from as u16,
            ],
        );
        for n in [0, 1, 4, 5] {
            at = put(&mut ram, at, &[0x180 + 2 * n as u16, colours[n]]);
        }
    }
    put(&mut ram, at, &[0xffff, 0xfffe]);

    let writes = [
        (0x08e, 0x2c81),
        (0x090, 0x2cc1),
        (0x100, 0x0201),
        (0x102, 0),
        (0x104, 0),
        (0x106, 0x0020),
        (0x080, 0),
        (0x082, LIST as u16),
        (0x096, 0x8380),
    ];
    let (mut agnus, mut denise) = (Agnus::new(), Denise::new());
    denise.ecs = true;
    let mut picture = vec![[0u16; 8]; CLOCKS * LINES];
    // Every frame begins with the same writes. The second frame is kept.
    for clock in 0..2 * CLOCKS * LINES {
        let n = clock % (CLOCKS * LINES);
        let bus = agnus.clock(&mut ram);
        if n % 4 == 0 && n / 4 < writes.len() {
            agnus.write(writes[n / 4].0, writes[n / 4].1);
            denise.write(writes[n / 4].0, writes[n / 4].1);
        }
        picture[agnus.v as usize * CLOCKS + agnus.h as usize] =
            denise.clock_fine(agnus.h, bus.register, bus.data);
    }

    // Every line four times: a super high resolution dot is a quarter as wide as a line is high.
    let (left, top, width, height) = (4 * 0x71, TOP - 12, 4 * 0x160, 4 * (3 * BAND + 24));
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
            let colour = picture[(top + y / 4) * CLOCKS + x / 8][x % 8];
            bmp.extend(
                [colour & 15, colour >> 4 & 15, colour >> 8 & 15].map(|part| part as u8 * 17),
            );
        }
    }
    std::fs::write(&path, bmp).expect("the picture could not be written");
    println!("{path}: {width} x {height}, one frame of Agnus and the ECS Denise");
}
