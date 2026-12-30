//! A QR code from a text (ISO/IEC 18004, model 2), for a phone's camera to read off the window: byte mode, error-correction
//! level M, versions 1 to 10. That holds 213 bytes, twice what a download address needs. Nothing is drawn here.

/// A QR code: `side` modules a side, without its quiet margin.
pub struct Code {
    side: usize,
    dark: Vec<bool>,
}

impl Code {
    pub fn side(&self) -> usize {
        self.side
    }
    /// Whether a module is dark: x the column, y the row, from the top left. Outside the code (its quiet margin) all is light.
    pub fn dark(&self, x: usize, y: usize) -> bool {
        x < self.side && y < self.side && self.dark[y * self.side + x]
    }
}

/// How level M cuts a version's codewords: every block has `correction` codewords of error correction; the first `short` blocks
/// hold `data` codewords, the `long` ones after them one more.
pub(crate) struct Blocks {
    pub(crate) correction: usize,
    pub(crate) short: usize,
    pub(crate) data: usize,
    pub(crate) long: usize,
}

pub(crate) const BLOCKS: [Blocks; 10] = [
    Blocks { correction: 10, short: 1, data: 16, long: 0 },
    Blocks { correction: 16, short: 1, data: 28, long: 0 },
    Blocks { correction: 26, short: 1, data: 44, long: 0 },
    Blocks { correction: 18, short: 2, data: 32, long: 0 },
    Blocks { correction: 24, short: 2, data: 43, long: 0 },
    Blocks { correction: 16, short: 4, data: 27, long: 0 },
    Blocks { correction: 18, short: 4, data: 31, long: 0 },
    Blocks { correction: 22, short: 2, data: 38, long: 2 },
    Blocks { correction: 22, short: 3, data: 36, long: 2 },
    Blocks { correction: 26, short: 4, data: 43, long: 1 },
];

/// The rows and columns the alignment patterns are centred on, by version.
pub(crate) const ALIGNMENT: [&[usize]; 10] =
    [&[], &[6, 18], &[6, 22], &[6, 26], &[6, 30], &[6, 34], &[6, 22, 38], &[6, 24, 42], &[6, 26, 46], &[6, 28, 50]];

/// The text's UTF-8 bytes in byte mode at error-correction level M, in the smallest version from 1 to 10 that holds them; None
/// beyond (213 bytes).
pub fn encode(text: &str) -> Option<Code> {
    let (version, data) = data_codewords(text.as_bytes())?;
    let mut plain = Grid::new(version);
    plain.fill(&interleaved(&BLOCKS[version - 1], &data));
    // The mask that leaves the fewest shapes a reader could take for something else; the first of them when two are equal.
    let best = (0..8).map(|mask| plain.masked(mask)).min_by_key(penalty)?;
    Some(Code { side: best.side, dark: best.dark })
}

/// The smallest version that holds the bytes, and its data codewords: mode, count, bytes, terminator, padding.
fn data_codewords(bytes: &[u8]) -> Option<(usize, Vec<u8>)> {
    for (index, blocks) in BLOCKS.iter().enumerate() {
        let version = index + 1;
        let total = blocks.short * blocks.data + blocks.long * (blocks.data + 1);
        let count_bits = if version < 10 { 8 } else { 16 };
        if 4 + count_bits + bytes.len() * 8 > total * 8 {
            continue;
        }
        let mut bits: Vec<bool> = Vec::with_capacity(total * 8);
        let mut put = |value: usize, count: usize| bits.extend((0..count).rev().map(|bit| value >> bit & 1 == 1));
        put(0b0100, 4);
        put(bytes.len(), count_bits);
        for &byte in bytes {
            put(byte as usize, 8);
        }
        // Mode and count are 12 or 20 bits, so the four zero bits of the terminator always fit and always end on a byte.
        put(0, 4);
        let mut data: Vec<u8> = bits.chunks(8).map(|byte| byte.iter().fold(0, |value, &bit| value << 1 | bit as u8)).collect();
        data.extend([0xEC, 0x11].into_iter().cycle().take(total - data.len()));
        return Some((version, data));
    }
    None
}

/// The codewords in the order they are placed: one of each block in turn, all the data first, then all the error correction.
/// A scratch on the picture is then shared between the blocks.
fn interleaved(blocks: &Blocks, data: &[u8]) -> Vec<u8> {
    let divisor = generator(blocks.correction);
    let (mut parts, mut rest) = (Vec::new(), data);
    for index in 0..blocks.short + blocks.long {
        let (part, after) = rest.split_at(blocks.data + (index >= blocks.short) as usize);
        parts.push((part, remainder(part, &divisor)));
        rest = after;
    }
    let mut out = Vec::with_capacity(data.len() + parts.len() * blocks.correction);
    for at in 0..=blocks.data {
        out.extend(parts.iter().filter_map(|(part, _)| part.get(at)));
    }
    for at in 0..blocks.correction {
        out.extend(parts.iter().map(|(_, correction)| correction[at]));
    }
    out
}

/// A product in GF(256), whose reducing polynomial is 0x11D.
fn times(a: u8, b: u8) -> u8 {
    let mut product = 0u8;
    for bit in (0..8).rev() {
        product = product << 1 ^ (product >> 7) * 0x1D;
        product ^= (b >> bit & 1) * a;
    }
    product
}

/// The Reed-Solomon generator with the roots 2^0 to 2^(degree - 1), highest power first, its leading 1 left out.
fn generator(degree: usize) -> Vec<u8> {
    let mut out = vec![0; degree];
    out[degree - 1] = 1;
    let mut root = 1;
    for _ in 0..degree {
        for at in 0..degree {
            out[at] = times(out[at], root) ^ out.get(at + 1).copied().unwrap_or(0);
        }
        root = times(root, 2);
    }
    out
}

/// A block's error correction: what is left of its data divided by the generator.
fn remainder(data: &[u8], divisor: &[u8]) -> Vec<u8> {
    let mut left = vec![0; divisor.len()];
    for &byte in data {
        let factor = byte ^ left[0];
        left.rotate_left(1);
        left[divisor.len() - 1] = 0;
        for (value, &by) in left.iter_mut().zip(divisor) {
            *value ^= times(by, factor);
        }
    }
    left
}

/// A value followed by its BCH check bits, `check` of them.
fn with_check(value: u32, polynomial: u32, check: u32) -> u32 {
    let mut left = value;
    for _ in 0..check {
        left = left << 1 ^ (left >> (check - 1) & 1) * polynomial;
    }
    value << check | left
}

/// The modules being drawn, and which of them are patterns and information: those are neither data nor masked.
#[derive(Clone)]
struct Grid {
    side: usize,
    dark: Vec<bool>,
    fixed: Vec<bool>,
}

impl Grid {
    /// Everything a version draws before its data. The format's places are taken here; `masked` writes the right one.
    fn new(version: usize) -> Grid {
        let side = 17 + 4 * version;
        let mut grid = Grid { side, dark: vec![false; side * side], fixed: vec![false; side * side] };
        for at in 0..side {
            grid.set(at, 6, at % 2 == 0);
            grid.set(6, at, at % 2 == 0);
        }
        // The rings around a finder's centre: 2 is the light one, 4 the separator.
        for (x, y) in [(3, 3), (side - 4, 3), (3, side - 4)] {
            grid.rings(x, y, 4, |ring| ring != 2 && ring != 4);
        }
        let centres = ALIGNMENT[version - 1];
        for &x in centres {
            for &y in centres {
                let finder = (x == 6 && (y == 6 || y == side - 7)) || (y == 6 && x == side - 7);
                if !finder {
                    grid.rings(x, y, 2, |ring| ring != 1);
                }
            }
        }
        if version >= 7 {
            let word = with_check(version as u32, 0x1F25, 12);
            for bit in 0..18 {
                let (along, across) = (bit / 3, side - 11 + bit % 3);
                grid.set(across, along, word >> bit & 1 == 1);
                grid.set(along, across, word >> bit & 1 == 1);
            }
        }
        grid.format(0);
        grid
    }

    fn set(&mut self, x: usize, y: usize, dark: bool) {
        self.dark[y * self.side + x] = dark;
        self.fixed[y * self.side + x] = true;
    }

    /// Squares around a centre, out to `reach` modules, cut at the code's edges.
    fn rings(&mut self, x: usize, y: usize, reach: usize, dark: impl Fn(usize) -> bool) {
        for row in y.saturating_sub(reach)..=(y + reach).min(self.side - 1) {
            for column in x.saturating_sub(reach)..=(x + reach).min(self.side - 1) {
                self.set(column, row, dark(column.abs_diff(x).max(row.abs_diff(y))));
            }
        }
    }

    /// The format information, twice, and the module that is always dark. Level M is 00: the five bits are the mask's number.
    fn format(&mut self, mask: usize) {
        let word = with_check(mask as u32, 0x537, 10) ^ 0x5412;
        let side = self.side;
        for bit in 0..15 {
            let dark = word >> bit & 1 == 1;
            // Around the top-left finder, up its right side and along its foot, stepping over the timing patterns.
            match bit {
                0..=5 => self.set(8, bit, dark),
                6..=7 => self.set(8, bit + 1, dark),
                8 => self.set(7, 8, dark),
                _ => self.set(14 - bit, 8, dark),
            }
            // Half under the top-right finder, half beside the bottom-left one.
            if bit < 8 {
                self.set(side - 1 - bit, 8, dark);
            } else {
                self.set(8, side - 15 + bit, dark);
            }
        }
        self.set(8, side - 8, true);
    }

    /// The codewords' bits, highest first, in columns two modules wide from the bottom right, up then down. What is left at the end
    /// (the remainder bits) stays light.
    fn fill(&mut self, codewords: &[u8]) {
        let mut bits = codewords.iter().flat_map(|&byte| (0..8).rev().map(move |bit| byte >> bit & 1 == 1));
        let mut right = self.side - 1;
        let mut upward = true;
        loop {
            for step in 0..self.side {
                let y = if upward { self.side - 1 - step } else { step };
                for x in [right, right - 1] {
                    let at = y * self.side + x;
                    if !self.fixed[at] {
                        self.dark[at] = bits.next().unwrap_or(false);
                    }
                }
            }
            if right < 3 {
                return;
            }
            // Column 6 is the timing pattern's: the pairs go on beyond it.
            right -= if right == 8 { 3 } else { 2 };
            upward = !upward;
        }
    }

    /// The same code under one of the eight masks, its format information saying which.
    fn masked(&self, mask: usize) -> Grid {
        let mut out = self.clone();
        for y in 0..self.side {
            for x in 0..self.side {
                let turned = match mask {
                    0 => (y + x) % 2 == 0,
                    1 => y % 2 == 0,
                    2 => x % 3 == 0,
                    3 => (y + x) % 3 == 0,
                    4 => (y / 2 + x / 3) % 2 == 0,
                    5 => (y * x) % 2 + (y * x) % 3 == 0,
                    6 => ((y * x) % 2 + (y * x) % 3) % 2 == 0,
                    _ => ((y + x) % 2 + (y * x) % 3) % 2 == 0,
                };
                let at = y * self.side + x;
                out.dark[at] ^= turned && !self.fixed[at];
            }
        }
        out.format(mask);
        out
    }
}

/// How hard a masked code is to read, by the standard's four rules. The quiet margin does not count.
fn penalty(grid: &Grid) -> usize {
    let side = grid.side;
    let dark = |x: usize, y: usize| grid.dark[y * side + x];
    let mut total = 0;
    for line in 0..side {
        total += line_penalty((0..side).map(|at| dark(at, line)));
        total += line_penalty((0..side).map(|at| dark(line, at)));
    }
    for y in 1..side {
        for x in 1..side {
            let colour = dark(x, y);
            if dark(x - 1, y) == colour && dark(x, y - 1) == colour && dark(x - 1, y - 1) == colour {
                total += 3;
            }
        }
    }
    let count = grid.dark.iter().filter(|&&dark| dark).count();
    total + (count * 100).abs_diff(side * side * 50) / (side * side * 5) * 10
}

/// A row's or a column's share: runs of five or more of one colour, and what looks like a finder's section (1011101) with four
/// light modules before it or after it.
fn line_penalty(line: impl Iterator<Item = bool>) -> usize {
    let (mut total, mut run, mut last, mut seen) = (0, 0, None, 0u32);
    for (at, dark) in line.enumerate() {
        run = if last == Some(dark) { run + 1 } else { 1 };
        last = Some(dark);
        total += match run {
            5 => 3,
            6.. => 1,
            _ => 0,
        };
        seen = (seen << 1 | dark as u32) & 0x7FF;
        if at >= 10 && (seen == 0b10111010000 || seen == 0b00001011101) {
            total += 40;
        }
    }
    total
}

#[cfg(test)]
#[path = "qr_tests.rs"]
mod tests;
