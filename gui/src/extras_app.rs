//! The window's side of the panels of extras.rs, help.rs and credits.rs, and of the flows around them: Help and the credits
//! (their music, the legal notices), the updates of the converter and of the shared base, the build tools a first conversion
//! needs, problem reports, the time estimates, ROM patches and the firmware search of a folder. The converter does the work
//! (ui_bridge_extras.py); this file asks, words the answers and shows them.

use crate::app::{Action, App, Pending, Ui};
use crate::copies::Rows;
use crate::credits::Credits;
use crate::extras::{MemoKey, Notes, Notices, Progress, Report, ReportFacts, TextView, XAct};
use crate::help::Help;
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::overlay::{Choice, Dialog, Item, Overlay, Picker, PickerWords};
use crate::paint::Paint;
use crate::sheet::{Sheet, SheetRow, Tone};
use crate::strip::{self, Item as StripItem};
use crate::view::Btn;
use std::collections::HashMap;
use winit::keyboard::Key;

/// A panel over the window; the last one opened takes the pointer and the keys.
pub enum Panel {
    Help(Help),
    Credits(Box<Credits>),
    Notices(Notices),
    Notes(Notes),
    Report(Report),
    Progress(Progress),
    Roms(Box<crate::roms::Roms>),
    Setup(Box<crate::first_start::Setup>),
}

/// A software update the last look found.
#[derive(Clone, Default)]
pub struct Software {
    pub version: String,
    pub size: f64,
    pub notes: String,
    pub page: String,
}

/// The update's choices with a new base (and maybe a new version): Both first, the base, the software, its release notes when the
/// release has some (17 December 2026), Later; the updates in the left column, the notes and Later in the right one.
pub(crate) fn update_choices(ui: &crate::app::Ui) -> Dialog {
    let software = ui.extras.software.as_ref();
    let mut choices = Vec::new();
    let choice = |label: String, primary: bool, act: XAct| Choice { label, note: String::new(), primary, action: Action::Extra(act) };
    if software.is_some() {
        choices.push(choice(ui.tr("update_choice_both"), true, XAct::UpdateBoth));
    }
    choices.push(choice(ui.tr("update_choice_base"), software.is_none(), XAct::UpdateBase));
    if software.is_some() {
        choices.push(choice(ui.tr("update_choice_software"), false, XAct::UpdateSoftware));
    }
    if software.is_some_and(|software| !software.notes.trim().is_empty()) {
        choices.push(choice(ui.tr("update_choice_notes"), false, XAct::UpdateNotes));
    }
    choices.push(Choice { label: ui.tr("update_choice_later"), note: String::new(), primary: false, action: Action::None });
    let lines = App::news_lines(ui).iter().map(|line| format!("• {line}")).collect::<Vec<_>>().join("\n");
    let message = format!("{}\n\n{lines}", ui.tr("update_choice_question"));
    // the updates on the left, the notes and Later on the right (Arthur, 17 December 2026)
    let updates = choices.iter().filter(|choice| matches!(choice.action, Action::Extra(XAct::UpdateBoth | XAct::UpdateBase | XAct::UpdateSoftware))).count();
    let (left, right) = ((0..updates).collect(), (updates..choices.len()).collect());
    Dialog::new("Retro-Recomp".into(), message, choices, Action::None).with_columns(left, right)
}

/// What the window keeps for its panels and flows.
#[derive(Default)]
pub struct Extras {
    pub panels: Vec<Panel>,
    pub software: Option<Software>,
    /// The shared base's newer version, when the last look found one.
    pub base: Option<String>,
    pub frozen: bool,
    /// A look, a download or an update of the base runs.
    pub updating: bool,
    /// The paths database's × was pressed: the steps still told until its update ends show nothing (strip.rs).
    pub base_cancelled: bool,
    /// The software update is downloaded while a line runs: « Restart to update » is asked when it ends.
    pub update_waiting: bool,
    /// Rows asked to convert while the build tools install: converted with the first ones when the install ends.
    pub tools_waiting: Vec<(String, Rows)>,
    /// The converter looks at what is missing (it may wait a moment for the service): one look at a time, Convert greyed meanwhile.
    pub tools_checking: bool,
    /// The question « Install them now? » of a look that ended: asked once nothing else is open and no line runs.
    pub tools_question: Option<Dialog>,
    /// The build tools and shared pieces were found ready this session: conversions start at once.
    pub tools_ready: bool,
    /// The line under the status while a line runs, and the Stop dialog's sentence (the converter's clock).
    pub clock_line: String,
    /// What the left panel shows of them (progress.rs), and when the estimate was last asked.
    pub times: crate::progress::Times,
    pub estimate_asked: Option<std::time::Instant>,
    pub clock_stop: String,
    /// The whole queue's estimate, said when no single row is chosen; asked again when it may have changed.
    pub estimate: String,
    pub estimate_keys: Vec<String>,
    /// The message of a report closed before it was sent, and the row or game it was about: given back if that report opens again.
    pub report_draft: Option<((Option<String>, Option<String>), String)>,
    /// A patch being chosen: the row, the machine it makes the game, on the file as it is.
    patch: Option<(String, Option<String>, bool, Vec<String>)>,
    /// The firmware search's lines: their option names, in the sheet's order.
    firmware: Vec<String>,
    /// What the last « Fetch the BIOS » did (copied, already there, failed), said in the ROM folders panel once the settings are saved.
    pub fetch_note: String,
    /// The rows whose exes made one per disc were already asked about after a line (earlier.rs): never twice.
    pub earlier_asked: std::collections::HashSet<String>,
    /// The question about the player's copies before a line, and the conversion that waits for it (copies.rs).
    pub copies: crate::copies::Asked,
    /// The question about the Neo Geo's BIOS before that one, and what waits for it (firmware_app.rs).
    pub bios: crate::firmware_app::Asked,
    /// What opened by itself while the first start's panels showed: it comes when they end (first_start_app.rs).
    pub setup_waiting: Vec<Overlay>,
    /// They were asked for in Options: shown once it is closed.
    pub setup_again: bool,
    /// The last search of BIOS files they asked for: an earlier one's answer is not theirs.
    pub setup_search: u32,
    /// The same of the ROM folder they asked about.
    pub setup_roms: u32,
    /// Files dropped on them: they join the queue when they end.
    pub setup_dropped: Vec<String>,
}

impl Extras {
    pub fn news(&self) -> bool {
        self.software.is_some() || self.base.is_some()
    }
}

pub(crate) enum XPending {
    Copies,
    /// Whether to ask about the Neo Geo's BIOS, then the answer kept.
    Firmware,
    FirmwareSaved,
    Music,
    Look { manual: bool },
    Base { then: bool },
    Download,
    ToolsCheck(Vec<String>, Rows),
    ToolsInstall(Vec<String>, Rows),
    ReportPreview,
    ReportSend,
    /// How many of these rows' reports would leave.
    ReportsCount(Vec<String>),
    ReportsSent,
    Estimate(Vec<String>),
    PatchSuggest,
    PatchApply,
    FirmwareSearch,
    FirmwareFetch,
    Paste,
    Roms,
    RomsList(String),
    RomsAdd(String),
    /// The options' values, read for a BIOS search made from the ROM folders sheet; then saved with the paths found.
    RomsOptions,
    RomsSaved(usize),
    RomsPaste,
    EarlierRemove,
    /// The first start's panels.
    Setup,
    SetupRoms(u32),
    SetupBios,
    SetupSearch(u32),
    SetupCopy,
    SetupColour(usize),
    SetupPaste,
    SetupEnd,
}

impl Ui {
    /// The line under the status while a line runs: the converter's clock against the usual time.
    pub fn clock_line(&self) -> &str {
        if self.converting { &self.extras.clock_line } else { "" }
    }
}

impl App {
    pub(crate) fn x_request(&mut self, op: &str, fields: Json, pending: XPending) {
        self.request(op, fields, Pending::Extra(pending));
    }

    /// The panel on top, painted last (view.rs paints them all, bottom first).
    pub(crate) fn paint_panels(ui: &mut Ui, p: &mut Paint, size: (i32, i32)) -> Option<&'static str> {
        let mut changed = None;
        let mut panels = std::mem::take(&mut ui.extras.panels);
        for panel in panels.iter_mut() {
            match panel {
                Panel::Help(help) => help.paint(p, size, &ui.strings, ui.sending_available, ui.logo.as_ref()),
                Panel::Credits(credits) => {
                    dim(p, size);
                    changed = credits.paint(p, size, &ui.strings, &ui.version, ui.logo.as_ref());
                }
                Panel::Notices(notices) => {
                    let (title, upx, close) = (ui.tr("credits_notices"), ui.tr("upx_source_link"), ui.tr("close"));
                    notices.paint(p, size, (&title, &upx, &close));
                }
                Panel::Notes(notes) => {
                    let (heading, go, later) = (ui.tr("update_whats_new"), ui.tr("update_download_restart"), ui.tr("update_choice_later"));
                    let (github, back) = (ui.tr("update_on_github"), ui.tr("update_back"));
                    notes.paint(p, size, (&heading, &go, &later, &github, &back));
                }
                Panel::Report(report) => report.paint(p, size, &ui.strings),
                Panel::Progress(progress) => progress.paint(p, size),
                Panel::Roms(roms) => roms.paint(p, size, &ui.strings, ui.may_add()),
                Panel::Setup(setup) => setup.paint(p, size, ui),
            }
        }
        ui.extras.panels = panels;
        changed
    }

    /// A stage of the credits' effects that changed while drawing: the converter remembers it for the next opening.
    pub(crate) fn credits_stage(&mut self, stage: &'static str) {
        self.request("music_effects", obj([("stage", stage.into())]), Pending::Ignore);
    }

    /// The period of the panel on top when it moves by itself: a panel under another, or a window not in front, is still.
    pub(crate) fn panels_animated(&self) -> Option<u64> {
        let seen = self.ui.wall.focused_window && !self.window.as_ref().and_then(|window| window.is_minimized()).unwrap_or(false);
        panel_period(self.ui.extras.panels.last(), seen)
    }

    /// The credits show over everything: the window under them is then drawn once and kept (App::paint).
    pub(crate) fn credits_alone(&self) -> bool {
        matches!(self.ui.extras.panels.last(), Some(Panel::Credits(_))) && self.ui.overlay.is_none() && self.ui.tooltip.is_none()
    }

    // --- the pointer and the keys ---------------------------------------------------------------------------------------

    /// The pointer moved: true when a panel took it (whether or not it needs drawing again, said by `redraw`).
    pub(crate) fn panel_moved(&mut self, x: i32, y: i32) -> Option<bool> {
        let panel = self.ui.extras.panels.last_mut()?;
        if let Panel::Credits(credits) = panel {
            let changed = credits.moved(x, y);
            if changed {
                // the music line: a link to ChipLoom (Arthur, 17 December 2026)
                let on = credits.on_music();
                self.ui.tooltip = on.then(|| ("ChipLoom".to_string(), (x, y)));
                if let Some(window) = &self.window {
                    window.set_cursor(if on { winit::window::CursorIcon::Pointer } else { winit::window::CursorIcon::Default });
                }
            }
            return Some(changed);
        }
        if let Panel::Roms(roms) = panel {
            let changed = roms.moved(x, y);
            if changed {
                self.ui.tooltip = roms.tip(&self.ui.strings).map(|text| (text, (x, y)));
            }
            return Some(changed);
        }
        if let Panel::Setup(setup) = panel {
            let changed = setup.moved(x, y);
            if changed {
                self.ui.tooltip = setup.tip().map(|key| (self.ui.strings.t(key), (x, y)));
            }
            return Some(changed);
        }
        Some(match panel {
            Panel::Roms(_) | Panel::Setup(_) => false,
            Panel::Help(help) => help.moved(x, y),
            Panel::Credits(credits) => credits.moved(x, y),
            Panel::Notices(notices) => notices.view.dragged(y) || notices.hits.moved(x, y),
            Panel::Notes(notes) => notes.view.dragged(y) || notes.hits.moved(x, y),
            Panel::Report(report) => report.preview.as_mut().is_some_and(|view| view.dragged(y)) || report.hits.moved(x, y),
            Panel::Progress(progress) => progress.hits.moved(x, y),
        })
    }

    pub(crate) fn panel_pressed(&mut self, x: i32, y: i32) -> bool {
        let Some(panel) = self.ui.extras.panels.last_mut() else { return false };
        let act = match panel {
            // the panels that only show close on a press on the dimmed window around them
            Panel::Help(help) if help.hits.outside(x, y) => Some(XAct::Close),
            Panel::Credits(credits) if credits.hits.outside(x, y) => Some(XAct::Close),
            Panel::Notices(notices) if notices.hits.outside(x, y) => Some(XAct::Close),
            Panel::Notes(notes) if notes.hits.outside(x, y) => Some(XAct::Close),
            // a report closes too; what was typed waits for the next report of the same game (report_draft)
            Panel::Report(report) if !report.sending && report.hits.outside(x, y) => Some(XAct::Close),
            Panel::Help(help) => help.press(x, y),
            Panel::Credits(credits) => credits.press(x, y),
            Panel::Notices(notices) => if notices.view.press(x, y) { None } else { notices.hits.at(x, y) },
            Panel::Notes(notes) => if notes.view.press(x, y) { None } else { notes.hits.at(x, y) },
            Panel::Report(report) => {
                let act = if report.showing && report.preview.as_mut().is_some_and(|view| view.press(x, y)) { None } else { report.hits.at(x, y) };
                report.memo.focused = act == Some(XAct::Memo) || report.memo.focused && act.is_none();
                act
            }
            Panel::Progress(progress) => progress.hits.at(x, y),
            // the sheet keeps what it set as it went (« Save »); a name being typed is set first, as by any press
            Panel::Roms(roms) if roms.hits.outside(x, y) && roms.drag_free() => Some(XAct::RomsSave),
            Panel::Roms(roms) => roms.press(x, y),
            // around the card: nothing, a choice is not lost by a press beside it
            Panel::Setup(setup) => setup.press(x, y),
        };
        if let Some(Panel::Roms(_)) = self.ui.extras.panels.last() {
            self.roms_pressed(&act);
        }
        if let Some(act) = act {
            self.extra_act(act);
        }
        true
    }

    pub(crate) fn panel_released(&mut self) {
        for panel in self.ui.extras.panels.iter_mut() {
            match panel {
                Panel::Help(help) => help.release(),
                Panel::Credits(credits) => credits.release(),
                Panel::Notices(notices) => notices.view.release(),
                Panel::Notes(notes) => notes.view.release(),
                Panel::Report(report) => {
                    if let Some(view) = &mut report.preview {
                        view.release();
                    }
                }
                Panel::Progress(_) | Panel::Setup(_) => {}
                Panel::Roms(roms) => roms.release(),
            }
        }
    }

    pub(crate) fn panel_wheel(&mut self, lines: i32) -> bool {
        let step = crate::paint::Scale(self.scale).px(40.0);
        let (x, y) = self.mouse;
        let Some(panel) = self.ui.extras.panels.last_mut() else { return false };
        match panel {
            Panel::Help(help) => help.wheel(lines, step),
            Panel::Credits(credits) => credits.wheel(lines, step as f32 * 65.0 / 40.0),
            Panel::Notices(notices) => notices.wheel(x, y, lines),
            Panel::Notes(notes) => notes.view.scroll(-lines),
            Panel::Report(report) => {
                if let Some(view) = &mut report.preview {
                    view.scroll(-lines);
                }
            }
            Panel::Progress(_) | Panel::Setup(_) => {}
            Panel::Roms(roms) => roms.wheel(lines, step),
        }
        true
    }

    pub(crate) fn panel_key(&mut self, key: &Key, typed: Option<&str>, repeat: bool) -> bool {
        let control = self.mods.control_key() || self.mods.super_key();
        let step = crate::paint::Scale(self.scale).px(35.0);
        let escape = matches!(key, Key::Named(winit::keyboard::NamedKey::Escape));
        let Some(panel) = self.ui.extras.panels.last_mut() else { return false };
        let act = match panel {
            Panel::Help(help) => help.key(key, step),
            Panel::Credits(credits) => credits.key(key, step as f32),
            Panel::Notices(notices) => {
                notices.view.key(key);
                escape.then_some(XAct::Close)
            }
            Panel::Notes(notes) => {
                if matches!(key, Key::Named(winit::keyboard::NamedKey::Enter)) {
                    Some(if notes.back { XAct::UpdateOffer } else { XAct::Download })
                } else {
                    notes.view.key(key);
                    escape.then_some(XAct::Close)
                }
            }
            Panel::Report(report) if report.memo.focused => match report.memo.key(key, typed, control) {
                MemoKey::Escape => Some(XAct::Close),
                MemoKey::Paste => {
                    self.x_request("clipboard_get", Json::Obj(Vec::new()), XPending::Paste);
                    None
                }
                MemoKey::Changed | MemoKey::Nothing => None,
            },
            Panel::Report(_) => escape.then_some(XAct::Close),
            Panel::Progress(progress) => (escape && progress.cancel.is_some()).then_some(XAct::Cancel),
            Panel::Roms(_) => {
                self.roms_key(key, typed);
                None
            }
            Panel::Setup(_) => {
                self.setup_key(key, typed, repeat);
                None
            }
        };
        if let Some(act) = act {
            self.extra_act(act);
        }
        true
    }

    // --- what a click asks ----------------------------------------------------------------------------------------------

    pub(crate) fn extra_button(&mut self, btn: Btn) {
        match btn {
            Btn::Help => self.ui.extras.panels.push(Panel::Help(Help::default())),
            Btn::Credits => {
                self.ui.extras.panels.push(Panel::Credits(Box::new(Credits::new("full"))));
                self.x_request("music_open", Json::Obj(Vec::new()), XPending::Music);
            }
            Btn::Update => self.check_updates(),
            Btn::Report => self.report(None, None),
            _ => {}
        }
    }

    pub(crate) fn extra_act(&mut self, act: XAct) {
        match act {
            XAct::Close if self.setup_escape() => {}
            XAct::Close => self.close_panel(),
            XAct::Setup(act) => self.setup_act(act),
            XAct::EarlierReplace(replace) => self.earlier_replace(replace),
            XAct::EarlierRemove(keys) => self.earlier_remove(keys),
            XAct::Open(address) => crate::local::open_page(address),
            XAct::Faq => self.request("open_faq", Json::Obj(Vec::new()), Pending::Ignore),
            XAct::Report => self.report(None, None),
            XAct::ReportRow(key) => self.report(Some(key), None),
            XAct::ReportRows(keys) => self.reports_count(keys),
            XAct::ReportRowsSend(keys) => self.reports_send(keys),
            XAct::ReportGame(game) => self.report(None, Some(game)),
            XAct::Notices => {
                let bundle = self.assets.parent().map(std::path::Path::to_path_buf).unwrap_or_default();
                self.ui.extras.panels.push(Panel::Notices(Notices::open(&bundle)));
            }
            XAct::Notice(index) => {
                if let Some(Panel::Notices(notices)) = self.ui.extras.panels.last_mut() {
                    notices.choose(index);
                }
            }
            XAct::Mute => {
                if let Some(Panel::Credits(credits)) = self.ui.extras.panels.last_mut() {
                    credits.muted = !credits.muted;
                    let muted = credits.muted;
                    self.request("music_mute", obj([("muted", muted.into())]), Pending::Ignore);
                }
            }
            XAct::PreviewToggle => {
                if let Some(Panel::Report(report)) = self.ui.extras.panels.last_mut() {
                    report.showing = !report.showing;
                }
            }
            XAct::Send => self.report_send(),
            XAct::Download => {
                self.close_panel();
                self.download_update();
            }
            XAct::Cancel => {
                // the one progress panel with a Cancel: the firmware search's (the downloads have the strip's ×)
                self.request("firmware_cancel", Json::Obj(Vec::new()), Pending::Ignore);
                self.close_panel();
            }
            XAct::Memo => {}
            XAct::UpdateRestart => self.x_request("update_restart", Json::Obj(Vec::new()), XPending::Download),
            XAct::ToolsLater => self.ui.extras.tools_waiting.clear(),       // « No »: nothing asked meanwhile starts later by itself
            XAct::UpdateLater => self.request("update_discard", Json::Obj(Vec::new()), Pending::Ignore),
            XAct::UpdateBase => self.update_base(false),
            XAct::UpdateNotes => {
                if let Some(software) = self.ui.extras.software.clone() {
                    let question = App::news_lines(&self.ui).iter().map(|line| format!("• {line}")).collect::<Vec<_>>().join("\n");
                    self.ui.extras.panels.push(Panel::Notes(Notes { question, view: TextView::new(software.notes, false), hits: Default::default(), back: true }));
                }
            }
            XAct::UpdateOffer => {
                self.close_panel();
                self.offer_news();
            }
            XAct::UpdateBoth => self.update_base(true),
            XAct::UpdateSoftware => {
                if let Some(software) = self.ui.extras.software.clone() {
                    self.offer_software(software);
                }
            }
            XAct::Patch(system, on_file) => self.patch_pick(system, on_file),
            XAct::PatchAs(system) => self.patch_apply(system),
            XAct::FirmwareFetch => {}
            act => self.roms_act(act),
        }
    }

    pub(crate) fn close_panel(&mut self) {
        match self.ui.extras.panels.pop() {
            Some(Panel::Credits(_)) => self.request("music_close", Json::Obj(Vec::new()), Pending::Ignore),
            Some(Panel::Report(report)) if !report.memo.text.trim().is_empty() => {
                self.ui.extras.report_draft = Some(((report.key, report.game), report.memo.text));
            }
            _ => {}
        }
    }

    // --- answers and events ---------------------------------------------------------------------------------------------

    pub(crate) fn extra_answer(&mut self, pending: XPending, answer: &Json, error: Option<String>) {
        match pending {
            XPending::Music => {
                if let Some(Panel::Credits(credits)) = self.ui.extras.panels.iter_mut().rev().find(|panel| matches!(panel, Panel::Credits(_))) {
                    if error.is_some() {
                        credits.status = "unavailable".into();
                        return;
                    }
                    credits.title = answer.get("title").str().to_string();
                    credits.muted = answer.get("muted").bool();
                    let effects = answer.get("effects").str().to_string();
                    let (title, muted, status) = (credits.title.clone(), credits.muted, credits.status.clone());
                    let mut fresh = Credits::new(&effects);
                    (fresh.title, fresh.muted, fresh.status) = (title, muted, status);
                    **credits = fresh;
                }
            }
            XPending::Look { manual } => self.look_done(manual, answer, error),
            XPending::Base { then } => self.base_done(then, answer, error),
            XPending::Download => {
                self.ui.extras.updating = false;
                self.ui.strip.remove(strip::UPDATE);
                if answer.get("started").bool() {
                    // the helper replaces this converter once it has closed
                    self.exit_now = true;
                    return;
                }
                self.ui.set_status("ready", Vec::new());
                if answer.get("ready").bool() {
                    // downloaded: « Restart to update » is the one card, asked once no line runs and no other card is open
                    // (restart_due)
                    self.ui.extras.update_waiting = true;
                    return;
                }
                if let Some(text) = error.or_else(|| answer.get("error").opt_str().map(str::to_string)) {
                    self.message(text);
                }
            }
            XPending::ToolsCheck(keys, rows) => self.tools_checked(keys, rows, answer, error),
            XPending::ToolsInstall(keys, rows) => {
                self.ui.strip.remove(strip::TOOLS);
                if answer.get("ok").bool() {
                    self.ui.extras.tools_ready = true;
                    // no card: its line in the log, and the rows that waited for it convert now
                    let done = self.ui.log_tr("tools_done");
                    self.ui.log.push(&done);
                    let (keys, rows) = self.with_waiting(keys, rows);
                    self.convert_rows(keys, true, rows);
                } else {
                    // the error card, the status back, and the rows asked meanwhile say they were not started
                    self.ui.set_status("ready", Vec::new());
                    let waiting = std::mem::take(&mut self.ui.extras.tools_waiting);
                    if !waiting.is_empty() {
                        let line = self.ui.log_f("tools_rows_wait", &[("count", Arg::N(waiting.len() as f64))]);
                        self.ui.log.push(&line);
                    }
                    let text = error.unwrap_or_else(|| answer.get("error").str().to_string());
                    self.message(text);
                }
            }
            XPending::ReportPreview => self.report_preview(answer, error),
            XPending::ReportSend => {
                if let Some(Panel::Report(_)) = self.ui.extras.panels.last() {
                    self.ui.extras.panels.pop();
                }
                let text = error.or_else(|| answer.get("error").opt_str().map(str::to_string))
                    .unwrap_or_else(|| answer.get("text").str().to_string());
                self.message(text);
            }
            XPending::ReportsCount(keys) => self.reports_ask(keys, answer, error),
            XPending::ReportsSent => {
                let text = error.unwrap_or_else(|| answer.get("text").str().to_string());
                self.message(text);
            }
            XPending::Estimate(keys) => {
                if error.is_none() && keys == self.ui.extras.estimate_keys {
                    self.ui.extras.estimate = answer.get("text").str().to_string();
                    let times = &mut self.ui.extras.times;
                    (times.low, times.high) = (answer.get("low").num(), answer.get("high").num());
                }
            }
            XPending::PatchSuggest => self.patch_suggested(answer),
            XPending::EarlierRemove => self.earlier_removed(answer, error),
            XPending::Copies => self.copies_found(answer, error),
            XPending::Firmware => self.bios_found(answer, error),
            XPending::FirmwareSaved => self.bios_saved(answer, error),
            XPending::PatchApply => {
                if let Some(text) = answer.get("error").opt_str().filter(|text| !text.is_empty()).map(str::to_string).or(error) {
                    self.message(text);
                } else if let Some(path) = answer.get("path").opt_str() {
                    self.scan(vec![path.to_string()], false);
                }
            }
            XPending::FirmwareSearch => self.firmware_found(answer, error),
            XPending::FirmwareFetch => {
                if let Some(error) = error {
                    self.message(error);
                    return;
                }
                let values = answer.get("values").obj().to_vec();
                let count = values.len();
                if self.ui.options_open {
                    for (option, path) in values {
                        self.option_path_picked(option, vec![path.str().to_string()]);
                    }
                    let text = answer.get("message").str().to_string();
                    self.message(text);
                } else if count > 0 {
                    for (option, path) in values {
                        self.ui.options.set_text(&option, path.str().to_string());
                    }
                    self.ui.extras.fetch_note = answer.get("message").str().to_string();
                    self.roms_bios_found(count);
                }
            }
            XPending::Roms => self.roms_answer(answer, error),
            XPending::RomsList(id) => self.roms_listed(id, answer, error),
            XPending::RomsAdd(id) => self.roms_added(id, answer, error),
            XPending::RomsOptions => {
                if let Some(error) = error {
                    self.message(error);
                } else {
                    let mode = self.ui.system_mode.clone();
                    self.ui.options.load(answer, &self.ui.strings, &mode);
                    self.firmware_pick();
                }
            }
            XPending::RomsSaved(count) => self.roms_bios_saved(count, error),
            XPending::RomsPaste => self.roms_paste(answer.get("text").str()),
            pending @ (XPending::Setup | XPending::SetupRoms(_) | XPending::SetupBios | XPending::SetupSearch(_) | XPending::SetupCopy | XPending::SetupColour(_)
                       | XPending::SetupPaste | XPending::SetupEnd) => self.setup_answer(pending, answer, error),
            XPending::Paste => {
                if let Some(Panel::Report(report)) = self.ui.extras.panels.last_mut() {
                    report.memo.insert(answer.get("text").str());
                }
            }
        }
    }

    pub(crate) fn extra_event(&mut self, name: &str, event: &Json) -> bool {
        match name {
            "music" => {
                if let Some(Panel::Credits(credits)) = self.ui.extras.panels.iter_mut().find(|panel| matches!(panel, Panel::Credits(_))) {
                    credits.music(event);
                }
            }
            "clock" => {
                self.ui.extras.clock_line = event.get("line").str().to_string();
                self.ui.extras.clock_stop = event.get("stop").str().to_string();
                self.ui.extras.times.elapsed = event.get("elapsed").str().to_string();
                self.ui.mp.line_time = self.ui.extras.times.elapsed.clone();
                // the time left follows the games done, once a minute
                if self.ui.converting && self.ui.extras.estimate_asked.is_none_or(|asked| asked.elapsed().as_secs() >= 60) {
                    self.ask_estimate(false);
                }
                let rows: HashMap<&str, &str> = event.get("rows").obj().iter().map(|(key, text)| (key.as_str(), text.str())).collect();
                for row in self.ui.queue.rows.iter_mut() {
                    row.clock = rows.get(row.key.as_str()).map_or(String::new(), |text| text.to_string());
                }
            }
            "estimate_stale" => self.ask_estimate(true),
            "reported" => {
                for (key, mark) in event.get("rows").obj() {
                    if let Some(row) = self.ui.queue.get_mut(key) {
                        row.reported = mark.str().to_string();
                    }
                }
            }
            "tools_progress" if self.ui.strip.has(strip::TOOLS) => self.ui.tools_progress(event),
            "transfer" => self.ui.transfer_told(event),
            "update_progress" => self.ui.update_told(event.get("done").num(), event.get("total").num()),
            "firmware_progress" => {
                let text = self.ui.strings.f("firmware_search_progress", &[("files", Arg::N(event.get("files").num()))]);
                if let Some(Panel::Progress(progress)) = self.ui.extras.panels.last_mut() {
                    progress.step = text;
                }
                self.setup_progress(event.get("files").num() as u64);
            }
            _ => return false,
        }
        true
    }

    /// Once the window is open: what an earlier update left, the kept reports, the start-up look for updates.
    pub(crate) fn extras_start(&mut self, hello: &Json) {
        self.ui.extras.frozen = hello.get("frozen").bool();
        // an update that could not finish (updater.finish_update): said once the window is open
        if let Some(error) = hello.get("update_error").opt_str().filter(|error| !error.is_empty()) {
            let text = self.ui.strings.f("update_failed", &[("error", Arg::S(error.to_string()))]);
            self.message(text);
        }
        self.request("startup", Json::Obj(Vec::new()), Pending::Ignore);
        self.x_request("update_look", obj([("startup", true.into())]), XPending::Look { manual: false });
    }

    // --- updates --------------------------------------------------------------------------------------------------------

    /// The beta channel was turned on or off: the software offered until now is forgotten (a beta must not stay installable once it is
    /// off), and a quiet look says what the channel chosen has.
    pub(crate) fn channel_changed(&mut self) {
        self.ui.extras.software = None;
        self.x_request("update_look", obj([("startup", false.into())]), XPending::Look { manual: false });
    }

    /// The Update button: with something known to be new it offers that; otherwise it looks, and says what it found.
    fn check_updates(&mut self) {
        if self.ui.extras.updating || self.ui.busy() {
            return;
        }
        if self.ui.extras.news() {
            self.offer_news();
            return;
        }
        self.ui.extras.updating = true;
        self.ui.set_status("checking_updates", Vec::new());
        self.x_request("update_look", obj([("startup", false.into())]), XPending::Look { manual: true });
    }

    fn look_done(&mut self, manual: bool, answer: &Json, error: Option<String>) {
        if manual {
            self.ui.extras.updating = false;
            self.ui.set_status("ready", Vec::new());
        }
        if let Some(error) = error {
            if manual {
                self.message(error);
            }
            return;
        }
        if !answer.get("looked").bool() {
            return;
        }
        self.ui.extras.frozen = answer.get("frozen").bool();
        if answer.get("software_known").bool() {
            let software = answer.get("software");
            self.ui.extras.software = (!software.is_null()).then(|| Software {
                version: software.get("version").str().to_string(), size: software.get("size").num(),
                notes: software.get("notes").str().to_string(), page: software.get("page").str().to_string(),
            });
        }
        if answer.get("base_known").bool() {
            self.ui.extras.base = answer.get("base").get("latest").opt_str().map(str::to_string)
                .or_else(|| answer.get("base").get("latest").opt_num().map(crate::json::number_text));
        }
        if !manual {
            return;
        }
        if self.ui.extras.news() {
            self.offer_news();
        } else if let Some(error) = answer.get("error").opt_str() {
            self.message(error.to_string());
        } else {
            let current = self.ui.tr("update_current");
            self.message(current);
        }
    }

    /// The lines that say what is new (the Update button's hint, the question).
    pub(crate) fn news_lines(ui: &Ui) -> Vec<String> {
        let mut lines = Vec::new();
        if let Some(software) = &ui.extras.software {
            lines.push(ui.strings.f("update_news_software", &[("version", Arg::S(software.version.clone()))]));
        }
        if let Some(base) = &ui.extras.base {
            lines.push(ui.strings.f("update_news_base", &[("version", Arg::S(base.clone()))]));
        }
        lines
    }

    /// The software alone goes straight to its own question; with a new base, the choices that exist.
    fn offer_news(&mut self) {
        let (software, base) = (self.ui.extras.software.clone(), self.ui.extras.base.clone());
        match (software, base) {
            (Some(software), None) => self.offer_software(software),
            (_, Some(_)) => self.ui.overlay = Some(Overlay::Dialog(update_choices(&self.ui))),
            (None, None) => {}
        }
    }

    fn offer_software(&mut self, software: Software) {
        let ui = &self.ui;
        if !ui.extras.frozen {
            let text = ui.strings.f("update_source", &[("version", Arg::S(software.version)), ("page", Arg::S(software.page))]);
            self.message(text);
            return;
        }
        let megabytes = (software.size / 1e6 * 10.0).round() / 10.0;
        let question = ui.strings.f("update_available", &[("version", Arg::S(software.version)), ("megabytes", Arg::N(megabytes))]);
        if software.notes.trim().is_empty() {
            let choices = vec![
                Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: true, action: Action::Extra(XAct::Download) },
                Choice { label: ui.tr("dialog_no"), note: String::new(), primary: false, action: Action::None },
            ];
            self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), question, choices, Action::None)));
            return;
        }
        let notes = Notes { question, view: TextView::new(software.notes, false), hits: Default::default(), back: false };
        self.ui.extras.panels.push(Panel::Notes(notes));
    }

    pub(crate) fn download_update(&mut self) {
        let Some(software) = self.ui.extras.software.clone() else { return };
        if self.ui.strip.has(strip::UPDATE) || self.ui.strip.has(strip::BASE) {
            self.ui.set_status("download_running", Vec::new());
            return;
        }
        if self.ui.extras.updating || self.mp_may_close(crate::mp_app::MAct::Update) {
            return;
        }
        self.ui.extras.updating = true;
        // its line in the toolbar's strip, with its bar and its ×: the download is the converter and, when it changed, the base
        // (hundreds of MB), and the window stays in use meanwhile (a player's update from 1.15.0 seemed frozen, 15 December 2026;
        // the strip, 16 December 2026)
        self.ui.update_started();
        self.ui.set_status("downloading_update", vec![("version", Arg::S(software.version))]);
        self.x_request("update_download", Json::Obj(Vec::new()), XPending::Download);
    }

    fn update_base(&mut self, then: bool) {
        if self.ui.strip.has(strip::BASE) || self.ui.strip.has(strip::UPDATE) {
            self.ui.set_status("download_running", Vec::new());     // the strip shows it: a second click says so
            return;
        }
        if self.ui.extras.updating || self.ui.busy() {
            return;
        }
        self.ui.extras.updating = true;
        self.ui.extras.base_cancelled = false;
        // its line in the toolbar's strip at once, checking: the steps that follow fill it (Ui::base_progress)
        // no × until the converter tells its first step: its job's Cancel exists from then on (review of 16 December 2026)
        let text = self.ui.tr("base_progress_check");
        self.ui.strip.set(StripItem { tag: strip::BASE, text, share: None, ..StripItem::default() });
        self.ui.set_status("updating_base", Vec::new());
        self.x_request("update_base", Json::Obj(Vec::new()), XPending::Base { then });
    }

    /// The downloaded update's question, when it may be asked: no line runs and no other card is open (review of 16 December
    /// 2026: it replaced the card the player was reading). Asked once.
    pub(crate) fn restart_due(&mut self) -> bool {
        let due = self.ui.restart_due();
        if due {
            self.ask_restart();
        }
        due
    }

    /// « Restart to update »: the one card of the software update, once it is downloaded. Later removes what came.
    pub(crate) fn ask_restart(&mut self) {
        let ui = &self.ui;
        let version = ui.extras.software.as_ref().map(|software| software.version.clone()).unwrap_or_default();
        let question = ui.strings.f("update_ready_question", &[("version", Arg::S(version))]);
        let choices = vec![
            Choice { label: ui.tr("update_restart"), note: String::new(), primary: true, action: Action::Extra(XAct::UpdateRestart) },
            Choice { label: ui.tr("update_later"), note: String::new(), primary: false, action: Action::Extra(XAct::UpdateLater) },
        ];
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), question, choices, Action::Extra(XAct::UpdateLater))));
    }

    /// The strip's ×: the download it shows stops, and nothing of it is kept.
    pub(crate) fn strip_cancel(&mut self) {
        let Some(item) = self.ui.strip.shown().cloned().filter(|item| item.cancel) else { return };
        match item.tag {
            strip::BASE => {
                self.ui.extras.base_cancelled = true;
                self.request("base_cancel", Json::Obj(Vec::new()), Pending::Ignore);
            }
            // the download's own Cancel (`update_cancel`), never `update_stop`: that one is the window closing, which every
            // base update obeys too
            strip::UPDATE => self.request("update_cancel", Json::Obj(Vec::new()), Pending::Ignore),
            strip::PHONE => self.phone_act(crate::phone_app::PAct::Stop),
            _ => return,
        }
        self.ui.strip.cancelled(item.tag);
    }

    fn base_done(&mut self, then: bool, answer: &Json, error: Option<String>) {
        self.ui.extras.updating = false;
        self.ui.strip.remove(strip::BASE);
        self.ui.set_status("ready", Vec::new());
        if answer.get("cancelled").bool() {
            return; // its ×: the line is in the log
        }
        if let Some(text) = error.or_else(|| answer.get("error").opt_str().map(str::to_string)) {
            self.message(text);
            return;
        }
        self.ui.extras.base = None;
        if then {
            if let Some(software) = self.ui.extras.software.clone() {
                if self.ui.extras.frozen {
                    self.download_update();
                } else {
                    self.offer_software(software);
                }
                return;
            }
        }
        let version = answer.get("version").display();
        let key = if answer.get("current").bool() { "base_current" } else { "base_update_finished" };
        let text = self.ui.strings.f(key, &[("version", Arg::S(version))]);
        self.message(text);
    }

    // --- the build tools ------------------------------------------------------------------------------------------------

    /// Before a new line: the build tools and shared pieces, checked once a session. False when the conversion waits.
    pub(crate) fn tools_before(&mut self, keys: &[String], rows: Rows) -> bool {
        if self.ui.extras.tools_ready {
            return true;
        }
        let extras = &self.ui.extras;
        if self.ui.strip.has(strip::TOOLS) || extras.tools_checking || extras.tools_question.is_some() {
            // the install, the look or its question: these rows convert with the first ones, and the status line says why they wait
            self.tools_wait(keys, rows);
            return false;
        }
        self.ui.extras.tools_checking = true;
        self.ui.set_status("tools_preparing", Vec::new());          // at once: the look may wait for the size of the shared base
        self.x_request("tools_check", Json::Obj(Vec::new()), XPending::ToolsCheck(keys.to_vec(), rows));
        false
    }

    /// Rows asked while the tools are looked at or installed: kept for the end of it.
    fn tools_wait(&mut self, keys: &[String], rows: Rows) {
        for key in keys {
            if !self.ui.extras.tools_waiting.iter().any(|waiting| waiting.0 == *key && waiting.1 == rows) {
                self.ui.extras.tools_waiting.push((key.clone(), rows));
            }
        }
        self.ui.set_status(if self.ui.strip.has(strip::TOOLS) { "tools_waiting" } else { "tools_preparing" }, Vec::new());
    }

    /// The rows of a press, joined by those asked since: rows asked in another way are of no kind any more.
    fn with_waiting(&mut self, mut keys: Vec<String>, mut rows: Rows) -> (Vec<String>, Rows) {
        for (key, asked) in std::mem::take(&mut self.ui.extras.tools_waiting) {
            if asked != rows {
                rows = Rows::Other;
            }
            if !keys.contains(&key) {
                keys.push(key);
            }
        }
        (keys, rows)
    }

    /// The question of a look that ended, when it may be asked: nothing is open over the page and no line runs (as `restart_due`).
    pub(crate) fn tools_question_due(&mut self) -> bool {
        if self.ui.extras.tools_question.is_none() || self.ui.converting || !self.quiet() {
            return false;
        }
        let question = self.ui.extras.tools_question.take();
        if question.as_ref().is_some_and(|card| !card.choices.iter().any(|choice| matches!(choice.action, Action::ToolsInstall(..)))) {
            self.ui.extras.tools_waiting.clear();           // tools the player installs by hand: nothing asked meanwhile starts later by itself
        }
        self.ui.overlay = question.map(Overlay::Dialog);
        self.ui.set_status("ready", Vec::new());            // a press meanwhile said « Preparing… »
        true
    }

    fn tools_checked(&mut self, keys: Vec<String>, rows: Rows, answer: &Json, error: Option<String>) {
        self.ui.extras.tools_checking = false;
        if self.ui.strip.has(strip::TOOLS) {
            self.tools_wait(&keys, rows);               // an install runs already: never a second one
            return;
        }
        let (keys, rows) = self.with_waiting(keys, rows);
        self.ui.set_status("ready", Vec::new());
        if error.is_some() || answer.get("ready").bool() {
            self.ui.extras.tools_ready = true; // the conversion reports its own precise error
            self.convert_rows(keys, true, rows);
            return;
        }
        let ui = &self.ui;
        let missing = answer.get("missing").clone();
        let note = answer.get("note").str().to_string();
        let with_note = |text: String| if note.is_empty() { text } else { format!("{text}\n\n{note}") };
        let message = if missing.obj().iter().all(|(_, value)| value.is_null() || value.arr().is_empty() && !value.bool()) {
            // tools present, shared pieces not built yet: prepared now, behind the progress panel
            format!("{}\n\n{}", with_note(ui.tr("deps_intro")), ui.tr("deps_question"))
        } else {
            // Windows: portable Git and the compiler; Linux: Retro-Anvil, the converter's own build kit (no sudo, no package).
            let text = if answer.get("windows").bool() || missing.get("anvil").bool() {
                let items: Vec<String> = ["git", "compiler", "anvil"].iter().filter(|key| missing.get(key).bool())
                    .map(|key| ui.tr(&format!("tools_item_{key}"))).collect();
                ui.strings.f("tools_intro", &[("items", Arg::S(format!("\n• {}", items.join("\n• "))))])
            } else if !missing.get("packages").arr().is_empty() {
                let packages: Vec<&str> = missing.get("packages").arr().iter().map(Json::str).collect();
                ui.strings.f("tools_intro_linux", &[("count", Arg::N(packages.len() as f64)), ("packages", Arg::S(packages.join(" ")))])
            } else {
                let commands: Vec<&str> = missing.get("commands").arr().iter().map(Json::str).collect();
                let text = ui.strings.f("tools_manual_linux", &[("commands", Arg::S(commands.join(", ")))]);
                self.ui.extras.tools_question = Dialog::notice("Retro-Recomp".into(), text, self.ui.tr("dialog_ok"));
                self.tools_question_due();
                return;
            };
            // the note says what the shared pieces are and how long they take, with the size of what is downloaded: once is enough, and the
            // question keeps its buttons inside the smallest window
            let after = if note.is_empty() { format!("{text}\n\n{}", ui.tr("tools_deps_note")) } else { with_note(text) };
            format!("{after}\n\n{}", ui.tr("tools_question"))
        };
        let choices = vec![
            Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: true, action: Action::ToolsInstall(keys, rows, missing) },
            Choice { label: ui.tr("dialog_no"), note: String::new(), primary: false, action: Action::Extra(XAct::ToolsLater) },
        ];
        self.ui.extras.tools_question = Some(Dialog::new("Retro-Recomp".into(), message, choices, Action::Extra(XAct::ToolsLater)));
        self.tools_question_due();
    }

    pub(crate) fn tools_install(&mut self, keys: Vec<String>, rows: Rows, missing: Json) {
        if self.ui.strip.has(strip::TOOLS) {
            self.tools_wait(&keys, rows);
            return;
        }
        // its line in the toolbar's strip: the window stays in use, the rows convert when it ends
        let text = self.ui.tr("tools_preparing");
        self.ui.strip.set(StripItem { tag: strip::TOOLS, text, share: None, ..StripItem::default() });
        self.ui.set_status("tools_waiting", Vec::new());
        self.x_request("tools_install", obj([("missing", missing)]), XPending::ToolsInstall(keys, rows));
    }

    // --- problem reports ------------------------------------------------------------------------------------------------

    /// A report: about a queue row (`key`), a compiled game (`game`), or of the player's own words. It needs an account.
    pub(crate) fn report(&mut self, key: Option<String>, game: Option<String>) {
        if !self.ui.sending_available {
            return;
        }
        if !self.ui.player.signed {
            self.account_act(crate::account_app::AAct::Sign);
            return;
        }
        let title = match (&key, &game) {
            (Some(key), _) => self.ui.queue.rows.iter().find(|row| row.key == *key).map(|row| row.title.clone()),
            (_, Some(game)) => self.ui.games.list.iter().find(|record| record.key == *game).map(|record| record.title.clone()),
            _ => None,
        };
        let kind = if title.is_some() { "conversion" } else { "manual" };
        let log = title.as_deref().map(|title| self.session_log_for(title)).unwrap_or_default();
        let mut fields = vec![("kind".to_string(), Json::from(kind)), ("log".to_string(), Json::from(log.clone()))];
        if let Some(key) = &key {
            fields.push(("key".into(), key.clone().into()));
        }
        if let Some(game) = &game {
            fields.push(("game".into(), game.clone().into()));
        }
        let mut memo = crate::extras::Memo::focused();
        if let Some((_, text)) = self.ui.extras.report_draft.take_if(|(about, _)| *about == (key.clone(), game.clone())) {
            memo.cursor = text.len();
            memo.text = text;
        }
        let report = Report {
            kind: kind.into(), key, game, log, facts: ReportFacts::default(), preview: None, showing: false,
            memo, sending: false, hits: Default::default(),
        };
        self.ui.extras.panels.push(Panel::Report(report));
        self.x_request("report_preview", Json::Obj(fields), XPending::ReportPreview);
    }

    /// Several failed games chosen: what would leave, before anything does.
    fn reports_count(&mut self, keys: Vec<String>) {
        if !self.ui.player.signed {
            self.account_act(crate::account_app::AAct::Sign);
            return;
        }
        let asked = Json::Arr(keys.iter().map(|key| key.clone().into()).collect());
        self.x_request("reports_send", obj([("keys", asked)]), XPending::ReportsCount(keys));
    }

    fn reports_ask(&mut self, keys: Vec<String>, answer: &Json, error: Option<String>) {
        if let Some(error) = error {
            self.message(error);
            return;
        }
        let ui = &self.ui;
        let count = |key: &str| answer.get(key).num();
        let mut lines = vec![if count("send") > 0.0 { ui.strings.f("reports_confirm", &[("count", Arg::N(count("send")))]) } else { ui.tr("reports_none") }];
        for (key, words) in [("known", "reports_known"), ("unsupported", "reports_unsupported")] {
            if count(key) > 0.0 {
                lines.push(ui.strings.f(words, &[("count", Arg::N(count(key)))]));
            }
        }
        let text = lines.join("\n\n");
        if count("send") == 0.0 {
            self.message(text);
            return;
        }
        let choices = vec![
            Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: false, action: Action::None },
            Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: true, action: Action::Extra(XAct::ReportRowsSend(keys)) },
        ];
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), text, choices, Action::None)));
    }

    fn reports_send(&mut self, keys: Vec<String>) {
        let logs: Vec<(String, Json)> = keys.iter().filter_map(|key| {
            let title = self.ui.queue.rows.iter().find(|row| row.key == *key)?.title.clone();
            Some((key.clone(), self.session_log_for(&title).into()))
        }).collect();
        let asked = Json::Arr(keys.into_iter().map(Json::from).collect());
        self.x_request("reports_send", obj([("keys", asked), ("logs", Json::Obj(logs)), ("confirmed", true.into())]), XPending::ReportsSent);
    }

    /// The log lines of this session that name the game, else the last hundred.
    fn session_log_for(&self, title: &str) -> String {
        let lines = &self.ui.log.lines;
        let naming: Vec<&str> = lines.iter().map(String::as_str).filter(|line| line.contains(title)).collect();
        if naming.is_empty() {
            lines.iter().skip(lines.len().saturating_sub(100)).map(String::as_str).collect::<Vec<_>>().join("\n")
        } else {
            naming.join("\n")
        }
    }

    fn report_preview(&mut self, answer: &Json, error: Option<String>) {
        if let Some(error) = error {
            if let Some(Panel::Report(_)) = self.ui.extras.panels.last() {
                self.ui.extras.panels.pop();
            }
            self.message(error);
            return;
        }
        if let Some(Panel::Report(report)) = self.ui.extras.panels.last_mut() {
            report.facts = ReportFacts {
                title: answer.get("title").str().to_string(), console: answer.get("console").str().to_string(),
                error: answer.get("game_error").str().to_string(), log_kib: answer.get("log_kib").num(), has_log: answer.get("has_log").bool(),
                details: answer.get("details").num() as usize, required: answer.get("required").bool(),
            };
            let preview = answer.get("preview").str();
            report.preview = (!preview.is_empty()).then(|| TextView::new(preview.to_string(), true));
        }
    }

    fn report_send(&mut self) {
        let Some(Panel::Report(report)) = self.ui.extras.panels.last_mut() else { return };
        if !report.can_send() {
            return;
        }
        report.sending = true;
        let mut fields = vec![("message".to_string(), Json::from(report.memo.text.trim().to_string())),
                              ("kind".to_string(), Json::from(report.kind.clone())), ("log".to_string(), Json::from(report.log.clone()))];
        if let Some(key) = &report.key {
            fields.push(("key".into(), key.clone().into()));
        }
        if let Some(game) = &report.game {
            fields.push(("game".into(), game.clone().into()));
        }
        self.x_request("report_send", Json::Obj(fields), XPending::ReportSend);
    }

    // --- time estimates -------------------------------------------------------------------------------------------------

    /// The queue's estimate, asked again when its games changed (or `again`: what a first conversion needs changed).
    pub(crate) fn ask_estimate(&mut self, again: bool) {
        // what is left to convert: the estimate is the time that remains
        let keys: Vec<String> = self.ui.queue.rows.iter().filter(|row| matches!(row.status.as_str(), "waiting" | "converting" | "stopped"))
            .map(|row| row.key.clone()).collect();
        self.ui.extras.estimate_asked = Some(std::time::Instant::now());
        if !again && keys == self.ui.extras.estimate_keys {
            return;
        }
        self.ui.extras.estimate_keys = keys.clone();
        if keys.is_empty() {
            self.ui.extras.estimate.clear();
            (self.ui.extras.times.low, self.ui.extras.times.high) = (0.0, 0.0);
            return;
        }
        self.x_request("estimate", obj([("keys", keys.clone().into())]), XPending::Estimate(keys));
    }

    // --- ROM patches ----------------------------------------------------------------------------------------------------

    /// The row menu's patch entries, from what row_info says of the row.
    pub(crate) fn patch_items(&self, info: &Json, free: bool) -> Vec<Item> {
        let patch = info.get("patch");
        let offered = free && patch.get("offered").bool();
        let ui = &self.ui;
        let mut items = vec![Item::Command { label: ui.tr("apply_patch"), enabled: offered, action: Action::Extra(XAct::Patch(None, false)) }];
        if offered {
            for other in patch.get("others").arr() {
                let label = ui.strings.f("apply_patch_as", &[("machine", Arg::S(other.at(1).str().to_string()))]);
                items.push(Item::Command { label, enabled: true, action: Action::Extra(XAct::Patch(Some(other.at(0).str().to_string()), false)) });
            }
            if patch.get("on_file").bool() {
                items.push(Item::Command { label: ui.tr("apply_patch_on_file"), enabled: true, action: Action::Extra(XAct::Patch(None, true)) });
            }
        }
        items
    }

    /// The patch's files, chosen in the picker (several for a game on several disks).
    fn patch_pick(&mut self, system: Option<String>, on_file: bool) {
        let keys = self.ui.queue.selected_keys();
        let [key] = &keys[..] else { return };
        let Some(row) = self.ui.queue.rows.iter().find(|row| row.key == *key) else { return };
        let folder = std::path::Path::new(&row.path).parent().map(|folder| folder.to_string_lossy().into_owned()).unwrap_or_default();
        let patterns: Vec<String> = [".ips", ".ups", ".bps", ".ppf", ".xdelta", ".vcdiff", ".delta", ".xd", ".xd3", ".patch"]
            .iter().map(|suffix| format!("*{suffix}")).collect();
        self.ui.extras.patch = Some((key.clone(), system, on_file, Vec::new()));
        let ui = &self.ui;
        let words = PickerWords {
            title: ui.tr("pick_patch"), choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"), all_files: ui.tr("picker_all_files"),
            rom_files: patterns.join(" "),
        };
        let start = if std::path::Path::new(&folder).is_dir() { folder } else { self.home_dir.clone() };
        self.ui.picker_for = Some("patch".into());
        self.show_picker(Picker::new(false, words, start.clone(), patterns), start);
    }

    /// A file picker opened by this file answered: true when it was one of its own.
    pub(crate) fn extras_picked(&mut self, key: &str, paths: Vec<String>) -> bool {
        match key {
            "patch" => {
                let Some((row, system, on_file, _)) = self.ui.extras.patch.take() else { return true };
                if paths.is_empty() {
                    return true;
                }
                let first = paths[0].clone();
                self.ui.extras.patch = Some((row.clone(), system.clone(), on_file, paths));
                if system.is_some() {
                    self.patch_apply(system);
                } else {
                    self.x_request("patch_suggest", obj([("key", row.into()), ("patch", first.into())]), XPending::PatchSuggest);
                }
                true
            }
            "rom_root" => {
                self.roms_root_picked(paths);
                true
            }
            "setup_roms" | "setup_bios" => {
                self.setup_picked(key, paths);
                true
            }
            "firmware_search" => {
                if let Some(folder) = paths.into_iter().next() {
                    self.firmware_search(folder);
                }
                true
            }
            _ => false,
        }
    }

    /// A patch that says it makes the game another machine's (« GG2SMS »): the player confirms.
    fn patch_suggested(&mut self, answer: &Json) {
        let Some(system) = answer.get("system").opt_str().map(str::to_string) else {
            self.patch_apply(None);
            return;
        };
        let ui = &self.ui;
        let question = ui.strings.f("patch_other_machine", &[("machine", Arg::S(answer.get("machine").str().to_string())),
                                                              ("original", Arg::S(answer.get("original").str().to_string()))]);
        let choices = vec![
            Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: true, action: Action::Extra(XAct::PatchAs(Some(system))) },
            Choice { label: ui.tr("dialog_no"), note: String::new(), primary: false, action: Action::Extra(XAct::PatchAs(None)) },
        ];
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), question, choices, Action::Extra(XAct::PatchAs(None)))));
    }

    fn patch_apply(&mut self, system: Option<String>) {
        let Some((key, chosen, on_file, paths)) = self.ui.extras.patch.take() else { return };
        if paths.is_empty() {
            return;
        }
        let system = system.or(chosen);
        let fields = obj([("key", key.into()), ("patches", paths.into()), ("system", system.map_or(Json::Null, Json::from)),
                          ("on_file", on_file.into())]);
        self.x_request("patch_apply", fields, XPending::PatchApply);
    }

    // --- the firmware search of a folder --------------------------------------------------------------------------------

    /// Options › « Find firmware in a folder… »: the folder, chosen in the picker.
    pub(crate) fn firmware_pick(&mut self) {
        let ui = &self.ui;
        let words = PickerWords {
            title: ui.tr("firmware_search_choose"), choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"),
            all_files: ui.tr("picker_all_files"), rom_files: ui.tr("picker_all_files"),
        };
        let start = self.home_dir.clone();
        self.ui.picker_for = Some("firmware_search".into());
        self.show_picker(Picker::new(true, words, start.clone(), Vec::new()), start);
    }

    fn firmware_search(&mut self, folder: String) {
        let ui = &self.ui;
        let mut progress = Progress::new(ui.tr("firmware_search_title"), ui.strings.f("firmware_search_progress", &[("files", Arg::N(0.0))]));
        progress.cancel = Some(ui.tr("knowledge_cancel"));
        self.ui.extras.panels.push(Panel::Progress(progress));
        let current: Vec<(String, Json)> = self.ui.options.path_values().into_iter().map(|(name, value)| (name, Json::from(value))).collect();
        self.x_request("firmware_search", obj([("folder", folder.into()), ("current", Json::Obj(current))]), XPending::FirmwareSearch);
    }

    fn firmware_found(&mut self, answer: &Json, error: Option<String>) {
        if let Some(Panel::Progress(_)) = self.ui.extras.panels.last() {
            self.ui.extras.panels.pop();
        } else {
            return; // cancelled meanwhile
        }
        if let Some(error) = error {
            self.message(error);
            return;
        }
        if answer.get("cancelled").bool() {
            return;
        }
        let ui = &self.ui;
        let lines = answer.get("lines").arr();
        let summary = answer.get("summary").str().to_string();
        if lines.is_empty() {
            let text = format!("{}\n\n{summary}", ui.tr("firmware_search_none"));
            self.message(text);
            return;
        }
        let (mut sheet, options) = firmware_sheet(ui, lines, &summary);
        sheet.after = summary.lines().map(|line| (line.to_string(), Tone::Muted)).collect();
        self.ui.extras.firmware = options;
        self.ui.overlay = Some(Overlay::Sheet(sheet));
    }

    /// « Fetch the BIOS »: the converter copies the ticked firmware (and the ones already set) into its BIOS folder and answers with
    /// the fields to point at the copies.
    pub(crate) fn firmware_fetch(&mut self, ticks: &[bool]) {
        let options = std::mem::take(&mut self.ui.extras.firmware);
        // one row per sheet row; the headings have no option
        let ticked: Vec<(String, Json)> = options.iter().enumerate().filter(|(_, option)| !option.is_empty())
            .map(|(index, option)| (option.clone(), Json::Bool(ticks.get(index).copied().unwrap_or(false)))).collect();
        self.x_request("firmware_fetch", obj([("ticked", Json::Obj(ticked))]), XPending::FirmwareFetch);
    }
}

/// The firmware dialog (« Firmwares trouvés »): the rows of the converter's answer, grouped as the machine picker is (family, maker,
/// machine), each firmware with its state and file name; the ticks say what to use, « Fetch the BIOS » copies the ticked ones and
/// those already set. Gives the sheet and, for each row, the option it stands for ('' for a heading).
pub(crate) fn firmware_sheet(ui: &Ui, lines: &[Json], summary: &str) -> (Sheet, Vec<String>) {
    use crate::sheet::level;
    let mut rows = Vec::new();
    let mut levels = Vec::new();
    let mut options = Vec::new();
    for line in lines {
        let kind = match line.get("kind").str() {
            "family" => level::FAMILY,
            "maker" => level::MAKER,
            "machine" => level::MACHINE,
            _ => match line.get("state").str() {
                "found" => level::FOUND,
                "set" => level::SET,
                "optional" => level::OPTIONAL,
                _ => level::MISSING,
            },
        };
        if kind < level::FOUND {
            rows.push(SheetRow { cells: vec![line.get("text").str().to_string()], tick: None, indent: false });
            options.push(String::new());
        } else {
            let name = line.get("name").str();
            let what = if name.is_empty() { line.get("what").str().to_string() } else { format!("{}  ·  {name}", line.get("what").str()) };
            let tick = (kind == level::FOUND).then(|| line.get("ticked").bool());
            rows.push(SheetRow { cells: vec![what, line.get("status").str().to_string()], tick, indent: line.get("grouped").bool() });
            options.push(line.get("option").str().to_string());
        }
        levels.push(kind);
    }
    let buttons = vec![
        Choice { label: ui.tr("firmware_fetch"), note: String::new(), primary: true, action: Action::Extra(XAct::FirmwareFetch) },
        Choice { label: ui.tr("knowledge_cancel"), note: String::new(), primary: false, action: Action::None },
    ];
    let mut sheet = Sheet::new(ui.tr("firmware_search_title"), ui.tr("firmware_search_note"), rows, buttons, Action::None);
    sheet.levels = levels;
    sheet.most = 12;
    sheet.after = summary.lines().map(|line| (line.to_string(), Tone::Muted)).collect();
    (sheet, options)
}

/// The veil a panel puts over the window under it.
pub(crate) fn dim(p: &mut Paint, size: (i32, i32)) {
    p.veil(size, 110);
}

fn panel_period(top: Option<&Panel>, seen: bool) -> Option<u64> {
    match top {
        Some(Panel::Credits(_)) if seen => Some(crate::credits::FRAME_MS),
        Some(Panel::Progress(progress)) if seen && progress.share.is_none() => Some(40),
        Some(Panel::Roms(roms)) if seen => roms.moving(),
        Some(Panel::Setup(setup)) if seen => setup.moving(),
        _ => None,
    }
}

#[cfg(test)]
mod frame_tests {
    use super::*;

    #[test]
    fn the_credits_move_only_while_they_are_seen() {
        let credits = Panel::Credits(Box::new(Credits::new("full")));
        assert_eq!(panel_period(Some(&credits), true), Some(crate::credits::FRAME_MS));
        assert_eq!(panel_period(Some(&credits), false), None);
        assert_eq!(panel_period(None, true), None);
    }
}

#[cfg(test)]
mod update_choices_tests {
    use super::*;

    /// The update's choices drawn at the least window size in `language`: the card, each choice's words and button.
    fn drawn(language: &str, software: bool) -> (crate::gfx::Rect, Vec<(String, crate::gfx::Rect, i32)>) {
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = crate::text::Text::load(&assets, language == "zh").unwrap();
        let mut ui = Ui::new();
        ui.strings = crate::i18n::Strings::of_repository(language);
        if software {
            ui.extras.software = Some(Software { version: "1.15.3".into(), size: 60.0 * 1e6, notes: "1.15.3\n- Fixes.".into(), page: String::new() });
        }
        ui.extras.base = Some("39".into());
        let mut dialog = update_choices(&ui);
        let (width, height) = (1060, 530);
        let mut pixels = vec![0u32; (width * height) as usize];
        let mut canvas = crate::gfx::Canvas::new(&mut pixels, width, height);
        let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut Default::default(), pal: crate::theme::Palette::named(""),
                                s: crate::paint::Scale(1.0) };
        dialog.paint(&mut paint, (width, height));
        let body = paint.ui(9.0);
        let (frame, rects) = dialog.drawn();
        let found = dialog.choices.iter().zip(rects).map(|(choice, rect)| (choice.label.clone(), *rect, paint.text.width(&choice.label, body))).collect();
        (frame, found)
    }

    /// Arthur, 17 December 2026: the update's choices in two columns, the updates stacked on the left at one width, the notes on
    /// top and Later at the bottom on the right at one width, both columns lined up top and bottom; inside the card, every word
    /// held, in every interface language at the least window size; with only the base offered, its one update and Later.
    #[test]
    fn the_update_choices_stand_in_two_aligned_columns_in_every_language() {
        for language in ["en", "fr", "de", "es", "it", "ja", "ru", "zh"] {
            let (frame, buttons) = drawn(language, true);
            assert_eq!(buttons.len(), 5, "{language}: Both, base, software, notes, Later");
            for (words, rect, needs) in &buttons {
                assert!(rect.x > frame.x && rect.right() < frame.right() && rect.y > frame.y && rect.bottom() < frame.bottom(),
                        "{language}: « {words} » leaves the card ({rect:?} in {frame:?})");
                assert!(*needs <= rect.w, "{language}: « {words} » is wider than its button");
            }
            let (left, right) = (&buttons[..3], &buttons[3..]);
            assert!(left.iter().all(|(_, rect, _)| rect.x == left[0].1.x && rect.w == left[0].1.w), "{language}: the updates, one column");
            assert!(left.windows(2).all(|pair| pair[1].1.y > pair[0].1.bottom()), "{language}: stacked");
            assert!(right.iter().all(|(_, rect, _)| rect.right() == right[0].1.right() && rect.w == right[0].1.w), "{language}: the right column");
            assert_eq!(right[0].1.y, left[0].1.y, "{language}: the notes on the top row");
            assert_eq!(right[1].1.bottom(), left[2].1.bottom(), "{language}: Later on the bottom row");
            assert_eq!(left[0].1.x - frame.x, frame.right() - right[0].1.right(), "{language}: equal margins");
            assert!(left[0].1.right() < right[0].1.x, "{language}: the columns apart");
            let (frame, buttons) = drawn(language, false);
            assert_eq!(buttons.len(), 2, "{language}: the base alone, and Later");
            assert_eq!(buttons[0].1.y, buttons[1].1.y, "{language}: on one row");
            assert!(buttons.iter().all(|(_, rect, needs)| rect.x > frame.x && rect.right() < frame.right() && *needs <= rect.w));
        }
    }
}
