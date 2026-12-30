//! The pieces of a form: a one-line text field that can be edited (cursor, selection, the text scrolled to keep the cursor in
//! view, hidden characters for a secret), and the drawings of a check box, the « i » of a note and a number field's arrows.
//! What a key does to a field is here; which field has the keys, and what its text means, is the page's (options.rs).

use crate::gfx::Rect;
use crate::modern::{kit, pictures::Thin};
use crate::paint::{Paint, State};
use crate::text::{Style, Text};
use crate::theme::Rgb;
use winit::keyboard::{Key, NamedKey};

/// The field that has the keys: its value's key, the cursor and the selection's other end (byte offsets on character
/// boundaries), and how far its text is scrolled left (px).
#[derive(Clone, Debug)]
pub struct Editing {
    pub key: String,
    pub cursor: usize,
    pub anchor: usize,
    pub scroll: i32,
}

/// What a key asks of the page, beyond changing the text.
pub enum Edit {
    Nothing,
    Changed,
    Moved,
    Done,
    Next(bool),
    Paste,
    Copy(String),
}

fn previous(text: &str, at: usize) -> usize {
    text[..at].char_indices().next_back().map_or(0, |(index, _)| index)
}

fn next(text: &str, at: usize) -> usize {
    text[at..].chars().next().map_or(at, |character| at + character.len_utf8())
}

/// The start of the word before `at` (Ctrl+Left, Ctrl+Backspace).
fn word_back(text: &str, at: usize) -> usize {
    let mut index = at;
    while index > 0 && text[..index].ends_with(|c: char| c.is_whitespace() || "/\\._-".contains(c)) {
        index = previous(text, index);
    }
    while index > 0 && !text[..index].ends_with(|c: char| c.is_whitespace() || "/\\._-".contains(c)) {
        index = previous(text, index);
    }
    index
}

fn word_forward(text: &str, at: usize) -> usize {
    let mut index = at;
    while index < text.len() && !text[index..].starts_with(|c: char| c.is_whitespace() || "/\\._-".contains(c)) {
        index = next(text, index);
    }
    while index < text.len() && text[index..].starts_with(char::is_whitespace) {
        index = next(text, index);
    }
    index.max(next(text, at).min(text.len()))
}

impl Editing {
    pub fn new(key: String, text: &str) -> Editing {
        Editing { key, cursor: text.len(), anchor: 0, scroll: 0 }
    }

    pub fn selection(&self) -> (usize, usize) {
        (self.cursor.min(self.anchor), self.cursor.max(self.anchor))
    }

    fn clamp(&mut self, text: &str) {
        let fix = |at: usize| {
            let mut at = at.min(text.len());
            while !text.is_char_boundary(at) {
                at -= 1;
            }
            at
        };
        self.cursor = fix(self.cursor);
        self.anchor = fix(self.anchor);
    }

    /// Replace the selection with `typed` (characters a field never holds, line breaks and controls, are left out).
    pub fn insert(&mut self, text: &mut String, typed: &str) {
        self.clamp(text);
        let typed: String = typed.chars().filter(|c| !c.is_control()).collect();
        let (start, end) = self.selection();
        text.replace_range(start..end, &typed);
        self.cursor = start + typed.len();
        self.anchor = self.cursor;
    }

    /// A key pressed in the field; `typed` is the text it writes, if any. `control` is Ctrl (or Cmd on a Mac).
    pub fn key(&mut self, text: &mut String, key: &Key, typed: Option<&str>, control: bool, shift: bool, secret: bool) -> Edit {
        self.clamp(text);
        let (start, end) = self.selection();
        let moved = |edit: &mut Editing, to: usize| {
            edit.cursor = to;
            if !shift {
                edit.anchor = to;
            }
            Edit::Moved
        };
        match key {
            Key::Named(NamedKey::Enter) | Key::Named(NamedKey::Escape) => Edit::Done,
            Key::Named(NamedKey::Tab) => Edit::Next(!shift),
            Key::Named(NamedKey::ArrowLeft) => {
                let to = if start != end && !shift { start } else if control { word_back(text, self.cursor) } else { previous(text, self.cursor) };
                moved(self, to)
            }
            Key::Named(NamedKey::ArrowRight) => {
                let to = if start != end && !shift { end } else if control { word_forward(text, self.cursor) } else { next(text, self.cursor) };
                moved(self, to)
            }
            Key::Named(NamedKey::Home) => moved(self, 0),
            Key::Named(NamedKey::End) => moved(self, text.len()),
            Key::Named(NamedKey::Backspace) => {
                if start == end {
                    self.anchor = if control { word_back(text, self.cursor) } else { previous(text, self.cursor) };
                }
                self.insert(text, "");
                Edit::Changed
            }
            Key::Named(NamedKey::Delete) => {
                if start == end {
                    self.anchor = if control { word_forward(text, self.cursor) } else { next(text, self.cursor) };
                }
                self.insert(text, "");
                Edit::Changed
            }
            Key::Character(letter) if control => match letter.to_ascii_lowercase().as_str() {
                "a" => {
                    self.anchor = 0;
                    self.cursor = text.len();
                    Edit::Moved
                }
                "v" => Edit::Paste,
                "c" | "x" if start != end && !secret => {
                    let chosen = text[start..end].to_string();
                    if letter.eq_ignore_ascii_case("x") {
                        self.insert(text, "");
                    }
                    Edit::Copy(chosen)
                }
                _ => Edit::Nothing,
            },
            _ => match typed {
                Some(typed) if !control && !typed.is_empty() && !typed.chars().all(char::is_control) => {
                    self.insert(text, typed);
                    Edit::Changed
                }
                _ => Edit::Nothing,
            },
        }
    }

    /// The cursor nearest to `x` px from the start of the field's text (scroll included).
    pub fn place(&mut self, text: &str, shown: &str, x: i32, measure: &mut Text, style: Style, shift: bool) {
        let target = x + self.scroll;
        let mut best = (0usize, i32::MAX);
        let shown_ends: Vec<usize> = shown.char_indices().map(|(index, _)| index).chain([shown.len()]).collect();
        let real_ends: Vec<usize> = text.char_indices().map(|(index, _)| index).chain([text.len()]).collect();
        for (number, &end) in shown_ends.iter().enumerate() {
            let distance = (measure.width(&shown[..end], style) - target).abs();
            if distance < best.1 {
                best = (number, distance);
            }
        }
        self.cursor = real_ends.get(best.0).copied().unwrap_or(text.len());
        if !shift {
            self.anchor = self.cursor;
        }
    }
}

/// What a field shows: its text, or one dot per character for a secret.
pub fn shown_text(text: &str, secret: bool) -> String {
    if secret { "•".repeat(text.chars().count()) } else { text.to_string() }
}

/// The shown text's byte offset for a real one (a secret's dots are three bytes each).
fn shown_offset(text: &str, at: usize, secret: bool) -> usize {
    if secret { text[..at.min(text.len())].chars().count() * '•'.len_utf8() } else { at }
}

/// Where a field's text starts, from its left edge: what turns a click into a place in it must ask the same.
pub fn field_pad(s: crate::paint::Scale, modern: bool) -> i32 {
    s.px(if modern { 10.0 } else { 6.0 })
}

impl Paint<'_, '_> {
    /// A text field; `editing` when it has the keys (its cursor and selection are drawn, and its scroll follows the cursor).
    pub fn text_field(&mut self, rect: Rect, text: &str, secret: bool, style: Style, state: State, editing: Option<&mut Editing>) {
        let pal = self.pal;
        let focused = editing.is_some();
        let border = if state.disabled { pal.subtle_border } else if focused || state.hover { pal.gold } else { pal.border };
        if self.modern() {
            let t = self.tones();
            let edge = if state.hover && !state.disabled { t.line_strong } else { t.line };
            self.boxed(rect, kit::FIELD, edge, if state.disabled { t.page } else { t.inset });
            if focused {
                self.focus_ring(rect, kit::FIELD);
            }
        } else {
            self.c.round_rect(rect, self.px(3.0), border);
            let inner = rect.inset(1, 1);
            self.c.round_rect(inner, (self.px(3.0) - 1).max(0), if state.disabled { pal.button } else { pal.field });
        }
        let pad = field_pad(self.s, self.modern());
        let room = Rect::new(rect.x + pad, rect.y, rect.w - 2 * pad, rect.h);
        let shown = shown_text(text, secret);
        let line = self.text.line_height(style);
        let y = rect.y + (rect.h - line) / 2;
        let ink = if state.disabled { pal.disabled } else { pal.text };
        let mut scroll = 0;
        let mut marks = None;
        if let Some(edit) = editing {
            edit.clamp(text);
            let caret = self.text.width(&shown[..shown_offset(text, edit.cursor, secret)], style);
            let total = self.text.width(&shown, style);
            // the cursor stays in view, and no room is left empty after the text's end
            if caret - edit.scroll > room.w - 2 {
                edit.scroll = caret - room.w + 2;
            }
            if caret < edit.scroll {
                edit.scroll = caret;
            }
            edit.scroll = edit.scroll.min((total - room.w + 2).max(0)).max(0);
            scroll = edit.scroll;
            let (start, end) = edit.selection();
            let left = self.text.width(&shown[..shown_offset(text, start, secret)], style);
            let right = self.text.width(&shown[..shown_offset(text, end, secret)], style);
            marks = Some((caret, left, right));
        }
        let text_ref = &mut *self.text;
        let pal_selected = pal.selected;
        let gold = pal.gold;
        self.c.clipped(room, |c| {
            if let Some((caret, left, right)) = marks {
                if right > left {
                    c.fill(Rect::new(room.x + left - scroll, y, right - left, line), pal_selected);
                }
                c.fill(Rect::new(room.x + caret - scroll, y, 1.max((style.px / 14.0) as i32), line), gold);
            }
            text_ref.draw(c, &shown, room.x - scroll, y, style, ink);
        });
    }

    /// A slider (Arthur, 17 December 2026, the corners' strength): its two ends drawn as a small picture each (`ends`: a square and
    /// a pill for the corners), a track between them filled in gold up to the knob, the knob at `share` (0 to 1), a ring round it
    /// while it has the keyboard. Where the track runs: slider_track, for the pointer too.
    pub fn slider(&mut self, rect: Rect, share: f32, state: State, focused: bool) {
        let pal = self.pal;
        let (start, end) = slider_track(self.s, rect);
        let middle = rect.y + rect.h / 2;
        let ink = if state.disabled { pal.disabled } else if state.hover || focused { pal.gold } else { pal.border };
        // the ends: a square at the left, a pill at the right, as the corners go
        let mark = self.px(12.0);
        let left = Rect::new(rect.x, middle - mark / 2, mark, mark);
        self.c.frame(left, ink, 1);
        let pill = Rect::new(rect.right() - self.px(18.0), middle - mark / 2, self.px(18.0), mark);
        let kept = self.c.corners;
        self.c.corners = crate::gfx::CORNERS_PILL;      // the pill is a pill whatever the strength chosen
        self.c.round_frame(pill, mark / 2, 1, ink);
        self.c.corners = kept;
        // the track, gold up to the knob
        let thick = self.px(4.0).max(2);
        let knob_x = start + ((end - start) as f32 * share.clamp(0.0, 1.0)).round() as i32;
        let track = Rect::new(start, middle - thick / 2, end - start, thick);
        let (ground, full) = (if state.disabled { pal.button } else { pal.subtle_border }, Rect::new(start, track.y, knob_x - start, thick));
        if self.modern() {
            self.c.round_rect(track, thick / 2, ground);
        } else {
            self.c.fill(track, ground);
        }
        if self.modern() && !state.disabled {
            self.c.round_rect(full, thick / 2, pal.gold);
        } else if !state.disabled {
            self.c.fill(full, pal.gold);
        }
        let radius = self.px(7.0) as f32;
        if focused {
            self.c.ring(knob_x as f32, middle as f32, radius + self.px(3.0) as f32, (self.s.0 * 1.5).max(1.0), pal.gold_hover);
        }
        self.c.disc(knob_x as f32, middle as f32, radius, if state.disabled { pal.disabled } else if state.hover { pal.gold_hover } else { pal.gold });
        self.c.disc(knob_x as f32, middle as f32, radius * 0.45, pal.field);
    }

    /// A check box and its label; returns nothing (the page knows where it is).
    pub fn check_box(&mut self, rect: Rect, label: &str, on: bool, style: Style, state: State) {
        let pal = self.pal;
        let size = self.px(15.0);
        let line = self.text.line_height(style);
        let top = rect.y + (line.max(size) - size) / 2;
        let square = Rect::new(rect.x, top, size, size);
        let border = if state.disabled { pal.subtle_border } else if state.hover { pal.gold } else { pal.border };
        if self.modern() {
            // ticked: the accent whole, the mark in the ink that reads on it
            let t = self.tones();
            let (edge, inside) = match (on, state.disabled) {
                (true, true) => (t.control, t.control),
                (true, false) => { let fill = if state.hover { t.accent_lit } else { t.accent }; (fill, fill) }
                (false, true) => (t.line, t.page),
                (false, false) => (if state.hover { t.accent } else { t.line_strong }, t.inset),
            };
            self.boxed(square, 4.5, edge, inside);
        } else {
            self.c.round_rect(square, self.px(3.0), border);
            self.c.round_rect(square.inset(1, 1), (self.px(3.0) - 1).max(0), if state.disabled { pal.button } else { pal.field });
        }
        if on {
            let ink = if state.disabled { pal.disabled } else if self.modern() { pal.gold_text } else { pal.gold };
            let (x, y, s) = (square.x as f32, square.y as f32, size as f32);
            let width = (self.s.0 * 2.0).max(1.5);
            self.c.line((x + s * 0.24, y + s * 0.52), (x + s * 0.43, y + s * 0.72), width, ink);
            self.c.line((x + s * 0.43, y + s * 0.72), (x + s * 0.78, y + s * 0.30), width, ink);
        }
        let x = square.right() + self.px(7.0);
        let ink = if state.disabled { pal.disabled } else { pal.text };
        let mut y = rect.y + (line.max(size) - line) / 2;
        for piece in self.text.wrap(label, rect.right() - x, style) {
            self.text.draw(self.c, &piece, x, y, style, ink);
            y += line;
        }
    }

    /// The small round « i » of a note (its words show as a hint), drawn rather than typeset (Arthur, 9 Dec 2026: the letter was
    /// tiny and off-centre): a ring a little inside its box, a round dot and a square-ended stem, the whole glyph centred in it.
    pub fn note_mark(&mut self, rect: Rect, hover: bool) {
        let pal = self.pal;
        if self.modern() {
            let side = rect.w.min(rect.h) as f32 / self.s.0 + 1.0;
            return self.thin(Thin::Info, if hover { pal.text } else { pal.muted }, side, rect.centre());
        }
        let ink = if hover { pal.gold } else { pal.muted };
        let size = rect.w.min(rect.h);
        let (cx, cy) = rect.centre();
        let radius = (size as f32 / 2.0 - 1.5).max(4.0);
        self.c.ring(cx as f32, cy as f32, radius, self.s.0.max(1.0), ink);
        // the dot over the stem, as one glyph whose middle is the ring's
        let dot = (radius * 0.2).max(1.3);
        let stem_w = ((radius * 0.27).round() as i32).max(2);
        let (stem_top, stem_bottom) = (cy + (radius * 0.02).round() as i32, cy + (radius * 0.52).round() as i32);
        let dot_y = stem_top as f32 - dot - (radius * 0.2).max(1.5);
        let lift = ((dot_y - dot + stem_bottom as f32) / 2.0 - cy as f32).round() as i32; // how far the glyph sits off the middle
        self.c.disc(cx as f32 + if stem_w % 2 == 0 { 0.0 } else { 0.5 }, dot_y - lift as f32, dot, ink);
        self.c.fill(Rect::new(cx - stem_w / 2, stem_top - lift, stem_w, stem_bottom - stem_top), ink);
    }

    /// The two arrows at a number field's right end (more above, less below).
    pub fn number_arrows(&mut self, rect: Rect, disabled: bool, colour: Rgb) {
        let pal = self.pal;
        let ink = if disabled { pal.disabled } else if self.modern() { pal.muted } else { colour };
        let w = self.px(16.0);
        let cx = (rect.right() - w / 2 - 1) as f32;
        let size = self.px(3.5) as f32;
        let thick = self.s.0 * 1.5;
        for (cy, up) in [(rect.y as f32 + rect.h as f32 * 0.32, true), (rect.y as f32 + rect.h as f32 * 0.68, false)] {
            let (tip, base) = if up { (cy - size / 2.0, cy + size / 2.0) } else { (cy + size / 2.0, cy - size / 2.0) };
            self.c.line((cx - size, base), (cx, tip), thick, ink);
            self.c.line((cx, tip), (cx + size, base), thick, ink);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The slider's track (Options › « Corners »): its two ends give the two bounds, the middle the middle, outside it the nearest end.
    #[test]
    fn the_slider_maps_its_track_to_its_values() {
        let s = crate::paint::Scale(1.0);
        let rect = Rect::new(100, 0, 300, 28);
        let (start, end) = slider_track(s, rect);
        assert!(start > rect.x && end < rect.right() && start < end);
        assert_eq!(slider_value(s, rect, start, 0, 100), 0);
        assert_eq!(slider_value(s, rect, end, 0, 100), 100);
        assert_eq!(slider_value(s, rect, (start + end) / 2, 0, 100), 50);
        assert_eq!(slider_value(s, rect, rect.x - 50, 0, 100), 0);
        assert_eq!(slider_value(s, rect, rect.right() + 50, 0, 100), 100);
    }

    fn press(edit: &mut Editing, text: &mut String, key: Key, control: bool, shift: bool) {
        edit.key(text, &key, None, control, shift, false);
    }

    #[test]
    fn typing_and_moving() {
        let mut text = String::from("abc");
        let mut edit = Editing::new("k".into(), &text);
        edit.anchor = edit.cursor;
        edit.key(&mut text, &Key::Character("é".into()), Some("é"), false, false, false);
        assert_eq!(text, "abcé");
        press(&mut edit, &mut text, Key::Named(NamedKey::ArrowLeft), false, false);
        press(&mut edit, &mut text, Key::Named(NamedKey::Backspace), false, false);
        assert_eq!(text, "abé");
        press(&mut edit, &mut text, Key::Named(NamedKey::Home), false, true);
        assert_eq!(edit.selection(), (0, 2));
        edit.insert(&mut text, "x\ny");
        assert_eq!(text, "xyé");
        press(&mut edit, &mut text, Key::Character("a".into()), true, false);
        assert_eq!(edit.selection(), (0, text.len()));
        assert!(matches!(edit.key(&mut text, &Key::Character("c".into()), None, true, false, true), Edit::Nothing));
        assert!(matches!(edit.key(&mut text, &Key::Character("x".into()), None, true, false, false), Edit::Copy(ref t) if t == "xyé"));
        assert_eq!(text, "");
    }

    #[test]
    fn words() {
        let mut text = String::from("/home/player/roms");
        let mut edit = Editing::new("k".into(), &text);
        edit.anchor = edit.cursor;
        press(&mut edit, &mut text, Key::Named(NamedKey::Backspace), true, false);
        assert_eq!(text, "/home/player/");
        press(&mut edit, &mut text, Key::Named(NamedKey::ArrowLeft), true, false);
        assert_eq!(edit.cursor, "/home/".len());
        assert_eq!(shown_offset("ab", 1, true), 3);
    }
}

/// Where a slider's track runs inside its rect (its two pictures at the ends): from, to.
pub fn slider_track(s: crate::paint::Scale, rect: Rect) -> (i32, i32) {
    (rect.x + s.px(12.0) + s.px(14.0), rect.right() - s.px(18.0) - s.px(14.0))
}

/// The value at the pointer's `x` on a slider from `least` to `most`.
pub fn slider_value(s: crate::paint::Scale, rect: Rect, x: i32, least: i64, most: i64) -> i64 {
    let (start, end) = slider_track(s, rect);
    let share = ((x - start) as f32 / (end - start).max(1) as f32).clamp(0.0, 1.0);
    least + (share * (most - least) as f32).round() as i64
}
