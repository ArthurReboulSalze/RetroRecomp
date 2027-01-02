//! What the window knows, asked and told: words, the status line and the log, what may be pressed, the hints.

use super::*;

/// How long the line under the pointer takes to grow.
pub const LIT_SECONDS: f32 = 0.16;

impl Ui {
    /// What Options just saved that other views follow: the front-end's actions menu, the wheel or the whole list.
    pub(crate) fn follow_options(&mut self) {
        self.wall.list_menu = self.options.text("front_end_menu") == "list";
    }

    /// The style before the preferences are read: today's. The pictures drawn by the tests take the one RETRO_RECOMP_PREVIEW_STYLE names.
    fn first_style() -> crate::theme::WindowStyle {
        #[cfg(test)]
        if let Ok(name) = std::env::var("RETRO_RECOMP_PREVIEW_STYLE") {
            return crate::theme::WindowStyle::read(&name);
        }
        Default::default()
    }

    pub fn modern(&self) -> bool {
        self.style == crate::theme::WindowStyle::Modern
    }

    /// The corners' strength the window is drawn with: « Moderne » has its own, fixed; the player's stays kept for the other style.
    pub fn drawn_corners(&self) -> u8 {
        if self.modern() { crate::gfx::CORNERS_USUAL } else { self.corners }
    }

    /// A canvas dressed for the window's style before anything is drawn on it: its corners, and which face the shared pieces take.
    pub fn dress(&self, canvas: &mut crate::gfx::Canvas) {
        canvas.corners = self.drawn_corners();
        canvas.modern = self.modern();
        canvas.lit = self.lit();
    }

    /// « Moderne »: the line under the pointer grows for a sixth of a second, fast then slower (Arthur, 30 December 2026: light, a small line).
    pub fn lit(&self) -> f32 {
        self.lit_since.map_or(1.0, |since| 1.0 - (1.0 - (since.elapsed().as_secs_f32() / LIT_SECONDS).min(1.0)).powi(3))
    }

    pub(crate) fn new() -> Ui {
        let seed = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |d| d.subsec_nanos() as usize);
        Ui {
            band_focus: None, band_motion: Default::default(), convert_play: None, carded: Default::default(), logged_status: String::new(), shared_said: false, import_pending: None, import_said: None, portrait_since: None, names: Default::default(),
            strings: Strings::default(), log_strings: Strings::default(), pal: Palette::first(), theme: String::new(), systems: HashMap::new(), system_order: Vec::new(),
            languages: Vec::new(), language: "en".into(), system_mode: "auto".into(), version: String::new(), platform: String::new(),
            sending_available: false, phone: Default::default(), ready: false, failure: None, queue: Queue::default(), log: Log::default(),
            status: ("ready".into(), Vec::new()), before_prep: None, converting: false, stopping: false, paused: false, held: false, counts: (0, 0, 0),
            scanning: None, scan: ScanWatch::default(), log_share: crate::grip::LOG_USUAL, queue_columns: Default::default(), log_hidden: false, tip: seed % DAILY_TIPS, table_first: 0, hover: None, pressed: None, overlay: None,
            tooltip: None, spin: 0.0, discord: None, logo: None, options: Options::default(), options_open: false, then_front_end: false, then_home: false, corners: crate::gfx::CORNERS_SQUARE, style: Ui::first_style(), bar_closed: None, machines_down: 0, lit_since: None, bar_folded: Default::default(), bar_left_out: Default::default(), bar_logo: None, tips: true, picker_for: None,
            games: Default::default(), covers: None, target: String::new(), player: Default::default(), trophy: None, board: None, memory: None,
            clock: Instant::now(), knowledge: Default::default(), wall: Default::default(), mp: Default::default(),
            mp_pictures: Default::default(), visible: false, nearby_count: 0, extras: Default::default(), extras_stage: None, gripped: None, multi: Default::default(), multi_held: false, strip: Default::default(), jobs: Default::default(),
        }
    }

    pub(crate) fn tr(&self, key: &str) -> String {
        self.strings.t(key)
    }

    /// A sentence of the log panel: always English, whatever the interface's language (`log_strings`).
    pub(crate) fn log_tr(&self, key: &str) -> String {
        self.log_words().t(key)
    }

    /// The log's words: the English catalogue once the converter has sent it (the interface's own before that, and in English).
    pub(crate) fn log_words(&self) -> &Strings {
        if self.log_strings.is_empty() { &self.strings } else { &self.log_strings }
    }

    /// `log_tr` with its fields.
    pub(crate) fn log_f(&self, key: &str, args: &[(&str, Arg)]) -> String {
        self.log_words().f(key, args)
    }

    /// One sentence twice: as the window shows it (the player's language) and as the log says it (English).
    pub(crate) fn both(&self, build: impl Fn(&Strings) -> String) -> (String, String) {
        (build(&self.strings), build(self.log_words()))
    }

    #[cfg(test)]
    pub fn default_for_tests() -> Ui {
        Ui::new()
    }

    /// A preparation's step in the status line (ui_bridge `prep`): over, the status it replaced comes back (a base update also runs
    /// outside a batch); a base update that ended says so.
    pub(crate) fn preparation(&mut self, stage: &Json, figures: &Json) {
        if stage.is_null() {
            let saved = self.before_prep.take();
            if self.status.0.starts_with("prep_") {
                match saved {
                    Some(status) => self.status = status,
                    None => self.set_status("batch_running", Vec::new()),
                }
            }
            return;
        }
        if stage.str() == "base_done" {
            self.before_prep = None;
            if !self.stopping {
                // the status only: every way to update the base writes this line itself (ui_bridge_extras op_update_base, a
                // batch's preparation, Knowledge › Sync), and the log had it twice (a player's 1.15.1 screenshot, 16 December 2026)
                self.status = ("base_updated".into(), json_args(figures));
            }
            return;
        }
        let key = format!("prep_{}", stage.str());
        if self.strings.has(&key) && !self.stopping {
            if !self.status.0.starts_with("prep_") {
                self.before_prep = Some(self.status.clone());
            }
            self.status = (key, json_args(figures));
            self.status_to_log(true);
        }
    }

    pub(crate) fn set_status(&mut self, key: &str, values: Vec<(&str, Arg)>) {
        self.status = (key.to_string(), values.into_iter().map(|(name, value)| (name.to_string(), value)).collect());
        self.status_to_log(true);
    }

    /// A status whose figures carry words (a failure's text): `values` for the status line, `log_values` for its line in the log.
    pub(crate) fn set_status_en(&mut self, key: &str, values: Vec<(&str, Arg)>, log_values: Vec<(&str, Arg)>) {
        self.status = (key.to_string(), values.into_iter().map(|(name, value)| (name.to_string(), value)).collect());
        self.logged_status = key.to_string();
        let line = self.log_words().f(key, &log_values);
        if !line.trim().is_empty() {
            self.log.push(&line);
            self.games.log_line(&line);
        }
    }

    /// A status sentence also goes to the log: the card's panel no longer shows most of them. An import's or a preparation's step is
    /// written once, when it starts, not at each file. The hint « Add ROMs » and the batch's own lines (running, the summary the
    /// services log) stay out of it.
    fn status_to_log(&mut self, fresh: bool) {
        let (key, values) = &self.status;
        let moving = key.starts_with("import_") || key.starts_with("prep_");      // one line per step, not per file
        if !fresh || matches!(key.as_str(), "ready" | "batch_running" | "summary") || (moving && self.logged_status == *key) {
            return;
        }
        self.logged_status = key.clone();
        let values: Vec<(&str, Arg)> = values.iter().map(|(name, value)| (name.as_str(), value.clone())).collect();
        let line = self.log_words().f(key, &values);        // the log is English: the status line itself stays in the player's language
        if !line.trim().is_empty() {
            self.log.push(&line);
            self.games.log_line(&line);         // the foot of Compiled Games shows it too: no card there
        }
    }

    /// A ROM's conversion ended: its line in the log, once, as the left panel showed it for the chosen ROM (Arthur, 16 December
    /// 2026: the window talks through the log only): its name, then what ran on the interpreter, or why it failed. Nothing when
    /// the log just said those very words (a failure the services wrote already).
    pub(crate) fn result_to_log(&mut self, key: &str) {
        let Some(index) = self.queue.index_of(key) else { return };
        let mut row = self.queue.rows[index].clone();
        if matches!(row.status.as_str(), "waiting" | "converting") {
            return;
        }
        // The row says why in the player's language; the log says it in English (the converter gives both: ui_bridge.told).
        if let Some(english) = row.result.get("message_log").opt_str().map(str::to_string) {
            row.error = Some(english);
        }
        let detail = RowTexts { strings: self.log_words(), systems: &self.systems }.detail(&row, &self.queue.rows);
        let detail = detail.trim();
        // the failure's own words, when the services just wrote them
        let failure = row.error.clone().or_else(|| row.result.get("message").opt_str().map(str::to_string)).unwrap_or_default();
        let failure = failure.trim().lines().next().unwrap_or_default();       // the log holds one line for each of its lines
        let said = |words: &str| !words.trim().is_empty() && self.log.lines.iter().rev().take(20).any(|line| line.contains(words.trim()));
        if detail.is_empty() || said(detail) || row.status == "error" && said(failure) {
            return;
        }
        let line = format!("{} — {detail}", row.title);
        self.log.push(&line);
    }

    /// A scan of the queue starts. `silent`: one nobody asked for now (the start's, a queue read again), which speaks only once it lasts.
    pub(crate) fn scan_started(&mut self, silent: bool, now: Instant) {
        self.scanning = Some((0, 0, 0));
        self.jobs.scan_dropped = false;
        (self.scan.silent_until, self.scan.before) = (silent.then(|| now + SILENT_SCAN), None);
        if !silent {
            self.set_status("import_scanning", vec![("count", 0usize.into())]);
        }
    }

    /// The scan's figures, shown at once, or once a silent one lasted.
    pub(crate) fn scan_figures(&mut self, figures: (usize, usize, usize), now: Instant) {
        self.scanning = Some(figures);
        if self.scan.silent_until.is_none_or(|until| now >= until) {
            self.scan_says(now);
        }
    }

    fn scan_says(&mut self, now: Instant) {
        let Some((found, done, total)) = self.scanning else { return };
        if self.scan.silent_until.take().is_some() {
            self.scan.before = Some(self.status.clone());
        }
        if total > 0 {
            self.import_progress("import_reading", vec![("done", done.into()), ("total", total.into())], now);
        } else {
            self.import_progress("import_scanning", vec![("count", found.into())], now);
        }
    }

    /// When a silent scan speaks although no figure came since (one long file, a slow folder); `true` when it just did.
    pub(crate) fn scan_tick(&mut self, now: Instant) -> (bool, Option<Instant>) {
        match self.scan.silent_until {
            Some(until) if self.scanning.is_some() && now >= until => {
                self.scan_says(now);
                (true, None)
            }
            until => (false, until.filter(|_| self.scanning.is_some())),
        }
    }

    /// The scan ended: the status a silent one spoke over comes back.
    pub(crate) fn scan_over(&mut self) {
        self.scanning = None;
        self.jobs.scan_dropped = false;
        self.import_end();
        self.scan.silent_until = None;
        if let Some(status) = self.scan.before.take() {
            self.status = status;
        }
    }

    /// « Clear list »: the rows and figures of the queue before it, still on their way, are dropped when they come
    /// (`of_this_queue`). The new epoch, which the bridge is told.
    pub(crate) fn queue_cleared(&mut self) -> usize {
        self.scan.epoch += 1;
        self.queue.rows.clear();
        self.queue.selected.clear();
        self.table_first = 0;
        if self.scanning.is_some() {
            self.import_end();
            self.jobs.scan_dropped = true;
            (self.scan.silent_until, self.scan.before) = (None, None);
            self.set_status("ready", Vec::new());
        }
        self.scan.epoch
    }

    /// What the bridge sends belongs to the queue shown: not to the one a « Clear list » emptied meanwhile.
    pub(crate) fn of_this_queue(&self, message: &Json) -> bool {
        message.get("epoch").opt_num().is_none_or(|epoch| epoch as usize >= self.scan.epoch)
    }

    /// An import's step (looking for files, reading them): its status at once, its line in the log at most every IMPORT_EVERY, and
    /// a step that ends always written with its last figures (a player's report, 16 December 2026: « 0 files found » while 121
    /// were, then « Reading the games… 1 / 121 » for good). The search's last line takes the reading's total: that is how many it found.
    pub(crate) fn import_progress(&mut self, key: &str, values: Vec<(&str, Arg)>, now: Instant) {
        let values: Vec<(String, Arg)> = values.into_iter().map(|(name, value)| (name.to_string(), value)).collect();
        if let Some((pending, mut figures)) = self.import_pending.take().filter(|(pending, _)| pending != key) {
            if pending == "import_scanning" {
                if let Some((_, total)) = values.iter().find(|(name, _)| name == "total") {
                    figures = vec![("count".to_string(), total.clone())];
                }
            }
            self.log_line(&pending, &figures);
        }
        self.status = (key.to_string(), values.clone());
        match self.import_said {
            None => self.import_said = Some(now),               // the first figures wait: a short import says only its end
            Some(said) if now.duration_since(said) >= IMPORT_EVERY => {
                self.log_line(key, &values);
                self.import_said = Some(now);
                return;
            }
            Some(_) => {}
        }
        self.import_pending = Some((key.to_string(), values));
    }

    /// The import ended: its last step's last figures, if not written yet.
    pub(crate) fn import_end(&mut self) {
        if let Some((key, values)) = self.import_pending.take() {
            self.log_line(&key, &values);
        }
        self.import_said = None;
    }

    pub(super) fn log_line(&mut self, key: &str, values: &[(String, Arg)]) {
        let values: Vec<(&str, Arg)> = values.iter().map(|(name, value)| (name.as_str(), value.clone())).collect();
        let line = self.log_words().f(key, &values);
        if !line.trim().is_empty() {
            self.log.push(&line);
            self.games.log_line(&line);
        }
    }

    /// « The games of one system share their settings », once a run, when the first ROMs join the list: the left panel said it
    /// under an empty list.
    pub(crate) fn shared_to_log(&mut self) {
        if !std::mem::replace(&mut self.shared_said, true) {
            let line = self.log_tr("shared");
            self.log.push(&line);
        }
    }

    pub fn pill_text(&self) -> Option<String> {
        if !self.converting {
            return None;
        }
        let (running, done, total) = self.counts;
        let mut parts = Vec::new();
        if self.paused {
            parts.push(self.tr(if self.held { "paused_word" } else { "pausing_word" }));
        }
        parts.push(self.strings.f("queue_indicator", &[("running", running.into()), ("done", done.into()), ("total", total.into())]));
        let words = parts.join(" · ");
        // how many are done is the card's, under it
        let done = words.rfind(" · ").filter(|_| self.carded.get() && !self.games.reconverting);
        Some(done.map_or(words.clone(), |at| words[..at].to_string()))
    }

    pub fn count_text(&self) -> String {
        let count = self.queue.rows.len();
        format!("{count} ROM{}", if count == 1 { "" } else { "s" })
    }

    pub fn busy(&self) -> bool {
        self.converting || self.scanning.is_some() || self.options.cleaning || self.knowledge.busy
    }

    /// What closing the window must ask first, the most costly first: a room open (leaving ends a match for this player; its yes
    /// closes again), then a running line, then an update. `waiting`: the player already chose to close once the games in hand end.
    pub fn closing(&self, waiting: bool) -> Closing {
        if self.failure.is_some() && !self.ready {
            Closing::Now            // the converter is gone, with what it was doing: its last words are all the window draws, no question
        } else if self.mp.role.is_some() {
            Closing::Room
        } else if self.converting && !waiting {
            Closing::Line
        } else if self.extras.updating {
            Closing::Update
        } else {
            Closing::Now
        }
    }

    /// Rows may be given to the converter: to a new line, or to the running one.
    pub fn may_add(&self) -> bool {
        self.scanning.is_none() && !self.stopping && !self.options.cleaning && !self.knowledge.busy
    }

    /// Games already made may be made again.
    pub fn may_reconvert(&self) -> bool {
        !self.games.looking_up && !self.options.cleaning && !self.stopping && self.scanning.is_none()
    }

    /// A line of the queue runs (not only reconversions of Compiled Games).
    pub fn queue_converting(&self) -> bool {
        self.converting && !self.games.reconverting
    }

    pub fn enabled(&self, btn: Btn) -> bool {
        if !self.ready {
            return false;
        }
        match btn {
            Btn::RomFolders | Btn::OpenFolder | Btn::Discord | Btn::Queue | Btn::Library => true,
            // the queue's own buttons stay in the bar while Options are open, greyed (they only act on the queue)
            Btn::AddRoms | Btn::AddFolder => !self.options_open,
            Btn::Play => self.games.chosen().len() == 1 && self.games.playing.is_none(),
            Btn::ScanGames | Btn::ScanAll | Btn::ScanFolder => !self.games.working,
            Btn::ScanStop => self.games.scan.as_ref().is_some_and(|scan| scan.on && !scan.stopping),
            Btn::GamesStop => self.converting && !self.stopping,
            Btn::NewPaths => !self.converting && !self.options_open && !self.games.new_paths(&self.target).is_empty(),
            // at any time but during a conversion (or a clean-up): a scan or the start's restore is cancelled by it (bridge op_clear)
            Btn::Clear => !self.converting && !self.options.cleaning && !self.knowledge.busy && !self.options_open,
            // while a line runs, « Convert all » adds to it the rows it does not hold yet
            Btn::ConvertAll => self.may_add() && !self.options_open && !self.extras.tools_checking,
            // Options open only while nothing runs (gui_options.show_options); open, the button closes them
            Btn::Options => self.options_open || !self.busy(),
            Btn::Convert => !self.queue.selected.is_empty() && self.scanning.is_none() && !self.stopping && !self.extras.tools_checking,
            Btn::Pause | Btn::Stop => self.converting && !self.stopping,
            Btn::Retry => self.may_add() && !self.extras.tools_checking && !self.queue.failed_keys().is_empty(),
            Btn::Knowledge => !self.busy() && !self.options_open,
            Btn::Board => self.player.available,
            Btn::FrontEnd => true,
            Btn::Sign => self.player.available && !self.busy(),
            Btn::Multiplayer | Btn::Visible | Btn::Phone | Btn::PhoneServe | Btn::Help | Btn::Credits | Btn::Fold | Btn::More | Btn::Columns | Btn::Account => true,
            Btn::LogCopy => !self.log.lines.is_empty(),
            Btn::Reconvert => !self.games.working && self.may_reconvert() && self.games.chosen().iter().any(|game| !game.is_bundle()),
            Btn::MpHost => self.mp.role.is_none() && self.mp.open_ready() && crate::mp_pane::hostable(self).is_some(),
            Btn::MpJoin => self.mp.role.is_none(),
            Btn::Update => !self.extras.updating && !self.busy(),
            Btn::Report => self.sending_available,
        }
    }

    /// The video timing's entries and the chosen one, when one game is selected and the window is free.
    pub fn video_choice(&self) -> Option<(Vec<String>, usize)> {
        let selection = self.queue.selection();
        let [row] = selection[..] else { return None };
        if row.error.is_some() || self.converting {
            return None;
        }
        let system = self.systems.get(&row.system)?;
        let mut entries = vec![self.tr("auto")];
        entries.extend(system.video_modes.iter().map(|mode| mode.to_uppercase()));
        let chosen = row.standard_override.as_ref()
            .and_then(|mode| system.video_modes.iter().position(|known| known == mode)).map_or(0, |at| at + 1);
        Some((entries, chosen))
    }

    /// The « i » beside the console field: what Automatic does, and what Convert all does with what it finds.
    /// The pointer is over the portrait, or over the player's short corner in « Moderne », which holds it.
    pub fn over_portrait(&self) -> bool {
        self.hover == Some(Target::Portrait) || self.modern() && self.hover == Some(Target::Button(Btn::Account))
    }

    /// The portrait animation bought in the shop, while the pointer is over the portrait: how far it is.
    pub fn portrait_play(&self) -> Option<(crate::looks::Effect, f32)> {
        let effect = self.player.looks.effect.filter(|_| self.player.signed && self.over_portrait())?;
        // since the pointer came over it; a picture drawn without that moment (the previews) takes the window's clock
        let over = self.portrait_since.map_or(self.clock.elapsed(), |since| since.elapsed());
        Some((effect, crate::account::effect_at(over.as_secs_f32(), effect.seconds())))
    }

    /// What « Screen » is, whatever the state of its list: the list greyed says nothing by itself.
    pub fn video_info_text(&self) -> String {
        format!("{}\n{}\n\n{}", self.tr("screen_title"), self.tr("screen_explain"), self.tr("tip_video_one_row"))
    }

    pub fn system_info_text(&self) -> String {
        format!("{}\n{}\n\n{}\n{}", self.tr("console_format"), self.tr("tip_console_format"), self.tr("start_all_word"), self.tr("tip_start"))
    }

    /// A line that runs, in one sentence: its state and figures, since when.
    pub(crate) fn running_line(&self) -> String {
        let carded = self.carded.replace(false);        // its figures are wanted here, whatever a card shows beside
        let mut words = self.pill_text().unwrap_or_default();
        self.carded.set(carded);
        if !self.extras.times.elapsed.is_empty() {
            words = format!("{words} · {}", self.extras.times.elapsed);
        }
        words
    }

    pub(crate) fn tooltip_for(&self, target: Target) -> Option<String> {
        let text = match target {
            Target::Wall(crate::wall_draw::WHit::Tool(tool)) => crate::wall_draw::tool_tip(self, tool, self.wall.grid.columns),
            Target::Button(Btn::Update) if self.extras.news() => {
                format!("{}\n\n{}", crate::app::App::news_lines(self).join("\n"), self.tr("tip_check_updates"))
            }
            Target::Button(Btn::Multiplayer) if self.mp.role.is_some() && !self.mp_shown() => {
                format!("{}\n{}", self.tr("mp_title"), self.tr("mp_room_kept"))
            }
            // « Moderne »: what goes on, said on the part it belongs to, from every page and with the bar folded
            Target::Button(btn @ (Btn::Queue | Btn::Library)) if self.modern() => {
                let (name, tip) = (if btn == Btn::Queue { "start_word" } else { "compiled_games" }, btn.words(false).1);
                let running = if self.converting && (btn == Btn::Library) == self.games.reconverting { self.running_line() } else { String::new() };
                let pad = self.strings.f("pad_tip", &[("buttons", btn.pad_buttons().unwrap_or_default().into())]);
                [self.tr(name), running, self.tr(tip), pad].into_iter().filter(|line| !line.is_empty()).collect::<Vec<_>>().join("\n")
            }
            Target::Button(Btn::Fold) => self.tr(if self.bar_folded.get() { "bar_open" } else { "bar_close" }),
            Target::Button(Btn::More) if self.extras.news() && self.enabled(Btn::Update) => format!("{}\n{}", self.tr("more_word"), crate::app::App::news_lines(self).join("\n")),
            Target::Button(Btn::NewPaths) if self.modern() => {
                let many = self.games.new_paths(&self.target).len();
                let count = if many > 0 { format!(" · {many}") } else { String::new() };
                format!("{}{count}\n{}", self.tr("new_paths_word"), self.tr("tip_recompile_new_paths"))
            }
            Target::Button(Btn::Account) => std::iter::once(self.player.shown_name(self)).chain([self.player.details(self)]).chain(self.player.notes(self)).filter(|line| !line.is_empty()).collect::<Vec<_>>().join("\n"),
            Target::Button(Btn::ScanGames) if self.scan_machine().is_some() => format!("{}\n{}", self.scan_name(), self.tr("tip_scan_system")),
            Target::Button(btn) => {
                let (name, tip) = btn.words(self.paused);
                let mut tip = self.tr(tip);
                // the pad's button for it, outside the front-end (wall_app.pad_event): one short line, button names as printed
                if let Some(buttons) = btn.pad_buttons() {
                    tip = format!("{tip}\n{}", self.strings.f("pad_tip", &[("buttons", buttons.into())]));
                }
                match name {
                    Some(name) => format!("{}\n{tip}", self.tr(name).trim_end_matches('…')),
                    None => tip,
                }
            }
            Target::SystemField => format!("{}\n{}", crate::view::system_display(self)[0], self.tr("tip_console_format")),
            Target::SystemInfo => self.system_info_text(),
            Target::VideoInfo => self.video_info_text(),
            Target::FormatField => format!("{}\n{}", crate::phone::format_display(self)[0], self.tr("tip_format")),
            Target::LanguageField => format!("{}\n{}", self.tr("language"), self.tr("tip_language")),
            Target::VideoField => {
                let key = if self.converting { "tip_video_busy" } else if self.queue.selected.len() != 1 { "tip_video_one_row" } else { "tip_video_timing" };
                format!("{}\n{}", crate::view::video_display(self)[0], self.tr(key))
            }
            Target::Portrait if self.player.available => self.tr(if self.player.signed { "tip_portrait" } else { "tip_account" }),
            Target::Wordmark => self.tr("tip_home"),
            Target::StripCancel => self.tr("knowledge_cancel"),
            // the line's words, whole: a failure's reason above all
            Target::StripPhone => format!("{}\n{}", self.strip.shown()?.text, self.tr("phone_work_tip")),
            Target::PlayerLines => self.player.details(self),
            Target::TipArrow => self.tr("daily_tip_next"),
            Target::Grip(crate::grip::Grip::Card) if self.games.card_closed => self.tr("card_show"),
            // what the time left is worth: the reference PC, the other players' paths, the running line's own words
            Target::Doing => self.doing().map(|doing| doing.words).unwrap_or_default(),
            Target::CardCore => crate::games::core_tip(self, self.games.game(self.games.card.key.as_deref()?)?)?,
            // (« Moderne » can show its picture alone)
            Target::GFavorites if self.modern() => self.tr("favorites_only"),
            Target::TimeInfo => [self.clock_line(), &self.extras.estimate].into_iter().filter(|text| !text.is_empty()).collect::<Vec<_>>().join("\n\n"),
            _ => return None,
        };
        // a grey button says why, whatever its words
        let why = if let Target::Button(btn) = target { self.why_grey(btn) } else { None };
        let text = why.map_or(text.clone(), |why| format!("{text}\n{why}"));
        (!text.trim().is_empty()).then_some(text)
    }
}
