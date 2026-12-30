//! The leaderboard window (gui_leaderboard.py, design « Marches »): the first three on rounded steps that rise one after
//! the other, each with the player's portrait (and shop frame) and a crown; the others as pill rows with their gems and
//! points; the player's own row pinned at the foot while it is out of view, with how far the next place is. All time or this
//! month. What players equip in the site's shop shows as there. The ranking and its pictures are the converter's
//! (ui_bridge_online.op_board, board_data.py): they come as `board` events; this window draws them.

use crate::gfx::{Image, Rect};
use crate::i18n::{Arg, Strings};
use crate::json::Json;
use crate::looks::{shift_of, Hold, badges_width, compact_number, draw_badges, draw_pin, draw_rank_mark, effect_picture, effect_spot, portrait, title_in, Effect, Face, Looks,
                   PIN_SIZE};
use crate::name_looks::{draw_name, Clock, LiveName};
use crate::paint::{thumb, Look, Paint, State};
use crate::raster::{Fill, Pic};
use crate::text::Style;
use crate::theme::{mix, Rgb};
use std::collections::HashMap;
use std::time::Instant;
use winit::keyboard::{Key, NamedKey};

const SILVER: Rgb = 0xc9ced6;
const BRONZE: Rgb = 0xc58a4a;
/// The podium portraits' radius at 96 dpi, by place; the room between a portrait and its step; a frame's box.
const PORTRAIT: [f32; 3] = [36.0, 30.0, 30.0];
const GAP: f32 = 6.0;
const FRAMED_BOX: f32 = 1.4;
/// The steps' heights at 96 dpi; above the tallest: name, badge, crown, portrait.
const STEP: [f32; 3] = [98.0, 80.0, 66.0];
/// What stands over a step, from its top: a gap, the points, the title, the badge and the name (the site's order, Arthur, 15 December 2026).
const UNDER: f32 = 8.0 + POINTS + TITLE + BADGE + NAME;
const POINTS: f32 = 19.0;
const TITLE: f32 = 18.0;
const BADGE: f32 = 23.0;
const NAME: f32 = 20.0;
/// The crown over a portrait, its gap included.
const CROWN: f32 = 20.0;
const RISE: f32 = 0.6;
const DELAY: [f32; 3] = [0.36, 0.18, 0.0];
const ROW: f32 = 32.0;
const HEADING: f32 = 24.0;
/// The ranking's columns: key, caption, width at 96 dpi (0: the player's, the rest), right-aligned.
const COLUMNS: [(&str, &str, f32, bool); 7] = [("rank", "leaderboard_rank", 50.0, false), ("player", "leaderboard_player", 0.0, false),
                                               ("games", "leaderboard_games", 64.0, true), ("gold", "class_gold", 70.0, false),
                                               ("platinum", "class_platinum", 86.0, false), ("diamond", "class_diamond", 86.0, false),
                                               ("points", "leaderboard_points", 84.0, true)];
/// Their widths in an upright window: the gems' captions are the gems alone.
const UPRIGHT: [f32; 7] = [42.0, 0.0, 58.0, 48.0, 48.0, 48.0, 74.0];
const GEMS: [&str; 3] = ["gold", "platinum", "diamond"];

pub struct Entry {
    pub rank: Option<i64>,
    pub name: String,
    pub total: i64,
    pub games: i64,
    /// The player shares their numbers (else « – », never a 0 that reads as « converted nothing »).
    pub shared: bool,
    pub counts: [i64; 3],
    pub title: Json,
    pub looks: Looks,
    pub portrait: Option<String>,
    pub frame: Option<(String, Hold)>,
    pub shift: [f64; 2],
}

impl Entry {
    fn from_json(value: &Json) -> Entry {
        let counts = value.get("counts");
        let frame = value.get("frame");
        Entry {
            rank: value.get("rank").opt_num().map(|rank| rank as i64),
            name: value.get("name").str().to_string(),
            total: value.get("total").num() as i64,
            games: value.get("games").num() as i64,
            shared: value.get("shared").bool(),
            counts: GEMS.map(|gem| counts.get(gem).num() as i64),
            title: value.get("title").clone(),
            looks: Looks::from_json(value.get("looks")),
            portrait: value.get("portrait").opt_str().map(str::to_string),
            frame: frame.get("key").opt_str().map(|key| (key.to_string(), Hold::from_json(frame))),
            shift: shift_of(value),
        }
    }
}

/// Where the player stands against the place above (gui_leaderboard.next_place).
pub enum Place {
    First(usize),
    Behind { index: usize, gap: i64, above: usize, share: f32 },
}

impl Place {
    fn index(&self) -> usize {
        match self {
            Place::First(index) | Place::Behind { index, .. } => *index,
        }
    }
}

pub fn next_place(entries: &[Entry], mine: Option<&str>) -> Option<Place> {
    let mine = mine.filter(|name| !name.is_empty())?;
    let index = entries.iter().position(|entry| entry.name == mine)?;
    if index == 0 || entries[index].rank == Some(1) {
        return Some(Place::First(index));
    }
    let (me, above) = (&entries[index], &entries[index - 1]);
    let below = entries.get(index + 1).map_or(0, |entry| entry.total);
    let share = (me.total - below) as f32 / (above.total - below).max(1) as f32;
    Some(Place::Behind { index, gap: (above.total - me.total + 1).max(1), above: index - 1, share: share.clamp(0.0, 1.0) })
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Hit {
    Month,
    All,
    Rules,
    Close,
    Bar,
    Rows,
    Podium(usize),
}

pub enum Ask {
    Nothing,
    Redraw,
    Load(&'static str),
    Close,
}

pub struct Board {
    pub ticket: u64,
    pub period: &'static str,
    pub mine: Option<String>,
    pub signed: bool,
    pub entries: Vec<Entry>,
    /// What the line under the title says: loading, a kept board's date, the preview, an error; empty otherwise.
    pub note: String,
    /// The player's line under the card, when their row is not in the list.
    pub you: String,
    pub pictures: HashMap<String, Image>,
    /// The podium's portraits as drawn: (key or place, size) → picture.
    drawn: HashMap<(String, i32), Image>,
    gems: Vec<Option<Image>>,
    trophy: Option<Image>,
    pub first: usize,
    opened: Instant,
    pub rules_open: bool,
    hover: Option<Hit>,
    effect: Option<(usize, Instant)>,
    // where things were drawn
    frame: Rect,
    month: Rect,
    all: Rect,
    rules: Rect,
    close: Rect,
    rows: Rect,
    bar: Rect,
    shown: usize,
    row_h: i32,
    columns: [(i32, i32); 7],
    spots: Vec<(usize, Rect)>,
    /// The names on view that move, as last drawn (names_app.rs).
    pub live: std::cell::RefCell<Vec<LiveName>>,
}

impl Board {
    pub fn new(assets: &std::path::Path) -> Board {
        let read = |name: &str| std::fs::read(assets.join(name)).ok().and_then(|file| crate::png::decode(&file));
        Board {
            ticket: 0, period: "all", mine: None, signed: false, entries: Vec::new(), note: String::new(), you: String::new(),
            pictures: HashMap::new(), drawn: HashMap::new(), gems: GEMS.iter().map(|gem| read(&format!("board-gem-{gem}.png"))).collect(),
            trophy: read("board-trophy.png"), first: 0, opened: Instant::now(), rules_open: false, hover: None, effect: None,
            frame: Rect::default(), month: Rect::default(), all: Rect::default(), rules: Rect::default(), close: Rect::default(),
            rows: Rect::default(), bar: Rect::default(), shown: 0, row_h: 1, columns: [(0, 0); 7], spots: Vec::new(), live: Default::default(),
        }
    }

    /// Take a `board` event of the current load; false when it belongs to an older one.
    pub fn take(&mut self, event: &Json, strings: &Strings, language: &str) -> bool {
        if event.get("ticket").num() as u64 != self.ticket {
            return false;
        }
        let read = |path: &Json| path.opt_str().and_then(|path| std::fs::read(path).ok()).and_then(|file| crate::png::decode(&file));
        for (key, path) in event.get("pictures").obj() {
            if let Some(image) = read(path) {
                self.pictures.insert(key.clone(), image);
                // the podium's faces already drawn (the silhouette of a portrait still downloading, a frame not there yet) are
                // drawn again with it: they are cached under their portrait and place, never under this picture's own key
                // (the third place showed the silhouette until the board was closed and opened again, 9 Dec 2026)
                self.drawn.clear();
            }
        }
        // when a kept board was fetched, in this PC's time (the converter writes it: figures alone, the same in every language)
        let when = |value: &Json| Arg::S(value.str().to_string());
        match event.get("kind").str() {
            "stale" => self.note = strings.f("leaderboard_stale", &[("date", when(event.get("date")))]),
            "pictures" => {}
            kind => {
                let again = !self.entries.is_empty();
                if let Some(error) = event.get("error").opt_str() {
                    self.note = error.to_string();
                    self.entries.clear();
                } else {
                    self.entries = event.get("entries").arr().iter().map(Entry::from_json).collect();
                    self.note = if kind == "kept" {
                        strings.f("leaderboard_kept", &[("date", when(event.get("date")))])
                    } else if event.get("demo").bool() {
                        strings.t("leaderboard_demo")
                    } else if self.entries.is_empty() {
                        strings.t("leaderboard_empty")
                    } else {
                        String::new()
                    };
                }
                // a fresh board in place of a kept one: the steps do not rise again, the list stays where it was
                if !again {
                    self.first = 0;
                    self.opened = Instant::now();
                }
                let you = event.get("you");
                self.you = if kind == "kept" || next_place(&self.entries, self.mine.as_deref()).is_some() {
                    String::new()
                } else if let Some(rank) = you.get("rank").opt_num() {
                    strings.f("leaderboard_you", &[("rank", Arg::N(rank)), ("points", Arg::S(compact_number(you.get("total").num() as i64, language, 100_000)))])
                } else if self.signed {
                    strings.f("account_unranked", &[("points", Arg::S(compact_number(you.get("total").num() as i64, language, 100_000)))])
                } else {
                    String::new()
                };
            }
        }
        true
    }

    /// The steps at their full height at once (the previews).
    #[cfg(test)]
    pub fn settle(&mut self) {
        self.opened = Instant::now() - std::time::Duration::from_secs(5);
    }

    /// When to draw the window again: every 40 ms while the steps rise or a portrait animation plays; None when nothing moves.
    /// The names that move draw themselves (names_app.rs).
    pub fn tick_ms(&self) -> Option<u64> {
        (self.opened.elapsed().as_secs_f32() < DELAY[0] + RISE + 0.05 || self.effect.is_some()).then_some(40)
    }

    fn medal(&self, place: usize, gold: Rgb) -> Rgb {
        match place {
            1 => gold,
            2 => SILVER,
            _ => BRONZE,
        }
    }

    /// What stands above the tallest step (name, badge, crown, portrait and its frame), at 96 dpi.
    fn above(&self) -> f32 {
        let framed = self.entries.iter().take(3).enumerate().filter(|(_, entry)| self.frame_of(entry).is_some())
            .map(|(index, _)| 2.0 * ((PORTRAIT[index] * FRAMED_BOX).round() - PORTRAIT[index])).fold(0.0, f32::max);
        UNDER + GAP + 2.0 * PORTRAIT[0] + CROWN + framed
    }

    /// The podium's height in `room`, the ranking keeping at least its heading, four rows and its foot: the steps get
    /// shorter first; when even short steps do not fit, no podium (the rank chips keep the medals' colours).
    fn podium_height(&self, p: &Paint, room: i32) -> i32 {
        let card = p.px(12.0 + HEADING + 4.0 * ROW + 26.0 + ROW + 4.0);
        let wanted = p.px(STEP[0] + self.above());
        let least = p.px(STEP[2] * 0.6 + self.above());
        let height = wanted.min(room - card - p.px(6.0));
        if self.entries.is_empty() { p.px(60.0).min(room / 3) } else if height < least { 0 } else { height }
    }

    fn frame_of<'a>(&'a self, entry: &Entry) -> Option<(&'a Image, Hold)> {
        let (key, hold) = entry.frame.as_ref()?;
        self.pictures.get(key).map(|image| (image, *hold))
    }

    pub fn paint(&mut self, p: &mut Paint, strings: &Strings, language: &str, size: (i32, i32), clock: Clock) {
        let pal = p.pal;
        self.live.get_mut().clear();
        p.veil(size, 110);
        let width = p.px(800.0).min(size.0 - p.px(24.0));
        let height = p.px(812.0).min(size.1 - p.px(24.0));
        let frame = Rect::new((size.0 - width) / 2, (size.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.background);
        let (pad_x, pad_y) = (p.px(18.0), p.px(14.0));
        let inner = Rect::new(frame.x + pad_x, frame.y + pad_y, frame.w - 2 * pad_x, frame.h - 2 * pad_y);
        // the top: the trophy, the title, the rules' link and the state; the period's switch at the right
        let mut x = inner.x;
        if let Some(trophy) = &self.trophy {
            let h = p.px(52.0);
            let w = (trophy.width as f32 * h as f32 / trophy.height as f32).round() as i32;
            let picture = crate::png::resize(trophy, w.max(1) as usize, h as usize);
            p.c.image(&picture, x, inner.y);
            x += w + p.px(10.0);
        }
        let title = Style::bold(p.s.pt(15.0));
        let mut y = inner.y + p.px(4.0);
        p.title(&strings.t("leaderboard"), x, y, title);
        y += p.text.line_height(title);
        let body = p.ui(9.0);
        let line = p.text.line_height(body);
        let rules_words = strings.t("leaderboard_rules_link");
        let mark = p.px(14.0);
        let rules_w = mark + p.px(4.0) + p.text.width(&rules_words, body);
        self.rules = Rect::new(x, y, rules_w, line);
        let lit = self.hover == Some(Hit::Rules) || self.rules_open;
        p.note_mark(Rect::new(x, y + (line - mark) / 2, mark, mark), lit);
        let ink = if lit { pal.gold_hover } else { pal.muted };
        p.text.draw(p.c, &rules_words, x + mark + p.px(4.0), y, body, ink);
        p.c.fill(Rect::new(x + mark + p.px(4.0), y + line - p.px(2.0), rules_w - mark - p.px(4.0), 1), ink);
        y += line;
        // the period's switch: a segmented control
        let seg_style = p.ui(9.0);
        let words = [strings.t("leaderboard_month"), strings.t("leaderboard_all")];
        let seg_w: Vec<i32> = words.iter().map(|word| p.text.width(word, seg_style) + p.px(24.0)).collect();
        let seg_h = line + p.px(10.0);
        let track = Rect::new(inner.right() - seg_w.iter().sum::<i32>() - p.px(6.0), inner.y + p.px(6.0), seg_w.iter().sum::<i32>() + p.px(6.0),
                              seg_h + p.px(6.0));
        if p.modern() {
            p.boxed(track, 10.0, pal.subtle_border, pal.field);
        } else {
            p.c.round_rect(track, p.px(9.0), pal.field);
        }
        self.month = Rect::new(track.x + p.px(3.0), track.y + p.px(3.0), seg_w[0], seg_h);
        self.all = Rect::new(self.month.right(), self.month.y, seg_w[1], seg_h);
        for (rect, word, value, hit) in [(self.month, &words[0], "month", Hit::Month), (self.all, &words[1], "all", Hit::All)] {
            let chosen = self.period == value;
            if chosen {
                p.c.round_rect(rect, p.px(7.0), pal.gold);
            } else if self.hover == Some(hit) {
                p.c.round_rect(rect, p.px(7.0), pal.hover);
            }
            p.text_centred(rect, word, seg_style, if chosen { pal.gold_text } else { pal.text });
        }
        if !self.note.is_empty() {
            let room = (track.x - x - p.px(12.0)).min(p.px(420.0));
            for text in p.text.wrap(&self.note, room, body).into_iter().take(3) {
                p.text.draw(p.c, &text, x, y, body, pal.muted);
                y += line;
            }
        }
        let top_end = y.max(inner.y + p.px(52.0)) + p.px(8.0);
        // the foot: the player's line and Close
        let button_h = p.px(30.0);
        let foot_y = inner.bottom() - button_h;
        let close_w = p.text.width(&strings.t("close"), body) + p.px(36.0);
        self.close = Rect::new(inner.right() - close_w, foot_y, close_w, button_h);
        p.button(self.close, &strings.t("close"), Look::Plain, State { hover: self.hover == Some(Hit::Close), ..State::default() }, body);
        if !self.you.is_empty() {
            p.text_left(Rect::new(inner.x, foot_y, self.close.x - inner.x - p.px(12.0), button_h), &self.you, body, pal.text);
        }
        // the podium, then the card of the ranking in what is left
        let podium_h = self.podium_height(p, foot_y - p.px(10.0) - top_end);
        let podium = Rect::new(inner.x, top_end, inner.w, podium_h);
        let card = Rect::new(inner.x, podium.bottom() + p.px(6.0), inner.w, foot_y - p.px(10.0) - podium.bottom() - p.px(6.0));
        if podium_h > 0 {
            self.paint_podium(p, podium, strings, language, clock);
        } else {
            self.spots.clear();
        }
        self.paint_card(p, card, strings, language, clock);
        if self.rules_open || self.hover == Some(Hit::Rules) {
            let text = strings.t("leaderboard_rules");
            let room = p.px(420.0).min(frame.w - p.px(40.0));
            let lines = p.text.wrap(&text, room, body);
            let w = lines.iter().map(|text| p.text.width(text, body)).max().unwrap_or(0) + p.px(28.0);
            let h = lines.len() as i32 * line + p.px(20.0);
            let tip = Rect::new(self.rules.x.min(frame.right() - w - p.px(8.0)), self.rules.bottom() + p.px(6.0), w, h);
            p.card(tip, pal.border, pal.panel);
            let mut ty = tip.y + p.px(10.0);
            for text in &lines {
                p.text.draw(p.c, text, tip.x + p.px(14.0), ty, body, pal.text);
                ty += line;
            }
        }
    }

    fn paint_podium(&mut self, p: &mut Paint, area: Rect, strings: &Strings, language: &str, clock: Clock) {
        let pal = p.pal;
        self.spots.clear();
        if self.entries.is_empty() {
            if self.note.is_empty() {
                p.text_centred(area, &strings.t("leaderboard_empty"), p.ui(9.0), pal.muted);
            }
            return;
        }
        let elapsed = self.opened.elapsed().as_secs_f32();
        let step = p.px(196.0).min(area.w / 3);
        let left = area.x + (area.w - 3 * step) / 2;
        let base = area.bottom() - p.px(4.0);
        let card = pal.card;
        let shrink = ((area.h - p.px(self.above() + 4.0)) as f32 / (STEP[0] * p.s.0)).clamp(0.3, 1.0);
        for (slot, place) in [(0, 2usize), (2, 3), (1, 1)] {
            let x0 = left + slot * step + p.px(5.0);
            let x1 = x0 + step - p.px(10.0);
            let middle = (x0 + x1) / 2;
            let medal = self.medal(place, pal.gold);
            let progress = ((elapsed - DELAY[place - 1]) / RISE).clamp(0.0, 1.0);
            let eased = 1.0 - (1.0 - progress).powi(3);
            let height = ((STEP[place - 1] * shrink * p.s.0 * eased).round() as i32).max(2);
            let top = base - height;
            let rect = Rect::new(x0, top, x1 - x0, height);
            let radius = p.px(14.0).min(height / 2);
            p.c.round_rect(rect, radius, medal);
            p.c.round_rect(rect.inset(1, 1), (radius - 1).max(0), mix(card, medal, 0.10));
            p.c.round_rect(Rect::new(x0, top, x1 - x0, p.px(8.0).min(height)), p.px(4.0).min(height / 2), medal);
            // the place, at the top of its step (on one too short for the gems, in its middle)
            let gems = height >= p.px(58.0);
            let number = Style::bold(p.s.pt(15.0));
            let digits = place.to_string();
            let (w, h) = (p.text.width(&digits, number), p.text.line_height(number));
            let bar = p.px(8.0);
            let number_y = if gems { top + bar + p.px(2.0) } else { top + bar + (height - bar - h) / 2 };
            if height >= h + bar {
                p.text.draw(p.c, &digits, middle - w / 2, number_y, number, medal);
            }
            if place > self.entries.len() || progress < 0.2 {
                continue;
            }
            let entry = &self.entries[place - 1];
            if gems {
                // the three gems as one centred group, whatever their figures' widths
                let gem_font = Style::bold(p.s.pt(8.0));
                let words: Vec<String> = (0..3).map(|gem| compact_number(entry.counts[gem], language, 1_000)).collect();
                let (size, beside, between) = (p.px(15.0), p.px(4.0), p.px(12.0));
                let widths: Vec<i32> = words.iter().map(|word| size + beside + p.text.width(word, gem_font)).collect();
                let (gy, lh) = (number_y + h + p.px(10.0), p.text.line_height(gem_font));
                let mut x = middle - (widths.iter().sum::<i32>() + 2 * between) / 2;
                for gem in 0..3 {
                    if let Some(Some(picture)) = self.gems.get(gem) {
                        p.c.image(&crate::png::resize(picture, size as usize, size as usize), x, gy - size / 2);
                    }
                    p.text.draw(p.c, &words[gem], x + size + beside, gy - lh / 2, gem_font, pal.text);
                    x += widths[gem] + between;
                }
            }
            // over the step, from the top: the crown, the portrait, the name, the badge, the pin and title, the points
            let radius = p.px(PORTRAIT[place - 1]);
            let framed = self.frame_of(entry).is_some();
            let outer = if framed { (radius as f32 * FRAMED_BOX).round() as i32 } else { radius };
            // a line this player has nothing for leaves no hole: what stands over it comes down
            let title = title_in(&entry.title, language);
            let (badge, titled) = (!entry.looks.badges.is_empty(), !title.is_empty() || entry.looks.pin.is_some());
            let under = UNDER - if badge { 0.0 } else { BADGE } - if titled { 0.0 } else { TITLE };
            let centre_y = top - p.px(under + GAP) - outer;
            let face_size = 2 * radius;
            let key = (format!("{}:{}", entry.portrait.as_deref().unwrap_or(""), place), face_size);
            if !self.drawn.contains_key(&key) {
                let picture = entry.portrait.as_ref().and_then(|path| self.pictures.get(path));
                let face = match picture {
                    Some(image) => Face::Picture(image, entry.shift),
                    None => Face::Figure { disc: mix(card, medal, 0.16), figure: mix(card, medal, 0.42) },
                };
                let frame = self.frame_of(entry);
                let size = if framed { 2 * outer } else { face_size };
                let face_size = match frame {
                    Some((_, hold)) => (hold.hole * size as f64 * 1.04).round() as i32,
                    None => face_size,
                };
                let image = portrait(face, face_size, medal, frame, &pal, p.text);
                self.drawn.insert(key.clone(), image);
            }
            // where the animation goes: over the portrait's circle, which a fitted frame may hold off its own centre
            let (mut face_d, mut face_at) = (face_size, (middle, centre_y));
            if let Some(image) = self.drawn.get(&key) {
                p.c.image(image, middle - image.width as i32 / 2, centre_y - image.height as i32 / 2);
                let (d, dx, dy) = effect_spot(image.width as i32, face_size, self.frame_of(entry).map(|(_, hold)| hold));
                (face_d, face_at) = (d, (middle + dx, centre_y + dy));
            }
            // the portrait animation equipped, while the pointer is on the player's column
            if let (Some(effect), Some((spot, started))) = (entry.looks.effect, self.effect)
                && spot == place {
                let progress = started.elapsed().as_secs_f32() / effect.seconds();
                if effect == Effect::Spin || progress < 1.0 {
                    let picture = effect_picture(effect, face_d, progress.fract(), p.s.0);
                    p.c.image(&picture, face_at.0 - picture.width as i32 / 2, face_at.1 - picture.height as i32 / 2);
                }
            }
            self.spots.push((place, Rect::new(x0, area.y, x1 - x0, top - area.y)));
            crown(p, middle, centre_y - outer - p.px(4.0), place, medal);
            let inner = x1 - x0 - p.px(8.0);
            let (title_font, badge_font, name_font) = (p.ui(8.5), Style::bold(p.s.pt(7.0)), Style::bold(p.s.pt(11.0)));
            let looks = &entry.looks;
            let points = format!("{} pts", compact_number(entry.total, language, 100_000));
            let points_font = Style::bold(p.s.pt(10.0));
            let points_y = top - p.px(8.0 + POINTS / 2.0);
            let (w, lh) = (p.text.width(&points, points_font), p.text.line_height(points_font));
            p.text.draw(p.c, &points, middle - w / 2, points_y - lh / 2, points_font, pal.gold);
            let pin_room = if looks.pin.is_some() { p.px(PIN_SIZE + 4.0) } else { 0 };
            let name_y = top - p.px(under - NAME / 2.0);
            let mut line_y = name_y + p.px(NAME / 2.0);
            if badge {
                let w = badges_width(p.text, &looks.badges, badge_font, p.s.0);
                draw_badges(p, middle - w / 2, line_y + p.px(BADGE / 2.0 + 1.0), &looks.badges, &looks.top, badge_font);
                line_y += p.px(BADGE);
            }
            if titled {
                let shown = if title.is_empty() { String::new() } else { p.text.elide(&title, (inner - pin_room).max(0), title_font) };
                let total = pin_room + p.text.width(&shown, title_font);
                let (mut x, y) = (middle - total / 2, line_y + p.px(TITLE / 2.0 + 1.0));
                if let Some(pin) = &looks.pin {
                    draw_pin(p.c, x, y - p.px(PIN_SIZE) / 2, pin, p.s.0, pal.card);
                    x += pin_room;
                }
                let lh = p.text.line_height(title_font);
                p.text.draw(p.c, &shown, x, y - lh / 2, title_font, mix(pal.muted, pal.gold, 0.45));
            }
            let name = if entry.name.is_empty() { strings.t("leaderboard_anonymous") } else { entry.name.clone() };
            let name = p.text.elide(&name, inner, name_font);
            let (w, lh) = (p.text.width(&name, name_font), p.text.line_height(name_font));
            draw_name(p.c, p.text, &name, (middle - w / 2, name_y - lh / 2), name_font, pal.text, looks.over(pal.card).name_style, p.s.0, clock,
                      &mut self.live.borrow_mut());
        }
    }

    fn paint_card(&mut self, p: &mut Paint, card: Rect, strings: &Strings, language: &str, clock: Clock) {
        let pal = p.pal;
        if card.h < p.px(60.0) {
            return;
        }
        if p.modern() {
            p.boxed(card, 14.0, pal.subtle_border, pal.card);
        } else {
            p.c.round_rect(card, p.px(16.0), pal.card);
        }
        let inner = Rect::new(card.x + p.px(8.0), card.y + p.px(6.0), card.w - p.px(16.0), card.h - p.px(12.0));
        let bar_w = p.px(10.0);
        let list_w = inner.w - bar_w - p.px(4.0);
        // the columns: fixed ones, the player's takes the rest
        let usual = COLUMNS.map(|(_, _, w, _)| w);
        let taken = |widths: &[f32; 7]| widths.iter().map(|w| p.px(*w)).sum::<i32>();
        let upright = list_w - taken(&usual) < p.px(160.0);
        let widths = if upright { UPRIGHT } else { usual };
        let rest = (list_w - taken(&widths)).max(p.px(if upright { 110.0 } else { 160.0 }));
        let mut x = 0;
        for (index, w) in widths.into_iter().enumerate() {
            let w = if w == 0.0 { rest } else { p.px(w) };
            self.columns[index] = (inner.x + x, w);
            x += w;
        }
        let heading_h = p.px(HEADING);
        let small_bold = Style::bold(p.s.pt(8.0));
        for (index, (key, caption, _, right)) in COLUMNS.iter().enumerate() {
            let (left, w) = self.columns[index];
            let text = strings.t(caption);
            let lh = p.text.line_height(small_bold);
            let y = inner.y + (heading_h - lh) / 2;
            if let Some(gem) = GEMS.iter().position(|gem| gem == key) {
                let mut gx = left + p.px(8.0);
                if let Some(Some(picture)) = self.gems.get(gem) {
                    let size = p.px(15.0);
                    p.c.image(&crate::png::resize(picture, size as usize, size as usize), gx, inner.y + (heading_h - size) / 2);
                    gx += p.px(17.0);
                }
                if !upright {
                    p.text.draw(p.c, &text, gx, y, small_bold, pal.muted);
                }
            } else if *right {
                p.text_right(left + w - p.px(10.0), y, w, &text, small_bold, pal.muted);
            } else {
                p.text.draw(p.c, &text, left + p.px(10.0), y, small_bold, pal.muted);
            }
        }
        // the pinned foot: the player's row while it is out of view, and how far the next place is
        let row_h = p.px(ROW);
        self.row_h = row_h;
        let place = next_place(&self.entries, self.mine.as_deref());
        let rows_top = inner.y + heading_h;
        let mut rows_h = inner.bottom() - rows_top;
        let foot_line = p.px(26.0);
        if place.is_some() {
            rows_h -= foot_line;
        }
        let mut shown = (rows_h / row_h).max(1) as usize;
        let visible = place.as_ref().is_none_or(|place| place.index() >= self.first && place.index() < self.first + shown);
        if !visible {
            rows_h -= row_h + p.px(4.0);
            shown = (rows_h / row_h).max(1) as usize;
        }
        self.shown = shown;
        self.first = self.first.min(self.entries.len().saturating_sub(shown));
        self.rows = Rect::new(inner.x, rows_top, list_w, rows_h);
        self.bar = Rect::new(inner.x + list_w + p.px(4.0), rows_top, bar_w, rows_h);
        let mine = self.mine.clone();
        for (offset, index) in (self.first..self.entries.len()).take(shown + 1).enumerate() {
            let top = rows_top + offset as i32 * row_h;
            if top >= self.rows.bottom() {
                break;
            }
            let clip = self.rows;
            let mut layer = |p: &mut Paint| self.paint_pill(p, top, index, mine.as_deref(), strings, language, clock);
            clip_paint(p, clip, &mut layer);
        }
        if self.entries.len() > shown {
            p.scrollbar(self.bar, self.first as f32, shown as f32, self.entries.len() as f32, self.hover == Some(Hit::Bar));
        }
        if let Some(place) = place {
            let mut top = self.rows.bottom();
            if !visible {
                p.c.fill(Rect::new(inner.x + p.px(8.0), top + p.px(1.0), list_w - p.px(16.0), 1), pal.subtle_border);
                let index = place.index();
                self.paint_pill(p, top + p.px(4.0), index, mine.as_deref(), strings, language, clock);
                top += row_h + p.px(4.0);
            }
            let middle = top + p.px(12.0);
            let left = self.columns[1].0 + p.px(10.0);
            let (text, share) = match place {
                Place::First(_) => (strings.t("leaderboard_first"), 1.0),
                Place::Behind { gap, above, share, .. } => {
                    let entry = &self.entries[above];
                    let name = if entry.name.is_empty() { strings.t("leaderboard_anonymous") } else { entry.name.clone() };
                    (strings.f("leaderboard_next", &[("points", Arg::S(compact_number(gap, language, 100_000))), ("name", Arg::S(name)),
                                                     ("rank", Arg::N(entry.rank.unwrap_or(0) as f64))]), share)
                }
            };
            let (bar, h) = (p.px(170.0), p.px(6.0));
            p.c.round_rect(Rect::new(left, middle - h / 2, bar, h), h / 2, pal.field);
            p.c.round_rect(Rect::new(left, middle - h / 2, ((bar as f32 * share) as i32).max(h), h), h / 2, pal.gold);
            let small = p.ui(8.0);
            let lh = p.text.line_height(small);
            let room = inner.right() - (left + bar + p.px(12.0));
            p.text_left(Rect::new(left + bar + p.px(12.0), middle - lh / 2, room, lh), &text, small, pal.muted);
        }
    }

    /// One ranking row as a pill: the rank chip (the medal's colour for the first three), the name in its style with the
    /// badge, the pin and the title, then games, the three gems and the points. The player's own row is gold-rimmed.
    #[allow(clippy::too_many_arguments)]
    fn paint_pill(&self, p: &mut Paint, top: i32, index: usize, mine: Option<&str>, strings: &Strings, language: &str, clock: Clock) {
        let pal = p.pal;
        let entry = &self.entries[index];
        let row_h = self.row_h;
        let pad = p.px(3.0);
        let middle = top + row_h / 2;
        let you = mine.is_some_and(|mine| !mine.is_empty() && mine == entry.name);
        let (left, right) = (self.rows.x + p.px(4.0), self.rows.right() - p.px(4.0));
        let pill = Rect::new(left, top + pad, right - left, row_h - 2 * pad);
        if you {
            p.c.round_rect(pill, pill.h / 2, pal.gold);
            p.c.round_rect(pill.inset(1, 1), pill.h / 2 - 1, pal.selected);
        } else if index % 2 == 1 {
            p.c.round_rect(pill, pill.h / 2, pal.card2);
        }
        let colour = if you { pal.gold_hover } else { pal.text };
        let medal = entry.rank.filter(|rank| (1..=3).contains(rank)).map(|rank| self.medal(rank as usize, pal.gold));
        // the rank: a disc in the medal's colour (a quieter gold for the rest, the full one for the player's own row) with the
        // number knocked out of it, so the row shows through the digits
        let chip = Rect::new(self.columns[0].0 + p.px(8.0), middle - p.px(10.0), p.px(34.0), p.px(20.0));
        let rank = entry.rank.map_or(String::new(), |rank| rank.to_string());
        let disc = medal.unwrap_or(if you { pal.gold } else { mix(pal.card, pal.gold, 0.55) });
        if !rank.is_empty() {
            draw_rank_mark(p, chip.centre(), chip.h, &rank, disc);
        }
        // the name where its column's caption starts, then the badge, the pin and the title
        let (name_left, name_w) = self.columns[1];
        let (x0, x_end) = (name_left + p.px(10.0), name_left + name_w - p.px(8.0));
        let (name_font, small, badge_font) = (Style::bold(p.s.pt(9.0)), p.ui(8.0), Style::bold(p.s.pt(7.0)));
        let looks = &entry.looks;
        let title = title_in(&entry.title, language);
        let badge_room = if looks.badges.is_empty() { 0 } else { badges_width(p.text, &looks.badges, badge_font, p.s.0) + p.px(6.0) };
        let extra = if looks.pin.is_some() { p.px(PIN_SIZE + 4.0) } else { 0 };
        let tail = if title.is_empty() && extra == 0 { 0 } else { p.px(140.0).min(extra + p.text.width(&title, small) + p.px(10.0)) };
        let name = if entry.name.is_empty() { strings.t("leaderboard_anonymous") } else { entry.name.clone() };
        let name = p.text.elide(&name, (x_end - x0 - badge_room - tail).max(p.px(40.0)), name_font);
        let lh = p.text.line_height(name_font);
        let used = draw_name(p.c, p.text, &name, (x0, middle - lh / 2), name_font, colour, looks.over(pal.card).name_style, p.s.0, clock,
                             &mut self.live.borrow_mut());
        let mut x = x0 + used + p.px(6.0);
        if !looks.badges.is_empty() {
            x += draw_badges(p, x, middle, &looks.badges, &looks.top, badge_font) + p.px(4.0);
        }
        if !title.is_empty() || looks.pin.is_some() {
            x += p.px(6.0);
            if let Some(pin) = &looks.pin {
                draw_pin(p.c, x, middle - p.px(PIN_SIZE) / 2, pin, p.s.0, pal.card);
                x += p.px(PIN_SIZE + 4.0);
            }
            if !title.is_empty() && x < x_end {
                let lh = p.text.line_height(small);
                p.text_left(Rect::new(x, middle - lh / 2, x_end - x, lh), &title, small, pal.muted);
            }
        }
        let body = p.ui(9.0);
        let lh = p.text.line_height(body);
        let (games_left, games_w) = self.columns[2];
        let games = if entry.shared { compact_number(entry.games, language, 100_000) } else { "–".into() };
        p.text_right(games_left + games_w - p.px(10.0), middle - lh / 2, games_w, &games, body, if entry.shared { colour } else { pal.muted });
        for gem in 0..3 {
            let (gem_left, _) = self.columns[3 + gem];
            let mut gx = gem_left + p.px(8.0);
            if let Some(Some(picture)) = self.gems.get(gem) {
                let size = p.px(15.0);
                p.c.image(&crate::png::resize(picture, size as usize, size as usize), gx, middle - size / 2);
                gx += p.px(17.0);
            }
            p.text.draw(p.c, &compact_number(entry.counts[gem], language, 10_000), gx, middle - lh / 2, body, colour);
        }
        let (points_left, points_w) = self.columns[6];
        let bold = Style::bold(p.s.pt(10.0));
        let blh = p.text.line_height(bold);
        p.text_right(points_left + points_w - p.px(10.0), middle - blh / 2, points_w, &compact_number(entry.total, language, 100_000), bold, colour);
    }

    /// A ranking row whose games are hidden: its hint (the player does not share their numbers).
    pub fn hint_at(&self, x: i32, y: i32, strings: &Strings) -> Option<String> {
        if !self.rows.contains(x, y) {
            return None;
        }
        let index = self.first + ((y - self.rows.y) / self.row_h.max(1)) as usize;
        let (left, w) = self.columns[2];
        let entry = self.entries.get(index)?;
        (!entry.shared && x >= left && x < left + w).then(|| strings.t("board_not_shared"))
    }

    fn hit(&self, x: i32, y: i32) -> Option<Hit> {
        for (rect, hit) in [(self.month, Hit::Month), (self.all, Hit::All), (self.rules, Hit::Rules), (self.close, Hit::Close),
                            (self.bar, Hit::Bar), (self.rows, Hit::Rows)] {
            if rect.contains(x, y) {
                return Some(hit);
            }
        }
        self.spots.iter().find(|(_, rect)| rect.contains(x, y)).map(|(place, _)| Hit::Podium(*place))
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.hit(x, y);
        let place = match found {
            Some(Hit::Podium(place)) => self.entries.get(place - 1).filter(|entry| entry.looks.effect.is_some()).map(|_| place),
            _ => None,
        };
        if place != self.effect.map(|(spot, _)| spot) {
            self.effect = place.map(|place| (place, Instant::now()));
        }
        let changed = found != self.hover;
        self.hover = found;
        changed || self.effect.is_some()
    }

    pub fn click(&mut self, x: i32, y: i32) -> Ask {
        match self.hit(x, y) {
            Some(Hit::Close) => Ask::Close,
            Some(Hit::Month) if self.period != "month" => Ask::Load("month"),
            Some(Hit::All) if self.period != "all" => Ask::Load("all"),
            Some(Hit::Rules) => {
                self.rules_open = !self.rules_open;
                Ask::Redraw
            }
            Some(Hit::Bar) => {
                let (top, h) = thumb(self.bar, self.first as f32, self.shown as f32, self.entries.len() as f32);
                if y < top {
                    self.scroll(-(self.shown as i32));
                } else if y >= top + h {
                    self.scroll(self.shown as i32);
                }
                Ask::Redraw
            }
            _ if self.rules_open => {
                self.rules_open = false;
                Ask::Redraw
            }
            _ if !self.frame.is_empty() && !self.frame.contains(x, y) => Ask::Close,      // as Help, the credits and Game memory
            _ => Ask::Nothing,
        }
    }

    /// Where a drag of the scrollbar's thumb starts, when the pointer is on it.
    pub fn thumb_grab(&self, y: i32) -> Option<i32> {
        if self.hover != Some(Hit::Bar) || self.entries.len() <= self.shown {
            return None;
        }
        let (top, h) = thumb(self.bar, self.first as f32, self.shown as f32, self.entries.len() as f32);
        (y >= top && y < top + h).then_some(y - top)
    }

    pub fn drag_thumb(&mut self, grab: i32, y: i32) {
        let total = self.entries.len() as f32;
        let (_, h) = thumb(self.bar, 0.0, self.shown as f32, total);
        let room = (self.bar.h - h).max(1) as f32;
        let share = ((y - grab - self.bar.y) as f32 / room).clamp(0.0, 1.0);
        self.first = (share * (total - self.shown as f32).max(0.0)).round() as usize;
    }

    pub fn scroll(&mut self, rows: i32) {
        let most = self.entries.len().saturating_sub(self.shown) as i32;
        self.first = (self.first as i32 + rows).clamp(0, most.max(0)) as usize;
    }

    pub fn key(&mut self, key: &Key) -> Ask {
        match key {
            // Esc closes the rules first when they show, then the window
            Key::Named(NamedKey::Escape) if self.rules_open => {
                self.rules_open = false;
                Ask::Redraw
            }
            Key::Named(NamedKey::Escape) => Ask::Close,
            Key::Named(NamedKey::ArrowDown) => {
                self.scroll(1);
                Ask::Redraw
            }
            Key::Named(NamedKey::ArrowUp) => {
                self.scroll(-1);
                Ask::Redraw
            }
            Key::Named(NamedKey::PageDown) => {
                self.scroll(self.shown as i32);
                Ask::Redraw
            }
            Key::Named(NamedKey::PageUp) => {
                self.scroll(-(self.shown as i32));
                Ask::Redraw
            }
            _ => Ask::Nothing,
        }
    }
}

/// Draw `layer` with the clip narrowed to `rect`.
fn clip_paint(p: &mut Paint, rect: Rect, layer: &mut dyn FnMut(&mut Paint)) {
    let saved = p.c.clip;
    p.c.clip = saved.intersect(rect);
    layer(p);
    p.c.clip = saved;
}

/// The crowns: gold five points, silver three, bronze a low band with two points.
fn crown(p: &mut Paint, middle: i32, base: i32, place: usize, colour: Rgb) {
    let shape: &[(f64, f64)] = match place {
        1 => &[(-14.0, 0.0), (-14.0, -12.0), (-7.0, -5.0), (0.0, -14.0), (7.0, -5.0), (14.0, -12.0), (14.0, 0.0)],
        2 => &[(-12.0, 0.0), (-12.0, -10.0), (-5.0, -5.0), (0.0, -11.0), (5.0, -5.0), (12.0, -10.0), (12.0, 0.0)],
        _ => &[(-11.0, 0.0), (-11.0, -7.0), (-5.0, -4.0), (0.0, -8.0), (5.0, -4.0), (11.0, -7.0), (11.0, 0.0)],
    };
    let k = p.s.0 as f64;
    let size = (32.0 * k).ceil() as usize;
    let mut pic = Pic::new(size, size, colour, 1.0);
    let (ox, oy) = (size as f64 / 2.0, size as f64 - 1.0);
    let points: Vec<(f64, f64)> = shape.iter().map(|(x, y)| (ox + x * k, oy + y * k)).collect();
    pic.fill(&[points], &Fill::Ink);
    let image = pic.image();
    p.c.image(&image, middle - size as i32 / 2, base - size as i32 + 1);
}

#[cfg(test)]
mod tests {
    use super::*;

    fn entry(name: &str, rank: i64, total: i64) -> Entry {
        Entry { rank: Some(rank), name: name.into(), total, games: 1, shared: true, counts: [0; 3], title: Json::Null,
                looks: Looks::default(), portrait: None, frame: None, shift: [0.0; 2] }
    }

    #[test]
    fn the_next_place_is_measured_against_the_row_above() {
        let rows = vec![entry("Ann", 1, 900), entry("Bo", 2, 500), entry("Cy", 3, 300)];
        assert!(next_place(&rows, Some("Zed")).is_none());
        assert!(matches!(next_place(&rows, Some("Ann")), Some(Place::First(0))));
        match next_place(&rows, Some("Bo")) {
            Some(Place::Behind { index, gap, above, share }) => {
                assert_eq!((index, gap, above), (1, 401, 0));
                assert!((share - 200.0 / 600.0).abs() < 1e-3, "from the one below (300) to the one above (900)");
            }
            _ => panic!("Bo is behind Ann"),
        }
    }

    fn sparkling(name: &str) -> Entry {
        let mut entry = entry(name, 1, 100);
        entry.looks = Looks::from_json(&Json::parse(r#"{"name_style":{"style":"sparkle"}}"#).unwrap());
        entry
    }

    #[test]
    fn a_portrait_that_arrives_late_replaces_the_silhouette_already_drawn() {
        // The third place's portrait was downloaded after the board first drew: its silhouette stayed until the board was
        // closed and opened again (9 Dec 2026). The drawn faces are dropped when a picture arrives.
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut board = Board::new(&assets);
        board.ticket = 7;
        board.drawn.insert(("/avatars/third.webp:3".into(), 100), Image { width: 1, height: 1, pixels: vec![0] });
        let picture = assets.join("board-trophy.png");
        let event = Json::parse(&format!(r#"{{"ticket":7,"kind":"pictures","pictures":{{"/avatars/third.webp":{:?}}}}}"#,
                                         picture.to_string_lossy().replace('\\', "/"))).unwrap();
        assert!(board.take(&event, &Strings::default(), "en"));
        assert!(board.pictures.contains_key("/avatars/third.webp"));
        assert!(board.drawn.is_empty(), "the faces are drawn again with the new picture");
    }

    #[test]
    fn only_the_names_on_view_move_and_the_window_is_not_drawn_for_them() {
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = crate::text::Text::load(&assets, false).unwrap();
        let mut board = Board::new(&assets);
        let mut live = |board: &mut Board| {
            let mut pixels = vec![0u32; 1120 * 940];
            let mut canvas = crate::gfx::Canvas::new(&mut pixels, 1120, 940);
            let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut Default::default(), pal: crate::theme::Palette::named(""), s: crate::paint::Scale(1.0) };
            board.settle();
            board.paint(&mut paint, &Strings::default(), "en", (1120, 940), Clock::default());
            assert_eq!(board.tick_ms(), None, "the board itself is still");
            board.live.borrow().len()
        };
        // thirty plain names then a moving one far down the list: nobody sees it
        board.entries = (0..30).map(|index| entry(&format!("P{index}"), index + 1, 1000 - index)).chain([sparkling("Far")]).collect();
        assert_eq!(live(&mut board), 0);
        board.first = 30;
        assert_eq!(live(&mut board), 1, "scrolled to it");
        board.first = 0;
        board.entries[1] = sparkling("Second");
        assert_eq!(live(&mut board), 2, "on the podium and in its row");
        board.opened = Instant::now();
        assert_eq!(board.tick_ms(), Some(40), "the steps rising keep their smooth 40 ms");
    }
}
