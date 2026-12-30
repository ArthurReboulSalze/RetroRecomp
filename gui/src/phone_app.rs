//! What « My phone » does (phone.rs): its card, the number typed once, the switch, « Convert for Android », the versions removed from
//! this PC. The converter keeps the state (ui_bridge_phone.py) and says it whole each time it changes, by the event `phone`.

use crate::app::{Action, App, Pending};
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::overlay::Overlay;
use crate::phone::{Fetch, BOTH_KEY};
use crate::prompt::{Button, Field, Prompt};

#[derive(Clone, PartialEq, Debug)]
pub enum PAct {
    /// The band's phone: the card, or the number of a first phone.
    Open,
    /// The band's switch, or the card's.
    Switch,
    /// The strip's ×: the game made for the phone, and those that wait behind it.
    Stop,
    /// Another phone's number.
    Another,
    /// The number typed.
    Go,
    Close,
    Forget(String),
    /// « Convert for Android » on games of the collection, and on rows of the queue.
    Convert(Vec<String>),
    ConvertRows(Vec<String>),
    /// The Android versions of these games leave this PC.
    Remove(Vec<String>),
    /// The card's crosses: a version by its machine and dump; a line that waits or failed.
    RemoveCopy(String),
    Drop(String),
    /// An entry of the « For » list.
    Format(usize),
    /// The Android app's own file: fetch it, stop that, show it in the file manager.
    AppGet,
    AppStop,
    AppShow,
}

pub(crate) enum PPending {
    /// Asked at the start: nothing opens.
    State,
    Open,
    Copies,
    Pair,
    /// « Convert for Android »: the first of the games asked for.
    Convert(String),
    /// Where the app's file stands; the download of it, by its number.
    App,
    AppGet(u32),
    /// Something that answers the state, or an error to say.
    Done,
    /// The events say what came of it.
    Ignored,
}

/// The app's own button on the number's card, as on the first start's panel; none where the app cannot be had.
fn app_button(ui: &crate::app::Ui) -> Option<Button> {
    let (label, act) = match ui.phone.app.as_ref()?.fetch {
        Fetch::Before | Fetch::Failed => (ui.tr("setup_phone_get"), PAct::AppGet),
        Fetch::Running(share) => {
            let share = ui.strings.f("phone_share", &[("share", Arg::N((share * 100.0).floor() as f64))]);
            (format!("{} ({share})", ui.tr("setup_bios_stop")), PAct::AppStop)
        }
        Fetch::There => (ui.tr("setup_phone_show"), PAct::AppShow),
    };
    Some(Button { label, primary: false, action: Action::Phone(act) })
}

/// The number the phone shows, typed once; its address too, asked when the phone was not found by itself. `lead`: the game just asked for.
pub(crate) fn number_card(ui: &crate::app::Ui, lead: Option<String>) -> Prompt {
    let app = app_button(ui);
    let apart = app.is_some();
    let mut buttons: Vec<Button> = app.into_iter().collect();
    buttons.extend([Button { label: ui.tr("phone_connect"), primary: true, action: Action::Phone(PAct::Go) },
                    Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::Phone(PAct::Close) }]);
    let mut card = Prompt::new(ui.tr("phone_title"), ui.tr("phone_intro"), buttons, Action::Phone(PAct::Close));
    card.fields = vec![
        Field { label: ui.tr("phone_number"), text: String::new(), shown: true, width: 140.0 },
        Field { label: ui.tr("phone_address"), text: String::new(), shown: false, width: 220.0 },
    ];
    card.lead = lead.map(|title| ui.strings.f("phone_making", &[("title", Arg::S(title))])).unwrap_or_default();
    card.focus(0);
    card.first_apart = apart;
    // no cable, no folder: the phone gets the app by itself from the code
    card.code = ui.phone.app.as_ref().and_then(|app| app.code()).map(|code| (code, [ui.tr("setup_phone_app"), ui.tr("setup_phone_scan"), ui.tr("setup_phone_or")]));
    card
}

impl App {
    fn phone_request(&mut self, op: &str, fields: Json, pending: PPending) {
        self.request(op, fields, Pending::Phone(pending));
    }

    /// After the converter's hello: the switch and the phones, for the band.
    pub(crate) fn phone_start(&mut self) {
        if self.ui.phone.offered {
            self.phone_request("phone", Json::Obj(Vec::new()), PPending::State);
        }
    }

    /// The window's own colours, told at the start and each time they change: the app of the player's phone can wear them, « My colours » and a random
    /// theme included. Not while Options is open: a theme looked at there is not chosen yet.
    pub(crate) fn phone_colours(&mut self) {
        if !self.ui.phone.offered || !self.ui.ready || self.ui.options_open {
            return;
        }
        let now = (self.ui.theme.clone(), crate::phone::colours(&self.ui.pal));
        if self.ui.phone.colours_told.as_ref() == Some(&now) {
            return;
        }
        let colours = Json::Obj(crate::phone::COLOURS.iter().zip(now.1).map(|(name, colour)| (name.to_string(), Json::Num(colour as f64))).collect());
        self.request("phone_colours", obj([("name", now.0.as_str().into()), ("colours", colours)]), Pending::Ignore);
        self.ui.phone.colours_told = Some(now);
    }

    pub(crate) fn phone_act(&mut self, act: PAct) {
        let nothing = || Json::Obj(Vec::new());
        match act {
            PAct::Open => self.phone_request("phone", nothing(), PPending::Open),
            // on, without a phone to serve: its number first, which turns the switch on
            PAct::Switch if !self.ui.phone.serving && self.ui.phone.known.is_empty() => self.phone_request("phone", nothing(), PPending::Open),
            PAct::Switch => {
                let on = !self.ui.phone.serving;
                self.ui.phone.serving = on;             // shown at once: the converter's answer comes with the rest
                self.phone_request("phone_serve", obj([("on", on.into())]), PPending::Done);
            }
            PAct::Stop => self.phone_request("phone_stop", nothing(), PPending::Ignored),
            PAct::Another => self.number_shown(None),
            PAct::Go => self.phone_go(),
            PAct::Close => self.ui.overlay = None,
            PAct::Forget(id) => self.phone_request("phone_forget", obj([("phone", id.into())]), PPending::Open),
            PAct::Convert(keys) => {
                let title = keys.first().and_then(|key| self.ui.games.game(key)).map(|game| game.title.clone()).unwrap_or_default();
                self.phone_request("phone_convert", obj([("keys", keys.into())]), PPending::Convert(title));
            }
            PAct::ConvertRows(keys) => self.convert_for_android(keys),
            PAct::Remove(keys) => self.phone_request("phone_copies_remove", obj([("keys", keys.into())]), PPending::Done),
            PAct::RemoveCopy(key) => self.phone_request("phone_copies_remove", obj([("copies", vec![key].into())]), PPending::Done),
            PAct::Drop(key) => self.phone_request("phone_drop", obj([("key", key.into())]), PPending::Done),
            PAct::Format(index) => {
                self.ui.phone.both = index == 1;
                self.request("preferences", obj([("values", obj([(BOTH_KEY, self.ui.phone.both.into())]))]), Pending::Ignore);
            }
            PAct::AppGet if self.ui.phone.app.as_ref().is_some_and(|app| !matches!(app.fetch, Fetch::Running(_))) => {
                self.ui.phone.app_asked += 1;
                let number = self.ui.phone.app_asked;
                self.app_now(Fetch::Running(0.0));
                self.phone_request("phone_app_get", obj([("number", Json::Num(number.into()))]), PPending::AppGet(number));
            }
            PAct::AppGet => {}
            PAct::AppStop => {
                self.app_now(Fetch::Before);
                self.request("phone_app_stop", obj([("number", Json::Num(self.ui.phone.app_asked.into()))]), Pending::Ignore);
            }
            PAct::AppShow => {
                if let Some(app) = &self.ui.phone.app {
                    crate::local::show_file(std::path::Path::new(&app.file));
                }
            }
        }
    }

    /// The number's card, and where the app stands, for its button.
    fn number_shown(&mut self, lead: Option<String>) {
        self.ui.overlay = Some(Overlay::Prompt(number_card(&self.ui, lead)));
        self.phone_app_look();
    }

    /// Whether the app's file is here already: asked each time something shows it, for the player may have removed it.
    pub(crate) fn phone_app_look(&mut self) {
        if self.ui.phone.app.is_some() {
            self.phone_request("phone_app", Json::Obj(Vec::new()), PPending::App);
        }
    }

    fn app_now(&mut self, fetch: Fetch) {
        if let Some(app) = &mut self.ui.phone.app {
            app.fetch = fetch;
        }
        self.app_told(false);
    }

    /// The app's state changed: the first start's panels and the number's card, whichever is open, show it.
    /// `failed`: the download has just failed (said once on the number's card, whose line also carries what the pairing says).
    fn app_told(&mut self, failed: bool) {
        let (app, button) = (self.ui.phone.app.clone(), app_button(&self.ui));
        let own = self.ui.tr("setup_phone_failed");
        let running = app.as_ref().is_some_and(|app| matches!(app.fetch, Fetch::Running(_)));
        // a download that went on after the panels were finished: its failure is said where the other phone jobs say theirs
        if failed && self.setup().is_none_or(|setup| setup.app.is_none()) && self.phone_number().is_none_or(|card| !card.first_apart) {
            self.ui.phone_app_failed_told();
        }
        let failed = failed.then(|| own.clone());
        // the panels keep the steps they opened with
        if let Some(setup) = self.setup().filter(|setup| setup.app.is_some() && app.is_some()) {
            setup.app = app;
        }
        if let (Some(card), Some(button)) = (self.phone_number().filter(|card| card.first_apart), button) {
            card.buttons[0] = button;
            // a new download takes its own failure off; what the pairing said stays
            if running && card.message == own {
                card.message.clear();
            }
            if let Some(words) = failed {
                card.message = words;
            }
        }
    }

    fn app_answer(&mut self, number: Option<u32>, answer: &Json, error: Option<String>) {
        let last = self.ui.phone.app_asked;
        let Some(app) = &mut self.ui.phone.app else { return };
        let running = matches!(app.fetch, Fetch::Running(_));
        let file = answer.get("file").str();
        let mut failed = false;
        match number {
            // one asked for before the last says nothing any more
            Some(number) if number != last => return,
            Some(_) if !file.is_empty() => (app.file, app.fetch) = (file.into(), Fetch::There),
            // stopped: it was said when it was pressed
            Some(_) if !running => return,
            Some(_) => {
                failed = error.is_some() || !answer.get("cancelled").bool();
                app.fetch = if failed { Fetch::Failed } else { Fetch::Before };
            }
            None if error.is_some() || !answer.get("available").bool() => return,
            None => {
                (app.file, app.bytes) = (file.into(), answer.get("bytes").num());
                match (app.fetch, answer.get("here").bool()) {
                    (Fetch::Running(_), _) => {}
                    (_, true) => app.fetch = Fetch::There,
                    (Fetch::There | Fetch::Failed, false) => app.fetch = Fetch::Before,
                    _ => {}
                }
            }
        }
        self.app_told(failed);
    }

    pub(crate) fn phone_answer(&mut self, pending: PPending, answer: &Json, error: Option<String>) {
        match pending {
            PPending::Ignored => return,
            PPending::Pair => return self.phone_paired(answer, error),
            PPending::App => return self.app_answer(None, answer, error),
            PPending::AppGet(number) => return self.app_answer(Some(number), answer, error),
            PPending::Copies => {
                if error.is_none() {
                    self.ui.phone.take_copies(answer);
                } else {
                    self.ui.phone.stale = false;        // asked again when they change
                }
                return;
            }
            PPending::Convert(title) if error.is_none() => {
                if answer.get("asked").num() > 0.0 {
                    self.phone_wanted(title);
                }
                return;
            }
            _ => {}
        }
        if let Some(error) = error {
            if !matches!(pending, PPending::State) {
                self.message(error);
            }
            return;
        }
        self.ui.phone.take(answer);
        if matches!(pending, PPending::State) {
            self.ui.phone_work_told(answer.get("work"));       // a window that starts in the middle of it
        }
        if matches!(pending, PPending::Open) {
            if self.ui.phone.known.is_empty() {
                self.number_shown(None);
            } else {
                self.ui.phone.stale = true;
                self.ui.overlay = Some(Overlay::Phone(Box::default()));
            }
        }
        self.phone_follow();
    }

    /// The versions kept here, read again for the card when they changed.
    fn phone_follow(&mut self) {
        if self.ui.phone.stale && matches!(self.ui.overlay, Some(Overlay::Phone(_))) {
            self.ui.phone.stale = false;
            self.phone_request("phone_copies", Json::Obj(Vec::new()), PPending::Copies);
        }
    }

    /// A conversion began for these rows: the first of them that has an Android version to come.
    pub(crate) fn phone_asked_with(&mut self, keys: &[String]) {
        let ui = &self.ui;
        let first = keys.iter().filter_map(|key| ui.queue.get(key))
            .find(|row| ui.phone.offered && (ui.phone.both || row.android) && row.error.is_none() && ui.phone.plays(&row.system));
        if let Some(title) = first.map(|row| row.title.clone()) {
            self.phone_wanted(title);
        }
    }

    /// A game was asked for Android and no phone is known: its number, once in a run, when nothing else is on the screen.
    pub(crate) fn phone_wanted(&mut self, title: String) {
        if self.ui.phone.known.is_empty() && !self.ui.phone.asked && self.ui.overlay.is_none() {
            self.ui.phone.asked = true;
            self.number_shown(Some(title));
        }
    }

    pub(crate) fn phone_event(&mut self, name: &str, event: &Json) -> bool {
        match name {
            "phone" => {
                self.ui.phone.take(event);
                if self.ui.phone.known.is_empty() && matches!(self.ui.overlay, Some(Overlay::Phone(_))) {
                    self.ui.overlay = None;             // the phone no longer knows this PC: nothing left to show of it
                }
                self.phone_follow();
            }
            "phone_work" => self.ui.phone_work_told(event),
            "phone_failed" => self.ui.phone_failed_told(event),
            "phone_app" => {
                let running = self.ui.phone.app.as_ref().is_some_and(|app| matches!(app.fetch, Fetch::Running(_)));
                if running && event.get("number").num() == f64::from(self.ui.phone.app_asked) {
                    self.app_now(Fetch::Running((event.get("done").num() / event.get("total").num().max(1.0)).clamp(0.0, 1.0) as f32));
                }
            }
            // the rows that changed only
            "games_android" => {
                for (key, android) in event.get("rows").obj() {
                    if let Some(game) = self.ui.games.list.iter_mut().find(|game| game.key == *key) {
                        game.android = android.str().to_string();
                    }
                }
            }
            "rows_android" => {
                for (key, values) in event.get("rows").obj() {
                    if let Some(row) = self.ui.queue.get_mut(key) {
                        row.take_android(values);
                    }
                }
            }
            _ => return false,
        }
        true
    }

    fn phone_number(&mut self) -> Option<&mut Prompt> {
        match &mut self.ui.overlay {
            Some(Overlay::Prompt(card)) if card.buttons.iter().any(|button| matches!(button.action, Action::Phone(PAct::Go))) => Some(card),
            _ => None,
        }
    }

    fn phone_go(&mut self) {
        let Some(card) = self.phone_number() else { return };
        let (code, address) = (card.field(0).trim().to_string(), card.field(1).trim().to_string());
        if code.is_empty() || card.busy {
            return;
        }
        card.busy = true;
        self.phone_request("phone_pair", obj([("code", code.into()), ("address", address.into())]), PPending::Pair);
    }

    fn phone_paired(&mut self, answer: &Json, error: Option<String>) {
        let said = answer.get("said").opt_str().map(str::to_string);
        let words = error.or_else(|| said.as_ref().map(|key| self.ui.tr(key)));
        let done = answer.get("paired").opt_str().map(|name| self.ui.strings.f("phone_paired", &[("name", Arg::S(name.to_string()))]));
        let close = self.ui.tr("close");
        let Some(card) = self.phone_number() else { return };       // closed meanwhile, or another card stands there
        if !card.busy {
            return;
        }
        card.busy = false;
        if let Some(words) = words {
            card.message = words;
            if matches!(said.as_deref(), Some("phone_not_found" | "phone_several")) {
                card.fields[1].shown = true;
                card.code = None;              // the number was read on the phone: the app is there
                card.focus(1);
            } else {
                card.focus(0);
            }
        } else if let Some(done) = done {
            card.intro = done;
            for words in [&mut card.lead, &mut card.message] {
                words.clear();
            }
            card.fields.clear();
            card.code = None;
            card.first_apart = false;
            card.editing = None;
            card.buttons = vec![Button { label: close, primary: true, action: Action::Phone(PAct::Close) }];
        }
    }

    /// The word on a sign under the pointer: a game's Android version (Compiled Games), or a row's two signs.
    pub(crate) fn phone_hint(&self, games: bool, index: usize) -> Option<String> {
        let ui = &self.ui;
        let x = self.mouse.0;
        if games {
            let (game, l) = (ui.games.shown_game(index)?, self.layout.games.as_ref()?);
            let &(_, at, w) = l.columns.iter().find(|(column, _, _)| *column == crate::games::GCol::Title)?;
            let right = l.body.x + at + w;
            let near = !game.android.is_empty() && x < right && x >= right - (30.0 * self.scale) as i32;
            return near.then(|| ui.tr(if game.android == "older" { "android_tip_old" } else { "android_tip" }));
        }
        let row = ui.queue.rows.get(index)?;
        let &(_, at, w) = self.layout.columns.iter().find(|(column, _, _)| *column == crate::model::Column::Status)?;
        let left = self.layout.body.x + at;
        if x < left || x >= left + w {
            return None;
        }
        let way = crate::phone::row_way(ui, row)?;
        if way.phone == crate::phone::Stage::Failed {
            return Some(ui.strings.f("phone_row_failed_tip", &[("reason", Arg::S(row.android_why.clone()))]));
        }
        (!way.tip.is_empty()).then(|| ui.tr(way.tip))
    }
}

/// The card on the screen, for the tests.
#[cfg(test)]
pub(crate) fn card(app: &mut App) -> &mut crate::phone_card::Card {
    match &mut app.ui.overlay {
        Some(Overlay::Phone(card)) => card,
        _ => panic!("no card"),
    }
}
