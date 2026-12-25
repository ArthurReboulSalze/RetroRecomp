//! Draws who has the Amiga's chip bus during one frame, one coloured point per colour clock (across) and line (down), and writes it as
//! a BMP: `cargo run --release --example bus -- bus.bmp`. The scene: four bitplanes with a band of six, eight sprites, a Copper list
//! that changes a colour on every line, and blits it starts itself.
use rr_amiga_chipset::agnus::Agnus;

const CLOCKS: usize = 227;
const LINES: usize = 313;
const LIST: usize = 0x1000;
const SPRITES: usize = 0x3000;

struct Words {
    ram: Vec<u8>,
    at: usize,
}

impl Words {
    fn put(&mut self, words: &[u16]) {
        for word in words {
            self.ram[self.at..self.at + 2].copy_from_slice(&word.to_be_bytes());
            self.at += 2;
        }
    }
}

fn main() {
    let path = std::env::args().nth(1).unwrap_or_else(|| "bus.bmp".into());
    let mut list = Words {
        ram: vec![0; 512 * 1024],
        at: LIST,
    };
    for line in 0x30..0xf0u16 {
        list.put(&[line << 8 | 0x07, 0xfffe, 0x0180, line * 0x11]);
        if line == 0x80 || line == 0xa0 {
            list.put(&[0x0100, if line == 0x80 { 0x6200 } else { 0x4200 }]);
        }
        if line % 0x20 == 0 {
            // A masked object of 6 words by 24 lines, all four channels, once the last one is done.
            list.put(&[
                0x0001, 0x0000, 0x0040, 0x0fca, 0x0042, 0, 0x0044, 0xffff, 0x0046, 0xffff,
            ]);
            list.put(&[
                0x0048,
                1,
                0x004a,
                0,
                0x004c,
                2,
                0x004e,
                0,
                0x0050,
                3,
                0x0052,
                0,
                0x0054,
                1,
                0x0056,
                0,
                0x0058,
                24 << 6 | 6,
            ]);
        }
    }
    list.put(&[0xffff, 0xfffe]);
    for n in 0..8u16 {
        list.at = SPRITES + n as usize * 0x200;
        let start = 0x38 + n * 20;
        list.put(&[start << 8 | 0x60, (start + 32) << 8]);
        list.at += 32 * 4;
        list.put(&[0, 0]);
    }
    let mut ram = list.ram;
    let mut agnus = Agnus::new();
    let mut writes = vec![
        (0x08e, 0x2c81),
        (0x090, 0x2cc1),
        (0x092, 0x0038),
        (0x094, 0x00d0),
        (0x100, 0x4200),
        (0x02e, 2),
        (0x080, 0),
        (0x082, LIST as u16),
    ];
    for plane in 0..6 {
        writes.extend([
            (0x0e0 + plane * 4, 4 + plane / 2),
            (0x0e2 + plane * 4, (plane & 1) << 15),
        ]);
    }
    for n in 0..8 {
        writes.extend([
            (0x120 + n * 4, 0),
            (0x122 + n * 4, SPRITES as u16 + n * 0x200),
        ]);
    }
    writes.push((0x096, 0x83e0));
    let mut picture = vec![0u8; CLOCKS * LINES];
    // Every frame begins with the same writes, since the pointers move on. The second frame is drawn.
    for clock in 0..2 * CLOCKS * LINES {
        let n = clock % (CLOCKS * LINES);
        if n % 4 == 0 && n / 4 < writes.len() {
            agnus.write(writes[n / 4].0, writes[n / 4].1);
        }
        let owner = agnus.clock(&mut ram).owner;
        if clock >= CLOCKS * LINES {
            picture[agnus.v as usize * CLOCKS + agnus.h as usize] = owner;
        }
    }
    let names = [
        "free for the CPU",
        "refresh",
        "bitplanes",
        "sprites",
        "Copper",
        "Blitter",
    ];
    let colours: [u32; 6] = [0x20242c, 0x707880, 0x3a7bd5, 0xf2b134, 0xe0503c, 0x35b06f];
    let class = |owner: u8| match owner {
        2 => 1,
        8..=13 => 2,
        16..=23 => 3,
        24 => 4,
        25 => 5,
        _ => 0,
    };
    let (width, height) = (CLOCKS as u32 * 4, LINES as u32 * 2);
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
    for y in (0..height as usize).rev() {
        for x in 0..width as usize {
            bmp.extend_from_slice(
                &colours[class(picture[y / 2 * CLOCKS + x / 4])].to_le_bytes()[..3],
            );
        }
    }
    std::fs::write(&path, bmp).expect("the picture could not be written");
    println!("{path}: {} colour clocks of one frame", picture.len());
    for (n, name) in names.iter().enumerate() {
        println!(
            "  #{:06x} {name}: {}",
            colours[n],
            picture.iter().filter(|owner| class(**owner) == n).count()
        );
    }
}
