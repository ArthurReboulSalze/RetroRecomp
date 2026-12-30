//! The « Make a bundle… » card (docs/BUNDLES.md, approved by Arthur on 24 December 2026): the icon as it will be, the name, the
//! games in their order (the arrows move one), those left out with their reason; then, the bundle made, its result in the same
//! card. It draws itself and says what is asked (`BAct`); the requests are bundle_app.rs's, the file is the converter's.

use crate::app::Action;
use crate::bars::Bar;
use crate::bundle_app::BAct;
use crate::form::{Edit, Editing};
use crate::gfx::{Image, Rect};
use crate::i18n::{Arg, Strings};
use crate::icons::Icon;
use crate::json::Json;
use crate::overlay::Outcome;
use crate::paint::{Look, Paint, State};
use winit::keyboard::{Key, NamedKey};

/// The rows shown before the list scrolls, and the left-out games the result has room for.
const ROWS: usize = 6;
const LEFT_OUT: usize = 3;

/// A picture kept at the size it was last drawn.
#[derive(Default)]
pub struct Picture {
    image: Option<Image>,
    drawn: Option<((i32, i32), Image)>,
}

impl Picture {
    /// The PNG at `path` (ui_bridge_games.thumbnail); nothing when there is none.
    pub fn read(path: &Json) -> Picture {
        Picture { image: path.opt_str().and_then(|path| std::fs::read(path).ok()).and_then(|file| crate::png::decode(&file)), drawn: None }
    }

    #[cfg(test)]
    pub(crate) fn of(image: Image) -> Picture {
        Picture { image: Some(image), drawn: None }
    }

    /// At most `edge` px a side, its own shape kept.
    fn at(&mut self, edge: i32) -> Option<&Image> {
        self.within((edge, edge))
    }

    /// As large as it can be in `bound`, its own shape kept.
    pub(crate) fn within(&mut self, bound: (i32, i32)) -> Option<&Image> {
        let image = self.image.as_ref()?;
        if self.drawn.as_ref().is_none_or(|(size, _)| *size != bound) {
            let fit = (bound.0 as f64 / image.width as f64).min(bound.1 as f64 / image.height as f64);
            let side = |length: usize| ((length as f64 * fit) as usize).max(1);
            self.drawn = Some((bound, crate::png::resize(image, side(image.width), side(image.height))));
        }
        self.drawn.as_ref().map(|(_, image)| image)
    }
}

pub struct Entry {
    pub key: String,
    pub title: String,
    pub size: f64,
    /// Why it is left out, as a string's key; '' for a game of the bundle.
    pub refused: String,
    pub cover: Picture,
}

/// The bundle once made.
pub struct Made {
    pub key: String,
    pub name: String,
    pub folder: String,
    pub size: f64,
    pub titles: Vec<String>,
    /// (its title, why, as a string's key)
    pub refused: Vec<(String, String)>,
    pub picture: Picture,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Hit {
    Name,
    Row(usize),
    Up(usize),
    Down(usize),
    Button(usize),
}

pub struct Card {
    pub machine: String,
    pub name: String,
    /// The games of the bundle in its order, then those left out.
    pub entries: Vec<Entry>,
    /// What the bundle holds beside its games' files (its launcher).
    extra: f64,
    pub icon: Picture,
    /// What the name meets beside the games, as a string's key ('' when it is free): bundle_files.name_state.
    pub state: String,
    pub error: String,
    pub busy: bool,
    pub made: Option<Made>,
    pub(crate) first: usize,
    editing: Editing,
    shown: usize,
    hover: Option<Hit>,
    frame: Rect,
    list: Rect,
    bar: Rect,
    hits: Vec<(Rect, Hit)>,
}

/// « 3.7 MB », its decimal written as the language does.
pub(crate) fn megabytes(strings: &Strings, language: &str, bytes: f64) -> String {
    let mut value = format!("{:.1}", (bytes / 1_048_576.0).max(0.1));
    if matches!(language, "fr" | "it" | "es" | "de" | "ru") {
        value = value.replace('.', ",");
    }
    strings.f("size_megabytes", &[("value", Arg::S(value))])
}

/// The reason alone on its line starts with a capital.
fn sentence(text: &str) -> String {
    let mut letters = text.chars();
    letters.next().map_or(String::new(), |first| first.to_uppercase().chain(letters).collect())
}

impl Card {
    /// The card of what the converter answered (op_bundle_plan).
    pub fn new(plan: &Json) -> Card {
        let mut entries: Vec<Entry> = plan.get("games").arr().iter().map(|game| Entry {
            key: game.get("key").str().into(), title: game.get("title").str().into(), size: game.get("size").num(),
            refused: game.get("refused").str().into(), cover: Picture::read(game.get("cover")),
        }).collect();
        entries.sort_by_key(|entry| !entry.refused.is_empty());
        let name = plan.get("name").str().to_string();
        Card {
            machine: plan.get("machine").str().into(), editing: Editing::new("bundle".into(), &name), name, entries, extra: plan.get("extra").num(),
            icon: Picture::read(plan.get("icon")), state: String::new(), error: String::new(), busy: false, made: None, first: 0, shown: 0,
            hover: None, frame: Rect::default(), list: Rect::default(), bar: Rect::default(), hits: Vec::new(),
        }
    }

    /// The games of the bundle, in its order.
    pub fn kept(&self) -> Vec<String> {
        self.entries.iter().filter(|entry| entry.refused.is_empty()).map(|entry| entry.key.clone()).collect()
    }

    pub fn keys(&self) -> Vec<String> {
        self.entries.iter().map(|entry| entry.key.clone()).collect()
    }

    fn ready(&self) -> bool {
        !self.busy && self.kept().len() > 1 && !self.name.trim().is_empty() && matches!(self.state.as_str(), "" | "bundle_replaces")
    }

    pub fn paste(&mut self, text: &str) {
        if self.made.is_none() && !self.busy {
            self.editing.insert(&mut self.name, text.lines().next().unwrap_or(""));
            self.error.clear();
        }
    }

    pub fn over_field(&self) -> bool {
        self.hover == Some(Hit::Name)
    }

    #[cfg(test)]
    pub fn frame(&self) -> Rect {
        self.frame
    }

    pub(crate) fn bar(&self) -> Option<Bar> {
        Bar::new(self.bar, self.first, self.shown, self.entries.len())
    }

    pub fn wheel(&mut self, lines: i32) {
        let most = self.entries.len().saturating_sub(self.shown) as i32;
        self.first = (self.first as i32 - lines).clamp(0, most) as usize;
    }

    fn hit(&self, x: i32, y: i32) -> Option<Hit> {
        // the arrows are listed after their row, and win over it
        self.hits.iter().rev().find(|(rect, _)| rect.contains(x, y)).map(|(_, hit)| *hit)
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.hit(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    /// What the buttons do, in their order.
    fn actions(&self) -> Vec<BAct> {
        match &self.made {
            Some(made) => vec![BAct::Folder(made.folder.clone()), BAct::Close, BAct::PlayMade(made.key.clone())],
            None => vec![BAct::Close, BAct::MakeGo],
        }
    }

    fn press(&self, index: usize) -> Outcome {
        let usable = match &self.made {
            Some(made) => index != 2 || !made.key.is_empty(),
            None => if index == 0 { !self.busy } else { self.ready() },
        };
        match self.actions().into_iter().nth(index) {
            Some(act) if usable => Outcome::Stay(Action::Bundle(act)),
            _ => Outcome::Nothing,
        }
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        match self.hit(x, y) {
            Some(Hit::Button(index)) => self.press(index),
            Some(Hit::Up(index)) => self.moved(index, index - 1),
            Some(Hit::Down(index)) => self.moved(index, index + 1),
            Some(Hit::Name) => Outcome::Stay(Action::Bundle(BAct::PlaceCursor)),
            Some(Hit::Row(_)) => Outcome::Nothing,
            // around the card: as Escape, unless the bundle is being made
            None if !self.busy && !self.frame.is_empty() && !self.frame.contains(x, y) => Outcome::Stay(Action::Bundle(BAct::Close)),
            None => Outcome::Nothing,
        }
    }

    /// The cursor put where the name's field was pressed.
    pub fn place(&mut self, x: i32, text: &mut crate::text::Text, s: crate::paint::Scale, shift: bool) {
        if let Some((field, _)) = self.hits.iter().find(|(_, hit)| *hit == Hit::Name) {
            self.editing.place(&self.name, &self.name, x - field.x - s.px(6.0), text, crate::text::Style::ui(s.pt(9.0)), shift);
        }
    }

    fn moved(&mut self, from: usize, to: usize) -> Outcome {
        if self.busy {
            return Outcome::Nothing;
        }
        self.entries.swap(from, to);
        self.hover = None;
        Outcome::Stay(Action::Bundle(BAct::Moved))
    }

    /// Escape closes, Enter is the main button; the rest goes to the name.
    pub fn key(&mut self, key: &Key, typed: Option<&str>, control: bool, shift: bool) -> Outcome {
        match key {
            Key::Named(NamedKey::Escape) if self.busy => return Outcome::Nothing,
            Key::Named(NamedKey::Escape) => return Outcome::Stay(Action::Bundle(BAct::Close)),
            Key::Named(NamedKey::Enter) => return self.press(self.actions().len() - 1),
            _ if self.busy || self.made.is_some() => return Outcome::Nothing,
            Key::Named(NamedKey::ArrowUp) => self.wheel(1),
            Key::Named(NamedKey::ArrowDown) => self.wheel(-1),
            _ => match self.editing.key(&mut self.name, key, typed, control, shift, false) {
                Edit::Changed => {
                    self.error.clear();
                    return Outcome::Stay(Action::Bundle(BAct::Named));
                }
                Edit::Paste => return Outcome::Paste,
                Edit::Copy(chosen) => return Outcome::Stay(Action::Bundle(BAct::Copy(chosen))),
                Edit::Nothing => return Outcome::Nothing,
                _ => {}
            },
        }
        Outcome::Redraw
    }

    pub fn paint(&mut self, p: &mut Paint, strings: &Strings, language: &str, window: (i32, i32)) {
        p.c.fill_alpha(Rect::new(0, 0, window.0, window.1), 0, 110);
        self.hits.clear();
        if self.made.is_some() {
            self.paint_made(p, strings, language, window);
        } else {
            self.paint_plan(p, strings, language, window);
        }
    }

    fn paint_plan(&mut self, p: &mut Paint, strings: &Strings, language: &str, window: (i32, i32)) {
        let pal = p.pal;
        let width = p.px(600.0).min(window.0 - p.px(24.0));
        let pad = p.px(22.0);
        let inner = width - 2 * pad;
        let (heading, body, small) = (p.bold(9.0), p.ui(9.0), p.ui(8.0));
        let (line, small_line) = (p.text.line_height(body), p.text.line_height(small));
        let kept = self.entries.iter().filter(|entry| entry.refused.is_empty()).count();
        // under the list: what goes wrong, what goes on, else what stays
        let (foot, foot_ink) = if !self.error.is_empty() { (self.error.clone(), pal.error) }
            else if self.busy { (strings.t("bundle_making"), pal.gold) }
            else if kept < 2 { (strings.t("bundle_too_few"), pal.error) }
            else { (strings.t("bundle_shares_saves"), pal.muted) };
        let foot = p.text.wrap(&foot, inner, small);
        let icon = p.px(132.0);
        let row_h = p.px(50.0);
        let top_h = p.px(22.0) + p.text.line_height(heading) + p.px(12.0) + icon + p.px(16.0) + line + p.px(6.0);
        let foot_h = p.px(10.0) + foot.len() as i32 * small_line + p.px(16.0) + p.px(32.0) + p.px(20.0);
        let room = ((window.1 - p.px(16.0) - top_h - foot_h) / row_h).max(2) as usize;
        self.shown = self.entries.len().min(ROWS).min(room);
        self.first = self.first.min(self.entries.len() - self.shown);
        let height = top_h + self.shown as i32 * row_h + 2 + foot_h;
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.panel);
        let x = frame.x + pad;
        let mut y = frame.y + p.px(22.0);
        p.text.draw(p.c, &strings.t("bundle_new").to_uppercase(), x, y, heading, pal.gold);
        y += p.text.line_height(heading) + p.px(12.0);

        // the icon as it will be, then the name
        let square = Rect::new(x, y, icon, icon);
        paint_picture(p, &mut self.icon, square);
        let tx = square.right() + p.px(22.0);
        let tw = x + inner - tx;
        let control = line + p.px(12.0);
        let note = if self.state.is_empty() { Vec::new() } else { p.text.wrap(&strings.t(&self.state), tw, body) };
        let used = line + p.px(4.0) + control + p.px(10.0) + line + if note.is_empty() { 0 } else { p.px(6.0) + note.len() as i32 * line };
        let mut ty = y + (icon - used) / 2;
        p.text.draw(p.c, &strings.t("bundle_name"), tx, ty, body, pal.muted);
        ty += line + p.px(4.0);
        let field = Rect::new(tx, ty, tw, control);
        let editing = if self.busy { None } else { Some(&mut self.editing) };
        p.text_field(field, &self.name, false, body, State { hover: true, disabled: self.busy, ..State::default() }, editing);
        self.hits.push((field, Hit::Name));
        ty += control + p.px(10.0);
        let bytes = self.extra + self.entries.iter().filter(|entry| entry.refused.is_empty()).map(|entry| entry.size).sum::<f64>();
        if kept > 0 {
            let count = strings.f(if kept == 1 { "games_count_one" } else { "games_count" }, &[("count", kept.into())]);
            let sum = format!("{}  ·  {count}  ·  {}", self.machine, megabytes(strings, language, bytes));
            let sum = p.text.elide(&sum, tw, body);
            p.text.draw(p.c, &sum, tx, ty, body, pal.muted);
        }
        ty += line + p.px(6.0);
        for text in &note {
            p.text.draw(p.c, text, tx, ty, body, if self.state == "bundle_replaces" { pal.gold } else { pal.error });
            ty += line;
        }
        y += icon + p.px(16.0);

        let caption = strings.t("bundle_games");
        let caption_w = p.text.draw(p.c, &caption, x, y, body, pal.muted);
        p.text_right(x + inner, y + (line - small_line) / 2, inner - caption_w - p.px(16.0), &strings.t("bundle_order_note"), small, pal.muted);
        y += line + p.px(6.0);
        let list = Rect::new(x, y, inner, self.shown as i32 * row_h + 2);
        self.list = list;
        p.c.fill(list, pal.subtle_border);
        p.c.fill(list.inset(1, 1), pal.field);
        let bar = if self.entries.len() > self.shown { p.px(12.0) } else { 0 };
        for (slot, index) in (self.first..self.first + self.shown).enumerate() {
            let rect = Rect::new(list.x + 1, list.y + 1 + slot as i32 * row_h, list.w - 2 - bar, row_h);
            self.paint_row(p, strings, language, rect, index, kept);
        }
        self.bar = if bar > 0 { Rect::new(list.right() - 1 - bar, list.y + 1, bar, list.h - 2) } else { Rect::default() };
        if bar > 0 {
            p.scrollbar(self.bar, self.first as f32, self.shown as f32, self.entries.len() as f32, false);
        }
        y = list.bottom() + p.px(10.0);
        for text in &foot {
            p.text.draw(p.c, text, x, y, small, foot_ink);
            y += small_line;
        }
        let (cancel, go) = (strings.t("knowledge_cancel"), strings.t("bundle_make_go"));
        self.paint_buttons(p, pad, &[(cancel, Look::Plain, !self.busy), (go, Look::Primary, self.ready())]);
    }

    fn paint_row(&mut self, p: &mut Paint, strings: &Strings, language: &str, rect: Rect, index: usize, kept: usize) {
        let pal = p.pal;
        let (body, bold, small) = (p.ui(9.0), p.bold(10.0), p.ui(8.0));
        let entry = &mut self.entries[index];
        let out = !entry.refused.is_empty();
        let lit = matches!(self.hover, Some(Hit::Row(at) | Hit::Up(at) | Hit::Down(at)) if at == index);
        if lit {
            p.c.fill(rect, pal.hover);
        }
        if index > self.first {
            p.c.fill(Rect::new(rect.x + p.px(8.0), rect.y, rect.w - p.px(16.0), 1), pal.subtle_border);
        }
        self.hits.push((rect, Hit::Row(index)));
        let cy = rect.centre().1;
        if !out {
            let number = (index + 1).to_string();
            p.text_centred(Rect::new(rect.x, rect.y, p.px(30.0), rect.h), &number, body, if index == 0 { pal.gold } else { pal.muted });
        }
        let thumb = Rect::new(rect.x + p.px(32.0), rect.y + p.px(4.0), p.px(42.0), rect.h - p.px(8.0));
        if !paint_picture(p, &mut entry.cover, thumb) {
            p.c.fill(Rect::new(thumb.x + p.px(4.0), thumb.y, thumb.w - p.px(8.0), thumb.h), pal.button);
            p.icon(Icon::Picture, pal.disabled, p.px(16.0), false, thumb.centre());
        } else if out {
            p.c.fill_alpha(thumb, pal.field, 150);
        }
        let text_x = thumb.right() + p.px(12.0);
        let text_w = rect.right() - text_x - if out { p.px(10.0) } else { p.px(64.0) };
        let title_h = p.text.line_height(bold);
        let top = cy - (title_h + p.text.line_height(small)) / 2;
        let title = p.text.elide(&entry.title, text_w, bold);
        p.text.draw(p.c, &title, text_x, top, bold, if out { pal.disabled } else { pal.text });
        let words = if out { strings.f("bundle_left_reason", &[("reason", strings.t(&entry.refused).into())]) }
                    else { megabytes(strings, language, entry.size) };
        let words = p.text.elide(&words, text_w, small);
        p.text.draw(p.c, &words, text_x, top + title_h, small, if out { pal.error } else { pal.muted });
        if out {
            return;
        }
        // up and down; the ends have only one
        for (place, up) in [(0, true), (1, false)] {
            let usable = !self.busy && if up { index > 0 } else { index + 1 < kept };
            let hit = if up { Hit::Up(index) } else { Hit::Down(index) };
            let ink = if !usable { pal.border } else if self.hover == Some(hit) { pal.gold_hover } else if lit { pal.gold } else { pal.muted };
            let ax = rect.right() - p.px(46.0) + place * p.px(26.0);
            let (dx, dy) = (p.px(5.0) as f32, p.px(3.0) as f32 * if up { 1.0 } else { -1.0 });
            let (tip, foot) = ((ax as f32, cy as f32 - dy), cy as f32 + dy);
            p.c.line((ax as f32 - dx, foot), tip, p.s.0 * 1.8, ink);
            p.c.line(tip, (ax as f32 + dx, foot), p.s.0 * 1.8, ink);
            if usable {
                self.hits.push((Rect::new(ax - p.px(13.0), rect.y, p.px(26.0), rect.h), hit));
            }
        }
    }

    fn paint_made(&mut self, p: &mut Paint, strings: &Strings, language: &str, window: (i32, i32)) {
        let Some(made) = &mut self.made else { return };
        let pal = p.pal;
        let width = p.px(500.0).min(window.0 - p.px(24.0));
        let pad = p.px(22.0);
        let (heading, body, big, small) = (p.bold(9.0), p.ui(9.0), p.bold(14.0), p.ui(8.0));
        let line = p.text.line_height(body);
        let icon = p.px(112.0);
        let box_h = p.px(44.0);
        let boxes = made.refused.len().min(LEFT_OUT) as i32;
        let height = p.px(22.0) + p.text.line_height(heading) + p.px(12.0) + icon + p.px(16.0) + boxes * (box_h + p.px(6.0))
            + if boxes > 0 { p.px(12.0) } else { 0 } + p.px(32.0) + p.px(20.0);
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.panel);
        let x = frame.x + pad;
        let mut y = frame.y + p.px(22.0);
        p.text.draw(p.c, &strings.t("bundle_made_title").to_uppercase(), x, y, heading, pal.gold);
        y += p.text.line_height(heading) + p.px(12.0);
        paint_picture(p, &mut made.picture, Rect::new(x, y, icon, icon));
        let tx = x + icon + p.px(20.0);
        let tw = frame.right() - pad - tx;
        let mut ty = y + (icon - p.text.line_height(big) - 2 * line - p.px(8.0)) / 2;
        let name = p.text.elide(&made.name, tw, big);
        p.text.draw(p.c, &name, tx, ty, big, pal.text);
        ty += p.text.line_height(big) + p.px(4.0);
        let count = strings.f("games_count", &[("count", made.titles.len().into())]);
        for words in [format!("{}  ·  {count}  ·  {}", self.machine, megabytes(strings, language, made.size)), made.titles.join(", ")] {
            let words = p.text.elide(&words, tw, body);
            p.text.draw(p.c, &words, tx, ty, body, pal.muted);
            ty += line + p.px(4.0);
        }
        y += icon + p.px(16.0);
        for (index, (title, reason)) in made.refused.iter().take(LEFT_OUT).enumerate() {
            let out = Rect::new(x, y, width - 2 * pad, box_h);
            p.c.round_rect(out, p.px(4.0), pal.tint_bad);
            let more = made.refused.len() - LEFT_OUT.min(made.refused.len());
            let mut words = strings.f("bundle_left_title", &[("title", title.as_str().into())]);
            if more > 0 && index + 1 == LEFT_OUT {
                words = format!("{words}  (+ {more})");
            }
            let words = p.text.elide(&words, out.w - p.px(24.0), body);
            p.text.draw(p.c, &words, out.x + p.px(12.0), out.y + p.px(6.0), body, pal.text);
            let reason = p.text.elide(&sentence(&strings.t(reason)), out.w - p.px(24.0), small);
            p.text.draw(p.c, &reason, out.x + p.px(12.0), out.y + p.px(6.0) + line, small, pal.error);
            y += box_h + p.px(6.0);
        }
        let playable = !made.key.is_empty();
        self.paint_buttons(p, pad, &[(strings.t("open_folder"), Look::Plain, true), (strings.t("close"), Look::Plain, true),
                                     (strings.t("bundle_play"), Look::Primary, playable)]);
    }

    fn paint_buttons(&mut self, p: &mut Paint, pad: i32, all: &[(String, Look, bool)]) {
        let body = p.ui(9.0);
        let h = p.px(32.0);
        let w = all.iter().map(|(label, ..)| p.text.width(label, body) + p.px(32.0)).max().unwrap_or(0).max(p.px(104.0));
        let mut right = self.frame.right() - pad;
        for (index, (label, look, usable)) in all.iter().enumerate().rev() {
            let rect = Rect::new(right - w, self.frame.bottom() - p.px(20.0) - h, w, h);
            p.button_face(rect, *look, State { hover: self.hover == Some(Hit::Button(index)), disabled: !usable, ..State::default() });
            let ink = if !usable { p.pal.disabled } else if *look == Look::Primary { p.pal.gold_text } else { p.pal.text };
            p.text_centred(rect, label, body, ink);
            self.hits.push((rect, Hit::Button(index)));
            right -= w + p.px(8.0);
        }
    }
}

/// `picture` in the middle of `room`; false when there is none.
fn paint_picture(p: &mut Paint, picture: &mut Picture, room: Rect) -> bool {
    let Some(image) = picture.at(room.h.min(room.w)) else { return false };
    p.c.image(image, room.x + (room.w - image.width as i32) / 2, room.y + (room.h - image.height as i32) / 2);
    true
}

/// The three small cards of a bundle's row, one behind the other, the front one gold: a bundle, not a game. The width they take.
pub fn paint_mark(p: &mut Paint, x: i32, cell: Rect, under: crate::theme::Rgb) -> i32 {
    let (w, h, step) = (p.px(8.0), p.px(10.0), p.px(3.0));
    let y = cell.y + (cell.h - h - 2 * step) / 2;
    for place in 0..3 {
        let card = Rect::new(x + place * step, y + place * step, w, h);
        p.c.fill(card.inset(-1, -1), under);
        p.c.fill(card, if place == 2 { p.pal.gold } else { p.pal.muted });
    }
    w + 2 * step + p.px(7.0)
}
