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
/// The portrait's side in the band: with its shop frame, and alone (a bare disc looks larger than the same room framed).
const FRAMED: f32 = 56.0;
const BARE: f32 = 50.0;
/// The name takes the largest of these sizes (points) that fits whole: it is the first thing read there.
const NAME_SIZES: [f32; 7] = [17.0, 15.5, 14.0, 13.0, 12.0, 11.0, 10.0];
/// « Not signed in » is no name: no larger than this.
const SIGNED_OUT: f32 = 11.0;
/// The name, the title with its badge, and the notes never grow wider than this.
const IDENTITY_WIDTH: f32 = 340.0;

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
    pub name_size: f32,
    pub title: Option<(String, Rect)>,
    /// The console badge left of the name, and the pin left of the title.
    pub badge: Option<Rect>,
    pub pin: Option<Rect>,
    pub notes: Vec<(String, Rect)>,
    /// The small values left of them, two by two: the value, its word, the box of each.
    pub numbers: Vec<(String, String, Rect, Rect)>,
    pub board: Rect,
    pub sign: Rect,
    /// The trophy's picture on the Leaderboard button, at its drawn size.
    pub trophy: i32,
}

pub fn button_style(s: Scale) -> Style {
    Style::ui(s.pt(9.0))
}

fn badge_style(s: Scale) -> Style {
    Style::bold(s.pt(7.0))
}

fn small(s: Scale) -> Style {
    Style::ui(s.pt(8.0))
}

fn value_style(s: Scale) -> Style {
    Style::bold(s.pt(8.0))
}

fn word_style(s: Scale) -> Style {
    Style::ui(s.pt(7.5))
}

impl Corner {
    /// Everything left of the portrait: the lines' boxes and the values'.
    fn words(&self) -> impl Iterator<Item = Rect> + '_ {
        std::iter::once(self.name).chain(self.title.iter().map(|(_, rect)| *rect)).chain(self.notes.iter().map(|(_, rect)| *rect))
            .chain(self.badge).chain(self.pin).chain(self.numbers.iter().flat_map(|(_, _, value, word)| [*value, *word]))
    }

    /// Where the corner begins: the tagline stops before it.
    pub fn left(&self) -> i32 {
        self.words().map(|rect| rect.x).min().unwrap_or(self.portrait.x).min(self.portrait.x)
    }
}

/// The portrait's diameter, its shop frame (when it has one) taking FRAMED, and the room the frame's ring takes on each side.
fn portrait_size(s: Scale, hole: Option<f64>) -> (i32, i32) {
    let full = s.px(FRAMED);
    let framed = hole.and_then(|hole| {
        (s.px(16.0)..=full).rev().find_map(|size| crate::looks::frame_side(hole, size).filter(|side| *side <= full).map(|side| (size, (side - size) / 2)))
    });
    framed.unwrap_or((s.px(BARE), 0))
}

/// The corner's parts, right to left from the divider: the two buttons, the portrait, then, against it and right-aligned, the
/// name with its badge, the pin and the title, and the notes; left of them the small values, two by two (Arthur, 13 Dec 2026).
/// `left` is where the wordmark's tagline ends: nothing reaches it.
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
    let (size, ring) = portrait_size(s, player.frame.as_ref().filter(|_| player.signed).map(|(_, hold)| hold.hole));
    let account = corner.board.x - s.px(12.0) - ring;
    corner.portrait = Rect::new(account - size, header.y + (header.h - size) / 2, size, size);
    let text_right = corner.portrait.x - s.px(8.0) - ring;
    let room = (text_right - left - s.px(16.0)).max(0);
    let name = player.shown_name(ui);
    let name_font = |size: f32| Style::bold(s.pt(size));
    // the badge stands against the name's left side, its « 1 » overhanging its corner short of the name
    let looks = if player.signed { player.looks.clone() } else { Looks::default() };
    let badges = if looks.badges.is_empty() { 0 } else { crate::looks::badges_width(text, &looks.badges, badge_style(s), s.0) };
    let marked = looks.badges.iter().any(|badge| looks.top.contains(&badge.id));
    let badge_room = if badges == 0 { 0 } else { badges + s.px(if marked { 8.0 } else { 6.0 }) };
    let smallest = NAME_SIZES[NAME_SIZES.len() - 1];
    let least_name = (text.width(&name, name_font(smallest)) + badge_room).min(s.px(IDENTITY_WIDTH));
    // the small values, as many as leave the name whole at its smallest: two columns, the values ending and the words starting
    // together in each
    let (value_font, word_font) = (value_style(s), word_style(s));
    let (word_gap, column_gap, apart) = (s.px(4.0), s.px(12.0), s.px(18.0));
    let mut numbers = player.numbers(ui);
    let mut columns = |numbers: &[(String, String)]| -> [(i32, i32); 2] {
        [0, 1].map(|column| numbers.iter().skip(column).step_by(2).fold((0, 0), |(value_w, word_w), (value, word)| {
            (value_w.max(text.width(value, value_font)), word_w.max(text.width(word, word_font)))
        }))
    };
    let block = |columns: &[(i32, i32); 2]| {
        let widths = columns.iter().filter(|(value, _)| *value > 0).map(|(value, word)| value + word_gap + word + column_gap).sum::<i32>();
        if widths == 0 { 0 } else { widths - column_gap + apart }
    };
    let mut widths = columns(&numbers);
    while !numbers.is_empty() && room - block(&widths) < least_name {
        numbers.pop();
        widths = columns(&numbers);
    }
    let room = (room - block(&widths)).clamp(0, s.px(IDENTITY_WIDTH));
    let name_room = (room - badge_room).max(0);
    corner.name_size = NAME_SIZES.into_iter().filter(|size| player.signed || *size <= SIGNED_OUT)
        .find(|size| text.width(&name, name_font(*size)) <= name_room).unwrap_or(smallest);
    let name_font = name_font(corner.name_size);
    let title = if player.signed { title_in(&player.title, &ui.language) } else { String::new() };
    let small_font = small(s);
    let pin = if looks.pin.is_some() { s.px(PIN_SIZE) } else { 0 };
    let pin_gap = s.px(5.0);
    let title = text.elide(&title, (room - if pin > 0 { pin + pin_gap } else { 0 }).max(0), small_font);
    let second = !title.is_empty() || pin > 0;
    let mut notes: Vec<String> = player.notes(ui).iter().flat_map(|note| note.split(char::from(10))).map(|note| text.elide(note, room, small_font)).collect();
    // the header holds so many lines: the last notes go first
    let (name_h, line_h, gap) = (text.line_height(name_font), text.line_height(small_font), s.px(3.0));
    let second_h = if second { line_h.max(pin) + gap } else { 0 };
    let tall = |notes: usize| name_h + second_h + notes as i32 * (line_h + gap);
    while !notes.is_empty() && tall(notes.len()) > header.h - 2 * s.px(2.0) {
        notes.pop();
    }
    let mut y = header.y + (header.h - tall(notes.len())) / 2;
    let name_w = text.width(&name, name_font).min(name_room);
    corner.name = Rect::new(text_right - name_w, y, name_w, name_h);
    if badges > 0 {
        corner.badge = Some(Rect::new(corner.name.x - badge_room, y, badges, name_h));
    }
    y += name_h + gap;
    if second {
        let (h, mut x) = (second_h - gap, text_right);
        if !title.is_empty() {
            let width = text.width(&title, small_font);
            x -= width;
            corner.title = Some((title, Rect::new(x, y + (h - line_h) / 2, width, line_h)));
        }
        if pin > 0 {
            x -= pin + if x < text_right { pin_gap } else { 0 };
            corner.pin = Some(Rect::new(x, y + (h - pin) / 2, pin, pin));
        }
        y += second_h;
    }
    for note in notes {
        let width = text.width(&note, small_font);
        corner.notes.push((note, Rect::new(text_right - width, y, width, line_h)));
        y += line_h + gap;
    }
    let (row_h, row_gap) = (text.line_height(value_font).max(text.line_height(word_font)), s.px(3.0));
    let rows = (numbers.len() as i32 + 1) / 2;
    let x0 = corner.left() - block(&widths);
    let y0 = header.y + (header.h - rows * row_h - (rows - 1) * row_gap) / 2;
    for (index, (value, word)) in numbers.into_iter().enumerate() {
        let (value_w, word_w) = widths[index % 2];
        let x = x0 + if index % 2 == 1 { widths[0].0 + word_gap + widths[0].1 + column_gap } else { 0 };
        let y = y0 + index as i32 / 2 * (row_h + row_gap);
        corner.numbers.push((value, word, Rect::new(x, y, value_w, row_h), Rect::new(x + value_w + word_gap, y, word_w, row_h)));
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
    // the name, in its style; the badge, the pin and the title under it
    let style = Style::bold(p.s.pt(corner.name_size));
    let name = p.text.elide(&shown_name, corner.name.w.max(1), style);
    let looks = if player.signed { player.looks.clone() } else { Looks::default() };
    draw_name(p.c, p.text, &name, corner.name.x, corner.name.y, style, text_ink, &looks, phase);
    if let Some(rect) = corner.badge {
        draw_badges(p, rect.x, rect.y + rect.h / 2, &looks.badges, &looks.top, badge_style(p.s));
    }
    if let Some((title, rect)) = &corner.title {
        p.text.draw(p.c, title, rect.x, rect.y, small(p.s), gold);
    }
    if let (Some(pin), Some(rect)) = (&looks.pin, corner.pin) {
        draw_pin(p.c, rect.x, rect.y, pin, p.s.0);
    }
    for (line, rect) in &corner.notes {
        p.text.draw(p.c, line, rect.x, rect.y, small(p.s), muted);
    }
    // the small values
    for (value, word, value_rect, word_rect) in &corner.numbers {
        p.text_right(value_rect.right(), value_rect.y, value_rect.w, value, value_style(p.s), text_ink);
        p.text_left(*word_rect, word, word_style(p.s), muted);
    }
}
