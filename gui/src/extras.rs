//! The window's panels besides its pages: Help (help.rs), the credits (credits.rs), the legal notices, the release notes of an
//! update, a problem report and the progress of a long step (the build tools, the firmware search of a folder). They share the
//! pieces here: the scene's colours (themes.scene), a list of what can be clicked (`Hits`), a scrolling text (`TextView`) and a
//! text box of several lines (`Memo`). What a click means is the window's (extras_app.rs): a panel only names it (`XAct`).

use crate::gfx::Rect;
use crate::modern::kit;
use crate::paint::{thumb, Look, Paint, State};
use crate::text::{Style, Text};
use crate::theme::{mix, Palette, Rgb};
use winit::keyboard::{Key, NamedKey};

/// The documents Help opens (the GitHub copy of docs/).
/// The site's home page (the wordmark of the header opens it).
pub const SITE_URL: &str = "https://retro-recomp.com/";
pub const HELP_URL: &str = "https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/INDEX.md";
pub const MULTIPLAYER_URL: &str = "https://github.com/ArthurReboulSalze/RetroRecomp/blob/main/docs/MULTIPLAYER.md";
/// The UPX source the notices point to (its licence asks for it to be offered).
pub const UPX_SOURCE_URL: &str =
    "https://github.com/upx/upx/releases/download/v5.3.1/upx-5.3.1-src.tar.xz";
/// The Retro-Recomp community's Discord server (Arthur, 21 Nov 2026), opened by the toolbar's Discord button.
pub const DISCORD_URL: &str = "https://discord.gg/VZeJYfNZgz";
/// The releases and their full notes (the update's « On GitHub »).
pub const RELEASES_URL: &str = "https://github.com/ArthurReboulSalze/RetroRecomp/releases";

/// What a click or key in a panel asks of the window.
#[derive(Clone, Debug, PartialEq)]
pub enum XAct {
    /// Close the panel on top.
    Close,
    /// Something of the first start's panels (first_start.rs).
    Setup(crate::first_start::SAct),
    /// « No » to the build tools' question.
    ToolsLater,
    /// The row menu's « Keep both » (false) or « Replace » (true) for the exes made one per disc of its game (earlier.rs).
    EarlierReplace(bool),
    /// « Remove » after the line: these rows' disc exes go to the Recycle Bin.
    EarlierRemove(Vec<String>),
    /// Open a page in the web browser: one of the addresses below or of the credits (credits.rs), never another.
    Open(&'static str),
    Faq,
    /// Help's « Report a problem ».
    Report,
    /// A report about a queue row, or a compiled game (their keys).
    ReportRow(String),
    /// The reports of several failed rows: how many would leave is asked first, then sent (`ReportRowsSend`).
    ReportRows(Vec<String>),
    ReportRowsSend(Vec<String>),
    ReportGame(String),
    Notices,
    Notice(usize),
    Mute,
    PreviewToggle,
    Send,
    /// The release notes' « Download and restart ».
    Download,
    /// The update choices' « Release notes » (17 December 2026), and back from them to the choices.
    UpdateNotes,
    UpdateOffer,
    /// The progress panel's Cancel (the firmware search).
    Cancel,
    /// « Restart to update » once the software update is downloaded, or Later (strip.rs).
    UpdateRestart,
    UpdateLater,
    // the ROM folders sheet (roms.rs): the main folder, opening it in the file manager, a model, its « i », a machine's list, its name typed, an entry of that
    // list, a machine's games, the missing folders, the BIOS box and search, Save, Cancel
    RomsRoot,
    RomsOpen,
    RomsModel(String),
    RomsInfo,
    RomsBrowse(String),
    RomsType(String),
    RomsFolder(usize),
    RomsAdd(String),
    RomsCreate,
    RomsBios,
    RomsSave,
    RomsCancel,
    /// A click in the report's message box.
    Memo,
    // the update question's choices
    UpdateBase,
    UpdateSoftware,
    UpdateBoth,
    /// A patch for the row the menu was opened on: as another machine (its id), on the file as it is.
    Patch(Option<String>, bool),
    /// The patch's own suggestion, accepted or not (the machine it names, or the game's own).
    PatchAs(Option<String>),
    /// « Fetch the BIOS »: everything found or already set is copied into the BIOS folder.
    FirmwareFetch,
}

/// The colours of the converter's scenes, Help and the credits (themes.scene): the default look keeps its dark scene, every
/// other theme takes its own tokens.
#[derive(Clone, Copy)]
pub struct Scene {
    pub background: Rgb,
    pub card: Rgb,
    pub edge: Rgb,
    pub tile: Rgb,
    pub face: Rgb,
    pub rim: Rgb,
    pub star: Rgb,
    pub version: Rgb,
    pub text: Rgb,
    pub muted: Rgb,
    pub gold: Rgb,
    pub gold_hover: Rgb,
}

impl Scene {
    pub fn of(pal: &Palette) -> Scene {
        if pal.default_look {
            return Scene {
                background: 0x141414, card: 0x202020, edge: 0x33302a, tile: 0x584b2a, face: 0x262626, rim: 0x4a4a4a, star: 0x777269,
                version: 0x777777, text: pal.text, muted: pal.muted, gold: pal.gold, gold_hover: pal.gold_hover,
            };
        }
        Scene {
            background: pal.background, card: pal.panel, edge: pal.subtle_border, tile: mix(pal.panel, pal.gold, 0.45), face: pal.button,
            rim: pal.border, star: mix(pal.background, pal.text, 0.45), version: pal.muted, text: pal.text, muted: pal.muted,
            gold: pal.gold, gold_hover: pal.gold_hover,
        }
    }

    /// A dark gold of the default look (credits_demo.scene_gold): itself there, the same share of another theme's accent.
    pub fn gold_share(&self, literal: Rgb, share: f32, default_look: bool) -> Rgb {
        if default_look { literal } else { mix(self.background, self.gold, share) }
    }
}

/// What can be clicked in a panel as it was last drawn, and the one under the pointer.
#[derive(Default)]
pub struct Hits {
    list: Vec<(Rect, XAct)>,
    pub hover: Option<XAct>,
    /// The panel's card as last drawn: a press outside it, on the dimmed window, closes a panel that only shows.
    pub card: Rect,
}

impl Hits {
    pub fn clear(&mut self) {
        self.list.clear();
    }

    pub fn push(&mut self, rect: Rect, act: XAct) {
        self.list.push((rect, act));
    }

    pub fn at(&self, x: i32, y: i32) -> Option<XAct> {
        self.list.iter().rev().find(|(rect, _)| rect.contains(x, y)).map(|(_, act)| act.clone())
    }

    /// The pointer moved: true when what is under it changed.
    pub fn moved(&mut self, x: i32, y: i32) -> bool {
        let found = self.at(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    /// Take in another list's places (a scrolled part drawn apart).
    pub fn join(&mut self, other: Hits) {
        self.list.extend(other.list);
    }

    /// Where `act` was last drawn.
    pub fn rect_of(&self, act: &XAct) -> Option<Rect> {
        self.list.iter().find(|(_, found)| found == act).map(|(rect, _)| *rect)
    }

    /// Leave out what lies outside `area` (a scrolled page's buttons above or below its view).
    pub fn retain_inside(&mut self, area: Rect) {
        self.list.retain_mut(|(rect, _)| {
            *rect = rect.intersect(area);
            !rect.is_empty()
        });
    }

    /// A press on the dimmed window around the card.
    pub fn outside(&self, x: i32, y: i32) -> bool {
        !self.card.is_empty() && !self.card.contains(x, y)
    }

    pub fn is(&self, act: &XAct) -> bool {
        self.hover.as_ref() == Some(act)
    }
}

/// A button of a panel: its face, its words centred, and its place among the hits.
pub fn button(p: &mut Paint, hits: &mut Hits, rect: Rect, words: &str, act: XAct, primary: bool, disabled: bool) {
    let hover = hits.is(&act);
    let style = p.body();
    p.button(rect, words, if primary { Look::Primary } else { Look::Plain }, State { hover, disabled, ..State::default() }, style);
    if !disabled {
        hits.push(rect, act);
    }
}

/// A button's width for its words.
pub fn button_width(p: &mut Paint, words: &str) -> i32 {
    p.text.width(words, p.body()) + p.px(32.0)
}

/// Buttons laid from the right edge leftwards, `gap` between them; returns the left edge of the last.
pub fn buttons_right(p: &mut Paint, hits: &mut Hits, right: i32, y: i32, h: i32, list: &[(String, XAct, bool, bool)]) -> i32 {
    let mut x = right;
    for (words, act, primary, disabled) in list {
        let w = button_width(p, words);
        x -= w;
        button(p, hits, Rect::new(x, y, w, h), words, act.clone(), *primary, *disabled);
        x -= p.px(8.0);
    }
    x + p.px(8.0)
}

/// The modal frame of a panel: the window dimmed, a card with a gold edge, `width` × `height` design px at most.
pub fn frame(p: &mut Paint, size: (i32, i32), width: f32, height: i32, background: Rgb) -> Rect {
    p.veil(size, 110);
    let w = p.px(width).min(size.0 - p.px(24.0));
    let h = height.min(size.1 - p.px(24.0));
    let rect = Rect::new((size.0 - w) / 2, (size.1 - h) / 2, w, h);
    p.card(rect, p.pal.gold, background);
    rect
}

/// A long text that scrolls: wrapped once for its width, drawn from its first line, with a scrollbar that pages and drags.
#[derive(Default)]
pub struct TextView {
    text: String,
    lines: Vec<String>,
    wrapped_for: (i32, u32),
    pub first: usize,
    shown: usize,
    area: Rect,
    bar: Rect,
    drag: Option<i32>,
    pub mono: bool,
}

impl TextView {
    pub fn new(text: String, mono: bool) -> TextView {
        TextView { text, mono, ..TextView::default() }
    }

    pub fn set(&mut self, text: String) {
        self.text = text;
        self.wrapped_for = (0, 0);
        self.first = 0;
    }

    fn style(&self, p: &Paint) -> Style {
        if self.mono { Style::mono(p.s.pt(9.0)) } else { p.body() }
    }

    pub fn paint(&mut self, p: &mut Paint, rect: Rect, background: Rgb, ink: Rgb) {
        let style = self.style(p);
        let pad = p.px(8.0);
        let bar_w = p.px(10.0);
        let room = rect.w - 2 * pad - bar_w;
        if self.wrapped_for != (room, style.px.to_bits()) {
            self.lines = p.text.wrap(&self.text.replace('\t', "    ").replace('\r', ""), room.max(10), style);
            self.wrapped_for = (room, style.px.to_bits());
        }
        p.block(rect, p.pal.border, background, kit::LIST);
        let line = p.text.line_height(style);
        self.area = Rect::new(rect.x, rect.y, rect.w - bar_w, rect.h);
        self.bar = Rect::new(rect.right() - bar_w - 1, rect.y + 1, bar_w, rect.h - 2);
        self.shown = ((rect.h - 2 * pad) / line.max(1)).max(1) as usize;
        self.first = self.first.min(self.lines.len().saturating_sub(self.shown));
        let mut y = rect.y + pad;
        for text in self.lines.iter().skip(self.first).take(self.shown) {
            p.text.draw(p.c, text, rect.x + pad, y, style, ink);
            y += line;
        }
        if self.lines.len() > self.shown {
            p.scrollbar(self.bar, self.first as f32, self.shown as f32, self.lines.len() as f32, self.drag.is_some());
        }
    }

    pub fn scroll(&mut self, lines: i32) {
        let most = self.lines.len().saturating_sub(self.shown) as i32;
        self.first = (self.first as i32 + lines).clamp(0, most.max(0)) as usize;
    }

    /// A press: on the bar, a page up or down, or the thumb taken. True when it was the view's.
    pub fn press(&mut self, x: i32, y: i32) -> bool {
        if !self.bar.contains(x, y) || self.lines.len() <= self.shown {
            return self.area.contains(x, y);
        }
        let (top, h) = thumb(self.bar, self.first as f32, self.shown as f32, self.lines.len() as f32);
        if y < top {
            self.scroll(-(self.shown as i32));
        } else if y >= top + h {
            self.scroll(self.shown as i32);
        } else {
            self.drag = Some(y - top);
        }
        true
    }

    /// The pointer moved with the thumb held: true when it was.
    pub fn dragged(&mut self, y: i32) -> bool {
        let Some(grab) = self.drag else { return false };
        let total = self.lines.len() as f32;
        let (_, h) = thumb(self.bar, 0.0, self.shown as f32, total);
        let room = (self.bar.h - h).max(1) as f32;
        let share = ((y - grab - self.bar.y) as f32 / room).clamp(0.0, 1.0);
        self.first = (share * (total - self.shown as f32).max(0.0)).round() as usize;
        true
    }

    pub fn release(&mut self) {
        self.drag = None;
    }

    pub fn key(&mut self, key: &Key) -> bool {
        let page = self.shown as i32;
        match key {
            Key::Named(NamedKey::ArrowDown) => self.scroll(1),
            Key::Named(NamedKey::ArrowUp) => self.scroll(-1),
            Key::Named(NamedKey::PageDown) => self.scroll(page),
            Key::Named(NamedKey::PageUp) => self.scroll(-page),
            Key::Named(NamedKey::Home) => self.first = 0,
            Key::Named(NamedKey::End) => self.scroll(i32::MAX / 2),
            _ => return false,
        }
        true
    }
}

/// What a key in a Memo asks beyond changing its text.
pub enum MemoKey {
    Nothing,
    Changed,
    Paste,
    Escape,
}

/// A text box of several lines (the report's message): a cursor that moves by character, word-wrapped lines, line breaks.
#[derive(Default)]
pub struct Memo {
    pub text: String,
    pub cursor: usize,
    pub focused: bool,
    /// The lines as last drawn: byte ranges into the text.
    ranges: Vec<(usize, usize)>,
    first: usize,
    pub rect: Rect,
}

const MEMO_MOST: usize = 4000;

impl Memo {
    /// An empty box with the keys.
    pub fn focused() -> Memo {
        Memo { focused: true, ..Memo::default() }
    }

    /// The lines of `text` wrapped at `room` px, as byte ranges; a line break ends a line, a long word is cut.
    pub fn wrap(text: &mut Text, value: &str, room: i32, style: Style) -> Vec<(usize, usize)> {
        let mut lines = Vec::new();
        let mut start = 0;
        for paragraph in value.split('\n') {
            let end = start + paragraph.len();
            let mut line_start = start;
            let mut width = 0;
            let mut last_space = None;
            let mut at = start;
            for character in paragraph.chars() {
                let step = text.width(character.encode_utf8(&mut [0; 4]), style);
                if width + step > room && at > line_start {
                    let cut = match last_space {
                        Some(space) if space > line_start => space,
                        _ => at,
                    };
                    lines.push((line_start, cut));
                    line_start = cut;
                    width = text.width(&value[line_start..at], style);
                    last_space = None;
                }
                width += step;
                at += character.len_utf8();
                if character == ' ' {
                    last_space = Some(at);
                }
            }
            lines.push((line_start, end));
            start = end + 1;
        }
        lines
    }

    pub fn paint(&mut self, p: &mut Paint, rect: Rect, background: Rgb) {
        self.rect = rect;
        let pal = p.pal;
        let style = p.ui(9.0);
        let pad = p.px(8.0);
        p.block(rect, if self.focused { pal.gold } else { pal.border }, background, kit::FIELD);
        self.ranges = Memo::wrap(p.text, &self.text, rect.w - 2 * pad, style);
        let line = p.text.line_height(style);
        let shown = ((rect.h - 2 * pad) / line.max(1)).max(1) as usize;
        let row = self.row_of(self.cursor);
        if row < self.first {
            self.first = row;
        } else if row >= self.first + shown {
            self.first = row + 1 - shown;
        }
        self.first = self.first.min(self.ranges.len().saturating_sub(1));
        let mut y = rect.y + pad;
        for (index, (start, end)) in self.ranges.iter().enumerate().skip(self.first).take(shown) {
            p.text.draw(p.c, &self.text[*start..*end], rect.x + pad, y, style, pal.text);
            if self.focused && index == row {
                let x = rect.x + pad + p.text.width(&self.text[*start..self.cursor.clamp(*start, *end)], style);
                p.c.fill(Rect::new(x, y, p.px(1.0).max(1), line), pal.text);
            }
            y += line;
        }
    }

    /// The line the cursor is on: the last line that starts at or before it.
    fn row_of(&self, at: usize) -> usize {
        self.ranges.iter().rposition(|(start, _)| *start <= at).unwrap_or(0)
    }

    fn previous(&self, at: usize) -> usize {
        self.text[..at].char_indices().next_back().map_or(0, |(index, _)| index)
    }

    fn next(&self, at: usize) -> usize {
        self.text[at..].chars().next().map_or(at, |character| at + character.len_utf8())
    }

    pub fn insert(&mut self, typed: &str) {
        let room = MEMO_MOST.saturating_sub(self.text.chars().count());
        let typed: String = typed.replace("\r\n", "\n").chars().filter(|c| *c == '\n' || !c.is_control()).take(room).collect();
        self.text.insert_str(self.cursor, &typed);
        self.cursor += typed.len();
    }

    pub fn key(&mut self, key: &Key, typed: Option<&str>, control: bool) -> MemoKey {
        match key {
            Key::Named(NamedKey::Escape) => MemoKey::Escape,
            Key::Named(NamedKey::Enter) => {
                self.insert("\n");
                MemoKey::Changed
            }
            Key::Named(NamedKey::Backspace) if self.cursor > 0 => {
                let from = self.previous(self.cursor);
                self.text.replace_range(from..self.cursor, "");
                self.cursor = from;
                MemoKey::Changed
            }
            Key::Named(NamedKey::Delete) if self.cursor < self.text.len() => {
                let to = self.next(self.cursor);
                self.text.replace_range(self.cursor..to, "");
                MemoKey::Changed
            }
            Key::Named(NamedKey::ArrowLeft) => {
                self.cursor = self.previous(self.cursor);
                MemoKey::Nothing
            }
            Key::Named(NamedKey::ArrowRight) => {
                self.cursor = self.next(self.cursor);
                MemoKey::Nothing
            }
            Key::Named(NamedKey::Home) => {
                let row = self.row_of(self.cursor);
                self.cursor = self.ranges.get(row).map_or(0, |range| range.0);
                MemoKey::Nothing
            }
            Key::Named(NamedKey::End) => {
                let row = self.row_of(self.cursor);
                self.cursor = self.ranges.get(row).map_or(self.text.len(), |range| range.1);
                MemoKey::Nothing
            }
            Key::Named(NamedKey::ArrowUp) | Key::Named(NamedKey::ArrowDown) => {
                let row = self.row_of(self.cursor);
                let column = self.ranges.get(row).map_or(0, |(start, _)| self.text[*start..self.cursor].chars().count());
                let target = if matches!(key, Key::Named(NamedKey::ArrowUp)) { row.checked_sub(1) } else { Some(row + 1) };
                if let Some((start, end)) = target.and_then(|row| self.ranges.get(row).copied()) {
                    let mut at = start;
                    for _ in 0..column {
                        if at >= end {
                            break;
                        }
                        at = self.next(at);
                    }
                    self.cursor = at.min(end);
                }
                MemoKey::Nothing
            }
            Key::Character(letter) if control => {
                if letter.eq_ignore_ascii_case("v") { MemoKey::Paste } else { MemoKey::Nothing }
            }
            _ => match typed {
                Some(text) if !text.is_empty() && !text.chars().all(char::is_control) => {
                    self.insert(text);
                    MemoKey::Changed
                }
                _ => MemoKey::Nothing,
            },
        }
    }
}

/// A long step under way: its title, the step, a bar (a share, or moving while the share is unknown), a detail, a note, and
/// Cancel when it can stop.
pub struct Progress {
    pub title: String,
    pub step: String,
    pub share: Option<f32>,
    pub detail: String,
    pub note: String,
    pub cancel: Option<String>,
    pub hits: Hits,
    pub started: std::time::Instant,
}

impl Progress {
    pub fn new(title: String, step: String) -> Progress {
        Progress {
            title, step, share: None, detail: String::new(), note: String::new(), cancel: None, hits: Hits::default(),
            started: std::time::Instant::now(),
        }
    }

    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32)) {
        self.hits.clear();
        let pal = p.pal;
        let width = p.px(500.0).min(size.0 - p.px(24.0));
        let pad = p.px(22.0);
        let room = width - 2 * pad;
        let (title, body, small) = (if p.modern() { p.title_style(&self.title, width - 2 * pad) } else { p.bold(10.0) }, p.body(), p.small());
        let step_lines = p.text.wrap(&self.step, room, body);
        let detail_lines = p.text.wrap(&self.detail, room, small);
        let note_lines = if self.note.is_empty() { Vec::new() } else { p.text.wrap(&self.note, room, small) };
        let (title_h, body_h, small_h) = (p.text.line_height(title), p.text.line_height(body), p.text.line_height(small));
        let bar_h = p.px(10.0);
        let button_h = p.px(28.0);
        let height = 2 * pad + title_h + p.px(10.0) + step_lines.len() as i32 * body_h + p.px(6.0) + bar_h + p.px(6.0)
            + detail_lines.len() as i32 * small_h
            + if note_lines.is_empty() { 0 } else { p.px(10.0) + note_lines.len() as i32 * small_h }
            + if self.cancel.is_some() { p.px(14.0) + button_h } else { 0 };
        let rect = frame(p, size, 500.0, height, pal.panel);
        let x = rect.x + pad;
        let mut y = rect.y + pad;
        p.title(&self.title, x, y, title);
        y += title_h + p.px(10.0);
        for line in &step_lines {
            p.text.draw(p.c, line, x, y, body, pal.text);
            y += body_h;
        }
        y += p.px(6.0);
        let track = Rect::new(x, y, room, bar_h);
        if p.modern() {
            p.c.round_rect(track, bar_h / 2, pal.button);
        } else {
            p.c.fill(track, pal.field);
        }
        match self.share {
            Some(share) if p.modern() => p.track(track, share.clamp(0.0, 1.0), 0.0),
            Some(share) => p.c.fill(Rect::new(x, y, (room as f32 * share.clamp(0.0, 1.0)).round() as i32, bar_h), pal.gold),
            None => {
                let block = room / 4;
                let phase = (self.started.elapsed().as_secs_f32() * 0.6) % 1.0;
                let travel = (phase * 2.0 - 1.0).abs();
                let left = x + ((room - block) as f32 * (1.0 - travel)) as i32;
                p.c.round_rect(Rect::new(left, y, block, bar_h), if p.modern() { bar_h / 2 } else { 0 }, pal.gold);
            }
        }
        y += bar_h + p.px(6.0);
        for line in &detail_lines {
            p.text.draw(p.c, line, x, y, small, pal.muted);
            y += small_h;
        }
        if !note_lines.is_empty() {
            y += p.px(10.0);
            for line in &note_lines {
                p.text.draw(p.c, line, x, y, small, pal.muted);
                y += small_h;
            }
        }
        if let Some(words) = self.cancel.clone() {
            let right = rect.right() - pad;
            buttons_right(p, &mut self.hits, right, rect.bottom() - pad - button_h, button_h, &[(words, XAct::Cancel, false, false)]);
        }
    }
}

/// The release notes of a software update, with the question: download it and restart, or later.
pub struct Notes {
    pub question: String,
    pub view: TextView,
    pub hits: Hits,
    /// Opened from the update choices: read only, its button goes back to them.
    pub back: bool,
}

impl Notes {
    /// words: the heading, « Download and restart », Later, « On GitHub », Back.
    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32), words: (&str, &str, &str, &str, &str)) {
        self.hits.clear();
        let pal = p.pal;
        let height = p.px(520.0);
        let rect = frame(p, size, 640.0, height, pal.panel);
        self.hits.card = rect;
        let pad = p.px(18.0);
        let inner = rect.inset(pad, pad);
        let body = p.ui(10.0);
        let used = p.paragraph(Rect::new(inner.x, inner.y, inner.w, inner.h / 3), &self.question, body, pal.text);
        let mut y = inner.y + used + p.px(12.0);
        let heading = p.bold(9.0);
        let ink = p.title_ink();
        p.text.draw(p.c, words.0, inner.x, y, heading, ink);
        y += p.text.line_height(heading) + p.px(4.0);
        let button_h = p.px(30.0);
        let foot = inner.bottom() - button_h;
        self.view.paint(p, Rect::new(inner.x, y, inner.w, foot - p.px(12.0) - y), pal.field, pal.text);
        if self.back {
            // from the update's choices: « On GitHub » at the left margin, Back at the right one, one width (Arthur, 17 December 2026)
            let w = button_width(p, words.3).max(button_width(p, words.4)).min((inner.w - p.px(8.0)) / 2);
            button(p, &mut self.hits, Rect::new(inner.x, foot, w, button_h), words.3, XAct::Open(RELEASES_URL), false, false);
            button(p, &mut self.hits, Rect::new(inner.right() - w, foot, w, button_h), words.4, XAct::UpdateOffer, true, false);
        } else {
            let right = buttons_right(p, &mut self.hits, inner.right(), foot, button_h,
                                      &[(words.2.to_string(), XAct::Close, false, false), (words.1.to_string(), XAct::Download, true, false)]);
            // the full notes of every release, in the browser
            let w = button_width(p, words.3);
            if inner.x + w + p.px(8.0) <= right {
                button(p, &mut self.hits, Rect::new(inner.x, foot, w, button_h), words.3, XAct::Open(RELEASES_URL), false, false);
            }
        }
    }
}

/// The legal notices: the files on the left, the chosen one's text on the right.
pub struct Notices {
    pub files: Vec<String>,
    /// Where each file is (local::notice_files), read when it is chosen.
    pub paths: Vec<std::path::PathBuf>,
    pub chosen: usize,
    pub view: TextView,
    pub first: usize,
    pub hits: Hits,
    list: Rect,
    row_h: i32,
}

impl Notices {
    pub fn new(files: Vec<String>) -> Notices {
        Notices { files, paths: Vec::new(), chosen: 0, view: TextView::new(String::new(), true), first: 0, hits: Hits::default(), list: Rect::default(), row_h: 1 }
    }

    /// The licences shipped in `bundle` (the folder the converter's files sit in), the first one shown.
    pub fn open(bundle: &std::path::Path) -> Notices {
        let paths = crate::local::notice_files(bundle);
        let mut notices = Notices::new(paths.iter().map(|path| path.file_name().unwrap_or_default().to_string_lossy().into_owned()).collect());
        notices.paths = paths;
        notices.choose(0);
        notices
    }

    /// Show the licence at `index` (what went wrong when it cannot be read).
    pub fn choose(&mut self, index: usize) {
        self.chosen = index;
        if let Some(path) = self.paths.get(index) {
            self.view.set(crate::local::notice_text(path).unwrap_or_else(|error| error));
        }
    }

    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32), words: (&str, &str, &str)) {
        self.hits.clear();
        let pal = p.pal;
        let rect = frame(p, size, 880.0, p.px(630.0), pal.background);
        self.hits.card = rect;
        let pad = p.px(16.0);
        let inner = rect.inset(pad, pad);
        let title = p.bold(16.0);
        p.text.draw(p.c, words.0, inner.x, inner.y, title, pal.text);
        let top = inner.y + p.text.line_height(title) + p.px(10.0);
        let button_h = p.px(30.0);
        let foot = inner.bottom() - button_h;
        let body = p.ui(10.0);
        let list_w = (self.files.iter().map(|name| p.text.width(name, body)).max().unwrap_or(0) + p.px(24.0)).min(inner.w / 3);
        self.list = Rect::new(inner.x, top, list_w, foot - p.px(12.0) - top);
        let under = if p.modern() { p.list_ground(self.list, pal.border) } else { None };
        if !p.modern() {
            p.c.fill(self.list, pal.panel);
        }
        self.row_h = p.text.line_height(body) + p.px(6.0);
        let shown = (self.list.h / self.row_h.max(1)).max(1) as usize;
        self.first = self.first.min(self.files.len().saturating_sub(shown));
        for (offset, name) in self.files.iter().enumerate().skip(self.first).take(shown) {
            let row = Rect::new(self.list.x, self.list.y + (offset - self.first) as i32 * self.row_h, self.list.w, self.row_h);
            let hover = self.hits.is(&XAct::Notice(offset));
            if p.modern() {
                p.row_ground(row, offset == self.chosen, hover, false);
            } else if offset == self.chosen {
                p.c.fill(row, pal.border);
            } else if hover {
                p.c.fill(row, pal.hover);
            }
            p.text_left(Rect::new(row.x + p.px(8.0), row.y, row.w - p.px(12.0), row.h), name, body, pal.text);
            self.hits.push(row, XAct::Notice(offset));
        }
        p.list_end(self.list, under);
        let view = Rect::new(self.list.right() + p.px(10.0), top, inner.right() - self.list.right() - p.px(10.0), self.list.h);
        self.view.paint(p, view, if p.modern() { pal.field } else { pal.panel }, pal.text);
        let upx = words.1.to_string();
        let w = button_width(p, &upx);
        button(p, &mut self.hits, Rect::new(inner.x, foot, w, button_h), &upx, XAct::Open(UPX_SOURCE_URL), false, false);
        buttons_right(p, &mut self.hits, inner.right(), foot, button_h, &[(words.2.to_string(), XAct::Close, false, false)]);
    }

    pub fn wheel(&mut self, x: i32, y: i32, lines: i32) {
        if self.list.contains(x, y) {
            let most = self.files.len().saturating_sub((self.list.h / self.row_h.max(1)).max(1) as usize) as i32;
            self.first = (self.first as i32 - lines).clamp(0, most.max(0)) as usize;
        } else {
            self.view.scroll(-lines);
        }
    }
}

/// What a problem report carries, as the converter read it (ui_bridge_extras.op_report_preview).
#[derive(Default)]
pub struct ReportFacts {
    pub title: String,
    pub console: String,
    pub error: String,
    pub log_kib: f64,
    pub has_log: bool,
    pub details: usize,
    pub required: bool,
}

/// The report as it will leave, and a box for the player's message.
pub struct Report {
    /// 'manual' or 'conversion'
    pub kind: String,
    /// The queue row or the compiled game it is about.
    pub key: Option<String>,
    pub game: Option<String>,
    /// The window's log lines that name the game.
    pub log: String,
    pub facts: ReportFacts,
    pub preview: Option<TextView>,
    pub showing: bool,
    pub memo: Memo,
    pub sending: bool,
    pub hits: Hits,
}

impl Report {
    pub fn can_send(&self) -> bool {
        !self.sending && (!self.facts.required || !self.memo.text.trim().is_empty())
    }

    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32), strings: &crate::i18n::Strings) {
        use crate::i18n::Arg;
        self.hits.clear();
        let pal = p.pal;
        let pad = p.px(22.0);
        let width = p.px(620.0).min(size.0 - p.px(24.0));
        let room = width - 2 * pad;
        let title = p.title_style(&strings.t("report_title"), width - 2 * pad);
        let (body, bold, small, mono) = (p.body(), p.bold(9.0), p.small(), Style::mono(p.s.pt(9.0)));
        // the lines above the preview, in their styles and colours
        let mut lines: Vec<(Vec<String>, Style, Rgb, i32)> = Vec::new();
        let intro = strings.t(if self.kind == "conversion" { "report_intro" } else { "report_intro_manual" });
        lines.push((p.text.wrap(&intro, room, body), body, pal.text, p.px(8.0)));
        if self.kind == "conversion" {
            let console = if self.facts.console.is_empty() { strings.t("unknown_console") } else { self.facts.console.clone() };
            let game = strings.f("report_game", &[("title", Arg::S(self.facts.title.clone())), ("console", Arg::S(console))]);
            lines.push((p.text.wrap(&game, room, bold), bold, pal.text, p.px(10.0)));
            if self.facts.error.is_empty() {
                lines.push((p.text.wrap(&strings.t("report_no_error"), room, body), body, pal.muted, p.px(4.0)));
            } else {
                let error: Vec<&str> = self.facts.error.lines().collect();
                let mut shown = error[..error.len().min(4)].join("\n");
                if error.len() > 4 {
                    shown.push_str("\n…");
                }
                let shown: String = shown.chars().take(600).collect();
                lines.push((p.text.wrap(&strings.t("report_error"), room, body), body, pal.muted, p.px(4.0)));
                lines.push((p.text.wrap(&shown, room, mono), mono, pal.muted, 0));
            }
            let log = if self.facts.has_log {
                strings.f("report_log", &[("kib", Arg::S(format!("{:.1}", self.facts.log_kib)))])
            } else {
                strings.t("report_no_log")
            };
            lines.push((p.text.wrap(&log, room, body), body, pal.muted, p.px(4.0)));
            if self.facts.details > 0 {
                let details = strings.f("report_details", &[("count", Arg::N(self.facts.details as f64))]);
                lines.push((p.text.wrap(&details, room, body), body, pal.muted, 0));
            }
        }
        let label = strings.t(if self.facts.required { "report_message_required" } else { "report_message_optional" });
        let privacy = p.text.wrap(&strings.t("report_privacy"), room, small);
        let (body_h, small_h, title_h) = (p.text.line_height(body), p.text.line_height(small), p.text.line_height(title));
        let button_h = p.px(28.0);
        let mono_h = p.text.line_height(mono);
        let mut memo_h = 5 * body_h + p.px(16.0);
        let mut preview_h = if self.showing { 9 * mono_h + p.px(16.0) + p.px(4.0) } else { 0 };
        let toggle_h = if self.preview.is_some() { p.px(8.0) + button_h } else { 0 };
        let mut height = 2 * pad + title_h;
        for (wrapped, style, _, gap) in &lines {
            height += gap + wrapped.len() as i32 * p.text.line_height(*style);
        }
        height += toggle_h + preview_h + p.px(12.0) + body_h + p.px(2.0) + memo_h + p.px(8.0) + privacy.len() as i32 * small_h
            + p.px(14.0) + button_h;
        // a short window: the preview, then the message box, give up lines (down to three and two) before anything is cut
        let room_h = size.1 - p.px(24.0);
        if height > room_h && preview_h > 0 {
            let least = 3 * mono_h + p.px(20.0);
            let cut = (height - room_h).min(preview_h - least).max(0);
            preview_h -= cut;
            height -= cut;
        }
        if height > room_h {
            let least = 2 * body_h + p.px(16.0);
            let cut = (height - room_h).min(memo_h - least).max(0);
            memo_h -= cut;
            height -= cut;
        }
        let rect = frame(p, size, 620.0, height, pal.panel);
        self.hits.card = rect;
        let x = rect.x + pad;
        let mut y = rect.y + pad;
        p.title(&strings.t("report_title"), x, y, title);
        y += title_h;
        for (wrapped, style, colour, gap) in &lines {
            y += gap;
            for line in wrapped {
                p.text.draw(p.c, line, x, y, *style, *colour);
                y += p.text.line_height(*style);
            }
        }
        if self.preview.is_some() {
            y += p.px(8.0);
            let words = strings.t(if self.showing { "report_hide" } else { "report_show" });
            let w = button_width(p, &words);
            button(p, &mut self.hits, Rect::new(x, y, w, button_h), &words, XAct::PreviewToggle, false, false);
            y += button_h;
        }
        if self.showing {
            if let Some(view) = &mut self.preview {
                y += p.px(4.0);
                let h = preview_h - p.px(4.0);
                view.paint(p, Rect::new(x, y, room, h), pal.field, pal.text);
                y += h;
            }
        }
        y += p.px(12.0);
        p.text.draw(p.c, &label, x, y, body, pal.muted);
        y += body_h + p.px(2.0);
        let memo = Rect::new(x, y, room, memo_h);
        self.memo.paint(p, memo, pal.field);
        self.hits.push(memo, XAct::Memo);
        y += memo_h + p.px(8.0);
        for line in &privacy {
            p.text.draw(p.c, line, x, y, small, pal.muted);
            y += small_h;
        }
        let can_send = self.can_send();
        buttons_right(p, &mut self.hits, rect.right() - pad, rect.bottom() - pad - button_h, button_h,
                      &[(strings.t("knowledge_cancel"), XAct::Close, false, false), (strings.t("report_send"), XAct::Send, true, !can_send)]);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_press_outside_the_card_is_on_the_dimmed_window() {
        let mut hits = Hits::default();
        assert!(!hits.outside(5, 5), "a card never drawn cannot be missed");
        hits.card = Rect::new(100, 100, 200, 150);
        assert!(hits.outside(99, 150) && hits.outside(150, 250) && hits.outside(0, 0));
        assert!(!hits.outside(100, 100) && !hits.outside(299, 249));
        hits.clear();
        assert_eq!(hits.card, Rect::new(100, 100, 200, 150), "clearing the buttons keeps the card until the next paint");
    }

    #[test]
    fn a_memo_wraps_at_spaces_keeps_line_breaks_and_cuts_long_words() {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let style = Style::ui(12.0);
        let value = "one two three four five six\nseven\n\nWWWWWWWWWWWWWWWWWWWWWWWWWWWWWW";
        let lines = Memo::wrap(&mut text, value, 80, style);
        for (start, end) in &lines {
            let line = &value[*start..*end];
            assert!(text.width(line.trim_end(), style) <= 80 || line.chars().count() == 1, "{line:?}");
            assert!(!line.contains('\n'));
        }
        // every character is on one line, in order, and the empty paragraph is a line of its own
        let joined: String = lines.iter().map(|(start, end)| &value[*start..*end]).collect::<Vec<_>>().concat();
        assert_eq!(joined.replace(' ', ""), value.replace(['\n', ' '], ""));
        assert!(lines.iter().any(|(start, end)| start == end));
    }

    #[test]
    fn a_memo_moves_and_deletes_by_character() {
        let mut memo = Memo::default();
        memo.insert("héllo\nwörld");
        assert_eq!(memo.cursor, memo.text.len());
        memo.key(&Key::Named(NamedKey::Backspace), None, false);
        assert_eq!(memo.text, "héllo\nwörl");
        memo.key(&Key::Named(NamedKey::ArrowLeft), None, false);
        memo.key(&Key::Named(NamedKey::ArrowLeft), None, false);
        memo.key(&Key::Named(NamedKey::ArrowLeft), None, false);
        memo.key(&Key::Named(NamedKey::Delete), None, false);
        assert_eq!(memo.text, "héllo\nwrl");
        memo.insert("\u{7}ö");
        assert_eq!(memo.text, "héllo\nwörl");
    }

    #[test]
    fn hits_name_the_topmost_and_follow_the_pointer() {
        let mut hits = Hits::default();
        hits.push(Rect::new(0, 0, 100, 100), XAct::Close);
        hits.push(Rect::new(10, 10, 20, 20), XAct::Send);
        assert_eq!(hits.at(15, 15), Some(XAct::Send));
        assert!(hits.moved(50, 50));
        assert!(hits.is(&XAct::Close));
        assert!(!hits.moved(60, 60));
        assert_eq!(hits.at(200, 200), None);
    }
}
