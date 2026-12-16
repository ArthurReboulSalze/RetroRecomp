//! The shop's name styles, drawn as the site draws them (its stylesheet, « .name--<look> »): the letters are a coverage mask
//! filled pixel by pixel, on the glow the style has behind them. A style that moves keeps its letters and what is under them
//! (`LiveName`), so that its next frame writes those pixels and nothing else.

use std::time::Instant;

use crate::gfx::{Canvas, Rect};
use crate::json::Json;
use crate::looks::colour;
use crate::text::{Style, Text};
use crate::theme::{mix, Palette, Rgb};

pub const NAME_GOLD: Rgb = 0xffd24a;
pub const NAME_AMBER: Rgb = 0xff9a1f;
pub const NAME_LIGHT: Rgb = 0xfff4c2;
/// Between two frames of the names that move: 25 a second, each one the letters' pixels only.
pub const FRAME_MS: u64 = 40;
/// Every style comes back to its start after this many seconds (3.2, 3, 5, 1.6, 6 and 10 s all divide it).
const ROUND: f64 = 240.0;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum NameKind {
    Gold,
    Gradient,
    Sparkle,
    Scanline,
    Lcd,
    Crt,
    Shimmer,
    Foil,
    Cycle,
    Molten,
    Starfield,
}

use NameKind::*;

#[derive(Clone, Copy, PartialEq, Debug)]
pub struct NameStyle {
    pub kind: NameKind,
    pub colours: [Rgb; 4],
    /// Drawn on a light theme: its colours are darkened and its glow is quieter.
    light: bool,
}

/// A glow or an edge behind the letters, in the site's own units (a pixel at 96 dpi).
struct Halo {
    dx: f32,
    dy: f32,
    blur: f32,
    colour: Rgb,
    alpha: f32,
}

const fn halo(dx: f32, dy: f32, blur: f32, colour: Rgb, alpha: f32) -> Halo {
    Halo { dx, dy, blur, colour, alpha }
}

impl NameStyle {
    /// The catalog's `data`: the effect named by `look`; one this version does not know is drawn as its plain `style`.
    pub fn from_json(data: &Json) -> Option<NameStyle> {
        let kind = match (data.get("look").str(), data.get("style").str()) {
            ("scanline", _) => Scanline,
            ("lcd", _) => Lcd,
            ("crt", _) => Crt,
            ("shimmer", _) => Shimmer,
            ("foil", _) => Foil,
            ("palette", _) => Cycle,
            ("molten", _) => Molten,
            ("starfield", _) => Starfield,
            (_, "gold") => Gold,
            (_, "gradient") => Gradient,
            (_, "sparkle") => Sparkle,
            _ => return None,
        };
        let mut colours = match kind {
            Gold | Sparkle => [NAME_GOLD, NAME_LIGHT, NAME_LIGHT, NAME_LIGHT],
            Gradient => [NAME_GOLD, NAME_AMBER, NAME_AMBER, NAME_AMBER],
            Scanline => [NAME_GOLD, 0x7a4f00, 0x7a4f00, 0x7a4f00],
            Lcd => [0x9bbc0f, 0x8bac0f, 0x306230, 0x0f380f],
            Crt => [0xc9f4ff, 0xff3d6e, 0x3da2ff, 0x3da2ff],
            Shimmer => [NAME_GOLD, 0xffffff, 0xffe58a, 0xffe58a],
            Foil => [0xe2b43c, NAME_LIGHT, 0xa8740f, 0xa8740f],
            Cycle => [0xff5c8a, NAME_GOLD, 0x5ee3a1, 0x5cc8ff],
            Molten => [0xffa21f, 0xfff1b8, 0xd9520b, 0xd9520b],
            Starfield => [0x7d93ff, 0xffffff, 0xb58cff, 0xb58cff],
        };
        for (known, given) in colours.iter_mut().zip(data.get("colors").arr()) {
            *known = colour(given).unwrap_or(*known);
        }
        Some(NameStyle { kind, colours, light: false })
    }

    pub fn moves(&self) -> bool {
        matches!(self.kind, Sparkle | Shimmer | Foil | Cycle | Molten | Starfield)
    }

    /// The same style over `background`: as it was bought on a dark theme; on a light one each colour keeps its hue and is
    /// darkened until it reads there (a pale gold on the Daylight band hardly did, 14 Dec 2026). A light that passes over the
    /// letters stays brighter than them.
    pub fn over(mut self, background: Rgb) -> NameStyle {
        if !light(background) {
            return self;
        }
        self.light = true;
        let bought = self.colours;
        let seen = |index: usize, contrast: f32| darkened(bought[index], background, contrast);
        // a colour near white has no hue to keep: that of `base`, lighter
        let gleam = |index: usize, base: usize, contrast: f32| {
            if pale(bought[index]) { darkened(bought[base], background, contrast.min(3.0)) } else { darkened(bought[index], background, contrast) }
        };
        match self.kind {
            Gold => self.colours[0] = seen(0, 4.5),
            // dark letters on a light page: the lines between them, and the screen's grid, are light
            Scanline => self.colours[..2].copy_from_slice(&[seen(0, 4.5), mix(seen(0, 4.5), background, 0.6)]),
            Gradient => self.colours[..2].copy_from_slice(&[seen(0, 4.5), gleam(1, 0, 4.5)]),
            Sparkle => self.colours[..2].copy_from_slice(&[seen(0, 5.0), gleam(1, 0, 3.0)]),
            Lcd => self.colours = [seen(0, 4.5), seen(1, 4.5), bought[2], mix(seen(0, 4.5), background, 0.45)],
            Crt => self.colours[0] = darkened(if pale(bought[0]) { bought[2] } else { bought[0] }, background, 4.5),
            Shimmer => self.colours[..3].copy_from_slice(&[seen(0, 5.0), gleam(1, 0, 3.0), gleam(2, 0, 3.6)]),
            // its deep band too, which a mid-grey page (a custom theme) would swallow
            Foil => self.colours[..3].copy_from_slice(&[seen(0, 4.5), gleam(1, 0, 3.0), seen(2, 3.0)]),
            Cycle => self.colours = [seen(0, 4.5), seen(1, 4.5), seen(2, 4.5), seen(3, 4.5)],
            Molten => self.colours[..3].copy_from_slice(&[seen(0, 4.5), gleam(1, 0, 3.0), seen(2, 4.5)]),
            Starfield => (self.colours[0], self.colours[2]) = (seen(0, 4.5), seen(2, 4.5)),
        }
        self
    }

    /// What is behind the letters, the furthest first.
    fn halos(&self) -> Vec<Halo> {
        let [a, b, c, _] = self.colours;
        let mut halos = match self.kind {
            Gold | Gradient | Sparkle => Vec::new(),
            Scanline => vec![halo(0.0, 0.0, 3.0, NAME_GOLD, 0.35)],
            Lcd => vec![halo(0.0, 0.0, 4.0, c, 0.85)],
            Crt => vec![halo(0.0, 0.0, 12.0, c, 0.35), halo(0.0, 0.0, 5.0, a, 0.6), halo(1.0, 0.0, 0.0, c, 0.75), halo(-1.0, 0.0, 0.0, b, 0.75)],
            Shimmer => vec![halo(0.0, 0.0, 3.0, NAME_GOLD, 0.3)],
            Foil => vec![halo(0.0, 1.0, 0.0, 0x000000, 0.7), halo(0.0, -1.0, 0.0, NAME_LIGHT, 0.35)],
            Cycle => vec![halo(0.0, 1.0, 0.0, 0x000000, 0.6)],
            Molten => vec![halo(0.0, 0.0, 3.0, 0xff6e14, 0.55)],
            Starfield => vec![halo(0.0, 0.0, 3.0, a, 0.6)],
        };
        if self.light {
            // a glow darkens a light page, and a black edge under small letters smears them
            halos.iter_mut().filter(|halo| halo.blur > 0.0 || halo.colour == 0).for_each(|halo| halo.alpha *= 0.35);
        }
        halos
    }

    /// The colour of the letters at (`x`, `y`) of the name's box, `seconds` after the start.
    fn shade(&self, x: f32, y: f32, pen: &Pen, seconds: f32) -> Rgb {
        let [a, b, c, d] = self.colours;
        let (across, down) = (x / pen.w, y / pen.h);
        let turn = |period: f32| (seconds / period).rem_euclid(1.0);
        match self.kind {
            Gold | Crt => a,
            Gradient => mix(a, b, across.clamp(0.0, 1.0)),
            Sparkle => {
                let centre = -0.3 + 2.2 * turn(3.2);
                mix(a, b, 0.85 * (1.0 - (across - centre).abs() / 0.3).max(0.0))
            }
            // two lines of the colour, a dark one, at whole pixels
            Scanline => if y.rem_euclid(pen.cells(3.0)) < pen.cells(3.0) - pen.cells(1.0) { a } else { b },
            Lcd => {
                let (cell, line) = (pen.cells(3.0), pen.cells(1.0));
                let grid = |at: f32| if at.rem_euclid(cell) < cell - line { 0.0 } else { 0.35 };
                mix(mix(mix(a, b, down), d, grid(y)), d, grid(x))
            }
            // a light four blocks long, moved twenty steps along the name then at rest; the letters on columns of pixels
            Shimmer => {
                let step = (turn(3.0) * 20.0).floor() / 20.0;
                let at = (across / 3.0 + 2.0 / 3.0 * (1.0 - step)).rem_euclid(1.0);
                let lit = if !(0.4..0.54).contains(&at) { a } else if (0.44..0.5).contains(&at) { b } else { c };
                let column = x.rem_euclid(pen.cells(4.0)) >= pen.cells(4.0) - pen.cells(1.0);
                mix(lit, 0x000000, if column { 0.22 } else { 0.0 })
            }
            // light along the upper edge, shade under it; a glint passes after a rest
            Foil => {
                let metal = stops(down, &[(0.0, b), (0.38, a), (0.52, c), (0.7, a), (1.0, b)]);
                let pass = smooth(((turn(5.0) - 0.55) / 0.45).max(0.0));
                let (wide, left) = (2.5 * pen.w, (1.4 * pass - 1.2) * 1.5 * pen.w);
                let at = leaning(105.0, x - left, y, wide, pen.h);
                let glint = (1.0 - (at - 0.5).abs() / 0.06).max(0.0) * if (0.0..=wide).contains(&(x - left)) { 0.9 } else { 0.0 };
                mix(metal, if self.light { b } else { 0xffffff }, glint)
            }
            // four bands, each taking the next colour in turn
            Cycle => {
                let band = (0.6 * pen.em).round().max(1.0);
                self.colours[((x / band).floor() - (turn(1.6) * 4.0).floor()).rem_euclid(4.0) as usize]
            }
            // the gold flows along the name, the sparks rise in it
            Molten => {
                let along = (x / (3.0 * pen.em) - turn(6.0)).rem_euclid(1.0);
                let gold = stops(along, &[(0.0, c), (0.27, a), (0.5, b), (0.73, a), (1.0, c)]);
                let shaded = if down < 0.45 { mix(gold, 0xffffff, (if self.light { 0.08 } else { 0.22 }) * (1.0 - down / 0.45)) }
                             else { mix(gold, 0x5a1400, 0.3 * ((down - 0.45) / 0.55).min(1.0)) };
                let rise = turn(6.0);
                let small = pen.spot(x, y + 3.0 * pen.em * rise, (1.1, 1.5), (0.75, 0.25), (0.05, 0.09));
                let large = pen.spot(x, y + 2.6 * pen.em * rise, (1.7, 1.3), (0.3, 0.7), (0.06, 0.1));
                mix(mix(shaded, if self.light { b } else { 0xffffff }, small), b, large)
            }
            // the near stars drift faster than the far ones
            Starfield => {
                let night = mix(a, c, leaning(170.0, x, y, pen.w, pen.h).clamp(0.0, 1.0));
                let drift = turn(10.0);
                let far = pen.spot(x + 0.9 * pen.em * drift, y, (0.9, 0.8), (0.7, 0.7), (0.035, 0.07));
                let near = pen.spot(x + 2.6 * pen.em * drift, y, (1.3, 1.1), (0.25, 0.35), (0.05, 0.09));
                mix(mix(night, b, 0.75 * far), b, near)
            }
        }
    }
}

/// The name's box, its letters' size (em) and the site's pixel, all in pixels of the screen.
#[derive(Clone, Copy, Debug)]
struct Pen {
    w: f32,
    h: f32,
    em: f32,
    unit: f32,
}

impl Pen {
    /// `count` of the site's pixels as whole ones of the screen, so that a line is as sharp as the letters.
    fn cells(&self, count: f32) -> f32 {
        (count * self.unit.round().max(1.0)).round()
    }

    /// How much of a round spot covers the point: one in each tile (`size`, in em), at `place` in it, solid to the first radius
    /// and gone at the second.
    fn spot(&self, x: f32, y: f32, size: (f32, f32), place: (f32, f32), radius: (f32, f32)) -> f32 {
        let (w, h) = (size.0 * self.em, size.1 * self.em);
        let (dx, dy) = (x.rem_euclid(w) - place.0 * w, y.rem_euclid(h) - place.1 * h);
        // a spot never less than what a pixel can show
        let (solid, gone) = (radius.0 * self.em, (radius.1 * self.em).max(1.0));
        ((gone - (dx * dx + dy * dy).sqrt()) / (gone - solid).max(0.5)).clamp(0.0, 1.0)
    }
}

/// Where (`x`, `y`) is along a gradient of a `w` x `h` box that leans `degrees` (clockwise, 0 upwards), 0 to 1.
fn leaning(degrees: f32, x: f32, y: f32, w: f32, h: f32) -> f32 {
    let (sin, cos) = degrees.to_radians().sin_cos();
    0.5 + ((x - w / 2.0) * sin - (y - h / 2.0) * cos) / ((w * sin).abs() + (h * cos).abs()).max(1.0)
}

fn stops(at: f32, colours: &[(f32, Rgb)]) -> Rgb {
    let at = at.clamp(0.0, 1.0);
    colours.windows(2).find(|pair| at <= pair[1].0).map_or(colours[0].1, |pair| mix(pair[0].1, pair[1].1, (at - pair[0].0) / (pair[1].0 - pair[0].0)))
}

/// Still at both ends.
fn smooth(t: f32) -> f32 {
    t * t * (3.0 - 2.0 * t)
}

pub fn light(background: Rgb) -> bool {
    Palette::contrast(background, 0x000000) > Palette::contrast(background, 0xffffff)
}

/// Nearly white or grey: no hue to speak of.
fn pale(colour: Rgb) -> bool {
    let channels = [16, 8, 0].map(|shift| (colour >> shift) & 0xff);
    let (low, high) = (channels.iter().min().copied().unwrap_or(0), channels.iter().max().copied().unwrap_or(0));
    (high - low) * 10 < high * 3
}

/// `colour` on a light background: richer first (a pale gold becomes an amber, not an olive), then darkened as little as its
/// contrast needs; as it is on a dark one.
pub fn darkened(colour: Rgb, background: Rgb, contrast: f32) -> Rgb {
    if !light(background) {
        return colour;
    }
    let rich = [16, 8, 0].into_iter().fold(0, |all, shift| {
        let channel = ((colour >> shift) & 0xff) as f32 / 255.0;
        all | ((channel.powf(1.9) * 255.0).round() as u32) << shift
    });
    if Palette::contrast(colour, background) >= contrast {
        return colour;
    }
    (0..=50).map(|step| mix(rich, 0x000000, step as f32 / 50.0)).find(|shade| Palette::contrast(*shade, background) >= contrast).unwrap_or(0x000000)
}

/// The window's names: their clock (the seconds since the window opened, or the moment a preview stopped it at) and the one of
/// the header's corner while it moves. The leaderboard keeps its own.
#[derive(Clone, Debug, Default)]
pub struct Names {
    pub frozen: Option<f32>,
    /// The name under the pointer, by its box, and since when: the only one that moves (Arthur, 14 December 2026).
    pub over: Option<(Rect, Instant)>,
    pub corner: Vec<LiveName>,
}

impl Names {
    pub fn clock(&self) -> Clock {
        Clock { frozen: self.frozen, over: self.over.map(|(rect, since)| (rect, (since.elapsed().as_secs_f64() % ROUND) as f32)) }
    }
}

/// Where each name is in its play: the one under the pointer since it came there, the others at rest (their start).
#[derive(Clone, Copy, Debug, Default)]
pub struct Clock {
    /// The previews' clock: every name at this moment.
    pub frozen: Option<f32>,
    over: Option<(Rect, f32)>,
}

impl Clock {
    /// The moment of the name in the box `rect`; None at rest.
    pub fn of(&self, rect: Rect) -> Option<f32> {
        self.frozen.or_else(|| self.over.filter(|(over, _)| *over == rect).map(|(_, seconds)| seconds))
    }
}

/// A name that moves, as it was last drawn: its letters, what is under them and what they showed.
#[derive(Clone, Debug)]
pub struct LiveName {
    style: NameStyle,
    pen: Pen,
    /// The letters' box on the screen, and the part of it that shows.
    pub rect: Rect,
    clip: Rect,
    cover: Vec<u8>,
    under: Vec<u32>,
    shown: Vec<u32>,
}

impl LiveName {
    /// The letters at `seconds`, over the pixels kept under them.
    fn draw(&mut self, c: &mut Canvas, seconds: f32) {
        let (w, margin) = (self.rect.w, margin(self.pen.em));
        for y in self.clip.y..self.clip.bottom() {
            for x in self.clip.x..self.clip.right() {
                let at = ((y - self.rect.y) * w + x - self.rect.x) as usize;
                if self.cover[at] > 0 {
                    let (px, py) = ((x - self.rect.x - margin) as f32 + 0.5, (y - self.rect.y - margin) as f32 + 0.5);
                    let pixel = &mut c.pixels[(y * c.width + x) as usize];
                    *pixel = self.under[at];
                    c.blend_pixel(x, y, self.style.shade(px, py, &self.pen, seconds), self.cover[at] as u32);
                    self.shown[at] = c.pixels[(y * c.width + x) as usize];
                }
            }
        }
    }

    /// The name's next frame over the window as it stands, and the box that changed. None when something covers it, wholly or in
    /// part: its letters are then not those it drew.
    pub fn frame(&mut self, c: &mut Canvas, seconds: f32) -> Option<Rect> {
        let mine = |x: i32, y: i32| {
            let at = ((y - self.rect.y) * self.rect.w + x - self.rect.x) as usize;
            self.cover[at] == 0 || c.pixels[(y * c.width + x) as usize] & 0xffffff == self.shown[at] & 0xffffff
        };
        if self.clip.intersect(c.clip) != self.clip || !(self.clip.y..self.clip.bottom()).all(|y| (self.clip.x..self.clip.right()).all(|x| mine(x, y))) {
            return None;
        }
        self.draw(c, seconds);
        Some(self.clip)
    }
}

/// What a letter may reach beyond its line: an accent, a slanted end.
fn margin(em: f32) -> i32 {
    (em / 4.0).ceil() as i32
}

/// A name in its shop style from (x, y) (y = top of the line), `unit` the screen's scale; `plain` without one. Returns the width
/// drawn. One that moves is added to `live`, for its next frames.
#[allow(clippy::too_many_arguments)]
pub fn draw_name(c: &mut Canvas, text: &mut Text, name: &str, (x, y): (i32, i32), style: Style, plain: Rgb, look: Option<NameStyle>, unit: f32,
                 clock: Clock, live: &mut Vec<LiveName>) -> i32 {
    let Some(look) = look else { return text.draw(c, name, x, y, style, plain) };
    if look.kind == Gold {
        return text.draw(c, name, x, y, style, look.colours[0]);
    }
    let width = text.width(name, style);
    let line = text.line_height(style);
    let margin = margin(style.px);
    let rect = Rect::new(x - margin, y - margin, width + 2 * margin, line + 2 * margin);
    if width <= 0 || rect.intersect(c.clip).is_empty() {
        return width;
    }
    // the letters' coverage: white on black in a scratch picture
    let mut scratch = vec![0u32; (rect.w * rect.h) as usize];
    text.draw(&mut Canvas::new(&mut scratch, rect.w, rect.h), name, margin, margin, style, 0xffffff);
    let cover: Vec<u8> = scratch.iter().map(|pixel| (pixel & 0xff) as u8).collect();
    for halo in look.halos() {
        glow(c, &cover, rect, &halo, unit);
    }
    let clip = rect.intersect(c.clip);
    let mut under = vec![0u32; cover.len()];
    for y in clip.y..clip.bottom() {
        for x in clip.x..clip.right() {
            under[((y - rect.y) * rect.w + x - rect.x) as usize] = c.pixels[(y * c.width + x) as usize];
        }
    }
    let pen = Pen { w: width as f32, h: line as f32, em: style.px, unit };
    let mut drawn = LiveName { style: look, pen, rect, clip, cover, shown: under.clone(), under };
    drawn.draw(c, clock.of(rect).unwrap_or(0.0));
    if look.moves() {
        live.push(drawn);
    }
    width
}

/// The letters' shadow: moved, blurred (a CSS blur is twice a Gaussian's sigma), in its colour.
fn glow(c: &mut Canvas, cover: &[u8], rect: Rect, halo: &Halo, unit: f32) {
    let sigma = halo.blur * unit / 2.0;
    let pad = (3.0 * sigma).ceil() as i32;
    let (w, h) = (rect.w + 2 * pad, rect.h + 2 * pad);
    let mut soft = vec![0f32; (w * h) as usize];
    for y in 0..rect.h {
        for x in 0..rect.w {
            soft[((y + pad) * w + x + pad) as usize] = cover[(y * rect.w + x) as usize] as f32;
        }
    }
    if pad > 0 {
        let kernel: Vec<f32> = (-pad..=pad).map(|at| (-(at * at) as f32 / (2.0 * sigma * sigma)).exp()).collect();
        let total: f32 = kernel.iter().sum();
        for (length, lines, step, next) in [(w, h, 1, w), (h, w, w, 1)] {
            let mut row = vec![0f32; length as usize];
            for line in 0..lines {
                let at = |index: i32| (line * next + index * step) as usize;
                for (index, value) in row.iter_mut().enumerate() {
                    *value = soft[at(index as i32)];
                }
                for index in 0..length {
                    let reach = (-pad).max(-index)..=pad.min(length - 1 - index);
                    soft[at(index)] = reach.map(|off| row[(index + off) as usize] * kernel[(off + pad) as usize]).sum::<f32>() / total;
                }
            }
        }
    }
    let shown: Vec<u8> = soft.iter().map(|value| (value * halo.alpha).round().clamp(0.0, 255.0) as u8).collect();
    let move_by = |by: f32| (by * unit).round() as i32;
    c.mask(&shown, w as usize, h as usize, rect.x - pad + move_by(halo.dx), rect.y - pad + move_by(halo.dy), halo.colour);
}

/// The shop's name styles, for the tests and the previews.
#[cfg(test)]
pub const SHOP: [&str; 11] = ["gold", "gradient", "sparkle", "scanline", "lcd", "crt", "shimmer", "foil", "palette", "molten", "starfield"];

#[cfg(test)]
mod tests {
    use super::*;

    const ALL: [&str; 11] = SHOP;

    fn look(name: &str) -> NameStyle {
        let style = if matches!(name, "gradient" | "sparkle") { name } else { "gold" };
        NameStyle::from_json(&Json::parse(&format!(r#"{{"style":"{style}","look":"{name}"}}"#)).unwrap()).unwrap()
    }

    fn faces() -> Text {
        Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap()
    }

    fn drawn(name: &str, style: NameStyle, behind: Rgb, seconds: f32) -> (Vec<u32>, Vec<LiveName>, i32) {
        let mut pixels = vec![behind; 300 * 50];
        let mut live = Vec::new();
        let used = draw_name(&mut Canvas::new(&mut pixels, 300, 50), &mut faces(), name, (20, 12), Style::bold(18.0), 0xffffff, Some(style), 1.0, Clock { frozen: Some(seconds), over: None }, &mut live);
        (pixels, live, used)
    }

    #[test]
    fn the_site_s_eleven_styles_are_read_and_a_newer_one_stays_its_plain_style() {
        let read = |data: &str| NameStyle::from_json(&Json::parse(data).unwrap()).map(|style| (style.kind, style.colours[0]));
        assert_eq!(read(r##"{"style":"gold","look":"scanline","colors":["#ffd24a","#7a4f00"]}"##), Some((Scanline, 0xffd24a)));
        assert_eq!(read(r##"{"style":"gold","look":"hologram","colors":["#112233"]}"##), Some((Gold, 0x112233)));
        assert_eq!(read(r##"{"style":"gold","colors":["#112233"]}"##), Some((Gold, 0x112233)));
        assert_eq!(read(r#"{"style":"hologram"}"#), None);
        let kinds: Vec<NameKind> = ALL.iter().map(|name| look(name).kind).collect();
        assert!(kinds.iter().enumerate().all(|(index, kind)| !kinds[..index].contains(kind)), "{kinds:?}");
    }

    #[test]
    fn a_styled_name_takes_the_width_it_was_measured_at() {
        let width = faces().width("Commandant Pixel", Style::bold(18.0));
        for name in ALL {
            let (pixels, _, used) = drawn("Commandant Pixel", look(name), 0, 0.0);
            assert_eq!(used, width, "{name}");
            if matches!(name, "gold" | "gradient" | "scanline") {
                let last = (0..300).rev().find(|x| (0..50).any(|y| (pixels[y * 300 + x] >> 16) & 0xff > 90)).unwrap() as i32;
                assert!((20 + width - last).abs() <= 4, "{name}: its last letter ends where the name was said to: {last} of {width}");
            }
        }
    }

    #[test]
    fn each_style_is_itself_and_not_the_plain_gold() {
        let gold = drawn("Arthur", look("gold"), 0x181818, 0.0).0;
        for name in &ALL[1..] {
            assert_ne!(drawn("Arthur", look(name), 0x181818, 1.5).0, gold, "{name}");
        }
        // the scanlines: one row of the letters in three is the dark colour, the others the gold
        let style = look("scanline");
        let pen = Pen { w: 100.0, h: 20.0, em: 15.0, unit: 1.0 };
        let rows: Vec<Rgb> = (0..6).map(|y| style.shade(10.5, y as f32 + 0.5, &pen, 0.0)).collect();
        assert_eq!(rows, [0xffd24a, 0xffd24a, 0x7a4f00, 0xffd24a, 0xffd24a, 0x7a4f00]);
        // sharp at any scale: whole pixels of the screen
        let pen = Pen { unit: 1.5, ..pen };
        assert_eq!((pen.cells(3.0), pen.cells(1.0)), (6.0, 2.0));
    }

    #[test]
    fn the_foil_of_every_preset_is_what_it_was() {
        // the deep band is adapted for the custom theme's mid-grey pages only: on every preset, light or dark, it is the bought
        // one, as in 1.15.1 (each preset surface's contrast with it is listed when it is not)
        for theme in crate::theme::names() {
            let pal = Palette::named(theme);
            for (surface, behind) in [("header", pal.header), ("card", pal.card)] {
                let over = look("foil").over(behind);
                assert_eq!(over.colours[2], 0xa8740f, "{theme} {surface} {behind:06x}: {:.2}", Palette::contrast(0xa8740f, behind));
            }
        }
    }

    #[test]
    fn a_bought_name_reads_on_every_theme_and_stays_itself_on_the_dark_ones() {
        let pen = Pen { w: 120.0, h: 20.0, em: 15.0, unit: 1.0 };
        let themes = crate::theme::names().map(|theme| (theme.to_string(), Palette::named(theme))).chain(crate::theme::custom_samples());
        for (theme, pal) in themes {
            for name in ALL {
                for behind in [pal.header, pal.card] {
                    let (bought, over) = (look(name), look(name).over(behind));
                    if !light(behind) {
                        assert_eq!(over, bought, "{name} on {theme} is as it was bought");
                        continue;
                    }
                    let mut seen: Vec<f32> = (0..20).flat_map(|step| (0..120).step_by(5).flat_map(move |x| (3..17).map(move |y| (step, x, y))))
                        .map(|(step, x, y)| Palette::contrast(over.shade(x as f32 + 0.5, y as f32 + 0.5, &pen, step as f32 * 0.5), behind)).collect();
                    seen.sort_by(f32::total_cmp);
                    // the lines across the letters are lighter than them on purpose
                    let least = if name == "scanline" { 1.5 } else { 2.9 };
                    assert!(seen[seen.len() / 10] >= least && seen[seen.len() / 2] >= 3.2, "{name} on {theme}: {:.1}, {:.1}", seen[seen.len() / 10], seen[seen.len() / 2]);
                }
            }
        }
    }

    #[test]
    fn a_frame_writes_the_letters_alone_and_is_what_a_whole_drawing_shows() {
        for name in ALL {
            let style = look(name);
            let (mut pixels, mut live, _) = drawn("Arthur", style, 0x202020, 0.0);
            assert_eq!(live.len(), style.moves() as usize, "{name}");
            let Some(letters) = live.first_mut() else { continue };
            let mut moved = false;
            for seconds in [0.4, 0.9, 1.7, 4.2] {
                let before = pixels.clone();
                let place = letters.frame(&mut Canvas::new(&mut pixels, 300, 50), seconds).expect("nothing covers it");
                assert_eq!(pixels, drawn("Arthur", style, 0x202020, seconds).0, "{name} at {seconds} s");
                moved |= pixels != before;
                assert!((0..300 * 50).all(|at| pixels[at] == before[at] || place.contains(at as i32 % 300, at as i32 / 300)), "{name}");
            }
            assert!(moved, "{name} moves");
        }
    }

    #[test]
    fn a_name_something_covers_is_left_alone() {
        let (mut pixels, mut live, _) = drawn("Arthur", look("molten"), 0x202020, 0.0);
        // a hint drawn over its first letters
        Canvas::new(&mut pixels, 300, 50).fill(Rect::new(0, 0, 40, 50), 0x202020);
        let covered = pixels.clone();
        assert_eq!(live[0].frame(&mut Canvas::new(&mut pixels, 300, 50), 2.0), None);
        assert_eq!(pixels, covered);
    }

    #[test]
    fn a_name_cut_by_its_list_stays_in_it() {
        let mut pixels = vec![0u32; 300 * 50];
        let mut live = Vec::new();
        let mut canvas = Canvas::new(&mut pixels, 300, 50);
        canvas.clipped(Rect::new(0, 0, 300, 22), |c| {
            draw_name(c, &mut faces(), "Arthur", (20, 12), Style::bold(18.0), 0xffffff, Some(look("foil")), 1.0, Clock::default(), &mut live);
        });
        let place = live[0].frame(&mut canvas, 4.0).unwrap();
        assert!(place.bottom() <= 22);
        assert!(pixels[22 * 300..].iter().all(|&pixel| pixel == 0));
    }

    #[test]
    fn the_clock_comes_round_without_a_jump_and_a_preview_stops_it() {
        for period in [3.2, 3.0, 5.0, 1.6, 6.0, 10.0] {
            let turns = ROUND / period;
            assert!((turns - f64::round(turns)).abs() < 1e-9, "{period}");
        }
        let (mine, other) = (Rect::new(1, 2, 30, 10), Rect::new(1, 20, 30, 10));
        assert_eq!(Names { frozen: Some(1.5), ..Names::default() }.clock().of(mine), Some(1.5));
        let over = Names { over: Some((mine, Instant::now())), ..Names::default() }.clock();
        assert!(over.of(mine).is_some_and(|seconds| seconds < 1.0) && over.of(other).is_none(), "only the name under the pointer moves");
        assert!(Names::default().clock().of(mine).is_none());
    }
}
