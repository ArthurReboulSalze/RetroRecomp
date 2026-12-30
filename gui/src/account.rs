//! The player's corner of the header (gui_account.py, gui_window.layout_header): the portrait, the pseudonym in its shop
//! style with the badge shown, the title and its pin, the place, coins and what waits, and the Leaderboard and Sign in /
//! Sign out buttons; and the shop's header band behind it all. The account itself is the converter's
//! (ui_bridge_online.player_view): this module keeps its last view and draws it.

use crate::app::Ui;
use crate::gfx::{Image, Rect};
use crate::i18n::Arg;
use crate::json::Json;
use crate::looks::{compact_number, draw_badges, draw_pin, effect_picture, effect_spot, ink_on, paint_band, portrait, shift_of, title_in, Face, Hold, Looks, PIN_SIZE};
use crate::name_looks::{draw_name, Clock};
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};
use crate::view::Target;

/// The shop's header bands wait for new pictures (Arthur, 13 December 2026): the header stays plain. Their drawing and the site's
/// data stay, `true` brings them back.
const HEADER_BANDS: bool = false;
/// The portrait's side in the band: with its shop frame, and alone (a bare disc looks larger than the same room framed).
const FRAMED: f32 = 56.0;
const BARE: f32 = 50.0;
/// The name takes the largest of these sizes (points) that fits whole: it is the first thing read there (a fifth less since
/// 14 December 2026, the owner's eye).
const NAME_SIZES: [f32; 6] = [13.6, 13.0, 12.0, 11.0, 10.0, 9.0];
/// « Not signed in » is no name: no larger than this.
const SIGNED_OUT: f32 = 11.0;
/// The name's largest size when a note takes a fourth line.
const WITH_A_NOTE: f32 = 11.0;
/// The place in the leaderboard, in a medal as high as this, left of the name (Arthur, 14 December 2026: on the name's line, a
/// little larger, its ring thinner).
const MEDAL: f32 = 23.0;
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
    /// The discoveries are being counted, for a send or an export.
    pub fn counting(&self) -> bool {
        self.sending.iter().any(|key| key == "knowledge_counting")
    }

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

    /// The place in the leaderboard, for its medal.
    pub fn place(&self) -> Option<i64> {
        self.rank.filter(|_| self.signed && self.error.is_none() && !self.demo)
    }

    /// The small values under the title: (the value, its word), the most telling first.
    pub fn numbers(&self, ui: &Ui) -> Vec<(String, String)> {
        if !self.signed || self.error.is_some() {
            return Vec::new();
        }
        let mut numbers = Vec::new();
        if !self.demo {
            numbers.push((self.count(ui, self.total), ui.tr("account_cell_points")));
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
    /// The two buttons and nothing else (`buttons_alone`).
    pub bare: bool,
    pub portrait: Rect,
    /// The name's line (its click target), the title's and each note's: text, box.
    pub name: Rect,
    pub name_size: f32,
    pub title: Option<(String, Rect)>,
    /// The console badge right of the name, against the portrait, and the pin left of the title.
    pub badge: Option<Rect>,
    pub pin: Option<Rect>,
    pub notes: Vec<(String, Rect)>,
    /// The place in its medal, left of the name.
    pub medal: Option<(String, Rect)>,
    /// The small values on one line under them: the value, its word, the box of each.
    pub numbers: Vec<(String, String, Rect, Rect)>,
    pub board: Rect,
    pub sign: Rect,
    /// The trophy's picture on the Leaderboard button, at its drawn size.
    pub trophy: i32,
    /// Nothing was left out or cut for want of room.
    pub whole: bool,
    /// The name and the lines under it still have a fair room, shortened or not: the tiles may keep their words.
    pub fair: bool,
}

pub fn button_style(s: Scale) -> Style {
    Style::ui(s.pt(9.0))
}

/// The least room of a shortened corner beside tiles that keep their words.
const FAIR_ROOM: f32 = 150.0;

fn badge_style(s: Scale) -> Style {
    Style::bold(s.pt(6.0))
}

fn small(s: Scale) -> Style {
    Style::ui(s.pt(8.0))
}

fn value_style(s: Scale) -> Style {
    Style::bold(s.pt(8.0))
}

fn medal_style(s: Scale) -> Style {
    Style::bold(s.pt(9.0))
}

fn word_style(s: Scale) -> Style {
    Style::ui(s.pt(7.5))
}

impl Corner {
    /// Everything left of the portrait: the lines' boxes and the values'.
    fn words(&self) -> impl Iterator<Item = Rect> + '_ {
        std::iter::once(self.name).chain(self.title.iter().map(|(_, rect)| *rect)).chain(self.notes.iter().map(|(_, rect)| *rect))
            .chain(self.badge).chain(self.pin).chain(self.medal.iter().map(|(_, rect)| *rect)).chain(self.numbers.iter().flat_map(|(_, _, value, word)| [*value, *word]))
    }

    /// The middle of the first two lines' height: the name's with its place, then the title's, or what stands under the name without one.
    pub fn first_lines(&self) -> i32 {
        if self.bare {
            return (self.board.y + self.sign.bottom()) / 2;
        }
        let second = self.title.as_ref().map(|(_, rect)| *rect).or(self.pin).or(self.numbers.first().map(|(_, _, value, _)| *value))
            .or(self.notes.first().map(|(_, rect)| *rect));
        let top = self.medal.as_ref().map_or(self.name.y, |(_, rect)| rect.y.min(self.name.y));
        (top + second.map_or(self.name.bottom(), |rect| rect.bottom())) / 2
    }

    /// Where the lines between two heights begin: the portrait without any.
    pub fn left_beside(&self, top: i32, bottom: i32) -> i32 {
        if self.bare {
            return self.board.x;
        }
        self.words().filter(|rect| rect.y < bottom && rect.bottom() > top).map(|rect| rect.x).min().unwrap_or(self.portrait.x).min(self.portrait.x)
    }

    /// Where the corner begins: the tagline stops before it.
    pub fn left(&self) -> i32 {
        if self.bare {
            return self.board.x;
        }
        self.words().map(|rect| rect.x).min().unwrap_or(self.portrait.x).min(self.portrait.x)
    }
}

/// The portrait's diameter, its shop frame (when it has one) taking FRAMED, and the room the frame's ring takes on each side.
/// (« Moderne » has less room for both.)
pub fn portrait_size(s: Scale, hole: Option<f64>, (framed, bare): (f32, f32)) -> (i32, i32) {
    let full = s.px(framed);
    let fitted = hole.and_then(|hole| {
        (s.px(16.0)..=full).rev().find_map(|size| crate::looks::frame_side(hole, size).filter(|side| *side <= full).map(|side| (size, (side - size) / 2)))
    });
    fitted.unwrap_or((s.px(bare), 0))
}

/// The Leaderboard and Sign in buttons alone, one over the other at the right: the corner of the upright window (view.rs, `narrow`).
pub fn buttons_alone(ui: &Ui, text: &mut Text, s: Scale, header: Rect, divider: i32) -> Corner {
    let mut corner = Corner { bare: true, ..Corner::default() };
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
    corner
}

/// The corner's parts, right to left from the divider: the two buttons, the portrait, then, against it and right-aligned, the
/// place in its medal and the name with its badge; the pin and the title; the small values on one line; then a note (Arthur's
/// mock-up, 14 Dec 2026). `left` is where the band's tiles end: nothing reaches it.
pub fn layout(ui: &Ui, text: &mut Text, s: Scale, header: Rect, divider: i32, left: i32) -> Corner {
    let mut corner = buttons_alone(ui, text, s, header, divider);
    corner.bare = false;
    let player = &ui.player;
    let (size, ring) = portrait_size(s, player.frame.as_ref().filter(|_| player.signed).map(|(_, hold)| hold.hole), (FRAMED, BARE));
    let account = corner.board.x - s.px(12.0) - ring;
    corner.portrait = Rect::new(account - size, header.y + (header.h - size) / 2, size, size);
    let text_right = corner.portrait.x - s.px(8.0) - ring;
    let room = (text_right - left - s.px(16.0)).max(0);
    let name = player.shown_name(ui);
    let name_font = |size: f32| Style::bold(s.pt(size));
    // the badge stands between the name and the portrait (Arthur, 14 Dec 2026), its « 1 » overhanging its right corner
    let looks = if player.signed { player.looks.clone() } else { Looks::default() };
    let badges = if looks.badges.is_empty() { 0 } else { crate::looks::badges_width(text, &looks.badges, badge_style(s), s.0) };
    let marked = looks.badges.iter().any(|badge| looks.top.contains(&badge.id));
    let overhang = if marked { s.px(4.0) } else { 0 };
    let badge_room = if badges == 0 { 0 } else { badges + overhang + s.px(6.0) };
    let place = player.place().map(|place| place.to_string());
    let medal = place.as_ref().map_or(0, |place| s.px(MEDAL).max(text.width(place, medal_style(s)) + s.px(10.0)));
    let medal_room = if medal > 0 { medal + s.px(6.0) } else { 0 };
    let smallest = NAME_SIZES[NAME_SIZES.len() - 1];
    let least_name = (text.width(&name, name_font(smallest)) + badge_room + medal_room).min(s.px(IDENTITY_WIDTH));
    // under the title, on one line, the points, the coins and what waits: as many as fit the room whole
    let (value_font, word_font) = (value_style(s), word_style(s));
    let (word_gap, apart) = (s.px(4.0), s.px(9.0));
    let mut numbers: Vec<(String, String, i32, i32)> = player.numbers(ui).into_iter()
        .map(|(value, word)| { let widths = (text.width(&value, value_font), text.width(&word, word_font)); (value, word, widths.0, widths.1) }).collect();
    let wide = |numbers: &[(String, String, i32, i32)]| numbers.iter().map(|(_, _, value, word)| value + word_gap + word + apart).sum::<i32>() - apart;
    corner.whole = room >= least_name;
    corner.fair = room >= s.px(FAIR_ROOM);
    while !numbers.is_empty() && wide(&numbers) > room {
        numbers.pop();
        corner.whole = false;
    }
    let room = room.min(s.px(IDENTITY_WIDTH));
    let name_room = (room - badge_room - medal_room).max(0);
    // a line under the values (the pseudonym's hint) needs the height a large name takes
    let mut notes: Vec<String> = player.notes(ui).iter().flat_map(|note| if player.signed {
        note.split(char::from(10)).map(|line| text.elide(line, room, small(s))).collect()
    } else {
        crate::wall_draw::clamp_lines(text, note, room, small(s), 2)        // the invitation has the room of the title and the values
    }).collect();
    let most = if !player.signed { SIGNED_OUT } else if notes.is_empty() || numbers.is_empty() { NAME_SIZES[0] } else { WITH_A_NOTE };
    corner.name_size = NAME_SIZES.into_iter().filter(|size| *size <= most)
        .find(|size| text.width(&name, name_font(*size)) <= name_room).unwrap_or(smallest);
    let name_font = name_font(corner.name_size);
    // the title's line: the pin, the title
    let title = if player.signed { title_in(&player.title, &ui.language) } else { String::new() };
    let small_font = small(s);
    let pin = if looks.pin.is_some() { s.px(PIN_SIZE) } else { 0 };
    let between = s.px(6.0);
    let marks = if pin > 0 { pin + between } else { 0 };
    let full_title = title;
    let title = text.elide(&full_title, (room - marks).max(0), small_font);
    corner.whole &= title == full_title;
    let second = !title.is_empty() || marks > 0;
    let (name_h, line_h, gap) = (text.line_height(name_font), text.line_height(small_font), s.px(2.0));
    // the name's line is as high as the medal beside a small name
    let first_h = name_h.max(if medal > 0 { s.px(MEDAL) } else { 0 });
    let second_h = if second { line_h.max(pin) + gap } else { 0 };
    let row_h = text.line_height(value_font).max(text.line_height(word_font));
    let third_h = if numbers.is_empty() { 0 } else { row_h + gap };
    // the header holds so many lines: the last notes go first
    let tall = |notes: usize| first_h + second_h + third_h + notes as i32 * (line_h + gap);
    while !notes.is_empty() && tall(notes.len()) > header.h {
        notes.pop();
    }
    let mut y = header.y + (header.h - tall(notes.len())) / 2;
    let name_w = text.width(&name, name_font).min(name_room);
    // close to the title's line, which it names
    let low = if second { gap } else { 0 };
    let top = y + low + (first_h - name_h) / 2;
    corner.name = Rect::new(text_right - badge_room - name_w, top, name_w, name_h);
    if badges > 0 {
        corner.badge = Some(Rect::new(text_right - overhang - badges, top, badges, name_h));
    }
    if let Some(place) = place {
        let side = s.px(MEDAL);
        corner.medal = Some((place, Rect::new(corner.name.x - s.px(6.0) - medal, y + low + (first_h - side) / 2, medal, side)));
    }
    y += first_h + gap;
    if second {
        let (h, mut x) = (second_h - gap, text_right);
        if !title.is_empty() {
            let width = text.width(&title, small_font);
            x -= width;
            corner.title = Some((title, Rect::new(x, y + (h - line_h) / 2, width, line_h)));
            x -= between;
        }
        if pin > 0 {
            corner.pin = Some(Rect::new(x - pin, y + (h - pin) / 2, pin, pin));
        }
        y += second_h;
    }
    let mut x = text_right - wide(&numbers).max(0);
    for (value, word, value_w, word_w) in numbers {
        corner.numbers.push((value, word, Rect::new(x, y, value_w, row_h), Rect::new(x + value_w + word_gap, y, word_w, row_h)));
        x += value_w + word_gap + word_w + apart;
    }
    y += third_h;
    for note in notes {
        let width = text.width(&note, small_font);
        corner.notes.push((note, Rect::new(text_right - width, y, width, line_h)));
        y += line_h + gap;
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
    if corner.bare {
        return None;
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

/// How far an animation `seconds` long is, the pointer over the portrait for `over` seconds: it plays under the pointer only,
/// from its start, over and over (Arthur, 14 December 2026: never by itself).
pub fn effect_at(over: f32, seconds: f32) -> f32 {
    (over % seconds) / seconds
}

impl Corner {
    /// What a frame of the portrait's animation draws again: the portrait, its frame and the ring around them.
    pub fn effect_place(&self, ui: &Ui, s: Scale) -> Rect {
        let side = ui.player.drawn.as_ref().map_or(self.portrait.w, |(_, image)| image.width as i32).max(self.portrait.w) + 2 * s.px(8.0);
        let (cx, cy) = self.portrait.centre();
        Rect::new(cx - side / 2, cy - side / 2, side, side)
    }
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

/// The portrait in its frame, made once at its size, and the animation bought in the shop over it.
pub fn paint_portrait(ui: &mut Ui, corner: &Corner, p: &mut Paint) {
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
    // the animation bought in the shop, over the portrait's circle
    if let (Some((effect, progress)), Some((_, image))) = (ui.portrait_play(), &ui.player.drawn) {
        let (d, dx, dy) = effect_spot(image.width as i32, size, ui.player.frame.as_ref().map(|(_, hold)| *hold));
        let (cx, cy) = corner.portrait.centre();
        let picture = effect_picture(effect, d, progress, p.s.0);
        p.c.image(&picture, cx + dx - picture.width as i32 / 2, cy + dy - picture.height as i32 / 2);
    }
}

/// The corner: buttons, portrait, the name in its style with its badge, the title with its pin, the score.
pub fn paint(ui: &mut Ui, corner: &Corner, ink: (u32, u32, u32), clock: Clock, p: &mut Paint) {
    let (text_ink, muted, gold) = ink;
    let shown_name = ui.player.shown_name(ui);
    for (btn, rect, label) in [(crate::view::Btn::Board, corner.board, ui.tr("leaderboard")),
                               (crate::view::Btn::Sign, corner.sign, ui.tr(if ui.player.signed { "account_sign_out" } else { "account_sign_in" }))] {
        let target = Target::Button(btn);
        let enabled = ui.enabled(btn);
        let state = State { hover: ui.hover == Some(target), pressed: ui.pressed == Some(target) && ui.hover == Some(target), disabled: !enabled, keyed: false };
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
    if corner.bare {
        ui.names.corner = Vec::new();
        return;
    }
    paint_portrait(ui, corner, p);
    let player = &ui.player;
    // the name, in its style, its badge; the pin and the title under it
    let style = Style::bold(p.s.pt(corner.name_size));
    let name = p.text.elide(&shown_name, corner.name.w.max(1), style);
    let looks = if player.signed { player.looks.over(p.pal.header) } else { Looks::default() };
    let mut live = Vec::new();
    draw_name(p.c, p.text, &name, (corner.name.x, corner.name.y), style, text_ink, looks.name_style, p.s.0, clock, &mut live);
    ui.names.corner = live;
    if let Some(rect) = corner.badge {
        draw_badges(p, rect.x, rect.y + rect.h / 2, &looks.badges, &looks.top, badge_style(p.s));
    }
    if let Some((title, rect)) = &corner.title {
        p.text.draw(p.c, title, rect.x, rect.y, small(p.s), gold);
    }
    if let (Some(pin), Some(rect)) = (&looks.pin, corner.pin) {
        draw_pin(p.c, rect.x, rect.y, pin, p.s.0, p.pal.header);
    }
    for (line, rect) in &corner.notes {
        p.text.draw(p.c, line, rect.x, rect.y, small(p.s), muted);
    }
    // the place, in its medal
    if let Some((place, rect)) = &corner.medal {
        let thick = p.px(1.0).max(1);
        p.c.round_rect(*rect, rect.h / 2, gold);
        p.c.round_rect(rect.inset(thick, thick), rect.h / 2 - thick, p.pal.header);
        p.text_centred(*rect, place, medal_style(p.s), gold);
    }
    // the small values
    for (value, word, value_rect, word_rect) in &corner.numbers {
        p.text_right(value_rect.right(), value_rect.y, value_rect.w, value, value_style(p.s), text_ink);
        p.text_left(*word_rect, word, word_style(p.s), muted);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_portrait_plays_from_its_start_and_without_end_under_the_pointer() {
        for seconds in [1.4f32, 2.0, 5.0] {
            assert_eq!(effect_at(0.0, seconds), 0.0);
            assert!((effect_at(seconds / 2.0, seconds) - 0.5).abs() < 0.001 && effect_at(seconds + 0.1, seconds) < 0.1, "then again");
            assert!((0..100).all(|tenth| (0.0..1.0).contains(&effect_at(tenth as f32 / 10.0, seconds))));
        }
    }
}
