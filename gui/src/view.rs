//! The main window, conversion mode (Arthur's sheet 01 C): the header (wordmark, tagline, console and language fields), the
//! gold-tipped stripe, the toolbar, the left panel (Convert all, Convert, Pause, Stop, Retry, the indicator, the one
//! informative text, a tip, the video timing), the list over the log with the handle between them, and the status line.
//! `layout` places everything from the window's size and state; `paint` draws it; `hit` says what is under the pointer.
//! Nothing overflows: every text is elided or wrapped in the room it has, and the panel's foot gives way first.

use crate::app::Ui;
use crate::gfx::{tinted, Rect};
use crate::icons::Icon;
use crate::model::{Column, RowTexts, Tint};
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};

pub const EDGE: f32 = 12.0;
pub const HEADER: f32 = 79.0;              // round(132 * 0.6), gui_drawing.HEADER_HEIGHT
const WORDMARK_CELL: f32 = 3.0;        // round(5 * 0.6)
const STRIPE: f32 = 2.0;
const BUTTON: f32 = 34.0;
const BAR_GAP: f32 = 8.0;              // between two buttons of the toolbar
const NARROW_GAP: f32 = 3.0;
/// Narrower than this and higher than wide (a phone held upright: about 554), the window has its upright layout: see `narrow`.
const NARROW: f32 = 900.0;
const PANEL: f32 = 136.0;              // gui_panel.PANEL_MIN
const PANEL_GAP: f32 = 6.0;
const SMALL: f32 = 46.0;
const PANEL_BUTTONS: f32 = 146.0;      // three small buttons and their two gaps
const LIST_MIN: f32 = 120.0;
/// The log at its usual share shows at least this many lines of its text (the welcome's logo, its subtitle and three lines of
/// the developer's message, welcome.rs), and the room around them.
const LOG_USUAL_LINES: i32 = 10;
const LOG_USUAL_ROOM: f32 = 34.0;
const TALL_AREA: f32 = 520.0;
const TIP_AREA: f32 = 560.0;
const HEADING: f32 = 26.0;
const ROW: f32 = 24.0;
const BAR: f32 = 12.0;
pub const DAILY_TIPS: usize = 20;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Btn {
    // the header band's tiles: the queue (Recomp.) and Compiled Games (Play); Front-end and Multiplayer with them
    Queue,
    Library,
    AddRoms,
    AddFolder,
    Clear,
    /// The ROM folders sheet (roms.rs), in both views.
    RomFolders,
    OpenFolder,
    NewPaths,
    FrontEnd,
    Multiplayer,
    Visible,
    /// « My phone », right of the radio sign: its card, and its switch (phone.rs).
    Phone,
    PhoneServe,
    Report,
    Credits,
    Help,
    Update,
    Options,
    Knowledge,
    Discord,
    ConvertAll,
    Convert,
    Pause,
    Stop,
    Retry,
    // Compiled Games' toolbar
    Play,
    ScanGames,
    /// Beside it while one machine is picked: every machine, in one press.
    ScanAll,
    /// In its place while a scan runs.
    ScanStop,
    ScanFolder,
    GamesStop,
    // the header's account corner
    Board,
    Sign,
    // « Moderne » alone (modern.rs): its side bar's fold and menu, the columns' and the log's buttons, the player in short
    Fold,
    More,
    Columns,
    LogCopy,
    Account,
    // its bar's own ways to what a menu or the pane gives today: make the chosen games again, open a room, enter one
    Reconvert,
    MpHost,
    MpJoin,
}

impl Btn {
    /// The pad's button that does what this one does, outside the front-end (wall_app.pad_event), as the pads print it.
    pub fn pad_buttons(self) -> Option<&'static str> {
        match self {
            Btn::Queue | Btn::Library | Btn::Multiplayer => Some("LB / RB"),
            Btn::FrontEnd => Some("Start"),
            Btn::Visible => Some("Y"),
            Btn::Play => Some("A"),
            _ => None,
        }
    }

    /// The words of its hover hint: its name (None: the hint alone) and the hint.
    pub fn words(self, paused: bool) -> (Option<&'static str>, &'static str) {
        match self {
            Btn::Queue => (Some("tile_recomp"), "tip_conversion_queue"),
            Btn::Library => (Some("tile_play"), "tip_compiled_games"),
            Btn::AddRoms => (Some("add_roms"), "tip_add_roms"),
            Btn::AddFolder => (Some("add_folder"), "tip_add_folder"),
            Btn::Clear => (Some("clear"), "tip_clear"),
            Btn::RomFolders => (Some("roms_title"), "tip_rom_folders"),
            Btn::OpenFolder => (Some("open_folder"), "tip_open_folder"),
            Btn::NewPaths => (None, "tip_recompile_new_paths"),
            Btn::FrontEnd => (Some("front_end"), "tip_front_end"),
            Btn::Multiplayer => (Some("mp_title"), "tip_multiplayer"),
            Btn::Visible => (Some("mp_visible"), "tip_visible"),
            Btn::Phone => (Some("phone_title"), "tip_phone"),
            Btn::PhoneServe => (Some("phone_serve"), "tip_phone_serve"),
            Btn::Report => (Some("report_title"), "tip_report_problem"),
            Btn::Credits => (Some("credits"), "tip_credits"),
            Btn::Help => (None, "tip_help"),
            Btn::Update => (Some("check_updates"), "tip_check_updates"),
            Btn::Options => (Some("options"), "tip_options"),
            Btn::Knowledge => (Some("knowledge"), "tip_knowledge"),
            Btn::Discord => (Some("discord"), "tip_discord"),
            Btn::ConvertAll => (Some("start"), "tip_start"),
            Btn::Convert => (Some("start_selected"), "tip_start_selected"),
            Btn::Pause if paused => (Some("resume_word"), "tip_resume"),
            Btn::Pause => (Some("pause_word"), "tip_pause"),
            Btn::Stop => (Some("stop"), "tip_stop"),
            Btn::Retry => (Some("retry"), "tip_retry"),
            Btn::Play => (Some("play"), "tip_play"),
            Btn::ScanGames => (Some("scan_games"), "tip_scan_games"),
            Btn::ScanAll => (Some("scan_all"), "tip_scan_games"),
            Btn::ScanStop => (Some("stop"), "tip_scan_stop"),
            Btn::ScanFolder => (Some("scan_folder"), "tip_scan_folder"),
            Btn::GamesStop => (Some("stop"), "tip_stop"),
            Btn::Board => (None, "tip_leaderboard"),
            Btn::Sign => (None, "tip_account"),
            Btn::Fold => (None, "bar_close"),
            Btn::More => (Some("more_word"), "tip_more"),
            Btn::Columns => (Some("columns_word"), "tip_columns_button"),
            Btn::LogCopy => (Some("log_copy"), "tip_log_copy"),
            Btn::Account => (None, "tip_account"),
            Btn::Reconvert => (Some("reconvert"), "tip_reconvert"),
            Btn::MpHost => (Some("mp_host"), "mp_host_card_note"),
            Btn::MpJoin => (Some("mp_join"), "mp_join_card_note"),
        }
    }

    fn icon(self, paused: bool) -> Option<Icon> {
        Some(match self {
            Btn::AddRoms => Icon::AddRoms,
            Btn::AddFolder => Icon::AddRomFolder,
            Btn::Clear => Icon::Clear,
            Btn::RomFolders => Icon::RomFolder,
            Btn::OpenFolder => Icon::Folder,
            Btn::NewPaths => Icon::NewPaths,
            Btn::Report => Icon::Report,
            Btn::Credits => Icon::Info,
            Btn::Help => Icon::Help,
            Btn::Update => Icon::Download,
            Btn::Options => Icon::Options,
            Btn::Knowledge => Icon::BookIn,
            Btn::Discord => return None,
            Btn::ConvertAll => Icon::TileRecomp,
            Btn::Convert => Icon::RecompOne,
            Btn::Pause if paused => Icon::Resume,
            Btn::Pause => Icon::Pause,
            Btn::Stop => Icon::Stop,
            Btn::Retry => Icon::RetryFailed,
            Btn::Play => Icon::Play,
            Btn::ScanGames => Icon::Refresh,
            Btn::ScanFolder => Icon::AddExeFolder,
            Btn::GamesStop | Btn::ScanStop => Icon::Stop,
            Btn::ScanAll | Btn::Board | Btn::Sign | Btn::Fold | Btn::More | Btn::Columns | Btn::LogCopy | Btn::Account | Btn::Reconvert | Btn::MpHost | Btn::MpJoin => return None,
            Btn::Queue | Btn::Library | Btn::FrontEnd | Btn::Multiplayer | Btn::Visible | Btn::Phone | Btn::PhoneServe => return None, // the band's own drawings
        })
    }

    fn look(self) -> Look {
        match self {
            Btn::Report => Look::Bare,
            Btn::ConvertAll => Look::Convert,
            _ => Look::Plain,
        }
    }

    /// The picture's design size.
    fn picture(self) -> f32 {
        match self {
            Btn::ConvertAll => 48.0,        // a cell a pixel, as in the band
            Btn::Convert => 27.0,
            Btn::Pause | Btn::Stop | Btn::Retry => 26.0,
            _ => 22.0,
        }
    }
}

/// What is under the pointer.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Target {
    Button(Btn),
    SystemField,
    /// The small « i » beside the console field: what Automatic and Convert all do.
    SystemInfo,
    LanguageField,
    VideoField,
    VideoInfo,
    /// « For: PC », or PC + Android.
    FormatField,
    Heading(usize),
    /// The edge after a caption (columns.rs): dragged, it resizes the two columns.
    HeadingEdge(usize),
    Row(usize),
    TableEmpty,
    EmptyState,
    TableBar,
    /// The handle of the log, the cover (closed, the tab that brings it back) or the multiplayer pane.
    Grip(crate::grip::Grip),
    Log,
    LogBar,
    TipArrow,
    /// The « i » of the time left (progress.rs).
    TimeInfo,
    /// « Moderne »: what goes on, said in the bar (doing.rs); its words whole as a hint.
    Doing,
    /// A widget of Options: its list (options.rs PANEL or STAYS) and its number there.
    Opt(usize, usize),
    /// The scrollbar of Options' panel, and the panel's free room.
    OptBar,
    OptPanel,
    // Compiled Games: the filters, the list, the card
    GConsole,
    GState,
    GFavorites,
    GSearch,
    /// A machine of « Moderne »'s side bar, by its place in the console list (0: all of them).
    GMachine(usize),
    GHeading(usize),
    GHeadingEdge(usize),
    GRow(usize),
    GEmpty,
    GBar,
    Card(crate::games::CardBtn),
    CardInfo,
    /// The panel of a scan, at the foot of the list.
    Scan(crate::scan::Hit),
    /// The card's line « Core: … », where there is something to say of it.
    CardCore,
    /// The multiplayer pane, whose own buttons are mp.rs's.
    Multi,
    /// The wordmark and its motto: the site's home page.
    Wordmark,
    /// The × of the downloads' strip in the toolbar.
    StripCancel,
    /// The strip while it tells of the phone: a click opens « My phone ».
    StripPhone,
    // the header's account corner: the portrait, the name, the lines under it
    Portrait,
    PlayerName,
    PlayerLines,
    /// The front-end: its strip, its wall, its menu and keyboard, its details line.
    Wall(crate::wall_draw::WHit),
}

#[derive(Default, Clone)]
pub struct Layout {
    pub size: (i32, i32),
    /// The upright layout (`narrow`).
    pub narrow: bool,
    pub header: Rect,
    pub wordmark: (i32, i32, i32),
    pub wordmark_right: i32,
    /// The motto's place, and whether the window is wide enough for it.
    pub tagline: (i32, i32),
    pub motto: bool,
    /// The console field and its « i », above Convert all; the language field, under the video timing (the left panel).
    pub system_field: Rect,
    pub system_info: Rect,
    pub language_field: Rect,
    pub divider: i32,
    pub corner: crate::account::Corner,
    /// The four tiles and the radio sign, between the wordmark and the corner.
    pub band: crate::band::Band,
    pub buttons: Vec<(Btn, Rect)>,
    /// The downloads' strip between the toolbar's two groups (strip.rs), when the row has room for it.
    pub strip: Option<Rect>,
    pub strip_scale: f32,
    pub panel: Rect,
    pub pill: Option<Rect>,
    /// The queue at a glance (progress.rs).
    pub progress: Option<crate::progress::Card>,
    pub tip: Option<Rect>,
    pub tip_lines: Vec<String>,
    pub tip_arrow: Rect,
    pub video_field: Rect,
    /// « For » under the screen list, where games can be made for Android; else empty.
    pub format_field: Rect,
    /// Its « i », as the machine list's.
    pub video_info: Rect,
    pub table: Rect,
    pub heading: Rect,
    pub body: Rect,
    pub table_bar: Rect,
    pub columns: Vec<(Column, i32, i32)>,
    pub row: i32,
    pub rows_shown: usize,
    pub handle: Rect,
    /// What the list and the log share, the height `log_share` is a share of, and the most the log gets.
    pub split_room: i32,
    pub split_reference: i32,
    pub log_most: i32,
    pub log: Rect,
    pub log_text: Rect,
    pub log_bar: Rect,
    pub log_rows: usize,
    pub footer: Rect,
    pub empty: Option<Rect>,
    /// Options, when open: in place of the panel, the list and the log.
    pub options: Option<crate::options::Placed>,
    /// Compiled Games, when shown: in place of the panel, the list and the log.
    pub games: Option<crate::games::GamesLayout>,
    /// The front-end, when shown: in place of everything under the toolbar, or of the whole window full screen.
    pub wall: Option<crate::wall_draw::WallLayout>,
    /// « Moderne »'s own places (modern.rs); None: today's style.
    pub modern: Option<crate::modern::Placed>,
}

fn small_style(s: Scale) -> Style {
    Style::ui(s.pt(8.0))
}

fn ui_style(s: Scale) -> Style {
    Style::ui(s.pt(9.0))
}

pub fn mono_style(s: Scale) -> Style {
    Style::mono(s.pt(9.0))
}

/// The console field's entries: « Automatic », then each machine's short label.
pub fn system_entries(ui: &Ui) -> Vec<String> {
    let mut entries = vec![ui.strings.t("automatic")];
    entries.extend(ui.system_order.iter().filter_map(|id| ui.systems.get(id)).map(|system| system.label.clone()));
    entries
}

/// What the machine list shows, the fullest first: « Machine: Mega Drive », then the machine alone (Arthur, 14 Dec 2026).
pub fn system_display(ui: &Ui) -> [String; 2] {
    let said = |value: &str| ui.strings.f("machine_shown", &[("value", value.into())]);
    match ui.systems.get(&ui.system_mode) {
        Some(system) => [said(&system.label), system.label.clone()],
        None => [said(&ui.strings.t("auto_short")), ui.strings.t("automatic")],
    }
}

/// What the screen list shows: « Screen: auto », or the standard chosen for the selected game.
pub fn video_display(ui: &Ui) -> [String; 2] {
    let chosen = ui.video_choice().filter(|(_, chosen)| *chosen > 0).map(|(entries, chosen)| entries[chosen].clone());
    let value = chosen.unwrap_or_else(|| ui.strings.t("auto_short"));
    [ui.strings.f("screen_shown", &[("value", value.as_str().into())]), value]
}

pub fn language_display(ui: &Ui) -> String {
    ui.languages.iter().find(|(code, _)| *code == ui.language).map(|(_, name)| name.clone()).unwrap_or_default()
}

/// A window higher than wide and too narrow for its parts side by side, as on a phone held upright (Arthur, 23 December 2026): the header keeps the tiles, the
/// leaderboard and the sign-in button, without the wordmark, the motto and the player's name; the buttons stand over the list, which takes
/// the whole width and the height that is left.
pub fn narrow((width, height): (i32, i32), s: Scale) -> bool {
    width < s.px(NARROW) && height > width
}

pub fn layout(ui: &Ui, text: &mut Text, s: Scale, size: (i32, i32)) -> Layout {
    if ui.modern() && !ui.wall.open {
        return crate::modern::layout(ui, text, s, size);
    }
    let (width, height) = size;
    let edge = s.px(EDGE);
    let mut l = Layout { size, narrow: narrow(size, s), ..Layout::default() };
    // --- the header
    let header_h = s.px(HEADER);
    l.header = Rect::new(0, 0, width, header_h);
    let cell = s.px(WORDMARK_CELL).max(2);
    let tag = small_style(s);
    let tag_h = text.line_height(tag);
    let top = (header_h - (8 * cell + s.px(6.0) + tag_h)) / 2;
    l.wordmark = (edge, top.max(2), cell);
    l.wordmark_right = edge + crate::theme::wordmark().1 * cell;
    l.tagline = (edge, top.max(2) + 8 * cell + s.px(6.0));
    // the account's corner runs to the right edge: the console and language fields moved to the left panel
    let right = width - edge;
    l.divider = right + s.px(16.0);
    // between them the four tiles, then the radio sign beside the player's name (Arthur's mock-up, 14 Dec 2026; the sign there, 23 Dec). Where it gets narrow the
    // corner is shortened first (a title cut, a value less: its hint says them all), then the motto goes.
    let motto_right = edge + text.width(&ui.strings.t("brand_tagline"), tag);
    // The group stays beside the lettering whatever the window's width, as on the mock-up (Arthur, 14 Dec 2026: « du côté du logo »).
    let (apart, least) = (s.px(40.0), s.px(10.0));
    if l.narrow {
        l.wordmark_right = edge;
        l.corner = crate::account::buttons_alone(ui, text, s, l.header, l.divider);
        l.band = crate::band::layout(s, l.header, edge - s.px(8.0), &l.corner, ui.phone.offered);
    }
    for motto in if l.narrow { &[][..] } else { &[true, false][..] }.iter().copied() {
        let brand = if motto { l.wordmark_right.max(motto_right) } else { l.wordmark_right };
        let group = crate::band::width(s, ui.phone.offered);
        l.motto = motto;
        l.corner = crate::account::layout(ui, text, s, l.header, l.divider, brand + group + least / 2); // (it keeps a margin of its own)
        let (from, to) = (brand + least, l.corner.left() - least - group);
        let at = (brand + apart).min(to).max(from);
        l.band = crate::band::layout(s, l.header, at, &l.corner, ui.phone.offered);
        if (l.corner.whole || motto && l.corner.fair) && from <= to {
            break;
        }
    }
    // --- the toolbar
    let bar_top = header_h + s.px(STRIPE) + s.px(16.0);
    let button_h = s.px(BUTTON);
    let square = button_h;
    let mut x = edge;
    let place = |l: &mut Layout, btn: Btn, x: &mut i32, w: i32, gap: i32| {
        *x += gap;
        l.buttons.push((btn, Rect::new(*x, bar_top, w, button_h)));
        *x += w;
    };
    if ui.wall.open {
        // the front-end has neither header nor toolbar (Arthur, 13 and 14 Dec 2026): its strip of consoles is its first line
        l.wall = Some(crate::wall_draw::layout(ui, text, s, Rect::new(0, 0, width, height)));
        // the header is not drawn here, so nothing of it may answer: its corner (Leaderboard, Sign in, the portrait) lay under the bar's
        // right-hand buttons and took their clicks (Arthur, 9 Dec 2026)
        l.header = Rect::default();
        l.corner = crate::account::Corner::default();
        l.band = crate::band::Band::default();
        return l;
    }
    // one gap between every button of a group (Arthur, 9 Dec 2026: the spacing was uneven, 12, 8 and 6)
    // (the upright window has just the room for the two groups on a line)
    let gap = s.px(if l.narrow { NARROW_GAP } else { BAR_GAP });
    // the left group: the view's own buttons, the output folder and the new paths. Options open leaves them in place (greyed
    // where they do nothing there): the bar never changes shape under the pointer.
    if ui.games.open && !ui.options_open {
        // Compiled Games' own buttons: Play, Scan games, Add a games folder, and Stop while a line runs
        place(&mut l, Btn::Play, &mut x, s.px(40.0), 0);
        place(&mut l, Btn::ScanGames, &mut x, square, gap);
        // (an upright window while a line runs has no room for it beside Stop)
        if let Some(btn) = ui.beside_scan().filter(|_| !(l.narrow && ui.converting)) {
            let w = if btn == Btn::ScanStop { square } else { (text.width(&ui.tr("scan_all_short"), Style::ui(s.pt(9.0))) + s.px(12.0)).max(square) };
            place(&mut l, btn, &mut x, w, s.px(2.0));
        }
        place(&mut l, Btn::ScanFolder, &mut x, square, gap);
        if ui.converting {
            place(&mut l, Btn::GamesStop, &mut x, square, gap);
        }
    } else {
        place(&mut l, Btn::AddRoms, &mut x, s.px(40.0), 0);
        place(&mut l, Btn::AddFolder, &mut x, square, gap);
        place(&mut l, Btn::Clear, &mut x, square, gap);
    }
    place(&mut l, Btn::RomFolders, &mut x, square, gap);
    place(&mut l, Btn::OpenFolder, &mut x, square, gap);
    place(&mut l, Btn::NewPaths, &mut x, square, gap);
    let mut right_x = width - edge;
    let mut place_right = |l: &mut Layout, btn: Btn, w: i32, gap: i32| {
        right_x -= gap + w;
        l.buttons.push((btn, Rect::new(right_x, bar_top, w, button_h)));
    };
    if ui.sending_available {
        place_right(&mut l, Btn::Report, s.px(30.0), 0);
        place_right(&mut l, Btn::Credits, square, s.px(3.0));
    } else {
        place_right(&mut l, Btn::Credits, square, 0);
    }
    for btn in [Btn::Help, Btn::Update, Btn::Options, Btn::Knowledge, Btn::Discord] {
        place_right(&mut l, btn, square, gap);
    }
    // upright, the strip has its own line under the buttons while one shows, and all along a conversion: its short downloads
    // must not make the page jump
    let strip_line = l.narrow && (ui.strip.shown().is_some() || ui.converting);
    let (from, to, strip_top) = if l.narrow { (0, width, bar_top + button_h + s.px(6.0)) } else { (x, right_x, bar_top) };
    (l.strip, l.strip_scale) = (crate::strip::place(s, from, to, strip_top, button_h).filter(|_| !l.narrow || strip_line), s.0);
    // --- the status line
    let foot = small_style(s);
    let foot_h = text.line_height(foot).max(s.px(12.0));
    l.footer = Rect::new(edge, height - s.px(EDGE - 2.0) - foot_h, width - 2 * edge, foot_h);
    // --- the queue area
    let area_top = bar_top + button_h + s.px(10.0) + if strip_line { button_h + s.px(6.0) } else { 0 };
    let area_bottom = l.footer.y - s.px(4.0);
    let area_h = (area_bottom - area_top).max(s.px(100.0));
    if ui.options_open {
        l.options = Some(crate::options_page::build(ui, text, s, Rect::new(edge, area_top, width - 2 * edge, area_h)));
        return l;
    }
    if ui.games.open {
        l.games = Some(crate::games::layout(ui, text, s, Rect::new(edge, area_top, width - 2 * edge, area_h), l.narrow, false));
        return l;
    }
    // Convert all and Convert as wide as their words need, the panel never narrower than PANEL (gui_panel.panel_faces_update)
    let small = s.px(SMALL);
    let words = ["start_all_word", "start_word"].map(|key| text.width(&ui.strings.t(key), ui_style(s)) + s.px(16.0));
    let big_w = words.into_iter().max().unwrap_or(0).max(s.px(PANEL) - s.px(PANEL_GAP) - small).min(width / 4);
    let panel_w = big_w + s.px(PANEL_GAP) + small;
    // upright, the panel is a band over the list: its buttons, then the two lists and the language, then the queue at a glance
    let band_h = s.px(PANEL_BUTTONS);
    l.panel = if l.narrow { Rect::new(edge, area_top, width - 2 * edge, band_h) } else { Rect::new(edge, area_top, panel_w, area_h) };
    // the machine list with its « i », and the screen list under it: under the buttons, above the hint (Arthur, 9 and 14 Dec 2026)
    let field_style = small_style(s);
    let field_h = text.line_height(field_style) + s.px(8.0);
    let info_w = s.px(18.0);
    let top = area_top;
    let block = if l.narrow { band_h } else { s.px(PANEL_BUTTONS).min((area_h - 2 * field_h - s.px(12.0)) / 2) };
    let big_gap = s.px(6.0);
    let all_h = (block - big_gap) * 3 / 5;
    l.buttons.push((Btn::ConvertAll, Rect::new(edge, top, big_w, all_h)));
    l.buttons.push((Btn::Convert, Rect::new(edge, top + all_h + big_gap, big_w, block - all_h - big_gap)));
    let small_gap = s.px(4.0);
    let small_h = (block - 2 * small_gap) / 3;
    for (index, btn) in [Btn::Pause, Btn::Stop, Btn::Retry].into_iter().enumerate() {
        let y = top + index as i32 * (small_h + small_gap);
        let h = if index == 2 { block - 2 * (small_h + small_gap) } else { small_h };
        l.buttons.push((btn, Rect::new(edge + big_w + s.px(PANEL_GAP), y, small, h)));
    }
    let style = ui_style(s);
    let line = text.line_height(style);
    // where the lists start and how wide they are; where the queue's figures do
    let (list_x, list_w, mut y) = if l.narrow { (edge + panel_w + s.px(12.0), (width - 2 * edge - panel_w - s.px(24.0)) / 2, top) } else { (edge, panel_w, top + block + s.px(8.0)) };
    l.system_field = Rect::new(list_x, y, list_w - info_w - s.px(4.0), field_h);
    l.system_info = Rect::new(list_x + list_w - info_w, y, info_w, field_h);
    l.video_field = Rect::new(list_x, l.system_field.bottom() + s.px(if l.narrow { 8.0 } else { 4.0 }), l.system_field.w, field_h);
    l.video_info = Rect::new(l.system_info.x, l.video_field.y, info_w, field_h);
    let mut last = l.video_field;
    if ui.phone.offered {
        l.format_field = Rect::new(list_x, last.bottom() + s.px(if l.narrow { 8.0 } else { 4.0 }), last.w, field_h);
        last = l.format_field;
    }
    y = last.bottom();
    let (glance_x, glance_w) = if l.narrow { (list_x + list_w + s.px(12.0), width - edge - list_x - list_w - s.px(12.0)) } else { (edge, panel_w) };
    if l.narrow {
        y = top - s.px(12.0);
    }
    if ui.pill_text().is_some() {
        let pill_h = line.max(s.px(14.0)) + s.px(8.0) + 2;
        l.pill = Some(Rect::new(glance_x, y + s.px(12.0), glance_w, pill_h));
        y += s.px(12.0) + pill_h;
    }
    // the language at the very foot of the panel, then the tip above it when there is room, the text in what is left
    l.language_field = Rect::new(list_x, if l.narrow { last.bottom() + s.px(8.0) } else { l.panel.bottom() - field_h }, l.system_field.w, field_h);
    let foot_y = if l.narrow { l.panel.bottom() + s.px(8.0) } else { l.language_field.y };
    // no sentence of its own under the card: the window says what happens in the log, as it happens (Arthur, 16 December 2026)
    ui.carded.set(!ui.queue.rows.is_empty());
    let gap = s.px(if l.pill.is_some() { 6.0 } else { 12.0 });
    l.progress = crate::progress::layout(ui, text, s, (glance_x, y + gap), glance_w, foot_y - s.px(8.0) - y - gap);
    match &l.progress {
        Some(card) => y = card.rect.bottom(),
        None => ui.carded.set(false),
    }
    let tip_text = tip_text(ui);
    let arrow = s.px(12.0);
    let pad = (s.px(8.0), s.px(6.0));
    let tip_lines = text.wrap(&tip_text, panel_w - 2 - 2 * pad.0 - s.px(6.0) - arrow, style);
    let tip_h = tip_lines.len() as i32 * line + 2 * pad.1 + 2;
    let tip_top = foot_y - s.px(8.0) - tip_h;
    if ui.tips && !l.narrow && area_h >= s.px(TIP_AREA) && y + s.px(16.0) <= tip_top {
        l.tip = Some(Rect::new(edge, tip_top, panel_w, tip_h));
        let cell = l.tip.unwrap();
        l.tip_arrow = Rect::new(cell.right() - 1 - pad.0 - arrow, cell.bottom() - 1 - pad.1 - arrow, arrow, arrow);
        l.tip_lines = tip_lines;
    }
    // --- the list over the log
    let (split_x, split_w) = if l.narrow { (edge, width - 2 * edge) } else { (edge + panel_w + s.px(12.0), (width - 2 * edge - panel_w - s.px(12.0)).max(s.px(200.0))) };
    let (area_top, area_h) = if l.narrow { (area_top + band_h + s.px(10.0), (area_h - band_h - s.px(10.0)).max(s.px(100.0))) } else { (area_top, area_h) };
    let handle = s.px(crate::grip::ROW);
    let room = area_h - handle;
    let reference = room.max(s.px(TALL_AREA) - handle) as f32;
    let least = s.px(LIST_MIN);
    l.log_most = room - least;
    let shared = (reference * ui.log_share).round() as i32;
    // at its usual share the log never cuts the welcome's logo: it keeps the logo and three lines when the window is low
    let shared = if ui.log_share == crate::grip::LOG_USUAL {
        shared.min(room - LOG_USUAL_LINES * text.line_height(mono_style(s)) - s.px(LOG_USUAL_ROOM))
    } else {
        shared
    };
    let list_h = if ui.log_hidden {
        room.max(least)         // folded: its handle alone, at the bottom edge
    } else {
        shared.max(least).min((room - s.px(crate::grip::Grip::Log.sizes().1)).max(least))
    };
    (l.split_room, l.split_reference) = (room, reference as i32);
    l.table = Rect::new(split_x, area_top, split_w, list_h);
    l.handle = Rect::new(split_x, area_top + list_h, split_w, handle);
    l.log = Rect::new(split_x, area_top + list_h + handle, split_w, (area_h - list_h - handle).max(1));
    let bar = s.px(BAR);
    let inner = l.table.inset(1, 1);
    l.heading = Rect::new(inner.x, inner.y, inner.w - bar, s.px(HEADING));
    l.body = Rect::new(inner.x, inner.y + l.heading.h, inner.w - bar, inner.h - l.heading.h);
    l.table_bar = Rect::new(inner.right() - bar, l.body.y, bar, l.body.h);
    l.row = s.px(ROW);
    l.rows_shown = (l.body.h / l.row.max(1)).max(1) as usize;
    l.columns = if l.narrow { ui.queue_columns.fitting(l.heading.w, s) } else { ui.queue_columns.place(l.heading.w, s) };
    if ui.queue.rows.is_empty() {
        l.empty = Some(l.body);
    }
    let log_inner = l.log.inset(1, 1);
    l.log_bar = Rect::new(log_inner.right() - bar, log_inner.y, bar, log_inner.h);
    l.log_text = Rect::new(log_inner.x + s.px(10.0), log_inner.y + s.px(9.0), log_inner.w - bar - s.px(20.0), log_inner.h - s.px(18.0));
    if ui.log.timed {
        // the times' margin at the left of the text (« 14:05:09 » and a space): the lines, their selection and copy stay the text's
        let margin = text.width("00:00:00 ", mono_style(s)) + s.px(4.0);
        l.log_text = Rect::new(l.log_text.x + margin, l.log_text.y, (l.log_text.w - margin).max(s.px(40.0)), l.log_text.h);
    }
    l.log_rows = (l.log_text.h / text.line_height(mono_style(s)).max(1)).max(1) as usize;
    l
}

/// The tip of the day.
pub fn tip_text(ui: &Ui) -> String {
    ui.strings.t(&format!("daily_tip_{}", ui.tip + 1))
}

/// How many ROMs the queue holds or games Play shows; Options has neither.
pub fn page_count(ui: &Ui) -> String {
    if ui.options_open { String::new() } else if ui.games.open { ui.games.count_text(&ui.strings) } else { ui.count_text() }
}

/// The last line's words, and whether discoveries are being counted (its dot turns then).
pub fn footer_words(ui: &Ui) -> (String, bool) {
    let counting = ui.player.counting();
    let words = match &ui.player.progress {
        Some(progress) => progress.clone(),
        None => ui.strings.t(if counting { "knowledge_counting" } else { "footer" }),
    };
    (words, counting)
}

/// A list's columns, x and width in `room`, from their design widths, whether they stretch and their least width: more room
/// goes to the stretching ones in proportion, less is taken from every column in proportion, none below its least, the
/// first ones cut first.
pub fn column_widths(design: &[(f32, bool, f32)], room: i32, s: Scale) -> Vec<(i32, i32)> {
    let wanted: Vec<i32> = design.iter().map(|(w, _, _)| s.px(*w)).collect();
    let least: Vec<i32> = design.iter().map(|(_, _, least)| s.px(*least)).collect();
    let total: i32 = wanted.iter().sum();
    let mut widths = wanted.clone();
    if room >= total {
        let stretch: i32 = design.iter().zip(&wanted).filter(|((_, stretches, _), _)| *stretches).map(|(_, w)| *w).sum();
        let extra = room - total;
        let mut given = 0;
        let mut first_stretch = None;
        for (index, (_, stretches, _)) in design.iter().enumerate() {
            if *stretches {
                let share = extra * wanted[index] / stretch.max(1);
                widths[index] += share;
                given += share;
                first_stretch.get_or_insert(index);
            }
        }
        widths[first_stretch.unwrap_or(0)] += extra - given;
    } else {
        let shrinkable: i32 = wanted.iter().zip(&least).map(|(w, least)| (w - least).max(0)).sum();
        let lack = (total - room).min(shrinkable);
        for (index, w) in wanted.iter().enumerate() {
            widths[index] = w - lack * (w - least[index]).max(0) / shrinkable.max(1);
        }
        let mut over = widths.iter().sum::<i32>() - room;
        for (index, w) in widths.iter_mut().enumerate() {
            if over <= 0 {
                break;
            }
            let take = (*w - least[index]).max(0).min(over);
            *w -= take;
            over -= take;
        }
    }
    let mut x = 0;
    widths.into_iter().map(|w| {
        let at = x;
        x += w;
        (at, w)
    }).collect()
}

pub fn hit(ui: &Ui, l: &Layout, x: i32, y: i32) -> Option<Target> {
    if let Some((btn, _)) = l.buttons.iter().find(|(btn, rect)| rect.contains(x, y) && (*btn != Btn::Report || ui.sending_available)) {
        return Some(Target::Button(*btn));
    }
    if let Some(strip) = l.strip.filter(|_| ui.strip.shown().is_some_and(|item| item.cancel)) {
        if crate::strip::cancel_box(Scale(l.strip_scale), strip).contains(x, y) {
            return Some(Target::StripCancel);
        }
    }
    if l.strip.is_some_and(|strip| strip.contains(x, y)) && ui.strip_line().is_some_and(|line| line.opens == Some(crate::strip::Opens::Phone)) {
        return Some(Target::StripPhone);
    }
    if let Some(target) = l.modern.as_ref().and_then(|placed| crate::modern::hit(l, placed, x, y)) {
        return Some(target);
    }
    if l.header.contains(x, y) {
        if let Some(btn) = l.band.hit(x, y).filter(|_| ui.ready) {
            return Some(Target::Button(btn));
        }
        let (left, top, cell) = l.wordmark;
        if ui.ready && Rect::new(left, top, l.wordmark_right - left, (l.tagline.1 - top) + 4 * cell).contains(x, y) {
            return Some(Target::Wordmark);
        }
        if let Some(target) = crate::account::hit(ui, &l.corner, x, y) {
            return Some(target);
        }
    }
    if let Some(wall) = &l.wall {
        return crate::wall_draw::hit(ui, wall, x, y).map(Target::Wall);
    }
    if let Some(placed) = &l.options {
        return crate::options::hit(ui, placed, x, y);
    }
    if let Some(games) = &l.games {
        return crate::games::hit(ui, games, x, y);
    }
    if l.system_field.contains(x, y) {
        return Some(Target::SystemField);
    }
    if l.system_info.inset(-3, -3).contains(x, y) {
        return Some(Target::SystemInfo);
    }
    if l.language_field.contains(x, y) {
        return Some(Target::LanguageField);
    }
    if l.video_field.contains(x, y) {
        return Some(Target::VideoField);
    }
    if l.format_field.contains(x, y) {
        return Some(Target::FormatField);
    }
    if l.video_info.inset(-3, -3).contains(x, y) {
        return Some(Target::VideoInfo);
    }
    if l.tip.is_some() && l.tip_arrow.inset(-4, -4).contains(x, y) {
        return Some(Target::TipArrow);
    }
    if l.progress.as_ref().is_some_and(|card| !card.info.is_empty() && card.info.inset(-4, -4).contains(x, y)) {
        return Some(Target::TimeInfo);
    }
    if l.heading.contains(x, y) {
        let placed: Vec<(i32, i32)> = l.columns.iter().map(|&(_, at, w)| (at, w)).collect();
        if let Some(edge) = crate::columns::edge_at(&placed, l.heading.x, x, crate::columns::near(l.heading.h)) {
            return Some(Target::HeadingEdge(edge));
        }
        let column = l.columns.iter().position(|&(_, at, w)| x >= l.heading.x + at && x < l.heading.x + at + w)?;
        return Some(Target::Heading(column));
    }
    if l.table_bar.contains(x, y) {
        return Some(Target::TableBar);
    }
    if l.body.contains(x, y) {
        if ui.queue.rows.is_empty() {
            return Some(Target::EmptyState);
        }
        let index = ui.table_first + ((y - l.body.y) / l.row.max(1)) as usize;
        return Some(if index < ui.queue.rows.len() { Target::Row(index) } else { Target::TableEmpty });
    }
    if l.handle.contains(x, y) {
        return Some(Target::Grip(crate::grip::Grip::Log));
    }
    if l.log_bar.contains(x, y) {
        return Some(Target::LogBar);
    }
    if l.modern.as_ref().is_some_and(|placed| placed.log_head.contains(x, y)) {
        return None;            // the log's title: nothing to select there
    }
    if l.log.contains(x, y) {
        return Some(Target::Log);
    }
    None
}

pub fn paint(ui: &mut Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    let (width, height) = l.size;
    p.c.fill(Rect::new(0, 0, width, height), pal.background);
    if let (true, Some(wall)) = (ui.ready || ui.wall.fullscreen, &l.wall) {
        crate::wall_draw::paint(ui, wall, p);
        paint_overlays(ui, l, p);
        return;
    }
    if let Some(placed) = &l.modern {
        // what is covered moves no more: the growing line is for what the pointer is really on
        let grown = p.c.lit;
        if ui.overlay.is_some() || ui.covers.is_some() || ui.board.is_some() || ui.memory.is_some() || ui.mp.modal() || !ui.extras.panels.is_empty() {
            p.c.lit = 1.0;
        }
        crate::modern::paint(ui, l, placed, p);
        p.c.lit = grown;
        if ui.ready {
            paint_overlays(ui, l, p);
        }
        return;
    }
    paint_header(ui, l, p);
    // the stripe under the header: grey, gold under the wordmark
    let stripe = Rect::new(0, l.header.bottom(), width, p.px(STRIPE));
    p.c.fill(stripe, pal.subtle_border);
    p.c.fill(Rect::new(l.wordmark.0, stripe.y, l.wordmark_right - l.wordmark.0, stripe.h), pal.gold);
    if !ui.ready {
        if let Some(failure) = ui.failure.clone() {
            let room = Rect::new(p.px(40.0), stripe.bottom() + p.px(40.0), width - p.px(80.0), height / 2);
            let style = p.ui(10.0);
            p.paragraph(room, &failure, style, pal.error);
        }
        return;
    }
    for (btn, rect) in l.buttons.clone() {
        if btn == Btn::Report && !ui.sending_available {
            continue;
        }
        paint_button(ui, p, btn, rect);
    }
    if let Some(strip) = l.strip {
        crate::strip::paint(ui, strip, p, ui.hover == Some(Target::StripCancel));
    }
    if let Some(placed) = &l.options {
        crate::options::paint(ui, placed, p);
    } else if let Some(games) = &l.games {
        crate::games::paint(ui, games, p);
    } else {
        paint_panel(ui, l, p);
        paint_table(ui, l, p);
        crate::grip::paint(ui, crate::grip::Grip::Log, l.handle, p);
        paint_log(ui, l, p);
    }
    paint_footer(ui, l, p);
    paint_overlays(ui, l, p);
}

/// The box-art window, the leaderboard, Game memory, a menu or dialog, and the hint, over everything.
fn paint_overlays(ui: &mut Ui, l: &Layout, p: &mut Paint) {
    let size = l.size;
    if let Some(covers) = &mut ui.covers {
        covers.paint(p, &ui.strings, size);
    }
    let clock = ui.names.clock();
    if let Some(board) = &mut ui.board {
        board.paint(p, &ui.strings, &ui.language, size, clock);
    }
    if let Some(mut memory) = ui.memory.take() {
        memory.paint(p, ui, size);
        ui.memory = Some(memory);
    }
    if ui.mp.popup && ui.mp.open {
        crate::mp_draw::paint(ui, p, size);
    } else if ui.mp.modal() {
        crate::mp_draw::paint_dialogs(ui, p, size);
    }
    // Help, the credits and the other panels, the last opened on top
    if let Some(stage) = crate::app::App::paint_panels(ui, p, size) {
        ui.extras_stage = Some(stage);
    }
    if let Some(overlay) = &mut ui.overlay {
        use crate::overlay::Overlay;
        overlay.drawn_at(std::time::Instant::now());
        match overlay {
            Overlay::Menu(menu) => menu.paint(p, size),
            Overlay::Dropdown(list) => list.paint(p, size),
            Overlay::Dialog(dialog) => dialog.paint(p, size),
            Overlay::Picker(picker) => picker.paint(p, size),
            Overlay::Sheet(sheet) => sheet.paint(p, size),
            Overlay::Prompt(card) => card.paint(p, size),
            Overlay::Bundle(card) => card.paint(p, &ui.strings, &ui.language, size),
            Overlay::Phone(_) => {}            // drawn below: it reads the whole state
            Overlay::Program(card) => card.paint(p, &ui.strings, size),
        }
    }
    if matches!(ui.overlay, Some(crate::overlay::Overlay::Phone(_))) {
        if let Some(crate::overlay::Overlay::Phone(mut card)) = ui.overlay.take() {
            card.paint(p, ui, size);
            ui.overlay = Some(crate::overlay::Overlay::Phone(card));
        }
    }
    if let Some((text, at)) = ui.tooltip.clone() {
        paint_tooltip(p, &text, at, size);
    }
}

fn paint_header(ui: &mut Ui, l: &Layout, p: &mut Paint) {
    // the shop's band when the account equips one, and the text colours that read on it
    let shades = crate::account::paint_band_and_ink(ui, l.header, &l.corner, p);
    let (ink, _, gold) = shades;
    let (x, y, cell) = l.wordmark;
    for (column, row, hyphen) in crate::theme::wordmark().0.into_iter().filter(|_| !l.narrow) {
        p.c.fill(Rect::new(x + column * cell, y + row * cell, cell, cell), if hyphen { gold } else { ink });
    }
    if !ui.ready {
        return;
    }
    let tag = small_style(p.s);
    let corner = &l.corner;
    if l.motto {
        let room = (l.band.tiles.first().map_or(corner.left(), |(_, rect)| rect.x + l.band.slant / 4) - l.tagline.0).max(0);
        let tagline = p.text.elide(&ui.strings.t("brand_tagline"), room, tag);
        p.text.draw(p.c, &tagline, l.tagline.0, l.tagline.1, tag, ink);
    }
    crate::band::paint(ui, &l.band, p);
    account_corner(ui, l, shades, p);
}

fn account_corner(ui: &mut Ui, l: &Layout, shades: (u32, u32, u32), p: &mut Paint) {
    let clock = ui.names.clock();
    crate::account::paint(ui, &l.corner, shades, clock, p);
}

/// The account's corner alone, within the canvas's clip: one frame of the portrait's animation.
pub fn paint_corner(ui: &mut Ui, l: &Layout, p: &mut Paint) {
    let shades = crate::account::paint_band_and_ink(ui, l.header, &l.corner, p);
    // the name stands beside the portrait: its own frames go on from its last whole drawing
    let name = std::mem::take(&mut ui.names.corner);
    account_corner(ui, l, shades, p);
    ui.names.corner = name;
}

/// The band alone, within the canvas's clip: one frame of a tile that plays, over what is already there.
pub fn paint_band(ui: &Ui, l: &Layout, p: &mut Paint) {
    crate::account::paint_band_and_ink(ui, l.header, &l.corner, p);
    crate::band::paint(ui, &l.band, p);
}

fn paint_button(ui: &Ui, p: &mut Paint, btn: Btn, rect: Rect) {
    let pal = p.pal;
    let enabled = ui.enabled(btn);
    let target = Target::Button(btn);
    let held = ui.pressed == Some(target) && ui.hover == Some(target) || btn == Btn::Options && ui.options_open;
    let state = State { hover: ui.hover == Some(target), pressed: held, disabled: !enabled, keyed: false };
    p.button_face(rect, btn.look(), state);
    let accent = matches!(btn, Btn::Help | Btn::ConvertAll);
    let badge = (btn == Btn::NewPaths || btn == Btn::Update && ui.extras.news()) && enabled;
    let colour = if !enabled {
        pal.disabled
    } else if btn == Btn::Report {
        if state.hover { pal.text } else { pal.muted }
    } else if accent {
        pal.gold
    } else {
        pal.text
    };
    let size = p.px(btn.picture());

    let worded = matches!(btn, Btn::ConvertAll | Btn::Convert);
    if btn == Btn::Discord {
        if let Some(symbol) = &ui.discord {
            let light = crate::theme::Palette::contrast(0xffffff, pal.button) < 3.0;
            let w = p.px(20.0);
            let h = (symbol.height as f32 * w as f32 / symbol.width as f32).round() as i32;
            let picture = crate::png::resize(symbol, w as usize, h.max(1) as usize);
            let picture = if light { tinted(&picture, pal.text) } else { picture };
            let (cx, cy) = rect.centre();
            p.c.image(&picture, cx - w / 2, cy - h / 2);
        }
        return;
    }
    if btn == Btn::ScanAll {
        return p.text_centred(rect, &ui.tr("scan_all_short"), p.ui(9.0), colour);
    }
    if let Some(share) = Some(btn).filter(|btn| *btn == Btn::ScanGames).and_then(|_| ui.scan_share_words()) {
        return p.text_centred(rect, &share, p.ui(8.0), pal.gold);          // how far it is, where its picture was
    }
    let Some(icon) = btn.icon(ui.paused) else { return };
    let (cx, cy) = rect.centre();
    if worded {
        let word = ui.strings.t(if btn == Btn::ConvertAll { "start_all_word" } else { "start_word" });
        let style = p.ui(9.0);
        let line = p.text.line_height(style);
        let size = size.min(rect.h - line - p.px(10.0)).max(p.px(12.0));
        let picture_h = (size as f64 * icon.design().1 / icon.design().0).round() as i32;
        let top = rect.y + (rect.h - picture_h - p.px(4.0) - line) / 2;
        let time = ui.convert_play.filter(|(played, _)| *played == btn && enabled)
            .map_or(1.0, |(_, since)| (since.elapsed().as_secs_f64() / crate::band_motion::PLAY.as_secs_f64()).min(1.0));
        let (picture, room) = crate::band::button_picture(icon, size, time, enabled, p);
        p.c.image(&picture, cx - picture.width as i32 / 2, top - room);
        let ink = if enabled { pal.text } else { pal.disabled };
        p.text_centred(Rect::new(rect.x + p.px(4.0), top + picture_h + p.px(4.0), rect.w - p.px(8.0), line), &word, style, ink);
    } else {
        let size = size.min(rect.w - p.px(6.0)).min(rect.h - p.px(4.0)).max(p.px(10.0));
        p.icon(icon, colour, size, badge, (cx, cy));
    }
}

fn paint_panel(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    let style = p.ui(9.0);
    let line = p.text.line_height(style);
    if let (Some(rect), Some(text)) = (l.pill, ui.pill_text()) {
        p.card(rect, pal.subtle_border, pal.button);
        let radius = p.px(7.0);
        let centre = (rect.x + p.px(7.0) + radius, rect.y + rect.h / 2);
        if ui.converting && !ui.held {
            p.spinner(centre, radius as f32 - p.s.0, ui.spin, pal.gold);
        } else {
            p.c.ring(centre.0 as f32, centre.1 as f32, radius as f32 - p.s.0, p.s.0 * 2.0, pal.muted);
        }
        let x = centre.0 + radius + p.px(6.0);
        p.text_left(Rect::new(x, rect.y, rect.right() - x - p.px(6.0), rect.h), &text, style, pal.text);
    }
    if let Some(card) = &l.progress {
        crate::progress::paint(ui, card, ui.hover == Some(Target::TimeInfo), p);
    }
    if let Some(cell) = l.tip {
        p.c.fill(cell, pal.subtle_border);
        p.c.fill(cell.inset(1, 1), pal.field);
        let mut y = cell.y + 1 + p.px(6.0);
        for text in &l.tip_lines {
            p.text.draw(p.c, text, cell.x + 1 + p.px(8.0), y, style, pal.muted);
            y += line;
        }
        let lit = ui.hover == Some(Target::TipArrow);
        p.chevron(l.tip_arrow.centre(), p.px(12.0) as f32, if lit { pal.gold_hover } else { pal.gold });
    }
    // the console field and its « i », above Convert all
    let locked = ui.converting || ui.scanning.is_some();
    let state = State { hover: ui.hover == Some(Target::SystemField), disabled: locked, ..State::default() };
    let field = small_style(p.s);
    let shown = p.fullest(&system_display(ui), field, l.system_field);
    p.dropdown_field(l.system_field, &shown, field, state, pal.field);
    let lit = ui.hover == Some(Target::SystemInfo);
    let (mx, my) = l.system_info.centre();
    let mark = p.px(16.0);
    p.note_mark(Rect::new(mx - mark / 2, my - mark / 2, mark, mark), lit);
    // the screen list: the standard of the selected game
    let state = State { hover: ui.hover == Some(Target::VideoField), disabled: ui.video_choice().is_none(), ..State::default() };
    let shown = p.fullest(&video_display(ui), field, l.video_field);
    p.dropdown_field(l.video_field, &shown, field, state, pal.field);
    let (mx, my) = l.video_info.centre();
    p.note_mark(Rect::new(mx - mark / 2, my - mark / 2, mark, mark), ui.hover == Some(Target::VideoInfo));
    // what games are made for: the player's choice for the next conversions, kept while a line runs
    if !l.format_field.is_empty() {
        let state = State { hover: ui.hover == Some(Target::FormatField), ..State::default() };
        let shown = p.fullest(&crate::phone::format_display(ui), field, l.format_field);
        p.dropdown_field(l.format_field, &shown, field, state, pal.field);
    }
    // the language, at the foot
    let state = State { hover: ui.hover == Some(Target::LanguageField), ..State::default() };
    p.dropdown_field(l.language_field, &language_display(ui), field, state, pal.field);
}

fn paint_table(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    let style = p.ui(9.0);
    p.c.fill(l.table, pal.border);
    p.c.fill(l.table.inset(1, 1), pal.field);
    // the captions
    let captions: Vec<(String, i32, i32)> = l.columns.iter()
        .map(|&(column, at, w)| (column.caption().0.map(|key| ui.strings.t(key)).unwrap_or_else(|| column.letters().to_string()), at, w)).collect();
    let hovered = match ui.hover { Some(Target::Heading(index)) => Some(index), _ => None };
    let sorted = ui.queue.sort.and_then(|(column, reverse)| l.columns.iter().position(|(c, _, _)| *c == column).map(|at| (at, reverse)));
    paint_heading(p, l.heading, l.table_bar, &captions, hovered, sorted);
    let pad = p.px(8.0);
    // the rows
    let rows = &ui.queue.rows;
    let texts = RowTexts { strings: &ui.strings, systems: &ui.systems };
    let body = l.body;
    let row_h = l.row;
    let first = ui.table_first;
    p.c.clipped(body, |c| {
        let mut paint = Paint { c, text: p.text, icons: p.icons, pal, s: p.s };
        for slot in 0..=l.rows_shown {
            let index = first + slot;
            let Some(row) = rows.get(index) else { break };
            let rect = Rect::new(body.x, body.y + slot as i32 * row_h, body.w, row_h);
            let selected = ui.queue.selected.contains(&row.key);
            if selected {
                paint.c.fill(rect, pal.selected);
            } else if ui.hover == Some(Target::Row(index)) {
                paint.c.fill(rect, pal.hover);
            } else if index % 2 == 1 {
                paint.c.fill(rect, pal.odd_row);
            }
            let ink = match row.tint() {
                Tint::Error => pal.error,
                Tint::Success => pal.success,
                Tint::Muted => pal.muted,
                Tint::Normal => pal.text,
            };
            let ink = if row.status == "converting" { pal.gold } else { ink };
            for &(column, at, w) in &l.columns {
                if column == Column::Report {
                    // the thin mark, in the middle of its column: gold, or muted when it was sent with an earlier version
                    if !row.reported.is_empty() {
                        let bold = paint.bold(9.0);
                        paint.text_centred(Rect::new(rect.x + at, rect.y, w, rect.h), "R", bold, if row.reported == "sent" { pal.gold } else { pal.muted });
                    }
                    continue;
                }
                if column == Column::File {
                    let ground = if selected { pal.selected } else if index % 2 == 1 { pal.odd_row } else { pal.field };
                    paint_file(&mut paint, row.place(), Rect::new(rect.x + at + pad, rect.y, w - 2 * pad, rect.h), ink, crate::theme::mix(ground, ink, 0.6));
                    continue;
                }
                let mut value = texts.column(row, column, rows);
                // a console's name too long for its column: its short one, the menus' own, rather than a cut one
                if column == Column::System && paint.text.width(&value, style) > w - 2 * pad {
                    if let Some(system) = texts.systems.get(&row.system) {
                        value = system.label.clone();
                    }
                }
                let cell = Rect::new(rect.x + at + pad, rect.y, w - 2 * pad, rect.h);
                if let Some(way) = (column == Column::Status).then(|| crate::phone::row_way(ui, row)).flatten() {
                    crate::phone::paint_way(&mut paint, &way, cell, &value, &ui.strings.t(way.words), ink);
                    continue;
                }
                paint.text_left(cell, &value, style, ink);
            }
        }
    });
    let total = rows.len() as f32;
    p.scrollbar(l.table_bar, first as f32, l.rows_shown as f32, total, ui.hover == Some(Target::TableBar));
    if let Some(area) = l.empty {
        // the gamepad, « No ROMs in the list », « Drop ROMs or folders here »
        let title = p.bold(11.0);
        let hint = p.ui(9.0);
        let title_h = p.text.line_height(title);
        let hint_h = p.text.line_height(hint);
        let art = area.h >= p.px(170.0);
        let art_h = if art { p.px(48.0) + p.px(8.0) } else { 0 };
        let block = art_h + title_h + p.px(2.0) + hint_h;
        let mut y = area.y + (area.h - block) / 2 + p.px(18.0).min((area.h - block) / 2).max(0);
        let ink = if ui.hover == Some(Target::EmptyState) { pal.muted } else { pal.disabled };
        if art {
            p.icon(Icon::Gamepad, ink, p.px(50.0), false, (area.x + area.w / 2, y + p.px(24.0)));
            y += art_h;
        }
        p.text_centred(Rect::new(area.x + p.px(8.0), y, area.w - p.px(16.0), title_h), &ui.strings.t("empty_title"), title, pal.text);
        y += title_h + p.px(2.0);
        p.text_centred(Rect::new(area.x + p.px(8.0), y, area.w - p.px(16.0), hint_h), &ui.strings.t(if crate::display::drops_off() { "empty_hint_no_drop" } else { "empty_hint" }), hint, pal.muted);
    }
}

/// The File column: the ROM's own file name, whole when it fits, then its folder, dimmer, in the room left (Arthur, 23 December 2026):
/// « Game (E).sfc   …\SNES\Europe ».
fn paint_file(p: &mut Paint, path: &str, cell: Rect, ink: crate::theme::Rgb, dim: crate::theme::Rgb) {
    let style = p.ui(9.0);
    let (folder, name) = crate::text::split_path(path);
    let name = p.text.elide_name(name, cell.w, style);
    let room = cell.w - p.text.width(&name, style);
    let gap = p.px(10.0);
    let folder = p.text.elide_folder(folder.trim_end_matches(['/', '\\']), room - gap, style);
    p.text_left(cell, &name, style, ink);
    if !folder.is_empty() {
        p.text_left(Rect::new(cell.right() - room + gap, cell.y, room - gap, cell.h), &folder, style, dim);
    }
}

/// A list's caption row: each caption in its column, the hovered one lit, the sorted one with its arrow.
pub fn paint_heading(p: &mut Paint, heading: Rect, bar: Rect, captions: &[(String, i32, i32)], hovered: Option<usize>,
                     sorted: Option<(usize, bool)>) {
    let pal = p.pal;
    if p.modern() {
        return paint_heading_modern(p, heading, bar, captions, hovered, sorted);
    }
    let style = p.ui(9.0);
    p.c.fill(heading, pal.panel);
    p.c.fill(Rect::new(bar.x, heading.y, bar.w, heading.h), pal.panel);
    p.c.fill(Rect::new(heading.x, heading.bottom() - 1, heading.w + bar.w, 1), pal.border);
    let pad = p.px(8.0);
    for (index, (caption, at, w)) in captions.iter().enumerate() {
        let cell = Rect::new(heading.x + at, heading.y, *w, heading.h - 1);
        if hovered == Some(index) {
            p.c.fill(cell, pal.hover);
        }
        if index > 0 {
            p.c.fill(Rect::new(cell.x, cell.y + p.px(5.0), 1, cell.h - 2 * p.px(5.0)), pal.subtle_border);
        }
        let reverse = sorted.filter(|(column, _)| *column == index).map(|(_, reverse)| reverse);
        let mark = if reverse.is_some() { p.px(14.0) } else { 0 };
        p.text_left(Rect::new(cell.x + pad, cell.y, cell.w - 2 * pad - mark, cell.h), caption, style, pal.text);
        if let Some(reverse) = reverse {
            let shown = p.text.elide(caption, cell.w - 2 * pad - mark, style);
            let cx = (cell.x + pad + p.text.width(&shown, style) + p.px(9.0)) as f32;
            let cy = (cell.y + cell.h / 2) as f32;
            let size = p.s.0 * 3.5;
            let (tip, base) = if reverse { (cy + size / 2.0, cy - size / 2.0) } else { (cy - size / 2.0, cy + size / 2.0) };
            p.c.line((cx - size, base), (cx, tip), p.s.0 * 1.5, pal.gold);
            p.c.line((cx, tip), (cx + size, base), p.s.0 * 1.5, pal.gold);
        }
    }
}

/// The same in « Moderne »: quiet captions on the list's own ground, the sorted one lit, a thin line under them.
fn paint_heading_modern(p: &mut Paint, heading: Rect, bar: Rect, captions: &[(String, i32, i32)], hovered: Option<usize>, sorted: Option<(usize, bool)>) {
    use crate::modern::kit;
    let (t, hair, k) = (p.tones(), kit::hair(p.s), p.s.0);
    p.c.fill(Rect::new(heading.x, heading.bottom() - hair, bar.right() - heading.x, hair), t.line);
    let style = kit::plain(p.s, kit::SMALL);
    let pad = p.px(crate::games::cell_pad(true));
    for (index, (caption, at, w)) in captions.iter().enumerate() {
        let reverse = sorted.filter(|(column, _)| *column == index).map(|(_, reverse)| reverse);
        let mark = if reverse.is_some() { p.px(14.0) } else { 0 };
        let shown = p.text.elide(caption, w - 2 * pad - mark, style);
        let ink = if hovered == Some(index) || reverse.is_some() { t.text } else { t.muted };
        p.text_left(Rect::new(heading.x + at + pad, heading.y, w - 2 * pad, heading.h), &shown, style, ink);
        if let Some(reverse) = reverse {
            let (x, y) = ((heading.x + at + pad + p.text.width(&shown, style) + p.px(9.0)) as f32, (heading.y + heading.h / 2) as f32);
            let (tip, base) = if reverse { (y + 1.8 * k, y - 1.8 * k) } else { (y - 1.8 * k, y + 1.8 * k) };
            p.c.line((x - 3.5 * k, base), (x, tip), 1.5 * k, t.accent);
            p.c.line((x, tip), (x + 3.5 * k, base), 1.5 * k, t.accent);
        }
    }
}

fn paint_log(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    if l.log.h < p.px(14.0) {
        return; // folded away
    }
    p.c.fill(l.log, pal.border);
    p.c.fill(l.log.inset(1, 1), pal.field);
    paint_log_text(ui, l, p);
}

/// The log's lines, its selection, its times and its scrollbar: the same in every style.
pub fn paint_log_text(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    let style = mono_style(p.s);
    let line = p.text.line_height(style);
    let lines = &ui.log.lines;
    let area = l.log_text;
    let clip = Rect::new(l.log.x + 1, area.y, l.log.w - 2, area.h);
    if let (true, Some(welcome)) = (lines.is_empty(), &ui.log.welcome) {
        let (text, icons, s) = (&mut *p.text, &mut *p.icons, p.s);
        p.c.clipped(clip, |c| welcome.paint(&mut Paint { c, text, icons, pal, s }, area, style, std::time::Instant::now()));
    }
    // from the bottom up: each line wrapped at the width, the last one shown `scroll` lines above the end
    let rows = crate::logview::shown(&ui.log, area, p.text, style);
    let chosen = ui.log.selected_range();
    let stamp_gap = p.px(4.0) + p.text.width(" ", style) / 2;      // the times end this far left of the text
    p.c.clipped(clip, |c| {
        for row in rows {
            let (start, end) = (row.start, row.start + row.text.len());
            let mut ink = pal.muted;
            if let Some((from, to)) = chosen.filter(|&(from, to)| from <= (row.line, end) && to >= (row.line, start)) {
                let at = |place: crate::logview::Pos| if place.0 < row.line { 0 } else if place.0 > row.line { row.text.len() }
                    else { place.1.clamp(start, end) - start };
                let (a, b) = (at(from), at(to));
                let left = p.text.width(row.text.get(..a).unwrap_or(""), style);
                // the line's end, when the selection goes on below it
                let after = if to > (row.line, end) { line / 3 } else { 0 };
                let right = p.text.width(row.text.get(..b).unwrap_or(&row.text), style) + after;
                if right > left {
                    c.fill(Rect::new(area.x + left, row.y, right - left, line), pal.selected);
                    ink = pal.text;
                }
            }
            // the line's time in the margin, on its first row (Options › « Times in the log »)
            if ui.log.timed && row.start == 0 {
                if let Some(seconds) = ui.log.stamp(row.line.wrapping_sub(ui.log.dropped)) {
                    let words = crate::model::clock_text(seconds);
                    let w = p.text.width(&words, style);
                    p.text.draw(c, &words, area.x - stamp_gap - w, row.y, style, if ui.modern() { pal.disabled } else { pal.subtle_border });
                }
            }
            // the welcome resting at the top keeps its colours: the logo in gold, the message's prefix in gold and its words in the text's
            let head = ui.log.head.as_ref().filter(|_| ink == pal.muted);
            if head.is_some_and(|head| head.is_logo(row.line)) {
                ink = pal.gold;
            } else if let Some(head) = head.filter(|head| head.message == Some(row.line)) {
                let rest = if head.offline { pal.muted } else { pal.text };
                let gold = if head.offline { 0 } else { crate::welcome::PREFIX.len().saturating_sub(row.start).min(row.text.len()) };
                let x = area.x + p.text.draw(c, &row.text[..gold], area.x, row.y, style, pal.gold);
                p.text.draw(c, &row.text[gold..], x, row.y, style, rest);
                continue;
            }
            p.text.draw(c, &row.text, area.x, row.y, style, ink);
        }
    });
    let shown = l.log_rows as f32;
    let total = lines.len() as f32;
    let first = (total - shown - ui.log.scroll as f32).max(0.0);
    p.scrollbar(l.log_bar, first, shown, total, ui.hover == Some(Target::LogBar));
}

fn paint_footer(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    let style = small_style(p.s);
    let f = l.footer;
    let line = p.text.line_height(style);
    let y = f.y + (f.h - line) / 2;
    let dot = p.px(7.0);
    // while the discoveries are counted, the green dot becomes a small turning gold circle and the line says so; what leaves
    // shows in the toolbar's strip
    let (words, counting) = footer_words(ui);
    if counting {
        let centre = (f.x + dot / 2, f.y + f.h / 2);
        p.spinner(centre, p.px(5.0) as f32, ui.clock.elapsed().as_secs_f32() * 1.2, pal.gold);
    } else {
        p.c.disc((f.x + dot / 2) as f32, (f.y + f.h / 2) as f32, dot as f32 / 2.0, pal.green);
    }
    // right to left: the two gold squares, the version and platform, the motto
    let mut right = f.right();
    let squares = p.px(15.0);
    let base = f.y + (f.h - p.px(12.0)) / 2;
    p.c.fill(Rect::new(right - squares + p.px(9.0), base + p.px(6.0), p.px(6.0), p.px(6.0)), pal.gold);
    p.c.fill(Rect::new(right - squares, base, p.px(7.0), p.px(7.0)), pal.gold);
    right -= squares + p.px(10.0);
    let version = format!("v{} · {}", ui.version, ui.platform);
    let quarter = f.w / 4;
    right -= p.text_right(right, y, quarter, &version, style, pal.muted) + p.px(14.0);
    if !l.narrow {
        right -= p.text_right(right, y, quarter, &ui.strings.t("tagline"), style, pal.muted) + p.px(12.0);
    }
    let left = f.x + dot + p.px(6.0);
    // how many ROMs the queue holds or games Play shows; Options has neither
    let count = page_count(ui);
    let count_w = p.text.width(&count, style);
    let footer_room = ((right - left) / 2 - count_w / 2 - p.px(12.0)).max(0);
    let footer = p.text.elide(&words, footer_room, style);
    let footer_w = p.text.draw(p.c, &footer, left, y, style, pal.muted);
    // the count in the middle of the room the two texts leave
    let x = left + footer_w + ((right - left - footer_w) - count_w) / 2;
    if x > left + footer_w + p.px(8.0) {
        p.text.draw(p.c, &count, x, y, style, pal.muted);
    }
}

fn paint_tooltip(p: &mut Paint, text: &str, at: (i32, i32), size: (i32, i32)) {
    let (pal, modern) = (p.pal, p.modern());
    let style = if modern { crate::modern::kit::plain(p.s, 12.5) } else { p.ui(9.0) };
    let (pad_x, pad_y) = if modern { (p.px(11.0), p.px(8.0)) } else { (p.px(14.0), p.px(10.0)) };
    let room = p.px(if modern { 330.0 } else { 420.0 }).min(size.0 - 2 * pad_x - p.px(8.0));
    let lines = p.text.wrap(text, room, style);
    let line = p.text.line_height(style);
    let w = lines.iter().map(|text| p.text.width(text, style)).max().unwrap_or(0) + 2 * pad_x + 2;
    let h = lines.len() as i32 * line + 2 * pad_y + 2;
    // under and right of the pointer, kept inside the window
    let mut x = at.0 + p.px(12.0);
    let mut y = at.1 + p.px(20.0);
    if x + w > size.0 - 4 {
        x = (size.0 - 4 - w).max(4);
    }
    if y + h > size.1 - 4 {
        y = (at.1 - h - p.px(8.0)).max(4);
    }
    let rect = Rect::new(x, y, w, h);
    if modern {
        let t = p.tones();
        p.boxed(rect, 10.0, t.line_strong, t.over);
    } else {
        p.card(rect, pal.gold, pal.field);
    }
    let mut top = y + 1 + pad_y;
    for text in &lines {
        p.text.draw(p.c, text, x + 1 + pad_x, top, style, pal.text);
        top += line;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn text() -> Text {
        Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap()
    }

    fn ui() -> Ui {
        let mut ui = Ui::new();
        ui.ready = true;
        ui.languages = vec![("en".into(), "English".into()), ("fr".into(), "Français".into())];
        ui
    }

    #[test]
    fn the_log_starts_about_200_pixels_high_in_arthurs_window_and_never_under_the_logo() {
        // Arthur's picture (16 December 2026): a window of 1113 x 964, its inside 1113 x 932 under the title bar, the log some 200
        // pixels high, the logo and two or three lines; a first start and the header's wordmark give that share
        let mut text = text();
        let ui = ui();
        assert_eq!(ui.log_share, crate::grip::LOG_USUAL);
        let l = layout(&ui, &mut text, Scale(1.0), (1113, 932));
        assert!((180..=220).contains(&l.log.h), "the log is {} pixels high", l.log.h);
        // larger windows keep about that share; the least window keeps the logo and three lines
        let tall = layout(&ui, &mut text, Scale(1.0), (1113, 1300));
        assert!(tall.log.h > l.log.h && tall.log.h < tall.table.h, "it grows with the window, the list stays the larger");
        let floor = LOG_USUAL_LINES * text.line_height(mono_style(Scale(1.0))) + Scale(1.0).px(LOG_USUAL_ROOM);
        for (height, scale) in [(530, 1.0), (640, 1.0), (1060, 2.0)] {
            let s = Scale(scale);
            let small = layout(&ui, &mut text, s, (1060 * scale as i32, height));
            let floor_here = LOG_USUAL_LINES * text.line_height(mono_style(s)) + s.px(LOG_USUAL_ROOM);
            assert!(small.log.h >= floor_here.min(small.split_room - s.px(LIST_MIN)), "{height} at {scale}: the logo is never cut");
        }
        assert!(floor <= l.log.h, "Arthur's size is above the floor: the share decides there");
    }

    fn rect_of(l: &Layout, btn: Btn) -> crate::gfx::Rect {
        l.buttons.iter().find(|(b, _)| *b == btn).map(|(_, rect)| *rect).unwrap_or_else(|| panic!("{btn:?} is not in the bar"))
    }

    /// The gaps between neighbours of `group` (left to right), in pixels.
    fn gaps(l: &Layout, group: &[Btn]) -> Vec<i32> {
        group.windows(2).map(|pair| rect_of(l, pair[1]).x - rect_of(l, pair[0]).right()).collect()
    }

    /// A phone held upright (Arthur, 23 December 2026): the header keeps the tiles and the two buttons, everything is inside the window and
    /// nothing covers anything, in every language; a landscape window as narrow, and a turned one wide enough, keep the usual layout.
    #[test]
    fn an_upright_window_holds_its_parts_in_every_language() {
        let mut text = text();
        for language in ["en", "fr", "de", "es", "it", "ja", "ru", "zh"] {
            for (w, h, scale) in [(554, 1230, 1.0), (720, 1600, 1.3), (480, 900, 1.0), (1080, 2400, 2.0)] {
                for (games, closed) in [(false, false), (true, false), (true, true)] {
                    let mut ui = ui();
                    ui.strings = crate::i18n::Strings::of_repository(language);
                    (ui.games.open, ui.games.card_closed) = (games, closed);
                    let l = layout(&ui, &mut text, Scale(scale), (w, h));
                    let at = format!("{language} {w}x{h} at {scale}, games {games} closed {closed}");
                    let window = Rect::new(0, 0, w, h);
                    let mut parts: Vec<(&str, Rect)> = l.buttons.iter().map(|(_, rect)| ("button", *rect)).collect();
                    parts.extend([("board", l.corner.board), ("sign", l.corner.sign)]);
                    if let Some(g) = &l.games {
                        parts.extend([("console", g.console), ("state", g.state), ("favorites", g.favorites), ("search", g.search), ("table", g.table),
                                      ("handle", g.multi_handle), ("card's", g.card_handle), ("cover", g.cover)]);
                        parts.extend(g.card_buttons.iter().map(|(_, rect)| ("card button", *rect)));
                        assert!(g.under && g.table.h > h / 3, "a long list: {at}");
                    } else {
                        parts.extend([("system", l.system_field), ("info", l.system_info), ("video", l.video_field), ("language", l.language_field), ("table", l.table), ("log", l.log)]);
                        assert!(l.table.h > h / 3 && l.table.w == w - 2 * l.table.x, "a long list: {at}");
                    }
                    assert!(l.narrow && l.corner.bare, "{at}");
                    parts.retain(|(_, rect)| rect.w > 0 && rect.h > 0);
                    for (index, (name, rect)) in parts.iter().enumerate() {
                        assert_eq!(rect.intersect(window), *rect, "{name} is inside the window: {at}");
                        for (other, over) in &parts[index + 1..] {
                            let both = rect.intersect(*over);
                            assert!(both.w <= 0 || both.h <= 0, "{name} {rect:?} covers {other} {over:?}: {at}");
                        }
                    }
                }
            }
        }
        for size in [(853, 480), (1060, 1900)] {
            assert!(!layout(&ui(), &mut text, Scale(1.0), size).narrow, "{size:?}");
        }
    }

    #[test]
    fn a_group_of_the_toolbar_has_one_gap_between_its_buttons_at_every_scale() {
        // Arthur, 9 Dec 2026: the spacing was uneven (12, 8, 6 on the left). One gap everywhere.
        let mut text = text();
        for scale in [1.0, 1.25, 1.5, 2.0] {
            let s = Scale(scale);
            let l = layout(&ui(), &mut text, s, (1100, 800));
            let gap = s.px(BAR_GAP);
            for group in [&[Btn::AddRoms, Btn::AddFolder, Btn::Clear, Btn::RomFolders, Btn::OpenFolder, Btn::NewPaths][..],
                          &[Btn::Discord, Btn::Knowledge, Btn::Options, Btn::Update, Btn::Help][..]] {
                assert!(gaps(&l, group).iter().all(|&g| g == gap), "{group:?} at {scale}: {:?} instead of {gap}", gaps(&l, group));
            }
        }
    }

    #[test]
    fn the_band_holds_four_slanted_tiles_and_the_radio_switch_hit_where_they_are_drawn() {
        // Arthur's mock-up, 14 Dec 2026: Recomp., Play, Front-end and Multi in the band, four buttons, no switch between two pages
        let mut text = text();
        for (scale, size) in [(1.0, (1120, 940)), (1.0, (1920, 1080)), (1.0, (1060, 530)), (1.25, (1325, 663)), (1.5, (1590, 795)), (2.0, (2120, 1060))] {
            for mut u in [ui(), signed_corner(false), signed_corner(true)] {
                words(&mut u);
                let l = layout(&u, &mut text, Scale(scale), size);
                assert_eq!(l.band.tiles.iter().map(|(btn, _)| *btn).collect::<Vec<_>>(), [Btn::Queue, Btn::Library, Btn::FrontEnd, Btn::Multiplayer]);
                let first = l.band.tiles[0].1;
                assert!(first.x >= l.wordmark_right, "the tiles leave the wordmark alone at {size:?}: {first:?}");
                assert!(l.band.visible.right() <= l.corner.left_beside(l.band.visible.y, l.band.visible.bottom()), "and the corner: {:?} {}", l.band.visible, l.corner.left());
                for (btn, rect) in &l.band.tiles {
                    assert!(rect.y >= l.header.y && rect.bottom() <= l.header.bottom(), "inside the band");
                    let (x, y) = rect.centre();
                    assert_eq!(hit(&u, &l, x, y), Some(Target::Button(*btn)));
                    // the corners the lean leaves free are not the tile's
                    assert_ne!(hit(&u, &l, rect.x + 1, rect.y + 1), Some(Target::Button(*btn)));
                    assert_ne!(hit(&u, &l, rect.right() - 1, rect.bottom() - 1), Some(Target::Button(*btn)));
                }
                for part in [l.band.sign, l.band.switch] {
                    assert_eq!(hit(&u, &l, part.centre().0, part.centre().1), Some(Target::Button(Btn::Visible)));
                }
                assert!(l.buttons.iter().all(|(btn, _)| !matches!(btn, Btn::Queue | Btn::Library | Btn::FrontEnd | Btn::Multiplayer | Btn::Visible)), "none under the band");
            }
        }
    }

    #[test]
    fn the_tiles_stay_beside_the_lettering_at_every_width() {
        // Arthur, 14 Dec 2026: centred in a wide window, they stood far from the logo
        let mut text = text();
        for scale in [1.0, 1.25, 1.5, 2.0] {
            let wide = |width: f32| ((width * scale) as i32, (940.0 * scale) as i32);
            let mut places = Vec::new();
            for width in [1280.0, 1600.0, 1920.0, 2560.0, 3840.0] {
                let mut u = signed_corner(false);
                words(&mut u);
                let l = layout(&u, &mut text, Scale(scale), wide(width));
                assert!(l.motto);
                places.push(l.band.tiles[0].1.x - l.wordmark_right);
            }
            let first = places[0];
            assert!(first <= Scale(scale).px(40.0) && places.iter().all(|&place| place == first), "{places:?} at {scale}");
        }
    }

    #[test]
    fn the_radio_stands_left_of_the_players_place_and_name_and_follows_a_longer_name() {
        // Arthur, 23 Dec 2026: beside the name's line and the title's, not the wider line of the points under them; upright, the sign on its switch
        let mut text = text();
        for scale in [1.0, 1.25, 1.5, 2.0] {
            for width in [1060.0, 1120.0, 1600.0, 2560.0] {
                let mut places = Vec::new();
                for mut u in [ui(), signed_corner(false), signed_corner(true)] {
                    words(&mut u);
                    let s = Scale(scale);
                    let l = layout(&u, &mut text, s, ((width * scale) as i32, (940.0 * scale) as i32));
                    let (radio, sign, switch) = (l.band.visible, l.band.sign, l.band.switch);
                    let beside = l.corner.left_beside(radio.y, radio.bottom());
                    assert_eq!(beside - radio.right(), s.px(16.0), "{width} at {scale}");
                    assert!((sign.centre().0 - switch.centre().0).abs() <= 1 && (0..=s.px(2.0)).contains(&(switch.y - sign.bottom())), "{sign:?} over {switch:?}");
                    assert!((radio.centre().1 - l.corner.first_lines()).abs() <= 1 && radio.y >= l.header.y && radio.bottom() <= l.header.bottom(), "{radio:?}");
                    if let (true, Some((_, medal))) = (u.player.signed, &l.corner.medal) {
                        let second = l.corner.pin.expect("a pin").x;
                        assert_eq!(beside, medal.x.min(second), "the points' line, wider, does not push it: {:?}", l.corner.numbers.first());
                        places.push(radio.x);
                    }
                }
                assert!(places[1] < places[0] || width < 1600.0, "a longer name moves it to the left: {places:?}");
            }
        }
    }

    #[test]
    fn the_tiles_run_the_bands_whole_height_and_share_their_slanted_lines() {
        // Arthur, 14 Dec 2026: no gap, no top, no bottom; one line between two neighbours
        let mut text = text();
        for (scale, size) in [(1.0, (1920, 1080)), (1.0, (1060, 530)), (1.5, (1590, 795)), (2.0, (2120, 1060))] {
            let mut u = signed_corner(false);
            words(&mut u);
            let l = layout(&u, &mut text, Scale(scale), size);
            for (_, rect) in &l.band.tiles {
                assert_eq!((rect.y, rect.bottom()), (l.header.y, l.header.bottom()), "down to the band's line, not over it");
            }
            for pair in l.band.tiles.windows(2) {
                assert_eq!(pair[0].1.right() - l.band.slant, pair[1].1.x);
            }
            // the radio sign and its switch keep clear of the last one
            let line = |y: i32| l.band.tiles[3].1.right() - l.band.slant + l.band.slant * (l.header.bottom() - y) / l.header.h;
            for part in [l.band.sign, l.band.switch] {
                assert!(part.x - line(part.y) >= Scale(scale).px(8.0), "the radio leaves the last line alone: {part:?}");
            }
            // no hole between two of them, at any height
            for y in [l.header.y, l.header.centre().1, l.header.bottom() - 1] {
                let lean = l.band.slant * (l.header.bottom() - y) / l.header.h;
                let (from, to) = (l.band.tiles[0].1.x + lean, l.band.tiles[3].1.right() - l.band.slant + lean);
                assert!((from..to).all(|x| matches!(l.band.hit(x, y), Some(btn) if btn != Btn::Visible)), "at {y} in {size:?}");
            }
        }
    }

    #[test]
    fn a_tile_that_plays_is_drawn_alone_and_the_picture_is_that_of_the_whole_window() {
        use std::time::{Duration, Instant};
        let (mut text, mut icons) = (text(), crate::icons::Icons::default());
        let start = Instant::now();
        for scale in [1.0, 1.25] {
            let (size, s) = (((1120.0 * scale) as i32, (600.0 * scale) as i32), Scale(scale));
            for hover in [Btn::Queue, Btn::Library, Btn::FrontEnd, Btn::Multiplayer] {
                let mut u = ui();
                u.band_motion.follow(crate::band::lit(&u), start);
                u.hover = Some(Target::Button(hover));
                u.visible = true;
                u.band_motion.follow(crate::band::lit(&u), start);
                let l = layout(&u, &mut text, s, size);
                let mut last: Option<Vec<u32>> = None;
                for ms in [0u64, 60, 130, 220, 300, 400, 430] {
                    u.band_motion.frozen = Some(start + Duration::from_millis(ms));
                    let pal = u.pal;
                    let mut whole = vec![0u32; (size.0 * size.1) as usize];
                    let mut canvas = crate::gfx::Canvas::new(&mut whole, size.0, size.1);
                    paint(&mut u, &l, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s });
                    if let Some(mut pixels) = last.take() {
                        let parts: Vec<usize> = u.band_motion.moving().collect();
                        assert!(parts.len() == 2 && parts[1] == crate::band_motion::RADIO, "the tile and the radio: {parts:?}");
                        for part in parts {
                            let mut canvas = crate::gfx::Canvas::new(&mut pixels, size.0, size.1);
                            canvas.clip = l.band.place(part, s).intersect(l.header);
                            paint_band(&u, &l, &mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s });
                        }
                        let wrong = pixels.iter().zip(&whole).filter(|(a, b)| a != b).count();
                        assert_eq!(wrong, 0, "{hover:?} at {ms} ms, scale {scale}: {wrong} pixels differ");
                    }
                    last = Some(whole);
                }
            }
        }
    }

    #[test]
    fn a_long_name_or_title_is_shortened_before_the_motto_goes() {
        let mut text = text();
        for scale in [1.0, 1.25, 1.5, 2.0] {
            let mut u = signed_corner(false);
            words(&mut u);
            u.language = "en".into();
            u.player.title = crate::json::Json::parse(r#"{"en":"Interpreter engineer of the very long title"}"#).unwrap();
            u.player.name = "Commandant Pixel de la Mer Noire".into();      // 32 characters, the site's limit
            for (board, sign) in [("Leaderboard", "Sign out"), ("Таблица лидеров", "Выйти")] {
                u.strings.set([("brand_tagline", "REDESCUBRE TUS JUEGOS."), ("leaderboard", board), ("account_sign_out", sign), ("account_cell_points", "puntos"),
                               ("account_cell_coins", "monedas RR"), ("account_cell_pending", "en espera")]
                    .map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
                let l = layout(&u, &mut text, Scale(scale), ((1060.0 * scale) as i32, (530.0 * scale) as i32));
                assert!(l.motto, "{board} at {scale}");
                assert!(!l.corner.numbers.is_empty(), "{board} at {scale}: the corner keeps the points");
                assert!(board == "Leaderboard" || !l.corner.whole, "{board} at {scale}: the corner gave way: {:?}", l.corner.title);
                assert!(l.band.visible.right() <= l.corner.left_beside(l.band.visible.y, l.band.visible.bottom()));
            }
        }
    }

    #[test]
    fn the_tab_key_goes_round_the_tiles_and_the_radio_switch() {
        use crate::band::next;
        let mut at = None;
        let round: Vec<Btn> = (0..6).map(|_| { at = next(at, false, false); at.unwrap() }).collect();
        assert_eq!(round, [Btn::Queue, Btn::Library, Btn::FrontEnd, Btn::Multiplayer, Btn::Visible, Btn::Queue]);
        assert_eq!((next(None, true, false), next(Some(Btn::Queue), true, false)), (Some(Btn::Visible), Some(Btn::Visible)));
    }

    #[test]
    fn the_strips_cross_answers_only_for_a_line_that_has_one() {
        // review of 16 December 2026: over the build tools' line (no ×) the cross's place is empty room
        use crate::strip::Item;
        let mut text = text();
        let mut u = ui();
        let l = layout(&u, &mut text, Scale(1.0), (1120, 800));
        let strip = l.strip.expect("room for the strip at 1120");
        let cross = crate::strip::cancel_box(Scale(1.0), strip);
        let (x, y) = cross.centre();
        assert_eq!(hit(&u, &l, x, y), None, "nothing under way");
        u.strip.set(Item { tag: crate::strip::TOOLS, text: "tools".into(), share: None, ..Item::default() });
        assert_eq!(hit(&u, &l, x, y), None, "the build tools have no ×");
        u.strip.set(Item { tag: crate::strip::BASE, text: "base".into(), share: Some(0.5), cancel: true, ..Item::default() });
        assert_eq!(hit(&u, &l, x, y), Some(Target::StripCancel), "the base's line, shown first, has its ×");
    }

    #[test]
    fn the_wordmark_leads_home_and_the_front_end_shows_neither_band_nor_toolbar() {
        let mut text = text();
        let mut u = ui();
        let l = layout(&u, &mut text, Scale(1.0), (1120, 800));
        assert_eq!(hit(&u, &l, l.wordmark.0 + 40, l.wordmark.1 + 8), Some(Target::Wordmark));
        assert!(crate::extras::SITE_URL.starts_with("https://retro-recomp.com"));
        u.wall.open = true;
        let l = layout(&u, &mut text, Scale(1.0), (1120, 800));
        assert!(l.buttons.is_empty() && l.band.tiles.is_empty() && l.header.is_empty());
        let wall = l.wall.as_ref().unwrap();
        assert!(wall.strip.y <= 4, "its strip of consoles is the first line: {:?}", wall.strip);
        use crate::wall_draw::{Tool, WHit};
        let side = |tool| wall.tools.iter().find(|(found, _)| *found == tool).unwrap().1;
        let (cross, other) = (side(Tool::Close), side(Tool::Search));
        assert!(cross.w * cross.h > other.w * other.h && cross.x < 20, "the cross is at the left, larger than the others");
        assert_eq!(hit(&u, &l, cross.centre().0, cross.centre().1), Some(Target::Wall(WHit::Tool(Tool::Close))));
    }

    #[test]
    fn one_tile_is_the_present_page() {
        use crate::band::present;
        let tiles = [Btn::Queue, Btn::Library, Btn::FrontEnd, Btn::Multiplayer];
        let shown = |u: &Ui| tiles.into_iter().filter(|btn| present(u, *btn)).collect::<Vec<_>>();
        let mut u = ui();
        assert_eq!(shown(&u), [Btn::Queue]);
        u.games.open = true;
        assert_eq!(shown(&u), [Btn::Library]);
        u.options_open = true;
        assert_eq!(shown(&u), [], "Options are a page of their own");
    }

    #[test]
    fn a_tile_reads_in_every_theme_and_every_state() {
        use crate::band::{ink_of, mark, shown, touch, Mark};
        use crate::theme::{custom_samples, names, Palette};
        for (name, pal) in names().map(|name| (name.to_string(), Palette::named(name))).chain(custom_samples()) {
            let mut u = ui();
            // a lit tile's drawing turns pale gold over the band, in a few whole steps; no block of gold and no negative (Arthur, 21
            // December 2026)
            for btn in [Btn::Queue, Btn::Library] {
                let inks: Vec<_> = (0..=100).map(|tint| ink_of(&u, btn, tint as f32 / 100.0, &pal)).collect();
                // the page shown (Recomp.) keeps its drawing a touch whiter, half way to the pale gold
                if btn == Btn::Queue {
                    assert!(inks[0] == inks[50] && inks[50] != inks[100] || pal.gold == pal.text, "{name}: the page shown, half way");
                } else {
                    assert_eq!(inks[0], pal.gold, "{name}: the gold drawing at rest");
                }
                for ink in &inks {
                    assert!(Palette::contrast(pal.header, *ink) >= 3.0, "{name}: {:.1} for {btn:?}", Palette::contrast(pal.header, *ink));
                }
                let mut steps = inks.clone();
                steps.dedup();
                assert!(steps.len() <= 5, "{name}: whole steps, no fade: {}", steps.len());
                assert!(inks[100] != inks[0] || pal.gold == pal.text, "{name}: the lit drawing is told from the one at rest");
            }
            assert!(Palette::contrast(pal.header, touch(&u, Btn::Queue, &pal)) >= 4.5, "{name}: the touch reads on the band");
            // the page shown is told by the bar under its tile, the open pane by its strokes (Arthur, 14 Dec 2026)
            (u.hover, u.pressed) = (None, None);
            assert!(shown(&u) == Some(0) && mark(&u, Btn::Queue) == Mark::Bar && mark(&u, Btn::Multiplayer) == Mark::None);
            (u.games.open, u.multi.open) = (true, true);
            assert!(shown(&u) == Some(1) && mark(&u, Btn::Library) == Mark::Bar && mark(&u, Btn::Multiplayer) == Mark::Strokes, "{name}");
            u.options_open = true;
            assert_eq!(shown(&u), None, "Options have no tile: no bar");
        }
    }

    /// The band's real words (without them a text is its key, far longer).
    fn words(u: &mut Ui) {
        u.strings.set([("brand_tagline", "ENTDECKE DEINE SPIELE NEU."), ("account_cell_points", "points"), ("account_cell_coins", "RR coins"),
                       ("account_cell_pending", "pending"), ("leaderboard", "Leaderboard"), ("account_sign_in", "Sign in"), ("account_sign_out", "Sign out")]
            .map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
    }

    fn signed_corner(long: bool) -> Ui {
        use crate::json::Json;
        let mut u = ui();
        u.player.available = true;
        u.player.signed = true;
        u.player.name = if long { "A player whose name is very long".into() } else { "Arthur".into() };
        u.player.title = Json::parse(r#"{"id":"t","name":{"en":"Interpreter engineer of the very long title"}}"#).unwrap();
        u.player.total = 204_100;
        u.player.rank = Some(7);
        u.player.coins = Some(958);
        u.player.pending = 1_000_000;
        u.player.chosen = !long;
        u.player.looks = crate::looks::Looks::from_json(&Json::parse(r##"{"badges":[{"id":"b","label":"X68K","color":"#3355aa"}],
            "top":[],"pin":{"pixels":["ab","ba"],"palette":{"a":"#ff0000","b":"#00ff00"}}}"##).unwrap());
        u
    }

    #[test]
    fn every_button_of_the_front_end_bar_is_hit_where_it_is_drawn_windowed_and_full_screen_at_two_scales() {
        // Arthur, 9 Dec 2026: in the full-screen front-end the buttons toward the right opened the leaderboard: the header is not drawn
        // there, but its corner (the Leaderboard and Sign-in buttons, the portrait) still answered clicks over the bar.
        use crate::wall_draw::WHit;
        let mut text = text();
        for (fullscreen, scale, size) in [(false, 1.0, (1120, 800)), (true, 1.0, (1920, 1080)), (true, 2.0, (3840, 2160)), (false, 2.0, (2240, 1600)),
                                          (true, 1.0, (1280, 720)), (false, 1.0, (1060, 530))] {
            let mut u = signed_corner(false);
            u.wall.open = true;
            u.wall.fullscreen = fullscreen;
            let l = layout(&u, &mut text, Scale(scale), size);
            let wall = l.wall.as_ref().expect("the front-end is laid out");
            assert!(!wall.tools.is_empty(), "the bar has its tools");
            for (tool, rect) in &wall.tools {
                let (x, y) = rect.centre();
                assert_eq!(hit(&u, &l, x, y), Some(Target::Wall(WHit::Tool(*tool))), "{tool:?} at ({x}, {y}), full screen {fullscreen}, scale {scale}, {size:?}");
            }
            if fullscreen {
                // nothing of the unseen header answers: no button, no corner, no portrait
                assert!(l.buttons.is_empty() && l.header.w == 0, "a full-screen front-end has no header: {:?}", l.header);
                for (x, y) in [(size.0 - 40, 20), (size.0 - 100, 55), (size.0 - 150, 30), (size.0 / 2, 30)] {
                    assert!(!matches!(hit(&u, &l, x, y), Some(Target::Button(_) | Target::Portrait | Target::PlayerName | Target::PlayerLines)),
                            "({x}, {y}) over the bar must not reach the header's corner: {:?}", hit(&u, &l, x, y));
                }
            }
        }
    }

    #[test]
    fn the_account_corner_is_three_lines_against_the_portrait_in_the_order_of_the_mock_up() {
        // Arthur, 14 Dec 2026: the place in its medal, the name and the badge; the pin and the title; the values on one line
        let mut text = text();
        for (long, framed, scale, size) in [(false, false, 1.0, (1120, 800)), (true, true, 1.0, (1060, 530)), (true, false, 2.0, (2120, 1060)),
                                            (false, true, 2.0, (2240, 1600)), (false, true, 1.0, (1920, 1080))] {
            let mut u = signed_corner(long);
            words(&mut u);
            if framed {
                let frame = crate::gfx::Image { width: 2, height: 2, pixels: vec![0xffff_ffff; 4] };
                u.player.frame = Some((frame, crate::looks::Hold { hole: 0.65, fit: None }));
            }
            let l = layout(&u, &mut text, Scale(scale), size);
            let corner = &l.corner;
            let title = corner.title.as_ref().expect("a title").1;
            let side = if framed { crate::looks::frame_side(0.65, corner.portrait.w).unwrap() } else { corner.portrait.w };
            assert!(side * 10 >= l.header.h * 6 && side * 10 <= l.header.h * 8, "the portrait has air around it: {side} of {}", l.header.h);
            let badge = corner.badge.expect("a badge");
            let gap = badge.x - corner.name.right();
            assert!(gap >= (6.0 * scale) as i32 && gap <= (8.0 * scale) as i32 && badge.centre().1 == corner.name.centre().1, "the badge against the name: {gap}");
            let (place, medal) = corner.medal.as_ref().expect("the place");
            assert_eq!(place, "7");
            let before = corner.name.x - medal.right();
            assert!(before >= (5.0 * scale) as i32 && before <= (7.0 * scale) as i32 && (medal.centre().1 - corner.name.centre().1).abs() <= 1, "the place, then the name: {before}");
            assert!(medal.h > corner.pin.expect("a pin").h && medal.x >= l.band.visible.right(), "larger than the pin, and clear of the band");
            assert!(corner.pin.unwrap().right() < title.x && title.y >= corner.name.bottom().max(medal.bottom()), "the pin and the title, under them");
            assert!(corner.numbers.iter().all(|(_, _, value, word)| value.y >= title.bottom() && value.y == word.y && value.right() < word.x), "then the values, on one line");
            assert!(corner.numbers.windows(2).all(|pair| pair[0].3.right() < pair[1].2.x), "one after the other");
            if !long {
                assert_eq!(corner.numbers.len(), 3, "points, coins and what waits at {size:?}");
                assert!(corner.whole, "nothing is cut at {size:?}");
            }
            let lines = corner.notes.iter().map(|(_, rect)| *rect).chain([corner.name, title]).chain(corner.numbers.iter().map(|(_, _, _, word)| *word)).collect::<Vec<_>>();
            let ring = (side - corner.portrait.w) / 2;
            assert!(lines.iter().all(|rect| rect.right() <= corner.portrait.x - ring && rect.bottom() <= l.header.bottom() && rect.y >= l.header.y), "{lines:?}");
            assert!(badge.right() <= title.right() && badge.right() >= title.right() - (5.0 * scale) as i32 && corner.numbers.last().is_none_or(|(_, _, _, word)| word.right() == title.right()), "the lines end together");
            assert!(corner.portrait.right() + ring <= corner.board.x, "the frame stays off the buttons");
            let mut bare = signed_corner(long);
            words(&mut bare);
            bare.player.looks.badges.clear();
            bare.player.frame = u.player.frame.take();
            let without = layout(&bare, &mut text, Scale(scale), size).corner;
            u.player.frame = bare.player.frame.take();
            assert!(without.badge.is_none() && without.name.right() == title.right(), "without a badge the name takes its place");
            assert_eq!(hit(&u, &l, medal.centre().0, medal.centre().1), Some(Target::PlayerLines));
        }
    }

    /// Options › « Tips » off (Arthur, 18 December 2026): the card goes with its arrow, nothing answers where it was, and nothing
    /// else of the window moves.
    #[test]
    fn the_tips_turned_off_leave_nothing_behind() {
        let mut text = text();
        let mut u = ui();
        u.strings = crate::i18n::Strings::of_repository("en");
        assert!(u.tips, "on at first");
        let size = (1113, 932);
        let with = layout(&u, &mut text, Scale(1.0), size);
        let card = with.tip.expect("the card has its place in this window");
        let (x, y) = with.tip_arrow.centre();
        assert_eq!(hit(&u, &with, x, y), Some(Target::TipArrow));
        u.tips = false;
        let without = layout(&u, &mut text, Scale(1.0), size);
        assert!(without.tip.is_none() && without.tip_lines.is_empty());
        for at in [(x, y), card.centre(), (card.x + 2, card.y + 2)] {
            assert_eq!(hit(&u, &without, at.0, at.1), None, "nothing to press at {at:?}");
        }
        assert_eq!((without.language_field, without.panel, without.table, without.log), (with.language_field, with.panel, with.table, with.log));
    }

    #[test]
    fn nothing_of_the_panel_overlaps_at_the_least_height() {
        let mut text = text();
        let mut narrow = ui();
        narrow.queue.rows.clear();
        let l = layout(&narrow, &mut text, Scale(1.0), (1060, 530));
        let fields = [l.system_field, l.video_field, l.language_field];
        for (index, a) in fields.iter().enumerate() {
            assert!(a.y >= l.panel.y && a.bottom() <= l.panel.bottom(), "{a:?} inside the panel {:?}", l.panel);
            for b in &fields[index + 1..] {
                assert!(a.bottom() <= b.y || b.bottom() <= a.y, "{a:?} and {b:?} overlap");
            }
        }
        let last_button = l.buttons.iter().filter(|(btn, _)| matches!(btn, Btn::ConvertAll | Btn::Convert | Btn::Pause | Btn::Stop | Btn::Retry))
            .map(|(_, rect)| rect.bottom()).max().unwrap_or(0);
        assert!(last_button <= l.system_field.y, "the buttons end above the machine list: {last_button} / {:?}", l.system_field);
    }

    #[test]
    fn the_two_lists_say_what_they_are_when_it_fits() {
        // Arthur, 14 Dec 2026: « Automatique » alone did not say of what
        let mut u = ui();
        u.strings.set([("machine_shown", "Machine : {value}"), ("screen_shown", "Écran : {value}"), ("auto_short", "auto"), ("automatic", "Automatique")]
            .map(|(key, words)| (key.to_string(), words.to_string())).into_iter().collect());
        assert_eq!(system_display(&u)[0], "Machine : auto");
        assert_eq!(video_display(&u)[0], "Écran : auto");
        u.systems.insert("md".into(), crate::model::System {
            id: "md".into(), label: "Mega Drive".into(), name: "Sega Mega Drive / Genesis".into(), ..Default::default()
        });
        u.system_mode = "md".into();
        // the short name the lists show, not the machine's whole one
        assert_eq!(system_display(&u), ["Machine : Mega Drive".to_string(), "Mega Drive".into()]);
    }

    #[test]
    fn options_leave_the_queue_buttons_in_the_bar_greyed_and_the_front_end_stays_reachable() {
        // Arthur, 9 Dec 2026: opening Options made buttons disappear on the left; the front-end could not be reached from them.
        let mut text = text();
        let mut options = ui();
        let queue = layout(&options, &mut text, Scale(1.0), (1100, 800)).buttons;
        options.options_open = true;
        let open = layout(&options, &mut text, Scale(1.0), (1100, 800)).buttons;
        let kinds = |buttons: &Vec<(Btn, crate::gfx::Rect)>| buttons.iter().map(|(btn, rect)| (*btn, *rect)).collect::<Vec<_>>();
        for (btn, rect) in kinds(&queue).into_iter().filter(|(btn, _)| matches!(btn, Btn::AddRoms | Btn::AddFolder | Btn::Clear | Btn::RomFolders | Btn::OpenFolder | Btn::NewPaths)) {
            assert_eq!(kinds(&open).iter().find(|(b, _)| *b == btn).map(|(_, r)| *r), Some(rect), "{btn:?} keeps its place");
        }
        assert!(!options.enabled(Btn::AddRoms) && !options.enabled(Btn::AddFolder) && !options.enabled(Btn::Clear), "greyed, they act on the queue");
        assert!(options.enabled(Btn::FrontEnd) && options.enabled(Btn::Options) && options.enabled(Btn::Queue) && options.enabled(Btn::Library), "the others stay");
    }
}
