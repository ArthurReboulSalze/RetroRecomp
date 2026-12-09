//! Pair kerning from a font's OpenType GPOS table (the `kern` feature's pair adjustments, lookup type 2, also behind
//! extension lookups), which fontdue does not read: it only knows the old `kern` table, and the interface subsets
//! (Source Han Sans) carry their kerning in GPOS alone. Only the first glyph's X advance is used, as in horizontal text.

pub struct Kerning {
    subtables: Vec<PairTable>,
    units_per_em: f32,
}

enum PairTable {
    // format 1: for each covered first glyph, its sorted (second glyph, x advance) pairs
    Pairs { coverage: Coverage, sets: Vec<Vec<(u16, i16)>> },
    // format 2: classes of both glyphs and a matrix of x advances
    Classes { coverage: Coverage, first: ClassDef, second: ClassDef, columns: usize, values: Vec<i16> },
}

enum Coverage {
    Glyphs(Vec<u16>),
    Ranges(Vec<(u16, u16, u16)>), // start, end, coverage index of start
}

enum ClassDef {
    Array(u16, Vec<u16>),
    Ranges(Vec<(u16, u16, u16)>), // start, end, class
}

fn u16_at(data: &[u8], at: usize) -> Option<u16> {
    Some(u16::from_be_bytes([*data.get(at)?, *data.get(at + 1)?]))
}

fn u32_at(data: &[u8], at: usize) -> Option<u32> {
    Some(((u16_at(data, at)? as u32) << 16) | u16_at(data, at + 2)? as u32)
}

/// The table `tag` of an OpenType font (one font, not a collection).
fn table<'a>(font: &'a [u8], tag: &[u8; 4]) -> Option<&'a [u8]> {
    let count = u16_at(font, 4)? as usize;
    (0..count).find_map(|index| {
        let record = 12 + index * 16;
        if font.get(record..record + 4)? != tag {
            return None;
        }
        let (offset, length) = (u32_at(font, record + 8)? as usize, u32_at(font, record + 12)? as usize);
        font.get(offset..offset.checked_add(length)?)
    })
}

/// The size of a ValueRecord of `format` and the offset of its X advance inside it, if it has one.
fn value_record(format: u16) -> (usize, Option<usize>) {
    let size = format.count_ones() as usize * 2;
    let advance = (format & 0x4 != 0).then(|| (format & 0x3).count_ones() as usize * 2);
    (size, advance)
}

impl Coverage {
    fn read(data: &[u8], at: usize) -> Option<Coverage> {
        let count = u16_at(data, at + 2)? as usize;
        match u16_at(data, at)? {
            1 => (0..count).map(|index| u16_at(data, at + 4 + index * 2)).collect::<Option<_>>().map(Coverage::Glyphs),
            2 => (0..count).map(|index| {
                let record = at + 4 + index * 6;
                Some((u16_at(data, record)?, u16_at(data, record + 2)?, u16_at(data, record + 4)?))
            }).collect::<Option<_>>().map(Coverage::Ranges),
            _ => None,
        }
    }

    fn index(&self, glyph: u16) -> Option<usize> {
        match self {
            Coverage::Glyphs(glyphs) => glyphs.binary_search(&glyph).ok(),
            Coverage::Ranges(ranges) => {
                let at = ranges.partition_point(|range| range.1 < glyph);
                let &(start, end, first) = ranges.get(at)?;
                (start <= glyph && glyph <= end).then(|| (first + glyph - start) as usize)
            }
        }
    }
}

impl ClassDef {
    fn read(data: &[u8], at: usize) -> Option<ClassDef> {
        match u16_at(data, at)? {
            1 => {
                let (start, count) = (u16_at(data, at + 2)?, u16_at(data, at + 4)? as usize);
                (0..count).map(|index| u16_at(data, at + 6 + index * 2)).collect::<Option<_>>().map(|classes| ClassDef::Array(start, classes))
            }
            2 => {
                let count = u16_at(data, at + 2)? as usize;
                (0..count).map(|index| {
                    let record = at + 4 + index * 6;
                    Some((u16_at(data, record)?, u16_at(data, record + 2)?, u16_at(data, record + 4)?))
                }).collect::<Option<_>>().map(ClassDef::Ranges)
            }
            _ => None,
        }
    }

    fn class(&self, glyph: u16) -> u16 {
        match self {
            ClassDef::Array(start, classes) => glyph.checked_sub(*start).and_then(|at| classes.get(at as usize)).copied().unwrap_or(0),
            ClassDef::Ranges(ranges) => {
                let at = ranges.partition_point(|range| range.1 < glyph);
                ranges.get(at).filter(|range| range.0 <= glyph).map_or(0, |range| range.2)
            }
        }
    }
}

impl PairTable {
    fn read(data: &[u8], at: usize) -> Option<PairTable> {
        let coverage = Coverage::read(data, at + u16_at(data, at + 2)? as usize)?;
        let (format1, format2) = (u16_at(data, at + 4)?, u16_at(data, at + 6)?);
        let (size1, advance) = value_record(format1);
        let advance = advance?; // no X advance on the first glyph: nothing for horizontal kerning
        let size2 = value_record(format2).0;
        match u16_at(data, at)? {
            1 => {
                let count = u16_at(data, at + 8)? as usize;
                let sets = (0..count).map(|index| {
                    let set = at + u16_at(data, at + 10 + index * 2)? as usize;
                    let pairs = u16_at(data, set)? as usize;
                    let record = 2 + size1 + size2;
                    (0..pairs).map(|pair| {
                        let base = set + 2 + pair * record;
                        Some((u16_at(data, base)?, u16_at(data, base + 2 + advance)? as i16))
                    }).collect::<Option<Vec<_>>>()
                }).collect::<Option<_>>()?;
                Some(PairTable::Pairs { coverage, sets })
            }
            2 => {
                let first = ClassDef::read(data, at + u16_at(data, at + 8)? as usize)?;
                let second = ClassDef::read(data, at + u16_at(data, at + 10)? as usize)?;
                let (rows, columns) = (u16_at(data, at + 12)? as usize, u16_at(data, at + 14)? as usize);
                let values = (0..rows * columns)
                    .map(|cell| u16_at(data, at + 16 + cell * (size1 + size2) + advance).map(|value| value as i16))
                    .collect::<Option<_>>()?;
                Some(PairTable::Classes { coverage, first, second, columns, values })
            }
            _ => None,
        }
    }

    /// The adjustment of the pair, None when this subtable does not hold it (the next one is asked).
    fn get(&self, left: u16, right: u16) -> Option<i16> {
        match self {
            PairTable::Pairs { coverage, sets } => {
                let set = &sets[coverage.index(left)?];
                set.binary_search_by_key(&right, |pair| pair.0).ok().map(|at| set[at].1)
            }
            PairTable::Classes { coverage, first, second, columns, values } => {
                coverage.index(left)?;
                values.get(first.class(left) as usize * columns + second.class(right) as usize).copied()
            }
        }
    }
}

impl Kerning {
    /// The `kern` feature of `font`'s GPOS table; None when the font has none (or a table this reader does not understand).
    pub fn read(font: &[u8]) -> Option<Kerning> {
        let units_per_em = u16_at(table(font, b"head")?, 18)? as f32;
        let gpos = table(font, b"GPOS")?;
        let (features, lookups) = (u16_at(gpos, 6)? as usize, u16_at(gpos, 8)? as usize);
        let mut indices = Vec::new();
        for record in 0..u16_at(gpos, features)? as usize {
            let at = features + 2 + record * 6;
            if gpos.get(at..at + 4)? != b"kern" {
                continue;
            }
            let feature = features + u16_at(gpos, at + 4)? as usize;
            for index in 0..u16_at(gpos, feature + 2)? as usize {
                let lookup = u16_at(gpos, feature + 4 + index * 2)?;
                if !indices.contains(&lookup) {
                    indices.push(lookup);
                }
            }
        }
        indices.sort_unstable();
        let mut subtables = Vec::new();
        for lookup in indices {
            let at = lookups + u16_at(gpos, lookups + 2 + lookup as usize * 2)? as usize;
            let kind = u16_at(gpos, at)?;
            for index in 0..u16_at(gpos, at + 4)? as usize {
                let mut sub = at + u16_at(gpos, at + 6 + index * 2)? as usize;
                let mut sub_kind = kind;
                if kind == 9 {
                    sub_kind = u16_at(gpos, sub + 2)?;
                    sub += u32_at(gpos, sub + 4)? as usize;
                }
                if sub_kind == 2 {
                    if let Some(pairs) = PairTable::read(gpos, sub) {
                        subtables.push(pairs);
                    }
                }
            }
        }
        (!subtables.is_empty()).then_some(Kerning { subtables, units_per_em })
    }

    /// The change of the advance between glyphs `left` and `right`, in pixels at `px` per em.
    pub fn pair(&self, left: u16, right: u16, px: f32) -> f32 {
        self.subtables.iter().find_map(|table| table.get(left, right)).map_or(0.0, |value| value as f32 * px / self.units_per_em)
    }
}
