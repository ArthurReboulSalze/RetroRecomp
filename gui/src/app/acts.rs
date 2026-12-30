//! What a button, a menu entry or a dialog asks for, done: the scans, the conversions, the queue's menu.

use super::*;

impl App {
    pub(crate) fn act(&mut self, action: Action, event_loop: &ActiveEventLoop) {
        match action {
            Action::None => {}
            Action::Btn(btn) => {
                if !self.ui.enabled(btn) {
                    return;
                }
                // another button pressed while the bar is on its way to the front-end's tile: the front-end is given up
                if btn != Btn::FrontEnd {
                    self.ui.band_motion.lead(None, Instant::now());
                }
                match btn {
                    Btn::AddRoms => self.open_picker(false),
                    Btn::AddFolder => self.open_picker(true),
                    Btn::Clear => self.act(Action::Clear, event_loop),
                    Btn::RomFolders => self.roms_open(),
                    Btn::OpenFolder => self.request("open", obj([("what", "output".into())]), Pending::Ignore),
                    Btn::Discord => crate::local::open_page(crate::extras::DISCORD_URL),
                    Btn::ConvertAll => {
                        let keys = self.ui.queue.rows.iter().map(|row| row.key.clone()).collect();
                        self.convert_rows(keys, true, Rows::All);
                    }
                    Btn::Convert => {
                        let keys = self.ui.queue.selected_keys();
                        self.convert(keys, true);
                    }
                    Btn::Pause => {
                        let op = if self.ui.paused { "resume" } else { "pause" };
                        self.request(op, Json::Obj(Vec::new()), Pending::Ignore);
                    }
                    Btn::Stop => self.stop_dialog(Action::StopNow, Action::StopWait),
                    Btn::Retry => self.act(Action::Retry, event_loop),
                    Btn::Options => {
                        self.toggle_options();
                        self.ui.games.open = false;
                    }
                    Btn::GamesStop => self.stop_dialog(Action::StopNow, Action::StopWait),
                    Btn::Knowledge => self.knowledge_menu(),
                    Btn::FrontEnd => self.toggle_front_end(),
                    Btn::Board => self.account_act(crate::account_app::AAct::Board),
                    Btn::Sign => self.account_act(crate::account_app::AAct::Sign),
                    Btn::Multiplayer => self.mp_tile(),
                    Btn::Visible => self.mp_visible(),
                    Btn::Phone => self.phone_act(crate::phone_app::PAct::Open),
                    Btn::PhoneServe => self.phone_act(crate::phone_app::PAct::Switch),
                    Btn::Help | Btn::Credits | Btn::Update | Btn::Report => self.extra_button(btn),
                    // « Moderne » (modern/acts.rs): its own buttons, and a list that is one part, its pane another
                    Btn::Fold | Btn::More | Btn::Columns | Btn::LogCopy | Btn::Account | Btn::Reconvert | Btn::MpHost | Btn::MpJoin => self.modern_button(btn),
                    Btn::Library if self.ui.modern() => {
                        self.show_games(true);
                        if self.ui.multi.open && self.ui.games.open {
                            self.mp_fold();
                        }
                    }
                    _ => self.games_button(btn),
                }
            }
            // the entry under the machines: their ROM folders
            Action::Column(games, name) => self.column_ticked(games, name),
            Action::ColumnsReset(games) => self.columns_reset(games),
            Action::SystemPicked(index) if index > self.ui.system_order.len() => self.roms_open(),
            Action::SystemPicked(index) => {
                let mode = if index == 0 { "auto".to_string() } else { self.ui.system_order.get(index - 1).cloned().unwrap_or_default() };
                if mode.is_empty() || mode == self.ui.system_mode || self.ui.busy() {
                    return;
                }
                self.ui.system_mode = mode.clone();
                self.request("set_system", obj([("mode", mode.into())]), Pending::Ignore);
                self.reload_queue();
            }
            Action::LanguagePicked(index) => self.pick_language(index),
            Action::VideoPicked(index) => {
                let Some(key) = self.ui.queue.selected_keys().first().cloned() else { return };
                let system = self.ui.queue.rows.iter().find(|row| row.key == key).and_then(|row| self.ui.systems.get(&row.system));
                let mode = if index == 0 { None } else { system.and_then(|system| system.video_modes.get(index - 1).cloned()) };
                self.act(Action::SetVideo(mode), event_loop);
            }
            Action::SetVideo(mode) => {
                let keys = self.ui.queue.selected_keys();
                if keys.len() != 1 || self.ui.converting {
                    return;
                }
                let key = keys[0].clone();
                self.request("set_video", obj([("key", key.clone().into()), ("mode", mode.into())]), Pending::SetVideo(key));
            }
            Action::LogCopy => self.log_copy(),
            Action::LogSelectAll => self.ui.log.select_all(),
            Action::Retry => self.retry(),
            Action::AutoCover => {
                for key in self.ui.queue.selected_keys() {
                    self.request("set_cover", obj([("key", key.clone().into())]), Pending::Ignore);
                    if let Some(row) = self.ui.queue.get_mut(&key) {
                        row.cover = false;
                    }
                }
            }
            Action::OpenRomFolder | Action::OpenGameFolder => {
                // the dump's folder, or the one its export's executable sits in: the row knows both
                let row = self.ui.queue.selection().first().map(|row| match action {
                    Action::OpenRomFolder => row.place().to_string(),
                    _ => row.result.get("executable").str().to_string(),
                });
                match row.as_deref().map(std::path::Path::new) {
                    Some(file) if matches!(action, Action::OpenRomFolder) => crate::local::show_file(file),
                    Some(file) => file.parent().into_iter().for_each(crate::local::open_folder),
                    None => {}
                }
            }
            Action::OpenConversionLog => {
                if let Some(key) = self.ui.queue.selected_keys().first().cloned() {
                    self.request("open", obj([("key", key.into()), ("what", "conversion_log".into())]), Pending::Ignore);
                }
            }
            Action::LeaveCompiled(keys) => {
                let count = keys.len();
                self.request("remove", obj([("keys", keys.clone().into())]), Pending::Ignore);
                self.ui.queue.remove(&keys.into_iter().collect());
                let line = self.ui.log_f("already_compiled_left_out", &[("count", count.into())]);
                self.ui.log.push(&line);
                self.ask_estimate(false);
            }
            Action::KeepCompiled(keys) => {
                if self.ui.converting && !self.ui.stopping {
                    self.convert(keys, false);
                }
            }
            Action::RemoveSelected => {
                if self.ui.busy() {
                    return;
                }
                let keys: HashSet<String> = self.ui.queue.selected.clone();
                if keys.is_empty() {
                    return;
                }
                self.request("remove", obj([("keys", keys.iter().cloned().collect::<Vec<_>>().into())]), Pending::Ignore);
                self.ui.queue.remove(&keys);
                self.clamp_table();
                self.ask_estimate(false);
            }
            Action::Clear => {
                // the bridge empties the queue, stops a scan and writes the saved queue empty: the next start shows nothing
                let epoch = self.ui.queue_cleared();
                self.request("clear", obj([("epoch", epoch.into())]), Pending::Ignore);
                self.reload = None;
                self.waiting_scans.clear();
                self.scan_added.clear();
                self.scan_quiet = true; // the scan it stops, if any, ends without a word
                self.clamp_table();
                self.ask_estimate(false);
            }
            Action::SelectAll => self.ui.queue.selected = self.ui.queue.rows.iter().map(|row| row.key.clone()).collect(),
            Action::StopNow | Action::StopWait => self.stop_line(matches!(action, Action::StopNow)),
            Action::CloseNow => {
                // a send left waiting by the spacing leaves with the window first (gui.send_before_closing)
                if self.close_deadline.is_none() && self.bridge.is_some() && self.ui.player.signed && self.ui.player.available {
                    self.close_deadline = Some(Instant::now() + Duration::from_secs(30));
                    self.request("closing", Json::Obj(Vec::new()), Pending::Account(crate::account_app::APending::Closing));
                    return;
                }
                // where the window is goes first, then the services stop the running line at once when they end
                // (ui_bridge.Bridge.close)
                self.keep_geometry();
                if let Some(bridge) = &mut self.bridge {
                    bridge.quit();
                }
                self.bridge = None;
                event_loop.exit();
            }
            Action::CloseWait => {
                self.close_when_idle = true;
                self.act(Action::StopWait, event_loop);
            }
            Action::OptionPicked(index) => self.option_picked(index),
            Action::OptionConfirmed(act) => self.option_confirmed(act),
            Action::OptionTheme(act) => self.theme_act(act),
            Action::Games(act) => self.games_act(act),
            Action::Bundle(act) => self.bundle_act(act),
            Action::Sheet(action, answer) if matches!(*action, Action::Extra(crate::extras::XAct::FirmwareFetch)) => self.firmware_fetch(&answer.ticks),
            Action::Sheet(action, answer) => self.sheet_answer(*action, answer),
            Action::Account(act) => self.account_act(act),
            Action::Wall(act) => self.wall_act(act),
            Action::Mp(act) => self.mp_act(act),
            Action::Copies(_) => self.sheet_answer(action, crate::sheet::Answer::default()),      // Escape, a click beside the card
            Action::Firmware(choice) => self.firmware_answered(choice),
            Action::Extra(act) => self.extra_act(act),
            Action::Phone(act) => self.phone_act(act),
            Action::FormatPicked(index) => self.phone_act(crate::phone_app::PAct::Format(index)),
            Action::ToolsInstall(keys, rows, missing) => self.tools_install(keys, rows, missing),
        }
    }

    /// The failed rows again, selected so that they are seen.
    pub(crate) fn retry(&mut self) {
        let keys = self.ui.queue.failed_keys();
        if keys.is_empty() || !self.ui.may_add() {
            return;
        }
        self.ui.queue.selected = keys.iter().cloned().collect();
        self.convert_rows(keys, true, Rows::Again);
    }

    /// `new_request`: the rows the player selected; else rows that join the running line by themselves.
    pub(crate) fn convert(&mut self, keys: Vec<String>, new_request: bool) {
        self.convert_rows(keys, new_request, if new_request { Rows::Picked } else { Rows::Other });
    }

    /// « Convert for Android »: these rows make both games, whatever « For » says. The choice is kept with each row, so that nothing that
    /// stands between this press and the conversion (the build tools, a BIOS, the player's copies) has to carry it.
    pub(crate) fn convert_for_android(&mut self, keys: Vec<String>) {
        for key in &keys {
            if let Some(row) = self.ui.queue.get_mut(key) {
                row.android = true;
            }
        }
        self.request("row_android", obj([("keys", keys.clone().into()), ("on", true.into())]), Pending::Ignore);
        self.convert_rows(keys, true, Rows::Picked);
    }

    pub(crate) fn convert_rows(&mut self, keys: Vec<String>, new_request: bool, rows: Rows) {
        if keys.is_empty() {
            let need = self.ui.tr("need_rom");
            self.message(need);
            return;
        }
        let new_line = !self.ui.converting;
        // a first conversion needs the build tools and the shared pieces: offered, installed, then this line starts
        if new_line && !self.tools_before(&keys, rows) {
            return;
        }
        if new_line {
            self.ask_firmware(crate::firmware_app::Start::Line(crate::copies::Waiting::Queue { keys, rows }));     // then the copies, then convert_now
        } else if new_request || !self.ui.stopping {
            self.convert_now(keys, rows, None);
        }
    }

    /// These rows go to the converter. `reply`: the answer to the question about the player's copies (copies.rs).
    pub(crate) fn convert_now(&mut self, keys: Vec<String>, rows: Rows, reply: Option<crate::copies::Reply>) {
        let new_line = !self.ui.converting;
        let mut before = Vec::new();
        if new_line {
            // the rows wait at once: the line's first events can come before the answer
            for key in &keys {
                if let Some(row) = self.ui.queue.get_mut(key) {
                    before.push((key.clone(), std::mem::replace(&mut row.status, "waiting".into())));
                }
            }
            self.ui.converting = true;
            self.ui.stopping = false;
            self.ui.counts = (0, 0, keys.len());
            self.ui.log.clear();
            self.ui.set_status("starting", vec![("count", keys.len().into())]);
        }
        let android = self.ui.phone.offered && self.ui.phone.both;          // « For: PC + Android » asks it of every row
        let pending = Pending::Convert { before, new_line, keys: keys.clone() };
        let [copies, remove] = crate::copies::reply_fields(reply);
        self.request("convert", obj([("keys", keys.into()), ("new_only", Json::Bool(rows == Rows::All && !new_line)), ("picked", rows.picked()), copies, remove, ("android", android.into())]), pending);
    }

    pub(crate) fn reload_queue(&mut self) {
        if self.ui.queue.rows.is_empty() {
            return;
        }
        let mut remembered = Remembered::new();
        let mut paths = Vec::new();
        for row in &self.ui.queue.rows {
            remembered.insert((row.path.clone(), row.variant.clone()),
                              (row.standard_override.clone(), row.system.clone(), self.ui.queue.selected.contains(&row.key)));
            if !paths.contains(&row.path) {
                paths.push(row.path.clone());
            }
        }
        let keys: Vec<String> = self.ui.queue.rows.iter().map(|row| row.key.clone()).collect();
        // the same files again: their chosen box art is kept for them, and a recovered run keeps its rows
        self.request("remove", obj([("keys", keys.into()), ("reload", true.into())]), Pending::Ignore);
        self.ui.queue.rows.clear();
        self.ui.queue.selected.clear();
        self.ui.table_first = 0;
        self.reload = Some((remembered, self.ui.status.clone()));
        self.scan(paths, true);
    }

    pub(crate) fn message(&mut self, text: String) {
        let ok = self.ui.tr("dialog_ok");
        if let Some(dialog) = Dialog::notice("Retro-Recomp".into(), text, ok) {
            self.other_go_on();         // a card of « Other » keeps what was typed, and comes back after it
            self.ui.overlay = Some(Overlay::Dialog(dialog));
        }
    }

    /// Stop: now, or once the running games are done.
    pub(crate) fn stop_line(&mut self, now: bool) {
        if !self.ui.converting || self.ui.stopping {
            return;
        }
        self.request("stop", obj([("now", now.into())]), Pending::Ignore);
        self.ui.stopping = true;
        self.ui.jobs.stop_waits = !now;
        self.ui.set_status(if now { "stopping" } else { "stopping_wait" }, Vec::new());
    }

    fn stop_dialog(&mut self, now: Action, wait: Action) {
        self.ui.overlay = Some(Overlay::Dialog(stop_card(&self.ui, self.ui.tr("stop_title"), now, wait)));
    }

    pub(super) fn open_picker(&mut self, folders: bool) {
        let ui = &self.ui;
        let words = PickerWords {
            title: ui.tr(if folders { "pick_folder" } else { "pick_roms" }), choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"),
            all_files: ui.tr("picker_all_files"), rom_files: ui.tr("picker_rom_files"),
        };
        let start = if std::path::Path::new(&self.roms_dir).is_dir() { self.roms_dir.clone() } else { self.home_dir.clone() };
        let picker = Picker::new(folders, words, start.clone(), self.rom_patterns.clone());
        self.show_picker(picker, start);
    }

    pub(crate) fn list_dir(&mut self, path: String, folders: bool) {
        self.request("list_dir", obj([("path", path.into()), ("files", (!folders).into())]), Pending::ListDir);
    }

    pub(crate) fn open_row_menu(&mut self, at: (i32, i32), info: &Json) {
        let has_log = info.get("conversion_log").bool();
        let ui = &self.ui;
        let selection = ui.queue.selection();
        if selection.is_empty() {
            return;
        }
        let one = selection.len() == 1;
        let free = !ui.busy();
        let row = if one { Some(selection[0]) } else { None };
        let command = |label: String, enabled: bool, action: Action| Item::Command { label, enabled, action };
        let mut items = vec![command(ui.tr("start_selected"), ui.enabled(Btn::Convert), Action::Btn(Btn::Convert))];
        items.extend(crate::phone::queue_items(ui, &selection));
        if selection.iter().any(|row| matches!(row.status.as_str(), "error" | "stopped")) {
            items.push(command(ui.tr("retry"), ui.may_add(), Action::Retry));
        }
        let failed: Vec<String> = selection.iter().filter(|row| row.status == "error").map(|row| row.key.clone()).collect();
        if failed.len() > 1 {
            // several at once, without a message (Arthur, 15 December 2026)
            let words = ui.strings.f("reports_send", &[("count", failed.len().into())]);
            items.push(command(words, ui.sending_available, Action::Extra(crate::extras::XAct::ReportRows(failed))));
        } else {
            let report = Action::Extra(crate::extras::XAct::ReportRow(selection[0].key.clone()));
            items.push(command(ui.tr("report_problem"), one && ui.sending_available, report));
        }
        items.push(Item::Separator);
        items.push(command(ui.tr("cover_into_exe"), selection.iter().any(|row| row.error.is_none()), Action::Games(crate::games_app::GAct::QueueCovers)));
        items.push(command(ui.tr("auto_cover"), free, Action::AutoCover));
        if let Some(row) = row.filter(|row| row.error.is_none()) {
            if let Some(system) = ui.systems.get(&row.system) {
                let mut video = vec![Item::Radio { label: ui.tr("auto"), checked: row.standard_override.is_none(), enabled: true,
                                                   action: Action::SetVideo(None) }];
                for mode in &system.video_modes {
                    video.push(Item::Radio { label: mode.to_uppercase(), checked: row.standard_override.as_deref() == Some(mode),
                                             enabled: true, action: Action::SetVideo(Some(mode.clone())) });
                }
                items.push(Item::Cascade { label: ui.tr("video_timing"), enabled: free, items: video });
            }
        }
        items.extend(self.patch_items(info, one && free));
        items.extend(crate::earlier::earlier_items(&self.ui, info, one && free));
        items.push(Item::Separator);
        items.push(command(ui.tr("open_rom_folder"), one, Action::OpenRomFolder));
        let executable = row.is_some_and(|row| !row.result.get("executable").str().is_empty());
        items.push(command(ui.tr("open_game_folder"), executable, Action::OpenGameFolder));
        items.push(command(ui.tr("open_conversion_log"), one && has_log, Action::OpenConversionLog));
        items.push(Item::Separator);
        let remove = ui.strings.f("remove_from_list", &[("count", selection.len().into())]);
        items.push(command(remove, free, Action::RemoveSelected));
        items.push(command(ui.tr("clear"), ui.enabled(Btn::Clear), Action::Clear));
        items.push(command(ui.tr("select_all"), true, Action::SelectAll));
        self.ui.overlay = Some(Overlay::Menu(Menu::new(at, items)));
    }

    // --- the list ---------------------------------------------------------------------------------------------------------
}
