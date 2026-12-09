//! Reading the window's own PNG pictures (the window icon, Discord's symbol): zlib inflate and the PNG filters, 8 bits per
//! channel, grey, RGB, palette or RGBA, plain or interlaced (Adam7). Enough for files we ship; anything else is refused.

use crate::gfx::Image;

struct Bits<'a> {
    data: &'a [u8],
    at: usize,
    bit: u32,
    held: u32,
}

impl Bits<'_> {
    fn need(&mut self, count: u32) -> Option<()> {
        while self.bit < count {
            self.held |= (*self.data.get(self.at)? as u32) << self.bit;
            self.at += 1;
            self.bit += 8;
        }
        Some(())
    }
    fn take(&mut self, count: u32) -> Option<u32> {
        if count == 0 {
            return Some(0);
        }
        self.need(count)?;
        let value = self.held & ((1 << count) - 1);
        self.held >>= count;
        self.bit -= count;
        Some(value)
    }
    fn align(&mut self) {
        self.held = 0;
        self.bit = 0;
    }
}

/// A canonical Huffman table: counts per length and symbols in order.
struct Huffman {
    counts: [u16; 16],
    symbols: Vec<u16>,
}

impl Huffman {
    fn new(lengths: &[u8]) -> Huffman {
        let mut counts = [0u16; 16];
        for &length in lengths {
            counts[length as usize] += 1;
        }
        counts[0] = 0;
        let mut offsets = [0u16; 16];
        for length in 1..16 {
            offsets[length] = offsets[length - 1] + counts[length - 1];
        }
        let mut symbols = vec![0u16; lengths.len()];
        for (symbol, &length) in lengths.iter().enumerate() {
            if length != 0 {
                symbols[offsets[length as usize] as usize] = symbol as u16;
                offsets[length as usize] += 1;
            }
        }
        Huffman { counts, symbols }
    }
    fn decode(&self, bits: &mut Bits) -> Option<u16> {
        let (mut code, mut first, mut index) = (0i32, 0i32, 0i32);
        for length in 1..16 {
            code |= bits.take(1)? as i32;
            let count = self.counts[length] as i32;
            if code - count < first {
                return self.symbols.get((index + code - first) as usize).copied();
            }
            index += count;
            first += count;
            first <<= 1;
            code <<= 1;
        }
        None
    }
}

const LENGTH_BASE: [u16; 29] = [3, 4, 5, 6, 7, 8, 9, 10, 11, 13, 15, 17, 19, 23, 27, 31, 35, 43, 51, 59, 67, 83, 99, 115, 131, 163, 195, 227, 258];
const LENGTH_EXTRA: [u8; 29] = [0, 0, 0, 0, 0, 0, 0, 0, 1, 1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 4, 4, 4, 4, 5, 5, 5, 5, 0];
const DIST_BASE: [u16; 30] = [1, 2, 3, 4, 5, 7, 9, 13, 17, 25, 33, 49, 65, 97, 129, 193, 257, 385, 513, 769, 1025, 1537, 2049, 3073,
                              4097, 6145, 8193, 12289, 16385, 24577];
const DIST_EXTRA: [u8; 30] = [0, 0, 0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 5, 5, 6, 6, 7, 7, 8, 8, 9, 9, 10, 10, 11, 11, 12, 12, 13, 13];

/// The bytes of a zlib stream.
pub fn inflate(data: &[u8]) -> Option<Vec<u8>> {
    let mut bits = Bits { data: data.get(2..)?, at: 0, bit: 0, held: 0 };
    let mut out = Vec::with_capacity(data.len() * 4);
    loop {
        let last = bits.take(1)?;
        match bits.take(2)? {
            0 => {
                bits.align();
                let header = bits.data.get(bits.at..bits.at + 4)?;
                let length = u16::from_le_bytes([header[0], header[1]]) as usize;
                bits.at += 4;
                out.extend_from_slice(bits.data.get(bits.at..bits.at + length)?);
                bits.at += length;
            }
            kind @ (1 | 2) => {
                let (literals, distances) = if kind == 1 {
                    let mut lengths = [0u8; 288];
                    lengths[..144].fill(8);
                    lengths[144..256].fill(9);
                    lengths[256..280].fill(7);
                    lengths[280..].fill(8);
                    (Huffman::new(&lengths), Huffman::new(&[5u8; 30]))
                } else {
                    let (literal_count, distance_count, code_count) =
                        (bits.take(5)? as usize + 257, bits.take(5)? as usize + 1, bits.take(4)? as usize + 4);
                    const ORDER: [usize; 19] = [16, 17, 18, 0, 8, 7, 9, 6, 10, 5, 11, 4, 12, 3, 13, 2, 14, 1, 15];
                    let mut code_lengths = [0u8; 19];
                    for &slot in &ORDER[..code_count] {
                        code_lengths[slot] = bits.take(3)? as u8;
                    }
                    let codes = Huffman::new(&code_lengths);
                    let mut lengths = Vec::with_capacity(literal_count + distance_count);
                    while lengths.len() < literal_count + distance_count {
                        match codes.decode(&mut bits)? {
                            symbol @ 0..=15 => lengths.push(symbol as u8),
                            16 => {
                                let previous = *lengths.last()?;
                                for _ in 0..3 + bits.take(2)? {
                                    lengths.push(previous);
                                }
                            }
                            17 => lengths.extend(std::iter::repeat_n(0, 3 + bits.take(3)? as usize)),
                            _ => lengths.extend(std::iter::repeat_n(0, 11 + bits.take(7)? as usize)),
                        }
                    }
                    (Huffman::new(&lengths[..literal_count]), Huffman::new(&lengths[literal_count..]))
                };
                loop {
                    let symbol = literals.decode(&mut bits)? as usize;
                    if symbol < 256 {
                        out.push(symbol as u8);
                        continue;
                    }
                    if symbol == 256 {
                        break;
                    }
                    let code = symbol - 257;
                    let length = *LENGTH_BASE.get(code)? as usize + bits.take(*LENGTH_EXTRA.get(code)? as u32)? as usize;
                    let code = distances.decode(&mut bits)? as usize;
                    let distance = *DIST_BASE.get(code)? as usize + bits.take(*DIST_EXTRA.get(code)? as u32)? as usize;
                    let start = out.len().checked_sub(distance)?;
                    for index in 0..length {
                        out.push(out[start + index]);
                    }
                }
            }
            _ => return None,
        }
        if last == 1 {
            return Some(out);
        }
    }
}

fn paeth(a: u8, b: u8, c: u8) -> u8 {
    let p = a as i16 + b as i16 - c as i16;
    let (pa, pb, pc) = ((p - a as i16).abs(), (p - b as i16).abs(), (p - c as i16).abs());
    if pa <= pb && pa <= pc { a } else if pb <= pc { b } else { c }
}

/// Undo the filters of one (sub)image of `width` x `height` pixels, `channels` bytes each, starting at `data[*at]`.
fn unfilter(data: &[u8], at: &mut usize, width: usize, height: usize, channels: usize) -> Option<Vec<u8>> {
    let stride = width * channels;
    let mut out = vec![0u8; stride * height];
    for row in 0..height {
        let filter = *data.get(*at)?;
        let line = data.get(*at + 1..*at + 1 + stride)?;
        *at += 1 + stride;
        for x in 0..stride {
            let a = if x >= channels { out[row * stride + x - channels] } else { 0 };
            let b = if row > 0 { out[(row - 1) * stride + x] } else { 0 };
            let c = if row > 0 && x >= channels { out[(row - 1) * stride + x - channels] } else { 0 };
            out[row * stride + x] = line[x].wrapping_add(match filter {
                0 => 0,
                1 => a,
                2 => b,
                3 => ((a as u16 + b as u16) / 2) as u8,
                4 => paeth(a, b, c),
                _ => return None,
            });
        }
    }
    Some(out)
}

/// The picture, premultiplied, ready to draw.
pub fn decode(file: &[u8]) -> Option<Image> {
    let (width, height, rgba) = decode_rgba(file)?;
    let pixels = rgba.chunks_exact(4).map(|px| {
        let a = px[3] as u32;
        let premultiply = |channel: u8| (channel as u32 * a + 127) / 255;
        a << 24 | premultiply(px[0]) << 16 | premultiply(px[1]) << 8 | premultiply(px[2])
    }).collect();
    Some(Image { width, height, pixels })
}

/// The picture as straight (not premultiplied) RGBA bytes, row by row: what a window icon takes.
pub fn decode_rgba(file: &[u8]) -> Option<(usize, usize, Vec<u8>)> {
    if file.get(..8)? != b"\x89PNG\r\n\x1a\n" {
        return None;
    }
    let (mut at, mut width, mut height, mut kind, mut interlace) = (8usize, 0usize, 0usize, 0u8, 0u8);
    let (mut compressed, mut palette, mut transparency) = (Vec::new(), Vec::new(), Vec::new());
    while at + 8 <= file.len() {
        let length = u32::from_be_bytes(file[at..at + 4].try_into().ok()?) as usize;
        let name = &file[at + 4..at + 8];
        let body = file.get(at + 8..at + 8 + length)?;
        match name {
            b"IHDR" => {
                width = u32::from_be_bytes(body[0..4].try_into().ok()?) as usize;
                height = u32::from_be_bytes(body[4..8].try_into().ok()?) as usize;
                if body[8] != 8 {
                    return None;
                }
                kind = body[9];
                interlace = body[12];
            }
            b"PLTE" => palette = body.to_vec(),
            b"tRNS" => transparency = body.to_vec(),
            b"IDAT" => compressed.extend_from_slice(body),
            b"IEND" => break,
            _ => {}
        }
        at += 12 + length;
    }
    let channels = match kind {
        0 => 1,
        2 => 3,
        3 => 1,
        4 => 2,
        6 => 4,
        _ => return None,
    };
    let raw = inflate(&compressed)?;
    if width == 0 || height == 0 || width > 16384 || height > 16384 {
        return None;
    }
    let mut pixels = vec![0u8; width * height * 4];
    let mut put = |x: usize, y: usize, source: &[u8]| {
        let (r, g, b, a) = match kind {
            0 => (source[0], source[0], source[0], 255),
            2 => (source[0], source[1], source[2], 255),
            3 => {
                let index = source[0] as usize;
                let colour = palette.get(index * 3..index * 3 + 3).unwrap_or(&[0, 0, 0]);
                (colour[0], colour[1], colour[2], *transparency.get(index).unwrap_or(&255))
            }
            4 => (source[0], source[0], source[0], source[1]),
            _ => (source[0], source[1], source[2], source[3]),
        };
        pixels[(y * width + x) * 4..(y * width + x) * 4 + 4].copy_from_slice(&[r, g, b, a]);
    };
    let mut cursor = 0;
    if interlace == 0 {
        let rows = unfilter(&raw, &mut cursor, width, height, channels)?;
        for y in 0..height {
            for x in 0..width {
                put(x, y, &rows[(y * width + x) * channels..]);
            }
        }
    } else {
        const PASSES: [(usize, usize, usize, usize); 7] = [(0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)];
        for (x0, y0, dx, dy) in PASSES {
            let (pass_width, pass_height) = ((width + dx - 1 - x0) / dx, (height + dy - 1 - y0) / dy);
            if pass_width == 0 || pass_height == 0 || width <= x0 || height <= y0 {
                continue;
            }
            let rows = unfilter(&raw, &mut cursor, pass_width, pass_height, channels)?;
            for y in 0..pass_height {
                for x in 0..pass_width {
                    put(x0 + x * dx, y0 + y * dy, &rows[(y * pass_width + x) * channels..]);
                }
            }
        }
    }
    Some((width, height, pixels))
}

/// `image` reduced to `width` x `height` by averaging the source pixels each one covers (premultiplied: no dark fringe).
pub fn resize(image: &Image, width: usize, height: usize) -> Image {
    let mut pixels = vec![0u32; width * height];
    let (sx, sy) = (image.width as f64 / width as f64, image.height as f64 / height as f64);
    for y in 0..height {
        let (top, bottom) = (y as f64 * sy, (y + 1) as f64 * sy);
        for x in 0..width {
            let (left, right) = (x as f64 * sx, (x + 1) as f64 * sx);
            let mut sum = [0f64; 4];
            let mut area = 0.0;
            let mut row = top.floor() as usize;
            while (row as f64) < bottom && row < image.height {
                let wy = (bottom.min(row as f64 + 1.0) - top.max(row as f64)).max(0.0);
                let mut column = left.floor() as usize;
                while (column as f64) < right && column < image.width {
                    let weight = wy * (right.min(column as f64 + 1.0) - left.max(column as f64)).max(0.0);
                    let pixel = image.pixels[row * image.width + column];
                    for (slot, shift) in [24, 16, 8, 0].into_iter().enumerate() {
                        sum[slot] += ((pixel >> shift) & 0xff) as f64 * weight;
                    }
                    area += weight;
                    column += 1;
                }
                row += 1;
            }
            let value = |slot: usize| if area > 0.0 { (sum[slot] / area).round().min(255.0) as u32 } else { 0 };
            pixels[y * width + x] = value(0) << 24 | value(1) << 16 | value(2) << 8 | value(3);
        }
    }
    Image { width, height, pixels }
}

#[cfg(test)]
mod tests {
    use super::*;
    use std::path::Path;

    #[test]
    fn reads_the_shipped_pictures() {
        let assets = Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        for (name, size) in [("discord-symbol-white.png", (528, 400)), ("Retro-Recomp-icon-64.png", (64, 64)),
                             ("Retro-Recomp-icon-256.png", (256, 256))] {
            let image = decode(&std::fs::read(assets.join(name)).unwrap()).unwrap_or_else(|| panic!("{name}"));
            assert_eq!((image.width, image.height), size);
            assert!(image.pixels.iter().any(|pixel| pixel >> 24 == 255));
        }
    }
}
