//! What « Moderne » draws with: its colours, all mixed from the theme's (the approved mock-up's table, 30 December 2026), its text sizes, its
//! buttons, its fields and its small signs. Sizes are design pixels; nothing here knows what a button does.

use super::pictures::Thin;
use crate::gfx::Rect;
use crate::icons::Icon;
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};
use crate::theme::{mix, Palette, Rgb};

/// The colours, by what they are for.
#[derive(Clone, Copy)]
pub struct Tones {
    /// The window and the side bar; the page, on the same ground; what is written in (lists, fields, the log).
    pub window: Rgb,
    pub page: Rgb,
    pub inset: Rgb,
    /// A field that cannot be written in now: apart from the page and from a live field, whatever the theme.
    pub off: Rgb,
    /// Something chosen or filled without being the accent, and the same under the pointer.
    pub control: Rgb,
    pub control_lit: Rgb,
    pub line: Rgb,
    pub line_strong: Rgb,
    /// Between two rows, on the lists; `bar_faint`: the same on the side bar (a light theme's lists are white: their line would vanish there).
    pub faint: Rgb,
    pub bar_faint: Rgb,
    pub text: Rgb,
    pub muted: Rgb,
    pub disabled: Rgb,
    pub accent: Rgb,
    pub accent_lit: Rgb,
    pub on_accent: Rgb,
    /// Tinted by the accent: the second button, a chosen row, a count.
    pub soft: Rgb,
    pub soft_lit: Rgb,
    pub soft_line: Rgb,
    pub bar_lit: Rgb,
    pub row_lit: Rgb,
    /// What opens over the page: a menu, a list, a hint.
    pub over: Rgb,
    pub error: Rgb,
    pub green: Rgb,
}

impl Tones {
    pub fn of(pal: &Palette) -> Tones {
        Tones {
            // one ground for the bar and the page (Arthur, 30 December 2026: no frame inside a frame): thin lines part them
            window: pal.header, page: pal.header, inset: pal.field, off: mix(pal.header, pal.button, 0.4), control: pal.button, control_lit: pal.hover,
            line: pal.subtle_border, line_strong: pal.border, faint: mix(pal.field, pal.subtle_border, 0.5), bar_faint: mix(pal.header, pal.subtle_border, 0.6),
            text: pal.text, muted: pal.muted, disabled: pal.disabled, accent: pal.gold, accent_lit: pal.gold_hover, on_accent: pal.gold_text,
            soft: pal.selected, soft_lit: mix(pal.selected, pal.gold, 0.12), soft_line: mix(pal.selected, pal.gold, 0.35),
            bar_lit: mix(pal.header, pal.button, 0.55), row_lit: mix(pal.field, pal.button, 0.4), over: mix(pal.background, pal.button, 0.45), error: pal.error, green: pal.green,
        }
    }
}

/// Text sizes in design pixels, not rounded to a whole pixel as `Scale::pt` does: the design has halves.
pub fn plain(s: Scale, px: f32) -> Style {
    Style::ui(px * s.0)
}

pub fn strong(s: Scale, px: f32) -> Style {
    Style::heavy(px * s.0)
}

/// The body's size, and the small one of captions.
pub const BODY: f32 = 13.0;
pub const SMALL: f32 = 12.0;

/// The radius of what the pages share: a card over the window, a list inside one, a button or a field, a line of a menu.
pub const CARD: f32 = 14.0;
pub const LIST: f32 = 12.0;
pub const FIELD: f32 = 10.0;
pub const LINE: f32 = 9.0;

/// The thin picture that stands for one of the window's, and whether its outline is filled; None: the window's own is kept.
pub fn thin_of(icon: Icon) -> Option<(Thin, bool)> {
    Some((match icon {
        Icon::AddRoms => Thin::AddRom,
        Icon::Folder => Thin::Folder,
        Icon::RomFolder => Thin::RomFolder,
        Icon::AddRomFolder | Icon::AddExeFolder => Thin::AddFolder,
        Icon::Clear => Thin::Clear,
        Icon::NewPaths => Thin::Paths,
        Icon::Options => Thin::Options,
        Icon::Info => Thin::Info,
        Icon::Help => Thin::Help,
        Icon::Download => Thin::Download,
        Icon::Report => Thin::Report,
        Icon::BookIn => Thin::Knowledge,
        Icon::Stop => Thin::Stop,
        Icon::Pause => Thin::Pause,
        Icon::Resume => Thin::Resume,
        Icon::RetryFailed => Thin::Retry,
        Icon::Play => Thin::Play,
        Icon::Refresh => Thin::Scan,
        Icon::Star => return Some((Thin::Star, true)),
        Icon::StarOutline => Thin::Star,
        Icon::Loupe => Thin::Search,
        Icon::Floppy => Thin::Disk,
        Icon::Cross => Thin::Cross,
        Icon::Globe => Thin::Globe,
        Icon::Sliders => Thin::Sliders,
        Icon::Chip => Thin::Convert,
        Icon::Swap => Thin::Swap,
        Icon::Palette => Thin::Palette,
        Icon::Picture => Thin::Image,
        Icon::Machine => Thin::Games,
        Icon::Drive => Thin::Drive,
        Icon::Person => Thin::User,
        Icon::Phone => Thin::Phone,
        _ => return None,
    }, false))
}

/// Small words with room between them: letters move by whole pixels, and at this size a space is no wider than the gap of two letters.
pub fn airy(s: Scale, words: &str) -> String {
    if s.0 < 1.25 { words.replace(' ', "  ") } else { words.to_string() }
}

/// One pixel of an edge at every scale.
pub fn hair(s: Scale) -> i32 {
    s.px(1.0).max(1)
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Kind {
    /// The one bright button of a page.
    Primary,
    /// The second choice, tinted.
    Tinted,
    /// An edge alone, on the ground given.
    Outlined(Rgb),
    Filled,
}

/// What a button says: its picture, its word (none: the picture alone), a count behind it.
pub struct Said<'a> {
    pub icon: Thin,
    pub word: &'a str,
    pub count: Option<String>,
    /// The word's size.
    pub px: f32,
}

const PICTURE: f32 = 18.0;
const GAP: f32 = 8.0;
const COUNT: f32 = 11.5;

/// The width a page's button needs to say its word whole.
/// `tight`: closer margins, where the line is short.
pub fn button_width(text: &mut Text, s: Scale, word: &str, count: Option<&str>, tight: bool) -> i32 {
    let counted = count.map_or(0, |count| s.px(GAP) + text.width(count, plain(s, COUNT)) + 2 * s.px(6.0));
    2 * s.px(if tight { 10.0 } else { 13.0 }) + s.px(PICTURE) + s.px(GAP) + text.width(word, plain(s, BODY)) + counted
}

/// « List | Front-end », the two views of the compiled games: the page of the games and the front-end draw the same one. Its height, one half's,
/// and in a half the margin, the picture and the gap before the word.
/// « List | Front-end »: a little higher than the buttons beside it (Arthur, 30 December 2026: it must catch the eye, lightly: these are the two
/// views of the games).
pub const SWITCH: f32 = 38.0;
const HALF: f32 = 32.0;
const HALF_MARGIN: f32 = 10.0;
const HALF_PICTURE: f32 = 15.0;
const HALF_GAP: f32 = 7.0;

/// The width of the switch with these words; empty ones: its two pictures alone.
pub fn view_switch_width(text: &mut Text, s: Scale, words: (&str, &str)) -> i32 {
    // (as wide as the word of the half that is on, which is bold: the switch does not change size with the view)
    let mut half = |word: &str| 2 * s.px(HALF_MARGIN) + s.px(HALF_PICTURE) + if word.is_empty() { 0 } else { s.px(HALF_GAP) + text.width(word, strong(s, BODY)) };
    half(words.0) + half(words.1) + 3 * s.px(2.0) + 2 * hair(s)
}

/// Its two halves in `rect`: what a click answers in. A place too narrow for the words has the pictures alone.
pub fn view_switch_halves(text: &mut Text, s: Scale, rect: Rect, words: (&str, &str)) -> (Rect, Rect) {
    let first = if rect.w < view_switch_width(text, s, words) { "" } else { words.0 };
    let (height, around) = (s.px(HALF), hair(s) + s.px(2.0));
    let left = 2 * s.px(HALF_MARGIN) + s.px(HALF_PICTURE) + if first.is_empty() { 0 } else { s.px(HALF_GAP) + text.width(first, strong(s, BODY)) };
    let list = Rect::new(rect.x + around, rect.y + (rect.h - height) / 2, left, height);
    let other = list.right() + s.px(2.0);
    (list, Rect::new(other, list.y, rect.right() - around - other, height))
}

impl Paint<'_, '_> {
    /// « List | Front-end » (`words`), the half that is on filled; `hover_other`: the pointer is on the other one.
    pub fn view_switch(&mut self, rect: Rect, front_end: bool, hover_other: bool, words: (&str, &str)) {
        let t = self.tones();
        let whole = rect.w >= view_switch_width(self.text, self.s, words);
        let (list, wall) = view_switch_halves(self.text, self.s, rect, words);
        self.boxed(rect, 12.0, t.line_strong, t.page);
        for (half, icon, word, on) in [(list, Thin::List, words.0, !front_end), (wall, Thin::FrontEnd, words.1, front_end)] {
            // the half that is on: filled with the accent, its words in the ink that reads on it, as the page's main button; the other one on the
            // quiet ground, its picture in the accent and its word in the full text colour: both are seen at a glance, and which is on
            if on {
                self.filled(half, 9.0, t.accent);
            } else if hover_other {
                self.filled(half, 9.0, t.control);
            }
            let ink = if on { t.on_accent } else { t.text };
            let side = self.px(HALF_PICTURE);
            let word = if whole { word } else { "" };
            let style = if on { strong(self.s, BODY) } else { plain(self.s, BODY) };
            // its picture and its word together in the middle of the half (the plain word is a little narrower than the room kept for the bold one)
            let said = side + if word.is_empty() { 0 } else { self.px(HALF_GAP) + self.text.width(word, style) };
            let left = half.x + (half.w - said) / 2;
            self.thin(icon, if on { t.on_accent } else { t.accent }, HALF_PICTURE, (left + side / 2, half.y + half.h / 2));
            let from = left + side + self.px(HALF_GAP);
            self.line_left(Rect::new(from, half.y, half.right() - from, half.h), word, style, ink);
        }
    }

    /// `thin`, turned by `turn` of a whole turn: a picture that goes round while its work does.
    pub fn thin_turned(&mut self, icon: Thin, colour: Rgb, size: f32, centre: (i32, i32), turn: f32) {
        let side = self.px(size).max(8);
        // read from the same picture three times as large, so that its lines stay as fine at every angle
        const FINER: i32 = 3;
        let large = side * FINER;
        let mask = self.icons.thin(icon, large as usize, false);
        let (sin, cos) = (turn * std::f32::consts::TAU).sin_cos();
        let middle = large as f32 / 2.0;
        for y in 0..side {
            for x in 0..side {
                let mut sum = 0;
                for at in 0..FINER * FINER {
                    let (dx, dy) = ((x * FINER + at % FINER) as f32 + 0.5 - middle, (y * FINER + at / FINER) as f32 + 0.5 - middle);
                    let (from_x, from_y) = ((dx * cos + dy * sin + middle).floor() as i32, (dy * cos - dx * sin + middle).floor() as i32);
                    if (0..large).contains(&from_x) && (0..large).contains(&from_y) {
                        sum += mask[(from_y * large + from_x) as usize] as u32;
                    }
                }
                let alpha = sum / (FINER * FINER) as u32;
                if alpha > 0 {
                    self.c.blend_pixel(centre.0 - side / 2 + x, centre.1 - side / 2 + y, colour, alpha);
                }
            }
        }
    }

    /// Something goes along a bar: alone while nothing is known, dim behind a share that can stand still a while; `seconds`: the window's clock.
    pub fn going(&mut self, track: Rect, known: bool, seconds: f32) {
        let t = self.tones();
        let way = track.w as f32 + track.w as f32 / 3.0;
        let from = (track.x as f32 + (seconds / 1.6).fract() * way - track.w as f32 / 3.0).round() as i32;
        let piece = Rect::new(from, track.y, track.w / 3, track.h).intersect(track);
        if piece.w >= track.h {
            self.c.round_rect(piece, track.h / 2, if known { t.soft_line } else { t.accent });
        }
    }

    pub fn tones(&self) -> Tones {
        Tones::of(&self.pal)
    }

    /// A shape with a one-pixel edge, its corners `radius` design pixels round.
    pub fn boxed(&mut self, rect: Rect, radius: f32, edge: Rgb, inside: Rgb) {
        let (radius, line) = (self.px(radius), hair(self.s));
        self.c.round_rect(rect, radius, edge);
        self.c.round_rect(rect.inset(line, line), (radius - line).max(0), inside);
    }

    /// A line whose colour and strength change along it: what parts two places without a frame. `stops`: (place 0 to 1, colour, strength 0 to
    /// 255), in order.
    pub fn shaded(&mut self, rect: Rect, upright: bool, stops: &[(f32, Rgb, u32)]) {
        let long = if upright { rect.h } else { rect.w };
        for at in 0..long {
            let place = at as f32 / (long - 1).max(1) as f32;
            let next = stops.iter().position(|stop| stop.0 >= place).unwrap_or(stops.len() - 1);
            let (a, b) = (stops[next.saturating_sub(1)], stops[next]);
            let share = if b.0 > a.0 { ((place - a.0) / (b.0 - a.0)).clamp(0.0, 1.0) } else { 0.0 };
            let strength = (a.2 as f32 + (b.2 as f32 - a.2 as f32) * share).round() as u32;
            let piece = if upright { Rect::new(rect.x, rect.y + at, rect.w, 1) } else { Rect::new(rect.x + at, rect.y, 1, rect.h) };
            self.c.fill_alpha(piece, mix(a.1, b.1, share), strength);
        }
    }

    /// Where a view that scrolls has no frame to end it: its last pixels dissolve into `ground`, at its head (`above`) or at its foot, so that no word or
    /// button is cut through in mid-air.
    pub fn dissolved(&mut self, view: Rect, above: bool, ground: Rgb) {
        let tall = self.px(18.0).min(view.h / 3);
        for row in 0..tall {
            // strongest at the very edge
            let strength = 255 * (tall - row) as u32 / tall.max(1) as u32;
            let y = if above { view.y + row } else { view.bottom() - 1 - row };
            self.c.fill_alpha(Rect::new(view.x, y, view.w, 1), ground, strength);
        }
    }

    /// Under the pointer: a short line of `colour` grows from the middle of the lower edge and fades at its ends (Arthur, 30 December 2026: a light
    /// move, a small line in the contrast colour). `radius`: the corners it stays between.
    pub fn lit_line(&mut self, rect: Rect, radius: f32, colour: Rgb) {
        self.lit_line_at(rect, radius, colour, 0.0);
    }

    /// The same, `lift` design pixels over the edge: inside a button filled with the accent, where a line on the edge itself would read as a notch.
    pub fn lit_line_at(&mut self, rect: Rect, radius: f32, colour: Rgb, lift: f32) {
        let half = ((rect.w / 2 - self.px(radius)).max(0) as f32 * 0.8 * self.c.lit).round() as i32;
        if half < 2 {
            return;
        }
        let wide = self.px(2.0).max(2);
        let place = Rect::new(rect.x + rect.w / 2 - half, rect.bottom() - wide - self.px(lift), 2 * half, wide);
        self.shaded(place, false, &[(0.0, colour, 0), (0.5, colour, 255), (1.0, colour, 0)]);
    }

    pub fn filled(&mut self, rect: Rect, radius: f32, inside: Rgb) {
        let radius = self.px(radius);
        self.c.round_rect(rect, radius, inside);
    }

    /// The face of a button of the shared pages (`Paint::button_face`): what is behind a plain one shows through it.
    pub fn modern_face(&mut self, rect: Rect, look: Look, state: State) {
        let (t, live) = (self.tones(), !state.disabled);
        let lit = live && (state.hover || state.pressed);
        match look {
            Look::Bare if lit => self.filled(rect, LINE, if state.pressed { t.control } else { t.bar_lit }),
            Look::Bare => {}
            Look::Primary => {
                self.filled(rect, FIELD, if !live { t.control } else if lit { t.accent_lit } else { t.accent });
                if lit && !state.keyed {
                    self.lit_line_at(rect, FIELD, t.on_accent, 4.0);
                }
            }
            Look::Convert if live => {
                self.boxed(rect, FIELD, t.soft_line, if lit { t.soft_lit } else { t.soft });
                if lit && !state.keyed {
                    self.lit_line(rect, FIELD, t.accent);
                }
            }
            _ => {
                if lit {
                    self.filled(rect, FIELD, if state.pressed { t.control_lit } else { t.control });
                }
                let (radius, wide) = (self.px(FIELD), hair(self.s));
                self.c.round_frame(rect, radius, wide, if live { if lit { t.line_strong } else { t.line } } else { mix(t.page, t.line, 0.6) });
                if lit && !state.keyed {
                    self.lit_line(rect, FIELD, t.accent);
                }
            }
        }
    }

    /// The keyboard's or the pad's place: an edge of two pixels in the accent, along the button's own corners.
    pub fn focus_ring(&mut self, rect: Rect, radius: f32) {
        let (radius, wide, colour) = (self.px(radius), self.px(2.0).max(2), self.pal.gold);
        self.c.round_frame(rect, radius, wide, colour);
    }

    /// A thin-line picture `size` design pixels wide, its middle at `centre`.
    pub fn thin(&mut self, icon: Thin, colour: Rgb, size: f32, centre: (i32, i32)) {
        self.thin_whole(icon, colour, size, centre, false);
    }

    /// The same, its outline filled too when `whole` (a favourite's star).
    pub fn thin_whole(&mut self, icon: Thin, colour: Rgb, size: f32, centre: (i32, i32), whole: bool) {
        let side = self.px(size).max(8) as usize;
        let mask = self.icons.thin(icon, side, whole);
        self.c.mask(mask, side, side, centre.0 - side as i32 / 2, centre.1 - side as i32 / 2, colour);
    }

    /// A button in one of the style's four faces; `focused`: the keyboard is on it.
    pub fn thin_button(&mut self, rect: Rect, kind: Kind, state: State, focused: bool, said: &Said) {
        let t = self.tones();
        let ground = if let Kind::Outlined(ground) = kind { ground } else { t.page };
        let lit = state.hover && !state.disabled;
        let (edge, inside, ink, picture, bold) = match (kind, state.disabled) {
            (Kind::Primary, false) => { let fill = if lit { t.accent_lit } else { t.accent }; (fill, fill, t.on_accent, t.on_accent, true) }
            (Kind::Primary, true) => (t.control, t.control, t.disabled, t.disabled, true),
            (Kind::Tinted, false) => (t.soft_line, if lit { t.soft_lit } else { t.soft }, t.text, t.accent, true),
            (Kind::Tinted, true) => (t.line, t.window, t.disabled, t.disabled, false),
            (Kind::Outlined(_), false) => (if lit { t.line_strong } else { t.line }, if state.pressed { t.control_lit } else if lit { t.control } else { ground }, t.text, if lit { t.accent } else { t.muted }, false),
            (Kind::Outlined(_), true) => (mix(ground, t.line, 0.6), ground, t.disabled, t.disabled, false),
            // (an edge of its own: on a light theme its ground is close to the page's)
            (Kind::Filled, false) => { let fill = if lit { t.control_lit } else { t.control }; (mix(fill, t.line_strong, 0.35), fill, t.text, if lit { t.accent } else { t.muted }, false) }
            (Kind::Filled, true) => (t.control, t.control, t.disabled, t.disabled, false),
        };
        let radius = if kind == Kind::Primary { 12.0 } else { 10.0 };
        let rect = if state.pressed && !state.disabled { Rect { y: rect.y + hair(self.s), ..rect } } else { rect };
        self.boxed(rect, radius, edge, inside);
        if lit && kind == Kind::Primary {
            self.lit_line_at(rect, radius, t.on_accent, 4.0);
        } else if lit {
            self.lit_line(rect, radius, t.accent);
        }
        if focused {
            self.focus_ring(rect, radius);
        }
        let side = self.px(PICTURE);
        if said.word.is_empty() {
            self.thin(said.icon, picture, PICTURE, rect.centre());
            return;
        }
        let style = if bold { strong(self.s, said.px) } else { plain(self.s, said.px) };
        let (gap, small) = (self.px(GAP), plain(self.s, COUNT));
        let chip = said.count.as_ref().map(|count| (count.clone(), self.text.width(count, small) + 2 * self.px(6.0)));
        let counted = chip.as_ref().map_or(0, |(_, w)| gap + w);
        // a long word takes from the margins first: it is cut only when they are gone
        let room = (rect.w - 2 * self.px(8.0) - side - gap - counted).max(0);
        let word = self.text.elide(said.word, room, style);
        let wide = self.text.width(&word, style);
        let mut x = rect.x + (rect.w - side - gap - wide - counted) / 2;
        let middle = rect.y + rect.h / 2;
        self.thin(said.icon, picture, PICTURE, (x + side / 2, middle));
        x += side + gap;
        let line = self.text.line_height(style);
        x += self.text.draw(self.c, &word, x, rect.y + (rect.h - line) / 2 - hair(self.s), style, ink);
        if let Some((count, w)) = chip {
            let h = self.text.line_height(small);
            let place = Rect::new(x + gap, middle - h / 2, w, h);
            self.c.round_rect(place, h / 2, if inside == t.page { t.control } else { t.page });
            self.text_centred(place, &count, small, if state.disabled { t.disabled } else { t.text });
        }
    }

    /// A filter on or off: its picture filled and the whole tinted while it is on.
    pub fn chip(&mut self, rect: Rect, icon: Thin, words: &str, on: bool, state: State) {
        let t = self.tones();
        let (edge, inside) = if on { (t.soft_line, t.soft) } else { (if state.hover { t.line_strong } else { t.line }, t.page) };
        self.boxed(rect, 10.0, edge, inside);
        if state.hover && !state.disabled {
            self.lit_line(rect, 10.0, t.accent);
        }
        let middle = rect.y + rect.h / 2;
        if rect.w <= rect.h + self.px(4.0) {
            // no room for its words: its picture alone (its hint says them)
            return self.thin_whole(icon, if on || state.hover { t.accent } else { t.muted }, 16.0, rect.centre(), on);
        }
        self.thin_whole(icon, if on || state.hover { t.accent } else { t.muted }, 16.0, (rect.x + self.px(19.0), middle), on);
        let style = plain(self.s, BODY);
        self.line_left(Rect::new(rect.x + self.px(33.0), rect.y, rect.w - self.px(39.0), rect.h), words, style, t.text);
    }

    /// A picture alone that acts: no edge, lit under the pointer. `on`: what it stands for is on.
    pub fn thin_tool(&mut self, rect: Rect, icon: Thin, size: f32, on: bool, state: State) {
        let t = self.tones();
        if state.hover && !state.disabled {
            self.filled(rect, 9.0, if state.pressed { t.control } else { t.bar_lit });
        }
        let ink = if state.disabled { t.disabled } else if state.hover { t.accent } else if on { t.text } else { t.muted };
        self.thin(icon, ink, size, rect.centre());
    }

    /// A word beside its picture, its middle at the picture's (a line's height has a spare pixel under it).
    pub fn line_left(&mut self, rect: Rect, words: &str, style: Style, colour: Rgb) {
        self.text_left(Rect { y: rect.y - hair(self.s), ..rect }, words, style, colour);
    }

    /// A small dot with a ring of what is behind it: something is on, or new.
    pub fn dot(&mut self, centre: (i32, i32), colour: Rgb, behind: Rgb) {
        let (x, y, k) = (centre.0 as f32, centre.1 as f32, self.s.0);
        self.c.disc(x, y, 5.5 * k, behind);
        self.c.disc(x, y, 3.5 * k, colour);
    }

    /// A field that opens a list.
    pub fn thin_field(&mut self, rect: Rect, words: &str, state: State) {
        let t = self.tones();
        let edge = if state.disabled { t.line } else if state.hover || state.pressed { t.line_strong } else { t.line };
        self.boxed(rect, 10.0, edge, t.inset);
        let lit = state.hover && !state.disabled;
        if lit {
            self.lit_line(rect, 10.0, t.accent);
        }
        let ink = if state.disabled { t.disabled } else { t.text };
        let style = plain(self.s, BODY);
        let left = self.px(12.0);
        self.text_left(Rect::new(rect.x + left, rect.y, rect.w - left - self.px(30.0), rect.h), words, style, ink);
        self.thin(Thin::Down, if state.disabled { t.disabled } else if lit { t.accent } else { t.muted }, 15.0, (rect.right() - self.px(17.0), rect.y + rect.h / 2));
    }

    /// Something turns: a full circle dim, a quarter of it lit and going round; `phase` None: it waits.
    pub fn turning(&mut self, centre: (i32, i32), across: f32, phase: Option<f32>, colour: Rgb, dim: Rgb) {
        let (x, y) = (centre.0 as f32, centre.1 as f32);
        let (radius, wide) = (across * self.s.0 / 2.0, 2.0 * self.s.0);
        self.c.ring(x, y, radius, wide, dim);
        self.arc((x, y), radius - wide / 2.0, wide, phase.unwrap_or(0.0) - 0.375, 0.25, colour);
    }

    /// A share of a circle from the turn `from` (0: the right, going down), its ends round.
    pub fn arc(&mut self, centre: (f32, f32), radius: f32, wide: f32, from: f32, share: f32, colour: Rgb) {
        let steps = ((radius * share * 3.0).ceil() as i32).clamp(3, 90);
        let at = |step: i32| {
            let angle = (from + share * step as f32 / steps as f32) * std::f32::consts::TAU;
            (centre.0 + radius * angle.cos(), centre.1 + radius * angle.sin())
        };
        for step in 0..steps {
            self.c.line(at(step), at(step + 1), wide, colour);
        }
    }

    /// A bar and how much of it is full, the failures' part behind the rest.
    pub fn track(&mut self, rect: Rect, good: f32, done: f32) {
        let t = self.tones();
        self.c.round_rect(rect, rect.h / 2, t.line);
        for (share, colour) in [(if done > good { done } else { 0.0 }, t.error), (good, t.accent)] {
            if share > 0.0 {
                let w = ((rect.w as f32 * share.min(1.0)).round() as i32).max(rect.h);
                self.c.round_rect(Rect::new(rect.x, rect.y, w, rect.h), rect.h / 2, colour);
            }
        }
    }

    /// A frame of rounded dashes: here something can be dropped.
    pub fn dashes(&mut self, rect: Rect, radius: f32, colour: Rgb) {
        let k = self.s.0;
        let (r, wide) = (radius * k, 1.5 * k);
        let (x0, y0, x1, y1) = (rect.x as f32 + wide, rect.y as f32 + wide, rect.right() as f32 - wide, rect.bottom() as f32 - wide);
        // the way round, as one line of points a pixel apart, then every other dash of it
        let mut way: Vec<(f32, f32)> = Vec::new();
        let side = |way: &mut Vec<(f32, f32)>, a: (f32, f32), b: (f32, f32)| {
            let steps = ((b.0 - a.0).abs() + (b.1 - a.1).abs()).max(1.0) as i32;
            way.extend((0..steps).map(|n| (a.0 + (b.0 - a.0) * n as f32 / steps as f32, a.1 + (b.1 - a.1) * n as f32 / steps as f32)));
        };
        let corner = |way: &mut Vec<(f32, f32)>, x: f32, y: f32, from: f32| {
            let steps = (r * 1.6).max(2.0) as i32;
            way.extend((0..steps).map(|n| (from + 0.25 * n as f32 / steps as f32) * std::f32::consts::TAU).map(|a| (x + r * a.cos(), y + r * a.sin())));
        };
        side(&mut way, (x0 + r, y0), (x1 - r, y0));
        corner(&mut way, x1 - r, y0 + r, 0.75);
        side(&mut way, (x1, y0 + r), (x1, y1 - r));
        corner(&mut way, x1 - r, y1 - r, 0.0);
        side(&mut way, (x1 - r, y1), (x0 + r, y1));
        corner(&mut way, x0 + r, y1 - r, 0.25);
        side(&mut way, (x0, y1 - r), (x0, y0 + r));
        corner(&mut way, x0 + r, y0 + r, 0.5);
        let dash = (5.0 * k).max(3.0) as usize;
        for piece in way.chunks(2 * dash) {
            let end = piece[(dash - 1).min(piece.len() - 1)];
            self.c.line(piece[0], end, wide, colour);
        }
    }
}
