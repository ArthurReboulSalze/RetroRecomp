//! Text: the bundled faces (the interface subsets RetroRecomp-UI-JP and -SC, and RetroRecomp-Mono for the log), the same on
//! every system, rasterised by fontdue and kept in a glyph cache. Measuring, wrapping at a width and eliding with « … ».
//! A character none of them has (a player's pseudonym may use any script) is drawn from the system's own faces, loaded one
//! at a time when first needed; with none that has it, as « ? », never as nothing.

use crate::gfx::Canvas;
use crate::theme::Rgb;
use crate::kern::Kerning;
use fontdue::{Font, FontSettings};
use std::collections::HashMap;
use std::path::{Path, PathBuf};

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
    /// A bold of whole pixels, for the sizes « Moderne » writes at: the usual one adds half a pixel there, a grey ghost beside each letter.
    pub heavy: bool,
}

impl Style {
    pub fn ui(px: f32) -> Style {
        Style { face: Face::Ui, px, bold: false, heavy: false }
    }
    pub fn bold(px: f32) -> Style {
        Style { face: Face::Ui, px, bold: true, heavy: false }
    }
    pub fn heavy(px: f32) -> Style {
        Style { heavy: true, ..Style::bold(px) }
    }
    pub fn mono(px: f32) -> Style {
        Style { face: Face::Mono, px, bold: false, heavy: false }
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
    fonts: Vec<Font>,           // 0: the interface face of the language, 1: the other CJK subset, 2: mono, then the system's
    kerning: Vec<Option<Kerning>>,
    cache: HashMap<(u8, u16, u32, bool, bool), Glyph>,
    chosen: HashMap<(Face, char), (u8, u16)>,
    /// The system faces still to try, in order, for a character the bundled ones lack.
    fallbacks: Vec<PathBuf>,
}

const UI: u8 = 0;
const OTHER: u8 = 1;
const MONO: u8 = 2;
const BUNDLED: usize = 3;

/// The system's faces that cover more scripts than the bundled subsets (Latin extended, Greek, Cyrillic, Armenian, Hebrew,
/// Arabic, symbols, Hangul...), most complete first; the ones a system lacks are skipped.
fn system_faces() -> Vec<PathBuf> {
    let mut paths: Vec<PathBuf> = Vec::new();
    if cfg!(windows) {
        let windows = std::env::var_os("WINDIR").map(PathBuf::from).unwrap_or_else(|| PathBuf::from("C:\\Windows"));
        for name in ["segoeui.ttf", "arial.ttf", "tahoma.ttf", "seguisym.ttf", "malgun.ttf", "msyh.ttc"] {
            paths.push(windows.join("Fonts").join(name));
        }
    } else if cfg!(target_os = "macos") {
        for name in ["/System/Library/Fonts/Supplemental/Arial Unicode.ttf", "/System/Library/Fonts/Supplemental/Arial.ttf",
                     "/Library/Fonts/Arial Unicode.ttf", "/System/Library/Fonts/Helvetica.ttc"] {
            paths.push(PathBuf::from(name));
        }
    } else {
        for name in ["/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", "/usr/share/fonts/dejavu/DejaVuSans.ttf",
                     "/usr/share/fonts/TTF/DejaVuSans.ttf", "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
                     "/usr/share/fonts/noto/NotoSans-Regular.ttf", "/usr/share/fonts/truetype/freefont/FreeSans.ttf",
                     "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf", "/usr/share/fonts/liberation/LiberationSans-Regular.ttf"] {
            paths.push(PathBuf::from(name));
        }
    }
    paths
}

/// Characters that are drawn as nothing on purpose (joiners, variation selectors, the byte order mark).
fn invisible(character: char) -> bool {
    character.is_control() || character.is_whitespace()
        || matches!(character as u32, 0x200B..=0x200F | 0x2060..=0x2064 | 0xFE00..=0xFE0F | 0xFEFF)
}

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

/// What separates the folders of `path`: a Linux path may hold a backslash in a name, Windows takes both.
fn separator(path: &str) -> impl Fn(char) -> bool + Copy + use<> {
    let linux = path.starts_with('/');
    move |character| character == '/' || character == '\\' && !linux
}

/// A path's folder, with its last separator, and the name of its file.
pub fn split_path(path: &str) -> (&str, &str) {
    let separator = separator(path);
    path.split_at(path.trim_end_matches(separator).rfind(separator).map_or(0, |at| at + 1))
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
        let mut fallbacks = system_faces();
        fallbacks.reverse();      // popped from the end: the first listed is tried first
        Ok(Text { fonts, kerning, cache: HashMap::new(), chosen: HashMap::new(), fallbacks })
    }

    /// The next system face that reads, added after the others; false when none is left.
    fn load_next_fallback(&mut self) -> bool {
        while let Some(path) = self.fallbacks.pop() {
            let Ok(bytes) = std::fs::read(&path) else { continue };
            let Ok(font) = Font::from_bytes(bytes, FontSettings { scale: 40.0, ..FontSettings::default() }) else { continue };
            self.fonts.push(font);
            self.kerning.push(None);
            return true;
        }
        false
    }

    /// The font and glyph that draw `character` in `face`: its own face first, then the others.
    fn pick(&mut self, face: Face, character: char) -> (u8, u16) {
        // the interface's faces have no no-break space: the plain one, not the fixed-width face's wide one
        let character = if character == '\u{a0}' { ' ' } else { character };
        if let Some(&found) = self.chosen.get(&(face, character)) {
            return found;
        }
        let order: [u8; 3] = if face == Face::Mono { [MONO, UI, OTHER] } else { [UI, OTHER, MONO] };
        let has = |fonts: &Vec<Font>, font: u8, character: char| {
            let index = fonts[font as usize].lookup_glyph_index(character);
            (index != 0).then_some((font, index))
        };
        let mut found = order.iter().find_map(|&font| has(&self.fonts, font, character));
        if found.is_none() && !invisible(character) {
            // the system's faces already loaded, then the next ones one by one until one has it
            found = (BUNDLED as u8..self.fonts.len() as u8).find_map(|font| has(&self.fonts, font, character));
            while found.is_none() && self.load_next_fallback() {
                let last = (self.fonts.len() - 1) as u8;
                found = has(&self.fonts, last, character);
            }
            if found.is_none() {
                found = has(&self.fonts, order[0], '?');      // no face has it: a « ? », never nothing
            }
        }
        let found = found.unwrap_or((order[0], 0));
        self.chosen.insert((face, character), found);
        found
    }

    fn glyph(&mut self, font: u8, index: u16, style: Style) -> &Glyph {
        let px = style.px;
        let key = (font, index, (px * 8.0).round() as u32, style.bold, style.heavy);
        let fonts = &self.fonts;
        self.cache.entry(key).or_insert_with(|| {
            let (metrics, mut bitmap) = fonts[font as usize].rasterize_indexed(index, px);
            let (mut width, mut advance) = (metrics.width, metrics.advance_width);
            if style.bold {
                let strength = if style.heavy { (px / 14.0).round().max(1.0) } else { bold_strength(px) };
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

    /// A folder cut from the disk's side when it is wider than `room`, at whole folders (« …\SNES\Europe »); empty when not even its last
    /// one fits (Arthur, 23 December 2026).
    pub fn elide_folder(&mut self, folder: &str, room: i32, style: Style) -> String {
        if self.width(folder, style) <= room {
            return folder.to_string();
        }
        let separator = separator(folder);
        let root = folder.len() - folder.trim_start_matches(separator).len();       // « \\nas », « / »: no folder before it
        let last = folder.trim_end_matches(separator).len();
        folder.char_indices().filter(|&(at, character)| at >= root && at < last && separator(character))
            .map(|(at, _)| format!("…{}", &folder[at..])).find(|shown| self.width(shown, style) <= room).unwrap_or_default()
    }

    /// A file name wider than `room` cut in its middle: its end says which version of the game it is, so its last brackets and the
    /// extension (« (Europe) (Rev A).nes ») stay whole, as many as leave the start a third of the room; without any, the two sides share it.
    pub fn elide_name(&mut self, name: &str, room: i32, style: Style) -> String {
        if self.width(name, style) <= room {
            return name.to_string();
        }
        let dots = self.width("…", style);
        let mark = |character: char| ('\u{300}'..='\u{36f}').contains(&character);
        let brackets = name.match_indices(['(', '[']).filter(|&(at, _)| at > 0).map(|(at, _)| &name[at..])
            .find(|tail| self.width(tail, style) + dots <= room * 2 / 3);
        let end = brackets.unwrap_or_else(|| {
            let half = (room - dots) / 2;
            name.char_indices().map(|(at, _)| &name[at..]).find(|end| self.width(end, style) <= half).unwrap_or("").trim_start_matches(mark)
        });
        let starts: Vec<usize> = name.char_indices().map(|(at, _)| at).filter(|at| *at + end.len() < name.len()).collect();
        for at in starts.into_iter().rev() {
            if name[at..].starts_with(mark) {
                continue;               // never a letter without its accent
            }
            let shown = format!("{}…{end}", name[..at].trim_end());
            if self.width(&shown, style) <= room {
                return shown;
            }
        }
        "…".into()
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
                // a full stop or a closing bracket never begins a line: what it closes comes down with it
                let closed = if word.chars().next().is_some_and(ends_only) { split_words(&line).last().map_or(0, |last| last.len()) } else { 0 };
                let carried = if closed < line.len() { line.split_off(line.len() - closed) } else { String::new() };
                if !line.trim().is_empty() {
                    lines.push(line.trim_end().to_string());
                }
                line = String::new();
                let word = &format!("{}{word}", carried.trim_start());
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

/// Punctuation of the scripts without spaces that cannot begin a line.
fn ends_only(character: char) -> bool {
    // (the small kana too: « スマートフ / ォン » read as a fault)
    "。、，．：；！？）］｝」』】》〉・ー…ァィゥェォッャュョヮヵヶぁぃぅぇぉっゃゅょゎ".contains(character)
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
    fn a_folder_is_cut_from_the_disks_side_and_a_file_name_in_its_middle() {
        let mut text = Text::load(&assets(), false).unwrap();
        let style = Style::ui(12.0);
        let mut cut = |whole: &str, as_wide_as: &str, folder: bool| {
            let room = text.width(as_wide_as, style);
            let shown = if folder { text.elide_folder(whole, room, style) } else { text.elide_name(whole, room, style) };
            assert!(text.width(&shown, style) <= room, "{shown}");
            shown
        };
        let mut folder = |whole: &str, as_wide_as: &str| cut(whole, as_wide_as, true);
        let windows = r"D:\ROMs\Nintendo\SNES\Europe";
        assert_eq!(folder(windows, windows), windows, "it fits: whole");
        assert_eq!(folder(windows, r"…tendo\SNES\Europe"), r"…\SNES\Europe", "never half a folder");
        assert_eq!(folder(windows, r"…\Europe"), r"…\Europe");
        assert_eq!(folder(windows, "…rope"), "", "not even the last one");
        assert_eq!(folder(r"D:\ROMs\SNES\", r"…\SNES\"), r"…\SNES\", "with the separator before the file name");
        assert_eq!(folder(r"\\nas\roms\Mega Drive", r"…s\roms\Mega Drive"), r"…\roms\Mega Drive", "a network folder");
        assert_eq!(folder(r"/home/player/roms/a\b", r"…r/roms/a\b"), r"…/roms/a\b");
        assert_eq!(folder(r"/home/player/roms/a\b", r"…s/a\b"), r"…/a\b", "a backslash in a Linux name is a letter");
        let mut name = |whole: &str, as_wide_as: &str| cut(whole, as_wide_as, false);
        let zelda = "Legend of Zelda, The - A Link to the Past (Europe) (Rev A).sfc";
        assert_eq!(name(zelda, zelda), zelda);
        let shown = name(zelda, "Legend of Zelda, The… (Europe) (Rev A).sfc");
        assert!(shown.starts_with("Legend of Zelda, T") && shown.ends_with("…(Europe) (Rev A).sfc"), "{shown}");
        let shown = name(zelda, "Legend of Z…(Rev A).sfc");
        assert!(shown.starts_with("Leg") && shown.ends_with("…(Rev A).sfc"), "the last brackets, whole: {shown}");
        let shown = name("TheSecretOfMonkeyIsland_v1.2_0899.lha", "TheSecretOfMonkeyI….lha");
        assert!(shown.starts_with("TheSecret") && shown.contains('…') && shown.ends_with("_0899.lha"), "no bracket: both sides: {shown}");
        let shown = name("ゼルダの伝説 神々のトライフォース.zip", "ゼルダの伝説….zip");
        assert!(shown.starts_with("ゼル") && shown.contains('…') && shown.ends_with(".zip"), "{shown}");
        assert_eq!(name(zelda, "…"), "…", "no room at all");
        assert_eq!(name("", ""), "");
    }

    #[test]
    fn a_path_is_a_folder_and_a_file() {
        assert_eq!(split_path(r"D:\ROMs\SNES\a.sfc"), (r"D:\ROMs\SNES\", "a.sfc"));
        assert_eq!(split_path(r"\\nas\roms\a.md"), (r"\\nas\roms\", "a.md"));
        assert_eq!(split_path(r"/roms/a\b.md"), ("/roms/", r"a\b.md"));
        assert_eq!(split_path("D:/ROMs/a.md"), ("D:/ROMs/", "a.md"));
        assert_eq!(split_path("/roms/Monkey Island/"), ("/roms/", "Monkey Island/"), "a game given as a folder");
        assert_eq!(split_path("a.md"), ("", "a.md"));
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
    fn a_character_no_bundled_face_has_is_still_drawn() {
        // A pseudonym may use any script: « ΔƦԵɧƯԄ » is in none of the bundled subsets (Arthur's account, 9 Dec 2026), and was
        // drawn as nothing. A system face draws it, or at least a « ? » each.
        let mut text = Text::load(&assets(), false).unwrap();
        let style = Style::bold(16.0);
        let name = "ΔƦԵɧƯԄ";
        assert!(name.chars().all(|c| text.fonts[..BUNDLED].iter().all(|font| font.lookup_glyph_index(c) == 0)), "bundled faces lack them");
        assert!(text.width(name, style) >= 6 * text.width("?", style) / 2, "a width of its own: {}", text.width(name, style));
        let mut pixels = vec![0u32; 200 * 40];
        text.draw(&mut Canvas::new(&mut pixels, 200, 40), name, 4, 4, style, 0xffffff);
        let changed = pixels.iter().filter(|pixel| **pixel != 0).count();
        assert!(changed > 60, "something is drawn for it: {changed} pixels");
        // a space is still a space: it never becomes a « ? »
        assert_ne!(text.pick(Face::Ui, ' '), text.pick(Face::Ui, '?'));
        assert_eq!(text.width("48\u{a0}210", style), text.width("48 210", style), "a no-break space is as wide as a space");
    }

    #[test]
    fn a_name_typed_in_any_script_is_drawn_and_cut_without_a_crash() {
        // « Rename » (game_names.py) takes what the player types: an emoji, Korean, a joiner sequence. Drawn by a system face
        // or as « ? », and cut at a character, never inside one.
        let mut text = Text::load(&assets(), false).unwrap();
        let style = Style::ui(16.0);
        let name = "내 게임 🎮👨\u{200d}👩\u{200d}👧 Turtles";
        assert!(text.width(name, style) > 0);
        for room in [0, 8, 30, 90] {
            let cut = text.elide(name, room, style);
            assert!(name.starts_with(cut.trim_end_matches('…')), "cut on a character: {cut:?}");
        }
        let mut pixels = vec![0u32; 400 * 40];
        text.draw(&mut Canvas::new(&mut pixels, 400, 40), name, 4, 4, style, 0xffffff);
        assert!(pixels.iter().any(|pixel| *pixel != 0));
    }

    #[test]
    fn emboldening_thickens_to_the_right() {
        let (bitmap, width) = embolden(&[0, 255, 0], 3, 1, 1.5);
        assert_eq!(width, 5);
        assert_eq!(bitmap, vec![0, 255, 255, 128, 0]);
    }

    #[test]
    fn a_full_stop_never_begins_a_line_in_japanese_or_chinese() {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let style = Style::ui(12.0);
        let words = "同一主机的游戏共享设置。ルームを作るか、参加コードで参加します。Retro-Recomp。";
        for room in 20..260 {
            let lines = text.wrap(words, room, style);
            assert_eq!(lines.concat().replace(' ', ""), words.replace(' ', ""), "nothing is lost at {room}");
            if room > 100 {          // room for its longest word and the stop after it
                assert!(lines.iter().all(|line| !line.starts_with(['。', '、'])), "{room}: {lines:?}");
                assert!(lines.iter().all(|line| text.width(line, style) <= room), "{room}: {lines:?}");
            }
        }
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
