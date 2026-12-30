//! The Multiplayer window drawn (multiplayer_view.py's look, Arthur's proposal A): its frame over the main window, the small
//! pieces every page uses (pill buttons, fields with an example, radio and check boxes, folds, the mode chip, the room's
//! pictures), and the pages before a room: where to play, host, join, the PCs nearby, the online games, and the Nearby page's
//! call dialog. The room itself is mp_lobby.rs. Each piece registers where it was drawn (`Kit::hit`): the window's clicks
//! and hover read that list.

use crate::app::Ui;
use crate::form::Editing;
use crate::gfx::{Image, Rect};
use crate::i18n::Arg;
use crate::modern::kit;
use crate::mp::{hint, Area, Field, Hit, Mp, Page, Tone, Words, SHARINGS};
use crate::paint::{Look, Paint, State};
use crate::raster::{Fill, Pic};
use crate::text::Style;
use crate::theme::{mix, Rgb};
use std::collections::HashMap;

/// The room's small pictures (rounded_ui.draw_icon).
#[derive(Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub enum Glyph {
    Tick,
    Play,
    Wait,
    Stop,
    Copy,
    Globe,
    Nearby,
    Home,
    Shield,
    FoldClosed,
    FoldOpen,
    Up,
    Down,
}

pub type Pictures = HashMap<(Glyph, i32, Rgb), Image>;

/// A picture of `kind`, `size` px square, in `colour`.
pub fn glyph(kind: Glyph, size: i32, colour: Rgb) -> Image {
    let size = size.max(4);
    let n = size as f64;
    let (cx, cy, r) = (n / 2.0, n / 2.0, n * 0.42);
    let w = (n / 9.0).max(1.4);
    let thin = (n / 15.0).max(1.0);
    let mut p = Pic::new(size as usize, size as usize, colour, 1.0);
    match kind {
        Glyph::Tick => p.path(&[(cx - r * 0.75, cy + r * 0.02), (cx - r * 0.2, cy + r * 0.55), (cx + r * 0.8, cy - r * 0.55)], w, 1, true),
        Glyph::Play => p.polygon(&[(cx - r * 0.5, cy - r * 0.75), (cx + r * 0.8, cy), (cx - r * 0.5, cy + r * 0.75)], &[], Fill::Ink),
        Glyph::Wait => {
            p.line(cx - r * 0.55, cy - r * 0.8, cx + r * 0.55, cy - r * 0.8, w, 0);
            p.line(cx - r * 0.55, cy + r * 0.8, cx + r * 0.55, cy + r * 0.8, w, 0);
            p.outline(&[(cx - r * 0.45, cy - r * 0.7), (cx + r * 0.45, cy - r * 0.7), (cx, cy)], thin, &[], Fill::Ink);
            p.polygon(&[(cx - r * 0.45, cy + r * 0.7), (cx + r * 0.45, cy + r * 0.7), (cx, cy)], &[], Fill::Ink);
        }
        Glyph::Stop => {
            p.line(cx, cy - r * 0.8, cx, cy + r * 0.25, w * 1.2, 0);
            p.disc(cx, cy + r * 0.6, w * 0.8, Fill::Ink);
        }
        Glyph::Copy => {
            p.frame(cx - r * 0.4, cy - r * 0.7, cx + r * 0.75, cy + r * 0.45, thin, r * 0.15, Fill::Ink);
            p.frame(cx - r * 0.75, cy - r * 0.35, cx + r * 0.4, cy + r * 0.8, thin, r * 0.15, Fill::Ink);
        }
        Glyph::Globe => {
            p.ring(cx, cy, r, thin, None, Fill::Ink);
            p.ring(cx, cy, r * 0.45, thin, Some(r), Fill::Ink);
            p.line(cx - r, cy, cx + r, cy, thin, 0);
        }
        Glyph::Nearby => {
            p.disc(cx, cy, r * 0.18, Fill::Ink);
            for scale in [0.5, 0.9] {
                p.arc(cx, cy, r * scale, thin, 140.0, 220.0);
                p.arc(cx, cy, r * scale, thin, -40.0, 40.0);
            }
        }
        Glyph::Home => {
            p.outline(&[(cx - r * 0.9, cy - r * 0.05), (cx, cy - r * 0.85), (cx + r * 0.9, cy - r * 0.05)], thin, &[], Fill::Ink);
            p.frame(cx - r * 0.6, cy - r * 0.05, cx + r * 0.6, cy + r * 0.8, thin, 0.0, Fill::Ink);
        }
        Glyph::Shield => p.outline(&[(cx, cy - r), (cx + r * 0.8, cy - r * 0.6), (cx + r * 0.65, cy + r * 0.3), (cx, cy + r),
                                     (cx - r * 0.65, cy + r * 0.3), (cx - r * 0.8, cy - r * 0.6)], thin, &[], Fill::Ink),
        Glyph::FoldClosed => p.polygon(&[(cx - r * 0.35, cy - r * 0.6), (cx + r * 0.45, cy), (cx - r * 0.35, cy + r * 0.6)], &[], Fill::Ink),
        Glyph::FoldOpen => p.polygon(&[(cx - r * 0.6, cy - r * 0.35), (cx + r * 0.6, cy - r * 0.35), (cx, cy + r * 0.45)], &[], Fill::Ink),
        Glyph::Up => p.polygon(&[(cx - r * 0.6, cy + r * 0.3), (cx + r * 0.6, cy + r * 0.3), (cx, cy - r * 0.45)], &[], Fill::Ink),
        Glyph::Down => p.polygon(&[(cx - r * 0.6, cy - r * 0.3), (cx + r * 0.6, cy - r * 0.3), (cx, cy + r * 0.45)], &[], Fill::Ink),
    }
    p.image()
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Kind {
    /// The main choice on a card.
    Gold,
    /// The page's own main button, larger, at its foot.
    GoldBig,
    Soft,
    /// Back, Close, Leave: quiet, outlined.
    Ghost,
    RowGold,
    RowSoft,
}

/// What the pages draw with, and where each thing they drew can be pointed at.
pub struct Kit<'k, 'a, 'b> {
    pub p: &'k mut Paint<'a, 'b>,
    pub hits: Vec<(Rect, Hit)>,
    pub buttons: Vec<(Rect, Hit, Vec<Area>)>,
    /// The scrolling areas being drawn, the outermost first.
    pub inside: Vec<Area>,
    pub fields: Vec<(Field, Rect)>,
    pub hover: Option<Hit>,
    pub pressed: Option<Hit>,
    pub editing: Option<Editing>,
    pub pics: Pictures,
    pub windows: bool,
    /// The Play view's pane: tighter, its cards without a background of their own, its buttons as the window's.
    pub pane: bool,
}

impl Kit<'_, '_, '_> {
    pub fn px(&self, value: f32) -> i32 {
        self.p.px(value)
    }
    pub fn ui(&self, points: f32) -> Style {
        self.p.ui(points)
    }
    pub fn bold(&self, points: f32) -> Style {
        self.p.bold(points)
    }
    pub fn line(&self, style: Style) -> i32 {
        self.p.text.line_height(style)
    }
    pub fn width(&mut self, text: &str, style: Style) -> i32 {
        self.p.text.width(text, style)
    }

    /// Where `hit` can be pointed at: the part of `rect` that shows.
    pub fn hit(&mut self, rect: Rect, hit: Hit) {
        if crate::mp_app::pad_takes(&hit) {
            self.buttons.retain(|(_, known, _)| *known != hit);      // a card drawn once to be measured, then in its place
            self.buttons.push((rect, hit, self.inside.iter().rev().copied().collect()));
        }
        let shown = rect.intersect(self.p.c.clip);
        if !shown.is_empty() {
            self.hits.push((shown, hit));
        }
    }

    pub fn hovered(&self, hit: Hit) -> bool {
        self.hover == Some(hit)
    }

    pub fn tone(&self, tone: Tone) -> Rgb {
        let pal = self.p.pal;
        match tone {
            Tone::Muted => pal.muted,
            Tone::Error => pal.error,
            Tone::Gold => pal.gold_hover,
            Tone::Green => pal.success,
        }
    }

    pub fn picture(&mut self, kind: Glyph, size: i32, colour: Rgb, centre: (i32, i32)) {
        let image = self.pics.entry((kind, size, colour)).or_insert_with(|| glyph(kind, size, colour));
        let (x, y) = (centre.0 - image.width as i32 / 2, centre.1 - image.height as i32 / 2);
        self.p.c.image(image, x, y);
    }

    /// Wrapped text from (x, y), `w` wide; its height.
    pub fn para(&mut self, x: i32, y: i32, w: i32, text: &str, style: Style, colour: Rgb) -> i32 {
        let line = self.line(style);
        let mut top = y;
        if text.is_empty() {
            return 0;
        }
        for piece in self.p.text.wrap(text, w.max(1), style) {
            self.p.text.draw(self.p.c, &piece, x, top, style, colour);
            top += line;
        }
        top - y
    }

    pub fn para_h(&mut self, text: &str, w: i32, style: Style) -> i32 {
        if text.is_empty() { 0 } else { self.p.text.wrap(text, w.max(1), style).len() as i32 * self.line(style) }
    }

    /// One line, elided to `w`; its width.
    pub fn label(&mut self, x: i32, y: i32, w: i32, text: &str, style: Style, colour: Rgb) -> i32 {
        let shown = self.p.text.elide(text, w.max(1), style);
        self.p.text.draw(self.p.c, &shown, x, y, style, colour)
    }

    /// A card: a rounded block of `colour`.
    pub fn card(&mut self, rect: Rect, colour: Rgb, radius: f32) {
        if self.p.modern() {
            // an edge parts it from the page, but for a card that is a sign (tinted by the accent)
            let edge = if colour == self.p.pal.selected { colour } else { self.p.pal.subtle_border };
            return self.p.boxed(rect, radius.clamp(8.0, kit::CARD), edge, colour);
        }
        let radius = self.px(radius);
        self.p.c.round_rect(rect, radius, colour);
    }

    pub fn card_outlined(&mut self, rect: Rect, colour: Rgb, outline: Rgb, radius: f32) {
        if self.p.modern() {
            let edge = if colour == colours(self.p).warn { self.p.tones().soft_line } else { self.p.pal.border };
            return self.p.boxed(rect, radius.min(kit::CARD), edge, colour);
        }
        let radius = self.px(radius);
        self.p.c.round_rect(rect, radius, outline);
        self.p.c.round_rect(rect.inset(1, 1), (radius - 1).max(0), colour);
    }

    /// A card's heading: an optional picture, then its words in capitals, gold. Its height.
    pub fn heading(&mut self, x: i32, y: i32, w: i32, text: &str, icon: Option<Glyph>) -> i32 {
        let modern = self.p.modern();
        let style = if modern { kit::strong(self.p.s, kit::BODY) } else { self.bold(9.0) };
        let line = self.line(style);
        let gold = self.p.pal.gold_hover;
        let (ink, text) = if modern { (self.p.pal.text, text.to_string()) } else { (gold, text.to_uppercase()) };
        let mut left = x;
        if let Some(icon) = icon {
            let size = self.px(16.0);
            self.picture(icon, size, gold, (x + size / 2, y + line / 2));
            left += size + self.px(6.0);
        }
        self.label(left, y, w - (left - x), &text, style, ink);
        line
    }

    pub fn button_h(&self, kind: Kind) -> i32 {
        self.px(match kind {
            Kind::RowGold | Kind::RowSoft => 24.0,
            _ if self.pane => 28.0,
            Kind::GoldBig => 34.0,
            _ => 30.0,
        })
    }

    fn button_style(&self, kind: Kind) -> Style {
        match kind {
            Kind::Gold | Kind::GoldBig => self.bold(if kind == Kind::GoldBig && !self.pane { 11.0 } else { 10.0 }),
            Kind::RowGold => self.bold(9.0),
            Kind::RowSoft => self.ui(9.0),
            _ => self.ui(10.0),
        }
    }

    pub fn button_w(&mut self, label: &str, kind: Kind, icon: bool) -> i32 {
        let style = self.button_style(kind);
        let pad = self.px(match kind {
            Kind::GoldBig => 20.0,
            Kind::RowGold | Kind::RowSoft => 9.0,
            _ => 14.0,
        });
        self.width(label, style) + 2 * pad + if icon { self.px(20.0) } else { 0 }
    }

    /// A pill button. `icon`: a picture before its words.
    pub fn button(&mut self, rect: Rect, label: &str, kind: Kind, hit: Hit, enabled: bool, icon: Option<Glyph>) {
        let pal = self.p.pal;
        let hover = enabled && self.hovered(hit);
        let held = hover && self.pressed == Some(hit);
        let radius = if self.pane { self.px(5.0) } else { rect.h / 2 };
        let gold = matches!(kind, Kind::Gold | Kind::GoldBig | Kind::RowGold);
        let (fill, ink) = if !enabled {
            (pal.button, pal.disabled)
        } else if gold {
            (if hover { pal.gold_hover } else { pal.gold }, pal.gold_text)
        } else if kind == Kind::Ghost {
            (if hover { pal.hover } else { pal.background }, if hover { pal.text } else { pal.muted })
        } else {
            (if held { pal.selected } else if hover { pal.hover } else { pal.button }, pal.text)
        };
        match kind {
            _ if self.p.modern() => {
                let state = State { hover, pressed: held, disabled: !enabled, keyed: false };
                match kind {
                    Kind::Soft if enabled => {
                        self.p.filled(rect, kit::FIELD, if hover { pal.hover } else { pal.button });
                        if hover {
                            self.p.lit_line(rect, kit::FIELD, pal.gold);
                        }
                    }
                    _ => self.p.button_face(rect, if gold { Look::Primary } else { Look::Plain }, state),
                }
            }
            _ if matches!(kind, Kind::Ghost | Kind::RowSoft) || self.pane && kind == Kind::Soft => {
                self.p.c.round_rect(rect, radius, if hover { pal.gold } else { pal.border });
                self.p.c.round_rect(rect.inset(1, 1), (radius - 1).max(0), fill);
            }
            _ => self.p.c.round_rect(rect, radius, fill),
        }
        let style = self.button_style(kind);
        let words = self.width(label, style);
        let gap = self.px(6.0);
        let size = self.px(14.0);
        let total = words + if icon.is_some() { size + gap } else { 0 };
        let mut x = rect.x + ((rect.w - total) / 2).max(self.px(4.0));
        if let Some(icon) = icon {
            self.picture(icon, size, ink, (x + size / 2, rect.y + rect.h / 2));
            x += size + gap;
        }
        let line = self.line(style);
        self.label(x, rect.y + (rect.h - line) / 2, rect.right() - x - self.px(4.0), label, style, ink);
        if enabled {
            self.hit(rect, hit);
        }
    }

    /// A text field with its example in grey while it is empty; registered for the keys.
    pub fn field(&mut self, rect: Rect, field: Field, text: &str, example: &str, secret: bool, mono: bool, enabled: bool) {
        let style = if mono { Style::mono(self.p.s.pt(10.0)) } else { self.ui(10.0) };
        let hover = self.hovered(Hit::Field(field));
        let editing = self.editing.as_mut().filter(|edit| edit.key == field.key());
        let focused = editing.is_some();
        self.p.text_field(rect, text, secret, style, State { hover, disabled: !enabled, ..State::default() }, editing);
        if text.is_empty() && !focused && !example.is_empty() {
            let pad = crate::form::field_pad(self.p.s, self.p.modern());
            let line = self.line(style);
            let disabled = self.p.pal.disabled;
            self.label(rect.x + pad, rect.y + (rect.h - line) / 2, rect.w - 2 * pad, example, style, disabled);
        }
        if enabled {
            self.hit(rect, Hit::Field(field));
            let shown = rect.intersect(self.p.c.clip);
            if !shown.is_empty() {
                self.fields.push((field, rect));
            }
        }
    }

    pub fn field_h(&self) -> i32 {
        self.px(if self.pane { 27.0 } else { 30.0 })
    }

    /// A field that opens a list.
    pub fn dropdown(&mut self, rect: Rect, text: &str, hit: Hit, enabled: bool) {
        let state = State { hover: self.hovered(hit), disabled: !enabled, ..State::default() };
        let style = self.ui(10.0);
        let field = self.p.pal.field;
        self.p.dropdown_field(rect, text, style, state, field);
        if enabled {
            self.hit(rect, hit);
        }
    }

    /// A round choice and its words, wrapped at `w`; its height.
    pub fn radio(&mut self, x: i32, y: i32, w: i32, label: &str, on: bool, enabled: bool, hit: Hit) -> i32 {
        let pal = self.p.pal;
        let style = self.ui(10.0);
        let line = self.line(style);
        let size = self.px(15.0);
        let hover = enabled && self.hovered(hit);
        let (cx, cy) = (x as f32 + size as f32 / 2.0, y as f32 + line as f32 / 2.0);
        let ring = if !enabled { pal.subtle_border } else if hover { pal.gold } else { pal.border };
        self.p.c.disc(cx, cy, size as f32 / 2.0, ring);
        self.p.c.disc(cx, cy, size as f32 / 2.0 - 1.0, if on && enabled { pal.gold } else { pal.field });
        if on {
            self.p.c.disc(cx, cy, size as f32 / 5.0, if enabled { pal.gold_text } else { pal.disabled });
        }
        let left = x + size + self.px(7.0);
        let ink = if enabled { pal.text } else { pal.disabled };
        let h = self.para(left, y, w - (left - x), label, style, ink).max(line);
        if enabled {
            let words = self.p.text.wrap(label, (w - (left - x)).max(1), style).iter().map(|piece| self.p.text.width(piece, style)).max().unwrap_or(0);
            self.hit(Rect::new(x, y, left - x + words + self.px(4.0), h), hit);
        }
        h
    }

    /// A check box and its words; its height.
    pub fn check(&mut self, x: i32, y: i32, w: i32, label: &str, on: bool, enabled: bool, hit: Hit) -> i32 {
        let style = self.ui(10.0);
        let line = self.line(style);
        let size = self.px(15.0);
        let lines = self.p.text.wrap(label, (w - size - self.px(7.0)).max(1), style);
        let h = line.max(size) + (lines.len() as i32 - 1).max(0) * line;
        let state = State { hover: enabled && self.hovered(hit), disabled: !enabled, ..State::default() };
        self.p.check_box(Rect::new(x, y, w, h), label, on, style, state);
        if enabled {
            let words = lines.iter().map(|piece| self.p.text.width(piece, style)).max().unwrap_or(0);
            self.hit(Rect::new(x, y, size + self.px(7.0) + words + self.px(4.0), h), hit);
        }
        h
    }

    /// A « ▸ More » link that opens a fold; its height.
    pub fn fold(&mut self, x: i32, y: i32, w: i32, label: &str, opened: bool, hit: Hit) -> i32 {
        let pal = self.p.pal;
        let style = self.ui(9.0);
        let line = self.line(style);
        let ink = if self.hovered(hit) { pal.text } else { pal.muted };
        let size = self.px(12.0);
        self.picture(if opened { Glyph::FoldOpen } else { Glyph::FoldClosed }, size, ink, (x + size / 2, y + line / 2));
        let words = self.label(x + size + self.px(3.0), y, w - size - self.px(3.0), label, style, ink);
        self.p.c.fill(Rect::new(x + size + self.px(3.0), y + line - self.px(2.0), words, 1), ink);
        self.hit(Rect::new(x, y, size + self.px(3.0) + words, line), hit);
        line
    }

    /// A segmented choice: its parts side by side in a dark track; returns the track.
    pub fn segment(&mut self, x: i32, y: i32, parts: &[(String, Option<Glyph>, bool, bool, Hit)], background: Rgb) -> Rect {
        let pal = self.p.pal;
        let style = self.bold(if self.pane { 9.0 } else { 10.0 });
        let pad = self.px(if self.pane { 2.0 } else { 3.0 });
        let h = self.px(if self.pane { 22.0 } else { 30.0 });
        let widths: Vec<i32> = parts.iter().map(|(label, icon, ..)| self.width(label, style) + self.px(24.0)
                                                    + if icon.is_some() { self.px(20.0) } else { 0 }).collect();
        let track = Rect::new(x, y, widths.iter().sum::<i32>() + 2 * pad, h + 2 * pad);
        let _ = background;
        let modern = self.p.modern();
        if modern {
            self.p.boxed(track, kit::FIELD, pal.subtle_border, pal.field);
        } else {
            self.card_outlined(track, pal.field, pal.gold, 16.0);
        }
        let mut left = x + pad;
        for ((label, icon, chosen, enabled, hit), w) in parts.iter().zip(widths) {
            let rect = Rect::new(left, y + pad, w, h);
            let hover = *enabled && self.hovered(*hit);
            if modern && (*chosen || hover) {
                let lit = self.p.tones().row_lit;
                self.p.filled(rect, 8.0, if *chosen { pal.button } else { lit });
            } else if *chosen {
                self.p.c.round_rect(rect, h / 2, pal.gold);
            } else if hover {
                self.p.c.round_rect(rect, h / 2, pal.hover);
            }
            let ink = if !enabled { pal.disabled } else if *chosen { if modern { pal.text } else { pal.gold_text } } else { pal.muted };
            let words = self.width(label, style);
            let size = self.px(14.0);
            let total = words + if icon.is_some() { size + self.px(6.0) } else { 0 };
            let mut tx = rect.x + (rect.w - total) / 2;
            if let Some(icon) = icon {
                self.picture(*icon, size, ink, (tx + size / 2, rect.y + h / 2));
                tx += size + self.px(6.0);
            }
            let line = self.line(style);
            self.label(tx, rect.y + (h - line) / 2, words + 2, label, style, ink);
            if *enabled {
                self.hit(rect, *hit);
            }
            left += w;
        }
        track
    }

    /// A small coloured disc.
    pub fn dot(&mut self, cx: i32, cy: i32, size: i32, colour: Rgb) {
        self.p.c.disc(cx as f32, cy as f32, size as f32 / 2.0 - 1.0, colour);
    }

    /// Four bars of a link's strength, `level` lit.
    pub fn bars(&mut self, x: i32, y: i32, size: i32, level: usize) {
        let pal = self.p.pal;
        let step = size / 4;
        for i in 0..4 {
            let h = (i + 1) * size / 4;
            let rect = Rect::new(x + i * step + 1, y + size - h, (step - 2).max(1), h);
            self.p.c.round_rect(rect, 1, if (i as usize) < level { pal.green } else { pal.subtle_border });
        }
    }

    /// A vertical scrollbar for `area` when its content is taller than its room.
    pub fn scrollbar(&mut self, area: Area, room: Rect, content: i32, first: i32) {
        if content <= room.h {
            return;
        }
        let w = self.px(6.0);
        let track = Rect::new(room.right() - w, room.y, w, room.h);
        let pal = self.p.pal;
        let (top, h) = crate::paint::thumb(track, first as f32, room.h as f32, content as f32);
        self.p.c.round_rect(Rect::new(track.x, top, w, h), w / 2, if self.hovered(Hit::Bar(area)) { pal.muted } else { pal.border });
        self.hit(track, Hit::Bar(area));
    }
}

/// The colours of the window's cards (multiplayer_common): the card, the player rows, the dark fields, the warnings' box.
pub struct Colours {
    pub card: Rgb,
    pub card2: Rgb,
    pub deep: Rgb,
    pub warn: Rgb,
}

pub fn colours(p: &Paint) -> Colours {
    let pal = p.pal;
    let warn = if pal.background == 0x232323 { 0x3a3122 } else { mix(pal.card, pal.gold_hover, 0.12) };
    Colours { card: pal.card, card2: pal.card2, deep: pal.field, warn }
}

// --- scrolling ------------------------------------------------------------------------------------------------------------

/// Start drawing a scrolling `area` in `room`: the clip narrowed, and the content's top (scrolled).
pub fn begin(k: &mut Kit, mp: &Mp, area: Area, room: Rect) -> (Rect, i32) {
    let saved = k.p.c.clip;
    k.inside.push(area);
    k.p.c.clip = saved.intersect(room);
    let content = mp.extent.get(&area).map_or(0, |(_, content)| *content);
    let first = mp.scroll.get(&area).copied().unwrap_or(0).min((content - room.h).max(0)).max(0);
    (saved, room.y - first)
}

/// The end of a scrolling area: the clip back, its extent kept, its bar drawn. `bottom`: where its content ended.
pub fn end(k: &mut Kit, mp: &mut Mp, area: Area, room: Rect, saved: Rect, top: i32, bottom: i32) {
    k.p.c.clip = saved;
    k.inside.pop();
    let content = bottom - top;
    let most = (content - room.h).max(0);
    let first = mp.scroll.get(&area).copied().unwrap_or(0).clamp(0, most);
    mp.scroll.insert(area, first);
    mp.extent.insert(area, (room, content));
    if k.pane && k.p.modern() && most > 0 {
        // the pane has no frame in « Moderne »: what goes on above or under its view dissolves
        let (ground, shown) = (k.p.tones().page, room.intersect(saved));
        if first > 0 {
            k.p.dissolved(shown, true, ground);
        }
        if first < most {
            k.p.dissolved(shown, false, ground);
        }
    }
    k.scrollbar(area, room, content, first);
    let shown = room.intersect(saved);
    if content > room.h && !shown.is_empty() {
        k.hits.insert(0, (shown, Hit::Scroll(area)));
    }
}

// --- the window -----------------------------------------------------------------------------------------------------------

/// The page's title row with the room's mode on the right: a chip that goes back to where to play. Its height.
pub fn head(k: &mut Kit, mp: &Mp, words: &Words, area: Rect, title: &str, chip: bool) -> (i32, i32) {
    if k.pane {
        return crate::mp_pane::head(k, mp, words, area, title);
    }
    let pal = k.p.pal;
    let style = k.bold(16.0);
    let line = k.line(style);
    let area = Rect::new(area.x, area.y, area.w - k.px(CROSS), area.h);      // the window's cross is at its right
    let mut chip_x = area.right();
    if chip {
        let internet = mp.shown_internet();
        let text = words.t(if internet { "mp_mode_internet" } else { "mp_mode_local" });
        let chip_style = k.bold(9.0);
        let w = k.width(&text, chip_style) + k.px(14.0 + 5.0 + 4.0 + 12.0 + 20.0);
        let h = k.px(26.0);
        let rect = Rect::new(area.right() - w, area.y + (line - h) / 2, w, h);
        k.card(rect, pal.field, 12.0);
        let gold = pal.gold_hover;
        let size = k.px(14.0);
        k.picture(if internet { Glyph::Globe } else { Glyph::Home }, size, gold, (rect.x + k.px(10.0) + size / 2, rect.y + h / 2));
        let tx = rect.x + k.px(10.0) + size + k.px(5.0);
        let chip_line = k.line(chip_style);
        let words_w = k.label(tx, rect.y + (h - chip_line) / 2, w, &text, chip_style, gold);
        if k.hovered(Hit::Chip) {
            k.p.c.fill(Rect::new(tx, rect.y + (h + chip_line) / 2 - k.px(2.0), words_w, 1), gold);
        }
        let arrow = k.px(12.0);
        k.picture(Glyph::FoldOpen, arrow, gold, (tx + words_w + k.px(4.0) + arrow / 2, rect.y + h / 2));
        k.hit(rect, Hit::Chip);
        chip_x = rect.x;
    }
    k.label(area.x, area.y, chip_x - area.x - k.px(12.0), title, style, pal.text);
    (line, chip_x)
}

/// The foot of a page: Back (or Close) on the left, the page's main button on the right. Its top.
pub fn foot(k: &mut Kit, area: Rect, left: (&str, Hit), right: Option<(&str, Hit, bool, Kind)>) -> i32 {
    if k.pane {
        // the pane has Back in its title row
        let Some((label, hit, enabled, kind)) = right else { return area.bottom() + k.px(6.0) };
        let (w, h) = (k.button_w(label, kind, false), k.button_h(kind));
        let y = area.bottom() - h;
        k.button(Rect::new(area.right() - w, y, w, h), label, kind, hit, enabled, None);
        return y + k.px(4.0);
    }
    let h = k.button_h(Kind::GoldBig);
    let y = area.bottom() - h;
    let w = k.button_w(left.0, Kind::Ghost, false);
    k.button(Rect::new(area.x, y + (h - k.button_h(Kind::Ghost)) / 2, w, k.button_h(Kind::Ghost)), left.0, Kind::Ghost, left.1, true, None);
    if let Some((label, hit, enabled, kind)) = right {
        let w = k.button_w(label, kind, false);
        let bh = k.button_h(kind);
        k.button(Rect::new(area.right() - w, y + (h - bh) / 2, w, bh), label, kind, hit, enabled, None);
    }
    y
}

/// What the cross takes at the right of the window's title row.
const CROSS: f32 = 30.0;

/// Draw with the window's state taken out of `ui`, and what can be pointed at kept in it.
pub fn with_kit(ui: &mut Ui, p: &mut Paint, pane: bool, draw: impl FnOnce(&mut Kit, &mut Mp, &Words)) {
    let mut mp = std::mem::take(&mut ui.mp);
    let windows = ui.target.to_lowercase().contains("windows");
    let mut kit = Kit {
        p, hits: Vec::new(), buttons: Vec::new(), inside: Vec::new(), fields: Vec::new(), hover: mp.hover, pressed: mp.pressed, editing: mp.editing.take(),
        pics: std::mem::take(&mut ui.mp_pictures), windows, pane,
    };
    draw(&mut kit, &mut mp, &Words { strings: &ui.strings, systems: &ui.systems });
    // the pad's button: a gold ring around it
    if let Some((rect, _)) = mp.pad.and_then(|pad| kit.hits.iter().find(|(_, hit)| *hit == pad).copied()) {
        let (gap, width) = (kit.px(3.0), kit.px(2.0));
        let ring = rect.inset(-gap, -gap);
        let radius = if kit.p.modern() { kit.px(kit::FIELD) + gap } else if pane { kit.px(5.0) + gap } else { ring.h / 2 };
        let gold = kit.p.pal.gold_hover;
        kit.p.c.round_frame(ring, radius, width, gold);
    }
    mp.hits = kit.hits;
    mp.buttons = kit.buttons;
    mp.fields = kit.fields;
    mp.editing = kit.editing;
    ui.mp_pictures = kit.pics;
    ui.mp = mp;
}

/// The whole window, over the front-end: its frame, its cross and the page shown.
pub fn paint(ui: &mut Ui, p: &mut Paint, size: (i32, i32)) {
    let pal = p.pal;
    p.veil(size, 110);
    with_kit(ui, p, false, |k, mp, words| {
        let width = k.px(900.0).min(size.0 - k.px(16.0));
        // a room of three or four players shows them all where the window is tall enough
        let crowded = mp.page == Page::Lobby && mp.room.as_ref().is_some_and(|room| room.seats_max > 2);
        let height = k.px(if crowded { 918.0 } else { 740.0 }).min(size.1 - k.px(16.0));
        // an upright window gives the room all its height: its parts stand one under the other
        let height = if mp.page == Page::Lobby && width < k.px(652.0) { (size.1 - k.px(16.0)).min(k.px(1240.0)) } else { height };
        let frame = Rect::new((size.0 - width) / 2, (size.1 - height) / 2, width, height);
        mp.frame = frame;
        k.p.card(frame, pal.gold, pal.background);
        let area = Rect::new(frame.x + k.px(16.0), frame.y + k.px(14.0), frame.w - k.px(32.0), frame.h - k.px(28.0));
        let saved = k.p.c.clip;
        k.p.c.clip = saved.intersect(frame);
        match mp.page {
            Page::Entry => entry(k, mp, words, area),
            Page::Host => host(k, mp, words, area),
            Page::Join => join(k, mp, words, area),
            Page::Nearby => nearby(k, mp, words, area),
            Page::Online => online(k, mp, words, area),
            Page::Lobby => crate::mp_lobby::lobby(k, mp, words, area),
        }
        // the cross does what Close does: in a room, it asks before leaving it
        let side = k.px(24.0);
        crate::mp_pane::close_mark(k, Rect::new(frame.right() - side - k.px(10.0), frame.y + k.px(12.0), side, side), Hit::Close);
        k.p.c.clip = saved;
        dialogs(k, mp, words, size);
    });
}

/// The dialogs over the pane, which is drawn with the Play view.
pub fn paint_dialogs(ui: &mut Ui, p: &mut Paint, size: (i32, i32)) {
    with_kit(ui, p, false, |k, mp, words| dialogs(k, mp, words, size));
}

/// « Address and code », and the call of a PC nearby: over everything, the only things to point at while they are there.
fn dialogs(k: &mut Kit, mp: &mut Mp, words: &Words, size: (i32, i32)) {
    if mp.page == Page::Lobby && mp.details_open {
        k.hits.clear();
        k.fields.clear();
        crate::mp_lobby::details(k, mp, words, size);
    }
    if mp.call_dialog.is_some() {
        k.hits.clear();
        k.fields.clear();
        call_dialog(k, mp, words, size);
    }
}

// --- where to play --------------------------------------------------------------------------------------------------------

fn entry(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let pal = k.p.pal;
    let c = colours(k.p);
    let foot_y = foot(k, area, (&words.t("mp_close"), Hit::Close), None);
    let room = Rect::new(area.x, area.y, area.w, foot_y - k.px(12.0) - area.y);
    let (saved, top) = begin(k, mp, Area::Page, room);
    let mut y = top;
    let title = k.bold(18.0);
    y += k.label(area.x, y, area.w, &words.t("mp_title"), title, pal.text).min(0) + k.line(title);
    // one sentence for each mode, the room of the longer one kept: the page does not move when the mode changes
    let body = k.ui(10.0);
    let intro_h = ["mp_intro", "mp_intro_internet"].iter().map(|key| k.para_h(&words.t(key), area.w, body)).max().unwrap_or(0);
    k.para(area.x, y + k.px(4.0), area.w, &words.t(if mp.internet { "mp_intro_internet" } else { "mp_intro" }), body, pal.muted);
    y += k.px(4.0) + intro_h + k.px(14.0);
    // where: Local or Internet
    let where_w = k.label(area.x, y + k.px(9.0), area.w / 3, &words.t("mp_where"), body, pal.muted);
    let parts = [(words.t("mp_mode_local"), Some(Glyph::Home), !mp.internet, true, Hit::ModeLocal),
                 (words.t("mp_mode_internet"), Some(Glyph::Globe), mp.internet, mp.internet_ready, Hit::ModeInternet)];
    let track = k.segment(area.x + where_w + k.px(12.0), y, &parts, pal.background);
    if !mp.internet_ready {
        let small = k.ui(9.0);
        let line = k.line(small);
        k.label(track.right() + k.px(12.0), track.y + (track.h - line) / 2, area.right() - track.right() - k.px(12.0),
                &words.t("mp_internet_soon"), small, pal.muted);
    }
    y = track.bottom();
    if mp.asking_warnings() {
        y += k.px(14.0);
        y += warnings(k, words, Rect::new(area.x, y, area.w, 0));
    }
    // host, join, the PCs nearby, the online games: four cells sharing the width
    y += k.px(16.0);
    let asking = mp.asking_warnings();
    let choices = [("mp_host_card", "mp_host_card_note", "mp_host", Glyph::Home, !asking),
                   ("mp_join_card", "mp_join_card_note", "mp_join", Glyph::Globe, !asking),
                   ("mp_nearby_card", "mp_nearby_card_short", "mp_nearby_open", Glyph::Nearby, !asking && !mp.internet),
                   ("mp_online_card", "mp_online_card_short", "mp_online_open", Glyph::Globe, !asking && mp.internet)];
    let gap = k.px(10.0);
    let cell_w = (area.w - 3 * gap) / 4;
    let pad = k.px(20.0);
    let inner = cell_w - 2 * pad;
    let title_style = k.bold(14.0);
    let create = words.t("mp_online_create");
    let browse = words.t("mp_online_open");
    let pair = 2 * k.button_w(&browse, Kind::Gold, false).max(k.button_w(&create, Kind::Soft, false)) + k.px(8.0);
    let stacked = pair > inner;
    let bh = k.button_h(Kind::Gold);
    let heights: Vec<i32> = choices.iter().enumerate().map(|(index, (title, note, ..))| {
        let buttons = if index == 3 && stacked { 2 * bh + k.px(6.0) } else { bh };
        k.px(34.0) + k.px(10.0) + k.para_h(&words.t(title), inner, title_style) + k.px(4.0) + k.para_h(&words.t(note), inner, body)
            + k.px(14.0) + buttons
    }).collect();
    let cell_h = heights.iter().max().copied().unwrap_or(0) + 2 * pad;
    for (index, (title, note, button, icon, enabled)) in choices.iter().enumerate() {
        let cell = Rect::new(area.x + index as i32 * (cell_w + gap), y, cell_w, cell_h);
        k.card(cell, c.card, 16.0);
        let x = cell.x + pad;
        let mut cy = cell.y + pad;
        let size = k.px(34.0);
        k.picture(*icon, size, pal.gold_hover, (x + size / 2, cy + size / 2));
        cy += size + k.px(10.0);
        cy += k.para(x, cy, inner, &words.t(title), title_style, pal.text) + k.px(4.0);
        k.para(x, cy, inner, &words.t(note), body, pal.muted);
        let by = cell.bottom() - pad - if index == 3 && stacked { 2 * bh + k.px(6.0) } else { bh };
        let label = words.t(button);
        if index == 3 {
            let w = if stacked { inner } else { (inner - k.px(8.0)) / 2 };
            k.button(Rect::new(x, by, w, bh), &label, Kind::Gold, Hit::Choice(index), *enabled, None);
            let (cx, cy2) = if stacked { (x, by + bh + k.px(6.0)) } else { (x + w + k.px(8.0), by) };
            k.button(Rect::new(cx, cy2, w, bh), &create, Kind::Soft, Hit::OnlineCreate, *enabled, None);
        } else {
            let w = k.button_w(&label, Kind::Gold, false).min(inner);
            k.button(Rect::new(x, by, w, bh), &label, Kind::Gold, Hit::Choice(index), *enabled, None);
        }
    }
    y += cell_h;
    end(k, mp, Area::Page, room, saved, top, y);
}

/// The three warnings, confirmed before Internet is on, at the top of `area`; their height.
pub fn warnings(k: &mut Kit, words: &Words, area: Rect) -> i32 {
    let pal = k.p.pal;
    let c = colours(k.p);
    let body = k.ui(10.0);
    let y = area.y;
    let pad = k.px(16.0);
    let inner_w = area.w - 2 * pad;
    let heading = k.bold(11.0);
    let lines: Vec<String> = ["mp_warn_address", "mp_warn_port", "mp_warn_trust"].iter().map(|key| words.t(key)).collect();
    let icon = k.px(14.0) + k.px(8.0);
    let mut h = pad + k.line(heading);
    for line in &lines {
        h += k.px(6.0) + k.para_h(line, inner_w - icon, body);
    }
    h += k.px(12.0) + k.button_h(Kind::Gold) + pad;
    let card = Rect::new(area.x, y, area.w, h);
    k.card_outlined(card, c.warn, pal.gold, 16.0);
    let mut ly = y + pad;
    let (x, gold) = (area.x + pad, pal.gold_hover);
    ly += k.label(x, ly, inner_w, &words.t("mp_warn_title"), heading, gold).min(0) + k.line(heading);
    for line in &lines {
        ly += k.px(6.0);
        let size = k.px(14.0);
        k.picture(Glyph::Shield, size, gold, (x + size / 2, ly + k.line(body) / 2));
        ly += k.para(x + icon, ly, inner_w - icon, line, body, pal.text);
    }
    ly += k.px(12.0);
    let ok = words.t("mp_warn_ok");
    let ok_w = k.button_w(&ok, Kind::Gold, false);
    k.button(Rect::new(x, ly, ok_w, k.button_h(Kind::Gold)), &ok, Kind::Gold, Hit::WarnOk, true, None);
    let stay = words.t("mp_warn_stay");
    let stay_w = k.button_w(&stay, Kind::Ghost, false);
    k.button(Rect::new(x + ok_w + k.px(8.0), ly, stay_w, k.button_h(Kind::Ghost)), &stay, Kind::Ghost, Hit::WarnStay, true, None);
    card.h
}

// --- the host's page ------------------------------------------------------------------------------------------------------

/// The rows of a form: their labels in one column as wide as the widest.
pub fn label_column(k: &mut Kit, words: &Words, keys: &[&str]) -> i32 {
    let style = k.ui(10.0);
    keys.iter().map(|key| k.width(&words.t(key), style)).max().unwrap_or(0) + k.px(14.0)
}

pub fn row_label(k: &mut Kit, x: i32, y: i32, w: i32, text: &str) {
    let style = k.ui(10.0);
    let line = k.line(style);
    let field = k.field_h();
    let muted = k.p.pal.muted;
    k.label(x, y + (field - line) / 2, w, text, style, muted);
}

/// The three control modes and the notes under them; their height. `machine`: the console chosen (a handheld's notes).
pub fn sharing_choice(k: &mut Kit, words: &Words, x: i32, y: i32, w: i32, chosen: &str, machine: &str, usable: bool,
                      hit: fn(usize) -> Hit) -> i32 {
    let pal = k.p.pal;
    let (shared, link) = crate::mp::handheld(words.systems, machine);
    let greyed = shared && !link;
    let small = k.ui(8.0);
    let note = k.ui(9.0);
    let indent = k.px(22.0);
    let mut cy = y;
    for (index, mode) in SHARINGS.iter().enumerate() {
        let enabled = usable && !(greyed && *mode == "per_player");
        cy += k.radio(x, cy, w, &words.t(&format!("mp_sharing_{mode}")), chosen == *mode, enabled, hit(index));
        if *mode == "per_player" && greyed {
            cy += k.para(x + indent, cy, w - indent, &words.t("mp_sharing_handheld"), note, pal.muted);
        }
        if *mode == "per_player" && link {
            cy += k.para(x + indent, cy, w - indent, &words.t("mp_sharing_link_help"), small, pal.muted);
        }
        if *mode != "per_player" {
            cy += k.para(x + indent, cy, w - indent, &words.t(&format!("mp_sharing_{mode}_help")), small, pal.muted);
        }
        cy += k.px(2.0);
    }
    cy - y
}

fn host(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let pal = k.p.pal;
    let c = colours(k.p);
    let (head_h, _) = head(k, mp, words, area, &words.t("mp_host_title"), true);
    let open = words.t("mp_open_room");
    let foot_y = foot(k, area, (&words.t("mp_back"), Hit::Back), Some((&open, Hit::OpenRoom, mp.open_ready(), Kind::GoldBig)));
    let top = area.y + head_h + k.px(14.0);
    let room = Rect::new(area.x, top, area.w, foot_y - k.px(12.0) - top);
    let (saved, start) = begin(k, mp, Area::Page, room);
    let pad = k.px(18.0);
    let keys = ["mp_console", "mp_game", "mp_sharing", "mp_name", "mp_address", "mp_port", "mp_public_address"];
    let label_w = label_column(k, words, &keys[..if mp.internet { 7 } else { 6 }]);
    let x = area.x + pad + label_w;
    let w = area.w - 2 * pad - label_w;
    let row_gap = k.px(10.0);
    let fh = k.field_h();
    // the card's height first: the sharing block and the public address fold
    let body = k.ui(10.0);
    let mut y = start + pad;
    let card_top = start;
    // drawn in two passes: the card's background needs its height
    let sharing_h = {
        let saved_clip = k.p.c.clip;
        k.p.c.clip = Rect::new(0, 0, 0, 0);
        let hits = k.hits.len();
        let h = sharing_choice(k, words, x, 0, w, &mp.sharing, &mp.host_console, true, Hit::Sharing);
        k.hits.truncate(hits);
        k.p.c.clip = saved_clip;
        h
    };
    let public_h = if mp.internet {
        k.para_h(&words.t("mp_public_auto"), w.min(k.px(560.0)), body) + k.px(4.0) + k.line(k.ui(9.0))
            + if mp.public_open { k.px(6.0) + fh } else { 0 } + row_gap
    } else { 0 };
    let card_h = 2 * pad + 5 * (fh + row_gap) + sharing_h + row_gap + public_h - row_gap;
    k.card(Rect::new(area.x, card_top, area.w, card_h), c.card, 16.0);
    // the console first, then its games
    let lx = area.x + pad;
    row_label(k, lx, y, label_w, &words.t("mp_console"));
    let console = if !mp.loaded { words.t("mp_games_loading") } else if mp.consoles.is_empty() { words.t("mp_games_none") }
                  else { words.console(&mp.host_console) };
    k.dropdown(Rect::new(x, y, w, fh), &console, Hit::HostConsole, mp.loaded && !mp.consoles.is_empty() && mp.role.is_none());
    y += fh + row_gap;
    row_label(k, lx, y, label_w, &words.t("mp_game"));
    let game = mp.host_choice().map(|game| words.game_label(game)).unwrap_or_default();
    k.dropdown(Rect::new(x, y, w, fh), &game, Hit::HostGame, mp.loaded && !mp.games.is_empty() && mp.role.is_none());
    y += fh + row_gap;
    row_label(k, lx, y, label_w, &words.t("mp_sharing"));
    y += sharing_choice(k, words, x, y + k.px(5.0), w, &mp.sharing, &mp.host_console, mp.role.is_none(), Hit::Sharing) + row_gap;
    row_label(k, lx, y, label_w, &words.t("mp_name"));
    let name_w = k.px(240.0).min(w);
    let name_hint = hint(mp, words.strings, Field::Name);
    k.field(Rect::new(x, y, name_w, fh), Field::Name, &mp.name, &name_hint, false, false, mp.role.is_none());
    y += fh + row_gap;
    row_label(k, lx, y, label_w, &words.t("mp_address"));
    let address = mp.addresses.get(mp.address).map(|address| words.address(address)).unwrap_or_default();
    k.dropdown(Rect::new(x, y, w, fh), &address, Hit::Address, !mp.addresses.is_empty() && mp.role.is_none());
    y += fh + row_gap;
    row_label(k, lx, y, label_w, &words.t("mp_port"));
    let port_hint = hint(mp, words.strings, Field::Port);
    k.field(Rect::new(x, y, k.px(100.0), fh), Field::Port, &mp.port, &port_hint, false, true, mp.role.is_none());
    y += fh + row_gap;
    if mp.internet {
        row_label(k, lx, y, label_w, &words.t("mp_public_address"));
        let text_w = w.min(k.px(560.0));
        let mut py = y + k.px(5.0);
        py += k.para(x, py, text_w, &words.t("mp_public_auto"), body, pal.text) + k.px(4.0);
        py += k.fold(x, py, w, &words.t("mp_public_type"), mp.public_open, Hit::PublicFold);
        if mp.public_open {
            py += k.px(6.0);
            k.field(Rect::new(x, py, k.px(240.0).min(w), fh), Field::Public, &mp.typed_public, "203.0.113.7", false, true, mp.role.is_none());
        }
    }
    y = card_top + card_h + k.px(12.0);
    let (status, tone) = mp.host_status.clone();
    let colour = k.tone(tone);
    y += k.para(area.x, y, area.w, &status, body, colour);
    end(k, mp, Area::Page, room, saved, start, y);
}

// --- the guest's page -----------------------------------------------------------------------------------------------------

pub fn join(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let pal = k.p.pal;
    let c = colours(k.p);
    let (head_h, _) = head(k, mp, words, area, &words.t("mp_join_title"), true);
    let join_word = words.t("mp_join");
    let foot_y = foot(k, area, (&words.t("mp_back"), Hit::Back), Some((&join_word, Hit::Join, mp.role.is_none(), Kind::GoldBig)));
    let top = area.y + head_h + k.px(if k.pane { 10.0 } else { 14.0 });
    let room = Rect::new(area.x, top, area.w, foot_y - k.px(12.0) - top);
    let (saved, start) = begin(k, mp, Area::Page, room);
    let pad = if k.pane { 0 } else { k.px(18.0) };
    let fh = k.field_h();
    let row_gap = k.px(if k.pane { 7.0 } else { 10.0 });
    let body = k.ui(10.0);
    let key_word = words.t(if mp.internet { "mp_by_key" } else { "mp_invitation" });
    let label_keys = [if mp.internet { "mp_by_key" } else { "mp_invitation" }, "mp_host_address", "mp_port", "mp_code", "mp_name"];
    let label_w = label_column(k, words, &label_keys);
    let inner_w = area.w - 2 * pad - if k.pane { k.px(10.0) } else { 0 };
    let note_h = if mp.join_by_key { k.px(12.0) + k.para_h(&words.t("mp_paste_key"), inner_w, body) } else { 0 };
    let rows = if mp.join_by_key { 2 } else { 4 };
    let card_h = 2 * pad + k.px(if k.pane { 26.0 } else { 36.0 }) + note_h + k.px(8.0) + rows * (fh + row_gap) - row_gap;
    if !k.pane {
        k.card(Rect::new(area.x, start, area.w, card_h), c.card, 16.0);
    }
    let x0 = area.x + pad;
    let mut y = start + pad;
    let parts = [(key_word.clone(), None, mp.join_by_key, true, Hit::JoinBy(true)),
                 (words.t("mp_by_address"), None, !mp.join_by_key, true, Hit::JoinBy(false))];
    let track = k.segment(x0, y, &parts, c.card);
    y = track.bottom();
    if mp.join_by_key {
        y += k.px(12.0);
        y += k.para(x0, y, inner_w, &words.t("mp_paste_key"), body, pal.muted);
    }
    y += k.px(8.0);
    let x = x0 + label_w;
    let w = inner_w - label_w;
    let free = mp.role.is_none();
    if mp.join_by_key {
        row_label(k, x0, y, label_w, &key_word);
        let paste = words.t("mp_paste");
        let paste_w = k.button_w(&paste, Kind::Gold, true);
        let example = hint(mp, words.strings, Field::Invite);
        k.field(Rect::new(x, y, w - paste_w - k.px(8.0), fh), Field::Invite, &mp.invite, &example, false, true, free);
        k.button(Rect::new(x + w - paste_w, y, paste_w, fh), &paste, Kind::Gold, Hit::Paste, free, Some(Glyph::Copy));
        y += fh + row_gap;
    } else {
        row_label(k, x0, y, label_w, &words.t("mp_host_address"));
        let example = hint(mp, words.strings, Field::JoinAddress);
        k.field(Rect::new(x, y, k.px(280.0).min(w), fh), Field::JoinAddress, &mp.join_address, &example, false, true, free);
        y += fh + row_gap;
        row_label(k, x0, y, label_w, &words.t("mp_port"));
        let example = hint(mp, words.strings, Field::JoinPort);
        k.field(Rect::new(x, y, k.px(100.0), fh), Field::JoinPort, &mp.join_port, &example, false, true, free);
        y += fh + row_gap;
        row_label(k, x0, y, label_w, &words.t("mp_code"));
        let show = words.t(if mp.join_code_shown { "mp_hide" } else { "mp_show" });
        let show_w = k.button_w(&show, Kind::Soft, false);
        let code_w = k.px(340.0).min(w - show_w - k.px(8.0));
        let example = hint(mp, words.strings, Field::JoinCode);
        k.field(Rect::new(x, y, code_w, fh), Field::JoinCode, &mp.join_code, &example, !mp.join_code_shown, true, free);
        k.button(Rect::new(x + code_w + k.px(8.0), y, show_w, fh), &show, Kind::Soft, Hit::ShowCode, true, None);
        y += fh + row_gap;
    }
    row_label(k, x0, y, label_w, &words.t("mp_name"));
    let example = hint(mp, words.strings, Field::Name);
    k.field(Rect::new(x, y, k.px(240.0).min(w), fh), Field::Name, &mp.name, &example, false, false, free);
    y = start + card_h + k.px(12.0);
    let (status, tone) = mp.join_status.clone();
    let colour = k.tone(tone);
    y += k.para(area.x, y, area.w, &status, body, colour);
    let small = k.ui(9.0);
    if mp.internet {
        y += k.px(6.0) + k.para(area.x, y + k.px(6.0), area.w, &words.t("mp_privacy"), small, pal.muted);
    }
    if mp.firewall_note {
        y += k.px(8.0);
        let open = words.t("mp_firewall_open");
        let open_w = if k.windows { k.button_w(&open, Kind::Ghost, false) } else { 0 };
        let note_w = (area.w - open_w - k.px(12.0)).min(k.px(640.0));
        let h = k.para(area.x, y, note_w, &words.t("mp_firewall_note"), small, pal.muted);
        if k.windows {
            k.button(Rect::new(area.right() - open_w, y, open_w, k.button_h(Kind::Ghost)), &open, Kind::Ghost, Hit::FirewallOpen, true, None);
        }
        y += h.max(k.button_h(Kind::Ghost));
    }
    end(k, mp, Area::Page, room, saved, start, y);
}

// --- the PCs nearby -------------------------------------------------------------------------------------------------------

fn nearby(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let pal = k.p.pal;
    let c = colours(k.p);
    let (head_h, _) = head(k, mp, words, area, &words.t("mp_nearby_card"), true);
    let body = k.ui(10.0);
    let mut y = area.y + head_h + k.px(4.0);
    y += k.para(area.x, y, area.w, &words.t("mp_nearby_card_note"), body, pal.muted) + k.px(10.0);
    let search = words.t("mp_nearby_search");
    let foot_y = foot(k, area, (&words.t("mp_back"), Hit::Back), Some((&search, Hit::NearSearch, !mp.near_searching, Kind::Gold)));
    // the addresses added by hand, above the foot
    let fh = k.field_h();
    let friends_y = foot_y - k.px(12.0) - fh;
    let label_w = k.label(area.x, friends_y + (fh - k.line(body)) / 2, area.w / 3, &words.t("mp_nearby_friend"), body, pal.muted);
    let fx = area.x + label_w + k.px(8.0);
    k.field(Rect::new(fx, friends_y, k.px(180.0), fh), Field::Friend, &mp.friend, "100.64.0.7", false, true, true);
    let add = words.t("mp_nearby_add");
    let add_w = k.button_w(&add, Kind::Ghost, false);
    k.button(Rect::new(fx + k.px(186.0), friends_y, add_w, fh), &add, Kind::Ghost, Hit::NearAdd, true, None);
    // the card: the PCs that answered, the status under them
    let card = Rect::new(area.x, y, area.w, friends_y - k.px(10.0) - y);
    k.card(card, c.card, 16.0);
    let pad = k.px(14.0);
    let (status, tone) = mp.near_status.clone();
    let status_h = k.para_h(&status, card.w - 2 * pad, body);
    let list = Rect::new(card.x + pad, card.y + pad, card.w - 2 * pad, card.h - 2 * pad - status_h - if status_h > 0 { k.px(8.0) } else { 0 });
    let (saved, top) = begin(k, mp, Area::List, list);
    let ry = near_rows(k, mp, words, list, top);
    end(k, mp, Area::List, list, saved, top, ry);
    let colour = k.tone(tone);
    k.para(card.x + pad, card.bottom() - pad - status_h, card.w - 2 * pad, &status, body, colour);
}

/// The PCs that answered, one a row from `top` at the width of `list`; where they end.
pub fn near_rows(k: &mut Kit, mp: &Mp, words: &Words, list: Rect, top: i32) -> i32 {
    let pal = k.p.pal;
    let body = k.ui(10.0);
    let mut ry = top;
    let call = words.t("mp_nearby_call");
    let call_w = k.button_w(&call, Kind::Gold, false);
    let bh = k.button_h(Kind::Gold);
    let bold = k.bold(10.0);
    for (index, near) in mp.near.clone().iter().enumerate() {
        let line = k.line(body);
        let mid = ry + (bh - line) / 2;
        let name_w = k.label(list.x, mid, list.w / 3, &near.name, bold, pal.text);
        let detail = format!("  {}   ·   {}", words.near_row(near), near.address);
        k.label(list.x + name_w, mid, list.w - name_w - call_w - k.px(16.0), &detail, body, pal.muted);
        k.button(Rect::new(list.right() - call_w - k.px(8.0), ry, call_w, bh), &call, Kind::Gold, Hit::NearCall(index), true, None);
        ry += bh + k.px(6.0);
    }
    ry
}

// --- the online games -----------------------------------------------------------------------------------------------------

/// The rooms the page shows: « Only my games », the console filter, the nearest first.
pub fn online_rooms(mp: &Mp, words: &Words) -> Vec<usize> {
    let mut shown: Vec<usize> = (0..mp.online.rooms.len()).filter(|&index| {
        let room = &mp.online.rooms[index];
        (!mp.online_mine || room.mine) && (mp.online_console.is_empty() || words.console(&room.system) == mp.online_console)
    }).collect();
    shown.sort_by(|&a, &b| {
        let (a, b) = (&mp.online.rooms[a], &mp.online.rooms[b]);
        (a.ping.is_none(), a.ping.unwrap_or(0)).cmp(&(b.ping.is_none(), b.ping.unwrap_or(0)))
            .then(a.age.partial_cmp(&b.age).unwrap_or(std::cmp::Ordering::Equal))
    });
    shown
}

/// The consoles of the listed rooms, by name (the filter's list after « All systems »).
pub fn online_consoles(mp: &Mp, words: &Words) -> Vec<String> {
    let mut names: Vec<String> = mp.online.rooms.iter().map(|room| words.console(&room.system)).collect();
    names.sort_by_key(|name| name.to_lowercase());
    names.dedup();
    names
}

fn online(k: &mut Kit, mp: &mut Mp, words: &Words, area: Rect) {
    let pal = k.p.pal;
    let c = colours(k.p);
    let (head_h, _) = head(k, mp, words, area, &words.t("mp_online_card"), true);
    let body = k.ui(10.0);
    let mut y = area.y + head_h + k.px(4.0);
    y += k.para(area.x, y, area.w, &words.t("mp_online_note"), body, pal.muted) + k.px(8.0);
    let asking = matches!(mp.flow.state.as_str(), "asking" | "waiting");
    let cancel = words.t("mp_online_cancel");
    let foot_y = foot(k, area, (&words.t("mp_back"), Hit::Back), asking.then_some((&cancel[..], Hit::OnlineCancel, true, Kind::Ghost)));
    // the filters
    let fh = k.field_h();
    let check_h = k.check(area.x, y + (fh - k.line(body)) / 2, area.w / 2, &words.t("mp_online_mine"), mp.online_mine, true, Hit::OnlineMine);
    let _ = check_h;
    let mine_w = k.px(22.0) + k.width(&words.t("mp_online_mine"), body);
    let console = if mp.online_console.is_empty() { words.t("mp_online_console_all") } else { mp.online_console.clone() };
    k.dropdown(Rect::new(area.x + mine_w + k.px(12.0), y, k.px(220.0), fh), &console, Hit::OnlineConsole, true);
    y += fh + k.px(8.0);
    let card = Rect::new(area.x, y, area.w, foot_y - k.px(12.0) - y);
    k.card(card, c.card, 16.0);
    let pad = k.px(14.0);
    let shown = online_rooms(mp, words);
    let (status, tone) = words.online_status(&mp.online, &mp.flow, shown.len(), mp.online_mine);
    let status_h = k.para_h(&status, card.w - 2 * pad, body);
    let try_h = if mp.online.stopped { k.px(6.0) + k.button_h(Kind::Soft) } else { 0 };
    let below = status_h + try_h + if status_h + try_h > 0 { k.px(8.0) } else { 0 };
    let list = Rect::new(card.x + pad, card.y + pad, card.w - 2 * pad, card.h - 2 * pad - below);
    let (saved, top) = begin(k, mp, Area::List, list);
    let ry = online_rows(k, mp, words, list, top);
    end(k, mp, Area::List, list, saved, top, ry);
    let colour = k.tone(tone);
    let sy = card.bottom() - pad - below + if below > 0 { k.px(8.0) } else { 0 };
    k.para(card.x + pad, sy, card.w - 2 * pad, &status, body, colour);
    if mp.online.stopped {
        let again = words.t("mp_online_try");
        let w = k.button_w(&again, Kind::Soft, false);
        k.button(Rect::new(card.x + pad, sy + status_h + k.px(6.0), w, k.button_h(Kind::Soft)), &again, Kind::Soft, Hit::OnlineTry, true, None);
    }
}

/// The rooms shown, one a row from `top` at the width of `list`; where they end.
pub fn online_rows(k: &mut Kit, mp: &Mp, words: &Words, list: Rect, top: i32) -> i32 {
    let pal = k.p.pal;
    let body = k.ui(10.0);
    let shown = online_rooms(mp, words);
    let asking = matches!(mp.flow.state.as_str(), "asking" | "waiting");
    let mut ry = top;
    let bh = k.button_h(Kind::Gold);
    let bold = k.bold(10.0);
    let line = k.line(body);
    let ask = words.t("mp_online_ask");
    let watch = words.t("mp_online_watch");
    let ask_w = k.button_w(&ask, Kind::Gold, false);
    let watch_w = k.button_w(&watch, Kind::Soft, false);
    for index in shown {
        let room = mp.online.rooms[index].clone();
        let mid = ry + (bh - line) / 2;
        let console_w = k.label(list.x, mid, list.w / 5, &words.console_short(&room.system), body, pal.muted);
        let game_w = k.label(list.x + console_w + k.px(8.0), mid, list.w / 3, &room.game, bold, pal.text);
        let mut parts = vec![words.f("mp_online_players", &[("taken", Arg::N(room.taken as f64)), ("seats", Arg::N(room.seats as f64))]),
                             words.t(&format!("mp_online_mode_{}", room.mode)), words.online_name(&room.host)];
        if room.state == "playing" {
            parts.push(words.t("mp_online_playing"));
        }
        if room.public {
            parts.push(match room.ping {
                Some(ms) => words.f("mp_online_ping", &[("ms", Arg::N(ms as f64))]),
                None => words.t("mp_online_ping_unknown"),
            });
            if room.spectators > 0 {
                parts.push(words.f("mp_online_watching", &[("n", Arg::N(room.watching as f64)), ("max", Arg::N(room.spectators as f64))]));
            }
        }
        if !room.mine {
            parts.push(words.t("mp_online_not_mine"));
        }
        let mut right = list.right() - k.px(8.0);
        if room.play {
            right -= ask_w;
            k.button(Rect::new(right, ry, ask_w, bh), &ask, Kind::Gold, Hit::OnlineAsk(index), !asking && room.mine, None);
            right -= k.px(6.0);
        }
        if room.watch {
            right -= watch_w;
            k.button(Rect::new(right, ry, watch_w, bh), &watch, Kind::Soft, Hit::OnlineWatch(index), !asking && room.mine, None);
            right -= k.px(6.0);
        }
        let x = list.x + console_w + game_w + k.px(16.0);
        k.label(x, mid, right - x - k.px(8.0), &format!("·   {}", parts.join("   ·   ")), body, pal.muted);
        ry += bh + k.px(6.0);
    }
    ry
}

// --- the Nearby page's call -----------------------------------------------------------------------------------------------

fn call_dialog(k: &mut Kit, mp: &mut Mp, words: &Words, size: (i32, i32)) {
    let Some(dialog) = mp.call_dialog.clone() else { return };
    let pal = k.p.pal;
    let c = colours(k.p);
    k.p.veil(size, 90);
    let body = k.ui(10.0);
    let pad = k.px(18.0);
    let fh = k.field_h();
    let width = k.px(560.0).min(size.0 - k.px(24.0));
    let hostable = mp.role.is_none() && !mp.games.is_empty();
    let title = words.f("mp_call_dialog_title", &[("name", dialog.name.clone().into())]);
    let inner = width - 2 * pad;
    let note_h = if hostable { 0 } else { k.para_h(&words.t("mp_call_no_games"), inner - k.px(22.0), k.ui(9.0)) };
    let height = 2 * pad + k.line(k.bold(11.0)) + k.px(12.0) + k.line(body) + k.px(4.0) + fh + note_h + k.px(10.0) + k.line(body)
        + k.px(16.0) + k.button_h(Kind::Gold);
    let frame = Rect::new((size.0 - width) / 2, (size.1 - height) / 2, width, height);
    k.card_outlined(frame, c.card, pal.gold, 12.0);
    let x = frame.x + pad;
    let mut y = frame.y + pad;
    let heading = k.bold(11.0);
    k.label(x, y, inner, &title, heading, pal.text);
    y += k.line(heading) + k.px(12.0);
    y += k.radio(x, y, inner, &words.t("mp_call_role_host"), dialog.hosting, hostable, Hit::CallRole(true)) + k.px(4.0);
    let indent = k.px(22.0);
    let console = if dialog.console.is_empty() { String::new() } else { words.console(&dialog.console) };
    let console_w = k.px(200.0).min(inner / 2);
    k.dropdown(Rect::new(x + indent, y, console_w, fh), &console, Hit::CallConsole, hostable && dialog.hosting);
    let game = dialog.game.as_deref().and_then(|key| mp.game(key)).map(|game| words.game_label(game)).unwrap_or_default();
    k.dropdown(Rect::new(x + indent + console_w + k.px(6.0), y, inner - indent - console_w - k.px(6.0), fh), &game, Hit::CallGame,
               hostable && dialog.hosting);
    y += fh;
    if !hostable {
        y += k.para(x + indent, y, inner - indent, &words.t("mp_call_no_games"), k.ui(9.0), pal.muted);
    }
    y += k.px(10.0);
    k.radio(x, y, inner, &words.t("mp_call_role_join"), !dialog.hosting, true, Hit::CallRole(false));
    let ready = !dialog.hosting || dialog.game.is_some();
    let call = words.t("mp_nearby_call");
    let call_w = k.button_w(&call, Kind::Gold, false);
    let by = frame.bottom() - pad - k.button_h(Kind::Gold);
    k.button(Rect::new(frame.right() - pad - call_w, by, call_w, k.button_h(Kind::Gold)), &call, Kind::Gold, Hit::CallGo, ready, None);
    let back = words.t("mp_back");
    let back_w = k.button_w(&back, Kind::Soft, false);
    k.button(Rect::new(x, by, back_w, k.button_h(Kind::Soft)), &back, Kind::Soft, Hit::CallBack, true, None);
}
