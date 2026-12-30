//! The front-end (front_end.py, front_end_view.py): the compiled games as a wall of box art, one console at a time, in place of
//! the queue or Compiled Games, or full screen. The same games as Compiled Games (`Games::list`), never a second list.
//!
//! This file holds what the wall is: its shelves (the search and the favourites over every console, then each console that
//! has games), their order, the grid's geometry and its moves, the search's on-screen keyboard, the actions menu's rows and
//! their measures, and the covers kept in memory. wall_draw.rs lays it out and draws it; wall_app.rs does what the keys, the
//! pointer, the gamepad and the services' answers ask. Every picture is a function of the state and the clock: the strip's
//! band and the menu's wheel ease to rest with `Glide`, which needs no timer of its own.

use crate::games::Game;
use crate::gfx::Image;
use std::collections::{HashMap, HashSet, VecDeque};
use std::time::{Duration, Instant};

pub const FAVORITES: &str = "favorites";
pub const SEARCH: &str = "search";
/// Every console's games, and the games played with a light gun: shelves over every console, after the favourites.
pub const ALL: &str = "all";
pub const SHOOT: &str = "shoot";
/// The player's own programs (other.rs), beside the favourites, and the tile that adds one, always the last of that shelf.
pub const OTHER: &str = "other";
pub const ADD: &str = "other:add";
/// The prefix of a family's shelf (`family/arcade`): the games of every machine of that family.
pub const FAMILY: &str = "family/";

/// A machine's own shelf (its id is the machine's), not the favourites, the search, every machine, the light guns or a family.
pub fn is_machine(id: &str) -> bool {
    ![FAVORITES, SEARCH, ALL, SHOOT, OTHER].contains(&id) && !id.starts_with(FAMILY)
}
pub const ORDERS: [&str; 3] = ["last_played", "title", "converted"];
pub const DEFAULT_ASPECT: f32 = 0.72;
const ASPECT_RANGE: (f32, f32) = (0.62, 1.45);
/// Text and margins in the window, and full screen (read from the sofa).
pub const SCALE_TV: f32 = 1.6;
pub const MIN_COLUMNS: usize = 4;
pub const MAX_COLUMNS: usize = 12;
/// The chosen cover grows a little, around the middle of its bottom edge.
pub const FOCUS_GROWTH: f32 = 1.08;
/// The covers kept scaled in memory, by their size in bytes (two pictures each: their slot's and the chosen one's). A fixed
/// bound of the window's memory, apart from the box-art cache of Options › Disk space, which bounds the files on disk
/// (cover_cache.rs, box_art_cache.py).
const MEMORY_BYTES: usize = 96 << 20;
/// The Refresh picture goes round once in this long; a quiet refresh turns it only when it lasts longer than TURNS_AFTER: most are over at once.
pub const TURN: Duration = Duration::from_millis(1200);
pub const TURNS_AFTER: Duration = Duration::from_millis(300);
pub const MENU_SLOTS: usize = 7;
pub const MAX_QUERY: usize = 40;
/// The search's keyboard (gamepad, mouse): letters in order, digits, then space (two cells), delete and done.
pub const KEYBOARD: [[&str; 10]; 4] = [
    ["A", "B", "C", "D", "E", "F", "G", "H", "I", "J"],
    ["K", "L", "M", "N", "O", "P", "Q", "R", "S", "T"],
    ["U", "V", "W", "X", "Y", "Z", "0", "1", "2", "3"],
    ["4", "5", "6", "7", "8", "9", "space", "space", "delete", "done"],
];

/// How the front-end names a game in what it remembers: its console and ROM identity (a game moved keeps its date).
pub fn played_key(game: &Game) -> String {
    format!("{}:{}", game.system, game.identity)
}

/// A program of the player's own (or the tile that adds one), not a game of Compiled Games.
pub fn is_other(game: &Game) -> bool {
    game.system == OTHER
}

/// Whose icon stands for a game without a cover: its machine's, a program's own.
pub fn stand_in_of(game: &Game) -> &str {
    if is_other(game) { &game.key } else { &game.system }
}

/// No case, no accents (the letters of the eight languages' Latin scripts), as the search compares a title and a query.
pub fn searchable(text: &str) -> String {
    let mut out = String::with_capacity(text.len());
    for c in text.chars().flat_map(char::to_lowercase) {
        let base = match c {
            'à' | 'á' | 'â' | 'ã' | 'ä' | 'å' | 'ā' | 'ă' | 'ą' => 'a',
            'ç' | 'ć' | 'č' => 'c',
            'è' | 'é' | 'ê' | 'ë' | 'ē' | 'ė' | 'ę' | 'ě' => 'e',
            'ì' | 'í' | 'î' | 'ï' | 'ī' | 'į' => 'i',
            'ñ' | 'ń' | 'ň' => 'n',
            'ò' | 'ó' | 'ô' | 'õ' | 'ö' | 'ō' | 'ő' | 'ø' => 'o',
            'ù' | 'ú' | 'û' | 'ü' | 'ū' | 'ů' | 'ű' | 'ų' => 'u',
            'ý' | 'ÿ' => 'y',
            'ś' | 'š' => 's',
            'ź' | 'ż' | 'ž' => 'z',
            'ł' => 'l',
            'ř' => 'r',
            'ť' => 't',
            'ď' => 'd',
            'й' => 'и',
            'ё' => 'е',
            other => other,
        };
        if !('\u{300}'..='\u{36f}').contains(&base) {
            out.push(base);
        }
    }
    out
}

/// The games whose title holds every word of `query`.
pub fn search<'a>(games: impl Iterator<Item = (usize, &'a Game)>, query: &str) -> Vec<usize> {
    let words: Vec<String> = searchable(query).split_whitespace().map(str::to_string).collect();
    if words.is_empty() {
        return Vec::new();
    }
    games.filter(|(_, game)| {
        let title = searchable(&game.title);
        words.iter().all(|word| title.contains(word.as_str()))
    }).map(|(index, _)| index).collect()
}

/// The strip as a band around the chosen entry: the indices drawn left and right of it, nearest first; each once. The first two
/// shelves, the magnifier and the favourites, stay side by side: the band never opens between them (Arthur, 18 December 2026: the
/// magnifier « toujours à gauche de l'onglet favori »).
pub fn carousel(count: usize, chosen: usize) -> (Vec<usize>, Vec<usize>) {
    if count == 0 {
        return (Vec::new(), Vec::new());
    }
    let others = count - 1;
    let mut right: Vec<usize> = (1..=others - others / 2).map(|step| (chosen + step) % count).collect();
    let mut left: Vec<usize> = (1..=others / 2).map(|step| (chosen + count - step % count) % count).collect();
    if count > 1 && right.last() == Some(&0) {
        left.extend(right.pop());
    }
    (left, right)
}

/// The keyboard's cell reached by a move: a key two cells wide is one stop, the edges wrap.
pub fn keyboard_move(row: usize, column: usize, dx: i32, dy: i32) -> (usize, usize) {
    let rows = KEYBOARD.len() as i32;
    let columns = KEYBOARD[0].len() as i32;
    if dy != 0 {
        return ((row as i32 + dy).rem_euclid(rows) as usize, column);
    }
    let key = KEYBOARD[row][column];
    let mut column = column as i32;
    for _ in 0..columns {
        column = (column + dx).rem_euclid(columns);
        if KEYBOARD[row][column as usize] != key {
            break;
        }
    }
    (row, column as usize)
}

/// `query` after one key: a character, « space » or « delete ».
pub fn type_key(query: &str, key: &str) -> String {
    if key == "delete" {
        let mut query = query.to_string();
        query.pop();
        return query;
    }
    let key = if key == "space" { " " } else { key };
    let mut chars = key.chars();
    let (Some(c), None) = (chars.next(), chars.next()) else { return query.to_string() };
    if c.is_control() || query.chars().count() >= MAX_QUERY || c == ' ' && query.trim().is_empty() {
        return query.to_string();
    }
    format!("{query}{}", c.to_lowercase())
}

/// The shape of a console's slots from its covers' width / height: their median, kept between a tall box and a wide one.
pub fn cell_aspect(ratios: &[f32]) -> f32 {
    let mut ratios: Vec<f32> = ratios.iter().copied().filter(|ratio| ratio.is_finite() && *ratio > 0.0).collect();
    if ratios.is_empty() {
        return DEFAULT_ASPECT;
    }
    ratios.sort_by(f32::total_cmp);
    let middle = ratios.len() / 2;
    let median = if ratios.len() % 2 == 1 { ratios[middle] } else { (ratios[middle - 1] + ratios[middle]) / 2.0 };
    median.clamp(ASPECT_RANGE.0, ASPECT_RANGE.1)
}

/// `size` scaled to fit inside `bound` without distortion; never zero.
pub fn fit(size: (i32, i32), bound: (i32, i32)) -> (i32, i32) {
    if size.0 <= 0 || size.1 <= 0 {
        return bound;
    }
    let scale = (bound.0 as f32 / size.0 as f32).min(bound.1 as f32 / size.1 as f32);
    (((size.0 as f32 * scale).round() as i32).max(1), ((size.1 as f32 * scale).round() as i32).max(1))
}

/// The wall's geometry (front_end.Grid): its columns, a cover's and a tile's size, the gaps and the room above the first row.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Grid {
    pub columns: usize,
    pub cover_w: i32,
    pub cover_h: i32,
    pub tile_w: i32,
    pub tile_h: i32,
    pub gap: i32,
    pub margin: i32,
    pub title_lines: usize,
    pub top: i32,
}

impl Grid {
    pub fn rows(&self, count: usize) -> usize {
        count.div_ceil(self.columns.max(1))
    }
    pub fn height(&self, count: usize) -> i32 {
        self.top + self.margin + self.rows(count) as i32 * self.tile_h
    }
    /// A tile's top-left corner in the scrolled wall.
    pub fn origin(&self, index: usize) -> (i32, i32) {
        let (row, column) = (index / self.columns.max(1), index % self.columns.max(1));
        (self.margin + column as i32 * self.tile_w, self.top + row as i32 * self.tile_h)
    }
    /// The tiles whose row shows between `top` and `top + height`, a row more on each side.
    pub fn visible(&self, top: i32, height: i32, count: usize) -> std::ops::Range<usize> {
        if count == 0 || self.tile_h <= 0 {
            return 0..0;
        }
        let first = ((top - self.top).div_euclid(self.tile_h) - 1).max(0) as usize;
        let last = (((top + height - self.top).div_euclid(self.tile_h) + 2).max(0) as usize).min(self.rows(count));
        (first * self.columns).min(count)..(last * self.columns).min(count)
    }
    pub fn at(&self, x: i32, y: i32, count: usize) -> Option<usize> {
        if x < self.margin || y < self.top || self.tile_w <= 0 || self.tile_h <= 0 {
            return None;
        }
        let column = ((x - self.margin) / self.tile_w) as usize;
        let row = ((y - self.top) / self.tile_h) as usize;
        let index = row * self.columns + column;
        (column < self.columns && index < count).then_some(index)
    }
}

/// Covers per row before the player chooses: slots about 150 px wide for a tall box at scale 1.
pub fn auto_columns(width: i32, aspect: f32, scale: f32) -> usize {
    let gap = (22.0 * scale).round();
    let margin = (16.0 * scale).round();
    let target = (250.0 * scale).min((140.0 * scale).max(208.0 * scale * aspect));
    let usable = (width as f32 - 2.0 * margin).max(1.0);
    (((usable + gap) / (target + gap)).floor() as usize).clamp(MIN_COLUMNS, MAX_COLUMNS)
}

/// The wall for a view `width` px wide: `columns` slots of the console's `aspect` per row, stretched to the width; two lines
/// of title under wide covers, one under narrower ones, none under the narrowest (the details line names the chosen game).
pub fn grid(width: i32, aspect: f32, scale: f32, line: i32, columns: Option<usize>) -> Grid {
    let columns = columns.unwrap_or_else(|| auto_columns(width, aspect, scale)).clamp(MIN_COLUMNS, MAX_COLUMNS);
    let gap = 6.max((22.0 * scale * (6.0 / columns as f32).min(1.0)).round() as i32);
    let margin = (16.0 * scale).round() as i32;
    let usable = (width - 2 * margin).max(1);
    let tile_w = (usable / columns as i32).max(1);
    let cover_w = (tile_w - gap).max(16);
    let cover_h = ((cover_w as f32 / aspect).round() as i32).max(16);
    let title_lines = if cover_w as f32 >= 110.0 * scale { 2 } else if cover_w as f32 >= 70.0 * scale { 1 } else { 0 };
    let tile_h = cover_h + if title_lines > 0 { (10.0 * scale).round() as i32 + title_lines as i32 * line } else { 0 } + gap;
    let top = margin + (cover_h as f32 * (FOCUS_GROWTH - 1.0)).ceil() as i32 + (8.0 * scale).round() as i32;
    Grid { columns, cover_w, cover_h, tile_w, tile_h, gap, margin, title_lines, top }
}

/// The tile reached by one step: left and right go on to the row before or after, up and down keep the column.
pub fn step(index: usize, count: usize, columns: usize, dx: i32, dy: i32) -> usize {
    if count == 0 {
        return 0;
    }
    let index = index.min(count - 1) as i64;
    let (count, columns) = (count as i64, columns.max(1) as i64);
    if dx != 0 {
        return (index + dx as i64).clamp(0, count - 1) as usize;
    }
    if dy != 0 {
        let target = index + dy as i64 * columns;
        if target < 0 {
            return index as usize;
        }
        if target >= count {
            return if index / columns < (count - 1) / columns { (count - 1) as usize } else { index as usize };
        }
        return target as usize;
    }
    index as usize
}

/// How a plain menu's rows use `room` px: (font choice, line, rows shown). The spacing shrinks first, then the text.
pub fn menu_rows(count: usize, room: i32, texts: &[i32], pad: i32, least_pad: i32) -> (usize, i32, usize) {
    let (count, room) = (count.max(1), room.max(0));
    for (choice, text) in texts.iter().enumerate() {
        let line = (text + pad).min(room / count as i32);
        if line >= text + least_pad {
            return (choice, line, count);
        }
    }
    let line = texts[texts.len() - 1] + least_pad;
    (texts.len() - 1, line, count.min((room / line.max(1)) as usize).max(1))
}

/// The first row of a scrolled menu: the chosen row stays in view with `context` rows around it, moving no more than needed.
pub fn menu_window(count: usize, visible: usize, index: usize, first: usize, context: usize) -> usize {
    if visible >= count {
        return 0;
    }
    let context = context.min(visible.saturating_sub(1) / 2) as i64;
    let (index, visible, count) = (index as i64, visible as i64, count as i64);
    let first = (first as i64).min(index - context).max(index + context + 1 - visible);
    first.clamp(0, count - visible) as usize
}

/// A centred menu's slots: odd, no more than the room holds, than MENU_SLOTS or than 2 * count - 1.
pub fn menu_slots(count: usize, room: i32, line: i32) -> usize {
    let slots = ((room.max(0) / line.max(1)) as usize).min(2 * count.max(1) - 1).min(MENU_SLOTS).max(1);
    if slots % 2 == 1 { slots } else { slots - 1 }
}

/// How much of a row shows at `distance` rows from the centre of a wheel with `half` rows each side.
pub fn menu_fade(distance: f32, half: usize) -> f32 {
    if half == 0 {
        return 1.0;
    }
    let reach = (distance.abs() / (half as f32 + 0.5)).min(1.0);
    1.0 - 0.68 * reach * reach
}

/// A distance that eases to nothing (×0.55 every 16 ms): the strip's band and the menu's wheel slide under their centre.
#[derive(Clone, Copy, Debug, Default)]
pub struct Glide {
    from: f32,
    since: Option<Instant>,
    /// Held there by the pointer (the strip dragged): it glides from this place once let go.
    held: Option<f32>,
}

impl Glide {
    pub fn start(&mut self, distance: f32, now: Instant) {
        self.from = distance + self.offset(now);
        self.since = Some(now);
    }
    pub fn hold(&mut self, at: f32) {
        (self.held, self.since) = (Some(at), None);
    }
    pub fn let_go(&mut self, now: Instant) {
        if let Some(at) = self.held.take() {
            self.start(at, now);
        }
    }
    pub fn offset(&self, now: Instant) -> f32 {
        if let Some(at) = self.held {
            return at;
        }
        let Some(since) = self.since else { return 0.0 };
        let steps = (now.saturating_duration_since(since).as_secs_f32() / 0.016).floor();
        let value = self.from * 0.55f32.powf(steps);
        if value.abs() < 1.5 { 0.0 } else { value }
    }
    pub fn moving(&self, now: Instant) -> bool {
        self.held.is_none() && self.offset(now) != 0.0
    }
}

/// What the front-end keeps between two sessions (front_end.Memory, its file the converter's).
#[derive(Default, Debug)]
pub struct Memory {
    pub console: String,
    pub order: String,
    pub columns: HashMap<String, usize>,
    pub played: HashMap<String, f64>,
}

/// An entry of the strip: the search, the favourites, « Other » or a console, with its games (indices in `FrontEnd::list`).
#[derive(Clone, Debug)]
pub struct Shelf {
    pub id: String,
    pub name: String,
    pub games: Vec<usize>,
}

impl Shelf {
    /// How many games it says it has: not the tile that adds a program.
    pub fn count(&self) -> usize {
        self.games.len() - usize::from(self.id == OTHER && !self.games.is_empty())
    }
}

/// What a row of the actions menu does.
#[derive(Clone, Debug, PartialEq)]
pub enum WAct {
    Play,
    ChooseCovers(Vec<String>),
    Refresh(Vec<String>),
    Find(Vec<String>),
    FindTitle(String),
    /// « Rename » (games_app.ask_rename).
    Rename(String),
    FindTyped(String),
    FindMissing,
    Apply(Vec<String>),
    ApplyShelf,
    ApplyGo(Vec<String>),
    Undo(String),
    Favorite(Vec<String>, bool),
    /// The Multiplayer window on the host's page, with this game.
    Host(String),
    /// The Multiplayer page, with the game to host when its console has multiplayer.
    Multiplayer(Option<String>),
    OpenSearch,
    NextOrder,
    Tv,
    OpenFolder(String),
    Custom(String),
    CustomReset(String),
    CustomResetGo(String),
    Reconvert(Vec<String>),
    RemoveCover(Vec<String>),
    Delete(Vec<String>),
    DeleteGo,
    SelectNone,
    Leave,
    LeaveGo,
    Quit,
    QuitGo,
    Shelf(usize),
    Other(crate::other::OAct),
    Nothing,
}

#[derive(Clone, Debug)]
pub struct MenuRow {
    pub label: String,
    pub enabled: bool,
    pub act: WAct,
    /// The short note shown under the menu while this row is chosen.
    pub note: Option<String>,
}

/// The actions menu, a question (« Leave the front-end? ») or the consoles' menu, over the wall.
#[derive(Clone, Debug)]
pub struct WallMenu {
    pub heading: String,
    pub rows: Vec<MenuRow>,
    pub index: usize,
    pub first: usize,
    /// A question or the consoles: always a plain list; the actions turn like a wheel unless Options chose the whole list.
    pub plain: bool,
    pub consoles: bool,
    pub glide: Glide,
    pub visible: usize,
    pub line: i32,
    /// The rows that begin a group, the first one left out: a thin line above each.
    pub groups: Vec<usize>,
}

impl WallMenu {
    /// A menu of groups of rows, in their order: the most used first, deletion and leaving last.
    pub fn grouped(heading: String, groups: Vec<Vec<MenuRow>>, index: usize, plain: bool) -> WallMenu {
        let (mut rows, mut starts) = (Vec::new(), Vec::new());
        for group in groups.into_iter().filter(|group| !group.is_empty()) {
            if !rows.is_empty() {
                starts.push(rows.len());
            }
            rows.extend(group);
        }
        WallMenu { groups: starts, ..WallMenu::new(heading, rows, index, plain) }
    }

    pub fn new(heading: String, rows: Vec<MenuRow>, index: usize, plain: bool) -> WallMenu {
        WallMenu { heading, rows, index, first: 0, plain, consoles: false, glide: Glide::default(), visible: 1, line: 1, groups: Vec::new() }
    }

    /// Choose row `index`: the wheel slides to it (no further than just past its slots), a list just shows it.
    pub fn go(&mut self, index: usize, now: Instant) {
        let travel = index as i32 - self.index as i32;
        self.index = index;
        if travel != 0 && !self.plain {
            let reach = (self.visible / 2 + 1) as i32;
            self.glide.start((travel.clamp(-reach, reach) * self.line) as f32, now);
        }
    }

    /// The next enabled row that way, round from one end to the other.
    pub fn step(&mut self, step: i32, now: Instant) {
        let count = self.rows.len() as i32;
        if step == 0 || count == 0 {
            return;
        }
        let mut index = (self.index as i32 + step).rem_euclid(count);
        while !self.rows[index as usize].enabled && index != self.index as i32 {
            index = (index + step).rem_euclid(count);
        }
        self.go(index as usize, now);
    }

    /// Row `index`, or the nearest enabled one `direction` from it, else the other way.
    pub fn select(&mut self, index: i32, direction: i32, now: Instant) {
        let count = self.rows.len() as i32;
        let index = index.clamp(0, count - 1);
        let way = if direction == 0 { 1 } else { direction };
        for way in [way, -way] {
            let mut target = index;
            while (0..count).contains(&target) && !self.rows[target as usize].enabled {
                target += way;
            }
            if (0..count).contains(&target) {
                self.go(target as usize, now);
                return;
            }
        }
    }

    pub fn page(&mut self, direction: i32, now: Instant) {
        let step = if self.plain { self.visible.saturating_sub(1) } else { self.visible / 2 }.max(1) as i32;
        self.select(self.index as i32 + direction * step, direction, now);
    }
}

/// A cover read: its picture at its slot's size and at the chosen size, and its shape.
pub struct Cover {
    pub normal: Image,
    pub grown: Image,
    pub bound: (i32, i32),
}

/// The covers: where each game's picture is (None: it has none), its shape, and the scaled pictures kept, least used first out.
#[derive(Default)]
pub struct Covers {
    pub paths: HashMap<String, Option<String>>,
    /// Games whose box art the player removed: « Search the missing box art » leaves them.
    pub removed: HashSet<String>,
    pub ratios: HashMap<String, f32>,
    /// The picture that stands for a machine's games without a cover: its icon, else the cartridge. None: asked of the services.
    pub icons: HashMap<String, Option<String>>,
    pub images: HashMap<String, Cover>,
    used: VecDeque<String>,
    bytes: usize,
    /// Asked of the services and not answered yet.
    pub asked: HashSet<String>,
    /// Given to the decoder for this bound and not back yet.
    pub decoding: HashSet<String>,
    /// The PNG each game's cover was read from at the last opening (cover_cache.rs): read before the services say it anew.
    pub guesses: HashMap<String, String>,
    /// The PNG each picture kept was made from.
    pub sources: HashMap<String, String>,
    /// Games whose PNG could not be read once (removed from the box-art cache meanwhile): asked of the services again, once.
    pub lost: HashSet<String>,
}

/// What a machine's icon is kept under among the covers' pictures: no game's key (a file's path) starts so.
pub fn icon_key(system: &str) -> String {
    format!("machine:{system}")
}

impl Covers {
    pub fn keep(&mut self, key: String, cover: Cover) {
        self.drop_image(&key);
        self.bytes += (cover.normal.pixels.len() + cover.grown.pixels.len()) * 4;
        self.images.insert(key.clone(), cover);
        self.used.push_back(key);
        while self.bytes > MEMORY_BYTES {
            let Some(old) = self.used.pop_front() else { break };
            if let Some(cover) = self.images.remove(&old) {
                self.bytes -= (cover.normal.pixels.len() + cover.grown.pixels.len()) * 4;
                self.sources.remove(&old);
            }
        }
    }
    pub fn drop_image(&mut self, key: &str) {
        if let Some(cover) = self.images.remove(key) {
            self.bytes -= (cover.normal.pixels.len() + cover.grown.pixels.len()) * 4;
            self.used.retain(|used| used != key);
        }
        self.sources.remove(key);
    }
    /// A picture made for this size is kept.
    pub fn fresh(&self, key: &str, bound: (i32, i32)) -> bool {
        self.images.get(key).is_some_and(|cover| cover.bound == bound)
    }
    /// The PNG to read a game's cover from: the one the services gave, else the one of the last opening while they have not
    /// answered yet.
    pub fn source(&self, key: &str) -> Option<String> {
        match self.paths.get(key) {
            Some(path) => path.clone(),
            None => self.guesses.get(key).cloned(),
        }
    }
    /// How many covers of this size the memory holds.
    pub fn room(bound: (i32, i32)) -> usize {
        let grown = bound.0 as f32 * bound.1 as f32 * FOCUS_GROWTH * FOCUS_GROWTH;
        let each = ((bound.0 * bound.1).max(1) as f32 + grown) * 4.0;
        (MEMORY_BYTES as f32 / each) as usize
    }
    /// A game's picture made from this PNG: kept, and a later loss of its PNG is asked of the services again.
    pub fn loaded(&mut self, key: String, cover: Cover, path: String) {
        self.lost.remove(&key);
        self.keep(key.clone(), cover);
        self.sources.insert(key, path);
    }
    /// A game's PNG gave no picture. The last opening's guess: forgotten, the services will say. A PNG the services gave that is
    /// gone (their thumbnail removed by « Clear » or a smaller box-art cache): forgotten, once, and true: ask them again, they
    /// make it anew. Otherwise the game has no cover.
    pub fn unreadable(&mut self, key: &str, missing: bool) -> bool {
        if !self.paths.contains_key(key) {
            self.guesses.remove(key);
            return false;
        }
        if missing && self.lost.insert(key.to_string()) {
            self.paths.remove(key);
            self.asked.remove(key);
            return true;
        }
        self.paths.insert(key.to_string(), None);
        false
    }
    /// Forget a game's cover entirely (a new one was given, or « Refresh »): it is read again.
    pub fn forget(&mut self, key: &str) {
        self.drop_image(key);
        self.paths.remove(key);
        self.removed.remove(key);
        self.ratios.remove(key);
        self.asked.remove(key);
        self.decoding.remove(key);
        self.guesses.remove(key);
        self.lost.remove(key);
    }
    /// Everything read again (after a scan); the PNGs known so far are read first while the services answer.
    pub fn clear(&mut self) {
        let mut guesses = std::mem::take(&mut self.guesses);
        guesses.extend(self.paths.drain().filter_map(|(key, path)| path.map(|path| (key, path))));
        *self = Covers { guesses, ..Covers::default() };
    }
    /// The slots changed size: the pictures are made again at the new one, and the old ones stay drawn, scaled, until theirs
    /// come (no empty slot meanwhile).
    pub fn resized(&mut self) {
        self.decoding.clear();
    }
}

/// A search of box art waiting for the one that runs (front_end_actions.find_covers): what it is for, its games, a typed title.
#[derive(Clone, Debug, PartialEq)]
pub struct Search {
    pub identity: String,
    pub keys: Vec<String>,
    pub typed: String,
}

#[derive(Default)]
pub struct FrontEnd {
    pub open: bool,
    pub fullscreen: bool,
    /// Opened from Compiled Games: leaving goes back there.
    pub from_games: bool,
    pub loaded: bool,
    pub shelves: Vec<Shelf>,
    pub shelf: usize,
    /// What the wall can show, as the shelves were built: the compiled games (`Games::list`), the player's own programs, the tile that adds one.
    pub list: Vec<Game>,
    /// The player's own programs (other.rs): here only, never among the compiled games.
    pub other: crate::other::Programs,
    /// The games of the shelf shown, in their order (indices in `list`).
    pub games: Vec<usize>,
    pub focus: usize,
    pub selected: HashSet<String>,
    pub anchor: usize,
    pub query: String,
    /// The search box and its keyboard show, over the magnifier's shelf.
    pub editing: bool,
    /// On the magnifier's shelf, its tab is chosen, not one of the games found: A (Enter) opens the search box there.
    pub on_tab: bool,
    /// The shelf and the words the search box opened on: cancelling it brings both back.
    pub search_was: (String, String),
    /// The other shelf the search was opened from: B goes back there from what was found. None once the strip moved.
    pub search_from: Option<String>,
    pub kb: (usize, usize),
    pub return_shelf: String,
    pub scroll: i32,
    pub memory: Memory,
    pub list_menu: bool,
    pub online_cover: bool,
    pub menu: Option<WallMenu>,
    pub strip: Glide,
    pub covers: Covers,
    pub aspects: HashMap<String, f32>,
    pub refreshing: HashSet<String>,
    /// The services read the machine shown again by themselves (`games_refreshing`): since when, and when they were done.
    pub quiet_refresh: Option<(Instant, Option<Instant>)>,
    pub searching: Option<(usize, usize, usize)>,
    pub search_result: Option<(usize, usize, usize)>,
    pub search_queue: VecDeque<Search>,
    pub search_now: Option<Search>,
    pub search_keys: HashSet<String>,
    pub limit: Option<String>,
    pub facts: HashMap<String, Vec<String>>,
    pub pad: bool,
    pub pad_enabled: bool,
    /// The question last seen (wall_app::question_shown): a new one disarms the pad until it is at rest (`pad_rest`).
    pub pad_question: Option<String>,
    pub badge: (usize, Option<Instant>),
    /// The last layout's grid and the wall's height: the keys move and page with them.
    pub grid: Grid,
    pub view_h: i32,
    /// How many lines of what goes on were over the details line then.
    pub worked: usize,
    /// The layout changed what the focused tile's place is: scroll to it once laid out.
    pub see_after_layout: bool,
    /// Games given to the box-art window: their covers are read again once it closes.
    pub cover_watch: Vec<String>,
    /// The shelf shown was chosen with the memory and the collection both read: until then the memory's shelf is wanted.
    pub placed: bool,
    /// The view the covers were last asked for (shelf, first tile shown, games): asked again when it changes.
    pub asked_view: Option<(String, usize, usize)>,
    pub focused_window: bool,
    pub last_click: Option<(usize, Instant)>,
    /// « Quit Retro-Recomp? » answered yes: the window closes as its close button does.
    pub quit: bool,
    /// Keys the gamepad gave to a dialog of the window, handled with the keyboard's.
    pub pad_keys: Vec<winit::keyboard::NamedKey>,
}

impl FrontEnd {
    pub fn shelf_id(&self) -> &str {
        self.shelves.get(self.shelf).map_or("", |shelf| shelf.id.as_str())
    }

    /// The strip index of a shelf id; the favourites when it is not there.
    pub fn index_of(&self, id: &str) -> usize {
        self.shelves.iter().position(|shelf| shelf.id == id)
            .or_else(|| self.shelves.iter().position(|shelf| shelf.id == FAVORITES)).unwrap_or(0)
    }

    /// The shelf the front-end opens on: the one left last time, never « All machines » (too many games to open on: Arthur,
    /// 13 and 17 Dec 2026); none, the first time and after « All machines » (opening_index then takes the first machine).
    pub fn opening(last: &str) -> String {
        if last == ALL { String::new() } else { last.into() }
    }

    /// Where the front-end opens: the shelf left last time when it is there with games (never « All machines »), else the
    /// first machine with games (Arthur, 17 Dec 2026), else the favourites.
    pub fn opening_index(&self, id: &str) -> usize {
        self.shelves.iter().position(|shelf| shelf.id == id && id != ALL && id != SEARCH && shelf.count() > 0)
            .or_else(|| self.shelves.iter().position(|shelf| is_machine(&shelf.id)))
            .unwrap_or_else(|| self.index_of(FAVORITES))
    }

    /// The machines of the shelf shown, for a refresh limited to them (the services scan only their folders; the search: the
    /// machines of the games it found): None, every machine, on « All machines » only (Arthur, 17 Dec 2026: « All » is
    /// refreshed only when the player is on it and asks).
    pub fn shown_machines(&self) -> Option<Vec<String>> {
        let shelf = self.shelves.get(self.shelf)?;
        if shelf.id == ALL {
            return None;
        }
        if is_machine(&shelf.id) {
            return Some(vec![shelf.id.clone()]);
        }
        let mut machines: Vec<String> = shelf.games.iter().filter_map(|&index| self.list.get(index)).filter(|game| !is_other(game)).map(|game| game.system.clone()).collect();
        machines.sort();
        machines.dedup();
        Some(machines)
    }

    /// The strip's entries: the search (the magnifier, always there: Arthur, 18 December 2026), the favourites, every machine's games and the light-gun games over every
    /// machine, each family's games when the games span several (Arthur, 15 December 2026), then the machines with games, in
    /// `order` (by family, then by name; missing games left out, as front_end.shelves). `words`: the names of the favourites,
    /// the search, « All machines » and « Shoot ». Bundles are not shown here. `families`: each family in its order, with its name and its machines.
    pub fn build_shelves(&mut self, list: &[Game], order: &[String], names: &HashMap<String, String>, words: [&str; 4],
                         families: &[(String, String, Vec<String>)]) {
        let [favourites, searching, all, shoot] = words;
        let list = self.other.beside(list);
        let others: Vec<usize> = (0..list.len()).filter(|&index| is_other(&list[index])).collect();
        let programs = || others.iter().copied().filter(|&index| list[index].key != ADD);
        let mut consoles: Vec<Shelf> = Vec::new();
        for system in order {
            let games: Vec<usize> = list.iter().enumerate().filter(|(_, game)| &game.system == system && !game.is_bundle())
                .map(|(index, _)| index).collect();
            if !games.is_empty() {
                consoles.push(Shelf { id: system.clone(), name: names.get(system).cloned().unwrap_or_else(|| system.clone()), games });
            }
        }
        let shown: Vec<usize> = consoles.iter().flat_map(|shelf| shelf.games.iter().copied()).collect();
        let found = search(shown.iter().copied().chain(programs()).map(|index| (index, &list[index])), &self.query);
        let mut shelves = vec![Shelf { id: SEARCH.into(), name: searching.into(), games: found }];
        let favourite_games = shown.iter().copied().chain(programs()).filter(|&index| list[index].favorite).collect();
        shelves.push(Shelf { id: FAVORITES.into(), name: favourites.into(), games: favourite_games });
        shelves.push(Shelf { id: OTHER.into(), name: self.other.name.clone(), games: others });
        if !shown.is_empty() {
            let guns: Vec<usize> = shown.iter().copied().filter(|&index| list[index].gun).collect();
            shelves.push(Shelf { id: ALL.into(), name: all.into(), games: shown });
            if !guns.is_empty() {
                shelves.push(Shelf { id: SHOOT.into(), name: shoot.into(), games: guns });
            }
        }
        let mut by_family: Vec<Shelf> = Vec::new();
        for (family, name, machines) in families {
            let games: Vec<usize> = consoles.iter().filter(|shelf| machines.contains(&shelf.id)).flat_map(|shelf| shelf.games.iter().copied()).collect();
            if !games.is_empty() {
                by_family.push(Shelf { id: format!("{FAMILY}{family}"), name: name.clone(), games });
            }
        }
        if by_family.len() > 1 {
            shelves.extend(by_family);
        }
        shelves.extend(consoles);
        self.shelves = shelves;
        self.list = list;
    }

    /// The games of a shelf in the memory's order: the last played first, by title, or the newest export first.
    pub fn sorted(&self, games: &[usize]) -> Vec<usize> {
        let (mut games, list) = (games.to_vec(), &self.list);
        let title = |index: usize| (list[index].title.to_lowercase(), list[index].executable.clone());
        match self.memory.order.as_str() {
            "title" => games.sort_by_cached_key(|&index| title(index)),
            "converted" => games.sort_by_cached_key(|&index| (std::cmp::Reverse(list[index].modified), title(index))),
            _ => {
                let played = |index: usize| self.memory.played.get(&played_key(&list[index])).copied().unwrap_or(0.0);
                games.sort_by(|&a, &b| played(b).total_cmp(&played(a)).then_with(|| title(a).cmp(&title(b))));
            }
        }
        games.sort_by_key(|&index| list[index].key == ADD);     // always the last
        games
    }

    /// The magnifier's tab itself is chosen, its box closed: no game is, and A (Enter) opens the search. Always so with nothing found.
    pub fn on_magnifier(&self) -> bool {
        self.shelf_id() == SEARCH && !self.editing && (self.on_tab || self.games.is_empty())
    }

    pub fn focused(&self) -> Option<&Game> {
        self.games.get(self.focus).filter(|_| !self.on_magnifier()).and_then(|&index| self.list.get(index))
    }

    /// The games the menu acts on: the selection, else the focused game.
    pub fn chosen(&self) -> Vec<String> {
        if !self.selected.is_empty() {
            return self.games.iter().filter_map(|&index| self.list.get(index)).filter(|game| self.selected.contains(&game.key))
                .map(|game| game.key.clone()).collect();
        }
        self.focused().map(|game| vec![game.key.clone()]).unwrap_or_default()
    }

    /// The shelf's games whose saved cover was looked for and is not there.
    pub fn missing(&self) -> Vec<String> {
        self.games.iter().filter_map(|&index| self.list.get(index))
            .filter(|game| !is_other(game) && matches!(self.covers.paths.get(&game.key), Some(None)) && !self.covers.removed.contains(&game.key)).map(|game| game.key.clone()).collect()
    }

    pub fn game(&self, key: &str) -> Option<&Game> {
        self.list.iter().find(|game| game.key == key)
    }

    pub fn columns(&self) -> Option<usize> {
        self.memory.columns.get(self.shelf_id()).copied()
    }

    pub fn aspect(&self) -> f32 {
        self.aspects.get(self.shelf_id()).copied().unwrap_or(DEFAULT_ASPECT)
    }

    /// Once a dozen covers of the shelf are known, its slots take their shape (once per console; again for each search).
    pub fn settle_aspect(&mut self) -> bool {
        let shelf = self.shelf_id().to_string();
        if shelf.is_empty() || self.aspects.contains_key(&shelf) {
            return false;
        }
        let found: Vec<f32> = self.games.iter().filter_map(|&index| self.list.get(index))
            .filter_map(|game| self.covers.ratios.get(&game.key).copied()).collect();
        if found.is_empty() || found.len() < 12.min(self.games.len()) {
            return false;
        }
        self.aspects.insert(shelf, cell_aspect(&found));
        true
    }

    /// A quiet refresh of the machine shown began, or is over.
    pub fn refresh_told(&mut self, on: bool, now: Instant) {
        self.quiet_refresh = match self.quiet_refresh {
            // one after another: the picture goes on turning
            Some((since, over)) if on && (over.is_none() || self.refresh_turn(now).is_some()) => Some((since, None)),
            _ if on => Some((now, None)),
            known => known.map(|(since, over)| (since, over.or(Some(now)))),
        };
    }

    /// How far the Refresh picture is in its turn for a quiet refresh; the turn begun when it is over goes to its end.
    pub fn refresh_turn(&self, now: Instant) -> Option<f32> {
        let (since, over) = self.quiet_refresh?;
        let turns = |at: Instant| at.checked_duration_since(since + TURNS_AFTER).map(|gone| gone.as_secs_f32() / TURN.as_secs_f32());
        let at = turns(now)?;
        if over.is_some_and(|over| turns(over).is_none_or(|last| at >= last.ceil())) {
            return None;
        }
        Some(at.fract())
    }

    pub fn animated(&self, now: Instant) -> bool {
        self.strip.moving(now) || self.menu.as_ref().is_some_and(|menu| menu.glide.moving(now))
            || self.badge.0 > 0 || self.badge.1.is_some_and(|until| until > now)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const WORDS: [&str; 4] = ["Favourites", "Search", "All machines", "Shoot"];

    #[test]
    fn a_thumbnail_removed_meanwhile_is_asked_again_once() {
        let mut covers = Covers::default();
        covers.paths.insert("/export/a".into(), Some("C:/datas/ui-thumbnails/a.png".into()));
        covers.asked.insert("/export/a".into());
        // « Clear » removed the services' PNG: the path is forgotten and the services are asked again
        assert!(covers.unreadable("/export/a", true));
        assert!(!covers.paths.contains_key("/export/a") && !covers.asked.contains("/export/a"));
        // they gave the same PNG and it is still not there: no cover, no third ask
        covers.paths.insert("/export/a".into(), Some("C:/datas/ui-thumbnails/a.png".into()));
        assert!(!covers.unreadable("/export/a", true));
        assert_eq!(covers.paths.get("/export/a"), Some(&None));
        // once its picture loaded again, a later loss (« Clear » twice, a trim after the ask) is asked again too
        let picture = || Cover { normal: Image { width: 1, height: 1, pixels: vec![0] }, grown: Image { width: 1, height: 1, pixels: vec![0] }, bound: (1, 1) };
        covers.paths.insert("/export/a".into(), Some("C:/datas/ui-thumbnails/a.png".into()));
        covers.loaded("/export/a".into(), picture(), "C:/datas/ui-thumbnails/a.png".into());
        assert!(covers.unreadable("/export/a", true), "cleared again: asked again");
        covers.paths.insert("/export/a".into(), Some("C:/datas/ui-thumbnails/a.png".into()));
        assert!(!covers.unreadable("/export/a", true), "still gone right after the ask: no cover");
        // a PNG read but holding no picture: no cover; a guess of the last opening that is gone: the services will say
        covers.paths.insert("/export/b".into(), Some("b.png".into()));
        assert!(!covers.unreadable("/export/b", false));
        assert_eq!(covers.paths.get("/export/b"), Some(&None));
        covers.guesses.insert("/export/c".into(), "c.png".into());
        assert!(!covers.unreadable("/export/c", true));
        assert!(!covers.guesses.contains_key("/export/c") && !covers.paths.contains_key("/export/c"));
        // a picture pushed out of memory forgets its source too
        covers.sources.insert("/export/d".into(), "d.png".into());
        covers.used.push_front("/export/d".into());       // the least recently used
        covers.images.insert("/export/d".into(), Cover { normal: Image { width: 1, height: 1, pixels: vec![0] },
                                                         grown: Image { width: 1, height: 1, pixels: vec![0] }, bound: (1, 1) });
        covers.bytes = MEMORY_BYTES;
        covers.keep("/export/e".into(), Cover { normal: Image { width: 1, height: 1, pixels: vec![0] },
                                                grown: Image { width: 1, height: 1, pixels: vec![0] }, bound: (1, 1) });
        assert!(!covers.images.contains_key("/export/d") && !covers.sources.contains_key("/export/d"));
    }

    fn game(title: &str, system: &str, favorite: bool) -> Game {
        Game { key: format!("/{system}/{title}"), title: title.into(), system: system.into(), favorite, identity: "0".repeat(64),
               status: "covered".into(), ..Game::default() }
    }

    #[test]
    fn switching_machines_in_a_large_library_stays_instant() {
        // a player's library of 6,000 games over 30 machines (F-V7, 17 Dec 2026): switching machine rebuilds nothing from
        // disk, only filters and sorts the list in memory; a development timing, printed with --nocapture
        let machines: Vec<String> = (0..30).map(|at| format!("m{at:02}")).collect();
        let list: Vec<Game> = (0..6000).map(|at| game(&format!("Game {:05}", (at * 7919) % 6000), &machines[at % 30], at % 50 == 0)).collect();
        let names = HashMap::new();
        let mut wall = FrontEnd::default();
        let start = Instant::now();
        wall.build_shelves(&list, &machines, &names, WORDS, &[]);
        let built = start.elapsed();
        let start = Instant::now();
        for machine in &machines {
            let index = wall.index_of(machine);
            wall.games = wall.sorted(&wall.shelves[index].games);
        }
        let each = start.elapsed() / machines.len() as u32;
        println!("6,000 games: shelves built in {built:?}, one machine shown in {each:?} (development timing)");
        assert!(each < std::time::Duration::from_millis(50), "{each:?} to switch machine");
    }

    #[test]
    fn the_search_ignores_case_and_accents() {
        let list = [game("Pokémon Rouge", "gb", false), game("Super Mario Land", "gb", false)];
        assert_eq!(search(list.iter().enumerate(), "POKEMON"), vec![0]);
        assert_eq!(search(list.iter().enumerate(), "mario land"), vec![1]);
        assert!(search(list.iter().enumerate(), "  ").is_empty());
    }

    #[test]
    fn a_strip_held_stays_where_it_is_and_glides_home_once_let_go() {
        let now = Instant::now();
        let mut strip = Glide::default();
        strip.hold(40.0);
        assert_eq!((strip.offset(now), strip.moving(now)), (40.0, false), "held: nothing to animate");
        strip.let_go(now);
        assert_eq!(strip.offset(now), 40.0);
        assert!(strip.moving(now));
        assert_eq!(strip.offset(now + std::time::Duration::from_secs(1)), 0.0);
    }

    #[test]
    fn the_strip_goes_round_its_chosen_entry() {
        assert_eq!(carousel(5, 0), (vec![4, 3], vec![1, 2]));
        assert_eq!(carousel(4, 1), (vec![0], vec![2, 3]));
        assert_eq!(carousel(1, 0), (vec![], vec![]));
        // the magnifier (0) goes with the favourites (1), whatever is chosen
        assert_eq!(carousel(5, 3), (vec![2, 1, 0], vec![4]));
        for count in 2..40 {
            for chosen in 0..count {
                let (left, right) = carousel(count, chosen);
                let band: Vec<usize> = left.iter().rev().copied().chain([chosen]).chain(right).collect();
                let at = band.iter().position(|index| *index == 0).unwrap();
                assert_eq!(band.get(at + 1), Some(&1), "{count} shelves, {chosen} chosen: {band:?}");
                assert_eq!(band.iter().collect::<std::collections::HashSet<_>>().len(), count);
            }
        }
    }

    #[test]
    fn the_keyboard_wraps_and_its_wide_key_is_one_stop() {
        assert_eq!(keyboard_move(3, 5, 1, 0), (3, 6));
        assert_eq!(keyboard_move(3, 6, 1, 0), (3, 8));
        assert_eq!(keyboard_move(0, 9, 1, 0), (0, 0));
        assert_eq!(keyboard_move(0, 0, 0, -1), (3, 0));
        assert_eq!(type_key("", "space"), "");
        assert_eq!(type_key("ab", "C"), "abc");
        assert_eq!(type_key("abc", "delete"), "ab");
    }

    #[test]
    fn moves_keep_the_column_and_land_on_the_last_tile() {
        assert_eq!(step(0, 10, 4, 0, 1), 4);
        assert_eq!(step(5, 10, 4, 0, 1), 9);
        assert_eq!(step(9, 10, 4, 0, 1), 9);
        assert_eq!(step(1, 10, 4, 0, -1), 1);
        assert_eq!(step(3, 10, 4, 1, 0), 4);
    }

    #[test]
    fn the_grid_fills_the_width_and_finds_its_tiles() {
        let grid = grid(1000, DEFAULT_ASPECT, 1.0, 16, None);
        assert!((MIN_COLUMNS..=MAX_COLUMNS).contains(&grid.columns));
        assert!(grid.margin + grid.columns as i32 * grid.tile_w <= 1000 - grid.margin);
        let (x, y) = grid.origin(grid.columns + 1);
        assert_eq!(grid.at(x + 1, y + 1, 100), Some(grid.columns + 1));
        assert_eq!(grid.at(x + 1, y + 1, grid.columns), None);
        assert_eq!(grid.visible(0, 10, 3), 0..3);
        let narrow = crate::wall::grid(1000, DEFAULT_ASPECT, 1.0, 16, Some(12));
        assert_eq!(narrow.columns, 12);
        assert!(narrow.title_lines < grid.title_lines || grid.title_lines == 0);
    }

    #[test]
    fn menus_fit_their_room() {
        assert_eq!(menu_rows(4, 400, &[20, 16], 12, 4), (0, 32, 4));
        let (choice, line, visible) = menu_rows(30, 300, &[20, 16], 12, 4);
        assert_eq!((choice, line), (1, 20));
        assert_eq!(visible, 15);
        assert_eq!(menu_window(30, 10, 0, 0, 1), 0);
        assert_eq!(menu_window(30, 10, 20, 0, 1), 12);
        assert_eq!(menu_slots(3, 1000, 20), 5);
        assert_eq!(menu_slots(40, 1000, 20), MENU_SLOTS);
        assert_eq!(menu_slots(40, 100, 20), 5);
        assert!(menu_fade(3.0, 3) < menu_fade(1.0, 3));
    }

    #[test]
    fn a_quiet_refresh_turns_the_picture_when_it_lasts_and_ends_on_a_whole_turn() {
        let (now, ms) = (Instant::now(), Duration::from_millis);
        let mut wall = FrontEnd::default();
        wall.refresh_told(false, now);
        assert_eq!((wall.quiet_refresh, wall.refresh_turn(now)), (None, None), "nothing began");
        // over before it could be seen: no turn
        wall.refresh_told(true, now);
        wall.refresh_told(false, now + ms(200));
        assert!((0..40).all(|step| wall.refresh_turn(now + ms(step * 50)).is_none()));
        wall.quiet_refresh = None;
        wall.refresh_told(true, now);
        assert_eq!(wall.refresh_turn(now + ms(299)), None);
        assert!(wall.refresh_turn(now + ms(900)).is_some_and(|turn| (turn - 0.5).abs() < 0.01));
        // done in the middle of its second turn: that one goes to its end
        wall.refresh_told(false, now + ms(300 + 1800));
        assert!(wall.refresh_turn(now + ms(300 + 2300)).is_some());
        assert_eq!(wall.refresh_turn(now + ms(300 + 2401)), None);
        // another began meanwhile: it goes on
        wall.refresh_told(true, now + ms(2200));
        assert!(wall.refresh_turn(now + ms(300 + 2700)).is_some());
    }

    #[test]
    fn a_glide_comes_to_rest() {
        let now = Instant::now();
        let mut glide = Glide::default();
        glide.start(100.0, now);
        assert_eq!(glide.offset(now), 100.0);
        assert!(glide.offset(now + std::time::Duration::from_millis(40)) < 50.0);
        assert!(!glide.moving(now + std::time::Duration::from_secs(1)));
    }

    #[test]
    fn shelves_list_the_search_the_favourites_then_the_consoles() {
        let list = vec![game("Zelda", "nes", true), game("Alex Kidd", "sms", false), game("Metroid", "nes", false)];
        let mut wall = FrontEnd::default();
        let names = HashMap::from([("nes".to_string(), "NES".to_string()), ("sms".to_string(), "Master System".to_string())]);
        wall.build_shelves(&list, &["nes".into(), "sms".into()], &names, WORDS, &[]);
        assert_eq!(wall.shelves.iter().map(|shelf| shelf.id.as_str()).collect::<Vec<_>>(), [SEARCH, FAVORITES, OTHER, ALL, "nes", "sms"]);
        // a family's shelf comes when the games span two families, never for one alone
        let home = ("home".to_string(), "Home consoles".to_string(), vec!["nes".to_string()]);
        let arcade = ("arcade".to_string(), "Arcade".to_string(), vec!["cps1".to_string()]);
        let handheld = ("handheld".to_string(), "Handhelds".to_string(), vec!["sms".to_string()]);
        wall.build_shelves(&list, &["nes".into(), "sms".into()], &names, WORDS, &[home.clone(), arcade.clone()]);
        assert_eq!(wall.shelves.len(), 6);
        wall.build_shelves(&list, &["nes".into(), "sms".into()], &names, WORDS, &[home, handheld, arcade]);
        assert_eq!(wall.shelves.iter().map(|shelf| shelf.id.as_str()).collect::<Vec<_>>(),
                   [SEARCH, FAVORITES, OTHER, ALL, "family/home", "family/handheld", "nes", "sms"]);
        assert_eq!((wall.shelves[4].games.clone(), wall.shelves[5].name.as_str()), (vec![0, 2], "Handhelds"));
        assert!(wall.shelves[0].games.is_empty(), "nothing typed: nothing found");
        assert_eq!(wall.shelves[1].games, vec![0]);
        assert_eq!(wall.shelves[3].games.len(), 3);
        let mut gunned = list.clone();
        gunned[1].gun = true;
        wall.build_shelves(&gunned, &["nes".into(), "sms".into()], &names, WORDS, &[]);
        assert_eq!(wall.shelves[4].id, SHOOT);
        assert_eq!(wall.shelves[4].games, vec![1]);
        wall.build_shelves(&list, &["nes".into(), "sms".into()], &names, WORDS, &[]);
        wall.memory.order = "title".into();
        assert_eq!(wall.sorted(&wall.shelves[4].games), vec![2, 0]);
        wall.query = "kid".into();
        wall.build_shelves(&list, &["nes".into(), "sms".into()], &names, WORDS, &[]);
        assert_eq!(wall.shelves[0].id, SEARCH);
        assert_eq!(wall.shelves[0].games, vec![1]);
        assert_eq!(wall.index_of("gone"), 1, "a shelf that is gone: the favourites");
        assert_eq!(FrontEnd::opening(""), "");
        assert_eq!(FrontEnd::opening(ALL), "", "never « All machines »");
        assert_eq!(FrontEnd::opening("nes"), "nes");
        // the first time, after « All machines », or a shelf left empty: the first machine with games; never « All machines »
        wall.query.clear();
        wall.build_shelves(&list, &["nes".into(), "sms".into()], &names, WORDS, &[]);
        let first_machine = wall.shelves.iter().position(|shelf| shelf.id == "nes").unwrap();
        assert_eq!(wall.opening_index(""), first_machine);
        assert_eq!(wall.opening_index(ALL), first_machine);
        assert_eq!(wall.opening_index("sms"), wall.shelves.iter().position(|shelf| shelf.id == "sms").unwrap());
        // the machines a refresh is limited to: the one shown, a family's or the favourites' machines; every one on « All »
        wall.shelf = first_machine;
        assert_eq!(wall.shown_machines(), Some(vec!["nes".to_string()]));
        wall.shelf = wall.index_of(ALL);
        assert_eq!(wall.shown_machines(), None);
        wall.shelf = wall.index_of(FAVORITES);
        let favourites: Vec<String> = wall.shelves[wall.shelf].games.iter().map(|&at| list[at].system.clone()).collect();
        assert_eq!(wall.shown_machines().unwrap().len(), { let mut f = favourites; f.sort(); f.dedup(); f.len() });
    }

    #[test]
    fn the_search_for_missing_covers_leaves_the_games_whose_cover_was_removed() {
        let list = vec![game("A", "sms", false), game("B", "sms", false), game("C", "sms", false)];
        let mut wall = FrontEnd { games: vec![0, 1, 2], ..FrontEnd::default() };
        for (at, path) in [(0, None), (1, None), (2, Some(String::new()))] {
            wall.covers.paths.insert(list[at].key.clone(), path);
        }
        wall.covers.removed.insert(list[1].key.clone());
        wall.list = list.clone();
        assert_eq!(wall.missing(), [list[0].key.clone()]);
        wall.covers.forget(&list[1].key);       // read again: the services say it anew
        assert!(wall.covers.removed.is_empty());
    }

    #[test]
    fn the_median_cover_shapes_the_slots() {
        assert_eq!(cell_aspect(&[]), DEFAULT_ASPECT);
        assert_eq!(cell_aspect(&[0.7, 0.7, 3.0]), 0.7);
        assert_eq!(cell_aspect(&[3.0, 3.0]), 1.45);
    }

    #[test]
    fn a_change_of_size_keeps_the_pictures_drawn_scaled_until_theirs_come() {
        let image = |w: usize, h: usize| Image { width: w, height: h, pixels: vec![0xff00_0000; w * h] };
        let mut covers = Covers::default();
        covers.keep("/export/a".into(), Cover { normal: image(100, 140), grown: image(108, 151), bound: (100, 140) });
        covers.sources.insert("/export/a".into(), "a.png".into());
        covers.decoding.insert("/export/b".into());
        covers.resized();
        assert!(covers.images.contains_key("/export/a"), "the old picture stays until the new one comes");
        assert!(covers.fresh("/export/a", (100, 140)) && !covers.fresh("/export/a", (150, 210)), "so it is made again");
        assert!(covers.decoding.is_empty(), "the jobs of the old size are asked again at the new one");
        let grid = grid(1000, 0.7, 1.0, 16, Some(6));
        let cover = &covers.images["/export/a"];
        let factor = (grid.cover_w as f32 / 100.0).min(grid.cover_h as f32 / 140.0);
        assert_eq!(crate::wall_draw::drawn_size(cover, &cover.normal, &grid),
                   ((100.0 * factor).round() as i32, (140.0 * factor).round() as i32), "drawn at the slot's new size");
        let made = Cover { normal: image(30, 40), grown: image(32, 43), bound: (grid.cover_w, grid.cover_h) };
        assert_eq!(crate::wall_draw::drawn_size(&made, &made.normal, &grid), (30, 40), "a picture of the size is drawn as it is");
        covers.keep("/export/a".into(), made);
        assert_eq!(covers.images.len(), 1, "the new picture takes the old one's place");
        assert!(covers.fresh("/export/a", (grid.cover_w, grid.cover_h)));
    }

    #[test]
    fn a_scan_keeps_the_known_pngs_to_read_first() {
        let mut covers = Covers::default();
        covers.paths.insert("/export/a".into(), Some("a.png".into()));
        covers.paths.insert("/export/b".into(), None);
        covers.clear();
        assert!(covers.paths.is_empty(), "the services are asked again");
        assert_eq!(covers.source("/export/a").as_deref(), Some("a.png"), "read meanwhile from the PNG known");
        assert_eq!(covers.source("/export/b"), None);
        covers.paths.insert("/export/a".into(), None);
        assert_eq!(covers.source("/export/a"), None, "the services' word wins");
    }
}
