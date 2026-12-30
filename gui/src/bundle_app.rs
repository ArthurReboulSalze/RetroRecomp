//! What the window does with bundles (docs/BUNDLES.md): the menu's « Make a bundle… » and why it is greyed, the card (bundle.rs)
//! and its answers, a bundle's own menu (Play, Rename, Open folder, Delete bundle). The converter's side: ui_bridge_bundles.py.
//! Which machines can have bundles is the converter's word (`System::bundles`), never a list here.

use crate::app::{Action, App, Pending};
use crate::bundle::{Card, Made, Picture};
use crate::games::Game;
use crate::games_app::{GAct, GPending};
use crate::json::{obj, Json};
use crate::model::System;
use crate::overlay::{Choice, Item, Menu, Overlay};
use crate::prompt::{Button, Field, Prompt};
use crate::sheet::{Sheet, SheetRow, Tone};
use std::collections::{HashMap, HashSet};

#[derive(Clone, Debug)]
pub enum BAct {
    /// « Make a bundle… » of the rows chosen, then the card's own: its button, its name typed, its cursor, a game moved.
    Make,
    MakeGo,
    Named,
    PlaceCursor,
    Copy(String),
    Moved,
    Close,
    Folder(String),
    PlayMade(String),
    /// Those of a bundle's own menu.
    Rename(String),
    RenameGo(String),
    Delete,
    DeleteGo,
}

/// What an answer is for.
pub enum BPending {
    Plan,
    /// The name asked about: another one typed since is not this answer's.
    Name(String),
    /// The order asked about, likewise.
    Icon(Vec<String>),
    Make,
    Rename,
    DeletePlan,
    Delete,
}

/// Why no bundle can be made of these games, as a string's key; None when one can.
pub fn refused(games: &[&Game], systems: &HashMap<String, System>) -> Option<&'static str> {
    let machines: HashSet<&str> = games.iter().map(|game| game.system.as_str()).collect();
    if machines.len() > 1 {
        return Some("bundle_one_machine");
    }
    if !machines.iter().all(|machine| systems.get(*machine).is_some_and(|system| system.bundles)) {
        return Some("bundle_not_yet");
    }
    (games.len() < 2).then_some("bundle_need_two")
}

impl App {
    fn bundle_request(&mut self, op: &str, fields: Json, pending: BPending) {
        self.request(op, fields, Pending::Games(GPending::Bundle(pending)));
    }

    fn bundle_card(&mut self) -> Option<&mut Card> {
        match &mut self.ui.overlay {
            Some(Overlay::Bundle(card)) => Some(card),
            _ => None,
        }
    }

    /// The games' menu entry, greyed with why when these games cannot make one.
    pub(crate) fn bundle_item(&self, games: &[&Game]) -> Item {
        let why = refused(games, &self.ui.systems);
        let mut label = self.ui.tr("bundle_make");
        if let Some(why) = why {
            label = format!("{label} ({})", self.ui.tr(why));
        }
        Item::Command { label, enabled: why.is_none(), action: Action::Bundle(BAct::Make) }
    }

    /// The menu of a row, or several, that are all bundles.
    pub(crate) fn open_bundle_menu(&mut self, at: (i32, i32)) {
        let chosen = self.ui.games.chosen_keys();
        let Some(key) = chosen.first().cloned() else { return };
        let one = chosen.len() == 1;
        let here = one && self.ui.games.game(&key).is_some_and(|game| game.status != "missing");
        let command = |label: &str, enabled: bool, action: Action| Item::Command { label: self.ui.tr(label), enabled, action };
        let items = vec![
            command("bundle_play", here && self.ui.games.playing.is_none(), Action::Games(GAct::Play)),
            command("game_rename", here, Action::Bundle(BAct::Rename(key))),
            command("open_folder", true, Action::Games(GAct::OpenFolder)),
            Item::Separator,
            command("bundle_delete", true, Action::Bundle(BAct::Delete)),
        ];
        self.ui.overlay = Some(Overlay::Menu(Menu::new(at, items)));
    }

    pub(crate) fn bundle_act(&mut self, action: BAct) {
        match action {
            BAct::Make => {
                let keys = self.ui.games.chosen_keys();
                self.bundle_request("bundle_plan", obj([("keys", keys.into())]), BPending::Plan);
            }
            BAct::Named => self.bundle_named(),
            BAct::PlaceCursor => {
                let (x, shift, scale, modern) = (self.mouse.0, self.mods.shift_key(), crate::paint::Scale(self.scale), self.ui.modern());
                if let (Some(Overlay::Bundle(card)), Some(text)) = (&mut self.ui.overlay, &mut self.text) {
                    card.place(x, text, scale, shift, modern);
                }
            }
            BAct::Copy(text) => self.request("clipboard_set", obj([("text", text.into())]), Pending::Ignore),
            BAct::Moved => {
                let Some(card) = self.bundle_card() else { return };
                let keys = card.kept();
                self.bundle_request("bundle_icon", obj([("keys", keys.clone().into())]), BPending::Icon(keys));
            }
            BAct::MakeGo => {
                let Some(card) = self.bundle_card() else { return };
                card.busy = true;
                card.error.clear();
                let fields = obj([("name", card.name.trim().into()), ("keys", card.keys().into()), ("replace", (card.state == "bundle_replaces").into())]);
                self.bundle_request("bundle_make", fields, BPending::Make);
            }
            BAct::Close => self.ui.overlay = None,
            BAct::Folder(folder) => crate::local::open_folder(std::path::Path::new(&folder)),
            BAct::PlayMade(key) => {
                self.ui.overlay = None;
                self.play_game(key);
            }
            BAct::Rename(key) => {
                let ui = &self.ui;
                let Some(game) = ui.games.game(&key) else { return };
                let buttons = vec![Button { label: ui.tr("game_rename_title"), primary: true, action: Action::Bundle(BAct::RenameGo(key)) },
                                   Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::None }];
                let mut card = Prompt::new(ui.tr("game_rename_title"), ui.tr("bundle_rename_note"), buttons, Action::None);
                card.fields = vec![Field { label: String::new(), text: game.title.clone(), shown: true, width: 416.0 }];
                card.focus(0);
                self.ui.overlay = Some(Overlay::Prompt(card));
            }
            BAct::RenameGo(key) => {
                let Some(Overlay::Prompt(card)) = &mut self.ui.overlay else { return };
                card.busy = true;
                card.message.clear();
                let name = card.field(0).trim().to_string();
                self.bundle_request("bundle_rename", obj([("key", key.into()), ("name", name.into())]), BPending::Rename);
            }
            BAct::Delete => {
                let keys = self.ui.games.chosen_keys();
                self.bundle_request("bundle_delete_plan", obj([("keys", keys.into())]), BPending::DeletePlan);
            }
            BAct::DeleteGo => {} // through its sheet (sheet_answer)
        }
    }

    /// « Delete » of the sheet.
    pub(crate) fn bundle_delete_go(&mut self) {
        self.bundle_request("bundle_delete", Json::Obj(Vec::new()), BPending::Delete);
    }

    /// The name changed (typed, pasted): what it meets beside the games is asked.
    pub(crate) fn bundle_named(&mut self) {
        let Some(card) = self.bundle_card() else { return };
        let (name, key) = (card.name.trim().to_string(), card.kept().first().cloned());
        let Some(key) = key.filter(|_| !name.is_empty()) else {
            card.state.clear();
            return;
        };
        self.bundle_request("bundle_name", obj([("key", key.into()), ("name", name.clone().into())]), BPending::Name(name));
    }

    pub(crate) fn bundle_answer(&mut self, pending: BPending, answer: &Json, error: Option<String>) {
        match pending {
            BPending::Plan => match error {
                Some(error) => self.message(error),
                // another card opened meanwhile stays
                None if self.ui.overlay.is_none() => self.ui.overlay = Some(Overlay::Bundle(Box::new(Card::new(answer)))),
                None => {}
            },
            BPending::Name(name) => {
                if let Some(card) = self.bundle_card().filter(|card| card.name.trim() == name) {
                    card.state = answer.get("state").str().to_string();
                }
            }
            BPending::Icon(keys) => {
                if let Some(card) = self.bundle_card().filter(|card| card.kept() == keys) {
                    card.icon = Picture::read(answer.get("icon"));
                }
            }
            BPending::Make => {
                self.ui.games.choose = Some(answer.get("key").str().to_string()).filter(|key| !key.is_empty());
                let Some(card) = self.bundle_card() else { return };
                card.busy = false;
                if let Some(error) = error {
                    card.error = error;
                } else if answer.get("exists").bool() {
                    card.state = "bundle_replaces".into();      // made meanwhile: the player says it again
                } else {
                    card.made = Some(Made {
                        key: answer.get("key").str().into(), name: answer.get("name").str().into(), folder: answer.get("folder").str().into(),
                        size: answer.get("size").num(), picture: Picture::read(answer.get("picture")),
                        titles: answer.get("titles").arr().iter().map(|title| title.str().to_string()).collect(),
                        refused: answer.get("refused").arr().iter()
                            .map(|game| (game.get("title").str().to_string(), game.get("reason").str().to_string())).collect(),
                    });
                }
            }
            BPending::Rename => {
                if error.is_none() {
                    self.ui.games.choose = Some(answer.get("key").str().to_string());
                }
                match (&mut self.ui.overlay, error) {
                    (Some(Overlay::Prompt(card)), Some(error)) => {
                        card.busy = false;
                        card.message = error;
                    }
                    (_, Some(error)) => self.message(error),
                    (Some(Overlay::Prompt(_)), None) => self.ui.overlay = None,
                    _ => {}
                }
            }
            BPending::DeletePlan => match error {
                Some(error) => self.message(error),
                None => self.bundle_delete_dialog(answer),
            },
            BPending::Delete => {
                if answer.get("done").num() > 0.0 {
                    self.ui.games.note = Some(self.ui.tr("bundle_delete_done"));
                }
                let errors: Vec<&str> = answer.get("errors").arr().iter().map(|line| line.str()).collect();
                let failed = error.or_else(|| (!errors.is_empty()).then(|| self.ui.strings.f("delete_game_failed", &[("errors", errors.join("\n").into())])));
                if let Some(text) = failed {
                    self.message(text);
                }
            }
        }
    }

    /// « Delete bundle… »'s confirmation: what goes (its file, its folder), what stays (the single games and their saves).
    fn bundle_delete_dialog(&mut self, plan: &Json) {
        let ui = &self.ui;
        let plans = plan.get("plans").arr();
        let refused: Vec<&str> = plan.get("refused").arr().iter().map(|title| title.str()).collect();
        let kept_out = (!refused.is_empty()).then(|| ui.strings.f("bundle_delete_refused", &[("titles", refused.join(", ").into())]));
        if plans.is_empty() {
            if let Some(text) = kept_out {
                self.message(text);
            }
            return;
        }
        let mut rows = Vec::new();
        for item in plans {
            rows.push(SheetRow { cells: vec![item.get("title").str().to_string()], tick: None, indent: false });
            rows.extend(item.get("files").arr().iter().map(|path| SheetRow { cells: vec![path.str().to_string()], tick: None, indent: true }));
        }
        let buttons = vec![
            Choice { label: ui.tr("delete_game_confirm"), note: String::new(), primary: false, action: Action::Bundle(BAct::DeleteGo) },
            Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: true, action: Action::None },
        ];
        let question = if plans.len() == 1 { ui.tr("bundle_delete_question") }
                       else { ui.strings.f("bundle_delete_question_many", &[("count", plans.len().into())]) };
        let mut sheet = Sheet::new(ui.tr("bundle_delete_title"), question, rows, buttons, Action::None);
        let trash = plan.get("trash").bool();
        sheet.notes = vec![(ui.tr(if trash { "delete_game_trash" } else { "delete_game_final" }), if trash { Tone::Muted } else { Tone::Error })];
        sheet.after = vec![(ui.tr("bundle_delete_kept"), Tone::Muted)];
        sheet.after.extend(kept_out.map(|text| (text, Tone::Error)));
        self.ui.overlay = Some(Overlay::Sheet(sheet));
    }
}
