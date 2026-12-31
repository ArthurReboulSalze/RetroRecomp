//! The converter's services: what an answer and an event change (bridge.rs carries them).

use super::*;

impl App {
    pub(crate) fn on_answer(&mut self, pending: Pending, answer: Json, error: Option<String>) {
        self.ui.jobs.answered(&pending);
        match pending {
            Pending::Hello => {
                if let Some(error) = error {
                    self.bridge_closed(error);
                    return;
                }
                if answer.get("another").bool() {
                    self.exit_now = true;
                    return;
                }
                let early = std::mem::take(&mut self.early);
                self.hello(&answer);
                self.start_theme(&answer, false);
                self.request("restore", Json::Obj(Vec::new()), Pending::Restore);
                // Options › « Start in Front-end mode », and « …in full screen » (an early start entered it already)
                if !early && answer.get("start_front_end").bool() {
                    self.enter_front_end(answer.get("start_front_end_fullscreen").bool());
                }
                self.request("announcement", Json::Obj(Vec::new()), Pending::Announcement);
                self.account_start();
                self.phone_start();
                self.extras_start(&answer);
                // over the window, its queue and what the start brings back, once all of it is asked for
                self.setup_at_start(&answer);
            }
            Pending::Strings(code) => {
                if error.is_none() {
                    self.setup_language(code, &answer);
                }
            }
            Pending::Restore => {
                if let Some(error) = error {
                    self.ui.log.push(&failure_log_of(&answer).unwrap_or(error));
                }
                if !self.ui.of_this_queue(&answer) {
                    return; // cleared since: nothing more comes back at this start
                }
                let rows = answer.get("rows").arr();
                if !rows.is_empty() {
                    let count = rows.len();
                    self.add_rows(rows);
                    self.ui.set_status("queue_restored", vec![("count", count.into())]);
                }
                // then the queue as it was left (F-V12) and, when asked and no run came back, the ROMS folder: the bridge says which
                self.request("start_roms", Json::Obj(Vec::new()), Pending::StartRoms);
            }
            Pending::Announcement => {
                let news = match answer.get("kind").str() {
                    "message" if !answer.get("text").str().is_empty() => Some(crate::welcome::News::Message(answer.get("text").str().to_string())),
                    "offline" => Some(crate::welcome::News::Offline),
                    _ => None,
                };
                self.ui.log.late_news(news, Instant::now());
            }
            Pending::StartRoms => {
                if let Some(error) = error {
                    self.ui.log.push(&failure_log_of(&answer).unwrap_or(error));
                }
                if !self.ui.of_this_queue(&answer) {
                    return;
                }
                let paths: Vec<String> = answer.get("paths").arr().iter().map(|path| path.str().to_string()).collect();
                if !paths.is_empty() {
                    self.scan(paths, true);
                }
            }
            Pending::Scan => {
                if let Some(error) = error {
                    self.ui.scanning = None;
                    self.ui.log.push(&failure_log_of(&answer).unwrap_or(error));
                }
            }
            Pending::NativePick => self.native_picked(&answer, error),
            Pending::ListDir => {
                if let Some(Overlay::Picker(picker)) = &mut self.ui.overlay {
                    match error {
                        Some(error) => picker.error = Some(error),
                        None => {
                            let entries = answer.get("entries").arr().iter().map(|entry| Entry {
                                name: entry.get("name").str().to_string(), dir: entry.get("dir").bool(), size: entry.get("size").num() as u64,
                            }).collect();
                            let places = answer.get("roots").arr().iter().map(|place| place.str().to_string()).collect();
                            picker.show(answer.get("path").str().to_string(), answer.get("parent").str().to_string(), entries, places);
                        }
                    }
                }
            }
            Pending::Convert { before, new_line, keys } => match error {
                Some(error) => {
                    if new_line {
                        self.ui.converting = false;
                        self.ui.stopping = false;           // Stop pressed meanwhile: no line to end it
                        for (key, status) in before {
                            if let Some(row) = self.ui.queue.get_mut(&key) {
                                row.status = status;
                            }
                        }
                        self.ui.set_status("ready", Vec::new());
                    }
                    self.message(error);
                }
                None if !new_line => {
                    if answer.get("joined").num() > 0.0 {
                        let taken: Vec<&str> = answer.get("keys").arr().iter().map(Json::str).collect();
                        for key in keys.iter().filter(|key| taken.is_empty() || taken.contains(&key.as_str())) {
                            if let Some(row) = self.ui.queue.get_mut(key) {
                                if row.status != "converting" {
                                    row.status = "waiting".into();
                                }
                            }
                        }
                    }
                    self.phone_asked_with(&keys);
                }
                None => self.phone_asked_with(&keys),
            },
            Pending::RowMenu(at) => {
                let info = if error.is_none() { answer } else { Json::Null };
                self.open_row_menu(at, &info);
            }
            Pending::SetVideo(key) => {
                if error.is_some() {
                    return;
                }
                if let Some(row) = self.ui.queue.get_mut(&key) {
                    row.standard_override = answer.get("standard_override").opt_str().map(str::to_string);
                    if answer.get("dropped").bool() {
                        row.result = Json::Null;
                        row.status = "waiting".into();
                    }
                }
            }
            Pending::Options | Pending::SaveOptions | Pending::Estimate(_) | Pending::Paste | Pending::NativeColour(_) | Pending::Discoveries | Pending::SpaceFree(_) => {
                self.options_answer(pending, &answer, error);
            }
            Pending::Games(pending) => self.games_answer(pending, &answer, error),
            Pending::Wall(pending) => self.wall_answer(pending, &answer, error),
            Pending::Account(pending) => self.account_answer(pending, &answer, error),
            Pending::Phone(pending) => self.phone_answer(pending, &answer, error),
            Pending::Extra(pending) => self.extra_answer(pending, &answer, error),
            Pending::Mp(pending) => self.mp_answer(pending, &answer, error),
            Pending::Ignore => {}
        }
    }

    pub(super) fn hello(&mut self, answer: &Json) {
        self.show_style(crate::theme::WindowStyle::read(answer.get("window_style").str()));
        let ui = &mut self.ui;
        ui.version = answer.get("version").display();
        ui.platform = answer.get("platform").display();
        ui.languages = answer.get("languages").arr().iter()
            .map(|entry| (entry.get("code").str().to_string(), entry.get("name").str().to_string())).collect();
        ui.language = answer.get("language").str().to_string();
        ui.system_order.clear();
        ui.systems.clear();
        for entry in answer.get("systems").arr() {
            let system = System {
                id: entry.get("id").str().to_string(), label: entry.get("label").str().to_string(), name: entry.get("name").str().to_string(),
                video_modes: entry.get("video_modes").arr().iter().map(|mode| mode.str().to_string()).collect(),
                fallback_display: entry.get("fallback_display").str().to_string(), session: entry.get("session").bool(), bundles: entry.get("bundles").bool(), memory: crate::memory::Layout::from_json(entry.get("memory")),
                handheld: (entry.get("handheld").arr().first().is_some_and(Json::bool), entry.get("handheld").arr().get(1).is_some_and(Json::bool)),
                family: entry.get("family").str().to_string(), maker: entry.get("maker").str().to_string(),
                tip: entry.get("tip").str().to_string(), cores: crate::model::CoreName::list(entry.get("cores")),
            };
            ui.system_order.push(system.id.clone());
            ui.systems.insert(system.id.clone(), system);
        }
        ui.system_mode = answer.get("system_mode").str().to_string();
        ui.corners = corners_of(answer);
        ui.tips = !matches!(answer.get("show_tips"), Json::Bool(false));
        // the log's times (Zungaru, 17 December 2026): off unless asked for; the converter's time zone
        ui.log.timed = matches!(answer.get("log_timestamps"), Json::Bool(true));
        if let Some(offset) = answer.get("utc_offset").opt_num() {
            ui.log.utc_offset = offset as i64;
        }
        let split = answer.get("log_split").opt_num().unwrap_or(crate::grip::LOG_USUAL as f64);
        if !ui.ready {      // an early start's window may have been pulled and folded since
            ui.log_hidden = answer.get("log_closed").bool();
            ui.log_share = if split >= 0.999 { crate::grip::LOG_USUAL } else { split.clamp(0.05, crate::grip::LOG_MOST as f64) as f32 };
            ui.games.card_width = answer.get("card_width").opt_num().filter(|width| (100.0..=4000.0).contains(width)).unwrap_or(0.0) as f32;
            ui.games.card_closed = answer.get("card_closed").bool();
            ui.bar_closed = match answer.get("bar_closed") { Json::Bool(closed) => Some(*closed), _ => None };
            ui.multi.open = answer.get("multi_open").bool();
            ui.queue_columns = crate::columns::Own::read::<crate::model::Column>(answer.get("queue_columns"));
            ui.games.columns = crate::columns::Own::read::<crate::games::GCol>(answer.get("games_columns"));
            ui.multi.height = answer.get("multi_height").opt_num().filter(|height| (100.0..=4000.0).contains(height)).unwrap_or(0.0) as f32;
        }
        ui.sending_available = answer.get("sending_available").bool();
        ui.phone.offered = answer.get("phone").bool();
        // where the app stands is asked with what shows it; one being fetched goes on
        ui.phone.app = answer.get("phone_app").bool().then(|| ui.phone.app.take().unwrap_or_default());
        if let Some(app) = &mut ui.phone.app {
            app.address = answer.get("phone_app_address").str().to_string();
        }
        ui.phone.colours_told = None;               // this converter knows none yet
        ui.phone.systems = answer.get("android_systems").arr().iter().map(|id| id.str().to_string()).collect();
        ui.phone.both = answer.get(crate::phone::BOTH_KEY).bool();
        self.rom_patterns = answer.get("rom_patterns").arr().iter().map(|pattern| pattern.str().to_string()).collect();
        self.roms_dir = answer.get("roms").str().to_string();
        self.home_dir = answer.get("home").str().to_string();
        self.boxart_dir = answer.get("boxart").str().to_string();
        self.cover_patterns = answer.get("cover_patterns").arr().iter().map(|pattern| pattern.str().to_string()).collect();
        self.ui.target = answer.get("target").str().to_string();
        self.take_strings(answer.get("strings"), answer.get("strings_en"));
        // the bridge's hello after an early start: the welcome already playing goes on, unless its words changed (an update)
        // (lines the services wrote before this hello: the welcome goes above them, never under)
        if self.ui.log.head.is_none() {
            let subtitle = format!("v{} · {} — {}", self.ui.version, self.ui.platform, answer.get("ready_en").str());
            if self.ui.log.welcome.as_ref().is_none_or(|welcome| welcome.subtitle != subtitle) {
                self.ui.log.welcome_at_start(crate::welcome::Welcome::new(subtitle));
            }
        }
        if !self.ui.ready {
            self.ui.ready = true;
            self.ui.set_status("ready", Vec::new());
        }
    }

    /// Another language: its words, and what was sorted or built from the last one's.
    pub(crate) fn setup_language(&mut self, code: String, answer: &Json) {
        self.ui.language = code;
        self.take_strings(answer.get("strings"), answer.get("strings_en"));
        self.ui.options.sort(&self.ui.strings);
        self.ui.wall.facts.clear();
        if self.ui.wall.open {
            self.wall_rebuild(true);
        }
    }

    /// The interface's words, and the log's: the English catalogue the converter sends beside them when the language is not English.
    fn take_strings(&mut self, strings: &Json, english: &Json) {
        self.ui.strings.set(strings.obj().iter().map(|(key, value)| (key.clone(), value.str().to_string())).collect());
        self.ui.log_strings = if english.obj().is_empty() {
            self.ui.strings.clone()
        } else {
            let mut words = Strings::default();
            words.set(english.obj().iter().map(|(key, value)| (key.clone(), value.str().to_string())).collect());
            words
        };
        let chinese = self.ui.language == "zh";
        if chinese != self.chinese {
            if let Ok(text) = Text::load(&self.assets, chinese) {
                self.text = Some(text);
                self.chinese = chinese;
            }
        }
    }

    pub(crate) fn on_event(&mut self, name: &str, event: &Json) {
        match name {
            "raise" => {
                // a second start of this installation's converter: this window comes to the front
                if let Some(window) = &self.window {
                    window.set_minimized(false);
                    window.focus_window();
                }
            }
            "log" => {
                for line in event.get("lines").arr() {
                    self.ui.log.push(line.str());
                    self.ui.games.log_line(line.str());
                }
            }
            "rows" if self.ui.of_this_queue(event) => self.add_rows(event.get("rows").arr()),
            "scan_progress" if self.ui.of_this_queue(event) => {
                let figures = (event.get("found").num() as usize, event.get("done").num() as usize, event.get("total").num() as usize);
                self.ui.scan_figures(figures, Instant::now());
            }
            "rows" | "scan_progress" => {} // of the list cleared meanwhile
            "scan_done" => self.scan_done(event.get("again").arr()),
            "titles" => {
                // readable titles learned from a machine's DAT for rows still waiting (ui_bridge.learn_titles)
                for row in &mut self.ui.queue.rows {
                    if let Some(title) = event.get("titles").get(&row.key).opt_str() {
                        row.title = title.to_string();
                    }
                }
                self.sort();
            }
            "job_start" => {
                let key = event.get("key").str();
                if let Some(index) = self.ui.queue.index_of(key) {
                    self.ui.queue.rows[index].status = "converting".into();
                    self.show_row(index);
                }
                if !self.ui.stopping {
                    self.ui.set_status("batch_running", Vec::new());
                }
            }
            "job_result" => {
                let key = event.get("key").str();
                let mut result = event.get("result").clone();
                if let Some(row) = self.ui.queue.get_mut(key) {
                    // an export found up to date keeps what its conversion said (gui_conversion.drain)
                    if matches!(result.get("status").str(), "existing" | "current") && row.result.get("status").str() == "success" {
                        if let (Json::Obj(mut merged), Json::Obj(newer)) = (row.result.clone(), result.clone()) {
                            merged.retain(|(name, _)| name != "own_bios_scores");      // said again while they still wait
                            for (name, value) in newer {
                                match merged.iter_mut().find(|(known, _)| *known == name) {
                                    Some(slot) => slot.1 = value,
                                    None => merged.push((name, value)),
                                }
                            }
                            result = Json::Obj(merged);
                        }
                    }
                    row.status = Row::status_of(&result);
                    row.result = result;
                }
                self.ui.result_to_log(key);
                if !self.ui.stopping {
                    self.ui.set_status("batch_running", Vec::new());
                }
            }
            "prep" => {
                self.ui.preparation(event.get("stage"), event.get("figures"));
                self.ui.base_progress(event);
                self.ui.jobs.preparing(event);
            }
            "notice" => self.message(event.get("text").display()),
            // of a line that has ended: they crossed its end
            "counts" if event.get("line").opt_num().is_some_and(|line| line > 0.0 && line <= self.ui.jobs.line_over) => {}
            "counts" => {
                self.ui.counts = (event.get("running").num() as usize, event.get("done").num() as usize, event.get("total").num() as usize);
                self.ui.paused = event.get("paused").bool();
                self.ui.held = event.get("held").bool();
                // a reconversion put off opens its line later, by itself: the window learns it here, and gives Pause and Stop
                if event.get("converting").bool() && event.get("reconverting").bool() && !(self.ui.converting && self.ui.games.reconverting) {
                    self.reconversion_began();
                }
                if event.get("stopping").bool() {
                    self.ui.stopping = true;
                }
            }
            "line_done" => {
                self.ui.converting = false;
                self.ui.stopping = false;
                self.ui.paused = false;
                self.ui.held = false;
                self.ui.jobs.line_done(event.get("line"));
                for key in event.get("unfinished").arr() {
                    if let Some(row) = self.ui.queue.get_mut(key.str()) {
                        row.status = "waiting".into();
                    }
                }
                if self.ui.games.reconverting {
                    self.games_line_done(event.get("counts"));
                }
                let (record, fatal) = (event.get("record"), event.get("fatal"));
                if !fatal.is_null() {
                    let said = event.get("fatal_log").opt_str().unwrap_or(fatal.str()).to_string();
                    self.ui.set_status_en("fatal", vec![("error", fatal.display().into())], vec![("error", said.into())]);
                } else if !record.is_null() {
                    self.ui.status = ("summary".into(), json_args(record));
                }
                if self.close_when_idle {
                    if let Some(bridge) = &mut self.bridge {
                        bridge.quit();
                    }
                    self.bridge = None;
                } else {
                    self.earlier_notice();
                }
            }
            _ => {
                if !self.ui.jobs.told(name, event) && !self.extra_event(name, event) && !self.mp_event(name, event) && !self.account_event(name, event) && !self.phone_event(name, event) && !self.wall_event(name, event)
                    && !self.games_event(name, event) {
                    self.options_event(name, event);
                }
            }
        }
    }

    pub(crate) fn add_rows(&mut self, rows: &[Json]) {
        let mut requests = Vec::new();
        for value in rows {
            let mut row = Row::from_json(value);
            self.scan_added.push(row.key.clone());
            if let Some((remembered, _)) = &self.reload {
                if let Some((choice, system, selected)) = remembered.get(&(row.path.clone(), row.variant.clone())) {
                    if row.error.is_none() && row.system == *system && choice.is_some() {
                        row.standard_override = choice.clone();
                        requests.push((row.key.clone(), choice.clone()));
                    }
                    if *selected {
                        self.ui.queue.selected.insert(row.key.clone());
                    }
                }
            }
            self.ui.queue.rows.push(row);
        }
        for (key, mode) in requests {
            let fields = obj([("key", key.clone().into()), ("mode", mode.into())]);
            self.request("set_video", fields, Pending::SetVideo(key));
        }
        self.sort();
    }

    pub(super) fn sort(&mut self) {
        let texts = RowTexts { strings: &self.ui.strings, systems: &self.ui.systems };
        self.ui.queue.apply_sort(|row, column| texts.column(row, column, &[]));
    }

    pub(crate) fn scan(&mut self, paths: Vec<String>, quiet: bool) {
        if self.ui.scanning.is_some() {
            self.waiting_scans.push((paths, quiet));
            return;
        }
        self.scan_quiet = quiet;
        self.scan_added.clear();
        self.ui.scan_started(quiet || self.reload.is_some(), Instant::now());
        let mode = self.ui.system_mode.clone();
        self.request("scan", obj([("paths", paths.into()), ("mode", mode.into())]), Pending::Scan);
    }

    fn scan_done(&mut self, again: &[Json]) {
        self.ui.scan_over();
        self.ask_estimate(false);
        let added = std::mem::take(&mut self.scan_added);
        let quiet_or_reload = self.scan_quiet || self.reload.is_some();
        if let Some((remembered, status)) = self.reload.take() {
            // a game of an archive the player had removed from the list stays out
            let keys: HashSet<String> = self.ui.queue.rows.iter()
                .filter(|row| !remembered.contains_key(&(row.path.clone(), row.variant.clone()))).map(|row| row.key.clone()).collect();
            if !keys.is_empty() {
                self.request("remove", obj([("keys", keys.iter().cloned().collect::<Vec<_>>().into())]), Pending::Ignore);
                self.ui.queue.remove(&keys);
            }
            self.ui.status = status;
        } else if !self.scan_quiet {
            self.ui.set_status("drop_added", vec![("count", added.len().into())]);
            if !added.is_empty() {
                self.ui.shared_to_log();
            }
        }
        // games already compiled in the games folder: asked once whether they stay for a reconversion (gui_collection.offer_compiled,
        // missed since the Rust window: a player's remark of 15 December 2026); a running line takes them only if they stay
        let compiled: Vec<String> = if quiet_or_reload { Vec::new() } else {
            added.iter().filter(|key| self.ui.queue.get(key).is_some_and(|row| !row.result.is_null() && row.error.is_none())).cloned().collect()
        };
        let mut join: Vec<String> = added.into_iter().filter(|key| !compiled.contains(key)).collect();
        if !compiled.is_empty() {
            self.offer_compiled(compiled);
        }
        if self.ui.converting {
            let again: HashSet<&str> = again.iter().map(|path| path.str()).collect();
            let duplicate = self.ui.log_tr("duplicate");
            let mut lines = Vec::new();
            for row in &self.ui.queue.rows {
                if !again.contains(row.path.as_str()) {
                    continue;
                }
                if matches!(row.status.as_str(), "waiting" | "converting") {
                    lines.push(format!("{}{}{duplicate}", row.title, self.ui.log_tr("label_colon")));
                } else {
                    join.push(row.key.clone());
                }
            }
            for line in lines {
                self.ui.log.push(&line);
            }
            if !join.is_empty() && !self.ui.stopping {
                self.convert(join, false);
            }
        }
        if !self.waiting_scans.is_empty() {
            let (paths, quiet) = self.waiting_scans.remove(0);
            self.scan(paths, quiet);
        }
    }

    /// Asked once per addition (never at start): games whose export is already in the games folder leave the list (« Remove them »:
    /// their executables are never touched) or stay for a reconversion (« Keep them », the default and Escape).
    pub(super) fn offer_compiled(&mut self, keys: Vec<String>) {
        let (message, choices, escape) = compiled_prompt(&self.ui.strings, keys);
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), message, choices, escape)));
    }

    // --- actions ----------------------------------------------------------------------------------------------------------
}
