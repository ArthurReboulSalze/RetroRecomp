//! The account and the Knowledge menu (gui_account.py, gui_sharing.py): the player's corner kept up to date, signing in by
//! e-mailed code, choosing a pseudonym, signing out, the account's pages on the site, and the Knowledge menu's sync, import,
//! export and send with their achievement card. The work is the converter's (ui_bridge_online.py); this side asks, says
//! what came back and shows it.

use crate::app::failure_log_of;
use crate::app::{Action, App, Pending};
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::overlay::{Choice, Dialog, Item, Menu, Overlay};
use crate::prompt::{Button, Field, Prompt};
use crate::view::Btn;

#[derive(Clone, Debug)]
pub enum AAct {
    Board,
    Sign,
    Portrait,
    Name,
    Menu((i32, i32)),
    Site(&'static str),
    SignInGo,
    Privacy,
    PseudonymGo,
    Pseudonym,
    Close,
    SignOut,
    Sync,
    Import,
    Export,
    Memory,
    MemoryPick(usize),
    /// « My phone »: its card, the number typed, a phone forgotten.
    Phone,
    PhoneGo,
    PhoneForget(String),
    /// The achievement card's action, or the plain question's « Yes »: the step that waited for it.
    Go,
}

/// What the achievement card (or the plain question) leads to.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Next {
    ExportFolder,
    Import,
    Send,
}

pub(crate) enum APending {
    Account,
    Player,
    SignCode,
    SignIn,
    Pseudonym,
    SignOut,
    Collect(&'static str),
    Export,
    Preview,
    Import,
    Send,
    Sync,
    PromptPaste,
    Phone,
    PhonePair,
    Due,
    Board,
    Memory(String),
    Closing,
}

/// What the knowledge steps keep between them.
#[derive(Default)]
pub struct Knowledge {
    /// A step runs: the window's other work waits (gui_sharing.knowledge_task).
    pub busy: bool,
    /// A sync's base line, said once with the send's question or result.
    pub sync_line: String,
    /// The same line in English, for the log (the sync's line as `line_log` says it).
    pub sync_line_log: String,
    pub next: Option<Next>,
    /// The sign-in card asks for the code (it asked for the e-mail first).
    pub code_stage: bool,
}

impl App {
    fn account_request(&mut self, op: &str, fields: Json, pending: APending) {
        self.request(op, fields, Pending::Account(pending));
    }

    /// At start: the corner from the cache at once, then a reading of the site (online.player decides whether it is due).
    pub(crate) fn account_start(&mut self) {
        self.account_request("account", obj([("start", true.into())]), APending::Account);
        self.ui.trophy = std::fs::read(self.assets.join("board-trophy.png")).ok().and_then(|file| crate::png::decode(&file));
    }

    /// Read the account again; a forced reading asked for while another runs follows it (gui_account.refresh_player).
    pub(crate) fn refresh_player(&mut self, force: bool) {
        let player = &mut self.ui.player;
        if !player.available || !player.signed {
            return;
        }
        if player.reading {
            player.read_again |= force;
            return;
        }
        player.reading = true;
        self.account_request("player", obj([("force", force.into())]), APending::Player);
    }

    /// The window is in front again: the account is read again when its last reading is old enough.
    pub(crate) fn player_focus(&mut self) {
        if self.ui.player.signed && !self.ui.player.reading {
            self.request("player_due", Json::Obj(Vec::new()), Pending::Account(APending::Due));
        }
    }

    pub(crate) fn account_act(&mut self, act: AAct) {
        let available = self.ui.player.available;
        match act {
            AAct::Board => self.open_board(),
            AAct::Sign if !available || self.ui.busy() => {}
            AAct::Sign if self.ui.player.signed => self.confirm_sign_out(),
            AAct::Sign => self.sign_in_card(),
            AAct::Portrait if !available => {}
            AAct::Portrait if self.ui.player.signed => self.open_site("/account"),
            AAct::Portrait if !self.ui.busy() => self.sign_in_card(),
            AAct::Portrait => {}
            AAct::Name if self.ui.player.may_choose() && !self.ui.busy() => self.pseudonym_card(),
            AAct::Name => {}
            AAct::Menu(at) if available && self.ui.player.signed => {
                let ui = &self.ui;
                let items = vec![
                    Item::Command { label: ui.tr("account_items_site"), enabled: true, action: Action::Account(AAct::Site("/account#items")) },
                    Item::Command { label: ui.tr("account_open_site"), enabled: true, action: Action::Account(AAct::Site("/account")) },
                    Item::Command { label: ui.tr("account_pseudonym_change"), enabled: !ui.busy(), action: Action::Account(AAct::Pseudonym) },
                ];
                self.ui.overlay = Some(Overlay::Menu(Menu::new(at, items)));
            }
            AAct::Menu(_) => {}
            AAct::Site(page) => self.open_site(page),
            AAct::Privacy => self.open_site("/privacy"),
            AAct::Pseudonym => self.pseudonym_card(),
            AAct::SignInGo => self.sign_in_go(),
            AAct::PseudonymGo => self.pseudonym_go(),
            AAct::Close => {
                if matches!(self.ui.overlay, Some(Overlay::Prompt(_))) {
                    self.ui.overlay = None;
                }
                self.ui.knowledge.next = None;
            }
            AAct::SignOut => {
                self.ui.knowledge.busy = true;
                self.account_request("sign_out", Json::Obj(Vec::new()), APending::SignOut);
            }
            AAct::Sync => self.knowledge_step("base_sync", Json::Obj(Vec::new()), APending::Sync, "base_update_working"),
            AAct::Export => self.collect("collect"),
            AAct::Import => {
                let title = self.ui.tr("knowledge_import");
                let start = self.home_dir.clone();
                self.open_folder_picker("knowledge_import", title, start, vec!["*.rrknowledge".into()], "knowledge_file");
            }
            AAct::Memory => self.open_memory(),
            AAct::Phone => self.account_request("phone", Json::Obj(Vec::new()), APending::Phone),
            AAct::PhoneGo => self.phone_go(),
            AAct::PhoneForget(id) => self.account_request("phone_forget", obj([("id", id.into())]), APending::Phone),
            AAct::MemoryPick(index) => self.memory_pick(index),
            AAct::Go => {
                if matches!(self.ui.overlay, Some(Overlay::Prompt(_))) {
                    self.ui.overlay = None;
                }
                match self.ui.knowledge.next.take() {
                    Some(Next::ExportFolder) => {
                        let title = self.ui.tr("knowledge_export");
                        let start = self.home_dir.clone();
                        self.open_folder_picker("knowledge_export", title, start, Vec::new(), "knowledge_file");
                    }
                    Some(Next::Import) => self.knowledge_step("knowledge_import", Json::Obj(Vec::new()), APending::Import, "knowledge_working"),
                    Some(Next::Send) => {
                        self.knowledge_step("knowledge_send", Json::Obj(Vec::new()), APending::Send, "knowledge_sending");
                    }
                    None => {}
                }
            }
        }
    }

    fn open_site(&mut self, page: &'static str) {
        self.request("open_url", obj([("which", format!("site:{page}").into())]), Pending::Ignore);
    }

    /// The Knowledge button's small menu: Sync (first, in gold: what players come for), Import, Export, Game memory.
    pub(crate) fn knowledge_menu(&mut self) {
        let Some(rect) = self.layout.buttons.iter().find(|(btn, _)| *btn == Btn::Knowledge).map(|(_, rect)| *rect) else { return };
        let ui = &self.ui;
        let mut menu = Menu::new((rect.x, rect.bottom()), knowledge_items(ui));
        menu.accent = Some(0);
        self.ui.overlay = Some(Overlay::Menu(menu));
    }

    // --- « My phone » ----------------------------------------------------------------------------------------------------

    fn phone_go(&mut self) {
        let Some(card) = self.prompt() else { return };
        let (code, address) = (card.field(0).trim().to_string(), card.field(1).trim().to_string());
        if code.is_empty() || card.busy {
            return;
        }
        card.busy = true;
        self.account_request("phone_pair", obj([("code", code.into()), ("address", address.into())]), APending::PhonePair);
    }

    fn phone_paired(&mut self, answer: &Json, error: Option<String>) {
        let said = answer.get("said").opt_str().map(str::to_string);
        let words = error.or_else(|| said.as_ref().map(|key| self.ui.tr(key)));
        let done = answer.get("paired").opt_str().map(|name| self.ui.strings.f("phone_paired", &[("name", Arg::S(name.to_string()))]));
        let close = self.ui.tr("close");
        let Some(card) = self.prompt() else { return };
        if !card.busy || !card.buttons.iter().any(|button| matches!(button.action, Action::Account(AAct::PhoneGo))) {
            return; // closed meanwhile, or another card stands there
        }
        card.busy = false;
        if let Some(words) = words {
            card.message = words;
            if matches!(said.as_deref(), Some("phone_not_found" | "phone_several")) {
                card.fields[1].shown = true;
                card.focus(1);
            } else {
                card.focus(0);
            }
        } else if let Some(done) = done {
            card.intro = done;
            card.fields.clear();
            card.editing = None;
            card.note.clear();
            card.message.clear();
            card.buttons = vec![Button { label: close, primary: true, action: Action::Account(AAct::Close) }];
        }
    }

    // --- signing in, the pseudonym, signing out ---------------------------------------------------------------------------

    fn sign_in_card(&mut self) {
        let ui = &self.ui;
        let buttons = vec![
            Button { label: ui.tr("signin_send_code"), primary: true, action: Action::Account(AAct::SignInGo) },
            Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::Account(AAct::Close) },
        ];
        let mut card = Prompt::new(ui.tr("signin_title"), ui.tr("signin_intro"), buttons, Action::Account(AAct::Close));
        card.fields = vec![
            Field { label: ui.tr("signin_email"), text: ui.player.email.clone(), shown: true, width: 416.0 },
            Field { label: ui.tr("signin_code"), text: String::new(), shown: false, width: 120.0 },
        ];
        card.check = Some((ui.tr("signin_terms"), false, Some(ui.tr("signin_privacy"))));
        card.link = Action::Account(AAct::Privacy);
        card.focus(0);
        self.ui.knowledge.code_stage = false;
        self.ui.overlay = Some(Overlay::Prompt(card));
    }

    fn prompt(&mut self) -> Option<&mut Prompt> {
        match &mut self.ui.overlay {
            Some(Overlay::Prompt(card)) => Some(card),
            _ => None,
        }
    }

    fn sign_in_go(&mut self) {
        let code_stage = self.ui.knowledge.code_stage;
        let terms = self.ui.tr("online_terms_needed");
        let Some(card) = self.prompt() else { return };
        let (email, code) = (card.field(0).trim().to_string(), card.field(1).trim().to_string());
        if !code_stage || code.is_empty() {
            if !card.checked() {
                card.message = terms;
                return;
            }
            card.busy = true;
            self.account_request("sign_in_code", obj([("email", email.into())]), APending::SignCode);
        } else {
            card.busy = true;
            self.account_request("sign_in", obj([("email", email.into()), ("code", code.into())]), APending::SignIn);
        }
    }

    fn pseudonym_card(&mut self) {
        let ui = &self.ui;
        if !ui.player.available || !ui.player.signed {
            return;
        }
        let name = ui.player.name.clone();
        let intro = ui.strings.f(if ui.player.chosen { "pseudonym_intro" } else { "pseudonym_intro_generated" }, &[("name", Arg::S(name.clone()))]);
        let buttons = vec![
            Button { label: ui.tr("pseudonym_save"), primary: true, action: Action::Account(AAct::PseudonymGo) },
            Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::Account(AAct::Close) },
        ];
        let mut card = Prompt::new(ui.tr("pseudonym_title"), intro, buttons, Action::Account(AAct::Close));
        card.fields = vec![Field { label: String::new(), text: name, shown: true, width: 300.0 }];
        card.note = ui.tr("pseudonym_rules");
        card.focus(0);
        self.ui.overlay = Some(Overlay::Prompt(card));
    }

    fn pseudonym_go(&mut self) {
        let Some(card) = self.prompt() else { return };
        let name = card.field(0).split_whitespace().collect::<Vec<_>>().join(" ");
        card.busy = true;
        self.account_request("set_pseudonym", obj([("name", name.into())]), APending::Pseudonym);
    }

    fn confirm_sign_out(&mut self) {
        let ui = &self.ui;
        let message = ui.strings.f("account_sign_out_confirm", &[("email", Arg::S(ui.player.email.clone()))]);
        let choices = vec![
            Choice { label: ui.tr("dialog_no"), note: String::new(), primary: true, action: Action::None },
            Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: false, action: Action::Account(AAct::SignOut) },
        ];
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), message, choices, Action::None)));
    }

    // --- the Knowledge menu's steps ---------------------------------------------------------------------------------------

    fn knowledge_step(&mut self, op: &str, fields: Json, pending: APending, status: &str) {
        if self.ui.knowledge.busy || self.ui.busy() {
            return;
        }
        self.ui.knowledge.busy = true;
        let line = self.ui.log_tr(status);
        self.ui.log.push(&line);
        self.account_request(op, fields, pending);
    }

    fn collect(&mut self, kind: &'static str) {
        if self.ui.knowledge.busy || self.ui.busy() {
            return;
        }
        self.ui.player.sending.push("knowledge_counting".into());
        self.knowledge_step("knowledge_collect", obj([("kind", kind.into())]), APending::Collect(kind), "knowledge_counting");
    }

    /// A file or folder chosen for the Knowledge menu.
    pub(crate) fn knowledge_picked(&mut self, purpose: &str, paths: Vec<String>) -> bool {
        let Some(path) = paths.into_iter().next() else { return matches!(purpose, "knowledge_import" | "knowledge_export") };
        match purpose {
            "knowledge_import" => self.knowledge_step("knowledge_preview", obj([("path", path.into())]), APending::Preview, "knowledge_checking"),
            "knowledge_export" => self.knowledge_step("knowledge_export", obj([("folder", path.into())]), APending::Export, "knowledge_working"),
            _ => return false,
        }
        true
    }

    /// The « achievement unlocked » card: the discoveries rolled up, what they are, and the step's button.
    fn achievement(&mut self, count: usize, detail: String, action: &str, next: Next) {
        let ui = &self.ui;
        let word = ui.tr(if count == 1 { "knowledge_discovery" } else { "knowledge_discoveries" });
        let buttons = vec![
            Button { label: ui.tr(action), primary: true, action: Action::Account(AAct::Go) },
            Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::Account(AAct::Close) },
        ];
        let mut card = Prompt::new(ui.tr("knowledge_achievement"), detail, buttons, Action::Account(AAct::Close));
        card.trophy = Some((count, word));
        self.ui.knowledge.next = Some(next);
        self.ui.overlay = Some(Overlay::Prompt(card));
    }

    /// A result said in the log (English) and in a message (the player's language) (gui_sharing.knowledge_report).
    fn knowledge_report(&mut self, (text, logged): (String, String)) {
        self.ui.log.push(&logged);
        self.message(text);
    }

    /// The sentence as shown and as the log says it.
    fn omitted_text(&self, answer: &Json, key: &str, values: &[(&str, Arg)]) -> (String, String) {
        let n = |name: &str| Arg::N(answer.get(name).num());
        let mut all: Vec<(&str, Arg)> = values.to_vec();
        all.extend([("known", n("known")), ("missing", n("missing")), ("unqualified", n("unqualified"))]);
        self.ui.both(|strings| {
            let mut text = strings.f(key, &all);
            if answer.get("missing").num() > 0.0 {
                text = format!("{text} {}", strings.t("knowledge_missing_hint"));
            }
            text
        })
    }

    pub(crate) fn account_answer(&mut self, pending: APending, answer: &Json, error: Option<String>) {
        let n = |name: &str| Arg::N(answer.get(name).num());
        match pending {
            APending::Account => {
                if error.is_none() {
                    self.ui.player.take(answer);
                    self.sync_options_account();
                    self.refresh_player(false);
                }
            }
            APending::Player => {
                self.ui.player.reading = false;
                if error.is_none() {
                    self.ui.player.take(answer);
                    self.sync_options_account();
                }
                if std::mem::take(&mut self.ui.player.read_again) {
                    self.refresh_player(true);
                }
            }
            APending::Due => {
                if answer.get("due").bool() {
                    self.refresh_player(true);
                }
            }
            APending::Board => self.board_started(answer, error),
            APending::Memory(system) => self.memory_answer(system, answer, error),
            APending::Closing => {
                // a send left waiting leaves with the window: it closes once the send ends, or after `wait` seconds
                let wait = if error.is_none() { answer.get("wait").num() } else { 0.0 };
                self.close_deadline = Some(std::time::Instant::now() + std::time::Duration::from_secs_f64(wait.max(0.0)));
            }
            APending::Phone if error.is_none() => self.ui.overlay = Some(Overlay::Prompt(phone_prompt(&self.ui, answer))),
            APending::Phone => {}
            APending::PhonePair => self.phone_paired(answer, error),
            APending::SignCode => {
                let sent = self.ui.tr("signin_submit");
                let code_sent = |email: &str| self.ui.strings.f("signin_code_sent", &[("email", Arg::S(email.to_string()))]);
                let email = match &self.ui.overlay {
                    Some(Overlay::Prompt(card)) => card.field(0).trim().to_string(),
                    _ => return,
                };
                let words = code_sent(&email);
                let mut stage = false;
                if let Some(card) = self.prompt() {
                    card.busy = false;
                    match error.or_else(|| answer.get("message").opt_str().map(str::to_string)) {
                        Some(message) => card.message = message,
                        None => {
                            card.message = words;
                            card.fields[1].shown = true;
                            card.buttons[0].label = sent;
                            card.focus(1);
                            stage = true;
                        }
                    }
                }
                if stage {
                    self.ui.knowledge.code_stage = true;
                }
            }
            APending::SignIn => {
                let message = error.or_else(|| answer.get("message").opt_str().map(str::to_string));
                if let Some(message) = message {
                    if let Some(card) = self.prompt() {
                        card.busy = false;
                        card.message = message;
                    }
                    return;
                }
                if matches!(self.ui.overlay, Some(Overlay::Prompt(_))) {
                    self.ui.overlay = None;
                }
                self.ui.player.signed = true;
                self.ui.player.available = true;
                self.refresh_player(true);
                self.sync_options_account();
                // a new account, or one whose name the site generated, is asked for its pseudonym once
                if answer.get("ask_pseudonym").bool() {
                    self.ui.player.chosen = false;
                    self.pseudonym_card();
                }
            }
            APending::Pseudonym => {
                let message = error.or_else(|| answer.get("message").opt_str().map(str::to_string));
                match message {
                    Some(message) => {
                        if let Some(card) = self.prompt() {
                            card.busy = false;
                            card.message = message;
                        }
                    }
                    None => {
                        if matches!(self.ui.overlay, Some(Overlay::Prompt(_))) {
                            self.ui.overlay = None;
                        }
                        self.refresh_player(true);
                    }
                }
            }
            APending::SignOut => {
                self.ui.knowledge.busy = false;
                if let Some(error) = error {
                    self.message(error);
                    return;
                }
                self.ui.player.take(answer);
                self.sync_options_account();
            }
            APending::PromptPaste => {
                let text = answer.get("text").str().to_string();
                if let Some(card) = self.prompt() {
                    card.paste(&text);
                } else if let Some(Overlay::Picker(picker)) = &mut self.ui.overlay {
                    picker.paste(&text);
                } else if let Some(Overlay::Program(card)) = &mut self.ui.overlay {
                    card.paste(&text);
                } else if let Some(Overlay::Bundle(card)) = &mut self.ui.overlay {
                    card.paste(&text);
                    self.bundle_named();
                }
            }
            APending::Collect(kind) => {
                self.ui.knowledge.busy = false;
                self.ui.player.progress = None;
                if let Some(at) = self.ui.player.sending.iter().position(|key| key == "knowledge_counting") {
                    self.ui.player.sending.remove(at);
                }
                if let Some(error) = error {
                    self.knowledge_failed(error, failure_log_of(answer).unwrap_or_default());
                    return;
                }
                if answer.get("empty").bool() {
                    self.ui.knowledge.sync_line.clear();
                    self.ui.knowledge.sync_line_log.clear();
                    let text = self.ui.tr("knowledge_export_empty");
                    self.message(text);
                    return;
                }
                let base_line = std::mem::take(&mut self.ui.knowledge.sync_line);
                let base_line = if base_line.is_empty() { String::new() } else { format!("{base_line}\n\n") };
                let base_log = std::mem::take(&mut self.ui.knowledge.sync_line_log);
                let base_log = if base_log.is_empty() { String::new() } else { format!("{base_log}\n\n") };
                let games = answer.get("games").num() as usize;
                let discoveries = answer.get("discoveries").num() as usize;
                let scope = self.ui.tr("knowledge_scope");
                if kind == "send_collect" {
                    if games == 0 {
                        let text = (format!("{base_line}{}", self.ui.tr("knowledge_send_none")),
                                    format!("{base_log}{}", self.ui.log_tr("knowledge_send_none")));
                        self.knowledge_report(text);
                        return;
                    }
                    let found = self.ui.strings.f("knowledge_send_found", &[("games", n("games")), ("consoles", n("consoles"))]);
                    let detail = format!("{base_line}{found}\n\n{scope}");
                    if discoveries > 0 {
                        self.achievement(discoveries, detail, "knowledge_send_action", Next::Send);
                    } else {
                        // conversions alone (no new path) are no achievement: a plain question
                        self.ui.knowledge.next = Some(Next::Send);
                        let ui = &self.ui;
                        let choices = vec![
                            Choice { label: ui.tr("dialog_no"), note: String::new(), primary: false, action: Action::None },
                            Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: true, action: Action::Account(AAct::Go) },
                        ];
                        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), detail, choices, Action::None)));
                    }
                    return;
                }
                if games == 0 {
                    let text = self.omitted_text(answer, "knowledge_export_none", &[]);
                    self.knowledge_report(text);
                    return;
                }
                let found = self.ui.strings.f("knowledge_export_found", &[("games", n("games")), ("consoles", n("consoles"))]);
                self.achievement(discoveries, format!("{found}\n\n{scope}"), "knowledge_export_action", Next::ExportFolder);
            }
            APending::Export => {
                self.ui.knowledge.busy = false;
                if let Some(error) = error {
                    self.knowledge_failed(error, failure_log_of(answer).unwrap_or_default());
                    return;
                }
                let mut text = self.omitted_text(answer, "knowledge_export_done",
                                                 &[("games", n("games")), ("consoles", n("consoles")), ("kib", n("kib"))]);
                if answer.get("cps1").num() > 0.0 {
                    text = (format!("{} {}", text.0, self.ui.strings.f("knowledge_export_cps1", &[("count", n("cps1"))])),
                            format!("{} {}", text.1, self.ui.log_f("knowledge_export_cps1", &[("count", n("cps1"))])));
                }
                self.knowledge_report(text);
            }
            APending::Preview => {
                self.ui.knowledge.busy = false;
                if let Some(error) = error {
                    self.knowledge_failed(error, failure_log_of(answer).unwrap_or_default());
                    return;
                }
                let discoveries = answer.get("discoveries").num() as usize;
                if discoveries == 0 {
                    let text = self.ui.both(|strings| strings.t("knowledge_import_nothing"));
                    self.knowledge_report(text);
                    return;
                }
                let detail = self.ui.strings.f("knowledge_import_found", &[("games", n("games")), ("consoles", n("consoles"))]);
                self.achievement(discoveries, detail, "knowledge_import_action", Next::Import);
            }
            APending::Import => {
                self.ui.knowledge.busy = false;
                if let Some(error) = error {
                    self.knowledge_failed(error, failure_log_of(answer).unwrap_or_default());
                    return;
                }
                let games = answer.get("new").num() + answer.get("enriched").num();
                let text = self.ui.both(|strings| strings.f("knowledge_import_done", &[("games", Arg::N(games)), ("new", n("new")), ("enriched", n("enriched")),
                                                                                       ("unchanged", n("unchanged"))]));
                self.knowledge_report(text);
            }
            APending::Send => {
                self.ui.knowledge.busy = false;
                if let Some(error) = error.or_else(|| answer.get("error").opt_str().map(str::to_string)) {
                    let logged = failure_log_of(answer).unwrap_or_else(|| error.clone());
                    self.knowledge_report((error, logged));
                    return;
                }
                let text = self.ui.both(|strings| {
                    let mut text = strings.f("knowledge_send_done", &[("games", n("games")), ("kib", n("kib"))]);
                    if answer.get("new").num() > 0.0 {
                        text = format!("{text} {}", strings.f("knowledge_send_new", &[("count", n("new"))]));
                    }
                    if answer.get("converted").num() > 0.0 {
                        text = format!("{text} {}", strings.f("knowledge_send_converted", &[("count", n("converted"))]));
                    }
                    text
                });
                self.knowledge_report(text);
            }
            APending::Sync => {
                self.ui.knowledge.busy = false;
                if let Some(error) = error {
                    self.knowledge_failed(error, failure_log_of(answer).unwrap_or_default());
                    return;
                }
                let line = answer.get("line").str().to_string();
                let line_log = answer.get("line_log").opt_str().unwrap_or(&line).to_string();
                if answer.get("offline").bool() {
                    self.knowledge_report((line, line_log));           // offline, the send would fail the same way
                } else if !answer.get("signed").bool() {
                    let text = (format!("{line}\n\n{}", self.ui.tr("knowledge_sync_signin")),
                                format!("{line_log}\n\n{}", self.ui.log_tr("knowledge_sync_signin")));
                    self.knowledge_report(text);
                } else {
                    self.ui.log.push(&line_log);
                    self.ui.knowledge.sync_line = line;
                    self.ui.knowledge.sync_line_log = line_log;
                    self.collect("send_collect");
                }
            }
        }
    }

    fn knowledge_failed(&mut self, error: String, logged: String) {
        self.ui.knowledge.sync_line.clear();
        self.ui.knowledge.sync_line_log.clear();
        let text = (self.ui.strings.f("knowledge_failed", &[("error", Arg::S(error))]),
                    self.ui.log_f("knowledge_failed", &[("error", Arg::S(logged))]));
        self.knowledge_report(text);
    }

    /// The converter's events of this part: a send starts or ends, a count goes on, the account is worth reading again.
    pub(crate) fn account_event(&mut self, name: &str, event: &Json) -> bool {
        match name {
            "sending" => {
                let sending = &mut self.ui.player.sending;
                if event.get("on").bool() {
                    sending.push(event.get("key").str().to_string());
                } else if let Some(at) = sending.iter().position(|key| key != "knowledge_counting") {
                    sending.remove(at);
                }
            }
            "knowledge_progress" => {
                let key = if event.get("stage").str() == "roms" { "counting_roms" } else { "counting_games" };
                let values = [("done", Arg::N(event.get("done").num())), ("total", Arg::N(event.get("total").num()))];
                self.ui.player.progress = Some(self.ui.strings.f(key, &values));
            }
            "player_stale" => self.refresh_player(true),
            "board" => self.board_event(event),
            _ => return false,
        }
        true
    }

    /// Options' account section shows who is signed in, from the corner's last reading.
    fn sync_options_account(&mut self) {
        let player = &self.ui.player;
        self.ui.options.account = (player.available, player.signed.then(|| player.email.clone()));
        self.ui.options.coins = player.coins;
    }

    /// Ctrl+V in a card's field: the clipboard's text comes from the converter.
    pub(crate) fn prompt_paste(&mut self) {
        self.account_request("clipboard_get", Json::Obj(Vec::new()), APending::PromptPaste);
    }
}

// --- the leaderboard's window -------------------------------------------------------------------------------------------

impl App {
    pub(crate) fn open_board(&mut self) {
        if !self.ui.player.available {
            return;
        }
        if self.ui.board.is_none() {
            self.ui.board = Some(crate::board::Board::new(&self.assets));
        }
        self.load_board("all");
    }

    fn load_board(&mut self, period: &'static str) {
        let Some(board) = &mut self.ui.board else { return };
        board.period = period;
        board.note = self.ui.strings.t("leaderboard_loading");
        board.entries.clear();
        board.you.clear();
        self.request("board", obj([("period", period.into())]), Pending::Account(APending::Board));
    }

    pub(crate) fn board_started(&mut self, answer: &Json, error: Option<String>) {
        let Some(board) = &mut self.ui.board else { return };
        if let Some(error) = error {
            board.note = error;
            return;
        }
        board.ticket = answer.get("ticket").num() as u64;
        board.mine = answer.get("mine").opt_str().map(str::to_string);
        board.signed = answer.get("signed").bool();
    }

    pub(crate) fn board_event(&mut self, event: &Json) {
        if let Some(board) = &mut self.ui.board {
            board.take(event, &self.ui.strings, &self.ui.language);
        }
    }

    pub(crate) fn board_ask(&mut self, ask: crate::board::Ask) {
        use crate::board::Ask;
        match ask {
            Ask::Nothing | Ask::Redraw => {}
            Ask::Load(period) => self.load_board(period),
            Ask::Close => self.ui.board = None,
        }
    }

    pub(crate) fn open_memory(&mut self) {
        self.ui.memory = Some(crate::memory::Memory::default());
        if !self.ui.games.loaded {
            self.reload_games(); // their titles, for the rows (memory_retitle)
        }
        self.memory_load();
    }
}

/// The Knowledge menu's lines. « My phone » only where this converter makes games for the Android app (its kit is there, or can be fetched).
fn knowledge_items(ui: &crate::app::Ui) -> Vec<Item> {
    let mut items = vec![
        Item::Command { label: ui.tr("knowledge_sync"), enabled: ui.player.available, action: Action::Account(AAct::Sync) },
        Item::Command { label: ui.tr("knowledge_import"), enabled: true, action: Action::Account(AAct::Import) },
        Item::Command { label: ui.tr("knowledge_export"), enabled: true, action: Action::Account(AAct::Export) },
        Item::Command { label: ui.tr("memory"), enabled: true, action: Action::Account(AAct::Memory) },
    ];
    if ui.phone {
        items.push(Item::Separator);
        items.push(Item::Command { label: ui.tr("phone_menu"), enabled: true, action: Action::Account(AAct::Phone) });
    }
    items
}

/// « My phone »: the number the phone shows, typed once; its address too, asked when the phone was not found by itself. `answer`: op_phone's.
pub(crate) fn phone_prompt(ui: &crate::app::Ui, answer: &Json) -> Prompt {
    let known = answer.get("known").arr().first().map(|one| (one.get("id").str().to_string(), one.get("name").str().to_string()));
    let mut buttons = vec![Button { label: ui.tr("phone_connect"), primary: true, action: Action::Account(AAct::PhoneGo) }];
    if let Some((id, _)) = &known {
        buttons.push(Button { label: ui.tr("phone_forget"), primary: false, action: Action::Account(AAct::PhoneForget(id.clone())) });
    }
    buttons.push(Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::Account(AAct::Close) });
    let mut card = Prompt::new(ui.tr("phone_title"), ui.tr("phone_intro"), buttons, Action::Account(AAct::Close));
    card.fields = vec![
        Field { label: ui.tr("phone_number"), text: String::new(), shown: true, width: 140.0 },
        Field { label: ui.tr("phone_address"), text: String::new(), shown: false, width: 220.0 },
    ];
    if let Some((_, name)) = known {
        card.note = ui.strings.f("phone_known", &[("name", Arg::S(name))]);
    }
    card.focus(0);
    card
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn my_phone_is_in_the_menu_only_where_the_kit_can_be_had() {
        let mut ui = crate::app::Ui::new();
        let offered = |ui: &crate::app::Ui| knowledge_items(ui).iter().any(|item| matches!(item, Item::Command { action: Action::Account(AAct::Phone), .. }));
        assert!(!offered(&ui), "a converter that says nothing of it does not offer it");
        let before = knowledge_items(&ui).len();
        ui.phone = true;
        assert!(offered(&ui) && knowledge_items(&ui).len() == before + 2);
    }
}
