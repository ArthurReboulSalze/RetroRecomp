//! The « My phone » card (Arthur's pictures of 28 December 2026): the switch, the phone and whether it is connected, how many games are
//! ready and what to do next, then the Android versions on this PC, each with a cross that removes it from here. What is being made comes
//! first; what is on its way shows how far it is. It draws the state it is given (phone.rs) and says what is asked (`PAct`).

use crate::app::{Action, Ui};
use crate::bars::Bar;
use crate::gfx::Rect;
use crate::i18n::Arg;
use crate::overlay::Outcome;
use crate::paint::{Look, Paint, State};
use crate::phone::{Copy, Now, Phone, Step};
use crate::phone_app::PAct;
use crate::theme::Rgb;
use winit::keyboard::{Key, NamedKey};

/// The lines shown before the list scrolls.
const ROWS: usize = 7;
const ROW: f32 = 30.0;
const HEAD: f32 = 52.0;

#[derive(Clone, PartialEq, Debug)]
enum Hit {
    Switch,
    Forget,
    /// A line's cross.
    Cross(usize),
    Line(usize),
    Another,
    Close,
}

/// A line of the list: what is kept here, what happens to it now, or what is not made yet.
struct Line<'a> {
    copy: Option<&'a Copy>,
    now: Option<&'a Now>,
}

/// What is asked for and not here yet first, in the converter's order; then the versions, by title, each with what happens to it.
fn lines(phone: &Phone) -> Vec<Line<'_>> {
    let here = |key: &str| phone.copies.iter().any(|copy| copy.key == key);
    let coming = phone.now.iter().filter(|now| !here(&now.key) || now.step == Step::Failed).map(|now| Line { copy: None, now: Some(now) });
    let kept = phone.copies.iter().map(|copy| Line { copy: Some(copy), now: phone.now.iter().find(|now| now.key == copy.key && now.step != Step::Failed) });
    coming.chain(kept).collect()
}

impl Line<'_> {
    fn title(&self) -> &str {
        self.copy.map(|copy| &copy.title).or(self.now.map(|now| &now.title)).map_or("", String::as_str)
    }

    fn system(&self) -> &str {
        self.copy.map(|copy| &copy.system).or(self.now.map(|now| &now.system)).map_or("", String::as_str)
    }

    /// What its cross does; none while it is made or sent: Stop is the line's, or the phone's.
    fn cross(&self) -> Option<PAct> {
        match (self.copy, self.now) {
            (_, Some(Now { step: Step::Making | Step::Sending(_), .. })) => None,
            (None, Some(now)) => Some(PAct::Drop(now.key.clone())),
            (Some(copy), _) => Some(PAct::RemoveCopy(copy.key.clone())),
            _ => None,
        }
    }
}

/// « 3.9 MB », its decimal written as the language does.
fn megabytes(ui: &Ui, bytes: f64) -> String {
    crate::bundle::megabytes(&ui.strings, &ui.language, bytes)
}

#[derive(Default)]
pub struct Card {
    pub(crate) first: usize,
    shown: usize,
    total: usize,
    hover: Option<Hit>,
    frame: Rect,
    bar: Rect,
    hits: Vec<(Rect, Hit)>,
    /// What each hit asks, and its word under the pointer, as last drawn.
    asks: Vec<(Hit, PAct)>,
    tips: Vec<(Hit, String)>,
}

impl Card {
    pub(crate) fn bar(&self) -> Option<Bar> {
        Bar::new(self.bar, self.first, self.shown, self.total)
    }

    pub fn wheel(&mut self, lines: i32) {
        let most = self.total.saturating_sub(self.shown) as i32;
        self.first = (self.first as i32 - lines).clamp(0, most) as usize;
    }

    fn hit(&self, x: i32, y: i32) -> Option<Hit> {
        self.hits.iter().rev().find(|(rect, _)| rect.contains(x, y)).map(|(_, hit)| hit.clone())
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.hit(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    pub fn tip(&self) -> Option<&str> {
        let hover = self.hover.as_ref()?;
        self.tips.iter().find(|(hit, _)| hit == hover).map(|(_, words)| words.as_str())
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        match self.hit(x, y) {
            Some(hit) => match self.asks.iter().find(|(known, _)| *known == hit) {
                Some((_, act)) => Outcome::Stay(Action::Phone(act.clone())),
                None => Outcome::Nothing,
            },
            None if !self.frame.is_empty() && !self.frame.contains(x, y) => Outcome::Close,
            None => Outcome::Nothing,
        }
    }

    pub fn key(&mut self, key: &Key) -> Outcome {
        match key {
            Key::Named(NamedKey::Escape | NamedKey::Enter) => return Outcome::Close,
            Key::Named(NamedKey::ArrowUp) => self.wheel(1),
            Key::Named(NamedKey::ArrowDown) => self.wheel(-1),
            Key::Named(NamedKey::PageUp) => self.wheel(self.shown as i32),
            Key::Named(NamedKey::PageDown) => self.wheel(-(self.shown as i32)),
            _ => return Outcome::Nothing,
        }
        Outcome::Redraw
    }

    fn put(&mut self, rect: Rect, hit: Hit, act: Option<PAct>, tip: Option<String>) {
        self.asks.extend(act.map(|act| (hit.clone(), act)));
        self.tips.extend(tip.map(|tip| (hit.clone(), tip)));
        self.hits.push((rect, hit));
    }

    pub fn paint(&mut self, p: &mut Paint, ui: &Ui, window: (i32, i32)) {
        let pal = p.pal;
        p.c.fill_alpha(Rect::new(0, 0, window.0, window.1), 0, 110);
        (self.asks, self.tips, self.hits) = Default::default();
        let phone = &ui.phone;
        let Some(known) = phone.first() else { return };
        let all = lines(phone);
        let width = p.px(460.0).min(window.0 - p.px(24.0));
        let pad = p.px(22.0);
        let inner = width - 2 * pad;
        let (heading, body, small) = (p.bold(9.0), p.ui(9.0), p.ui(8.0));
        let (heading_h, line, small_h) = (p.text.line_height(heading), p.text.line_height(body), p.text.line_height(small));
        // how many are ready, and what to do next
        let words = if phone.ready == 0 { ui.tr("phone_list_none") } else {
            let key = if !phone.serving { "phone_list_off" } else if known.here { "phone_list_here" } else { "phone_list" };
            ui.strings.f(key, &[("count", phone.ready.into()), ("size", Arg::S(megabytes(ui, phone.size)))])
        };
        let intro = p.text.wrap(&words, inner, body);
        let notice = if phone.notice.is_empty() { Vec::new() } else { p.text.wrap(&ui.tr(&phone.notice), inner, body) };
        let (row_h, button_h) = (p.px(ROW), p.px(32.0));
        let top_h = pad + heading_h + p.px(14.0 + HEAD + 4.0) + p.px(8.0) + intro.len() as i32 * line
            + if notice.is_empty() { 0 } else { p.px(6.0) + notice.len() as i32 * line };
        let foot_h = p.px(16.0) + button_h + pad;
        self.total = all.len();
        self.shown = all.len().min(ROWS).min(((window.1 - p.px(16.0) - top_h - foot_h - p.px(14.0)) / row_h).max(2) as usize);
        self.first = self.first.min(self.total - self.shown);
        let list_h = if all.is_empty() { 0 } else { p.px(12.0) + self.shown as i32 * row_h + 2 };
        let height = top_h + list_h + foot_h;
        let frame = Rect::new((window.0 - width) / 2, ((window.1 - height) / 3).max(p.px(8.0)), width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.panel);
        let (x, right) = (frame.x + pad, frame.right() - pad);
        let mut y = frame.y + pad;

        // the title, and the switch at its end, with its words
        let title = ui.tr("phone_title").to_uppercase();
        let title_w = p.text.draw(p.c, &title, x, y, heading, pal.gold);
        let (w, h) = crate::band::switch_size(p.s);
        let at = Rect::new(right - w, y + (heading_h - h) / 2, w, h);
        let lit = self.hover == Some(Hit::Switch);
        crate::band::switch(p, at, &ui.tr(if phone.serving { "switch_on" } else { "switch_off" }), phone.serving, lit, false);
        let words = p.text.elide(&ui.tr("phone_serve_card"), at.x - p.px(8.0) - x - title_w - p.px(12.0), small);
        let wide = p.text.width(&words, small);
        p.text.draw(p.c, &words, at.x - p.px(8.0) - wide, y + (heading_h - small_h) / 2, small, if lit || phone.serving { pal.text } else { pal.muted });
        let room = Rect::new(at.x - p.px(8.0) - wide, y - p.px(4.0), right - at.x + p.px(8.0) + wide, heading_h + p.px(8.0));
        self.put(room, Hit::Switch, Some(PAct::Switch), Some(ui.tr("tip_phone_serve")));
        y += heading_h + p.px(14.0);

        // the phone, its name, its state
        let picture = crate::band::phone_picture(p, p.px(30.0), known.here);
        p.c.image(&picture, x, y);
        let name_style = p.bold(12.0);
        let name_h = p.text.line_height(name_style);
        let nx = x + p.px(30.0 + 16.0);
        let top = y + (p.px(HEAD) - name_h - line - p.px(2.0)) / 2;
        let forget = ui.tr("phone_forget");
        let link = p.text.width(&forget, body);
        let name = p.text.elide(&known.name, right - nx - link - p.px(12.0), name_style);
        p.text.draw(p.c, &name, nx, top, name_style, pal.text);
        let state_y = top + name_h + p.px(2.0);
        let ink = if known.here { pal.gold } else { pal.muted };
        p.c.disc(nx as f32 + p.s.0 * 4.0, (state_y + line / 2) as f32, p.s.0 * 4.0, if known.here { pal.gold } else { pal.disabled });
        p.text.draw(p.c, &ui.tr(if known.here { "phone_here" } else { "phone_away" }), nx + p.px(14.0), state_y, body, ink);
        let link_y = top + (name_h - line) / 2 + p.px(1.0);
        let ink = if self.hover == Some(Hit::Forget) { pal.gold_hover } else { pal.muted };
        p.text.draw(p.c, &forget, right - link, link_y, body, ink);
        p.c.fill(Rect::new(right - link, link_y + line - p.px(2.0), link, 1), ink);
        self.put(Rect::new(right - link, link_y - p.px(3.0), link, line + p.px(6.0)), Hit::Forget, Some(PAct::Forget(known.id.clone())), None);
        y += p.px(HEAD + 4.0) + p.px(8.0);

        for text in &intro {
            p.text.draw(p.c, text, x, y, body, pal.text);
            y += line;
        }
        if !notice.is_empty() {
            y += p.px(6.0);
            for text in &notice {
                p.text.draw(p.c, text, x, y, body, pal.gold);
                y += line;
            }
        }
        self.bar = Rect::default();
        if !all.is_empty() {
            y += p.px(12.0);
            let list = Rect::new(x, y, inner, self.shown as i32 * row_h + 2);
            p.c.fill(list, pal.border);
            p.c.fill(list.inset(1, 1), pal.field);
            let bar = if self.total > self.shown { p.px(12.0) } else { 0 };
            for (slot, index) in (self.first..self.first + self.shown).enumerate() {
                let rect = Rect::new(list.x + 1, list.y + 1 + slot as i32 * row_h, list.w - 2 - bar, row_h);
                self.paint_line(p, ui, rect, index, slot, &all[index]);
            }
            if bar > 0 {
                self.bar = Rect::new(list.right() - 1 - bar, list.y + 1, bar, list.h - 2);
                p.scrollbar(self.bar, self.first as f32, self.shown as f32, self.total as f32, false);
            }
            y = list.bottom();
        }
        y += p.px(16.0);
        let mut end = right;
        for (key, hit, act) in [("close", Hit::Close, PAct::Close), ("phone_another", Hit::Another, PAct::Another)] {
            let label = ui.tr(key);
            let w = (p.text.width(&label, body) + p.px(28.0)).max(p.px(90.0));
            let rect = Rect::new(end - w, y, w, button_h);
            p.button_face(rect, Look::Plain, State { hover: self.hover.as_ref() == Some(&hit), ..State::default() });
            p.text_centred(rect, &label, body, pal.text);
            self.put(rect, hit, Some(act), None);
            end -= w + p.px(8.0);
        }
    }

    fn paint_line(&mut self, p: &mut Paint, ui: &Ui, rect: Rect, index: usize, slot: usize, one: &Line) {
        let pal = p.pal;
        let (style, small) = (p.ui(9.0), p.ui(8.0));
        if slot > 0 {
            p.c.fill(Rect::new(rect.x, rect.y, rect.w, 1), pal.subtle_border);
        }
        let size = || one.copy.map_or(String::new(), |copy| megabytes(ui, copy.size));
        let older = one.copy.is_some_and(|copy| copy.older);
        let (words, ink): (String, Rgb) = match one.now.map(|now| now.step) {
            Some(Step::Waiting) => (ui.tr("phone_state_waiting"), pal.muted),
            Some(Step::Making) => (ui.tr("phone_state_making"), pal.gold),
            Some(Step::Sending(share)) => (ui.strings.f("phone_share", &[("share", Arg::N((share * 100.0).floor() as f64))]), pal.gold),
            Some(Step::There) => (ui.tr("phone_state_done"), pal.success),
            Some(Step::Failed) => (ui.tr("phone_row_failed"), pal.error),
            None if older => (ui.strings.f("phone_state_older", &[("size", Arg::S(size()))]), pal.gold),
            None => (size(), pal.muted),
        };
        let tip = match one.now {
            Some(now) if now.step == Step::Failed && !now.why.is_empty() => Some(now.why.clone()),
            _ if older => Some(ui.tr("android_tip_old")),
            _ => None,
        };
        self.put(rect, Hit::Line(index), None, tip);
        let right = rect.right() - p.px(34.0);
        let words_w = p.text.width(&words, small);
        p.text_left(Rect::new(right - words_w, rect.y, words_w + 2, rect.h), &words, small, ink);
        let machine = ui.systems.get(one.system()).map_or(one.system(), |system| system.label.as_str());
        let machine_w = p.text.width(machine, small);
        let x = rect.x + p.px(10.0);
        let room = right - words_w - p.px(16.0) - x - machine_w - p.px(10.0);
        let title = p.text.elide(one.title(), room, style);
        let title_w = p.text.width(&title, style);
        p.text_left(Rect::new(x, rect.y, title_w + 2, rect.h), &title, style, pal.text);
        p.text_left(Rect::new(x + title_w + p.px(10.0), rect.y, machine_w + 2, rect.h), machine, small, pal.muted);
        if let Some(act) = one.cross() {
            let (cx, cy, r) = ((rect.right() - p.px(17.0)) as f32, (rect.y + rect.h / 2) as f32, p.s.0 * 4.0);
            let ink = if self.hover == Some(Hit::Cross(index)) { pal.text } else { pal.muted };
            p.c.line((cx - r, cy - r), (cx + r, cy + r), p.s.0 * 1.5, ink);
            p.c.line((cx - r, cy + r), (cx + r, cy - r), p.s.0 * 1.5, ink);
            let tip = ui.tr(if one.copy.is_some() { "phone_remove_tip" } else { "phone_drop_tip" });
            self.put(Rect::new(rect.right() - p.px(32.0), rect.y, p.px(32.0), rect.h), Hit::Cross(index), Some(act), Some(tip));
        }
        if let Some(Step::Sending(share)) = one.now.map(|now| now.step) {
            let high = p.px(2.0).max(2);
            p.c.fill(Rect::new(rect.x, rect.bottom() - high, (rect.w as f32 * share) as i32, high), pal.gold);
        }
    }
}
