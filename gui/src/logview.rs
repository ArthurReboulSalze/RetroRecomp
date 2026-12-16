//! The log's text: drawn from the bottom up, selected with the pointer and copied with the usual keys (Arthur, 13 Dec 2026).

use std::collections::HashSet;

use crate::app::{Action, App, Drag, Pending};
use crate::gfx::Rect;
use crate::json::{obj, Json};
use crate::model::Log;
use crate::overlay::{Item, Menu, Overlay};
use crate::text::{Style, Text};

/// A place in the log: its line, numbered from the session's first (the oldest lines leave the panel), and a byte in it.
pub type Pos = (usize, usize);

/// One drawn row: a piece of a wrapped line.
pub struct Shown {
    pub line: usize,
    pub start: usize,
    pub text: String,
    pub y: i32,
}

/// The rows on screen, the lowest first: whole rows only, the last line `scroll` lines above the end.
pub fn shown(log: &Log, area: Rect, text: &mut Text, style: Style) -> Vec<Shown> {
    let height = text.line_height(style).max(1);
    let mut rows = Vec::new();
    let mut y = area.y + (area.h / height).max(1) * height;
    let mut index = log.lines.len().saturating_sub(log.scroll);
    while index > 0 && y > area.y - height {
        index -= 1;
        let line = &log.lines[index];
        let mut from = 0;
        // the welcome's logo keeps its rows whole (cut at the edge rather than broken)
        let logo = log.head.as_ref().is_some_and(|head| head.is_logo(log.dropped + index));
        let wrapped = if logo { vec![line.clone()] } else { text.wrap(line, area.w, style) };
        let pieces: Vec<(usize, String)> = wrapped.into_iter().map(|piece| {
            let start = line[from..].find(&piece).map_or(from, |at| from + at);
            from = (start + piece.len()).min(line.len());
            (start, piece)
        }).collect();
        for (start, piece) in pieces.into_iter().rev() {
            y -= height;
            if y + height <= area.y - height {
                break;
            }
            rows.push(Shown { line: log.dropped + index, start, text: piece, y });
        }
    }
    rows
}

/// The place under the pointer: above the text its first row's start, below it the last row's end.
fn position(rows: &[Shown], x: i32, y: i32, left: i32, text: &mut Text, style: Style) -> Option<Pos> {
    let (first, last) = (rows.last()?, rows.first()?);
    let height = text.line_height(style).max(1);
    if y < first.y {
        return Some((first.line, first.start));
    }
    if y >= last.y + height {
        return Some((last.line, last.start + last.text.len()));
    }
    let row = rows.iter().find(|row| y >= row.y)?;
    let mut before = left;
    for (at, character) in row.text.char_indices() {
        let after = left + text.width(&row.text[..at + character.len_utf8()], style);
        if x < (before + after) / 2 {
            return Some((row.line, row.start + at));
        }
        before = after;
    }
    Some((row.line, row.start + row.text.len()))
}

impl Log {
    /// The selection's two ends in reading order; None when nothing is selected.
    pub fn selected_range(&self) -> Option<(Pos, Pos)> {
        let (a, b) = self.selection?;
        (a != b).then(|| if a < b { (a, b) } else { (b, a) })
    }

    pub fn selected_text(&self) -> String {
        let Some((from, to)) = self.selected_range() else { return String::new() };
        let mut out = Vec::new();
        for number in from.0.max(self.dropped)..=to.0 {
            let Some(line) = self.lines.get(number - self.dropped) else { break };
            let cut = |at: usize| (0..=at.min(line.len())).rev().find(|&i| line.is_char_boundary(i)).unwrap_or(0);
            let start = if number == from.0 { cut(from.1) } else { 0 };
            let end = if number == to.0 { cut(to.1) } else { line.len() };
            out.push(&line[start..end.max(start)]);
        }
        out.join("\n")
    }

    pub fn select_all(&mut self) {
        self.selection = self.lines.back().map(|last| ((self.dropped, 0), (self.dropped + self.lines.len() - 1, last.len())));
    }
}

impl App {
    fn log_position(&mut self, x: i32, y: i32) -> Option<Pos> {
        let (area, style) = (self.layout.log_text, crate::view::mono_style(crate::paint::Scale(self.scale)));
        let text = self.text.as_mut()?;
        let rows = shown(&self.ui.log, area, text, style);
        position(&rows, x, y, area.x, text, style)
    }

    /// A press on the log: a new selection starts there, or (Shift) the one there is reaches it.
    pub(crate) fn log_press(&mut self) {
        let (x, y) = self.mouse;
        self.ui.log.focused = true;
        let Some(at) = self.log_position(x, y) else { return };
        self.ui.log.selection = match self.ui.log.selection {
            Some((anchor, _)) if self.mods.shift_key() => Some((anchor, at)),
            _ => Some((at, at)),
        };
        self.drag = Some(Drag::LogSelect);
    }

    /// The pointer drags the selection's end; past an edge, the log scrolls one line with each move.
    pub(crate) fn log_drag(&mut self, x: i32, y: i32) {
        let area = self.layout.log_text;
        if y < area.y {
            self.scroll_log(1);
        } else if y > area.bottom() {
            self.scroll_log(-1);
        }
        if let Some(at) = self.log_position(x, y) {
            if let Some((_, head)) = &mut self.ui.log.selection {
                *head = at;
            }
        }
    }

    pub(crate) fn log_copy(&mut self) {
        let text = self.ui.log.selected_text();
        if !text.is_empty() {
            self.request("clipboard_set", obj([("text", Json::from(text))]), Pending::Ignore);
        }
    }

    pub(crate) fn log_menu(&mut self, at: (i32, i32)) {
        self.ui.log.focused = true;
        let command = |label: String, enabled: bool, action: Action| Item::Command { label, enabled, action };
        let items = vec![
            command(self.ui.tr("log_copy"), self.ui.log.selected_range().is_some(), Action::LogCopy),
            command(self.ui.tr("select_all"), !self.ui.log.lines.is_empty(), Action::LogSelectAll),
        ];
        self.ui.overlay = Some(Overlay::Menu(Menu::new(at, items)));
    }

    /// The log's keys, wherever no field is being typed in: copy, select all (the log clicked last), Escape.
    pub(crate) fn log_key(&mut self, typed: Option<&str>, control: bool, escape: bool) -> bool {
        let is = |key: &str| control && typed.is_some_and(|typed| typed.eq_ignore_ascii_case(key));
        if is("c") && self.ui.log.selected_range().is_some() {
            self.log_copy();
        } else if is("a") && self.ui.log.focused {
            self.ui.log.select_all();
            self.ui.queue.selected = HashSet::new();
        } else if escape && self.ui.log.selected_range().is_some() {
            self.ui.log.selection = None;
        } else {
            return false;
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_selection_reads_in_order_and_survives_lines_leaving_the_panel() {
        let mut log = Log::default();
        for line in ["Building «Ça»", "second", "third"] {
            log.push(line);
        }
        log.selection = Some(((2, 3), (0, 9)));
        assert_eq!(log.selected_text(), "«Ça»\nsecond\nthi");
        log.select_all();
        assert_eq!(log.selected_text(), "Building «Ça»\nsecond\nthird");
        for _ in 0..crate::model::LOG_KEEP - 1 {
            log.push("more");
        }
        assert_eq!(log.selected_text(), "third", "what left the panel is no longer copied");
        log.clear();
        assert_eq!(log.selected_text(), "");
    }

    #[test]
    fn a_press_finds_the_row_and_the_character_under_the_pointer() {
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = Text::load(&assets, false).unwrap();
        let style = Style::mono(16.0);
        let mut log = Log::default();
        log.push("alpha");
        log.push("beta");
        let area = Rect::new(10, 100, 400, 200);
        let rows = shown(&log, area, &mut text, style);
        let height = text.line_height(style);
        assert_eq!(rows.len(), 2);
        let two = area.x + text.width("be", style);
        assert_eq!(position(&rows, two, rows[0].y + height / 2, area.x, &mut text, style), Some((1, 2)));
        assert_eq!(position(&rows, 0, 0, area.x, &mut text, style), Some((0, 0)));
        assert_eq!(position(&rows, 0, 900, area.x, &mut text, style), Some((1, 4)));
    }
}
