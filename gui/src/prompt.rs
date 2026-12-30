//! A small card that asks for something and stays open while the converter answers (gui_account's sign-in and pseudonym
//! dialogs, gui_leaderboard's achievement card): a gold title, an optional trophy with a count that rolls up, words, text
//! fields, a check box with a link beside it, a note under the fields, a message line the answers fill, and buttons. What a
//! button means is the window's (account_app.rs): the card only says which one was chosen, and stays open until told.

use crate::app::Action;
use crate::form::{shown_text, Edit, Editing};
use crate::gfx::Rect;
use crate::overlay::Outcome;
use crate::paint::{Look, Paint, State};
use crate::text::Style;
use std::time::Instant;
use winit::keyboard::{Key, NamedKey};

/// The knowledge card's pixel trophy (gui_drawing.TROPHY; 'o' the highlight).
const TROPHY: [&str; 12] = ["..XXXXXXXX..", "XXXoXXXXXXXX", "X.XoXXXXXX.X", "X.XoXXXXXX.X", ".XXXXXXXXXX.", "..XXXXXXXX..",
                            "...XXXXXX...", ".....XX.....", ".....XX.....", "....XXXX....", "...XXXXXX...", "...XXXXXX..."];
const ROLL: f32 = 0.8;

pub struct Field {
    pub label: String,
    pub text: String,
    pub shown: bool,
    /// Its width in design px (the field never grows past the card).
    pub width: f32,
}

pub struct Button {
    pub label: String,
    pub primary: bool,
    pub action: Action,
}

pub struct Prompt {
    pub title: String,
    /// The achievement's trophy: the count rolls up to it, then the word beside it.
    pub trophy: Option<(usize, String)>,
    /// A first line of its own, in bold (« Sonic is being converted for your phone. »); '' none.
    pub lead: String,
    pub intro: String,
    pub fields: Vec<Field>,
    /// A check box: its label, on, and a link beside it (its words; the window knows where it leads).
    pub check: Option<(String, bool, Option<String>)>,
    pub note: String,
    pub message: String,
    pub buttons: Vec<Button>,
    /// The first button is no answer to the card: it stands at the other end, on the left.
    pub first_apart: bool,
    /// A code to scan with a phone, with its words: what it is, what to do with it and « or ». The first button, then, is the other way and stands beside it.
    pub code: Option<(crate::qr::Code, [String; 3])>,
    /// What Escape and Cancel do.
    pub escape: Action,
    /// What a click on the link does.
    pub link: Action,
    /// A request runs: the main button waits.
    pub busy: bool,
    pub editing: Option<Editing>,
    focus_field: usize,
    opened: Instant,
    hover: Option<Hit>,
    // where things were drawn
    frame: Rect,
    field_rects: Vec<Rect>,
    check_rect: Rect,
    code_rect: Rect,
    link_rect: Rect,
    button_rects: Vec<Rect>,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Hit {
    Field(usize),
    Check,
    Link,
    Button(usize),
}

impl Prompt {
    pub fn new(title: String, intro: String, buttons: Vec<Button>, escape: Action) -> Prompt {
        Prompt {
            title, trophy: None, lead: String::new(), intro, fields: Vec::new(), check: None, note: String::new(), message: String::new(), buttons, first_apart: false, code: None, escape,
            link: Action::None, busy: false, editing: None, focus_field: 0, opened: Instant::now(), hover: None, frame: Rect::default(),
            field_rects: Vec::new(), check_rect: Rect::default(), code_rect: Rect::default(), link_rect: Rect::default(), button_rects: Vec::new(),
        }
    }

    pub fn field(&self, index: usize) -> &str {
        self.fields.get(index).map_or("", |field| field.text.as_str())
    }

    /// Give the keys to a field, its text all selected.
    pub fn focus(&mut self, index: usize) {
        if let Some(field) = self.fields.get(index) {
            self.focus_field = index;
            let mut editing = Editing::new(format!("{index}"), &field.text);
            editing.anchor = 0;
            self.editing = Some(editing);
        }
    }

    /// The trophy's count still rolls or its sparkles twinkle: the window draws again soon.
    pub fn animated(&self) -> bool {
        self.trophy.is_some()
    }

    pub fn checked(&self) -> bool {
        self.check.as_ref().is_some_and(|(_, on, _)| *on)
    }

    pub fn paint(&mut self, p: &mut Paint, window: (i32, i32)) {
        let pal = p.pal;
        p.veil(window, 110);
        let width = p.px(460.0).min(window.0 - p.px(24.0));
        let pad = p.px(22.0);
        let inner = width - 2 * pad;
        let (body, small) = (p.body(), p.small());
        let line = p.text.line_height(body);
        let control = line + p.px(10.0);
        let art = p.px(72.0);
        // the text beside the trophy is narrower
        let text_left = if self.trophy.is_some() { art + p.px(16.0) } else { 0 };
        let title_style = p.title_style(&self.title, inner - text_left);
        let intro = if self.intro.is_empty() { Vec::new() } else { p.text.wrap(&self.intro, inner, body) };
        let note = if self.note.is_empty() { Vec::new() } else { p.text.wrap(&self.note, inner, small) };
        let message = if self.message.is_empty() { Vec::new() } else { p.text.wrap(&self.message, inner, body) };
        let check_lines = self.check.as_ref().map_or(0, |(label, _, link)| {
            let link_w = link.as_ref().map_or(0, |link| p.text.width(link, body) + p.px(8.0));
            p.text.wrap(label, inner - p.px(22.0) - link_w, body).len() as i32
        });
        let big = Style::bold(p.s.pt(26.0));
        let mut height = pad + p.text.line_height(title_style);
        if self.trophy.is_some() {
            height = height.max(pad + art) + p.px(4.0);
        }
        let lead_style = p.bold(10.0);
        let lead = if self.lead.is_empty() { Vec::new() } else { p.text.wrap(&self.lead, inner, lead_style) };
        let lead_line = p.text.line_height(lead_style);
        height += if lead.is_empty() { 0 } else { p.px(10.0) + lead.len() as i32 * lead_line };
        height += if intro.is_empty() { 0 } else { p.px(8.0) + intro.len() as i32 * line };
        for field in self.fields.iter().filter(|field| field.shown) {
            height += p.px(10.0) + if field.label.is_empty() { 0 } else { line + p.px(2.0) } + control;
        }
        if self.check.is_some() {
            height += p.px(8.0) + check_lines * line;
        }
        height += if note.is_empty() { 0 } else { p.px(4.0) + note.len() as i32 * p.text.line_height(small) };
        height += if message.is_empty() { 0 } else { p.px(10.0) + message.len() as i32 * line };
        let button_h = p.px(32.0);
        height += p.px(16.0) + button_h + pad;
        // the code, where the window has the height for it (the least window of a small screen has not: the other way keeps its button)
        let module = p.code_module();
        let coded = self.code.as_ref().map(|(code, ..)| Paint::code_side(code, module)).filter(|side| p.px(8.0) + height + p.px(14.0) + side <= window.1 - p.px(8.0));
        height += coded.map_or(0, |side| p.px(14.0) + side);
        let frame = Rect::new((window.0 - width) / 2, ((window.1 - height) / 3).max(p.px(8.0)), width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.panel);
        let (left, mut y) = (frame.x + pad, frame.y + pad);
        if let Some((count, word)) = &self.trophy {
            // the pixel trophy, its sparkles twinkling
            let cell = p.px(5.0).max(2);
            let origin = (left + p.px(6.0), y + p.px(6.0));
            for (row, marks) in TROPHY.iter().enumerate() {
                for (column, mark) in marks.chars().enumerate() {
                    if mark != '.' {
                        let colour = if mark == 'o' { pal.gold_hover } else { pal.gold };
                        p.c.fill(Rect::new(origin.0 + column as i32 * cell, origin.1 + row as i32 * cell, cell, cell), colour);
                    }
                }
            }
            let frame_number = (self.opened.elapsed().as_millis() / 40) as usize;
            for (index, (sx, sy)) in [(1, 3), (67, 9), (66, 60), (2, 48)].into_iter().enumerate() {
                if !(frame_number / 4 + index).is_multiple_of(3) {
                    p.c.fill(Rect::new(left + p.px(sx as f32), y + p.px(sy as f32), p.px(3.0).max(2), p.px(3.0).max(2)), pal.gold_hover);
                }
            }
            p.title(&self.title, left + text_left, y, title_style);
            let progress = (self.opened.elapsed().as_secs_f32() / ROLL).min(1.0);
            let shown = (*count as f32 * (1.0 - (1.0 - progress).powi(3))).round() as usize;
            let number_y = y + p.text.line_height(title_style) + p.px(2.0);
            let number_w = p.text.draw(p.c, &shown.to_string(), left + text_left, number_y, big, pal.gold_hover);
            let word_y = number_y + p.text.line_height(big) - line - p.px(4.0);
            let room = frame.right() - pad - (left + text_left + number_w + p.px(8.0));
            let word = p.text.elide(word, room, p.ui(11.0));
            p.text.draw(p.c, &word, left + text_left + number_w + p.px(8.0), word_y, p.ui(11.0), pal.text);
            y += art + p.px(4.0);
        } else {
            p.title(&self.title, left, y, title_style);
            y += p.text.line_height(title_style);
        }
        if !lead.is_empty() {
            y += p.px(10.0);
            for text in &lead {
                p.text.draw(p.c, text, left, y, lead_style, pal.text);
                y += lead_line;
            }
        }
        if !intro.is_empty() {
            y += p.px(8.0);
            let colour = if self.trophy.is_some() { pal.muted } else { pal.text };
            for text in &intro {
                p.text.draw(p.c, text, left, y, body, colour);
                y += line;
            }
        }
        self.field_rects.clear();
        for (index, field) in self.fields.iter().enumerate() {
            if !field.shown {
                self.field_rects.push(Rect::default());
                continue;
            }
            y += p.px(10.0);
            if !field.label.is_empty() {
                p.text.draw(p.c, &field.label, left, y, body, pal.muted);
                y += line + p.px(2.0);
            }
            let rect = Rect::new(left, y, p.px(field.width).min(inner), control);
            let editing = self.editing.as_mut().filter(|_| self.focus_field == index);
            let state = State { hover: self.hover == Some(Hit::Field(index)), ..State::default() };
            p.text_field(rect, &field.text, false, body, state, editing);
            self.field_rects.push(rect);
            y += control;
        }
        if let Some((label, on, link)) = &self.check {
            y += p.px(8.0);
            let link_w = link.as_ref().map_or(0, |link| p.text.width(link, body) + p.px(8.0));
            let rect = Rect::new(left, y, inner - link_w, check_lines * line);
            p.check_box(rect, label, *on, body, State { hover: self.hover == Some(Hit::Check), ..State::default() });
            self.check_rect = rect;
            if let Some(link) = link {
                let words_w = p.text.width(label, body).min(rect.w - p.px(22.0));
                let x = left + p.px(22.0) + words_w + p.px(8.0);
                let w = p.text.width(link, body);
                let colour = pal.gold_hover;
                p.text.draw(p.c, link, x, y, body, colour);
                p.c.fill(Rect::new(x, y + line - p.px(2.0), w, 1), colour);
                self.link_rect = Rect::new(x, y, w, line);
            }
            y += check_lines * line;
        }
        if !note.is_empty() {
            y += p.px(4.0);
            for text in &note {
                p.text.draw(p.c, text, left, y, small, pal.muted);
                y += p.text.line_height(small);
            }
        }
        if !message.is_empty() {
            y += p.px(10.0);
            for text in &message {
                p.text.draw(p.c, text, left, y, body, pal.muted);
                y += line;
            }
        }
        // the code, then beside it: what to do with it, « or », and the other way
        let mut beside = None;
        self.code_rect = Rect::default();
        if let (Some((code, [what, scan, or])), Some(side)) = (&self.code, coded) {
            y += p.px(14.0);
            p.code(code, left, y, module);
            self.code_rect = Rect::new(left, y, side, side);
            let x = left + side + p.px(18.0);
            let room = frame.right() - pad - x;
            let strong = p.bold(10.0);
            let lines = p.text.wrap(scan, room, strong);
            let high = p.text.line_height(strong);
            let caption = p.text.line_height(small);
            let block = caption + p.px(3.0) + lines.len() as i32 * high + p.px(8.0) + line + p.px(8.0) + button_h;
            let mut at = y + ((side - block) / 2).max(0);
            let named = p.text.elide(what, room, small);
            p.text.draw(p.c, &named, x, at, small, pal.muted);
            at += caption + p.px(3.0);
            for text in &lines {
                p.text.draw(p.c, text, x, at, strong, pal.text);
                at += high;
            }
            at += p.px(8.0);
            p.text.draw(p.c, or, x, at, body, pal.muted);
            beside = Some((x, at + line + p.px(8.0), room));
            y += side;
        }
        y += p.px(16.0);
        let mut right = frame.right() - pad;
        let mut rects = Vec::new();
        for button in self.buttons.iter().rev() {
            let w = (p.text.width(&button.label, body) + p.px(28.0)).max(p.px(90.0)).min(inner);
            rects.push(Rect::new(right - w, y, w, button_h));
            right -= w + p.px(8.0);
        }
        rects.reverse();
        if let (true, Some(first)) = (self.first_apart, rects.first_mut()) {
            match beside {
                Some((x, y, room)) => *first = Rect::new(x, y, first.w.min(room), button_h),
                None => first.x = left,
            }
        }
        for (index, (button, rect)) in self.buttons.iter().zip(&rects).enumerate() {
            let disabled = button.primary && self.busy;
            let state = State { hover: self.hover == Some(Hit::Button(index)), disabled, ..State::default() };
            p.button(*rect, &button.label, if button.primary { Look::Primary } else { Look::Plain }, state, body);
        }
        self.button_rects = rects;
    }

    fn hit(&self, x: i32, y: i32) -> Option<Hit> {
        if let Some(index) = self.button_rects.iter().position(|rect| rect.contains(x, y)) {
            return Some(Hit::Button(index));
        }
        if let Some(index) = self.field_rects.iter().position(|rect| rect.contains(x, y)) {
            return Some(Hit::Field(index));
        }
        if self.check.as_ref().is_some_and(|(_, _, link)| link.is_some()) && self.link_rect.contains(x, y) {
            return Some(Hit::Link);
        }
        (self.check.is_some() && self.check_rect.contains(x, y)).then_some(Hit::Check)
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.hit(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    pub fn over_field(&self) -> bool {
        matches!(self.hover, Some(Hit::Field(_)))
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        match self.hit(x, y) {
            Some(Hit::Button(index)) => self.press(index),
            Some(Hit::Field(index)) => {
                if self.focus_field != index || self.editing.is_none() {
                    self.focus_field = index;
                    self.editing = Some(Editing::new(format!("{index}"), &self.fields[index].text));
                }
                Outcome::Redraw
            }
            Some(Hit::Check) => {
                if let Some((_, on, _)) = &mut self.check {
                    *on = !*on;
                }
                Outcome::Redraw
            }
            Some(Hit::Link) => Outcome::Stay(self.link.clone()),
            // around the card: as Escape, unless a request runs (its answer would find no card)
            None if !self.busy && !self.frame.is_empty() && !self.frame.contains(x, y) => Outcome::Stay(self.escape.clone()),
            None => Outcome::Nothing,
        }
    }

    fn press(&self, index: usize) -> Outcome {
        let button = &self.buttons[index];
        if button.primary && self.busy {
            return Outcome::Nothing;
        }
        if matches!(button.action, Action::None) {
            return Outcome::Act(Action::None);
        }
        Outcome::Stay(button.action.clone())
    }

    /// A key: Escape closes (its action), Enter is the main button, the rest goes to the field that has the keys.
    pub fn key(&mut self, key: &Key, typed: Option<&str>, control: bool, shift: bool) -> Outcome {
        match key {
            Key::Named(NamedKey::Escape) => return Outcome::Stay(self.escape.clone()),
            Key::Named(NamedKey::Enter) => {
                return match self.buttons.iter().position(|button| button.primary) {
                    Some(index) => self.press(index),
                    None => Outcome::Nothing,
                };
            }
            _ => {}
        }
        let index = self.focus_field;
        let (Some(editing), Some(field)) = (self.editing.as_mut(), self.fields.get_mut(index)) else { return Outcome::Nothing };
        match editing.key(&mut field.text, key, typed, control, shift, false) {
            Edit::Next(forward) => {
                let shown: Vec<usize> = (0..self.fields.len()).filter(|&at| self.fields[at].shown).collect();
                if let Some(at) = shown.iter().position(|&at| at == index) {
                    let next = shown[(at + if forward { 1 } else { shown.len() - 1 }) % shown.len()];
                    self.focus(next);
                }
                Outcome::Redraw
            }
            Edit::Nothing => Outcome::Nothing,
            Edit::Paste => Outcome::Paste,
            _ => Outcome::Redraw,
        }
    }

    /// Text from the clipboard, into the field that has the keys.
    pub fn paste(&mut self, text: &str) {
        let index = self.focus_field;
        if let (Some(editing), Some(field)) = (self.editing.as_mut(), self.fields.get_mut(index)) {
            editing.insert(&mut field.text, text.lines().next().unwrap_or(""));
        }
    }

    #[cfg(test)]
    pub fn drawn(&self) -> (Rect, &[Rect]) {
        (self.frame, &self.button_rects)
    }

    /// Where the code was drawn at the last paint; empty: it was not.
    #[cfg(test)]
    pub fn code_drawn(&self) -> Rect {
        self.code_rect
    }

    #[allow(dead_code)] // the shown text of a field, for tests
    pub fn shown(&self, index: usize) -> String {
        shown_text(self.field(index), false)
    }
}
