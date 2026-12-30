//! The QR codes read back by a decoder of the tests' own: from the modules alone, it shares only the plain tables with the encoder.

use super::{encode, Code, ALIGNMENT, BLOCKS};

const ADDRESS: &str = "https://github.com/ArthurReboulSalze/RetroRecomp/releases/download/v1.20.0/Retro-Recomp-Android-beta.apk";
/// The most bytes a version holds at level M.
const CAPACITY: [usize; 10] = [14, 26, 42, 62, 84, 106, 122, 152, 180, 213];

/// What a place of the code is for.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Module {
    Pattern(bool),
    Format,
    Version,
    Data,
}

/// A finder's rows, its separator around it.
const FINDER: [&str; 9] =
    ["000000000", "011111110", "010000010", "010111010", "010111010", "010111010", "010000010", "011111110", "000000000"];
const SMALL: [&str; 5] = ["11111", "10001", "10101", "10001", "11111"];

fn module(version: usize, x: usize, y: usize) -> Module {
    let side = 17 + 4 * version;
    let of = |rows: &[&str], x: usize, y: usize| Module::Pattern(rows[y].as_bytes()[x] == b'1');
    if x < 8 && y < 8 {
        return of(&FINDER, x + 1, y + 1);
    }
    if x >= side - 8 && y < 8 {
        return of(&FINDER, x - (side - 8), y + 1);
    }
    if x < 8 && y >= side - 8 {
        return of(&FINDER, x + 1, y - (side - 8));
    }
    if x == 8 && y == 4 * version + 9 {
        return Module::Pattern(true);
    }
    if x == 6 || y == 6 {
        return Module::Pattern((x + y) % 2 == 0);
    }
    if (x == 8 && (y < 9 || y > side - 8)) || (y == 8 && (x < 9 || x >= side - 8)) {
        return Module::Format;
    }
    if version >= 7 && ((y < 6 && x >= side - 11) || (x < 6 && y >= side - 11)) {
        return Module::Version;
    }
    let near = |at: usize| ALIGNMENT[version - 1].iter().copied().find(|&centre| at.abs_diff(centre) <= 2);
    if let (Some(across), Some(down)) = (near(x), near(y)) {
        let last = side - 7;
        if ![(6, 6), (6, last), (last, 6)].contains(&(across, down)) {
            return of(&SMALL, x + 2 - across, y + 2 - down);
        }
    }
    Module::Data
}

/// The timing row and column cross an alignment pattern of version 7 and more: both draw the same there.
#[test]
fn the_timing_and_the_alignment_agree() {
    for version in 7..=10 {
        for &centre in &ALIGNMENT[version - 1][1..ALIGNMENT[version - 1].len() - 1] {
            for step in 0..5 {
                assert_eq!(SMALL[2].as_bytes()[step] == b'1', (centre - 2 + step) % 2 == 0, "version {version}");
            }
        }
    }
}

/// The places of the two copies of the format word, its highest bit first.
fn format_places(side: usize) -> [Vec<(usize, usize)>; 2] {
    let first = [0, 1, 2, 3, 4, 5, 7, 8].map(|x| (x, 8)).into_iter().chain([7, 5, 4, 3, 2, 1, 0].map(|y| (8, y)));
    let second = (1..=7).map(|back| (8, side - back)).chain((1..=8).rev().map(|back| (side - back, 8)));
    [first.collect(), second.collect()]
}

/// The places of the two copies of the version word, its highest bit first.
fn version_places(side: usize) -> [Vec<(usize, usize)>; 2] {
    let beside: Vec<_> = (0..6).rev().flat_map(|y| [9, 10, 11].map(|back| (side - back, y))).collect();
    let over = beside.iter().map(|&(x, y)| (y, x)).collect();
    [beside, over]
}

fn word(code: &Code, places: &[(usize, usize)]) -> u32 {
    places.iter().fold(0, |word, &(x, y)| word * 2 + code.dark(x, y) as u32)
}

/// The remainder of a division of polynomials over GF(2).
fn divided(mut word: u32, by: u32) -> u32 {
    while word != 0 && word.ilog2() >= by.ilog2() {
        word ^= by << (word.ilog2() - by.ilog2());
    }
    word
}

fn turned(mask: u32, x: usize, y: usize) -> bool {
    let product = x * y;
    0 == match mask {
        0 => (y + x) % 2,
        1 => y % 2,
        2 => x % 3,
        3 => (y + x) % 3,
        4 => (y / 2 + x / 3) % 2,
        5 => product % 2 + product % 3,
        6 => (product % 2 + product % 3) % 2,
        7 => ((y + x) % 2 + product % 3) % 2,
        _ => unreachable!(),
    }
}

/// The data modules in the order of the bits.
fn path(version: usize) -> Vec<(usize, usize)> {
    let side = 17 + 4 * version;
    let columns: Vec<usize> = (0..side).rev().filter(|&x| x != 6).collect();
    let mut out = Vec::new();
    for (index, pair) in columns.chunks(2).enumerate() {
        for step in 0..side {
            let y = if index % 2 == 0 { side - 1 - step } else { step };
            out.extend(pair.iter().map(|&x| (x, y)).filter(|&(x, y)| module(version, x, y) == Module::Data));
        }
    }
    out
}

fn version_of(code: &Code) -> usize {
    assert_eq!(code.side() % 4, 1);
    let version = (code.side() - 17) / 4;
    assert!((1..=10).contains(&version));
    version
}

/// The mask, once both copies of the format word are valid, equal and of level M.
fn mask_of(code: &Code) -> u32 {
    let [first, second] = format_places(code.side()).map(|places| word(code, &places));
    assert_eq!(first, second);
    let plain = first ^ 0b101010000010010;
    assert_eq!(divided(plain, 0x537), 0);
    assert_eq!(plain >> 13, 0, "level M");
    plain >> 10
}

fn check_patterns(code: &Code) {
    let version = version_of(code);
    for y in 0..code.side() {
        for x in 0..code.side() {
            if let Module::Pattern(dark) = module(version, x, y) {
                assert_eq!(code.dark(x, y), dark, "version {version}, x {x}, y {y}");
            }
        }
    }
    if version >= 7 {
        for places in version_places(code.side()) {
            let word = word(code, &places);
            assert_eq!((word >> 12, divided(word, 0x1F25)), (version as u32, 0));
        }
    }
}

/// Every block's codewords, data then error correction, and the bits left over.
fn blocks_of(code: &Code) -> (Vec<Vec<u8>>, Vec<bool>) {
    let (version, mask) = (version_of(code), mask_of(code));
    let bits: Vec<bool> = path(version).into_iter().map(|(x, y)| code.dark(x, y) != turned(mask, x, y)).collect();
    let bytes = bits.chunks_exact(8);
    let left = bytes.remainder().to_vec();
    let mut codewords = bytes.map(|byte| byte.iter().fold(0u8, |value, &bit| value * 2 + bit as u8));
    let shape = &BLOCKS[version - 1];
    let lengths: Vec<usize> = (0..shape.short + shape.long).map(|block| shape.data + (block >= shape.short) as usize).collect();
    let mut blocks = vec![Vec::new(); lengths.len()];
    for at in 0..shape.data + 1 {
        for (block, &length) in blocks.iter_mut().zip(&lengths) {
            if at < length {
                block.push(codewords.next().unwrap());
            }
        }
    }
    for _ in 0..shape.correction {
        for block in &mut blocks {
            block.push(codewords.next().unwrap());
        }
    }
    assert!(codewords.next().is_none(), "version {version}: codewords left over");
    (blocks, left)
}

/// Whether every block is a multiple of its generator: zero at each of the generator's roots, 2^0 to 2^(n - 1).
fn sound(version: usize, blocks: &[Vec<u8>]) -> bool {
    // The powers of 2 in GF(256), and the way back.
    let (mut powers, mut logs, mut value) = ([0usize; 255], [0usize; 256], 1usize);
    for (power, slot) in powers.iter_mut().enumerate() {
        *slot = value;
        logs[value] = power;
        value = if value < 128 { value * 2 } else { (value * 2) ^ 0x11D };
    }
    blocks.iter().all(|block| {
        (0..BLOCKS[version - 1].correction).all(|root| {
            let terms = block.iter().rev().enumerate().filter(|(_, byte)| **byte != 0);
            terms.fold(0, |sum, (power, &byte)| sum ^ powers[(logs[byte as usize] + root * power) % 255]) == 0
        })
    })
}

/// The whole reading of a code: every check, then its text.
fn read(code: &Code) -> String {
    check_patterns(code);
    let version = version_of(code);
    let (blocks, left) = blocks_of(code);
    assert_eq!(left.len(), if (2..=6).contains(&version) { 7 } else { 0 });
    assert!(left.iter().all(|&bit| !bit));
    assert!(sound(version, &blocks));
    let correction = BLOCKS[version - 1].correction;
    let data: Vec<u8> = blocks.iter().flat_map(|block| &block[..block.len() - correction]).copied().collect();
    // Half a byte of mode, then the count: everything after sits across the bytes.
    let nibbles: Vec<u8> = data.iter().flat_map(|byte| [byte >> 4, byte & 15]).collect();
    assert_eq!(nibbles[0], 4, "byte mode");
    let start = if version < 10 { 3 } else { 5 };
    let count = nibbles[1..start].iter().fold(0, |count, &nibble| count * 16 + nibble as usize);
    let end = start + count * 2;
    let bytes = nibbles[start..end].chunks(2).map(|pair| pair[0] * 16 + pair[1]).collect();
    assert_eq!(nibbles[end], 0, "terminator");
    for (index, pad) in data[end / 2 + 1..].iter().enumerate() {
        assert_eq!(*pad, [0xEC, 0x11][index % 2]);
    }
    String::from_utf8(bytes).unwrap()
}

/// The four rules once more, on lines written out as text.
fn penalty(code: &Code) -> usize {
    let side = code.side();
    let digit = |x, y| if code.dark(x, y) { '1' } else { '0' };
    let rows: Vec<String> = (0..side).map(|y| (0..side).map(|x| digit(x, y)).collect()).collect();
    let columns: Vec<String> = (0..side).map(|x| (0..side).map(|y| digit(x, y)).collect()).collect();
    let mut total = 0;
    for line in rows.iter().chain(&columns) {
        for run in line.as_bytes().chunk_by(|a, b| a == b) {
            total += if run.len() >= 5 { run.len() - 2 } else { 0 };
        }
        for look in ["10111010000", "00001011101"] {
            total += 40 * (0..side - 10).filter(|&at| line[at..].starts_with(look)).count();
        }
    }
    for pair in rows.windows(2) {
        for at in 0..side - 1 {
            total += if ["00", "11"].iter().any(|two| pair.iter().all(|row| row[at..].starts_with(two))) { 3 } else { 0 };
        }
    }
    let dark = rows.concat().matches('1').count() as f64;
    let share = dark * 100.0 / (side * side) as f64;
    total + 10 * ((share - 50.0).abs() / 5.0 + 1e-9) as usize
}

/// The same code under another mask, from its modules alone.
fn under(code: &Code, mask: u32) -> Code {
    let (version, side, now) = (version_of(code), code.side(), mask_of(code));
    let mut out = Code { side, dark: code.dark.clone() };
    for (x, y) in path(version) {
        out.dark[y * side + x] ^= turned(now, x, y) != turned(mask, x, y);
    }
    // The one word of the thirty-two that begins with this mask and that the polynomial divides.
    let plain = (mask << 10..(mask + 1) << 10).find(|&word| divided(word, 0x537) == 0).unwrap();
    for places in format_places(side) {
        for (index, (x, y)) in places.into_iter().enumerate() {
            out.dark[y * side + x] = (plain ^ 0b101010000010010) >> (14 - index) & 1 == 1;
        }
    }
    out
}

fn letters(count: usize) -> String {
    ('a'..='z').cycle().take(count).collect()
}

fn texts() -> Vec<String> {
    let mut texts: Vec<String> = ["", "A", "\0", ADDRESS, "Retro-Recomp 1.20.0", "日本語とfrançais, 64 Bit", "Été à la plage : ça s'arrête où ?"]
        .map(String::from)
        .to_vec();
    texts.extend(CAPACITY.iter().flat_map(|&bytes| [letters(bytes), letters(bytes + 1)]).filter(|text| text.len() <= 213));
    texts.push("é".repeat(106));
    texts
}

#[test]
fn every_text_is_read_back() {
    for text in texts() {
        let code = encode(&text).unwrap();
        assert_eq!(read(&code), text);
        let smallest = CAPACITY.iter().position(|&bytes| text.len() <= bytes).unwrap() + 1;
        assert_eq!(version_of(&code), smallest, "{} bytes", text.len());
    }
    assert!(encode(&letters(214)).is_none());
    assert!(encode(&"é".repeat(107)).is_none());
    assert!(encode(&letters(100_000)).is_none());
}

#[test]
fn the_mask_is_the_one_of_least_penalty() {
    for text in texts() {
        let code = encode(&text).unwrap();
        let penalties: Vec<usize> = (0..8).map(|mask| penalty(&under(&code, mask))).collect();
        let least = penalties.iter().min().unwrap();
        // The first of two equal ones, so that a text always gives the same picture.
        assert_eq!(penalties.iter().position(|value| value == least), Some(mask_of(&code) as usize), "{text:?}: {penalties:?}");
        assert_eq!(read(&under(&code, 7)), text);
    }
}

#[test]
fn the_quiet_facts() {
    for (index, &bytes) in CAPACITY.iter().enumerate() {
        let code = encode(&letters(bytes)).unwrap();
        let side = 17 + 4 * (index + 1);
        assert_eq!(code.side(), side);
        for (left, top) in [(0, 0), (side - 7, 0), (0, side - 7)] {
            for y in 0..7 {
                let row: String = (0..7).map(|x| if code.dark(left + x, top + y) { '1' } else { '0' }).collect();
                assert_eq!(row, FINDER[y + 1][1..8]);
            }
        }
        assert!(!code.dark(side, 0) && !code.dark(0, side) && !code.dark(usize::MAX, usize::MAX));
        let zero = super::Grid::new(index + 1).masked(0);
        let zero = Code { side, dark: zero.dark };
        assert_eq!(format_places(side).map(|places| word(&zero, &places)), [0b101010000010010; 2]);
    }
    let seven = encode(&letters(122)).unwrap();
    assert_eq!(version_places(seven.side()).map(|places| word(&seven, &places)), [0b000111110010010100; 2]);
}

#[test]
fn one_flipped_module_is_noticed() {
    for bytes in [5, 84, 152] {
        let mut code = encode(&letters(bytes)).unwrap();
        let version = version_of(&code);
        let places = path(version);
        // The remainder bits after the last whole codeword belong to no block.
        for &(x, y) in &places[..places.len() / 8 * 8] {
            let at = y * code.side() + x;
            code.dark[at] ^= true;
            assert!(!sound(version, &blocks_of(&code).0), "version {version}, x {x}, y {y}");
            code.dark[at] ^= true;
        }
        assert!(sound(version, &blocks_of(&code).0));
    }
}

/// The codes as text, for another encoder to compare: one file a line of RETRO_RECOMP_QR_TEXTS, '1' dark and '0' light.
#[test]
#[ignore = "writes text files: RETRO_RECOMP_QR_DUMP=<folder>"]
fn qr_dump() {
    // (as the tests that write pictures: nothing asked, nothing done)
    let (Some(folder), Some(texts)) = (std::env::var_os("RETRO_RECOMP_QR_DUMP").map(std::path::PathBuf::from), std::env::var_os("RETRO_RECOMP_QR_TEXTS")) else { return };
    let texts = std::fs::read_to_string(texts).unwrap();
    std::fs::create_dir_all(&folder).unwrap();
    for (index, text) in texts.lines().enumerate() {
        // a text too long for a code has no file, and the next ones are written all the same
        let Some(code) = encode(text) else {
            println!("{}: {} bytes, no code", index + 1, text.len());
            continue;
        };
        let mut out = String::new();
        for y in 0..code.side() {
            out.extend((0..code.side()).map(|x| if code.dark(x, y) { '1' } else { '0' }));
            out.push('\n');
        }
        std::fs::write(folder.join(format!("{}.txt", index + 1)), out).unwrap();
        println!("{}: {} bytes, version {}, mask {}, penalty {}", index + 1, text.len(), version_of(&code), mask_of(&code), penalty(&code));
    }
}

/// Two texts whose mask the share of dark modules decides (the fourth rule of the penalty): without it they would take masks 6 and 4. Found by the
/// second implementation that checked this one (30 December 2026).
#[test]
fn the_share_of_dark_modules_decides_between_two_masks() {
    for text in ["284", "326"] {
        assert_eq!(mask_of(&encode(text).unwrap()), 2, "{text}");
    }
}

/// Whole codes, pinned: a second encoder written apart, an encoder and a decoder from outside agreed with these, module for module (30 December 2026). The
/// decoder above shares the tables of the blocks and of the alignment patterns with the encoder: a wrong figure there would pass it, and not this.
#[test]
fn four_whole_codes_are_what_three_other_programs_made_of_them() {
    const PIN6: u64 = 0x5977_d9fa_f3af_a418;
    const PIN7: u64 = 0xfae9_b112_3633_f23f;
    const PIN8: u64 = 0x089a_09f5_5c6f_73d3;
    const PIN10: u64 = 0x3646_8f59_5ace_ee23;
    let pinned = |code: &Code| {
        let mut hash = 0xcbf2_9ce4_8422_2325u64;
        for y in 0..code.side() {
            for x in 0..code.side() {
                hash = (hash ^ code.dark(x, y) as u64).wrapping_mul(0x0000_0100_0000_01b3);
            }
        }
        hash
    };
    let address = "https://github.com/ArthurReboulSalze/RetroRecomp/releases/download/v1.20.0/Retro-Recomp-Android-beta.apk";
    let found: Vec<(usize, u64)> = [address.to_string(), letters(107), letters(123), letters(213)].iter().map(|text| {
        let code = encode(text).unwrap();
        (version_of(&code), pinned(&code))
    }).collect();
    assert_eq!(found, [(6, PIN6), (7, PIN7), (8, PIN8), (10, PIN10)], "{found:#x?}");
}
