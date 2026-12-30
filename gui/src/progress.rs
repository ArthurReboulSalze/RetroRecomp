//! The queue at a glance, in the left panel (Arthur, 15 December 2026: the counts and the time left were one block of text): how many
//! games are done with a bar, one line per outcome that happened, and the time left with its « i ». What is counted is what the list
//! shows; the sentences it replaces are the « i »'s hint.

use crate::app::Ui;
use crate::gfx::Rect;
use crate::looks::compact_number;
use crate::model::Row;
use crate::paint::{Paint, Scale};
use crate::text::{Style, Text};
use crate::theme::Rgb;

/// The outcomes, in the order of their lines.
#[derive(Clone, Copy, Debug, Default, PartialEq)]
pub struct Tally {
    pub ready: usize,
    pub there: usize,
    pub same: usize,
    pub ignored: usize,
    pub failed: usize,
    pub left: usize,
    /// Refused when they were added (an unknown system, an unreadable file): never work, never in the count nor the share
    /// (a player's report, 16 December 2026: « 1 / 12 · 8 % » before anything was converted).
    pub refused: usize,
}

impl Tally {
    pub fn of(rows: &[Row]) -> Tally {
        let mut tally = Tally::default();
        for row in rows {
            // what a conversion said; nothing yet: the row is as it was added
            let converted = !row.result.get("status").str().is_empty();
            let slot = match row.status.as_str() {
                "unrecognized" | "invalid" => &mut tally.refused,
                "skipped" if !converted => &mut tally.refused,
                "created" | "created_experimental" | "created_look" | "pending_install" => &mut tally.ready,
                "current" | "existing" => &mut tally.there,
                "duplicate" => &mut tally.same,
                "skipped" | "measured" => &mut tally.ignored,      // done, and no game made
                "error" => &mut tally.failed,
                _ if row.error.is_some() && !converted => &mut tally.refused,
                _ if row.error.is_some() => &mut tally.ignored,
                _ => &mut tally.left,
            };
            *slot += 1;
        }
        tally
    }

    pub fn total(&self) -> usize {
        self.done() + self.left
    }

    pub fn done(&self) -> usize {
        self.ready + self.there + self.same + self.ignored + self.failed
    }

    /// The share done, never rounded up to a whole queue while a game is left.
    pub fn percent(&self) -> usize {
        (self.done() * 100).checked_div(self.total()).unwrap_or(0)
    }
}

/// The time left, in the two bounds of the converter's estimate (seconds), and since when the line runs.
#[derive(Clone, Debug, Default)]
pub struct Times {
    pub low: f64,
    pub high: f64,
    pub elapsed: String,
}

/// A length of time as short as it reads: « 25 min », « 2 h 10 », « 154 h ».
fn short(minutes: i64) -> String {
    match (minutes / 60, minutes % 60) {
        (0, rest) => format!("{rest} min"),
        (hours, _) if hours >= 10 => format!("{hours} h"),
        (hours, 0) => format!("{hours} h"),
        (hours, rest) => format!("{hours} h {rest:02}"),
    }
}

/// The range of the estimate: the low bound rounded down, the high one up, the unit said once when they share it.
pub fn span(low: f64, high: f64) -> String {
    let (low, high) = (low.clamp(0.0, 1e8), high.clamp(0.0, 1e8).max(low.clamp(0.0, 1e8)));
    let step = |seconds: f64| if seconds >= 36_000.0 { 60 } else if seconds >= 3_600.0 { 10 } else if seconds >= 600.0 { 5 } else { 1 };
    let (least, most) = (step(low), step(high));
    let bottom = (low.min(high) / 60.0 / least as f64).floor() as i64 * least;
    let top = ((high / 60.0 / most as f64).ceil() as i64 * most).max(1);
    if bottom <= 0 || bottom >= top {
        return format!("< {}", short(top));
    }
    match (bottom >= 600, top < 60) {
        (true, _) => format!("{}–{} h", bottom / 60, top / 60),
        (_, true) => format!("{bottom}–{top} min"),
        _ => format!("{} – {}", short(bottom), short(top)),
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part {
    Head,
    Bar,
    Line(usize),
    /// The phone's version of the row that runs: its PC game is made already.
    Phone,
    Time,
    Elapsed,
}

/// The card placed: its rectangle, its parts from the top, and the « i » of the time.
#[derive(Clone, Debug, Default)]
pub struct Card {
    pub rect: Rect,
    parts: Vec<(Part, i32)>,
    pub info: Rect,
}

const LABELS: [&str; 7] = ["panel_ready", "panel_there", "panel_same", "panel_ignored", "panel_failed", "panel_left", "panel_refused"];

fn values(tally: &Tally) -> [usize; 7] {
    [tally.ready, tally.there, tally.same, tally.ignored, tally.failed, tally.left, tally.refused]
}

/// The outcome lines the card shows: those that happened; « Left » only while a line runs (before it the head says it, 0 / N).
fn lines_shown(tally: &Tally, converting: bool) -> Vec<usize> {
    values(tally).iter().enumerate().filter(|&(index, count)| *count > 0 && (index != 5 || converting)).map(|(index, _)| index).collect()
}

/// « PC + Android », while the phone's version of a row is made: how far its build is, « … » before it is known.
fn beside(ui: &Ui) -> Option<String> {
    let work = ui.phone.work.as_ref().filter(|work| work.get("beside").bool())?;
    let (done, total) = (work.get("done").num(), work.get("total").num());
    Some(if total > 0.0 { format!("{} %", (done / total * 100.0).clamp(0.0, 100.0) as i64) } else { "…".into() })
}

/// What a line of the queue's figures counts.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Kind {
    Ready,
    There,
    Same,
    Ignored,
    Failed,
    Left,
    Refused,
    /// The phone's version being made beside.
    Phone,
}

const KINDS: [Kind; 7] = [Kind::Ready, Kind::There, Kind::Same, Kind::Ignored, Kind::Failed, Kind::Left, Kind::Refused];

/// What the card says, for a style that draws it otherwise (modern.rs): the same figures and words, no place. `share`: done, failures counted;
/// `good`: done without them.
pub struct Said {
    pub done: String,
    pub total: String,
    pub percent: String,
    pub share: f32,
    pub good: f32,
    pub lines: Vec<(Kind, String, String)>,
    pub time: Option<String>,
    pub elapsed: Option<String>,
}

/// None: nothing in the queue and nothing made again. A reconversion of Compiled Games says its own figures.
pub fn said(ui: &Ui) -> Option<Said> {
    let number = |value: usize| compact_number(value as i64, &ui.language, i64::MAX);
    let elapsed = (ui.converting && !ui.extras.times.elapsed.is_empty()).then(|| ui.extras.times.elapsed.clone());
    if ui.converting && ui.games.reconverting {
        let (_, done, total) = ui.counts;
        let share = done as f32 / total.max(1) as f32;
        return Some(Said { done: number(done), total: number(total), percent: format!("{} %", done * 100 / total.max(1)), share, good: share, lines: Vec::new(), time: None, elapsed });
    }
    if ui.queue.rows.is_empty() {
        return None;
    }
    let tally = Tally::of(&ui.queue.rows);
    let (total, values) = (tally.total().max(1) as f32, values(&tally));
    let mut lines: Vec<(Kind, String, String)> = lines_shown(&tally, ui.converting).into_iter().map(|index| (KINDS[index], ui.strings.t(LABELS[index]), number(values[index]))).collect();
    lines.extend(beside(ui).map(|value| (Kind::Phone, ui.strings.t("panel_phone"), value)));
    let times = &ui.extras.times;
    let time = (times.high > 0.0 && tally.left > 0).then(|| span(times.low, times.high)).map(|words| if words.starts_with('<') { words } else { format!("~ {words}") });
    Some(Said { done: number(tally.done()), total: number(tally.total()), percent: format!("{} %", tally.percent()), share: tally.done() as f32 / total,
                good: (tally.done() - tally.failed) as f32 / total, lines, time, elapsed })
}

/// The card in `room` pixels of height at most, None when the queue is empty. Short of room, what is said elsewhere goes first: the
/// time elapsed, then the quiet outcomes; what is done and its bar stay.
pub fn layout(ui: &Ui, text: &mut Text, s: Scale, at: (i32, i32), width: i32, room: i32) -> Option<Card> {
    if ui.queue.rows.is_empty() {
        return None;
    }
    let tally = Tally::of(&ui.queue.rows);
    let line = text.line_height(Style::ui(s.pt(9.0))) + s.px(1.0);
    let head = text.line_height(Style::bold(s.pt(11.0)));
    let height = |part: &Part| match part {
        Part::Head => head + s.px(4.0),
        Part::Bar => s.px(6.0) + s.px(7.0),
        Part::Line(_) | Part::Phone => line,
        Part::Time => s.px(7.0) + 2 * line,
        Part::Elapsed => line,
    };
    let mut parts = vec![Part::Head, Part::Bar];
    parts.extend(lines_shown(&tally, ui.converting).into_iter().map(Part::Line));
    if beside(ui).is_some() {
        parts.push(Part::Phone);
    }
    let times = &ui.extras.times;
    if times.high > 0.0 && tally.left > 0 {
        parts.push(Part::Time);
    }
    if ui.converting && !times.elapsed.is_empty() {
        parts.push(Part::Elapsed);
    }
    let pad = s.px(8.0);
    let tall = |parts: &[Part]| parts.iter().map(height).sum::<i32>() + 2 * pad;
    for least in [Part::Elapsed, Part::Line(6), Part::Line(3), Part::Line(2), Part::Line(1), Part::Time, Part::Line(5), Part::Line(0), Part::Phone, Part::Line(4)] {
        if tall(&parts) <= room {
            break;
        }
        parts.retain(|part| *part != least);
    }
    if tall(&parts) > room {
        return None;
    }
    let rect = Rect::new(at.0, at.1, width, tall(&parts));
    let mut card = Card { rect, ..Card::default() };
    let mut y = rect.y + pad;
    for part in parts {
        if part == Part::Time {
            let mark = s.px(14.0);
            card.info = Rect::new(rect.right() - pad - mark, y + s.px(7.0) + (line - mark) / 2, mark, mark);
        }
        let next = y + height(&part);
        card.parts.push((part, y));
        y = next;
    }
    Some(card)
}

pub fn paint(ui: &Ui, card: &Card, hover: bool, p: &mut Paint) {
    let pal = p.pal;
    let tally = Tally::of(&ui.queue.rows);
    let number = |value: usize| compact_number(value as i64, &ui.language, i64::MAX);
    p.c.round_rect(card.rect, p.px(6.0), pal.subtle_border);
    p.c.round_rect(card.rect.inset(1, 1), p.px(6.0) - 1, pal.panel);
    let (left, right) = (card.rect.x + p.px(9.0), card.rect.right() - p.px(9.0));
    let (style, bold, big) = (p.ui(9.0), p.bold(9.0), p.bold(11.0));
    let line = p.text.line_height(style);
    for &(part, y) in &card.parts {
        match part {
            Part::Head => {
                let done = number(tally.done());
                let x = left + p.text.draw(p.c, &done, left, y, big, pal.text);
                let under = p.text.line_height(big) - line;
                let percent = format!("{} %", tally.percent());
                let room = right - x - p.text.width(&percent, style) - p.px(6.0);
                let rest = p.text.elide(&format!(" / {}", number(tally.total())), room.max(0), style);
                p.text.draw(p.c, &rest, x, y + under - p.px(1.0), style, pal.muted);
                p.text_right(right, y + under - p.px(1.0), right - x, &percent, style, pal.gold);
            }
            Part::Bar => {
                let track = Rect::new(left, y, right - left, p.px(6.0));
                p.c.round_rect(track, track.h / 2, pal.field);
                let total = tally.total().max(1) as f32;
                let good = tally.done() - tally.failed;
                let full = (track.w as f32 * tally.done() as f32 / total).round() as i32;
                if tally.failed > 0 && full > 0 {
                    p.c.round_rect(Rect::new(left, y, full.max(track.h), track.h), track.h / 2, pal.error);
                }
                if good > 0 {
                    let w = (track.w as f32 * good as f32 / total).round() as i32;
                    p.c.round_rect(Rect::new(left, y, w.max(track.h), track.h), track.h / 2, pal.gold);
                }
            }
            Part::Line(index) => {
                let ink: Rgb = match index { 0 => pal.success, 4 => pal.error, _ => pal.text };
                let value = number(values(&tally)[index]);
                let w = p.text.width(&value, bold);
                p.text.draw(p.c, &value, right - w, y, bold, ink);
                let label = p.text.elide(&ui.strings.t(LABELS[index]), right - left - w - p.px(6.0), style);
                p.text.draw(p.c, &label, left, y, style, pal.muted);
            }
            Part::Phone => {
                let value = beside(ui).unwrap_or_default();
                let w = p.text.width(&value, bold);
                p.text.draw(p.c, &value, right - w, y, bold, pal.gold);
                let label = p.text.elide(&ui.strings.t("panel_phone"), right - left - w - p.px(6.0), style);
                p.text.draw(p.c, &label, left, y, style, pal.muted);
            }
            Part::Time => {
                p.c.fill(Rect::new(left, y + p.px(3.0), right - left, 1), pal.subtle_border);
                let top = y + p.px(7.0);
                let label = p.text.elide(&ui.strings.t("panel_time"), card.info.x - left - p.px(4.0), style);
                p.text.draw(p.c, &label, left, top, style, pal.muted);
                p.note_mark(card.info, hover);
                let words = span(ui.extras.times.low, ui.extras.times.high);
                let words = if words.starts_with('<') { words } else { format!("~ {words}") };
                p.text.draw(p.c, &words, left, top + line + p.px(1.0), bold, pal.gold);
            }
            Part::Elapsed => {
                let w = p.text.width(&ui.extras.times.elapsed, style);
                p.text.draw(p.c, &ui.extras.times.elapsed, right - w, y, style, pal.text);
                let label = p.text.elide(&ui.strings.t("panel_elapsed"), right - left - w - p.px(6.0), style);
                p.text.draw(p.c, &label, left, y, style, pal.muted);
            }
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_queue_says_what_became_of_its_games() {
        let mut tally = Tally { ready: 407, same: 7, failed: 17, left: 4390, ..Tally::default() };
        assert_eq!((tally.done(), tally.total(), tally.percent()), (431, 4821, 8));
        tally = Tally { ready: 999, left: 1, ..Tally::default() };
        assert_eq!(tally.percent(), 99, "never 100 % while a game is left");
        assert_eq!(Tally::default().percent(), 0);
    }

    #[test]
    fn a_row_refused_when_it_was_added_is_never_work() {
        // Vicious, 16 December 2026: 12 CD-i games, one of an unknown system, nothing converted: the card said « 1 / 12 · 8 % »
        let row = |status: &str, result: &str| {
            let mut row = Row::from_json(&crate::json::Json::parse(&format!(r#"{{"key":"k","title":"t","system":"cdi","status":"{status}"}}"#)).unwrap());
            row.result = crate::json::Json::parse(result).unwrap();
            row
        };
        let mut rows: Vec<Row> = (0..11).map(|_| row("waiting", "null")).collect();
        rows.push(row("unrecognized", "null"));
        let tally = Tally::of(&rows);
        assert_eq!((tally.done(), tally.total(), tally.percent(), tally.refused), (0, 11, 0, 1), "0 / 11, the refused one apart");
        assert_eq!(lines_shown(&tally, false), [6], "before a line: no « Left », no « Skipped », only « Not supported »");
        assert_eq!(lines_shown(&tally, true), [5, 6], "while it runs: « Left » too");
        // a skip the conversion decided is work done; a skip known when it was added is not
        rows[0] = row("skipped", r#"{"status":"skipped"}"#);
        rows[1] = row("skipped", "null");
        rows[2] = row("measured", r#"{"status":"measured"}"#);
        let tally = Tally::of(&rows);
        assert_eq!((tally.ignored, tally.refused, tally.failed, tally.done(), tally.total()), (2, 2, 0, 2, 10));
    }

    #[test]
    fn the_time_left_is_short_and_never_narrower_than_the_estimate() {
        assert_eq!(span(120.5 * 3600.0, 154.5 * 3600.0), "120–155 h");
        assert_eq!(span(12.0 * 60.0, 25.5 * 60.0), "10–30 min");
        assert_eq!(span(50.0 * 60.0, 131.0 * 60.0), "50 min – 2 h 20");
        assert_eq!(span(20.0, 80.0), "< 2 min");
        assert_eq!(span(9.5 * 3600.0, 12.2 * 3600.0), "9 h 30 – 13 h");
    }
}
