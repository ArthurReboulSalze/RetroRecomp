//! The window's state and what it does: the answers and events of the converter's services (bridge.rs), the actions of the
//! buttons, menus and keys, and the window's own events (winit). Drawing and placing are view.rs's.

use crate::bridge::{converter_root, Bridge, Incoming};
use crate::copies::Rows;
use crate::gfx::{Canvas, Image};
use crate::i18n::{Arg, Strings};
use crate::icons::Icons;
use crate::json::{obj, Json};
use crate::model::{Log, Queue, Row, RowTexts, System};
use crate::options::{Act, Options};
use crate::overlay::{Choice, Dialog, Dropdown, Entry, Item, Menu, Outcome, Overlay, Picker, PickerWords};
use crate::paint::{thumb, Paint, Scale};
use crate::text::Text;
use crate::theme::Palette;
use crate::view::{self, Btn, Layout, Target, DAILY_TIPS};
use std::collections::{HashMap, HashSet};
use std::num::NonZeroU32;
use std::path::PathBuf;
use std::rc::Rc;
use std::time::{Duration, Instant};
use winit::application::ApplicationHandler;
use winit::dpi::{LogicalSize, PhysicalPosition};
use winit::event::{ElementState, MouseButton, MouseScrollDelta, WindowEvent};
use winit::event_loop::{ActiveEventLoop, ControlFlow, EventLoopProxy};
use winit::keyboard::{Key, ModifiersState, NamedKey};
use winit::window::{CursorIcon, Window, WindowId};

pub enum UserEvent {
    Bridge(Incoming),
    /// A cover of the front-end, decoded and scaled off the window's thread (wall_app.rs).
    Cover(Box<crate::wall_app::Decoded>),
}

/// What a button, a menu entry, a list or a dialog asks for.
#[derive(Clone, Debug)]
pub enum Action {
    None,
    /// The player's copies of the games about to be converted: remove them (true) or keep them (copies.rs).
    Copies(bool),
    /// The BIOS of the Neo Geo games about to be converted: `neofree`, `own`, or None, the card closed (firmware_app.rs).
    Firmware(Option<&'static str>),
    Btn(Btn),
    /// A tick of the columns' menu (Compiled Games' list, or the queue's), and its last line (columns.rs).
    Column(bool, &'static str),
    ColumnsReset(bool),
    SystemPicked(usize),
    LanguagePicked(usize),
    VideoPicked(usize),
    FormatPicked(usize),
    SetVideo(Option<String>),
    Retry,
    AutoCover,
    LogCopy,
    LogSelectAll,
    OpenRomFolder,
    OpenGameFolder,
    OpenConversionLog,
    RemoveSelected,
    /// Games already compiled that a scan added: left out of the list (the question's No), or kept (its Yes, which joins a
    /// running line).
    LeaveCompiled(Vec<String>),
    KeepCompiled(Vec<String>),
    Clear,
    SelectAll,
    StopNow,
    StopWait,
    CloseNow,
    CloseWait,
    /// An entry of a list of Options (the list being opened says which: `Options::picking`).
    OptionPicked(usize),
    /// A button of Options the player confirmed.
    OptionConfirmed(Act),
    /// The card or the question of the custom theme's saved names (options_app.rs, theme_act).
    OptionTheme(Act),
    /// Something of Compiled Games or the box-art window (games_app.rs).
    Games(crate::games_app::GAct),
    /// A bundle: its card, its menu (bundle_app.rs).
    Bundle(crate::bundle_app::BAct),
    /// A sheet's button, with what was ticked and chosen in its list.
    Sheet(Box<Action>, crate::sheet::Answer),
    /// « My phone » and « Convert for Android » (phone_app.rs).
    Phone(crate::phone_app::PAct),
    /// The account, the Knowledge menu and the leaderboard (account_app.rs, board.rs).
    Account(crate::account_app::AAct),
    /// Something of the front-end (wall_app.rs).
    Wall(crate::wall::WAct),
    /// Something of the Multiplayer window (mp_app.rs).
    Mp(crate::mp_app::MAct),
    /// Something of Help, the credits, updates, reports, patches or the firmware search (extras_app.rs).
    Extra(crate::extras::XAct),
    /// The build tools accepted: install what is missing, then convert these rows.
    ToolsInstall(Vec<String>, Rows, Json),
}

/// What an answer of the services is for.
pub(crate) enum Pending {
    Hello,
    Strings(String),
    Restore,
    StartRoms,
    Scan,
    ListDir,
    /// The system's dialog for a folder or files (native_pick.rs).
    NativePick,
    Convert { before: Vec<(String, String)>, new_line: bool, keys: Vec<String> },
    RowMenu((i32, i32)),
    SetVideo(String),
    Options,
    SaveOptions,
    Estimate(String),
    Paste,
    /// The system's colour dialog for the custom theme's field `key` (native_dialog.pick_colour).
    NativeColour(String),
    Discoveries,
    SpaceFree(String),
    Games(crate::games_app::GPending),
    Account(crate::account_app::APending),
    Phone(crate::phone_app::PPending),
    Announcement,
    Wall(crate::wall_app::WPending),
    Mp(crate::mp_app::MPending),
    Extra(crate::extras_app::XPending),
    Ignore,
}

/// The corners' strength the converter or the preferences give (`corner_strength`, 0 to 100); a save of before it, its « Rounded
/// corners » (on: the usual radius, off: square).
pub(crate) fn corners_of(answer: &Json) -> u8 {
    match answer.get("corner_strength").opt_num() {
        Some(value) => value.clamp(0.0, f64::from(crate::gfx::CORNERS_PILL)).round() as u8,
        None if answer.get("rounded_corners").bool() => crate::gfx::CORNERS_USUAL,
        None => crate::gfx::CORNERS_SQUARE,
    }
}

#[derive(Clone)]
pub(crate) enum Drag {
    /// The handle of the log, the cover or the multiplayer pane (grip.rs).
    Grip(crate::grip::Held),
    TableThumb(i32),
    LogThumb(i32),
    LogSelect,
    OptionThumb(i32),
    /// A slider of the Options page (its column and widget), followed by the pointer.
    OptionSlider(usize, usize),
    GamesThumb(i32),
    BoardThumb(i32),
    /// The bar of a card or of the multiplayer window, and how far under its thumb's top it is held (bars.rs).
    Bar(crate::bars::Whose, i32),
    WallThumb(i32),
    /// The front-end's covers or its strip of consoles, held and dragged (wall_app.rs).
    WallGrab(crate::wall_app::Grab),
    /// The edge between two captions of a list (columns.rs).
    Columns(crate::columns::Held),
}

/// The queue as it was before the console field changed: each game by its file and variant, with its video choice, its
/// console and whether it was selected (gui_queue.reload_queue).
type Remembered = HashMap<(String, String), (Option<String>, String, bool)>;

/// How the window follows the scan of the queue in hand, and which queue it shows.
#[derive(Default)]
pub struct ScanWatch {
    /// Raised by « Clear list », here and in the bridge (ui_bridge.op_clear): what the bridge sends says which queue it is of.
    pub epoch: usize,
    /// A scan nobody asked for now shows no figure before this moment; None once it speaks, and for a drop.
    silent_until: Option<Instant>,
    /// What the status said before a silent scan spoke.
    before: Option<(String, Vec<(String, Arg)>)>,
}

/// Everything the window shows.
pub struct Ui {
    pub strings: Strings,
    /// The words of the log panel: English in every language (the owner's rule, 1.15.7). The converter sends its English catalogue
    /// (`strings_en`) when the interface is in another language; in English the log's words are the interface's own.
    pub log_strings: Strings,
    pub pal: Palette,
    /// The theme shown (theme.rs), its name; empty until the first hello.
    pub theme: String,
    pub systems: HashMap<String, System>,
    pub system_order: Vec<String>,
    pub languages: Vec<(String, String)>,
    pub language: String,
    pub system_mode: String,
    pub version: String,
    pub platform: String,
    pub sending_available: bool,
    /// « My phone »: the Android versions kept on this PC and the phones that fetch them (phone.rs).
    pub phone: crate::phone::Phone,
    pub ready: bool,
    pub failure: Option<String>,
    pub queue: Queue,
    pub log: Log,
    pub status: (String, Vec<(String, Arg)>),
    /// The status a preparation's steps replaced.
    pub before_prep: Option<(String, Vec<(String, Arg)>)>,
    pub converting: bool,
    pub stopping: bool,
    pub paused: bool,
    pub held: bool,
    pub counts: (usize, usize, usize),
    pub scanning: Option<(usize, usize, usize)>,
    pub scan: ScanWatch,
    pub log_share: f32,
    /// The queue's columns as the player set them: their widths, the hidden ones.
    pub queue_columns: crate::columns::Own,
    /// The log folded away: its handle alone, at the bottom edge.
    pub log_hidden: bool,
    pub tip: usize,
    pub table_first: usize,
    pub hover: Option<Target>,
    pub pressed: Option<Target>,
    pub overlay: Option<Overlay>,
    pub tooltip: Option<(String, (i32, i32))>,
    pub spin: f32,
    pub discord: Option<Image>,
    /// The converter's logo, in Help and the credits: white and gold, drawn in the theme's colours (looks::logo).
    pub logo: Option<Image>,
    pub options: Options,
    pub options_open: bool,
    /// Front-end pressed while Options are open: the page is saved and closed, then the front-end opens (options_answer).
    pub then_front_end: bool,
    /// The header's wordmark pressed while Options are open: the page is saved and closed, then home (games_app::go_home).
    pub then_home: bool,
    /// Options › « Corners »: how round the window's shapes are (gfx::CORNERS_SQUARE to gfx::CORNERS_PILL).
    pub corners: u8,
    /// Options › « Tips »: the card at the foot of the left panel (on unless turned off; Arthur, 18 December 2026).
    pub tips: bool,
    /// The value a file picker opened by Options fills (None: the picker adds ROMs to the queue).
    pub picker_for: Option<String>,
    /// Compiled Games, shown in place of the queue when `games.open`.
    pub games: crate::games::Games,
    /// The box-art window, over the main window while open.
    pub covers: Option<crate::covers::CoverWindow>,
    /// The platform games are built for here (« Linux », « Windows »), as the reports name it.
    pub target: String,
    /// The player's corner of the header: the account as the converter last read it.
    pub player: crate::account::Player,
    /// The Leaderboard button's trophy (assets/board-trophy.png).
    pub trophy: Option<Image>,
    /// The leaderboard's window, over the main window while open.
    pub board: Option<crate::board::Board>,
    /// Knowledge › Game memory's window, over the main window while open.
    pub memory: Option<crate::memory::Memory>,
    /// When the window opened: the clock of its animations.
    pub clock: Instant,
    /// What the Knowledge menu's steps keep between them.
    pub knowledge: crate::account_app::Knowledge,
    /// The front-end (wall.rs).
    pub wall: crate::wall::FrontEnd,
    /// The Multiplayer window (mp.rs), over the main window while open, and the pictures it drew.
    pub mp: crate::mp::Mp,
    pub mp_pictures: crate::mp_draw::Pictures,
    /// « Visible » on, and the PCs nearby it counts (the gold badge on the Multiplayer button).
    pub visible: bool,
    /// The band's tile (or its switch) the Tab key is on.
    pub band_focus: Option<Btn>,
    pub band_motion: crate::band_motion::Motion,
    /// Convert all or Convert under the pointer: its picture plays once, since when.
    pub convert_play: Option<(Btn, Instant)>,
    /// The queue's card is shown (progress.rs): what it says is not said again in words. Decided at each layout.
    pub carded: std::cell::Cell<bool>,
    /// The last status key written to the log (status_to_log): a step's moving figures are not written again.
    pub logged_status: String,
    /// « shared » went to the log this run (Ui::shared_to_log).
    pub shared_said: bool,
    /// An import's progress (Ui::import_progress): its last state not written yet, and when its last line was.
    pub import_pending: Option<(String, Vec<(String, Arg)>)>,
    pub import_said: Option<Instant>,
    /// Since when the pointer is over the portrait: its animation starts there.
    pub portrait_since: Option<Instant>,
    /// The names in a shop style that moves.
    pub names: crate::name_looks::Names,
    pub nearby_count: usize,
    /// Help, the credits and the other panels, and what their flows keep (extras_app.rs).
    pub extras: crate::extras_app::Extras,
    /// The credits' effects stage, changed while drawing: told to the converter after the frame.
    pub extras_stage: Option<&'static str>,
    /// The handle in the player's hand.
    pub gripped: Option<crate::grip::Grip>,
    /// The Play view's multiplayer pane: open or folded, and its height.
    pub multi: crate::mp_pane::Pane,
    /// The last click was in the pane: Enter, Delete, Tab and the page keys are its own (pane_takes).
    pub multi_held: bool,
    /// The downloads under way, in the toolbar's strip (strip.rs).
    pub strip: crate::strip::Strip,
}

impl Ui {
    /// What Options just saved that other views follow: the front-end's actions menu, the wheel or the whole list.
    pub(crate) fn follow_options(&mut self) {
        self.wall.list_menu = self.options.text("front_end_menu") == "list";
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
            tooltip: None, spin: 0.0, discord: None, logo: None, options: Options::default(), options_open: false, then_front_end: false, then_home: false, corners: crate::gfx::CORNERS_SQUARE, tips: true, picker_for: None,
            games: Default::default(), covers: None, target: String::new(), player: Default::default(), trophy: None, board: None, memory: None,
            clock: Instant::now(), knowledge: Default::default(), wall: Default::default(), mp: Default::default(),
            mp_pictures: Default::default(), visible: false, nearby_count: 0, extras: Default::default(), extras_stage: None, gripped: None, multi: Default::default(), multi_held: false, strip: Default::default(),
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

    fn log_line(&mut self, key: &str, values: &[(String, Arg)]) {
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
            Btn::ScanGames | Btn::ScanFolder => !self.games.working,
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
            Btn::Multiplayer | Btn::Visible | Btn::Phone | Btn::PhoneServe | Btn::Help | Btn::Credits => true,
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
    /// The portrait animation bought in the shop, while the pointer is over the portrait: how far it is.
    pub fn portrait_play(&self) -> Option<(crate::looks::Effect, f32)> {
        let effect = self.player.looks.effect.filter(|_| self.player.signed && self.hover == Some(Target::Portrait))?;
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

    pub(crate) fn tooltip_for(&self, target: Target) -> Option<String> {
        let text = match target {
            Target::Wall(crate::wall_draw::WHit::Tool(tool)) => crate::wall_draw::tool_tip(self, tool, self.wall.grid.columns),
            Target::Button(Btn::Update) if self.extras.news() => {
                format!("{}\n\n{}", crate::app::App::news_lines(self).join("\n"), self.tr("tip_check_updates"))
            }
            Target::Button(Btn::Multiplayer) if self.mp.role.is_some() && !self.mp_shown() => {
                format!("{}\n{}", self.tr("mp_title"), self.tr("mp_room_kept"))
            }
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
            Target::TimeInfo => [self.clock_line(), &self.extras.estimate].into_iter().filter(|text| !text.is_empty()).collect::<Vec<_>>().join("\n\n"),
            _ => return None,
        };
        (!text.trim().is_empty()).then_some(text)
    }
}

/// The failure an answer carries: its `error` text. An answer that is not a failure never has that key (the report preview's
/// own error is `game_error`): the window takes the key for a failed request, closes what it was opening and says why.
pub(crate) fn failure_of(answer: &Json) -> Option<String> {
    answer.get("error").opt_str().map(str::to_string)
}

/// The same failure as the log says it: English (`error_log`), else the answer's own `error`.
pub(crate) fn failure_log_of(answer: &Json) -> Option<String> {
    answer.get("error_log").opt_str().or_else(|| answer.get("error").opt_str()).map(str::to_string)
}

/// The choice of a running line: stop it now, or let the games in hand end (the Stop button, and closing while a line runs).
fn stop_card(ui: &Ui, title: String, now: Action, wait: Action) -> Dialog {
    let choices = vec![
        Choice { label: ui.tr("stop_now"), note: ui.tr("stop_now_note"), primary: false, action: now },
        Choice { label: ui.tr("stop_wait"), note: ui.tr("stop_wait_note"), primary: true, action: wait },
    ];
    // how long the batch has run against its usual time, so a long step is not taken for a frozen conversion
    Dialog::new(title, ui.extras.clock_stop.clone(), choices, Action::None)
}

/// The card that asks before Retro-Recomp closes, for the window's close button and the pad's L3 + R3 alike (Ui::closing
/// decides; a room open asks the room's own question instead, mp_may_close): a running line offers to stop it now or to let
/// the games in hand end, an update says it stops, and with nothing running (the pad only: the close button closes at once)
/// Yes or No. The safe answer is chosen first: wait, or No.
pub(crate) fn closing_card(ui: &Ui, waiting: bool) -> Dialog {
    let title = ui.tr("front_end_quit_question");
    let yes_no = |note: String| {
        let choices = vec![
            Choice { label: ui.tr("dialog_yes"), note: String::new(), primary: false, action: Action::CloseNow },
            Choice { label: ui.tr("dialog_no"), note: String::new(), primary: true, action: Action::None },
        ];
        Dialog::new(title.clone(), note, choices, Action::None)
    };
    match ui.closing(waiting) {
        Closing::Line => stop_card(ui, title.clone(), Action::CloseNow, Action::CloseWait),
        // closing stops it at its next step, and what it downloaded is removed (gui_updates.update_may_close)
        Closing::Update => yes_no(ui.tr("close_during_update")),
        Closing::Room | Closing::Now => yes_no(String::new()),
    }
}

/// How often an import's progress is written in the log, at most.
const IMPORT_EVERY: Duration = Duration::from_secs(2);
/// How long a scan nobody asked for now (the start's, a queue read again) stays silent.
const SILENT_SCAN: Duration = Duration::from_secs(1);

/// Ui::closing's answer.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Closing {
    Room,
    Line,
    Update,
    Now,
}

pub struct App {
    pub ui: Ui,
    pub(crate) text: Option<Text>,
    pub(crate) icons: Icons,
    pub(crate) layout: Layout,
    /// What the layout was built for (size, scale, the views that decide its shape): a click or a hover on another one rebuilds it first.
    layout_key: (i32, i32, u32, [bool; 7]),
    pub(crate) bridge: Option<Bridge>,
    pub(crate) pending: HashMap<u64, Pending>,
    pub(crate) assets: PathBuf,
    pub(crate) proxy: EventLoopProxy<UserEvent>,
    pub(crate) context: Option<softbuffer::Context<Rc<Window>>>,
    pub(crate) window: Option<Rc<Window>>,
    pub(crate) surface: Option<softbuffer::Surface<Rc<Window>, Rc<Window>>>,
    pub(crate) scale: f32,
    pub(crate) mouse: (i32, i32),
    /// The finger on a touch screen (touch.rs).
    pub(crate) finger: Option<crate::touch::Finger>,
    /// While a finger is lifted: when it came down (touch.rs); a mouse presses at once.
    pub(crate) press_began: Option<Instant>,
    pub(crate) mods: ModifiersState,
    pub(crate) drag: Option<Drag>,
    /// The last press on a list's column edge, for its double click (columns.rs).
    pub(crate) columns_click: Option<((bool, usize), Instant)>,
    pub(crate) hover_since: Option<Instant>,
    /// When the next frame of what moves by itself is due (next_wake).
    anim_next: Option<Instant>,
    /// The window under the credits, veiled, as last drawn; `stale` once something asked for a whole frame since.
    backdrop: Vec<u32>,
    stale: std::cell::Cell<bool>,
    /// The frame asked for is the band's alone (paint_band_frame), and when the next one is due.
    band_frame: std::cell::Cell<bool>,
    band_next: Option<Instant>,
    /// The same for the names that move (names_app.rs).
    pub(crate) names_frame: std::cell::Cell<bool>,
    pub(crate) names_next: Option<Instant>,
    /// The last picture could not be drawn over (a system that swaps two): whole frames, fewer of them.
    pub(crate) names_whole: bool,
    pub(crate) dropped: Vec<String>,
    pub(crate) waiting_scans: Vec<(Vec<String>, bool)>,
    pub(crate) scan_quiet: bool,
    pub(crate) scan_added: Vec<String>,
    pub(crate) reload: Option<(Remembered, (String, Vec<(String, Arg)>))>,
    pub(crate) close_when_idle: bool,
    pub(crate) started: Instant,
    pub(crate) chinese: bool,
    pub(crate) rom_patterns: Vec<String>,
    pub(crate) roms_dir: String,
    pub(crate) home_dir: String,
    pub(crate) native: crate::native_pick::State,
    /// The window ends at its next quiet moment: the update's helper started (it replaces the converter), or another
    /// converter of this installation runs and was raised instead.
    pub(crate) exit_now: bool,
    /// Where box art is looked for first (BoxArt), and the image files a cover may be.
    pub(crate) boxart_dir: String,
    pub(crate) cover_patterns: Vec<String>,
    /// A reconversion's ROM lookup asks for a folder: the console, how many games, where the picker opens.
    pub(crate) lookup_words: Option<(String, usize, String)>,
    /// The question of that lookup, until it is answered: asked again when another card took its place.
    pub(crate) lookup_question: Option<Json>,
    /// The last click on a row of Compiled Games, for a double click.
    pub(crate) last_click: Option<(Target, Instant)>,
    /// The window closes at this time, or as soon as a send it waits for ends (gui.send_before_closing).
    pub(crate) close_deadline: Option<Instant>,
    /// The front-end's covers are decoded by a thread of their own, started with the first cover.
    pub(crate) wall_decoder: Option<crate::wall_app::Decoder>,
    /// The converter's folder, when found (local.rs lists its ROMS folder among the picker's places).
    pub(crate) root: Option<PathBuf>,
    /// The number of the next request local.rs answers: far above the bridge's own numbers, so the two never meet.
    pub(crate) local_next: u64,
    /// The window opened from the start the converter left last time (local.rs) and has not had the bridge's hello yet.
    pub(crate) early: bool,
    /// Options › « Start in Front-end mode » for an early start, taken once the window exists: (full screen).
    pub(crate) front_end_at_start: Option<bool>,
    /// The window's last place and size in a window of its own (local::Geometry): what un-maximising gives back.
    pub(crate) window_normal: Option<crate::local::Geometry>,
    /// What the preferences keep of it, and when the place it was moved or sized to is to be kept (a second after the last
    /// move: not a write at every step of a drag).
    pub(crate) geometry_kept: Option<crate::local::Geometry>,
    pub(crate) geometry_due: Option<Instant>,
    /// When the converted games shown are next asked for, on the disks of this PC (`presence_tick`).
    pub(crate) presence_due: Option<Instant>,
    /// The requests made, for the tests (they have no converter).
    #[cfg(test)]
    pub(crate) sent: Vec<(String, Json)>,
}

/// The first number of the requests local.rs answers.
const LOCAL_REQUESTS: u64 = 1 << 40;
/// The bridge's protocol this window speaks (ui_bridge.PROTOCOL); an early start's saved hello must carry it too.
const PROTOCOL: f64 = 1.0;

impl App {
    pub fn new(proxy: EventLoopProxy<UserEvent>) -> App {
        let root = converter_root();
        let mut app = App::bare(proxy, root.clone());
        match root {
            None => app.ui.failure = Some("The converter (RetroRecomp.py or Retro-Recomp) was not found beside this program (RETRO_RECOMP_ROOT names its folder).".into()),
            Some(root) => {
                // drawn at once from what the converter left last time; its hello, below, comes a moment later
                if let Some(answer) = crate::local::start_answer(&crate::local::data_folder(&root), PROTOCOL) {
                    app.hello(&answer);
                    app.start_theme(&answer, true);
                    app.early = true;
                    app.front_end_at_start = answer.get("start_front_end").bool().then(|| answer.get("start_front_end_fullscreen").bool());
                }
                let proxy = app.proxy.clone();
                match Bridge::start(&root, move |line| {
                    let _ = proxy.send_event(UserEvent::Bridge(line));
                }) {
                    Ok(bridge) => {
                        app.bridge = Some(bridge);
                        app.request("hello", obj([("protocol", Json::Num(PROTOCOL))]), Pending::Hello);
                    }
                    Err(error) => app.ui.failure = Some(error),
                }
            }
        }
        app
    }

    /// The window's state with its pictures and fonts, without the converter: `new` starts it; a test drives the pages without
    /// one (no bridge, so no preferences are read or written).
    /// An App for the tests, without a window nor a bridge. winit gives one event loop per process: it is built once and kept
    /// for the whole run, and every test shares its proxy (None where no event loop can be built).
    #[cfg(test)]
    pub(crate) fn for_tests() -> Option<App> {
        use std::sync::{Mutex, OnceLock};
        static PROXY: OnceLock<Option<Mutex<EventLoopProxy<UserEvent>>>> = OnceLock::new();
        let proxy = PROXY.get_or_init(|| {
            let mut builder = winit::event_loop::EventLoop::<UserEvent>::with_user_event();
            #[cfg(windows)]
            winit::platform::windows::EventLoopBuilderExtWindows::with_any_thread(&mut builder, true);
            // a test runs off the main thread, which winit refuses on Linux too unless told (the tests failed there, 16 December 2026)
            #[cfg(target_os = "linux")]
            winit::platform::x11::EventLoopBuilderExtX11::with_any_thread(&mut builder, true);
            let event_loop = builder.build().ok()?;
            let proxy = event_loop.create_proxy();
            std::mem::forget(event_loop);
            Some(Mutex::new(proxy))
        }).as_ref()?.lock().ok()?.clone();
        Some(App::bare(proxy, None))
    }

    pub(crate) fn bare(proxy: EventLoopProxy<UserEvent>, root: Option<PathBuf>) -> App {
        // a packaged converter's assets are in its unpack folder: the one it names (retrorecomp/window.py), or the one this
        // program unpacked it to (runtime.rs)
        let assets = std::env::var_os("RETRO_RECOMP_ASSETS").map(PathBuf::from).filter(|folder| folder.is_dir())
            .or_else(|| crate::runtime::get().map(|runtime| runtime.assets()).filter(|folder| folder.is_dir()))
            .or_else(|| root.as_ref().map(|root| root.join("assets"))).unwrap_or_else(|| PathBuf::from("assets"));
        let mut app = App {
            ui: Ui::new(), text: None, icons: Icons::default(), layout: Layout::default(), layout_key: (0, 0, 0, [false; 7]), bridge: None, pending: HashMap::new(),
            assets, proxy, context: None, window: None, surface: None, scale: 1.0, mouse: (-1, -1), finger: None, press_began: None, mods: ModifiersState::empty(),
            drag: None, columns_click: None, hover_since: None, anim_next: None, backdrop: Vec::new(), stale: std::cell::Cell::new(true), band_frame: Default::default(), band_next: None, names_frame: Default::default(), names_next: None, names_whole: false, dropped: Vec::new(), waiting_scans: Vec::new(), scan_quiet: false, scan_added: Vec::new(),
            reload: None, close_when_idle: false, started: Instant::now(), chinese: false, rom_patterns: Vec::new(),
            roms_dir: String::new(), home_dir: String::new(), native: Default::default(), exit_now: false, boxart_dir: String::new(), cover_patterns: Vec::new(), lookup_words: None, lookup_question: None,
            last_click: None, close_deadline: None, wall_decoder: None, root: root.clone(), local_next: LOCAL_REQUESTS, early: false,
            front_end_at_start: None, window_normal: None, geometry_kept: None, geometry_due: None, presence_due: None,
            #[cfg(test)]
            sent: Vec::new(),
        };
        match Text::load(&app.assets, false) {
            Ok(text) => app.text = Some(text),
            Err(error) => app.ui.failure = Some(error),
        }
        app.ui.discord = std::fs::read(app.assets.join("discord-symbol-white.png")).ok().and_then(|file| crate::png::decode(&file));
        app.ui.logo = std::fs::read(app.assets.join("Retro-Recomp-mark.png")).ok().and_then(|file| crate::png::decode(&file));
        app
    }

    /// The interface's language, from the list at the foot of the panel or the one in Options.
    pub(crate) fn pick_language(&mut self, index: usize) {
        if let Some((code, _)) = self.ui.languages.get(index).cloned() {
            if code != self.ui.language {
                self.request("strings", obj([("language", code.clone().into())]), Pending::Strings(code));
            }
        }
    }

    pub(crate) fn request(&mut self, op: &str, fields: Json, pending: Pending) {
        #[cfg(test)]
        self.sent.push((op.to_string(), fields.clone()));
        if crate::local::serves(op) {
            // answered here, on a thread (a clipboard tool may take a moment), through the same path as the bridge's answers
            let number = self.local_next;
            self.local_next += 1;
            self.pending.insert(number, pending);
            let (op, proxy, root) = (op.to_string(), self.proxy.clone(), self.root.clone());
            let _ = std::thread::Builder::new().name("local-request".into()).spawn(move || {
                let answer = crate::local::answer(&op, &fields, root.as_deref());
                let _ = proxy.send_event(UserEvent::Bridge(Incoming::Answer(number, answer)));
            });
            return;
        }
        if let Some(bridge) = &mut self.bridge {
            let number = bridge.send(op, fields);
            self.pending.insert(number, pending);
        }
    }

    pub(crate) fn redraw(&self) {
        self.stale.set(true);
        if let Some(window) = &self.window {
            window.request_redraw();
        }
    }

    // --- the services' answers and events ---------------------------------------------------------------------------------

    fn on_bridge(&mut self, incoming: Incoming, event_loop: &ActiveEventLoop) {
        match incoming {
            Incoming::Answer(number, answer) => {
                let Some(pending) = self.pending.remove(&number) else { return };
                let error = failure_of(&answer);
                self.on_answer(pending, answer, error);
            }
            Incoming::Event(name, event) => {
                self.on_event(&name, &event);
                if name == "music" {
                    return; // the levels of the track: drawn with the credits' next frame
                }
            }
            Incoming::Closed(why) => {
                self.bridge = None;
                self.ui.extras.tools_checking = false;          // its answer will not come
                if self.close_when_idle {
                    event_loop.exit();
                    return;
                }
                if !self.ui.ready {
                    self.ui.failure.get_or_insert(why);
                } else {
                    self.ui.converting = false;
                    self.ui.ready = false;
                    self.ui.failure = Some(why);
                }
            }
        }
        self.setup_first();
        self.redraw();
    }

    fn on_answer(&mut self, pending: Pending, answer: Json, error: Option<String>) {
        match pending {
            Pending::Hello => {
                if let Some(error) = error {
                    self.ui.failure = Some(error);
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

    fn hello(&mut self, answer: &Json) {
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
                tip: entry.get("tip").str().to_string(),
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
            ui.multi.open = answer.get("multi_open").bool();
            ui.queue_columns = crate::columns::Own::read::<crate::model::Column>(answer.get("queue_columns"));
            ui.games.columns = crate::columns::Own::read::<crate::games::GCol>(answer.get("games_columns"));
            ui.multi.height = answer.get("multi_height").opt_num().filter(|height| (100.0..=4000.0).contains(height)).unwrap_or(0.0) as f32;
        }
        ui.sending_available = answer.get("sending_available").bool();
        ui.phone.offered = answer.get("phone").bool();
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
            }
            "notice" => self.message(event.get("text").display()),
            "counts" => {
                self.ui.counts = (event.get("running").num() as usize, event.get("done").num() as usize, event.get("total").num() as usize);
                self.ui.paused = event.get("paused").bool();
                self.ui.held = event.get("held").bool();
                if event.get("stopping").bool() {
                    self.ui.stopping = true;
                }
            }
            "line_done" => {
                self.ui.converting = false;
                self.ui.stopping = false;
                self.ui.paused = false;
                self.ui.held = false;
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
                if !self.extra_event(name, event) && !self.mp_event(name, event) && !self.account_event(name, event) && !self.phone_event(name, event) && !self.wall_event(name, event)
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

    fn sort(&mut self) {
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
    fn offer_compiled(&mut self, keys: Vec<String>) {
        let (message, choices, escape) = compiled_prompt(&self.ui.strings, keys);
        self.ui.overlay = Some(Overlay::Dialog(Dialog::new("Retro-Recomp".into(), message, choices, escape)));
    }

    // --- actions ----------------------------------------------------------------------------------------------------------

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
            Action::StopNow | Action::StopWait => {
                if !self.ui.converting || self.ui.stopping {
                    return;
                }
                let now = matches!(action, Action::StopNow);
                self.request("stop", obj([("now", now.into())]), Pending::Ignore);
                self.ui.stopping = true;
                self.ui.set_status(if now { "stopping" } else { "stopping_wait" }, Vec::new());
            }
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

    fn stop_dialog(&mut self, now: Action, wait: Action) {
        self.ui.overlay = Some(Overlay::Dialog(stop_card(&self.ui, self.ui.tr("stop_title"), now, wait)));
    }

    fn open_picker(&mut self, folders: bool) {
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

    fn clamp_table(&mut self) {
        let last = self.ui.queue.rows.len().saturating_sub(self.layout.rows_shown);
        self.ui.table_first = self.ui.table_first.min(last);
    }

    fn show_row(&mut self, index: usize) {
        let shown = self.layout.rows_shown.max(1);
        if index < self.ui.table_first {
            self.ui.table_first = index;
        } else if index >= self.ui.table_first + shown {
            self.ui.table_first = index + 1 - shown;
        }
    }

    fn click_row(&mut self, index: usize) {
        let queue = &mut self.ui.queue;
        let key = queue.rows[index].key.clone();
        if self.mods.shift_key() {
            let start = queue.anchor.unwrap_or(index).min(queue.rows.len() - 1);
            queue.selected = queue.rows[start.min(index)..=start.max(index)].iter().map(|row| row.key.clone()).collect();
        } else if self.mods.control_key() || self.mods.super_key() {
            if !queue.selected.remove(&key) {
                queue.selected.insert(key);
            }
            queue.anchor = Some(index);
        } else {
            queue.selected = HashSet::from([key]);
            queue.anchor = Some(index);
        }
    }

    pub(crate) fn move_selection(&mut self, step: i32) {
        let rows = self.ui.queue.rows.len();
        if rows == 0 {
            return;
        }
        let current = self.ui.queue.rows.iter().rposition(|row| self.ui.queue.selected.contains(&row.key));
        let next = match current {
            Some(at) => (at as i32 + step).clamp(0, rows as i32 - 1) as usize,
            None => 0,
        };
        if self.mods.shift_key() {
            let start = self.ui.queue.anchor.unwrap_or(next).min(rows - 1);
            self.ui.queue.selected = self.ui.queue.rows[start.min(next)..=start.max(next)].iter().map(|row| row.key.clone()).collect();
        } else {
            self.ui.queue.selected = HashSet::from([self.ui.queue.rows[next].key.clone()]);
            self.ui.queue.anchor = Some(next);
        }
        self.show_row(next);
    }

    fn sort_by(&mut self, index: usize) {
        let column = self.layout.columns[index].0;
        let reverse = matches!(self.ui.queue.sort, Some((sorted, reverse)) if sorted == column && !reverse);
        self.ui.queue.sort = Some((column, reverse));
        self.sort();
    }

    // --- the pointer ------------------------------------------------------------------------------------------------------

    pub(crate) fn pointer_moved(&mut self, x: i32, y: i32) {
        self.mouse = (x, y);
        if let Some(Drag::Grip(held)) = self.drag {
            self.drag = Some(Drag::Grip(self.grip_moved(held, x, y)));
        }
        if let Some(Drag::WallGrab(held)) = self.drag {
            self.drag = Some(Drag::WallGrab(self.wall_grab_moved(held, x, y)));
        }
        if let Some(Drag::Columns(held)) = self.drag.clone() {
            self.columns_moved(&held, x);
        }
        if let Some(drag) = &mut self.drag {
            let l = &self.layout;
            match drag {
                Drag::LogSelect => self.log_drag(x, y),
                Drag::Grip(_) | Drag::WallGrab(_) | Drag::Columns(_) => {}
                Drag::TableThumb(grab) => {
                    let total = self.ui.queue.rows.len() as f32;
                    let shown = l.rows_shown as f32;
                    let (_, thumb_h) = thumb(l.table_bar, 0.0, shown, total);
                    let room = (l.table_bar.h - thumb_h).max(1) as f32;
                    let share = ((y - *grab - l.table_bar.y) as f32 / room).clamp(0.0, 1.0);
                    self.ui.table_first = (share * (total - shown).max(0.0)).round() as usize;
                }
                Drag::LogThumb(grab) => {
                    let total = self.ui.log.lines.len() as f32;
                    let shown = l.log_rows as f32;
                    let (_, thumb_h) = thumb(l.log_bar, 0.0, shown, total);
                    let room = (l.log_bar.h - thumb_h).max(1) as f32;
                    let share = ((y - *grab - l.log_bar.y) as f32 / room).clamp(0.0, 1.0);
                    let first = (share * (total - shown).max(0.0)).round();
                    self.ui.log.scroll = (total - shown - first).max(0.0) as usize;
                }
                Drag::OptionThumb(grab) => {
                    let grab = *grab;
                    self.option_thumb(grab, y);
                }
                Drag::OptionSlider(column, index) => {
                    let (column, index) = (*column, *index);
                    self.option_slide(column, index, x);
                }
                Drag::GamesThumb(grab) => {
                    let grab = *grab;
                    self.games_thumb(grab, y);
                }
                Drag::Bar(whose, grab) => {
                    let (whose, grab) = (*whose, *grab);
                    self.bar_moved(whose, grab);
                }
                Drag::BoardThumb(grab) => {
                    let grab = *grab;
                    if let Some(board) = &mut self.ui.board {
                        board.drag_thumb(grab, y);
                    }
                }
                Drag::WallThumb(grab) => {
                    if let Some(wall) = &l.wall {
                        let total = wall.grid.height(self.ui.wall.games.len()).max(wall.wall.h) as f32;
                        let shown = wall.wall.h as f32;
                        let (_, thumb_h) = thumb(wall.bar, 0.0, shown, total);
                        let room = (wall.bar.h - thumb_h).max(1) as f32;
                        let share = ((y - *grab - wall.bar.y) as f32 / room).clamp(0.0, 1.0);
                        self.ui.wall.scroll = (share * (total - shown).max(0.0)).round() as i32;
                    }
                }
            }
            self.redraw();
            return;
        }
        if self.ui.overlay.is_none() {
            if let Some(changed) = self.panel_moved(x, y) {
                if let Some(window) = &self.window {
                    window.set_cursor(CursorIcon::Default);
                }
                if changed {
                    self.redraw();
                }
                return;
            }
        }
        if let Some(overlay) = &mut self.ui.overlay {
            let mut list_tip = None;
            let changed = match overlay {
                Overlay::Menu(menu) => menu.hover(x, y),
                Overlay::Dropdown(list) => {
                    let changed = list.hover(x, y);
                    list_tip = Some(list.tip().map(str::to_string));
                    changed
                }
                Overlay::Dialog(dialog) => dialog.hover(x, y),
                Overlay::Picker(picker) => picker.hover(x, y),
                Overlay::Sheet(sheet) => {
                    let changed = sheet.hover(x, y);
                    list_tip = Some(sheet.tip().map(str::to_string));
                    changed
                }
                Overlay::Prompt(card) => {
                    let changed = card.hover(x, y);
                    if let Some(window) = &self.window {
                        window.set_cursor(if card.over_field() { CursorIcon::Text } else { CursorIcon::Default });
                    }
                    changed
                }
                Overlay::Program(card) => {
                    let changed = card.hover(x, y);
                    if let Some(window) = &self.window {
                        window.set_cursor(if card.over_field() { CursorIcon::Text } else { CursorIcon::Default });
                    }
                    changed
                }
                Overlay::Phone(card) => {
                    let changed = card.hover(x, y);
                    list_tip = Some(card.tip().map(str::to_string));
                    changed
                }
                Overlay::Bundle(card) => {
                    let changed = card.hover(x, y);
                    if let Some(window) = &self.window {
                        window.set_cursor(if card.over_field() { CursorIcon::Text } else { CursorIcon::Default });
                    }
                    changed
                }
            };
            // a list's item with a word of its own (the Neo Geo's): its tooltip while the pointer is on it
            let tip_changed = list_tip.is_some_and(|tip| {
                let tip = tip.map(|words| (words, self.mouse));
                let moved = tip.as_ref().map(|(words, _)| words) != self.ui.tooltip.as_ref().map(|(words, _)| words);
                if moved || tip.is_some() {
                    self.ui.tooltip = tip;
                }
                moved
            });
            if changed || tip_changed {
                self.redraw();
            }
            return;
        }
        if self.ui.mp.modal() {
            if self.mp_hover(x, y) {
                self.redraw();
            }
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            if memory.hover(x, y) {
                self.redraw();
            }
            return;
        }
        if let Some(board) = &mut self.ui.board {
            let changed = board.hover(x, y);
            // a row whose games are hidden says why (the player does not share their numbers)
            let hint = board.hint_at(x, y, &self.ui.strings).map(|text| (text, (x, y)));
            if hint.as_ref().map(|(text, _)| text) != self.ui.tooltip.as_ref().map(|(text, _)| text) {
                self.ui.tooltip = hint;
                self.redraw();
            }
            if changed {
                self.redraw();
            }
            return;
        }
        if let Some(window) = &mut self.ui.covers {
            if window.hover(x, y) {
                if let Some(win) = &self.window {
                    win.set_cursor(if window.hover == Some(crate::covers::Hit::Field) { CursorIcon::Text } else { CursorIcon::Default });
                }
                self.redraw();
            }
            return;
        }
        let main = self.main_hover(x, y);
        if self.multi_hover(x, y) || main {
            self.redraw();
        }
    }

    /// Hit-tests the main view at (x, y) and updates the hover target and cursor; true when the target changed.
    fn main_hover(&mut self, x: i32, y: i32) -> bool {
        self.fresh_layout();
        let target = view::hit(&self.ui, &self.layout, x, y);
        if target == self.ui.hover {
            return false;
        }
        self.ui.hover = target;
        self.ui.tooltip = None;
        self.hover_since = target.map(|_| Instant::now());
        let field = self.option_field_at(target);
        if let Some(window) = &self.window {
            window.set_cursor(match target {
                _ if field => CursorIcon::Text,
                Some(Target::Grip(crate::grip::Grip::Card)) if self.ui.games.card_closed => CursorIcon::Pointer,
                Some(Target::Grip(crate::grip::Grip::Card)) => CursorIcon::EwResize,
                Some(Target::Grip(_)) => CursorIcon::NsResize,
                Some(Target::HeadingEdge(_) | Target::GHeadingEdge(_)) => CursorIcon::EwResize,
                Some(Target::Log) if !self.ui.log.lines.is_empty() => CursorIcon::Text,
                Some(Target::Wordmark) | Some(Target::StripCancel | Target::StripPhone) | Some(Target::EmptyState) | Some(Target::TipArrow) | Some(Target::SystemInfo) => CursorIcon::Pointer,
                Some(Target::Portrait) if self.ui.player.available => CursorIcon::Pointer,
                Some(Target::PlayerName) if self.ui.player.may_choose() => CursorIcon::Pointer,
                _ => CursorIcon::Default,
            });
        }
        true
    }

    /// After a view changes under a still pointer (Options, Compiled Games, the front end), the hover cleared by that
    /// change is found again at the pointer, so the next click on a button lands without first moving the mouse.
    fn refresh_hover(&mut self) {
        let (x, y) = self.mouse;
        let quiet = self.drag.is_none() && self.ui.overlay.is_none() && self.ui.extras.panels.is_empty() && !self.ui.mp.modal()
            && self.ui.memory.is_none() && self.ui.board.is_none() && self.ui.covers.is_none();
        if quiet && x >= 0 && y >= 0 && self.main_hover(x, y) {
            self.redraw();
        }
    }

    /// Hit-tests come from the layout of the size, scale and views the pointer is over now: after a resize, a scale change or a switch to
    /// full screen, the paint that rebuilds the layout may not have run yet, and a click would reach the previous window's buttons.
    pub(crate) fn fresh_layout(&mut self) {
        let (Some(window), Some(text)) = (&self.window, &mut self.text) else { return };
        let size = window.inner_size();
        let dimensions = (size.width as i32, size.height as i32);
        if layout_key(&self.ui, dimensions, self.scale) == self.layout_key || dimensions.0 <= 0 || dimensions.1 <= 0 {
            return;
        }
        self.layout = view::layout(&self.ui, text, Scale(self.scale), dimensions);
        self.layout_key = layout_key(&self.ui, dimensions, self.scale);
        crate::options::clamp_scrolls(&mut self.ui.options, &self.layout);
    }

    /// A press over what is open: its outcome, None when nothing is. `began`: when it began, before it is lifted for a finger.
    pub(crate) fn overlay_pressed(&mut self, button: MouseButton, began: Instant) -> Option<Outcome> {
        let (x, y) = self.mouse;
        let overlay = self.ui.overlay.as_mut()?;
        if !overlay.takes(began) {
            return Some(Outcome::Nothing);
        }
        Some(match (overlay, button) {
            (Overlay::Menu(menu), MouseButton::Left) => menu.click(x, y),
            (Overlay::Menu(_), _) => Outcome::Close,
            (Overlay::Dropdown(list), MouseButton::Left) => list.click(x, y),
            (Overlay::Dropdown(_), _) => Outcome::Close,
            (Overlay::Dialog(dialog), MouseButton::Left) => dialog.click(x, y),
            (Overlay::Picker(picker), MouseButton::Left) => picker.click(x, y, self.mods.control_key(), self.mods.shift_key()),
            (Overlay::Sheet(sheet), MouseButton::Left) => sheet.click(x, y),
            (Overlay::Prompt(card), MouseButton::Left) => card.click(x, y),
            (Overlay::Bundle(card), MouseButton::Left) => card.click(x, y),
            (Overlay::Phone(card), MouseButton::Left) => card.click(x, y),
            (Overlay::Program(card), MouseButton::Left) => card.click(x, y),
            _ => Outcome::Nothing,
        })
    }

    pub(crate) fn pointer_pressed(&mut self, button: MouseButton, event_loop: &ActiveEventLoop) {
        self.fresh_layout();
        let (x, y) = self.mouse;
        self.ui.tooltip = None;
        self.hover_since = None;
        if button == MouseButton::Left && self.card_bar_pressed() {
            self.redraw();
            return;
        }
        if let Some(outcome) = self.overlay_pressed(button, self.press_began.unwrap_or_else(Instant::now)) {
            self.outcome(outcome, event_loop);
            self.redraw();
            return;
        }
        if !self.ui.extras.panels.is_empty() {
            if button == MouseButton::Left {
                self.panel_pressed(x, y);
            }
            self.redraw();
            return;
        }
        if self.ui.mp.modal() {
            if button == MouseButton::Left {
                self.mp_pressed(x, y);
            }
            self.redraw();
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            if button == MouseButton::Left {
                let ask = memory.click(x, y);
                self.memory_ask(ask);
            }
            self.redraw();
            return;
        }
        if let Some(board) = &mut self.ui.board {
            if button == MouseButton::Left {
                if let Some(grab) = board.thumb_grab(y) {
                    self.drag = Some(Drag::BoardThumb(grab));
                } else {
                    let ask = board.click(x, y);
                    self.board_ask(ask);
                }
            }
            self.redraw();
            return;
        }
        if self.ui.covers.is_some() {
            if button == MouseButton::Left {
                self.covers_click(x, y);
            }
            self.redraw();
            return;
        }
        let target = view::hit(&self.ui, &self.layout, x, y);
        if !self.option_field_at(target) {
            self.ui.options.editing = None;
            self.look_at_firmware();
        }
        self.ui.multi_held = target == Some(Target::Multi);
        if target == Some(Target::Multi) {
            self.ui.games.editing = None;
            self.ui.band_focus = None;
            if button == MouseButton::Left {
                self.mp_hover(x, y);
                self.mp_pressed(x, y);
            }
            self.redraw();
            return;
        }
        self.ui.mp.editing = None;
        if target == Some(Target::StripCancel) {
            if button == MouseButton::Left {
                self.strip_cancel();
            }
            self.redraw();
            return;
        }
        if target == Some(Target::StripPhone) {
            if button == MouseButton::Left {
                self.phone_act(crate::phone_app::PAct::Open);
            }
            self.redraw();
            return;
        }
        if target == Some(Target::Wordmark) {
            if button == MouseButton::Left {
                self.go_home();
            }
            return;
        }
        // the header's account corner: a click opens the account (or the sign-in), the name asks for a pseudonym, a
        // right-click offers the site's pages
        if let Some(corner @ (Target::Portrait | Target::PlayerName | Target::PlayerLines)) = target {
            use crate::account_app::AAct;
            match (button, corner) {
                (MouseButton::Right, _) => self.account_act(AAct::Menu((x, y))),
                (MouseButton::Left, Target::Portrait) => self.account_act(AAct::Portrait),
                (MouseButton::Left, Target::PlayerName) => self.account_act(AAct::Name),
                _ => {}
            }
            self.redraw();
            return;
        }
        if self.ui.wall.open {
            // a click off the front-end, or on nothing, closes the search box too
            if self.ui.wall.editing && !matches!(target, Some(Target::Wall(_))) {
                self.finish_editing();
            }
            match (button, target) {
                (MouseButton::Left, Some(target @ (Target::Button(_) | Target::SystemField | Target::LanguageField))) => self.press(target),
                (MouseButton::Left, Some(Target::Wall(crate::wall_draw::WHit::Bar))) => {
                    if let Some(wall) = &self.layout.wall {
                        let total = wall.grid.height(self.ui.wall.games.len()).max(wall.wall.h) as f32;
                        let (top, height) = thumb(wall.bar, self.ui.wall.scroll as f32, wall.wall.h as f32, total);
                        if y >= top && y < top + height {
                            self.drag = Some(Drag::WallThumb(y - top));
                        } else {
                            let page = if y < top { -wall.wall.h } else { wall.wall.h };
                            self.wall_scroll_to(self.ui.wall.scroll + page * 9 / 10);
                        }
                    }
                }
                // held on the covers or the strip: a drag scrolls them, a click answers when it is let go
                (MouseButton::Left, _) if self.wall_grabbed(target, (x, y)) => {}
                (MouseButton::Left | MouseButton::Right, Some(Target::Wall(hit))) => {
                    let (control, shift) = (self.mods.control_key() || self.mods.super_key(), self.mods.shift_key());
                    self.wall_press(hit, button == MouseButton::Right, control, shift);
                }
                _ => {}
            }
            self.redraw();
            return;
        }
        if self.ui.games.open && !self.ui.options_open {
            match (button, target) {
                (MouseButton::Left, Some(target @ (Target::Button(_) | Target::SystemField | Target::LanguageField))) => self.press(target),
                (MouseButton::Left, Some(target)) => self.games_press(target, false),
                (MouseButton::Right, Some(target)) => self.games_press(target, true),
                (_, None) => self.ui.games.editing = None,
                _ => {}
            }
            self.redraw();
            return;
        }
        match (button, target) {
            (MouseButton::Left, Some(target @ (Target::Opt(..) | Target::OptBar | Target::OptPanel))) => self.option_press(target),
            (MouseButton::Left, Some(target)) => self.press(target),
            (MouseButton::Right, Some(Target::Log)) => self.log_menu((x, y)),
            (MouseButton::Right, Some(Target::Heading(_) | Target::HeadingEdge(_))) => self.columns_menu(false),
            (MouseButton::Right, Some(Target::Row(index))) => {
                let key = self.ui.queue.rows[index].key.clone();
                if !self.ui.queue.selected.contains(&key) {
                    self.ui.queue.selected = HashSet::from([key.clone()]);
                    self.ui.queue.anchor = Some(index);
                }
                let keys = self.ui.queue.selected_keys();
                if keys.len() == 1 {
                    self.request("row_info", obj([("key", keys[0].clone().into())]), Pending::RowMenu((x, y)));
                } else {
                    self.open_row_menu((x, y), &Json::Null);
                }
            }
            _ => {}
        }
        self.redraw();
    }

    pub(crate) fn press(&mut self, target: Target) {
        let l = self.layout.clone();
        if !matches!(target, Target::Log | Target::LogBar) {
            self.ui.log.focused = false;
        }
        match target {
            Target::Button(_) => self.ui.pressed = Some(target),
            Target::SystemField if self.ui.ready && !self.ui.busy() => {
                let entries = view::system_entries(&self.ui);
                let chosen = if self.ui.system_mode == "auto" { 0 } else {
                    self.ui.system_order.iter().position(|id| *id == self.ui.system_mode).map_or(0, |at| at + 1)
                };
                let mut list = Dropdown::new(l.system_field, entries, chosen, Action::SystemPicked);
                list.groups = crate::model::family_groups(&self.ui.systems, &self.ui.system_order, 1, &self.ui.strings);
                list.makers = crate::model::maker_groups(&self.ui.systems, &self.ui.system_order, 1);
                list.tips = crate::model::machine_tips(&self.ui.systems, &self.ui.system_order, 1);
                list.footer = Some((crate::icons::Icon::Folder, self.ui.tr("roms_open")));
                self.ui.overlay = Some(Overlay::Dropdown(list));
            }
            Target::SystemInfo => {
                // a click keeps the explanation up (a hover shows it after a moment): it goes with the next move or click
                self.ui.tooltip = Some((self.ui.system_info_text(), self.mouse));
            }
            Target::VideoInfo => self.ui.tooltip = Some((self.ui.video_info_text(), self.mouse)),
            Target::LanguageField if self.ui.ready => {
                let entries: Vec<String> = self.ui.languages.iter().map(|(_, name)| name.clone()).collect();
                let chosen = self.ui.languages.iter().position(|(code, _)| *code == self.ui.language).unwrap_or(0);
                self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(l.language_field, entries, chosen, Action::LanguagePicked)));
            }
            Target::VideoField => {
                if let Some((entries, chosen)) = self.ui.video_choice() {
                    self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(l.video_field, entries, chosen, Action::VideoPicked)));
                }
            }
            Target::FormatField => {
                let (entries, chosen) = crate::phone::formats(&self.ui);
                self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(l.format_field, entries, chosen, Action::FormatPicked)));
            }
            Target::Heading(index) => self.sort_by(index),
            Target::HeadingEdge(edge) => self.columns_pressed(false, edge, self.mouse.0),
            Target::Row(index) => self.click_row(index),
            Target::TableEmpty => self.ui.queue.selected.clear(),
            Target::EmptyState => self.open_picker(false),
            Target::TipArrow => self.ui.tip = (self.ui.tip + 1) % DAILY_TIPS,
            Target::Log => self.log_press(),
            Target::Grip(grip) => self.grip_press(grip),
            Target::TableBar => {
                let total = self.ui.queue.rows.len() as f32;
                let (top, h) = thumb(l.table_bar, self.ui.table_first as f32, l.rows_shown as f32, total);
                let y = self.mouse.1;
                if y >= top && y < top + h {
                    self.drag = Some(Drag::TableThumb(y - top));
                } else {
                    let page = l.rows_shown.max(1);
                    self.ui.table_first = if y < top { self.ui.table_first.saturating_sub(page) } else { self.ui.table_first + page };
                    self.clamp_table();
                }
            }
            Target::LogBar => {
                let total = self.ui.log.lines.len() as f32;
                let shown = l.log_rows as f32;
                let first = (total - shown - self.ui.log.scroll as f32).max(0.0);
                let (top, h) = thumb(l.log_bar, first, shown, total);
                let y = self.mouse.1;
                if y >= top && y < top + h {
                    self.drag = Some(Drag::LogThumb(y - top));
                } else {
                    self.scroll_log(if y < top { l.log_rows as i32 } else { -(l.log_rows as i32) });
                }
            }
            _ => {}
        }
    }

    pub(crate) fn pointer_released(&mut self, event_loop: &ActiveEventLoop) {
        if let Some(Drag::Grip(held)) = self.drag {
            self.grip_released(held);
        }
        if let Some(Drag::WallGrab(held)) = self.drag {
            self.drag = None;
            self.wall_grab_released(held);
        }
        if let Some(Drag::Columns(held)) = self.drag.take() {
            self.columns_released(&held);
        }
        if matches!(self.drag, Some(Drag::LogSelect)) && self.ui.log.selected_range().is_none() {
            self.ui.log.selection = None;
        }
        self.drag = None;
        self.ui.gripped = None;
        self.panel_released();
        if self.ui.mp.open {
            self.mp_release();
        }
        match self.ui.pressed.take() {
            Some(Target::Button(btn)) if self.ui.hover == Some(Target::Button(btn)) => self.act(Action::Btn(btn), event_loop),
            Some(target @ Target::Opt(..)) if self.ui.hover == Some(target) => self.option_release(target),
            _ => {}
        }
        self.redraw();
    }

    pub(crate) fn scroll_log(&mut self, lines: i32) {
        let most = self.ui.log.lines.len().saturating_sub(self.layout.log_rows) as i32;
        self.ui.log.scroll = (self.ui.log.scroll as i32 + lines).clamp(0, most) as usize;
    }

    pub(crate) fn wheel(&mut self, lines: i32, event_loop: &ActiveEventLoop) {
        if self.wheel_dropdown(lines, event_loop) {
            self.redraw();
            return;
        }
        if let Some(overlay) = &mut self.ui.overlay {
            match overlay {
                Overlay::Dropdown(list) => list.wheel(lines),
                Overlay::Picker(picker) => picker.wheel(lines),
                Overlay::Sheet(sheet) => sheet.wheel(lines),
                Overlay::Bundle(card) => card.wheel(lines),
                Overlay::Phone(card) => card.wheel(lines),
                _ => {}
            }
            self.redraw();
            return;
        }
        if self.panel_wheel(lines) {
            self.redraw();
            return;
        }
        if self.ui.mp.modal() {
            self.mp_wheel(lines);
            self.redraw();
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            memory.scroll(-lines);
            self.redraw();
            return;
        }
        if let Some(board) = &mut self.ui.board {
            board.scroll(-lines);
            self.redraw();
            return;
        }
        if let Some(window) = &mut self.ui.covers {
            window.wheel(lines);
            self.redraw();
            return;
        }
        if self.ui.wall.open {
            let (x, y) = self.mouse;
            let over_strip = self.layout.wall.as_ref().is_some_and(|wall| wall.strip.contains(x, y));
            let control = self.mods.control_key() || self.mods.super_key();
            self.wall_wheel(lines, over_strip, control);
            self.redraw();
            return;
        }
        if self.ui.multi_shown() && self.ui.hover == Some(Target::Multi) {
            self.mp_wheel(lines);
            self.redraw();
            return;
        }
        if self.ui.games.open && !self.ui.options_open {
            self.games_wheel(lines);
            self.redraw();
            return;
        }
        if self.ui.options_open {
            self.option_wheel(lines);
            self.redraw();
            return;
        }
        let (x, y) = self.mouse;
        let l = &self.layout;
        if l.body.contains(x, y) || l.table_bar.contains(x, y) || l.heading.contains(x, y) {
            let first = self.ui.table_first as i32 - lines;
            self.ui.table_first = first.max(0) as usize;
            self.clamp_table();
        } else if l.log.contains(x, y) {
            self.scroll_log(lines);
        }
        self.redraw();
    }

    fn outcome(&mut self, outcome: Outcome, event_loop: &ActiveEventLoop) {
        match outcome {
            Outcome::Nothing => {}
            Outcome::Redraw => self.redraw(),
            Outcome::Close => {
                self.ui.overlay = None;
                self.picker_closed();
            }
            Outcome::Act(action) => {
                self.ui.overlay = None;
                self.act(action, event_loop);
            }
            Outcome::Stay(action) => self.act(action, event_loop),
            Outcome::Paste => self.prompt_paste(),
            Outcome::Navigate(path) => {
                let folders = matches!(&self.ui.overlay, Some(Overlay::Picker(picker)) if picker.folders_only);
                self.list_dir(path, folders);
            }
            Outcome::Picked(paths) => {
                self.ui.overlay = None;
                self.picker_picked(paths);
            }
        }
    }

    /// A picker (the window's or the system's) was closed with nothing chosen.
    pub(crate) fn picker_closed(&mut self) {
        // a reconversion's ROM lookup waits for its folder: a closed picker cancels it
        self.other_card_back();
        if let Some(purpose) = self.ui.picker_for.take() {
            if purpose == "lookup" {
                self.games_act(crate::games_app::GAct::LookupCancel);
            }
        }
        self.ui.options.picking = None;
    }

    /// Folders or files were chosen in a picker, for what `picker_for` says (no purpose: games to add).
    pub(crate) fn picker_picked(&mut self, paths: Vec<String>) {
        match self.ui.picker_for.take() {
            Some(key) if self.other_picked(&key, &paths) => {}
            Some(key) if self.extras_picked(&key, paths.clone()) => {}
            Some(key) if self.games_picked(&key, Some(paths.clone())) => {}
            Some(key) if self.knowledge_picked(&key, paths.clone()) => {}
            Some(key) => self.option_path_picked(key, paths),
            None => self.scan(paths, false),
        }
    }

    /// A key over what is open: its outcome, None when nothing is. `repeat`: the key is held.
    pub(crate) fn overlay_key(&mut self, key: &Key, typed: Option<&str>, repeat: bool, began: Instant) -> Option<Outcome> {
        let overlay = self.ui.overlay.as_mut()?;
        if !overlay.takes(began) || repeat && !overlay.takes_repeat(key) {
            return Some(Outcome::Nothing);
        }
        Some(match overlay {
            Overlay::Menu(_) if matches!(key, Key::Named(NamedKey::Escape)) => Outcome::Close,
            Overlay::Menu(_) => Outcome::Nothing,
            Overlay::Dropdown(_) if matches!(key, Key::Named(NamedKey::Escape)) => Outcome::Close,
            Overlay::Dropdown(list) => list.key(key),
            Overlay::Dialog(dialog) => dialog.key(key),
            Overlay::Picker(picker) => picker.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
            Overlay::Sheet(sheet) => sheet.key(key),
            Overlay::Phone(card) => card.key(key),
            Overlay::Prompt(card) => card.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
            Overlay::Bundle(card) => card.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
            Overlay::Program(card) => card.key(key, typed, self.mods.control_key() || self.mods.super_key(), self.mods.shift_key()),
        })
    }

    fn key(&mut self, key: &Key, typed: Option<&str>, repeat: bool, event_loop: &ActiveEventLoop) {
        if let Some(outcome) = self.overlay_key(key, typed, repeat, Instant::now()) {
            self.outcome(outcome, event_loop);
            self.redraw();
            return;
        }
        if self.panel_key(key, typed, repeat) {
            self.redraw();
            return;
        }
        if self.ui.mp.modal() {
            self.mp_key(key, typed);
            self.redraw();
            return;
        }
        if let Some(memory) = &mut self.ui.memory {
            let ask = memory.key(key);
            self.memory_ask(ask);
            self.redraw();
            return;
        }
        if let Some(board) = &mut self.ui.board {
            let ask = board.key(key);
            self.board_ask(ask);
            self.redraw();
            return;
        }
        if self.ui.covers.is_some() {
            self.covers_key(key, typed);
            self.redraw();
            return;
        }
        if self.ui.wall.open {
            let (control, shift) = (self.mods.control_key() || self.mods.super_key(), self.mods.shift_key());
            if self.wall_key(key, typed, control, shift) {
                self.redraw();
            }
            return;
        }
        if self.ui.pane_takes(key) {
            self.mp_key(key, typed);
            self.redraw();
            return;
        }
        let control = self.mods.control_key() || self.mods.super_key();
        // a field being typed in, or an Options slider with the keyboard: its keys are its own
        let typing = self.ui.options_open && (self.ui.options.editing.is_some() || self.ui.options.sliding.is_some())
            || self.ui.games.open && self.ui.games.editing.is_some();
        if !typing && !self.ui.games.open && self.log_key(typed, control, matches!(key, Key::Named(NamedKey::Escape))) {
            self.redraw();
            return;
        }
        if self.ui.options_open && self.option_tab(key) {
            self.redraw();
            return;
        }
        if !typing && self.band_key(key, event_loop) {
            self.redraw();
            return;
        }
        if self.ui.options_open {
            self.option_key(key, typed);
            self.redraw();
            return;
        }
        if self.ui.games.open && self.games_key(key, typed) {
            self.redraw();
            return;
        }
        match key {
            Key::Named(NamedKey::Escape) => self.ui.tooltip = None,
            _ if self.ui.games.open => return,
            Key::Named(NamedKey::Delete) => self.act(Action::RemoveSelected, event_loop),
            Key::Named(NamedKey::ArrowDown) => self.move_selection(1),
            Key::Named(NamedKey::ArrowUp) => self.move_selection(-1),
            Key::Named(NamedKey::PageDown) => self.move_selection(self.layout.rows_shown.max(1) as i32),
            Key::Named(NamedKey::PageUp) => self.move_selection(-(self.layout.rows_shown.max(1) as i32)),
            Key::Character(text) if control && text.eq_ignore_ascii_case("a") => self.act(Action::SelectAll, event_loop),
            Key::Character(text) if control && text.eq_ignore_ascii_case("o") => self.act(Action::Btn(Btn::AddRoms), event_loop),
            _ => return,
        }
        self.redraw();
    }

    /// Tab goes over the band's tiles and the radio's switch, Enter or Space presses the one lit, Escape leaves them. False when
    /// the key is not theirs.
    fn band_key(&mut self, key: &Key, event_loop: &ActiveEventLoop) -> bool {
        let Key::Named(named) = key else { return false };
        match (named, self.ui.band_focus) {
            (NamedKey::Tab, at) => self.ui.band_focus = crate::band::next(at, self.mods.shift_key(), self.ui.phone.offered),
            (NamedKey::Enter | NamedKey::Space, Some(btn)) if self.ui.enabled(btn) => self.act(Action::Btn(btn), event_loop),
            (NamedKey::Escape, Some(_)) => self.ui.band_focus = None,
            _ => return false,
        }
        true
    }

    // --- drawing ----------------------------------------------------------------------------------------------------------

    fn paint(&mut self) {
        let spinning = self.option_spinning();
        let alone = self.credits_alone();
        let stale = self.stale.replace(false);
        let (band, names) = (self.band_frame.replace(false), self.names_frame.replace(false));
        if (band || names) && !stale && (!band || self.paint_band_frame()) && (!names || self.paint_names()) {
            return;
        }
        let (Some(window), Some(surface), Some(text)) = (&self.window, &mut self.surface, &mut self.text) else { return };
        let size = window.inner_size();
        let (Some(width), Some(height)) = (NonZeroU32::new(size.width), NonZeroU32::new(size.height)) else { return };
        if surface.resize(width, height).is_err() {
            return;
        }
        let Ok(mut buffer) = surface.buffer_mut() else { return };
        let s = Scale(self.scale);
        let dimensions = (size.width as i32, size.height as i32);
        self.layout = view::layout(&self.ui, text, s, dimensions);
        self.layout_key = layout_key(&self.ui, dimensions, self.scale);
        crate::options::clamp_scrolls(&mut self.ui.options, &self.layout);
        let last = self.ui.queue.rows.len().saturating_sub(self.layout.rows_shown);
        self.ui.table_first = self.ui.table_first.min(last);
        if self.ui.converting && !self.ui.held || spinning || self.ui.games.open && self.ui.games.spinning() {
            self.ui.spin = (self.started.elapsed().as_secs_f32() * 1.1).fract();
        }
        let corners = self.ui.corners;
        let pal = self.ui.pal;
        let layout = self.layout.clone();
        // the window under the credits is drawn and veiled once, then copied: their frames cost their own card only
        let top = if alone { self.ui.extras.panels.pop() } else { None };
        if top.is_none() || stale || self.backdrop.len() != buffer.len() {
            let mut canvas = Canvas::new(&mut buffer, dimensions.0, dimensions.1);
            canvas.corners = corners;
            let mut paint = Paint { c: &mut canvas, text, icons: &mut self.icons, pal, s };
            view::paint(&mut self.ui, &layout, &mut paint);
            if top.is_some() {
                crate::extras_app::dim(&mut paint, dimensions);
            }
        }
        match top {
            None => self.backdrop = Vec::new(),
            Some(crate::extras_app::Panel::Credits(mut credits)) => {
                if stale || self.backdrop.len() != buffer.len() {
                    self.backdrop = buffer.to_vec();
                } else {
                    buffer.copy_from_slice(&self.backdrop);
                }
                let mut canvas = Canvas::new(&mut buffer, dimensions.0, dimensions.1);
                canvas.corners = corners;
                let mut paint = Paint { c: &mut canvas, text, icons: &mut self.icons, pal, s };
                let stage = credits.paint(&mut paint, dimensions, &self.ui.strings, &self.ui.version, self.ui.logo.as_ref());
                self.ui.extras_stage = stage.or(self.ui.extras_stage);
                self.ui.extras.panels.push(crate::extras_app::Panel::Credits(credits));
            }
            Some(other) => self.ui.extras.panels.push(other),
        }
        let _ = buffer.present();
        self.refresh_hover();
    }

    /// The band alone is on view: nothing over it, so a tile that plays can be drawn again by itself.
    fn band_bare(&self) -> bool {
        let ui = &self.ui;
        ui.ready && !ui.wall.open && !ui.mp.modal() && ui.overlay.is_none() && ui.tooltip.is_none() && ui.covers.is_none() && ui.board.is_none()
            && ui.memory.is_none() && ui.extras.panels.is_empty() && !self.layout.band.tiles.is_empty()
    }

    /// One frame of the band's plays: the moving tiles drawn again over the last picture, and nothing else. False when that
    /// picture is not there any more (the whole window is then drawn).
    fn paint_band_frame(&mut self) -> bool {
        if !self.band_bare() {
            return false;
        }
        let (Some(window), Some(surface), Some(text)) = (&self.window, &mut self.surface, &mut self.text) else { return false };
        let size = window.inner_size();
        let dimensions = (size.width as i32, size.height as i32);
        if dimensions != self.layout.size {
            return false;
        }
        let Ok(mut buffer) = surface.buffer_mut() else { return false };
        if buffer.age() != 1 || buffer.len() != (dimensions.0 * dimensions.1) as usize {
            return false;
        }
        let s = Scale(self.scale);
        let mut canvas = Canvas::new(&mut buffer, dimensions.0, dimensions.1);
        canvas.corners = self.ui.corners;
        let whole = canvas.clip;
        let mut damage = Vec::new();
        for part in self.ui.band_motion.moving() {
            let place = self.layout.band.place(part, s).intersect(self.layout.header);
            let mut paint = Paint { c: &mut canvas, text: &mut *text, icons: &mut self.icons, pal: self.ui.pal, s };
            paint.c.clip = whole.intersect(place);
            view::paint_band(&self.ui, &self.layout, &mut paint);
            if let (Some(width), Some(height)) = (NonZeroU32::new(place.w.max(0) as u32), NonZeroU32::new(place.h.max(0) as u32)) {
                damage.push(softbuffer::Rect { x: place.x.max(0) as u32, y: place.y.max(0) as u32, width, height });
            }
        }
        if self.ui.portrait_play().is_some() {
            let place = self.layout.corner.effect_place(&self.ui, s).intersect(self.layout.header);
            let mut paint = Paint { c: &mut canvas, text: &mut *text, icons: &mut self.icons, pal: self.ui.pal, s };
            paint.c.clip = whole.intersect(place);
            view::paint_corner(&mut self.ui, &self.layout, &mut paint);
            if let (Some(width), Some(height)) = (NonZeroU32::new(place.w.max(0) as u32), NonZeroU32::new(place.h.max(0) as u32)) {
                damage.push(softbuffer::Rect { x: place.x.max(0) as u32, y: place.y.max(0) as u32, width, height });
            }
        }
        damage.is_empty() || buffer.present_with_damage(&damage).is_ok()
    }

    /// The band's plays: what the pointer or the keyboard has just lit starts, and each frame comes at the screen's own rate.
    /// The last one draws the whole window, at rest.
    fn band_tick(&mut self) -> Option<Instant> {
        let now = Instant::now();
        let lit = crate::band::lit(&self.ui);
        self.ui.band_motion.follow(lit, now);
        // the bar was led to the front-end's tile: there, the front-end opens
        if self.ui.band_motion.led().is_some_and(|(_, due)| now >= due) {
            self.ui.band_motion.lead(None, now);
            self.enter_front_end(false);
        }
        let led = self.ui.band_motion.led();
        let strokes = crate::band::mark(&self.ui, crate::view::Btn::Multiplayer) == crate::band::Mark::Strokes;
        self.ui.band_motion.aim(led.map(|(tile, _)| tile).or(crate::band::shown(&self.ui)), strokes, now);
        let sooner = |at: Option<Instant>| match (at, led) {
            (Some(at), Some((_, due))) => Some(at.min(due)),
            (at, led) => at.or(led.map(|(_, due)| due)),
        };
        // the portrait's animation is a part of the band like a tile's play: under the pointer only, from its start
        match (self.ui.hover == Some(Target::Portrait), self.ui.portrait_since) {
            (true, None) => self.ui.portrait_since = Some(now),
            (false, Some(_)) => self.ui.portrait_since = None,
            _ => {}
        }
        let portrait = self.ui.portrait_play().is_some() && self.ui.wall.focused_window;
        if self.ui.wall.open || self.ui.band_motion.moving().next().is_none() && !portrait {
            if self.band_next.take().is_some() {
                self.redraw();
            }
            return sooner(None);
        }
        let window = self.window.as_ref()?;
        let due = self.band_next.unwrap_or(now);
        if due > now {
            return sooner(Some(due));
        }
        let rate = window.current_monitor().and_then(|monitor| monitor.refresh_rate_millihertz()).unwrap_or(60_000).clamp(30_000, 240_000);
        let step = Duration::from_nanos(1_000_000_000_000 / rate as u64);
        self.band_frame.set(true);
        window.request_redraw();
        // on the beat of the last frame, unless it is long gone
        let next = if now - due < step { due + step } else { now + step };
        self.band_next = Some(next);
        sooner(Some(next))
    }

    /// The next moment something must move on its own: the spinner's next frame, a hint to show.
    fn next_wake(&mut self) -> Option<Instant> {
        if self.lookup_again() || self.setup_due() || self.tools_question_due() || self.restart_due() {
            self.redraw();
        }
        if self.geometry_due.is_some_and(|due| Instant::now() >= due) {
            self.keep_geometry();
        }
        let mut wake: Option<Instant> = self.games_tick().into_iter().chain(self.geometry_due).chain(self.presence_tick()).chain(self.other_tick()).min();
        // what moves by itself asks for its frame when it is due, at the fastest period asked: a redraw asked on every turn
        // of the loop drew as fast as the processor could (Arthur, 13 Dec 2026)
        let mut every: Option<u64> = None;
        let mut moving = |period: u64| every = Some(every.map_or(period, |other: u64| other.min(period)));
        let (said, scan_speaks) = self.ui.scan_tick(Instant::now());
        if said {
            self.redraw();
        }
        wake = wake.into_iter().chain(scan_speaks).min();
        if let Some(at) = self.band_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        if let Some(at) = self.names_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        if let Some(at) = self.mp_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        self.pad_gate();
        if let Some(at) = self.wall_tick() {
            wake = Some(wake.map_or(at, |other| other.min(at)));
        }
        // the log's welcome plays while its panel shows, and jumps to its end when hidden
        let log_shown = !self.ui.games.open && !self.ui.options_open;
        if let Some(welcome) = &mut self.ui.log.welcome {
            let now = Instant::now();
            welcome.shown(log_shown, now);
            if welcome.animated(now) {
                moving(20);
            }
        }
        if let Some(since) = self.convert_tick() {
            moving(if since < crate::band_motion::PLAY { 16 } else { 50 });
        }
        if self.ui.converting && !self.ui.held || self.option_spinning() || self.ui.games.open && self.ui.games.spinning() {
            moving(50);
        }
        if let Some(period) = self.wall_period() {
            moving(period);
        }
        // the account's animations: a card's rolling count, the podium rising, the footer's spinner
        let prompt = matches!(&self.ui.overlay, Some(Overlay::Prompt(card)) if card.animated());
        let board = self.ui.board.as_ref().and_then(|board| board.tick_ms());
        let account = if prompt || self.ui.player.counting() { Some(40) } else { board };
        if let Some(period) = account {
            moving(period);
        }
        if let Some(period) = self.panels_animated() {
            moving(period);
        }
        self.phone_colours();
        // the toolbar's strip: its stripes, its bar that fills, its line that stays the time to be read
        let gone = self.ui.strip.tick(Instant::now());
        if self.ui.strip.moving() && self.layout.strip.is_some() || gone {
            moving(33);
        }
        if let Some(period) = every {
            let now = Instant::now();
            let step = Duration::from_millis(period);
            let mut due = self.anim_next.map_or(now, |at| at.min(now + step));
            if due <= now {
                // the credits' own frames keep the veiled window; anything else is a whole frame
                if period == crate::credits::FRAME_MS && self.credits_alone() {
                    if let Some(window) = &self.window {
                        window.request_redraw();
                    }
                } else {
                    self.redraw();
                }
                due = now + step;
            }
            self.anim_next = Some(due);
            wake = Some(wake.map_or(due, |other| other.min(due)));
        } else {
            self.anim_next = None;
        }
        if let Some(stage) = self.ui.extras_stage.take() {
            self.credits_stage(stage);
        }
        if let Some(deadline) = self.close_deadline {
            wake = Some(wake.map_or(deadline, |other| other.min(deadline)));
        }
        if let (Some(since), None, None) = (self.hover_since, &self.ui.tooltip, &self.ui.overlay) {
            let at = since + Duration::from_millis(450);
            if at <= Instant::now() {
                if let Some(target) = self.ui.hover {
                    let text = match target {
                        Target::Row(index) => self.phone_hint(false, index).or_else(|| self.row_hint(index)),
                        Target::GRow(index) => self.phone_hint(true, index),
                        Target::Heading(index) => self.column_tip(false, index),
                        Target::GHeading(index) => self.column_tip(true, index),
                        Target::Opt(column, index) => self.layout.options.as_ref().and_then(|placed| placed.widget(column, index))
                            .and_then(|widget| widget.tip.clone()).filter(|tip| !tip.trim().is_empty()),
                        _ => self.ui.tooltip_for(target),
                    };
                    self.ui.tooltip = text.map(|text| (text, self.mouse));
                }
                self.hover_since = None;
                self.redraw();
            } else {
                wake = Some(wake.map_or(at, |other| other.min(at)));
            }
        }
        wake
    }

    /// The play of Convert all's or Convert's picture: how long it has run, None once its last frame was drawn.
    fn convert_tick(&mut self) -> Option<Duration> {
        let lit = match self.ui.hover {
            Some(Target::Button(btn @ (Btn::ConvertAll | Btn::Convert))) if self.ui.enabled(btn) => Some(btn),
            _ => None,
        };
        match (lit, self.ui.convert_play) {
            (Some(btn), played) if played.is_none_or(|(before, _)| before != btn) => self.ui.convert_play = Some((btn, Instant::now())),
            // left early, the play ends by itself; entered again later, it plays again
            (None, Some((_, since))) if since.elapsed() >= crate::band_motion::PLAY => self.ui.convert_play = None,
            _ => {}
        }
        self.ui.convert_play.map(|(_, since)| since.elapsed()).filter(|since| *since < crate::band_motion::PLAY + Duration::from_millis(60))
    }

    /// A row's hint: where its file is, whole (its column cuts it; Arthur, 22 December 2026), every disc of a set grouped here, under
    /// the whole text of the cell under the pointer when the list shows it cut.
    fn row_hint(&mut self, index: usize) -> Option<String> {
        let cut = self.cut_cell(index);
        let path = self.ui.queue.rows.get(index).map(|row| if row.files.is_empty() { row.place().to_string() } else { row.files.join("\n") })
            .filter(|path| !path.is_empty());
        // one game of an archive of several: which one
        let inner = self.ui.queue.rows.get(index).map(|row| row.variant.trim().to_string()).filter(|inner| !inner.is_empty());
        let path = match (path, inner) {
            (Some(path), Some(inner)) => Some(format!("{path}\n› {inner}")),
            (path, _) => path,
        };
        match (cut, path) {
            (Some(cut), Some(path)) => Some(format!("{cut}\n{path}")),
            (cut, path) => cut.or(path),
        }
    }

    /// The whole text of the cell under the pointer when the list shows it cut (« … »).
    fn cut_cell(&mut self, index: usize) -> Option<String> {
        let text = self.text.as_mut()?;
        let l = &self.layout;
        let x = self.mouse.0 - l.heading.x;
        let &(column, _, width) = l.columns.iter().find(|&&(_, at, w)| x >= at && x < at + w)?;
        let rows = &self.ui.queue.rows;
        if column == crate::model::Column::File {
            return None;            // the hint says it whole
        }
        if column == crate::model::Column::Report {
            return (!rows.get(index)?.reported.is_empty()).then(|| self.ui.tr("report_mark"));
        }
        let value = RowTexts { strings: &self.ui.strings, systems: &self.ui.systems }.column(rows.get(index)?, column, rows);
        let room = width - 2 * Scale(self.scale).px(8.0);
        (text.width(&value, crate::text::Style::ui(Scale(self.scale).pt(9.0))) > room).then_some(value)
    }

    /// The program's icon drawn for `side` pixels: the small ones have their own drawing (the large one shrunk by the system into
    /// the title bar was a smudge, Arthur, 14 Dec 2026).
    fn window_icon(&self, side: f64) -> Option<winit::window::Icon> {
        let file = std::fs::read(self.assets.join(format!("Retro-Recomp-icon-{}.png", icon_size(side)))).ok()?;
        let (width, height, rgba) = crate::png::decode_rgba(&file)?;
        winit::window::Icon::from_rgba(rgba, width as u32, height as u32).ok()
    }

    fn create_window(&mut self, event_loop: &ActiveEventLoop) {
        // the design size (1120 x 940 at 96 dpi), never beyond the screen; the least size likewise (gui_window.LEAST_HEIGHT)
        let (mut room_w, mut room_h) = (1120.0, 940.0);
        if let Some(monitor) = event_loop.primary_monitor() {
            let logical = monitor.size().to_logical::<f64>(monitor.scale_factor());
            room_w = logical.width - 40.0;
            room_h = logical.height - 90.0;
        }
        let mut attributes = Window::default_attributes()
            .with_title("Retro-Recomp")
            .with_inner_size(LogicalSize::new(1120f64.min(room_w), 940f64.min(room_h)))
            .with_min_inner_size(least_size(room_w, room_h, std::env::var_os("RETRO_RECOMP_TURNING_SCREEN").is_some()));
        // where it was last time, as it was (Arthur, 16 December 2026): set before it is created, so the first frame is already
        // there; a place no screen holds any more is centred on the first one (local::placed)
        let screens: Vec<crate::local::Screen> = event_loop.primary_monitor().into_iter().chain(event_loop.available_monitors())
            .map(|monitor| crate::local::Screen { x: monitor.position().x, y: monitor.position().y, width: monitor.size().width,
                                                  height: monitor.size().height, scale: monitor.scale_factor() })
            .collect();
        let kept = self.root.as_ref().and_then(|root| crate::local::saved_geometry(&crate::local::data_folder(root)));
        if let Some(place) = kept.map(|kept| crate::local::placed(kept, &screens)) {
            attributes = attributes.with_position(PhysicalPosition::new(place.x, place.y))
                .with_inner_size(LogicalSize::new(place.width, place.height))
                .with_maximized(place.maximized);
            self.window_normal = Some(crate::local::Geometry { maximized: false, ..place });
        }
        let scale = event_loop.primary_monitor().map_or(1.0, |monitor| monitor.scale_factor());
        attributes = attributes.with_window_icon(self.window_icon(if cfg!(windows) { 16.0 * scale } else { 64.0 }));
        #[cfg(windows)]
        {
            use winit::platform::windows::WindowAttributesExtWindows;
            attributes = attributes.with_taskbar_icon(self.window_icon(32.0 * scale));
        }
        #[cfg(all(unix, not(target_os = "macos")))]
        {
            // what Linux desktops match the launcher's StartupWMClass and the Wayland app id against
            use winit::platform::wayland::WindowAttributesExtWayland;
            use winit::platform::x11::WindowAttributesExtX11;
            attributes = WindowAttributesExtX11::with_name(attributes, "Retro-Recomp", "Retro-Recomp");
            attributes = WindowAttributesExtWayland::with_name(attributes, "Retro-Recomp", "Retro-Recomp");
        }
        let window = match event_loop.create_window(attributes) {
            Ok(window) => Rc::new(window),
            Err(error) => {
                eprintln!("Retro-Recomp: no window: {error}");
                event_loop.exit();
                return;
            }
        };
        self.scale = window.scale_factor() as f32;
        let context = softbuffer::Context::new(window.clone());
        let surface = context.as_ref().ok().and_then(|context| softbuffer::Surface::new(context, window.clone()).ok());
        if surface.is_none() {
            eprintln!("Retro-Recomp: no drawing surface");
            event_loop.exit();
            return;
        }
        self.context = context.ok();
        self.surface = surface;
        self.window = Some(window);
        self.geometry_kept = self.geometry_now().or(kept);
    }

    /// The window's place and size now (local::Geometry), None in full screen or minimised (nothing of those is kept).
    pub(crate) fn geometry_now(&mut self) -> Option<crate::local::Geometry> {
        let window = self.window.as_ref()?;
        if window.fullscreen().is_some() || window.is_minimized() == Some(true) {
            return None;
        }
        let maximized = window.is_maximized();
        if !maximized {
            let position = window.outer_position().ok()?;
            let size = window.inner_size();
            self.window_normal = Some(crate::local::Geometry::of_window((position.x, position.y), (size.width, size.height),
                                                                        window.scale_factor(), false));
        }
        self.window_normal.map(|normal| crate::local::Geometry { maximized, ..normal })
    }

    /// Moved or sized: kept a second after the last change.
    fn geometry_moved(&mut self) {
        if self.window.is_some() {
            self.geometry_due = Some(Instant::now() + Duration::from_secs(1));
        }
    }

    /// The place and size go to the preferences when they changed (the bridge merges them into the file).
    pub(crate) fn keep_geometry(&mut self) {
        self.geometry_due = None;
        if let Some(place) = self.geometry_now().filter(|place| Some(*place) != self.geometry_kept) {
            self.geometry_kept = Some(place);
            self.request("preferences", obj([("values", obj([(crate::local::WINDOW_KEY, place.to_json())]))]), Pending::Ignore);
        }
    }
}

/// The least width of the upright window: its header holds the tiles, the radio sign, the phone and the two buttons (band.rs).
const UPRIGHT_LEAST: f64 = 520.0;

/// The window's least size in the room of the first screen. A screen higher than wide, or one that turns (a phone: RETRO_RECOMP_TURNING_SCREEN,
/// set by whoever starts the window there), lets it be narrow enough for the upright layout (view.rs, `narrow`).
fn least_size(room_w: f64, room_h: f64, turns: bool) -> LogicalSize<f64> {
    let width: f64 = if turns || room_h > room_w { UPRIGHT_LEAST } else { 1060.0 };
    LogicalSize::new(width.min(room_w), 530f64.min(room_h))
}

/// The fields of a record as format values: numbers and texts.
pub(crate) fn json_args(value: &Json) -> Vec<(String, Arg)> {
    value.obj().iter().filter_map(|(name, value)| match value {
        Json::Num(number) => Some((name.clone(), Arg::N(*number))),
        Json::Str(text) => Some((name.clone(), Arg::S(text.clone()))),
        Json::Bool(flag) => Some((name.clone(), Arg::N(*flag as u8 as f64))),
        _ => None,
    }).collect()
}

impl ApplicationHandler<UserEvent> for App {
    fn resumed(&mut self, event_loop: &ActiveEventLoop) {
        if self.window.is_none() {
            self.create_window(event_loop);
            if let Some(fullscreen) = self.front_end_at_start.take() {
                self.enter_front_end(fullscreen);
            }
        }
    }

    fn user_event(&mut self, event_loop: &ActiveEventLoop, event: UserEvent) {
        match event {
            UserEvent::Bridge(incoming) => self.on_bridge(incoming, event_loop),
            UserEvent::Cover(done) => self.wall_decoded(*done),
        }
    }

    fn window_event(&mut self, event_loop: &ActiveEventLoop, _id: WindowId, event: WindowEvent) {
        match event {
            WindowEvent::CloseRequested => self.close_window(event_loop),
            WindowEvent::RedrawRequested => self.paint(),
            WindowEvent::Resized(_) => {
                self.geometry_moved();
                self.redraw();
            }
            WindowEvent::Moved(_) => self.geometry_moved(),
            WindowEvent::Focused(focused) if !focused || !self.ui.ready => {
                self.ui.wall.focused_window = focused;
                self.wall_grab_dropped();       // its release may never come here
            }
            WindowEvent::Focused(true) if self.ui.ready => {
                self.ui.wall.focused_window = true;
                self.games_present();
                // games played or converted elsewhere meanwhile: what changed is read again, at most every 20 s
                if self.ui.games.open {
                    self.request("games_refresh", obj([("every", Json::Num(20.0))]), Pending::Ignore);
                }
                // back from a page of the site (a purchase, a new portrait): the corner is read again when it is due
                self.player_focus();
                self.mp_focus();
            }
            WindowEvent::ScaleFactorChanged { scale_factor, .. } => {
                self.scale = scale_factor as f32;
                if let Some(window) = self.window.as_ref().filter(|_| cfg!(windows)) {
                    window.set_window_icon(self.window_icon(16.0 * scale_factor));
                }
                self.redraw();
            }
            WindowEvent::ModifiersChanged(modifiers) => self.mods = modifiers.state(),
            // X11 moves the mouse with the finger, before it gives the finger's own move: the finger alone says what it holds
            WindowEvent::CursorMoved { .. } | WindowEvent::CursorLeft { .. } if self.finger.is_some() => {}
            WindowEvent::CursorMoved { position: PhysicalPosition { x, y }, .. } => self.pointer_moved(x as i32, y as i32),
            WindowEvent::CursorLeft { .. } => {
                self.mouse = (-1, -1);
                if self.drag.is_none() && self.ui.overlay.is_none() {
                    self.ui.hover = None;
                    self.ui.tooltip = None;
                    self.hover_since = None;
                    self.redraw();
                }
            }
            WindowEvent::MouseInput { state: ElementState::Pressed, button, .. } => {
                self.ui.wall.other.by_pad = false;
                self.pointer_pressed(button, event_loop);
            }
            WindowEvent::MouseInput { state: ElementState::Released, button: MouseButton::Left, .. } => self.pointer_released(event_loop),
            WindowEvent::MouseWheel { delta, .. } => {
                let lines = match delta {
                    MouseScrollDelta::LineDelta(_, y) => (y * 3.0).round() as i32,
                    MouseScrollDelta::PixelDelta(position) => (position.y / (24.0 * self.scale as f64)).round() as i32,
                };
                if lines != 0 {
                    self.ui.tooltip = None;
                    self.wheel(lines, event_loop);
                }
            }
            WindowEvent::KeyboardInput { event, .. } if event.state == ElementState::Pressed => {
                self.ui.wall.other.by_pad = false;
                self.key(&event.logical_key, event.text.as_deref(), event.repeat, event_loop);
            }
            WindowEvent::Touch(touch) => {
                self.ui.wall.other.by_pad = false;
                self.touched(touch, event_loop);
            }
            WindowEvent::DroppedFile(path) => self.dropped.push(path.to_string_lossy().into_owned()),
            _ => {}
        }
    }

    fn about_to_wait(&mut self, event_loop: &ActiveEventLoop) {
        self.idle(event_loop);
    }

    fn exiting(&mut self, _event_loop: &ActiveEventLoop) {
        if let Some(bridge) = &mut self.bridge {
            bridge.quit();
        }
    }
}

impl App {
    /// The close button, or « Quit » of the front-end: a running conversion asks first.
    fn close_window(&mut self, event_loop: &ActiveEventLoop) {
        match self.ui.closing(self.close_when_idle) {
            Closing::Room => {
                self.mp_may_close(crate::mp_app::MAct::CloseApp);
            }
            Closing::Now => {
                self.act(Action::CloseNow, event_loop);
                return;
            }
            Closing::Line | Closing::Update => self.ui.overlay = Some(Overlay::Dialog(closing_card(&self.ui, self.close_when_idle))),
        }
        self.redraw();
    }

    fn idle(&mut self, event_loop: &ActiveEventLoop) {
        if let Some(deadline) = self.close_deadline {
            let sending = self.ui.player.sending.iter().any(|key| key == "sending_discoveries");
            let answered = !self.pending.values().any(|pending| matches!(pending, Pending::Account(crate::account_app::APending::Closing)));
            if answered && (!sending || Instant::now() >= deadline) || self.bridge.is_none() {
                if let Some(bridge) = &mut self.bridge {
                    bridge.quit();
                }
                self.bridge = None;
                event_loop.exit();
                return;
            }
        }
        if self.exit_now {
            if let Some(bridge) = &mut self.bridge {
                bridge.quit();
            }
            self.bridge = None;
            event_loop.exit();
            return;
        }
        // the front-end: « Quit Retro-Recomp? » answered yes, and the pad's moves in a dialog of the window
        if std::mem::take(&mut self.ui.wall.quit) {
            if self.ui.wall.fullscreen {
                self.set_wall_fullscreen(false);
            }
            self.close_window(event_loop);
        }
        for key in std::mem::take(&mut self.ui.wall.pad_keys) {
            self.key(&Key::Named(key), None, false, event_loop);
        }
        if !self.dropped.is_empty() && self.ui.ready {
            let paths = std::mem::take(&mut self.dropped);
            // dropped on the card of « Other », an image is its picture; on a path field of Options, a file or folder fills it; anywhere else,
            // it joins the queue
            if !self.setup_drop(&paths) && !self.other_drop(&paths) && !self.covers_drop(&paths) && !self.option_drop(&paths) {
                if self.ui.games.open && !self.ui.options_open {
                    self.ui.games.open = false; // ROMs dropped on Compiled Games join the queue, shown again
                }
                self.scan(paths, false);
            }
            self.redraw();
        }
        self.firmware_go_on();
        self.copies_go_on();
        self.other_go_on();
        match self.next_wake() {
            Some(at) => event_loop.set_control_flow(ControlFlow::WaitUntil(at)),
            None => event_loop.set_control_flow(ControlFlow::Wait),
        }
    }

}

/// The question asked after an addition that brought converted games: its words, its two buttons and what Escape does.
/// « Remove them » takes the rows out of the list; « Keep them », the default, changes nothing.
pub(crate) fn compiled_prompt(strings: &Strings, keys: Vec<String>) -> (String, Vec<Choice>, Action) {
    let message = strings.f("compiled_prompt", &[("count", keys.len().into())]);
    let choices = vec![
        Choice { label: strings.t("compiled_remove"), note: String::new(), primary: false, action: Action::LeaveCompiled(keys.clone()) },
        Choice { label: strings.t("compiled_keep"), note: String::new(), primary: true, action: Action::KeepCompiled(keys.clone()) },
    ];
    (message, choices, Action::KeepCompiled(keys))
}

#[cfg(test)]
#[path = "preview.rs"]
mod preview;

#[cfg(test)]
#[path = "match_rig.rs"]
mod match_rig;

#[cfg(test)]
mod protocol_tests {
    use super::*;

    #[test]
    fn the_queue_says_where_a_rom_is_cut_in_its_column_and_whole_under_the_pointer() {
        let Some(mut app) = App::for_tests() else { return };
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = Text::load(&assets, false).unwrap();
        let row = |json: &str| crate::model::Row::from_json(&Json::parse(json).unwrap());
        app.ui.queue.rows = vec![
            row(r#"{"key":"a","path":"/roms/snes/Zelda.sfc","title":"A title much too long for the column it is written in, whatever is done"}"#),
            row(r#"{"key":"b","path":"/datas/psx/0123/FF7.m3u","files":["/iso/FF7/FF7 (Disc 1).cue","/iso/FF7/FF7 (Disc 2).cue"],"title":"FF7"}"#),
            row(r#"{"key":"c","path":"/arcade/Bloodwych.lha","files":[],"variant":"Bloodwych/Extended.slave","title":"Bloodwych"}"#)];
        app.layout = view::layout(&app.ui, &mut text, Scale(1.0), (1120, 940));
        app.text = Some(text);
        let over = |app: &mut App, column: crate::model::Column| {
            let &(_, at, w) = app.layout.columns.iter().find(|(placed, _, _)| *placed == column).unwrap();
            app.mouse = (app.layout.heading.x + at + w / 2, app.layout.body.y + 5);
        };
        over(&mut app, crate::model::Column::File);
        assert_eq!(app.row_hint(0).as_deref(), Some("/roms/snes/Zelda.sfc"), "once, whole");
        assert_eq!(app.row_hint(1).as_deref(), Some("/iso/FF7/FF7 (Disc 1).cue\n/iso/FF7/FF7 (Disc 2).cue"), "the discs, not the playlist made here");
        over(&mut app, crate::model::Column::Title);
        assert!(app.row_hint(0).unwrap().ends_with("whatever is done\n/roms/snes/Zelda.sfc"));
        assert_eq!(app.row_hint(2).as_deref(), Some("/arcade/Bloodwych.lha\n› Bloodwych/Extended.slave"), "which game of the archive");
        // by file name, whatever the folder, both ways
        let at = app.layout.columns.iter().position(|(column, _, _)| *column == crate::model::Column::File).unwrap();
        let keys = |app: &App| app.ui.queue.rows.iter().map(|row| row.key.clone()).collect::<String>();
        app.sort_by(at);
        assert_eq!(keys(&app), "cba");
        app.sort_by(at);
        assert_eq!(keys(&app), "abc");
        // the list of the English window at its first size is 934 wide: every column has its designed width there
        assert_eq!(crate::model::COLUMNS.iter().map(|column| column.caption().1).sum::<i32>(), 934);
    }

    #[test]
    fn a_line_that_converted_a_game_with_disc_exes_asks_once_to_remove_them() {
        // the row's display status is « created », never « success »: the question must come from the result (review, 21 Dec 2026)
        let Some(mut app) = App::for_tests() else { return };
        app.ui.strings.set([("earlier_notice", "Old exes:\n{names}\n\nRemove them?"), ("delete_game_final", "Deleted for good.")].iter()
            .map(|(key, text)| (key.to_string(), text.to_string())).collect());
        app.ui.queue.rows = vec![crate::model::Row::from_json(&Json::parse(
            r#"{"key":"p0","path":"/roms/G.m3u","title":"G","system":"psx","size":1,"video_hint":"ntsc","status":"waiting"}"#).unwrap())];
        let result = Json::parse(r#"{"key":"p0","result":{"status":"success","executable":"/g/G (3).exe",
            "earlier":[{"disc":1,"executable":"/g/G.exe","trash":true},{"disc":2,"executable":"/g/G (2).exe","trash":false}]}}"#).unwrap();
        app.on_event("job_result", &result);
        assert_eq!(app.ui.queue.rows[0].status, "created");
        app.on_event("line_done", &Json::parse("{}").unwrap());
        let Some(Overlay::Dialog(dialog)) = &app.ui.overlay else { panic!("the Remove / Keep question is shown") };
        assert!(dialog.message.contains("G.exe") && dialog.message.contains("G (2).exe"), "{}", dialog.message);
        assert_eq!(dialog.message, "Old exes:\n• G.exe\n• G (2).exe\n\nRemove them?\n\nDeleted for good.", "one exe without a Recycle Bin");
        assert!(matches!(&dialog.choices[0].action, Action::Extra(crate::extras::XAct::EarlierRemove(keys)) if keys == &["p0".to_string()]));
        assert!(dialog.choices[1].primary, "Keep is the default");
        app.ui.overlay = None;
        app.on_event("line_done", &Json::parse("{}").unwrap());
        assert!(app.ui.overlay.is_none(), "asked once per row");
    }

    #[test]
    fn a_lookup_question_another_card_replaced_is_asked_again_until_it_is_answered() {
        let Some(mut app) = App::for_tests() else { return };
        let asked = |app: &App| matches!(&app.ui.overlay, Some(Overlay::Dialog(dialog))
            if dialog.choices.iter().any(|choice| matches!(choice.action, Action::Games(crate::games_app::GAct::LookupCancel))));
        app.on_event("lookup_ask", &Json::parse(r#"{"console":"NES","count":1,"titles":["G"],"again":true}"#).unwrap());
        assert!(asked(&app));
        app.offer_compiled(vec!["a".to_string()]);
        assert!(!asked(&app) && !app.lookup_again(), "the other card is read first");
        app.ui.overlay = None;
        assert!(app.lookup_again() && asked(&app));
        app.ui.overlay = None;
        app.games_act(crate::games_app::GAct::LookupCancel);
        assert!(!app.lookup_again() && app.ui.overlay.is_none(), "answered: never asked again");
    }

    #[test]
    fn the_converted_games_prompt_removes_or_keeps_and_escape_keeps() {
        let mut strings = Strings::default();
        strings.set([("compiled_prompt", "{count} games are already converted. Remove them from the list?"),
                     ("compiled_remove", "Remove them"), ("compiled_keep", "Keep them")].iter()
            .map(|(key, text)| (key.to_string(), text.to_string())).collect());
        let keys = vec!["a".to_string(), "b".to_string()];
        let (message, choices, escape) = compiled_prompt(&strings, keys.clone());
        assert_eq!(message, "2 games are already converted. Remove them from the list?");
        assert_eq!(choices.iter().map(|choice| choice.label.as_str()).collect::<Vec<_>>(), ["Remove them", "Keep them"]);
        assert!(matches!(&choices[0].action, Action::LeaveCompiled(removed) if *removed == keys), "the first button takes the rows out");
        assert!(matches!(&choices[1].action, Action::KeepCompiled(kept) if *kept == keys), "the second keeps them");
        assert!(choices[1].primary && !choices[0].primary, "keeping is the default");
        assert!(matches!(escape, Action::KeepCompiled(_)), "Escape changes nothing");
    }

    #[test]
    fn a_change_of_size_scale_or_view_makes_the_layout_stale() {
        // the hit test rebuilds the layout when this key differs from the one it was built for (the full-screen switch, a resize, a DPI change)
        let mut ui = Ui::new();
        let base = layout_key(&ui, (1120, 800), 1.0);
        assert_eq!(base, layout_key(&ui, (1120, 800), 1.0));
        assert_ne!(base, layout_key(&ui, (1920, 1080), 1.0), "resized");
        assert_ne!(base, layout_key(&ui, (1120, 800), 1.5), "scale changed");
        ui.wall.open = true;
        let front_end = layout_key(&ui, (1120, 800), 1.0);
        assert_ne!(base, front_end, "the front-end opened");
        ui.wall.fullscreen = true;
        assert_ne!(front_end, layout_key(&ui, (1120, 800), 1.0), "full screen switched on at the same size");
    }

    #[test]
    fn a_preparation_gives_the_status_line_back_and_a_base_update_says_it_ended() {
        let mut ui = Ui::new();
        ui.strings.set([("prep_base_ask".to_string(), "asking".to_string())].into_iter().collect());
        let figures = Json::parse("{}").unwrap();
        ui.set_status("ready", Vec::new());
        ui.preparation(&Json::Str("base_ask".into()), &figures);
        ui.preparation(&Json::Null, &figures);
        assert_eq!(ui.status.0, "ready", "a base update outside a batch never leaves « batch running »");
        ui.strings.set([("base_updated".to_string(), "updated to {version}".to_string())].into_iter().collect());
        let before = ui.log.lines.len();
        ui.preparation(&Json::Str("base_done".into()), &Json::parse(r#"{"version":2,"size":"1 KiB"}"#).unwrap());
        assert_eq!(ui.status.0, "base_updated");
        assert_eq!(ui.log.lines.len(), before, "the services write that line: the window never writes it a second time");
    }

    #[test]
    fn only_an_error_text_is_a_failure_and_a_games_error_is_not() {
        // « Report a problem » showed an empty box and no form (9 Dec 2026): the preview's answer carried the game's error,
        // empty for a manual report, under the key that means a failed request. It is `game_error` now.
        let preview = Json::parse(r#"{"re":4,"signed_in":true,"game_error":"","preview":"","required":true}"#).unwrap();
        assert_eq!(failure_of(&preview), None);
        let failed_game = Json::parse(r#"{"re":5,"game_error":"the build failed","preview":"error:\nthe build failed"}"#).unwrap();
        assert_eq!(failure_of(&failed_game), None, "a game that failed is still a report to write");
        assert_eq!(failure_of(&Json::parse(r#"{"re":6,"error":"the service is unreachable"}"#).unwrap()).as_deref(), Some("the service is unreachable"));
        assert_eq!(failure_of(&Json::parse(r#"{"re":7,"error":null}"#).unwrap()), None);
    }

    #[test]
    fn an_import_writes_its_found_files_its_reading_now_and_then_and_always_its_end() {
        // Vicious, 16 December 2026: « Looking for games… 0 files found » while 121 were, then « Reading… 1 / 121 » and nothing more
        let mut ui = Ui::new();
        ui.strings.set([("import_scanning", "Found {count}"), ("import_reading", "Read {done} / {total}"), ("drop_added", "{count} added")]
            .map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
        let start = Instant::now();
        let at = |ms: u64| start + Duration::from_millis(ms);
        ui.import_progress("import_scanning", vec![("count", 0usize.into())], at(0));
        ui.import_progress("import_scanning", vec![("count", 40usize.into())], at(300));
        for done in 1..=121usize {
            ui.import_progress("import_reading", vec![("done", done.into()), ("total", 121usize.into())], at(400 + done as u64 * 40));
        }
        ui.import_end();
        ui.set_status("drop_added", vec![("count", 12usize.into())]);
        let lines: Vec<&str> = ui.log.lines.iter().map(String::as_str).collect();
        assert_eq!(lines.first(), Some(&"Found 121"), "the files found, as many as are read; never « 0 »: {lines:?}");
        assert_eq!(lines.last(), Some(&"12 added"));
        assert_eq!(lines[lines.len() - 2], "Read 121 / 121", "the reading ends on its last figures");
        assert!(lines.len() <= 6, "now and then, not a line a file: {lines:?}");
        assert!(lines.windows(2).all(|pair| pair[0] != pair[1]), "never the same line twice");
        // a short import: its ends only
        ui.log.clear();
        ui.import_progress("import_reading", vec![("done", 1usize.into()), ("total", 2usize.into())], at(9000));
        ui.import_progress("import_reading", vec![("done", 2usize.into()), ("total", 2usize.into())], at(9100));
        ui.import_end();
        assert_eq!(ui.log.lines.iter().map(String::as_str).collect::<Vec<_>>(), ["Read 2 / 2"]);
    }

    /// F2 (1.15.7): a start that reads files again said nothing for minutes; it speaks once it lasts, and gives the status back.
    #[test]
    fn a_silent_scan_speaks_once_it_lasts_and_gives_the_status_back() {
        let said = |ui: &Ui| ui.strings.f(&ui.status.0, &ui.status.1.iter().map(|(name, value)| (name.as_str(), value.clone())).collect::<Vec<_>>());
        let mut ui = Ui::new();
        ui.strings.set([("import_scanning", "Found {count}"), ("import_reading", "Read {done} / {total}"), ("queue_restored", "{count} restored")]
            .map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
        let start = Instant::now();
        let at = |ms: u64| start + Duration::from_millis(ms);
        ui.set_status("queue_restored", vec![("count", 7usize.into())]);
        let (before, lines) = (said(&ui), ui.log.lines.len());
        ui.scan_started(true, at(0));
        for done in 0..=5000 {
            ui.scan_figures((5000, done, 5000), at(900));
        }
        ui.scan_over();
        assert_eq!((said(&ui), ui.log.lines.len()), (before.clone(), lines), "a restore without reading says nothing");
        ui.scan_started(true, at(0));
        ui.scan_figures((300, 12, 300), at(400));
        assert_eq!(ui.scan_tick(at(500)), (false, Some(at(1000))), "the window wakes for it, whatever the file takes");
        assert_eq!(said(&ui), before);
        assert_eq!(ui.scan_tick(at(1000)), (true, None));
        assert_eq!(said(&ui), "Read 12 / 300");
        ui.scan_figures((300, 13, 300), at(1010));
        assert_eq!(said(&ui), "Read 13 / 300");
        ui.scan_figures((300, 300, 300), at(90_000));
        ui.scan_over();
        assert_eq!(said(&ui), before, "« Use Convert to resume » again");
        assert_eq!(ui.log.lines.back().map(String::as_str), Some("Read 300 / 300"));
        ui.scan_started(false, at(0));
        ui.scan_figures((3, 0, 3), at(1));
        assert_eq!(said(&ui), "Read 0 / 3", "a drop speaks at once");
    }

    /// F1 (1.15.7): rows on their way when « Clear list » is pressed came back in the emptied list.
    #[test]
    fn what_a_cleared_queue_still_sends_is_dropped() {
        let said = |ui: &Ui| ui.strings.f(&ui.status.0, &ui.status.1.iter().map(|(name, value)| (name.as_str(), value.clone())).collect::<Vec<_>>());
        let mut ui = Ui::new();
        ui.strings.set([("import_reading", "Read {done} / {total}"), ("ready", "Ready")].map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
        let of = |text: &str| Json::parse(text).unwrap();
        let (first, second) = (of(r#"{"ev":"rows","rows":[],"epoch":0}"#), of(r#"{"ev":"rows","rows":[],"epoch":1}"#));
        ui.queue.rows = vec![Row::from_json(&of(r#"{"key":"r0","path":"/a.sms","status":"waiting"}"#))];
        ui.queue.selected.insert("r0".into());
        ui.scan_started(false, Instant::now());
        ui.scan_figures((300, 12, 300), Instant::now());
        assert!(ui.of_this_queue(&first));
        assert_eq!(ui.queue_cleared(), 1);
        assert!(ui.queue.rows.is_empty() && ui.queue.selected.is_empty());
        assert_eq!(said(&ui), "Ready", "not « Read 12 / 300 » over an empty list");
        assert!(!ui.of_this_queue(&first), "read before the clear");
        assert!(ui.of_this_queue(&second) && ui.of_this_queue(&of(r#"{"rows":[]}"#)));
        assert!(ui.scanning.is_some(), "the next scan waits for the end of the one stopped");
        assert_eq!(ui.queue_cleared(), 2);
        assert!(!ui.of_this_queue(&second));
    }

    #[test]
    fn the_log_says_a_drop_the_shared_settings_once_and_each_result_once() {
        // Arthur, 16 December 2026: the window talks through the log only; the left panel's sentences are written there as they happen
        let mut ui = Ui::new();
        ui.strings.set([("shared", "One system, one set of settings."), ("drop_added", "{count} ROMs added."),
                        ("fallback_cycles", "Fallback: {cycles} cycles")].map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
        let row = |key: &str, status: &str, result: &str| {
            let mut row = crate::model::Row::from_json(&Json::parse(&format!(r#"{{"key":"{key}","title":"Game {key}","system":"sms","status":"{status}"}}"#)).unwrap());
            row.result = Json::parse(if result.is_empty() { "{}" } else { result }).unwrap();
            row
        };
        ui.queue.rows = vec![row("a", "created", r#"{"status":"success","interpreter_cycles":12}"#), row("b", "error", r#"{"status":"error","message":"the build failed"}"#),
                             row("c", "waiting", "")];
        ui.set_status("drop_added", vec![("count", 3usize.into())]);
        ui.shared_to_log();
        ui.shared_to_log();
        ui.result_to_log("a");
        ui.result_to_log("c");
        ui.log.push("the build failed");
        ui.result_to_log("b");
        ui.result_to_log("gone");
        let lines: Vec<&str> = ui.log.lines.iter().map(String::as_str).collect();
        assert_eq!(lines.len(), 4, "the drop, the shared settings once, one result; a ROM still waiting says nothing, and a failure the \
                                    services wrote already is not written twice: {lines:?}");
        assert_eq!(&lines[..2], ["3 ROMs added.", "One system, one set of settings."]);
        assert!(lines[2].starts_with("Game a — Fallback: 12 cycles"), "its name and what ran on the interpreter: {}", lines[2]);
    }

    /// The row says why in the player's language, the log in English (`message_log`), and a failure of several lines the services
    /// already wrote is not written again.
    #[test]
    fn a_failure_is_in_english_in_the_log_and_in_the_player_s_language_in_the_row() {
        let mut ui = Ui::default_for_tests();
        ui.queue.rows = vec![crate::model::Row::from_json(&Json::parse(r#"{"key":"a","path":"C:/a.sms","title":"Jeu","system":"sms","status":"error",
            "result":{"status":"error","message":"Le téléchargement s'est arrêté (réseau).\nfatal: early EOF","message_log":"The download stopped (network).\nfatal: early EOF"}}"#).unwrap())];
        ui.result_to_log("a");
        let log = ui.log.lines.iter().cloned().collect::<Vec<_>>().join("\n");
        assert!(log.contains("Jeu — The download stopped (network).") && !log.contains("téléchargement"), "{log}");
        let row = &ui.queue.rows[0];
        assert!(RowTexts { strings: &ui.strings, systems: &ui.systems }.status(row, &ui.queue.rows).ends_with("Le téléchargement s'est arrêté (réseau)."));
        let written = ui.log.lines.len();
        ui.log.push("Jeu : The download stopped (network).\nfatal: early EOF");
        ui.result_to_log("a");
        assert_eq!(ui.log.lines.len(), written + 2, "said already");
    }

    #[test]
    fn the_log_is_english_while_the_status_line_keeps_the_interface_language() {
        let words = |pairs: &[(&str, &str)]| pairs.iter().map(|(key, words)| (key.to_string(), words.to_string())).collect::<std::collections::HashMap<_, _>>();
        let mut ui = Ui::new();
        ui.strings.set(words(&[("drop_added", "{count} 本の ROM を追加しました。"), ("shared", "システムごとに設定を共有します。"),
                               ("fatal", "致命的: {error}"), ("label_colon", "：")]));
        ui.log_strings.set(words(&[("drop_added", "{count} ROMs added."), ("shared", "One system, one set of settings."),
                                   ("fatal", "Fatal: {error}"), ("label_colon", ": ")]));
        ui.set_status("drop_added", vec![("count", 3usize.into())]);
        ui.shared_to_log();
        ui.set_status_en("fatal", vec![("error", "壊れた".into())], vec![("error", "broken".into())]);
        assert_eq!(ui.strings.f(&ui.status.0, &[("count", 3usize.into())]).chars().next(), Some('致'), "the status line is the player's");
        let lines: Vec<&str> = ui.log.lines.iter().map(String::as_str).collect();
        assert_eq!(lines, ["3 ROMs added.", "One system, one set of settings.", "Fatal: broken"]);
        assert!(lines.iter().all(|line| line.is_ascii()), "no word of the interface language in the log: {lines:?}");
    }

    #[test]
    fn closing_asks_about_a_room_then_a_running_line_then_an_update() {
        let mut ui = Ui::new();
        assert_eq!(ui.closing(false), Closing::Now);
        (ui.failure, ui.extras.updating, ui.mp.role) = (Some("gone".into()), true, Some("host".into()));
        assert_eq!(ui.closing(false), Closing::Now, "the converter is gone: a question would not even be drawn");
        (ui.failure, ui.mp.role) = (None, None);
        ui.extras.updating = true;
        assert_eq!(ui.closing(false), Closing::Update);
        ui.converting = true;
        assert_eq!(ui.closing(false), Closing::Line, "a conversion is never lost without a question");
        ui.mp.role = Some("host".into());
        assert_eq!(ui.closing(false), Closing::Room);
        (ui.mp.role, ui.extras.updating) = (None, false);
        assert_eq!(ui.closing(true), Closing::Now, "« when the games in hand end » was chosen: a second close does not wait");
    }

    #[test]
    fn what_a_running_line_allows_and_what_waits_for_its_end() {
        let mut ui = Ui::new();
        ui.ready = true;
        let row = |key: &str, status: &str| {
            let mut row = Row::from_json(&Json::parse(&format!(r#"{{"key":"{key}","path":"/roms/{key}.sms","title":"{key}","system":"sms","status":"{status}"}}"#)).unwrap());
            row.status = status.into();
            row
        };
        ui.queue.rows = vec![row("a", "converting"), row("b", "error")];
        ui.queue.selected.insert("b".into());
        for btn in [Btn::ConvertAll, Btn::Convert, Btn::Retry, Btn::Clear, Btn::Options, Btn::Update, Btn::Sign] {
            let expected = btn != Btn::Sign; // no service known in this test
            assert_eq!(ui.enabled(btn), expected, "idle");
        }
        assert!(!ui.enabled(Btn::Stop) && !ui.enabled(Btn::Pause));
        ui.converting = true;
        assert!(ui.enabled(Btn::AddRoms) && ui.enabled(Btn::ConvertAll) && ui.enabled(Btn::Convert) && ui.enabled(Btn::Retry), "games join the line");
        assert!(ui.enabled(Btn::Stop) && ui.enabled(Btn::Pause));
        assert!(!ui.enabled(Btn::Clear) && !ui.enabled(Btn::Options) && !ui.enabled(Btn::Update), "what would pull the line's rows or tools away");
        ui.stopping = true;
        assert!(!ui.enabled(Btn::ConvertAll) && !ui.enabled(Btn::Convert) && !ui.enabled(Btn::Retry), "a stopped line takes nothing");
        assert!(!ui.enabled(Btn::Stop) && !ui.enabled(Btn::Pause));
        (ui.converting, ui.stopping, ui.scanning) = (false, false, Some((0, 0, 0)));
        assert!(!ui.enabled(Btn::ConvertAll) && !ui.enabled(Btn::Convert), "the queue is being read");
        assert!(ui.enabled(Btn::Clear), "the list can be dropped while it is being read");
    }

    #[test]
    fn a_message_with_no_words_is_no_dialog() {
        assert!(Dialog::notice("Retro-Recomp".into(), String::new(), "OK".into()).is_none());
        assert!(Dialog::notice("Retro-Recomp".into(), "  \n ".into(), "OK".into()).is_none());
        assert!(Dialog::notice("Retro-Recomp".into(), "A line to read".into(), "OK".into()).is_some());
    }
}

/// What decides the shape of the main layout besides the data: the window's size and scale, the front-end (and its full screen),
/// Options and Compiled Games.
/// The drawing of the icon for `side` pixels: the nearest of those made, never smaller when there is one at least as large.
fn icon_size(side: f64) -> u32 {
    const DRAWN: [u32; 9] = [16, 20, 24, 32, 40, 48, 64, 128, 256];
    DRAWN.into_iter().find(|size| f64::from(*size) >= side.round()).unwrap_or(256)
}

fn layout_key(ui: &Ui, size: (i32, i32), scale: f32) -> (i32, i32, u32, [bool; 7]) {
    (size.0, size.1, scale.to_bits(), [ui.wall.open, ui.wall.fullscreen, ui.options_open, ui.games.open, ui.games.card_closed,
                                      ui.multi.open,
                                      // the upright window gives the downloads' strip a line of its own while one shows
                                      view::narrow(size, Scale(scale)) && ui.strip.shown().is_some()])
}

#[cfg(test)]
mod corner_tests {
    use super::*;

    /// The corners' strength from the converter or the preferences: its number in bounds, else the former box's answer.
    #[test]
    fn the_strength_or_the_former_box() {
        let of = |text: &str| corners_of(&Json::parse(text).unwrap());
        assert_eq!(of(r#"{"corner_strength":60,"rounded_corners":false}"#), 60);
        assert_eq!(of(r#"{"corner_strength":400}"#), crate::gfx::CORNERS_PILL);
        assert_eq!(of(r#"{"rounded_corners":true}"#), crate::gfx::CORNERS_USUAL);
        assert_eq!(of(r#"{}"#), crate::gfx::CORNERS_SQUARE);
    }
}
