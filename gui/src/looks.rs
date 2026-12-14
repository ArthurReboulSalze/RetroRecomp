//! What the converter draws of the site's shop (gui_drawing.py): the items an account or a board entry equips (a name style,
//! the console badge shown, a pin, a header band, a portrait animation), and round portraits with or without a shop frame.
//! The converter reads what is equipped (ui_bridge_online.shop_looks); buying and equipping happen on the site.

use crate::gfx::{Canvas, Image, Rect};
use crate::json::Json;
use crate::paint::Paint;
use crate::text::{Style, Text};
use crate::theme::{mix, Palette, Rgb};

pub const NAME_GOLD: Rgb = 0xffd24a;
pub const NAME_AMBER: Rgb = 0xff9a1f;
pub const NAME_LIGHT: Rgb = 0xfff4c2;
/// The sparkling name: a light band sweeps across the gold once per period, then rests.
pub const SPARKLE_PERIOD: f32 = 3.2;
/// The pin's box (design px): the shop's pixel art fits it at a whole number of pixels per cell, never resampled.
pub const PIN_SIZE: f32 = 16.0;
const PIN_GRID_LIMIT: usize = 32;
/// The medal pins' glyph (no pixel art of their own), in their tier's colour.
const PIN: [&str; 7] = ["X.XXX.X", "X.XXX.X", ".XXXXX.", "..XXX..", "...X...", "..XXX..", ".XXXXX."];
const BADGE_HEIGHT: f32 = 14.0;
/// Beside the name in the window's corner, whose letters are smaller.
const SMALL_BADGE_HEIGHT: f32 = 12.0;

/// A '#rrggbb' colour of the catalog.
pub fn colour(value: &Json) -> Option<Rgb> {
    let text = value.opt_str()?;
    if text.len() != 7 || !text.starts_with('#') {
        return None;
    }
    u32::from_str_radix(&text[1..], 16).ok()
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum NameKind {
    Gold,
    Gradient,
    Sparkle,
}

#[derive(Clone, Copy, Debug)]
pub struct NameStyle {
    pub kind: NameKind,
    pub first: Rgb,
    pub second: Rgb,
}

#[derive(Clone, Debug)]
pub enum Pin {
    /// The shop's own pixel art: rows of colours (None clear) and the pixels per cell in the PIN_SIZE box.
    Art(Vec<Vec<Option<Rgb>>>, u32),
    Medal(Rgb),
}

#[derive(Clone, Debug)]
pub struct Badge {
    pub id: String,
    pub label: String,
    pub colour: Option<Rgb>,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Band {
    Neon,
    Night,
    Gold,
}

#[derive(Clone, Copy, Debug)]
pub struct HeaderTheme {
    pub band: Band,
    pub top: Rgb,
    pub bottom: Rgb,
    pub accent: Rgb,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Effect {
    /// A light band that sweeps once across the portrait in 0.9 s.
    Shine,
    /// A gold ring that turns around it, one turn in 1.4 s.
    Spin,
}

impl Effect {
    pub fn seconds(self) -> f32 {
        match self {
            Effect::Shine => 0.9,
            Effect::Spin => 1.4,
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct Looks {
    pub name_style: Option<NameStyle>,
    pub pin: Option<Pin>,
    pub header: Option<HeaderTheme>,
    pub effect: Option<Effect>,
    pub badges: Vec<Badge>,
    /// The badges of the consoles where the player is first on the all-time board: drawn with a gold rim and a « 1 ».
    pub top: Vec<String>,
}

impl Looks {
    pub fn from_json(value: &Json) -> Looks {
        let style = value.get("name_style");
        let name_style = (!style.is_null()).then(|| {
            let kind = match style.get("style").str() {
                "gold" => NameKind::Gold,
                "gradient" => NameKind::Gradient,
                "sparkle" => NameKind::Sparkle,
                _ => return None,
            };
            let colours = style.get("colors").arr();
            let first = colours.first().and_then(colour).unwrap_or(NAME_GOLD);
            let second = colours.get(1).and_then(colour).unwrap_or(if kind == NameKind::Gradient { NAME_AMBER } else { NAME_LIGHT });
            Some(NameStyle { kind, first, second })
        }).flatten();
        Looks {
            name_style,
            pin: pin_of(value.get("pin")),
            header: header_of(value.get("header_theme")),
            effect: match value.get("hover").get("effect").str() {
                "shine" => Some(Effect::Shine),
                "spin" => Some(Effect::Spin),
                _ => None,
            },
            badges: value.get("badges").arr().iter().take(1).map(|badge| Badge {
                id: badge.get("id").str().to_string(), label: badge.get("label").str().to_string(), colour: colour(badge.get("color")),
            }).collect(),
            top: value.get("top").arr().iter().map(|id| id.str().to_string()).collect(),
        }
    }

    /// The colours of each character of a name in its style (the sparkle at `phase` in 0..1); None: the plain colour.
    pub fn name_colours(&self, count: usize, phase: f32) -> Option<Vec<Rgb>> {
        let style = self.name_style?;
        if count == 0 {
            return None;
        }
        Some(match style.kind {
            NameKind::Gold => vec![style.first; count],
            NameKind::Gradient => (0..count).map(|index| {
                mix(style.first, style.second, if count > 1 { index as f32 / (count - 1) as f32 } else { 0.0 })
            }).collect(),
            NameKind::Sparkle => {
                let centre = -0.3 + 2.2 * phase.rem_euclid(1.0);
                (0..count).map(|index| {
                    let at = (index as f32 + 0.5) / count as f32;
                    mix(style.first, style.second, 0.85 * (1.0 - (at - centre).abs() / 0.3).max(0.0))
                }).collect()
            }
        })
    }

    /// The same looks over `background`: on a light theme the name's colours keep their hue and are darkened until they read there (a
    /// pale gold on the Daylight band hardly did, 14 Dec 2026); the sparkle's light stays brighter than the name it sweeps.
    pub fn over(&self, background: Rgb) -> Looks {
        let mut looks = self.clone();
        if let Some(style) = &mut looks.name_style {
            let sparkle = style.kind == NameKind::Sparkle;
            // a second colour near white has no hue to keep: the first one's, lighter
            let second = if light(background) && pale(style.second) { style.first } else { style.second };
            style.first = darkened(style.first, background, if sparkle { 5.0 } else { 4.5 });
            style.second = darkened(second, background, if sparkle || pale(style.second) { 3.0 } else { 4.5 });
        }
        looks
    }

    pub fn sparkles(&self) -> bool {
        self.name_style.is_some_and(|style| style.kind == NameKind::Sparkle)
    }
}

fn light(background: Rgb) -> bool {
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
fn darkened(colour: Rgb, background: Rgb, contrast: f32) -> Rgb {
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

fn pin_of(data: &Json) -> Option<Pin> {
    if data.is_null() {
        return None;
    }
    let pixels = data.get("pixels").arr();
    let palette = data.get("palette");
    if !pixels.is_empty() && pixels.len() <= PIN_GRID_LIMIT && !palette.obj().is_empty()
        && pixels.iter().all(|row| row.opt_str().is_some_and(|row| row.chars().count() <= PIN_GRID_LIMIT)) {
        let rows: Vec<Vec<Option<Rgb>>> = pixels.iter().map(|row| row.str().chars().map(|letter| {
            palette.obj().iter().find(|(key, _)| key.chars().eq(std::iter::once(letter))).and_then(|(_, value)| colour(value))
        }).collect()).collect();
        if rows.iter().any(|row| row.iter().any(Option::is_some)) {
            let widest = rows.iter().map(Vec::len).max().unwrap_or(1).max(rows.len());
            return Some(Pin::Art(rows, (PIN_SIZE as usize / widest).max(1) as u32));
        }
    }
    let tier = match data.get("tier").str() {
        "bronze" => Some(0xcd7f32),
        "silver" => Some(0xc0c7d1),
        "gold" => Some(0xffd24a),
        _ => None,
    };
    Some(Pin::Medal(colour(data.get("color")).or(tier).unwrap_or(NAME_GOLD)))
}

fn header_of(data: &Json) -> Option<HeaderTheme> {
    let kind = data.get("theme").opt_str()?;
    let known = match kind {
        "neon" => Some((Band::Neon, [0x1a0b33, 0x3a0f5c, 0xff3fd2])),
        "night" => Some((Band::Night, [0x0a1022, 0x18213d, 0x7aa2ff])),
        "gold" => Some((Band::Gold, [0x3a2a06, 0x6b4c0c, 0xffd24a])),
        _ => None,
    };
    let colours = data.get("colors").arr();
    if kind == "classic" || (colours.len() < 3 && known.is_none()) {
        return None;
    }
    // an unknown band with its three colours: the gold band's hatching in them
    let (band, defaults) = known.unwrap_or((Band::Gold, [0x181818, 0x181818, 0xd4a737]));
    let pick = |index: usize| colours.get(index).and_then(colour).unwrap_or(defaults[index]);
    Some(HeaderTheme { band, top: pick(0), bottom: pick(1), accent: pick(2) })
}

/// A site title ({language: text}) in the interface's language, else English, else any; '' without one.
pub fn title_in(names: &Json, language: &str) -> String {
    let pick = |code: &str| names.get(code).opt_str().map(str::to_string);
    pick(language).or_else(|| pick("en")).or_else(|| {
        let mut all: Vec<&(String, Json)> = names.obj().iter().collect();
        all.sort_by(|a, b| a.0.cmp(&b.0));
        all.first().and_then(|(_, text)| text.opt_str().map(str::to_string))
    }).unwrap_or_default()
}

/// A count as the header and the board write it (gui_drawing.compact_number): grouped digits below `threshold`, then
/// thousands and millions with one decimal, cut rather than rounded, so a figure never reads higher than it is.
pub fn compact_number(value: i64, language: &str, threshold: i64) -> String {
    let (group, mark) = match language {
        "fr" | "ru" => ("\u{a0}", ","),
        "it" | "es" | "de" => (".", ","),
        _ => (",", "."),
    };
    let sign = if value < 0 { "-" } else { "" };
    let number = value.unsigned_abs();
    if (number as i64) < threshold {
        let digits = number.to_string();
        let mut grouped = String::new();
        for (index, digit) in digits.chars().enumerate() {
            if index > 0 && (digits.len() - index).is_multiple_of(3) {
                grouped.push_str(group);
            }
            grouped.push(digit);
        }
        return format!("{sign}{grouped}");
    }
    let (unit, divisor) = if number < 1_000_000 { ("K", 1_000) } else { ("M", 1_000_000) };
    let tenths = number * 10 / divisor;
    let (whole, tenth) = (tenths / 10, tenths % 10);
    if tenth > 0 { format!("{sign}{whole}{mark}{tenth}{unit}") } else { format!("{sign}{whole}{unit}") }
}

/// Characters as drawn: a combining mark, a joiner or a variation selector stays with its letter.
fn glyph_count(text: &str) -> Vec<usize> {
    let mut owner = Vec::new();
    let mut index = 0usize;
    for (position, character) in text.chars().enumerate() {
        let joins = matches!(character as u32, 0x300..=0x36f | 0x200d | 0xfe0e | 0xfe0f);
        if position > 0 && joins {
            owner.push(index.saturating_sub(1));
        } else {
            owner.push(index);
            index += 1;
        }
    }
    owner
}

/// A name in its shop style from (x, y) (y = top of the line); `plain` without one. Returns the width drawn.
#[allow(clippy::too_many_arguments)]
pub fn draw_name(c: &mut Canvas, text: &mut Text, name: &str, x: i32, y: i32, style: Style, plain: Rgb, looks: &Looks,
                 phase: f32) -> i32 {
    let owners = glyph_count(name);
    let count = owners.last().map_or(0, |last| last + 1);
    let Some(colours) = looks.name_colours(count, phase) else {
        return text.draw(c, name, x, y, style, plain);
    };
    // each letter where the plain name has it, so that a styled name is as wide as it was measured
    let mut start = 0usize;
    for (index, colour) in colours.iter().enumerate().take(count) {
        let piece: String = name[start..].chars().zip(&owners[name[..start].chars().count()..]).take_while(|(_, owner)| **owner == index)
            .map(|(character, _)| character).collect();
        let pen = x + if start == 0 { 0 } else { text.width(&name[..start], style) };
        text.draw(c, &piece, pen, y, style, *colour);
        start += piece.len();
    }
    text.width(name, style)
}

fn badge_metrics(text: &mut Text, style: Style, scale: f32) -> (i32, i32) {
    let least = if style.px < 8.5 * scale { SMALL_BADGE_HEIGHT } else { BADGE_HEIGHT };
    let height = ((least * scale).round() as i32).max(text.line_height(style) + 2);
    let pad = ((8.0 * scale).round() as i32).max((height as f32 * 0.57).round() as i32);
    (height, pad)
}

pub fn badges_width(text: &mut Text, badges: &[Badge], style: Style, scale: f32) -> i32 {
    let (_, pad) = badge_metrics(text, style, scale);
    let gap = (3.0 * scale).round() as i32;
    badges.iter().map(|badge| text.width(&badge.label, style) + pad).sum::<i32>() + gap * (badges.len() as i32 - 1).max(0)
}

/// The console badge shown, a small rounded label in the console's colour, from x around `middle`; its width. A badge of
/// a first place has a gold rim and a small « 1 ».
pub fn draw_badges(p: &mut Paint, x: i32, middle: i32, badges: &[Badge], top: &[String], style: Style) -> i32 {
    let scale = p.s.0;
    let (height, pad) = badge_metrics(p.text, style, scale);
    let gap = p.px(3.0);
    let mut left = x;
    for badge in badges {
        let width = p.text.width(&badge.label, style) + pad;
        let fill = badge.colour.unwrap_or(p.pal.button);
        let rect = Rect::new(left, middle - height / 2, width, height);
        let radius = p.px(4.0);
        p.c.round_rect(rect, radius, mix(fill, 0xffffff, 0.25));
        p.c.round_rect(rect.inset(1, 1), (radius - 1).max(0), fill);
        p.text_centred(rect, &badge.label, style, 0xffffff);
        if top.contains(&badge.id) {
            p.c.round_frame(Rect::new(rect.x - 1, rect.y - 1, rect.w + 2, rect.h + 2), radius + 1, 1, p.pal.gold);
            // the first place of that console: a yellow disc on the badge's corner, the « 1 » knocked out of it (Arthur, 9 Dec 2026)
            let gold = p.pal.gold;
            draw_rank_mark(p, (rect.right() - p.px(1.0), rect.y - p.px(1.0)), p.px(13.0), "1", gold);
        }
        left += width + gap;
    }
    (left - gap - x).max(0)
}

/// A rank's mark: a disc of `colour`, `height` px across (a capsule when the digits need more room), centred on `centre`, with
/// `digit` knocked out of it: the hole shows what is behind (the row, the badge). It is drawn as a coverage mask of the disc less
/// the digits' own, so the edges stay crisp at any scale (Arthur, 9 Dec 2026: the « 1 » in gold on gold was barely visible).
pub fn draw_rank_mark(p: &mut Paint, centre: (i32, i32), height: i32, digit: &str, colour: Rgb) {
    let (mask, w, h) = rank_mask(p.text, height, digit);
    p.c.mask(&mask, w, h, centre.0 - w as i32 / 2, centre.1 - h as i32 / 2, colour);
}

/// The coverage of a mark `height` px high (a pixel of margin all round), as wide as its digits need, less that of `digit` in
/// bold, centred in it: (coverage, width, height).
pub fn rank_mask(text: &mut Text, height: i32, digit: &str) -> (Vec<u8>, usize, usize) {
    let height = height.max(6);
    let style = Style::bold((height as f32 * 0.66).max(7.0));
    let wanted = text.width(digit, style) + height / 2;
    let (w, h) = ((wanted.max(height) + 2) as usize, (height + 2) as usize);
    let radius = height as f32 / 2.0;
    let (cx, cy) = (w as f32 / 2.0, h as f32 / 2.0);
    // the digits alone, drawn in white on black in a scratch picture, then centred by their own ink
    let (sw, sh) = (w * 2, h * 2);
    let mut scratch = vec![0u32; sw * sh];
    text.draw(&mut Canvas::new(&mut scratch, sw as i32, sh as i32), digit, 2, 2, style, 0xffffff);
    let ink: Vec<(usize, usize)> = (0..sw * sh).filter(|&at| scratch[at] & 0xff != 0).map(|at| (at % sw, at / sw)).collect();
    let (left, right) = ink.iter().fold((usize::MAX, 0), |(low, high), &(x, _)| (low.min(x), high.max(x)));
    let (top, bottom) = ink.iter().fold((usize::MAX, 0), |(low, high), &(_, y)| (low.min(y), high.max(y)));
    let shift = if ink.is_empty() { (0, 0) } else {
        ((w as i32 - (right + left + 1) as i32) / 2, (h as i32 - (bottom + top + 1) as i32) / 2)
    };
    // the capsule's spine: from one centre of its ends to the other (a point for a disc)
    let reach = (w as f32 / 2.0 - radius - 1.0).max(0.0);
    let mut mask = vec![0u8; w * h];
    for y in 0..h {
        for x in 0..w {
            // the shape's coverage: 4 x 4 samples in the pixel
            let mut inside = 0;
            for sy in 0..4 {
                for sx in 0..4 {
                    let dx = x as f32 + (sx as f32 + 0.5) / 4.0 - cx;
                    let dy = y as f32 + (sy as f32 + 0.5) / 4.0 - cy;
                    let along = dx.clamp(-reach, reach);
                    inside += ((dx - along) * (dx - along) + dy * dy <= radius * radius) as u32;
                }
            }
            let (gx, gy) = (x as i32 - shift.0, y as i32 - shift.1);
            let glyph = if gx >= 0 && gy >= 0 && (gx as usize) < sw && (gy as usize) < sh { scratch[gy as usize * sw + gx as usize] & 0xff } else { 0 };
            mask[y * w + x] = ((inside * 255 / 16) * (255 - glyph) / 255) as u8;
        }
    }
    (mask, w, h)
}

/// The equipped pin in its box, top left at (x, y): the shop's pixel art, or the medal glyph in its tier's colour.
/// `behind`: what it stands on. On a light theme its pale cells get a thin dark rim, and a plain medal a darker shade.
pub fn draw_pin(c: &mut Canvas, x: i32, y: i32, pin: &Pin, scale: f32, behind: Rgb) {
    let box_size = (PIN_SIZE * scale).round() as i32;
    match pin {
        Pin::Art(rows, cell) => {
            // whole device pixels per cell: crisp at any scale
            let cell = ((*cell as f32 * scale).round() as i32).max(1);
            let (width, height) = (rows.iter().map(Vec::len).max().unwrap_or(0) as i32 * cell, rows.len() as i32 * cell);
            let (left, top) = (x + (box_size - width) / 2, y + (box_size - height) / 2);
            let rim = (scale.round() as i32).max(1);
            for (row, line) in rows.iter().enumerate().filter(|_| light(behind)) {
                for (column, colour) in line.iter().enumerate() {
                    if let Some(colour) = colour.filter(|colour| Palette::contrast(*colour, behind) < 2.0) {
                        let cell_at = Rect::new(left + column as i32 * cell, top + row as i32 * cell, cell, cell);
                        c.fill(cell_at.inset(-rim, -rim), darkened(colour, behind, 4.5));
                    }
                }
            }
            for (row, line) in rows.iter().enumerate() {
                for (column, colour) in line.iter().enumerate() {
                    if let Some(colour) = colour {
                        c.fill(Rect::new(left + column as i32 * cell, top + row as i32 * cell, cell, cell), *colour);
                    }
                }
            }
        }
        Pin::Medal(colour) => {
            let colour = darkened(*colour, behind, 3.0);
            let cell = ((2.0 * scale).round() as i32).max(1);
            let offset = (box_size - PIN.len() as i32 * cell) / 2;
            for (row, line) in PIN.iter().enumerate() {
                for (column, mark) in line.chars().enumerate() {
                    if mark == 'X' {
                        c.fill(Rect::new(x + offset + column as i32 * cell, y + offset + row as i32 * cell, cell, cell), colour);
                    }
                }
            }
        }
    }
}

/// A shop header band over `area`: a vertical gradient and its faint raster (neon grid, night stars, gold hatching), kept
/// away from the `protected` boxes (the account's text).
pub fn paint_band(c: &mut Canvas, area: Rect, theme: &HeaderTheme, protected: &[Rect], scale: f32) {
    let height = area.h.max(1);
    for row in 0..area.h {
        c.fill(Rect::new(area.x, area.y + row, area.w, 1), mix(theme.top, theme.bottom, row as f32 / (height - 1).max(1) as f32));
    }
    let clear = |x: i32, y: i32| !protected.iter().any(|rect| rect.contains(x, y));
    let step = |value: f32| ((value * scale).round() as i32).max(1);
    match theme.band {
        Band::Neon => {
            let line = mix(theme.bottom, theme.accent, 0.12);
            for x in (area.x..area.right()).step_by(step(18.0) as usize) {
                c.fill(Rect::new(x, area.y, 1, area.h), line);
            }
            for y in (area.y + step(6.0)..area.bottom()).step_by(step(12.0) as usize) {
                c.fill(Rect::new(area.x, y, area.w, 1), line);
            }
            c.fill(Rect::new(area.x, area.bottom() - 1, area.w, 1), mix(theme.bottom, theme.accent, 0.7));
        }
        Band::Night => {
            // the same sky at every width: a small fixed generator (Tk's random.Random(7) drew the same way each time)
            let mut seed = 7u64;
            let mut next = || {
                seed = seed.wrapping_mul(6364136223846793005).wrapping_add(1442695040888963407);
                ((seed >> 33) as f32) / (1u64 << 31) as f32
            };
            for _ in 0..(area.w / step(10.0)).max(1) {
                let (x, y) = (area.x + (next() * area.w as f32) as i32, area.y + (next() * area.h as f32) as i32);
                let (big, light, strength) = (next() < 0.15, next() < 0.5, 0.3 + next() * 0.45);
                if clear(x, y) {
                    let size = step(if big { 2.0 } else { 1.0 });
                    c.fill(Rect::new(x, y, size, size), mix(theme.top, if light { theme.accent } else { 0xffffff }, strength));
                }
            }
        }
        Band::Gold => {
            let hatch = mix(theme.bottom, theme.accent, 0.08);
            let spacing = step(8.0);
            let mut offset = area.x - area.h;
            while offset < area.right() {
                c.line((offset as f32, area.y as f32), ((offset + area.h) as f32, area.bottom() as f32), 1.0, hatch);
                offset += spacing;
            }
            c.fill(Rect::new(area.x, area.bottom() - 1, area.w, 1), mix(theme.bottom, theme.accent, 0.6));
        }
    }
}

/// The header's text colours (text, muted, gold) over a shop band: the theme's own while they read there (4.5:1), else the
/// default look's light ones (themes.ink_on).
pub fn ink_on(pal: &Palette, background: Rgb) -> (Rgb, Rgb, Rgb) {
    if Palette::contrast(pal.text, background) >= 4.5 {
        return (pal.text, pal.muted, pal.gold);
    }
    let default = Palette::named(crate::theme::DEFAULT);
    (default.text, default.muted, default.gold)
}

// --- portraits ----------------------------------------------------------------------------------------------------------

/// The side of a shop frame around a `portrait` px portrait: the portrait covers the frame's hole and a little of its rim
/// (portrait / (hole x 1.04)), kept at the portrait's parity so both stay centred on whole pixels. None for a bad hole.
pub fn frame_side(hole: f64, portrait: i32) -> Option<i32> {
    if !(0.2..=1.0).contains(&hole) {
        return None;
    }
    let mut side = (portrait as f64 / (hole * 1.04)) as i32;
    if (side - portrait) % 2 != 0 {
        side -= 1;
    }
    Some(side.max(portrait))
}

/// How a shop frame holds the portrait: by its hole (the portrait drawn on it), or, when the site serves a `fit`, a circle
/// of its own diameter and centre (fractions of the frame's side) with the frame drawn on top.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Hold {
    pub hole: f64,
    pub fit: Option<[f64; 3]>,
}

impl Hold {
    pub fn from_json(frame: &Json) -> Hold {
        let fit = frame.get("fit").arr();
        Hold { hole: frame.get("hole").num(), fit: (fit.len() == 3).then(|| [fit[0].num(), fit[1].num(), fit[2].num()]) }
    }

    /// The portrait's circle in a frame `side` px wide: its diameter and its top left corner. None without a `fit`.
    pub fn circle(self, side: i32) -> Option<(i32, i32, i32)> {
        let [size, x, y] = self.fit?;
        let side = side as f64;
        let d = (size * side).round().max(8.0);
        Some((d as i32, (side / 2.0 + x * side - d / 2.0).round() as i32, (side / 2.0 + y * side - d / 2.0).round() as i32))
    }
}

/// The `shift` of a shop portrait (which point of the picture sits in the circle's middle); [0, 0] for every other.
pub fn shift_of(value: &Json) -> [f64; 2] {
    let shift = value.get("shift").arr();
    if shift.len() == 2 { [shift[0].num().clamp(-0.1, 0.1), shift[1].num().clamp(-0.1, 0.1)] } else { [0.0; 2] }
}

/// What a round portrait shows: a picture of the site, else a quiet fallback.
pub enum Face<'a> {
    /// The picture, and its shift: it is zoomed just enough that no gap shows.
    Picture(&'a Image, [f64; 2]),
    /// The header's disc with the player's initial in gold; '?' in pixel art when nobody is signed in.
    Initial(Option<char>),
    /// The podium's head and shoulders, tinted by the medal.
    Figure { disc: Rgb, figure: Rgb },
}

/// A round portrait `diameter` px wide as a picture: `face` clipped to a circle, with the ring in `ring` (no frame), or
/// inside a shop `frame` (picture, hold) drawn larger around it, as on the site. Returns the picture (its side is the
/// frame's when framed).
pub fn portrait(face: Face, diameter: i32, ring: Rgb, frame: Option<(&Image, Hold)>, pal: &Palette, text: &mut Text) -> Image {
    let frame = frame.filter(|(image, hold)| image.width > 0 && frame_side(hold.hole, diameter.max(8)).is_some());
    // the frame's side follows the portrait asked for; a fit then sets the circle's own diameter in it
    let side = frame.and_then(|(_, hold)| frame_side(hold.hole, diameter.max(8)));
    let circle = frame.zip(side).and_then(|((_, hold), side)| hold.circle(side));
    let d = circle.map_or(diameter.max(8), |(d, _, _)| d);
    let mut pixels = vec![0u32; (d * d) as usize];
    {
        let mut c = Canvas::new(&mut pixels, d, d);
        match face {
            Face::Picture(image, [x, y]) => {
                let zoom = 1.0 / (1.0 - 2.0 * x.abs().max(y.abs()).min(0.1));
                let wide = (d as f64 * zoom).round().max(d as f64);
                let scaled = crate::png::resize(image, wide as usize, wide as usize);
                let at = |shift: f64| (d as f64 / 2.0 - (0.5 + shift) * wide).round() as i32;
                c.image(&opaque(&scaled), at(x), at(y));
            }
            Face::Initial(initial) => {
                c.fill(Rect::new(0, 0, d, d), pal.button);
                match initial {
                    Some(letter) => {
                        let style = Style::bold((d as f32 * 0.5).round());
                        let letter = letter.to_uppercase().to_string();
                        let (w, h) = (text.width(&letter, style), text.line_height(style));
                        text.draw(&mut c, &letter, (d - w) / 2, (d - h) / 2, style, pal.gold);
                    }
                    None => {
                        const MARK: [&str; 8] = [".XXXXX.", "XX...XX", ".....XX", "....XX.", "...XX..", "...XX..", ".......", "...XX.."];
                        let cell = (d / 14).max(1);
                        let (left, top) = ((d - 7 * cell) / 2, (d - 8 * cell) / 2);
                        for (row, line) in MARK.iter().enumerate() {
                            for (column, mark) in line.chars().enumerate() {
                                if mark == 'X' {
                                    c.fill(Rect::new(left + column as i32 * cell, top + row as i32 * cell, cell, cell), pal.gold);
                                }
                            }
                        }
                    }
                }
            }
            Face::Figure { disc, figure } => {
                c.fill(Rect::new(0, 0, d, d), disc);
                let size = d as f32;
                c.disc(size / 2.0, size * 0.39, size * 0.19, figure);
                // the shoulders: the upper half of an ellipse standing on the bottom
                let (cx, cy, rx, ry) = (size / 2.0, size * 0.87, size * 0.33, size * 0.25);
                for y in 0..d {
                    for x in 0..d {
                        let (dx, dy) = ((x as f32 + 0.5 - cx) / rx, (y as f32 + 0.5 - cy) / ry);
                        if y as f32 + 0.5 <= cy && dx * dx + dy * dy <= 1.0 {
                            c.fill(Rect::new(x, y, 1, 1), figure);
                        }
                    }
                }
            }
        }
    }
    // the circle: each pixel's coverage, so the edge stays smooth
    let radius = d as f32 / 2.0;
    let mut round: Vec<u32> = pixels.iter().enumerate().map(|(index, &pixel)| {
        let (x, y) = ((index as i32 % d) as f32 + 0.5, (index as i32 / d) as f32 + 0.5);
        let distance = ((x - radius).powi(2) + (y - radius).powi(2)).sqrt();
        let cover = (radius - distance + 0.5).clamp(0.0, 1.0);
        premultiply(pixel & 0xffffff, (cover * 255.0).round() as u32)
    }).collect();
    let Some((frame_image, _)) = frame else {
        let width = (d as f32 / 22.0).round().max(2.0);
        for (index, pixel) in round.iter_mut().enumerate() {
            let (x, y) = ((index as i32 % d) as f32 + 0.5, (index as i32 / d) as f32 + 0.5);
            let distance = ((x - radius).powi(2) + (y - radius).powi(2)).sqrt();
            let cover = (radius - distance + 0.5).clamp(0.0, 1.0) - (radius - width - distance + 0.5).clamp(0.0, 1.0);
            if cover > 0.0 {
                *pixel = over(*pixel, premultiply(ring, (cover * 255.0).round() as u32));
            }
        }
        return Image { width: d as usize, height: d as usize, pixels: round };
    };
    let Some(side) = side else {
        return Image { width: d as usize, height: d as usize, pixels: round };
    };
    let mut framed = crate::png::resize(frame_image, side as usize, side as usize);
    if let Some((_, left, top)) = circle {
        // the fitted circle, then the frame over it
        let mut under = vec![0u32; (side * side) as usize];
        for y in 0..d {
            for x in 0..d {
                let (px, py) = (left + x, top + y);
                if (0..side).contains(&px) && (0..side).contains(&py) {
                    under[(py * side + px) as usize] = round[(y * d + x) as usize];
                }
            }
        }
        for (below, pixel) in under.iter_mut().zip(&framed.pixels) {
            *below = over(*below, *pixel);
        }
        framed.pixels = under;
        return framed;
    }
    let offset = (side - d) / 2;
    for y in 0..d {
        for x in 0..d {
            let index = ((y + offset) * side + x + offset) as usize;
            framed.pixels[index] = over(framed.pixels[index], round[(y * d + x) as usize]);
        }
    }
    framed
}

/// An opaque copy (the site's portrait is a square picture; its transparency, if any, shows the disc colour black).
fn opaque(image: &Image) -> Image {
    Image { width: image.width, height: image.height, pixels: image.pixels.iter().map(|&pixel| pixel | 0xff00_0000).collect() }
}

fn premultiply(colour: Rgb, alpha: u32) -> u32 {
    let channel = |shift: u32| ((((colour >> shift) & 0xff) * alpha + 127) / 255) << shift;
    (alpha << 24) | channel(16) | channel(8) | channel(0)
}

/// `top` over `below`, both premultiplied ARGB.
fn over(below: u32, top: u32) -> u32 {
    let alpha = top >> 24;
    let inverse = 255 - alpha;
    let channel = |shift: u32| ((((top >> shift) & 0xff) + (((below >> shift) & 0xff) * inverse + 127) / 255).min(255)) << shift;
    channel(24) | channel(16) | channel(8) | channel(0)
}

/// Where a portrait animation goes over a drawn portrait `side` px wide whose picture is `size` px: its diameter, and how far its
/// centre is from the drawing's (a fitted frame may hold the circle off its own centre).
pub fn effect_spot(side: i32, size: i32, frame: Option<Hold>) -> (i32, i32, i32) {
    let Some(hold) = frame else { return (size, 0, 0) };
    match hold.circle(side) {
        Some((d, left, top)) => (d, left + d / 2 - side / 2, top + d / 2 - side / 2),
        None => ((hold.hole * side as f64 * 1.04).round() as i32, 0, 0),
    }
}

/// One picture of a portrait animation over a round portrait `diameter` px wide, at `progress` 0..1 of its sweep or turn:
/// « shine » the size of the portrait, « spin » 8 px wider (its ring stands just outside, 3 px thick).
pub fn effect_picture(effect: Effect, diameter: i32, progress: f32, scale: f32) -> Image {
    match effect {
        Effect::Shine => {
            let d = diameter.max(8);
            let size = d as f32;
            let left = (-0.7 + 2.0 * progress) * size;
            let (width, skew) = (0.45 * size, 20f32.to_radians().tan() * size);
            let radius = size / 2.0;
            let pixels = (0..d * d).map(|index| {
                let (x, y) = ((index % d) as f32 + 0.5, (index / d) as f32 + 0.5);
                let inside = (radius - ((x - radius).powi(2) + (y - radius).powi(2)).sqrt() + 0.5).clamp(0.0, 1.0);
                // the band leans: at the top it is skew/2 to the right, at the bottom skew/2 to the left
                let shifted = x - left - skew / 2.0 + skew * y / size;
                let at = shifted / width;
                if !(0.0..=1.0).contains(&at) || inside <= 0.0 {
                    return 0;
                }
                let alpha = (153.0 * (1.0 - (at - 0.5).abs() * 2.0) * inside).round() as u32;
                premultiply(0xffffff, alpha)
            }).collect();
            Image { width: d as usize, height: d as usize, pixels }
        }
        Effect::Spin => {
            let extra = (8.0 * scale).round() as i32;
            let thick = (3.0 * scale).max(1.0);
            let side = diameter.max(8) + extra;
            let radius = side as f32 / 2.0;
            let turn = progress * std::f32::consts::TAU;
            const STOPS: [(f32, [f32; 4]); 5] = [(0.0, [255.0, 210.0, 74.0, 255.0]), (0.28, [255.0, 210.0, 74.0, 0.0]),
                                                 (0.5, [255.0, 154.0, 31.0, 255.0]), (0.78, [255.0, 154.0, 31.0, 0.0]),
                                                 (1.0, [255.0, 210.0, 74.0, 255.0])];
            let pixels = (0..side * side).map(|index| {
                let (x, y) = ((index % side) as f32 + 0.5 - radius, (index / side) as f32 + 0.5 - radius);
                let distance = (x * x + y * y).sqrt();
                let cover = (radius - distance + 0.5).clamp(0.0, 1.0) - (radius - thick - distance + 0.5).clamp(0.0, 1.0);
                if cover <= 0.0 {
                    return 0;
                }
                // clockwise from the top, turned by the animation
                let angle = ((x.atan2(-y) - turn).rem_euclid(std::f32::consts::TAU)) / std::f32::consts::TAU;
                let pair = STOPS.windows(2).find(|pair| angle >= pair[0].0 && angle <= pair[1].0).unwrap_or(&STOPS[3..5]);
                let share = (angle - pair[0].0) / (pair[1].0 - pair[0].0);
                let value = |slot: usize| pair[0].1[slot] + (pair[1].1[slot] - pair[0].1[slot]) * share;
                let colour = ((value(0) as u32) << 16) | ((value(1) as u32) << 8) | value(2) as u32;
                premultiply(colour, (value(3) * cover).round() as u32)
            }).collect();
            Image { width: side as usize, height: side as usize, pixels }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::json::Json as J;

    #[test]
    fn a_styled_name_takes_the_width_it_was_measured_at() {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let looks = Looks::from_json(&J::parse(r##"{"name_style":{"style":"gradient","colors":["#ff0000","#00ff00"]}}"##).unwrap());
        let (name, style) = ("Commandant Pixel", Style::bold(20.0));
        let width = text.width(name, style);
        let mut pixels = vec![0u32; 400 * 40];
        assert_eq!(draw_name(&mut Canvas::new(&mut pixels, 400, 40), &mut text, name, 0, 4, style, 0xffffff, &looks, 0.0), width);
        let last = (0..400).rev().find(|x| (0..40).any(|y| pixels[y * 400 + x] != 0)).unwrap() as i32;
        assert!((width - last).abs() <= 4, "its last letter ends where the name was said to: {last} of {width}");
    }

    #[test]
    fn a_bought_name_reads_on_every_theme_and_stays_itself_on_the_dark_ones() {
        for theme in crate::theme::names() {
            let pal = Palette::named(theme);
            for (kind, first, second) in [("gold", "#ffd24a", "#fff6d5"), ("gradient", "#ffe08a", "#7affc0"), ("sparkle", "#f2c94c", "#fff6d5")] {
                let looks = Looks::from_json(&J::parse(&format!(r#"{{"name_style":{{"style":"{kind}","colors":["{first}","{second}"]}}}}"#)).unwrap());
                for behind in [pal.header, pal.card] {
                    let over = looks.over(behind);
                    let least = (0..20).flat_map(|step| over.name_colours(8, step as f32 / 20.0).unwrap())
                        .map(|colour| Palette::contrast(colour, behind)).fold(f32::INFINITY, f32::min);
                    assert!(least >= 2.95, "{kind} on {theme}: {least:.1}");
                    if !light(behind) {
                        assert_eq!(over.name_colours(8, 0.2), looks.name_colours(8, 0.2), "{kind} on {theme} is as it was bought");
                    } else if kind != "gold" {
                        let shown = over.name_colours(8, 0.4).unwrap();
                        assert!(shown.iter().any(|colour| *colour != shown[0]), "{kind} on {theme} keeps its effect");
                    }
                }
            }
        }
    }

    #[test]
    fn a_fitted_frame_is_drawn_over_its_circle_and_a_shifted_picture_leaves_no_gap() {
        let pal = Palette::named("");
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        // a frame transparent but for one opaque green corner block
        let mut frame = Image { width: 80, height: 80, pixels: vec![0; 80 * 80] };
        for y in 0..80 {
            for x in 40..80 {
                frame.pixels[y * 80 + x] = 0xff00_ff00;
            }
        }
        let red = Image { width: 10, height: 10, pixels: vec![0xffff_0000; 100] };
        let fit = Hold { hole: 0.7, fit: Some([0.5, 0.0, 0.0]) };
        let side = frame_side(0.7, 44).unwrap();
        assert_eq!(fit.circle(side), Some((30, 15, 15)));
        let drawn = portrait(Face::Picture(&red, [0.1, -0.1]), 44, pal.gold, Some((&frame, fit)), &pal, &mut text);
        assert_eq!(drawn.width as i32, side);
        let at = |x: i32, y: i32| drawn.pixels[(y * side + x) as usize];
        assert_eq!(at(side / 2 - 4, side / 2), 0xffff_0000, "the picture shows left of the frame's block, without a gap");
        assert_eq!(at(16, side / 2), 0xffff_0000);
        assert_eq!(at(side / 2 + 4, side / 2), 0xff00_ff00, "the frame lies over the portrait");
        assert_eq!(at(1, 1), 0);
    }

    #[test]
    fn a_rank_mark_is_a_disc_with_its_digit_knocked_out() {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        for height in [14, 20, 28] {
            let (mask, w, h) = rank_mask(&mut text, height, "1");
            assert_eq!((w, h), (height as usize + 2, height as usize + 2), "one digit: a disc");
            assert_eq!(mask[(h / 2) * w], 0, "outside the disc, at its edge row: nothing");
            let solid = mask.iter().filter(|&&c| c == 255).count();
            let hole = mask[(h / 4) * w + w / 2 - 1..(h / 4) * w + w / 2 + 2].iter().chain(mask[(h / 2) * w + w / 2 - 1..(h / 2) * w + w / 2 + 2].iter()).filter(|&&c| c < 128).count();
            assert!(solid > (w * h) / 3, "the disc is mostly solid at {height}: {solid}");
            assert!(hole > 0, "the digit is a hole in the middle at {height}");
            // the disc's own ring is solid on the left, where no digit goes
            assert_eq!(mask[(h / 2) * w + 2], 255);
        }
        let (_, w, h) = rank_mask(&mut text, 20, "100");
        assert!(w > h, "three digits widen the mark into a capsule: {w} x {h}");
    }

    #[test]
    fn numbers_are_cut_never_rounded_up() {
        assert_eq!(compact_number(12_345, "en", 100_000), "12,345");
        assert_eq!(compact_number(12_345, "de", 100_000), "12.345");
        assert_eq!(compact_number(110_990, "en", 100_000), "110.9K");
        assert_eq!(compact_number(1_299_999, "fr", 100_000), "1,2M");
        assert_eq!(compact_number(2_000, "en", 1_000), "2K");
        assert_eq!(compact_number(999, "en", 1_000), "999");
    }

    #[test]
    fn styles_and_pins_read_from_the_catalog() {
        let looks = Looks::from_json(&J::parse(r##"{"name_style":{"style":"gradient","colors":["#000000","#ffffff"]},
            "pin":{"pixels":["ab","ba"],"palette":{"a":"#ff0000","b":"#00ff00"}},"header_theme":{"theme":"night"},
            "hover":{"effect":"spin"},"badges":[{"id":"b-nes","label":"NES","color":"#e5484d"}],"top":["b-nes"]}"##).unwrap());
        let colours = looks.name_colours(3, 0.0).unwrap();
        assert_eq!(colours[0], 0x000000);
        assert_eq!(colours[2], 0xffffff);
        assert!(matches!(looks.pin, Some(Pin::Art(_, 8))), "a 2 x 2 pin draws 8 px cells in its 16 px box");
        assert_eq!(looks.header.map(|theme| theme.band), Some(Band::Night));
        assert_eq!(looks.effect, Some(Effect::Spin));
        assert_eq!(looks.badges[0].colour, Some(0xe5484d));
        let plain = Looks::from_json(&J::parse(r#"{"pin":{"tier":"silver"},"header_theme":{"theme":"classic"}}"#).unwrap());
        assert!(plain.name_colours(4, 0.0).is_none());
        assert!(matches!(plain.pin, Some(Pin::Medal(0xc0c7d1))));
        assert!(plain.header.is_none(), "the classic band is the interface's own");
    }

    #[test]
    fn a_sparkle_sweeps_then_rests() {
        let looks = Looks::from_json(&J::parse(r#"{"name_style":{"style":"sparkle"}}"#).unwrap());
        let resting = looks.name_colours(5, 0.95).unwrap();
        assert!(resting.iter().all(|&colour| colour == NAME_GOLD));
        let sweeping = looks.name_colours(5, 0.2).unwrap();
        assert!(sweeping.iter().any(|&colour| colour != NAME_GOLD));
    }

    #[test]
    fn frames_keep_the_portrait_centred() {
        assert_eq!(frame_side(0.7, 44), Some(60));
        assert_eq!(frame_side(1.0, 44), Some(44));
        assert_eq!(frame_side(0.1, 44), None);
        for hole in [0.5, 0.63, 0.8] {
            let side = frame_side(hole, 45).unwrap();
            assert_eq!((side - 45) % 2, 0);
        }
    }

    #[test]
    fn portraits_are_round_and_framed_ones_larger() {
        let pal = Palette::named(crate::theme::DEFAULT);
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = Text::load(&assets, false).unwrap();
        let picture = Image { width: 4, height: 4, pixels: vec![0xff11_2233; 16] };
        let round = portrait(Face::Picture(&picture, [0.0; 2]), 44, pal.gold, None, &pal, &mut text);
        assert_eq!((round.width, round.height), (44, 44));
        assert_eq!(round.pixels[0] >> 24, 0, "the corner is outside the circle");
        assert_eq!(round.pixels[22 * 44 + 22], 0xff11_2233, "the middle is the picture");
        let frame = Image { width: 10, height: 10, pixels: vec![0xff00_ff00; 100] };
        let framed = portrait(Face::Initial(Some('a')), 44, pal.gold, Some((&frame, Hold { hole: 0.7, fit: None })), &pal, &mut text);
        assert_eq!(framed.width, 60);
        assert_eq!(framed.pixels[0], 0xff00_ff00, "the frame shows around the portrait");
        let spin = effect_picture(Effect::Spin, 44, 0.25, 1.0);
        assert_eq!(spin.width, 52);
        assert!(spin.pixels.iter().any(|pixel| pixel >> 24 > 200));
    }
}
