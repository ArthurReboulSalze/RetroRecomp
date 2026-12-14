//! The middle of the header band (Arthur's mock-up of 14 December 2026): four slanted tiles, Recomp., Play, Front-end and
//! Multi, each a drawing over its word, then the radio sign with its ON / OFF switch. One colour, the theme's. The tiles run the
//! band's whole height, as if it had cut them: neither top nor bottom, one slanted line between two neighbours and one at each
//! end; the present page is its tile filled from line to line (Arthur, the same day, on trying it). The drawings are our own, in design pixels on whole pixels at 100 %, drawn at the size they are shown (raster.rs).

use crate::app::Ui;
use crate::band_motion::{self as motion, share, smooth, swell, Pose};
use crate::gfx::{Image, Rect};
use crate::icons::Icon;
use crate::paint::{Paint, Scale};
use crate::raster::{Fill, Pic};
use crate::text::Style;
use crate::theme::{mix, Rgb};
use crate::view::{Btn, Target};

/// The tiles, left to right, each with its drawing and its word.
pub const TILES: [(Btn, Icon, &str); 4] = [
    (Btn::Queue, Icon::TileRecomp, "tile_recomp"),
    (Btn::Library, Icon::TilePlay, "tile_play"),
    (Btn::FrontEnd, Icon::TileFrontEnd, "tile_front_end"),
    (Btn::Multiplayer, Icon::TileMulti, "tile_multi"),
];

/// The tiles' shape: how far one is from the next, how far their top leans to the right, and the share a drawing takes of its
/// design size.
#[derive(Clone, Copy, Debug, PartialEq)]
struct Shape {
    step: f32,
    slant: f32,
    picture: f32,
    words: bool,
}

const WORDED: Shape = Shape { step: 71.0, slant: 41.0, picture: 1.0, words: true };
/// Where the window is too narrow for the words: narrower tiles, the drawings alone.
const BARE: Shape = Shape { step: 64.0, slant: 41.0, picture: 0.8, words: false };
/// How far the lighter tint goes from the accent to the text's colour.
const LIT: f32 = 0.65;
/// The slanted lines.
const LINE: f32 = 1.25;
/// The words' foot, above the band's line.
const FOOT: f32 = 12.0;
const SIGN: f32 = 23.0;
const SWITCH: (f32, f32) = (30.0, 13.0);
/// Between the last slanted line and the radio, where they are the nearest: at the radio's top, where the line has leant REACH.
const APART: f32 = 10.0;
const REACH: f32 = 31.0;

#[derive(Clone, Default, Debug)]
pub struct Band {
    /// Each tile's button and box; the box leans: `slant` of its width is the lean of its top.
    pub tiles: Vec<(Btn, Rect)>,
    pub slant: i32,
    pub words: bool,
    picture: f32,
    /// The radio sign and, under it, its switch: one button.
    pub visible: Rect,
    pub sign: Rect,
    pub switch: Rect,
}

fn shape(words: bool) -> Shape {
    let step = || std::env::var("RETRO_RECOMP_PREVIEW_STEP").ok()?.parse().ok();
    if !words { BARE } else if cfg!(test) { Shape { step: step().unwrap_or(WORDED.step), ..WORDED } } else { WORDED }
}

/// The width of the whole group: the tiles, the radio sign and its switch.
pub fn width(s: Scale, words: bool) -> i32 {
    let z = shape(words);
    4 * s.px(z.step) + s.px(REACH) + s.px(APART) + s.px(SWITCH.0)
}

pub fn layout(s: Scale, header: Rect, left: i32, words: bool) -> Band {
    let z = shape(words);
    let (step, slant) = (s.px(z.step), s.px(z.slant));
    let mut band = Band { slant, words, picture: z.picture, ..Band::default() };
    let mut x = left;
    for (btn, _, _) in TILES {
        band.tiles.push((btn, Rect::new(x, header.y, step + slant, header.h)));
        x += step;
    }
    let (w, h) = (s.px(SWITCH.0), s.px(SWITCH.1));
    let x = x + s.px(REACH) + s.px(APART);
    let (sign, between) = (s.px(SIGN), s.px(4.0));
    let top = header.y + (header.h - sign - between - h) / 2;
    band.sign = Rect::new(x + (w - sign) / 2, top, sign, sign);
    band.switch = Rect::new(x, top + sign + between, w, h);
    band.visible = Rect::new(x, top, w, sign + between + h);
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
        Btn::Multiplayer => ui.mp.open,
        Btn::FrontEnd => ui.wall.open,
        Btn::Library => ui.games.open && !ui.options_open && !ui.wall.open,
        Btn::Queue => !ui.games.open && !ui.options_open && !ui.wall.open,
        _ => false,
    }
}

/// What is lit in the band: a tile under the pointer or with the keyboard's focus, the radio when it is on.
pub fn lit(ui: &Ui) -> [bool; motion::PARTS] {
    let on = |btn: Btn| ui.enabled(btn) && (ui.hover == Some(Target::Button(btn)) || ui.band_focus == Some(btn));
    [on(Btn::Queue), on(Btn::Library), on(Btn::FrontEnd), on(Btn::Multiplayer), ui.visible]
}

/// The colours of a tile: its face and its ink, `tint` (0 to 1) on the way to the lighter ones. Only the present page has a face
/// of its own; every other tile is the band itself, under the pointer too (Arthur, 14 Dec 2026).
pub fn colours(ui: &Ui, btn: Btn, tint: f32, pal: &crate::theme::Palette) -> (Option<Rgb>, Rgb) {
    let target = Some(Target::Button(btn));
    let held = ui.hover == target && ui.pressed == target;
    if !ui.enabled(btn) {
        (None, pal.disabled)
    } else if present(ui, btn) {
        (Some(mix(pal.gold, pal.gold_hover, tint)), pal.gold_text)
    } else {
        (None, mix(pal.gold, pal.text, if held { 0.9 } else { LIT * tint }))
    }
}

/// The frame of a play: the picture in `room` px of its own around it, since a part may go a little past its box.
fn posed(icon: Icon, size: i32, room: i32, ink: Rgb, pose: &Pose) -> Image {
    let (width, height) = icon.design();
    let scale = size as f64 / width;
    let tall = (height * scale).round().max(1.0) as i32;
    let mut p = Pic::new((size + 2 * room) as usize, (tall + 2 * room) as usize, ink, scale);
    p.shift = (room as f64, room as f64);
    draw(icon, &mut p, Some(pose));
    p.image()
}

/// The picture of a tile or the radio sign, as it rests or as it plays.
fn picture(ui: &Ui, part: usize, icon: Icon, ink: Rgb, before: Rgb, behind: Rgb, light: Rgb, size: i32, centre: (i32, i32), p: &mut Paint) {
    let Some(time) = ui.band_motion.play(part) else { return p.icon(icon, ink, size, false, centre) };
    let room = p.px(8.0);
    let image = posed(icon, size, room, ink, &Pose { time, before, after: ink, light, behind });
    p.c.image(&image, centre.0 - image.width as i32 / 2, centre.1 - image.height as i32 / 2);
}

fn word_style(s: Scale) -> Style {
    Style::bold(s.pt(7.5))
}

pub fn paint(ui: &Ui, band: &Band, p: &mut Paint) {
    let pal = p.pal;
    for (part, (btn, rect)) in band.tiles.iter().enumerate() {
        if let Some(face) = colours(ui, *btn, ui.band_motion.tint(part), &pal).0 {
            p.c.image(&slanted(rect.w, rect.h, band.slant, face), rect.x, rect.y);
        }
    }
    // one line between two neighbours, one at each end
    let thick = LINE * p.s.0;
    let room = thick.ceil() as i32 + 1;
    if let (Some((_, first)), Some((_, last))) = (band.tiles.first(), band.tiles.last()) {
        let line = separator(band.slant, first.h, room, thick, pal.gold);
        for x in band.tiles.iter().map(|(_, rect)| rect.x).chain([last.right() - band.slant]) {
            p.c.image(&line, x - room, first.y);
        }
    }
    for (part, ((btn, rect), (_, icon, word))) in band.tiles.iter().zip(TILES).enumerate() {
        let (face, ink) = colours(ui, *btn, ui.band_motion.tint(part), &pal);
        let behind = face.unwrap_or(pal.header);
        let before = colours(ui, *btn, 0.0, &pal).1;
        // the light: toward the text on the band; on the present page's full tile, toward the tile
        let light = if face.is_some() { mix(ink, behind, 0.45) } else { pal.text };
        let size = p.px(icon.design().0 as f32 * band.picture);
        let tall = p.px(icon.design().1 as f32 * band.picture);
        if band.words {
            let style = word_style(p.s);
            let line = p.text.line_height(style);
            let y = rect.bottom() - p.px(FOOT) - line;
            let cy = rect.y + p.px(9.0) + (y - rect.y - p.px(9.0)) / 2;
            let centre = (band.middle(*rect, cy), cy.max(rect.y + p.px(7.0) + tall / 2));
            picture(ui, part, icon, ink, before, behind, light, size, centre, p);
            let cx = band.middle(*rect, y + line / 2);
            let room = rect.w - band.slant - p.px(4.0);
            p.text_centred(Rect::new(cx - room / 2, y, room, line), &ui.strings.t(word), style, ink);
        } else {
            let cy = rect.centre().1;
            picture(ui, part, icon, ink, before, behind, light, size, (band.middle(*rect, cy), cy), p);
        }
        if *btn == Btn::Multiplayer && ui.visible && ui.nearby_count > 0 {
            count(p, (rect.right() - p.px(17.0), rect.y + p.px(12.0)), ui.nearby_count.min(99), behind);
        }
    }
    // the radio sign over its switch
    let target = Some(Target::Button(Btn::Visible));
    let (on, hover, focused) = (ui.visible, ui.hover == target, ui.band_focus == Some(Btn::Visible));
    let enabled = ui.enabled(Btn::Visible);
    let ink = if !enabled { pal.disabled } else if on { if hover { pal.gold_hover } else { pal.gold } } else if hover { pal.text } else { pal.muted };
    picture(ui, motion::RADIO, Icon::Antenna, ink, pal.gold, pal.header, pal.text, band.sign.w, band.sign.centre(), p);
    switch(p, band.switch, &ui.strings.t(if on { "switch_on" } else { "switch_off" }), on, hover && enabled, focused);
}

/// A real switch: its word on the side the knob leaves free.
fn switch(p: &mut Paint, rect: Rect, word: &str, on: bool, hover: bool, focused: bool) {
    let pal = p.pal;
    let radius = rect.h / 2;
    let edge = if focused { pal.text } else if hover { pal.gold } else if on { mix(pal.header, pal.green, 0.75) } else { pal.border };
    let face = if on { mix(pal.header, pal.green, 0.4) } else { pal.button };
    let thick = p.px(if focused { 2.0 } else { 1.0 }).max(1);
    p.c.round_rect(rect, radius, edge);
    p.c.round_rect(rect.inset(thick, thick), (radius - thick).max(0), face);
    let knob = rect.h / 2 - p.px(2.0);
    let cx = if on { rect.right() - radius } else { rect.x + radius };
    p.c.disc(cx as f32, rect.y as f32 + rect.h as f32 / 2.0, knob as f32, if on { pal.gold } else { pal.muted });
    let room = rect.w - rect.h - p.px(1.0);
    let free = Rect::new(if on { rect.x + p.px(3.0) } else { rect.right() - room - p.px(3.0) }, rect.y, room, rect.h);
    let style = p.bold(5.75);
    p.text_centred(free, word, style, if on { pal.text } else { pal.muted });
}

impl Band {
    /// The place a moving part is drawn in again: a tile with its two lines, or the radio sign.
    pub fn place(&self, part: usize, s: Scale) -> Rect {
        match self.tiles.get(part) {
            Some((_, rect)) => Rect::new(rect.x - s.px(3.0), rect.y, rect.w + 2 * s.px(3.0), rect.h),
            None => self.sign.inset(-s.px(8.0), -s.px(8.0)),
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

/// A leaning tile filled from its top to its foot, `slant` px of its width being its lean.
fn slanted(w: i32, h: i32, slant: i32, face: Rgb) -> Image {
    let mut p = Pic::new(w.max(1) as usize, h.max(1) as usize, face, 1.0);
    let (w, h, slant) = (w as f64, h as f64, slant as f64);
    p.polygon(&[(slant, 0.0), (w, 0.0), (w - slant, h), (0.0, h)], &[], Fill::Ink);
    p.image()
}

/// A slanted line `thick` px wide, its foot `room` px from the picture's left.
fn separator(slant: i32, h: i32, room: i32, thick: f32, ink: Rgb) -> Image {
    let mut p = Pic::new((slant + 2 * room).max(1) as usize, h.max(1) as usize, ink, 1.0);
    let (h, slant, foot) = (h as f64, slant as f64, room as f64);
    // the same width across the line at every lean; real pixels, so nothing is rounded to whole ones
    let half = thick as f64 / 2.0 * (h * h + slant * slant).sqrt() / h;
    p.fill(&[vec![(foot + slant - half, 0.0), (foot + slant + half, 0.0), (foot + half, h), (foot - half, h)]], &Fill::Ink);
    p.image()
}

// --- the drawings -----------------------------------------------------------------------------------------------------------

/// The drawing's width and height in design pixels.
pub fn design(icon: Icon) -> (f64, f64) {
    match icon {
        Icon::TileRecomp => (48.0, 39.0),
        Icon::TilePlay => (46.0, 33.0),
        Icon::TileFrontEnd => (59.0, 39.0),
        Icon::TileMulti => (53.0, 38.0),
        _ => (28.0, 28.0),
    }
}

/// A drawing as it rests, or at one moment of its play (band_motion.rs).
pub fn draw(icon: Icon, p: &mut Pic, pose: Option<&Pose>) {
    match icon {
        Icon::TileRecomp => recomp(p, pose),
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

/// A wheel of eight teeth, turned by `turn` of the way to its next tooth.
fn gear(p: &mut Pic, cx: f64, cy: f64, radius: f64, turn: f64) {
    for index in 0..8 {
        let angle = (index as f64 + turn) * std::f64::consts::FRAC_PI_4;
        let (along, across) = ((angle.cos(), angle.sin()), (-angle.sin(), angle.cos()));
        let corner = |reach: f64, side: f64| (cx + along.0 * reach + across.0 * side, cy + along.1 * reach + across.1 * side);
        let (inner, outer, half) = (radius - 1.3, radius + 1.1, 0.85);
        p.polygon(&[corner(inner, -half), corner(outer, -half * 0.8), corner(outer, half * 0.8), corner(inner, half)], &[], Fill::Ink);
    }
    p.ring(cx, cy, radius, radius * 0.52, None, Fill::Ink);
}

/// An arc that grows from its tail to its head, and the head: angles in degrees, clockwise as y goes down. `head`:
/// its size, 1 at rest.
fn swoosh(p: &mut Pic, centre: (f64, f64), radius: f64, (from, to): (f64, f64), head: f64, fill: Fill) {
    let steps = 24;
    let at = |angle: f64, reach: f64| (centre.0 + reach * angle.to_radians().cos(), centre.1 + reach * angle.to_radians().sin());
    let (mut outer, mut inner) = (Vec::new(), Vec::new());
    for step in 0..=steps {
        let part = step as f64 / steps as f64;
        let angle = from + (to - from) * part;
        let half = 0.6 + 0.9 * part;
        let point = at(angle, radius + half);
        outer.push(p.point(point.0, point.1));
        let point = at(angle, radius - half);
        inner.push(p.point(point.0, point.1));
    }
    inner.reverse();
    outer.extend(inner);
    p.fill(&[outer], &fill);
    let turn = (to - from).signum();
    let tip = at(to + turn * 21.0 * head, radius + 0.6 * head);
    let (a, b) = (at(to - turn * 2.0 * head, radius + 4.2 * head), at(to - turn * 2.0 * head, radius - 4.2 * head));
    p.polygon(&[a, tip, b], &[], fill);
}

/// The two arrows: from the cartridge to the chip, and back. Each one's centre, and the angles of its tail and its head.
const ARROWS: [((f64, f64), (f64, f64)); 2] = [((22.0, 17.0), (222.0, 305.0)), ((25.0, 22.0), (42.0, 125.0))];
/// Between an arrow that leaves and the one that follows, as a share of its length.
const GAP: f64 = 0.3;

/// A cartridge turned into a chip: the two with an arrow each way, and two gears. Played, the arrows run, the light goes from the
/// cartridge to the chip and the gears turn by one tooth.
fn recomp(p: &mut Pic, pose: Option<&Pose>) {
    // the light goes round with the arrows: the cartridge, the chip
    let light = || ink(pose, 0.0, 0.45);
    // the cartridge: its ridged side, its label, its connector
    p.rect(0.0, 10.0, 20.0, 27.0, 1.0, light());
    p.rect(3.0, 27.0, 17.0, 30.0, 0.0, light());
    for y in [12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0] {
        p.rect(2.0, y, 5.0, y + 1.0, 0.0, Fill::Erase);
    }
    p.rect(6.0, 10.0, 7.0, 27.0, 0.0, Fill::Erase);
    p.frame(9.0, 12.0, 18.0, 22.0, 1.0, 0.0, Fill::Erase);
    p.rect(12.0, 24.0, 15.0, 25.0, 0.0, Fill::Erase);
    for x in [5.0, 8.0, 11.0, 14.0] {
        p.rect(x, 28.0, x + 1.0, 30.0, 0.0, Fill::Erase);
    }
    let light = || ink(pose, 0.36, 0.86);
    // the chip: its pins, its frame, its die
    for at in [0.0, 3.0, 6.0, 9.0] {
        for (x1, y1, x2, y2) in [(32.0 + at, 11.0, 33.0 + at, 14.0), (32.0 + at, 28.0, 33.0 + at, 31.0)] {
            p.rect(x1, y1, x2 + 0.5, y2, 0.0, light());
        }
        p.rect(27.0, 16.0 + at, 30.0, 17.5 + at, 0.0, light());
        p.rect(44.0, 16.0 + at, 47.0, 17.5 + at, 0.0, light());
    }
    p.frame(30.0, 14.0, 44.0, 28.0, 1.0, 1.5, light());
    p.rect(33.0, 17.0, 41.0, 25.0, 0.5, light());
    // each arrow runs along its own way: it leaves by its head, a gap behind it, and the next one follows from its tail
    let time = pose.map_or(0.0, |pose| pose.time);
    for ((centre, (from, to)), start) in ARROWS.into_iter().zip([0.0, 0.34]) {
        let run = (1.0 + GAP) * smooth(share(time, start, start + 0.66));
        let along = |way: f64| from + (to - from) * way;
        if run < 1.0 {
            swoosh(p, centre, 13.5, (along(run), to), 1.0 - smooth(share(run, 0.6, 1.0)), ink(pose, start, start + 0.6));
        }
        if run > GAP {
            swoosh(p, centre, 13.5, (from, along(run - GAP)), smooth(share(run, GAP, GAP + 0.4)), ink(pose, start, start + 0.6));
        }
    }
    gear(p, 42.0, 5.0, 3.6, smooth(time));
    gear(p, 4.5, 35.0, 2.6, -smooth(time));
}

/// A gamepad 40 wide and 25 high in its own units, its top left corner at (x, y), `k` design pixels a unit.
fn pad(p: &mut Pic, x: f64, y: f64, k: f64, margin: f64) {
    let at = |px: f64, py: f64| (x + px * k, y + py * k);
    let grown = |points: &[(f64, f64)], by: f64| -> Vec<(f64, f64)> {
        points.iter().map(|&(px, py)| at(20.0 + (px - 20.0) * (1.0 + by / 20.0), 12.0 + (py - 12.0) * (1.0 + by / 12.0))).collect()
    };
    let body = [(5.5, 1.0), (13.0, 1.0), (15.5, 3.0), (24.5, 3.0), (27.0, 1.0), (34.5, 1.0), (38.0, 6.0), (40.0, 18.0), (37.5, 25.0), (32.5, 25.0),
                (27.0, 17.0), (13.0, 17.0), (7.5, 25.0), (2.5, 25.0), (0.0, 18.0), (2.0, 6.0)];
    let round = [3.0, 2.0, 1.0, 1.0, 2.0, 3.0, 4.0, 4.0, 3.0, 3.0, 2.0, 2.0, 3.0, 3.0, 4.0, 4.0].map(|r: f64| r * k);
    if margin > 0.0 {
        p.polygon(&grown(&body, margin / k), &round, Fill::Erase);
    }
    p.polygon(&grown(&body, 0.0), &round, Fill::Ink);
    // the cross, the four buttons, Select and Start
    let cut = |p: &mut Pic, x1: f64, y1: f64, x2: f64, y2: f64| {
        let ((x1, y1), (x2, y2)) = (at(x1, y1), at(x2, y2));
        p.rect(x1, y1, x2, y2, 0.0, Fill::Erase);
    };
    cut(p, 8.0, 5.5, 11.0, 14.5);
    cut(p, 5.0, 8.5, 14.0, 11.5);
    for (cx, cy) in [(30.5, 6.4), (30.5, 13.6), (26.9, 10.0), (34.1, 10.0)] {
        let (cx, cy) = at(cx, cy);
        p.disc(cx, cy, 1.75 * k, Fill::Erase);
    }
    cut(p, 16.4, 11.0, 19.2, 12.8);
    cut(p, 21.0, 11.0, 23.8, 12.8);
}

/// Its cable: up from the middle of the pad, a bend to the right, up again.
fn cable(p: &mut Pic, x: f64, y: f64, k: f64, width: f64) {
    let points: Vec<(f64, f64)> = [(0.0, 3.0), (0.2, 0.0), (1.2, -2.0), (3.5, -3.2), (6.0, -4.2), (7.4, -6.0), (7.8, -8.6)].iter()
        .map(|&(px, py)| (x + px * k + 0.0013, y + py * k + 0.0013)).collect();
    p.path(&points, width + 0.001, 1, true);
}

/// A pad and the play triangle over its right hand. Played, the pad gives a push, by whole pixels so that its buttons stay
/// sharp, and the triangle slides to the right and comes back.
fn play(p: &mut Pic, pose: Option<&Pose>) {
    let time = pose.map_or(0.0, |pose| pose.time);
    let push = (2.0 * p.scale * swell(share(time, 0.0, 0.6))).round();
    p.shift.0 += push;
    cable(p, 19.0, 7.0, 0.95, 1.7);
    pad(p, 0.0, 7.0, 0.95, 0.0);
    p.shift.0 -= push;
    p.shift.0 += 4.5 * p.scale * swell(share(time, 0.08, 1.0).powf(0.8));
    p.polygon(&[(26.5, 3.5), (48.5, 17.0), (26.5, 30.5)], &[1.0], Fill::Erase);
    p.polygon(&[(28.5, 7.5), (46.0, 17.0), (28.5, 26.5)], &[1.2], ink(pose, 0.0, 1.0));
}

/// Two pads and the wireless sign. Played, its waves go out one by one.
fn multi(p: &mut Pic, pose: Option<&Pose>) {
    let wave = |index: usize| pose.map_or(Fill::Ink, |pose| Fill::Colour(pose.wave(0.08 + 0.17 * index as f64)));
    cable(p, 40.5, 11.5, 0.62, 1.4);
    pad(p, 28.0, 10.5, 0.62, 0.0);
    cable(p, 11.5, 22.5, 0.66, 1.4);
    pad(p, 0.0, 21.0, 0.66, 1.4);
    p.disc(23.0, 14.2, 1.7, ink(pose, 0.0, 0.5));
    for (index, radius) in [5.6, 9.4, 13.2].into_iter().enumerate() {
        p.arc_in(23.0, 14.2, radius, 1.75, (228.0, 312.0), wave(index));
    }
}

/// The wall of games: small boxes leaning with the tile, the three dots of a page over them. Each glyph 7 x 8 cells.
const GLYPHS: [[&str; 8]; 11] = [
    ["..#.#..", ".#####.", "..###..", "..###..", "..###..", ".#####.", "#######", "......."], // a tower
    [".......", "..#.#..", ".#####.", "#.##.##", "#######", "##...##", "#.....#", "......."], // a pad
    ["...#...", "...#...", "#######", ".#####.", "..###..", ".##.##.", ".#...#.", "......."], // a star
    ["#######", ".......", "#######", ".......", ".##.##.", "#######", "#.....#", "......."], // a visor
    ["#.....#", ".#...#.", ".#####.", "##.#.##", "#######", "#.###.#", "#.....#", ".##.##."], // an invader
    [".####..", "##..##.", "....##.", "...##..", "..##...", ".......", "..##...", "......."], // ? (cut out of a full box)
    ["", "", "", "", "", "", "", ""], // a road: its two bands are drawn whole (on a scale between two, steps of cells would close up)
    ["..###..", ".#####.", "##.#.##", "#######", "##...##", ".#####.", "..###..", "......."], // a face
    ["..##...", "..##...", "#######", "#######", "..##.##", "..##.##", "....##.", "......."], // blocks
    [".......", ".####..", "######.", "######.", ".#####.", "..###..", ".......", "......."], // a planet
    ["#######", "##...##", "#.....#", "#..#..#", "##.#.##", "#######", "...#...", "......."], // a helm
];

/// Played, the light goes over the boxes in a diagonal, from the bottom left to the top right, one after the other.
fn front_end(p: &mut Pic, pose: Option<&Pose>) {
    let light = |step: f64| ink(pose, 0.09 * step, 0.09 * step + 0.42);
    for x in [15.0, 19.0, 23.0] {
        p.rect(x, 0.0, x + 2.0, 2.0, 0.0, light(4.0));
    }
    // (row, its first column, its glyphs; the two « ? » and the blocks are full boxes)
    let rows: [(f64, f64, &[usize]); 3] = [(4.0, 12.0, &[0, 1, 2, 3]), (16.0, 0.0, &[4, 5, 5, 6, 7]), (28.0, 0.0, &[8, 9, 10, 6])];
    for (row, (y, start, glyphs)) in rows.into_iter().enumerate() {
        for (index, &glyph) in glyphs.iter().enumerate() {
            let x = start + index as f64 * 12.0;
            let full = matches!(glyph, 5 | 8);
            let step = x / 12.0 + (2 - row) as f64;
            if full {
                p.rect(x, y, x + 11.0, y + 11.0, 0.0, light(step));
            } else {
                p.frame(x, y, x + 11.0, y + 11.0, 1.0, 0.0, light(step));
            }
            if glyph == 6 {
                p.polygon(&[(x + 2.0, y + 6.0), (x + 6.0, y + 2.0), (x + 9.0, y + 2.0), (x + 2.0, y + 9.0)], &[], light(step));
                p.polygon(&[(x + 9.0, y + 4.5), (x + 9.0, y + 7.0), (x + 7.0, y + 9.0), (x + 4.5, y + 9.0)], &[], light(step));
            }
            for (row, line) in GLYPHS[glyph].iter().enumerate() {
                let mut column = 0;
                let cells = line.as_bytes();
                while column < cells.len() {
                    let run = cells[column..].iter().take_while(|&&cell| cell == b'#').count();
                    if run > 0 {
                        let (x1, y1) = (x + 2.0 + column as f64, y + 2.0 + row as f64);
                        p.rect(x1, y1, x1 + run as f64, y1 + 1.0, 0.0, if full { Fill::Erase } else { light(step) });
                    }
                    column += run.max(1);
                }
            }
        }
    }
}

/// A mast and its waves on both sides. Turned on, they go out one after the other.
fn antenna(p: &mut Pic, pose: Option<&Pose>) {
    let wave = |index: usize| pose.map_or(Fill::Ink, |pose| Fill::Colour(pose.wave(0.1 + 0.3 * index as f64)));
    p.disc(14.0, 11.0, 2.6, Fill::Ink);
    p.rect(13.0, 12.0, 15.0, 25.0, 0.0, Fill::Ink);
    for (index, radius) in [7.0, 11.5].into_iter().enumerate() {
        p.arc_in(14.0, 11.0, radius, 2.0, (-48.0, 48.0), wave(index));
        p.arc_in(14.0, 11.0, radius, 2.0, (132.0, 228.0), wave(index));
    }
}

/// The word of a tile fits beside its leaning sides in every language (view's test asks it).
#[cfg(test)]
pub fn word_room(s: Scale) -> i32 {
    s.px(WORDED.step) - s.px(10.0)        // the word leaves air on both its sides
}

#[cfg(test)]
pub fn word_width(text: &mut crate::text::Text, s: Scale, word: &str) -> i32 {
    text.width(word, word_style(s))
}
