//! What every part of the window draws with: the canvas, the text, the pictures, the palette and the screen's scale; and
//! the common pieces (buttons in their styles, fields with a list, scrollbars, the spinner).

use crate::gfx::{Canvas, Image, Rect, Under};
use crate::icons::{Icon, Icons};
use crate::text::{Style, Text};
use crate::theme::{Palette, Rgb};

/// Sizes are written in design pixels (96 dpi) and multiplied by the screen's scale.
#[derive(Clone, Copy)]
pub struct Scale(pub f32);

impl Scale {
    #[inline]
    pub fn px(self, value: f32) -> i32 {
        (value * self.0).round() as i32
    }
    /// A font size in points as pixels (Tk's points: 96/72 px each at 100 %).
    #[inline]
    pub fn pt(self, points: f32) -> f32 {
        (points * 96.0 / 72.0 * self.0).round()
    }
}

/// The usual radius of a card's corners, in design pixels (`Paint::card`).
pub const CARD_RADIUS: f32 = 8.0;

pub struct Paint<'a, 'b> {
    pub c: &'a mut Canvas<'b>,
    pub text: &'a mut Text,
    pub icons: &'a mut Icons,
    pub pal: Palette,
    pub s: Scale,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Look {
    /// A dark button with a light picture.
    Plain,
    /// The gold-framed Convert button.
    Convert,
    /// A picture alone with no frame (Report a problem).
    Bare,
    /// A gold button with dark text (the main choice of a dialog).
    Primary,
}

#[derive(Clone, Copy, Default)]
pub struct State {
    pub hover: bool,
    pub pressed: bool,
    pub disabled: bool,
}

impl Paint<'_, '_> {
    pub fn px(&self, value: f32) -> i32 {
        self.s.px(value)
    }

    pub fn ui(&self, points: f32) -> Style {
        Style::ui(self.s.pt(points))
    }

    pub fn bold(&self, points: f32) -> Style {
        Style::bold(self.s.pt(points))
    }

    /// A card over the window (a dialog, a panel, a tooltip): `inside` with a one-pixel edge of `border`, its corners as round as
    /// Options › « Corners » asks (Arthur, 20 December 2026).
    pub fn card(&mut self, rect: Rect, border: Rgb, inside: Rgb) {
        let radius = self.px(CARD_RADIUS);
        self.c.round_rect(rect, radius, inside);
        self.c.round_frame(rect, radius, 1, border);
    }

    /// The end of a card whose contents reach its edges (a picture, a scrollbar): its corners cut as `card` rounds them, over
    /// what `under` kept before it was drawn (`Canvas::corners_under` with `CARD_RADIUS`), then its edge again.
    pub fn close_card(&mut self, rect: Rect, border: Rgb, under: &Under) {
        self.c.round_off(under);
        self.c.round_frame(rect, self.px(CARD_RADIUS), 1, border);
    }

    /// The face of a button in `look` and `state`: its background and frame.
    pub fn button_face(&mut self, rect: Rect, look: Look, state: State) {
        let pal = self.pal;
        let radius = self.px(4.0);
        match look {
            Look::Bare => {
                if state.hover && !state.disabled {
                    self.c.round_rect(rect, radius, pal.button);
                }
            }
            Look::Primary => {
                let fill = if state.disabled { pal.button } else if state.hover || state.pressed { pal.gold_hover } else { pal.gold };
                self.c.round_rect(rect, radius, fill);
            }
            _ => {
                let fill = if state.disabled { pal.button } else if state.pressed { pal.selected } else if state.hover { pal.hover } else { pal.button };
                let border = match look {
                    Look::Convert if !state.disabled => pal.gold,
                    _ if state.hover && !state.disabled => pal.gold,
                    _ => pal.border,
                };
                self.c.round_rect(rect, radius, border);
                let inner = rect.inset(self.px(1.0).max(1), self.px(1.0).max(1));
                self.c.round_rect(inner, (radius - 1).max(0), fill);
                if look == Look::Convert && !state.disabled {
                    self.c.round_frame(rect, radius, self.px(2.0).max(1), pal.gold);
                }
            }
        }
    }

    pub fn icon(&mut self, icon: Icon, colour: Rgb, size: i32, badge: bool, centre: (i32, i32)) {
        let image = self.icons.get(icon, colour, size.max(1) as u32, badge);
        let (x, y) = (centre.0 - image.width as i32 / 2, centre.1 - image.height as i32 / 2);
        let image: &Image = image;
        self.c.image(image, x, y);
    }

    /// A text centred in `rect`, elided to fit.
    pub fn text_centred(&mut self, rect: Rect, text: &str, style: Style, colour: Rgb) {
        let shown = self.text.elide(text, rect.w, style);
        let width = self.text.width(&shown, style);
        let height = self.text.line_height(style);
        self.text.draw(self.c, &shown, rect.x + (rect.w - width) / 2, rect.y + (rect.h - height) / 2, style, colour);
    }

    /// A text left-aligned in `rect`, vertically centred, elided to fit.
    pub fn text_left(&mut self, rect: Rect, text: &str, style: Style, colour: Rgb) {
        let shown = self.text.elide(text, rect.w, style);
        let height = self.text.line_height(style);
        self.text.draw(self.c, &shown, rect.x, rect.y + (rect.h - height) / 2, style, colour);
    }

    pub fn text_right(&mut self, right: i32, y: i32, room: i32, text: &str, style: Style, colour: Rgb) -> i32 {
        let shown = self.text.elide(text, room, style);
        let width = self.text.width(&shown, style);
        self.text.draw(self.c, &shown, right - width, y, style, colour);
        width
    }

    /// Wrapped text from the top of `rect`; returns the height used. Lines past the bottom are left out.
    pub fn paragraph(&mut self, rect: Rect, text: &str, style: Style, colour: Rgb) -> i32 {
        let line = self.text.line_height(style);
        let mut y = rect.y;
        for shown in self.text.wrap(text, rect.w, style) {
            if y + line > rect.bottom() {
                break;
            }
            self.text.draw(self.c, &shown, rect.x, y, style, colour);
            y += line;
        }
        y - rect.y
    }

    /// The first of `words` whole in the field of a list, else the last one (dropdown_field cuts it).
    pub fn fullest(&mut self, words: &[String], style: Style, field: Rect) -> String {
        let room = Self::field_room(self.s, field).w;
        let whole = words.iter().find(|word| self.text.width(word, style) <= room);
        whole.or(words.last()).cloned().unwrap_or_default()
    }

    /// Where a list's field writes its value: before its arrow.
    fn field_room(s: Scale, rect: Rect) -> Rect {
        Rect::new(rect.x + s.px(6.0), rect.y, rect.w - s.px(18.0) - s.px(8.0), rect.h)
    }

    /// A field that opens a list: its text and the small arrow at its right end.
    pub fn dropdown_field(&mut self, rect: Rect, text: &str, style: Style, state: State, background: Rgb) {
        let pal = self.pal;
        let border = if state.disabled { pal.subtle_border } else if state.hover || state.pressed { pal.gold } else { pal.border };
        self.c.round_rect(rect, self.px(3.0), border);
        let inner = rect.inset(1, 1);
        self.c.round_rect(inner, self.px(3.0) - 1, background);
        let arrow = self.px(18.0);
        let ink = if state.disabled { pal.disabled } else { pal.text };
        self.text_left(Self::field_room(self.s, rect), text, style, ink);
        let (cx, cy) = (rect.right() - arrow / 2 - 1, rect.y + rect.h / 2);
        let size = self.px(4.0) as f32;
        let colour = if state.disabled { pal.disabled } else { pal.gold };
        self.c.line((cx as f32 - size, cy as f32 - size / 2.0), (cx as f32, cy as f32 + size / 2.0), self.s.0 * 1.6, colour);
        self.c.line((cx as f32, cy as f32 + size / 2.0), (cx as f32 + size, cy as f32 - size / 2.0), self.s.0 * 1.6, colour);
    }

    /// A vertical scrollbar in `track` showing `first`..`first + shown` of `total`.
    pub fn scrollbar(&mut self, track: Rect, first: f32, shown: f32, total: f32, hover: bool) {
        let pal = self.pal;
        self.c.fill(track, pal.field);
        if total <= shown || total <= 0.0 {
            return;
        }
        let (top, height) = thumb(track, first, shown, total);
        let width = track.w - self.px(4.0);
        let thumb = Rect::new(track.x + (track.w - width) / 2, top, width, height);
        self.c.round_rect(thumb, width / 2, if hover { pal.muted } else { pal.border });
    }

    /// The spinner: an arc turning with `phase` (0..1).
    pub fn spinner(&mut self, centre: (i32, i32), radius: f32, phase: f32, colour: Rgb) {
        let start = phase * std::f32::consts::TAU;
        let steps = 14;
        for step in 0..steps {
            let a = start + step as f32 / steps as f32 * 4.4;
            let b = start + (step + 1) as f32 / steps as f32 * 4.4;
            let point = |angle: f32| (centre.0 as f32 + radius * angle.cos(), centre.1 as f32 + radius * angle.sin());
            self.c.line(point(a), point(b), (radius / 3.5).max(1.5), colour);
        }
    }

    /// The small chevron « › » (no font subset carries it).
    pub fn chevron(&mut self, centre: (i32, i32), size: f32, colour: Rgb) {
        let (x, y) = (centre.0 as f32, centre.1 as f32);
        self.c.line((x - size / 3.0, y - size / 2.0), (x + size / 3.0, y), self.s.0 * 1.6, colour);
        self.c.line((x + size / 3.0, y), (x - size / 3.0, y + size / 2.0), self.s.0 * 1.6, colour);
    }
}

/// The thumb's top and height in a scrollbar `track`.
pub fn thumb(track: Rect, first: f32, shown: f32, total: f32) -> (i32, i32) {
    let height = ((shown / total) * track.h as f32).max(track.w as f32 * 1.5).min(track.h as f32);
    let room = track.h as f32 - height;
    let top = track.y as f32 + if total > shown { first / (total - shown) * room } else { 0.0 };
    (top.round() as i32, height.round() as i32)
}
