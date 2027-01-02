//! Compiled Games (compiled_games_view.py, game_card_view.py), in place of the queue, its panel and its log: the filters (the
//! console, the states, favourites only, the search), the list of converted games, the selected game's card (its cover, its
//! details and their buttons), and at the foot the hint, the converter's last lines and the status line with its spinner.
//! `Games` holds what the view shows; the converter's services (ui_bridge_games.py) send the games and do the work;
//! games_app.rs does what the clicks and the services' answers ask.

use crate::app::Ui;
use crate::columns::ListColumn;
use crate::form::Editing;
use crate::gfx::{Image, Rect};
use crate::grip::Grip;
use crate::i18n::{Arg, Strings};
use crate::icons::Icon;
use crate::json::Json;
use crate::model::{CoreName, System};
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};
use crate::view::{paint_heading, Target};
use std::collections::{HashMap, HashSet, VecDeque};
use std::time::Instant;

/// One converted game, as the services send it (ui_bridge_games.game_record).
#[derive(Clone, Debug, Default)]
pub struct Game {
    pub key: String,
    pub executable: String,
    pub system: String,
    pub identity: String,
    /// The name the list shows (ui_bridge_games.game_record): a name the player gave, or the game's own title with what tells it
    /// from a namesake (« (2P) »). Presentation only (game_names.py).
    pub title: String,
    /// The game's own title, as its report gives it: what the search also finds and « Rename » shows beside the given name.
    pub real_title: String,
    /// The player gave it a name (« Original name » takes it back).
    pub renamed: bool,
    /// What tells it from a namesake, at the end of `title` (« (4P) »), '' when nothing: kept whole when the title is cut.
    pub tag: String,
    pub level: String,
    pub version: String,
    pub compatible: String,
    pub hints: u64,
    pub status: String,
    pub favorite: bool,
    /// It reads a light gun (the front-end's « Shoot » shelf).
    pub gun: bool,
    pub reportless: bool,
    pub rebuilt: bool,
    /// Hardware its report says the game needs and is not emulated (`missing_<id>` in the strings).
    pub missing_hardware: Vec<String>,
    /// The core it was made with (« RR-Chips »; « — » when its report does not say): a name, never translated.
    pub core: String,
    /// Its machine plays matches over the network, and this game does not.
    pub no_session: bool,
    pub target: String,
    /// When its executable last changed (ns): the front-end's « newest export first ».
    pub modified: i64,
    /// How the shared base names it, for a console the online service takes (None: another console).
    pub base_key: Option<String>,
    /// A bundle (docs/BUNDLES.md): the titles of its games, in its order; empty for a game.
    pub bundle: Vec<String>,
    /// Its Android version on this PC: '' none, « ready », or « older » than this game.
    pub android: String,
}

/// The statuses a row is to review for (compiled_games_view.ATTENTION), and the calm ones « Report missing » replaces.
const ATTENTION: [&str; 5] = ["new_hints", "fallback", "changed", "unreadable", "unknown_core"];
const CALM: [&str; 3] = ["no_hints", "covered", "chip"];
/// How many file names the status line gives for games found without their report.
const NAMED: usize = 3;

impl Game {
    pub fn from_json(value: &Json) -> Game {
        let text = |key: &str| value.get(key).str().to_string();
        let real_title = value.get("real_title").opt_str().map_or_else(|| text("title"), str::to_string);
        Game {
            real_title, renamed: value.get("renamed").bool(), tag: text("tag"),
            key: text("key"), executable: text("executable"), system: text("system"), identity: text("identity"), title: text("title"),
            level: text("level"), version: text("version"), compatible: text("compatible"), hints: value.get("hints").num().max(0.0) as u64,
            status: text("status"), favorite: value.get("favorite").bool(), gun: value.get("gun").bool(), reportless: value.get("reportless").bool(),
            missing_hardware: value.get("missing_hardware").arr().iter().map(|id| id.str().to_string()).collect(),
            no_session: value.get("no_session").bool(),
            core: text("core"),
            rebuilt: value.get("rebuilt").bool(), target: text("target"), modified: value.get("modified").num() as i64, base_key: value.get("base_key").opt_str().map(str::to_string),
            bundle: value.get("bundle").arr().iter().map(|title| title.str().to_string()).collect(),
            android: text("android"),
        }
    }

    pub fn is_bundle(&self) -> bool {
        !self.bundle.is_empty()
    }

    /// The catalogue key of the Conversion column (compiled_games_view.game_status).
    pub fn status_key(&self) -> String {
        if CALM.contains(&self.status.as_str()) && (self.reportless || self.rebuilt) {
            return if self.reportless { "game_reportless" } else { "game_rebuilt" }.into();
        }
        format!("game_{}", self.status)
    }

    pub fn attention(&self) -> bool {
        ATTENTION.contains(&self.status.as_str()) || self.reportless && CALM.contains(&self.status.as_str())
    }

    /// Why no room is hosted with this game, as a string's key; None when one can be.
    pub fn not_hosted(&self, systems: &HashMap<String, System>) -> Option<&'static str> {
        if !systems.get(&self.system).is_some_and(|system| system.session) {
            return Some("mp_not_offered");
        }
        self.no_session.then_some("mp_not_offered_game")
    }

    /// Its scan level as lit stars (compiled_games.LEVEL_STARS): 0 while unknown.
    pub fn stars(&self) -> u8 {
        level_stars(&self.level)
    }

    fn row_tag(&self) -> &str {
        if self.status_key() == "game_reportless" { "reportless" } else { &self.status }
    }
}

pub fn level_stars(level: &str) -> u8 {
    match level {
        "standard" => 1,
        "extended" => 2,
        "thorough" => 3,
        _ => 0,
    }
}

/// The states filter; the last one lists the games nobody finished at the Thorough level yet.
pub const STATES: [&str; 5] = ["all_games", "needs_attention", "with_hints", "missing_games", "games_to_explore"];
pub const EXPLORE: usize = 4;
/// The depth coins « Go further » shows until the service's figures are read (compiled_games_view).
pub const EXTENDED_COINS: f64 = 20.0;
pub const THOROUGH_COINS: f64 = 40.0;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum GCol {
    Favorite,
    Title,
    System,
    Core,
    Level,
    Version,
    Hints,
    Status,
}

impl ListColumn for GCol {
    const ALL: &'static [GCol] = &[GCol::Favorite, GCol::Title, GCol::System, GCol::Core, GCol::Level, GCol::Version, GCol::Hints, GCol::Status];
    const FORMER: [&'static str; 7] = ["favorite", "title", "system", "level", "version", "hints", "status"];
    const SPARE: &'static [&'static str] = &["core", "version", "hints", "level", "system"];

    fn name(self) -> &'static str {
        match self {
            GCol::Favorite => "favorite",
            GCol::Title => "title",
            GCol::System => "system",
            GCol::Core => "core",
            GCol::Level => "level",
            GCol::Version => "version",
            GCol::Hints => "hints",
            GCol::Status => "status",
        }
    }

    fn design(self) -> (f32, bool, f32) {
        match self {
            GCol::Favorite => (36.0, false, 32.0),
            GCol::Title => (200.0, true, 80.0),
            GCol::System => (108.0, false, 102.0),
            GCol::Core => (86.0, false, 86.0),
            GCol::Level => (72.0, false, 68.0),
            GCol::Version => (85.0, false, 65.0),
            GCol::Hints => (95.0, false, 92.0),
            GCol::Status => (200.0, true, 80.0),
        }
    }

    /// Its caption's key too, but for the favourites, whose caption is a drawn star.
    fn words(self) -> &'static str {
        match self {
            GCol::Favorite => "front_end_favorites",
            GCol::Title => "game",
            GCol::System => "console",
            GCol::Core => "option_core",
            GCol::Level => "scan_stars",
            GCol::Version => "build_version",
            GCol::Hints => "saved_hints_short",
            GCol::Status => "conversion",
        }
    }
}

/// What « Games to explore » read from the service (online.explored).
#[derive(Default)]
pub struct Explored {
    pub games: HashSet<String>,
    pub explorer: Option<f64>,
    pub extended: Option<f64>,
    pub thorough: Option<f64>,
}

/// The selected game's card.
#[derive(Default)]
pub struct Card {
    pub key: Option<String>,
    pub cover_path: Option<String>,
    pub cover: Option<Image>,
    pub scaled: Option<(i32, i32, Image)>,
    pub metadata: Json,
    /// The BIOS the game was made with, on a machine that has the choice (the Neo Geo).
    pub firmware: String,
    /// The scores of the player's own BIOS were left for later (bios_choice.scores_wait).
    pub scores_wait: bool,
    /// A passing word under the cover (« Loading… », « Box art saved »…).
    pub message: String,
    /// A search of its own runs (Find cover, Fetch info): its buttons wait.
    pub pending: bool,
    /// The details scrolled by so many lines (the wheel, or by themselves after a while untouched).
    pub info_first: usize,
    pub info_lines: usize,
    pub info_touched: Option<Instant>,
    pub info_hover: bool,
    /// Where the line of its core was drawn; empty without one, or when its core has nothing more to say (core_tip).
    pub core_at: Rect,
}

/// « Fetch info » over several games (game_card_view.search_games): one at a time, the player choosing among several matches.
#[derive(Default)]
pub struct InfoRun {
    pub queue: VecDeque<String>,
    pub refresh: bool,
    pub language: String,
    pub current: Option<String>,
    pub count: usize,
}

#[derive(Default)]
pub struct Games {
    /// The view is shown, in place of the queue.
    pub open: bool,
    pub loaded: bool,
    pub list: Vec<Game>,
    /// The rows shown: indices into `list`, filtered and sorted.
    pub shown: Vec<usize>,
    pub selected: HashSet<String>,
    pub anchor: Option<usize>,
    pub first: usize,
    pub sort: Option<(GCol, bool)>,
    pub console: usize,
    pub state: usize,
    pub favorites: bool,
    pub search: String,
    pub editing: Option<Editing>,
    pub search_due: Option<Instant>,
    /// A passing status (a scan, a summary): shown in place of the count until the list is drawn again.
    pub note: Option<String>,
    /// A scan or a rescan runs.
    pub working: bool,
    /// The scan the player asked: how far it is, then what it found, until it is closed or another starts.
    pub scan: Option<crate::scan::Scan>,
    /// A reconversion's ROM lookup runs.
    pub looking_up: bool,
    /// Reconversions run on the line.
    pub reconverting: bool,
    pub log: VecDeque<String>,
    pub unidentified: Vec<String>,
    pub rebuilt: usize,
    pub explored: Option<Explored>,
    pub explored_at: Option<Instant>,
    pub explored_asking: bool,
    pub card: Card,
    /// The cover's pane: its width in units of 1x (0: the usual one) and whether it is closed, its tab alone at the right edge.
    pub card_width: f32,
    /// The list's columns as the player set them: their widths, the hidden ones.
    pub columns: crate::columns::Own,
    pub card_closed: bool,
    pub info: Option<InfoRun>,
    /// A `games` request is on its way (and another one is wanted after it).
    pub reloading: bool,
    pub reload_again: bool,
    pub playing: Option<String>,
    /// A bundle just made or renamed: chosen once the list holds it.
    pub choose: Option<String>,
}

/// A version's sort key (updater.version_sort_key): its numbers, then the rest.
fn version_key(text: &str) -> (Vec<u64>, String) {
    let numbers = text.split(|c: char| !c.is_ascii_digit()).filter(|part| !part.is_empty())
        .map(|part| part.parse::<u64>().unwrap_or(0)).collect();
    (numbers, text.to_string())
}

impl Games {
    pub fn game(&self, key: &str) -> Option<&Game> {
        self.list.iter().find(|game| game.key == key)
    }

    /// The games selected, in the list's order.
    pub fn chosen(&self) -> Vec<&Game> {
        self.shown.iter().map(|&index| &self.list[index]).filter(|game| self.selected.contains(&game.key)).collect()
    }

    pub fn chosen_keys(&self) -> Vec<String> {
        self.chosen().iter().map(|game| game.key.clone()).collect()
    }

    pub fn shown_game(&self, row: usize) -> Option<&Game> {
        self.shown.get(row).map(|&index| &self.list[index])
    }

    /// Games whose saved hints are newer than their conversion, for this platform (gui_collection.games_with_new_paths).
    pub fn new_paths(&self, target: &str) -> Vec<&Game> {
        self.list.iter().filter(|game| game.status == "new_hints" && (game.target.is_empty() || game.target == target)).collect()
    }

    /// A game of a console the service takes that nobody has finished at the Thorough level yet (this player included).
    pub fn to_explore(&self, game: &Game) -> bool {
        let explored = self.explored.as_ref().map(|explored| &explored.games);
        match &game.base_key {
            Some(key) => game.level != "thorough" && !explored.is_some_and(|games| games.contains(key)),
            None => false,
        }
    }

    /// What finishing `game` at `level` brings (compiled_games_view.depth_coins).
    pub fn depth_coins(&self, game: &Game, level: &str) -> f64 {
        let explored = self.explored.as_ref();
        let extended = explored.and_then(|e| e.extended).unwrap_or(EXTENDED_COINS);
        if level == "extended" {
            return extended;
        }
        let thorough = explored.and_then(|e| e.thorough).unwrap_or(THOROUGH_COINS);
        if level_stars(if game.level.is_empty() { "standard" } else { &game.level }) >= 2 { thorough } else { extended + thorough }
    }

    /// Filter and sort the list again (compiled_games_view.render); the selection stays on the games still shown.
    pub fn refilter(&mut self, strings: &Strings, systems: &HashMap<String, System>, order: &[String]) {
        let system = if self.console == 0 { None } else { order.get(self.console - 1).cloned() };
        let text = self.search.trim().to_lowercase();
        let name = |game: &Game| systems.get(&game.system).map_or(game.system.clone(), |system| system.name.clone());
        let mut shown: Vec<usize> = (0..self.list.len()).filter(|&index| {
            let game = &self.list[index];
            system.as_ref().is_none_or(|system| game.system == *system)
                && (!self.favorites || game.favorite)
                && (self.state != 1 || game.attention())
                && (self.state != 2 || game.hints > 0)
                && (self.state != 3 || game.status == "missing")
                && (self.state != EXPLORE || self.to_explore(game))
                && (text.is_empty() || format!("{} {} {} {} {} {}", game.title, game.real_title, name(game), game.core, game.identity, game.bundle.join(" "))
                    .to_lowercase().contains(&text))
        }).collect();
        let (column, reverse) = self.sort.unwrap_or((GCol::Title, false));
        let list = &self.list;
        let title = |index: usize| list[index].title.to_lowercase();
        match column {
            GCol::Favorite => shown.sort_by_key(|&index| (!list[index].favorite, title(index))),
            GCol::Title => shown.sort_by_key(|&index| title(index)),
            GCol::System => shown.sort_by_key(|&index| name(&list[index])),
            // the machines without a choice last
            GCol::Core => shown.sort_by_key(|&index| (list[index].core.is_empty(), list[index].core.to_lowercase(), title(index))),
            GCol::Level => shown.sort_by_key(|&index| list[index].stars()),
            GCol::Version => shown.sort_by_key(|&index| {
                let game = &list[index];
                version_key(if game.compatible.is_empty() { &game.version } else { &game.compatible })
            }),
            GCol::Hints => shown.sort_by_key(|&index| list[index].hints),
            GCol::Status => shown.sort_by_cached_key(|&index| cell_text(&list[index], GCol::Status, strings, systems)),
        }
        if reverse {
            shown.reverse();
        }
        let keys: HashSet<&String> = shown.iter().map(|&index| &list[index].key).collect();
        self.selected.retain(|key| keys.contains(key));
        self.shown = shown;
    }

    /// How many games the list shows, in the middle of the window's last line as the queue's ROMs (Arthur, 14 Dec 2026); « Games to
    /// explore » counts them in its own sentence.
    pub fn count_text(&self, strings: &Strings) -> String {
        let count = self.shown.iter().filter(|&&index| !self.list[index].is_bundle()).count();
        if self.state == EXPLORE || count == 0 {
            return String::new();
        }
        strings.f(if count == 1 { "games_count_one" } else { "games_count" }, &[("count", count.into())])
    }

    /// The status line (compiled_games_view.render): the passing note, else « Games to explore »'s sentence, that no game is
    /// there, or what the last scan found without its report; often empty, and then without a line of its own.
    pub fn status_text(&self, strings: &Strings) -> String {
        if let Some(note) = &self.note {
            return note.clone();
        }
        if self.state == EXPLORE {
            return match &self.explored {
                Some(explored) => strings.f("explore_status", &[("count", self.shown.len().into()),
                    ("coins", explored.explorer.map_or(Arg::S("—".into()), Arg::N))]),
                None => strings.t("explore_loading"),
            };
        }
        let note = self.reportless_note(strings);
        if !self.shown.is_empty() {
            return note;
        }
        let empty = strings.t("compiled_empty");
        if note.is_empty() { empty } else { format!("{empty}  ·  {note}") }
    }

    /// The sentence about games found without their report (compiled_games_view.reportless_note).
    fn reportless_note(&self, strings: &Strings) -> String {
        let folder = format!("datas{}reports", std::path::MAIN_SEPARATOR);
        let mut parts = Vec::new();
        if self.rebuilt > 0 {
            parts.push(strings.f("reportless_rebuilt", &[("count", self.rebuilt.into())]));
        }
        let listed = self.list.iter().filter(|game| game.reportless).count();
        if listed > 0 {
            parts.push(strings.f("reportless_listed", &[("count", listed.into()), ("folder", folder.as_str().into())]));
        }
        // (the scan's own panel names them, with why)
        let said = self.scan.as_ref().and_then(|scan| scan.end.as_ref()).is_some_and(|end| !end.unknown.is_empty());
        if !self.unidentified.is_empty() && !said {
            let mut names = self.unidentified.iter().take(NAMED).cloned().collect::<Vec<_>>().join(", ");
            if self.unidentified.len() > NAMED {
                names.push_str(", …");
            }
            parts.push(strings.f("reportless_unlisted", &[("count", self.unidentified.len().into()), ("names", names.as_str().into()),
                                                         ("folder", folder.as_str().into())]));
        }
        parts.join("  ·  ")
    }

    pub fn summary(&self, strings: &Strings) -> String {
        strings.f("compiled_summary", &[("count", self.list.iter().filter(|game| !game.is_bundle()).count().into()),
            ("attention", self.list.iter().filter(|game| game.attention()).count().into()),
            ("hints", (self.list.iter().map(|game| game.hints).sum::<u64>() as f64).into())])
    }

    /// The hint under the list: the selected game's file and platform, else how the view works.
    pub fn detail(&self, strings: &Strings) -> String {
        let chosen = self.chosen();
        let [game] = chosen[..] else { return strings.t("compiled_hint") };
        let folder = format!("datas{}reports", std::path::MAIN_SEPARATOR);
        let mut text = format!("{}  ·  {}", game.executable, if game.target.is_empty() { "—" } else { &game.target });
        if game.reportless {
            text = format!("{text}\n{}", strings.f("reportless_detail", &[("folder", folder.as_str().into())]));
        } else if game.rebuilt {
            text = format!("{text}\n{}", strings.t("rebuilt_detail"));
        }
        for id in &game.missing_hardware {
            // First: the line under the list is cut at its end, and the path before it can be long.
            text = format!("{}\n{text}", strings.t(&format!("missing_{id}_detail")));
        }
        text
    }

    pub fn spinning(&self) -> bool {
        self.working || self.looking_up || self.reconverting || self.card.pending || self.explored_asking && self.state == EXPLORE
    }
}

/// A cell's text in the list (the favourite and level columns are drawn, not written).
pub fn cell_text(game: &Game, column: GCol, strings: &Strings, systems: &HashMap<String, System>) -> String {
    match column {
        GCol::Favorite | GCol::Level => String::new(),
        GCol::Title => game.title.clone(),
        GCol::System => systems.get(&game.system).map_or(game.system.clone(), |system| system.name.clone()),
        GCol::Core => game.core.clone(),
        GCol::Version => {
            let version = if game.compatible.is_empty() { &game.version } else { &game.compatible };
            if version.is_empty() { "—".into() } else { version.clone() }
        }
        GCol::Hints if game.is_bundle() => String::new(),
        GCol::Hints => game.hints.to_string(),
        GCol::Status if game.is_bundle() && game.status != "missing" => {
            format!("{}  ·  {}", strings.t("bundle_word"), strings.f("games_count", &[("count", game.bundle.len().into())]))
        }
        GCol::Status => game.missing_hardware.iter()
            .fold(strings.t(&game.status_key()), |text, id| format!("{text} · {}", strings.t(&format!("missing_{id}")))),
    }
}

// --- layout ---------------------------------------------------------------------------------------------------------------

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum CardBtn {
    Choose,
    Find,
    Fetch,
}

#[derive(Default, Clone)]
pub struct GamesLayout {
    pub console: Rect,
    pub state: Rect,
    pub favorites: Rect,
    pub search_label: (i32, i32),
    pub search: Rect,
    pub summary: Rect,
    pub table: Rect,
    pub heading: Rect,
    pub body: Rect,
    pub bar: Rect,
    pub columns: Vec<(GCol, i32, i32)>,
    pub row: i32,
    pub rows_shown: usize,
    /// Between the list and the cover; the cover closed, the tab that brings it back.
    pub card_handle: Rect,
    /// The multiplayer pane under the list (empty: folded), its handle, and the highest it gets.
    pub multi: Rect,
    pub multi_handle: Rect,
    pub multi_most: i32,
    /// The right edge the cover's width is counted from, and the widest it gets.
    pub card_edge: i32,
    pub card_most: i32,
    /// Empty when the cover is closed.
    pub card: Rect,
    /// The card stands under the list, its words from here, beside the cover (an upright window: view.rs, `narrow`).
    pub under: bool,
    pub card_text: i32,
    pub card_title: Vec<String>,
    pub cover: Rect,
    pub info: Rect,
    pub notice: Vec<String>,
    pub notice_y: i32,
    pub card_buttons: Vec<(CardBtn, Rect)>,
    pub status: Rect,
    pub status_lines: Vec<String>,
    /// Which foot lines are the converter's own (drawn in the log's type).
    pub foot_mono: Vec<bool>,
    pub scan: Option<crate::scan::Panel>,
    pub detail_y: i32,
}

/// What the list keeps beside the cover, and the width the multiplayer pane is at ease in: while it is open the cover gives way.
const LIST_LEAST: f32 = 460.0;
const PANE_EASE: f32 = 800.0;
/// In an upright window the card is a band under the list, this high: a cover, and beside it the title, the details and the buttons.
const CARD_UNDER: f32 = 196.0;
/// Between the list and the cover's words: the handle stands in the first part, the rest keeps it off the words.
const CARD_GAP: f32 = 20.0;
const CARD_GRIP: f32 = 14.0;
/// The closed cover's tab, at the window's edge.
const CARD_TAB: f32 = 18.0;

pub fn field_style(s: Scale, modern: bool) -> Style {
    crate::paint::body_style(s, modern)
}

fn small_style(s: Scale, modern: bool) -> Style {
    crate::paint::small_style(s, modern)
}

/// The margins of a list's cells.
pub fn cell_pad(modern: bool) -> f32 {
    if modern { 12.0 } else { 8.0 }
}

/// The card's title.
fn title_style(s: Scale, modern: bool) -> Style {
    if modern { crate::modern::kit::strong(s, 17.0) } else { Style::bold(s.pt(12.0)) }
}

/// The list's columns in the room it has: which are shown, and their widths. A column the player gave a width keeps it.
fn place_columns(ui: &Ui, text: &mut Text, room: i32, s: Scale, under: bool) -> Vec<(GCol, i32, i32)> {
    let modern = ui.modern();
    let own = own_columns(ui, room, s);
    // the counts of hints take what their caption asks, no more: the room is the titles'
    let caption = text.width(&ui.strings.t(GCol::Hints.words()), if modern { crate::modern::kit::plain(s, crate::modern::kit::SMALL) } else { Style::ui(s.pt(9.0)) });
    let hints = caption as f32 / s.0 + 2.0 * cell_pad(modern) + 14.0;
    let cores: std::collections::BTreeSet<&str> = ui.games.list.iter().map(|game| game.core.as_str()).collect();
    let row = field_style(s, modern);
    let names = cores.into_iter().map(|core| text.width(core, row)).max().unwrap_or(0) as f32 / s.0 + 2.0 * cell_pad(modern) + 1.0;
    let narrowed = |own: &crate::columns::Own| {
        let mut own = own.clone();
        if !ui.games.columns.widths.contains_key(GCol::Hints.name()) {
            let usual = own.widths.get(GCol::Hints.name()).copied().unwrap_or(GCol::Hints.design().0);
            own.widths.insert(GCol::Hints.name().to_string(), usual.min(hints).max(GCol::Hints.design().2));
        }
        // the cores' names whole where every other column has its usual width already
        let core = GCol::Core.name();
        let wide: f32 = own.shown::<GCol>().iter().map(|column| own.widths.get(column.name()).copied().unwrap_or(column.design().0)).sum();
        let over = room as f32 / s.0 - wide;
        if over > 0.0 && !ui.games.columns.widths.contains_key(core) {
            let usual = own.widths.get(core).copied().unwrap_or(GCol::Core.design().0);
            own.widths.insert(core.to_string(), names.clamp(usual, usual + over));
        }
        own
    };
    if under || modern {
        // what a window has no room for is counted at the usual widths, so that a column less leaves its room to the titles
        let shown: Vec<&str> = own.fitting::<GCol>(room, s).iter().map(|(column, _, _)| column.name()).collect();
        let mut own = narrowed(&own);
        own.hidden.extend(GCol::ALL.iter().map(|column| column.name()).filter(|name| !shown.contains(name)).map(String::from));
        return own.place(room, s);
    }
    // beside the card, today's style keeps its columns, but for the core's, which goes before the titles are cut short; where there is not room for
    // everything, the conversion's sentence gives before the titles
    let mut own = narrowed(&own);
    let status = GCol::Status.name().to_string();
    let all: f32 = own.shown::<GCol>().iter().map(|column| own.widths.get(column.name()).copied().unwrap_or(column.design().0)).sum();
    if s.px(all) > room && !own.widths.contains_key(&status) {
        own.widths.insert(status, 130.0);
        own.widths.entry(GCol::Version.name().to_string()).or_insert(80.0);        // the usual sentence stays whole beside the cores
    }
    own.sparing(&[GCol::Core.name()], room, s)
}

/// The columns as the player set them; in « Moderne » those he never touched are as wide as its larger text and its margins ask.
fn own_columns(ui: &Ui, room: i32, s: Scale) -> crate::columns::Own {
    let mut own = ui.games.columns.clone();
    if ui.modern() {
        for (column, wide) in [(GCol::Title, 240.0), (GCol::System, 122.0), (GCol::Core, 104.0), (GCol::Level, 80.0), (GCol::Version, 88.0), (GCol::Hints, 112.0)] {
            own.widths.entry(column.name().to_string()).or_insert(wide);
        }
        // the conversion's usual sentence whole where the list is wide enough for it; in a narrower one the game's name keeps the room
        const SENTENCE: f32 = 192.0;
        let mut wide = own.clone();
        wide.widths.entry(GCol::Status.name().to_string()).or_insert(SENTENCE);
        let holds = wide.fitting::<GCol>(room, s).iter().any(|(column, _, w)| *column == GCol::Status && *w >= s.px(SENTENCE - 14.0));        // (its margins give a little)
        own.widths.entry(GCol::Status.name().to_string()).or_insert(if holds { SENTENCE } else { 140.0 });
    }
    own
}

pub fn console_entries(ui: &Ui) -> Vec<String> {
    let mut entries = vec![ui.strings.t("all_consoles")];
    entries.extend(ui.system_order.iter().filter_map(|id| ui.systems.get(id)).map(|system| system.label.clone()));
    entries
}

pub fn state_entries(ui: &Ui) -> Vec<String> {
    STATES.iter().map(|key| ui.strings.t(key)).collect()
}

/// The place of the core's line in the card's details, before they are wrapped.
const CORE_LINE: usize = 1;

/// A game's core as the converter names it; None when it is not one of its machine's (« — »).
fn core_of<'a>(ui: &'a Ui, game: &Game) -> Option<&'a CoreName> {
    ui.systems.get(&game.system)?.cores.iter().find(|core| core.name == game.core)
}

/// What more there is to say of a game's core: for one of our own, what it is and the projects whose work is in it (Arthur, 31 December 2026). None
/// for another project's, whose label says whose it is, and for one that is not known.
pub fn core_tip(ui: &Ui, game: &Game) -> Option<String> {
    let core = core_of(ui, game).filter(|core| !core.parts.is_empty())?;
    let credit = ui.strings.f("core_parts", &[("parts", core.parts.join(", ").into())]);
    if core.about.is_empty() {
        return Some(credit);
    }
    Some(format!("{}\n{credit}", ui.strings.f("option_core_hint_core", &[("core", core.name.clone().into()), ("about", ui.strings.t(&core.about).into())])))
}

/// The tooltip of a row's « Core »: its whole name, which the column may cut, then what more there is to say.
pub fn core_cell_tip(ui: &Ui, game: &Game) -> Option<String> {
    core_tip(ui, game).map(|tip| format!("{}\n{tip}", game.core)).or_else(|| core_of(ui, game).map(|core| core.label.clone()))
}

/// The card's details: the console, the release, developer, publisher, genre and players, the summary and its source.
pub fn card_info(ui: &Ui) -> String {
    let games = &ui.games;
    let Some(game) = games.card.key.as_deref().and_then(|key| games.game(key)) else { return String::new() };
    if game.is_bundle() {
        let mut lines = vec![ui.systems.get(&game.system).map_or(game.system.clone(), |system| system.name.clone()),
                             ui.strings.f("bundle_of", &[("count", game.bundle.len().into())]), String::new()];
        lines.extend(game.bundle.iter().enumerate().map(|(index, title)| format!("{}. {title}", index + 1)));
        lines.extend([String::new(), ui.strings.t("bundle_card_saves")]);
        return lines.join("\n");
    }
    let data = &games.card.metadata;
    let mut lines = vec![ui.systems.get(&game.system).map_or(game.system.clone(), |system| system.name.clone()), String::new()];
    if !games.card.firmware.is_empty() {
        lines.insert(1, format!("{}: {}", ui.strings.t("ng_firmware_label"), games.card.firmware));
        if games.card.scores_wait {
            lines.insert(2, ui.strings.t("ng_scores_waiting_card"));
        }
    }
    if !game.android.is_empty() {
        lines.insert(1, ui.strings.t(if game.android == "older" { "android_card_old" } else { "android_card" }));
    }
    if !game.core.is_empty() {
        // with whose it is, and whatever room the list has for its column
        lines.insert(CORE_LINE, format!("{}: {}", ui.strings.t("option_core"), core_of(ui, game).map_or(&game.core, |core| &core.label)));
    }
    let known = !data.obj().is_empty();
    for key in ["release", "developer", "publisher", "genre", "players"] {
        let value = data.get(key).str();
        if !value.is_empty() {
            let label = if key == "release" && data.get("release_scope").str() == "general" { "card_first_release".into() } else { format!("card_{key}") };
            lines.push(format!("{}: {value}", ui.strings.t(&label)));
        }
    }
    if !data.get("description").str().is_empty() {
        lines.extend([String::new(), data.get("description").str().to_string()]);
    } else if known {
        lines.extend([String::new(), ui.strings.t("card_no_summary")]);
    }
    if !data.get("provider").str().is_empty() {
        lines.extend([String::new(), format!("{} · {}", data.get("provider").str(), data.get("language").str()), data.get("license").str().to_string()]);
    }
    if !known {
        lines.push(ui.strings.t("card_info_empty"));
    }
    lines.join("\n")
}

/// A line converting from this page (no card here): how far it is and the time left, in one line like the card's.
fn converting_line(ui: &Ui) -> Option<String> {
    if !(ui.converting && !ui.queue_converting()) || ui.counts.2 == 0 {
        return None;
    }
    let (done, total) = (ui.counts.1, ui.counts.2);
    let mut parts = vec![ui.strings.f("games_converting", &[("done", done.into()), ("total", total.into())]),
                         format!("{} %", done * 100 / total.max(1))];
    let clock = ui.clock_line();
    if !clock.is_empty() {
        parts.push(clock.to_string());
    }
    Some(parts.join("  ·  "))
}

/// The foot's lines, two at most (each drawn on one line): the first says what matters most (a running line's progress, else the page's
/// note, else the chosen game or the hint), the second adds what the first did not (the converter's last line, else the chosen game).
/// `true`: the converter's own words.
fn foot_lines(ui: &Ui) -> Vec<(String, bool)> {
    let games = &ui.games;
    let status = games.status_text(&ui.strings).replace('\n', "  ·  ");
    let chosen = games.chosen().len() == 1;
    let detail = games.detail(&ui.strings).replace('\n', "  ·  ");
    let last = games.log.back().cloned();
    let mut lines: Vec<(String, bool)> = Vec::new();
    if let Some(progress) = converting_line(ui) {
        lines.push((progress, false));
        lines.extend(last.map(|line| (line, true)).or_else(|| (!status.is_empty()).then(|| (status.clone(), false))));
    } else if !status.is_empty() {
        lines.push((status, false));
        lines.extend(last.map(|line| (line, true)).or_else(|| chosen.then(|| (detail.clone(), false))));
    } else if !games.shown.is_empty() {
        lines.push((detail, false));
        lines.extend(last.map(|line| (line, true)));
    }
    lines.truncate(2);
    lines
}

/// The status line's circle turns: a job of this page, or a line that converts.
fn status_turns(ui: &Ui) -> bool {
    // (a scan turns in its own panel)
    ui.games.spinning() && ui.games.scan.as_ref().is_none_or(|scan| !scan.on) || ui.converting && !ui.held && !ui.queue_converting()
}

/// `machines`: the side bar lists them (« Moderne »), no list of them is needed here.
pub fn layout(ui: &Ui, text: &mut Text, s: Scale, area: Rect, narrow: bool, machines: bool) -> GamesLayout {
    let games = &ui.games;
    let mut l = GamesLayout::default();
    // a size of today's page, or the one « Moderne » has in its place
    let modern = ui.modern();
    let size = |today: f32, modern_one: f32| s.px(if modern { modern_one } else { today });
    let field = field_style(s, modern);
    let small = small_style(s, modern);
    let field_h = if modern { s.px(34.0) } else { text.line_height(field) + s.px(8.0) };
    // --- the filters
    l.under = narrow;
    let widest = |text: &mut Text, entries: Vec<String>| entries.iter().map(|entry| text.width(entry, field)).max().unwrap_or(0);
    let console_w = (widest(text, console_entries(ui)) + s.px(32.0)).clamp(s.px(110.0), size(190.0, 206.0));
    let state_w = (widest(text, state_entries(ui)) + s.px(32.0)).clamp(s.px(130.0), size(240.0, 260.0));
    // « Moderne », a narrow page (a small screen's window with the bar opened by hand): the favourites' picture alone, then the lists give of their
    // width, so that the search stays in the window
    let chip_whole = crate::modern::kit::button_width(text, s, &ui.strings.t("favorites_only"), None, true);
    let taken = |console: i32, state: i32, chip: i32| if machines { 0 } else { console + s.px(8.0) } + state + s.px(10.0) + chip + s.px(6.0) + s.px(120.0);
    let chip_w = if modern && !narrow && taken(console_w, state_w, chip_whole) > area.w { field_h } else { chip_whole };
    let (mut console_w, mut state_w) = (console_w, state_w);
    if modern && !narrow {
        let over = (taken(console_w, state_w, chip_w) - area.w).max(0);
        let from_state = over.min(state_w - s.px(130.0));
        state_w -= from_state;
        console_w -= (over - from_state).min(console_w - s.px(110.0));
    }
    let mut x = area.x;
    if !machines {
        l.console = Rect::new(x, area.y, console_w, field_h);
        x += console_w + s.px(8.0);
    }
    l.state = Rect::new(x, area.y, state_w, field_h);
    x += state_w + s.px(10.0);
    let favorites_w = s.px(15.0) + s.px(7.0) + text.width(&ui.strings.t("favorites_only"), field) + s.px(4.0);
    l.favorites = Rect::new(x, area.y + (field_h - s.px(15.0).max(text.line_height(field))) / 2, favorites_w, s.px(15.0).max(text.line_height(field)));
    if modern {
        l.favorites = Rect::new(x - s.px(2.0), area.y, chip_w, field_h);
        x += chip_w + s.px(6.0);
    } else {
        x += favorites_w + s.px(14.0);
    }
    // « Moderne » says it in the field itself
    let label_w = if modern { -s.px(6.0) } else { text.width(&ui.strings.t("search"), field) };
    l.search_label = (x, area.y + (field_h - text.line_height(field)) / 2);
    x += label_w + s.px(6.0);
    let summary = games.summary(&ui.strings);
    let summary_w = text.width(&summary, small);
    let right = area.right();
    let least = s.px(140.0);
    let summary_room = (right - x - least - s.px(12.0)).clamp(0, summary_w);
    // « Moderne » counts the games beside the page's name: here whole, or not at all
    let summary_room = if modern && summary_room < summary_w { 0 } else { summary_room };
    l.search = Rect::new(x, area.y, (right - x - if summary_room > 0 { summary_room + s.px(12.0) } else { 0 }).max(s.px(60.0)), field_h);
    if modern {
        l.search.w = l.search.w.min(s.px(340.0));
    }
    l.summary = Rect::new(right - summary_room, area.y, summary_room, field_h);
    // an upright window has the two lists on a line, the favourites and the search on the next
    let filters_h = if l.under {
        let half = (area.w - s.px(8.0)) / 2;
        l.console = Rect::new(area.x, area.y, half, field_h);
        l.state = Rect::new(area.x + half + s.px(8.0), area.y, area.w - half - s.px(8.0), field_h);
        let down = field_h + s.px(8.0);
        let shift = l.favorites.x - area.x;
        let shift = if modern { l.favorites.x - area.x } else { shift };
        l.favorites = Rect::new(area.x, l.favorites.y + down, l.favorites.w, l.favorites.h);
        l.search_label = (l.search_label.0 - shift, l.search_label.1 + down);
        let x = l.search_label.0 + label_w + s.px(6.0);
        l.search = Rect::new(x, area.y + down, (right - x).max(s.px(60.0)), field_h);
        l.summary = Rect::default();
        down + field_h
    } else {
        field_h
    };
    // --- the foot: two small lines at most, each on one line (Arthur, 15 December 2026)
    let status_room = area.w - s.px(22.0);
    let foot = foot_lines(ui);
    let mono = Style::mono(s.pt(8.0));
    let line = text.line_height(small).max(text.line_height(mono));
    l.status_lines = foot.iter().map(|(words, own)| text.elide(words, status_room, if *own { mono } else { small })).collect();
    l.foot_mono = foot.iter().map(|(_, own)| *own).collect();
    let status_h = l.status_lines.len() as i32 * line;
    l.status = Rect::new(area.x, area.bottom() - status_h, area.w, status_h);
    l.detail_y = l.status.y;
    let mut body_bottom = l.status.y - s.px(if status_h > 0 { 8.0 } else { 4.0 });
    l.scan = crate::scan::layout(ui, text, s, Rect::new(area.x, area.y, area.w, body_bottom - area.y));
    if let Some(panel) = &l.scan {
        body_bottom = panel.rect.y - s.px(8.0);
    }
    // --- the list and the card side by side
    let top = area.y + filters_h + size(8.0, 12.0);
    let height = (body_bottom - top).max(s.px(80.0));
    let gap = s.px(CARD_GAP);
    l.card_edge = area.right();
    let (_, least, usual) = Grip::Card.sizes();
    let beside = if ui.multi.open { PANE_EASE } else { LIST_LEAST };
    // never wider than usual: the player makes it narrower (Arthur, 14 December 2026)
    l.card_most = (area.w - gap - s.px(beside)).min(s.px(usual)).max(s.px(least));
    // beside the bar the page is narrower: the cover takes less until the player says otherwise
    let usual = if !modern { usual } else if area.w < s.px(900.0) { 236.0 } else { 300.0 };
    let wanted = if games.card_width > 0.0 { games.card_width } else { usual };
    let card_w = if games.card_closed { 0 } else { s.px(wanted).clamp(s.px(least), l.card_most) };
    l.table = Rect::new(area.x, top, area.w - card_w - if games.card_closed { s.px(CARD_TAB) } else { gap }, height);
    l.card_handle = Rect::new(l.table.right(), top, area.right() - card_w - l.table.right(), height);
    l.card = Rect::new(l.card_handle.right(), top, card_w, height);
    if l.under {
        let card_h = if games.card_closed { 0 } else { s.px(CARD_UNDER).min(height / 3) };
        l.table = Rect::new(area.x, top, area.w, height - card_h);
        l.card = Rect::new(area.x, l.table.bottom(), area.w, card_h);
    }
    let (list_h, handle, pane, most) = crate::mp_pane::place(ui.multi, s, l.table);
    l.table.h = list_h;
    (l.multi_handle, l.multi, l.multi_most) = (handle, pane, most);
    if l.under {
        // at the end of the multiplayer pane's handle, a chevron that opens and closes the card (grip.rs, `grip_press`)
        let w = s.px(48.0);
        l.multi_handle.w -= w;
        l.card_handle = Rect::new(l.multi_handle.right(), handle.y, w, handle.h);
    }
    let bar = s.px(12.0);
    let inner = l.table.inset(1, 1);
    l.heading = Rect::new(inner.x, inner.y, inner.w - bar, size(26.0, 36.0));
    l.body = Rect::new(inner.x, inner.y + l.heading.h, inner.w - bar, inner.h - l.heading.h);
    l.bar = Rect::new(inner.right() - bar, l.body.y, bar, l.body.h);
    // closer in a low list, to show more than two games
    l.row = size(24.0, if l.body.h < s.px(4.0 * 38.0) { 30.0 } else { 38.0 });
    l.rows_shown = (l.body.h / l.row.max(1)).max(1) as usize;
    l.columns = place_columns(ui, text, l.heading.w, s, l.under);
    // --- the card: its title, its cover at the pane's width, its details, the notice and the buttons
    if games.card_closed {
        return l;
    }
    // a bundle has no box art nor details to look for: its card has no buttons
    let bundle = games.card.key.as_deref().and_then(|key| games.game(key)).is_some_and(Game::is_bundle);
    if l.under {
        card_under(ui, text, s, &mut l);
        if bundle {
            l.card_buttons.clear();
        }
        return l;
    }
    let c = l.card;
    l.card_text = c.x;
    let title = title_style(s, modern);
    let title_text = games.card.key.as_deref().and_then(|key| games.game(key)).map_or_else(|| ui.strings.t("card_select"), |game| game.title.clone());
    let mut title_lines = text.wrap(&title_text, c.w, title);
    if title_lines.len() > 2 {
        title_lines.truncate(2);
        let last = title_lines.pop().unwrap_or_default();
        title_lines.push(text.elide(&format!("{last} …"), c.w, title));
    }
    let title_h = title_lines.len() as i32 * text.line_height(title);
    l.card_title = title_lines;
    // two buttons a line where their words hold, else one
    let (button_h, between) = (size(26.0, 34.0), size(4.0, 8.0));
    let beside = size(6.0, 8.0);
    let half = (c.w - beside) / 2;
    let widest = ["card_choose_cover", "card_find_cover"].iter().map(|key| text.width(&ui.strings.t(key), small)).max().unwrap_or(0);
    let lines = if widest + s.px(12.0) <= half { 2 } else { 3 };
    let buttons_top = c.bottom() - lines * button_h - (lines - 1) * between;
    let at = |line: i32| buttons_top + line * (button_h + between);
    l.card_buttons = if lines == 2 {
        vec![(CardBtn::Choose, Rect::new(c.x, at(0), half, button_h)),
             (CardBtn::Find, Rect::new(c.x + half + beside, at(0), c.w - half - beside, button_h)), (CardBtn::Fetch, Rect::new(c.x, at(1), c.w, button_h))]
    } else {
        [CardBtn::Choose, CardBtn::Find, CardBtn::Fetch].into_iter().zip(0..).map(|(btn, line)| (btn, Rect::new(c.x, at(line), c.w, button_h))).collect()
    };
    let mut notice = if games.card.message.is_empty() { Vec::new() } else { text.wrap(&games.card.message, c.w, small) };
    notice.truncate(3);
    let notice_h = if notice.is_empty() { 0 } else { notice.len() as i32 * text.line_height(small) + s.px(4.0) };
    l.notice_y = buttons_top - notice_h;
    l.notice = notice;
    // the cover as wide as the pane, never larger than it is nor than what five lines of details leave (two in a low window); the
    // details take the rest
    let small_line = text.line_height(small).max(1);
    let cover_top = c.y + title_h + s.px(8.0);
    let room = |lines: i32| l.notice_y - s.px(16.0) - lines * small_line - cover_top;
    let room = if room(5) >= s.px(160.0) { room(5) } else { room(2).max(s.px(60.0)) };
    let (w, h) = games.card.cover.as_ref().map_or((c.w, room.min(c.w * 3 / 5)), |cover| cover_size(cover, c.w, room));
    l.cover = Rect::new(c.x + (c.w - w) / 2, cover_top, w, h);
    let info_y = cover_top + h + s.px(10.0);
    let lines = ((l.notice_y - s.px(6.0) - info_y) / small_line).max(0);
    l.info = Rect::new(c.x, info_y, c.w, lines * small_line);
    if bundle {
        l.card_buttons.clear();
    }
    l
}

/// The card of an upright window: the cover at the left, as high as the band; the title, the details, the notice and the three buttons on a
/// line beside it.
fn card_under(ui: &Ui, text: &mut Text, s: Scale, l: &mut GamesLayout) {
    let modern = ui.modern();
    let (games, c, small) = (&ui.games, l.card, small_style(s, modern));
    let cover_w = c.w * 3 / 10;
    let (w, h) = games.card.cover.as_ref().map_or((cover_w, c.h.min(cover_w * 4 / 3)), |cover| cover_size(cover, cover_w, c.h));
    l.cover = Rect::new(c.x + (cover_w - w) / 2, c.y, w, h);
    l.card_text = c.x + cover_w + s.px(12.0);
    let room = c.right() - l.card_text;
    let title = title_style(s, modern);
    let words = games.card.key.as_deref().and_then(|key| games.game(key)).map_or_else(|| ui.strings.t("card_select"), |game| game.title.clone());
    l.card_title = vec![text.elide(&words, room, title)];
    // the buttons as wide as their words need; two lines where one does not hold them
    let (button_h, between) = if modern { (s.px(32.0), s.px(8.0)) } else { (s.px(26.0), s.px(4.0)) };
    let wide = [(CardBtn::Choose, "card_choose_cover"), (CardBtn::Find, "card_find_cover"), (CardBtn::Fetch, "card_fetch_info")]
        .map(|(btn, key)| (btn, text.width(&ui.strings.t(key), Style { bold: true, ..small }) + s.px(16.0)));
    let total = wide.iter().map(|(_, w)| w).sum::<i32>() + 2 * between;
    let bottom = c.bottom() - button_h;
    let top = if total <= room {
        let (mut x, more) = (l.card_text, (room - total) / 3);
        for (index, (btn, w)) in wide.into_iter().enumerate() {
            let w = if index == 2 { c.right() - x } else { w + more };
            l.card_buttons.push((btn, Rect::new(x, bottom, w, button_h)));
            x += w + between;
        }
        bottom
    } else {
        let half = (room - between) / 2;
        let first = bottom - button_h - between;
        l.card_buttons = vec![(CardBtn::Choose, Rect::new(l.card_text, first, half, button_h)),
                              (CardBtn::Find, Rect::new(l.card_text + half + between, first, room - half - between, button_h)),
                              (CardBtn::Fetch, Rect::new(l.card_text, bottom, room, button_h))];
        first
    };
    let line = text.line_height(small).max(1);
    let mut notice = if games.card.message.is_empty() { Vec::new() } else { text.wrap(&games.card.message, room, small) };
    notice.truncate(2);
    l.notice_y = top - s.px(4.0) - notice.len() as i32 * line;
    l.notice = notice;
    let info_y = c.y + text.line_height(title) + s.px(4.0);
    l.info = Rect::new(l.card_text, info_y, room, ((l.notice_y - s.px(4.0) - info_y) / line).max(0) * line);
}

/// The size a cover is drawn at in `room`: whole, its own shape, never larger than it is.
fn cover_size(cover: &Image, w: i32, h: i32) -> (i32, i32) {
    let fit = (w as f64 / cover.width as f64).min(h as f64 / cover.height as f64).min(1.0);
    (((cover.width as f64 * fit).round() as i32).max(1), ((cover.height as f64 * fit).round() as i32).max(1))
}

// --- hits -----------------------------------------------------------------------------------------------------------------

pub fn hit(ui: &Ui, l: &GamesLayout, x: i32, y: i32) -> Option<Target> {
    if l.console.contains(x, y) {
        return Some(Target::GConsole);
    }
    if l.state.contains(x, y) {
        return Some(Target::GState);
    }
    if l.favorites.contains(x, y) {
        return Some(Target::GFavorites);
    }
    if l.search.contains(x, y) {
        return Some(Target::GSearch);
    }
    if l.heading.contains(x, y) {
        let placed: Vec<(i32, i32)> = l.columns.iter().map(|&(_, at, w)| (at, w)).collect();
        if let Some(edge) = crate::columns::edge_at(&placed, l.heading.x, x, crate::columns::near(l.heading.h)) {
            return Some(Target::GHeadingEdge(edge));
        }
        let column = l.columns.iter().position(|&(_, at, w)| x >= l.heading.x + at && x < l.heading.x + at + w)?;
        return Some(Target::GHeading(column));
    }
    if l.bar.contains(x, y) {
        return Some(Target::GBar);
    }
    if l.body.contains(x, y) {
        let index = ui.games.first + ((y - l.body.y) / l.row.max(1)) as usize;
        return Some(if index < ui.games.shown.len() { Target::GRow(index) } else { Target::GEmpty });
    }
    if let Some(panel) = l.scan.as_ref().filter(|panel| panel.rect.contains(x, y)) {
        return panel.buttons.iter().find(|(_, rect)| rect.contains(x, y)).map(|(hit, _)| Target::Scan(*hit));
    }
    if l.multi_handle.contains(x, y) {
        return Some(Target::Grip(Grip::Multi));
    }
    if l.multi.contains(x, y) {
        return Some(Target::Multi);
    }
    if l.card_handle.contains(x, y) {
        return Some(Target::Grip(Grip::Card));
    }
    if let Some((btn, _)) = l.card_buttons.iter().find(|(_, rect)| rect.contains(x, y)) {
        return Some(Target::Card(*btn));
    }
    if l.info.contains(x, y) {
        return Some(if ui.games.card.core_at.contains(x, y) { Target::CardCore } else { Target::CardInfo });
    }
    None
}

// --- drawing --------------------------------------------------------------------------------------------------------------

pub fn paint(ui: &mut Ui, l: &GamesLayout, p: &mut Paint) {
    let pal = p.pal;
    let modern = p.modern();
    let field = field_style(p.s, modern);
    let small = small_style(p.s, modern);
    // the filters
    let consoles = console_entries(ui);
    let states = state_entries(ui);
    for (target, rect, value) in [(Target::GConsole, l.console, consoles.get(ui.games.console).cloned().unwrap_or_default()),
                                  (Target::GState, l.state, states.get(ui.games.state).cloned().unwrap_or_default())] {
        if rect.is_empty() {
            continue;
        }
        let state = State { hover: ui.hover == Some(target), ..State::default() };
        p.dropdown_field(rect, &value, field, state, pal.field);
    }
    let state = State { hover: ui.hover == Some(Target::GFavorites), ..State::default() };
    if modern {
        p.chip(l.favorites, crate::modern::pictures::Thin::Star, &ui.strings.t("favorites_only"), ui.games.favorites, state);
    } else {
        p.check_box(l.favorites, &ui.strings.t("favorites_only"), ui.games.favorites, field, state);
    }
    if !modern {
        p.text.draw(p.c, &ui.strings.t("search"), l.search_label.0, l.search_label.1, field, pal.text);
    }
    let state = State { hover: ui.hover == Some(Target::GSearch), ..State::default() };
    let search = ui.games.search.clone();
    p.text_field(l.search, &search, false, field, state, ui.games.editing.as_mut());
    if modern && search.is_empty() {
        let pad = crate::form::field_pad(p.s, modern);
        let words = Rect::new(l.search.x + pad + p.px(2.0), l.search.y, l.search.w - pad - p.px(34.0), l.search.h);
        p.text_left(words, &ui.strings.t("search"), field, pal.disabled);
        p.thin(crate::modern::pictures::Thin::Search, pal.muted, 16.0, (l.search.right() - p.px(18.0), l.search.centre().1));
    }
    if l.summary.w > 0 {
        let summary = ui.games.summary(&ui.strings);
        let line = p.text.line_height(small);
        p.text_right(l.summary.right(), l.summary.y + (l.summary.h - line) / 2, l.summary.w, &summary, small, pal.muted);
    }
    paint_list(ui, l, p);
    crate::grip::paint(ui, Grip::Multi, l.multi_handle, p);
    if !l.multi.is_empty() {
        crate::mp_pane::paint(ui, l.multi, p);
    }
    paint_card(ui, l, p);
    if let Some(panel) = &l.scan {
        crate::scan::paint(ui, panel, p);
    }
    // the foot: two small lines at most; the circle turns before the first while this page works
    let small = small_style(p.s, modern);
    let mono = Style::mono(p.s.pt(8.0));
    let line = p.text.line_height(small).max(p.text.line_height(mono));
    if status_turns(ui) && !l.status_lines.is_empty() {
        p.spinner((l.status.x + p.px(7.0), l.status.y + line / 2), p.px(6.0) as f32 - p.s.0, ui.spin, pal.gold);
    }
    let mut y = l.status.y;
    for (text, own) in l.status_lines.iter().zip(&l.foot_mono) {
        p.text.draw(p.c, text, l.status.x + p.px(22.0), y, if *own { mono } else { small }, pal.muted);
        y += line;
    }
}

fn paint_list(ui: &Ui, l: &GamesLayout, p: &mut Paint) {
    let (pal, modern) = (p.pal, p.modern());
    let style = p.body();
    let under = p.list_ground(l.table, pal.border);
    let captions: Vec<(String, i32, i32)> = l.columns.iter().map(|&(column, at, w)| {
        (if column == GCol::Favorite { String::new() } else { ui.strings.t(column.words()) }, at, w)
    }).collect();
    let hovered = match ui.hover { Some(Target::GHeading(index)) => Some(index), _ => None };
    let sorted = ui.games.sort.or(Some((GCol::Title, false)))
        .and_then(|(column, reverse)| l.columns.iter().position(|(c, _, _)| *c == column).map(|at| (at, reverse)));
    paint_heading(p, l.heading, l.bar, &captions, hovered, sorted);
    // the favourite's caption is a star, drawn
    if let Some(&(_, at, w)) = l.columns.iter().find(|(column, _, _)| *column == GCol::Favorite) {
        let size = p.px(13.0);
        p.icon(Icon::Star, pal.gold, size, false, (l.heading.x + at + w / 2, l.heading.y + l.heading.h / 2));
    }
    let games = &ui.games;
    let body = l.body;
    let row_h = l.row;
    let pad = p.px(cell_pad(modern));
    let star = p.px(if modern { 16.0 } else { 13.0 });
    let small_star = p.px(if modern { 13.0 } else { 11.0 });
    // no scrollbar there: « Moderne »'s rows go to the card's edge
    let scrolls = games.shown.len() > l.rows_shown;
    let wide = if modern && !scrolls { Rect { w: body.w + l.bar.w, ..body } } else { body };
    p.c.clipped(wide, |c| {
        let mut paint = Paint { c, text: p.text, icons: p.icons, pal, s: p.s };
        for slot in 0..=l.rows_shown {
            let index = games.first + slot;
            let Some(game) = games.shown_game(index) else { break };
            let rect = Rect::new(body.x, body.y + slot as i32 * row_h, wide.w, row_h);
            let (tint, ink) = match game.row_tag() {
                "new_hints" | "reportless" => (Some(pal.tint_new), pal.gold_hover),
                "fallback" | "changed" | "unreadable" => (Some(pal.tint_bad), pal.error),
                "missing" => (Some(pal.field), pal.disabled),
                "covered" => (Some(pal.tint_covered), pal.success),
                _ => (None, pal.text),
            };
            let chosen = games.selected.contains(&game.key);
            if modern {
                if let Some(tint) = tint.filter(|_| !chosen) {
                    paint.c.fill(rect, tint);
                }
                paint.row_ground(rect, chosen, ui.hover == Some(Target::GRow(index)), false);
                if chosen {
                    let mark = Rect::new(rect.x, rect.y + paint.px(9.0), paint.px(3.0).max(2), rect.h - paint.px(18.0));
                    paint.filled(mark, 1.5, pal.gold);
                }
            } else if chosen {
                // a gold edge sets the selection apart from the rows tinted by their state
                paint.c.fill(rect, pal.selected);
                paint.c.fill(Rect::new(rect.x, rect.y, paint.px(3.0), rect.h), pal.gold);
            } else if ui.hover == Some(Target::GRow(index)) {
                paint.c.fill(rect, pal.hover);
            } else if let Some(tint) = tint {
                paint.c.fill(rect, tint);
            } else if index % 2 == 1 {
                paint.c.fill(rect, pal.odd_row);
            }
            for &(column, at, w) in &l.columns {
                let cell = Rect::new(rect.x + at, rect.y, w, rect.h);
                match column {
                    GCol::Favorite if game.is_bundle() => {}
                    GCol::Favorite => {
                        let (icon, colour) = if game.favorite { (Icon::Star, pal.gold) } else { (Icon::StarOutline, pal.muted) };
                        paint.icon(icon, colour, star, false, cell.centre());
                    }
                    GCol::Level => {
                        let lit = game.stars();
                        if lit > 0 {
                            for number in 0..3u8 {
                                let (icon, colour) = if number < lit { (Icon::Star, pal.gold) } else { (Icon::StarOutline, pal.muted) };
                                let cx = cell.x + pad + small_star / 2 + number as i32 * (small_star + paint.px(1.0));
                                if cx + small_star / 2 <= cell.right() {
                                    paint.icon(icon, colour, small_star, false, (cx, cell.y + cell.h / 2));
                                }
                            }
                        }
                    }
                    _ => {
                        let mut value = cell_text(game, column, &ui.strings, &ui.systems);
                        if column == GCol::System && paint.text.width(&value, style) > w - 2 * pad {
                            if let Some(system) = ui.systems.get(&game.system) {
                                value = system.label.clone();       // the short name rather than a cut one
                            }
                        }
                        // its Android version, at the name's end
                        let kept = if column == GCol::Title { crate::phone::paint_kept(&mut paint, &game.android, cell.x + w - pad, cell) } else { 0 };
                        // a title cut short keeps what tells it from its namesake (« … (2P) »): the title is cut, not the difference
                        let head = game.title.strip_suffix(game.tag.as_str()).filter(|_| !game.tag.is_empty());
                        if let Some(head) = head.filter(|_| column == GCol::Title && paint.text.width(&value, style) > w - 2 * pad - kept) {
                            let room = w - 2 * pad - kept - paint.text.width(&game.tag, style);
                            value = format!("{}{}", paint.text.elide(head, room, style), game.tag);
                        }
                        let (mut x, mut ink) = (cell.x + pad, ink);
                        if modern && !matches!(column, GCol::Title | GCol::System) && ink == pal.text {
                            ink = pal.muted;
                        }
                        if game.is_bundle() {
                            if game.status != "missing" && column != GCol::Title {
                                ink = pal.muted;
                            }
                            if column == GCol::Title {
                                let under = if games.selected.contains(&game.key) { pal.selected } else { pal.field };
                                x += crate::bundle::paint_mark(&mut paint, x, cell, under);
                            }
                        }
                        paint.text_left(Rect::new(x, cell.y, cell.x + w - pad - x - kept, cell.h), &value, style, ink);
                    }
                }
            }
        }
    });
    p.scrollbar(l.bar, games.first as f32, l.rows_shown as f32, games.shown.len() as f32, ui.hover == Some(Target::GBar));
    p.list_end(l.table, under);
    if games.shown.is_empty() {
        let hint = p.body();
        let words = if games.loaded { ui.strings.t("compiled_empty") } else { ui.strings.t("scanning_games") };
        let line = p.text.line_height(hint);
        let lines = p.text.wrap(&words, body.w - p.px(40.0), hint);
        let mut y = body.y + (body.h - lines.len() as i32 * line) / 2;
        for text in &lines {
            p.text_centred(Rect::new(body.x, y, body.w, line), text, hint, pal.muted);
            y += line;
        }
    }
}

/// The cover's handle; the cover closed, a tab at the window's edge that opens it again.
fn paint_card_handle(ui: &Ui, l: &GamesLayout, p: &mut Paint) {
    if l.under {
        let (x, y) = l.card_handle.centre();
        let (x, y, dx) = (x as f32, y as f32, p.px(6.0) as f32);
        let dy = p.px(2.0) as f32 * if ui.games.card_closed { -1.0 } else { 1.0 };
        for end in [-dx, dx] {
            p.c.line((x + end, y - dy), (x, y + dy), p.px(2.0).max(1) as f32, p.pal.gold);
        }
        return;
    }
    if !ui.games.card_closed {
        let side = Rect::new(l.card_handle.x, l.card_handle.y, p.px(CARD_GRIP), l.card_handle.h);
        return crate::grip::paint(ui, Grip::Card, side, p);
    }
    let pal = p.pal;
    let lit = ui.hover == Some(Target::Grip(Grip::Card)) || ui.gripped == Some(Grip::Card);
    let cy = l.card_handle.centre().1;
    let tab = Rect::new(l.card_handle.x + p.px(4.0), cy - p.px(30.0), l.card_handle.w - p.px(4.0), p.px(60.0));
    p.button_face(tab, Look::Plain, State { hover: lit, ..State::default() });
    let (x, y) = (tab.centre().0 as f32, tab.centre().1 as f32);
    let (dx, dy) = (p.px(2.0) as f32, p.px(5.0) as f32);
    for end in [-dy, dy] {
        p.c.line((x + dx, y + end), (x - dx, y), p.px(1.5).max(1) as f32, pal.gold);
    }
}

fn paint_card(ui: &mut Ui, l: &GamesLayout, p: &mut Paint) {
    paint_card_handle(ui, l, p);
    if ui.games.card_closed {
        return;
    }
    let pal = p.pal;
    let modern = p.modern();
    let small = small_style(p.s, modern);
    let title = title_style(p.s, modern);
    let title_line = p.text.line_height(title);
    let mut y = l.card.y;
    for text in &l.card_title {
        p.text.draw(p.c, text, l.card_text, y, title, pal.text);
        y += title_line;
    }
    // the cover on the window's own colour; « No cover » otherwise
    let card = &mut ui.games.card;
    if let Some(cover) = &card.cover {
        let (w, h) = cover_size(cover, l.cover.w, l.cover.h);
        if card.scaled.as_ref().is_none_or(|(sw, sh, _)| (*sw, *sh) != (w, h)) {
            card.scaled = Some((w, h, crate::png::resize(cover, w as usize, h as usize)));
        }
        if let Some((w, h, image)) = &card.scaled {
            let at = Rect::new(l.cover.x + (l.cover.w - w) / 2, l.cover.y + (l.cover.h - h) / 2, *w, *h);
            let under = modern.then(|| p.c.corners_under(at, p.px(8.0)));
            p.c.image(image, at.x, at.y);
            if let Some(under) = under {
                p.c.round_off(&under);
            }
        }
    } else if card.key.is_some() && card.message.is_empty() {
        if modern {
            // the place of a cover, its words under a picture of one
            p.boxed(l.cover, 12.0, pal.subtle_border, pal.field);
            let (x, y) = l.cover.centre();
            p.thin(crate::modern::pictures::Thin::Image, pal.disabled, 28.0, (x, y - p.px(12.0)));
            let room = l.cover.w - 2 * p.px(10.0);
            let line = p.text.line_height(small);
            for (row, words) in p.text.wrap(&ui.strings.t("card_no_cover"), room, small).iter().take(2).enumerate() {
                p.text_centred(Rect::new(l.cover.x + p.px(10.0), y + p.px(6.0) + row as i32 * line, room, line), words, small, pal.disabled);
            }
        } else {
            p.text_centred(l.cover, &ui.strings.t("card_no_cover"), p.ui(9.0), pal.disabled);
        }
    }
    // the details: a few quiet lines, scrolled by the wheel or by themselves
    let info = card_info(ui);
    let lines = p.text.wrap(&info, l.info.w, small);
    let line = p.text.line_height(small);
    let shown = (l.info.h / line.max(1)).max(0) as usize;
    // the line of its core: lighter under the pointer, since it has more to say
    let game = ui.games.card.key.as_deref().and_then(|key| ui.games.game(key)).filter(|game| !game.is_bundle() && core_tip(ui, game).is_some());
    let mut above = info.splitn(CORE_LINE + 2, '\n').take(CORE_LINE + 1).map(|words| p.text.wrap(words, l.info.w, small).len());
    let core = game.map_or(0..0, |_| {
        let start = above.by_ref().take(CORE_LINE).sum::<usize>();
        start..start + above.next().unwrap_or(0)
    });
    let lit = ui.hover == Some(Target::CardCore);
    let card = &mut ui.games.card;
    card.info_lines = if shown == 0 { 0 } else { lines.len().saturating_sub(shown) };
    card.info_first = card.info_first.min(card.info_lines);
    let first = card.info_first;
    let seen = core.start.max(first)..core.end.min(first + shown);
    card.core_at = if seen.is_empty() { Rect::default() } else {
        let wide = lines[seen.clone()].iter().map(|words| p.text.width(words, small)).max().unwrap_or(0);
        Rect::new(l.info.x, l.info.y + (seen.start - first) as i32 * line, wide, seen.len() as i32 * line)
    };
    p.c.clipped(l.info, |c| {
        let mut y = l.info.y;
        for (at, text) in lines.iter().enumerate().skip(first).take(shown) {
            p.text.draw(c, text, l.info.x, y, small, if lit && core.contains(&at) { pal.text } else { pal.muted });
            y += line;
        }
    });
    let mut y = l.notice_y;
    for text in &l.notice {
        p.text.draw(p.c, text, l.card_text, y, small, pal.muted);
        y += line;
    }
    let card = &ui.games.card;
    let enabled = card.key.is_some() && !card.pending && ui.games.info.is_none();
    for (btn, rect) in &l.card_buttons {
        let (label, primary) = match btn {
            CardBtn::Choose => (ui.strings.t("card_choose_cover"), false),
            CardBtn::Find => (ui.strings.t("card_find_cover"), false),
            CardBtn::Fetch if ui.games.info.is_some() => (ui.strings.t("stop"), true),
            CardBtn::Fetch => (ui.strings.t("card_fetch_info"), true),
        };
        let usable = if *btn == CardBtn::Fetch && ui.games.info.is_some() { true } else { enabled };
        let state = State { hover: ui.hover == Some(Target::Card(*btn)), disabled: !usable, ..State::default() };
        p.button_face(*rect, Look::Plain, state);
        let style = if primary && !modern { Style::bold(p.s.pt(8.0)) } else { small };
        let ink = if usable { pal.text } else { pal.disabled };
        p.text_centred(rect.inset(p.px(4.0), 0), &label, style, ink);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn game(title: &str, system: &str, status: &str, favorite: bool) -> Game {
        Game { key: format!("/g/{title}"), title: title.into(), system: system.into(), status: status.into(), favorite,
               identity: "ab".repeat(32), ..Game::default() }
    }

    #[test]
    fn statuses_and_attention_follow_compiled_games_view() {
        let mut row = game("A", "nes", "no_hints", false);
        assert_eq!(row.status_key(), "game_no_hints");
        assert!(!row.attention());
        row.reportless = true;
        assert_eq!(row.status_key(), "game_reportless");
        assert!(row.attention());
        row.reportless = false;
        row.rebuilt = true;
        assert_eq!(row.status_key(), "game_rebuilt");
        row.status = "fallback".into();
        assert_eq!(row.status_key(), "game_fallback");
        assert!(row.attention());
        // Only the cartridge chip interpreted: said, never an alarm.
        let chip = game("B", "snes", "chip", false);
        assert_eq!(chip.status_key(), "game_chip");
        assert!(!chip.attention());
    }

    #[test]
    fn a_need_the_report_names_stays_in_the_conversion_column() {
        let row = Game::from_json(&Json::parse(r#"{"status":"covered","missing_hardware":["digital_video"]}"#).unwrap());
        let cell = cell_text(&row, GCol::Status, &Strings::default(), &HashMap::new());
        assert_eq!(cell, "game_covered · missing_digital_video");
        let row = Game::from_json(&Json::parse(r#"{"status":"no_hints","core":"RR-Chips"}"#).unwrap());
        // the core has its column, and is not said twice
        assert_eq!([GCol::Core, GCol::Status].map(|column| cell_text(&row, column, &Strings::default(), &HashMap::new())), ["RR-Chips", "game_no_hints"]);
    }

    /// The Play view at `size`, the cover `width` units wide (0: the usual), a cover of `cover` pixels, in `language`.
    fn play(text: &mut Text, size: (i32, i32), scale: f32, width: f32, closed: bool, cover: Option<(usize, usize)>, words: Strings) -> (Ui, GamesLayout, i32) {
        let mut ui = Ui::new();
        ui.ready = true;
        ui.strings = words;
        ui.games.open = true;
        ui.games.list = vec![game("Alex Kidd in Miracle World", "sms", "no_hints", false)];
        ui.games.card.key = Some(ui.games.list[0].key.clone());
        ui.games.card.cover = cover.map(|(w, h)| Image { width: w, height: h, pixels: vec![0; w * h] });
        ui.games.card_width = width;
        ui.games.card_closed = closed;
        let l = crate::view::layout(&ui, text, Scale(scale), size).games.unwrap();
        let widest = l.card_buttons.iter().map(|(btn, rect)| {
            let key = match btn { CardBtn::Choose => "card_choose_cover", CardBtn::Find => "card_find_cover", CardBtn::Fetch => "card_fetch_info" };
            let style = if *btn == CardBtn::Fetch { Style::bold(Scale(scale).pt(8.0)) } else { small_style(Scale(scale), false) };
            text.width(&ui.strings.t(key), style) - rect.w
        }).max().unwrap_or(0);
        (ui, l, widest)
    }

    #[test]
    fn the_count_is_the_footer_s_and_an_empty_status_takes_no_line() {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let (mut ui, nothing, _) = play(&mut text, (1120, 940), 1.0, 0.0, false, None, Strings::default());
        assert_eq!(nothing.status_lines, ["compiled_empty"]);
        assert_eq!(ui.games.count_text(&ui.strings), "", "no game: the sentence says so, no « 0 games » beside it");
        ui.games.shown = vec![0];
        assert_eq!((ui.games.status_text(&ui.strings), ui.games.count_text(&ui.strings)), (String::new(), "games_count_one".into()));
        let l = crate::view::layout(&ui, &mut text, Scale(1.0), (1120, 940)).games.unwrap();
        // no note: the foot's one line is the chosen game, or the hint; never more than two small lines (Arthur, 15 December 2026)
        assert_eq!(l.status_lines.len(), 1);
        assert!(l.table.bottom() >= nothing.table.bottom(), "the list keeps its room");
        for _ in 0..4 {
            ui.games.log_line("[sms] Wonder Boy : Converted (98 % native)");
        }
        ui.games.note = Some("a note long enough to wrap twice or more at this width ".repeat(8));
        let busy = crate::view::layout(&ui, &mut text, Scale(1.0), (1120, 940)).games.unwrap();
        assert_eq!((busy.status_lines.len(), busy.foot_mono.clone()), (2, vec![false, true]), "the note on one line, the converter's last line");
        ui.games.log.clear();
        ui.games.note = Some("a passing note".into());
        assert_eq!(ui.games.count_text(&ui.strings), "games_count_one", "a note never hides the count");
        assert_eq!(crate::view::layout(&ui, &mut text, Scale(1.0), (1120, 940)).games.unwrap().status_lines, ["a passing note"]);
        (ui.games.note, ui.games.state) = (None, EXPLORE);
        assert_eq!(ui.games.count_text(&ui.strings), "", "« Games to explore » counts in its own sentence");
    }

    #[test]
    fn the_cover_and_its_buttons_hold_at_every_width_scale_and_language() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut text = Text::load(&root.join("assets"), false).unwrap();
        for language in ["en", "fr", "it", "es", "de", "ja", "ru", "zh"] {
            for scale in [1.0, 1.25, 1.5, 2.0] {
                for (w, h) in [(1060, 530), (1120, 940), (1920, 1080)] {
                    let size = ((w as f32 * scale) as i32, (h as f32 * scale) as i32);
                    for width in [100.0, 0.0, 240.0, 4000.0] {
                        // the words at the narrowest in every language, the shapes in one
                        let covers: &[Option<(usize, usize)>] = if language == "fr" { &[None, Some((512, 362)), Some((300, 900))] } else { &[None] };
                        if language != "fr" && (width != 100.0 || w != 1060) {
                            continue;
                        }
                        for &cover in covers {
                            let (_, l, over) = play(&mut text, size, scale, width, false, cover, Strings::of_repository(language));
                            let at = format!("{language} {size:?} {width}");
                            assert!(over < 0, "a button's words are {over} past it: {at}");
                            assert!(l.table.w >= Scale(scale).px(LIST_LEAST) - 1 || l.card.w <= Scale(scale).px(Grip::Card.sizes().1) , "the list: {at}");
                            assert!(l.card.w >= Scale(scale).px(Grip::Card.sizes().1) && l.card.right() == l.card_edge, "{at}");
                            assert!(l.card.w <= Scale(scale).px(Grip::Card.sizes().2), "never wider than usual: {at}");
                            assert!(l.table.right() <= l.card_handle.x && l.card_handle.right() <= l.card.x, "{at}");
                            assert!(l.cover.x >= l.card.x && l.cover.right() <= l.card.right(), "{at}");
                            let top = l.card_buttons[0].1.y;
                            assert!(l.cover.bottom() <= top && l.info.bottom() <= top, "the cover and its details end above the buttons: {at}");
                            assert!(l.card_buttons.iter().all(|(_, rect)| rect.bottom() <= l.card.bottom()), "{at}");
                            if let Some((w, h)) = cover {
                                assert!((l.cover.w as f32 / l.cover.h as f32 - w as f32 / h as f32).abs() < 0.1, "its own shape: {at}");
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn the_handle_closes_the_cover_at_the_edge_and_a_tab_brings_it_back() {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        for (w, h) in [(1060, 530), (1120, 940)] {
            let (ui, l, _) = play(&mut text, (w, h), 1.0, 250.0, true, Some((512, 362)), Strings::default());
            assert!(l.card.w == 0 && l.card_buttons.is_empty() && l.table.w > w - 60, "the list takes the room");
            let (x, y) = l.card_handle.centre();
            assert!(l.card_handle.w >= 14 && l.card_handle.right() <= w);
            assert_eq!(hit(&ui, &l, x, y), Some(Target::Grip(Grip::Card)));
        }
    }

    #[test]
    fn a_renamed_game_shows_its_name_and_is_found_by_its_own_title() {
        let record = Json::parse(r#"{"key":"/g/1","title":"Turtles 4P","real_title":"Turtles in Time","renamed":true}"#).unwrap();
        let renamed = Game::from_json(&record);
        assert_eq!((renamed.title.as_str(), renamed.real_title.as_str(), renamed.renamed), ("Turtles 4P", "Turtles in Time", true));
        // a record from a converter before 1.15.2: its title is its own
        let plain = Game::from_json(&Json::parse(r#"{"key":"/g/2","title":"Zelda"}"#).unwrap());
        assert_eq!((plain.real_title.as_str(), plain.renamed, plain.tag.as_str()), ("Zelda", false, ""));
        // the automatic difference comes apart (kept whole when the list cuts the title)
        let tagged = Game::from_json(&Json::parse(r#"{"key":"/g/3","title":"Turtles (4P)","real_title":"Turtles","tag":" (4P)"}"#).unwrap());
        assert_eq!(tagged.title.strip_suffix(tagged.tag.as_str()), Some("Turtles"));
        let mut games = Games::default();
        games.list = vec![renamed, plain];
        games.search = "in time".into();
        games.refilter(&Strings::default(), &HashMap::new(), &[]);
        assert_eq!(games.shown, [0]);
    }

    #[test]
    fn the_core_sorts_by_its_name_a_bundle_last_and_is_found_by_it() {
        let mut games = Games::default();
        games.list = vec![game("Zelda", "nes", "no_hints", false), game("Lotus 2", "amiga", "no_hints", false), game("Turrican", "amiga", "no_hints", false), game("Agony", "amiga", "no_hints", false)];
        (games.list[1].core, games.list[2].core, games.list[3].core) = ("RR-Chips".into(), "vAmiga".into(), "RR-Chips".into());
        let titles = |games: &Games| games.shown.iter().map(|&index| games.list[index].title.clone()).collect::<Vec<_>>();
        games.sort = Some((GCol::Core, false));
        games.refilter(&Strings::default(), &HashMap::new(), &[]);
        assert_eq!(titles(&games), ["Agony", "Lotus 2", "Turrican", "Zelda"]);
        games.search = "rr-chips".into();
        games.refilter(&Strings::default(), &HashMap::new(), &[]);
        assert_eq!(titles(&games), ["Agony", "Lotus 2"]);
    }

    #[test]
    fn the_core_shows_at_the_usual_size_and_leaves_the_smallest_window_to_the_titles() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut text = Text::load(&root.join("assets"), false).unwrap();
        for language in ["en", "fr", "it", "es", "de", "ja", "ru", "zh"] {
            for scale in [1.0f32, 1.25, 1.5, 2.0] {
                for (style, usual) in [(crate::theme::WindowStyle::Classic, (1120.0, 940.0)), (crate::theme::WindowStyle::Modern, (1500.0, 950.0))] {
                    let mut ui = Ui::new();
                    (ui.ready, ui.strings, ui.style, ui.games.open) = (true, Strings::of_repository(language), style, true);
                    let sentence = text.width("No saved fallback", field_style(Scale(1.0), ui.modern())) as f32 + 2.0 * cell_pad(ui.modern());
                    let mut columns = |ui: &Ui, (w, h): (f32, f32)| {
                        let l = crate::view::layout(ui, &mut text, Scale(scale), ((w * scale) as i32, (h * scale) as i32)).games.unwrap();
                        assert_eq!(l.columns.iter().map(|(_, _, w)| w).sum::<i32>(), l.heading.w, "the list is filled");
                        l.columns.iter().map(|&(column, _, w)| (column, w as f32 / scale)).collect::<Vec<_>>()
                    };
                    let at = format!("{language} {style:?} {scale}");
                    let wide = columns(&ui, usual);
                    assert_eq!(wide.len(), GCol::ALL.len(), "every column: {at}");
                    let width = |list: &[(GCol, f32)], wanted: GCol| list.iter().find(|(column, _)| *column == wanted).map(|(_, w)| *w);
                    assert!(width(&wide, GCol::Title) >= Some(150.0), "{:?}: {at}", width(&wide, GCol::Title));
                    let least = columns(&ui, (1060.0, 530.0));
                    assert!(width(&least, GCol::Core).is_none() && width(&least, GCol::Title) >= Some(150.0), "{least:?}: {at}");
                    assert!(language != "en" || scale != 1.0 || width(&wide, GCol::Status) >= Some(sentence), "« No saved fallback » whole: {at}");
                    // a long name whole in a wide window, and nothing taken from the titles for it in the usual one
                    ui.games.list = vec![Game { core: "a-long-core-name-1".into(), ..game("Zelda", "nes", "no_hints", false) }];
                    assert_eq!(width(&columns(&ui, usual), GCol::Title), width(&wide, GCol::Title), "{at}");
                    let whole = width(&columns(&ui, (1920.0, 1030.0)), GCol::Core).unwrap();
                    assert!(whole > width(&wide, GCol::Core).unwrap() + 15.0 && whole < 180.0, "{whole}: {at}");
                    ui.games.list.clear();
                    // hidden by the player: not shown, and its room given back
                    ui.games.columns.hidden.insert("core".into());
                    let without = columns(&ui, usual);
                    assert!(width(&without, GCol::Core).is_none() && width(&without, GCol::Title) > width(&wide, GCol::Title), "{at}");
                }
            }
        }
    }

    #[test]
    fn the_card_says_each_core_whose_it_is_and_whose_work_is_in_ours() {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut text = Text::load(&root.join("assets"), false).unwrap();
        for style in [crate::theme::WindowStyle::Classic, crate::theme::WindowStyle::Modern] {
            let mut ui = Ui::new();
            (ui.ready, ui.strings, ui.style, ui.games.open) = (true, Strings::of_repository("en"), style, true);
            let cores = CoreName::list(&Json::parse(r#"[{"name":"RR-One","label":"RR-One","about":"core_about_chips","parts":["part (author)","other"]},
                {"name":"engine","label":"engine (author)","about":"","parts":[]}]"#).unwrap());
            ui.systems.insert("nes".into(), System { id: "nes".into(), name: "NES".into(), label: "NES".into(), cores, ..Default::default() });
            ui.games.list = ["RR-One", "engine", "—", ""].map(|core| Game { core: core.into(), ..game(&format!("of {core}"), "nes", "no_hints", false) }).into();
            let mut icons = crate::icons::Icons::default();
            // the usual window, the smallest one and an upright one
            for size in [(1120, 940), (1060, 530), (560, 940)] {
                for (core, line, tip) in [("RR-One", Some("Core: RR-One"), Some("RR-One: our own chips, by sanviler.\nOur own core. Other projects' work is in it: part (author), other.")),
                                          ("engine", Some("Core: engine (author)"), None), ("—", Some("Core: —"), None), ("", None, None)] {
                    let at = format!("{style:?} {size:?} {core}");
                    ui.games.card.key = Some(format!("/g/of {core}"));
                    assert_eq!(card_info(&ui).lines().nth(CORE_LINE).filter(|line| !line.is_empty()), line, "{at}");
                    crate::app::preview::modern_scenes::draw(&mut ui, &mut text, &mut icons, size, 1.0);
                    let place = ui.games.card.core_at;
                    assert_eq!(!place.is_empty(), tip.is_some(), "{at}");
                    assert_eq!(ui.tooltip_for(Target::CardCore).as_deref(), tip, "{at}");
                    let l = crate::view::layout(&ui, &mut text, Scale(1.0), size).games.unwrap();
                    if tip.is_some() {
                        assert_eq!(hit(&ui, &l, place.x + place.w / 2, place.y + place.h / 2), Some(Target::CardCore), "{at}");
                        assert_eq!(hit(&ui, &l, place.x + 1, place.y - 1), Some(Target::CardInfo), "its line alone: {at}");
                    }
                }
            }
            // scrolled past, the line is no longer there to point at
            ui.games.card.key = Some("/g/of RR-One".into());
            ui.games.card.metadata = Json::parse(&format!(r#"{{"description":"{}"}}"#, "a long summary ".repeat(200))).unwrap();
            ui.games.card.info_first = 3;
            crate::app::preview::modern_scenes::draw(&mut ui, &mut text, &mut icons, (1120, 940), 1.0);
            assert!(ui.games.card.info_first == 3 && ui.games.card.core_at.is_empty());
            assert_eq!(core_cell_tip(&ui, &ui.games.list[1]).as_deref(), Some("engine (author)"), "the row's cell says a name it may cut");
            assert!(core_cell_tip(&ui, &ui.games.list[2]).is_none() && core_cell_tip(&ui, &ui.games.list[0]).unwrap().starts_with("RR-One"));
        }
    }

    #[test]
    fn filters_and_sorting() {
        let strings = Strings::default();
        let systems = HashMap::new();
        let order = vec!["nes".to_string(), "sms".to_string()];
        let mut games = Games::default();
        games.list = vec![game("Zelda", "nes", "no_hints", false), game("Alex Kidd", "sms", "new_hints", true),
                          game("Metroid", "nes", "missing", false)];
        games.list[0].hints = 3;
        games.refilter(&strings, &systems, &order);
        let titles = |games: &Games| games.shown.iter().map(|&index| games.list[index].title.clone()).collect::<Vec<_>>();
        assert_eq!(titles(&games), ["Alex Kidd", "Metroid", "Zelda"]);
        games.console = 1;
        games.refilter(&strings, &systems, &order);
        assert_eq!(titles(&games), ["Metroid", "Zelda"]);
        games.console = 0;
        games.state = 3;
        games.refilter(&strings, &systems, &order);
        assert_eq!(titles(&games), ["Metroid"]);
        games.state = 2;
        games.refilter(&strings, &systems, &order);
        assert_eq!(titles(&games), ["Zelda"]);
        games.state = 0;
        games.favorites = true;
        games.refilter(&strings, &systems, &order);
        assert_eq!(titles(&games), ["Alex Kidd"]);
        games.favorites = false;
        games.search = "  ZEL ".into();
        games.refilter(&strings, &systems, &order);
        assert_eq!(titles(&games), ["Zelda"]);
        games.search.clear();
        games.sort = Some((GCol::Favorite, false));
        games.refilter(&strings, &systems, &order);
        assert_eq!(titles(&games)[0], "Alex Kidd");
        games.sort = Some((GCol::Title, true));
        games.refilter(&strings, &systems, &order);
        assert_eq!(titles(&games), ["Zelda", "Metroid", "Alex Kidd"]);
        assert!(version_key("1.10.0") > version_key("1.9.2"));
    }

    #[test]
    fn games_to_explore_and_depth_coins() {
        let mut games = Games::default();
        let mut shared = game("Sonic", "md", "no_hints", false);
        shared.base_key = Some("md:x".into());
        shared.level = "extended".into();
        let other = game("Pong", "x68", "no_hints", false);
        assert!(games.to_explore(&shared));
        assert!(!games.to_explore(&other));
        assert_eq!(games.depth_coins(&shared, "thorough"), THOROUGH_COINS);
        shared.level = "standard".into();
        assert_eq!(games.depth_coins(&shared, "thorough"), EXTENDED_COINS + THOROUGH_COINS);
        games.explored = Some(Explored { games: HashSet::from(["md:x".to_string()]), ..Explored::default() });
        assert!(!games.to_explore(&shared));

        // « Games to explore » is a filter of the converted games: what is chosen there is a game of the list, which Enter,
        // a double click and the pad's A play
        games.explored = None;
        games.list = vec![other, shared];
        games.state = EXPLORE;
        games.refilter(&Strings::default(), &HashMap::new(), &[]);
        games.selected = games.list.iter().map(|game| game.key.clone()).collect();
        assert_eq!(games.chosen_keys(), vec![games.list[1].key.clone()], "the shown row is that game of the list");
    }
}
