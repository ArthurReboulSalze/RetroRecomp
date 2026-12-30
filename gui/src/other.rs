//! The front-end's « Other » category (Arthur, 27 December 2026): the player's own programs, beside the favourites, each with a name and a picture.
//! None is a compiled game: they live here (`FrontEnd::other`), never in `Games::list`. This file asks the converter for them
//! (ui_bridge_programs.py), says what their tiles do, and holds the pad while one runs; the card is other_card.rs's.

use crate::app::{App, Pending};
use crate::games::Game;
use crate::json::{obj, Json};
use crate::other_card::{Card, Doing, Kept};
use crate::overlay::{Overlay, Picker, PickerWords};
use crate::wall::{icon_key, MenuRow, WAct, WallMenu, ADD, OTHER};
use crate::wall_app::WPending;
use std::collections::HashMap;
use std::time::{Duration, Instant};

/// The window back in front this long after a program took its place: the player left it, whatever still runs.
const BACK: Duration = Duration::from_secs(3);
/// A program that never took the window's place: the front-end is the player's again after this long.
const NEVER_SEEN: Duration = Duration::from_secs(30);

/// What a tile, a menu's row or the card's button does.
#[derive(Clone, Debug, PartialEq)]
pub enum OAct {
    /// Choose a program to add.
    Add,
    Edit(String),
    /// « Remove from the list », then the player's yes.
    Remove(String),
    RemoveGo(String),
    /// Choose where a program that is gone is now.
    Find(String),
    // --- the card's
    Program,
    Picture,
    Save,
    Close,
    PlaceCursor,
    Copy(String),
}

/// What an answer of the converter is for.
pub enum OPending {
    List,
    /// A program read, for a new card.
    Card,
    /// Something of the card, whose draft this is.
    Draft(f64),
    Saved(f64),
    Start(String),
    Plain,
}

/// A program that was started, until it has ended or the player is back.
pub struct Running {
    key: String,
    since: Instant,
    /// Another window took the front since.
    left: bool,
    /// Since when this window is in front.
    front: Option<Instant>,
    told: bool,
}

#[derive(Default)]
pub struct Programs {
    /// The category's name and its last tile's, in the language.
    pub name: String,
    pub add: String,
    pub games: Vec<Game>,
    /// What the line under the wall says of each: its file.
    pub files: HashMap<String, String>,
    pub running: Option<Running>,
    /// The card that is open, as last seen: the window's own picker or a message can take its place, and it comes back after them (`other_go_on`).
    pub kept: Option<Kept>,
    /// The program just added or changed: its tile is chosen once the list has it.
    pub chosen: Option<String>,
    /// The last thing pressed was the gamepad's: a file is then chosen in the window's own picker, which the pad moves.
    pub by_pad: bool,
}

impl Programs {
    /// The compiled games, then the programs, then the tile that adds one.
    pub fn beside(&self, games: &[Game]) -> Vec<Game> {
        let add = Game { key: ADD.into(), system: OTHER.into(), title: self.add.clone(), ..Game::default() };
        games.iter().chain(&self.games).cloned().chain([add]).collect()
    }
}

/// Running, seen at `now` with this window in front or not: when the front-end is the player's again, None once it is.
fn back_at(running: &mut Running, in_front: bool, now: Instant) -> Option<Instant> {
    if in_front {
        let front = *running.front.get_or_insert(now);
        let due = if running.left { front.max(running.since) + BACK } else { running.since + NEVER_SEEN };
        (due > now).then_some(due)
    } else {
        (running.left, running.front) = (true, None);
        Some(now + NEVER_SEEN)
    }
}

impl App {
    pub(crate) fn other_request(&mut self, op: &str, fields: Json, pending: OPending) {
        self.request(op, fields, Pending::Wall(WPending::Other(pending)));
    }

    pub(crate) fn other_card(&mut self) -> Option<&mut Card> {
        match &mut self.ui.overlay {
            Some(Overlay::Program(card)) => Some(card),
            _ => None,
        }
    }

    pub(crate) fn other_act(&mut self, act: OAct) {
        match act {
            OAct::Add => self.choose_program("program".into()),
            OAct::Find(key) => self.choose_program(format!("program_find:{key}")),
            OAct::Edit(key) => self.other_request("program_edit", obj([("key", key.into())]), OPending::Card),
            OAct::Remove(key) => {
                let Some(name) = self.ui.wall.game(&key).map(|game| game.title.clone()) else { return };
                let ui = &self.ui;
                let row = |label: &str, act: WAct| MenuRow { label: ui.tr(label), enabled: true, act, note: Some(ui.tr("other_remove_note")) };
                let rows = vec![row("other_remove_go", WAct::Other(OAct::RemoveGo(key))), row("knowledge_cancel", WAct::Nothing)];
                let heading = ui.strings.f("other_remove_question", &[("name", name.into())]);
                self.ui.wall.menu = Some(WallMenu::new(heading, rows, 1, true));
            }
            OAct::RemoveGo(key) => self.other_request("program_remove", obj([("key", key.into())]), OPending::Plain),
            OAct::Program => {
                if let Some(draft) = self.other_card().map(|card| card.draft) {
                    self.choose_program(format!("program_card:{draft}"));
                }
            }
            OAct::Picture => {
                let Some(draft) = self.other_card().map(|card| card.draft) else { return };
                let title = self.ui.tr("other_picture");
                let start = self.home_dir.clone();
                let patterns = self.cover_patterns.clone();
                self.other_picker(format!("program_picture:{draft}"), title, start, patterns, "images", false);
            }
            OAct::Save => {
                let Some(card) = self.other_card() else { return };
                (card.doing, card.error) = (Doing::Saving, String::new());
                let (draft, name) = (card.draft, card.name.trim().to_string());
                self.other_request("program_save", obj([("draft", Json::Num(draft)), ("name", name.into())]), OPending::Saved(draft));
            }
            OAct::Close => (self.ui.overlay, self.ui.wall.other.kept) = (None, None),
            OAct::PlaceCursor => {
                let (x, shift, scale, modern) = (self.mouse.0, self.mods.shift_key(), crate::paint::Scale(self.scale), self.ui.modern());
                if let (Some(Overlay::Program(card)), Some(text)) = (&mut self.ui.overlay, &mut self.text) {
                    card.place(x, text, scale, shift, modern);
                }
            }
            OAct::Copy(text) => self.request("clipboard_set", obj([("text", text.into())]), Pending::Ignore),
        }
    }

    /// A tile pressed (A, Enter, a double click): start it, find it again when it is gone, or add one.
    pub(crate) fn other_play(&mut self, key: &str) {
        if key == ADD {
            return self.other_act(OAct::Add);
        }
        let Some(game) = self.ui.wall.game(key) else { return };
        if game.status == "missing" {
            let (ui, path) = (&self.ui, game.executable.clone());
            let row = |label: String, act: WAct, note: Option<String>| MenuRow { label, enabled: true, act, note };
            let rows = vec![row(ui.tr("other_find"), WAct::Other(OAct::Find(key.into())), Some(ui.strings.f("other_was", &[("path", path.into())]))),
                            row(ui.tr("other_remove"), WAct::Other(OAct::Remove(key.into())), Some(ui.tr("other_remove_note"))),
                            row(ui.tr("knowledge_cancel"), WAct::Nothing, None)];
            let heading = ui.strings.f("other_gone_question", &[("name", game.title.clone().into())]);
            self.ui.wall.menu = Some(WallMenu::new(heading, rows, 0, true));
            return;
        }
        if self.ui.games.playing.is_none() {
            // from the press on: Windows may ask the player for administrator rights before the converter answers
            self.ui.games.playing = Some(key.into());
            let owner = Json::Num(self.owner_handle());
            self.other_request("program_start", obj([("key", key.into()), ("owner", owner)]), OPending::Start(key.into()));
        }
    }

    /// The actions menu of a program, or of the tile that adds one.
    pub(crate) fn other_menu(&mut self) {
        let ui = &self.ui;
        let Some(game) = ui.wall.focused() else { return };
        let row = |label: &str, act: WAct| MenuRow { label: ui.tr(label), enabled: true, act, note: None };
        let tv = if ui.wall.fullscreen { "front_end_tv_leave" } else { "front_end_tv" };
        let look = vec![row("front_end_search_open", WAct::OpenSearch), row(tv, WAct::Tv)];
        let leave = vec![row("front_end_leave", WAct::Leave), row("front_end_quit", WAct::Quit)];
        let key = game.key.clone();
        let groups = if key == ADD {
            vec![vec![row("other_add", WAct::Other(OAct::Add))], look, leave]
        } else {
            let first = if game.status == "missing" { row("other_find", WAct::Other(OAct::Find(key.clone()))) } else { row("other_start", WAct::Play) };
            let favourite = row(if game.favorite { "favorite_remove" } else { "favorite_add" }, WAct::Favorite(vec![key.clone()], !game.favorite));
            let remove = MenuRow { note: Some(ui.tr("other_remove_note")), ..row("other_remove", WAct::Other(OAct::Remove(key.clone()))) };
            vec![vec![first, favourite, row("other_edit", WAct::Other(OAct::Edit(key)))], look, vec![remove], leave]
        };
        self.ui.wall.menu = Some(WallMenu::grouped(game.title.clone(), groups, 0, ui.wall.list_menu));
    }

    // --- the files --------------------------------------------------------------------------------------------------------

    fn choose_program(&mut self, purpose: String) {
        let patterns = if cfg!(windows) { ["*.exe", "*.lnk", "*.url", "*.bat", "*.cmd"].map(str::to_string).to_vec() } else { Vec::new() };
        let title = self.ui.tr("other_choose");
        let start = self.home_dir.clone();
        self.other_picker(purpose, title, start, patterns, "other_files", true);
    }

    fn other_picker(&mut self, purpose: String, title: String, start: String, patterns: Vec<String>, filter: &str, shortcuts: bool) {
        let ui = &self.ui;
        let words = PickerWords { title, choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"), all_files: ui.tr("picker_all_files"), rom_files: ui.tr(filter) };
        let mut picker = Picker::new(false, words, start.clone(), patterns);
        picker.only_roms = !picker.patterns.is_empty();         // Linux: nothing in a program's name tells it from another file
        picker.shortcuts = shortcuts;
        self.ui.picker_for = Some(purpose);
        if self.ui.wall.other.by_pad {
            self.builtin_picker(picker, start);
        } else {
            self.show_picker(picker, start);
        }
    }

    /// The card whose place was taken comes back, once nothing is there.
    pub(crate) fn other_card_back(&mut self) {
        if let (Some(kept), None) = (&self.ui.wall.other.kept, &self.ui.overlay) {
            self.ui.overlay = Some(Overlay::Program(Box::new(kept.card())));
            self.redraw();
        }
    }

    /// Files chosen for « Other »: false when they are for something else.
    pub(crate) fn other_picked(&mut self, purpose: &str, paths: &[String]) -> bool {
        let Some((what, of)) = purpose.split_once(':').or(Some((purpose, ""))).filter(|(what, _)| what.starts_with("program")) else { return false };
        self.other_card_back();
        let Some(path) = paths.first().map(|path| Json::from(path.as_str())) else { return true };
        let draft = of.parse::<f64>().unwrap_or(0.0);
        match what {
            "program" => self.other_request("program_read", obj([("path", path)]), OPending::Card),
            "program_find" => self.other_request("program_find", obj([("key", of.into()), ("path", path)]), OPending::Plain),
            _ => {
                if let Some(card) = self.other_card() {
                    (card.doing, card.error) = (Doing::Reading, String::new());
                }
                let op = if what == "program_card" { "program_read" } else { "program_picture" };
                self.other_request(op, obj([("path", path), ("draft", Json::Num(draft))]), OPending::Draft(draft));
            }
        }
        true
    }

    /// Files dropped on the window while the card is open: the first is its picture, wherever it falls. They never go to the queue, even with a
    /// message or the picker over the card, or while the card waits for the converter. False: no card, they are for something else.
    pub(crate) fn other_drop(&mut self, paths: &[String]) -> bool {
        let Some(card) = self.other_card() else { return self.ui.wall.other.kept.is_some() };
        if card.doing == Doing::Nothing {
            let purpose = format!("program_picture:{}", card.draft);
            self.other_picked(&purpose, paths);
        }
        true
    }

    // --- the converter's answers ------------------------------------------------------------------------------------------

    pub(crate) fn load_programs(&mut self) {
        self.other_request("programs", Json::Obj(Vec::new()), OPending::List);
    }

    pub(crate) fn other_answer(&mut self, pending: OPending, answer: &Json, error: Option<String>) {
        match pending {
            OPending::List => {
                if error.is_some() {
                    return;                                 // an older converter: the category stays empty
                }
                let other = &mut self.ui.wall.other;
                other.games = answer.get("programs").arr().iter().map(Game::from_json).collect();
                other.files = answer.get("programs").arr().iter().map(|row| (row.get("key").str().to_string(), row.get("file").str().to_string())).collect();
                if self.ui.wall.open {
                    self.wall_rebuild(true);
                    self.ui.wall.asked_view = None;
                    let wall = &self.ui.wall;
                    let chosen = wall.other.chosen.as_ref().and_then(|key| wall.games.iter().position(|&at| wall.list[at].key == *key));
                    self.ui.wall.other.chosen = None;
                    if let Some(index) = chosen {
                        self.wall_go(index);
                    }
                }
            }
            OPending::Card => match error {
                Some(error) => self.message(error),
                None if self.ui.overlay.is_none() && self.ui.wall.open => {
                    self.ui.overlay = Some(Overlay::Program(Box::new(Card::new(answer))));
                    self.other_go_on();
                }
                None => {}
            },
            OPending::Draft(draft) => {
                if let Some(card) = self.other_card().filter(|card| card.draft == draft) {
                    card.doing = Doing::Nothing;
                    match error {
                        Some(error) => card.error = error,
                        None => card.read(answer),
                    }
                } else if let Some(kept) = self.ui.wall.other.kept.as_mut().filter(|kept| kept.draft == draft) {
                    (kept.doing, kept.error) = (Doing::Nothing, error.clone().unwrap_or_default());
                    if error.is_none() {
                        kept.answer = answer.clone();
                    }
                }
            }
            OPending::Saved(draft) => {
                if let Some(error) = error {
                    return self.other_answer(OPending::Draft(draft), &Json::Null, Some(error));
                }
                if self.other_card().is_some_and(|card| card.draft == draft) {
                    self.ui.overlay = None;
                }
                self.ui.wall.other.kept.take_if(|kept| kept.draft == draft);
                let key = answer.get("key").str().to_string();
                self.other_pictures_again(&key);
                self.ui.wall.other.chosen = Some(key);
            }
            OPending::Start(key) => match error {
                Some(error) => {
                    self.ui.games.playing.take_if(|playing| *playing == key);
                    self.message(error);
                }
                None if answer.get("started").bool() => {
                    let now = self.now();
                    let since = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0.0, |since| since.as_secs_f64());
                    if let Some(played) = self.ui.wall.game(&key).map(crate::wall::played_key) {
                        self.ui.wall.memory.played.insert(played, since);
                    }
                    self.ui.games.playing = Some(key.clone());
                    self.ui.wall.other.running = Some(Running { key, since: now, left: false, front: None, told: false });
                }
                // the player said no to Windows, or something runs already
                None => drop(self.ui.games.playing.take_if(|playing| *playing == key)),
            },
            OPending::Plain => {
                if let Some(error) = error {
                    self.message(error);
                } else if let Some(key) = answer.get("key").opt_str() {
                    let key = key.to_string();
                    self.other_pictures_again(&key);
                }
            }
        }
    }

    /// Its picture or its icon may have changed: both are read again.
    fn other_pictures_again(&mut self, key: &str) {
        let covers = &mut self.ui.wall.covers;
        covers.forget(key);
        covers.icons.remove(key);
        covers.drop_image(&icon_key(key));
        self.ui.wall.asked_view = None;
    }

    /// At every turn of the event loop: a card whose place was taken comes back once nothing is in it.
    pub(crate) fn other_go_on(&mut self) {
        if !self.ui.wall.open {
            self.ui.wall.other.kept = None;
        } else if let Some(Overlay::Program(card)) = &self.ui.overlay {
            self.ui.wall.other.kept = Some(card.kept());
        } else {
            self.other_card_back();
        }
    }

    /// While a program runs: the player who comes back to this window has the front-end again, a launcher still running or not. When to look next.
    pub(crate) fn other_tick(&mut self) -> Option<Instant> {
        let (now, in_front) = (self.now(), self.ui.wall.focused_window);
        let running = self.ui.wall.other.running.as_mut()?;
        if self.ui.games.playing.as_ref() != Some(&running.key) {
            self.ui.wall.other.running = None;              // it has ended (« played »)
            return None;
        }
        let due = back_at(running, in_front, now);
        if due.is_none() && !std::mem::replace(&mut running.told, true) {
            self.other_request("program_left", Json::Obj(Vec::new()), OPending::Plain);
        }
        due
    }
}

#[cfg(test)]
#[path = "other_tests.rs"]
mod tests;
