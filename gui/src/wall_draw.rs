//! The front-end laid out, drawn and hit (front_end_drawing.py, front_end_menu.py): the strip of consoles with its round tools
//! and the recompilations' ring, the wall of covers with its scrollbar, the search's keyboard and the actions menu over it, and
//! the details line with the keys or the pad's buttons. Text and margins grow by SCALE_TV in full screen; the two bars far less
//! (`cx`), so they stay thin. Nothing overflows: titles are cut to their lines, the strip shows the entries that fit, the menu
//! shrinks its spacing then its text and scrolls what still does not fit.
//! « Moderne » keeps this form and draws its own strip, tiles and buttons (wall_draw/modern.rs); wall_draw/work.rs is the line of what goes on.

mod modern;
#[cfg(test)]
mod tests;
mod work;

use crate::app::Ui;
use crate::gfx::{Canvas, Rect};
use crate::icons::Icon;
use crate::paint::{Paint, Scale};
use crate::text::{Style, Text};
use crate::theme::{mix, Palette, Rgb};
use crate::wall::{carousel, is_other, grid, menu_fade, menu_rows, menu_slots, menu_window, Grid, ADD, FAVORITES, FOCUS_GROWTH, KEYBOARD, OTHER,
                  MAX_COLUMNS, MIN_COLUMNS, SCALE_TV, SEARCH};
use std::time::{Instant, SystemTime, UNIX_EPOCH};

/// The gamepad's face buttons, in their colours (gui_icons.PAD_FACES); white letters read on each.
const PAD_FACES: [(&str, Rgb); 4] = [("A", 0x3c7d4a), ("B", 0x8a3b3b), ("X", 0x365f8f), ("Y", 0x84742a)];
const SHADOW: Rgb = 0x0f0f0f;
/// The magnifier's size in the strip while it stands there without words.
const BARE: f32 = 18.0;
/// An upright window's strip: narrower than this, its entries stand closer.
const THIN: f32 = 700.0;
/// In a hint's buttons: the buttons around it are pressed together (drawn as « + »).
const CHORD: &str = "&";

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Tool {
    Badge,
    Scan,
    Favorites,
    Search,
    Fewer,
    Count,
    More,
    Screen,
    Close,
    /// « Searching… » beside the Refresh button while a search the player asked runs or waits for another.
    Status,
    /// The line of what goes on (work.rs): the × of a download, and the words that open « My phone ».
    WorkStop,
    WorkPhone,
    /// The × of a scan: it stops it, then it closes what it found.
    ScanStop,
}

/// What is under the pointer in the front-end.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum WHit {
    Tool(Tool),
    Tab(usize),
    Tile(usize),
    Key(usize, usize),
    /// The search box around its keys: a press between two of them does nothing.
    Box,
    /// The large magnifier of its shelf while nothing was typed.
    Magnifier,
    MenuRow(usize),
    MenuMark(i32),
    Menu,
    Bar,
    Wall,
    Details,
}

/// The actions menu's box and rows (front_end_menu.MenuBox): `first` is the row in the top slot (negative at a wheel's
/// padded top), `half` the slots each side of the middle (None for a plain list), `hidden` the rows beyond the slots.
#[derive(Clone, Debug, Default)]
pub struct MenuBox {
    pub rect: Rect,
    pub line: i32,
    pub big: bool,
    pub rows_top: i32,
    pub first: i32,
    pub visible: usize,
    pub half: Option<usize>,
    pub hidden: (usize, usize),
    pub note_lines: Vec<String>,
}

#[derive(Clone, Debug, Default)]
pub struct WallLayout {
    pub area: Rect,
    pub strip: Rect,
    pub wall: Rect,
    pub bar: Rect,
    pub details: Rect,
    pub grid: Grid,
    pub scale: f32,
    /// Each tool's place; the cross answers round the one it is drawn in (`cross`).
    pub tools: Vec<(Tool, Rect)>,
    pub cross: Rect,
    pub tabs: Vec<(usize, Rect, usize)>,
    /// Where « LB » and « RB » stand, each side of the entries.
    pub shoulders: (i32, i32),
    pub keyboard: Option<(Rect, i32, i32, i32)>,
    pub magnifier: Option<Rect>,
    /// What goes on, over the details line: its row, and its pieces side by side or one over the other; None while nothing runs.
    pub work: Option<(Rect, Vec<work::Piece>)>,
    pub keys: Vec<(Rect, usize, usize)>,
    pub menu: Option<MenuBox>,
}

/// The wall's own scale (1, or SCALE_TV full screen) times the window's.
fn wall_scale(ui: &Ui) -> f32 {
    if ui.wall.fullscreen { SCALE_TV } else { 1.0 }
}

struct Sizes {
    s: Scale,
    wall: f32,
    bars: f32,
    /// « Moderne »: its text sizes, and its measures where they differ.
    modern: bool,
    /// Its narrower window: the entries of the strip and the hints stand closer.
    tight: bool,
}

/// The text of the menu over the wall: its rows and the same when they lack room, its heading, its notes.
struct MenuText {
    row: Style,
    small: Style,
    heading: Style,
    note: Style,
}

impl Sizes {
    fn new(ui: &Ui, s: Scale) -> Sizes {
        let wall = wall_scale(ui);
        Sizes { s, wall, bars: if wall > 1.0 { 1.15 } else { 1.0 }, modern: ui.modern(), tight: false }
    }
    fn over(ui: &Ui, s: Scale, area: Rect) -> Sizes {
        let z = Sizes::new(ui, s);
        Sizes { tight: area.w <= z.cx(1200.0), ..z }
    }
    /// A size of the wall's text: today's in points, « Moderne »'s in design pixels.
    fn title(&self) -> Style {
        if self.modern { Style::ui(13.0 * self.s.0 * self.wall) } else { self.ui(9.0) }
    }
    fn menu_text(&self) -> MenuText {
        if self.modern {
            let size = |px: f32| px * self.s.0 * self.wall;
            return MenuText { row: Style::ui(size(14.0)), small: Style::ui(size(12.5)), heading: Style::heavy(size(13.0)), note: Style::ui(size(12.0)) };
        }
        MenuText { row: self.ui(11.0), small: self.ui(10.0), heading: self.bold(9.0), note: self.ui(9.0) }
    }
    /// The text of an entry of the strip, and of the count behind it.
    fn entry(&self, chosen: bool) -> (Style, Style) {
        if self.modern {
            let size = self.c(if self.tight { 13.0 } else { 14.0 });
            return (if chosen { Style::heavy(size) } else { Style::ui(size) }, Style::ui(self.c(11.0)));
        }
        (if chosen { self.bar_bold(12.0) } else { self.bar_ui(10.0) }, self.bar_ui(8.0))
    }
    /// The details line's: the hints, the game's name, its facts.
    fn details(&self) -> (Style, Style, Style) {
        if self.modern {
            return (Style::ui(self.c(12.5)), Style::heavy(self.c(14.5)), Style::ui(self.c(12.0)));
        }
        (self.bar_ui(9.0), self.bar_bold(11.0), self.bar_ui(9.0))
    }
    /// A pad's button or a key.
    fn key(&self) -> Style {
        if self.modern { Style::heavy(self.c(11.0)) } else { self.bar_bold(8.0) }
    }
    /// « Searching… » in the strip.
    fn status(&self) -> Style {
        if self.modern { Style::ui(self.c(12.5)) } else { self.bar_ui(10.0) }
    }
    fn px(&self, value: f32) -> i32 {
        ((value * self.wall * self.s.0).round() as i32).max(1)
    }
    fn cx(&self, value: f32) -> i32 {
        ((value * self.bars * self.s.0).round() as i32).max(1)
    }
    /// A length of the bars in exact pixels: a drawn line's.
    fn c(&self, value: f32) -> f32 {
        value * self.bars * self.s.0
    }
    fn ui(&self, points: f32) -> Style {
        Style::ui(self.s.pt(points) * self.wall)
    }
    fn bold(&self, points: f32) -> Style {
        Style::bold(self.s.pt(points) * self.wall)
    }
    fn bar_ui(&self, points: f32) -> Style {
        Style::ui(self.s.pt(points) * self.bars)
    }
    fn bar_bold(&self, points: f32) -> Style {
        Style::bold(self.s.pt(points) * self.bars)
    }
}

/// A shelf's name in the strip: the search shows its words while it is the one shown, else its magnifier alone; a console, the label every list of the window shows.
pub fn entry_label(ui: &Ui, index: usize) -> String {
    let shelf = &ui.wall.shelves[index];
    if shelf.id == SEARCH {
        return if index == ui.wall.shelf { ui.wall.query.clone() } else { String::new() };
    }
    ui.systems.get(&shelf.id).map_or_else(|| shelf.name.clone(), |system| system.label.clone())
}

/// The search's entry is its magnifier alone: another shelf shows, or nothing was typed yet.
fn bare(ui: &Ui, index: usize) -> bool {
    ui.wall.shelves[index].id == SEARCH && !(index == ui.wall.shelf && (ui.wall.editing || !ui.wall.query.is_empty()))
}

fn entry_width(ui: &Ui, text: &mut Text, z: &Sizes, index: usize, chosen: bool) -> i32 {
    let shelf = &ui.wall.shelves[index];
    if bare(ui, index) {
        return z.cx(BARE);
    }
    let (font, count) = z.entry(chosen);
    let icon = if shelf.id == FAVORITES || shelf.id == SEARCH { z.cx(20.0) } else { 0 };
    let caret = if shelf.id == SEARCH && ui.wall.editing { z.cx(6.0) } else { 0 };
    icon + text.width(&entry_label(ui, index), font) + caret + text.width(&format!("  {}", shelf.count()), count)
}

/// `text` in at most `lines` lines of `room` px, the last one cut with « … » (front_end.clamp_lines).
pub fn clamp_lines(text: &mut Text, words: &str, room: i32, style: Style, lines: usize) -> Vec<String> {
    let mut wrapped = text.wrap(words, room.max(1), style);
    if wrapped.is_empty() {
        wrapped.push(String::new());
    }
    if wrapped.len() > lines {
        let rest = wrapped[lines - 1..].join(" ");
        wrapped.truncate(lines - 1);
        wrapped.push(rest);
    }
    let last = wrapped.pop().unwrap_or_default();
    wrapped.push(text.elide(&last, room.max(1), style));
    wrapped
}

pub fn layout(ui: &Ui, text: &mut Text, s: Scale, area: Rect) -> WallLayout {
    let z = Sizes::over(ui, s, area);
    let wall = &ui.wall;
    let mut l = WallLayout { area, scale: z.wall, ..WallLayout::default() };
    let foot = if z.modern {
        let (head, foot) = modern::bars(area, s);
        l.strip = Rect::new(area.x + s.px(14.0), area.y, area.w - 2 * s.px(14.0), z.cx(head));
        z.cx(foot)
    } else {
        l.strip = Rect::new(area.x + s.px(12.0), area.y + s.px(4.0), area.w - 2 * s.px(12.0), z.cx(38.0));
        z.cx(44.0)
    };
    l.details = Rect::new(area.x, area.bottom() - foot, area.w, foot);
    l.work = work::layout(ui, text, &z, l.details);
    let bar = s.px(12.0);
    let top = l.strip.bottom();
    let bottom = l.work.as_ref().map_or(l.details.y, |(row, _)| row.y);
    l.wall = Rect::new(area.x, top, area.w - bar, (bottom - top).max(1));
    l.bar = Rect::new(area.right() - bar, top, bar, l.wall.h);
    let line = text.line_height(z.title());
    l.grid = grid(l.wall.w, wall.aspect(), z.wall * s.0, line, wall.columns());
    if z.modern {
        l.grid.top = z.px(24.0);        // the chosen cover does not grow there: no room kept for it over the first row
    }
    strip_layout(ui, text, &z, &mut l);
    if wall.on_magnifier() && wall.query.trim().is_empty() && wall.menu.is_none() {
        let (w, h) = (z.px(150.0), z.px(130.0));
        l.magnifier = Some(Rect::new(l.wall.x + (l.wall.w - w) / 2, l.wall.y + (l.wall.h - h) / 2, w, h));
    }
    if wall.editing {
        // an upright window has less room than ten keys want
        let (pad, cell_h) = (z.px(14.0), z.px(40.0));
        let cell_w = z.px(46.0).min((l.wall.w - 2 * pad - 2 * z.px(8.0)) / KEYBOARD[0].len() as i32);
        let width = cell_w * KEYBOARD[0].len() as i32 + pad * 2;
        let height = cell_h * KEYBOARD.len() as i32 + pad * 2 + z.px(34.0);
        let rect = Rect::new(l.wall.x + (l.wall.w - width) / 2, l.wall.bottom() - height - z.px(16.0), width, height);
        let mut y = rect.y + pad + z.px(34.0);
        for (row, keys) in KEYBOARD.iter().enumerate() {
            let mut column = 0;
            while column < keys.len() {
                let mut span = 1;
                while column + span < keys.len() && keys[column + span] == keys[column] {
                    span += 1;
                }
                let x0 = rect.x + pad + column as i32 * cell_w + 2;
                let x1 = rect.x + pad + (column + span) as i32 * cell_w - 2;
                l.keys.push((Rect::new(x0, y, x1 - x0, cell_h), row, column));
                column += span;
            }
            y += cell_h;
        }
        l.keyboard = Some((rect, cell_w, cell_h, pad));
    }
    if let Some(menu) = &wall.menu {
        l.menu = Some(menu_layout(text, &z, menu, l.wall));
    }
    if let Some((_, pieces)) = &l.work {
        // what a press on it does, as the strip of the other pages does (view.rs)
        l.tools.extend(pieces.iter().filter_map(|piece| piece.stop.map(|rect| (if piece.scan { Tool::ScanStop } else { Tool::WorkStop }, rect))));
        l.tools.extend(pieces.iter().filter(|piece| piece.phone).map(|piece| (Tool::WorkPhone, piece.rect)));
    }
    l
}

/// The strip's middle line: its things stand on it.
fn strip_middle(z: &Sizes, strip: Rect) -> i32 {
    strip.y + strip.h / 2 - if z.modern { 0 } else { z.cx(1.0) }
}

/// The front-end's cross: a hair larger than the « LB » badge.
fn cross_size(z: &Sizes) -> (i32, i32) {
    let height = z.cx(22.0) - z.cx(22.0) % 2;
    (height + z.cx(6.0) - z.cx(6.0) % 2, height)
}

/// The room each side of the magnifier's words inside their frame, while its tab is chosen.
fn frame_room(z: &Sizes, strip: Rect) -> i32 {
    z.cx(if strip.w < z.cx(THIN) { 6.0 } else { 8.0 })
}

fn strip_layout(ui: &Ui, text: &mut Text, z: &Sizes, l: &mut WallLayout) {
    let wall = &ui.wall;
    let strip = l.strip;
    let height = z.cx(if z.modern { 32.0 } else { 26.0 });
    let top = strip_middle(z, strip) - height / 2;
    let upright = strip.w < z.cx(THIN);
    let (gap, icon_w) = if z.modern { (z.cx(if upright { 2.0 } else { 4.0 }), if upright { z.cx(28.0) } else { height }) } else { (z.cx(7.0), z.cx(34.0)) };
    let mut x1 = strip.right();
    let push = |l: &mut WallLayout, tool: Tool, x0: i32, x1: i32| l.tools.push((tool, Rect::new(x0, top, x1 - x0, height)));
    push(l, Tool::Screen, x1 - icon_w, x1);
    // the yellow cross at the left closes the front-end: drawn about as large as the « LB » beside it, on its line (Arthur,
    // 14 Dec 2026), but answering all round, up to the window's corner
    // « Moderne »: « List / Front-end » in its place, whose first half closes as the cross does
    let closes = if z.modern {
        let (switch, list) = modern::switch(ui, text, z, l.area, strip);
        l.cross = switch;
        list.right()
    } else {
        let (cross_w, cross_h) = cross_size(z);
        l.cross = Rect::new(strip.x, strip_middle(z, strip) - cross_h / 2, cross_w, cross_h);
        l.cross.right() + z.cx(5.0)
    };
    l.tools.push((Tool::Close, Rect::new(0, 0, closes, strip.bottom())));
    let apart = if z.modern { z.cx(if upright { 5.0 } else { 9.0 }) } else { gap };     // round the frame of the covers per row
    x1 -= icon_w + apart;
    let side = z.cx(if z.modern && upright { 22.0 } else { 26.0 });
    let number = l.grid.columns.to_string();
    let inner = z.cx(18.0) + text.width(&number, z.bar_bold(10.0)) + z.cx(10.0);
    let x0 = x1 - side * 2 - inner;
    push(l, Tool::Fewer, x0, x0 + side);
    push(l, Tool::Count, x0 + side, x1 - side);
    push(l, Tool::More, x1 - side, x1);
    x1 = x0 - apart;
    for tool in [Tool::Search, Tool::Favorites, Tool::Scan] {
        push(l, tool, x1 - icon_w, x1);
        x1 -= icon_w + gap;
    }
    // (a scan the player asked says itself on the line of what goes on)
    if ui.games.working && ui.games.scan.as_ref().is_none_or(|scan| !scan.on) {
        let words = ui.tr("front_end_scanning");
        let width = text.width(&words, z.status()) + z.cx(6.0);
        push(l, Tool::Status, x1 + gap - width, x1 + gap);
        x1 -= width;
    }
    if wall.badge.0 > 0 || wall.badge.1.is_some_and(|until| until > Instant::now()) {
        push(l, Tool::Badge, x1 - height, x1);
        x1 -= height;
    }
    let tools_left = x1 + gap - z.cx(4.0);
    if wall.shelves.is_empty() {
        return;
    }
    // upright, the entries stand closer, so that the magnifier keeps its place beside the favourites
    let thin = upright;
    let (glyph, before, after) = if thin { (z.cx(26.0), z.cx(5.0), z.cx(8.0)) } else { (z.cx(30.0), z.cx(10.0), z.cx(18.0)) };
    let (zone_left, zone_right) = (l.cross.right() + before + glyph + before, tools_left - glyph - after);
    l.shoulders = (l.cross.right() + before, zone_right + z.cx(if thin { 4.0 } else { 8.0 }));
    // « Moderne »'s entries are buttons: the room round their words is theirs
    let pad = if z.modern { modern::entry_pad(z, thin) } else { 0 };
    let entry_width = |ui: &Ui, text: &mut Text, z: &Sizes, index: usize, chosen: bool| entry_width(ui, text, z, index, chosen) + 2 * pad;
    let size = entry_width(ui, text, z, wall.shelf, true);
    let spacing = z.cx(if z.modern { 4.0 } else if thin { 12.0 } else { 30.0 });
    let slide = wall.strip.offset(Instant::now()).round() as i32;
    // the room the frame of the magnifier's words takes, kept while the games found are chosen: nothing moves with it
    let frame = if !z.modern && wall.shelf == 0 && !wall.editing && !bare(ui, 0) { frame_room(z, strip) } else { 0 };
    let clear = if frame > 0 { frame + z.cx(4.0) } else { 0 };     // and a gap before the RB badge
    let size = size.min(zone_right - zone_left - frame - clear);    // many words, held upright: cut, whole in the search box
    let half = size - size / 2;
    let mut centre = (strip.x + strip.w / 2).min(zone_right - clear - half);
    // the magnifier and the favourites (the first two shelves) show together or not at all: one of them chosen, both are placed
    let beside = match wall.shelf {
        0 if wall.shelves.len() > 1 => entry_width(ui, text, z, 1, false) + spacing,
        1 => entry_width(ui, text, z, 0, false) + spacing,
        _ => 0,
    };
    let both = beside > 0 && zone_right - zone_left >= frame + size + beside;
    if both {
        let (before, after) = if wall.shelf == 0 { (frame, beside) } else { (beside, 0) };
        let (least, most) = (zone_left + before + size / 2, zone_right - after - half);
        centre = (centre.min(most) + slide).min(most).max(least);
    } else {
        centre += slide;
    }
    let x = centre - size / 2;
    l.tabs.push((wall.shelf, Rect::new(x, strip.y, size, strip.h), 0));
    let (left, right) = carousel(wall.shelves.len(), wall.shelf);
    let mut edge = x + size + spacing;
    for (distance, index) in right.into_iter().enumerate() {
        let size = entry_width(ui, text, z, index, false);
        let pair = if index == 0 { spacing + entry_width(ui, text, z, 1, false) } else { 0 };
        if edge + size + pair > zone_right {
            break;
        }
        l.tabs.push((index, Rect::new(edge, strip.y, size, strip.h), distance + 1));
        edge += size + spacing;
    }
    let mut edge = x - spacing;
    for (distance, index) in left.into_iter().enumerate() {
        let size = entry_width(ui, text, z, index, false);
        let pair = if index == 1 { spacing + entry_width(ui, text, z, 0, false) } else { 0 };
        if edge - size - pair < zone_left {
            break;
        }
        l.tabs.push((index, Rect::new(edge - size, strip.y, size, strip.h), distance + 1));
        edge -= size + spacing;
    }
}

fn menu_layout(text: &mut Text, z: &Sizes, menu: &crate::wall::WallMenu, wall: Rect) -> MenuBox {
    let MenuText { row: tab, small, heading: focus, note: title } = z.menu_text();
    let widest = menu.rows.iter().map(|row| text.width(&row.label, tab)).max().unwrap_or(0);
    let width = widest.max(text.width(&menu.heading, focus)).max(z.px(160.0)) + z.px(56.0);
    let mut width = width.min(wall.w - 2 * z.px(12.0)).max(z.px(160.0));
    let mut frame = z.px(56.0);
    let notes: Vec<&String> = menu.rows.iter().filter_map(|row| row.note.as_ref()).collect();
    if !notes.is_empty() {
        width = width.max(z.px(320.0)).min(wall.w - 2 * z.px(12.0));
        let lines = notes.iter().map(|note| clamp_lines(text, note, width - z.px(40.0), title, 3).len()).max().unwrap_or(0);
        frame += lines as i32 * text.line_height(title) + z.px(14.0);
    }
    let (margin, mut mark) = (z.px(12.0), z.px(16.0));
    let mut room = wall.h - 2 * margin - frame;
    let count = menu.rows.len();
    let (line, visible, half, first, hidden, big);
    if !menu.plain {
        room -= 2 * mark;
        let mut font_line = text.line_height(tab) + z.px(4.0);
        big = room / font_line >= 5;
        if !big {
            font_line = text.line_height(small) + z.px(4.0);
        }
        line = font_line;
        visible = menu_slots(count, room, line);
        half = Some(visible / 2);
        first = menu.index as i32 - (visible / 2) as i32;
        hidden = (first.max(0) as usize, (count as i32 - first - visible as i32).max(0) as usize);
    } else {
        let texts = [text.line_height(tab), text.line_height(small)];
        let (mut choice, mut row_line, mut shown) = menu_rows(count, room, &texts, z.px(12.0), z.px(4.0));
        if shown >= count {
            mark = 0;
        } else {
            (choice, row_line, shown) = menu_rows(count, room - 2 * mark, &texts, z.px(12.0), z.px(4.0));
        }
        big = choice == 0;
        line = row_line;
        visible = shown;
        half = None;
        let top_row = menu_window(count, visible, menu.index, menu.first, 1);
        first = top_row as i32;
        hidden = (top_row, count - top_row - visible);
    }
    let height = line * visible as i32 + frame + 2 * mark;
    let rect = Rect::new(wall.x + (wall.w - width) / 2, wall.y + margin.max((wall.h - height) / 2), width, height);
    let note = menu.rows.get(menu.index).and_then(|row| row.note.clone());
    let note_lines = note.map(|note| clamp_lines(text, &note, width - z.px(40.0), title, 3)).unwrap_or_default();
    MenuBox { rect, line, big, rows_top: rect.y + z.px(40.0) + mark, first, visible, half, hidden, note_lines }
}

pub fn hit(ui: &Ui, l: &WallLayout, x: i32, y: i32) -> Option<WHit> {
    let wall = &ui.wall;
    if l.tools.iter().any(|(tool, rect)| *tool == Tool::Close && rect.contains(x, y)) {
        return Some(WHit::Tool(Tool::Close));
    }
    if let Some((row, _)) = l.work.as_ref().filter(|(row, _)| row.contains(x, y)) {
        debug_assert!(row.bottom() <= l.details.y);
        return l.tools.iter().find(|(tool, rect)| matches!(tool, Tool::WorkStop | Tool::WorkPhone | Tool::ScanStop) && rect.contains(x, y)).map(|(tool, _)| WHit::Tool(*tool));
    }
    if l.strip.contains(x, y) {
        if let Some((tool, _)) = l.tools.iter().find(|(_, rect)| rect.contains(x, y)) {
            return Some(WHit::Tool(*tool));
        }
        // the magnifier alone is thin: it answers a little round itself
        let near = |index: usize| if bare(ui, index) && !ui.modern() { l.strip.h / 4 } else { 0 };
        return l.tabs.iter().find(|(index, rect, _)| x >= rect.x - near(*index) && x <= rect.right() + near(*index)).map(|(index, _, _)| WHit::Tab(*index));
    }
    if l.details.contains(x, y) {
        return Some(WHit::Details);
    }
    if l.bar.contains(x, y) {
        return Some(WHit::Bar);
    }
    if !l.wall.contains(x, y) {
        return None;
    }
    if let (Some(menu), Some(rect)) = (&wall.menu, &l.menu) {
        let r = rect.rect;
        if x < r.x || x > r.right() {
            return Some(WHit::Wall);
        }
        let bottom = rect.rows_top + rect.line * rect.visible as i32;
        if rect.hidden.0 > 0 && y >= rect.rows_top - l.scale_px(16.0) && y < rect.rows_top {
            return Some(WHit::MenuMark(-1));
        }
        if rect.hidden.1 > 0 && y >= bottom && y < bottom + l.scale_px(16.0) {
            return Some(WHit::MenuMark(1));
        }
        if y >= rect.rows_top && y < bottom {
            let index = match rect.half {
                None => rect.first + (y - rect.rows_top) / rect.line.max(1),
                Some(half) => {
                    let middle = rect.rows_top + half as i32 * rect.line + menu.glide.offset(Instant::now()).round() as i32;
                    menu.index as i32 + (y - middle).div_euclid(rect.line.max(1))
                }
            };
            if index >= 0 && (index as usize) < menu.rows.len() && menu.rows[index as usize].enabled {
                return Some(WHit::MenuRow(index as usize));
            }
        }
        return Some(if r.contains(x, y) { WHit::Menu } else { WHit::Wall });
    }
    if wall.editing {
        if let Some((_, row, column)) = l.keys.iter().find(|(rect, _, _)| rect.contains(x, y)) {
            return Some(WHit::Key(*row, *column));
        }
        if l.keyboard.is_some_and(|(rect, _, _, _)| rect.contains(x, y)) {
            return Some(WHit::Box);
        }
    }
    if l.magnifier.is_some_and(|rect| rect.contains(x, y)) {
        return Some(WHit::Magnifier);
    }
    let index = l.grid.at(x - l.wall.x, y - l.wall.y + wall.scroll, wall.games.len());
    Some(index.map_or(WHit::Wall, WHit::Tile))
}

impl WallLayout {
    fn scale_px(&self, value: f32) -> i32 {
        (value * self.scale).round() as i32
    }
}

/// The colour of an entry of the strip, by its distance from the chosen one.
fn entry_colour(pal: &Palette, distance: usize) -> Rgb {
    match distance {
        0 => pal.gold_hover,
        1 => pal.muted,
        2 => mix(pal.background, pal.muted, 0.75),
        _ => pal.disabled,
    }
}

/// What the wall stands on; « Moderne »: the one ground of its pages, which the covers' corners are cut with too (modern.rs, `Cut`).
fn ground(pal: &Palette, modern: bool) -> Rgb {
    if modern { crate::modern::kit::Tones::of(pal).page } else { pal.background }
}

/// How many lines what goes on takes over the details line.
pub fn work_lines(l: &WallLayout) -> usize {
    l.work.as_ref().map_or(0, |(_, pieces)| work::lines(pieces))
}

pub use work::says_doing;

pub fn paint(ui: &Ui, l: &WallLayout, p: &mut Paint) {
    let pal = p.pal;
    let z = Sizes::over(ui, p.s, l.area);
    p.c.fill(l.area, ground(&pal, z.modern));
    if z.modern { modern::paint_strip(ui, l, &z, p) } else { paint_strip(ui, l, &z, p) }
    let (text, icons, s) = (&mut *p.text, &mut *p.icons, p.s);
    p.c.clipped(l.wall, |c| {
        let mut inner = Paint { c, text, icons, pal, s };
        paint_wall(ui, l, &z, &mut inner);
    });
    let total = l.grid.height(ui.wall.games.len()).max(l.wall.h) as f32;
    p.scrollbar(l.bar, ui.wall.scroll as f32, l.wall.h as f32, total, ui.hover == Some(crate::view::Target::Wall(WHit::Bar)));
    if let Some((row, _)) = &l.work {
        work::paint_ground(*row, &z, p);
    }
    paint_details(ui, l, &z, p);
    if let Some((row, pieces)) = &l.work {
        work::paint(ui, *row, pieces, &z, p);
    }
}

fn hovered(ui: &Ui, tool: Tool) -> bool {
    ui.hover == Some(crate::view::Target::Wall(WHit::Tool(tool)))
}

fn paint_strip(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    let pal = p.pal;
    let wall = &ui.wall;
    let strip = l.strip;
    let middle = strip.y + strip.h / 2 - z.cx(1.0);
    p.c.fill(Rect::new(l.area.x, strip.bottom() - 1, l.area.w, 1), pal.subtle_border);
    let radius = z.cx(9.0);
    let chip = |p: &mut Paint, rect: Rect, active: bool, hover: bool| -> Rgb {
        p.c.round_rect(rect, radius, if active || hover { pal.gold } else { pal.subtle_border });
        p.c.round_rect(rect.inset(1, 1), radius - 1, if active { pal.selected } else if hover { pal.hover } else { pal.button });
        if active { pal.gold_hover } else { pal.text }
    };
    let rect_of = |tool: Tool| l.tools.iter().find(|(found, _)| *found == tool).map(|(_, rect)| *rect);
    if let Some(rect) = rect_of(Tool::Screen) {
        let colour = chip(p, rect, false, hovered(ui, Tool::Screen));
        let (cx, cy) = (rect.x + rect.w / 2, middle);
        let (far, arm, near, width) = (z.cx(6.0) as f32, z.cx(4.0) as f32, z.cx(2.0) as f32, z.cx(2.0) as f32);
        for sx in [-1.0f32, 1.0] {
            for sy in [-1.0f32, 1.0] {
                let (cx, cy) = (cx as f32, cy as f32);
                let points = if wall.fullscreen {
                    [(cx + sx * near, cy + sy * (near + arm)), (cx + sx * near, cy + sy * near), (cx + sx * (near + arm), cy + sy * near)]
                } else {
                    [(cx + sx * far, cy + sy * (far - arm)), (cx + sx * far, cy + sy * far), (cx + sx * (far - arm), cy + sy * far)]
                };
                p.c.line(points[0], points[1], width, colour);
                p.c.line(points[1], points[2], width, colour);
            }
        }
    }
    if rect_of(Tool::Close).is_some() {
        let rect = l.cross;
        p.c.round_rect(rect, rect.h / 2, if hovered(ui, Tool::Close) { pal.gold_hover } else { pal.gold });
        let colour = pal.gold_text;
        let (cx, cy, arm, width) = (rect.x as f32 + rect.w as f32 / 2.0, middle as f32, z.c(4.0), z.c(2.0));
        p.c.line((cx - arm, cy - arm), (cx + arm, cy + arm), width, colour);
        p.c.line((cx - arm, cy + arm), (cx + arm, cy - arm), width, colour);
    }
    if let (Some(fewer), Some(more)) = (rect_of(Tool::Fewer), rect_of(Tool::More)) {
        let whole = Rect::new(fewer.x, fewer.y, more.right() - fewer.x, fewer.h);
        let lit = hovered(ui, Tool::Fewer) || hovered(ui, Tool::More) || hovered(ui, Tool::Count);
        p.c.round_rect(whole, radius, if lit { pal.gold } else { pal.subtle_border });
        p.c.round_rect(whole.inset(1, 1), radius - 1, pal.button);
        let columns = l.grid.columns;
        for (tool, rect, enabled) in [(Tool::Fewer, fewer, columns > MIN_COLUMNS), (Tool::More, more, columns < MAX_COLUMNS)] {
            if hovered(ui, tool) {
                p.c.round_rect(rect.inset(2, 2), radius - 2, pal.hover);
            }
            let colour = if enabled { pal.text } else { pal.disabled };
            let (cx, half, width) = ((rect.x + rect.w / 2) as f32, z.cx(4.0) as f32, z.cx(2.0) as f32);
            p.c.line((cx - half, middle as f32), (cx + half + 1.0, middle as f32), width, colour);
            if tool == Tool::More {
                p.c.line((cx, middle as f32 - half), (cx, middle as f32 + half + 1.0), width, colour);
            }
        }
        let (gx, cell) = (fewer.right() + z.cx(3.0), z.cx(4.0));
        for row in 0..2 {
            for column in 0..2 {
                p.c.fill(Rect::new(gx + column * (cell + 2), middle - cell - 1 + row * (cell + 2), cell, cell), pal.gold);
            }
        }
        let style = z.bar_bold(10.0);
        let line = p.text.line_height(style);
        p.text.draw(p.c, &columns.to_string(), gx + z.cx(16.0), middle - line / 2, style, pal.text);
    }
    if let Some(rect) = rect_of(Tool::Search) {
        let colour = chip(p, rect, wall.editing, hovered(ui, Tool::Search));
        p.icon(Icon::Loupe, colour, z.cx(16.0), false, (rect.x + rect.w / 2, middle));
    }
    if let Some(rect) = rect_of(Tool::Favorites) {
        let active = wall.shelf_id() == FAVORITES;
        let colour = chip(p, rect, active, hovered(ui, Tool::Favorites));
        let (icon, colour) = if active { (Icon::Star, pal.gold) } else { (Icon::StarOutline, colour) };
        p.icon(icon, colour, z.cx(16.0), false, (rect.x + rect.w / 2, middle));
    }
    if let Some(rect) = rect_of(Tool::Scan) {
        let colour = chip(p, rect, ui.games.working, hovered(ui, Tool::Scan));
        p.icon(Icon::Refresh, colour, z.cx(18.0), false, (rect.x + rect.w / 2, middle));
    }
    if let Some(rect) = rect_of(Tool::Status) {
        let style = z.bar_ui(10.0);
        p.text_right(rect.right() - z.cx(6.0), middle - p.text.line_height(style) / 2, rect.w, &ui.tr("front_end_scanning"), style, pal.muted);
    }
    if let Some(rect) = rect_of(Tool::Badge) {
        let (cx, cy) = ((rect.x + rect.w / 2) as f32, middle as f32);
        let radius = (rect.w / 2 - z.cx(2.0)) as f32;
        let width = z.cx(2.0) as f32;
        if wall.badge.0 == 0 {
            p.c.ring(cx, cy, radius, width, pal.green);
            let unit = z.cx(1.0) as f32;
            p.c.line((cx - 5.0 * unit, cy), (cx - unit, cy + 4.0 * unit), width, pal.green);
            p.c.line((cx - unit, cy + 4.0 * unit), (cx + 5.0 * unit, cy - 4.0 * unit), width, pal.green);
        } else {
            p.c.ring(cx, cy, radius, width, pal.subtle_border);
            let start = -(ui.clock.elapsed().as_secs_f32() * 4.2) % std::f32::consts::TAU;
            let steps = 8;
            for step in 0..steps {
                let a = start + step as f32 / steps as f32 * 1.75;
                let b = start + (step + 1) as f32 / steps as f32 * 1.75;
                let point = |angle: f32| (cx + radius * angle.cos(), cy + radius * angle.sin());
                p.c.line(point(a), point(b), width, pal.gold);
            }
            let style = z.bar_bold(10.0);
            let number = wall.badge.0.to_string();
            let (w, h) = (p.text.width(&number, style), p.text.line_height(style));
            p.text.draw(p.c, &number, cx as i32 - w / 2, cy as i32 - h / 2, style, pal.text);
        }
    }
    // the entries: the chosen one in the middle, the band sliding under it
    for &(index, rect, distance) in &l.tabs {
        let shelf = &wall.shelves[index];
        let chosen = distance == 0;
        let font = if chosen { z.bar_bold(12.0) } else { z.bar_ui(10.0) };
        let colour = entry_colour(&pal, distance);
        let mut x = rect.x;
        if bare(ui, index) {
            p.icon(Icon::Loupe, colour, z.cx(if chosen { BARE } else { 16.0 }), false, (rect.x + rect.w / 2, middle));
            if chosen {
                p.c.fill(Rect::new(rect.x, strip.bottom() - z.cx(5.0), rect.w, z.cx(3.0)), pal.gold);
            }
            continue;
        }
        if chosen && wall.on_magnifier() {
            // the tab is chosen, not one of the games found: A opens the search
            let around = Rect::new(rect.x - frame_room(z, strip), middle - z.cx(13.0), rect.w + 2 * frame_room(z, strip), z.cx(26.0));
            p.c.round_rect(around, radius, pal.gold);
            p.c.round_rect(around.inset(1, 1), radius - 1, pal.selected);
        }
        if shelf.id == FAVORITES || shelf.id == SEARCH {
            let icon = if shelf.id == FAVORITES { Icon::Star } else { Icon::Loupe };
            p.icon(icon, colour, z.cx(14.0), false, (x + z.cx(7.0), middle));
            x += z.cx(20.0);
        }
        let mut label = entry_label(ui, index);
        if chosen && shelf.id == SEARCH {
            let caret = if wall.editing { z.cx(6.0) } else { 0 };
            let room = rect.right() - x - caret - p.text.width(&format!("  {}", shelf.count()), z.bar_ui(8.0));
            label = p.text.elide(&label, room.max(1), font);
        }
        let line = p.text.line_height(font);
        x += p.text.draw(p.c, &label, x, middle - line / 2, font, colour);
        if shelf.id == SEARCH && wall.editing && chosen {
            p.c.fill(Rect::new(x + z.cx(2.0), middle - z.cx(8.0), z.cx(2.0), z.cx(16.0)), pal.gold);
            x += z.cx(6.0);
        }
        let count = z.bar_ui(8.0);
        let count_line = p.text.line_height(count);
        p.text.draw(p.c, &format!("  {}", shelf.count()), x, middle + z.cx(1.0) - count_line / 2, count,
                    if chosen { pal.gold } else { pal.disabled });
        if chosen {
            p.c.fill(Rect::new(rect.x, strip.bottom() - z.cx(5.0), rect.w, z.cx(3.0)), pal.gold);
        }
    }
    if !wall.shelves.is_empty() {
        pill(p, z, l.shoulders.0, middle, "LB", None);
        pill(p, z, l.shoulders.1, middle, "RB", None);
    }
}

/// A gamepad button (gui_icons.pad_button): A, B, X and Y round in their colours, the shoulders, triggers, View and Menu as
/// pills; a keyboard key is the same pill with its name. Its left edge at `x`, its middle at `y`; returns its width.
fn pill(p: &mut Paint, z: &Sizes, x: i32, y: i32, text: &str, face: Option<Rgb>) -> i32 {
    let pal = p.pal;
    let (width, height) = pill_size(p, z, text);
    if z.modern {
        modern::paint_key(p, z, Rect::new(x, y - height / 2, width, height), text, face);
        return width;
    }
    let fill = face.unwrap_or(pal.border);
    let ink = if face.is_some() { 0xffffff } else if Palette::contrast(pal.text, fill) >= Palette::contrast(pal.background, fill) {
        pal.text
    } else {
        pal.background
    };
    let rect = Rect::new(x, y - height / 2, width, height);
    let radius = height / 2;
    p.c.round_rect(rect, radius, mix(fill, 0x000000, 0.32));
    p.c.round_rect(Rect::new(rect.x, rect.y, rect.w, rect.h - 1), radius, fill);
    p.c.fill(Rect::new(rect.x + radius / 2 + 1, rect.y + 1, rect.w - radius - 2, 1), mix(fill, 0xffffff, 0.38));
    let style = z.bar_bold(8.0);
    let (cx, cy) = (rect.x + width / 2, y);
    match text {
        "MENU" => {
            let unit = z.cx(1.0);
            for row in [-4, 0, 4] {
                p.c.fill(Rect::new(cx - 5 * unit, cy + row * unit - unit, 10 * unit, 2 * unit), ink);
            }
        }
        "VIEW" => {
            let unit = z.cx(1.0);
            p.c.frame(Rect::new(cx - 5 * unit, cy - 2 * unit, 7 * unit, 7 * unit), ink, unit.max(1));
            p.c.frame(Rect::new(cx - 2 * unit, cy - 5 * unit, 7 * unit, 7 * unit), ink, unit.max(1));
        }
        _ => {
            let (w, h) = (p.text.width(text, style), p.text.line_height(style));
            p.text.draw(p.c, text, cx - w / 2, cy - h / 2, style, ink);
        }
    }
    width
}

fn pill_size(p: &mut Paint, z: &Sizes, text: &str) -> (i32, i32) {
    let height = z.cx(if z.modern { 22.0 } else { 20.0 });
    let height = height - height % 2;
    let pictured = matches!(text, "A" | "B" | "X" | "Y");
    if pictured {
        return (height, height);
    }
    let inner = match text {
        "MENU" | "VIEW" => z.cx(10.0),
        _ => p.text.width(text, z.key()),
    };
    let width = height.max(inner + height / 2 + 2);
    (width + width % 2, height)
}

fn paint_wall(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    let pal = p.pal;
    let wall = &ui.wall;
    if let Some(rect) = l.magnifier {
        paint_magnifier(ui, z, p, rect);
    } else if wall.games.is_empty() {
        let message = if !wall.shelves.iter().any(|shelf| ![FAVORITES, SEARCH, OTHER].contains(&shelf.id.as_str())) {
            ui.tr("front_end_empty")
        } else if wall.shelf_id() == FAVORITES {
            ui.tr("front_end_favorites_empty")
        } else if wall.query.trim().is_empty() {
            ui.tr("front_end_search_hint")
        } else {
            ui.strings.f("front_end_search_none", &[("query", wall.query.trim().into())])
        };
        let style = if z.modern { z.menu_text().row } else { z.ui(11.0) };
        let lines = p.text.wrap(&message, l.wall.w - z.px(80.0), style);
        let line = p.text.line_height(style);
        let mut y = l.wall.y + l.wall.h / if wall.editing { 4 } else { 2 } - lines.len() as i32 * line / 2;
        if z.modern && !wall.editing {
            modern::paint_empty(ui, z, p, (l.wall.x + l.wall.w / 2, y));
        }
        for text in lines {
            let w = p.text.width(&text, style);
            p.text.draw(p.c, &text, l.wall.x + (l.wall.w - w) / 2, y, style, pal.muted);
            y += line;
        }
    }
    let visible = l.grid.visible(wall.scroll, l.wall.h, wall.games.len());
    let focus = (!wall.editing && !wall.on_magnifier() && visible.contains(&wall.focus)).then_some(wall.focus);
    let cut = z.modern.then(|| modern::Cut::new(z.px(modern::COVER)));
    let others = visible.clone().filter(|index| Some(*index) != focus).map(|index| (index, false));
    for (index, chosen) in others.chain(focus.map(|index| (index, true))) {
        match &cut {
            Some(cut) => modern::paint_tile(ui, l, z, p, index, chosen, cut),
            None => paint_tile(ui, l, z, p, index, chosen),
        }
    }
    if wall.editing {
        paint_keyboard(ui, l, z, p);
    }
    if wall.menu.is_some() {
        paint_menu(ui, l, z, p);
    }
}

/// The magnifier's shelf before anything was typed: a large magnifier, and what opens the search. A click on it does too.
fn paint_magnifier(ui: &Ui, z: &Sizes, p: &mut Paint, rect: Rect) {
    let pal = p.pal;
    let lit = ui.hover == Some(crate::view::Target::Wall(WHit::Magnifier));
    p.icon(Icon::Loupe, if lit { pal.gold } else { pal.disabled }, z.px(if z.modern { 48.0 } else { 64.0 }), false, (rect.x + rect.w / 2, rect.y + z.px(40.0)));
    let (key, face) = if ui.wall.pad { ("A".to_string(), Some(PAD_FACES[0].1)) } else { (ui.tr("front_end_key_enter"), None) };
    let (label, style) = (ui.tr("front_end_search"), z.status());
    let (key_w, gap) = (pill_size(p, z, &key).0, z.cx(7.0));
    let label_w = p.text.width(&label, style);
    let (x, y) = (rect.x + (rect.w - key_w - gap - label_w) / 2, rect.y + z.px(102.0));
    pill(p, z, x, y, &key, face);
    p.text.draw(p.c, &label, x + key_w + gap, y - p.text.line_height(style) / 2, style, if lit { pal.gold_hover } else { pal.muted });
}

fn paint_tile(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint, index: usize, focus: bool) {
    let pal = p.pal;
    let wall = &ui.wall;
    let Some(game) = wall.games.get(index).and_then(|&at| ui.wall.list.get(at)) else { return };
    let grid = &l.grid;
    let (ox, oy) = grid.origin(index);
    let (tile_x, tile_y) = (l.wall.x + ox, l.wall.y + oy - wall.scroll);
    let mut x = tile_x + grid.gap / 2;
    let mut y = tile_y;
    let (mut width, mut height) = (grid.cover_w, grid.cover_h);
    if focus {
        let (grown_w, grown_h) = ((width as f32 * FOCUS_GROWTH).round() as i32, (height as f32 * FOCUS_GROWTH).round() as i32);
        x -= (grown_w - width) / 2;
        y -= grown_h - height;
        (width, height) = (grown_w, grown_h);
    }
    let bottom = y + height;
    let other = is_other(game);
    let cover = wall.covers.images.get(&game.key);
    let frame = match cover {
        Some(cover) => {
            let image = if focus { &cover.grown } else { &cover.normal };
            let (w, h) = drawn_size(cover, image, grid);
            let left = x + (width - w) / 2;
            if (w, h) == (image.width as i32, image.height as i32) {
                put(p.c, image, left, bottom - h);
            } else {
                p.c.image_scaled(image, left, bottom - h, w, h);
            }
            Rect::new(left, bottom - h, w, h)
        }
        None if game.key == ADD => paint_add(z, p, Rect::new(x, y, width, height), focus),
        None => {
            let rect = Rect::new(x, y, width, height);
            if matches!(wall.covers.paths.get(&game.key), Some(None)) {
                match wall.covers.images.get(&crate::wall::icon_key(crate::wall::stand_in_of(game))) {
                    Some(icon) => {
                        let image = if focus { &icon.grown } else { &icon.normal };
                        stand_in(ui, z, p, game, image, drawn_size(icon, image, grid), rect, focus, grid.title_lines > 0)
                    }
                    None => placeholder(ui, z, p, game, rect, focus),
                }
            } else {
                p.c.fill(rect, pal.subtle_border);
                p.c.fill(rect.inset(1, 1), pal.field);
            }
            rect
        }
    };
    let away = game.status == "missing";
    if away {
        p.c.fill_alpha(frame, pal.background, 170);      // its drive does not answer: greyed, the line at the bottom says why
        if other {
            let style = z.bold(9.0);
            let line = p.text.line_height(style);
            let band = Rect::new(frame.x + 1, frame.y + frame.h / 2 - line, frame.w - 2, 2 * line);
            p.c.fill(band, pal.panel);
            p.text_centred(band, &ui.tr("other_missing"), style, pal.error);
        }
    }
    if wall.selected.contains(&game.key) {
        p.c.frame(frame, pal.gold_hover, z.px(3.0));
        let r = z.px(11.0) as f32;
        let (cx, cy) = (frame.x as f32 + r + z.px(4.0) as f32, frame.y as f32 + r + z.px(4.0) as f32);
        p.c.disc(cx, cy, r, pal.gold_text);
        p.c.disc(cx, cy, r - z.px(1.5) as f32, pal.gold);
        let width = z.px(2.5) as f32;
        p.c.line((cx - r * 0.45, cy), (cx - r * 0.1, cy + r * 0.4), width, pal.gold_text);
        p.c.line((cx - r * 0.1, cy + r * 0.4), (cx + r * 0.5, cy - r * 0.35), width, pal.gold_text);
    }
    if focus {
        let pad = z.px(4.0);
        p.c.frame(Rect::new(frame.x - pad, frame.y - pad, frame.w + 2 * pad, frame.h + 2 * pad), pal.gold, z.px(3.0));
    }
    if game.favorite {
        let size = z.px(16.0);
        p.icon(Icon::Star, pal.gold, size, false, (frame.right() - z.px(6.0) - size / 2, frame.y + z.px(4.0) + size / 2));
    }
    if grid.title_lines == 0 {
        return;
    }
    let style = if focus { z.bold(9.0) } else { z.ui(9.0) };
    let lines = clamp_lines(p.text, &game.title, grid.cover_w + grid.gap / 2, style, grid.title_lines);
    let line = p.text.line_height(style);
    let mut text_y = tile_y + grid.cover_h + z.px(10.0) + if focus { z.px(4.0) } else { 0 };
    for text in lines {
        let w = p.text.width(&text, style);
        p.text.draw(p.c, &text, tile_x + (grid.tile_w - w) / 2, text_y, style, if focus { pal.gold_hover } else if away { pal.disabled } else { pal.text });
        text_y += line;
    }
}

/// `Canvas::image` for the pictures of the wall, most of a frame's work: a row that hides what is behind it, as a cover's do, is copied whole.
fn put(c: &mut Canvas, image: &crate::gfx::Image, x: i32, y: i32) {
    let target = Rect::new(x, y, image.width as i32, image.height as i32).intersect(c.clip);
    if target.is_empty() {
        return;
    }
    let (from, wide) = ((target.x - x) as usize, target.w as usize);
    for row in target.y..target.bottom() {
        let start = (row - y) as usize * image.width + from;
        let source = &image.pixels[start..start + wide];
        if source.iter().fold(u32::MAX, |all, pixel| all & pixel) >> 24 != 255 {
            let clip = std::mem::replace(&mut c.clip, Rect::new(target.x, row, target.w, 1));
            c.image(image, x, y);
            c.clip = clip;
            continue;
        }
        let at = (row * c.width + target.x) as usize;
        for (pixel, source) in c.pixels[at..at + wide].iter_mut().zip(source) {
            *pixel = source & 0xffffff;
        }
    }
}

/// The last tile of « Other »: a dashed place and a plus.
fn paint_add(z: &Sizes, p: &mut Paint, rect: Rect, focus: bool) -> Rect {
    let ink = if focus { p.pal.gold } else { p.pal.border };
    let (dash, thick) = (z.px(8.0).max(1), z.px(2.0));
    let mut at = 0;
    while at < rect.w.max(rect.h) {
        let (w, h) = (dash.min(rect.w - at), dash.min(rect.h - at));
        if w > 0 {
            p.c.fill(Rect::new(rect.x + at, rect.y, w, thick), ink);
            p.c.fill(Rect::new(rect.x + at, rect.bottom() - thick, w, thick), ink);
        }
        if h > 0 {
            p.c.fill(Rect::new(rect.x, rect.y + at, thick, h), ink);
            p.c.fill(Rect::new(rect.right() - thick, rect.y + at, thick, h), ink);
        }
        at += 2 * dash;
    }
    let (cx, cy) = rect.centre();
    let (arm, thick) = (z.px(18.0).min(rect.w / 4), z.px(4.0));
    let ink = if focus { p.pal.gold_hover } else { p.pal.muted };
    p.c.fill(Rect::new(cx - arm, cy - thick / 2, 2 * arm, thick), ink);
    p.c.fill(Rect::new(cx - thick / 2, cy - arm, thick, 2 * arm), ink);
    rect
}

/// The size a cover's picture is drawn at: its own, or, made for slots of another size (the wall changed size, the new one is
/// on its way), the same picture scaled as the slots were.
pub fn drawn_size(cover: &crate::wall::Cover, image: &crate::gfx::Image, grid: &crate::wall::Grid) -> (i32, i32) {
    let own = (image.width as i32, image.height as i32);
    let (old, new) = (cover.bound, (grid.cover_w, grid.cover_h));
    if old == new || old.0 <= 0 || old.1 <= 0 {
        return own;
    }
    let factor = (new.0 as f32 / old.0 as f32).min(new.1 as f32 / old.1 as f32);
    (((own.0 as f32 * factor).round() as i32).max(1), ((own.1 as f32 * factor).round() as i32).max(1))
}

/// A game without a cover: its machine's icon (the cartridge for a machine without one), with the machine's name above and
/// « + Add a cover » under it where the slot leaves room; the title where no line under the slot says it.
fn stand_in(ui: &Ui, z: &Sizes, p: &mut Paint, game: &crate::games::Game, icon: &crate::gfx::Image, (w, h): (i32, i32), rect: Rect, focus: bool,
            titled: bool) {
    let pal = p.pal;
    p.c.fill(rect, pal.subtle_border);
    p.c.fill(rect.inset(1, 1), pal.panel);
    // made for the slot already (the decoder's share of it), or scaled from the last size while that one is made
    if (w, h) == (icon.width as i32, icon.height as i32) {
        put(p.c, icon, rect.x + (rect.w - w) / 2, rect.y + (rect.h - h) / 2);
    } else {
        p.c.image_scaled(icon, rect.x + (rect.w - w) / 2, rect.y + (rect.h - h) / 2, w, h);
    }
    let small = z.ui(8.0);
    let line = p.text.line_height(small);
    let inner = rect.w - z.px(16.0);
    if (rect.h - h) / 2 < line + z.px(12.0) {
        return;
    }
    let system = ui.systems.get(&game.system).map_or(String::new(), |system| system.label.to_uppercase());
    let top = if titled { system } else { game.title.clone() };
    // a program that is gone: its tile says so
    let add = if is_other(game) && game.status == "missing" { String::new() } else { format!("+ {}", ui.tr("front_end_add_cover")) };
    for (words, y, ink) in [(top, rect.y + z.px(8.0), pal.gold), (add, rect.bottom() - z.px(8.0) - line, if focus { pal.gold_hover } else { pal.muted })] {
        let words = p.text.elide(&words, inner, small);
        let width = p.text.width(&words, small);
        p.text.draw(p.c, &words, rect.x + (rect.w - width) / 2, y, small, ink);
    }
}

/// The same before its machine's icon is there: its console, its title and « + Add a cover ».
fn placeholder(ui: &Ui, z: &Sizes, p: &mut Paint, game: &crate::games::Game, rect: Rect, focus: bool) {
    let pal = p.pal;
    p.c.fill(rect, pal.subtle_border);
    p.c.fill(rect.inset(1, 1), pal.panel);
    let inner = rect.w - z.px(16.0);
    let small = z.ui(8.0);
    let system = ui.systems.get(&game.system).map_or(String::new(), |system| system.name.to_uppercase());
    let small_line = p.text.line_height(small);
    let mut y = rect.y + z.px(12.0);
    for text in clamp_lines(p.text, &system, inner, small, 2) {
        let w = p.text.width(&text, small);
        p.text.draw(p.c, &text, rect.x + (rect.w - w) / 2, y, small, pal.gold);
        y += small_line;
    }
    let bold = z.bold(11.0);
    let lines = clamp_lines(p.text, &game.title, inner, bold, 4);
    let line = p.text.line_height(bold);
    let mut y = rect.y + rect.h / 2 - lines.len() as i32 * line / 2;
    for text in lines {
        let w = p.text.width(&text, bold);
        p.text.draw(p.c, &text, rect.x + (rect.w - w) / 2, y, bold, pal.text);
        y += line;
    }
    let add = format!("+ {}", ui.tr("front_end_add_cover"));
    let lines = clamp_lines(p.text, &add, inner, small, 2);
    let mut y = rect.bottom() - z.px(12.0) - lines.len() as i32 * small_line;
    for text in lines {
        let w = p.text.width(&text, small);
        p.text.draw(p.c, &text, rect.x + (rect.w - w) / 2, y, small, if focus { pal.gold_hover } else { pal.muted });
        y += small_line;
    }
}

fn shadowed_box(p: &mut Paint, z: &Sizes, rect: Rect) {
    let pal = p.pal;
    if z.modern {
        return modern::paint_box(p, z, rect);
    }
    p.c.fill(Rect::new(rect.x + 6, rect.y + 6, rect.w, rect.h), SHADOW);
    p.c.fill(rect, pal.gold);
    let width = z.px(2.0);
    p.c.fill(rect.inset(width, width), pal.panel);
}

fn paint_keyboard(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    let pal = p.pal;
    let wall = &ui.wall;
    let Some((rect, _, _, pad)) = l.keyboard else { return };
    shadowed_box(p, z, rect);
    let MenuText { row: tab, note: small, .. } = z.menu_text();
    if z.modern {
        modern::paint_words_field(p, z, rect, pad);
    }
    let line = p.text.line_height(tab);
    let text_y = rect.y + pad + z.px(8.0) - line / 2;
    let shown_text = if wall.query.is_empty() { ui.tr("front_end_search_hint") } else { wall.query.clone() };
    let shown = p.text.elide(&shown_text, rect.w - pad * 2 - z.px(90.0), tab);
    let ink = if wall.query.is_empty() { pal.disabled } else if z.modern { pal.text } else { pal.gold_hover };
    let w = p.text.draw(p.c, &shown, rect.x + pad, text_y, tab, ink);
    if !wall.query.is_empty() {
        p.c.fill(Rect::new(rect.x + pad + w + z.px(2.0), rect.y + pad - z.px(2.0), z.px(2.0), z.px(20.0)), pal.gold);
    }
    let count = ui.strings.f("games_count", &[("count", wall.games.len().into())]);
    p.text_right(rect.right() - pad, rect.y + pad + z.px(8.0) - p.text.line_height(small) / 2, rect.w / 3, &count, small, pal.muted);
    let chosen = KEYBOARD[wall.kb.0][wall.kb.1];
    for &(cell, row, column) in &l.keys {
        let key = KEYBOARD[row][column];
        let active = row == wall.kb.0 && key == chosen;
        let face = Rect::new(cell.x, cell.y + 2, cell.w, cell.h - 4);
        if z.modern {
            modern::paint_letter(p, z, face, active, ui.hover == Some(crate::view::Target::Wall(WHit::Key(row, column))));
        } else {
            p.c.round_rect(face, z.px(7.0), if active { pal.gold } else { pal.subtle_border });
            p.c.round_rect(face.inset(1, 1), z.px(7.0) - 1, if active { pal.selected } else { pal.button });
        }
        let colour = if !active { pal.text } else if z.modern { pal.gold } else { pal.gold_hover };
        let (cx, cy, unit) = ((face.x + face.w / 2) as f32, (face.y + face.h / 2) as f32, z.px(5.0) as f32);
        let width = if z.modern { 1.6 * z.s.0 * z.wall } else { z.px(2.0) as f32 };
        match key {
            "space" => {
                let points = [(cx - unit * 3.0, cy - unit / 2.0), (cx - unit * 3.0, cy + unit), (cx + unit * 3.0, cy + unit), (cx + unit * 3.0, cy - unit / 2.0)];
                for pair in points.windows(2) {
                    p.c.line(pair[0], pair[1], width, colour);
                }
            }
            "delete" => {
                p.c.line((cx + unit * 2.0, cy), (cx - unit * 2.0, cy), width, colour);
                p.c.line((cx - unit, cy - unit), (cx - unit * 2.0, cy), width, colour);
                p.c.line((cx - unit * 2.0, cy), (cx - unit, cy + unit), width, colour);
            }
            _ => {
                let (label, style) = if key == "done" { ("OK", Style { bold: true, heavy: z.modern, ..tab }) } else { (key, tab) };
                let (w, h) = (p.text.width(label, style), p.text.line_height(style));
                p.text.draw(p.c, label, cx as i32 - w / 2, cy as i32 - h / 2, style, colour);
            }
        }
    }
}

fn paint_menu(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    let pal = p.pal;
    let (Some(menu), Some(b)) = (&ui.wall.menu, &l.menu) else { return };
    shadowed_box(p, z, b.rect);
    let MenuText { row: big, small, heading: focus, note: title } = z.menu_text();
    let t = p.tones();
    // what a chosen row wears, and the ground its neighbours fade into
    let (lit, ground, line_ink) = if z.modern { (pal.text, t.over, t.line) } else { (pal.gold_hover, pal.panel, pal.border) };
    let heading = p.text.elide(&menu.heading, b.rect.w - z.px(32.0), focus);
    let line = p.text.line_height(focus);
    p.text.draw(p.c, &heading, b.rect.x + z.px(20.0), b.rect.y + z.px(if z.modern { 21.0 } else { 18.0 }) - line / 2, focus, lit);
    let (font, far) = if b.big { (big, small) } else { (small, title) };
    let band = |p: &mut Paint, y: i32| {
        let row = Rect::new(b.rect.x + z.px(8.0), y, b.rect.w - 2 * z.px(8.0), b.line);
        if z.modern { p.c.round_rect(row, z.px(crate::modern::kit::LINE), t.soft) } else { p.c.fill(row, pal.selected) }
    };
    let mut rows_bottom = b.rows_top + b.line * b.visible as i32;
    let row_text = |p: &mut Paint, label: &str, y: i32, style: Style, colour: Rgb| {
        let h = p.text.line_height(style);
        let room = b.rect.w - z.px(36.0);
        let label = p.text.elide(label, room, style);
        p.text.draw(p.c, &label, b.rect.x + z.px(20.0), y + b.line / 2 - h / 2, style, colour);
    };
    // a group of the actions begins: a thin line between two rows
    let rule = |c: &mut Canvas, y: i32| c.fill(Rect::new(b.rect.x + z.px(20.0), y, b.rect.w - 2 * z.px(20.0), 1), line_ink);
    match b.half {
        None => {
            let mut y = b.rows_top;
            for index in b.first.max(0) as usize..(b.first.max(0) as usize + b.visible).min(menu.rows.len()) {
                let row = &menu.rows[index];
                if index == menu.index {
                    band(p, y);
                }
                let colour = if !row.enabled { pal.disabled } else if index == menu.index { lit } else { pal.text };
                row_text(p, &row.label, y, font, colour);
                if index as i32 > b.first && menu.groups.contains(&index) && index != menu.index && index != menu.index + 1 {
                    rule(p.c, y);
                }
                y += b.line;
            }
        }
        Some(half) => {
            let middle = b.rows_top + half as i32 * b.line;
            band(p, middle);
            let offset = menu.glide.offset(Instant::now());
            let (low, high) = (b.rows_top - 1, b.rows_top + b.visible as i32 * b.line + 1);
            let reach = half + 1 + (offset.abs() as i32 / b.line.max(1)) as usize;
            let from = menu.index.saturating_sub(reach);
            let to = (menu.index + reach + 1).min(menu.rows.len());
            let rows_clip = Rect::new(b.rect.x, low, b.rect.w, high - low);
            let (text, icons, s) = (&mut *p.text, &mut *p.icons, p.s);
            p.c.clipped(rows_clip, |c| {
                let mut inner = Paint { c, text, icons, pal, s };
                for index in from..to {
                    let y = middle as f32 + (index as f32 - menu.index as f32) * b.line as f32 + offset;
                    if y < low as f32 || y + b.line as f32 > high as f32 {
                        continue;
                    }
                    let distance = (y - middle as f32) / b.line as f32;
                    let row = &menu.rows[index];
                    let colour = if index == menu.index && distance.abs() < 0.5 {
                        lit
                    } else {
                        mix(ground, if row.enabled { pal.text } else { pal.disabled }, menu_fade(distance, half))
                    };
                    row_text(&mut inner, &row.label, y.round() as i32, if distance.abs() < 1.5 { font } else { far }, colour);
                    if menu.groups.contains(&index) && y as i32 > low + 1 && !(-0.5..1.5).contains(&distance) {
                        rule(inner.c, y.round() as i32);
                    }
                }
            });
        }
    }
    if b.half.is_some() || b.hidden.0 > 0 || b.hidden.1 > 0 {
        let x = b.rect.x + b.rect.w / 2;
        mark(p, z, x, b.rows_top - z.px(8.0), -1, b.hidden.0);
        mark(p, z, x, rows_bottom + z.px(8.0), 1, b.hidden.1);
        rows_bottom += z.px(16.0);
    }
    let line = p.text.line_height(title);
    let mut y = rows_bottom + z.px(8.0);
    for text in &b.note_lines {
        p.text.draw(p.c, text, b.rect.x + z.px(20.0), y, title, pal.muted);
        y += line;
    }
}

/// « More rows this way »: a small triangle and the number of rows hidden there.
fn mark(p: &mut Paint, z: &Sizes, x: i32, y: i32, direction: i32, hidden: usize) {
    if hidden == 0 {
        return;
    }
    let pal = p.pal;
    let (half, tall) = (z.px(7.0), z.px(5.0));
    if z.modern {
        // a thin chevron, as the lists of this style have
        let (cx, cy, wide, tip) = (x as f32, y as f32, half as f32 * 0.7, half as f32 * 0.35 * direction as f32);
        p.c.line((cx - wide, cy - tip), (cx, cy + tip), 1.6 * z.s.0 * z.wall, pal.muted);
        p.c.line((cx, cy + tip), (cx + wide, cy - tip), 1.6 * z.s.0 * z.wall, pal.muted);
    }
    for row in if z.modern { 0..0 } else { 0..2 * tall + 1 } {
        let share = row as f32 / (2 * tall) as f32;
        let w = (2.0 * half as f32 * share).round() as i32;
        let yy = if direction < 0 { y - tall + row } else { y + tall - row };
        p.c.fill(Rect::new(x - w / 2, yy, w.max(1), 1), pal.gold);
    }
    let small = if z.modern { Style::ui(11.0 * z.s.0 * z.wall) } else { z.ui(8.0) };
    let h = p.text.line_height(small);
    p.text.draw(p.c, &hidden.to_string(), x + half + z.px(6.0), y - h / 2, small, pal.muted);
}

/// « Played today », « yesterday », « N days ago » or « never ».
fn played_text(ui: &Ui, stamp: Option<f64>) -> String {
    let Some(stamp) = stamp.filter(|stamp| *stamp > 0.0) else { return ui.tr("front_end_never_played") };
    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |since| since.as_secs_f64());
    let days = ((now - stamp) / 86400.0).floor() as i64;
    match days {
        ..=0 => ui.tr("front_end_played_today"),
        1 => ui.tr("front_end_played_yesterday"),
        _ => ui.strings.f("front_end_played_days", &[("days", days.into())]),
    }
}

/// The hints of the details line: the keys, or the pad's buttons when a gamepad is there.
fn hints(ui: &Ui) -> Vec<(Vec<String>, &'static str)> {
    let wall = &ui.wall;
    let screen = if wall.fullscreen { "front_end_windowed" } else { "front_end_fullscreen" };
    let key = |name: &str| ui.tr(name);
    let one = |glyph: &str| vec![glyph.to_string()];
    let play = match wall.focused() {
        Some(game) if game.key == ADD => "other_add_go",
        Some(game) if is_other(game) && game.status == "missing" => "other_find_hint",
        Some(game) if is_other(game) => "other_start",
        _ => "play",
    };
    if wall.on_magnifier() {
        // no game is chosen: what opens the search, and what leaves
        return if wall.pad { vec![(one("A"), "front_end_search"), (one("B"), "front_end_back"), (one("X"), screen),
                                  (vec!["X".into(), CHORD.into(), "Y".into()], "front_end_consoles"),
                                  (vec!["L3".into(), CHORD.into(), "R3".into()], "front_end_hint_quit")] }
               else { vec![(vec![key("front_end_key_enter")], "front_end_search"), (vec![key("front_end_key_escape")], "front_end_back"), (one("F11"), screen)] };
    }
    match (wall.editing, wall.pad) {
        (true, true) => vec![(one("A"), "front_end_kb_type"), (one("B"), "front_end_cancel"), (one("X"), "front_end_kb_delete"),
                             (one("Y"), "front_end_key_space"), (one("MENU"), "front_end_kb_done")],
        (true, false) => vec![(vec![key("front_end_key_enter")], "front_end_kb_done"), (vec![key("front_end_key_escape")], "front_end_cancel")],
        (false, true) => vec![(one("A"), play), (one("B"), "front_end_back"), (one("X"), screen), (one("Y"), "front_end_actions"),
                              (one("VIEW"), "front_end_search"), (vec!["X".into(), CHORD.into(), "Y".into()], "front_end_consoles"),
                              (vec!["L2".into(), "R2".into()], "front_end_density"),
                              (vec!["L3".into(), CHORD.into(), "R3".into()], "front_end_hint_quit")],
        (false, false) => vec![(vec![key("front_end_key_enter")], play), (vec![key("front_end_key_escape")], "front_end_back"),
                               (one("F11"), screen), (vec![key("front_end_key_space")], "front_end_actions"),
                               (one("Ctrl+F"), "front_end_search"), (vec!["-".into(), "+".into()], "front_end_density")],
    }
}

fn paint_details(ui: &Ui, l: &WallLayout, z: &Sizes, p: &mut Paint) {
    let pal = p.pal;
    let wall = &ui.wall;
    let d = l.details;
    p.c.fill(d, if z.modern { ground(&pal, true) } else { pal.header });
    if z.modern {
        modern::paint_foot_edge(p, d, l.work.as_ref().map(|(row, _)| *row));
    } else {
        p.c.fill(Rect::new(d.x, d.y, d.w, 1), pal.subtle_border);
    }
    let middle = d.y + d.h / 2;
    let (hint, title_style, facts_style) = z.details();
    let hint_line = p.text.line_height(hint);
    let apart = if z.modern { z.cx(if z.tight { 11.0 } else { 16.0 }) } else { z.cx(13.0) };
    // right to left, the hints; those that do not fit beside the title's least room are left out, the leftmost first
    let least = d.x + z.cx(16.0) + z.cx(180.0);
    let mut x = d.right() - z.cx(14.0);
    let mut said = hints(ui);
    let needs = |p: &mut Paint, glyphs: &[String], key: &str| {
        let mut need = p.text.width(&ui.tr(key), hint) + z.cx(6.0) + apart;
        for glyph in glyphs {
            need += if glyph == CHORD { p.text.width("+", hint) + z.cx(3.0) } else { pill_size(p, z, glyph).0 + z.cx(3.0) };
        }
        need
    };
    if z.modern {
        // « Moderne »: short of room the least useful go first (the covers a row, the consoles, the search…); what starts a game and what goes back
        // are the last to go (today's style leaves out the leftmost first, which is the one that starts a game)
        const FIRST_TO_GO: [&str; 7] = ["front_end_density", "front_end_consoles", "front_end_search", "front_end_windowed", "front_end_fullscreen", "front_end_hint_quit",
                                       "front_end_actions"];
        let mut wide: i32 = said.iter().map(|(glyphs, key)| needs(p, glyphs, key)).sum();
        for gone in FIRST_TO_GO {
            if x - wide >= least {
                break;
            }
            if let Some(at) = said.iter().position(|(_, key)| *key == gone).filter(|at| *at >= 2) {
                wide -= needs(p, &said[at].0, said[at].1);
                said.remove(at);
            }
        }
    }
    for (glyphs, key) in said.into_iter().rev() {
        let label = ui.tr(key);
        let need = needs(p, &glyphs, key);
        if x - need < least {
            break;
        }
        x -= p.text.width(&label, hint);
        p.text.draw(p.c, &label, x, middle - hint_line / 2, hint, pal.muted);
        x -= z.cx(6.0);
        for glyph in glyphs.iter().rev() {
            if glyph == CHORD {
                let plus = p.text.width("+", hint);
                p.text.draw(p.c, "+", x - plus, middle - hint_line / 2, hint, pal.muted);
                x -= plus + z.cx(3.0);
                continue;
            }
            let size = pill_size(p, z, glyph).0;
            let face = PAD_FACES.iter().find(|(name, _)| name == glyph).map(|(_, face)| *face);
            pill(p, z, x - size, middle, glyph, face);
            x -= size + z.cx(3.0);
        }
        x -= apart;
    }
    let Some(game) = wall.focused() else { return };
    let order = ui.tr(&format!("front_end_order_{}", wall.memory.order));
    let mut facts = vec![ui.systems.get(&game.system).map_or(String::new(), |system| system.name.clone())];
    facts.extend(wall.facts.get(&game.key).cloned().unwrap_or_default());
    facts.push(played_text(ui, wall.memory.played.get(&crate::wall::played_key(game)).copied()));
    let lit = game.stars() as usize;
    if lit > 0 {
        facts.push(format!("{}{}", "★".repeat(lit), "☆".repeat(3 - lit.min(3))));
    }
    if is_other(game) {
        // a program of the player's own: its file, whole when it is gone
        let file = if game.status == "missing" { game.executable.clone() } else { wall.other.files.get(&game.key).cloned().unwrap_or_default() };
        facts.insert(0, file);
        if game.key == ADD {
            facts = vec![ui.tr("other_add_note")];
        }
    }
    if game.status == "missing" {
        facts.insert(0, ui.tr(if is_other(game) { "other_missing" } else { "game_missing" }));
    }
    if game.status == "fallback" {
        facts.push(ui.tr("front_end_fallback"));
    } else if game.status == "chip" {
        facts.push(ui.tr("front_end_chip"));
    }
    if game.key != ADD {
        facts.push(ui.strings.f("front_end_sorted", &[("order", order.into())]));
    }
    if let Some((done, total, _)) = wall.searching {
        let mut text = ui.strings.f("front_end_searching", &[("done", done.into()), ("total", total.into())]);
        if !wall.search_queue.is_empty() {
            text += &format!(" · {}", ui.strings.f("front_end_search_waiting", &[("count", wall.search_queue.len().into())]));
        }
        facts.insert(0, text);
    } else if let Some((_, total, found)) = wall.search_result {
        facts.insert(0, ui.strings.f("front_end_search_done", &[("found", found.into()), ("total", total.into())]));
    }
    if wall.searching.is_some() || wall.search_result.is_some() {
        if let Some(time) = &wall.limit {
            facts.insert(1, ui.strings.f("front_end_search_later", &[("time", time.as_str().into())]));
        }
    }
    if !wall.selected.is_empty() {
        facts.insert(0, ui.strings.f("front_end_selected", &[("count", wall.selected.len().into())]));
    }
    facts.retain(|fact| !fact.is_empty());
    let left = d.x + z.cx(16.0);
    let room = (x - left - z.cx(20.0)).max(z.cx(40.0));
    let title = p.text.elide(&game.title, room, title_style);
    let title_line = p.text.line_height(title_style);
    p.text.draw(p.c, &title, left, middle - z.cx(8.0) - title_line / 2, title_style, pal.text);
    let facts = p.text.elide(&facts.join("  ·  "), room, facts_style);
    let facts_line = p.text.line_height(facts_style);
    p.text.draw(p.c, &facts, left, middle + z.cx(10.0) - facts_line / 2, facts_style, pal.muted);
}

/// The hint of a tool of the strip.
pub fn tool_tip(ui: &Ui, tool: Tool, columns: usize) -> String {
    match tool {
        Tool::Badge => ui.strings.f("queue_pill", &[("count", ui.wall.badge.0.into())]),
        Tool::Favorites => ui.tr("front_end_tip_favorites"),
        Tool::Search => ui.tr("front_end_tip_search"),
        Tool::Fewer => ui.tr("front_end_fewer_covers"),
        Tool::More => ui.tr("front_end_more_covers"),
        Tool::Count => ui.strings.f("front_end_per_row", &[("count", columns.into())]),
        Tool::Status => ui.tr("front_end_scanning"),
        Tool::Screen => ui.tr(if ui.wall.fullscreen { "front_end_tv_leave" } else { "front_end_tv" }),
        // the pad's button, as the other half of the switch says its own (« Moderne »)
        Tool::Close if ui.modern() => format!("{}\n{}", ui.tr("front_end_close"), ui.strings.f("pad_tip", &[("buttons", "B".into())])),
        Tool::Close => ui.tr("front_end_close"),
        Tool::WorkStop => ui.tr("knowledge_cancel"),
        Tool::WorkPhone => format!("{}\n{}", ui.strip.shown().map(|item| item.text.clone()).unwrap_or_default(), ui.tr("phone_work_tip")),
        Tool::ScanStop => ui.tr(if ui.games.scan.as_ref().is_some_and(|scan| scan.on) { "stop" } else { "close" }),
        Tool::Scan => match ui.wall.shown_machines().as_deref() {
            Some([id]) => {
                let name = ui.systems.get(id).map_or(id.clone(), |system| system.label.clone());
                format!("{}\n{}", ui.strings.f("scan_system", &[("system", name.into())]), ui.tr("tip_scan_system"))
            }
            _ => format!("{}\n{}", ui.tr("scan_games"), ui.tr("tip_scan_games")),
        },
    }
}

#[cfg(test)]
mod menu_tests {
    use super::*;
    use crate::wall::{MenuRow, WAct, WallMenu};

    fn menu(count: usize, index: usize, plain: bool) -> WallMenu {
        let rows = (0..count).map(|number| MenuRow { label: format!("Action number {number}"), enabled: true, act: WAct::Nothing, note: None }).collect();
        WallMenu::new("Alex Kidd in Miracle World".into(), rows, index, plain)
    }

    fn laid(plain: bool, count: usize, index: usize, height: i32) -> MenuBox {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let ui = Ui::new();
        let z = Sizes::new(&ui, Scale(1.0));
        menu_layout(&mut text, &z, &menu(count, index, plain), Rect::new(0, 0, 900, height))
    }

    #[test]
    fn the_cross_is_about_the_size_of_the_lb_badge_and_answers_up_to_the_corner() {
        // Arthur, 14 Dec 2026: « beaucoup trop grosse »
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let mut ui = Ui::new();
        ui.wall.open = true;
        for scale in [1.0, 1.25, 1.5, 2.0] {
            let (s, z) = (Scale(scale), Sizes::new(&ui, Scale(scale)));
            let l = layout(&ui, &mut text, s, Rect::new(0, 0, s.px(1120.0), s.px(900.0)));
            let badge = z.cx(20.0) - z.cx(20.0) % 2;
            assert!(l.cross.h >= badge && l.cross.h <= badge + z.cx(3.0), "{:?} for a badge {badge} high", l.cross);
            assert_eq!(l.cross.centre().1, l.strip.y + l.strip.h / 2 - z.cx(1.0), "on the badge's line");
            for (x, y) in [(0, 0), l.cross.centre(), (l.cross.x, l.strip.bottom() - 1), (l.cross.right() + 2, l.cross.y - 4)] {
                assert!(matches!(hit(&ui, &l, x, y), Some(WHit::Tool(Tool::Close))), "({x}, {y}) at {scale}");
            }
        }
    }

    #[test]
    fn the_wheel_centres_the_chosen_row_and_the_whole_list_shows_every_row() {
        // Options › Front-end actions menu: « Wheel » and « Whole list » looked the same (9 Dec 2026).
        // A room that holds the nine rows plainly:
        let list = laid(true, 9, 4, 700);
        assert_eq!((list.visible, list.half, list.hidden), (9, None, (0, 0)), "every row at once, nothing hidden, no wheel");
        let wheel = laid(false, 9, 4, 700);
        assert!(wheel.half.is_some() && wheel.visible % 2 == 1, "the wheel has a centre row: {:?} of {}", wheel.half, wheel.visible);
        assert_eq!(wheel.half, Some(wheel.visible / 2));
        assert_eq!(wheel.first, 4 - (wheel.visible / 2) as i32, "the chosen row is the middle one");
    }

    #[test]
    fn a_menu_too_tall_for_the_window_scrolls_in_both_styles_and_says_how_many_rows_are_out_of_sight() {
        let list = laid(true, 30, 0, 420);
        assert!(list.visible < 30 && list.hidden.0 == 0 && list.hidden.1 == 30 - list.visible, "{:?}", (list.visible, list.hidden));
        let wheel = laid(false, 30, 15, 420);
        assert!(wheel.hidden.0 > 0 && wheel.hidden.1 > 0, "the wheel has rows each side: {:?}", wheel.hidden);
    }

    #[test]
    fn the_style_follows_options_when_they_are_saved() {
        let mut ui = Ui::new();
        ui.options.set_text("front_end_menu", "list".into());
        ui.follow_options();
        assert!(ui.wall.list_menu, "Whole list");
        ui.options.set_text("front_end_menu", "wheel".into());
        ui.follow_options();
        assert!(!ui.wall.list_menu, "Wheel");
    }
}

#[cfg(test)]
mod hint_tests {
    use super::{hints, CHORD};
    use crate::app::Ui;

    #[test]
    fn the_pads_line_names_l3_and_r3_to_quit_and_the_keyboards_does_not() {
        // Arthur, 16 December 2026: L3 + R3 asks to quit in the front-end too, and its line at the bottom says so
        let mut ui = Ui::default_for_tests();
        ui.wall.pad = true;
        let quit = (vec!["L3".to_string(), CHORD.to_string(), "R3".to_string()], "front_end_hint_quit");
        assert!(hints(&ui).contains(&quit));
        ui.wall.pad = false;
        assert!(!hints(&ui).iter().any(|(_, key)| *key == "front_end_hint_quit"), "no pad: the keys' line");
    }
}
