//! Text: the bundled faces (the interface subsets RetroRecomp-UI-JP and -SC, and RetroRecomp-Mono for the log), the same on
//! every system, rasterised by fontdue and kept in a glyph cache. Measuring, wrapping at a width and eliding with « … ».

use crate::gfx::Canvas;
use crate::theme::Rgb;
use crate::kern::Kerning;
use fontdue::{Font, FontSettings};
use std::collections::HashMap;
use std::path::Path;

#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Face {
    Ui,
    Mono,
}

#[derive(Clone, Copy, Debug)]
pub struct Style {
    pub face: Face,
    pub px: f32,
    pub bold: bool,
}

impl Style {
    pub fn ui(px: f32) -> Style {
        Style { face: Face::Ui, px, bold: false }
    }
    pub fn bold(px: f32) -> Style {
        Style { face: Face::Ui, px, bold: true }
    }
    pub fn mono(px: f32) -> Style {
        Style { face: Face::Mono, px, bold: false }
    }
}

struct Glyph {
    left: i32,
    top: i32, // from the baseline up to the bitmap's top
    width: usize,
    height: usize,
    advance: f32,
    bitmap: Vec<u8>,
}

pub struct Text {
    fonts: Vec<Font>,           // 0: the interface face of the language, 1: the other CJK subset, 2: mono
    kerning: Vec<Option<Kerning>>,
    cache: HashMap<(u8, u16, u32, bool), Glyph>,
    chosen: HashMap<(Face, char), (u8, u16)>,
}

const UI: u8 = 0;
const OTHER: u8 = 1;
const MONO: u8 = 2;

/// How much a bold glyph is thickened, in pixels: FreeType's synthetic bold (FT_GlyphSlot_Embolden), em / 24, which is
/// what fontconfig gave the Tk window from the same Regular-only subsets.
fn bold_strength(px: f32) -> f32 {
    px / 24.0
}

/// `bitmap` thickened `strength` pixels to the right: each pixel the strongest of those up to `strength` to its left, the
/// fractional part weighted. Returns the new width.
fn embolden(bitmap: &[u8], width: usize, height: usize, strength: f32) -> (Vec<u8>, usize) {
    let whole = strength.floor() as usize;
    let part = strength - whole as f32;
    let extra = strength.ceil() as usize;
    let out_width = width + extra;
    let mut out = vec![0u8; out_width * height];
    for row in 0..height {
        let source = &bitmap[row * width..(row + 1) * width];
        let at = |x: isize| if x >= 0 && (x as usize) < width { source[x as usize] } else { 0 };
        for x in 0..out_width as isize {
            let mut value = (0..=whole as isize).map(|back| at(x - back)).max().unwrap_or(0);
            if part > 0.0 {
                value = value.max((at(x - whole as isize - 1) as f32 * part).round() as u8);
            }
            out[row * out_width + x as usize] = value;
        }
    }
    (out, out_width)
}

impl Text {
    /// The faces from the assets folder; Chinese takes the SC subset first, every other language the JP one.
    pub fn load(assets: &Path, chinese: bool) -> Result<Text, String> {
        let read = |name: &str| -> Result<(Font, Option<Kerning>), String> {
            let bytes = std::fs::read(assets.join(name)).map_err(|error| format!("{name}: {error}"))?;
            let kerning = Kerning::read(&bytes);
            let font = Font::from_bytes(bytes, FontSettings { scale: 40.0, ..FontSettings::default() }).map_err(|error| format!("{name}: {error}"))?;
            Ok((font, kerning))
        };
        let (first, second) = if chinese { ("RetroRecomp-UI-SC.otf", "RetroRecomp-UI-JP.otf") } else { ("RetroRecomp-UI-JP.otf", "RetroRecomp-UI-SC.otf") };
        let (mut fonts, mut kerning) = (Vec::new(), Vec::new());
        for name in [first, second, "RetroRecomp-Mono.ttf"] {
            let (font, kern) = read(name)?;
            fonts.push(font);
            kerning.push(if name.ends_with("Mono.ttf") { None } else { kern }); // the log's columns stay fixed
        }
        Ok(Text { fonts, kerning, cache: HashMap::new(), chosen: HashMap::new() })
    }

    /// The font and glyph that draw `character` in `face`: its own face first, then the others.
    fn pick(&mut self, face: Face, character: char) -> (u8, u16) {
        if let Some(&found) = self.chosen.get(&(face, character)) {
            return found;
        }
        let order: [u8; 3] = if face == Face::Mono { [MONO, UI, OTHER] } else { [UI, OTHER, MONO] };
        let found = order.iter().find_map(|&font| {
            let index = self.fonts[font as usize].lookup_glyph_index(character);
            (index != 0).then_some((font, index))
        }).unwrap_or((order[0], 0));
        self.chosen.insert((face, character), found);
        found
    }

    fn glyph(&mut self, font: u8, index: u16, style: Style) -> &Glyph {
        let px = style.px;
        let key = (font, index, (px * 8.0).round() as u32, style.bold);
        let fonts = &self.fonts;
        self.cache.entry(key).or_insert_with(|| {
            let (metrics, mut bitmap) = fonts[font as usize].rasterize_indexed(index, px);
            let (mut width, mut advance) = (metrics.width, metrics.advance_width);
            if style.bold {
                let strength = bold_strength(px);
                if width > 0 {
                    (bitmap, width) = embolden(&bitmap, metrics.width, metrics.height, strength);
                }
                advance += strength;
            }
            Glyph { left: metrics.xmin, top: metrics.height as i32 + metrics.ymin, width, height: metrics.height,
                    advance, bitmap }
        })
    }

    /// The pen's move from glyph `left` (None at the start) to `right` in whole pixels: its advance and the pair's kerning
    /// (none across two fonts) rounded together, so a letter pair is spaced the same everywhere and widths add up.
    fn advance(&mut self, left: Option<(u8, u16)>, right: (u8, u16), style: Style) -> i32 {
        let kern = match left {
            Some(left) if left.0 == right.0 => self.kerning[left.0 as usize].as_ref().map_or(0.0, |kerning| kerning.pair(left.1, right.1, style.px)),
            _ => 0.0,
        };
        let Some(left) = left else { return 0 };
        (self.glyph(left.0, left.1, style).advance + kern).round() as i32
    }

    /// The ascent and the line height of `style` (whole pixels).
    pub fn metrics(&self, style: Style) -> (i32, i32) {
        let font = &self.fonts[if style.face == Face::Mono { MONO } else { UI } as usize];
        match font.horizontal_line_metrics(style.px) {
            Some(line) => (line.ascent.ceil() as i32, (line.ascent - line.descent).ceil() as i32 + 1),
            None => (style.px.ceil() as i32, (style.px * 1.3).ceil() as i32),
        }
    }

    pub fn line_height(&self, style: Style) -> i32 {
        self.metrics(style).1
    }

    /// The width `character` adds after `previous`: the advance of `previous` kerned against it was counted as `previous`'s
    /// own width, so the step is `character`'s plain advance corrected by that pair's kerning.
    fn step(&mut self, previous: Option<char>, character: char, style: Style) -> i32 {
        let picked = self.pick(style.face, character);
        let plain = self.glyph(picked.0, picked.1, style).advance.round() as i32;
        match previous {
            Some(previous) => {
                let before = self.pick(style.face, previous);
                let unkerned = self.glyph(before.0, before.1, style).advance.round() as i32;
                plain + self.advance(Some(before), picked, style) - unkerned
            }
            None => plain,
        }
    }

    /// The width of `text` set after `previous`: widths add up exactly, `width(a + b) == width(a) + after(last of a, b)`.
    fn after(&mut self, previous: Option<char>, text: &str, style: Style) -> i32 {
        let mut previous = previous;
        let mut width = 0;
        for character in text.chars() {
            width += self.step(previous, character, style);
            previous = Some(character);
        }
        width
    }

    pub fn width(&mut self, text: &str, style: Style) -> i32 {
        self.after(None, text, style)
    }

    /// Draw one line with its top at `y`; returns the width drawn.
    pub fn draw(&mut self, canvas: &mut Canvas, text: &str, x: i32, y: i32, style: Style, colour: Rgb) -> i32 {
        let (ascent, _) = self.metrics(style);
        let baseline = y + ascent;
        let mut pen = x;
        let mut previous: Option<(u8, u16)> = None;
        for character in text.chars() {
            let picked = self.pick(style.face, character);
            pen += self.advance(previous, picked, style);
            previous = Some(picked);
            let glyph = self.glyph(picked.0, picked.1, style);
            if glyph.width > 0 {
                canvas.mask(&glyph.bitmap, glyph.width, glyph.height, pen + glyph.left, baseline - glyph.top, colour);
            }
        }
        if let Some(last) = previous {
            pen += self.glyph(last.0, last.1, style).advance.round() as i32;
        }
        pen - x
    }

    /// `text` cut to `room` px with « … » when it does not fit.
    pub fn elide(&mut self, text: &str, room: i32, style: Style) -> String {
        if self.width(text, style) <= room {
            return text.to_string();
        }
        let mut result = String::new();
        let (mut width, mut last) = (0, None);
        for character in text.chars() {
            let next = width + self.step(last, character, style);
            if next + self.after(Some(character), "…", style) > room {
                break;
            }
            (width, last) = (next, Some(character));
            result.push(character);
        }
        loop {
            result.truncate(result.trim_end().len());
            let elided = format!("{result}…");
            if result.is_empty() || self.width(&elided, style) <= room {
                return elided;
            }
            result.pop();
        }
    }

    /// The lines of `text` wrapped at `room` px: at spaces, or between any two characters of a script without spaces (CJK)
    /// or of a word longer than the line. Line breaks in the text are kept.
    pub fn wrap(&mut self, text: &str, room: i32, style: Style) -> Vec<String> {
        let mut lines = Vec::new();
        for paragraph in text.split('\n') {
            let mut line = String::new();
            let mut width = 0;
            for word in split_words(paragraph) {
                let joined = width + self.after(line.chars().last(), word, style);
                if joined <= room || line.is_empty() && self.width(word, style) <= room {
                    line.push_str(word);
                    width = joined;
                    continue;
                }
                if !line.trim().is_empty() {
                    lines.push(line.trim_end().to_string());
                }
                line = String::new();
                let word = word.trim_start();
                width = self.width(word, style);
                if width <= room {
                    line.push_str(word);
                    continue;
                }
                width = 0;
                for character in word.chars() {     // a word longer than the line: cut where it overflows
                    let step = self.step(line.chars().last(), character, style);
                    if width + step > room && !line.is_empty() {
                        lines.push(std::mem::take(&mut line));
                        width = self.width(&character.to_string(), style);
                    } else {
                        width += step;
                    }
                    line.push(character);
                }
            }
            lines.push(line.trim_end().to_string());
        }
        lines
    }
}

/// Words with their leading spaces; each CJK character is a word of its own.
fn split_words(text: &str) -> Vec<&str> {
    let mut words = Vec::new();
    let mut start = 0;
    let mut in_space = true;
    for (at, character) in text.char_indices() {
        let wide = is_wide(character);
        if wide {
            if at > start {
                words.push(&text[start..at]);
            }
            words.push(&text[at..at + character.len_utf8()]);
            start = at + character.len_utf8();
            in_space = true;
            continue;
        }
        if character == ' ' && !in_space && at > start {
            words.push(&text[start..at]);
            start = at;
        }
        in_space = character == ' ';
    }
    if start < text.len() {
        words.push(&text[start..]);
    }
    words
}

fn is_wide(character: char) -> bool {
    matches!(character as u32, 0x2E80..=0x9FFF | 0xAC00..=0xD7AF | 0xF900..=0xFAFF | 0xFF00..=0xFFEF)
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn words_keep_their_spaces_and_cjk_splits_per_character() {
        assert_eq!(split_words("Add ROMs, then"), vec!["Add", " ROMs,", " then"]);
        assert_eq!(split_words("添加ROM"), vec!["添", "加", "ROM"]);
    }

    fn assets() -> std::path::PathBuf {
        Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets")
    }

    #[test]
    fn the_interface_faces_kern_from_gpos_and_widths_add_up() {
        let mut text = Text::load(&assets(), false).unwrap();
        let style = Style::ui(40.0);
        let (t, o) = (text.width("T", style), text.width("o", style));
        assert!(text.width("To", style) < t + o, "GPOS kerning applies to « To »");
        assert_eq!(text.width("Wonder Boy", style), text.width("Wonder", style) + text.after(Some('r'), " Boy", style));
        let mono = Style::mono(24.0);
        assert_eq!(text.width("AV", mono), text.width("A", mono) + text.width("V", mono), "the log stays fixed-width");
        assert!(text.width("Convert all", Style::bold(16.0)) > text.width("Convert all", Style::ui(16.0)));
    }

    #[test]
    fn emboldening_thickens_to_the_right() {
        let (bitmap, width) = embolden(&[0, 255, 0], 3, 1, 1.5);
        assert_eq!(width, 5);
        assert_eq!(bitmap, vec![0, 255, 255, 128, 0]);
    }

    #[test]
    fn wrapping_never_exceeds_the_room() {
        let mut text = Text::load(&assets(), false).unwrap();
        let style = Style::ui(12.0);
        let sentence = "Games of each console share settings in datas beside their executables. Überlänge_ohne_Leerzeichen_123456789";
        for room in [60, 100, 150, 400] {
            for line in text.wrap(sentence, room, style) {
                assert!(text.width(&line, style) <= room || line.chars().count() == 1, "{room} {line}");
            }
        }
        assert!(text.elide(sentence, 80, style).ends_with('…'));
        let elided = text.elide(sentence, 80, style);
        assert!(text.width(&elided, style) <= 80);
        assert!(text.width("日本語", style) > 0);
    }
}
