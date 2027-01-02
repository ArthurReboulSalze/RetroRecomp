//! What Compiled Games does (games.rs places and draws it), and the box-art window's part (covers.rs): the switch between the
//! queue and the collection, the services' answers and events, the clicks, keys and wheel of the view, the right-click menu,
//! Play, the reconversions and their ROM lookup, New paths, Delete game, the card's cover and details.

use crate::app::{Action, App, Pending};
use crate::covers::{Ask, CoverWindow};
use crate::form::Edit;
use crate::games::{CardBtn, Explored, Game, GCol, InfoRun, EXPLORE};
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::overlay::{Choice, Dialog, Dropdown, Item, Menu, Overlay, Picker, PickerWords};
use crate::paint::{thumb, Scale};
use crate::prompt::{Button, Field, Prompt};
use crate::scan::{Hit, Scan, What};
use crate::sheet::{Answer, Need, Sheet, SheetRow, Tone};
use crate::view::Target;
use std::collections::HashSet;
use std::time::{Duration, Instant};
use winit::keyboard::{Key, NamedKey};

/// What a menu entry, a dialog or a list of Compiled Games asks for.
#[derive(Clone, Debug)]
pub enum GAct {
    /// Host the chosen game: the Multiplayer window, on the host's page.
    Host,
    Console(usize),
    State(usize),
    /// A machine's right click in « Moderne »'s side bar.
    Scan(What),
    Play,
    Favorite,
    /// « Rename »: the prompt for one game's shown name; its OK, and « Original name » (game_names.py: presentation only).
    Rename(String),
    RenameGo(String),
    RenameReset(String),
    FetchInfo,
    Covers,
    ApplyCovers,
    ApplyCoversGo(Vec<String>),
    UndoCover,
    RemoveCover,
    Reconvert,
    /// « Reconvert with… » (core_card.rs): the card for one game and one core, then its button.
    ReconvertWith(String, crate::core_card::OtherCore),
    ReconvertWithGo(String, String),
    Rescan,
    Further(String),
    OpenFolder,
    Custom,
    CustomReset,
    CustomResetGo(String),
    Delete,
    DeleteGo,
    NewPathsGo(Vec<String>),
    MetaUse(String),
    MetaSkip,
    LookupFolder,
    LookupSkip,
    LookupCancel,
    QueueCovers,
}

/// What an answer of the services is for.
pub enum GPending {
    Games,
    Started,
    Menu((i32, i32), String),
    Custom,
    DeletePlan,
    Delete,
    Play(String),
    Reconvert,
    CoversApply(Vec<String>),
    CoverRemove(Vec<String>),
    CoverGive,
    /// Box art to write into games, its question answered yes.
    CoversWritten,
    MetaSave,
    /// A bundle's (bundle_app.rs).
    Bundle(crate::bundle_app::BPending),
    Paste,
    Plain,
}

/// The converter's last lines under Compiled Games' list: two, each cut at 150 characters (compiled_games_view.show_log).
const LOG_SHOWN: usize = 2;
const LOG_WIDTH: usize = 150;
/// How long the search waits after a key before filtering (compiled_games_view.search_changed).
/// How often the disks of this PC are asked whether the games shown are still there.
const PRESENCE_EVERY: Duration = Duration::from_secs(3);
const SEARCH_DELAY: Duration = Duration::from_millis(160);
/// The details scroll by themselves one line every 2.5 s once left untouched 5 s (game_card_view.scroll_info).
const INFO_STEP: Duration = Duration::from_millis(2500);
const INFO_REST: Duration = Duration::from_secs(5);
/// « Games to explore » asks the service again after half an hour (online.SHOP_REFRESH).
const EXPLORED_KEPT: Duration = Duration::from_secs(30 * 60);
const DOUBLE_CLICK: Duration = Duration::from_millis(450);

impl App {
    fn gs(&self) -> Scale {
        Scale(self.scale)
    }

    /// Show the folder a compiled game's executable sits in.
    pub(crate) fn open_game_folder(&self, key: &str) {
        if let Some(folder) = self.ui.games.game(key).and_then(|game| std::path::Path::new(&game.executable).parent()) {
            crate::local::open_folder(folder);
        }
    }

    pub(crate) fn games_request(&mut self, op: &str, fields: Json, pending: GPending) {
        if op.starts_with("lookup_") {
            self.lookup_question = None;
            self.ui.jobs.asks_folder = false;
        }
        // Compiled Games and the front-end ask it alike
        let pending = if op == "covers_apply" && fields.get("go").bool() { GPending::CoversWritten } else { pending };
        self.request(op, fields, Pending::Games(pending));
    }

    /// The collection read again (after a scan, a reconversion, a change on disk): one request at a time.
    pub(crate) fn reload_games(&mut self) {
        if self.ui.games.reloading {
            self.ui.games.reload_again = true;
            return;
        }
        self.ui.games.reloading = true;
        self.games_request("games", Json::Obj(Vec::new()), GPending::Games);
    }

    /// Whether a list of converted games shows: Compiled Games or the front-end.
    fn games_shown(&self) -> bool {
        self.ui.ready && self.ui.games.loaded && (self.ui.games.open || self.ui.wall.open)
    }

    /// Are the games shown still on the disk? Asked of every drive: the window comes back to the front, or a list opens. The
    /// converter answers at once and reads the folders apart, so a NAS asleep holds nothing here; `games_changed` follows.
    pub(crate) fn games_present(&mut self) {
        if self.games_shown() {
            self.presence_due = Some(Instant::now() + PRESENCE_EVERY);
            self.games_request("games_present", Json::Obj(Vec::new()), GPending::Plain);
        }
    }

    /// The disks of this PC alone, every few seconds while a list shows: a game deleted beside the window leaves without a
    /// click. Nothing is asked while a game plays or while the window is reduced.
    pub(crate) fn presence_tick(&mut self) -> Option<Instant> {
        let reduced = self.window.as_ref().is_some_and(|window| window.is_minimized() == Some(true));
        if !self.games_shown() || self.ui.games.playing.is_some() || reduced {
            self.presence_due = None;
            return None;
        }
        let now = Instant::now();
        let due = *self.presence_due.get_or_insert(now + PRESENCE_EVERY);
        if due > now {
            return Some(due);
        }
        self.games_request("games_present", obj([("local", true.into())]), GPending::Plain);
        self.presence_due = Some(now + PRESENCE_EVERY);
        self.presence_due
    }

    fn take_games(&mut self, list: &[Json]) {
        // the front-end's chosen game, read before the list changes under its indices
        let chosen = self.ui.wall.focused().map(|game| (game.key.clone(), self.ui.wall.focus));
        let games = &mut self.ui.games;
        games.list = list.iter().map(Game::from_json).collect();
        games.loaded = true;
        let made = games.choose.take_if(|key| games.list.iter().any(|game| game.key == *key));
        if let Some(key) = &made {
            games.selected = HashSet::from([key.clone()]);
        }
        self.refilter_games();
        if let Some(row) = made.and_then(|key| self.ui.games.shown.iter().position(|&at| self.ui.games.list[at].key == key)) {
            self.ui.games.anchor = Some(row);
            self.show_game_row(row);
        }
        self.wall_list_changed(false);
        if let (true, Some((key, place))) = (self.ui.wall.open, chosen) {
            // it left: the one that took its place
            let wall = &mut self.ui.wall;
            wall.focus = wall.games.iter().position(|&at| wall.list[at].key == key)
                .unwrap_or(place.min(wall.games.len().saturating_sub(1)));
            self.wall_see(self.ui.wall.focus);
        }
        self.memory_retitle();
        if self.ui.mp.open && self.ui.mp.loaded {
            // the pane stays open while games are converted or scanned: those it can host are read again
            self.games_request("mp_reload", Json::Obj(Vec::new()), GPending::Plain);
        }
    }

    pub(crate) fn refilter_games(&mut self) {
        let ui = &mut self.ui;
        ui.games.refilter(&ui.strings, &ui.systems, &ui.system_order);
        let last = ui.games.shown.len().saturating_sub(self.layout.games.as_ref().map_or(1, |l| l.rows_shown));
        ui.games.first = ui.games.first.min(last);
        self.card_follow();
    }

    // --- the switch ---------------------------------------------------------------------------------------------------

    /// The queue / Compiled Games switch (gui_collection.toggle_compiled_games): Options close first (saved).
    /// Compiled Games (Play) or the queue (Recomp.), whatever is shown; Options are saved and closed first.
    pub(crate) fn show_games(&mut self, games: bool) {
        self.leave_front_end();
        if self.ui.options_open {
            self.toggle_options();
        } else if self.ui.games.open == games {
            return;
        }
        self.ui.games.open = games;
        self.ui.hover = None;
        self.ui.tooltip = None;
        self.ui.games.editing = None;
        if self.ui.games.open {
            // games played or converted elsewhere: only what changed is read again, at most every 20 s
            self.games_request("games_refresh", obj([("every", Json::Num(20.0))]), GPending::Plain);
            if !self.ui.games.loaded {
                self.reload_games();
            }
            self.games_present();
            self.card_follow();
        }
    }

    /// The header's wordmark (Arthur, 16 December 2026): no longer the site, but home. Recomp., every part as the window first
    /// shows it (`Ui::home_parts`). The column widths stay the player's. Open Options are saved and closed first, and the parts
    /// move only once they have: a value the save refuses keeps the page open, and the window as it was.
    pub(crate) fn go_home(&mut self) {
        if self.ui.options_open {
            self.ui.then_front_end = false;
            self.ui.then_home = true;
            self.toggle_options();
            self.redraw();
            return;
        }
        self.show_games(false);
        for grip in self.ui.home_parts() {
            self.grip_kept(grip);
        }
        self.ui.hover = None;
        self.ui.tooltip = None;
        self.redraw();
    }

    // --- answers ------------------------------------------------------------------------------------------------------

    pub(crate) fn games_answer(&mut self, pending: GPending, answer: &Json, error: Option<String>) {
        match pending {
            GPending::Games => {
                self.ui.games.reloading = false;
                if error.is_none() {
                    self.ui.games.unidentified = answer.get("unidentified").arr().iter().map(|name| name.str().to_string()).collect();
                    self.ui.games.rebuilt = answer.get("rebuilt").num() as usize;
                    let first = !self.ui.games.loaded;
                    self.take_games(answer.get("games").arr());
                    if first {
                        self.games_present();
                    }
                }
                if std::mem::take(&mut self.ui.games.reload_again) {
                    self.reload_games();
                }
            }
            GPending::Started => {
                if error.is_some() || !answer.get("started").bool() {
                    self.ui.games.working = false;
                    self.ui.games.scan.take_if(|scan| scan.on);
                    self.ui.games.note = None;
                }
                if let Some(error) = error {
                    self.message(error);
                }
            }
            GPending::Menu(at, key) => {
                // the answer can come late (a drive that sleeps): only over the list, with nothing opened since, and for the game still chosen
                let ui = &self.ui;
                if self.quiet() && ui.games.open && !ui.options_open && !ui.wall.open && ui.games.chosen_keys() == [key.clone()] {
                    let info = if error.is_none() { answer.clone() } else { Json::Null };
                    self.open_games_menu(at, Some((key, info)));
                }
            }
            GPending::Bundle(pending) => self.bundle_answer(pending, answer, error),
            GPending::MetaSave => {
                if let Some(error) = error {
                    self.ui.games.card.message = error;
                    self.next_info();
                }
            }
            GPending::Paste => {
                let pasted: String = answer.get("text").str().trim().chars().filter(|c| !c.is_control()).collect();
                if let Some(window) = &mut self.ui.covers {
                    if let Some(edit) = &mut window.editing {
                        edit.insert(&mut window.typed, &pasted);
                        return;
                    }
                }
                if let Some(edit) = &mut self.ui.games.editing {
                    edit.insert(&mut self.ui.games.search, &pasted);
                    self.ui.games.search_due = Some(Instant::now() + SEARCH_DELAY);
                }
            }
            GPending::Custom | GPending::Plain | GPending::CoverGive | GPending::CoversWritten => {
                if let Some(error) = error {
                    self.message(error);
                }
            }
            GPending::CoverRemove(keys) => match error {
                Some(error) => self.message(error),
                None => self.covers_removed(&keys),
            },
            GPending::DeletePlan => match error {
                Some(error) => self.message(error),
                None => self.delete_dialog(answer),
            },
            GPending::Delete => {
                let done = answer.get("done").num() as usize;
                self.ui.games.note = Some(self.ui.strings.f("delete_game_done", &[("count", done.into())]));
                self.reload_games();
                let errors: Vec<String> = answer.get("errors").arr().iter().map(|line| line.str().to_string()).collect();
                let failed = error.or_else(|| (!errors.is_empty()).then(|| self.ui.strings.f("delete_game_failed", &[("errors", errors.join("\n").into())])));
                match failed {
                    // in the front-end, a question the pad can close
                    Some(text) if self.ui.wall.open => self.ask(text, None, false),
                    Some(text) => self.message(text),
                    None => {}
                }
            }
            GPending::Play(key) => {
                if let Some(error) = error {
                    self.message(error);
                } else if answer.get("started").bool() {
                    self.ui.games.playing = Some(key);
                }
            }
            GPending::Reconvert => {
                if error.is_some() || !answer.get("started").bool() {
                    self.ui.games.looking_up = false;
                    self.ui.games.note = None;
                }
                if let Some(error) = error {
                    self.message(error);
                }
            }
            GPending::CoversApply(keys) => {
                if let Some(error) = error {
                    self.message(error);
                    return;
                }
                let text = answer.get("text").str().to_string();
                if answer.get("ready").num() > 0.0 {
                    let ui = &self.ui;
                    let choices = vec![
                        Choice { label: ui.tr("dialog_no"), note: String::new(), primary: false, action: Action::None },
                        Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: true, action: Action::Games(GAct::ApplyCoversGo(keys)) },
                    ];
                    self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), text, choices, Action::None)));
                } else {
                    let logged = answer.get("text_log").opt_str().unwrap_or(&text).to_string();
                    self.ui.games.log_line(&logged);
                    self.message(text);
                }
            }
        }
    }

    // --- events -------------------------------------------------------------------------------------------------------

    /// The services' events of Compiled Games and the box-art window; false for any other.
    pub(crate) fn games_event(&mut self, name: &str, event: &Json) -> bool {
        match name {
            "games_progress" => {
                if let Some(scan) = self.ui.games.scan.as_mut().filter(|scan| scan.on) {
                    scan.told(event);
                }
            }
            "games_done" => {
                let games = &mut self.ui.games;
                // a Refresh the player pressed meanwhile runs next: still searching
                games.working = event.get("waiting").bool();
                games.note = None;
                match games.scan.as_mut().filter(|scan| scan.on) {
                    // the one pressed meanwhile starts now
                    Some(scan) if games.working => *scan = crate::scan::Scan::begun(std::mem::take(&mut scan.what)),
                    Some(scan) => scan.ended(event),
                    None => games.note = event.get("error").opt_str().map(|_| self.ui.strings.t("scan_failed")),
                }
                games.unidentified = event.get("unidentified").arr().iter().map(|name| name.str().to_string()).collect();
                games.rebuilt = event.get("rebuilt").num() as usize;
                if !event.get("games").is_null() {           // (a list that could not be made leaves the one shown)
                    self.take_games(event.get("games").arr());
                }
                self.wall_list_changed(true);
            }
            "games_changed" => self.reload_games(),
            "gamelists_written" => {
                let line = match event.get("error").opt_str() {
                    Some(error) => self.ui.log_f("gamelists_failed", &[("error", Arg::S(event.get("error_log").opt_str().unwrap_or(error).to_string()))]),
                    None if event.get("folders").num() == 0.0 => self.ui.log_tr("gamelists_current"),
                    None => self.ui.log_f("gamelists_written", &[("count", Arg::N(event.get("folders").num()))]),
                };
                self.ui.log.push(&line);
            }
            "played" => {
                if self.ui.games.playing.as_deref() == Some(event.get("key").str()) {
                    self.ui.games.playing = None;
                }
            }
            "explored" => {
                let games = &mut self.ui.games;
                games.explored_asking = false;
                games.explored_at = Some(Instant::now());
                let depth = event.get("depth");
                games.explored = Some(Explored {
                    games: event.get("games").arr().iter().map(|key| key.str().to_string()).collect(),
                    explorer: event.get("explorer").opt_num(), extended: depth.get("extended").opt_num(), thorough: depth.get("thorough").opt_num(),
                });
                self.refilter_games();
            }
            "card" => {
                let key = event.get("key").str();
                let card = &mut self.ui.games.card;
                if card.key.as_deref() == Some(key) {
                    card.message.clear();
                    card.metadata = event.get("metadata").clone();
                    card.firmware = event.get("firmware").get("label").str().to_string();
                    card.scores_wait = event.get("firmware").get("scores_wait").bool();
                    card.info_first = 0;
                    card.info_touched = Some(Instant::now());
                    self.show_cover(event.get("cover").opt_str().map(str::to_string));
                }
            }
            "card_cover" => {
                let key = event.get("key").str().to_string();
                self.ui.games.card.pending = false;
                if self.ui.games.card.key.as_deref() == Some(&key) {
                    if event.get("missed").bool() || event.get("cover").is_null() {
                        self.ui.games.card.message = self.ui.tr("card_cover_missed");
                        self.ask_cover_title(key);
                    } else {
                        self.ui.games.card.message = self.ui.tr("card_cover_saved");
                        self.show_cover(event.get("cover").opt_str().map(str::to_string));
                    }
                }
            }
            "meta_found" => self.meta_found(event),
            "meta_saved" => {
                let key = event.get("key").str();
                if let Some(run) = &mut self.ui.games.info {
                    run.count += 1;
                }
                let card = &mut self.ui.games.card;
                if card.key.as_deref() == Some(key) {
                    if event.get("error").is_null() {
                        card.metadata = event.get("metadata").clone();
                        card.info_first = 0;
                        card.message = self.ui.strings.t("card_saved");
                    } else {
                        card.message = self.ui.strings.t("card_failed");
                    }
                }
                self.next_info();
            }
            "lookup_ask" => self.lookup_ask(event),
            "lookup_end" => {
                self.lookup_question = None;
                self.ui.jobs.asks_folder = false;
                self.ui.games.looking_up = false;
                if event.get("started").bool() {
                    self.reconversion_began();
                } else if self.ui.games.note.as_deref() == Some(self.ui.tr("rom_searching").as_str()) {
                    self.ui.games.note = None;
                }
            }
            "reconverted" => {}
            "covers" => {
                let window = self.ui.covers.get_or_insert_with(CoverWindow::default);
                window.update(event);
                if window.rows.is_empty() {
                    self.ui.covers = None;
                }
            }
            "cover_applied" => {
                let key = format!("{}/{}", event.get("system").str(), event.get("identity").str());
                let shown = self.ui.games.card.key.as_deref().and_then(|card| self.ui.games.game(card))
                    .is_some_and(|game| format!("{}/{}", game.system, game.identity) == key);
                if shown {
                    if let Some(cover) = event.get("cover").opt_str() {
                        self.show_cover(Some(cover.to_string()));
                    }
                    self.ui.games.card.message = self.ui.tr(if event.get("phase").str() == "ready" { "cover_ask_ready" } else { "cover_ask_applied" });
                }
                self.reload_games();
            }
            _ => return false,
        }
        true
    }

    /// A line holds reconversions: asked for just now, or put off until something in their way ended.
    pub(crate) fn reconversion_began(&mut self) {
        self.ui.games.reconverting = true;
        self.ui.converting = true;
        self.ui.games.log.clear();
        self.ui.games.note = Some(self.ui.tr("reconverting_games"));
    }

    /// The end of a line that held reconversions: their summary in the status line (gui_conversion.line_finished).
    pub(crate) fn games_line_done(&mut self, counts: &Json) {
        let games = &mut self.ui.games;
        games.reconverting = false;
        if !counts.is_null() {
            let values = crate::app::json_args(counts);
            let values: Vec<(&str, Arg)> = values.iter().map(|(name, value)| (name.as_str(), value.clone())).collect();
            let mut summary = self.ui.strings.f("reconvert_summary", &values);
            if let Some(detail) = counts.get("detail").opt_str() {
                summary = format!("{summary} · {detail}");
            }
            self.ui.games.note = Some(summary);
        }
        self.reload_games();
    }

    // --- the card -----------------------------------------------------------------------------------------------------

    /// The card shown, read again (its box art was removed).
    pub(crate) fn card_again(&mut self) {
        if let Some(key) = self.ui.games.card.key.clone() {
            let language = self.ui.language.clone();
            self.games_request("card", obj([("key", key.into()), ("language", language.into())]), GPending::Plain);
        }
    }

    /// The card follows the selection: one game selected, its card (read again only when it changes).
    pub(crate) fn card_follow(&mut self) {
        if !self.ui.games.open {
            return;
        }
        let chosen = self.ui.games.chosen_keys();
        let key = if chosen.len() == 1 { Some(chosen[0].clone()) } else { None };
        if key == self.ui.games.card.key {
            return;
        }
        let card = &mut self.ui.games.card;
        card.key = key.clone();
        card.metadata = Json::Null;
        card.firmware.clear();
        card.scores_wait = false;
        card.cover = None;
        card.cover_path = None;
        card.scaled = None;
        card.info_first = 0;
        card.message = if key.is_some() { self.ui.strings.t("card_loading") } else { String::new() };
        if let Some(key) = key {
            let language = self.ui.language.clone();
            self.games_request("card", obj([("key", key.into()), ("language", language.into())]), GPending::Plain);
        }
    }

    fn show_cover(&mut self, path: Option<String>) {
        let card = &mut self.ui.games.card;
        card.scaled = None;
        card.cover = path.as_deref().and_then(|path| std::fs::read(path).ok()).and_then(|file| crate::png::decode(&file));
        card.cover_path = path;
    }

    fn card_button(&mut self, btn: CardBtn) {
        let Some(key) = self.ui.games.card.key.clone() else { return };
        if btn == CardBtn::Fetch && self.ui.games.info.is_some() {
            // Stop: the request on its way ends, nothing more is asked
            if let Some(run) = &mut self.ui.games.info {
                run.queue.clear();
            }
            return;
        }
        if self.ui.games.card.pending || self.ui.games.info.is_some() {
            return;
        }
        match btn {
            CardBtn::Choose => self.games_request("covers_open", obj([("keys", vec![key].into()), ("kind", "card".into())]), GPending::Plain),
            CardBtn::Find => self.find_cover(key, String::new()),
            CardBtn::Fetch => self.fetch_info(vec![key], true),
        }
    }

    fn find_cover(&mut self, key: String, typed: String) {
        self.ui.games.card.pending = true;
        self.ui.games.card.message = self.ui.tr("card_searching");
        self.games_request("card_cover", obj([("key", key.into()), ("typed", typed.into())]), GPending::Plain);
    }

    /// The automatic search missed: the game's title is asked for, and searched again (gui_cover_search.ask_cover_title).
    fn ask_cover_title(&mut self, key: String) {
        let Some(game) = self.ui.games.game(&key) else { return };
        let title = game.real_title.clone(); // box art is searched under the real title, never a name the player gave
        let window = self.ui.covers.get_or_insert_with(CoverWindow::default);
        if window.rows.is_empty() {
            // the box-art window, with this game and its title field open: the search goes on from there
            self.games_request("covers_open", obj([("keys", vec![key.clone()].into()), ("kind", "card".into())]), GPending::Plain);
        }
        let window = self.ui.covers.get_or_insert_with(CoverWindow::default);
        let row_key = self.ui.games.game(&key).map(|game| format!("{}/{}", game.system, game.identity)).unwrap_or_default();
        window.titled = Some(row_key);
        window.typed = title;
        window.editing = Some(crate::form::Editing { key: "cover_title".into(), cursor: window.typed.len(), anchor: 0, scroll: 0 });
    }

    /// « Rename »: a small card with the name shown now; « Original name » when the player gave one. Nothing is converted again.
    pub(crate) fn ask_rename(&mut self, key: String) {
        if let Some(card) = rename_prompt(&self.ui, key) {
            self.ui.overlay = Some(Overlay::Prompt(card));
        }
    }

    fn fetch_info(&mut self, keys: Vec<String>, refresh: bool) {
        if self.ui.games.info.is_some() || keys.is_empty() {
            return;
        }
        self.ui.games.info = Some(InfoRun { queue: keys.into(), refresh, language: self.ui.language.clone(), current: None, count: 0 });
        self.next_info();
    }

    fn next_info(&mut self) {
        let Some(run) = &mut self.ui.games.info else { return };
        match run.queue.pop_front() {
            Some(key) => {
                run.current = Some(key.clone());
                let fields = obj([("key", key.clone().into()), ("language", run.language.clone().into()), ("refresh", run.refresh.into())]);
                if self.ui.games.card.key.as_deref() == Some(&key) {
                    self.ui.games.card.message = self.ui.strings.t("card_searching");
                }
                self.games_request("meta_search", fields, GPending::Plain);
            }
            None => {
                let count = run.count;
                self.ui.games.info = None;
                self.ui.games.note = Some(self.ui.strings.f("card_batch_done", &[("count", count.into())]));
                if self.ui.games.card.message == self.ui.strings.t("card_searching") {
                    self.ui.games.card.message.clear();
                }
            }
        }
    }

    fn meta_found(&mut self, event: &Json) {
        let key = event.get("key").str().to_string();
        let current = self.ui.games.card.key.as_deref() == Some(&key);
        let rows = event.get("rows").arr();
        if !event.get("error").is_null() {
            if current {
                self.ui.games.card.message = self.ui.tr("card_failed");
            }
            return self.next_info();
        }
        if event.get("known").bool() {
            return self.next_info();
        }
        if rows.is_empty() {
            if current {
                self.ui.games.card.message = self.ui.tr("card_not_found");
            }
            return self.next_info();
        }
        if rows.len() == 1 {
            return self.meta_use(key, 0);
        }
        // several matches: the player chooses (game_card_view.choose_candidate)
        let ui = &self.ui;
        let title = self.ui.games.game(&key).map(|game| game.title.clone()).unwrap_or_default();
        let list = rows.iter().map(|row| SheetRow {
            cells: vec![row.get("title").str().to_string(), row.get("release").str().to_string(), row.get("provider").str().to_string()],
            tick: None, indent: false,
        }).collect();
        let buttons = vec![
            Choice { label: ui.tr("close"), note: String::new(), primary: false, action: Action::Games(GAct::MetaSkip) },
            Choice { label: ui.tr("card_use_match"), note: String::new(), primary: true, action: Action::Games(GAct::MetaUse(key)) },
        ];
        let mut sheet = Sheet::new(ui.tr("card_choose_match"), title, list, buttons, Action::Games(GAct::MetaSkip));
        sheet.headings = vec![ui.tr("game"), ui.tr("card_release"), ui.tr("card_source")];
        sheet.pick = true;
        sheet.need = Need::Pick;
        self.ui.overlay = Some(Overlay::Sheet(sheet));
    }

    fn meta_use(&mut self, key: String, index: usize) {
        let language = self.ui.games.info.as_ref().map_or_else(|| self.ui.language.clone(), |run| run.language.clone());
        let fields = obj([("key", key.into()), ("language", language.into()), ("index", Json::Num(index as f64))]);
        self.games_request("meta_save", fields, GPending::MetaSave);
    }

    // --- the list -----------------------------------------------------------------------------------------------------

    fn show_game_row(&mut self, index: usize) {
        let shown = self.layout.games.as_ref().map_or(1, |l| l.rows_shown).max(1);
        let games = &mut self.ui.games;
        if index < games.first {
            games.first = index;
        } else if index >= games.first + shown {
            games.first = index + 1 - shown;
        }
    }

    fn click_game(&mut self, index: usize) {
        let control = self.mods.control_key() || self.mods.super_key();
        let shift = self.mods.shift_key();
        let games = &mut self.ui.games;
        let Some(key) = games.shown_game(index).map(|game| game.key.clone()) else { return };
        if shift {
            let start = games.anchor.unwrap_or(index).min(games.shown.len() - 1);
            games.selected = games.shown[start.min(index)..=start.max(index)].iter().map(|&at| games.list[at].key.clone()).collect();
        } else if control {
            if !games.selected.remove(&key) {
                games.selected.insert(key);
            }
            games.anchor = Some(index);
        } else {
            games.selected = HashSet::from([key]);
            games.anchor = Some(index);
        }
        self.card_follow();
    }

    fn move_game(&mut self, step: i32) {
        let games = &mut self.ui.games;
        let rows = games.shown.len();
        if rows == 0 {
            return;
        }
        let current = games.shown.iter().rposition(|&at| games.selected.contains(&games.list[at].key));
        let next = match current {
            Some(at) => (at as i32 + step).clamp(0, rows as i32 - 1) as usize,
            None => 0,
        };
        if self.mods.shift_key() {
            let start = games.anchor.unwrap_or(next).min(rows - 1);
            games.selected = games.shown[start.min(next)..=start.max(next)].iter().map(|&at| games.list[at].key.clone()).collect();
        } else {
            games.selected = HashSet::from([games.list[games.shown[next]].key.clone()]);
            games.anchor = Some(next);
        }
        self.show_game_row(next);
        self.card_follow();
    }

    fn set_favorite(&mut self, keys: Vec<String>, value: bool) {
        for game in self.ui.games.list.iter_mut().filter(|game| keys.contains(&game.key)) {
            game.favorite = value;
        }
        self.games_request("favorite", obj([("keys", keys.into()), ("value", value.into())]), GPending::Plain);
        self.refilter_games();
    }

    /// Whether a reconversion can be asked now (gui_conversion.can_reconvert): one ROM lookup at a time, never after Stop.
    pub(crate) fn can_reconvert(&self) -> bool {
        self.ui.may_reconvert()
    }

    pub(crate) fn reconvert(&mut self, keys: Vec<String>, level: Option<String>, skip_missing: bool) {
        self.reconvert_core(keys, level, skip_missing, None);
    }

    /// `core`: the one these games are made again with; None, theirs or the one chosen in Options.
    pub(crate) fn reconvert_core(&mut self, keys: Vec<String>, level: Option<String>, skip_missing: bool, core: Option<String>) {
        if keys.is_empty() || !self.can_reconvert() {
            return;
        }
        if self.ui.converting {
            self.reconvert_now(keys, level, skip_missing, core, None);        // joins the line: not asked about
        } else {
            self.ask_firmware(crate::firmware_app::Start::Line(crate::copies::Waiting::Games { keys, level, skip_missing, core }));
        }
    }

    /// These games go to the converter. `reply`: the answer to the question about the player's copies (copies.rs).
    pub(crate) fn reconvert_now(&mut self, keys: Vec<String>, level: Option<String>, skip_missing: bool, core: Option<String>,
                                reply: Option<crate::copies::Reply>) {
        self.ui.games.looking_up = true;
        self.ui.games.note = Some(self.ui.tr("rom_searching"));
        let [copies, remove] = crate::copies::reply_fields(reply);
        let fields = obj([("keys", keys.into()), ("level", level.into()), ("skip_missing", skip_missing.into()), ("core", core.into()), copies, remove]);
        self.games_request("reconvert", fields, GPending::Reconvert);
    }

    /// The gamepad on the list of converted games, as the Tk window had it: up and down move the chosen game, L2 and R2 a page,
    /// A plays it (wall_app's pad_event, when the window is in front and no game runs).
    pub(crate) fn games_pad(&mut self, button: &str, dy: i32) {
        let rows = self.layout.games.as_ref().map_or(1, |l| l.rows_shown.max(1)) as i32;
        match button {
            "move" if dy != 0 => self.move_game(dy.signum()),
            "l2" => self.move_game(-rows),
            "r2" => self.move_game(rows),
            "a" if self.ui.games.playing.is_none() => self.play(),
            _ => {}
        }
    }

    fn play(&mut self) {
        let keys = self.ui.games.chosen_keys();
        if let [key] = &keys[..] {
            self.play_game(key.clone());
        }
    }

    pub(crate) fn play_game(&mut self, key: String) {
        self.games_request("play", obj([("key", key.clone().into())]), GPending::Play(key));
    }

    /// A scan the player asked, from the list, a machine's right click or the front-end.
    pub(crate) fn scan_games(&mut self, what: What) {
        if self.ui.games.working {
            return;
        }
        // (at once: the folders are counted next, and the converter says the rest as it goes: scan_progress.py)
        let line = format!("{}…", self.ui.scan_log_title(&what));
        self.ui.log.push(&line);
        let (folder, systems) = match &what {
            What::All => (Json::Null, Json::Null),
            What::Machines(ids) => (Json::Null, ids.clone().into()),
            What::Folder(folder) => (folder.clone().into(), Json::Null),
        };
        (self.ui.games.working, self.ui.games.note, self.ui.games.scan) = (true, None, Some(Scan::begun(what)));
        self.games_request("games_scan", obj([("folder", folder), ("systems", systems)]), GPending::Started);
    }

    /// « Scan »: the machine picked beside the list, else every one.
    fn scan_picked(&self) -> What {
        self.ui.scan_machine().map_or(What::All, |system| What::Machines(vec![system.id.clone()]))
    }

    /// Stop, « Scan all systems » or the × of its panel, and the front-end's own × for the first and the last.
    pub(crate) fn scan_press(&mut self, hit: Hit) {
        match hit {
            Hit::Stop => {
                if let Some(scan) = self.ui.games.scan.as_mut().filter(|scan| scan.on && !scan.stopping) {
                    scan.stopping = true;
                    self.games_request("games_scan_stop", Json::Obj(Vec::new()), GPending::Plain);
                }
            }
            Hit::All => self.scan_games(What::All),
            Hit::Close => self.ui.games.scan = None,
        }
    }

    fn ask_explored(&mut self) {
        let games = &self.ui.games;
        if games.explored_asking || games.explored_at.is_some_and(|at| at.elapsed() < EXPLORED_KEPT) {
            return;
        }
        self.ui.games.explored_asking = true;
        self.games_request("explored", Json::Obj(Vec::new()), GPending::Plain);
    }

    // --- the menu -----------------------------------------------------------------------------------------------------

    pub(crate) fn open_games_menu(&mut self, at: (i32, i32), single: Option<(String, Json)>) {
        let ui = &self.ui;
        let games = &ui.games;
        let all = games.chosen();
        let one = all.len() == 1;
        // bundles chosen with games: the menu is the games', and acts on them
        let chosen: Vec<&Game> = all.into_iter().filter(|game| !game.is_bundle()).collect();
        if chosen.is_empty() {
            return self.open_bundle_menu(at);
        }
        let info = single.as_ref().map(|(_, info)| info.clone()).unwrap_or(Json::Null);
        let free = !games.working && !ui.converting;
        let command = |label: String, enabled: bool, action: GAct| Item::Command { label, enabled, action: Action::Games(action) };
        let mut items = vec![command(ui.tr("play"), one && games.playing.is_none(), GAct::Play)];
        // Host: the Multiplayer window opens on the host's page with this game; greyed, with why, on a console that has none
        let mut host = ui.tr("mp_host_game");
        let refused = chosen[0].not_hosted(&ui.systems);
        let offered = one && refused.is_none();
        if let (true, Some(why)) = (one, refused) {
            host = format!("{host} ({})", ui.tr(why));
        }
        items.push(command(host, offered, GAct::Host));
        let all_favourite = chosen.iter().all(|game| game.favorite);
        items.push(command(ui.tr(if all_favourite { "favorite_remove" } else { "favorite_add" }), true, GAct::Favorite));
        items.push(command(ui.tr("game_rename"), one, GAct::Rename(chosen[0].key.clone())));
        items.push(command(ui.tr("card_fetch_info"), !games.card.pending && games.info.is_none(), GAct::FetchInfo));
        items.push(command(ui.tr("cover_into_exe"), true, GAct::Covers));
        items.push(command(ui.tr("compiled_apply_front_end_covers"), true, GAct::ApplyCovers));
        if one && info.get("undo_cover").bool() {
            items.push(command(ui.tr("front_end_undo_cover"), true, GAct::UndoCover));
        }
        items.push(command(ui.tr("cover_remove"), !one || info.get("has_cover").bool(), GAct::RemoveCover));
        items.push(Item::Separator);
        let reconvert = !games.working && self.can_reconvert();
        items.push(command(ui.tr("reconvert"), reconvert, GAct::Reconvert));
        // the answer can come late (a drive that sleeps): never another game's than the one chosen now
        if let Some((key, info)) = single.as_ref().filter(|(key, _)| one && chosen[0].key == *key) {
            items.extend(crate::core_card::rows(ui, key, info, reconvert));
        }
        items.extend(crate::phone::games_items(ui, &chosen));
        items.push(command(ui.tr("rescan"), !games.working, GAct::Rescan));
        for (level, stars) in [("extended", 2), ("thorough", 3)] {
            let deeper: Vec<&&Game> = chosen.iter().filter(|game| game.stars().max(1) < stars).collect();
            if deeper.is_empty() {
                continue;
            }
            let shared = deeper.iter().all(|game| game.base_key.is_some());
            let coins = deeper.iter().map(|game| games.depth_coins(game, level)).fold(f64::INFINITY, f64::min);
            let key = format!("go_further_{level}{}", if shared { "_coins" } else { "" });
            items.push(command(ui.strings.f(&key, &[("coins", Arg::N(coins))]), reconvert, GAct::Further(level.into())));
        }
        items.push(self.bundle_item(&chosen));
        items.push(command(ui.tr("open_folder"), true, GAct::OpenFolder));
        let mut custom = ui.tr("custom_settings");
        let hint = info.get("custom_hint").opt_str().map(str::to_string);
        if let Some(hint) = &hint {
            custom = format!("{custom} ({})", ui.tr(hint));
        }
        items.push(Item::Radio { label: custom, checked: one && info.get("custom_on").bool(), enabled: one && hint.is_none() && !info.is_null(),
                                 action: Action::Games(GAct::Custom) });
        if one && info.get("custom_profile").bool() {
            items.push(command(ui.tr("custom_settings_reset"), true, GAct::CustomReset));
        }
        items.push(Item::Separator);
        let report = Action::Extra(crate::extras::XAct::ReportGame(chosen.first().map_or(String::new(), |game| game.key.clone())));
        items.push(Item::Command { label: ui.tr("report_problem"), enabled: one && ui.sending_available, action: report });
        items.push(Item::Separator);
        items.push(command(ui.tr("delete_game"), free, GAct::Delete));
        self.ui.overlay = Some(Overlay::Menu(Menu::new(at, items)));
    }

    // --- actions ------------------------------------------------------------------------------------------------------

    pub(crate) fn games_act(&mut self, action: GAct) {
        let all = self.ui.games.chosen_keys();
        let single = if all.len() == 1 { Some(all[0].clone()) } else { None };
        let bundle = |key: &String| self.ui.games.game(key).is_some_and(Game::is_bundle);
        if matches!(action, GAct::Delete) && !all.is_empty() && all.iter().all(bundle) {
            return self.bundle_act(crate::bundle_app::BAct::Delete);
        }
        // what a game's action does is for games; a folder is opened for either
        let keys: Vec<String> = all.into_iter().filter(|key| matches!(action, GAct::OpenFolder) || !bundle(key)).collect();
        match action {
            GAct::Host => {
                if single.is_some() {
                    self.mp_open(single, false);
                }
            }
            GAct::Console(index) => {
                self.ui.games.console = index;
                self.ui.games.note = None;
                self.refilter_games();
            }
            GAct::Scan(what) => self.scan_games(what),
            GAct::State(index) => {
                self.ui.games.state = index;
                self.ui.games.note = None;
                if index == EXPLORE {
                    self.ask_explored();
                }
                self.refilter_games();
            }
            GAct::Play => self.play(),
            GAct::Favorite => {
                let value = !self.ui.games.chosen().iter().all(|game| game.favorite || game.is_bundle());
                self.set_favorite(keys, value);
            }
            GAct::Rename(key) => self.ask_rename(key),
            GAct::RenameGo(key) => {
                let name = match &self.ui.overlay {
                    Some(Overlay::Prompt(card)) => card.field(0).trim().to_string(),
                    _ => return,
                };
                self.ui.overlay = None;
                self.games_request("game_rename", obj([("key", key.into()), ("name", name.into())]), GPending::Plain);
            }
            GAct::RenameReset(key) => {
                self.ui.overlay = None;
                self.games_request("game_rename", obj([("key", key.into()), ("name", "".into())]), GPending::Plain);
            }
            GAct::FetchInfo => self.fetch_info(keys, false),
            GAct::Covers => self.games_request("covers_open", obj([("keys", keys.into()), ("kind", "card".into())]), GPending::Plain),
            GAct::QueueCovers => {
                let keys = self.ui.queue.selected_keys();
                self.games_request("covers_open", obj([("keys", keys.into()), ("kind", "queue".into())]), GPending::Plain);
            }
            GAct::ApplyCovers => self.games_request("covers_apply", obj([("keys", keys.clone().into())]), GPending::CoversApply(keys)),
            GAct::ApplyCoversGo(keys) => self.games_request("covers_apply", obj([("keys", keys.into()), ("go", true.into())]), GPending::Plain),
            GAct::UndoCover => {
                if let Some(key) = single {
                    self.games_request("cover_undo", obj([("key", key.into())]), GPending::Plain);
                }
            }
            GAct::RemoveCover => {
                let fields = obj([("keys", keys.clone().into())]);
                self.games_request("cover_remove", fields, GPending::CoverRemove(keys));
            }
            GAct::Reconvert => self.reconvert(keys, None, false),
            GAct::ReconvertWith(key, core) => self.ask_core(&key, &core),
            GAct::ReconvertWithGo(key, core) => self.reconvert_core(vec![key], None, false, Some(core)),
            GAct::Further(level) => {
                let stars = crate::games::level_stars(&level);
                let deeper = self.ui.games.chosen().iter().filter(|game| !game.is_bundle() && game.stars().max(1) < stars).map(|game| game.key.clone()).collect();
                self.reconvert(deeper, Some(level), false);
            }
            GAct::Rescan => {
                if !self.ui.games.working && !keys.is_empty() {
                    self.ui.games.working = true;
                    self.ui.games.note = Some(self.ui.tr("scanning_games"));
                    self.games_request("games_rescan", obj([("keys", keys.into())]), GPending::Started);
                }
            }
            GAct::OpenFolder => {
                if let Some(key) = keys.first() {
                    self.open_game_folder(key);
                }
            }
            GAct::Custom => {
                if let Some(key) = single {
                    self.games_request("custom_settings", obj([("key", key.into())]), GPending::Custom);
                }
            }
            GAct::CustomReset => {
                let Some(key) = single else { return };
                let title = self.ui.games.game(&key).map(|game| game.title.clone()).unwrap_or_default();
                let ui = &self.ui;
                let choices = vec![
                    Choice { label: ui.tr("dialog_no"), note: String::new(), primary: true, action: Action::None },
                    Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: false, action: Action::Games(GAct::CustomResetGo(key)) },
                ];
                let text = format!("{title}\n\n{}", ui.tr("custom_settings_reset_question"));
                self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), text, choices, Action::None)));
            }
            GAct::CustomResetGo(key) => self.games_request("custom_settings_reset", obj([("key", key.into())]), GPending::Custom),
            GAct::Delete => {
                if keys.is_empty() {
                    return;
                }
                if self.ui.games.working || self.ui.converting {
                    let text = self.ui.tr("delete_game_busy");
                    self.message(text);
                    return;
                }
                self.games_request("delete_plan", obj([("keys", keys.into())]), GPending::DeletePlan);
            }
            GAct::DeleteGo | GAct::NewPathsGo(_) | GAct::MetaUse(_) => {} // through a sheet (sheet_answer)
            GAct::MetaSkip => {
                if self.ui.games.card.message == self.ui.strings.t("card_searching") {
                    self.ui.games.card.message.clear();
                }
                self.next_info();
            }
            GAct::LookupFolder => self.lookup_picker(),
            GAct::LookupSkip => self.games_request("lookup_answer", obj([("skip", true.into())]), GPending::Plain),
            GAct::LookupCancel => self.games_request("lookup_cancel", Json::Obj(Vec::new()), GPending::Plain),
        }
    }

    /// A sheet's button: its action with what was ticked and chosen.
    pub(crate) fn sheet_answer(&mut self, action: Action, answer: Answer) {
        match action {
            Action::Games(GAct::NewPathsGo(keys)) => {
                let chosen: Vec<String> = keys.into_iter().zip(&answer.ticks).filter(|(_, ticked)| **ticked).map(|(key, _)| key).collect();
                self.reconvert(chosen, None, true);
            }
            Action::Games(GAct::DeleteGo) => {
                self.games_request("delete", obj([("with_saves", answer.check.into())]), GPending::Delete);
            }
            Action::Games(GAct::MetaUse(key)) => match answer.selected {
                Some(index) => self.meta_use(key, index),
                None => self.next_info(),
            },
            Action::Games(GAct::MetaSkip) => self.games_act(GAct::MetaSkip),
            Action::Copies(remove) => self.copies_answered(remove),
            Action::Bundle(crate::bundle_app::BAct::DeleteGo) => self.bundle_delete_go(),
            _ => {}
        }
    }

    /// New paths (gui_collection.choose_new_paths): the games concerned, all ticked; the ticked ones are reconverted.
    pub(crate) fn choose_new_paths(&mut self) {
        let ui = &self.ui;
        let games = ui.games.new_paths(&ui.target);
        if games.is_empty() || ui.converting {
            return;
        }
        let keys: Vec<String> = games.iter().map(|game| game.key.clone()).collect();
        let rows = games.iter().map(|game| SheetRow {
            cells: vec![game.title.clone(), ui.systems.get(&game.system).map_or(String::new(), |system| system.name.clone())],
            tick: Some(true), indent: false,
        }).collect();
        let buttons = vec![
            Choice { label: ui.tr("reconvert"), note: String::new(), primary: true, action: Action::Games(GAct::NewPathsGo(keys)) },
            Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: false, action: Action::None },
        ];
        let title = ui.strings.f("recompile_new_paths", &[("count", games.len().into())]);
        let mut sheet = Sheet::new(title, ui.tr("new_paths_question"), rows, buttons, Action::None);
        sheet.need = Need::Tick;
        self.ui.overlay = Some(Overlay::Sheet(sheet));
    }

    /// « Delete game… »'s confirmation (compiled_games_view.delete_dialog): what goes, the saves box (unticked), what stays.
    fn delete_dialog(&mut self, plan: &Json) {
        let ui = &self.ui;
        let refused: Vec<&str> = plan.get("refused").arr().iter().map(|title| title.str()).collect();
        let plans = plan.get("plans").arr();
        if !refused.is_empty() {
            let text = ui.strings.f("delete_game_refused", &[("titles", refused.join(", ").into())]);
            if plans.is_empty() {
                self.message(text);
                return;
            }
            let logged = self.ui.log_f("delete_game_refused", &[("titles", refused.join(", ").into())]);
            self.ui.games.log_line(&logged);
        }
        if plans.is_empty() {
            return;
        }
        let ui = &self.ui;
        let mut rows = Vec::new();
        for item in plans {
            rows.push(SheetRow { cells: vec![item.get("title").str().to_string()], tick: None, indent: false });
            for path in item.get("files").arr() {
                rows.push(SheetRow { cells: vec![path.str().to_string()], tick: None, indent: true });
            }
        }
        let trash = plan.get("trash").bool();
        let saves = plan.get("saves").num() as usize;
        let buttons = vec![
            Choice { label: ui.tr("delete_game_confirm"), note: String::new(), primary: false, action: Action::Games(GAct::DeleteGo) },
            Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: true, action: Action::None },
        ];
        let question = ui.strings.f("delete_game_question", &[("count", plans.len().into())]);
        let mut sheet = Sheet::new(ui.tr("delete_game_title"), question, rows, buttons, Action::None);
        sheet.notes = vec![(ui.tr(if trash { "delete_game_trash" } else { "delete_game_final" }), if trash { Tone::Muted } else { Tone::Error })];
        sheet.check = Some((ui.strings.f("delete_game_saves", &[("count", saves.into())]), false, saves > 0));
        // the bundles that hold a game use its saves
        sheet.after = plan.get("bundles").arr().iter().take(3)
            .map(|name| (ui.strings.f("bundle_uses_saves", &[("names", name.str().into())]), Tone::Error)).collect();
        sheet.after.push((ui.tr("delete_game_kept"), Tone::Muted));
        if plan.get("kept").bool() {
            sheet.after.push((ui.tr("delete_game_shared_kept"), Tone::Muted));
        }
        self.ui.overlay = Some(Overlay::Sheet(sheet));
    }

    // --- the ROM lookup of a reconversion -----------------------------------------------------------------------------

    /// Another card replaced the lookup's question and is closed now: the question comes back (the lookup waits for its answer).
    pub(crate) fn lookup_again(&mut self) -> bool {
        if self.ui.overlay.is_some() || self.native.waiting.is_some() {
            return false;
        }
        let Some(event) = self.lookup_question.take() else { return false };
        self.lookup_ask(&event);
        true
    }

    fn lookup_ask(&mut self, event: &Json) {
        self.lookup_question = Some(event.clone());
        self.ui.jobs.asks_folder = true;
        let ui = &self.ui;
        let console = event.get("console").str().to_string();
        let count = event.get("count").num() as usize;
        self.lookup_words = Some((console.clone(), count, event.get("start").str().to_string()));
        // A reconversion from the game's own export failed: why, then the folder of its original.
        let reason = event.get("reason").str().to_string();
        if !reason.is_empty() {
            let choices = vec![
                Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: false, action: Action::Games(GAct::LookupCancel) },
                Choice { label: ui.tr("picker_choose"), note: String::new(), primary: true, action: Action::Games(GAct::LookupFolder) },
            ];
            self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), reason, choices, Action::Games(GAct::LookupCancel))));
            return;
        }
        if !event.get("again").bool() {
            self.lookup_picker();
            return;
        }
        let titles: Vec<&str> = event.get("titles").arr().iter().map(|title| title.str()).collect();
        let mut listed = titles.iter().take(6).copied().collect::<Vec<_>>().join("\n");
        if titles.len() > 6 {
            listed.push_str("\n…");
        }
        let text = ui.strings.f("rom_folder_missing", &[("console", console.as_str().into()), ("count", count.into()), ("titles", listed.into())]);
        let choices = vec![
            Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: false, action: Action::Games(GAct::LookupCancel) },
            Choice { label: ui.tr("dialog_no"), note: String::new(), primary: false, action: Action::Games(GAct::LookupSkip) },
            Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: true, action: Action::Games(GAct::LookupFolder) },
        ];
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), text, choices, Action::Games(GAct::LookupCancel))));
    }

    fn lookup_picker(&mut self) {
        let Some((console, count, start)) = self.lookup_words.clone() else { return };
        let ui = &self.ui;
        let title = ui.strings.f("locate_rom_folder", &[("console", console.as_str().into()), ("count", count.into())]);
        let start = if !start.is_empty() { start } else if std::path::Path::new(&self.roms_dir).is_dir() { self.roms_dir.clone() } else { self.home_dir.clone() };
        let words = PickerWords { title, choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"),
                                  all_files: ui.tr("picker_all_files"), rom_files: ui.tr("picker_rom_files") };
        self.ui.picker_for = Some("lookup".into());
        self.show_picker(Picker::new(true, words, start.clone(), Vec::new()), start);
    }

    /// A folder picked (or the picker cancelled) for something of Compiled Games: true when it was for it.
    pub(crate) fn games_picked(&mut self, purpose: &str, paths: Option<Vec<String>>) -> bool {
        if purpose == "lookup" {
            let folder = paths.and_then(|paths| paths.into_iter().next());
            if folder.is_some() {
                self.ui.games.note = Some(self.ui.tr("rom_searching"));
            }
            self.games_request("lookup_answer", obj([("folder", folder.into())]), GPending::Plain);
        } else if purpose == "games_folder" {
            if let Some(folder) = paths.and_then(|paths| paths.into_iter().next()) {
                self.scan_games(What::Folder(folder));
            }
        } else if let Some(key) = purpose.strip_prefix("cover:") {
            if let Some(path) = paths.and_then(|paths| paths.into_iter().next()) {
                self.games_request("cover_give", obj([("key", key.into()), ("path", path.into())]), GPending::CoverGive);
            }
        } else {
            return false;
        }
        true
    }

    /// A picker for `purpose` (`picker_for`): a folder without `patterns`, else files, `filter` naming the files they match.
    pub(crate) fn open_folder_picker(&mut self, purpose: &str, title: String, start: String, patterns: Vec<String>, filter: &str) {
        let ui = &self.ui;
        let folders = patterns.is_empty();
        let words = PickerWords { title, choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"),
                                  all_files: ui.tr("picker_all_files"), rom_files: ui.tr(filter) };
        let start = if std::path::Path::new(&start).is_dir() { start } else { self.home_dir.clone() };
        self.ui.picker_for = Some(purpose.into());
        self.show_picker(Picker::new(folders, words, start.clone(), patterns), start);
    }

    // --- the toolbar's buttons of the view ----------------------------------------------------------------------------

    pub(crate) fn games_button(&mut self, btn: crate::view::Btn) {
        use crate::view::Btn;
        match btn {
            Btn::Queue => self.show_games(false),
            Btn::Library => self.show_games(true),
            Btn::Play => self.play(),
            Btn::ScanGames => self.scan_games(self.scan_picked()),
            Btn::ScanAll => self.scan_games(What::All),
            Btn::ScanStop => self.scan_press(Hit::Stop),
            Btn::ScanFolder => {
                let title = self.ui.tr("scan_folder");
                let start = self.home_dir.clone();
                self.open_folder_picker("games_folder", title, start, Vec::new(), "images");
            }
            Btn::NewPaths => self.choose_new_paths(),
            _ => {}
        }
    }

    // --- the pointer, the wheel and the keys of the view --------------------------------------------------------------

    pub(crate) fn games_press(&mut self, target: Target, right: bool) {
        let Some(l) = self.layout.games.clone() else { return };
        let (x, y) = self.mouse;
        if target != Target::GSearch {
            self.ui.games.editing = None;
        }
        match target {
            Target::GMachine(index) if !right => self.games_act(GAct::Console(index)),
            Target::GMachine(index) => {
                let system = index.checked_sub(1).and_then(|at| self.ui.system_order.get(at)).and_then(|id| self.ui.systems.get(id));
                let (label, what) = system.map_or_else(|| (self.ui.tr("scan_all"), What::All), |system| {
                    (self.ui.strings.f("scan_system", &[("system", system.label.clone().into())]), What::Machines(vec![system.id.clone()]))
                });
                let item = Item::Command { label, enabled: !self.ui.games.working, action: Action::Games(GAct::Scan(what)) };
                self.ui.overlay = Some(Overlay::Menu(Menu::new((x, y), vec![item])));
            }
            Target::Scan(hit) if !right => self.scan_press(hit),
            Target::GConsole if !right => {
                let entries = crate::games::console_entries(&self.ui);
                let mut list = Dropdown::new(l.console, entries, self.ui.games.console, |index| Action::Games(GAct::Console(index)));
                list.groups = crate::model::family_groups(&self.ui.systems, &self.ui.system_order, 1, &self.ui.strings);
                list.makers = crate::model::maker_groups(&self.ui.systems, &self.ui.system_order, 1);
                list.tips = crate::model::machine_tips(&self.ui.systems, &self.ui.system_order, 1);
                self.ui.overlay = Some(Overlay::Dropdown(list));
            }
            Target::GState if !right => {
                let entries = crate::games::state_entries(&self.ui);
                self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(l.state, entries, self.ui.games.state, |index| Action::Games(GAct::State(index)))));
            }
            Target::GFavorites if !right => {
                self.ui.games.favorites = !self.ui.games.favorites;
                self.ui.games.note = None;
                self.refilter_games();
            }
            Target::GSearch if !right => {
                let search = self.ui.games.search.clone();
                let (s, shift, modern) = (self.gs(), self.mods.shift_key(), self.ui.modern());
                let edit = self.ui.games.editing.get_or_insert_with(|| crate::form::Editing::new("search".into(), &search));
                if let Some(text) = &mut self.text {
                    edit.place(&search, &search, x - l.search.x - crate::form::field_pad(s, modern), text, crate::games::field_style(s, modern), shift);
                }
            }
            Target::GHeadingEdge(edge) if !right => self.columns_pressed(true, edge, x),
            Target::GHeading(_) | Target::GHeadingEdge(_) if right => self.columns_menu(true),
            Target::GHeading(index) if !right => {
                let column = l.columns[index].0;
                let games = &mut self.ui.games;
                let (sorted, reverse) = games.sort.unwrap_or((GCol::Title, false));
                games.sort = Some((column, sorted == column && !reverse));
                self.refilter_games();
            }
            Target::GBar if !right => {
                let games = &mut self.ui.games;
                let total = games.shown.len() as f32;
                let (top, h) = thumb(l.bar, games.first as f32, l.rows_shown as f32, total);
                if y >= top && y < top + h {
                    self.drag = Some(crate::app::Drag::GamesThumb(y - top));
                } else {
                    let page = l.rows_shown.max(1);
                    games.first = if y < top { games.first.saturating_sub(page) } else { games.first + page };
                    games.first = games.first.min(games.shown.len().saturating_sub(l.rows_shown));
                }
            }
            Target::GRow(index) if right => {
                let Some(key) = self.ui.games.shown_game(index).map(|game| game.key.clone()) else { return };
                if !self.ui.games.selected.contains(&key) {
                    self.ui.games.selected = HashSet::from([key.clone()]);
                    self.ui.games.anchor = Some(index);
                    self.card_follow();
                }
                let keys = self.ui.games.chosen_keys();
                if keys.len() == 1 && !self.ui.games.game(&keys[0]).is_some_and(Game::is_bundle) {
                    self.games_request("game_menu", obj([("key", keys[0].clone().into())]), GPending::Menu((x, y), keys[0].clone()));
                } else {
                    self.open_games_menu((x, y), None);
                }
            }
            Target::GRow(index) => {
                // the star's column marks the game a favourite (compiled_games_view.star_clicked)
                let column = l.columns.iter().find(|&&(_, at, w)| x >= l.heading.x + at && x < l.heading.x + at + w).map(|c| c.0);
                if column == Some(GCol::Favorite) && !self.ui.games.working {
                    if let Some(game) = self.ui.games.shown_game(index).filter(|game| !game.is_bundle()) {
                        let (key, value) = (game.key.clone(), !game.favorite);
                        self.set_favorite(vec![key], value);
                    }
                    return;
                }
                let double = self.last_click.is_some_and(|(row, at)| row == Target::GRow(index) && at.elapsed() < DOUBLE_CLICK);
                self.click_game(index);
                self.last_click = Some((Target::GRow(index), Instant::now()));
                if double && !self.mods.shift_key() && !self.mods.control_key() {
                    self.last_click = None;
                    self.play();
                }
            }
            Target::GEmpty if !right => {
                self.ui.games.selected.clear();
                self.card_follow();
            }
            Target::Card(btn) if !right => self.card_button(btn),
            // a finger has no pointer to rest
            Target::CardCore if !right => self.ui.tooltip = self.ui.tooltip_for(target).map(|text| (text, self.mouse)),
            Target::Grip(grip) if !right => self.grip_press(grip),
            _ => {}
        }
    }

    pub(crate) fn games_thumb(&mut self, grab: i32, y: i32) {
        let Some(l) = &self.layout.games else { return };
        let games = &mut self.ui.games;
        let total = games.shown.len() as f32;
        let shown = l.rows_shown as f32;
        let (_, thumb_h) = thumb(l.bar, 0.0, shown, total);
        let room = (l.bar.h - thumb_h).max(1) as f32;
        let share = ((y - grab - l.bar.y) as f32 / room).clamp(0.0, 1.0);
        games.first = (share * (total - shown).max(0.0)).round() as usize;
    }

    pub(crate) fn games_wheel(&mut self, lines: i32) {
        let Some(l) = &self.layout.games else { return };
        let (x, y) = self.mouse;
        if let Some(bar) = self.layout.modern.as_ref().filter(|bar| bar.machines.view.contains(x, y)) {
            self.ui.machines_down = (self.ui.machines_down.min(bar.machines.most) - lines * bar.machines.row).clamp(0, bar.machines.most);
            return;
        }
        if l.info.contains(x, y) {
            let card = &mut self.ui.games.card;
            card.info_first = (card.info_first as i32 - lines).clamp(0, card.info_lines as i32) as usize;
            card.info_touched = Some(Instant::now());
            return;
        }
        if l.table.contains(x, y) {
            let games = &mut self.ui.games;
            let most = games.shown.len().saturating_sub(l.rows_shown) as i32;
            games.first = (games.first as i32 - lines).clamp(0, most.max(0)) as usize;
        }
    }

    pub(crate) fn games_key(&mut self, key: &Key, typed: Option<&str>) -> bool {
        let control = self.mods.control_key() || self.mods.super_key();
        if let Some(mut edit) = self.ui.games.editing.take() {
            let mut text = self.ui.games.search.clone();
            let result = edit.key(&mut text, key, typed, control, self.mods.shift_key(), false);
            match result {
                Edit::Done | Edit::Next(_) => {
                    if matches!(key, Key::Named(NamedKey::Escape)) {
                        text.clear();
                    }
                    self.ui.games.search = text;
                    self.ui.games.search_due = Some(Instant::now());
                    return true;
                }
                Edit::Changed => {
                    self.ui.games.search = text;
                    self.ui.games.search_due = Some(Instant::now() + SEARCH_DELAY);
                }
                Edit::Paste => self.request("clipboard_get", Json::Obj(Vec::new()), Pending::Games(GPending::Paste)),
                Edit::Copy(chosen) => self.request("clipboard_set", obj([("text", chosen.into())]), Pending::Ignore),
                Edit::Moved | Edit::Nothing => {}
            }
            self.ui.games.editing = Some(edit);
            return true;
        }
        let rows = self.layout.games.as_ref().map_or(1, |l| l.rows_shown.max(1)) as i32;
        match key {
            Key::Named(NamedKey::ArrowDown) => self.move_game(1),
            Key::Named(NamedKey::ArrowUp) => self.move_game(-1),
            Key::Named(NamedKey::PageDown) => self.move_game(rows),
            Key::Named(NamedKey::PageUp) => self.move_game(-rows),
            Key::Named(NamedKey::Enter) => self.play(),
            Key::Named(NamedKey::Delete) => self.games_act(GAct::Delete),
            Key::Character(letter) if control && letter.eq_ignore_ascii_case("a") => {
                let games = &mut self.ui.games;
                games.selected = games.shown.iter().map(|&at| games.list[at].key.clone()).collect();
                self.card_follow();
            }
            Key::Character(letter) if control && letter.eq_ignore_ascii_case("f") => {
                let search = self.ui.games.search.clone();
                let mut edit = crate::form::Editing::new("search".into(), &search);
                edit.anchor = 0;
                self.ui.games.editing = Some(edit);
            }
            _ => return false,
        }
        true
    }

    /// Timers of the view: the search's delay, the details scrolling by themselves. The next moment one is due.
    pub(crate) fn games_tick(&mut self) -> Option<Instant> {
        let mut wake = None;
        let games = &mut self.ui.games;
        if let Some(due) = games.search_due {
            if due <= Instant::now() {
                games.search_due = None;
                games.note = None;
                self.refilter_games();
                self.redraw();
            } else {
                wake = Some(due);
            }
        }
        let card = &mut self.ui.games.card;
        if self.ui.games.open && card.info_lines > 0 && !card.info_hover && self.ui.hover != Some(Target::CardCore) {
            let touched = *card.info_touched.get_or_insert_with(Instant::now);
            let due = touched + INFO_REST.max(INFO_STEP);
            if due <= Instant::now() {
                card.info_first = if card.info_first >= card.info_lines { 0 } else { card.info_first + 1 };
                // back at the top, it rests again; otherwise one more line after a step
                card.info_touched = Some(if card.info_first == 0 { Instant::now() } else { Instant::now() - INFO_REST + INFO_STEP });
                self.redraw();
            } else {
                wake = Some(wake.map_or(due, |other: Instant| other.min(due)));
            }
        }
        wake
    }

    // --- the box-art window -------------------------------------------------------------------------------------------

    /// A click on the box-art window (or outside it, which does nothing).
    pub(crate) fn covers_click(&mut self, x: i32, y: i32) {
        let Some(window) = &mut self.ui.covers else { return };
        let ask = window.click(x, y);
        self.covers_ask(ask);
    }

    fn covers_ask(&mut self, ask: Ask) {
        match ask {
            Ask::Nothing | Ask::Redraw => {}
            Ask::Choose(key) => {
                let title = self.ui.covers.as_ref().and_then(|window| window.rows.iter().find(|row| row.key == key))
                    .map(|row| row.title.clone()).unwrap_or_default();
                let title = self.ui.strings.f("cover_ask_pick", &[("title", title.into())]);
                let start = self.boxart_dir.clone();
                let patterns = self.cover_patterns.clone();
                self.open_folder_picker(&format!("cover:{key}"), title, start, patterns, "images");
            }
            Ask::Title(key, typed) => {
                if let Some(window) = &mut self.ui.covers {
                    window.status = format!("{}…", self.ui.strings.t("cover_title_window"));
                }
                self.games_request("cover_title", obj([("key", key.into()), ("typed", typed.into())]), GPending::Plain);
            }
            Ask::Skip(key) => self.games_request("cover_skip", obj([("key", key.into())]), GPending::Plain),
            Ask::Close => {
                self.ui.covers = None;
                self.games_request("covers_close", Json::Obj(Vec::new()), GPending::Plain);
            }
            Ask::Never => {
                self.ui.covers = None;
                self.games_request("cover_never", Json::Obj(Vec::new()), GPending::Plain);
            }
        }
    }

    pub(crate) fn covers_key(&mut self, key: &Key, typed: Option<&str>) {
        let control = self.mods.control_key() || self.mods.super_key();
        let shift = self.mods.shift_key();
        let Some(window) = &mut self.ui.covers else { return };
        if let Some(mut edit) = window.editing.take() {
            let mut text = window.typed.clone();
            match edit.key(&mut text, key, typed, control, shift, false) {
                Edit::Done if matches!(key, Key::Named(NamedKey::Enter)) => {
                    window.typed = text;
                    window.editing = Some(edit);
                    let ask = window.go();
                    self.covers_ask(ask);
                    return;
                }
                Edit::Done => {
                    window.titled = None;
                    return;
                }
                Edit::Changed => window.typed = text,
                Edit::Paste => {
                    window.editing = Some(edit);
                    self.request("clipboard_get", Json::Obj(Vec::new()), Pending::Games(GPending::Paste));
                    return;
                }
                Edit::Copy(chosen) => {
                    window.editing = Some(edit);
                    self.request("clipboard_set", obj([("text", chosen.into())]), Pending::Ignore);
                    return;
                }
                _ => {}
            }
            window.editing = Some(edit);
            return;
        }
        if matches!(key, Key::Named(NamedKey::Escape)) {
            self.covers_ask(Ask::Close);
        }
    }

    /// Files dropped while the box-art window is open: the image goes to the game under the pointer, or the only one waiting.
    pub(crate) fn covers_drop(&mut self, paths: &[String]) -> bool {
        let Some(window) = &mut self.ui.covers else { return false };
        match (window.drop_target(self.mouse), paths.first()) {
            (Some(key), Some(path)) => {
                window.status.clear();
                let fields = obj([("key", key.into()), ("path", path.clone().into())]);
                self.games_request("cover_give", fields, GPending::CoverGive);
            }
            _ => window.status = self.ui.strings.t("cover_ask_drop_on_row"),
        }
        true
    }
}

impl crate::games::Games {
    /// One of the converter's lines under the list (the last two kept).
    pub fn log_line(&mut self, text: &str) {
        for line in text.lines().map(str::trim).filter(|line| !line.is_empty()) {
            let line = if line.chars().count() <= LOG_WIDTH { line.to_string() } else {
                format!("{}…", line.chars().take(LOG_WIDTH - 1).collect::<String>())
            };
            self.log.push_back(line);
            while self.log.len() > LOG_SHOWN {
                self.log.pop_front();
            }
        }
    }
}

/// The « Rename » card of one game (Compiled Games and the front-end): the name shown now, OK, « Original name » when the player
/// gave one (the game's own title in its note), Cancel. Nothing is converted again (game_names.py).
pub(crate) fn rename_prompt(ui: &crate::app::Ui, key: String) -> Option<Prompt> {
    let game = ui.games.game(&key)?;
    // the name without its automatic difference (« (4P) »), which follows it anyway: OK on an untouched card changes nothing
    let shown = game.title.strip_suffix(game.tag.as_str()).unwrap_or(&game.title).to_string();
    let (renamed, real) = (game.renamed, game.real_title.clone());
    let mut buttons = vec![Button { label: ui.tr("game_rename_title"), primary: true, action: Action::Games(GAct::RenameGo(key.clone())) }];
    if renamed {
        buttons.push(Button { label: ui.tr("game_rename_original"), primary: false, action: Action::Games(GAct::RenameReset(key)) });
    }
    buttons.push(Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::None });
    let mut card = Prompt::new(ui.tr("game_rename_title"), ui.tr("game_rename_note"), buttons, Action::None);
    card.fields = vec![Field { label: String::new(), text: shown, shown: true, width: 416.0 }];
    if renamed {
        card.note = format!("{}{}{real}", ui.tr("game_rename_original"), ui.tr("label_colon"));
    }
    card.focus(0);
    Some(card)
}
