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

mod acts;
mod answers;
mod frame;
mod input;
mod run;
mod state;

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

impl ScanWatch {
    /// It runs, and nobody asked for it now: nothing says it yet.
    pub fn silent(&self) -> bool {
        self.silent_until.is_some()
    }
}

/// Everything the window shows.
pub struct Ui {
    pub strings: Strings,
    /// The words of the log panel: English in every language (the owner's rule, 1.20.0). The converter sends its English catalogue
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
    /// The window's style (modern.rs), whether the player folded « Moderne »'s side bar (None: by the window's width), its logo as drawn.
    pub style: crate::theme::WindowStyle,
    pub bar_closed: Option<bool>,
    /// How far its list of machines is scrolled, in pixels.
    pub machines_down: i32,
    /// « Moderne »: since when the pointer is on what it is on now, while its line grows (None: grown).
    pub lit_since: Option<Instant>,
    /// The bar as last laid out, for the hint of its button.
    pub bar_folded: std::cell::Cell<bool>,
    /// « Moderne »: the page's buttons the bar had no room for in this window (a low one); « More » lists them first.
    pub bar_left_out: std::cell::RefCell<Vec<crate::view::Btn>>,
    pub bar_logo: Option<((i32, u32, u32), Image)>,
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
    /// What else the program is busy with (doing.rs).
    pub jobs: crate::doing::Jobs,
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
    let mut choices = vec![
        Choice { label: ui.tr("stop_now"), note: ui.tr("stop_now_note"), primary: false, action: now },
        Choice { label: ui.tr("stop_wait"), note: ui.tr("stop_wait_note"), primary: true, action: wait },
    ];
    if ui.modern() {
        // its approved mock-up has a way back written on the card; a press beside it does the same in both styles
        choices.push(Choice { label: ui.tr("close"), note: String::new(), primary: false, action: Action::None });
    }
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
    layout_key: (i32, i32, u32, [bool; 11]),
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
                app.ui.style = crate::local::saved_style(&crate::local::data_folder(&root));      // when there is no hello to open with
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
                    Err(error) => app.bridge_closed(error),       // said in a window that opened from its last start too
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
            ui: Ui::new(), text: None, icons: Icons::default(), layout: Layout::default(), layout_key: (0, 0, 0, [false; 11]), bridge: None, pending: HashMap::new(),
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
        self.ui.jobs.asked(op, &fields);
        if let Some(line) = crate::pressed::line(op, &fields) {
            self.ui.log.push(&line);
        }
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
                if self.close_when_idle {
                    event_loop.exit();
                    return;
                }
                self.bridge_closed(why);
            }
        }
        self.setup_first();
        self.redraw();
    }

    /// The converter is gone: why is said in the window, and nothing goes on turning for a job whose end nobody will tell.
    pub(crate) fn bridge_closed(&mut self, why: String) {
        self.bridge = None;
        // the front-end shows its covers without the converter, and in full screen would hide the reason
        self.leave_front_end();
        let ui = &mut self.ui;
        ui.extras.tools_checking = false;           // its answer will not come, nor those of the others
        ui.jobs = Default::default();
        ui.strip = Default::default();
        (ui.wall.quiet_refresh, ui.wall.searching, ui.wall.search_now) = (None, None, None);
        ui.wall.search_queue.clear();
        (ui.games.working, ui.games.looking_up, ui.games.reconverting, ui.games.card.pending, ui.games.explored_asking) = (false, false, false, false, false);
        ui.games.scan.take_if(|scan| scan.on);      // (what the last one found stays said)
        ui.options.cleaning = false;
        ui.options.actions.retain(|_, (phase, _)| phase != "working");
        if !ui.ready {
            ui.failure.get_or_insert(why);
        } else {
            (ui.converting, ui.ready, ui.failure) = (false, false, Some(why));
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
pub(crate) mod preview;

#[cfg(test)]
#[path = "match_rig.rs"]
mod match_rig;

#[cfg(test)]
mod tests;

/// What decides the shape of the main layout besides the data: the window's size and scale, the front-end (and its full screen),
/// Options and Compiled Games.
/// The drawing of the icon for `side` pixels: the nearest of those made, never smaller when there is one at least as large.
fn icon_size(side: f64) -> u32 {
    const DRAWN: [u32; 9] = [16, 20, 24, 32, 40, 48, 64, 128, 256];
    DRAWN.into_iter().find(|size| f64::from(*size) >= side.round()).unwrap_or(256)
}

fn layout_key(ui: &Ui, size: (i32, i32), scale: f32) -> (i32, i32, u32, [bool; 11]) {
    (size.0, size.1, scale.to_bits(), [ui.wall.open, ui.wall.fullscreen, ui.options_open, ui.games.open, ui.games.card_closed,
                                      ui.multi.open,
                                      // the upright window gives the downloads' strip a line of its own while one shows
                                      // (« Moderne » gives it one at every width), and its side bar moves everything
                                      (ui.modern() || ui.wall.open || view::narrow(size, Scale(scale))) && ui.strip.shown().is_some(),
                                      // the front-end's line of what goes on, « Moderne »'s Stop and its figures in the bar
                                      (ui.modern() || ui.wall.open) && ui.converting,
                                      ui.modern(), ui.modern() && crate::modern::folded(ui, size, Scale(scale)),
                                      // « Moderne »: the line that says a silent job takes its room in the bar
                                      ui.modern() && ui.doing().is_some()])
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
