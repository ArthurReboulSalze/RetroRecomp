//! The middle of the header band (Arthur's mock-ups of 14 December 2026): four slanted tiles, Recomp., Play, Front-end and
//! Multi, each a drawing (its name is in its hint), then the radio sign with its ON / OFF switch. The tiles run the band's whole
//! height, as if it had cut them: neither top nor bottom, one slanted line between two neighbours and one at each end, fading
//! toward its top and its foot. At rest every tile is the band itself under a gold drawing with a touch of the text's colour.
//! Under the pointer the drawing plays, the tile's gold opens in slats from the middle of the band and the drawing goes negative
//! where the gold is. The present page has a
//! gold bar under its tile, which slides to the next page; the open multiplayer pane has three strokes, which come out of that
//! bar. The drawings are our own, in sharp cells of one design pixel, drawn at the size they are shown (raster.rs).

use std::cell::Cell;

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
/// The radio sign (its drawing's own size) and its switch. Both lean as the tiles do, the sign's mast on the leaning line
/// through the middle of the switch: MAST is where the mast's foot is in the drawing.
const SIGN: (f32, f32) = (40.0, 25.0);
const MAST: f32 = 14.0;
const SWITCH: (f32, f32) = (34.0, 13.0);
/// Between the last slanted line and the switch, along the band; and what the two take after that line's foot.
const APART: f32 = 20.0;
const GROUP: f32 = 80.0;
/// A lit tile's gold: whole in the middle, then these steps down to nothing toward the top and the foot, as a console draws a
/// gradient. Each slat's height, and what stays bare at each end.
const SLATS: [f32; 4] = [0.20, 0.42, 0.64, 0.84];
const SLAT: f32 = 4.0;
const EDGE: f32 = 3.0;
/// The marks at a tile's foot: the present page's bar, the three strokes of the open pane (the length of one, and from one to
/// the next), and their middle over the foot.
const BAR: (f32, f32) = (26.0, 3.0);
const STROKE: (f32, f32) = (7.0, 10.0);
const FOOT: f32 = 7.5;

/// How a tile lights under the pointer (Arthur, 21 December 2026: the bright gold block and its negative drawing weigh too much).
/// Today's look, then the variants drawn for him to choose from, each with the cabinet's screen hollowed: a dark amber that
/// comes in palette steps and a pale gold drawing; a middle gold that opens in steps with a balanced negative; a wipe in
/// stripes that lean as the lines do; a light that rises from the foot. Only the previews choose one: players keep today's
/// until he has chosen.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
#[cfg_attr(not(test), allow(dead_code))]
pub enum Style {
    Today,
    Amber,
    Balanced,
    Wipe,
    Footlight,
}

thread_local! {
    static STYLE: Cell<Style> = const { Cell::new(Style::Today) };
}

/// The previews' choice, for the thread that draws them.
#[cfg(test)]
pub fn set_style(style: Style) {
    STYLE.with(|cell| cell.set(style));
}

fn style() -> Style {
    STYLE.with(Cell::get)
}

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
}

/// The width of the whole group: the tiles, the radio sign and its switch.
pub fn width(s: Scale) -> i32 {
    4 * s.px(STEP) + s.px(GROUP)
}

pub fn layout(s: Scale, header: Rect, left: i32) -> Band {
    let (step, slant) = (s.px(STEP), s.px(SLANT));
    let mut band = Band { slant, ..Band::default() };
    let mut x = left;
    for (btn, _) in TILES {
        band.tiles.push((btn, Rect::new(x, header.y, step + slant, header.h)));
        x += step;
    }
    let (w, h) = (s.px(SWITCH.0), s.px(SWITCH.1));
    let (sign, between) = ((s.px(SIGN.0), s.px(SIGN.1)), s.px(4.0));
    let top = header.y + (header.h - sign.1 - between - h) / 2;
    let below = top + sign.1 + between;
    let lean = |y: i32| slant * (header.bottom() - y) / header.h.max(1);
    let x = x + lean(below + h) + s.px(APART);
    band.switch = Rect::new(x, below, w, h);
    let foot = x + w / 2 + lean(top + sign.1) - lean(below + h / 2);
    band.sign = Rect::new(foot - s.px(MAST), top, sign.0, sign.1);
    band.visible = Rect::new(x, top, band.sign.right() - x, sign.1 + between + h);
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
    }

    /// The middle of a tile's width at `y`, along its lean.
    fn middle(&self, rect: Rect, y: i32) -> i32 {
        rect.x + (rect.w - self.slant) / 2 + self.slant * (rect.bottom() - y) / rect.h.max(1)
    }
}

/// The button the Tab key goes to from `at`: the tiles then the radio's switch, round; none lit, the first (the last with Shift).
pub fn next(at: Option<Btn>, back: bool) -> Option<Btn> {
    let all = [Btn::Queue, Btn::Library, Btn::FrontEnd, Btn::Multiplayer, Btn::Visible];
    let at = at.and_then(|btn| all.iter().position(|found| *found == btn));
    Some(all[match (at, back) {
        (None, false) => 0,
        (None, true) => all.len() - 1,
        (Some(at), false) => (at + 1) % all.len(),
        (Some(at), true) => (at + all.len() - 1) % all.len(),
    }])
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

/// The gold of a lit tile's slats: the theme's, the brighter one while the tile is held.
fn gilt(ui: &Ui, btn: Btn, pal: &crate::theme::Palette) -> Rgb {
    let target = Some(Target::Button(btn));
    if ui.hover == target && ui.pressed == target { pal.gold_hover } else { pal.gold }
}

/// The colours of a tile at rest (`tint` 0) and where its gold has opened: the gold in the middle of its slats (none at rest:
/// the tile is the band, present page or not) and its ink, gold on the band and the negative on the gold (Arthur, 14 Dec 2026).
pub fn colours(ui: &Ui, btn: Btn, tint: f32, pal: &crate::theme::Palette) -> (Option<Rgb>, Rgb) {
    match (ui.enabled(btn), tint > 0.0) {
        (false, _) => (None, pal.disabled),
        (true, false) => (None, pal.gold),
        (true, true) => (Some(gilt(ui, btn, pal)), pal.gold_text),
    }
}

/// The touch of another colour in each drawing: the text's, white on a dark theme and dark on a light one; it stays what it is
/// when the drawing goes negative.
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
    // a lit tile's gold opens from the middle of the band toward its top and its foot, and closes the same way: its rows
    let style = style();
    let opened = |part: usize, btn: Btn, rect: Rect| {
        let tint = if ui.enabled(btn) { ui.band_motion.tint(part) } else { 0.0 };
        // the balanced variant opens by whole steps
        let tint = if style == Style::Balanced { stepped(tint, 5) } else { tint };
        let half = (rect.h as f32 * tint / 2.0).ceil() as i32;
        Rect::new(rect.x, rect.y + rect.h / 2 - half, rect.w, 2 * half)
    };
    let whole = p.c.clip;
    for (part, (btn, rect)) in band.tiles.iter().enumerate() {
        let rows = opened(part, *btn, *rect);
        let gold = gilt(ui, *btn, &pal);
        if style != Style::Today {
            if let Some(image) = layer(ui, part, *btn, *rect, band.slant, p.s, style, gold, pal.header) {
                p.c.clip = if style == Style::Balanced { whole.intersect(rows) } else { whole };
                p.c.image(&image, rect.x, rect.y);
                p.c.clip = whole;
            }
        } else if !rows.is_empty() {
            p.c.clip = whole.intersect(rows);
            p.c.image(&slats(*rect, band.slant, p.s, pal.header, gold), rect.x, rect.y);
            p.c.clip = whole;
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
        let rows = opened(part, *btn, *rect);
        let size = p.px(icon.design().0 as f32);
        let cy = rect.centre().1;
        let mut behind = pal.header;
        // the gold drawing on the band, the light that passes toward the text; then its negative over the rows of gold, the
        // light toward the gold. The variants without a negative turn the drawing pale gold, in steps.
        let mut ink = colours(ui, *btn, 0.0, &pal).1;
        let negative = matches!(style, Style::Today | Style::Balanced);
        if !negative && ui.enabled(*btn) {
            ink = mix(pal.gold, mix(pal.gold, pal.text, 0.55), stepped(ui.band_motion.tint(part), 4));
            behind = middle_of(ui, part, *btn, style, gilt(ui, *btn, &pal), pal.header);
        }
        let pose = Pose { time: 1.0, before: ink, after: ink, light: pal.text, behind, touch: touch(ui, *btn, &pal) };
        picture(ui, part, icon, pose, size, (band.middle(*rect, cy), cy), p);
        let face = |ui: &Ui| match colours(ui, *btn, if rows.is_empty() { 0.0 } else { 1.0 }, &pal) {
            (Some(gold), _) if style == Style::Balanced => (Some(mix(pal.header, gold, BALANCED)), mix(pal.header, 0x000000, 0.6)),
            found => found,
        };
        if let (true, (Some(face), ink)) = (negative, face(ui)) {
            behind = face;
            p.c.clip = whole.intersect(rows);
            picture(ui, part, icon, Pose { before: ink, after: ink, light: mix(ink, face, 0.45), behind, ..pose }, size, (band.middle(*rect, cy), cy), p);
            p.c.clip = whole;
        }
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
    let lean = band.slant * band.switch.h / first.h.max(1);
    switch(p, band.switch, lean, &ui.strings.t(if on { "switch_on" } else { "switch_off" }), on, hover && enabled, focused);
}

/// The switch, leaning as the tiles do and in the band's own colours: its knob a small slab, its word on the side the knob
/// leaves free (Arthur, 14 December 2026).
fn switch(p: &mut Paint, rect: Rect, lean: i32, word: &str, on: bool, hover: bool, focused: bool) {
    let pal = p.pal;
    let edge = if focused { pal.text } else if hover { if on { pal.gold_hover } else { pal.gold } } else if on { pal.gold } else { pal.border };
    let face = if on { mix(pal.header, pal.gold, 0.22) } else { pal.header };
    let knob = if on { if hover { pal.gold_hover } else { pal.gold } } else { pal.muted };
    let thick = p.px(if focused { 2.0 } else { 1.0 }).max(1) as f64;
    let (w, h, lean) = (rect.w as f64, rect.h.max(1) as f64, lean as f64);
    // a slab `inset` px inside the switch on its four sides, `base` px along its foot from `from` px after its left corner
    let across = (h * h + lean * lean).sqrt() / h;
    let slab = |pic: &mut Pic, inset: f64, from: f64, base: f64, fill: Fill| {
        let (x, tall) = (lean * inset / h + inset * across + from, h - 2.0 * inset);
        let top = lean * tall / h;
        pic.polygon(&[(x + top, inset), (x + top + base, inset), (x + base, h - inset), (x, h - inset)], &[], fill);
    };
    let room = |inset: f64| w - lean - 2.0 * inset * across;
    let mut pic = Pic::new(rect.w.max(1) as usize, rect.h.max(1) as usize, edge, 1.0);
    slab(&mut pic, 0.0, 0.0, room(0.0), Fill::Ink);
    slab(&mut pic, thick, 0.0, room(thick), Fill::Colour(face));
    let (inset, base) = (thick + p.px(1.0) as f64, p.px(7.0) as f64);
    let from = if on { room(inset) - base } else { 0.0 };
    slab(&mut pic, inset, from, base, Fill::Colour(knob));
    p.c.image(&pic.image(), rect.x, rect.y);
    // the word, in the middle of what the knob leaves at half the switch's height
    let left = lean * inset / h + inset * across + lean * (h - 2.0 * inset) / h / 2.0;
    let (start, end) = if on { (left, left + from) } else { (left + base, left + room(inset)) };
    let free = Rect::new(rect.x + start.round() as i32, rect.y, (end - start).round() as i32, rect.h);
    let style = p.bold(5.75);
    p.text_centred(free, word, style, if on { pal.text } else { pal.muted });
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

/// A lit tile: slats of its gold from its top to its foot, over the band's own colour.
fn slats(rect: Rect, slant: i32, s: Scale, under: Rgb, gold: Rgb) -> Image {
    let (w, h) = (rect.w.max(1), rect.h.max(1));
    let mut p = Pic::new(w as usize, h as usize, gold, 1.0);
    let mut slat = |top: i32, bottom: i32, part: f32| {
        if bottom > top {
            let lean = |y: i32| slant as f64 * (h - y) as f64 / h as f64;
            let (wide, top_y, bottom_y) = ((w - slant) as f64, top as f64, bottom as f64);
            p.polygon(&[(lean(top), top_y), (lean(top) + wide, top_y), (lean(bottom) + wide, bottom_y), (lean(bottom), bottom_y)], &[],
                      Fill::Colour(mix(under, gold, part)));
        }
    };
    let (edge, tall) = (s.px(EDGE), s.px(SLAT).max(1));
    for (index, part) in SLATS.into_iter().enumerate() {
        let index = index as i32;
        slat(edge + tall * index, edge + tall * (index + 1), part);
        slat(h - edge - tall * (index + 1), h - edge - tall * index, part);
    }
    let reach = edge + tall * SLATS.len() as i32;
    slat(reach, h - reach, 1.0);
    p.image()
}

/// The variants' gold at the middle of a tile, the most it takes.
const AMBER: f32 = 0.34;
const BALANCED: f32 = 0.6;
/// The wipe's stripes, from the left line to the right one; the foot's light, from the foot up.
const STRIPES: [f32; 6] = [1.0, 0.85, 0.7, 0.55, 0.4, 0.25];
const RISE: [f32; 6] = [0.55, 0.42, 0.31, 0.22, 0.14, 0.07];

/// A variant's layer of gold over a tile at the moment shown, none while it has none.
#[allow(clippy::too_many_arguments)]
fn layer(ui: &Ui, part: usize, btn: Btn, rect: Rect, slant: i32, s: Scale, style: Style, gold: Rgb, under: Rgb) -> Option<Image> {
    let tint = if ui.enabled(btn) { ui.band_motion.tint(part) } else { 0.0 };
    let (w, h) = (rect.w.max(1), rect.h.max(1));
    let (edge, tall) = (s.px(EDGE), s.px(SLAT).max(1));
    // the rows of a lit tile: its slats from both ends to the middle, each with its share
    let mut slats = vec![];
    for (index, part) in SLATS.into_iter().enumerate() {
        let index = index as i32;
        slats.push((edge + tall * index, edge + tall * (index + 1), part));
        slats.push((h - edge - tall * (index + 1), h - edge - tall * index, part));
    }
    let reach = edge + tall * SLATS.len() as i32;
    slats.push((reach, h - reach, 1.0));
    let (rows, columns): (Vec<(i32, i32, f32)>, Vec<f32>) = match style {
        Style::Today => return None,
        // in four palette steps; the present page keeps the first
        Style::Amber => {
            let strength = AMBER * stepped(tint, 4).max(if present(ui, btn) { 0.25 } else { 0.0 });
            (slats, vec![strength])
        }
        Style::Balanced => (slats, vec![BALANCED]),
        // stripe by stripe from the left line
        Style::Wipe => {
            let shown = (stepped(tint, STRIPES.len() as u32) * STRIPES.len() as f32).round() as usize;
            (slats, STRIPES.iter().enumerate().map(|(index, part)| if index < shown { AMBER * 1.15 * part } else { 0.0 }).collect())
        }
        // row by row from the foot
        Style::Footlight => {
            let shown = (stepped(tint, RISE.len() as u32) * RISE.len() as f32).round() as usize;
            (RISE.iter().take(shown).enumerate().map(|(index, part)| (h - tall * (index as i32 + 1), h - tall * index as i32, *part)).collect(), vec![1.0])
        }
    };
    if columns.iter().all(|part| *part <= 0.0) || rows.is_empty() {
        return None;
    }
    let mut p = Pic::new(w as usize, h as usize, gold, 1.0);
    // a gap on each side, so that the slanted lines stay whole over the gold
    let gap = s.px(2.0) as f64;
    let wide = (w - slant) as f64 - 2.0 * gap;
    let across = wide / columns.len() as f64;
    let lean = |y: i32| slant as f64 * (h - y) as f64 / h as f64 + gap;
    for (column, share) in columns.iter().enumerate() {
        let (left, right) = (column as f64 * across, (column + 1) as f64 * across);
        for &(top, bottom, part) in &rows {
            if bottom > top && *share > 0.0 {
                let (top_y, bottom_y) = (top as f64, bottom as f64);
                p.polygon(&[(lean(top) + left, top_y), (lean(top) + right, top_y), (lean(bottom) + right, bottom_y), (lean(bottom) + left, bottom_y)],
                          &[], Fill::Colour(mix(under, gold, share * part)));
            }
        }
    }
    Some(p.image())
}

/// What is behind a variant's drawing, at the middle of its tile: what the waves of a play dim toward.
fn middle_of(ui: &Ui, part: usize, btn: Btn, style: Style, gold: Rgb, under: Rgb) -> Rgb {
    let tint = ui.band_motion.tint(part);
    match style {
        Style::Amber => mix(under, gold, AMBER * stepped(tint, 4).max(if present(ui, btn) { 0.25 } else { 0.0 })),
        Style::Wipe if tint > 0.5 => mix(under, gold, AMBER * 1.15 * STRIPES[2]),
        _ => under,
    }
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
// cabinet's sign and screen, the wireless sign.

/// The drawing's width and height in design pixels.
pub fn design(icon: Icon) -> (f64, f64) {
    match icon {
        Icon::TileRecomp => (48.0, 39.0),
        Icon::RecompOne => (27.0, 23.0),
        Icon::TilePlay => (47.0, 33.0),
        Icon::TileFrontEnd => (29.0, 39.0),
        Icon::TileMulti => (53.0, 38.0),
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
        _ => antenna(p, pose),
    }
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
    let (cartridge, chip) = (Tone::from(ink(pose, 0.0, 0.45)), Tone::from(ink(pose, 0.36, 0.86)));
    let mut front = Cells::new(48, 39);
    cartridge_body(&mut front, 10, cartridge);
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
    all.over(&front, 0, 0, true);
    cartridge_face(&mut all, 10, touched(pose).into());
    // the chip: its frame, its die
    all.rect(31, 15, 43, 27, None);
    all.rect(33, 17, 41, 25, Some(touched(pose).into()));
    let turned = usize::from((0.25..0.75).contains(&smooth(time)));
    all.rows(38, 0, &GEAR[turned], Tone::Ink);
    all.rows(1, 32, &SMALL_GEAR[turned], Tone::Ink);
    all.emit(p);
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
/// rest) and nothing of the tile's gold.
pub fn button_picture(icon: Icon, size: i32, time: f64, enabled: bool, p: &mut Paint) -> Image {
    let pal = p.pal;
    let (ink, touch) = if enabled { (pal.gold, pal.text) } else { (pal.disabled, pal.disabled) };
    let pose = Pose { time, before: ink, after: ink, light: pal.text, behind: pal.button, touch };
    posed(icon, size, 0, &pose)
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
/// comes back, both by whole pixels so that every cell stays sharp.
fn play(p: &mut Pic, pose: Option<&Pose>) {
    let time = pose.map_or(1.0, |pose| pose.time);
    let push = (2.0 * p.scale * swell(share(time, 0.0, 0.6))).round();
    let slide = (4.5 * p.scale * swell(share(time, 0.08, 1.0).powf(0.8))).round();
    p.shift.0 += push;
    let mut all = Cells::new(47, 33);
    all.over(&pad(), 0, 1, false);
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

/// Two pads and the wireless sign. Played, its waves go out one by one.
fn multi(p: &mut Pic, pose: Option<&Pose>) {
    let wave = |index: usize| pose.map_or(Tone::Ink, |pose| Tone::Colour(pose.dimmed(0.08 + 0.17 * index as f64, pose.touch)));
    let mut all = Cells::new(53, 38);
    let pad = small_pad();
    // the far pad, then the near one with a cell of nothing around it
    all.over(&pad, 28, 6, false);
    all.over(&pad, 1, 16, true);
    all.rect(22, 13, 24, 15, Some(touched(pose).into()));
    for (index, radius) in [5.0, 9.0, 13.0].into_iter().enumerate() {
        all.ring((23.0, 14.0), (radius - 1.0, radius + 1.0), (228.0, 312.0), wave(index));
    }
    all.emit(p);
}

/// The Front-end's arcade cabinet, from the front (Arthur, 20 December 2026: the wall of covers before it was too big and too busy
/// beside its neighbours): the sign, the screen, the stick and three buttons, the door of the coins, the base. `#` the ink, `o` the
/// touch of the text's colour.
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
    "...##.ooooooooooooooooo.##...",
    "...##.ooooooooooooooooo.##...",
    "...##.ooooooooooooooooo.##...",
    "...##.ooooooooooooooooo.##...",
    "...##.ooooooooooooooooo.##...",
    "...##.ooooooooooooooooo.##...",
    "...#........ooooooooooo.##...",
    "...#..####..ooooooooooo.##...",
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
/// Played, the light passes over the cabinet; its own play comes with Arthur's remarks on the buttons' animations.
/// The variants hollow its screen (Arthur, 21 December 2026: too heavy a white beside the others): the band shows through it.
fn front_end(p: &mut Pic, pose: Option<&Pose>) {
    let (light, touch) = (Tone::from(ink(pose, 0.0, 0.6)), Tone::from(touched(pose)));
    let hollow = style() != Style::Today;
    let mut all = Cells::new(29, 39);
    for (y, line) in CABINET.iter().enumerate() {
        for (x, cell) in line.bytes().enumerate() {
            let tone = match cell {
                b'#' => light,
                b'o' if hollow && y > 8 => continue,
                b'o' => touch,
                _ => continue,
            };
            all.set(x as i32, y as i32, Some(tone));
        }
    }
    all.emit(p);
}

/// A mast and its waves on both sides, leaning as the tiles do (Arthur, 14 December 2026: the sign and its switch on one
/// leaning line): each cell is asked where it would be in the upright sign, so the waves stay whole. Turned on, they go out
/// one after the other.
fn antenna(p: &mut Pic, pose: Option<&Pose>) {
    let wave = |index: usize| pose.map_or(Tone::Ink, |pose| Tone::Colour(pose.wave(0.1 + 0.3 * index as f64)));
    let mut all = Cells::new(SIGN.0 as i32, SIGN.1 as i32);
    let (lean, centre) = ((SLANT / crate::view::HEADER) as f64, (MAST as f64, 11.0));
    for y in 0..all.h {
        for x in 0..all.w {
            let upright = (x as f64 + 0.5 - lean * (all.h as f64 - 1.0 - y as f64), y as f64 + 0.5);
            let (dx, dy) = (upright.0 - centre.0, upright.1 - centre.1);
            let (reach, angle) = (dx.hypot(dy), dy.atan2(dx).to_degrees().abs());
            if reach < 2.8 || dx.abs() < 1.0 && dy >= 0.0 {
                all.set(x, y, Some(Tone::Ink));
            }
            for (index, radius) in [6.5, 10.5].into_iter().enumerate() {
                if (reach - radius).abs() < 1.0 && !(42.0..=138.0).contains(&angle) {
                    all.set(x, y, Some(wave(index)));
                }
            }
        }
    }
    all.emit(p);
}
