//! What the first start's panels ask of the window and of the converter (first_start.rs draws them, retrorecomp/ui_bridge_setup.py answers).
//! Each choice applies and is kept at once. While they show, what would open by itself waits behind (`setup_first`) and comes when they end;
//! the queue, a restored batch and dropped files go on under them.

use crate::app::{Action, App, Pending, Ui};
use crate::extras_app::{Panel, XPending};
use crate::first_start::{SAct, Search, Setup, BIOS, LANGUAGE, ROMS};
use crate::form::{Edit, Editing};
use crate::json::{obj, Json};
use crate::overlay::{Overlay, Picker, PickerWords};
use crate::phone_app::PAct;
use crate::theme::{hex, Palette, WindowStyle, CUSTOM};
use winit::keyboard::Key;

/// The panels, when they are on top.
pub(crate) fn shown(ui: &Ui) -> Option<&Setup> {
    match ui.extras.panels.last() {
        Some(Panel::Setup(setup)) => Some(setup),
        _ => None,
    }
}

/// Whether a card waits behind the panels. Not a picker they opened, nor the window's closing question, nor a player's call.
fn waits(overlay: &Overlay) -> bool {
    match overlay {
        Overlay::Picker(_) => false,
        Overlay::Dialog(dialog) => !dialog.choices.iter().any(|choice| matches!(choice.action, Action::Mp(_) | Action::CloseNow | Action::CloseWait)),
        _ => true,
    }
}

impl App {
    pub(crate) fn setup(&mut self) -> Option<&mut Setup> {
        match self.ui.extras.panels.last_mut() {
            Some(Panel::Setup(setup)) => Some(setup),
            _ => None,
        }
    }

    /// The hello says they are due: `updated`, the version of a player who had an earlier one, '' for a new player.
    pub(crate) fn setup_at_start(&mut self, hello: &Json) {
        let due = hello.get("setup");
        if due.is_null() || self.ui.extras.panels.iter().any(|panel| matches!(panel, Panel::Setup(_))) {
            return;
        }
        let updated = Some(due.get("updated").str().to_string()).filter(|version| !version.is_empty());
        self.setup_open(updated, false);
    }

    pub(crate) fn setup_open(&mut self, updated: Option<String>, again: bool) {
        self.ui.tooltip = None;
        self.ui.extras.panels.push(Panel::Setup(Box::new(Setup::new(updated, again, crate::theme::CUSTOM_START, self.ui.phone.app.clone()))));
        self.x_request("setup", Json::Obj(Vec::new()), XPending::Setup);
        self.setup_roms(None);
        self.x_request("setup_bios", Json::Obj(Vec::new()), XPending::SetupBios);
        self.phone_app_look();
    }

    /// What opened by itself since the last event waits behind the panels.
    pub(crate) fn setup_first(&mut self) {
        if shown(&self.ui).is_some() && self.ui.overlay.as_ref().is_some_and(waits) {
            self.ui.extras.setup_waiting.extend(self.ui.overlay.take());
        }
    }

    /// The panels are over: what waited comes, one card at a time, then the files dropped on them. And the panels asked for in Options, once it
    /// is saved and closed.
    pub(crate) fn setup_due(&mut self) -> bool {
        if self.ui.extras.setup_again && !self.ui.options_open && self.quiet() {
            self.ui.extras.setup_again = false;
            self.setup_open(None, true);
            return true;
        }
        if !self.quiet() {
            return false;
        }
        if !self.ui.extras.setup_waiting.is_empty() {
            self.ui.overlay = Some(self.ui.extras.setup_waiting.remove(0));
            return true;
        }
        let dropped = std::mem::take(&mut self.ui.extras.setup_dropped);
        if !dropped.is_empty() {
            self.ui.games.open &= self.ui.options_open;         // the queue is shown, as for a drop on Compiled Games
            self.scan(dropped, false);
        }
        false
    }

    /// Closed: at once with `ended`, else to come back at the next start, on the first panel.
    pub(crate) fn setup_close(&mut self, ended: Option<bool>) {
        let searching = self.setup().is_some_and(|setup| matches!(setup.bios.search, Search::Running(_)));
        self.ui.extras.panels.retain(|panel| !matches!(panel, Panel::Setup(_)));
        self.ui.tooltip = None;
        if searching {
            self.request("firmware_cancel", Json::Obj(Vec::new()), Pending::Ignore);
        }
        if let Some(keep) = ended {
            self.x_request("setup_end", obj([("keep", keep.into())]), XPending::SetupEnd);
        }
    }

    pub(crate) fn setup_act(&mut self, act: SAct) {
        let by_pad = self.ui.wall.other.by_pad;
        self.ui.tooltip = None;
        let Some(setup) = self.setup() else { return };
        let step = setup.step;
        match act {
            // told from the last one asked for: its words may not be there yet
            SAct::Language(at) => {
                let now = setup.asked.clone().unwrap_or_else(|| self.ui.language.clone());
                if let Some((code, _)) = self.ui.languages.get(at).cloned().filter(|(code, _)| *code != now) {
                    if let Some(setup) = self.setup() {
                        setup.asked = Some(code.clone());
                    }
                    self.request("strings", obj([("language", code.clone().into())]), Pending::Strings(code));
                }
            }
            SAct::Theme(at) => {
                if let Some(name) = crate::theme::names().nth(at) {
                    self.setup_theme(name);
                }
            }
            SAct::Own => self.setup_theme(CUSTOM),
            // as a theme: at once, and kept
            SAct::Style(at) => {
                if let Some(style) = WindowStyle::ALL.get(at).copied() {
                    self.show_style(style);
                    self.request("preferences", obj([("values", obj([("window_style", style.name().into())]))]), Pending::Ignore);
                }
            }
            SAct::Field(at) => {
                setup.focus = None;
                if setup.editing.as_ref().is_none_or(|(typing, _)| *typing != at) {
                    let text = setup.colours[at].clone();
                    setup.editing = Some((at, Editing::new(String::new(), &text)));
                }
            }
            // the system's dialog, which a gamepad cannot close
            SAct::Colour(_) if by_pad => {}
            SAct::Colour(at) => {
                let colour = setup.colours[at].clone();
                let title = self.ui.tr(if at == 0 { "theme_background" } else { "theme_accent" });
                let fields = obj([("colour", colour.into()), ("title", title.into()), ("owner", Json::Num(self.owner_handle()))]);
                self.x_request("native_colour", fields, XPending::SetupColour(at));
            }
            SAct::RomFolder => {
                let start = setup.roms.as_ref().filter(|folder| folder.answered).map(|folder| folder.path.clone());
                self.setup_pick("setup_roms", "roms_root", start);
            }
            SAct::BiosFolder => {
                let start = setup.bios.folder.as_ref().map(|(path, _)| path.clone());
                self.setup_pick("setup_bios", "firmware_search_choose", start);
            }
            SAct::BiosSearch => {
                let folder = setup.bios.folder.as_ref().map(|(path, _)| path.clone());
                self.setup_search(folder);
            }
            SAct::BiosStop => {
                setup.bios.search = Search::Before;
                self.ui.extras.setup_search += 1;
                self.request("firmware_cancel", Json::Obj(Vec::new()), Pending::Ignore);
            }
            SAct::BiosCopy => {
                setup.bios.search = Search::Copying;
                self.x_request("setup_copy", Json::Obj(Vec::new()), XPending::SetupCopy);
            }
            SAct::PhoneGet => self.phone_act(PAct::AppGet),
            SAct::PhoneStop => self.phone_act(PAct::AppStop),
            SAct::PhoneShow => self.phone_act(PAct::AppShow),
            SAct::Back => setup.go(step.saturating_sub(1)),
            // nothing is set by a skip: what was there stays
            SAct::Skip => setup.go(step + 1),
            SAct::Next if step + 1 < setup.steps().len() => {
                setup.go(step + 1);
                if step == LANGUAGE {
                    self.setup_language_kept();
                }
            }
            SAct::SkipAll => {
                self.setup_language_kept();
                self.setup_close(Some(false));
            }
            SAct::Next => self.setup_close(Some(false)),
            SAct::Keep => self.setup_close(Some(true)),
        }
    }

    /// The language the window opened in, or the one just chosen, is the player's from now on, for the command line and the games too.
    fn setup_language_kept(&mut self) {
        let language = self.setup().and_then(|setup| setup.asked.clone()).unwrap_or_else(|| self.ui.language.clone());
        self.request("preferences", obj([("values", obj([("language", language.into())]))]), Pending::Ignore);
    }

    fn setup_pick(&mut self, purpose: &str, title: &str, start: Option<String>) {
        let ui = &self.ui;
        let words = PickerWords { title: ui.tr(title), choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"), all_files: ui.tr("picker_all_files"),
                                  rom_files: ui.tr("picker_all_files") };
        let start = start.unwrap_or_else(|| self.home_dir.clone());
        self.ui.picker_for = Some(purpose.into());
        let picker = Picker::new(true, words, start.clone(), Vec::new());
        // the rule of « Other » (other.rs): a gamepad can neither answer nor close the system's dialog
        if self.ui.wall.other.by_pad {
            self.builtin_picker(picker, start);
        } else {
            self.show_picker(picker, start);
        }
    }

    /// A folder chosen for one of the panels.
    pub(crate) fn setup_picked(&mut self, purpose: &str, paths: Vec<String>) {
        let Some(folder) = paths.into_iter().next() else { return };
        if purpose == "setup_roms" {
            self.setup_root(folder);
        } else {
            // not under a copy: the folder it copies from stays the one shown
            match self.setup() {
                Some(setup) if setup.bios.search != Search::Copying => setup.bios.folder = Some((folder.clone(), false)),
                _ => return,
            }
            self.setup_search(Some(folder));
        }
    }

    fn setup_root(&mut self, folder: String) {
        let Some(setup) = self.setup() else { return };
        setup.looking = Some(folder.clone());
        self.setup_roms(Some(folder));
    }

    /// The ROM folder kept, `root` first when there is one. Numbered: only the last one's answer is shown, and only the last one writes.
    fn setup_roms(&mut self, root: Option<String>) {
        self.ui.extras.setup_roms += 1;
        let number = self.ui.extras.setup_roms;
        let mut fields = vec![("number".to_string(), Json::Num(f64::from(number)))];
        fields.extend(root.map(|root| ("root".to_string(), root.into())));
        self.x_request("setup_roms", Json::Obj(fields), XPending::SetupRoms(number));
    }

    /// What is dropped while the panels show: a folder is the ROM folder on its panel, the folder to search on the BIOS panel, where a file
    /// stands for its own folder. Nothing joins the list: other files wait, and join it once the panels are over. What is not taken is said.
    pub(crate) fn setup_drop(&mut self, paths: &[String]) -> bool {
        let Some(step) = self.setup().map(|setup| setup.step) else { return false };
        let (mut folders, mut files): (Vec<String>, Vec<String>) = paths.iter().cloned().partition(|path| std::path::Path::new(path).is_dir());
        if (step, folders.len()) == (BIOS, 0) {
            folders.extend(files.first().and_then(|file| std::path::Path::new(file).parent()).map(|place| place.to_string_lossy().into_owned()));
            files.clear();
        }
        let copying = self.setup().is_some_and(|setup| setup.bios.search == Search::Copying);
        let mut note = (!files.is_empty()).then_some("setup_drop_later");
        self.ui.extras.setup_dropped.extend(files);
        match (step, folders.as_slice()) {
            (_, []) => {}
            (ROMS | BIOS, [_, _, ..]) => note = Some("setup_drop_one"),
            (ROMS, [root]) => self.setup_root(root.clone()),
            (BIOS, _) if copying => note = Some("setup_drop_busy"),
            (BIOS, [place]) => self.setup_picked("setup_bios", vec![place.clone()]),
            _ => note = Some("setup_drop_step"),
        }
        if let Some(setup) = self.setup() {
            setup.note = note;
        }
        true
    }

    fn setup_search(&mut self, folder: Option<String>) {
        let (Some(folder), Some(setup)) = (folder, self.setup()) else { return };
        let running = matches!(setup.bios.search, Search::Running(_));
        setup.bios.search = Search::Running(0);
        if running {
            self.request("firmware_cancel", Json::Obj(Vec::new()), Pending::Ignore);
        }
        self.ui.extras.setup_search += 1;
        let asked = self.ui.extras.setup_search;
        self.x_request("setup_search", obj([("folder", folder.into())]), XPending::SetupSearch(asked));
    }

    /// A theme chosen: the window takes it at once, and it is kept. One chosen by hand ends the random ones.
    fn setup_theme(&mut self, name: &str) {
        let custom = self.setup().and_then(|setup| setup.custom());
        self.take_colours(Palette::of(name, custom));
        self.ui.theme = name.to_string();
        let mut values = vec![("theme".to_string(), Json::from(name)), ("theme_random".to_string(), false.into())];
        if let (CUSTOM, Some((background, accent))) = (name, custom) {
            values.push(("theme_custom".into(), vec![hex(background), hex(accent)].into()));
        }
        self.request("preferences", obj([("values", Json::Obj(values))]), Pending::Ignore);
    }

    fn setup_colour_changed(&mut self) {
        if self.setup().is_some_and(|setup| setup.custom().is_some()) {
            self.setup_theme(CUSTOM);
        }
    }

    pub(crate) fn setup_paste(&mut self, pasted: &str) {
        if let Some((at, mut editing)) = self.setup().and_then(|setup| setup.editing.take()) {
            if let Some(setup) = self.setup() {
                editing.insert(&mut setup.colours[at], pasted.trim());
                setup.editing = Some((at, editing));
            }
            self.setup_colour_changed();
        }
    }

    pub(crate) fn setup_key(&mut self, key: &Key, typed: Option<&str>, repeat: bool) {
        if repeat && self.setup().is_some_and(|setup| !setup.takes_repeat(key)) {
            return;
        }
        let (control, shift) = (self.mods.control_key() || self.mods.super_key(), self.mods.shift_key());
        let (language, theme, style) = (self.ui.language.clone(), self.ui.theme.clone(), self.ui.style);
        let languages = std::mem::take(&mut self.ui.languages);
        let asked = self.setup().map(|setup| setup.key(key, typed, control, shift, (&language, &theme, style), &languages));
        self.ui.languages = languages;
        match asked {
            Some(Ok(Some(act))) => self.extra_act(act),
            Some(Err(Edit::Changed)) => self.setup_colour_changed(),
            Some(Err(Edit::Paste)) => self.x_request("clipboard_get", Json::Obj(Vec::new()), XPending::SetupPaste),
            Some(Err(Edit::Copy(chosen))) => self.request("clipboard_set", obj([("text", chosen.into())]), Pending::Ignore),
            _ => {}
        }
    }

    pub(crate) fn setup_answer(&mut self, pending: XPending, answer: &Json, error: Option<String>) {
        if let XPending::SetupEnd = pending {
            // « Keep my settings »: the window shows again what the settings were
            if !answer.get("strings").obj().is_empty() {
                let code = answer.get("language").str().to_string();
                self.setup_language(code, answer);
            }
            if !answer.get("theme").is_null() {
                self.ui.theme.clear();
                self.start_theme(answer, true);
            }
            if let Some(style) = answer.get("window_style").opt_str() {
                self.show_style(WindowStyle::read(style));
            }
            return;
        }
        let (asked, last) = (self.ui.extras.setup_search, self.ui.extras.setup_roms);
        let Some(setup) = self.setup() else { return };
        match pending {
            XPending::Setup => {
                setup.pc = answer.get("language").str().to_string();
                if let Some((background, accent)) = crate::theme::custom_pair(answer.get("theme_custom")) {
                    setup.colours = [hex(background), hex(accent)];
                }
            }
            // about a folder that another one replaced since
            XPending::SetupRoms(number) if number != last || answer.get("late").bool() => {}
            XPending::SetupRoms(_) if error.is_some() => setup.roms_silent(),
            XPending::SetupRoms(_) => setup.take_roms(answer),
            XPending::SetupBios => setup.take_machines(answer),
            // one that was stopped since says nothing any more
            XPending::SetupSearch(number) if number != asked => {}
            XPending::SetupSearch(_) if error.is_some() => setup.bios.search = Search::Failed { copy: false },
            XPending::SetupSearch(_) if answer.get("cancelled").bool() => setup.bios.search = Search::Before,
            XPending::SetupSearch(_) => {
                setup.take_machines(answer);
                let count = |name: &str| answer.get(name).num() as usize;
                setup.bios.search = Search::Done { found: count("found"), already: count("already"), choose: count("choose"), limited: count("limited") };
            }
            XPending::SetupCopy if error.is_some() => setup.bios.search = Search::Failed { copy: true },
            XPending::SetupCopy => {
                setup.take_machines(answer);
                setup.bios.search = Search::Copied { copied: answer.get("copied").num() as usize, failed: answer.get("failed").num() as usize };
            }
            XPending::SetupColour(_) if error.is_some() || !answer.get("available").bool() => setup.no_chooser = true,
            XPending::SetupColour(at) => {
                if let Some(colour) = crate::theme::parse_colour(answer.get("colour").str()) {
                    setup.colours[at] = hex(colour);
                    self.setup_colour_changed();
                }
            }
            XPending::SetupPaste => self.setup_paste(answer.get("text").str()),
            _ => {}
        }
    }

    /// How many files the search looked at so far.
    pub(crate) fn setup_progress(&mut self, files: u64) {
        if let Some(Search::Running(seen)) = self.setup().map(|setup| &mut setup.bios.search) {
            *seen = files;
        }
    }

    /// The gamepad on the panels: its directions are the arrows, A is Enter, B is Back. B never closes them.
    pub(crate) fn setup_pad(&mut self, button: &str, dx: i32, dy: i32) {
        use winit::keyboard::NamedKey;
        let key = match button {
            "move" if dx < 0 => NamedKey::ArrowLeft,
            "move" if dx > 0 => NamedKey::ArrowRight,
            "move" if dy < 0 => NamedKey::ArrowUp,
            "move" => NamedKey::ArrowDown,
            "a" => NamedKey::Enter,
            "b" => NamedKey::BrowserBack,
            _ => return,
        };
        self.ui.wall.pad_keys.push(key);
    }

    pub(crate) fn setup_escape(&mut self) -> bool {
        if shown(&self.ui).is_none() {
            return false;
        }
        self.setup_close(None);
        true
    }
}
