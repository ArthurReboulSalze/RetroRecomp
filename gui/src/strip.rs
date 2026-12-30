//! The toolbar's strip (Arthur, 16 December 2026; every transfer since 18 December): whatever goes over the network, sent or
//! downloaded (retrorecomp/transfers.py says which), shows here, in the free room of the toolbar row between its two groups of
//! buttons, never as a card over the window: a line of text, a slim bar under it (it fills, or stripes go along it while the
//! size is unknown) and a small × when it can be cancelled. The window stays in the player's hands meanwhile. Several at once: one
//! bar, the total, with the words of the first and « +1 ». One too short to be seen stays long enough to be read as a movement: the
//! bar's matter alone, the work never waits for it. It always
//! shows while a job runs, at the least window width too (Arthur, 16 December 2026): its words are shortened with an ellipsis when a
//! long language needs it, never its bar, its figures or its ×.

use crate::app::Ui;
use crate::gfx::Rect;
use crate::paint::Paint;
use crate::text::Style;
use std::collections::HashMap;
use std::time::{Duration, Instant};

/// A line stays at least so long, and a bar takes at least so long to fill.
pub const STAY: Duration = Duration::from_millis(1200);
pub const FILL: Duration = Duration::from_millis(700);

/// Its gap from each group, and its widest.
pub const APART: f32 = 22.0;
pub const WIDEST: f32 = 520.0;

/// One download: whose it is, its words, its figures (« 12 / 40 MB », or nothing), how far it is (None: not known), and
/// whether its × can stop it. `bytes`: what came and the whole, for the total of several (0, 0: not told in bytes).
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Item {
    pub tag: &'static str,
    pub text: String,
    pub detail: String,
    pub share: Option<f32>,
    pub cancel: bool,
    pub bytes: (f64, f64),
    /// Something that failed, said for a while before everything else: no bar of its own, and no part of the total.
    pub failed: bool,
    /// Its share can stand still for a minute while the work goes on (the last file of a build is the longest): stripes go along what is left.
    pub lively: bool,
}

/// The tags of what tells its own steps: the paths database (and the paths of the games in hand), the build tools, the software
/// update. The others are the kinds of the converter's `transfer` events (Ui::transfer_told).
pub const BASE: &str = "base";
pub const TOOLS: &str = "tools";
pub const UPDATE: &str = "update";
pub const PATHS: &str = "paths";
/// A game made for the phone, from its asking to the end of its sending (`phone_work`: retrorecomp/phone_work.py): one line for them all.
pub const PHONE: &str = "phone";
const PHONE_FAILED: &str = "phone_failed";
/// How long a failure stays: a whole sentence is read.
pub const READ: Duration = Duration::from_millis(6000);

/// The downloads under way, the first shown.
#[derive(Clone, Debug, Default)]
pub struct Strip {
    pub items: Vec<Item>,
    since: HashMap<&'static str, Instant>,
    /// Over before they could be read: they stay until this moment.
    leaving: Vec<(Item, Instant)>,
    /// When the strip last had nothing to show, then had.
    began: Option<Instant>,
    /// The bytes of those over while others go on: the total never steps back.
    past: (f64, f64),
}

/// The bar of everything under way: how far (None: no size known), and its figures when they are not the line's own.
#[derive(Debug, PartialEq)]
pub struct Whole {
    pub share: Option<f32>,
    pub bytes: Option<(f64, f64)>,
    pub count: usize,
}

impl Strip {
    /// This download's state now: in its place when it is under way, else after the others.
    pub fn set(&mut self, item: Item) {
        match self.items.iter_mut().find(|known| known.tag == item.tag) {
            Some(known) => *known = item,
            None => {
                let now = Instant::now();
                if self.items.is_empty() && self.leaving.is_empty() {
                    self.began = Some(now);
                }
                // the same kind again before its line went: the same line goes on
                match self.leaving.iter().position(|(gone, _)| gone.tag == item.tag) {
                    Some(at) => drop(self.leaving.remove(at)),
                    None => drop(self.since.insert(item.tag, now)),
                }
                self.items.push(item);
            }
        }
    }

    /// This one is over: its line stays the time to be read.
    pub fn remove(&mut self, tag: &str) {
        let Some(at) = self.items.iter().position(|item| item.tag == tag) else { return };
        let item = self.items.remove(at);
        if self.items.is_empty() {
            self.past = (0.0, 0.0);
        } else {
            self.past = (self.past.0 + item.bytes.0, self.past.1 + item.bytes.1);
        }
        if let Some(until) = self.since.get(item.tag).map(|since| *since + STAY).filter(|until| *until > Instant::now()) {
            self.leaving.push((Item { cancel: false, ..item }, until));
        }
    }

    /// Cancelled by its ×: gone at once.
    pub fn cancelled(&mut self, tag: &str) {
        self.items.retain(|item| item.tag != tag);
        self.past = (0.0, 0.0);
    }

    /// This failed: its sentence stays READ, whatever goes on; the last one said is the one shown.
    pub fn failed(&mut self, tag: &'static str, text: String) {
        self.leaving.retain(|(gone, _)| !gone.failed);
        self.leaving.push((Item { tag, text, failed: true, ..Item::default() }, Instant::now() + READ));
    }

    /// The lines that stayed long enough go. Whether one did: the window draws again.
    pub fn tick(&mut self, now: Instant) -> bool {
        let count = self.leaving.len();
        self.leaving.retain(|(_, until)| *until > now);
        count != self.leaving.len()
    }

    pub fn has(&self, tag: &str) -> bool {
        self.items.iter().any(|item| item.tag == tag)
    }

    fn all(&self) -> impl Iterator<Item = &Item> {
        self.items.iter().chain(self.leaving.iter().map(|(item, _)| item).filter(|item| !item.failed))
    }

    /// The line shown: the first that its × can stop, else the first whose size is known, else the first (review of 16 December
    /// 2026: the build tools, which have none, never hide the × of a download that has one; each × reached in turn).
    pub fn shown(&self) -> Option<&Item> {
        self.leaving.iter().map(|(item, _)| item).find(|item| item.failed).or(self.all().find(|item| item.cancel)).or(self.all().find(|item| item.share.is_some())).or(self.all().next())
    }

    /// The bar and the figures of all of them together: the bytes added up, or the mean when some count something else. One
    /// without a size counts for nothing while another has one.
    pub fn whole(&self) -> Whole {
        let count = self.all().count();
        if count < 2 && self.past.1 <= 0.0 {
            return Whole { share: self.shown().and_then(|item| item.share), bytes: None, count };
        }
        let known: Vec<&Item> = self.all().filter(|item| item.share.is_some()).collect();
        if known.is_empty() {
            return Whole { share: None, bytes: None, count };
        }
        if known.iter().all(|item| item.bytes.1 > 0.0) {
            // those that stay to be read are in `past` already, unless nothing else goes on
            let live = self.items.iter().filter(|item| item.share.is_some());
            let (done, total) = live.fold(self.past, |sum, item| (sum.0 + item.bytes.0, sum.1 + item.bytes.1));
            if total > 0.0 {
                return Whole { share: Some((done / total).clamp(0.0, 1.0) as f32), bytes: Some((done, total)), count };
            }
        }
        let mean = known.iter().filter_map(|item| item.share).sum::<f32>() / known.len() as f32;
        Whole { share: Some(mean), bytes: None, count }
    }

    /// For the pictures: the bar as it is once filled.
    #[cfg(test)]
    pub fn settled(&mut self) {
        self.began = None;
    }

    /// How far the bar is drawn: never faster than FILL for a whole bar.
    pub fn drawn(&self, share: f32) -> f32 {
        self.began.map_or(share, |began| share.min(began.elapsed().as_secs_f32() / FILL.as_secs_f32()))
    }

    /// The window draws again often: stripes go along, the bar still fills, or a line waits to go.
    pub fn moving(&self) -> bool {
        !self.leaving.is_empty()
            || self.all().next().is_some() && (self.whole().share.is_none() || self.shown().is_some_and(|item| item.lively) || self.began.is_some_and(|began| began.elapsed() < FILL + Duration::from_millis(80)))
    }
}

/// A line counted in games: « 3 / 40 », or nothing known.
fn counted(done: f64, total: f64) -> Item {
    if total <= 0.0 {
        return Item::default();
    }
    Item { detail: format!("{done:.0} / {total:.0}"), share: Some((done / total).clamp(0.0, 1.0) as f32), ..Item::default() }
}

/// « 12,3 / 40,0 MB »: what came and the whole, one decimal each, the unit of the whole once. Decimal, as every size of a download is
/// said (the question before the first conversion, the log): the shared base is one figure everywhere.
pub fn figures(strings: &crate::i18n::Strings, language: &str, done: f64, total: f64) -> String {
    let (unit, key) = if total >= 1e9 { (1e9, "size_gigabytes") } else { (1e6, "size_megabytes") };
    let number = |bytes: f64| {
        let text = format!("{:.1}", bytes / unit);
        if matches!(language, "fr" | "it" | "es" | "de" | "ru") { text.replace('.', ",") } else { text }
    };
    let value = format!("{} / {}", number(done), number(total));
    if strings.has(key) { strings.f(key, &[("value", crate::i18n::Arg::S(value))]) } else { value }
}

/// Where the strip goes between the toolbar's two groups (`left` ends one, `right` starts the other): the gap, at most WIDEST.
/// None only when the two groups touch (never at the window's least width).
pub fn place(s: crate::paint::Scale, left: i32, right: i32, top: i32, h: i32) -> Option<Rect> {
    let (apart, room) = (s.px(APART), right - left);
    let w = (room - 2 * apart).min(s.px(WIDEST));
    (w > 0).then(|| Rect::new(left + (room - w) / 2, top, w, h))
}

/// How the bar of a line is filled.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Fill {
    /// How far it is, 0 to 1.
    Share(f32),
    /// The same, for a work that can stand still a long while at one share: something moves along what is left.
    ShareMoving(f32),
    /// Nothing known: something moves along the whole bar.
    Moving,
    /// It failed: the whole bar, in the colour of an error.
    Failed,
}

/// What a click on the line opens, its × apart.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Opens {
    /// « My phone » (phone_app::PAct::Open).
    Phone,
}

/// What the strip says now, for every style of the window: it draws nothing and knows no place. The bar is the total of all that goes on, the words
/// those of the one shown.
#[derive(Clone, Debug, PartialEq)]
pub struct Line {
    pub tag: &'static str,
    pub text: String,
    /// « 12,3 / 40,0 MB », « 2 of 5 · pass 2/4 », or nothing.
    pub figures: String,
    pub fill: Fill,
    /// Its × (App::strip_cancel).
    pub stoppable: bool,
    pub opens: Option<Opens>,
    /// How many others go on behind it (« +1 »).
    pub more: usize,
}

/// How a line fits its strip: the words as shown (shortened with an ellipsis when needed, possibly none), where the figures
/// start (they are never cut), the room the line and the bar take, and the « +1 » pill when another job waits.
pub struct Fit {
    pub words: String,
    pub figures_x: i32,
    pub room: i32,
    pub pill: Option<Rect>,
}
pub fn fit(p: &mut Paint, rect: Rect, line: &Line) -> Fit {
    let more = line.more;
    let cancel = cancel_box(p.s, rect);
    let mut room_right = if line.stoppable { cancel.x - p.px(6.0) } else { rect.right() };
    let mut pill = None;
    if more > 0 {
        let style = Style::bold(p.s.pt(8.0));
        let w = p.text.width(&format!("+{more}"), style);
        let h = p.text.line_height(style);
        let at = Rect::new(room_right - w - p.px(10.0), rect.y + (rect.h - h - p.px(4.0)) / 2, w + p.px(10.0), h + p.px(4.0));
        room_right = at.x - p.px(8.0);
        pill = Some(at);
    }
    let style = p.ui(9.0);
    let room = (room_right - rect.x).max(0);
    let detail_w = if line.figures.is_empty() { 0 } else { p.text.width(&line.figures, style) };
    let gap = if detail_w > 0 { p.px(8.0) } else { 0 };
    let words = p.text.elide(&line.text, (room - detail_w - gap).max(0), style);
    let words_w = if words.is_empty() { 0 } else { p.text.width(&words, style) + gap };
    Fit { words, figures_x: rect.x + words_w, room, pill }
}

/// Its × (the hit box is the whole square).
pub fn cancel_box(s: crate::paint::Scale, rect: Rect) -> Rect {
    let size = s.px(20.0);
    Rect::new(rect.right() - size, rect.y + (rect.h - size) / 2, size, size)
}

pub fn paint(ui: &Ui, rect: Rect, p: &mut Paint, hover: bool) {
    let Some(line) = ui.strip_line() else { return };
    let pal = p.pal;
    let cancel = cancel_box(p.s, rect);
    let Fit { words, figures_x, room, pill } = fit(p, rect, &line);
    let failed = line.fill == Fill::Failed;
    // « +1 » left of the ×, when another waits
    if let Some(pill) = pill {
        let style = Style::bold(p.s.pt(8.0));
        p.c.round_rect(pill, pill.h / 2, crate::theme::mix(pal.background, pal.gold, 0.22));
        p.text.draw(p.c, &format!("+{}", line.more), pill.x + p.px(5.0), pill.y + p.px(2.0), style, pal.gold);
    }
    // the line: the words shortened first, the figures whole
    let style = p.ui(9.0);
    let line_h = p.text.line_height(style);
    let text_y = rect.y + p.px(3.0);
    if !words.is_empty() {
        p.text.draw(p.c, &words, rect.x, text_y, style, if failed { pal.error } else { pal.text });
    }
    if !line.figures.is_empty() {
        p.text.draw(p.c, &line.figures, figures_x, text_y, style, pal.muted);
    }
    // the bar under it, the width of the line's room
    let bar_h = p.px(3.0).max(2);
    let bar = Rect::new(rect.x, (text_y + line_h + p.px(5.0)).min(rect.bottom() - bar_h - p.px(2.0)), room, bar_h);
    p.c.round_rect(bar, bar_h / 2, if failed { pal.error } else { pal.subtle_border });
    let full = match line.fill {
        Fill::Share(share) | Fill::ShareMoving(share) => Some(ui.strip.drawn(share)),
        Fill::Moving | Fill::Failed => None,
    };
    if matches!(line.fill, Fill::Moving | Fill::ShareMoving(_)) {
        // no size known: slanted stripes along the whole bar, one step a second and a half; dim behind a share that can stand still
        let ink = if full.is_some() { crate::theme::mix(pal.subtle_border, pal.gold, 0.35) } else { pal.gold };
        let (stripe, step) = (p.px(14.0), p.px(24.0));
        let at = (ui.clock.elapsed().as_secs_f32() / 0.75 * step as f32) as i32 % step;
        p.c.clipped(bar, |c| {
            for row in 0..bar_h {
                let mut x = bar.x - 2 * step + at + (bar_h - row);
                while x < bar.right() {
                    c.fill(Rect::new(x, bar.y + row, stripe, 1), ink);
                    x += step;
                }
            }
        });
    }
    if let Some(share) = full.filter(|share| *share > 0.0) {
        p.c.round_rect(Rect::new(bar.x, bar.y, ((bar.w as f32 * share).round() as i32).max(bar_h), bar_h), bar_h / 2, pal.gold);
    }
    // the ×
    if !line.stoppable {
        return;
    }
    if hover {
        p.c.round_rect(cancel, p.px(4.0), pal.hover);
    }
    let colour = if hover { pal.gold_hover } else { pal.muted };
    let (cx, cy, arm) = (cancel.x as f32 + cancel.w as f32 / 2.0, cancel.y as f32 + cancel.h as f32 / 2.0, p.px(4.0) as f32);
    let width = (1.4 * p.s.0).max(1.0);
    p.c.line((cx - arm, cy - arm), (cx + arm, cy + arm), width, colour);
    p.c.line((cx + arm, cy - arm), (cx - arm, cy + arm), width, colour);
}

impl Ui {
    /// What the strip says now; None: nothing goes on.
    pub fn strip_line(&self) -> Option<Line> {
        let item = self.strip.shown()?;
        let whole = self.strip.whole();
        let opens = matches!(item.tag, PHONE | PHONE_FAILED).then_some(Opens::Phone);
        if item.failed {
            return Some(Line { tag: item.tag, text: item.text.clone(), figures: String::new(), fill: Fill::Failed, stoppable: false, opens, more: 0 });
        }
        let figures = match (whole.count, whole.bytes, whole.share) {
            (0 | 1, None, _) | (_, None, None) => item.detail.clone(),
            // several: the figures of the bar, which is their total
            (_, Some((done, total)), _) => figures(&self.strings, &self.language, done, total),
            (_, None, Some(share)) => format!("{} %", (share * 100.0) as i64),
        };
        let fill = match whole.share.map(|share| share.clamp(0.0, 1.0)) {
            None => Fill::Moving,
            Some(share) if item.lively => Fill::ShareMoving(share),
            Some(share) => Fill::Share(share),
        };
        Some(Line { tag: item.tag, text: item.text.clone(), figures, fill, stoppable: item.cancel, opens, more: whole.count.saturating_sub(1) })
    }

    /// The downloaded update's question may be asked now: it waits, no line runs and no other card is open. Taken once.
    pub(crate) fn restart_due(&mut self) -> bool {
        if !self.extras.update_waiting || self.converting || self.overlay.is_some() || crate::first_start_app::shown(self).is_some() {
            return false;
        }
        self.extras.update_waiting = false;
        true
    }

    /// The paths database's line (Arthur, 16 December 2026: « la même barre pour la database »; at a first start nothing showed).
    /// Every update of the base tells its steps (`prep` events: the Update button, Knowledge › Sync, a batch's preparation, a
    /// complete base or a difference): checking, downloading with its bar and « x / y MB », installing; its end, or the
    /// preparation's next step after a failure, takes it away. Checking alone shows nothing: a base already current says
    /// nothing (the Update button shows its line at once). After its × the steps still told show nothing until it ends.
    pub(crate) fn base_progress(&mut self, event: &crate::json::Json) {
        let stage = event.get("stage").opt_str().map(str::to_string);
        // the paths of the games in hand, asked by groups: the base's words, counted in games
        if let Some("fetch" | "fetch_more") = stage.as_deref() {
            let figures = event.get("figures");
            let (done, total) = (figures.get("done").num(), figures.get("total").num());
            self.strip.set(Item { tag: PATHS, text: self.tr("base_progress_download"), ..counted(done, total) });
        } else {
            self.strip.remove(PATHS);
        }
        let step = match stage.as_deref() {
            Some("base_ask") => "base_progress_check",
            Some("base_plan" | "base_delta" | "base_full" | "base_follow") => "base_progress_download",
            Some("base_check" | "base_install") => "base_progress_install",
            _ => {
                self.strip.remove(BASE);
                if stage.is_none() {
                    self.extras.base_cancelled = false;
                }
                return;
            }
        };
        if self.extras.base_cancelled || !self.strip.has(BASE) && step == "base_progress_check" {
            return;
        }
        let (done, total) = (event.get("done").opt_num().unwrap_or(0.0), event.get("total").opt_num().unwrap_or(0.0));
        let share = match step {
            "base_progress_check" => None,
            _ if total > 0.0 => Some((done / total).clamp(0.0, 1.0) as f32),
            "base_progress_download" => Some(0.0),
            _ => None,
        };
        let detail = if step == "base_progress_download" && total > 0.0 { figures(&self.strings, &self.language, done, total) } else { String::new() };
        let bytes = if step == "base_progress_download" { (done, total) } else { (0.0, 0.0) };
        self.strip.set(Item { tag: BASE, text: self.tr(step), detail, share, cancel: true, bytes, ..Item::default() });
    }

    /// A software update's download starts: its line at once, and no « Restart » left waiting for the one it replaces (the
    /// converter removes that staged update now; re-review of 16 December 2026: the card came for an update that was gone).
    pub(crate) fn update_started(&mut self) {
        self.extras.update_waiting = false;
        self.update_progress(0.0, 0.0);
    }

    /// The download's bytes as the converter tells them (`update_progress`): only while its line is there, so a late event
    /// never brings back a line its × took away, nor one its answer ended.
    pub(crate) fn update_told(&mut self, done: f64, total: f64) {
        if self.strip.has(UPDATE) {
            self.update_progress(done, total);
        }
    }

    /// The software update's line: its bytes so far.
    pub(crate) fn update_progress(&mut self, done: f64, total: f64) {
        let version = self.extras.software.as_ref().map(|software| software.version.clone()).unwrap_or_default();
        let text = self.strings.f("downloading_update", &[("version", crate::i18n::Arg::S(version))]);
        let (share, detail) = if total > 0.0 { (Some((done / total).clamp(0.0, 1.0) as f32), figures(&self.strings, &self.language, done, total)) }
                              else { (Some(0.0), String::new()) };
        self.strip.set(Item { tag: UPDATE, text, detail, share, cancel: true, bytes: (done, total), ..Item::default() });
    }

    /// The converter's `transfer` events: every other sending and download, one line for each kind. The build tools' line
    /// already tells the sources and the files its own steps fetch.
    pub(crate) fn transfer_told(&mut self, event: &crate::json::Json) {
        let (done, total) = (event.get("done").num(), event.get("total").num());
        let (tag, text) = match event.get("kind").str() {
            "covers" => ("covers", self.tr("cover")),
            "details" => ("details", self.tr("card_searching")),
            "sources" => ("sources", self.tr("deps_step_engine")),
            "file" => ("file", self.strings.f("tools_step_download", &[("name", crate::i18n::Arg::S(event.get("name").str().to_string()))])),
            "sending" => ("sending", self.tr("sending_discoveries")),
            "report" => ("report", self.tr("report_sending")),
            _ => return,
        };
        let on = event.get("on").bool();
        if !matches!(tag, "sources" | "file") || !self.strip.has(TOOLS) {
            let item = if tag == "file" && total > 0.0 {
                // under a tenth of a megabyte the figures would say 0.0
                let detail = if total >= 104_858.0 { figures(&self.strings, &self.language, done, total) } else { String::new() };
                Item { detail, share: Some((done / total).clamp(0.0, 1.0) as f32), bytes: (done, total), ..Item::default() }
            } else {
                counted(done, total)
            };
            self.strip.set(Item { tag, text, ..item });
        }
        if !on {
            self.strip.remove(tag);
        }
    }

    /// `phone_work`: the game made for the phone now, or the first that waits; nothing left takes the line away. The bar fills where the converter
    /// counts something (bytes, compiled files); its stripes go along else, and the words say the step.
    pub(crate) fn phone_work_told(&mut self, event: &crate::json::Json) {
        use crate::i18n::Arg;
        self.phone.work = Some(event.clone()).filter(|work| !work.get("step").str().is_empty() && !matches!(work.get("on"), crate::json::Json::Bool(false)));
        let Some(work) = &self.phone.work else {
            self.strip.remove(PHONE);
            return;
        };
        let (done, total, count) = (work.get("done").num(), work.get("total").num(), work.get("count").num());
        let share = (total > 0.0).then(|| (done / total).clamp(0.0, 1.0) as f32);
        let number = |key: &str| Arg::N(work.get(key).num());
        let step = match work.get("step").str() {
            "converting" if work.get("passes").num() > 0.0 => self.strings.f("phone_work_pass", &[("number", number("pass")), ("count", number("passes"))]),
            "converting" if work.get("pass").num() > 0.0 => self.strings.f("phone_work_pass_one", &[("number", number("pass"))]),
            step => {
                let words = self.strings.t(&format!("phone_work_{step}"));
                share.map_or(words.clone(), |share| format!("{words} {} %", (share * 100.0) as i64))
            }
        };
        let detail = if count > 1.0 { format!("{} · {step}", self.strings.f("phone_work_of", &[("number", number("number")), ("count", number("count"))])) } else { step };
        let text = self.strings.f("phone_work", &[("title", Arg::S(work.get("title").str().to_string()))]);
        self.strip.set(Item { tag: PHONE, text, detail, share, cancel: work.get("stop").bool(), lively: true, ..Item::default() });
    }

    /// The Android app did not come, and neither its card nor the first start's panels are there to say so: said here, as a game that failed is.
    pub(crate) fn phone_app_failed_told(&mut self) {
        let text = self.strings.t("setup_phone_failed");
        self.strip.failed(PHONE_FAILED, text);
    }

    /// `phone_failed`: a game that was not made, or not sent, and why; the next one goes on behind it.
    pub(crate) fn phone_failed_told(&mut self, event: &crate::json::Json) {
        use crate::i18n::Arg;
        let text = self.strings.f("phone_work_failed", &[("title", Arg::S(event.get("title").str().to_string())), ("reason", Arg::S(event.get("why").str().to_string()))]);
        self.strip.failed(PHONE_FAILED, text);
    }

    /// The build tools' line (`tools_progress`): a named step without a size (unpacking, building the shared pieces), or a
    /// download with its bytes, or the packages' share. No ×: their install has no way back half-way.
    pub(crate) fn tools_progress(&mut self, event: &crate::json::Json) {
        let strings = &self.strings;
        let item = if let Some(step) = event.get("step").opt_str() {
            // a step, counted when it can be (unpacking the kit: its bytes), else a bar going to and fro
            let (done, total) = (event.get("done").num(), event.get("total").num());
            let (share, detail) = if total > 0.0 { (Some((done / total).clamp(0.0, 1.0) as f32), figures(strings, &self.language, done, total)) }
                                  else { (None, String::new()) };
            Item { tag: TOOLS, text: step.to_string(), detail, share, ..Item::default() }
        } else {
            let (label, done, total) = (event.get("label").str(), event.get("done").num(), event.get("total").num());
            let share = (total > 0.0).then(|| (done / total).clamp(0.0, 1.0) as f32);
            if matches!(label, "Download" | "Install") {
                let text = strings.t(if label == "Install" { "tools_step_packages" } else { "tools_step_fetch" });
                let detail = share.map_or(String::new(), |share| format!("{} %", (share * 100.0) as i64));
                Item { tag: TOOLS, text, detail, share, ..Item::default() }
            } else {
                let text = strings.f("tools_step_download", &[("name", crate::i18n::Arg::S(label.to_string()))]);
                let detail = if total > 0.0 { figures(strings, &self.language, done, total) } else { String::new() };
                Item { tag: TOOLS, text, detail, share, bytes: (done, total), ..Item::default() }
            }
        };
        self.strip.set(item);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn item(tag: &'static str, share: Option<f32>) -> Item {
        Item { tag, text: tag.into(), share, cancel: true, ..Item::default() }
    }

    #[test]
    fn every_transfer_shows_long_enough_to_be_read_and_several_are_one_bar_with_the_total() {
        // Arthur, 18 December 2026: the bar for whatever is sent or downloaded, even when it goes very fast
        use crate::json::Json;
        let mut ui = Ui::new();
        let tell = |ui: &mut Ui, kind: &str, done: f64, total: f64, on: bool| {
            ui.transfer_told(&Json::parse(&format!(r#"{{"kind":"{kind}","name":"cbios.zip","done":{done},"total":{total},"on":{on}}}"#)).unwrap());
        };
        // a report leaves in a few milliseconds: its line is still there, going along, then it goes by itself
        tell(&mut ui, "report", 0.0, 0.0, true);
        tell(&mut ui, "report", 0.0, 0.0, false);
        assert!(!ui.strip.has("report"), "it is over");
        assert_eq!(ui.strip.shown().map(|item| (item.text.as_str(), item.share)), Some(("report_sending", None)));
        assert!(ui.strip.moving() && !ui.strip.tick(Instant::now()));
        // the next one soon after is the same line, not a second one
        tell(&mut ui, "report", 0.0, 0.0, true);
        assert_eq!(ui.strip.whole().count, 1);
        tell(&mut ui, "report", 0.0, 0.0, false);
        assert!(ui.strip.tick(Instant::now() + STAY) && ui.strip.shown().is_none() && !ui.strip.moving());
        // a known size fills, never all at once
        tell(&mut ui, "file", 3e6, 3e6, true);
        assert_eq!(ui.strip.whole().share, Some(1.0));
        assert!(ui.strip.drawn(1.0) < 0.5, "it starts empty");
        // several: one bar, the bytes added up; one without a size does not empty it, one that ends does not take its bytes back
        ui.strip.set(Item { bytes: (1e6, 5e6), ..item(BASE, Some(0.2)) });
        tell(&mut ui, "covers", 0.0, 0.0, true);
        assert_eq!(ui.strip.whole(), Whole { share: Some(0.5), bytes: Some((4e6, 8e6)), count: 3 });
        assert_eq!(ui.strip.shown().map(|item| item.tag), Some(BASE), "the one its × can stop");
        tell(&mut ui, "file", 3e6, 3e6, false);
        assert_eq!(ui.strip.whole().share, Some(0.5));
        // its × takes it away at once
        ui.strip.cancelled(BASE);
        assert!(!ui.strip.has(BASE) && ui.strip.shown().is_some_and(|item| item.tag != BASE));
        // counted in games
        let mut ui = Ui::new();
        tell(&mut ui, "covers", 3.0, 40.0, true);
        assert_eq!(ui.strip.shown().map(|item| (item.detail.as_str(), item.share)), Some(("3 / 40", Some(0.075))));
        // the build tools fetch sources and files of their own: their line says it
        let mut ui = Ui::new();
        ui.strip.set(Item { cancel: false, ..item(TOOLS, None) });
        tell(&mut ui, "sources", 0.0, 0.0, true);
        tell(&mut ui, "sources", 0.0, 0.0, false);
        assert_eq!(ui.strip.whole().count, 1);
    }

    #[test]
    fn every_kind_the_converter_tells_reaches_the_toolbars_bar_in_words() {
        // Arthur, 18 December 2026: the bar for whatever is sent or downloaded. Through the window's own door, the converter's line
        use crate::json::Json;
        let Some(mut app) = crate::app::App::for_tests() else { return };
        app.ui.strings = crate::i18n::Strings::of_repository("en");
        for (kind, words) in [("covers", "Box art"), ("sending", "Sending your discoveries to the shared base…"), ("report", "Sending the report…"),
                              ("file", "Downloading cbios.zip…")] {
            app.ui.strip = Default::default();
            app.extra_event("transfer", &Json::parse(&format!(r#"{{"kind":"{kind}","name":"cbios.zip","done":0,"total":0,"on":true}}"#)).unwrap());
            assert_eq!(app.ui.strip.shown().map(|item| item.text.as_str()), Some(words), "{kind}");
        }
    }

    #[test]
    fn one_place_per_download_the_first_shown_and_the_narrow_bar_left_out() {
        let mut strip = Strip::default();
        strip.set(item("base", Some(0.1)));
        strip.set(item("tools", None));
        strip.set(item("base", Some(0.3)));
        assert_eq!(strip.items.len(), 2);
        assert_eq!(strip.shown(), Some(&item("base", Some(0.3))));
        strip.settled();
        assert!(!strip.moving(), "a known size, filled");
        strip.remove("base");
        assert!(strip.moving() && strip.has("tools") && !strip.has("base"));
        // a line without a × never hides one that has it
        let mut tools_first = Strip::default();
        tools_first.set(Item { cancel: false, ..item("tools", None) });
        tools_first.set(item("update", Some(0.5)));
        assert_eq!(tools_first.shown().map(|item| item.tag), Some("update"));
        tools_first.cancelled("update");
        assert_eq!(tools_first.shown().map(|item| item.tag), Some("tools"));
        let s = crate::paint::Scale(1.0);
        assert!(place(s, 300, 900, 50, 34).is_some_and(|rect| rect.w == 520 && rect.x == 340));
        assert!(place(s, 300, 470, 50, 34).is_some_and(|rect| rect.w == 126), "narrow: still there, the gap's width");
        assert!(place(s, 300, 340, 50, 34).is_none(), "only when the groups touch");
    }

    fn told(ui: &mut Ui, stage: Option<&str>, counts: Option<(f64, f64)>) {
        use crate::json::Json;
        let mut fields = vec![("stage".to_string(), stage.map_or(Json::Null, Json::from))];
        if let Some((done, total)) = counts {
            fields.extend([("done".to_string(), Json::Num(done)), ("total".to_string(), Json::Num(total))]);
        }
        ui.base_progress(&Json::Obj(fields));
    }

    fn base(ui: &Ui) -> Option<(String, Option<f32>, String)> {
        ui.strip.items.iter().find(|item| item.tag == BASE).map(|item| (item.text.clone(), item.share, item.detail.clone()))
    }

    #[test]
    fn the_paths_database_shows_its_steps_with_a_bar_and_goes_at_its_end() {
        let mut ui = Ui::new();
        // a base already current: checking alone shows nothing
        told(&mut ui, Some("base_ask"), Some((0.0, 0.0)));
        told(&mut ui, None, None);
        assert!(ui.strip.items.is_empty());
        // a download: its line comes with it, its bar and « x / y », then installing, then it goes
        told(&mut ui, Some("base_ask"), Some((0.0, 0.0)));
        told(&mut ui, Some("base_plan"), Some((0.0, 4.0 * 1_000_000.0)));
        assert_eq!(base(&ui).map(|(text, share, _)| (text, share)), Some(("base_progress_download".into(), Some(0.0))));
        told(&mut ui, Some("base_full"), Some((1_000_000.0, 4.0 * 1_000_000.0)));
        let (text, share, detail) = base(&ui).unwrap();
        assert_eq!((text.as_str(), share), ("base_progress_download", Some(0.25)));
        assert!(detail.contains("1.0 / 4.0"), "{detail}");
        told(&mut ui, Some("base_check"), Some((3.0, 12.0)));
        assert_eq!(base(&ui).map(|(text, share, _)| (text, share)), Some(("base_progress_install".into(), Some(0.25))));
        told(&mut ui, Some("base_done"), Some((7.0, 4.0)));
        assert!(ui.strip.items.is_empty(), "its end takes it away");
        // a failure goes on to the preparation's next step: gone too
        told(&mut ui, Some("base_delta"), Some((10.0, 20.0)));
        assert!(base(&ui).is_some());
        told(&mut ui, Some("import"), Some((0.0, 3.0)));
        assert!(ui.strip.items.is_empty());
        // the paths of the games in hand are a download too
        told(&mut ui, Some("fetch"), Some((0.0, 3.0)));
        assert!(ui.strip.has(PATHS) && !ui.strip.has(BASE));
        told(&mut ui, Some("import"), Some((0.0, 3.0)));
        assert!(ui.strip.items.is_empty());
        // its ×: the steps still told show nothing until the update ends, then the next one has its line again
        told(&mut ui, Some("base_delta"), Some((10.0, 20.0)));
        ui.strip.remove(BASE);
        ui.extras.base_cancelled = true;
        told(&mut ui, Some("base_delta"), Some((15.0, 20.0)));
        assert!(ui.strip.items.is_empty());
        told(&mut ui, None, None);
        assert!(!ui.extras.base_cancelled);
    }

    #[test]
    fn a_new_download_forgets_the_restart_of_the_one_it_replaces_and_a_late_event_brings_no_line_back() {
        let mut ui = Ui::new();
        // the first update is ready while a line runs: its question waits
        ui.extras.update_waiting = true;
        ui.converting = true;
        // a second download starts (the converter removes the first staged one), then its × or a failure ends it
        ui.update_started();
        assert!(ui.strip.has(UPDATE) && !ui.extras.update_waiting);
        ui.strip.remove(UPDATE);
        ui.update_told(10.0, 100.0);
        assert!(!ui.strip.has(UPDATE), "a late event after the × brings nothing back");
        ui.converting = false;
        assert!(!ui.restart_due(), "no question for an update that is gone");
        // the chain of a line's end (line_done clears `converting`, next_wake asks restart_due): a ready update is asked once
        ui.extras.update_waiting = true;
        ui.converting = true;
        assert!(!ui.restart_due());
        ui.converting = false;
        assert!(ui.restart_due() && !ui.restart_due());
    }

    #[test]
    fn the_restart_question_waits_for_the_line_and_for_any_open_card() {
        let mut ui = Ui::new();
        assert!(!ui.restart_due(), "nothing downloaded");
        ui.extras.update_waiting = true;
        ui.converting = true;
        assert!(!ui.restart_due(), "a line runs");
        ui.converting = false;
        ui.overlay = Some(crate::overlay::Overlay::Dialog(crate::overlay::Dialog::new("t".into(), "a card being read".into(), Vec::new(),
                                                                                        crate::app::Action::None)));
        assert!(!ui.restart_due(), "a card is open: never replaced");
        ui.overlay = None;
        assert!(ui.restart_due() && !ui.restart_due(), "asked once");
    }

    /// Every translation of a strip line (the eight interface languages): the converter's own two, then the six locales.
    fn every_language(key: &str) -> Vec<String> {
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut found = Vec::new();
        let strings = crate::i18n::converter_strings();
        let line = strings.lines().find(|line| line.trim_start().starts_with(&format!("'{key}':"))).unwrap_or_else(|| panic!("{key}"));
        found.extend(line.split('\'').skip(3).step_by(2).take(2).map(str::to_string));
        for code in ["de", "es", "it", "ja", "ru", "zh"] {
            let text = std::fs::read_to_string(root.join(format!("assets/locales/{code}.json"))).unwrap();
            let json = crate::json::Json::parse(&text).unwrap();
            found.push(json.get("ui").get(key).str().to_string());
        }
        found.iter().map(|text| text.replace("{version}", "1.15.2").replace("{name}", "Retro-Anvil")).collect()
    }

    #[test]
    fn at_the_least_window_width_every_language_keeps_its_bar_figures_and_cross() {
        // Arthur, 16 December 2026: the strip always shows while a job runs; a long language shortens its words, never the rest
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = crate::text::Text::load(&assets, true).unwrap();
        let mut ui = Ui::new();
        ui.ready = true;
        let s = crate::paint::Scale(1.0);
        let l = crate::view::layout(&ui, &mut text, s, (1060, 530));
        let rect = l.strip.expect("the strip has its place at the least width");
        let mut pixels = vec![0u32; 1060 * 530];
        let mut canvas = crate::gfx::Canvas::new(&mut pixels, 1060, 530);
        let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut Default::default(), pal: crate::theme::Palette::named(""), s };
        let style = paint.ui(9.0);
        let detail = "1234,5 / 4567,8 Mo".to_string();          // the widest figures a download shows
        let mut lines: Vec<(&str, String)> = Vec::new();
        for key in ["base_progress_download", "base_progress_check", "base_progress_install", "downloading_update", "tools_step_unpack"] {
            lines.extend(every_language(key).into_iter().map(|words| (key, words)));
        }
        // and a line longer than any language has: the words are shortened, the rest stays
        lines.push(("longer", "Herunterladen der Pfadbasis und Installation der Pfadbasis, Prüfung der Pfadbasis…".to_string()));
        let mut shortened = false;
        {
            for (key, words) in lines {
                let item = Line { tag: BASE, text: words.clone(), figures: detail.clone(), fill: Fill::Share(0.3), stoppable: true, opens: None, more: 1 };
                let line = fit(&mut paint, rect, &item);       // « +1 » too: the narrowest line
                let figures_w = paint.text.width(&detail, style);
                let cross = cancel_box(s, rect);
                assert!(line.figures_x + figures_w <= rect.x + line.room, "{key} « {words} »: the figures are cut");
                assert!(line.pill.is_some_and(|pill| pill.right() <= cross.x && pill.x >= rect.x + line.room), "{key}: the pill or the cross is lost");
                assert!(cross.right() <= rect.right() && line.room > figures_w, "{key}: no bar");
                assert!(!line.words.is_empty(), "{key} « {words} »: no words at all");
                if line.words != words {
                    shortened = true;
                    assert!(line.words.ends_with('…') || line.words.ends_with("..."), "{key}: « {} » cut without an ellipsis", line.words);
                }
            }
        }
        assert!(shortened, "the longer line is shortened");
    }

    #[test]
    fn the_build_tools_and_the_update_share_the_strip_and_the_tools_have_no_cross() {
        use crate::json::Json;
        let mut ui = Ui::new();
        ui.update_progress(50.0 * 1_000_000.0, 100.0 * 1_000_000.0);
        ui.tools_progress(&Json::Obj(vec![("step".into(), "Unpacking Retro-Anvil…".into())]));
        assert_eq!(ui.strip.items.iter().map(|item| (item.tag, item.share, item.cancel)).collect::<Vec<_>>(),
                   [(UPDATE, Some(0.5), true), (TOOLS, None, false)]);
        // a counted step (Retro-Anvil's 417 MB unpack): its bar and « x / y MB », never a still line (review of spec/anvil-progress)
        ui.tools_progress(&Json::Obj(vec![("step".into(), "Unpacking Retro-Anvil…".into()), ("done".into(), Json::Num(104.25 * 1_000_000.0)),
                                           ("total".into(), Json::Num(417.0 * 1_000_000.0))]));
        assert_eq!((ui.strip.items[1].text.as_str(), ui.strip.items[1].share, ui.strip.items[1].detail.as_str()),
                   ("Unpacking Retro-Anvil…", Some(0.25), "104.2 / 417.0"), "a counted step has its bar and its figures");
        // the next step without a count goes back to a moving bar, and its figures go
        ui.tools_progress(&Json::Obj(vec![("step".into(), "Checking Retro-Anvil…".into())]));
        assert_eq!((ui.strip.items[1].share, ui.strip.items[1].detail.as_str()), (None, ""));
        // the SDL2 download (Windows): a label with its bytes
        ui.tools_progress(&Json::Obj(vec![("label".into(), "SDL2 (Retro-Anvil)".into()), ("done".into(), Json::Num(0.7 * 1_000_000.0)),
                                           ("total".into(), Json::Num(1.4 * 1_000_000.0))]));
        assert_eq!((ui.strip.items[1].share, ui.strip.items[1].detail.as_str()), (Some(0.5), "0.7 / 1.4"));
        ui.tools_progress(&Json::Obj(vec![("label".into(), "LLVM MinGW".into()), ("done".into(), Json::Num(1_000_000.0)),
                                           ("total".into(), Json::Num(2.0 * 1_000_000.0))]));
        assert_eq!(ui.strip.items[1].share, Some(0.5));
        assert_eq!(figures(&ui.strings, "fr", 12.3 * 1_000_000.0, 40.0 * 1_000_000.0), "12,3 / 40,0");
    }
}
