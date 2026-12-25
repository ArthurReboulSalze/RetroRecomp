//! Draws a picture with nothing but Blitter operations (clear, lines, area fill, a masked object) on a 320 x 256 screen of four
//! bitplanes, and writes it as a BMP: `cargo run --release --example picture -- picture.bmp`.
use rr_amiga_chipset::{Blitter, Registers};

const ROW: u32 = 40;
const HEIGHT: u32 = 256;
const PLANE: u32 = ROW * HEIGHT;
const SCREEN: u32 = 0x1_0000;
const SCRATCH: u32 = 0x3_0000;
const OBJECT: u32 = 0x4_0000;

struct Machine {
    ram: Vec<u8>,
    blits: u32,
    slots: u64,
}

impl Machine {
    fn blit(&mut self, registers: Registers) {
        let mut blitter = Blitter::new();
        blitter.registers = registers;
        blitter.write_b_data(registers.data[1]);
        blitter.start();
        while blitter.running() {
            blitter.slot(&mut self.ram, true);
            self.slots += 1;
        }
        self.blits += 1;
    }

    /// A line with one dot per row, as area fill needs it.
    fn edge(&mut self, plane: u32, (mut x0, mut y0): (i32, i32), (mut x1, mut y1): (i32, i32)) {
        if y0 == y1 {
            return;
        }
        if y0 > y1 {
            (x0, y0, x1, y1) = (x1, y1, x0, y0);
        }
        let (dx, dy, left) = ((x1 - x0).abs(), y1 - y0, x1 < x0);
        let (long, short) = (dx.max(dy), dx.min(dy));
        // Down is certain; the octant says which direction is the long one.
        let octant = if dx > dy {
            0x10 | if left { 4 } else { 0 }
        } else if left {
            8
        } else {
            0
        };
        let error = 4 * short - 2 * long;
        let start = plane + y0 as u32 * ROW + (x0 as u32 >> 4) * 2;
        self.blit(Registers {
            con0: (x0 as u16 & 15) << 12 | 0x0b4a,
            con1: octant | 3 | if error < 0 { 0x40 } else { 0 },
            first_mask: 0xffff,
            last_mask: 0xffff,
            pointer: [error as u32 & 0x1f_fffe, 0, start, start],
            modulo: [
                (4 * (short - long)) as i16,
                (4 * short) as i16,
                ROW as i16,
                ROW as i16,
            ],
            data: [0x8000, 0xffff, 0],
            width: 2,
            height: long as u16,
        });
    }

    fn polygon(&mut self, points: &[(i32, i32)], colour: u32) {
        self.blit(Registers {
            con0: 0x0100,
            pointer: [0, 0, 0, SCRATCH],
            width: 20,
            height: HEIGHT as u16,
            ..Default::default()
        });
        for n in 0..points.len() {
            self.edge(SCRATCH, points[n], points[(n + 1) % points.len()]);
        }
        let end = SCRATCH + PLANE - 2;
        self.blit(Registers {
            con0: 0x09f0,
            con1: 0x000a,
            first_mask: 0xffff,
            last_mask: 0xffff,
            pointer: [end, 0, 0, end],
            width: 20,
            height: HEIGHT as u16,
            ..Default::default()
        });
        for plane in 0..4 {
            // D = scratch OR screen where the colour has the plane's bit, NOT scratch AND screen elsewhere.
            let at = SCREEN + plane * PLANE;
            let logic = if colour >> plane & 1 != 0 { 0xfa } else { 0x0a };
            self.blit(Registers {
                con0: 0x0b00 | logic,
                first_mask: 0xffff,
                last_mask: 0xffff,
                pointer: [SCRATCH, 0, at, at],
                width: 20,
                height: HEIGHT as u16,
                ..Default::default()
            });
        }
    }

    /// The usual moving object: A its mask, B its picture, C and D the screen, shifted to any pixel.
    fn object(&mut self, x: u32, y: u32, colour: u32) {
        for plane in 0..4 {
            let at = SCREEN + plane * PLANE + y * ROW + (x >> 4) * 2;
            let shift = (x as u16 & 15) << 12;
            self.blit(Registers {
                con0: shift | 0x0fca,
                con1: shift,
                first_mask: 0xffff,
                last_mask: 0,
                pointer: [
                    OBJECT,
                    if colour >> plane & 1 != 0 {
                        OBJECT
                    } else {
                        OBJECT + 0x1000
                    },
                    at,
                    at,
                ],
                modulo: [-2, -2, ROW as i16 - 6, ROW as i16 - 6],
                width: 3,
                height: 32,
                ..Default::default()
            });
        }
    }
}

fn main() {
    let path = std::env::args()
        .nth(1)
        .unwrap_or_else(|| "picture.bmp".into());
    let mut m = Machine {
        ram: vec![0; 512 * 1024],
        blits: 0,
        slots: 0,
    };
    for y in 0..32i32 {
        let row: u32 = (0..32i32)
            .filter(|x| (x * 2 - 31).pow(2) + (y * 2 - 31).pow(2) <= 961)
            .fold(0, |row, x| row | 0x8000_0000 >> x);
        m.ram[OBJECT as usize + y as usize * 4..][..4].copy_from_slice(&row.to_be_bytes());
    }
    for band in 0..6 {
        m.polygon(
            &[
                (0, band * 34),
                (319, band * 34),
                (319, band * 34 + 34),
                (0, band * 34 + 34),
            ],
            1 + band as u32,
        );
    }
    m.polygon(
        &[
            (0, 200),
            (70, 90),
            (120, 160),
            (180, 70),
            (270, 180),
            (319, 140),
            (319, 256),
            (0, 256),
        ],
        8,
    );
    m.polygon(&[(120, 256), (155, 160), (165, 160), (230, 256)], 9);
    let star = [
        (62, 6),
        (72, 36),
        (102, 36),
        (78, 54),
        (87, 82),
        (62, 65),
        (37, 82),
        (46, 54),
        (22, 36),
        (52, 36),
    ];
    m.polygon(&star, 10);
    for n in 0..9u32 {
        m.object(20 + n * 31, 205 - (n * 23 % 60), 11 + n % 5);
    }
    let palette: [u32; 16] = [
        0, 0x101040, 0x202868, 0x384890, 0x6070b0, 0x9898c8, 0xd0b8c8, 0, 0x284830, 0x807060,
        0xffe060, 0xe04040, 0x40c0e0, 0xf0f0f0, 0xf09020, 0xc060d0,
    ];
    let (width, height) = (640u32, 512u32);
    let mut bmp = Vec::new();
    bmp.extend_from_slice(b"BM");
    for value in [
        54 + width * height * 3,
        0,
        54,
        40,
        width,
        height,
        1 | 24 << 16,
        0,
        width * height * 3,
        2835,
        2835,
        0,
        0,
    ] {
        bmp.extend_from_slice(&value.to_le_bytes());
    }
    for y in (0..height).rev() {
        for x in 0..width {
            let (px, py) = (x / 2, y / 2);
            let colour = (0..4).fold(0, |c, plane| {
                c | (m.ram[(SCREEN + plane * PLANE + py * ROW + px / 8) as usize] as usize
                    >> (7 - px % 8)
                    & 1)
                    << plane
            });
            bmp.extend_from_slice(&palette[colour].to_le_bytes()[..3]);
        }
    }
    std::fs::write(&path, bmp).expect("the picture could not be written");
    println!("{path}: {} blits, {} bus slots", m.blits, m.slots);
}
