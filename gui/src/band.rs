//! The middle of the header band (Arthur's mock-ups of 14 December 2026): four slanted tiles, Recomp., Play, Front-end and
//! Multi, each a drawing (its name is in its hint), then the radio sign with its ON / OFF switch. The tiles run the band's whole
//! height, as if it had cut them: neither top nor bottom, one slanted line between two neighbours and one at each end, fading
//! toward its top and its foot. At rest every tile is the band itself under a gold drawing with a touch of the text's colour.
//! Under the pointer the drawing plays, a light of amber rises from the tile's foot row by row and the drawing turns pale gold,
//! both in whole steps as a console fades its palette (Arthur, 21 December 2026: the gold block and its drawing in negative
//! weighed too much). The present page has a
//! gold bar under its tile, which slides to the next page; the open multiplayer pane has three strokes, which come out of that
//! bar. The drawings are our own, in sharp cells of one design pixel, drawn at the size they are shown (raster.rs).

use crate::app::Ui;
use crate::band_motion::{self as motion, share, smooth, swell, Pose};
use crate::gfx::{Image, Rect};
use crate::icons::Icon;
use crate::paint::{Paint, Scale};
use crate::raster::{Fill, Pic};
use crate::theme::{mix, Rgb};
use crate::view::{Btn, Target};

/// The tiles, left to right, each with its drawing. No word under it (Arthur, 14 Dec 2026, on trying them): the hint names it.
pub const TILES: [(Btn, Icon); 4] = [
    (Btn::Queue, Icon::TileRecomp),
    (Btn::Library, Icon::TilePlay),
    (Btn::FrontEnd, Icon::TileFrontEnd),
    (Btn::Multiplayer, Icon::TileMulti),
];

/// How far a tile is from the next, and how far its top leans to the right.
const STEP: f32 = 71.0;
const SLANT: f32 = 41.0;
/// The slanted lines, and the share of their height they take to fade in from each end.
const LINE: f32 = 1.25;
const FADE: f32 = 0.38;
/// The radio sign (its drawing's own size) and its switch, smaller than the tiles and upright: the mast stands on the middle of
/// the switch, NEAR over it (Arthur, 23 December 2026).
const SIGN: (f32, f32) = (20.0, 20.0);
const SWITCH: (f32, f32) = (28.0, 11.0);
const NEAR: f32 = 1.0;
/// Between the switch and the player's place and name; and the least room kept after the last slanted line's foot.
const APART: f32 = 16.0;
/// The phone over its own switch, right of the radio sign (Arthur, 28 December 2026: the two read as one pair): its drawing, the room
/// between the two, and from the pair to the player's name, a little less than for the sign alone, so that the narrowest window keeps all.
const PHONE: (f32, f32) = (12.0, 20.0);
const BESIDE: f32 = 10.0;
const PAIR_APART: f32 = 12.0;
const GROUP: f32 = 80.0;
/// A lit tile's light, row by row from its foot up: each row's share of the gold over the band, as a console draws a gradient;
/// each row's height. It keeps CLEAR from the slanted lines, which stay whole over it.
const RISE: [f32; 6] = [0.55, 0.42, 0.31, 0.22, 0.14, 0.07];
const ROW: f32 = 4.0;
const CLEAR: f32 = 2.0;
/// How far a lit tile's drawing goes from the gold toward the text's colour, and in how many steps.
const PALE: f32 = 0.55;
const PALE_STEPS: u32 = 4;
/// Where the page shown keeps its drawing, from the gold (0) to the pale gold (1).
const SHOWN: f32 = 0.5;
/// The marks at a tile's foot: the present page's bar, the three strokes of the open pane (the length of one, and from one to
/// the next), and their middle over the foot.
const BAR: (f32, f32) = (26.0, 3.0);
const STROKE: (f32, f32) = (7.0, 10.0);
const FOOT: f32 = 7.5;

/// `t` in `count` whole steps, as a console fades its palette: the first step at once, the last at the end.
fn stepped(t: f32, count: u32) -> f32 {
    (t.clamp(0.0, 1.0) * count as f32).ceil() / count as f32
}

#[derive(Clone, Default, Debug)]
pub struct Band {
    /// Each tile's button and box; the box leans: `slant` of its width is the lean of its top.
    pub tiles: Vec<(Btn, Rect)>,
    pub slant: i32,
    /// The radio sign and, under it, its switch: one button.
    pub visible: Rect,
    pub sign: Rect,
    pub switch: Rect,
    /// The phone and its switch: two buttons, the card and whether this PC serves its games. None where no game is made for Android.
    pub phone: Option<(Rect, Rect)>,
}

/// The least width of the whole group: the tiles, the radio sign and its switch, the phone and its own.
pub fn width(s: Scale, phone: bool) -> i32 {
    4 * s.px(STEP) + s.px(GROUP) + if phone { s.px(SWITCH.0) + s.px(BESIDE) - s.px(APART) + s.px(PAIR_APART) } else { 0 }
}

/// The tiles from `left`, beside the lettering; the radio sign and its switch left of the player's first two lines (the place and
/// the name, the title), at the middle of their height, so they follow a longer name (Arthur, 23 December 2026).
pub fn layout(s: Scale, header: Rect, left: i32, corner: &crate::account::Corner, phone: bool) -> Band {
    let (step, slant) = (s.px(STEP), s.px(SLANT));
    let mut band = Band { slant, ..Band::default() };
    let mut x = left;
    for (btn, _) in TILES {
        band.tiles.push((btn, Rect::new(x, header.y, step + slant, header.h)));
        x += step;
    }
    let (w, h) = (s.px(SWITCH.0), s.px(SWITCH.1));
    let sign = (s.px(SIGN.0), s.px(SIGN.1));
    let tall = sign.1 + s.px(NEAR) + h;
    let top = (corner.first_lines() - tall / 2).min(header.bottom() - tall).max(header.y);
    let mut right = corner.left_beside(top, top + tall) - s.px(if phone { PAIR_APART } else { APART });
    if phone {
        let wide = s.px(PHONE.0);
        band.phone = Some((Rect::new(right - w + (w - wide) / 2, top, wide, s.px(PHONE.1)), Rect::new(right - w, top + tall - h, w, h)));
        right -= w + s.px(BESIDE);
    }
    band.visible = Rect::new(right - w, top, w, tall);
    band.sign = Rect::new(band.visible.x + (w - sign.0) / 2, top, sign.0, sign.1);
    band.switch = Rect::new(band.visible.x, band.visible.bottom() - h, w, h);
    band
}

impl Band {
    /// The tile or switch at a point: the tiles' boxes overlap, so a tile is hit inside its leaning sides only.
    pub fn hit(&self, x: i32, y: i32) -> Option<Btn> {
        let inside = |rect: &Rect| {
            let lean = self.slant * (rect.bottom() - y) / rect.h.max(1);
            rect.contains(x, y) && x >= rect.x + lean && x < rect.right() - self.slant + lean
        };
        self.tiles.iter().find(|(_, rect)| inside(rect)).map(|(btn, _)| *btn)
            .or_else(|| self.visible.contains(x, y).then_some(Btn::Visible))
            .or_else(|| self.phone.and_then(|(drawn, switch)| {
                let whole = Rect::new(switch.x, drawn.y, switch.w, switch.bottom() - drawn.y);
                whole.contains(x, y).then_some(if y >= switch.y { Btn::PhoneServe } else { Btn::Phone })
            }))
    }

    /// The middle of a tile's width at `y`, along its lean.
    fn middle(&self, rect: Rect, y: i32) -> i32 {
        rect.x + (rect.w - self.slant) / 2 + self.slant * (rect.bottom() - y) / rect.h.max(1)
    }
}

/// The button the Tab key goes to from `at`: the tiles then the radio's switch, the phone and its own where it is (`phone`), round; none lit, the first (the last with Shift).
pub fn next(at: Option<Btn>, back: bool, phone: bool) -> Option<Btn> {
    let all = [Btn::Queue, Btn::Library, Btn::FrontEnd, Btn::Multiplayer, Btn::Visible, Btn::Phone, Btn::PhoneServe];
    after(&all[..if phone { 7 } else { 5 }], at, back)
}

/// The same in the window as it stands: « Moderne » has an order of its own, of the buttons that are on screen (modern.rs).
pub fn next_in(ui: &Ui, l: &crate::view::Layout, at: Option<Btn>, back: bool) -> Option<Btn> {
    match &l.modern {
        Some(_) => after(&crate::modern::stops(l), at, back),
        None => next(at, back, ui.phone.offered),
    }
}

fn after(all: &[Btn], at: Option<Btn>, back: bool) -> Option<Btn> {
    let at = at.and_then(|btn| all.iter().position(|found| *found == btn));
    all.get(match (at, back) {
        (None, false) => 0,
        (None, true) => all.len().saturating_sub(1),
        (Some(at), false) => (at + 1) % all.len(),
        (Some(at), true) => (at + all.len() - 1) % all.len(),
    }).copied()
}

/// The page this button leads to is the one shown.
pub fn present(ui: &Ui, btn: Btn) -> bool {
    match btn {
        Btn::Multiplayer => ui.mp_shown() || ui.multi_shown(),
        Btn::FrontEnd => ui.wall.open,
        Btn::Library => ui.games.open && !ui.options_open && !ui.wall.open,
        Btn::Queue => !ui.games.open && !ui.options_open && !ui.wall.open,
        _ => false,
    }
}

/// What stands at a tile's foot.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Mark {
    None,
    /// The page shown: one bar, which slides from a page to the next.
    Bar,
    /// The multiplayer pane, open beside the page: a mark of its own, that of something turned on and not of a page.
    Strokes,
}

pub fn mark(ui: &Ui, btn: Btn) -> Mark {
    match (present(ui, btn), btn) {
        (false, _) => Mark::None,
        (true, Btn::Multiplayer) => Mark::Strokes,
        (true, _) => Mark::Bar,
    }
}

/// The tile the bar is under, counted from the first; none on a page that has no tile (Options).
pub fn shown(ui: &Ui) -> Option<usize> {
    TILES.iter().position(|(btn, _)| mark(ui, *btn) == Mark::Bar)
}

/// What is lit in the band: a tile under the pointer or with the keyboard's focus, the radio when it is on.
pub fn lit(ui: &Ui) -> [bool; motion::PARTS] {
    let on = |btn: Btn| ui.enabled(btn) && (ui.hover == Some(Target::Button(btn)) || ui.band_focus == Some(btn));
    [on(Btn::Queue), on(Btn::Library), on(Btn::FrontEnd), on(Btn::Multiplayer), ui.visible]
}

/// The gold of a lit tile's light: the theme's, the brighter one while the tile is held.
fn gilt(ui: &Ui, btn: Btn, pal: &crate::theme::Palette) -> Rgb {
    let target = Some(Target::Button(btn));
    if ui.hover == target && ui.pressed == target { pal.gold_hover } else { pal.gold }
}

/// The ink of a tile's drawing: the gold at rest, pale gold once its light has risen (`tint` 0 to 1), in whole steps. The page
/// shown keeps it half way, a touch whiter than the others (Arthur, 21 December 2026).
pub fn ink_of(ui: &Ui, btn: Btn, tint: f32, pal: &crate::theme::Palette) -> Rgb {
    if !ui.enabled(btn) {
        return pal.disabled;
    }
    let tint = if present(ui, btn) { tint.max(SHOWN) } else { tint };
    mix(pal.gold, mix(pal.gold, pal.text, PALE), stepped(tint, PALE_STEPS))
}

/// The touch of another colour in each drawing: the text's, white on a dark theme and dark on a light one; it stays what it is
/// when the tile is lit.
pub fn touch(ui: &Ui, btn: Btn, pal: &crate::theme::Palette) -> Rgb {
    if ui.enabled(btn) { pal.text } else { pal.disabled }
}

/// One picture of a drawing: in `room` px of its own around it, since a part may go a little past its box.
fn posed(icon: Icon, size: i32, room: i32, pose: &Pose) -> Image {
    let (width, height) = icon.design();
    let scale = size as f64 / width;
    let tall = (height * scale).round().max(1.0) as i32;
    let mut p = Pic::new((size + 2 * room) as usize, (tall + 2 * room) as usize, pose.after, scale);
    p.shift = (room as f64, room as f64);
    draw(icon, &mut p, Some(pose));
    p.image()
}

/// The picture of a tile or the radio sign, as it rests or as it plays.
fn picture(ui: &Ui, part: usize, icon: Icon, mut pose: Pose, size: i32, centre: (i32, i32), p: &mut Paint) {
    // at rest: the end of a play, where everything has come back
    pose.time = ui.band_motion.play(part).unwrap_or(1.0);
    let image = posed(icon, size, p.px(8.0), &pose);
    p.c.image(&image, centre.0 - image.width as i32 / 2, centre.1 - image.height as i32 / 2);
}

pub fn paint(ui: &Ui, band: &Band, p: &mut Paint) {
    let pal = p.pal;
    let (Some((_, first)), Some((_, last))) = (band.tiles.first().copied(), band.tiles.last().copied()) else { return };
    // a lit tile's light, under its lines; the page shown keeps its own (Arthur, 21 December 2026: a mark of the click)
    let tint = |part: usize, btn: Btn| if ui.enabled(btn) { ui.band_motion.tint(part) } else { 0.0 };
    for (part, (btn, rect)) in band.tiles.iter().enumerate() {
        let risen = if ui.enabled(*btn) && present(ui, *btn) { 1.0 } else { tint(part, *btn) };
        if let Some(light) = footlight(*rect, band.slant, p.s, risen, pal.header, gilt(ui, *btn, &pal)) {
            p.c.image(&light, rect.x, rect.y);
        }
    }
    // one line between two neighbours, one at each end
    let thick = LINE * p.s.0;
    let room = thick.ceil() as i32 + 1;
    let line = separator(band.slant, first.h, room, thick, pal.gold);
    for x in band.tiles.iter().map(|(_, rect)| rect.x).chain([last.right() - band.slant]) {
        p.c.image(&line, x - room, first.y);
    }
    let foot = first.bottom() - p.px(FOOT);
    let high = p.px(BAR.1).max(2);
    let pill = |p: &mut Paint, x: f32, wide: f32| {
        let (x, wide) = ((x - wide / 2.0).round() as i32, wide.round() as i32);
        p.c.round_rect(Rect::new(x, foot - high / 2, wide, high), high / 2, pal.gold);
    };
    // where the present page's bar rests
    let step = band.tiles.get(1).map_or(0, |(_, rect)| rect.x - first.x) as f32;
    let rest = |at: f32| band.middle(first, foot) as f32 + at * step;
    for (part, ((btn, rect), (_, icon))) in band.tiles.iter().zip(TILES).enumerate() {
        let size = p.px(icon.design().0 as f32);
        let cy = rect.centre().1;
        let behind = pal.header;
        // the drawing, the light of its play passing toward the text
        let ink = ink_of(ui, *btn, tint(part, *btn), &pal);
        let pose = Pose { time: 1.0, before: ink, after: ink, light: pal.text, behind, touch: touch(ui, *btn, &pal) };
        picture(ui, part, icon, pose, size, (band.middle(*rect, cy), cy), p);
        if *btn == Btn::Multiplayer && ui.visible && ui.nearby_count > 0 {
            count(p, (rect.right() - p.px(17.0), rect.y + p.px(12.0)), ui.nearby_count.min(99), behind);
        }
        if *btn != Btn::Multiplayer {
            continue;
        }
        let middle = band.middle(*rect, foot) as f32;
        // the pane's three strokes: they come out of the page's bar when it opens, and go back into it when it folds
        if let Some(ways) = ui.band_motion.strokes(mark(ui, *btn) == Mark::Strokes) {
            let from = shown(ui).map(|at| rest(at as f32));
            for (way, side) in ways.into_iter().zip([-1.0, 0.0, 1.0]) {
                let to = middle + side * p.s.0 * STROKE.1;
                if let Some(way) = way {
                    pill(p, from.map_or(to, |from| from + (to - from) * way), p.s.0 * STROKE.0);
                }
            }
        }
        // a room is open while the pane is folded: a green light at the tile's foot
        if ui.mp.role.is_some() && !present(ui, *btn) {
            p.c.disc(middle, foot as f32, p.s.0 * 5.5, behind);
            p.c.disc(middle, foot as f32, p.s.0 * 4.0, pal.green);
        }
    }
    // the present page's bar: under its tile, or on its way there
    if let Some((at, stretch)) = ui.band_motion.bar(shown(ui)) {
        pill(p, rest(at), p.s.0 * BAR.0 * stretch);
    }
    // the radio sign over its switch
    let target = Some(Target::Button(Btn::Visible));
    let (on, hover, focused) = (ui.visible, ui.hover == target, ui.band_focus == Some(Btn::Visible));
    let enabled = ui.enabled(Btn::Visible);
    let ink = if !enabled { pal.disabled } else if on { if hover { pal.gold_hover } else { pal.gold } } else if hover { pal.text } else { pal.muted };
    let pose = Pose { time: 1.0, before: pal.gold, after: ink, light: pal.text, behind: pal.header, touch: ink };
    picture(ui, motion::RADIO, Icon::Antenna, pose, band.sign.w, band.sign.centre(), p);
    switch(p, band.switch, &ui.strings.t(if on { "switch_on" } else { "switch_off" }), on, hover && enabled, focused);
    if let Some((drawn, switched)) = band.phone {
        let over = |btn: Btn| ui.hover == Some(Target::Button(btn));
        let (on, hover) = (ui.phone.serving, over(Btn::Phone) || ui.band_focus == Some(Btn::Phone));
        // grey while it is off, gold on, as the sign; a phone whose page is open lights the screen
        let ink = if on { if hover { pal.gold_hover } else { pal.gold } } else if hover { pal.text } else { pal.muted };
        let picture = still(Icon::Phone, drawn.w, ink, if ui.phone.here() { pal.text } else { ink });
        p.c.image(&picture, drawn.x, drawn.y);
        switch(p, switched, &ui.strings.t(if on { "switch_on" } else { "switch_off" }), on, over(Btn::PhoneServe), ui.band_focus == Some(Btn::PhoneServe));
    }
}

/// A drawing that does not play, in `ink`; its lit cells in `lit`, none when that is the ink itself.
fn still(icon: Icon, size: i32, ink: Rgb, lit: Rgb) -> Image {
    posed(icon, size, 0, &Pose { time: 1.0, before: ink, after: ink, light: ink, behind: ink, touch: lit })
}

/// A sign of the lists, a cell a design pixel.
pub fn sign(icon: Icon, s: Scale, ink: Rgb) -> Image {
    still(icon, s.px(icon.design().0 as f32), ink, ink)
}

/// The phone of its card: its screen is lit while it is connected.
pub fn phone_picture(p: &Paint, size: i32, here: bool) -> Image {
    let ink = if here { p.pal.text } else { p.pal.muted };
    still(Icon::BigPhone, size, ink, if here { p.pal.gold } else { ink })
}

/// The switch's size.
pub fn switch_size(s: Scale) -> (i32, i32) {
    (s.px(SWITCH.0), s.px(SWITCH.1))
}

/// The switch, in the band's own colours: its knob a small slab, its word on the side the knob leaves free (Arthur, 14 December 2026).
pub fn switch(p: &mut Paint, rect: Rect, word: &str, on: bool, hover: bool, focused: bool) {
    let pal = p.pal;
    let edge = if focused { pal.text } else if hover { if on { pal.gold_hover } else { pal.gold } } else if on { pal.gold } else { pal.border };
    let face = if on { mix(pal.header, pal.gold, 0.22) } else { pal.header };
    let thick = p.px(if focused { 2.0 } else { 1.0 }).max(1);
    let radius = |rect: Rect| rect.h / 3;       // the buttons' corners, as the player chose them (gfx::corner_radius)
    p.c.round_rect(rect, radius(rect), edge);
    let inside = rect.inset(thick, thick);
    p.c.round_rect(inside, radius(inside), face);
    let room = rect.inset(thick + p.px(1.0), thick + p.px(1.0));
    let base = p.px(7.0);
    let (knob, free) = if on { (room.right() - base, room.x) } else { (room.x, room.x + base) };
    let knob = Rect::new(knob, room.y, base, room.h);
    p.c.round_rect(knob, radius(knob), if on { if hover { pal.gold_hover } else { pal.gold } } else { pal.muted });
    // the word, in the middle of what the knob leaves
    let style = p.bold(5.0);
    p.text_centred(Rect::new(free, rect.y, room.w - base, rect.h), word, style, if on { pal.text } else { pal.muted });
}

impl Band {
    /// The place a moving part is drawn in again: a tile with its two lines, the radio sign, or the foot the marks move along.
    pub fn place(&self, part: usize, s: Scale) -> Rect {
        match (self.tiles.get(part), self.tiles.first(), self.tiles.last()) {
            (Some((_, rect)), _, _) => Rect::new(rect.x - s.px(3.0), rect.y, rect.w + 2 * s.px(3.0), rect.h),
            (None, Some((_, first)), Some((_, last))) if part == motion::MARKS => {
                let tall = s.px(FOOT + BAR.1 + 1.0);
                Rect::new(first.x - s.px(8.0), first.bottom() - tall, last.right() - first.x + 2 * s.px(8.0), tall)
            }
            _ => self.sign.inset(-s.px(8.0), -s.px(8.0)),
        }
    }
}

/// How many PCs are near, at the tile's top right corner.
fn count(p: &mut Paint, centre: (i32, i32), count: usize, around: Rgb) {
    let pal = p.pal;
    let style = p.bold(7.0);
    let text = count.to_string();
    let line = p.text.line_height(style);
    let w = (p.text.width(&text, style) + p.px(7.0)).max(line);
    let badge = Rect::new(centre.0 - w / 2, centre.1 - line / 2, w, line);
    p.c.round_rect(badge.inset(-p.px(1.0), -p.px(1.0)), line / 2 + p.px(1.0), around);
    p.c.round_rect(badge, line / 2, pal.text);
    p.text_centred(badge, &text, style, pal.background);
}

/// A lit tile's light: its rows from its foot up, as many as `tint` has reached, in its gold over the band's own colour; none at
/// rest. The tile's whole box, its rows leaning as its lines do.
fn footlight(rect: Rect, slant: i32, s: Scale, tint: f32, under: Rgb, gold: Rgb) -> Option<Image> {
    let shown = (stepped(tint, RISE.len() as u32) * RISE.len() as f32).round() as usize;
    if shown == 0 {
        return None;
    }
    let (w, h, tall) = (rect.w.max(1), rect.h.max(1), s.px(ROW).max(1));
    let mut p = Pic::new(w as usize, h as usize, gold, 1.0);
    let gap = s.px(CLEAR) as f64;
    let wide = (w - slant) as f64 - 2.0 * gap;
    let lean = |y: i32| slant as f64 * (h - y) as f64 / h as f64 + gap;
    for (index, part) in RISE.into_iter().take(shown).enumerate() {
        let (top, bottom) = (h - tall * (index as i32 + 1), h - tall * index as i32);
        let (top_y, bottom_y) = (top as f64, bottom as f64);
        p.polygon(&[(lean(top), top_y), (lean(top) + wide, top_y), (lean(bottom) + wide, bottom_y), (lean(bottom), bottom_y)], &[],
                  Fill::Colour(mix(under, gold, part)));
    }
    Some(p.image())
}

/// A slanted line `thick` px wide, its foot `room` px from the picture's left; it fades toward its top and its foot.
fn separator(slant: i32, h: i32, room: i32, thick: f32, ink: Rgb) -> Image {
    let mut p = Pic::new((slant + 2 * room).max(1) as usize, h.max(1) as usize, ink, 1.0);
    let (tall, slant, foot) = (h as f64, slant as f64, room as f64);
    // the same width across the line at every lean; real pixels, so nothing is rounded to whole ones
    let half = thick as f64 / 2.0 * (tall * tall + slant * slant).sqrt() / tall;
    p.fill(&[vec![(foot + slant - half, 0.0), (foot + slant + half, 0.0), (foot + half, tall), (foot - half, tall)]], &Fill::Ink);
    let mut image = p.image();
    for y in 0..image.height {
        let at = (y as f32 + 0.5) / image.height as f32;
        let part = (at.min(1.0 - at) / FADE).min(1.0);
        let share = (part * part * (3.0 - 2.0 * part) * 256.0) as u32;
        for pixel in &mut image.pixels[y * image.width..(y + 1) * image.width] {
            // premultiplied: the four channels fade together
            *pixel = [24, 16, 8, 0].into_iter().fold(0, |all, shift| all | ((((*pixel >> shift) & 0xff) * share) >> 8) << shift);
        }
    }
    image
}

// --- the drawings -----------------------------------------------------------------------------------------------------------
// Sharp cells, one a design pixel: the grain the front-end's boxes always had, now every tile's (Arthur, 14 December 2026: the
// smooth pads read as enlarged beside them). A touch of the text's colour in each: the label and the die, the triangle, the
// cabinet's sign, the wireless sign.

/// The drawing's width and height in design pixels.
pub fn design(icon: Icon) -> (f64, f64) {
    match icon {
        Icon::TileRecomp => (48.0, 39.0),
        Icon::RecompOne => (27.0, 23.0),
        Icon::TilePlay => (47.0, 33.0),
        Icon::TileFrontEnd => (29.0, 39.0),
        Icon::TileMulti => (53.0, 38.0),
        Icon::Phone => (PHONE.0 as f64, PHONE.1 as f64),
        Icon::BigPhone => (15.0, 26.0),
        Icon::SmallScreen => (14.0, 13.0),
        Icon::SmallPhone | Icon::OldPhone => (8.0, 13.0),
        _ => (SIGN.0 as f64, SIGN.1 as f64),
    }
}

/// A drawing as it rests, or at one moment of its play (band_motion.rs).
pub fn draw(icon: Icon, p: &mut Pic, pose: Option<&Pose>) {
    match icon {
        Icon::TileRecomp => recomp(p, pose),
        Icon::RecompOne => recomp_one(p, pose),
        Icon::TilePlay => play(p, pose),
        Icon::TileFrontEnd => front_end(p, pose),
        Icon::TileMulti => multi(p, pose),
        Icon::Phone => grid(p, &PHONE_CELLS, pose),
        Icon::BigPhone => grid(p, &BIG_PHONE, pose),
        Icon::SmallScreen => grid(p, &SMALL_SCREEN, pose),
        Icon::SmallPhone => grid(p, &SMALL_PHONE, pose),
        Icon::OldPhone => grid(p, &OLD_PHONE, pose),
        _ => antenna(p, pose),
    }
}

/// The push every drawing gives when it plays (the pad's, Arthur, 22 December 2026: the four tiles as one family): a little to
/// the right and back, in whole pixels, between two moments of the play.
fn push(p: &Pic, pose: Option<&Pose>, from: f64, to: f64) -> f64 {
    (PUSH * p.scale * swell(share(pose.map_or(1.0, |pose| pose.time), from, to))).round()
}

/// The ink, or the light's passage between two moments of the play.
fn ink(pose: Option<&Pose>, from: f64, to: f64) -> Fill {
    pose.map_or(Fill::Ink, |pose| Fill::Colour(pose.lit(from, to)))
}

/// The touch of the text's colour; the ink where the drawing has one colour only (a hint, the Help page).
fn touched(pose: Option<&Pose>) -> Fill {
    pose.map_or(Fill::Ink, |pose| Fill::Colour(pose.touch))
}

/// What a cell holds.
#[derive(Clone, Copy, PartialEq, Debug)]
enum Tone {
    Ink,
    /// Takes away what an earlier drawing left there.
    Erase,
    Colour(Rgb),
}

impl From<Fill> for Tone {
    fn from(fill: Fill) -> Tone {
        match fill {
            Fill::Ink => Tone::Ink,
            Fill::Erase => Tone::Erase,
            Fill::Colour(colour) => Tone::Colour(colour),
        }
    }
}

/// A drawing in cells, each a design pixel. A cell that holds nothing leaves what is under it.
struct Cells {
    w: i32,
    h: i32,
    cells: Vec<Option<Tone>>,
}

impl Cells {
    fn new(w: i32, h: i32) -> Cells {
        Cells { w, h, cells: vec![None; (w * h) as usize] }
    }

    fn at(&self, x: i32, y: i32) -> Option<Tone> {
        if x >= 0 && y >= 0 && x < self.w && y < self.h { self.cells[(y * self.w + x) as usize] } else { None }
    }

    fn set(&mut self, x: i32, y: i32, tone: Option<Tone>) {
        if x >= 0 && y >= 0 && x < self.w && y < self.h {
            self.cells[(y * self.w + x) as usize] = tone;
        }
    }

    /// The same drawing, its ink in `tone`: a pad the light passes over.
    fn toned(mut self, tone: Tone) -> Cells {
        for cell in self.cells.iter_mut().filter(|cell| matches!(cell, Some(Tone::Ink))) {
            *cell = Some(tone);
        }
        self
    }

    /// From (x1, y1) to (x2, y2), the last column and row left out.
    fn rect(&mut self, x1: i32, y1: i32, x2: i32, y2: i32, tone: Option<Tone>) {
        for y in y1..y2 {
            for x in x1..x2 {
                self.set(x, y, tone);
            }
        }
    }

    /// The « # » of `rows`, their top left corner at (x, y).
    fn rows(&mut self, x: i32, y: i32, rows: &[&str], tone: Tone) {
        for (row, line) in rows.iter().enumerate() {
            for (column, cell) in line.bytes().enumerate() {
                if cell == b'#' {
                    self.set(x + column as i32, y + row as i32, Some(tone));
                }
            }
        }
    }

    /// A shape `width` cells wide and the same on both sides: each row's first and last cell of its left half.
    fn mirrored(&mut self, width: i32, spans: &[(i32, i32)], tone: Tone) {
        for (y, &(first, last)) in spans.iter().enumerate() {
            self.rect(first, y as i32, last + 1, y as i32 + 1, Some(tone));
            self.rect(width - 1 - last, y as i32, width - first, y as i32 + 1, Some(tone));
        }
    }

    /// The cells between two radii of a centre and between two angles (degrees, clockwise as y goes down).
    fn ring(&mut self, centre: (f64, f64), (inner, outer): (f64, f64), (from, to): (f64, f64), tone: Tone) {
        for y in 0..self.h {
            for x in 0..self.w {
                let (dx, dy) = (x as f64 + 0.5 - centre.0, y as f64 + 0.5 - centre.1);
                let reach = dx.hypot(dy);
                if reach >= inner && reach < outer && (dy.atan2(dx).to_degrees() - from).rem_euclid(360.0) <= to - from {
                    self.set(x, y, Some(tone));
                }
            }
        }
    }

    /// `other` over these cells, its top left corner at (x, y); with `room`, a cell of nothing around what it holds.
    fn over(&mut self, other: &Cells, x: i32, y: i32, room: bool) {
        if room {
            for row in -1..=other.h {
                for column in -1..=other.w {
                    if (-1..=1).any(|dy| (-1..=1).any(|dx| other.at(column + dx, row + dy).is_some())) {
                        self.set(x + column, y + row, None);
                    }
                }
            }
        }
        for row in 0..other.h {
            for column in 0..other.w {
                if let Some(tone) = other.at(column, row) {
                    self.set(x + column, y + row, Some(tone));
                }
            }
        }
    }

    /// These cells over what is drawn, `right` pixels from their place: a cell of nothing around what they hold.
    fn emit_apart(&self, p: &mut Pic, right: f64) {
        let mut room = Cells::new(self.w + 2, self.h + 2);
        for y in 0..room.h {
            for x in 0..room.w {
                if (-1..=1).any(|dy| (-1..=1).any(|dx| self.at(x - 1 + dx, y - 1 + dy).is_some())) {
                    room.set(x, y, Some(self.at(x - 1, y - 1).unwrap_or(Tone::Erase)));
                }
            }
        }
        p.shift.0 += right - p.scale;
        p.shift.1 -= p.scale;
        room.emit(p);
        p.shift.0 -= right - p.scale;
        p.shift.1 += p.scale;
    }

    /// Each row's runs of one tone, a rectangle each.
    fn emit(&self, p: &mut Pic) {
        for y in 0..self.h {
            let mut x = 0;
            while x < self.w {
                let Some(tone) = self.at(x, y) else {
                    x += 1;
                    continue;
                };
                let run = (x..self.w).take_while(|&next| self.at(next, y) == Some(tone)).count() as i32;
                let fill = match tone {
                    Tone::Ink => Fill::Ink,
                    Tone::Erase => Fill::Erase,
                    Tone::Colour(colour) => Fill::Colour(colour),
                };
                p.rect(x as f64, y as f64, (x + run) as f64, (y + 1) as f64, 0.0, fill);
                x += run;
            }
        }
    }
}

/// A wheel and the same a half tooth on, which it shows in the middle of its turn.
const GEAR: [[&str; 9]; 2] = [
    ["...###...", ".#.###.#.", "..#####..", "###...###", "###...###", "###...###", "..#####..", ".#.###.#.", "...###..."],
    ["...#.#...", "...###...", "..#####..", "###...###", ".##...##.", "###...###", "..#####..", "...###...", "...#.#..."],
];
const SMALL_GEAR: [[&str; 7]; 2] = [
    ["...#...", ".#####.", ".#####.", "###.###", ".#####.", ".#####.", "...#..."],
    ["#.....#", ".#####.", ".#####.", ".##.##.", ".#####.", ".#####.", "#.....#"],
];
/// The two arrows, from the cartridge to the chip and back: the centre of each one's arc, the angles of its tail and of its
/// last cell, where its head stands and whether it points to the right.
const ARROWS: [((f64, f64), (f64, f64), (i32, i32), bool); 2] = [((22.0, 17.0), (222.0, 298.0), (28, 1), true), ((25.0, 22.0), (42.0, 118.0), (14, 30), false)];
const HEAD: [&str; 9] = ["#....", "##...", "###..", "####.", "#####", "####.", "###..", "##...", "#...."];
const ARC: f64 = 13.5;
/// Between an arrow that leaves and the one that follows, as a share of its length.
const GAP: f64 = 0.3;
/// When the light passes over a whole drawing, as shares of its play: the cabinet, the pads.
const LIGHT: (f64, f64) = (0.0, 0.6);
/// How far a drawing's push goes, in design pixels, and when.
const PUSH: f64 = 2.0;
const PUSHED: (f64, f64) = (0.0, 0.6);

/// A cartridge turned into a chip: the two with an arrow each way, and two gears. Played, the arrows run, the light goes from the
/// cartridge to the chip and the gears turn by one tooth.
fn recomp(p: &mut Pic, pose: Option<&Pose>) {
    let time = pose.map_or(1.0, |pose| pose.time);
    let mut all = Cells::new(48, 39);
    // each arrow runs along its own way, cell by cell: it leaves by its head, a gap behind it, and the next follows from its tail
    for ((centre, (from, to), head, right), start) in ARROWS.into_iter().zip([0.0, 0.34]) {
        let run = (1.0 + GAP) * smooth(share(time, start, start + 0.66));
        let seen = |way: f64| run < 1.0 && way >= run || run > GAP && way <= run - GAP;
        let tone = Tone::from(ink(pose, start, start + 0.6));
        for y in 0..all.h {
            for x in 0..all.w {
                let (dx, dy) = (x as f64 + 0.5 - centre.0, y as f64 + 0.5 - centre.1);
                let part = (dy.atan2(dx).to_degrees().rem_euclid(360.0) - from) / (to - from);
                // two cells thick at its tail, three at its head
                if (0.0..=1.0).contains(&part) && (dx.hypot(dy) - ARC).abs() < 0.8 + 0.7 * part && seen(0.8 * part) {
                    all.set(x, y, Some(tone));
                }
            }
        }
        for (row, line) in HEAD.iter().enumerate() {
            for (along, cell) in line.bytes().enumerate() {
                let column = if right { along } else { line.len() - 1 - along };
                if cell == b'#' && seen(0.8 + 0.2 * along as f64 / (line.len() - 1) as f64) {
                    all.set(head.0 + column as i32, head.1 + row as i32, Some(tone));
                }
            }
        }
    }
    // the light goes round with the arrows: the cartridge, then the chip; a cell of nothing between them and the arrows
    // each gives its push as the light reaches it: the cartridge toward the chip, which takes it
    let (given, taken) = ((0.0, 0.45), (0.36, 0.86));
    let chip = Tone::from(ink(pose, taken.0, taken.1));
    let turned = usize::from((0.25..0.75).contains(&smooth(time)));
    all.rows(38, 0, &GEAR[turned], Tone::Ink);
    all.rows(1, 32, &SMALL_GEAR[turned], Tone::Ink);
    all.emit(p);
    let mut front = Cells::new(48, 39);
    cartridge_body(&mut front, 10, ink(pose, given.0, given.1).into());
    cartridge_face(&mut front, 10, touched(pose).into());
    front.emit_apart(p, push(p, pose, given.0, given.1));
    let mut front = Cells::new(48, 39);
    for at in [0, 3, 6, 9] {
        front.rect(32 + at, 11, 34 + at, 14, Some(chip));
        front.rect(32 + at, 28, 34 + at, 31, Some(chip));
        front.rect(27, 16 + at, 30, 18 + at, Some(chip));
        front.rect(44, 16 + at, 47, 18 + at, Some(chip));
    }
    front.rect(30, 14, 44, 28, Some(chip));
    for (x, y) in [(30, 14), (43, 14), (30, 27), (43, 27)] {
        front.set(x, y, None);
    }
    // its frame, its die
    front.rect(31, 15, 43, 27, None);
    front.rect(33, 17, 41, 25, Some(touched(pose).into()));
    front.emit_apart(p, push(p, pose, taken.0, taken.1));
}

/// The cartridge's shape, its top at `y`.
fn cartridge_body(cells: &mut Cells, y: i32, tone: Tone) {
    cells.rect(0, y, 20, y + 17, Some(tone));
    for (x, row) in [(0, 0), (19, 0), (0, 16), (19, 16)] {
        cells.set(x, y + row, None);
    }
    cells.rect(3, y + 17, 17, y + 20, Some(tone));
}

/// What is cut in it: its ridged side, its label, its connector.
fn cartridge_face(cells: &mut Cells, y: i32, label: Tone) {
    for row in [2, 4, 6, 8, 10, 12, 14] {
        cells.rect(2, y + row, 5, y + row + 1, None);
    }
    cells.rect(6, y, 7, y + 17, None);
    cells.rect(9, y + 2, 18, y + 12, None);
    cells.rect(10, y + 3, 17, y + 11, Some(label));
    cells.rect(12, y + 14, 15, y + 15, None);
    for x in [5, 8, 11, 14] {
        cells.rect(x, y + 18, x + 1, y + 20, None);
    }
}

/// One game to convert (the panel's Convert, Arthur, 15 December 2026): the same cartridge alone, the same gear at its corner.
/// Played, the light passes over it and the gear turns by one tooth.
fn recomp_one(p: &mut Pic, pose: Option<&Pose>) {
    let mut all = Cells::new(27, 23);
    cartridge_body(&mut all, 0, ink(pose, 0.0, 0.6).into());
    cartridge_face(&mut all, 0, touched(pose).into());
    let turned = usize::from((0.25..0.75).contains(&smooth(pose.map_or(1.0, |pose| pose.time))));
    let mut gear = Cells::new(9, 9);
    gear.rows(0, 0, &GEAR[turned], Tone::Ink);
    all.over(&gear, 17, 13, true);
    all.emit(p);
}

/// The picture of Convert all or Convert: the band's drawing in the button's own colours, its play under the pointer (`time`, 1 at
/// rest) and nothing of the tile's gold. With it, the room around it that its push needs, in pixels.
pub fn button_picture(icon: Icon, size: i32, time: f64, enabled: bool, p: &mut Paint) -> (Image, i32) {
    let pal = p.pal;
    let (ink, touch) = if enabled { (pal.gold, pal.text) } else { (pal.disabled, pal.disabled) };
    let pose = Pose { time, before: ink, after: ink, light: pal.text, behind: pal.button, touch };
    let room = p.px(PUSH as f32) + 1;
    (posed(icon, size, room, &pose), room)
}

/// A gamepad and the same, smaller: each row's first and last cell of its left half (38 x 24, and 25 x 16).
const PAD: [(i32, i32); 24] = [(6, 12), (5, 13), (4, 14), (3, 18), (3, 18), (2, 18), (2, 18), (2, 18), (2, 18), (1, 18), (1, 18), (1, 18),
                               (1, 18), (1, 18), (1, 18), (0, 18), (0, 14), (0, 12), (0, 11), (1, 10), (1, 10), (1, 9), (2, 8), (3, 6)];
const SMALL_PAD: [(i32, i32); 16] = [(4, 8), (3, 9), (2, 12), (2, 12), (1, 12), (1, 12), (1, 12), (0, 12), (0, 12), (0, 12), (0, 12), (0, 8),
                                     (0, 7), (1, 6), (1, 6), (2, 5)];
/// Their cables, row by row from the pad's top upward: up from its middle, a bend to the right, up again.
const CABLE: [(i32, i32); 11] = [(18, 19), (18, 19), (18, 19), (18, 20), (19, 21), (20, 23), (22, 25), (24, 26), (25, 26), (25, 26), (25, 26)];
const SMALL_CABLE: [(i32, i32); 7] = [(12, 12), (12, 12), (12, 13), (13, 15), (15, 16), (16, 16), (16, 16)];

/// The large pad under its cable, 39 cells by 32: the cross, Select and Start, the four buttons.
fn pad() -> Cells {
    let mut body = Cells::new(38, 24);
    body.mirrored(38, &PAD, Tone::Ink);
    body.rect(8, 5, 11, 14, None);
    body.rect(5, 8, 14, 11, None);
    body.rect(13, 10, 16, 12, None);
    body.rect(18, 10, 21, 12, None);
    for (x, y) in [(27, 4), (27, 12), (23, 8), (31, 8)] {
        body.rect(x, y, x + 3, y + 3, None);
    }
    with_cable(&body, &CABLE)
}

/// The small one, 26 cells by 21.
fn small_pad() -> Cells {
    let mut body = Cells::new(25, 16);
    body.mirrored(25, &SMALL_PAD, Tone::Ink);
    body.rect(5, 3, 7, 9, None);
    body.rect(3, 5, 9, 7, None);
    body.rect(10, 7, 12, 8, None);
    body.rect(13, 7, 15, 8, None);
    for (x, y) in [(18, 2), (18, 8), (15, 5), (21, 5)] {
        body.rect(x, y, x + 2, y + 2, None);
    }
    with_cable(&body, &SMALL_CABLE)
}

/// A pad under its cable, which comes out of the dip between its shoulders.
fn with_cable(body: &Cells, cable: &[(i32, i32)]) -> Cells {
    // the cable's first rows are in the dip
    let dip = (0..body.h).take_while(|&y| body.at(body.w / 2, y).is_none()).count() as i32;
    let above = cable.len() as i32 - dip;
    let mut all = Cells::new(body.w + 1, body.h + above);
    all.over(body, 0, above, false);
    for (index, &(first, last)) in cable.iter().enumerate() {
        let y = above + dip - 1 - index as i32;
        all.rect(first, y, last + 1, y + 1, Some(Tone::Ink));
    }
    all
}

/// A pad and the play triangle over its right hand. Played, the pad gives a push and the triangle slides to the right and
/// comes back, both by whole pixels so that every cell stays sharp; the light passes over the pad as over the cabinet (Arthur,
/// 22 December 2026: the cabinet's little glow on every tile).
fn play(p: &mut Pic, pose: Option<&Pose>) {
    let time = pose.map_or(1.0, |pose| pose.time);
    let push = push(p, pose, PUSHED.0, PUSHED.1);
    let slide = (4.5 * p.scale * swell(share(time, 0.08, 1.0).powf(0.8))).round();
    p.shift.0 += push;
    let mut all = Cells::new(47, 33);
    all.over(&pad().toned(ink(pose, LIGHT.0, LIGHT.1).into()), 0, 1, false);
    all.emit(p);
    p.shift.0 += slide - push;
    // the triangle, two cells a row, and the room it takes from the pad
    let mut triangle = Cells::new(47, 33);
    for y in 4i32..31 {
        triangle.rect(27, y, 49 - 2 * (y - 17).abs(), y + 1, Some(Tone::Erase));
    }
    for y in 9i32..26 {
        triangle.rect(29, y, 47 - 2 * (y - 17).abs(), y + 1, Some(touched(pose).into()));
    }
    triangle.emit(p);
    p.shift.0 -= slide;
}

/// Two pads and the wireless sign. Played, the near pad gives its push, the sign's waves go out one by one and the far pad takes it
/// a moment later; the light passes over each with its push.
fn multi(p: &mut Pic, pose: Option<&Pose>) {
    let wave = |index: usize| pose.map_or(Tone::Ink, |pose| Tone::Colour(pose.dimmed(0.08 + 0.17 * index as f64, pose.touch)));
    // the far pad, then the near one with a cell of nothing around it
    let later = 0.3;
    for (x, y, wait) in [(28, 6, later), (1, 16, 0.0)] {
        let mut one = Cells::new(54, 38);
        one.over(&small_pad().toned(ink(pose, LIGHT.0 + wait, LIGHT.1 + wait).into()), x, y, false);
        one.emit_apart(p, push(p, pose, PUSHED.0 + wait, PUSHED.1 + wait));
    }
    let mut all = Cells::new(53, 38);
    all.rect(22, 13, 24, 15, Some(touched(pose).into()));
    for (index, radius) in [5.0, 9.0, 13.0].into_iter().enumerate() {
        all.ring((23.0, 14.0), (radius - 1.0, radius + 1.0), (228.0, 312.0), wave(index));
    }
    all.emit(p);
}

/// The Front-end's arcade cabinet, from the front (Arthur, 20 December 2026: the wall of covers before it was too big and too busy
/// beside its neighbours): the sign, the screen, the stick and three buttons, the door of the coins, the base. `#` the ink, `o` the
/// touch of the text's colour. Its screen is hollow (Arthur, 21 December 2026: filled, it was too heavy a white beside the
/// others): the band shows through it.
const CABINET: [&str; 39] = [
    "...#######################...",
    "..#########################..",
    "..##.....................##..",
    "..##.ooooooooooooooooooo.##..",
    "..##.ooooooooooooooooooo.##..",
    "..##.....................##..",
    "..#########################..",
    "..#########################..",
    ".............................",
    "...#######################...",
    "...#######################...",
    "...##...................##...",
    "...##...................##...",
    "...##...................##...",
    "...##...................##...",
    "...##...................##...",
    "...##...................##...",
    "...##...................##...",
    "...#....................##...",
    "...#..####..............##...",
    "...#.######.............##...",
    "...#.######.##############...",
    "...#.######.##############...",
    "...#..####..##############...",
    ".......##....................",
    ".#####.##.##################.",
    ".##############..##..##..###.",
    "###############..##..##..####",
    "#############################",
    "#############################",
    ".............................",
    "...#######################...",
    "...#######.........#######...",
    "...#######.#######.#######...",
    "...#######.##.#.##.#######...",
    "...#######.##.#.##.#######...",
    "...#######.#######.#######...",
    "..#########################..",
    "..#########################..",
];
/// The inside of the cabinet's screen, from its first column and row to the ones after its last; its first button.
const SCREEN: (i32, i32, i32, i32) = (5, 11, 24, 21);
const BUTTON: (i32, i32) = (15, 26);
/// What the little game shows: the player's ship and the thing it shoots at.
const SHIP: [&str; 2] = ["..#..", "#####"];
const PREY: [&str; 3] = [".###.", "#.#.#", "#####"];
const BURST: [&str; 3] = ["..#..", "#...#", "..#.."];

/// Played, the cabinet gives the pads' push while the light passes over it, and someone plays (Arthur's choice of three, 22 December
/// 2026): the stick leans, the ship goes with it, a button goes down, the shot leaves and what it shot at bursts.
fn front_end(p: &mut Pic, pose: Option<&Pose>) {
    let time = pose.map_or(1.0, |pose| pose.time);
    let (light, touch) = (Tone::from(ink(pose, LIGHT.0, LIGHT.1)), Tone::from(touched(pose)));
    let mut all = Cells::new(29, 39);
    for (y, line) in CABINET.iter().enumerate() {
        for (x, cell) in line.bytes().enumerate() {
            let tone = match cell {
                b'#' => light,
                b'o' => touch,
                _ => continue,
            };
            all.set(x as i32, y as i32, Some(tone));
        }
    }
    let inside = |all: &mut Cells, x: i32, y: i32, tone: Tone| {
        // the picture is behind the stick
        if x >= SCREEN.0 && y >= SCREEN.1 && x < SCREEN.2 && y < SCREEN.3 && (x >= 12 || y < 18) {
            all.set(x, y, Some(tone));
        }
    };
    let drawn = |all: &mut Cells, x: i32, y: i32, rows: &[&str]| {
        for (row, line) in rows.iter().enumerate() {
            for (column, _) in line.bytes().enumerate().filter(|(_, cell)| *cell == b'#') {
                inside(all, x + column as i32, y + row as i32, touch);
            }
        }
    };
    if (0.04..0.96).contains(&time) {
        let ship = 12 + (5.0 * smooth(share(time, 0.05, 0.4))).round() as i32;
        drawn(&mut all, ship, 18, &SHIP);
        let shot = share(time, 0.42, 0.62);
        if shot < 1.0 {
            drawn(&mut all, 17, 12, &PREY);
        } else if time < 0.82 {
            drawn(&mut all, 17, 12, &BURST);
        }
        if shot > 0.0 && shot < 1.0 {
            let y = 17 - (2.0 * shot).round() as i32;
            inside(&mut all, 19, y, touch);
        }
    }
    stick(&mut all, (2.0 * swell(share(time, 0.05, 0.75))).round() as i32, light);
    if (0.38..0.64).contains(&time) {
        // the button is down: the panel closes over it
        all.rect(BUTTON.0, BUTTON.1, BUTTON.0 + 2, BUTTON.1 + 2, Some(light));
    }
    let push = push(p, pose, PUSHED.0, PUSHED.1);
    p.shift.0 += push;
    all.emit(p);
    p.shift.0 -= push;
}

/// The cabinet's stick leaning `lean` cells to the right: the ball and the cell of nothing around it, the shaft half as far.
fn stick(all: &mut Cells, lean: i32, tone: Tone) {
    if lean == 0 {
        return;
    }
    // the screen's frame as it is without a stick before it
    all.rect(3, 18, 5, 24, Some(tone));
    all.rect(5, 18, 12, 21, None);
    all.rect(5, 21, 12, 24, Some(tone));
    all.rect(6, 24, 12, 25, None);
    let mut ball = Cells::new(6, 5);
    ball.rows(0, 0, &[".####.", "######", "######", "######", ".####."], tone);
    all.over(&ball, 5 + lean, 19, true);
    let foot = 7 + lean / 2;
    all.rect(5 + lean, 24, 11 + lean, 25, None);
    all.rect(foot, 24, foot + 2, 25, Some(tone));
}

/// A phone upright: its ear, its hollow screen, its key. `o`, a play triangle, shown while the screen is lit.
const PHONE_CELLS: [&str; 20] = [
    ".##########.",
    "############",
    "####....####",
    "############",
    "##........##",
    "##........##",
    "##..o.....##",
    "##..oo....##",
    "##..ooo...##",
    "##..oooo..##",
    "##..oooo..##",
    "##..ooo...##",
    "##..oo....##",
    "##..o.....##",
    "##........##",
    "##........##",
    "############",
    "#####..#####",
    "############",
    ".##########.",
];
const BIG_PHONE: [&str; 26] = [
    ".#############.",
    "###############",
    "#####.....#####",
    "###############",
    "##...........##",
    "##...........##",
    "##...........##",
    "##...oo......##",
    "##...ooo.....##",
    "##...oooo....##",
    "##...ooooo...##",
    "##...oooooo..##",
    "##...ooooo...##",
    "##...oooo....##",
    "##...ooo.....##",
    "##...oo......##",
    "##...........##",
    "##...........##",
    "##...........##",
    "##...........##",
    "###############",
    "######...######",
    "######...######",
    "######...######",
    "###############",
    ".#############.",
];
/// The lists' signs, as high as their letters: a PC, a phone, and a phone with a « ! ».
const SMALL_SCREEN: [&str; 13] = [
    "..............",
    ".############.",
    "##############",
    "##..........##",
    "##..........##",
    "##..........##",
    "##..........##",
    "##..........##",
    "##############",
    ".############.",
    ".....####.....",
    "...########...",
    "...########...",
];
const SMALL_PHONE: [&str; 13] = [
    ".######.",
    "########",
    "##....##",
    "##....##",
    "##....##",
    "##....##",
    "##....##",
    "##....##",
    "##....##",
    "##....##",
    "########",
    "###..###",
    ".######.",
];
const OLD_PHONE: [&str; 13] = [
    ".######.",
    "########",
    "##....##",
    "##.##.##",
    "##.##.##",
    "##.##.##",
    "##.##.##",
    "##....##",
    "##.##.##",
    "##....##",
    "########",
    "###..###",
    ".######.",
];

/// A drawing given by its rows; its `o` cells only when the pose lights them.
fn grid(p: &mut Pic, rows: &[&str], pose: Option<&Pose>) {
    let mut all = Cells::new(rows[0].len() as i32, rows.len() as i32);
    all.rows(0, 0, rows, Tone::Ink);
    if let Some(pose) = pose.filter(|pose| pose.touch != pose.after) {
        for (y, line) in rows.iter().enumerate() {
            for (x, _) in line.bytes().enumerate().filter(|(_, cell)| *cell == b'o') {
                all.set(x as i32, y as i32, Some(Tone::Colour(pose.touch)));
            }
        }
    }
    all.emit(p);
}

/// An upright mast and its waves on both sides. Turned on, they go out one after the other.
fn antenna(p: &mut Pic, pose: Option<&Pose>) {
    let wave = |index: usize| pose.map_or(Tone::Ink, |pose| Tone::Colour(pose.wave(0.1 + 0.3 * index as f64)));
    let mut all = Cells::new(SIGN.0 as i32, SIGN.1 as i32);
    let centre = (SIGN.0 as f64 / 2.0, 9.0);
    for y in 0..all.h {
        for x in 0..all.w {
            let (dx, dy) = (x as f64 + 0.5 - centre.0, y as f64 + 0.5 - centre.1);
            let (reach, angle) = (dx.hypot(dy), dy.atan2(dx).to_degrees().abs());
            if reach < 2.4 || dx.abs() < 1.0 && dy >= 0.0 {
                all.set(x, y, Some(Tone::Ink));
            }
            for (index, radius) in [5.4, 8.8].into_iter().enumerate() {
                if (reach - radius).abs() < 0.9 && !(42.0..=138.0).contains(&angle) {
                    all.set(x, y, Some(wave(index)));
                }
            }
        }
    }
    all.emit(p);
}

#[cfg(test)]
mod tests {
    use super::*;

    const DRAWINGS: [Icon; 4] = [Icon::TileRecomp, Icon::TilePlay, Icon::TileFrontEnd, Icon::TileMulti];

    /// A drawing at one moment of its play, a cell a pixel, 8 px of room around it; one ink all along, so only shapes change.
    fn at(icon: Icon, time: f64) -> Vec<u32> {
        let pose = Pose { time, before: 0xd4a832, after: 0xd4a832, light: 0xd4a832, behind: 0x1a1a1a, touch: 0xffffff };
        posed(icon, design(icon).0 as i32, 8, &pose).pixels
    }

    #[test]
    fn each_drawing_moves_and_comes_back_to_its_rest() {
        for icon in DRAWINGS {
            let rest = at(icon, 1.0);
            assert!(at(icon, 0.0) == rest, "{icon:?}: a play begins as it ends");
            assert!((1..10).any(|tenth| at(icon, tenth as f64 / 10.0) != rest), "{icon:?}: and moves in between");
        }
    }

    #[test]
    fn a_push_stays_in_the_room_of_the_button() {
        // Convert all's picture: what the push moves is not cut at its edge
        for (scale, tenth) in [1.0, 1.25, 1.5, 2.0].into_iter().flat_map(|scale| (0..=10).map(move |tenth| (scale, tenth))) {
            let pose = Pose { time: tenth as f64 / 10.0, before: 1, after: 1, light: 1, behind: 0, touch: 1 };
            let size = (48.0 * scale) as i32;
            let drawn = |room: i32| posed(Icon::TileRecomp, size, room, &pose).pixels.iter().filter(|pixel| **pixel != 0).count();
            assert_eq!(drawn((PUSH * scale).round() as i32 + 1), drawn(20), "scale {scale}, {tenth} tenths");
        }
    }

    #[test]
    fn the_cabinet_at_rest_is_the_one_drawn() {
        let image = at(Icon::TileFrontEnd, 1.0);
        for (y, line) in CABINET.iter().enumerate() {
            for (x, cell) in line.bytes().enumerate() {
                let pixel = image[(y + 8) * (29 + 16) + x + 8];
                let wanted = match cell { b'#' => 0xffd4a832, b'o' => 0xffffffff, _ => 0 };
                assert_eq!(pixel, wanted, "cell {x}, {y}");
            }
        }
    }
}
