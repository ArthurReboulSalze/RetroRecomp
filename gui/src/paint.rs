//! What every part of the window draws with: the canvas, the text, the pictures, the palette and the screen's scale; and
//! the common pieces (buttons in their styles, fields with a list, scrollbars, the spinner).

use crate::gfx::{Canvas, Image, Rect, Under};
use crate::icons::{Icon, Icons};
use crate::modern::kit;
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

/// The body's text and the small one, in the window's style: « Moderne » writes a step larger. For the pieces laid out from the width of
/// their words; the others keep their points.
pub fn body_style(s: Scale, modern: bool) -> Style {
    if modern { kit::plain(s, kit::BODY) } else { Style::ui(s.pt(9.0)) }
}

pub fn small_style(s: Scale, modern: bool) -> Style {
    if modern { kit::plain(s, kit::SMALL) } else { Style::ui(s.pt(8.0)) }
}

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
    /// Lit by the keyboard's or the pad's place, not by the pointer: « Moderne » grows no line under it.
    pub keyed: bool,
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

    /// The shared pieces wear « Moderne » (`Canvas::modern`): each of them asks here, and draws as it always did when not.
    pub fn modern(&self) -> bool {
        self.c.modern
    }

    pub fn body(&self) -> Style {
        body_style(self.s, self.modern())
    }

    pub fn small(&self) -> Style {
        small_style(self.s, self.modern())
    }

    /// The window dimmed under what opens over it; `today`: how much, out of 255, in the other style.
    pub fn veil(&mut self, (width, height): (i32, i32), today: u32) {
        self.c.fill_alpha(Rect::new(0, 0, width, height), 0x000000, if self.modern() { 128 } else { today });
    }

    /// What a card's title is written in: small gold capitals, or in « Moderne » the words as they are, as large as `room` holds whole.
    pub fn title_style(&mut self, words: &str, room: i32) -> Style {
        if !self.modern() {
            return self.bold(9.0);
        }
        let sizes = [17.0, 16.0, 15.0, 14.0, 13.0].map(|px| kit::strong(self.s, px));
        sizes.into_iter().find(|style| self.text.width(words, *style) <= room).unwrap_or(sizes[4])
    }

    pub fn title_ink(&self) -> Rgb {
        if self.modern() { self.pal.text } else { self.pal.gold }
    }

    /// The side of a QR code drawn with modules of `module` pixels, its quiet margin of four modules included.
    pub fn code_side(code: &crate::qr::Code, module: i32) -> i32 {
        (code.side() as i32 + 8) * module
    }

    /// How many pixels a module of a QR code takes: whole ones at every scale, so that it stays sharp (three at 100 %: a code of 41 modules is about
    /// four centimetres wide, which a phone reads from where the player sits).
    pub fn code_module(&self) -> i32 {
        (3.0 * self.s.0).round().max(2.0) as i32
    }

    /// A QR code from (x, y): black on white with its quiet margin, whatever the theme (a coloured or inverted one is not read by every phone).
    pub fn code(&mut self, code: &crate::qr::Code, x: i32, y: i32, module: i32) {
        let side = Self::code_side(code, module);
        self.c.round_rect(Rect::new(x, y, side, side), module, 0xffffff);
        for row in 0..code.side() {
            for column in 0..code.side() {
                if code.dark(column, row) {
                    self.c.fill(Rect::new(x + (column as i32 + 4) * module, y + (row as i32 + 4) * module, module, module), 0x000000);
                }
            }
        }
    }

    /// A card's title from (x, y); its width.
    pub fn title(&mut self, words: &str, x: i32, y: i32, style: Style) -> i32 {
        let ink = self.title_ink();
        let words = if self.modern() { words.to_string() } else { words.to_uppercase() };
        self.text.draw(self.c, &words, x, y, style, ink)
    }

    /// The radius of a card's corners, in real pixels.
    pub fn card_radius(&self) -> i32 {
        self.px(if self.modern() { kit::CARD } else { CARD_RADIUS })
    }

    /// A card over the window (a dialog, a panel, a tooltip): `inside` with a one-pixel edge of `border`, its corners as round as
    /// Options › « Corners » asks (Arthur, 20 December 2026). « Moderne » has one edge and one ground for them all.
    pub fn card(&mut self, rect: Rect, border: Rgb, inside: Rgb) {
        if self.modern() {
            let t = self.tones();
            return self.boxed(rect, kit::CARD, t.line_strong, if inside == self.pal.panel || inside == self.pal.background { t.page } else { inside });
        }
        let radius = self.px(CARD_RADIUS);
        self.c.round_rect(rect, radius, inside);
        self.c.round_frame(rect, radius, 1, border);
    }

    /// The end of a card whose contents reach its edges (a picture, a scrollbar): its corners cut as `card` rounds them, over
    /// what `under` kept before it was drawn (`Canvas::corners_under` with `card_radius`), then its edge again.
    pub fn close_card(&mut self, rect: Rect, border: Rgb, under: &Under) {
        self.c.round_off(under);
        let (wide, border) = if self.modern() { (kit::hair(self.s), self.pal.border) } else { (1, border) };
        self.c.round_frame(rect, self.card_radius(), wide, border);
    }

    /// A block inside a card: `inside` with a one-pixel edge, square, or as round as `radius` asks in « Moderne ».
    pub fn block(&mut self, rect: Rect, edge: Rgb, inside: Rgb, radius: f32) {
        if self.modern() {
            return self.boxed(rect, radius, edge, inside);
        }
        self.c.fill(rect, edge);
        self.c.fill(rect.inset(1, 1), inside);
    }

    /// The ground of a list, its edge in `border`; what it gives back goes to `list_end` once the rows are drawn, for they reach the edges.
    pub fn list_ground(&mut self, rect: Rect, border: Rgb) -> Option<Under> {
        if !self.modern() {
            self.c.fill(rect, border);
            self.c.fill(rect.inset(1, 1), self.pal.field);
            return None;
        }
        let (t, line) = (self.tones(), kit::hair(self.s));
        self.boxed(rect, kit::LIST, t.line, t.inset);
        Some(self.c.corners_under(rect.inset(line, line), self.px(kit::LIST) - line))
    }

    pub fn list_end(&mut self, rect: Rect, under: Option<Under>) {
        if let Some(under) = under {
            self.c.round_off(&under);
            self.c.round_frame(rect, self.px(kit::LIST), kit::hair(self.s), self.pal.subtle_border);
        }
    }

    /// A list's row before its words: chosen, under the pointer, or at rest (`odd`: every other row is tinted; « Moderne » parts them by a
    /// thin line).
    pub fn row_ground(&mut self, rect: Rect, chosen: bool, lit: bool, odd: bool) {
        let pal = self.pal;
        if self.modern() {
            let (t, line) = (self.tones(), kit::hair(self.s));
            if chosen || lit {
                self.c.fill(rect, if chosen { t.soft } else { t.row_lit });
            }
            self.c.fill(Rect::new(rect.x, rect.bottom() - line, rect.w, line), t.faint);
        } else if chosen {
            self.c.fill(rect, pal.selected);
        } else if lit {
            self.c.fill(rect, pal.hover);
        } else if odd {
            self.c.fill(rect, pal.odd_row);
        }
    }

    /// The face of a button in `look` and `state`: its background and frame.
    pub fn button_face(&mut self, rect: Rect, look: Look, state: State) {
        if self.modern() {
            return self.modern_face(rect, look, state);
        }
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

    /// A button: its face, its words in the middle.
    pub fn button(&mut self, rect: Rect, words: &str, look: Look, state: State, style: Style) {
        self.button_face(rect, look, state);
        let ink = if state.disabled { self.pal.disabled } else if look == Look::Primary { self.pal.gold_text } else { self.pal.text };
        // « Moderne » writes its bright button's word bold, as long as it holds whole
        let bold = Style { bold: true, ..style };
        let style = if self.modern() && look == Look::Primary && self.text.width(words, bold) <= rect.w - self.px(8.0) { bold } else { style };
        self.text_centred(rect, words, style, ink);
    }

    /// « Moderne » draws its own thin picture where it has one.
    pub fn icon(&mut self, icon: Icon, colour: Rgb, size: i32, badge: bool, centre: (i32, i32)) {
        if let (true, Some((thin, whole))) = (self.modern(), kit::thin_of(icon)) {
            self.thin_whole(thin, colour, size as f32 / self.s.0, centre, whole);
            if badge {
                let (x, y) = (centre.0 as f32 + size as f32 * 0.36, centre.1 as f32 - size as f32 * 0.36);
                self.c.disc(x, y, 3.5 * self.s.0, self.pal.gold);
            }
            return;
        }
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
        let room = Self::field_room(self.s, field, self.modern()).w;
        let whole = words.iter().find(|word| self.text.width(word, style) <= room);
        whole.or(words.last()).cloned().unwrap_or_default()
    }

    /// Where a list's field writes its value: before its arrow.
    fn field_room(s: Scale, rect: Rect, modern: bool) -> Rect {
        if modern {
            // every list is at least 32 wider than its longest word: 30 around it leave it whole
            return Rect::new(rect.x + s.px(9.0), rect.y, rect.w - s.px(9.0) - s.px(21.0), rect.h);
        }
        Rect::new(rect.x + s.px(6.0), rect.y, rect.w - s.px(18.0) - s.px(8.0), rect.h)
    }

    /// A field that opens a list: its text and the small arrow at its right end.
    pub fn dropdown_field(&mut self, rect: Rect, text: &str, style: Style, state: State, background: Rgb) {
        let pal = self.pal;
        if self.modern() {
            let t = self.tones();
            let edge = if state.disabled { t.line } else if state.hover || state.pressed { t.line_strong } else { t.line };
            let lit = !state.disabled && (state.hover || state.pressed);
            self.boxed(rect, kit::FIELD, edge, if state.disabled { t.off } else { t.inset });
            if lit {
                self.lit_line(rect, kit::FIELD, t.accent);
            }
            let (ink, sign) = if state.disabled { (t.disabled, t.disabled) } else if lit { (t.text, t.accent) } else { (t.text, t.muted) };
            self.text_left(Self::field_room(self.s, rect, true), text, style, ink);
            return self.thin(crate::modern::pictures::Thin::Down, sign, 15.0, (rect.right() - self.px(13.0), rect.y + rect.h / 2));
        }
        let border = if state.disabled { pal.subtle_border } else if state.hover || state.pressed { pal.gold } else { pal.border };
        self.c.round_rect(rect, self.px(3.0), border);
        let inner = rect.inset(1, 1);
        self.c.round_rect(inner, self.px(3.0) - 1, background);
        let arrow = self.px(18.0);
        let ink = if state.disabled { pal.disabled } else { pal.text };
        self.text_left(Self::field_room(self.s, rect, false), text, style, ink);
        let (cx, cy) = (rect.right() - arrow / 2 - 1, rect.y + rect.h / 2);
        let size = self.px(4.0) as f32;
        let colour = if state.disabled { pal.disabled } else { pal.gold };
        self.c.line((cx as f32 - size, cy as f32 - size / 2.0), (cx as f32, cy as f32 + size / 2.0), self.s.0 * 1.6, colour);
        self.c.line((cx as f32, cy as f32 + size / 2.0), (cx as f32 + size, cy as f32 - size / 2.0), self.s.0 * 1.6, colour);
    }

    /// A vertical scrollbar in `track` showing `first`..`first + shown` of `total`.
    pub fn scrollbar(&mut self, track: Rect, first: f32, shown: f32, total: f32, hover: bool) {
        let pal = self.pal;
        if !self.modern() {
            self.c.fill(track, pal.field);
        }
        if total <= shown || total <= 0.0 {
            return;
        }
        let (top, height) = thumb(track, first, shown, total);
        if self.modern() {
            // thin, nothing behind it, clear of the round corners at both ends
            let width = self.px(5.0).min(track.w).max(2);
            let ends = self.px(3.0).min(height / 4);
            let bar = Rect::new(track.x + (track.w - width) / 2, top + ends, width, height - 2 * ends);
            return self.c.round_rect(bar, width / 2, if hover { pal.muted } else { pal.border });
        }
        let width = track.w - self.px(4.0);
        let thumb = Rect::new(track.x + (track.w - width) / 2, top, width, height);
        self.c.round_rect(thumb, width / 2, if hover { pal.muted } else { pal.border });
    }

    /// The spinner: an arc turning with `phase` (0..1).
    pub fn spinner(&mut self, centre: (i32, i32), radius: f32, phase: f32, colour: Rgb) {
        if self.modern() {
            let dim = self.tones().soft_line;
            return self.turning(centre, radius * 2.0 / self.s.0, Some(phase), colour, dim);
        }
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
