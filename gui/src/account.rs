//! The player's corner of the header (gui_account.py, gui_window.layout_header): the portrait, the pseudonym in its shop
//! style with the badge shown, the title and its pin, the place, coins and what waits, and the Leaderboard and Sign in /
//! Sign out buttons; and the shop's header band behind it all. The account itself is the converter's
//! (ui_bridge_online.player_view): this module keeps its last view and draws it.

use crate::app::Ui;
use crate::gfx::{Image, Rect};
use crate::i18n::Arg;
use crate::json::Json;
use crate::looks::{compact_number, draw_badges, draw_name, draw_pin, ink_on, paint_band, portrait, shift_of, title_in, Face, Hold, Looks, PIN_SIZE};
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};
use crate::view::Target;

/// The shop's header bands wait for new pictures (Arthur, 13 December 2026): the header stays plain. Their drawing and the site's
/// data stay, `true` brings them back.
const HEADER_BANDS: bool = false;
/// What the portrait, or its frame, leaves above and under it in the header.
const PORTRAIT_MARGIN: f32 = 3.0;
/// The name and the title never grow wider than this (the Tk corner's 270 px).
const IDENTITY_WIDTH: f32 = 270.0;
/// Nor the notes than this, which are sentences.
const NOTE_WIDTH: f32 = 400.0;
/// The numbers give way, the last first, before the name has less than this.
const IDENTITY_LEAST: f32 = 150.0;

#[derive(Default)]
pub struct Player {
    /// The site is known to this converter (online.sending_available): without it, the corner says it is coming.
    pub available: bool,
    pub signed: bool,
    pub email: String,
    pub name: String,
    pub title: Json,
    pub rank: Option<i64>,
    pub total: i64,
    pub pending: i64,
    pub demo: bool,
    pub error: Option<String>,
    pub coins: Option<i64>,
    /// The pseudonym is the player's own (not one the site generated).
    pub chosen: bool,
    pub looks: Looks,
    pub picture: Option<Image>,
    pub frame: Option<(Image, Hold)>,
    pub shift: [f64; 2],
    /// The portrait at its drawn size, made once: (diameter, picture).
    pub drawn: Option<(i32, Image)>,
    /// A reading of the account runs; a forced one asked for meanwhile follows it.
    pub reading: bool,
    pub read_again: bool,
    /// Sends and counts in progress: the status dot turns gold while any runs (gui_sharing.sending_started).
    pub sending: Vec<String>,
    /// How far a count of the discoveries is (« Counting ROMs 12 / 40 »), in the footer while it runs.
    pub progress: Option<String>,
}

impl Player {
    /// Take a view of the converter's (ui_bridge_online.player_view); `kept`: offline, the last corner stays.
    pub fn take(&mut self, view: &Json) {
        if view.get("kept").bool() && self.signed {
            return;
        }
        let read = |path: &Json| path.opt_str().and_then(|path| std::fs::read(path).ok()).and_then(|file| crate::png::decode(&file));
        self.available = view.get("available").bool();
        self.signed = view.get("signed").bool();
        self.email = view.get("email").str().to_string();
        self.name = view.get("name").str().to_string();
        self.title = view.get("title").clone();
        self.rank = view.get("rank").opt_num().map(|rank| rank as i64);
        self.total = view.get("total").num() as i64;
        self.pending = view.get("pending").num() as i64;
        self.demo = view.get("demo").bool();
        self.error = view.get("error").opt_str().map(str::to_string);
        self.coins = view.get("coins").opt_num().map(|coins| coins as i64);
        self.chosen = view.get("chosen").bool();
        self.looks = Looks::from_json(view.get("looks"));
        self.picture = read(view.get("portrait"));
        let frame = view.get("frame");
        self.frame = read(frame.get("picture")).map(|image| (image, Hold::from_json(frame)));
        self.shift = shift_of(view);
        self.drawn = None;
    }

    fn count(&self, ui: &Ui, value: i64) -> String {
        compact_number(value, &ui.language, 100_000)
    }

    /// The small values left of the name: (the value, the word under it), the most telling first.
    pub fn numbers(&self, ui: &Ui) -> Vec<(String, String)> {
        if !self.signed || self.error.is_some() {
            return Vec::new();
        }
        let mut numbers = Vec::new();
        if !self.demo {
            numbers.push((self.count(ui, self.total), ui.tr("account_cell_points")));
            if let Some(rank) = self.rank {
                numbers.push((rank.to_string(), ui.tr("account_cell_rank")));
            }
        }
        if let Some(coins) = self.coins {
            numbers.push((self.count(ui, coins), ui.tr("account_cell_coins")));
        }
        if self.pending > 0 {
            numbers.push((self.count(ui, self.pending), ui.tr("account_cell_pending")));
        }
        numbers
    }

    /// The lines under the name and the title: the invitation, a failure, the pseudonym's hint; none most of the time.
    pub fn notes(&self, ui: &Ui) -> Vec<String> {
        if !self.signed {
            return vec![ui.tr(if self.available { "account_invite" } else { "account_coming" })];
        }
        if let Some(error) = &self.error {
            return vec![error.clone()];
        }
        let mut lines = Vec::new();
        if self.demo {
            lines.push(ui.tr("account_board_soon"));
        }
        if !self.chosen {
            lines.push(ui.tr("account_pseudonym_hint"));
        }
        lines
    }

    /// The small values in full sentences, for their tooltip.
    pub fn details(&self, ui: &Ui) -> String {
        if !self.signed || self.error.is_some() {
            return String::new();
        }
        let count = |value: i64| Arg::S(self.count(ui, value));
        let mut lines = Vec::new();
        if !self.demo {
            lines.push(match self.rank {
                Some(rank) => ui.strings.f("account_points", &[("points", count(self.total)), ("rank", Arg::N(rank as f64))]),
                None => ui.strings.f("account_unranked", &[("points", count(self.total))]),
            });
        }
        if let Some(coins) = self.coins {
            lines.push(ui.strings.f("account_coins", &[("coins", count(coins))]));
        }
        if self.pending > 0 {
            lines.push(ui.strings.f("account_pending", &[("count", count(self.pending))]));
        }
        lines.join("\n")
    }

    pub fn shown_name(&self, ui: &Ui) -> String {
        if self.signed { self.name.clone() } else { ui.tr("account_not_signed") }
    }

    /// The pseudonym is a generated one: a click on it asks for the player's own.
    pub fn may_choose(&self) -> bool {
        self.available && self.signed && !self.chosen
    }
}

/// Where the corner's parts are.
#[derive(Clone, Default, Debug)]
pub struct Corner {
    pub portrait: Rect,
    /// The name's line (its click target), the title's and each note's: text, box.
    pub name: Rect,
    pub title: Option<(String, Rect)>,
    pub notes: Vec<(String, Rect)>,
    /// The small values left of them: the value, its word, the box of both.
    pub numbers: Vec<(String, String, Rect)>,
    pub board: Rect,
    pub sign: Rect,
    /// The trophy's picture on the Leaderboard button, at its drawn size.
    pub trophy: i32,
}

pub fn button_style(s: Scale) -> Style {
    Style::ui(s.pt(9.0))
}

fn name_style(s: Scale) -> Style {
    Style::bold(s.pt(10.0))
}

fn small(s: Scale) -> Style {
    Style::ui(s.pt(8.0))
}

fn value_style(s: Scale) -> Style {
    Style::bold(s.pt(10.0))
}

fn word_style(s: Scale) -> Style {
    Style::ui(s.pt(7.0))
}

impl Corner {
    /// Everything left of the portrait: the lines' boxes and the values'.
    fn words(&self) -> impl Iterator<Item = Rect> + '_ {
        std::iter::once(self.name).chain(self.title.iter().map(|(_, rect)| *rect)).chain(self.notes.iter().map(|(_, rect)| *rect))
            .chain(self.numbers.iter().map(|(_, _, rect)| *rect))
    }

    /// Where the corner begins: the tagline stops before it.
    pub fn left(&self) -> i32 {
        self.words().map(|rect| rect.x).min().unwrap_or(self.portrait.x).min(self.portrait.x)
    }
}

/// The portrait's diameter: it fills the header's height, with its shop frame when it has one. Returns it and the room the frame's ring takes on each side.
fn portrait_size(header: Rect, s: Scale, hole: Option<f64>) -> (i32, i32) {
    let full = header.h - 2 * s.px(PORTRAIT_MARGIN);
    let framed = hole.and_then(|hole| {
        (s.px(16.0)..=full).rev().find_map(|size| crate::looks::frame_side(hole, size).filter(|side| *side <= full).map(|side| (size, (side - size) / 2)))
    });
    framed.unwrap_or((full, 0))
}

/// The corner's parts, right to left from the divider: the two buttons, the portrait as high as the header, the identity (the
/// badge and the name, the pin and the title), then the small values (points, rank, coins, what waits; Arthur, 13 Dec 2026).
/// `left` is where the wordmark's tagline ends: the lines never reach it.
pub fn layout(ui: &Ui, text: &mut Text, s: Scale, header: Rect, divider: i32, left: i32) -> Corner {
    let mut corner = Corner::default();
    let style = button_style(s);
    let player = &ui.player;
    let trophy = s.px(17.0);
    corner.trophy = trophy;
    let labels = [text.width(&ui.tr("leaderboard"), style) + trophy + s.px(5.0),
                  text.width(&ui.tr(if player.signed { "account_sign_out" } else { "account_sign_in" }), style)];
    let button_w = labels.iter().max().copied().unwrap_or(0) + 2 * s.px(9.0);
    let button_h = text.line_height(style) + s.px(8.0);
    let top = header.y + (header.h - 2 * button_h - s.px(4.0)) / 2;
    let right = divider - s.px(16.0);
    corner.board = Rect::new(right - button_w, top, button_w, button_h);
    corner.sign = Rect::new(right - button_w, top + button_h + s.px(4.0), button_w, button_h);
    let (size, ring) = portrait_size(header, s, player.frame.as_ref().filter(|_| player.signed).map(|(_, hold)| hold.hole));
    let account = corner.board.x - s.px(12.0) - ring;
    corner.portrait = Rect::new(account - size, header.y + (header.h - size) / 2, size, size);
    let text_right = corner.portrait.x - s.px(12.0) - ring;
    let room = (text_right - left - s.px(16.0)).max(0);
    // the small values, as many as leave the name its room
    let (value_font, word_font) = (value_style(s), word_style(s));
    let (cell_gap, apart) = (s.px(17.0), s.px(22.0));
    let mut numbers: Vec<(String, String, i32)> = player.numbers(ui).into_iter().map(|(value, word)| {
        let width = text.width(&value, value_font).max(text.width(&word, word_font));
        (value, word, width)
    }).collect();
    let numbers_width = |numbers: &[(String, String, i32)]| {
        if numbers.is_empty() { 0 } else { numbers.iter().map(|(_, _, width)| width + cell_gap).sum::<i32>() - cell_gap + apart }
    };
    while !numbers.is_empty() && room - numbers_width(&numbers) < s.px(IDENTITY_LEAST) {
        numbers.pop();
    }
    let free = (room - numbers_width(&numbers)).max(0);
    let (room, note_room) = (free.min(s.px(IDENTITY_WIDTH)), free.min(s.px(NOTE_WIDTH)));
    let name = player.shown_name(ui);
    let title = if player.signed { title_in(&player.title, &ui.language) } else { String::new() };
    let looks = if player.signed { player.looks.clone() } else { Looks::default() };
    let badge_style = Style::bold(s.pt(7.0));
    let badges = if looks.badges.is_empty() { 0 } else { crate::looks::badges_width(text, &looks.badges, badge_style, s.0) + s.px(6.0) };
    let pin = if looks.pin.is_some() { s.px(PIN_SIZE) + s.px(4.0) } else { 0 };
    // the decorations left of the name and of the title (the pin goes beside the name when there is no title)
    let name_offset = badges + if title.is_empty() { pin } else { 0 };
    let title_offset = if title.is_empty() { 0 } else { pin };
    let mut lines: Vec<(String, Style, i32)> = vec![(name, name_style(s), name_offset)];
    let titled = !title.is_empty();
    if titled {
        lines.push((title, small(s), title_offset));
    }
    let first_note = lines.len();
    lines.extend(player.notes(ui).iter().flat_map(|note| note.split(char::from(10))).map(|note| (note.to_string(), small(s), 0)));
    let mut shown: Vec<(String, i32, Style, i32)> = lines.into_iter().enumerate().map(|(index, (line, style, offset))| {
        let line = text.elide(&line, (if index < first_note { room } else { note_room } - offset).max(0), style);
        let width = text.width(&line, style);
        (line, width, style, offset)
    }).collect();
    // the header holds so many lines: the last notes go first
    let gap = s.px(3.0);
    let tall = |shown: &[(String, i32, Style, i32)], text: &mut Text| {
        shown.iter().map(|(_, _, style, _)| text.line_height(*style)).sum::<i32>() + (shown.len() as i32 - 1) * gap
    };
    while shown.len() > first_note.max(1) && tall(&shown, text) > header.h - 2 * s.px(2.0) {
        shown.pop();
    }
    // the common left edge: the widest line with its decoration, the block standing on the portrait's side
    let x0 = text_right - shown.iter().map(|(_, width, _, offset)| width + offset).max().unwrap_or(0);
    let mut y = header.y + ((header.h - tall(&shown, text)) / 2).max(s.px(2.0));
    for (index, (line, width, style, offset)) in shown.into_iter().enumerate() {
        let rect = Rect::new(x0 + offset, y, width, text.line_height(style));
        y += rect.h + gap;
        if index == 0 {
            corner.name = rect;
        } else if index == 1 && titled {
            corner.title = Some((line, rect));
        } else {
            corner.notes.push((line, rect));
        }
    }
    let cell_h = text.line_height(value_font) + text.line_height(word_font);
    let mut x = x0 - numbers_width(&numbers);
    for (value, word, width) in numbers {
        corner.numbers.push((value, word, Rect::new(x, header.y + (header.h - cell_h) / 2, width, cell_h)));
        x += width + cell_gap;
    }
    corner
}

pub fn hit(ui: &Ui, corner: &Corner, x: i32, y: i32) -> Option<Target> {
    if !ui.ready {
        return None;
    }
    if corner.board.contains(x, y) {
        return Some(Target::Button(crate::view::Btn::Board));
    }
    if corner.sign.contains(x, y) {
        return Some(Target::Button(crate::view::Btn::Sign));
    }
    let size = ui.player.drawn.as_ref().map_or(corner.portrait.w, |(_, image)| image.width as i32);
    let (cx, cy) = corner.portrait.centre();
    if (x - cx).abs() <= size / 2 && (y - cy).abs() <= size / 2 {
        return Some(Target::Portrait);
    }
    if corner.name.contains(x, y) {
        return Some(Target::PlayerName);
    }
    let words = corner.words().reduce(|block, rect| {
        let (left, top) = (block.x.min(rect.x), block.y.min(rect.y));
        Rect::new(left, top, block.right().max(rect.right()) - left, block.bottom().max(rect.bottom()) - top)
    });
    words.is_some_and(|block| block.contains(x, y)).then_some(Target::PlayerLines)
}

/// The header's band: the shop's theme when one is equipped (then the text colours that read on it), else the palette's.
pub fn paint_band_and_ink(ui: &Ui, header: Rect, corner: &Corner, p: &mut Paint) -> (u32, u32, u32) {
    let Some(theme) = ui.player.looks.header.filter(|_| HEADER_BANDS && ui.player.signed) else {
        p.c.fill(header, p.pal.header);
        return (p.pal.text, p.pal.muted, p.pal.gold);
    };
    let pad = p.px(10.0);
    let protected: Vec<Rect> = corner.words().map(|rect| rect.inset(-pad, -pad)).collect();
    paint_band(p.c, header, &theme, &protected, p.s.0);
    ink_on(&p.pal, theme.top)
}

/// The corner: buttons, portrait, the name in its style with its badge, the title with its pin, the score.
pub fn paint(ui: &mut Ui, corner: &Corner, ink: (u32, u32, u32), phase: f32, p: &mut Paint) {
    let (text_ink, muted, gold) = ink;
    let shown_name = ui.player.shown_name(ui);
    for (btn, rect, label) in [(crate::view::Btn::Board, corner.board, ui.tr("leaderboard")),
                               (crate::view::Btn::Sign, corner.sign, ui.tr(if ui.player.signed { "account_sign_out" } else { "account_sign_in" }))] {
        let target = Target::Button(btn);
        let enabled = ui.enabled(btn);
        let state = State { hover: ui.hover == Some(target), pressed: ui.pressed == Some(target) && ui.hover == Some(target), disabled: !enabled };
        p.button_face(rect, Look::Plain, state);
        let colour = if enabled { p.pal.text } else { p.pal.disabled };
        let style = button_style(p.s);
        if btn == crate::view::Btn::Board {
            let width = p.text.width(&label, style) + corner.trophy + p.px(5.0);
            let x = rect.x + (rect.w - width) / 2;
            if let Some(trophy) = &ui.trophy {
                let h = corner.trophy;
                let w = ((trophy.width as f32 * h as f32 / trophy.height as f32).round() as i32).max(1);
                let picture = crate::png::resize(trophy, w as usize, h as usize);
                let picture = if enabled { picture } else { crate::gfx::tinted(&picture, p.pal.disabled) };
                p.c.image(&picture, x + (corner.trophy - w) / 2, rect.y + (rect.h - h) / 2);
            }
            p.text_left(Rect::new(x + corner.trophy + p.px(5.0), rect.y, rect.right() - x - corner.trophy, rect.h), &label, style, colour);
        } else {
            p.text_centred(rect, &label, style, colour);
        }
    }
    // the portrait, made once at its size
    let size = corner.portrait.w;
    let player = &mut ui.player;
    if player.drawn.as_ref().is_none_or(|(drawn, _)| *drawn != size) {
        let initial = player.signed.then(|| player.name.chars().next()).flatten();
        let face = match &player.picture {
            Some(picture) if player.signed => Face::Picture(picture, player.shift),
            _ => Face::Initial(initial.or(if player.signed { Some('?') } else { None })),
        };
        let frame = player.frame.as_ref().filter(|_| player.signed).map(|(image, hold)| (image, *hold));
        let image = portrait(face, size, p.pal.gold, frame, &p.pal, p.text);
        player.drawn = Some((size, image));
    }
    if let Some((_, image)) = &player.drawn {
        let (cx, cy) = corner.portrait.centre();
        p.c.image(image, cx - image.width as i32 / 2, cy - image.height as i32 / 2);
    }
    // the name, in its style; the badge left of it
    let style = name_style(p.s);
    let name = p.text.elide(&shown_name, corner.name.w.max(1), style);
    let looks = if player.signed { player.looks.clone() } else { Looks::default() };
    draw_name(p.c, p.text, &name, corner.name.x, corner.name.y, style, text_ink, &looks, phase);
    let badge_style = Style::bold(p.s.pt(7.0));
    let mut badge_left = None;
    if !looks.badges.is_empty() {
        let width = crate::looks::badges_width(p.text, &looks.badges, badge_style, p.s.0);
        let x = corner.name.x - p.px(6.0) - width;
        draw_badges(p, x, corner.name.y + corner.name.h / 2, &looks.badges, &looks.top, badge_style);
        badge_left = Some(x);
    }
    if let Some((title, rect)) = &corner.title {
        p.text.draw(p.c, title, rect.x, rect.y, small(p.s), gold);
    }
    if let Some(pin) = &looks.pin {
        // beside the title; beside the name without one, left of the badge
        let pin_size = p.px(PIN_SIZE);
        let (right, middle) = match &corner.title {
            Some((_, rect)) => (rect.x, rect.y + rect.h / 2),
            None => (badge_left.unwrap_or(corner.name.x), corner.name.y + corner.name.h / 2),
        };
        draw_pin(p.c, right - p.px(4.0) - pin_size, middle - pin_size / 2, pin, p.s.0);
    }
    for (line, rect) in &corner.notes {
        p.text.draw(p.c, line, rect.x, rect.y, small(p.s), muted);
    }
    // the small values, a thin line between two
    let (value_font, word_font) = (value_style(p.s), word_style(p.s));
    let value_h = p.text.line_height(value_font);
    for (index, (value, word, rect)) in corner.numbers.iter().enumerate() {
        p.text_centred(Rect::new(rect.x, rect.y, rect.w, value_h), value, value_font, gold);
        p.text_centred(Rect::new(rect.x, rect.y + value_h, rect.w, rect.h - value_h), word, word_font, muted);
        if index > 0 {
            let previous = corner.numbers[index - 1].2.right();
            p.c.fill(Rect::new((previous + rect.x) / 2, rect.y + p.px(3.0), 1, rect.h - p.px(6.0)), p.pal.subtle_border);
        }
    }
}
