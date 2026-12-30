//! The front-end in « Moderne »: the same strip, wall and details line at the same places, drawn with the style's colours, letters and thin pictures.
//! The cross of the other style is here « List / Front-end », at the start of the strip (Arthur, 30 December 2026: the front-end keeps its form).

use super::*;
use crate::modern::kit::{self, hair, plain, strong};
use crate::modern::pictures::Thin;
use crate::paint::State;
use crate::view::Target;

/// A cover's corners, and those of the edge round the chosen one.
pub(super) const COVER: f32 = 10.0;
const CHOSEN: f32 = 14.0;

/// How high the strip and the details line are: less in a low window, which is the covers' first.
pub(super) fn bars(area: Rect, s: Scale) -> (f32, f32) {
    if area.h < s.px(620.0) { (48.0, 44.0) } else { (56.0, 50.0) }
}

/// The room an entry of the strip has each side of its words.
pub(super) fn entry_pad(z: &Sizes, thin: bool) -> i32 {
    z.cx(if thin { 5.0 } else if z.tight { 8.0 } else { 12.0 })
}

/// The scale the bars, then the wall, are drawn at: full screen grows them.
fn bars_scale(z: &Sizes) -> Scale {
    Scale(z.s.0 * z.bars)
}

fn wall_scale(z: &Sizes) -> Scale {
    Scale(z.s.0 * z.wall)
}

fn at(p: &mut Paint, s: Scale, draw: impl FnOnce(&mut Paint)) {
    let kept = std::mem::replace(&mut p.s, s);
    draw(p);
    p.s = kept;
}

/// What parts two places of the front-end: the thin line of the pages (modern/page.rs), the accent at its left, fading to the right.
fn parting(p: &mut Paint, area: Rect, y: i32) {
    let t = p.tones();
    p.shaded(Rect::new(area.x, y, area.w, hair(p.s)), false, &[(0.0, t.accent, 255), (0.3, t.line, 255), (1.0, t.line, 0)]);
}

/// The edge over the foot: over the line of what goes on when there is one, which a fainter line then parts from the details.
pub(super) fn paint_foot_edge(p: &mut Paint, details: Rect, work: Option<Rect>) {
    let Some(work) = work else { return parting(p, details, details.y) };
    parting(p, work, work.y);
    let line = p.tones().line;
    p.shaded(Rect::new(details.x, details.y, details.w, hair(p.s)), false, &[(0.0, line, 200), (1.0, line, 0)]);
}

fn lit(ui: &Ui, hit: WHit) -> bool {
    ui.hover == Some(Target::Wall(hit))
}

/// « List / Front-end » and its first half. Its pictures alone in a narrow or a low window.
pub(super) fn switch(ui: &Ui, text: &mut Text, z: &Sizes, area: Rect, strip: Rect) -> (Rect, Rect) {
    let s = bars_scale(z);
    let (list, wall) = (ui.tr("view_list"), ui.tr("front_end"));
    let words = if area.w >= z.s.px(1000.0) && area.h >= z.s.px(620.0) { (list.as_str(), wall.as_str()) } else { ("", "") };
    let rect = Rect::new(strip.x, strip_middle(z, strip) - s.px(kit::SWITCH) / 2, kit::view_switch_width(text, s, words), s.px(kit::SWITCH));
    (rect, kit::view_switch_halves(text, s, rect, words).0)
}

pub(super) fn paint_strip(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    at(p, bars_scale(z), |p| {
        parting(p, l.area, l.strip.bottom() - hair(p.s));
        p.view_switch(l.cross, true, lit(ui, WHit::Tool(Tool::Close)), (&ui.tr("view_list"), &ui.tr("front_end")));
        paint_tools(ui, l, z, p);
        paint_entries(ui, l, z, p);
    });
}

/// How far the Refresh picture is in its turn, while a search the player asked or a quiet one of the machine shown runs.
fn turning(ui: &Ui) -> Option<f32> {
    ui.wall.refresh_turn(Instant::now()).or(ui.games.working.then(|| (ui.clock.elapsed().as_secs_f32() / crate::wall::TURN.as_secs_f32()).fract()))
}

fn paint_tools(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    let (t, wall, middle) = (p.tones(), &ui.wall, strip_middle(z, l.strip));
    for &(tool, rect) in &l.tools {
        let hover = lit(ui, WHit::Tool(tool));
        let on = match tool {
            Tool::Search => wall.editing,
            Tool::Favorites => wall.shelf_id() == FAVORITES,
            _ => false,
        };
        if on {
            p.filled(rect, kit::LINE, t.soft);
        }
        // a picture alone takes the accent under the pointer, as everywhere (kit.rs, `thin_tool`)
        let (ink, state) = (if on || hover { t.accent } else { t.muted }, State { hover, ..State::default() });
        match tool {
            Tool::Search if on => p.thin(Thin::Search, ink, SIGN, rect.centre()),
            Tool::Search => p.thin_tool(rect, Thin::Search, SIGN, false, state),
            Tool::Favorites => {
                p.thin_ground(rect, on, hover);
                p.thin_whole(Thin::Star, ink, SIGN, rect.centre(), on);
            }
            Tool::Scan => match turning(ui) {
                None => p.thin_tool(rect, Thin::Scan, SIGN, false, state),
                Some(turn) => {
                    p.thin_ground(rect, false, hover);
                    p.thin_turned(Thin::Scan, t.accent, SIGN, rect.centre(), turn);
                }
            },
            Tool::Screen if wall.fullscreen => {
                p.thin_ground(rect, false, hover);
                inward(p, rect.centre(), ink);
            }
            Tool::Screen => p.thin_tool(rect, Thin::Expand, SIGN, false, state),
            Tool::Status => {
                let style = z.status();
                p.text_right(rect.right() - p.px(6.0), middle - p.text.line_height(style) / 2 - hair(p.s), rect.w, &ui.tr("front_end_scanning"), style, t.muted);
            }
            Tool::Badge => paint_badge(ui, p, rect.centre()),
            // the covers per row are drawn together, under; the switch and the line of what goes on elsewhere
            Tool::Fewer | Tool::More | Tool::Count | Tool::Close | Tool::WorkStop | Tool::WorkPhone => {}
        }
    }
    let of = |tool: Tool| l.tools.iter().find(|(found, _)| *found == tool).map(|(_, rect)| *rect);
    let (Some(fewer), Some(more)) = (of(Tool::Fewer), of(Tool::More)) else { return };
    let whole = Rect::new(fewer.x - p.px(1.0), fewer.y - p.px(1.0), more.right() - fewer.x + 2 * p.px(1.0), fewer.h + 2 * p.px(1.0));
    p.boxed(whole, kit::FIELD, t.line, t.page);
    for (tool, rect, icon, live) in [(Tool::Fewer, fewer, Thin::Minus, l.grid.columns > MIN_COLUMNS), (Tool::More, more, Thin::Plus, l.grid.columns < MAX_COLUMNS)] {
        let state = State { hover: lit(ui, WHit::Tool(tool)), pressed: false, disabled: !live, keyed: false };
        p.thin_tool(rect.inset(p.px(2.0), p.px(2.0)), icon, 16.0, false, state);
    }
    let (number, style) = (l.grid.columns.to_string(), plain(p.s, kit::BODY));
    let (side, gap) = (p.px(15.0), p.px(6.0));
    let left = (fewer.right() + more.x - side - gap - p.text.width(&number, style)) / 2;
    p.thin(Thin::Grid, t.accent, 15.0, (left + side / 2, middle));
    p.line_left(Rect::new(left + side + gap, whole.y, more.x - left, whole.h), &number, style, t.text);
}

/// The size of a tool's picture.
const SIGN: f32 = 18.0;

impl Paint<'_, '_> {
    /// The ground of `thin_tool`, for the pictures drawn otherwise: filled, turned, the corners turned in.
    fn thin_ground(&mut self, rect: Rect, on: bool, hover: bool) {
        if hover && !on {
            let ground = self.tones().bar_lit;
            self.filled(rect, kit::LINE, ground);
        }
    }
}

/// The corners of a screen, turned in: back to the window.
fn inward(p: &mut Paint, centre: (i32, i32), ink: Rgb) {
    let (cx, cy, k) = (centre.0 as f32, centre.1 as f32, p.s.0);
    let (near, far, wide) = (2.4 * k, 6.0 * k, 1.44 * k);
    for (sx, sy) in [(-1.0, -1.0), (1.0, -1.0), (-1.0, 1.0), (1.0, 1.0)] {
        p.c.line((cx + sx * near, cy + sy * far), (cx + sx * near, cy + sy * near), wide, ink);
        p.c.line((cx + sx * near, cy + sy * near), (cx + sx * far, cy + sy * near), wide, ink);
    }
}

/// The queue's pill: how many games are left in a ring that turns, then a tick once they are made.
fn paint_badge(ui: &Ui, p: &mut Paint, centre: (i32, i32)) {
    let t = p.tones();
    let across = 24.0;
    if ui.wall.badge.0 == 0 {
        let (radius, wide) = (across * p.s.0 / 2.0, 2.0 * p.s.0);
        p.c.ring(centre.0 as f32, centre.1 as f32, radius, wide, t.green);
        return p.thin(Thin::Check, t.green, 14.0, centre);
    }
    // the pace of the other style's ring
    p.turning(centre, across, Some((ui.clock.elapsed().as_secs_f32() * 4.2 / std::f32::consts::TAU).fract()), t.accent, t.soft_line);
    let side = p.px(across);
    let number = ui.wall.badge.0.to_string();
    let style = strong(p.s, if number.len() > 2 { 9.0 } else { 11.0 });
    p.text_centred(Rect::new(centre.0 - side / 2, centre.1 - side / 2 - hair(p.s), side, side), &number, style, t.text);
}

fn paint_entries(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    let (t, wall, middle) = (p.tones(), &ui.wall, strip_middle(z, l.strip));
    let pad = entry_pad(z, l.strip.w < z.cx(THIN));
    let high = p.px(34.0);
    for &(index, rect, distance) in &l.tabs {
        let shelf = &wall.shelves[index];
        let (chosen, hover) = (distance == 0, lit(ui, WHit::Tab(index)));
        let button = Rect::new(rect.x, middle - high / 2, rect.w, high);
        if chosen || hover {
            p.filled(button, kit::FIELD, if chosen { t.soft } else { t.bar_lit });
        }
        let ink = if chosen { t.accent } else if hover { t.text } else { t.muted };
        if bare(ui, index) {
            p.thin(Thin::Search, if hover { t.accent } else { ink }, 16.0, button.centre());
            continue;
        }
        if chosen && wall.on_magnifier() {
            p.focus_ring(button, kit::FIELD);      // the tab is chosen, not one of the games found: A opens the search
        }
        let (font, small) = z.entry(chosen);
        let mut x = rect.x + pad;
        if shelf.id == FAVORITES || shelf.id == SEARCH {
            let favourites = shelf.id == FAVORITES;
            p.thin_whole(if favourites { Thin::Star } else { Thin::Search }, ink, 15.0, (x + z.cx(7.0), middle), favourites && chosen);
            x += z.cx(20.0);
        }
        let count = format!("  {}", shelf.count());
        let mut label = entry_label(ui, index);
        if chosen {
            // held upright, or many words searched: cut before the RB badge
            let caret = if shelf.id == SEARCH && wall.editing { z.cx(6.0) } else { 0 };
            let room = rect.right() - pad - x - caret - p.text.width(&count, small);
            label = p.text.elide(&label, room.max(1), font);
        }
        let line = hair(p.s);
        x += p.text.draw(p.c, &label, x, middle - p.text.line_height(font) / 2 - line, font, ink);
        if shelf.id == SEARCH && wall.editing && chosen {
            p.c.fill(Rect::new(x + z.cx(2.0), middle - z.cx(8.0), z.cx(2.0), z.cx(16.0)), t.accent);
            x += z.cx(6.0);
        }
        p.text.draw(p.c, &count, x, middle - p.text.line_height(small) / 2, small, if chosen { t.accent } else { t.disabled });
    }
    if !wall.shelves.is_empty() {
        pill(p, z, l.shoulders.0, middle, "LB", None);
        pill(p, z, l.shoulders.1, middle, "RB", None);
    }
}

/// A pad's button, a disc in its colour, or a key: flat.
pub(super) fn paint_key(p: &mut Paint, z: &Sizes, rect: Rect, text: &str, face: Option<Rgb>) {
    let t = p.tones();
    let radius = if face.is_some() { rect.h / 2 } else { z.cx(7.0) };
    p.c.round_rect(rect, radius, face.unwrap_or(t.control));
    let ink = if face.is_some() { 0xffffff } else { t.muted };
    let ((cx, cy), unit) = (rect.centre(), z.cx(1.0));
    match text {
        "MENU" => {
            for row in [-4, 0, 4] {
                p.c.fill(Rect::new(cx - 5 * unit, cy + row * unit - unit / 2, 10 * unit, unit), ink);
            }
        }
        "VIEW" => {
            p.c.frame(Rect::new(cx - 5 * unit, cy - 2 * unit, 7 * unit, 7 * unit), ink, unit);
            p.c.frame(Rect::new(cx - 2 * unit, cy - 5 * unit, 7 * unit, 7 * unit), ink, unit);
        }
        _ => {
            let style = z.key();
            let (w, h) = (p.text.width(text, style), p.text.line_height(style));
            p.text.draw(p.c, text, cx - w / 2, cy - h / 2 - hair(z.s), style, ink);
        }
    }
}

/// What a square picture loses at its corners to be a round one: worked out once a frame, the ground of the wall (one colour) put over it. The covers
/// kept in memory and on the disk stay whole: the other style shows the same ones.
pub(super) struct Cut {
    radius: i32,
    /// The places of the top left corner, and the share of the ground there.
    places: Vec<(i32, i32, u32)>,
}

impl Cut {
    pub(super) fn new(radius: i32) -> Cut {
        let r = radius as f32;
        let places = (0..radius * radius).filter_map(|at| {
            let (x, y) = (at % radius, at / radius);
            let far = ((r - x as f32 - 0.5).powi(2) + (r - y as f32 - 0.5).powi(2)).sqrt();
            let share = ((1.0 - (r - far + 0.5).clamp(0.0, 1.0)) * 255.0) as u32;
            (share > 0).then_some((x, y, share))
        }).collect();
        Cut { radius, places }
    }

    pub(super) fn round(&self, c: &mut Canvas, rect: Rect, ground: Rgb) {
        if rect.w < 2 * self.radius || rect.h < 2 * self.radius {
            return;
        }
        for &(x, y, share) in &self.places {
            for (x, y) in [(rect.x + x, rect.y + y), (rect.right() - 1 - x, rect.y + y), (rect.x + x, rect.bottom() - 1 - y), (rect.right() - 1 - x, rect.bottom() - 1 - y)] {
                c.blend_pixel(x, y, ground, share);
            }
        }
    }
}

pub(super) fn paint_tile(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint, index: usize, chosen: bool, cut: &Cut) {
    at(p, wall_scale(z), |p| tile(ui, l, p, index, chosen, cut));
}

fn tile(ui: &Ui, l: &WallLayout, p: &mut Paint, index: usize, chosen: bool, cut: &Cut) {
    let (t, wall, grid) = (p.tones(), &ui.wall, &l.grid);
    let Some(game) = wall.games.get(index).and_then(|&at| wall.list.get(at)) else { return };
    let (ox, oy) = grid.origin(index);
    let (tile_x, tile_y) = (l.wall.x + ox, l.wall.y + oy - wall.scroll);
    let slot = Rect::new(tile_x + grid.gap / 2, tile_y, grid.cover_w, grid.cover_h);
    // its picture, or its machine's; as wide and high as it comes, on the slot's foot
    let without = matches!(wall.covers.paths.get(&game.key), Some(None));
    let cover = wall.covers.images.get(&game.key).map(|cover| (cover, drawn_size(cover, &cover.normal, grid)));
    let place = cover.map_or(slot, |(_, (w, h))| Rect::new(slot.x + (slot.w - w) / 2, slot.bottom() - h, w, h));
    let style = if chosen { strong(p.s, kit::BODY) } else { plain(p.s, kit::BODY) };
    let line = p.text.line_height(style);
    let titles = if grid.title_lines == 0 { Vec::new() } else { clamp_lines(p.text, &game.title, grid.cover_w + grid.gap / 2, style, grid.title_lines) };
    let text_y = slot.bottom() + p.px(8.0);
    let hover = !chosen && lit(ui, WHit::Tile(index));
    let wall_ground = super::ground(&p.pal, true);
    let mut ground = wall_ground;
    if chosen || hover {
        // the edge stands round the cover and its title, in the room between two covers
        let pad = p.px(7.0).min(grid.gap / 2);
        let bottom = if titles.is_empty() { slot.bottom() + pad } else { text_y + titles.len() as i32 * line + pad };
        let card = Rect::new(slot.x - pad, place.y - pad, slot.w + 2 * pad, bottom - place.y + pad);
        let (radius, wide) = (p.px(CHOSEN), p.px(2.0).max(2));
        if chosen {
            ground = t.soft;
        }
        p.c.round_rect(card, radius, if chosen { t.accent } else { t.line_strong });
        p.c.round_rect(card.inset(wide, wide), radius - wide, ground);
    }
    let away = game.status == "missing";
    match cover {
        Some((cover, (w, h))) if (w, h) == (cover.normal.width as i32, cover.normal.height as i32) => put(p.c, &cover.normal, place.x, place.y),
        Some((cover, (w, h))) => p.c.image_scaled(&cover.normal, place.x, place.y, w, h),
        None if game.key == ADD => {
            p.dashes(place, COVER, if chosen { t.accent } else { t.line_strong });
            p.thin(Thin::Plus, if chosen { t.accent } else { t.muted }, 32.0, place.centre());
        }
        None => {
            // inside the edge of the chosen one, or of the one under the pointer, no edge of its own (Arthur, 30 December 2026)
            if chosen || hover { p.filled(place, COVER, t.inset) } else { p.boxed(place, COVER, t.line, t.inset) }
            if without {
                bare_tile(ui, p, game, place, chosen, grid.title_lines > 0);
            }
        }
    }
    if away {
        p.c.fill_alpha(place, wall_ground, 170);         // its drive does not answer: greyed, the line at the bottom says why
        if is_other(game) {
            let band = Rect::new(place.x, place.y + place.h / 2 - line, place.w, 2 * line);
            p.c.fill(band, t.over);
            p.text_centred(band, &ui.tr("other_missing"), strong(p.s, kit::SMALL), t.error);
        }
    }
    if cover.is_some() || away {
        cut.round(p.c, place, ground);
    }
    let sign = p.px(22.0);
    if wall.selected.contains(&game.key) {
        let (radius, wide) = (p.px(COVER), p.px(3.0));
        p.c.round_frame(place, radius, wide, t.accent);
        let centre = (place.x + p.px(6.0) + sign / 2, place.y + p.px(6.0) + sign / 2);
        p.c.disc(centre.0 as f32, centre.1 as f32, sign as f32 / 2.0, t.accent);
        p.thin(Thin::Check, t.on_accent, 15.0, centre);
    }
    if game.favorite {
        // on a ground of its own: a cover has every colour
        let centre = (place.right() - p.px(6.0) - sign / 2, place.y + p.px(6.0) + sign / 2);
        p.c.disc(centre.0 as f32, centre.1 as f32, sign as f32 / 2.0, t.window);
        p.thin_whole(Thin::Star, t.accent, 14.0, centre, true);
    }
    let ink = if chosen { t.accent } else if away { t.disabled } else { t.text };
    for (at, words) in titles.iter().enumerate() {
        let w = p.text.width(words, style);
        p.text.draw(p.c, words, tile_x + (grid.tile_w - w) / 2, text_y + at as i32 * line, style, ink);
    }
}

/// A game without a cover: its machine's picture between its machine's name (the game's own where no line under it says it) and « + Add a cover ».
fn bare_tile(ui: &Ui, p: &mut Paint, game: &crate::games::Game, rect: Rect, chosen: bool, titled: bool) {
    let t = p.tones();
    let icon = ui.wall.covers.images.get(&crate::wall::icon_key(crate::wall::stand_in_of(game)));
    let grid = Grid { cover_w: rect.w, cover_h: rect.h, ..Grid::default() };
    let mut high = 0;
    if let Some(icon) = icon {
        let (w, h) = drawn_size(icon, &icon.normal, &grid);
        let (x, y) = (rect.x + (rect.w - w) / 2, rect.y + (rect.h - h) / 2);
        high = h;
        if (w, h) == (icon.normal.width as i32, icon.normal.height as i32) { put(p.c, &icon.normal, x, y) } else { p.c.image_scaled(&icon.normal, x, y, w, h) }
    }
    let (small, inner) = (plain(p.s, 11.0), rect.w - p.px(16.0));
    let line = p.text.line_height(small);
    if icon.is_none() {
        let bold = strong(p.s, 15.0);
        let (lines, step) = (clamp_lines(p.text, &game.title, inner, bold, 4), p.text.line_height(bold));
        high = lines.len() as i32 * step;
        for (at, words) in lines.iter().enumerate() {
            let w = p.text.width(words, bold);
            p.text.draw(p.c, words, rect.x + (rect.w - w) / 2, rect.y + (rect.h - high) / 2 + at as i32 * step, bold, t.text);
        }
    }
    if (rect.h - high) / 2 < line + p.px(12.0) {
        return;
    }
    let machine = ui.systems.get(&game.system).map_or(String::new(), |system| system.label.to_uppercase());
    let top = if titled || icon.is_none() { machine } else { game.title.clone() };
    // a program that is gone: its tile says so
    let add = if is_other(game) && game.status == "missing" { String::new() } else { format!("+ {}", ui.tr("front_end_add_cover")) };
    for (words, y, ink) in [(top, rect.y + p.px(10.0), t.muted), (add, rect.bottom() - p.px(10.0) - line, if chosen { t.accent } else { t.muted })] {
        let words = p.text.elide(&words, inner, small);
        let width = p.text.width(&words, small);
        p.text.draw(p.c, &words, rect.x + (rect.w - width) / 2, y, small, ink);
    }
}

/// What an empty shelf is about, over its sentence.
pub(super) fn paint_empty(ui: &Ui, z: &Sizes, p: &mut Paint, (x, y): (i32, i32)) {
    let icon = match ui.wall.shelf_id() {
        FAVORITES => Thin::Star,
        SEARCH => Thin::Search,
        _ => Thin::Games,
    };
    at(p, wall_scale(z), |p| {
        let ink = p.pal.disabled;
        p.thin(icon, ink, 40.0, (x, y - p.px(34.0)));
    });
}

/// What stands over the wall: the search and its keys, the menu.
pub(super) fn paint_box(p: &mut Paint, z: &Sizes, rect: Rect) {
    at(p, wall_scale(z), |p| {
        let t = p.tones();
        p.boxed(rect, kit::CARD, t.line_strong, t.over);
    });
}

/// The field of what is searched, over the keys: no edge of its own inside the box's, a short line of the accent under what is written.
pub(super) fn paint_words_field(p: &mut Paint, z: &Sizes, rect: Rect, pad: i32) {
    at(p, wall_scale(z), |p| {
        let t = p.tones();
        let high = p.px(34.0);
        let field = Rect::new(rect.x + pad - p.px(8.0), rect.y + pad + p.px(8.0) - high / 2, rect.w - 2 * pad + p.px(16.0), high);
        p.filled(field, kit::FIELD, t.inset);
        let (margin, wide) = (p.px(kit::FIELD), hair(p.s));
        p.shaded(Rect::new(field.x + margin, field.bottom() - wide, field.w - 2 * margin, wide), false, &[(0.0, t.accent, 255), (0.6, t.accent, 0), (1.0, t.accent, 0)]);
    });
}

/// A key of the search.
pub(super) fn paint_letter(p: &mut Paint, z: &Sizes, face: Rect, active: bool, hover: bool) {
    at(p, wall_scale(z), |p| {
        let t = p.tones();
        p.filled(face, 8.0, if active { t.soft } else if hover { t.control_lit } else { t.control });
        if active {
            p.focus_ring(face, 8.0);
        }
    });
}
