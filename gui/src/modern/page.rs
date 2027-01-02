//! What stands beside the bar: the page in its rounded card, its head (the bar's own button, the page's name and count, its buttons), and for
//! Convert the three lists, the queue, what is downloaded, and the log. The other pages take the room under the head.

use super::kit::{button_width, hair, plain, strong, Kind, Said, BODY, SMALL};
use super::pictures::Thin;
use super::side::state_of;
use super::Placed;
use crate::app::Ui;
use crate::gfx::Rect;
use crate::model::{Column, RowTexts, Tint};
use crate::paint::{Paint, Scale, State};
use crate::phone::Stage;
use crate::text::Text;
use crate::view::{Btn, Layout, Target};

const HEAD: f32 = 60.0;
/// The sizes of the page's name, the largest that fits.
const NAMES: [f32; 4] = [19.0, 17.0, 15.0, 14.0];
const TOOL: f32 = 34.0;
const FIELD: f32 = 34.0;
const ROW: f32 = 38.0;
const HEADING: f32 = 36.0;
const STRIP: f32 = 40.0;
const LOG_HEAD: f32 = 34.0;
/// The cells' margins, and the picture before a conversion's words.
pub const CELL: f32 = 10.0;
const BAR: f32 = 12.0;
const LIST_LEAST: f32 = 110.0;
const TALL_AREA: f32 = 520.0;

/// The page's buttons, from the left; None: a line between two groups.
fn tools(ui: &Ui) -> Vec<Option<Btn>> {
    let folders = [None, Some(Btn::RomFolders), Some(Btn::OpenFolder), Some(Btn::NewPaths)];
    if ui.options_open {
        return vec![Some(Btn::RomFolders), Some(Btn::OpenFolder)];
    }
    let mut tools = if ui.games.open { [Some(Btn::ScanGames), ui.beside_scan(), Some(Btn::ScanFolder)].into_iter().flatten().map(Some).collect() } else { vec![Some(Btn::AddRoms), Some(Btn::AddFolder)] };
    tools.extend(folders);
    // the front-end is the other view of the games made
    tools.extend([None, Some(if ui.games.open { Btn::FrontEnd } else { Btn::Clear })]);
    tools
}

/// The buttons in the middle of the empty list, the first one filled.
const MIDDLE: [Btn; 3] = [Btn::RomFolders, Btn::AddRoms, Btn::AddFolder];

/// Their words there: the ROM folders say what they are to the player.
fn said_there(btn: Btn) -> &'static str {
    if btn == Btn::RomFolders { "my_roms_word" } else { face(btn).1 }
}

fn face(btn: Btn) -> (Thin, &'static str) {
    match btn {
        Btn::AddRoms => (Thin::AddRom, "add_roms_word"),
        Btn::AddFolder => (Thin::AddFolder, "add_folder_word"),
        Btn::ScanGames => (Thin::Scan, "scan_games"),
        Btn::ScanAll => (Thin::Scan, "scan_all_short"),
        Btn::ScanStop => (Thin::Stop, "stop"),
        Btn::ScanFolder => (Thin::AddFolder, "scan_folder_word"),
        Btn::RomFolders => (Thin::RomFolder, "roms_title"),
        Btn::OpenFolder => (Thin::Folder, "output"),
        Btn::NewPaths => (Thin::Paths, "new_paths_word"),
        Btn::FrontEnd => (Thin::FrontEnd, "front_end"),
        _ => (Thin::Clear, "clear"),
    }
}

/// The same in a word, for a line too short for all of them whole; none: no shorter way to say it. Its hint starts with the whole name.
fn short(btn: Btn) -> Option<&'static str> {
    Some(match btn {
        Btn::ScanGames => "scan_short",
        Btn::AddFolder | Btn::ScanFolder => "folder_short",
        Btn::RomFolders => "roms_short",
        Btn::OpenFolder => "games_short",
        Btn::NewPaths => "paths_short",
        Btn::Clear => "clear_short",
        _ => return None,
    })
}

/// What a button says: the scan's names the machine picked beside the list.
fn said(ui: &Ui, btn: Btn, key: &str) -> String {
    if btn == Btn::ScanGames && ui.games.scan.as_ref().is_some_and(|scan| scan.on) { ui.scan_state() } else if btn == Btn::ScanGames && key == "scan_games" { ui.scan_name() } else { ui.strings.t(key).trim_end_matches('…').to_string() }
}

/// How many games wait for paths found since they were made: the count on its button.
fn waiting_paths(ui: &Ui) -> Option<String> {
    let many = ui.games.new_paths(&ui.target).len();
    (many > 0).then(|| many.to_string())
}

/// The page's name.
pub(super) fn title(ui: &Ui) -> &'static str {
    if ui.options_open { "options" } else if ui.multi_shown() { "mp_title" } else if ui.games.open { "compiled_games" } else { "start_word" }
}

pub fn layout(ui: &Ui, text: &mut Text, s: Scale, l: &mut Layout, m: &mut Placed) {
    let page = m.page;
    m.head = Rect::new(page.x + hair(s), page.y + hair(s), page.w - 2 * hair(s), s.px(HEAD));
    let middle = m.head.y + m.head.h / 2;
    // (upright, the bar is folded whatever the player asks: no button for it, its room is the name's)
    let mut from = m.head.x + s.px(14.0);
    if !l.narrow {
        let fold = s.px(32.0);
        l.buttons.push((Btn::Fold, Rect::new(from, middle - fold / 2, fold, fold)));
        from += fold + s.px(10.0);
    }
    // --- the page's buttons from the right: the last ones lose their words first (the front-end's after them all), then the name gives way
    let name = ui.strings.t(title(ui));
    let count_font = plain(s, BODY);
    m.name_px = NAMES[0];
    let name_w = text.width(&name, strong(s, m.name_px));
    let count_w = text.width(&count(ui), count_font);
    let right = m.head.right() - s.px(16.0);
    let tools = tools(ui);
    let (mut gap, apart, side) = (s.px(8.0), s.px(5.0), s.px(TOOL));
    // whole words with fair margins, else closer; then, from the last one, short words, then the pictures alone (their hint says the name)
    let switch = |ui: &Ui| (ui.strings.t("view_list"), ui.strings.t("front_end"));
    let wide = |text: &mut Text, btn: Btn, key: &str, tight: bool| {
        if btn == Btn::FrontEnd && !l.narrow {
            // the way to the front-end is the other half of a switch whose first half is this list (the front-end has the same); a window held
            // upright has room for its picture alone
            let (list, wall) = switch(ui);
            return super::kit::view_switch_width(text, s, (&list, &wall));
        }
        let count = if btn == Btn::NewPaths { waiting_paths(ui) } else { None };
        if btn == Btn::ScanAll {
            return (text.width(&said(ui, btn, key), plain(s, BODY)) + 2 * s.px(9.0)).max(side);           // its word alone
        }
        // (the button keeps its width while its state changes)
        let words = if btn == Btn::ScanGames && ui.games.scan.as_ref().is_some_and(|scan| scan.on) { format!("{} 100 %", ui.tr("scan_word")) } else { said(ui, btn, key) };
        button_width(text, s, &words, count.as_deref(), tight)
    };
    // (more room before the switch than between two tools: it is not one of them)
    let before_switch = |index: usize, tight: bool| if !tight && !l.narrow && tools.get(index + 1) == Some(&Some(Btn::FrontEnd)) { apart + s.px(10.0) } else { apart };
    let whole = |text: &mut Text, tight: bool| -> Vec<i32> { tools.iter().enumerate().map(|(index, tool)| tool.map_or(before_switch(index, tight), |btn| wide(text, btn, face(btn).1, tight))).collect() };
    let mut widths = whole(text, false);
    let room = right - from - name_w - s.px(10.0) - if count_w > 0 { count_w + s.px(10.0) } else { 0 };
    let sum = |widths: &[i32], gap: i32| widths.iter().sum::<i32>() + gap * (widths.len() as i32 - 1).max(0);
    let kept = tools.iter().position(|tool| *tool == Some(Btn::FrontEnd));
    let order: Vec<usize> = (0..tools.len()).rev().filter(|index| Some(*index) != kept).chain(kept).collect();
    if sum(&widths, gap) > room {
        (widths, gap) = (whole(text, true), s.px(6.0));
        for &index in &order {
            if sum(&widths, gap) <= room {
                break;
            }
            if let Some((btn, key)) = tools[index].and_then(|btn| Some((btn, short(btn)?))) {
                let less = wide(text, btn, key, true);
                if less < widths[index] {
                    widths[index] = less;
                    m.shortened.push(btn);
                }
            }
        }
        // « List | Front-end » keeps its words as long as the buttons have theirs, short ones included (it is the way to the front-end, and Arthur calls
        // it by those two words); then its two pictures say it, before any button loses its own
        if let Some(index) = kept.filter(|_| !l.narrow && sum(&widths, gap) > room) {
            widths[index] = super::kit::view_switch_width(text, s, ("", ""));
        }
        for &index in &order {
            if sum(&widths, gap) <= room {
                break;
            }
            if tools[index] == Some(Btn::FrontEnd) && !l.narrow {
                widths[index] = super::kit::view_switch_width(text, s, ("", ""));
            } else if tools[index].is_some_and(|btn| btn != Btn::ScanAll) {
                widths[index] = side;
            }
        }
    }
    // upright, the pictures alone leave little to the name: they stand closer, then it is written smaller
    let named = |gap: i32| right - sum(&widths, gap) - s.px(10.0) - from;
    if named(gap) < name_w {
        gap = s.px(4.0);
        m.name_px = NAMES.into_iter().find(|px| text.width(&name, strong(s, *px)) <= named(gap)).unwrap_or(NAMES[NAMES.len() - 1]);
    }
    let mut x = right - sum(&widths, gap);
    m.title = Rect::new(from, m.head.y, (x - s.px(10.0) - from).max(0), m.head.h);
    for (tool, w) in tools.iter().zip(&widths) {
        match tool {
            Some(Btn::FrontEnd) if !l.narrow => {
                let high = s.px(super::kit::SWITCH);
                let whole = Rect::new(x, middle - high / 2, *w, high);
                let (list, wall) = switch(ui);
                l.buttons.push((Btn::FrontEnd, super::kit::view_switch_halves(text, s, whole, (&list, &wall)).1));
                m.switch = Some(whole);
            }
            Some(btn) => {
                l.buttons.push((*btn, Rect::new(x, middle - side / 2, *w, side)));
            }
            None => m.splits.push(Rect::new(x + w / 2, middle - s.px(11.0), hair(s), s.px(22.0))),
        }
        x += w + gap;
    }
    // --- under it
    let left = page.x + s.px(if l.narrow { 12.0 } else { 23.0 });
    let mut area = Rect::new(left, m.head.bottom() + s.px(12.0), page.right() - s.px(if l.narrow { 12.0 } else { 17.0 }) - left, 0);
    area.h = (page.bottom() - s.px(15.0) - area.y).max(s.px(100.0));
    let line = |x: i32, y: i32, w: i32| Rect::new(x + s.px(14.0), y + s.px(10.0) + hair(s), w - s.px(24.0), s.px(STRIP) - 2 * hair(s));
    if ui.options_open || ui.games.open {
        // what is downloaded or made for the phone keeps its line at the foot of these pages
        if ui.strip.shown().is_some() {
            area.h -= s.px(STRIP) + s.px(10.0);
            l.strip = Some(line(area.x, area.bottom(), area.w));
        }
    }
    if ui.options_open {
        l.options = Some(crate::options_page::build(ui, text, s, area));
        return;
    }
    if ui.games.open {
        l.games = Some(crate::games::layout(ui, text, s, area, l.narrow, !m.machines.lines.is_empty()));
        return;
    }
    fields(ui, text, s, l, area);
    let area = Rect::new(area.x, area.y + s.px(FIELD) + s.px(12.0), area.w, area.h - s.px(FIELD) - s.px(12.0));
    // --- the queue over the log, a line for what is downloaded between them
    let strip_h = if ui.strip.shown().is_some() { s.px(STRIP) + s.px(10.0) } else { 0 };
    let handle = s.px(crate::grip::ROW).max(s.px(14.0));
    let room = area.h - handle - strip_h;
    let reference = room.max(s.px(TALL_AREA) - handle) as f32;
    let least = s.px(LIST_LEAST);
    l.log_most = room - least;
    let mut shared = (reference * ui.log_share).round() as i32;
    if ui.log_share == crate::grip::LOG_USUAL {
        // the log at its usual size is lower here: about a fifth of a high window (the mock-up's 188 of 950)
        shared = shared.max(room - s.px(188.0)).min(room - s.px(LOG_HEAD) - 5 * text.line_height(crate::view::mono_style(s)));
    }
    // pulled down as far as it goes, the log keeps its title and two whole lines
    let log_least = s.px(LOG_HEAD) + s.px(16.0) + 2 * hair(s) + 2 * text.line_height(crate::view::mono_style(s));
    let list_h = if ui.log_hidden { room.max(least) } else { shared.max(least).min((room - log_least).max(least)) };
    (l.split_room, l.split_reference) = (room, reference as i32);
    l.table = Rect::new(area.x, area.y, area.w, list_h);
    if strip_h > 0 {
        l.strip = Some(line(area.x, l.table.bottom(), area.w));
    }
    l.handle = Rect::new(area.x, l.table.bottom() + strip_h, area.w, handle);
    l.log = Rect::new(area.x, l.handle.bottom(), area.w, (area.bottom() - l.handle.bottom()).max(1));
    let bar = s.px(BAR);
    let inner = l.table.inset(hair(s), hair(s));
    l.heading = Rect::new(inner.x, inner.y, inner.w - bar, s.px(HEADING));
    l.body = Rect::new(inner.x, inner.y + l.heading.h, inner.w - bar, inner.h - l.heading.h);
    l.table_bar = Rect::new(inner.right() - bar, l.body.y, bar, l.body.h);
    l.row = s.px(ROW);
    l.rows_shown = (l.body.h / l.row.max(1)).max(1) as usize;
    if ui.queue.rows.len() <= l.rows_shown {
        // no scrollbar: the rows go to the card's edge, and answer there
        (l.body.w, l.table_bar) = (inner.w, Rect::new(inner.right(), l.body.y, 0, l.body.h));
    }
    l.columns = columns(ui, text, l.heading.w, s).fitting(l.heading.w, s);
    if ui.queue.rows.is_empty() {
        l.empty = Some(inner);
        // what a first visit needs, in the middle of the list: the player's own collection first (Arthur, 31 December 2026: the most used, the
        // handiest), then the head's two buttons again; a list too narrow keeps the first ones
        let block = blank(text, s, inner);
        let words = MIDDLE.map(|btn| (btn, button_width(text, s, &ui.strings.t(said_there(btn)), None, false)));
        let wide = |many: usize| words[..many].iter().map(|(_, w)| w + s.px(8.0)).sum::<i32>() - s.px(8.0);
        if let Some(many) = (1..=words.len()).rev().find(|many| wide(*many) < inner.w - 2 * s.px(20.0)) {
            let mut x = inner.x + (inner.w - wide(many)) / 2;
            for &(btn, w) in &words[..many] {
                l.buttons.push((btn, Rect::new(x, block.buttons, w, s.px(36.0))));
                x += w + s.px(8.0);
            }
        }
    }
    let log = l.log.inset(hair(s), hair(s));
    m.log_head = Rect::new(log.x, log.y, log.w, s.px(LOG_HEAD).min(log.h));
    if log.h > s.px(LOG_HEAD) {
        let copy = button_width(text, s, &ui.strings.t("log_copy"), None, false) - s.px(8.0);
        l.buttons.push((Btn::LogCopy, Rect::new(log.right() - s.px(6.0) - copy, log.y + s.px(4.0), copy, s.px(26.0))));
    }
    let under = Rect::new(log.x, m.log_head.bottom(), log.w, log.bottom() - m.log_head.bottom());
    // (it ends before the card's round corner)
    l.log_bar = Rect::new(under.right() - bar - s.px(2.0), under.y + s.px(4.0), bar, (under.h - s.px(16.0)).max(0));
    l.log_text = Rect::new(under.x + s.px(14.0), under.y + s.px(8.0), under.w - bar - s.px(20.0), (under.h - s.px(16.0)).max(0));
    if ui.log.timed {
        let margin = text.width("00:00:00 ", crate::view::mono_style(s)) + s.px(4.0);
        l.log_text = Rect::new(l.log_text.x + margin, l.log_text.y, (l.log_text.w - margin).max(s.px(40.0)), l.log_text.h);
    }
    l.log_rows = (l.log_text.h / text.line_height(crate::view::mono_style(s)).max(1)).max(1) as usize;
}

/// The queue's columns as the player set them; those he never touched are as wide as this style's larger text and its signs ask, and the file's
/// comes only where the others keep their words whole.
fn columns(ui: &Ui, text: &mut Text, room: i32, s: Scale) -> crate::columns::Own {
    use crate::columns::ListColumn;
    let mut own = ui.queue_columns.clone();
    let touched = own != crate::columns::Own::default();
    let large = room >= s.px(888.0);
    let widths: [f32; 6] = if large { [178.0, 112.0, 126.0, 66.0, 76.0, 176.0] } else { [178.0, 110.0, 118.0, 64.0, 72.0, 160.0] };
    // the language decides too: a column is never narrower than its caption, nor the picture's than its usual words (« NTSC · geschätzt »)
    let (body, caption) = (plain(s, BODY), plain(s, SMALL));
    let pads = 2.0 * CELL + 2.0;
    let mut needs = |column: Column| {
        let named = if column == Column::Size { ui.strings.t(column.words()) } else { column.caption().0.map(|key| ui.strings.t(key)).unwrap_or_default() };
        let mut wide = text.width(&named, caption);
        if column == Column::Video {
            for key in ["video_guess", "video_selected"] {
                wide = wide.max(text.width(&ui.strings.f(key, &[("standard", "NTSC".into())]), body));
            }
        }
        wide as f32 / s.0 + pads
    };
    for (column, wide) in [Column::Title, Column::System, Column::Video, Column::Size, Column::Cover, Column::Status].into_iter().zip(widths) {
        let wide = if matches!(column, Column::Video | Column::Size | Column::Cover | Column::System) { wide.max(needs(column).min(wide * 1.5)) } else { wide };
        own.widths.entry(column.name().to_string()).or_insert(wide);
    }
    if !touched && !large {
        own.hidden.insert(Column::File.name().to_string());
        // upright, the reports' column comes when there is one
        if room < s.px(560.0) && ui.queue.rows.iter().all(|row| row.reported.is_empty()) {
            own.hidden.insert(Column::Report.name().to_string());
        }
        // and what a game's conversion says matters more there than the size of its ROM
        if room < s.px(560.0) {
            own.hidden.insert(Column::Size.name().to_string());
        }
    }
    own
}

/// The empty list's block, from its top: the picture when there is room for it, the title, the sentence, the buttons.
struct Blank {
    art: Option<i32>,
    title: Option<i32>,
    hint: Option<i32>,
    buttons: i32,
}

fn blank(text: &Text, s: Scale, area: Rect) -> Blank {
    let (title_h, hint_h, tile) = (text.line_height(strong(s, 18.0)), text.line_height(plain(s, 14.0)), s.px(54.0));
    let (buttons, around) = (s.px(36.0), 2 * s.px(8.0));
    let words = title_h + s.px(8.0) + hint_h + s.px(20.0) + buttons;
    // a list lower than its words (the least window of a small screen): the sentence goes first, then the title; the buttons always stay inside it
    if area.h < words + around {
        let titled = area.h >= title_h + s.px(12.0) + buttons + around;
        let high = buttons + if titled { title_h + s.px(12.0) } else { 0 };
        let y = area.y + ((area.h - high) / 2).max(0);
        return Blank { art: None, title: titled.then_some(y), hint: None, buttons: y + high - buttons };
    }
    let art = area.h >= words + tile + s.px(16.0) + s.px(64.0);
    let mut y = area.y + (area.h - words - if art { tile + s.px(16.0) } else { 0 }) / 2;
    let picture = art.then_some(y);
    y += if art { tile + s.px(16.0) } else { 0 };
    Blank { art: picture, title: Some(y), hint: Some(y + title_h + s.px(8.0)), buttons: y + title_h + s.px(8.0) + hint_h + s.px(20.0) }
}

/// The count behind the page's name: nothing for an empty list.
fn count(ui: &Ui) -> String {
    if !ui.options_open && !ui.games.open && ui.queue.rows.is_empty() { String::new() } else { crate::view::page_count(ui) }
}

/// Machine and its « i », Screen and its « i », For; the columns' button at the right.
fn fields(ui: &Ui, text: &mut Text, s: Scale, l: &mut Layout, area: Rect) {
    let style = plain(s, BODY);
    let (h, mark, gap) = (s.px(FIELD), s.px(24.0), s.px(if l.narrow { 4.0 } else { 8.0 }));
    let around = s.px(if l.narrow { 43.0 } else { 46.0 });
    let mut said: Vec<Vec<String>> = vec![crate::view::system_display(ui).to_vec(), crate::view::video_display(ui).to_vec()];
    if ui.phone.offered {
        said.push(crate::phone::format_display(ui));
    }
    // the columns' button is its picture alone when the line is short
    let word = button_width(text, s, &ui.strings.t("columns_word"), None, false);
    let marks = 2 * (mark + s.px(4.0));
    let wide = |text: &mut Text, at: usize| -> Vec<i32> { said.iter().map(|words| text.width(&words[at.min(words.len() - 1)], style) + around).collect() };
    let total = |widths: &[i32]| widths.iter().sum::<i32>() + marks + gap * widths.len() as i32;
    let mut widths = wide(text, 0);
    let mut columns = word;
    if total(&widths) + columns > area.w {
        columns = h;
    }
    if total(&widths) + columns > area.w {
        widths = wide(text, 1);
    }
    // what is still missing comes from the widest: a short word stays whole
    let mut over = total(&widths) + columns - area.w;
    while over > 0 {
        let Some(widest) = widths.iter_mut().max().filter(|w| **w > s.px(56.0)) else { break };
        *widest -= 1;
        over -= 1;
    }
    let mut x = area.x;
    let mut fields = widths.iter().map(|w| *w);
    let mut next = |x: &mut i32, info: bool| {
        let w = fields.next().unwrap_or(0);
        let field = Rect::new(*x, area.y, w, h);
        *x += w + s.px(4.0);
        let sign = if info { Rect::new(*x, area.y + (h - mark) / 2, mark, mark) } else { Rect::default() };
        *x += if info { mark + gap } else { gap };
        (field, sign)
    };
    (l.system_field, l.system_info) = next(&mut x, true);
    (l.video_field, l.video_info) = next(&mut x, true);
    if ui.phone.offered {
        l.format_field = next(&mut x, false).0;
    }
    l.buttons.push((Btn::Columns, Rect::new(area.right() - columns, area.y, columns, h)));
}

pub fn paint(ui: &mut Ui, l: &Layout, m: &Placed, p: &mut Paint) {
    let t = p.tones();
    // --- the head
    let under = Rect::new(m.bar.right(), m.head.bottom() - hair(p.s), l.size.0 - m.bar.right(), hair(p.s));
    p.c.fill(under, t.line);
    let name_font = strong(p.s, m.name_px);
    let count_font = plain(p.s, BODY);
    let name = p.text.elide(&ui.strings.t(title(ui)), m.title.w, name_font);
    p.text_left(m.title, &name, name_font, t.text);
    let from = m.title.x + p.text.width(&name, name_font) + p.px(10.0);
    // (whole or not at all: upright, the name takes its room)
    let count = count(ui);
    if from + p.text.width(&count, count_font) <= m.title.right() {
        p.text_left(Rect::new(from, m.title.y + p.px(2.0), m.title.right() - from, m.title.h), &count, count_font, t.muted);
    }
    for split in m.splits.iter().filter(|split| split.x >= m.bar.right()) {
        p.c.fill(*split, t.line);
    }
    for (btn, rect) in l.buttons.iter().filter(|(_, rect)| rect.x >= m.bar.right() && !l.table.contains(rect.x, rect.y)) {
        button(ui, m, p, *btn, *rect, t.page);
    }
    footer(ui, l, m, p);
    if let Some(strip) = l.strip {
        paint_strip(ui, strip, p);
    }
    if let Some(placed) = &l.options {
        crate::options::paint(ui, placed, p);
        return;
    }
    if let Some(games) = &l.games {
        crate::games::paint(ui, games, p);
        return;
    }
    // --- the lists over the queue
    let locked = ui.converting || ui.scanning.is_some();
    let field = |ui: &Ui, target: Target, disabled: bool| State { hover: ui.hover == Some(target), disabled, ..State::default() };
    for (rect, words, state) in [
        (l.system_field, crate::view::system_display(ui).to_vec(), field(ui, Target::SystemField, locked)),
        (l.video_field, crate::view::video_display(ui).to_vec(), field(ui, Target::VideoField, ui.video_choice().is_none())),
        (l.format_field, if ui.phone.offered { crate::phone::format_display(ui) } else { Vec::new() }, field(ui, Target::FormatField, false)),
    ] {
        if rect.is_empty() {
            continue;
        }
        let room = rect.w - p.px(42.0);
        let shown = words.iter().find(|word| p.text.width(word, count_font) <= room).or(words.last()).cloned().unwrap_or_default();
        p.thin_field(rect, &shown, state);
    }
    for (rect, target) in [(l.system_info, Target::SystemInfo), (l.video_info, Target::VideoInfo)] {
        p.thin(Thin::Info, if ui.hover == Some(target) { t.accent } else { t.muted }, 16.0, rect.centre());
    }
    table(ui, l, m, p);
    // --- the handle and the log
    let lit = ui.hover == Some(Target::Grip(crate::grip::Grip::Log)) || ui.gripped == Some(crate::grip::Grip::Log);
    let (cx, cy) = l.handle.centre();
    p.filled(Rect::new(cx - p.px(20.0), cy - p.px(2.0), p.px(40.0), p.px(4.0)), 2.0, if lit { t.accent } else { t.line_strong });
    if l.log.h >= p.px(14.0) {
        p.boxed(l.log, 14.0, t.line, t.inset);
        let head = m.log_head;
        let style = plain(p.s, SMALL);
        p.text_left(Rect::new(head.x + p.px(14.0), head.y, head.w / 2, head.h), &ui.strings.t("log_word"), style, t.muted);
        p.c.fill(Rect::new(head.x, head.bottom() - hair(p.s), head.w, hair(p.s)), t.faint);
        if let Some((btn, rect)) = l.buttons.iter().find(|(btn, _)| *btn == Btn::LogCopy) {
            button(ui, m, p, *btn, *rect, t.inset);
        }
        if l.log_text.h > 0 {
            crate::view::paint_log_text(ui, l, p);
        }
    }
}

/// `ground`: what the button lies on.
fn button(ui: &Ui, m: &Placed, p: &mut Paint, btn: Btn, rect: Rect, ground: u32) {
    let t = p.tones();
    let state = state_of(ui, btn);
    let focused = ui.band_focus == Some(btn);
    match btn {
        Btn::Fold => {
            p.thin_tool(rect, Thin::Sidebar, 18.0, false, state);
        }
        Btn::FrontEnd if m.switch.is_some() => {
            let (whole, words) = (m.switch.unwrap_or_default(), (ui.strings.t("view_list"), ui.strings.t("front_end")));
            p.view_switch(whole, false, state.hover && !state.disabled, (&words.0, &words.1));
            if state.hover && !state.disabled {
                p.lit_line(rect, 9.0, t.accent);
            }
            if focused {
                p.focus_ring(rect, 9.0);
            }
        }
        Btn::Columns => {
            let word = if rect.w > rect.h + p.px(4.0) { ui.strings.t("columns_word") } else { String::new() };
            p.thin_button(rect, Kind::Outlined(t.page), state, focused, &Said { icon: Thin::Columns, word: &word, count: None, px: BODY });
        }
        Btn::LogCopy => {
            if state.hover {
                p.filled(rect, 8.0, t.control);
                p.lit_line(rect, 8.0, t.accent);
            }
            let style = plain(p.s, SMALL);
            let words = ui.strings.t("log_copy");
            let x = rect.right() - p.px(8.0) - p.text.width(&words, style);
            p.thin(Thin::Copy, if state.hover { t.accent } else { t.muted }, 14.0, (x - p.px(13.0), rect.y + rect.h / 2));
            p.line_left(Rect::new(x, rect.y, rect.right() - x, rect.h), &words, style, t.text);
        }
        Btn::ScanAll => {
            p.boxed(rect, 9.0, if state.hover && !state.disabled { t.accent } else { t.line_strong }, t.page);
            p.text_centred(rect, &ui.tr("scan_all_short"), plain(p.s, BODY), if state.disabled { t.disabled } else { t.text });
            if focused {
                p.focus_ring(rect, 9.0);
            }
        }
        // too narrow for its words while a scan runs: how far it is, in the place of its picture
        Btn::ScanGames if rect.w <= rect.h + p.px(6.0) && ui.scan_share_words().is_some() => {
            p.boxed(rect, 9.0, t.line, t.page);
            p.text_centred(rect, &ui.scan_share_words().unwrap_or_default(), plain(p.s, 11.0), t.accent);
        }
        _ => {
            let (icon, key) = face(btn);
            let blank = !m.head.contains(rect.x, rect.y);       // in the empty list
            let key = if blank { said_there(btn) } else { key };
            let worded = rect.w > rect.h + p.px(6.0);
            // (in the empty list the words are always whole)
            let key = short(btn).filter(|_| m.shortened.contains(&btn) && !blank).unwrap_or(key);
            let word = if worded { said(ui, btn, key) } else { String::new() };
            let count = if btn == Btn::NewPaths { waiting_paths(ui) } else { None };
            let kind = if if blank { btn == MIDDLE[0] } else { matches!(btn, Btn::AddRoms | Btn::ScanGames) } { Kind::Filled } else { Kind::Outlined(ground) };
            let waits = count.is_some() && !worded && !state.disabled;
            p.thin_button(rect, kind, state, focused, &Said { icon, word: &word, count: count.filter(|_| worded), px: BODY });
            if waits {
                p.dot((rect.right() - p.px(8.0), rect.y + p.px(8.0)), t.accent, ground);
            }
        }
    }
}

/// What is downloaded, sent or made for the phone: its words, its bar, its figures, how many others wait, its ×. `l.strip` is the place inside the card.
fn paint_strip(ui: &Ui, rect: Rect, p: &mut Paint) {
    use crate::strip::Fill;
    let Some(line) = ui.strip_line() else { return };
    let t = p.tones();
    p.boxed(Rect::new(rect.x - p.px(14.0), rect.y - hair(p.s), rect.w + p.px(24.0), rect.h + 2 * hair(p.s)), 12.0, t.line, t.page);
    let (style, small) = (plain(p.s, 12.5), strong(p.s, 11.0));
    let cross = crate::strip::cancel_box(p.s, rect);
    let mut right = if line.stoppable { cross.x - p.px(8.0) } else { rect.right() - p.px(4.0) };
    if line.stoppable {
        let lit = ui.hover == Some(Target::StripCancel);
        if lit {
            p.filled(cross, 7.0, t.control);
        }
        p.thin(Thin::Cross, if lit { t.text } else { t.muted }, 16.0, cross.centre());
    }
    if line.more > 0 {
        let words = format!("+{}", line.more);
        let (w, h) = (p.text.width(&words, small) + p.px(12.0), p.text.line_height(small) + p.px(2.0));
        let at = Rect::new(right - w, rect.y + (rect.h - h) / 2, w, h);
        p.c.round_rect(at, h / 2, t.soft);
        p.text_centred(at, &words, small, t.accent);
        right -= w + p.px(8.0);
    }
    let failed = line.fill == Fill::Failed;
    let share = match line.fill { Fill::Share(share) | Fill::ShareMoving(share) => Some(ui.strip.drawn(share.clamp(0.0, 1.0))), _ => None };
    let figures = if line.figures.is_empty() { share.map(|share| format!("{} %", (share * 100.0) as i32)).unwrap_or_default() } else { line.figures.clone() };
    let gap = p.px(12.0);
    let counted = if figures.is_empty() { 0 } else { p.text.width(&figures, style).min((right - rect.x) / 2) + gap };
    // the words, then the bar beside them, then its figures: together at the left; a long sentence leaves the bar a sixth of the line
    let room = (right - rect.x - counted).max(0);
    let most = p.px(280.0).min(room / 2);
    let wanted = p.text.width(&line.text, style);
    let bar = if failed { 0 } else { (room - wanted - gap).clamp((room / 6).min(most), most) };
    let said = wanted.min((room - bar - if failed { 0 } else { gap }).max(0));
    p.line_left(Rect::new(rect.x, rect.y, said, rect.h), &line.text, style, if failed { t.error } else { t.muted });
    if bar == 0 {
        return;
    }
    let track = Rect::new(rect.x + said + gap, rect.y + (rect.h - p.px(6.0)) / 2, bar, p.px(6.0));
    p.line_left(Rect::new(track.right() + gap, rect.y, counted, rect.h), &figures, style, t.text);
    p.c.round_rect(track, track.h / 2, t.line);
    if !matches!(line.fill, Fill::Share(_)) {
        p.going(track, share.is_some(), ui.clock.elapsed().as_secs_f32());
    }
    if let Some(share) = share.filter(|share| *share > 0.0) {
        p.c.round_rect(Rect::new(track.x, track.y, ((track.w as f32 * share).round() as i32).max(track.h), track.h), track.h / 2, t.accent);
    }
}

fn table(ui: &Ui, l: &Layout, m: &Placed, p: &mut Paint) {
    let t = p.tones();
    let inner = l.table.inset(hair(p.s), hair(p.s));
    if let Some(area) = l.empty {
        // the dashes are its only frame
        p.filled(l.table, 14.0, t.inset);
        empty(ui, area, p);
        for (btn, rect) in l.buttons.iter().filter(|(btn, rect)| MIDDLE.contains(btn) && area.contains(rect.x, rect.y)) {
            button(ui, m, p, *btn, *rect, t.inset);
        }
        return;
    }
    p.boxed(l.table, 14.0, t.line, t.inset);
    let radius = p.px(14.0) - hair(p.s);
    let under = p.c.corners_under(inner, radius);
    // --- the captions
    let style = plain(p.s, SMALL);
    let pad = p.px(CELL);
    let sorted = ui.queue.sort.and_then(|(column, reverse)| l.columns.iter().position(|(c, _, _)| *c == column).map(|at| (at, reverse)));
    for (index, &(column, at, w)) in l.columns.iter().enumerate() {
        let caption = column.caption().0.map(|key| ui.strings.t(key)).unwrap_or_else(|| column.letters().to_string());
        let cell = Rect::new(l.heading.x + at, l.heading.y, w, l.heading.h);
        let lit = ui.hover == Some(Target::Heading(index));
        let reverse = sorted.filter(|(column, _)| *column == index).map(|(_, reverse)| reverse);
        let mark = if reverse.is_some() { p.px(14.0) } else { 0 };
        let narrow = column == Column::Report;
        let pad = if narrow { p.px(2.0) } else { pad };
        let shown = p.text.elide(&caption, cell.w - 2 * pad - mark, style);
        p.text_left(Rect::new(cell.x + pad, cell.y, cell.w - 2 * pad, cell.h), &shown, style, if lit || reverse.is_some() { t.text } else { t.muted });
        if matches!(ui.hover, Some(Target::HeadingEdge(edge)) if edge == index) {
            p.c.fill(Rect::new(cell.right() - hair(p.s), cell.y + p.px(9.0), p.px(2.0), cell.h - p.px(18.0)), t.accent);
        }
        if let Some(reverse) = reverse {
            let (x, y, k) = ((cell.x + pad + p.text.width(&shown, style) + p.px(9.0)) as f32, (cell.y + cell.h / 2) as f32, p.s.0);
            let (tip, base) = if reverse { (y + 1.8 * k, y - 1.8 * k) } else { (y - 1.8 * k, y + 1.8 * k) };
            p.c.line((x - 3.5 * k, base), (x, tip), 1.5 * k, t.accent);
            p.c.line((x, tip), (x + 3.5 * k, base), 1.5 * k, t.accent);
        }
    }
    p.c.fill(Rect::new(inner.x, l.heading.bottom() - hair(p.s), inner.w, hair(p.s)), t.line);
    // --- the rows
    let rows = &ui.queue.rows;
    let texts = RowTexts { strings: &ui.strings, systems: &ui.systems };
    let (body, first) = (l.body, ui.table_first);
    let pal = p.pal;
    let scrolls = !l.table_bar.is_empty();
    p.c.clipped(body, |c| {
        let mut paint = Paint { c, text: p.text, icons: p.icons, pal, s: p.s };
        let p = &mut paint;
        let (style, line) = (plain(p.s, BODY), hair(p.s));
        for slot in 0..=l.rows_shown {
            let index = first + slot;
            let Some(row) = rows.get(index) else { break };
            let rect = Rect::new(body.x, body.y + slot as i32 * l.row, body.w, l.row);
            let selected = ui.queue.selected.contains(&row.key);
            let ground = if selected { t.soft } else if ui.hover == Some(Target::Row(index)) { t.row_lit } else { t.inset };
            p.c.fill(rect, ground);
            p.c.fill(Rect::new(rect.x, rect.bottom() - line, rect.w, line), t.faint);
            if selected {
                p.filled(Rect::new(rect.x, rect.y + p.px(9.0), p.px(3.0).max(2), rect.h - p.px(18.0)), 1.5, t.accent);
            }
            let runs = row.status == "converting";
            let tint = match row.tint() {
                Tint::Error => t.error,
                Tint::Success => t.text,
                Tint::Muted => t.muted,
                Tint::Normal => t.text,
            };
            for &(column, at, w) in &l.columns {
                let cell = Rect::new(rect.x + at + pad, rect.y, w - 2 * pad, rect.h - line);
                match column {
                    Column::Report => {
                        if !row.reported.is_empty() {
                            let bold = strong(p.s, SMALL);
                            p.text_centred(Rect::new(rect.x + at, rect.y, w, rect.h), "R", bold, if row.reported == "sent" { t.accent } else { t.muted });
                        }
                    }
                    Column::File => file(p, row.place(), cell, t.text, if selected { t.muted } else { t.disabled }),
                    Column::Status => status(ui, p, row, &texts.column(row, column, rows), cell, (runs, selected), tint),
                    _ => {
                        let mut value = texts.column(row, column, rows);
                        if column == Column::System && p.text.width(&value, style) > cell.w {
                            value = texts.systems.get(&row.system).map_or(value, |system| system.label.clone());
                        }
                        // (a failure is said in its own cell, not all along the row)
                        let ink = if matches!(column, Column::Title | Column::System) { t.text } else { t.muted };
                        p.text_left(cell, &value, style, ink);
                    }
                }
            }
        }
    });
    let total = rows.len() as f32;
    if scrolls {
        p.scrollbar(l.table_bar, first as f32, l.rows_shown as f32, total, ui.hover == Some(Target::TableBar));
    }
    // the rows reach the card's edges: its corners, then its edge again
    p.c.round_off(&under);
    p.c.round_frame(l.table, p.px(14.0), hair(p.s), t.line);
}

/// The ROM's own name, then its folder, dimmer, in the room left.
fn file(p: &mut Paint, path: &str, cell: Rect, ink: u32, dim: u32) {
    let style = plain(p.s, BODY);
    let (folder, name) = crate::text::split_path(path);
    let name = p.text.elide_name(name, cell.w, style);
    let used = p.text.width(&name, style) + p.px(8.0);
    let folder = p.text.elide_folder(folder.trim_end_matches(['/', '\\']), cell.w - used, style);
    p.text_left(cell, &name, style, ink);
    p.text_left(Rect::new(cell.x + used, cell.y, (cell.w - used).max(0), cell.h), &folder, style, dim);
}

/// A row that is done or failed keeps the PC's sign where the others have theirs: its words start where theirs do.
fn signed(ui: &Ui, row: &crate::model::Row) -> bool {
    ui.phone.offered && matches!(row.tint(), Tint::Success | Tint::Error)
}

/// What stands before a conversion's words: the dot, the signs.
pub fn signs_width(ui: &Ui, row: &crate::model::Row, s: Scale) -> i32 {
    let signs = match crate::phone::row_way(ui, row) {
        Some(way) => s.px(16.0) * if way.phone == Stage::Never { 1 } else { 2 } + s.px(5.0),
        None if signed(ui, row) => s.px(21.0),
        None => 0,
    };
    s.px(20.0) + signs
}

/// The conversion's cell: a dot in its colour (it turns while the row runs), the PC's and the phone's signs, the words.
fn status(ui: &Ui, p: &mut Paint, row: &crate::model::Row, words: &str, cell: Rect, (runs, selected): (bool, bool), tint: u32) {
    let t = p.tones();
    let dim = if selected { t.muted } else { t.disabled };
    let middle = cell.y + cell.h / 2;
    let done = matches!(row.tint(), Tint::Success);
    if runs {
        p.turning((cell.x + p.px(6.5), middle), 13.0, (!ui.held).then_some(ui.spin), t.accent, t.soft_line);
    } else {
        let colour = if done { t.green } else if matches!(row.tint(), Tint::Error) { t.error } else { dim };
        p.c.disc((cell.x + p.px(6.5)) as f32, middle as f32, 3.5 * p.s.0, colour);
    }
    let mut x = cell.x + p.px(20.0);
    let way = crate::phone::row_way(ui, row);
    let mut said = words.to_string();
    let mut ink = if runs { t.accent } else if row.status == "waiting" { t.muted } else { tint };
    if let Some(way) = &way {
        let colour = |stage: Stage| match stage {
            Stage::Waits => dim,
            Stage::Runs => t.accent,
            Stage::Done => t.green,
            Stage::Failed => t.error,
            Stage::Never => dim,
        };
        for (icon, stage) in [(Thin::Pc, way.pc), (Thin::Phone, way.phone)] {
            if stage == Stage::Never && icon == Thin::Phone {
                continue;       // no phone version of this machine: no sign, the words say it
            }
            p.thin(icon, colour(stage), 14.0, (x + p.px(7.0), middle));
            x += p.px(16.0);
        }
        x += p.px(5.0);
        if !way.words.is_empty() {
            said = ui.strings.t(way.words);
            ink = match way.phone { Stage::Waits => t.text, Stage::Never => t.muted, stage => colour(stage) };
        }
    } else if signed(ui, row) {
        p.thin(Thin::Pc, if done { t.green } else { dim }, 14.0, (x + p.px(7.0), middle));
        x += p.px(21.0);
    }
    let style = plain(p.s, BODY);
    p.text_left(Rect::new(x, cell.y, cell.right() - x, cell.h), &said, style, ink);
}

/// Nothing in the list: a frame of dashes where ROMs are dropped.
fn empty(ui: &Ui, area: Rect, p: &mut Paint) {
    let t = p.tones();
    let lit = ui.hover == Some(Target::EmptyState);
    let frame = area.inset(-hair(p.s), -hair(p.s));
    p.dashes(frame, 14.0, if lit { t.accent } else { t.line_strong });
    let (title, hint) = (strong(p.s, 18.0), plain(p.s, 14.0));
    let block = blank(p.text, p.s, area);
    if let Some(y) = block.art {
        let tile = p.px(54.0);
        let at = Rect::new(frame.x + (frame.w - tile) / 2, y, tile, tile);
        p.filled(at, 16.0, t.control);
        p.thin(Thin::Tray, t.accent, 26.0, at.centre());
    }
    let room = frame.inset(p.px(16.0), 0);
    if let Some(y) = block.title {
        let line = p.text.line_height(title);
        p.text_centred(Rect::new(room.x, y, room.w, line), &ui.strings.t("empty_title"), title, t.text);
    }
    if let Some(y) = block.hint {
        let words = ui.strings.t(if crate::display::drops_off() { "empty_hint_no_drop" } else { "empty_hint" });
        let line = p.text.line_height(hint);
        p.text_centred(Rect::new(room.x, y, room.w, line), &words, hint, t.muted);
    }
}

/// A silent job the bar has no line for (side.rs): the window's last line says it, whatever the page.
pub(super) fn foot_says(ui: &Ui, m: &Placed) -> Option<crate::doing::Doing> {
    ui.doing().filter(|_| m.voice.is_none())
}

/// The window's last line: how the fallback is told, or what is counted; the motto, the version.
fn footer(ui: &Ui, l: &Layout, m: &Placed, p: &mut Paint) {
    let t = p.tones();
    let (f, style) = (l.footer, plain(p.s, SMALL));
    let middle = f.y + f.h / 2;
    let (mut words, counting) = crate::view::footer_words(ui);
    let voiced = foot_says(ui, m);
    let mut ink = t.muted;
    if let Some(doing) = &voiced {
        (words, ink) = (doing.words.clone(), t.text);
        p.turning((f.x + p.px(4.0), middle), 11.0, doing.turns.then_some(ui.spin), t.accent, t.soft_line);
    } else if counting {
        p.turning((f.x + p.px(4.0), middle), 11.0, Some(ui.clock.elapsed().as_secs_f32() % 1.0), t.accent, t.soft_line);
    } else {
        p.c.disc(f.x as f32 + 3.5 * p.s.0, middle as f32, 3.5 * p.s.0, t.green);
    }
    let version = format!("v{} · {}", ui.version, ui.platform);
    let shown = if l.narrow { version } else { format!("{} · {version}", ui.strings.t("tagline")) };
    let taken = p.text.width(&shown, style).min(f.w * 2 / 3);
    p.text_left(Rect::new(f.right() - taken, f.y, taken, f.h), &shown, style, t.muted);
    let from = f.x + p.px(15.0);
    p.text_left(Rect::new(from, f.y, (f.right() - taken - p.px(16.0) - from).max(0), f.h), &words, style, ink);
}
