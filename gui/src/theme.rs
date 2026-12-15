//! The window's colours: the theme the player chose in Options (preference `theme`), each preset with the 18 keys of the
//! converter's palette and the shades derived from them (as retrorecomp/themes.py, which the Tk window reads). And the
//! wordmark, drawn live from its pixel letters (retrorecomp/branding.py).

pub type Rgb = u32; // 0x00RRGGBB

#[derive(Clone, Copy, Debug)]
pub struct Palette {
    pub background: Rgb,
    pub header: Rgb,
    pub field: Rgb,
    pub panel: Rgb,
    pub button: Rgb,
    pub hover: Rgb,
    pub border: Rgb,
    pub subtle_border: Rgb,
    pub text: Rgb,
    pub muted: Rgb,
    pub disabled: Rgb,
    pub gold: Rgb,
    pub gold_hover: Rgb,
    pub gold_text: Rgb,
    pub selected: Rgb,
    pub success: Rgb,
    pub error: Rgb,
    pub green: Rgb,
    // derived (themes.palette_of)
    #[allow(dead_code)] // the front-end's cards (a later phase of the Rust window)
    pub card: Rgb,
    #[allow(dead_code)]
    pub card2: Rgb,
    pub odd_row: Rgb,
    /// Compiled Games' row backgrounds (themes.status_tints): new paths, a problem, covered.
    pub tint_new: Rgb,
    pub tint_bad: Rgb,
    pub tint_covered: Rgb,
    /// The default look (« retro »): its scenes keep their own literals (themes.scene).
    pub default_look: bool,
}

pub const DEFAULT: &str = "retro";

/// A theme an earlier version saved under a name that is gone: « High contrast » is the black and white one since 1.15.1.
fn today(name: &str) -> &str {
    if name == "contrast" { "mono" } else { name }
}

/// A number that changes each time: the clock's fine figures.
pub fn seed() -> u64 {
    std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |now| now.as_nanos() as u64 / 100)
}

/// The theme of a start in random mode: any of them but the one the last start showed. `seed`: whatever changes each time.
pub fn random(last: &str, seed: u64) -> &'static str {
    let others: Vec<&'static str> = names().filter(|name| *name != today(last)).collect();
    others[(seed % others.len() as u64) as usize]
}

/// The presets in the order of the list in Options: name, then the 18 colours in the order of the fields above.
const PRESETS: &[(&str, [Rgb; 18])] = &[
    ("retro", [0x232323, 0x181818, 0x181818, 0x292929, 0x343434, 0x444444, 0x626262, 0x3b3b3b, 0xf5f5f4, 0xb7b7b7, 0x777777,
               0xd4a737, 0xefc64f, 0x191919, 0x51442a, 0x9bc7a6, 0xefa2a0, 0x45c565]),
    ("daylight", [0xf3f1ec, 0xe4e0d6, 0xffffff, 0xebe8e1, 0xdcd8cd, 0xcfcabd, 0x8a867a, 0xc9c5b9, 0x1c1c1c, 0x55524a, 0x8c8a82,
                  0x9a6700, 0x7a5200, 0xffffff, 0xf1deaa, 0x1f6f3a, 0xb3261e, 0x1f8a3c]),
    // black and white, softly (Arthur, 15 December 2026): dark grey and very light grey, never pure black nor pure white
    ("mono", [0x2a2a2b, 0x202021, 0x222223, 0x303031, 0x3a3a3c, 0x4a4a4c, 0x6e6e70, 0x414143, 0xe8e8e6, 0xb4b4b3, 0x7c7c7d,
              0xd8d8d5, 0xeeeeeb, 0x242425, 0x515154, 0xb5c9ba, 0xdfaeab, 0x8fb89a]),
    ("ocean", [0x0f1b2b, 0x0a1420, 0x0a1420, 0x14233a, 0x1d3050, 0x2a4268, 0x4f6d96, 0x25395a, 0xeef3fa, 0xa9b9d0, 0x6a7c96,
               0x4fa8ff, 0x7bc0ff, 0x08121f, 0x1f4570, 0x8fd6a6, 0xf2a29f, 0x45c58a]),
    ("forest", [0x17211b, 0x0f1712, 0x0f1712, 0x1c2a22, 0x263a2e, 0x33503f, 0x5e7d68, 0x2d4234, 0xf1f6f2, 0xaec4b5, 0x6f8577,
                0xc9d65a, 0xdfe987, 0x121a0f, 0x3f5a2c, 0x9bd7a8, 0xf0a7a2, 0x5ed07a]),
    ("lava", [0x1d1513, 0x140e0d, 0x140e0d, 0x241a17, 0x33231f, 0x47302a, 0x7a5a50, 0x3a2a25, 0xf7efec, 0xc8b3ac, 0x85706a,
              0xff6a1a, 0xff8c4a, 0x1a0d06, 0x5a2416, 0x9fd3a3, 0xff9a8f, 0x56c26f]),
    ("polar", [0xeef3f7, 0xdde7ef, 0xffffff, 0xe4ecf2, 0xd3dfe9, 0xc3d3e0, 0x7d8fa0, 0xc2cfdb, 0x14202b, 0x4a5a69, 0x8593a0,
               0x1d5fa8, 0x164b86, 0xffffff, 0xcfe2f7, 0x1d6b3c, 0xb42318, 0x1f8a4a]),
    ("psyka", [0x1a1029, 0x120a1e, 0x120a1e, 0x221536, 0x301d4b, 0x432966, 0x7a5ca3, 0x34224f, 0xf6f0ff, 0xc3b3dc, 0x7f6e99,
               0xff4fd8, 0xff86e5, 0x1a0617, 0x4a2a7a, 0x8ff0c0, 0xff9fb0, 0x3de0a0]),
    ("phosphor", [0x0b120c, 0x070c08, 0x070c08, 0x0f1a11, 0x16261a, 0x213a27, 0x3f7a4c, 0x1c3122, 0xc8ffd2, 0x86c895, 0x4f7a59,
                  0x39ff6a, 0x7dff9b, 0x031006, 0x1d4a28, 0x9cffb3, 0xff9a8a, 0x39ff6a]),
    ("neon", [0x12122a, 0x0b0b1e, 0x0b0b1e, 0x18183a, 0x22224f, 0x31316b, 0x6a6ab0, 0x2a2a55, 0xf2f2ff, 0xb5b5e0, 0x75759e,
              0x00e5ff, 0x6ff0ff, 0x06101f, 0x3a2470, 0x8fe8b8, 0xff8fb0, 0x3ee09a]),
];

/// `foreground` blended over `base`, `visibility` 0 to 1 (themes.mix: each channel rounded).
pub fn mix(base: Rgb, foreground: Rgb, visibility: f32) -> Rgb {
    let channel = |colour: Rgb, shift: u32| ((colour >> shift) & 0xff) as f32;
    let blend = |shift| ((channel(base, shift) * (1.0 - visibility) + channel(foreground, shift) * visibility).round() as u32) << shift;
    blend(16) | blend(8) | blend(0)
}

/// The presets' names, in the order of the list in Options.
pub fn names() -> impl Iterator<Item = &'static str> {
    PRESETS.iter().map(|(name, _)| *name)
}

impl Palette {
    pub fn named(name: &str) -> Palette {
        let name = today(name);
        let (name, colours) = *PRESETS.iter().find(|(preset, _)| *preset == name).unwrap_or(&PRESETS[0]);
        let [background, header, field, panel, button, hover, border, subtle_border, text, muted, disabled, gold, gold_hover,
             gold_text, selected, success, error, green] = colours;
        Palette {
            background, header, field, panel, button, hover, border, subtle_border, text, muted, disabled, gold, gold_hover,
            gold_text, selected, success, error, green,
            card: mix(panel, button, 0.2),
            card2: mix(panel, button, 0.8),
            odd_row: mix(field, background, 0.5),
            // the default look keeps its literals; the others blend the status colour faintly into the field
            tint_new: if name == DEFAULT { 0x382e1d } else { mix(field, gold_hover, 0.15) },
            tint_bad: if name == DEFAULT { 0x332724 } else { mix(field, error, 0.15) },
            tint_covered: if name == DEFAULT { 0x202b23 } else { mix(field, success, 0.15) },
            default_look: name == DEFAULT,
        }
    }

    /// The contrast of two colours (WCAG 2.x), 1 to 21.
    pub fn contrast(first: Rgb, second: Rgb) -> f32 {
        fn luminance(colour: Rgb) -> f32 {
            let part = |shift: u32| {
                let value = ((colour >> shift) & 0xff) as f32 / 255.0;
                if value <= 0.03928 { value / 12.92 } else { ((value + 0.055) / 1.055).powf(2.4) }
            };
            0.2126 * part(16) + 0.7152 * part(8) + 0.0722 * part(0)
        }
        let (a, b) = (luminance(first), luminance(second));
        (a.max(b) + 0.05) / (a.min(b) + 0.05)
    }
}

/// The wordmark's pixel letters (branding.GLYPHS): each row a string of cells.
const LETTERS: &[(char, &[&str])] = &[
    ('R', &["11110", "11011", "11011", "11110", "11100", "11010", "11011"]),
    ('e', &["00000", "00000", "01110", "11011", "11111", "11000", "01111"]),
    ('t', &["0110", "0110", "1111", "0110", "0110", "0110", "0011"]),
    ('r', &["0000", "0000", "1101", "1111", "1100", "1100", "1100"]),
    ('o', &["00000", "00000", "01110", "11011", "11011", "11011", "01110"]),
    ('-', &["0000", "0000", "0000", "1111", "1111", "0000", "0000"]),
    ('c', &["00000", "00000", "01111", "11000", "11000", "11000", "01111"]),
    ('m', &["0000000", "0000000", "1111110", "1101101", "1101101", "1101101", "1101101"]),
    ('p', &["00000", "00000", "11110", "11011", "11011", "11110", "11000", "11000"]),
];

/// The wordmark's cells as (column, row, hyphen) in cell units from its top left corner, and its width in cells.
pub fn wordmark() -> (Vec<(i32, i32, bool)>, i32) {
    let mut cells = Vec::new();
    let mut x = 0;
    for character in "Retro-Recomp".chars() {
        let rows = LETTERS.iter().find(|(letter, _)| *letter == character).map(|(_, rows)| *rows).unwrap_or(&[]);
        for (row, line) in rows.iter().enumerate() {
            for (column, pixel) in line.bytes().enumerate() {
                if pixel == b'1' {
                    cells.push((x + column as i32, row as i32, character == '-'));
                }
            }
        }
        x += rows.first().map_or(0, |line| line.len() as i32) + 1;
    }
    (cells, x - 1)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn derived_shades_match_the_default_look() {
        // themes.palette_of('retro'): the grey literals the default look always used.
        let palette = Palette::named("retro");
        assert_eq!(palette.card, 0x2b2b2b);
        assert_eq!(palette.card2, 0x323232);
        assert_eq!(palette.odd_row, 0x1e1e1e);
        assert_eq!(Palette::named("unknown").gold, 0xd4a737);
    }

    #[test]
    fn a_random_theme_is_never_the_last_one() {
        let all = names().count() as u64;
        let mut seen: Vec<&str> = (0..all - 1).map(|seed| random("ocean", seed)).collect();
        assert!(!seen.contains(&"ocean"));
        seen.sort();
        seen.dedup();
        assert_eq!(seen.len() as u64, all - 1, "every other one can come");
        assert!((0..all).all(|seed| random("contrast", seed) != "mono"), "the old name is today's theme");
    }

    #[test]
    fn the_old_high_contrast_is_the_soft_black_and_white() {
        assert_eq!(Palette::named("contrast").gold, Palette::named("mono").gold);
        let palette = Palette::named("mono");
        for colour in [palette.background, palette.field, palette.header, palette.text, palette.gold] {
            assert!(colour != 0 && colour != 0xffffff, "never pure: {colour:06x}");
        }
    }

    #[test]
    fn every_preset_reads() {
        for (name, _) in PRESETS {
            let palette = Palette::named(name);
            assert!(Palette::contrast(palette.text, palette.background) >= 4.5, "{name}");
            assert!(Palette::contrast(palette.text, palette.field) >= 4.5, "{name}");
        }
    }
}
