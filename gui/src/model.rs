//! The queue as the window holds it: its rows (what the bridge identified, and what each conversion gave), their order, the
//! selection and the sort; and the log's lines. The texts of a row are made when it is drawn, in the current language.

use crate::i18n::{Arg, Strings};
use crate::json::Json;
use std::collections::{HashMap, HashSet, VecDeque};

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Column {
    Title,
    /// The ROM's file name and its folder (asked for by a contributor; Arthur, 22 December 2026).
    File,
    System,
    Video,
    Size,
    Cover,
    /// « R »: already reported to the maintainer (thin, Arthur, 15 December 2026).
    Report,
    Status,
}

pub const COLUMNS: [Column; 8] = [Column::Title, Column::File, Column::System, Column::Video, Column::Size, Column::Cover, Column::Report, Column::Status];

/// The « R » column's width, and its least.
pub const REPORT_WIDTH: f32 = 28.0;

impl Column {
    /// What a caption without a key says, the same in every language.
    pub fn letters(self) -> &'static str {
        if self == Column::Report { "R" } else { "ROM" }
    }

    /// The caption's key (None: `letters`), the design width and whether it takes the room left. Together they fill the list of the
    /// window at its first size (1120), where none is cut down.
    pub fn caption(self) -> (Option<&'static str>, i32, bool) {
        match self {
            Column::Title => (Some("game"), 197, true),
            Column::File => (Some("queue_file"), 197, true),
            Column::System => (Some("console"), 109, false),
            Column::Video => (Some("video_timing"), 121, false),
            Column::Size => (None, 70, false),
            Column::Cover => (Some("cover"), 78, false),
            Column::Report => (None, REPORT_WIDTH as i32, false),
            Column::Status => (Some("conversion"), 134, true),
        }
    }
}

impl crate::columns::ListColumn for Column {
    const ALL: &'static [Column] = &COLUMNS;
    const FORMER: [&'static str; 7] = ["title", "system", "video", "size", "cover", "report", "status"];
    const SPARE: &'static [&'static str] = &["file", "cover", "video", "size", "report", "system"];

    fn name(self) -> &'static str {
        match self {
            Column::Title => "title",
            Column::File => "file",
            Column::System => "system",
            Column::Video => "video",
            Column::Size => "size",
            Column::Cover => "cover",
            Column::Report => "report",
            Column::Status => "status",
        }
    }

    fn design(self) -> (f32, bool, f32) {
        let (_, width, stretch) = self.caption();
        (width as f32, stretch, if self == Column::Report { REPORT_WIDTH } else { 60.0 })
    }

    fn words(self) -> &'static str {
        match self {
            Column::Size => "column_size",
            Column::Report => "report_mark",
            _ => self.caption().0.unwrap_or("conversion"),
        }
    }
}

#[derive(Clone, Debug, Default)]
pub struct System {
    pub id: String,
    pub label: String,
    pub name: String,
    pub video_modes: Vec<String>,
    pub fallback_display: String,
    /// The console can host a multiplayer session (session_capable).
    pub session: bool,
    /// Its games can go into a bundle (SystemProfile.bundle_home).
    pub bundles: bool,
    /// Where the console keeps a game memory Knowledge › Game memory can list (None: it keeps none the window reads).
    pub memory: Option<crate::memory::Layout>,
    /// (a handheld with one set of controls, its link cable proven): multiplayer_services.handheld.
    pub handheld: (bool, bool),
    /// Its family (console_menu.FAMILIES): home, handheld, arcade, computer or adventure.
    pub family: String,
    /// Its maker (console_menu.MAKER), its sub-heading inside the family; empty for none.
    pub maker: String,
    /// A word on it in the lists, as a tooltip (console_menu.MACHINE_TIPS); empty for none.
    pub tip: String,
    /// Its cores as the converter names them, one alone included (machine_cores.names).
    pub cores: Vec<CoreName>,
}

/// One core: its name in a row, its name with whose it is, and for one of our own what it is in a few words (a string's key, or empty) and the
/// projects whose work is in it.
#[derive(Clone, Debug, Default)]
pub struct CoreName {
    pub name: String,
    pub label: String,
    pub about: String,
    pub parts: Vec<String>,
}

impl CoreName {
    pub fn list(cores: &Json) -> Vec<CoreName> {
        let text = |core: &Json, key: &str| core.get(key).str().to_string();
        cores.arr().iter().map(|core| CoreName { name: text(core, "name"), label: text(core, "label"), about: text(core, "about"),
                                                 parts: core.get("parts").arr().iter().map(|part| part.str().to_string()).collect() }).collect()
    }
}

/// The headings of a list of machines shown by family: (the entry each family starts at, its words), for `Dropdown::groups`.
/// `ids` are the machines of the list in its order, after `offset` entries of its own (« Automatic », « All systems »).
pub fn family_groups(systems: &std::collections::HashMap<String, System>, ids: &[String], offset: usize,
                     strings: &crate::i18n::Strings) -> Vec<(usize, String)> {
    let mut groups = Vec::new();
    let mut last = "";
    for (at, id) in ids.iter().enumerate() {
        let family = systems.get(id).map_or("", |system| system.family.as_str());
        if !family.is_empty() && family != last {
            groups.push((offset + at, strings.t(&format!("family_{family}"))));
        }
        last = family;
    }
    groups
}

/// The makers' sub-headings of the same list (`Dropdown::makers`): one where the maker changes inside a family (Arthur, 16 December
/// 2026: Capcom, Konami, Sega and SNK under Arcade), none for a machine without one.
pub fn maker_groups(systems: &std::collections::HashMap<String, System>, ids: &[String], offset: usize) -> Vec<(usize, String)> {
    let mut makers = Vec::new();
    let mut last = ("", "");
    for (at, id) in ids.iter().enumerate() {
        let here = systems.get(id).map_or(("", ""), |system| (system.family.as_str(), system.maker.as_str()));
        if !here.1.is_empty() && here != last {
            makers.push((offset + at, here.1.to_string()));
        }
        last = here;
    }
    makers
}

/// The tooltips of the same list's machines (`Dropdown::tips`).
pub fn machine_tips(systems: &std::collections::HashMap<String, System>, ids: &[String], offset: usize) -> Vec<(usize, String)> {
    ids.iter().enumerate().filter_map(|(at, id)| systems.get(id).filter(|system| !system.tip.is_empty()).map(|system| (offset + at, system.tip.clone())))
        .collect()
}

#[derive(Clone, Debug)]
pub struct Row {
    pub key: String,
    pub path: String,
    /// The discs of a set the converter grouped: `path` is then the playlist it wrote among its own files.
    pub files: Vec<String>,
    pub title: String,
    pub system: String,
    pub size: u64,
    pub error: Option<String>,
    pub refusal: Option<String>,
    pub video_hint: Option<String>,
    pub standard_override: Option<String>,
    pub sha256: String,
    /// Which game of a file holding several (two games of one archive share a path).
    pub variant: String,
    pub cover: bool,
    /// The status key the row shows: waiting, converting, created, error, ... (i18n keys).
    pub status: String,
    pub result: Json,
    /// While it converts: its clock against its usual time (the converter's `clock` events).
    pub clock: String,
    /// Already reported (retrorecomp/reports_sent.py): « sent », « old » (with an earlier version), or empty.
    pub reported: String,
    /// Made for Android too, as the player chose; where its Android version stands (waiting, making, ready, failed; '' none) and why it failed.
    pub android: bool,
    pub android_state: String,
    pub android_why: String,
}

#[derive(Clone, Copy, PartialEq, Eq)]
pub enum Tint {
    Normal,
    Success,
    Error,
    Muted,
}

impl Row {
    pub fn from_json(value: &Json) -> Row {
        let text = |key: &str| value.get(key).opt_str().filter(|text| !text.is_empty()).map(str::to_string);
        let mut row = Row {
            key: value.get("key").str().to_string(),
            path: value.get("path").str().to_string(),
            files: value.get("files").arr().iter().map(|file| file.str().to_string()).collect(),
            title: value.get("title").str().to_string(),
            system: value.get("system").str().to_string(),
            size: value.get("size").num().max(0.0) as u64,
            error: text("error"),
            refusal: text("refusal"),
            video_hint: text("video_hint"),
            standard_override: text("standard_override"),
            sha256: value.get("sha256").str().to_string(),
            variant: value.get("variant").str().to_string(),
            cover: value.get("cover").bool(),
            status: value.get("status").str().to_string(),
            result: value.get("result").clone(),
            clock: String::new(),
            reported: value.get("reported").str().to_string(),
            android: false,
            android_state: String::new(),
            android_why: String::new(),
        };
        row.take_android(value);
        row
    }

    /// What the converter says of its Android version, whole: what is absent is so.
    pub fn take_android(&mut self, value: &Json) {
        self.android = value.get("android").bool();
        self.android_state = value.get("android_state").str().to_string();
        self.android_why = value.get("android_why").str().to_string();
    }

    /// Where the player finds the game: its file, the archive it is in, the first disc of a set grouped here.
    pub fn place(&self) -> &str {
        self.files.first().unwrap_or(&self.path).trim()
    }

    pub fn file_name(&self) -> &str {
        self.path.rsplit(['/', '\\']).next().unwrap_or(&self.path)
    }

    pub fn tint(&self) -> Tint {
        if self.error.is_some() {
            return Tint::Error;
        }
        match self.result.get("status").str() {
            "error" | "unrecognized" => Tint::Error,
            "skipped" => Tint::Normal,                  // left as it is, on purpose (a file of another system has its `error`)
            "success" | "existing" | "current" => Tint::Success,
            "stopped" => Tint::Muted,
            _ => Tint::Normal,
        }
    }

    /// The status key a conversion's result gives (gui_conversion.drain's 'result').
    pub fn status_of(result: &Json) -> String {
        let status = result.get("status").str();
        let mut key = match status {
            "success" => "created",
            "error" | "stopped" | "duplicate" | "unrecognized" | "skipped" | "existing" | "current" | "measured" => status,
            _ => "error",
        };
        if status == "success" && result.get("conversion_stage").str() == "experimental" {
            key = "created_experimental";
        }
        if status == "success" && !result.get("route_verdict").is_null() {
            key = "created_look";
        }
        if result.get("pending_install").bool() {
            key = "pending_install";
        }
        key.to_string()
    }
}

/// The reason of a game left as it is, on its row: whole in every language (test below).
const LEFT_LIMIT: usize = 100;

pub fn short_error(message: &str, limit: usize) -> String {
    let line = message.lines().map(str::trim).find(|line| !line.is_empty()).unwrap_or("");
    if line.chars().count() <= limit {
        return line.to_string();
    }
    let cut: String = line.chars().take(limit - 1).collect();
    format!("{}…", cut.trim_end())
}

#[derive(Default)]
pub struct Queue {
    pub rows: Vec<Row>,              // in the shown order
    pub selected: HashSet<String>,
    pub anchor: Option<usize>,       // where a Shift-click range starts
    pub sort: Option<(Column, bool)>,
}

impl Queue {
    pub fn index_of(&self, key: &str) -> Option<usize> {
        self.rows.iter().position(|row| row.key == key)
    }

    pub fn get_mut(&mut self, key: &str) -> Option<&mut Row> {
        self.rows.iter_mut().find(|row| row.key == key)
    }

    pub fn selection(&self) -> Vec<&Row> {
        self.rows.iter().filter(|row| self.selected.contains(&row.key)).collect()
    }

    pub fn selected_keys(&self) -> Vec<String> {
        self.selection().into_iter().map(|row| row.key.clone()).collect()
    }

    pub fn get(&self, key: &str) -> Option<&Row> {
        self.rows.iter().find(|row| row.key == key)
    }

    pub fn failed_keys(&self) -> Vec<String> {
        self.rows.iter().filter(|row| row.status == "error" || row.status == "stopped").map(|row| row.key.clone()).collect()
    }

    pub fn remove(&mut self, keys: &HashSet<String>) {
        self.rows.retain(|row| !keys.contains(&row.key));
        self.selected.retain(|key| !keys.contains(key));
        self.anchor = None;
    }

    /// Put the rows in the chosen order: by title, then (stable) by the column, reversed on a second click. Nothing when no
    /// column was clicked.
    pub fn apply_sort(&mut self, texts: impl Fn(&Row, Column) -> String) {
        let Some((column, reverse)) = self.sort else { return };
        self.rows.sort_by_cached_key(|row| row.title.to_lowercase());
        if column == Column::Title {
            if reverse {
                self.rows.reverse();
            }
            return;
        }
        if column == Column::Size {
            self.rows.sort_by_key(|row| row.size);
        } else {
            self.rows.sort_by_cached_key(|row| texts(row, column).to_lowercase());
        }
        if reverse {
            // stable: equal values keep the titles' order
            let mut groups: Vec<Vec<Row>> = Vec::new();
            for row in std::mem::take(&mut self.rows) {
                let same = groups.last().is_some_and(|group| {
                    let last = &group[0];
                    if column == Column::Size { last.size == row.size } else { texts(last, column).to_lowercase() == texts(&row, column).to_lowercase() }
                });
                if same {
                    groups.last_mut().unwrap().push(row);
                } else {
                    groups.push(vec![row]);
                }
            }
            self.rows = groups.into_iter().rev().flatten().collect();
        }
        self.anchor = None;
    }
}

/// The log's lines: the panel keeps the last LOG_KEEP, the session all of them (problem reports, later).
pub const LOG_KEEP: usize = 5000;

#[derive(Default)]
pub struct Log {
    pub lines: VecDeque<String>,
    pub scroll: usize,       // lines from the bottom (0: follows the end)
    pub welcome: Option<crate::welcome::Welcome>,   // played while the log is empty; the first line sets it in the log (`head`)
    pub head: Option<Head>,  // the welcome set at the top of the log: its logo, version line and message, the other lines after it
    pub dropped: usize,      // lines that left the panel, so that a selection keeps its text (logview.rs)
    pub selection: Option<(crate::logview::Pos, crate::logview::Pos)>,
    pub focused: bool,       // clicked last: Ctrl+A selects its text
    /// Each line's time of day in seconds (UTC), beside `lines` (None: the welcome's, an empty line), shown in the log's margin while
    /// `timed` (Options › « Times in the log », off by default; Zungaru, 17 December 2026).
    pub stamps: VecDeque<Option<u32>>,
    pub timed: bool,
    /// Seconds east of UTC, the converter's (`utc_offset`): the local time without a time-zone crate.
    pub utc_offset: i64,
}

/// « 14:05:09 ».
pub fn clock_text(seconds: u32) -> String {
    format!("{:02}:{:02}:{:02}", seconds / 3600 % 24, seconds / 60 % 60, seconds % 60)
}

/// The welcome once it rests at the top of the log (Arthur, 16 December 2026: the logo, the version line, then the developer's
/// message; every other line after it, in order, never above it nor in its middle). Line numbers count from the session's
/// first (as logview::Pos).
#[derive(Clone, Debug, PartialEq)]
pub struct Head {
    pub logo: usize,             // its first line; the logo's lines follow
    pub message: Option<usize>,  // the developer's message, when it came
    pub offline: bool,           // the message is « not connected »
    pub end: usize,              // the first line after it
}

impl Head {
    pub fn is_logo(&self, line: usize) -> bool {
        (self.logo..self.logo + crate::welcome::LOGO.len()).contains(&line)
    }
}

impl Log {
    /// The welcome set in the log as its first lines, played to its end: at the first line written after it, or at once when lines
    /// came before it. What it had of the message comes with it; a message that comes later joins it (`late_news`).
    fn freeze(&mut self) {
        let Some(welcome) = self.welcome.take() else { return };
        let mut block: Vec<String> = crate::welcome::LOGO.iter().map(|row| row.trim_end().to_string()).collect();
        block.push(welcome.subtitle.clone());
        let news = welcome.news().cloned();
        if let Some(news) = &news {
            block.push(String::new());
            block.push(news.line());
        }
        let count = block.len();
        self.stamps.resize(self.lines.len(), None);
        for (at, line) in block.into_iter().enumerate() {
            self.lines.insert(at, line);
            self.stamps.insert(at, None);
        }
        let start = self.dropped;
        self.head = Some(Head { logo: start, message: news.as_ref().map(|_| start + count - 1), offline: news == Some(crate::welcome::News::Offline),
                                end: start + count });
        self.selection = None;
    }

    /// The welcome of this start: played while nothing is written yet; lines already there (the services wrote first), set above
    /// them at once.
    pub fn welcome_at_start(&mut self, welcome: crate::welcome::Welcome) {
        self.welcome = Some(welcome);
        if !self.lines.is_empty() {
            self.freeze();
        }
    }

    /// The developer's message, fetched online: the playing welcome types it; a welcome already set in the log takes it at its
    /// own place, under the version line, never under the lines written since.
    pub fn late_news(&mut self, news: Option<crate::welcome::News>, now: std::time::Instant) {
        let Some(news) = news else { return };
        if let Some(welcome) = &mut self.welcome {
            welcome.set_news(Some(news), now);
            return;
        }
        let Some(head) = self.head.as_mut().filter(|head| head.message.is_none() && head.logo >= self.dropped) else { return };
        let at = head.end - self.dropped;
        self.stamps.resize(self.lines.len(), None);
        self.lines.insert(at, news.line());
        self.lines.insert(at, String::new());
        self.stamps.insert(at, None);
        self.stamps.insert(at, None);
        (head.message, head.offline, head.end) = (Some(head.end + 1), news == crate::welcome::News::Offline, head.end + 2);
        self.selection = None;
    }

    pub fn push(&mut self, text: &str) {
        self.freeze();
        self.stamps.resize(self.lines.len(), None);
        let now = self.now();
        for line in text.split('\n') {
            self.stamps.push_back((!line.trim().is_empty()).then_some(now));
            self.lines.push_back(line.to_string());
            if self.scroll > 0 {
                self.scroll += 1;
            }
        }
        while self.lines.len() > LOG_KEEP {
            self.lines.pop_front();
            self.stamps.pop_front();
            self.dropped += 1;
        }
    }

    /// The time of day now in UTC, in seconds: shown local by the offset the converter gives (lines written before it said it too).
    fn now(&self) -> u32 {
        let utc = std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |since| since.as_secs());
        (utc % 86_400) as u32
    }

    /// The local time line `index` was written at, None for a line without one.
    pub fn stamp(&self, index: usize) -> Option<u32> {
        let utc = self.stamps.get(index).copied().flatten()?;
        Some((i64::from(utc) + self.utc_offset).rem_euclid(86_400) as u32)
    }
    /// The lines go (a new line of conversions); the welcome stays at the top, as it rests there.
    pub fn clear(&mut self) {
        let kept = match &self.head {
            Some(head) if head.logo == self.dropped => head.end - head.logo,
            _ => 0,
        };
        if kept == 0 {
            self.head = None;
            self.dropped += self.lines.len();
        }
        self.selection = None;
        self.lines.truncate(kept);
        self.stamps.truncate(kept);
        self.scroll = 0;
    }
}

/// The texts of the queue's rows (gui_queue: the values of a row; drain: the status after a result).
pub struct RowTexts<'a> {
    pub strings: &'a Strings,
    pub systems: &'a HashMap<String, System>,
}

impl RowTexts<'_> {
    pub fn system_name(&self, row: &Row) -> String {
        if let Some(system) = self.systems.get(&row.system) {
            return system.name.clone();
        }
        // A file that is no machine's but is known for what it is (an audio CD) is named: `<refusal>_system`.
        let named = row.refusal.as_ref().map(|refusal| format!("{refusal}_system")).filter(|key| self.strings.has(key));
        self.strings.t(named.as_deref().unwrap_or("unknown_console"))
    }

    /// gui_queue.video_display.
    pub fn video(&self, row: &Row) -> String {
        let Some(hint) = row.video_hint.as_deref().filter(|_| row.error.is_none()) else { return "-".into() };
        match row.system.as_str() {
            "cps1" | "cps2" => return "Arcade 59.64 Hz".into(),
            "konami" => return "Arcade 59.19 Hz".into(),
            "ng" => return "MVS · Europe".into(),
            _ => {}
        }
        if let Some(chosen) = &row.standard_override {
            return self.strings.f("video_selected", &[("standard", chosen.to_uppercase().into())]);
        }
        if let Some(standard) = row.result.get("video_standard").opt_str().filter(|text| !text.is_empty()) {
            return standard.to_uppercase();
        }
        self.strings.f("video_guess", &[("standard", hint.to_uppercase().into())])
    }

    pub fn size(&self, row: &Row) -> String {
        // a disc in megabytes: « 312000 KB » was cut in its column
        let (key, unit) = if row.size >= 100_000 * 1024 { ("size_mb", 1024 * 1024) } else { ("size", 1024) };
        if row.size == 0 { "-".into() } else { self.strings.f(key, &[("value", ((row.size / unit) as usize).into())]) }
    }

    pub fn cover(&self, row: &Row) -> String {
        self.strings.t(if row.cover { "chosen" } else { "auto" })
    }

    /// 'Same ROM as …' naming the other file when both share a display title (gui_reports.same_rom_text).
    pub fn same_rom(&self, row: &Row, rows: &[Row]) -> String {
        let mut name = row.result.get("duplicate_of").display();
        if row.title.to_lowercase() == name.to_lowercase() {
            if let Some(other) = rows.iter().find(|other| other.key != row.key && other.sha256 == row.sha256
                                                   && other.system == row.system && other.status != "duplicate") {
                name = other.file_name().to_string();
            }
        }
        self.strings.f("same_rom", &[("title", name.into())])
    }

    pub fn status(&self, row: &Row, rows: &[Row]) -> String {
        if let Some(refusal) = &row.refusal {
            if self.strings.has(refusal) {
                return self.strings.t(refusal);
            }
        }
        if row.status == "duplicate" && !row.result.get("same_game_as").is_null() {
            // the same game converted from another file (same_game.py): another ROM, the same game
            return self.strings.f("same_game", &[("title", row.result.get("duplicate_of").display().into())]);
        }
        if row.status == "duplicate" && !row.result.get("duplicate_of").is_null() {
            return self.same_rom(row, rows);
        }
        if row.status == "converting" && !row.clock.is_empty() {
            return row.clock.clone();
        }
        if row.status == "skipped" && row.error.is_none() && !row.result.get("message").str().is_empty() {
            // a game the converter leaves untouched on purpose: why, never « Different system »
            return format!("{}: {}", self.strings.t("left_as_is"), short_error(row.result.get("message").str(), LEFT_LIMIT));
        }
        let mut text = self.strings.t(&row.status);
        if matches!(row.status.as_str(), "created" | "created_look" | "created_experimental" | "pending_install" | "current" | "existing") {
            // The core it runs on, where it could be taken for another: right after the first word, since the column is cut at its end.
            match (row.result.get("core").str(), row.status.as_str()) {
                ("", _) => {}
                (core, "created_experimental") => text = format!("{} · {core} · {}", self.strings.t("created"), self.strings.t("option_core_experimental")),
                (core, _) => text = format!("{text} · {core}"),
            }
            for id in row.result.get("missing_hardware").arr() {
                text = format!("{text} · {}", self.strings.t(&format!("missing_{}", id.str())));
            }
            if !row.result.get("own_bios_scores").is_null() {
                text = format!("{text} · {}", self.strings.t("ng_scores_waiting"));     // there only while they wait (batch.py)
            }
        }
        if row.status == "error" {
            let message = row.result.get("message").display();
            if !message.trim().is_empty() {
                text = format!("{text}: {}", short_error(&message, 90));
            }
        }
        text
    }

    pub fn column(&self, row: &Row, column: Column, rows: &[Row]) -> String {
        match column {
            Column::Title => row.title.clone(),
            Column::File => crate::text::split_path(row.place()).1.to_string(),
            Column::System => self.system_name(row),
            Column::Video => self.video(row),
            Column::Size => self.size(row),
            Column::Cover => self.cover(row),
            Column::Report => if row.reported.is_empty() { String::new() } else { "R".into() },
            Column::Status => self.status(row, rows),
        }
    }

    /// What the one selected row says under the status (gui_queue.selection_changed).
    pub fn detail(&self, row: &Row, rows: &[Row]) -> String {
        let result = &row.result;
        let strings = self.strings;
        let mut text = row.error.clone().or_else(|| result.get("message").opt_str().filter(|t| !t.is_empty()).map(str::to_string))
            .unwrap_or_else(|| row.place().to_string());
        match result.get("status").str() {
            "duplicate" if !result.get("same_game_as").is_null() =>
                text = strings.f("same_game", &[("title", result.get("duplicate_of").display().into())]),
            "duplicate" if !result.get("duplicate_of").is_null() => text = self.same_rom(row, rows),
            "existing" => text = strings.t("existing"),
            _ => {}
        }
        if result.get("status").str() == "success" && result.get("from_library").bool() {
            // found through the library index: no figures were read, so none is shown (never a made-up « 0 % »)
            text = strings.t("existing");
        } else if result.get("status").str() == "success" {
            let comparison = result.get("reference_vdp_trace_match");
            let opcodes = self.systems.get(&row.system).is_some_and(|system| system.fallback_display == "opcodes");
            if opcodes {
                text = strings.f("fallback16", &[("opcodes", result.get("main_interpreted_opcodes").num().into()),
                                                 ("audio_opcodes", result.get("audio_interpreted_opcodes").num().into())]);
                let device = result.get("device");
                if !device.is_null() && (device.get("instructions").bool() || device.get("mode").str() == "interpreted") {
                    text += &format!(" · {}", strings.f("fallback_device", &[
                        ("chip", device.get("chip").display().to_uppercase().into()),
                        ("instructions", device.get("instructions").num().into()),
                        ("per_frame", device.get("per_frame").num().into())]));
                }
                for extra in self.other_processors(result) {
                    text += &format!(" · {extra}");
                }
            } else if result.get("interpreter_percent").is_null() || comparison.is_null() {
                text = strings.f("fallback_cycles", &[("cycles", result.get("interpreter_cycles").num().into())]);
            } else {
                let compared = strings.t(if comparison.bool() { "vdp_equal" } else { "vdp_different" });
                text = strings.f("fallback", &[("percent", result.get("interpreter_percent").num().into()), ("comparison", compared.into())]);
            }
            if result.get("ram_one_by_one_instructions").bool() {
                text += &format!(" · {}", strings.f("ram_one_by_one", &[("count", result.get("ram_one_by_one_instructions").num().into())]));
            }
            let found = result.get("route_verdict");
            if !found.is_null() {
                let kind = format!("route_verdict_{}", found.get("kind").str());
                text = format!("{} · {text}", strings.f(&kind, &[("log", Arg::S(found.get("routes").display()))]));
                if found.get("interpreted_percent").bool() {
                    text += &format!(" · {}", strings.f("route_verdict_interpreted", &[("percent", found.get("interpreted_percent").num().round().into())]));
                }
                if found.get("tracks_guessed").bool() {
                    text += &format!(" · {}", strings.t("route_verdict_tracks_guessed"));
                }
            }
        }
        // What the game needs and is not emulated comes first: the line is cut at its end.
        for id in result.get("missing_hardware").arr().iter().rev() {
            text = format!("{} · {text}", strings.t(&format!("missing_{}_detail", id.str())));
        }
        format!("{text} · {}", self.video(row))
    }

    fn other_processors(&self, result: &Json) -> Vec<String> {
        let names = |arch: &str| match arch {
            "m68000" => "68000".to_string(),
            "z80" => "Z80".to_string(),
            "sh2" => "SH-2".to_string(),
            "v60" => "V60".to_string(),
            other => other.to_string(),
        };
        let mut lines = Vec::new();
        for (number, (_, cpu)) in result.get("other_cpus").obj().iter().enumerate() {
            lines.push(self.strings.f("fallback_other_cpu", &[("number", (number + 2).into()), ("name", names(cpu.get("arch").str()).into()),
                                                               ("opcodes", cpu.get("interpreted_opcodes").num().into())]));
        }
        for (chip, count) in result.get("emulated_processors").obj() {
            let count = if count.is_null() { "?".to_string() } else { count.display() };
            lines.push(self.strings.f("emulated_chip", &[("chip", chip.as_str().into()), ("count", count.into())]));
        }
        lines
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The log's times (Zungaru, 17 December 2026): each written line keeps its time, shown local by the converter's offset (given
    /// after the first lines too); the welcome's lines and empty ones have none, and the times follow the lines that leave.
    #[test]
    fn every_line_written_keeps_its_time() {
        let mut log = Log::default();
        log.push("first\n\nthird");
        assert_eq!(log.stamps.len(), log.lines.len());
        let (first, empty) = (log.stamp(0).expect("a time"), log.stamp(1));
        assert!(empty.is_none());
        log.utc_offset = 3600;
        assert_eq!(log.stamp(0), Some((first + 3600) % 86_400), "the converter's time zone, given later");
        log.utc_offset = -7200;
        assert_eq!(log.stamp(0), Some((first + 86_400 - 7200) % 86_400));
        assert_eq!(clock_text(3600 * 14 + 60 * 5 + 9), "14:05:09");
        for index in 0..LOG_KEEP {
            log.push(&format!("line {index}"));
        }
        assert_eq!((log.lines.len(), log.stamps.len()), (LOG_KEEP, LOG_KEEP));
        log.clear();
        assert_eq!(log.stamps.len(), log.lines.len());
    }

    /// The log as its lines, the welcome's logo shown as « LOGO ».
    fn read(log: &Log) -> Vec<String> {
        let mut lines: Vec<String> = Vec::new();
        for (index, line) in log.lines.iter().enumerate() {
            if log.head.as_ref().is_some_and(|head| head.is_logo(log.dropped + index)) {
                if lines.last().map(String::as_str) != Some("LOGO") {
                    lines.push("LOGO".into());
                }
            } else {
                lines.push(line.clone());
            }
        }
        lines
    }

    #[test]
    fn the_welcome_stays_on_top_and_every_line_follows_it_in_order() {
        // Arthur, 16 December 2026: the logo, the version line, then « Message from the developer »; every status line after them,
        // in order, never above them nor in their middle: at a fresh start, after a new line of conversions, a message coming late
        use crate::welcome::{News, Welcome, PREFIX};
        let now = std::time::Instant::now();
        let welcome = || Welcome::new("v1.15.2 · Windows version — Add ROMs".into());
        let message = format!("{PREFIX}Hello");
        // a fresh start: the welcome plays, the first line sets it at the top, the message fetched later joins it there
        let mut log = Log::default();
        log.welcome_at_start(welcome());
        log.push("116 ROMs added.");
        log.push("One system, one set of settings.");
        assert_eq!(read(&log), ["LOGO", "v1.15.2 · Windows version — Add ROMs", "116 ROMs added.", "One system, one set of settings."]);
        log.late_news(Some(News::Message("Hello".into())), now);
        log.push("Conversion started.");
        assert_eq!(read(&log), ["LOGO", "v1.15.2 · Windows version — Add ROMs", "", message.as_str(), "116 ROMs added.",
                                "One system, one set of settings.", "Conversion started."], "the late message under the version line");
        log.late_news(Some(News::Offline), now);
        assert_eq!(read(&log).len(), 7, "one message only");
        // a new line of conversions: its lines go, the welcome stays on top
        log.clear();
        log.push("Converting 3 games.");
        assert_eq!(read(&log), ["LOGO", "v1.15.2 · Windows version — Add ROMs", "", message.as_str(), "Converting 3 games."]);
        // the message known before the first line, and lines the services wrote before the welcome came
        let mut log = Log::default();
        let mut playing = welcome();
        playing.set_news(Some(News::Message("Hello".into())), now);
        log.welcome_at_start(playing);
        log.push("Ready.");
        assert_eq!(read(&log), ["LOGO", "v1.15.2 · Windows version — Add ROMs", "", message.as_str(), "Ready."]);
        let mut log = Log::default();
        log.push("Base updated.");
        log.welcome_at_start(welcome());
        log.push("116 ROMs added.");
        log.late_news(Some(News::Offline), now);
        assert_eq!(read(&log), ["LOGO", "v1.15.2 · Windows version — Add ROMs", "", "Not connected to the Internet.", "Base updated.",
                                "116 ROMs added."], "written before the welcome: still under it");
        assert_eq!(log.head.as_ref().map(|head| head.offline), Some(true));
        // the home reset (the header's wordmark) brings the log back to its end and leaves its order alone
        let mut ui = crate::app::Ui::new();
        let before = read(&log);
        (ui.log, ui.log_hidden) = (log, true);
        ui.log.scroll = 3;
        ui.home_parts();
        assert_eq!((read(&ui.log), ui.log.scroll), (before, 0));
    }

    fn row(key: &str, title: &str, size: u64) -> Row {
        Row { key: key.into(), path: format!("/roms/{title}.sms"), files: Vec::new(), title: title.into(), system: "sms".into(), size, error: None,
              refusal: None, video_hint: Some("ntsc".into()), standard_override: None, sha256: String::new(), variant: String::new(), cover: false,
              status: "waiting".into(), result: Json::Null, clock: String::new(), reported: String::new(),
              android: false, android_state: String::new(), android_why: String::new() }
    }

    #[test]
    fn sorting_is_stable_on_titles_and_reverses() {
        let mut queue = Queue { rows: vec![row("a", "beta", 2), row("b", "Alpha", 2), row("c", "gamma", 1)], ..Default::default() };
        queue.sort = Some((Column::Size, false));
        queue.apply_sort(|row, _| row.size.to_string());
        assert_eq!(queue.rows.iter().map(|r| r.key.as_str()).collect::<Vec<_>>(), ["c", "b", "a"]);
        queue.sort = Some((Column::Size, true));
        queue.apply_sort(|row, _| row.size.to_string());
        assert_eq!(queue.rows.iter().map(|r| r.key.as_str()).collect::<Vec<_>>(), ["b", "a", "c"]);
        queue.sort = Some((Column::Title, true));
        queue.apply_sort(|row, _| row.title.clone());
        assert_eq!(queue.rows.iter().map(|r| r.key.as_str()).collect::<Vec<_>>(), ["c", "a", "b"]);
    }

    #[test]
    fn removing_rows_takes_those_only_and_the_failed_ones_are_found_again() {
        let mut queue = Queue { rows: vec![row("a", "alpha", 1), row("b", "beta", 1), row("c", "gamma", 1), row("d", "delta", 1)], ..Default::default() };
        for (key, status) in [("a", "created"), ("b", "error"), ("c", "stopped"), ("d", "converting")] {
            queue.get_mut(key).unwrap().status = status.into();
        }
        assert_eq!(queue.failed_keys(), ["b", "c"], "what Retry converts: never a game that ended well or still runs");
        queue.selected = ["b", "d"].iter().map(|key| key.to_string()).collect();
        queue.remove(&["b".to_string()].into_iter().collect());
        assert_eq!(queue.rows.iter().map(|row| row.key.as_str()).collect::<Vec<_>>(), ["a", "c", "d"]);
        assert_eq!(queue.selected_keys(), ["d"], "the rest of the selection stays");
        assert_eq!(Row::status_of(&Json::parse(r#"{"status":"something new"}"#).unwrap()), "error", "an unknown end is never shown as a success");
    }

    #[test]
    fn a_need_the_conversion_reports_is_said_on_the_row_and_under_the_list() {
        let (strings, systems) = (Strings::default(), HashMap::new());
        let texts = RowTexts { strings: &strings, systems: &systems };
        let mut game = row("a", "alpha", 1);
        game.result = Json::parse(r#"{"status":"success","missing_hardware":["digital_video"]}"#).unwrap();
        game.status = Row::status_of(&game.result);
        assert_eq!(texts.status(&game, &[]), "created · missing_digital_video", "never a plain « Created »");
        assert!(texts.detail(&game, &[]).starts_with("missing_digital_video_detail · "));
        game.status = "waiting".into();
        assert_eq!(texts.status(&game, &[]), "waiting", "queued again, it says its turn only");
    }

    #[test]
    fn scores_that_wait_and_a_game_left_as_it_is_are_said_on_the_row() {
        let (strings, systems) = (Strings::default(), HashMap::new());
        let texts = RowTexts { strings: &strings, systems: &systems };
        let mut game = row("a", "alpha", 1);
        for (status, key) in [("success", "created"), ("current", "current")] {
            game.result = Json::parse(&format!(r#"{{"status":"{status}","own_bios_scores":{{"final":false,"scores":"waiting"}}}}"#)).unwrap();
            game.status = Row::status_of(&game.result);
            assert_eq!(texts.status(&game, &[]), format!("{key} · ng_scores_waiting"));
        }
        game.result = Json::parse(r#"{"status":"success","core":"vAmiga"}"#).unwrap();
        game.status = Row::status_of(&game.result);
        assert_eq!(texts.status(&game, &[]), "created · vAmiga");
        game.result = Json::parse(r#"{"status":"success","core":"RR-Chips","conversion_stage":"experimental"}"#).unwrap();
        game.status = Row::status_of(&game.result);
        assert_eq!(texts.status(&game, &[]), "created · RR-Chips · option_core_experimental");
        game.result = Json::parse(r#"{"status":"skipped","message":"Made with your own BIOS."}"#).unwrap();
        game.status = Row::status_of(&game.result);
        assert_eq!(texts.status(&game, &[]), "left_as_is: Made with your own BIOS.");
        assert!(game.tint() == Tint::Normal);
        game.error = Some("a Mega Drive cartridge".into());
        assert_eq!(texts.status(&game, &[]), "skipped", "a file of another system");
        assert!(game.tint() == Tint::Error);
    }

    #[test]
    fn why_a_game_is_left_as_it_is_is_never_cut() {
        for language in ["en", "fr", "de", "es", "it", "ja", "zh", "ru"] {
            let strings = Strings::of_repository(language);
            for key in ["ng_firmware_needed", "newer_export"] {
                let reason = strings.t(key);
                assert!(strings.has(key) && short_error(&reason, LEFT_LIMIT) == reason, "{language}: {} characters, {reason}", reason.chars().count());
            }
            assert!(strings.t("ng_firmware_needed").find("Neo Geo").is_some_and(|at| at < 90), "{language}: where to choose it comes first");
        }
    }

    #[test]
    fn guessed_tracks_are_said_beside_a_black_picture() {
        let (strings, systems) = (Strings::default(), HashMap::new());
        let texts = RowTexts { strings: &strings, systems: &systems };
        let mut game = row("a", "alpha", 1);
        game.result = Json::parse(r#"{"status":"success","route_verdict":{"kind":"black","routes":1,"tracks_guessed":true}}"#).unwrap();
        game.status = Row::status_of(&game.result);
        let detail = texts.detail(&game, &[]);
        assert!(detail.contains("route_verdict_black") && detail.contains("route_verdict_tracks_guessed"), "{detail}");
    }

    #[test]
    fn statuses_follow_the_results() {
        let result = Json::parse(r#"{"status":"success","route_verdict":{"kind":"black"}}"#).unwrap();
        assert_eq!(Row::status_of(&result), "created_look");
        let result = Json::parse(r#"{"status":"success","pending_install":true}"#).unwrap();
        assert_eq!(Row::status_of(&result), "pending_install");
        // a core in development measured the game and made none: neither red nor green
        let mut game = row("a", "alpha", 1);
        game.result = Json::parse(r#"{"status":"measured","message":"Nothing was published."}"#).unwrap();
        assert_eq!(Row::status_of(&game.result), "measured");
        assert!(game.tint() == Tint::Normal);
        assert_eq!(short_error("\n  boom: a long line\nsecond", 8), "boom: a…");
    }
}
