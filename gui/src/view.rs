//! The main window, conversion mode (Arthur's sheet 01 C): the header (wordmark, tagline, console and language fields), the
//! gold-tipped stripe, the toolbar, the left panel (Convert all, Convert, Pause, Stop, Retry, the indicator, the one
//! informative text, a tip, the video timing), the list over the log with the handle between them, and the status line.
//! `layout` places everything from the window's size and state; `paint` draws it; `hit` says what is under the pointer.
//! Nothing overflows: every text is elided or wrapped in the room it has, and the panel's foot gives way first.

use crate::app::Ui;
use crate::gfx::{tinted, Rect};
use crate::icons::Icon;
use crate::model::{Column, RowTexts, Tint, COLUMNS};
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};

pub const EDGE: f32 = 12.0;
const HEADER: f32 = 79.0;              // round(132 * 0.6), gui_drawing.HEADER_HEIGHT
const WORDMARK_CELL: f32 = 3.0;        // round(5 * 0.6)
const STRIPE: f32 = 2.0;
const BUTTON: f32 = 34.0;
const BAR_GAP: f32 = 8.0;              // between two buttons of the toolbar
const PANEL: f32 = 136.0;              // gui_panel.PANEL_MIN
const PANEL_GAP: f32 = 6.0;
const SMALL: f32 = 46.0;
const PANEL_BUTTONS: f32 = 146.0;      // three small buttons and their two gaps
const HANDLE: f32 = 9.0;
const GRIP: f32 = 36.0;
const LIST_MIN: f32 = 120.0;
const LOG_MIN: f32 = 60.0;
/// Let go of the handle with a log lower than this, it is folded away.
pub const LOG_FOLD: f32 = 30.0;
const TALL_AREA: f32 = 520.0;
const TIP_AREA: f32 = 560.0;
const HEADING: f32 = 26.0;
const ROW: f32 = 24.0;
const BAR: f32 = 12.0;
pub const DAILY_TIPS: usize = 20;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Btn {
    Switch,
    AddRoms,
    AddFolder,
    Clear,
    OpenFolder,
    NewPaths,
    FrontEnd,
    Multiplayer,
    Visible,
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
    ScanFolder,
    GamesStop,
    // the header's account corner
    Board,
    Sign,
    // the front-end's Full screen, left of Discord while it shows
    FullScreen,
}

impl Btn {
    /// The words of its hover hint: its name (None: the hint alone) and the hint.
    pub fn words(self, paused: bool) -> (Option<&'static str>, &'static str) {
        match self {
            Btn::Switch => (Some("compiled_games"), "tip_compiled_games"),
            Btn::AddRoms => (Some("add_roms"), "tip_add_roms"),
            Btn::AddFolder => (Some("add_folder"), "tip_add_folder"),
            Btn::Clear => (Some("clear"), "tip_clear"),
            Btn::OpenFolder => (Some("open_folder"), "tip_open_folder"),
            Btn::NewPaths => (None, "tip_recompile_new_paths"),
            Btn::FrontEnd => (Some("front_end"), "tip_front_end"),
            Btn::Multiplayer => (Some("mp_title"), "tip_multiplayer"),
            Btn::Visible => (Some("mp_visible"), "tip_visible"),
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
            Btn::ScanFolder => (Some("scan_folder"), "tip_scan_folder"),
            Btn::GamesStop => (Some("stop"), "tip_stop"),
            Btn::Board => (None, "tip_leaderboard"),
            Btn::Sign => (None, "tip_account"),
            Btn::FullScreen => (Some("front_end_fullscreen"), "tip_front_end_fullscreen"),
        }
    }

    fn icon(self, paused: bool) -> Option<Icon> {
        Some(match self {
            Btn::Switch => Icon::SwitchGames,
            Btn::AddRoms => Icon::AddRoms,
            Btn::AddFolder => Icon::AddRomFolder,
            Btn::Clear => Icon::Clear,
            Btn::OpenFolder => Icon::Folder,
            Btn::NewPaths => Icon::NewPaths,
            Btn::FrontEnd => Icon::FrontEnd,
            Btn::Multiplayer => Icon::Players,
            Btn::Visible => Icon::Visible,
            Btn::Report => Icon::Report,
            Btn::Credits => Icon::Info,
            Btn::Help => Icon::Help,
            Btn::Update => Icon::Download,
            Btn::Options => Icon::Options,
            Btn::Knowledge => Icon::BookIn,
            Btn::Discord => return None,
            Btn::ConvertAll => Icon::ConvertAll,
            Btn::Convert => Icon::ConvertOne,
            Btn::Pause if paused => Icon::Resume,
            Btn::Pause => Icon::Pause,
            Btn::Stop => Icon::Stop,
            Btn::Retry => Icon::RetryFailed,
            Btn::Play => Icon::Play,
            Btn::ScanGames => Icon::Refresh,
            Btn::ScanFolder => Icon::AddExeFolder,
            Btn::GamesStop => Icon::Stop,
            Btn::Board | Btn::Sign => return None,
            Btn::FullScreen => Icon::FullscreenEnter,
        })
    }

    fn look(self) -> Look {
        match self {
            Btn::Switch => Look::Switch,
            Btn::FrontEnd | Btn::Multiplayer => Look::Feature,
            Btn::Report => Look::Bare,
            Btn::ConvertAll => Look::Convert,
            _ => Look::Plain,
        }
    }

    /// The picture's design size.
    fn picture(self) -> f32 {
        match self {
            Btn::ConvertAll => 38.0,
            Btn::Convert => 30.0,
            Btn::Pause | Btn::Stop | Btn::Retry => 26.0,
            Btn::FrontEnd | Btn::Multiplayer => 26.0,
            Btn::Switch => 28.0,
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
    Heading(usize),
    Row(usize),
    TableEmpty,
    EmptyState,
    TableBar,
    Handle,
    Log,
    LogBar,
    TipArrow,
    Info,
    /// A widget of Options: its column (3: the ones that stay, the machines' list and Close) and its number there.
    Opt(usize, usize),
    /// The scrollbar of a column of Options.
    OptBar(usize),
    /// The free room of a column of Options.
    OptColumn(usize),
    // Compiled Games: the filters, the list, the card
    GConsole,
    GState,
    GFavorites,
    GSearch,
    GHeading(usize),
    GRow(usize),
    GEmpty,
    GBar,
    Card(crate::games::CardBtn),
    CardInfo,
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
    pub header: Rect,
    pub wordmark: (i32, i32, i32),
    pub wordmark_right: i32,
    pub tagline: (i32, i32),
    /// The console field and its « i », above Convert all; the language field, under the video timing (the left panel).
    pub system_field: Rect,
    pub system_info: Rect,
    pub language_field: Rect,
    pub divider: i32,
    pub corner: crate::account::Corner,
    /// The small logo of the front-end's bar, which has no header.
    pub logo: Rect,
    pub buttons: Vec<(Btn, Rect)>,
    pub panel: Rect,
    pub pill: Option<Rect>,
    pub info: Rect,
    pub info_lines: Vec<String>,
    pub info_elided: bool,
    pub tip: Option<Rect>,
    pub tip_lines: Vec<String>,
    pub tip_arrow: Rect,
    pub video_icon: Rect,
    pub video_field: Rect,
    pub table: Rect,
    pub heading: Rect,
    pub body: Rect,
    pub table_bar: Rect,
    pub columns: Vec<(Column, i32, i32)>,
    pub row: i32,
    pub rows_shown: usize,
    pub handle: Rect,
    pub split_room: (i32, i32),       // the split's top and height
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

pub fn system_display(ui: &Ui) -> String {
    ui.systems.get(&ui.system_mode).map(|system| system.label.clone()).unwrap_or_else(|| ui.strings.t("automatic"))
}

pub fn language_display(ui: &Ui) -> String {
    ui.languages.iter().find(|(code, _)| *code == ui.language).map(|(_, name)| name.clone()).unwrap_or_default()
}

/// The left panel's text: the status, then (a blank line between) the selected game's line.
pub fn info_text(ui: &Ui) -> String {
    let status = ui.status_text();
    let detail = ui.detail_text();
    match (status.trim().is_empty(), detail.trim().is_empty()) {
        (false, false) => format!("{}\n\n{}", status.trim(), detail.trim()),
        (false, true) => status.trim().to_string(),
        _ => detail.trim().to_string(),
    }
}

pub fn layout(ui: &Ui, text: &mut Text, s: Scale, size: (i32, i32)) -> Layout {
    let (width, height) = size;
    let edge = s.px(EDGE);
    let mut l = Layout { size, ..Layout::default() };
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
    l.corner = crate::account::layout(ui, text, s, l.header, l.divider, l.wordmark_right);
    // --- the toolbar
    // the front-end has no header (Arthur, 13 Dec 2026): a small logo and the four middle buttons are all its bar holds
    let bar_top = if ui.wall.open { s.px(8.0) } else { header_h + s.px(STRIPE) + s.px(16.0) };
    let button_h = s.px(BUTTON);
    let square = button_h;
    let mut x = edge;
    let place = |l: &mut Layout, btn: Btn, x: &mut i32, w: i32, gap: i32| {
        *x += gap;
        l.buttons.push((btn, Rect::new(*x, bar_top, w, button_h)));
        *x += w;
    };
    if ui.wall.open && ui.wall.fullscreen {
        l.wall = Some(crate::wall_draw::layout(ui, text, s, Rect::new(0, 0, width, height)));
        // the header is not drawn here, so nothing of it may answer: its corner (Leaderboard, Sign in, the portrait) lay under the bar's
        // right-hand buttons and took their clicks (Arthur, 9 Dec 2026)
        l.header = Rect::default();
        l.corner = crate::account::Corner::default();
        return l;
    }
    if ui.wall.open {
        l.header = Rect::default();
        l.corner = crate::account::Corner::default();
        // at the left edge, smaller than the buttons beside it
        let logo = s.px(24.0);
        l.logo = Rect::new(edge, bar_top + (button_h - logo) / 2, logo, logo);
    }
    // one gap between every button of a group (Arthur, 9 Dec 2026: the spacing was uneven, 12, 8 and 6)
    let gap = s.px(BAR_GAP);
    // the left group: the view's own buttons, the output folder and the new paths. Options open leaves them in place (greyed
    // where they do nothing there) and the front-end has none: the bar never changes shape under the pointer.
    if ui.wall.open {
        // the front-end: no queue's or collection's buttons, Full screen left of Discord
    } else if ui.games.open && !ui.options_open {
        // Compiled Games' own buttons: Play, Scan games, Add a games folder, and Stop while a line runs
        place(&mut l, Btn::Play, &mut x, s.px(40.0), 0);
        place(&mut l, Btn::ScanGames, &mut x, square, gap);
        place(&mut l, Btn::ScanFolder, &mut x, square, gap);
        if ui.converting {
            place(&mut l, Btn::GamesStop, &mut x, square, gap);
        }
    } else {
        place(&mut l, Btn::AddRoms, &mut x, s.px(40.0), 0);
        place(&mut l, Btn::AddFolder, &mut x, square, gap);
        place(&mut l, Btn::Clear, &mut x, square, gap);
    }
    if !ui.wall.open {
        place(&mut l, Btn::OpenFolder, &mut x, square, gap);
        place(&mut l, Btn::NewPaths, &mut x, square, gap);
    }
    let left_end = x;
    let mut right_x = width - edge;
    if !ui.wall.open {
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
    }
    // the middle: the queue / Compiled Games switch (moved here, Arthur 9 Dec 2026), Front-end, Multiplayer and Visible
    let feature = s.px(44.0);
    let centre_w = feature * 3 + gap * 3 + s.px(30.0);
    let mut centre_x = left_end + ((right_x - left_end) - centre_w) / 2;
    centre_x = centre_x.max(left_end + gap);
    place(&mut l, Btn::Switch, &mut centre_x, feature, 0);
    place(&mut l, Btn::FrontEnd, &mut centre_x, feature, gap);
    place(&mut l, Btn::Multiplayer, &mut centre_x, feature, gap);
    place(&mut l, Btn::Visible, &mut centre_x, s.px(30.0), gap);
    if ui.wall.open {
        let top = bar_top + button_h;
        l.wall = Some(crate::wall_draw::layout(ui, text, s, Rect::new(0, top, width, height - top)));
        return l;
    }
    // --- the status line
    let foot = small_style(s);
    let foot_h = text.line_height(foot).max(s.px(12.0));
    l.footer = Rect::new(edge, height - s.px(EDGE - 2.0) - foot_h, width - 2 * edge, foot_h);
    // --- the queue area
    let area_top = bar_top + button_h + s.px(10.0);
    let area_bottom = l.footer.y - s.px(4.0);
    let area_h = (area_bottom - area_top).max(s.px(100.0));
    if ui.options_open {
        l.options = Some(crate::options::build(ui, text, s, Rect::new(edge, area_top, width - 2 * edge, area_h)));
        return l;
    }
    if ui.games.open {
        l.games = Some(crate::games::layout(ui, text, s, Rect::new(edge, area_top, width - 2 * edge, area_h)));
        return l;
    }
    // Convert all and Convert as wide as their words need, the panel never narrower than PANEL (gui_panel.panel_faces_update)
    let small = s.px(SMALL);
    let words = ["start_all_word", "start_word"].map(|key| text.width(&ui.strings.t(key), ui_style(s)) + s.px(16.0));
    let big_w = words.into_iter().max().unwrap_or(0).max(s.px(PANEL) - s.px(PANEL_GAP) - small).min(width / 4);
    let panel_w = big_w + s.px(PANEL_GAP) + small;
    l.panel = Rect::new(edge, area_top, panel_w, area_h);
    // the console field (Automatic, or one console) with its « i »: under the buttons, above the hint (Arthur, 9 Dec 2026)
    let field_style = small_style(s);
    let field_h = text.line_height(field_style) + s.px(8.0);
    let info_w = s.px(18.0);
    let top = area_top;
    let block = s.px(PANEL_BUTTONS).min((area_h - field_h - s.px(8.0)) / 2);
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
    let mut y = top + block;
    let style = ui_style(s);
    let line = text.line_height(style);
    l.system_field = Rect::new(edge, y + s.px(8.0), panel_w - info_w - s.px(4.0), field_h);
    l.system_info = Rect::new(edge + panel_w - info_w, y + s.px(8.0), info_w, field_h);
    y += s.px(8.0) + field_h;
    if ui.pill_text().is_some() {
        let pill_h = line.max(s.px(14.0)) + s.px(8.0) + 2;
        l.pill = Some(Rect::new(edge, y + s.px(12.0), panel_w, pill_h));
        y += s.px(12.0) + pill_h;
    }
    // the video timing at the foot, then the tip above it when there is room, the text in what is left
    // and the language field under it, at the very foot of the panel (Arthur, 9 Dec 2026)
    let video_h = text.line_height(style) + s.px(8.0);
    let language_y = l.panel.bottom() - field_h;
    let video_y = language_y - s.px(4.0) - video_h;
    l.video_icon = Rect::new(edge, video_y, s.px(18.0), video_h);
    let video_x = edge + s.px(18.0) + s.px(6.0);
    l.video_field = Rect::new(video_x, video_y, (panel_w - (video_x - edge)).min(s.px(110.0)), video_h);
    l.language_field = Rect::new(edge, language_y, (video_x - edge) + l.video_field.w, field_h);
    let info = info_text(ui);
    let info_top = y + s.px(8.0);
    let mut lines = text.wrap(&info, panel_w - 2, style);
    let tip_text = ui.strings.t(&format!("daily_tip_{}", ui.tip + 1));
    let arrow = s.px(12.0);
    let pad = (s.px(8.0), s.px(6.0));
    let tip_lines = text.wrap(&tip_text, panel_w - 2 - 2 * pad.0 - s.px(6.0) - arrow, style);
    let tip_h = tip_lines.len() as i32 * line + 2 * pad.1 + 2;
    let text_h = lines.len() as i32 * line;
    let tip_top = video_y - s.px(8.0) - tip_h;
    if area_h >= s.px(TIP_AREA) && info_top + text_h + s.px(8.0) <= tip_top {
        l.tip = Some(Rect::new(edge, tip_top, panel_w, tip_h));
        let cell = l.tip.unwrap();
        l.tip_arrow = Rect::new(cell.right() - 1 - pad.0 - arrow, cell.bottom() - 1 - pad.1 - arrow, arrow, arrow);
        l.tip_lines = tip_lines;
    }
    let room = (l.tip.map_or(video_y, |tip| tip.y) - s.px(8.0) - info_top).max(line);
    let fits = (room / line.max(1)).max(1) as usize;
    if lines.len() > fits {
        lines.truncate(fits);
        // the « … » ends a sentence, never the empty line between the status and the detail
        while lines.len() > 1 && lines.last().is_some_and(|line| line.trim().is_empty()) {
            lines.pop();
        }
        let last = lines.pop().unwrap_or_default();
        let shortened = text.elide(&format!("{last} …"), panel_w - 2, style);
        lines.push(if shortened.ends_with(" …") || shortened.ends_with('…') { shortened } else { format!("{shortened} …") });
        l.info_elided = true;
    }
    l.info = Rect::new(edge, info_top, panel_w, lines.len() as i32 * line);
    l.info_lines = lines;
    // --- the list over the log
    let split_x = edge + panel_w + s.px(12.0);
    let split_w = (width - edge - split_x).max(s.px(200.0));
    let handle = s.px(HANDLE);
    let room = area_h - handle;
    let reference = room.max(s.px(TALL_AREA) - handle) as f32;
    let least = s.px(LIST_MIN);
    let most = area_h - handle - s.px(LOG_MIN);
    // the handle in hand goes down to the bottom edge; folded, it stays there
    let dragged = (reference * ui.log_share).round() as i32;
    let list_h = if ui.dragging_handle() {
        dragged.max(least).min((area_h - handle).max(least))
    } else if ui.log_hidden {
        (area_h - handle).max(least)
    } else {
        dragged.max(least).min(most.max(least))
    };
    l.split_room = (area_top, area_h);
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
    l.columns = columns(l.heading.w, s);
    if ui.queue.rows.is_empty() {
        l.empty = Some(l.body);
    }
    let log_inner = l.log.inset(1, 1);
    l.log_bar = Rect::new(log_inner.right() - bar, log_inner.y, bar, log_inner.h);
    l.log_text = Rect::new(log_inner.x + s.px(10.0), log_inner.y + s.px(9.0), log_inner.w - bar - s.px(20.0), log_inner.h - s.px(18.0));
    l.log_rows = (l.log_text.h / text.line_height(mono_style(s)).max(1)).max(1) as usize;
    l
}

fn columns(room: i32, s: Scale) -> Vec<(Column, i32, i32)> {
    let design: Vec<(f32, bool, f32)> = COLUMNS.iter().map(|column| (column.caption().1 as f32, column.caption().2, 60.0)).collect();
    COLUMNS.iter().zip(column_widths(&design, room, s)).map(|(&column, (at, w))| (column, at, w)).collect()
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
    if l.header.contains(x, y) {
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
    if l.video_field.contains(x, y) || l.video_icon.contains(x, y) {
        return Some(Target::VideoField);
    }
    if l.tip.is_some() && l.tip_arrow.inset(-4, -4).contains(x, y) {
        return Some(Target::TipArrow);
    }
    if l.info.contains(x, y) {
        return Some(Target::Info);
    }
    if l.heading.contains(x, y) {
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
        return Some(Target::Handle);
    }
    if l.log_bar.contains(x, y) {
        return Some(Target::LogBar);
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
    if let (true, Some(wall)) = (ui.wall.fullscreen, &l.wall) {
        crate::wall_draw::paint(ui, wall, p);
        paint_overlays(ui, l, p);
        return;
    }
    if let (true, Some(wall)) = (ui.ready, &l.wall) {
        if let Some(logo) = &ui.logo {
            p.c.image(&crate::png::resize(logo, l.logo.w as usize, l.logo.h as usize), l.logo.x, l.logo.y);
        }
        for (btn, rect) in l.buttons.clone() {
            paint_button(ui, p, btn, rect);
        }
        crate::wall_draw::paint(ui, wall, p);
        paint_overlays(ui, l, p);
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
    if let Some(placed) = &l.options {
        crate::options::paint(ui, placed, p);
    } else if let Some(games) = &l.games {
        crate::games::paint(ui, games, p);
    } else {
        paint_panel(ui, l, p);
        paint_table(ui, l, p);
        paint_handle(ui, l, p);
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
    let phase = (ui.clock.elapsed().as_secs_f32() % crate::looks::SPARKLE_PERIOD) / crate::looks::SPARKLE_PERIOD;
    if let Some(board) = &mut ui.board {
        board.paint(p, &ui.strings, &ui.language, size, phase);
    }
    if let Some(mut memory) = ui.memory.take() {
        memory.paint(p, ui, size);
        ui.memory = Some(memory);
    }
    if ui.mp.open {
        crate::mp_draw::paint(ui, p, size);
    }
    // Help, the credits and the other panels, the last opened on top
    if let Some(stage) = crate::app::App::paint_panels(ui, p, size) {
        ui.extras_stage = Some(stage);
    }
    if let Some(overlay) = &mut ui.overlay {
        use crate::overlay::Overlay;
        match overlay {
            Overlay::Menu(menu) => menu.paint(p, size),
            Overlay::Dropdown(list) => list.paint(p, size),
            Overlay::Dialog(dialog) => dialog.paint(p, size),
            Overlay::Picker(picker) => picker.paint(p, size),
            Overlay::Sheet(sheet) => sheet.paint(p, size),
            Overlay::Prompt(card) => card.paint(p, size),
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
    for (column, row, hyphen) in crate::theme::wordmark().0 {
        p.c.fill(Rect::new(x + column * cell, y + row * cell, cell, cell), if hyphen { gold } else { ink });
    }
    if !ui.ready {
        return;
    }
    let tag = small_style(p.s);
    let corner = &l.corner;
    let room = (corner.left() - l.tagline.0 - p.px(16.0)).max(0);
    let tagline = p.text.elide(&ui.strings.t("brand_tagline"), room, tag);
    p.text.draw(p.c, &tagline, l.tagline.0, l.tagline.1, tag, ink);
    let phase = (ui.clock.elapsed().as_secs_f32() % crate::looks::SPARKLE_PERIOD) / crate::looks::SPARKLE_PERIOD;
    crate::account::paint(ui, &l.corner, shades, phase, p);
}

fn paint_button(ui: &Ui, p: &mut Paint, btn: Btn, rect: Rect) {
    paint_button_face(ui, p, btn, rect);
    if btn == Btn::Multiplayer && ui.visible && ui.nearby_count > 0 {
        paint_count_badge(p, rect, ui.nearby_count.min(99));
    }
}

/// A small gold count in a button's top right corner, inside its rounding.
fn paint_count_badge(p: &mut Paint, rect: Rect, count: usize) {
    let pal = p.pal;
    let style = p.bold(7.0);
    let text = count.to_string();
    let line = p.text.line_height(style);
    let w = (p.text.width(&text, style) + p.px(7.0)).max(line);
    let badge = Rect::new(rect.right() - w - p.px(2.0), rect.y + p.px(2.0), w, line);
    p.c.round_rect(badge, line / 2, pal.gold);
    p.text_centred(badge, &text, style, pal.gold_text);
}

fn paint_button_face(ui: &Ui, p: &mut Paint, btn: Btn, rect: Rect) {
    let pal = p.pal;
    let enabled = ui.enabled(btn);
    let target = Target::Button(btn);
    let held = ui.pressed == Some(target) && ui.hover == Some(target) || btn == Btn::Options && ui.options_open
        || btn == Btn::FrontEnd && ui.wall.open || btn == Btn::Visible && ui.visible || btn == Btn::Multiplayer && ui.mp.open;
    let state = State { hover: ui.hover == Some(target), pressed: held, disabled: !enabled };
    p.button_face(rect, btn.look(), state);
    let accent = matches!(btn, Btn::FrontEnd | Btn::Multiplayer | Btn::Help | Btn::ConvertAll | Btn::Switch | Btn::FullScreen);
    let badge = (btn == Btn::NewPaths || btn == Btn::Update && ui.extras.news()) && enabled;
    let colour = if !enabled {
        pal.disabled
    } else if btn == Btn::Report {
        if state.hover { pal.text } else { pal.muted }
    } else if accent || btn == Btn::Visible && ui.visible {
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
    let Some(mut icon) = btn.icon(ui.paused) else { return };
    if btn == Btn::FullScreen && ui.wall.fullscreen {
        icon = Icon::FullscreenExit;
    }
    // the switch shows where a click leads: a cartridge back to the queue from Compiled Games
    let icon = if btn == Btn::Switch && ui.games.open && !ui.options_open { Icon::SwitchQueue } else { icon };
    let (cx, cy) = rect.centre();
    if worded {
        let word = ui.strings.t(if btn == Btn::ConvertAll { "start_all_word" } else { "start_word" });
        let style = p.ui(9.0);
        let line = p.text.line_height(style);
        let size = size.min(rect.h - line - p.px(10.0)).max(p.px(12.0));
        let picture_h = (size as f64 * icon.design().1 / icon.design().0).round() as i32;
        let top = rect.y + (rect.h - picture_h - p.px(4.0) - line) / 2;
        p.hero_icon(icon, colour, size, (cx, top + picture_h / 2));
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
        p.c.fill(rect, pal.subtle_border);
        p.c.fill(rect.inset(1, 1), pal.button);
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
    let mut y = l.info.y;
    for text in &l.info_lines {
        p.text.draw(p.c, text, l.info.x, y, style, pal.text);
        y += line;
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
    p.dropdown_field(l.system_field, &system_display(ui), small_style(p.s), state, pal.field);
    let lit = ui.hover == Some(Target::SystemInfo);
    let (mx, my) = l.system_info.centre();
    let mark = p.px(16.0);
    p.note_mark(Rect::new(mx - mark / 2, my - mark / 2, mark, mark), lit);
    // the video timing
    let video = ui.video_choice();
    p.icon(Icon::Screen, pal.muted, p.px(18.0), false, l.video_icon.centre());
    let state = State { hover: ui.hover == Some(Target::VideoField), disabled: video.is_none(), ..State::default() };
    let shown = video.map(|(entries, chosen)| entries[chosen].clone()).unwrap_or_else(|| ui.strings.t("auto"));
    p.dropdown_field(l.video_field, &shown, style, state, pal.field);
    // the language, under it
    let state = State { hover: ui.hover == Some(Target::LanguageField), ..State::default() };
    p.dropdown_field(l.language_field, &language_display(ui), small_style(p.s), state, pal.field);
}

fn paint_table(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    let style = p.ui(9.0);
    p.c.fill(l.table, pal.border);
    p.c.fill(l.table.inset(1, 1), pal.field);
    // the captions
    let captions: Vec<(String, i32, i32)> = l.columns.iter()
        .map(|&(column, at, w)| (column.caption().0.map(|key| ui.strings.t(key)).unwrap_or_else(|| "ROM".to_string()), at, w)).collect();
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
                let mut value = texts.column(row, column, rows);
                // a console's name too long for its column: its short one, the menus' own, rather than a cut one
                if column == Column::System && paint.text.width(&value, style) > w - 2 * pad {
                    if let Some(system) = texts.systems.get(&row.system) {
                        value = system.label.clone();
                    }
                }
                paint.text_left(Rect::new(rect.x + at + pad, rect.y, w - 2 * pad, rect.h), &value, style, ink);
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
        p.text_centred(Rect::new(area.x + p.px(8.0), y, area.w - p.px(16.0), hint_h), &ui.strings.t("empty_hint"), hint, pal.muted);
    }
}

/// A list's caption row: each caption in its column, the hovered one lit, the sorted one with its arrow.
pub fn paint_heading(p: &mut Paint, heading: Rect, bar: Rect, captions: &[(String, i32, i32)], hovered: Option<usize>,
                     sorted: Option<(usize, bool)>) {
    let pal = p.pal;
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

fn paint_handle(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    let lit = ui.hover == Some(Target::Handle) || ui.dragging_handle();
    let half = p.px(GRIP) / 2;
    let (cx, cy) = l.handle.centre();
    let thick = (p.px(3.0)).max(2) as f32;
    p.c.line(((cx - half) as f32, cy as f32), ((cx + half) as f32, cy as f32), thick, if lit { pal.text } else { pal.muted });
}

fn paint_log(ui: &Ui, l: &Layout, p: &mut Paint) {
    let pal = p.pal;
    if l.log.h < p.px(14.0) {
        return; // folded away
    }
    p.c.fill(l.log, pal.border);
    p.c.fill(l.log.inset(1, 1), pal.field);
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
    // while discoveries (or a count) travel, the green dot becomes a small turning gold circle and the line says so
    let sending = ui.player.sending.last().cloned();
    if sending.is_some() {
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
    right -= p.text_right(right, y, quarter, &ui.strings.t("tagline"), style, pal.muted) + p.px(12.0);
    let left = f.x + dot + p.px(6.0);
    // the ROM count is the queue's: Compiled Games and Options show none
    let count = if ui.games.open || ui.options_open { String::new() } else { ui.count_text() };
    let count_w = p.text.width(&count, style);
    let footer_room = ((right - left) / 2 - count_w / 2 - p.px(12.0)).max(0);
    let words = match (&ui.player.progress, sending) {
        (Some(progress), _) => progress.clone(),
        (None, Some(key)) => ui.strings.t(key.as_str()),
        (None, None) => ui.strings.t("footer"),
    };
    let footer = p.text.elide(&words, footer_room, style);
    let footer_w = p.text.draw(p.c, &footer, left, y, style, pal.muted);
    // the count in the middle of the room the two texts leave
    let x = left + footer_w + ((right - left - footer_w) - count_w) / 2;
    if x > left + footer_w + p.px(8.0) {
        p.text.draw(p.c, &count, x, y, style, pal.muted);
    }
}

fn paint_tooltip(p: &mut Paint, text: &str, at: (i32, i32), size: (i32, i32)) {
    let pal = p.pal;
    let style = p.ui(9.0);
    let (pad_x, pad_y) = (p.px(14.0), p.px(10.0));
    let room = p.px(420.0).min(size.0 - 2 * pad_x - p.px(8.0));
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
    p.c.fill(rect, pal.gold);
    p.c.fill(rect.inset(1, 1), pal.field);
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

    fn rect_of(l: &Layout, btn: Btn) -> crate::gfx::Rect {
        l.buttons.iter().find(|(b, _)| *b == btn).map(|(_, rect)| *rect).unwrap_or_else(|| panic!("{btn:?} is not in the bar"))
    }

    /// The gaps between neighbours of `group` (left to right), in pixels.
    fn gaps(l: &Layout, group: &[Btn]) -> Vec<i32> {
        group.windows(2).map(|pair| rect_of(l, pair[1]).x - rect_of(l, pair[0]).right()).collect()
    }

    #[test]
    fn a_group_of_the_toolbar_has_one_gap_between_its_buttons_at_every_scale() {
        // Arthur, 9 Dec 2026: the spacing was uneven (12, 8, 6 on the left). One gap everywhere.
        let mut text = text();
        for scale in [1.0, 1.25, 1.5, 2.0] {
            let s = Scale(scale);
            let l = layout(&ui(), &mut text, s, (1100, 800));
            let gap = s.px(BAR_GAP);
            for group in [&[Btn::AddRoms, Btn::AddFolder, Btn::Clear, Btn::OpenFolder, Btn::NewPaths][..],
                          &[Btn::Switch, Btn::FrontEnd, Btn::Multiplayer, Btn::Visible][..],
                          &[Btn::Discord, Btn::Knowledge, Btn::Options, Btn::Update, Btn::Help][..]] {
                assert!(gaps(&l, group).iter().all(|&g| g == gap), "{group:?} at {scale}: {:?} instead of {gap}", gaps(&l, group));
            }
        }
    }

    #[test]
    fn the_switch_stands_in_the_middle_left_of_the_front_end_in_every_view() {
        let mut text = text();
        let s = Scale(1.0);
        let l = layout(&ui(), &mut text, s, (1100, 800));
        let (switch, front_end) = (rect_of(&l, Btn::Switch), rect_of(&l, Btn::FrontEnd));
        assert_eq!(front_end.x - switch.right(), s.px(BAR_GAP));
        assert!(switch.x > rect_of(&l, Btn::NewPaths).right() && switch.right() < rect_of(&l, Btn::Help).x, "between the groups");
        // Compiled Games keeps it there, its own buttons at the left
        let mut games = ui();
        games.games.open = true;
        let l = layout(&games, &mut text, s, (1100, 800));
        assert_eq!(rect_of(&l, Btn::Switch), switch);
        assert!(rect_of(&l, Btn::Play).x < switch.x);
    }

    #[test]
    fn the_console_field_stands_under_the_buttons_above_the_hint_and_the_language_under_the_video_timing() {
        let mut text = text();
        let l = layout(&ui(), &mut text, Scale(1.0), (1100, 800));
        let convert = rect_of(&l, Btn::Convert);
        assert!(l.system_field.y >= convert.bottom() && l.system_field.x == convert.x, "the console field is under the buttons");
        assert!(l.system_field.bottom() <= l.info.y, "and above the hint");
        assert!(l.system_info.x >= l.system_field.right() && l.system_info.right() <= l.panel.right(), "its « i » is beside it, in the panel");
        assert!(l.video_field.bottom() <= l.language_field.y, "the language is under the video timing");
        assert!(l.language_field.bottom() <= l.panel.bottom(), "and at the foot of the panel");
        // the header holds none of them any more: the account's corner reaches the right edge
        assert!(l.system_field.y > l.header.bottom() && l.language_field.y > l.header.bottom());
        assert!(l.corner.board.right() >= 1100 - EDGE as i32 - 2, "{:?}", l.corner.board);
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
    fn the_account_corner_is_one_group_the_name_large_against_the_portrait_and_the_small_values_left_of_it() {
        // Arthur, 13 Dec 2026: the portrait with air around it, the name the first thing read, the values small at its left
        let mut text = text();
        for (long, framed, scale, size) in [(false, false, 1.0, (1100, 800)), (true, true, 1.0, (1060, 530)), (true, false, 2.0, (2120, 1060)),
                                            (false, true, 2.0, (2200, 1600))] {
            let mut u = signed_corner(long);
            if framed {
                let frame = crate::gfx::Image { width: 2, height: 2, pixels: vec![0xffff_ffff; 4] };
                u.player.frame = Some((frame, crate::looks::Hold { hole: 0.65, fit: None }));
            }
            let l = layout(&u, &mut text, Scale(scale), size);
            let corner = &l.corner;
            let title = corner.title.as_ref().expect("a title").1;
            assert_eq!(corner.numbers.len(), 4, "points, rank, coins and what waits at {size:?}");
            let side = if framed { crate::looks::frame_side(0.65, corner.portrait.w).unwrap() } else { corner.portrait.w };
            assert!(side * 10 >= l.header.h * 6 && side * 10 <= l.header.h * 8, "the portrait has air around it: {side} of {}", l.header.h);
            assert!(corner.name.right() == title.right(), "the name and the title end together");
            let badge = corner.badge.expect("a badge");
            let gap = corner.name.x - badge.right();
            assert!(gap >= (6.0 * scale) as i32 && gap <= (8.0 * scale) as i32 && badge.centre().1 == corner.name.centre().1, "the badge against the name: {gap}");
            assert!(corner.pin.expect("a pin").right() < title.x, "the pin keeps the title's line");
            assert!(title.y >= corner.name.bottom() && corner.notes.iter().all(|(_, rect)| rect.y >= title.bottom()), "no line over another");
            let cells: Vec<(crate::gfx::Rect, crate::gfx::Rect)> = corner.numbers.iter().map(|(_, _, value, word)| (*value, *word)).collect();
            assert!(cells[0].0.y == cells[1].0.y && cells[2].0.y == cells[3].0.y && cells[2].0.y >= cells[0].0.bottom(), "two by two");
            assert!(cells[0].0.x == cells[2].0.x && cells[0].1.x == cells[2].1.x && cells[1].1.x == cells[3].1.x && cells[0].1.right() < cells[1].0.x, "in aligned columns");
            let lines = corner.notes.iter().map(|(_, rect)| *rect).chain([corner.name, title]).collect::<Vec<_>>();
            let first = corner.numbers[0].2.x;
            assert!(lines.iter().chain([&badge]).all(|rect| rect.x > cells[1].1.right()), "and left of the name");
            assert!(first >= l.wordmark_right, "nothing over the wordmark at {size:?}");
            let ring = (side - corner.portrait.w) / 2;
            assert!(lines.iter().all(|rect| rect.right() <= corner.portrait.x - ring && rect.bottom() <= l.header.bottom() && rect.y >= l.header.y));
            assert!(corner.portrait.right() + ring <= corner.board.x, "the frame stays off the buttons");
            let mut bare = signed_corner(long);
            bare.player.looks.badges.clear();
            bare.player.frame = u.player.frame.take();
            let without = layout(&bare, &mut text, Scale(scale), size).corner;
            u.player.frame = bare.player.frame.take();
            assert!(without.badge.is_none() && without.name.right() == corner.name.right(), "without a badge the name keeps its place");
            assert_eq!(hit(&u, &l, corner.numbers[0].2.centre().0, corner.numbers[0].2.centre().1), Some(Target::PlayerLines));
        }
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
        assert!(last_button <= l.video_field.y, "the buttons end above the video timing: {last_button} / {:?}", l.video_field);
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
        for (btn, rect) in kinds(&queue).into_iter().filter(|(btn, _)| matches!(btn, Btn::AddRoms | Btn::AddFolder | Btn::Clear | Btn::OpenFolder | Btn::NewPaths | Btn::Switch | Btn::FrontEnd)) {
            assert_eq!(kinds(&open).iter().find(|(b, _)| *b == btn).map(|(_, r)| *r), Some(rect), "{btn:?} keeps its place");
        }
        assert!(!options.enabled(Btn::AddRoms) && !options.enabled(Btn::AddFolder) && !options.enabled(Btn::Clear), "greyed, they act on the queue");
        assert!(options.enabled(Btn::FrontEnd) && options.enabled(Btn::Options) && options.enabled(Btn::Switch), "the others stay");
    }
}
