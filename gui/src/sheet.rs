//! A dialog with a list: a title, a message, the list (rows of cells, each with a tick box or one chosen among them), notes,
//! one check box and the buttons. Compiled Games' « New paths » (the games ticked), « Delete game… » (what goes, the saves
//! box) and the details' « Choose the matching game » use it. A button's action comes back with what the player ticked and
//! chose (`Action::Sheet`).

use crate::app::Action;
use crate::gfx::Rect;
use crate::overlay::{Choice, Outcome};
use crate::paint::{thumb, Look, Paint, State};
use std::time::{Duration, Instant};
use winit::keyboard::{Key, NamedKey};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Tone {
    Muted,
    Error,
}

pub struct SheetRow {
    pub cells: Vec<String>,
    /// Its tick box (None: a row without one).
    pub tick: Option<bool>,
    /// Drawn a little in from the left, quieter (a file under its game).
    pub indent: bool,
}

/// What a row is, in a list of grouped rows (`Sheet::levels`): the headings (family, maker, machine) and the firmware lines under
/// them, whose last word is drawn with a mark (a tick for found and already set, a cross for missing, none for optional). The
/// firmware dialog's rows; every other sheet leaves `levels` empty and its rows are drawn plainly.
pub mod level {
    pub const FAMILY: u8 = 1;
    pub const MAKER: u8 = 2;
    pub const MACHINE: u8 = 3;
    pub const FOUND: u8 = 4;
    pub const SET: u8 = 5;
    pub const MISSING: u8 = 6;
    pub const OPTIONAL: u8 = 7;
}

/// What the button's action carries back.
#[derive(Clone, Debug, Default)]
pub struct Answer {
    pub ticks: Vec<bool>,
    pub selected: Option<usize>,
    pub check: bool,
}

/// What the primary button needs before it can be pressed.
#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Need {
    Nothing,
    Tick,
    Pick,
}

#[derive(Clone, Copy, PartialEq, Eq)]
enum Hit {
    Row(usize),
    Bar,
    Check,
    Button(usize),
}

pub struct Sheet {
    pub title: String,
    pub message: String,
    pub headings: Vec<String>,
    pub rows: Vec<SheetRow>,
    /// The kind of each row (`level`), for a list grouped by headings; empty for a plain list.
    pub levels: Vec<u8>,
    /// What a row says more while the pointer is on it (a file's whole path); empty for a list without.
    pub tips: Vec<String>,
    /// Most rows shown at once before the list scrolls.
    pub most: usize,
    /// One row is chosen by a click (a double click presses the primary button).
    pub pick: bool,
    pub selected: Option<usize>,
    pub notes: Vec<(String, Tone)>,
    pub check: Option<(String, bool, bool)>,
    pub after: Vec<(String, Tone)>,
    pub buttons: Vec<Choice>,
    pub escape: Action,
    pub need: Need,
    pub focus: usize,
    first: usize,
    shown: usize,
    hover: Option<Hit>,
    rows_rect: Rect,
    row_h: i32,
    bar: Rect,
    check_rect: Rect,
    button_rects: Vec<Rect>,
    last_click: Option<(usize, Instant)>,
    /// The card as last drawn: a press outside it is Escape (Arthur, 15 December 2026, as Help and the credits).
    pub(crate) frame: Rect,
}

const MOST_ROWS: usize = 8;

impl Sheet {
    pub fn new(title: String, message: String, rows: Vec<SheetRow>, buttons: Vec<Choice>, escape: Action) -> Sheet {
        let focus = buttons.iter().position(|choice| choice.primary).unwrap_or(0);
        Sheet {
            title, message, headings: Vec::new(), rows, levels: Vec::new(), tips: Vec::new(), most: MOST_ROWS, pick: false, selected: None, notes: Vec::new(), check: None,
            after: Vec::new(), buttons, escape, need: Need::Nothing, focus, first: 0, shown: 0, hover: None,
            rows_rect: Rect::default(), row_h: 1, bar: Rect::default(), check_rect: Rect::default(), button_rects: Vec::new(),
            last_click: None, frame: Rect::default(),
        }
    }

    fn allowed(&self, index: usize) -> bool {
        if !self.buttons.get(index).is_some_and(|choice| choice.primary) {
            return true;
        }
        match self.need {
            Need::Nothing => true,
            Need::Tick => self.rows.iter().any(|row| row.tick == Some(true)),
            Need::Pick => self.selected.is_some(),
        }
    }

    fn press(&self, index: usize) -> Outcome {
        if !self.allowed(index) {
            return Outcome::Nothing;
        }
        let answer = Answer {
            ticks: self.rows.iter().map(|row| row.tick == Some(true)).collect(),
            selected: self.selected,
            check: self.check.as_ref().is_some_and(|(_, on, _)| *on),
        };
        Outcome::Act(Action::Sheet(Box::new(self.buttons[index].action.clone()), answer))
    }

    pub fn paint(&mut self, p: &mut Paint, window: (i32, i32)) {
        let pal = p.pal;
        p.c.fill_alpha(Rect::new(0, 0, window.0, window.1), 0x000000, 110);
        let width = p.px(560.0).min(window.0 - p.px(24.0));
        let (pad_x, pad_y) = (p.px(18.0), p.px(14.0));
        let inner = width - 2 * pad_x;
        let (title_style, body, small) = (p.bold(9.0), p.ui(10.0), p.ui(9.0));
        let line = p.text.line_height(body);
        let small_line = p.text.line_height(small);
        let message = if self.message.is_empty() { Vec::new() } else { p.text.wrap(&self.message, inner, body) };
        let wrap_notes = |p: &mut Paint, notes: &[(String, Tone)]| -> Vec<(Vec<String>, Tone)> {
            notes.iter().map(|(text, tone)| (p.text.wrap(text, inner, small), *tone)).collect()
        };
        let notes = wrap_notes(p, &self.notes);
        let after = wrap_notes(p, &self.after);
        let check_lines = self.check.as_ref().map(|(label, _, _)| p.text.wrap(label, inner - p.px(22.0), small).len()).unwrap_or(0);
        self.row_h = p.px(22.0);
        let heading_h = if self.headings.is_empty() { 0 } else { p.px(24.0) };
        let button_h = p.px(30.0);
        let notes_h = |notes: &[(Vec<String>, Tone)]| notes.iter().map(|(lines, _)| p.px(8.0) + lines.len() as i32 * small_line).sum::<i32>();
        let fixed = pad_y + p.text.line_height(title_style) + p.px(8.0) + message.len() as i32 * line + p.px(10.0) + heading_h + 2
            + notes_h(&notes) + if self.check.is_some() { p.px(10.0) + check_lines as i32 * small_line.max(p.px(15.0)) } else { 0 }
            + notes_h(&after) + p.px(16.0) + button_h + pad_y;
        let room_rows = ((window.1 - p.px(16.0) - fixed) / self.row_h.max(1)).max(2) as usize;
        self.shown = self.rows.len().min(self.most).min(room_rows).max(1);
        self.first = self.first.min(self.rows.len().saturating_sub(self.shown));
        let height = (fixed + self.shown as i32 * self.row_h).min(window.1 - p.px(8.0));
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.background);
        let x = frame.x + pad_x;
        let mut y = frame.y + pad_y;
        p.text.draw(p.c, &self.title.to_uppercase(), x, y, title_style, pal.gold);
        y += p.text.line_height(title_style) + p.px(8.0);
        for text in &message {
            p.text.draw(p.c, text, x, y, body, pal.text);
            y += line;
        }
        y += p.px(10.0);
        // the list
        let list = Rect::new(x, y, inner, heading_h + self.shown as i32 * self.row_h + 2);
        p.c.fill(list, pal.subtle_border);
        p.c.fill(list.inset(1, 1), pal.field);
        let scrolls = self.rows.len() > self.shown;
        let bar_w = if scrolls { p.px(12.0) } else { 0 };
        let cells_w = list.w - 2 - bar_w;
        let widths = self.cell_widths(p, cells_w);
        if heading_h > 0 {
            let head = Rect::new(list.x + 1, list.y + 1, cells_w + bar_w, heading_h);
            p.c.fill(head, pal.panel);
            let mut at = head.x + p.px(8.0);
            for (index, caption) in self.headings.iter().enumerate() {
                let w = widths.get(index).copied().unwrap_or(0);
                p.text_left(Rect::new(at, head.y, w - p.px(12.0), head.h), caption, small, pal.text);
                at += w;
            }
        }
        self.rows_rect = Rect::new(list.x + 1, list.y + 1 + heading_h, cells_w, self.shown as i32 * self.row_h);
        self.bar = Rect::new(self.rows_rect.right(), self.rows_rect.y, bar_w, self.rows_rect.h);
        let rows_rect = self.rows_rect;
        let (first, shown, row_h) = (self.first, self.shown, self.row_h);
        let hover = self.hover;
        let selected = self.selected;
        let check_size = p.px(15.0);
        for slot in 0..shown {
            let index = first + slot;
            let Some(row) = self.rows.get(index) else { break };
            let rect = Rect::new(rows_rect.x, rows_rect.y + slot as i32 * row_h, rows_rect.w, row_h);
            if selected == Some(index) {
                p.c.fill(rect, pal.selected);
            } else if hover == Some(Hit::Row(index)) && (self.pick || row.tick.is_some() || self.tips.len() > index) {
                p.c.fill(rect, pal.hover);
            }
            let kind = self.levels.get(index).copied().unwrap_or(0);
            if kind == level::FAMILY {
                p.c.fill(rect, pal.panel);
            }
            let mut at = rect.x + p.px(8.0) + match kind {
                0 => if row.indent { p.px(18.0) } else { 0 },
                level::FAMILY => 0,
                level::MAKER => p.px(12.0),
                level::MACHINE => p.px(24.0),
                _ => p.px(24.0) + if row.indent { p.px(12.0) } else { 0 },
            };
            if let (None, true) = (row.tick, kind >= level::FOUND) {
                at += check_size + p.px(8.0); // no box on this line: its words stay in line with the ones that have one
            }
            if let Some(on) = row.tick {
                let state = State { hover: hover == Some(Hit::Row(index)), ..State::default() };
                p.check_box(Rect::new(at, rect.y + (row_h - check_size) / 2, check_size, check_size), "", on, small, state);
                at += check_size + p.px(8.0);
            }
            for (column, cell) in row.cells.iter().enumerate() {
                let w = widths.get(column).copied().unwrap_or(0) - if column == 0 { at - rect.x - p.px(8.0) } else { 0 };
                let ink = if row.indent || column > 0 { pal.muted } else { pal.text };
                if kind != 0 && column == 0 {
                    // grouped rows: family and maker are headings, a machine and a firmware line plain words
                    let ink = if kind == level::FAMILY { pal.gold } else { pal.text };
                    let style = if kind <= level::MAKER { p.bold(9.0) } else { small };
                    let shown = if kind == level::FAMILY { cell.to_uppercase() } else { cell.clone() };
                    p.text_left(Rect::new(at, rect.y, w - p.px(12.0), row_h), &shown, style, ink);
                } else if kind >= level::FOUND && column == 1 {
                    let ink = match kind { level::MISSING => pal.error, level::OPTIONAL => pal.muted, _ => pal.success };
                    let right = rect.right() - p.px(10.0);
                    let drawn = p.text_right(right, rect.y + (row_h - small_line) / 2, w - p.px(28.0), cell, small, ink);
                    if kind != level::OPTIONAL {
                        let size = p.px(10.0) as f32;
                        let (x0, y0) = ((right - drawn - p.px(8.0)) as f32 - size, (rect.y + (row_h - p.px(10.0)) / 2) as f32);
                        let width = (p.s.0 * 1.6).max(1.4);
                        if kind == level::MISSING {
                            p.c.line((x0 + size * 0.15, y0 + size * 0.15), (x0 + size * 0.85, y0 + size * 0.85), width, ink);
                            p.c.line((x0 + size * 0.85, y0 + size * 0.15), (x0 + size * 0.15, y0 + size * 0.85), width, ink);
                        } else {
                            p.c.line((x0 + size * 0.1, y0 + size * 0.55), (x0 + size * 0.38, y0 + size * 0.85), width, ink);
                            p.c.line((x0 + size * 0.38, y0 + size * 0.85), (x0 + size * 0.9, y0 + size * 0.2), width, ink);
                        }
                    }
                } else if column > 0 && self.headings.is_empty() {
                    // a second cell without a heading: the row's quiet note, against the right end
                    p.text_right(rect.right() - p.px(10.0), rect.y + (row_h - small_line) / 2, w - p.px(10.0), cell, small, ink);
                } else {
                    p.text_left(Rect::new(at, rect.y, w - p.px(12.0), row_h), cell, small, ink);
                }
                at += w;
            }
        }
        if scrolls {
            p.scrollbar(self.bar, first as f32, shown as f32, self.rows.len() as f32, hover == Some(Hit::Bar));
        }
        y = list.bottom();
        for (lines, tone) in &notes {
            y += p.px(8.0);
            let ink = if *tone == Tone::Error { pal.error } else { pal.muted };
            for text in lines {
                p.text.draw(p.c, text, x, y, small, ink);
                y += small_line;
            }
        }
        if let Some((label, on, enabled)) = &self.check {
            y += p.px(10.0);
            let h = check_lines as i32 * small_line.max(p.px(15.0));
            self.check_rect = Rect::new(x, y, inner, h);
            let state = State { hover: hover == Some(Hit::Check), disabled: !enabled, ..State::default() };
            p.check_box(self.check_rect, label, *on, small, state);
            y += h;
        }
        for (lines, tone) in &after {
            y += p.px(8.0);
            let ink = if *tone == Tone::Error { pal.error } else { pal.muted };
            for text in lines {
                p.text.draw(p.c, text, x, y, small, ink);
                y += small_line;
            }
        }
        // the buttons, against the right edge, the last one rightmost
        let top = frame.bottom() - pad_y - button_h;
        let mut right = frame.right() - pad_x;
        let mut rects = Vec::new();
        // equal width, so that they line up (Arthur's rule): the widest label sets it, as far as the card allows
        let count = self.buttons.len().max(1) as i32;
        let widest = self.buttons.iter().map(|choice| p.text.width(&choice.label, small) + p.px(28.0)).max().unwrap_or(0).max(p.px(90.0));
        let w = widest.min((inner - (count - 1) * p.px(8.0)) / count);
        for _ in self.buttons.iter().rev() {
            rects.push(Rect::new(right - w, top, w, button_h));
            right -= w + p.px(8.0);
        }
        rects.reverse();
        for (index, (choice, rect)) in self.buttons.iter().zip(&rects).enumerate() {
            let allowed = self.allowed(index);
            let state = State { hover: allowed && (hover == Some(Hit::Button(index)) || self.focus == index), disabled: !allowed, ..State::default() };
            p.button_face(*rect, if choice.primary { Look::Primary } else { Look::Plain }, state);
            let ink = if !allowed { pal.disabled } else if choice.primary { pal.gold_text } else { pal.text };
            p.text_centred(*rect, &choice.label, small, ink);
        }
        self.button_rects = rects;
    }

    /// The columns' widths: with headings, the first takes what the others leave (each as wide as its widest cell, at most a
    /// third); without, the first takes all but the room of the row's note (at most half of a plain list of two columns).
    fn cell_widths(&self, p: &mut Paint, room: i32) -> Vec<i32> {
        let columns = self.rows.iter().map(|row| row.cells.len()).max().unwrap_or(1).max(self.headings.len()).max(1);
        let small = p.ui(9.0);
        let most = if columns == 2 && self.headings.is_empty() && self.levels.is_empty() { room / 2 } else { room / 3 };
        let mut widths = vec![0; columns];
        for column in 1..columns {
            let mut widest = self.headings.get(column).map_or(0, |caption| p.text.width(caption, small));
            for cell in self.rows.iter().filter_map(|row| row.cells.get(column)) {
                widest = widest.max(p.text.width(cell, small));
            }
            let mark = if self.levels.is_empty() { 0 } else { p.px(18.0) };
            widths[column] = (widest + p.px(20.0) + mark).min(most);
        }
        widths[0] = room - widths[1..].iter().sum::<i32>();
        widths
    }

    fn hit(&self, x: i32, y: i32) -> Option<Hit> {
        if let Some(index) = self.button_rects.iter().position(|rect| rect.contains(x, y)) {
            return Some(Hit::Button(index));
        }
        if self.check.is_some() && self.check_rect.contains(x, y) {
            return Some(Hit::Check);
        }
        if self.bar.w > 0 && self.bar.contains(x, y) {
            return Some(Hit::Bar);
        }
        if self.rows_rect.contains(x, y) {
            let index = self.first + ((y - self.rows_rect.y) / self.row_h.max(1)) as usize;
            return (index < self.rows.len()).then_some(Hit::Row(index));
        }
        None
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.hit(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    /// The word of the row under the pointer, if it has one.
    pub fn tip(&self) -> Option<&str> {
        match self.hover {
            Some(Hit::Row(index)) => self.tips.get(index).map(String::as_str),
            _ => None,
        }
    }

    pub fn wheel(&mut self, lines: i32) {
        let most = self.rows.len().saturating_sub(self.shown) as i32;
        self.first = (self.first as i32 - lines).clamp(0, most.max(0)) as usize;
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        match self.hit(x, y) {
            Some(Hit::Button(index)) => self.press(index),
            Some(Hit::Check) => {
                if let Some((_, on, true)) = &mut self.check {
                    *on = !*on;
                }
                Outcome::Redraw
            }
            Some(Hit::Bar) => {
                let (top, h) = thumb(self.bar, self.first as f32, self.shown as f32, self.rows.len() as f32);
                if y < top {
                    self.wheel(self.shown as i32);
                } else if y >= top + h {
                    self.wheel(-(self.shown as i32));
                }
                Outcome::Redraw
            }
            Some(Hit::Row(index)) => {
                if let Some(tick) = &mut self.rows[index].tick {
                    *tick = !*tick;
                }
                if self.pick {
                    let double = self.last_click.is_some_and(|(row, at)| row == index && at.elapsed() < Duration::from_millis(450));
                    self.selected = Some(index);
                    self.last_click = Some((index, Instant::now()));
                    if double {
                        if let Some(primary) = self.buttons.iter().position(|choice| choice.primary) {
                            return self.press(primary);
                        }
                    }
                }
                Outcome::Redraw
            }
            None if !self.frame.is_empty() && !self.frame.contains(x, y) => Outcome::Act(self.escape.clone()),
            None => Outcome::Nothing,
        }
    }

    pub fn key(&mut self, key: &Key) -> Outcome {
        let count = self.buttons.len().max(1);
        match key {
            Key::Named(NamedKey::Escape) => Outcome::Act(self.escape.clone()),
            Key::Named(NamedKey::Enter) => self.press(self.focus.min(count - 1)),
            Key::Named(NamedKey::Tab) => {
                self.focus = (self.focus + 1) % count;
                Outcome::Redraw
            }
            Key::Named(NamedKey::ArrowDown) | Key::Named(NamedKey::ArrowUp) if self.pick && !self.rows.is_empty() => {
                let down = matches!(key, Key::Named(NamedKey::ArrowDown));
                let next = match self.selected {
                    Some(at) if down => (at + 1).min(self.rows.len() - 1),
                    Some(at) => at.saturating_sub(1),
                    None => 0,
                };
                self.selected = Some(next);
                if next < self.first {
                    self.first = next;
                } else if next >= self.first + self.shown.max(1) {
                    self.first = next + 1 - self.shown.max(1);
                }
                Outcome::Redraw
            }
            // a list to read only: the keys scroll it
            Key::Named(NamedKey::ArrowDown) if !self.pick => self.scroll(-1),
            Key::Named(NamedKey::ArrowUp) if !self.pick => self.scroll(1),
            Key::Named(NamedKey::PageDown) if !self.pick => self.scroll(-(self.shown as i32)),
            Key::Named(NamedKey::PageUp) if !self.pick => self.scroll(self.shown as i32),
            _ => Outcome::Nothing,
        }
    }

    fn scroll(&mut self, lines: i32) -> Outcome {
        self.wheel(lines);
        Outcome::Redraw
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_press_outside_the_card_is_escape_and_one_inside_is_not() {
        let mut sheet = Sheet::new("T".into(), String::new(), Vec::new(), Vec::new(), Action::RemoveSelected);
        assert!(matches!(sheet.click(5, 5), Outcome::Nothing), "never drawn: nothing to miss");
        sheet.frame = Rect::new(100, 100, 200, 150);
        assert!(matches!(sheet.click(5, 5), Outcome::Act(Action::RemoveSelected)));
        assert!(matches!(sheet.click(150, 150), Outcome::Nothing), "inside, on nothing");
    }
}
