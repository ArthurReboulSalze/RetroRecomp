//! The bar at the left: the name, the three parts of the program, the page's own buttons, what goes on, « More » with the network's and the phone's
//! signs, the player. Open it says everything in words; folded its pictures stay, with the same hints. A low window loses the least first:
//! the motto and the tip, then the player's figures, then the words of the queue at a glance.

use super::kit::{self, hair, plain, strong, Kind, Said, BODY, SMALL};
use super::pictures::Thin;
use super::Placed;
use crate::account::Corner;
use crate::app::Ui;
use crate::gfx::Rect;
use crate::looks::title_in;
use crate::paint::{Paint, Scale, State};
use crate::progress;
use crate::text::Text;
use crate::theme::Rgb;
use crate::view::{Btn, Layout, Target};

/// The heights at which the bar tightens (design pixels of the whole window).
const TALL: f32 = 860.0;
const MIDDLE: f32 = 720.0;
const LOW: f32 = 601.0;
/// Folded and under this, two buttons share a place and the two signs stay in « More » only.
const FOLDED_LOW: f32 = 691.0;

/// The badges by the player's name: the plain bold, not the thickened one, which fills such small capitals (« X68K » read « X65K »).
fn badge_style(s: Scale) -> crate::text::Style {
    crate::text::Style::bold(10.0 * s.0)
}

/// The measures of one height of window.
#[derive(Clone, Copy)]
struct Steps {
    top: f32,
    under_name: f32,
    part: f32,
    apart: f32,
    primary: f32,
    second: f32,
    plain: f32,
    gap: f32,
}

fn steps(height: f32, folded: bool) -> Steps {
    let mut steps = if height >= TALL {
        Steps { top: 14.0, under_name: 12.0, part: 38.0, apart: 10.0, primary: 46.0, second: 40.0, plain: 36.0, gap: 8.0 }
    } else if height >= MIDDLE {
        Steps { top: 14.0, under_name: 8.0, part: 38.0, apart: 10.0, primary: 46.0, second: 40.0, plain: 36.0, gap: 8.0 }
    } else if height >= LOW {
        Steps { top: 10.0, under_name: 8.0, part: 34.0, apart: 7.0, primary: 42.0, second: 36.0, plain: 36.0, gap: 6.0 }
    } else {
        Steps { top: 8.0, under_name: 4.0, part: 32.0, apart: 5.0, primary: 40.0, second: 34.0, plain: 34.0, gap: 6.0 }
    };
    if folded {
        (steps.top, steps.under_name) = (12.0, 12.0);
    }
    steps
}

/// The queue at a glance, placed: how far it is, one line of words an outcome that happened, what runs and since when, the time left with its « i ».
#[derive(Clone, Default, Debug)]
pub struct Glance {
    pub rect: Rect,
    pub info: Rect,
    /// The big figures' size, and where they stand.
    big: f32,
    head: i32,
    track: Rect,
    /// (what it counts, its name, its value, where).
    words: Vec<(progress::Kind, String, String, (i32, i32))>,
    split: Option<i32>,
    running: Option<i32>,
    time: Option<(String, i32)>,
}

/// The machines of the games made, family by family, in the open bar: a click shows that machine's games alone, as the list of machines does.
#[derive(Clone, Default, Debug)]
pub struct Machines {
    pub view: Rect,
    pub lines: Vec<Line>,
    /// How far it scrolls, and a line's height.
    pub most: i32,
    pub row: i32,
}

/// A machine (its place in the console list, 0 for all of them), or a family's name over its machines.
#[derive(Clone, Debug)]
pub struct Line {
    pub index: Option<usize>,
    pub rect: Rect,
    words: String,
    maker: String,
    count: String,
}

/// The machines that have games, in `room`; none when it is too low for a few of them: the page keeps its list then.
fn machines(ui: &Ui, s: Scale, room: Rect) -> Machines {
    let row = s.px(if room.h >= s.px(260.0) { 31.0 } else { 28.0 });
    if room.h < 4 * row || ui.games.list.is_empty() {
        return Machines::default();
    }
    let mut counts: std::collections::HashMap<&str, usize> = Default::default();
    for game in &ui.games.list {
        *counts.entry(game.system.as_str()).or_default() += 1;
    }
    let mut lines = vec![(Some(0), ui.strings.t("all_consoles"), String::new(), ui.games.list.len().to_string())];
    let mut last = "";
    for (at, id) in ui.system_order.iter().enumerate() {
        let (Some(system), Some(count)) = (ui.systems.get(id), counts.get(id.as_str())) else { continue };
        if !system.family.is_empty() && system.family != last {
            lines.push((None, ui.strings.t(&format!("family_{}", system.family)).to_uppercase(), String::new(), String::new()));
        }
        last = &system.family;
        lines.push((Some(at + 1), system.label.clone(), system.maker.clone(), count.to_string()));
    }
    let caption = s.px(26.0);
    let tall: i32 = lines.iter().map(|(index, ..)| if index.is_some() { row } else { caption }).sum();
    let view = Rect { h: room.h.min(tall), ..room };
    let most = (tall - view.h).max(0);
    let mut y = view.y - ui.machines_down.clamp(0, most);
    let lines = lines.into_iter().map(|(index, words, maker, count)| {
        let h = if index.is_some() { row } else { caption };
        y += h;
        Line { index, rect: Rect::new(view.x, y - h, view.w, h), words, maker, count }
    }).collect();
    Machines { view, lines, most, row }
}

/// The parts of the program, their pictures and their words.
pub const PARTS: [(Btn, Thin, &str); 3] = [(Btn::Queue, Thin::Convert, "start_word"), (Btn::Library, Thin::Games, "compiled_games"), (Btn::Multiplayer, Thin::Multi, "mp_title")];

pub fn layout(ui: &Ui, text: &mut Text, s: Scale, l: &mut Layout, m: &mut Placed) {
    let height = l.size.1 as f32 / s.0;
    let at = steps(height, m.folded);
    let (tall, middle) = (height >= TALL, height >= MIDDLE);
    let (x, w) = if m.folded { (s.px(12.0), s.px(46.0)) } else { (s.px(12.0), s.px(242.0)) };
    // the bar is the « header » of view::hit: the name and the player answer inside it
    l.header = m.bar;
    // --- the name, or the logo
    let mut y = s.px(at.top);
    if m.folded {
        let (logo_w, logo_h) = ui.logo.as_ref().map_or((s.px(27.0), s.px(27.0)), |logo| ((logo.width as f32 * s.0 * 27.0 / logo.height.max(1) as f32).round() as i32, s.px(27.0)));
        let top = y + (s.px(36.0) - logo_h) / 2;
        // no cell: the click's place is the picture's own rectangle (view::hit)
        (l.wordmark, l.wordmark_right, l.tagline) = ((x + (w - logo_w) / 2, top, 0), x + (w + logo_w) / 2, (x, top + logo_h));
        y += s.px(36.0);
    } else {
        y += s.px(2.0);
        let cell = s.px(3.0).max(2);
        let wide = crate::theme::wordmark().1 * cell;
        l.wordmark = (x + (w - wide) / 2, y + (s.px(36.0) - 8 * cell) / 2, cell);
        l.wordmark_right = l.wordmark.0 + wide;
        l.tagline = (l.wordmark.0, l.wordmark.1 + 8 * cell);
        y += s.px(36.0);
        if tall {
            let line = text.line_height(plain(s, 10.5));
            m.motto = Some(Rect::new(x, y + s.px(2.0), w, line));
            y += s.px(2.0) + line;
        }
    }
    y += s.px(at.under_name);
    // --- the parts
    for (index, (btn, _, _)) in PARTS.into_iter().enumerate() {
        y += if index > 0 { s.px(2.0) } else { 0 };
        l.buttons.push((btn, Rect::new(x, y, w, s.px(at.part))));
        y += s.px(at.part);
    }
    let split = |y: &mut i32, m: &mut Placed| {
        *y += s.px(at.apart);
        m.splits.push(Rect::new(x + s.px(4.0), *y, w - s.px(8.0), hair(s)));
        *y += hair(s) + s.px(at.apart);
    };
    split(&mut y, m);
    // --- from the bottom: the player, a line, « More » with the two signs
    let bottom = m.bar.bottom() - s.px(6.0);
    let full = tall && !m.folded;
    m.short = !full;
    let mut foot = player(ui, text, s, l, m, (x, w), bottom, full);
    foot -= s.px(at.apart) + hair(s);
    m.splits.push(Rect::new(x + s.px(4.0), foot, w - s.px(8.0), hair(s)));
    foot -= s.px(at.apart);
    let tool = s.px(32.0);
    if m.folded {
        let signs = if height >= FOLDED_LOW { 1 + ui.phone.offered as i32 } else { 0 };
        let top = foot - signs * (tool + s.px(2.0)) - s.px(at.part);
        l.buttons.push((Btn::More, Rect::new(x, top, w, s.px(at.part))));
        for (index, btn) in [Btn::Visible, Btn::Phone].into_iter().take(signs as usize).enumerate() {
            l.buttons.push((btn, Rect::new(x + (w - tool) / 2, top + s.px(at.part) + s.px(2.0) + index as i32 * (tool + s.px(2.0)), tool, tool)));
        }
        foot = top;
    } else {
        let top = foot - s.px(at.part);
        let mut right = x + w;
        for btn in [Btn::Phone, Btn::Visible].into_iter().filter(|btn| *btn != Btn::Phone || ui.phone.offered) {
            right -= tool;
            l.buttons.push((btn, Rect::new(right, top + (s.px(at.part) - tool) / 2, tool, tool)));
            right -= s.px(4.0);
        }
        l.buttons.push((Btn::More, Rect::new(x, top, right - x, s.px(at.part))));
        foot = top;
    }
    // --- between them: the page's own buttons, then what goes on
    let first = l.buttons.len();
    y = page_buttons(ui, text, s, l, m, (x, w), y, at, middle, height);
    // a window lower than the bar's buttons (the least one of a small screen at 150 or 200 %): what does not fit over « More » is left to its menu,
    // which lists it first. Nothing is ever placed under « More » or the player (review of 30 December 2026)
    let limit = foot - s.px(2.0);
    let mut left_out = Vec::new();
    let mut at_button = 0;
    l.buttons.retain(|(btn, rect)| {
        at_button += 1;
        let fits = at_button <= first || rect.bottom() <= limit;
        if !fits {
            left_out.push(*btn);
        }
        fits
    });
    if !left_out.is_empty() {
        y = l.buttons[first..].iter().map(|(_, rect)| rect.bottom() + s.px(at.gap)).max().unwrap_or(y.min(limit));
    }
    *ui.bar_left_out.borrow_mut() = left_out;
    middle_of(ui, text, s, l, m, (x, w), (y, foot), height);
    // --- over « More », on every page: a long job that the queue's figures do not say (ROMs read, a line prepared or stopped, games deleted). It
    // takes its line only where nothing is lost for it: beside the queue's ring, or where it would hide the queue's figures or the machines, the
    // window's last line says it instead (page.rs, footer)
    if ui.doing().is_some() && !(m.folded && m.ring.is_some()) {
        let had = kept(l, m);
        let h = s.px(if m.folded { 30.0 } else { 34.0 });
        let voice = Rect::new(x, foot - h - s.px(2.0), w, h);
        middle_of(ui, text, s, l, m, (x, w), (y, voice.y), height);
        if voice.y >= y + s.px(4.0) && had == kept(l, m) {
            m.voice = Some(voice);
        } else {
            middle_of(ui, text, s, l, m, (x, w), (y, foot), height);
        }
    }
}

/// What a silent job's line must leave as it was: the queue at a glance with every word it had, its ring, the machines, the tip.
pub(super) fn kept(l: &Layout, m: &Placed) -> (Option<(i32, usize, bool)>, bool, bool, bool) {
    let glance = m.glance.as_ref().map(|glance| (glance.rect.h, glance.words.len(), glance.time.is_some()));
    (glance, m.ring.is_some(), m.machines.lines.is_empty(), l.tip.is_some())
}

/// What stands between the page's buttons and « More », from `y` to `foot`: the queue at a glance or its ring, the machines of the games made, the tip. Placed
/// again from nothing at each call.
#[allow(clippy::too_many_arguments)]
fn middle_of(ui: &Ui, text: &mut Text, s: Scale, l: &mut Layout, m: &mut Placed, (x, w): (i32, i32), (mut y, foot): (i32, i32), height: f32) {
    (m.glance, m.ring, m.machines) = (None, None, Machines::default());
    (l.tip, l.tip_arrow) = (None, Rect::default());
    l.tip_lines.clear();
    let room = foot - s.px(8.0) - y;
    // the queue at rest is told on its own page; what runs, on every one
    let told = ui.converting || !ui.games.open && !ui.options_open;
    if !m.folded && ui.games.open && !ui.options_open && !ui.multi_shown() {
        // the machines take the room; under them, what runs
        ui.carded.set(true);
        let mut end = foot - s.px(10.0);
        if ui.converting {
            m.glance = glance(ui, text, s, Rect::new(x, y, w, room), if height >= LOW { 1 } else { 0 });
            if let Some(glance) = &mut m.glance {
                glance.moved(end - glance.rect.bottom());
                end = glance.rect.y - s.px(10.0);
            }
        }
        m.machines = machines(ui, s, Rect::new(x, y + s.px(4.0), w, end - y - s.px(4.0)));
        ui.carded.set(m.glance.is_some());
        return;
    }
    ui.carded.set(!ui.queue.rows.is_empty());       // before the running line is measured: with the figures beside it, it says them no more
    if m.folded {
        let side = s.px(40.0);
        if progress::said(ui).is_some() && told && room >= side + s.px(2.0) {
            m.ring = Some(Rect::new(x + (w - side) / 2, y + s.px(2.0), side, side));
        }
    } else {
        let shown = if height >= MIDDLE { 2 } else if height >= LOW { 1 } else { 0 };
        let above = if height >= LOW { s.px(4.0) } else { 0 };
        m.glance = glance(ui, text, s, Rect::new(x, y + above, w, room - above), shown).filter(|_| told);
        if let Some(glance) = &m.glance {
            y = glance.rect.bottom();
        }
        // the tip of the day, at the foot, when nothing runs and the room is there
        if ui.tips && !ui.converting && ui.ready {
            tip(ui, text, s, l, Rect::new(x, y + s.px(8.0), w, foot - s.px(10.0) - y - s.px(8.0)));
        }
    }
    ui.carded.set(m.glance.is_some() || m.ring.is_some());
}

impl Glance {
    /// The same `down` pixels lower.
    fn moved(&mut self, down: i32) {
        for y in [&mut self.rect.y, &mut self.head, &mut self.track.y].into_iter().chain(self.split.as_mut()).chain(self.running.as_mut()).chain(self.time.as_mut().map(|(_, y)| y))
            .chain(self.words.iter_mut().map(|(_, _, _, (_, y))| y)) {
            *y += down;
        }
        if !self.info.is_empty() {
            self.info.y += down;
        }
    }
}

/// The page's own buttons under the line; the height reached.
#[allow(clippy::too_many_arguments)]
fn page_buttons(ui: &Ui, text: &mut Text, s: Scale, l: &mut Layout, m: &Placed, (x, w): (i32, i32), top: i32, at: Steps, middle: bool, height: f32) -> i32 {
    let gap = s.px(at.gap);
    let mut y = top;
    let row = |l: &mut Layout, y: &mut i32, btn: Btn, h: f32| {
        l.buttons.push((btn, Rect::new(x, *y, w, s.px(h))));
        *y += s.px(h) + gap;
    };
    if ui.options_open {
        return y;
    }
    if ui.games.open {
        if !ui.multi_shown() {
            row(l, &mut y, Btn::Play, at.primary);
            row(l, &mut y, Btn::Reconvert, at.second);
        } else if ui.mp.role.is_none() {
            // (in a room, the pane has all there is to do)
            row(l, &mut y, Btn::MpHost, at.primary);
            row(l, &mut y, Btn::MpJoin, at.second);
        }
        if ui.converting {
            row(l, &mut y, Btn::GamesStop, at.plain);
        }
        return y;
    }
    row(l, &mut y, Btn::ConvertAll, at.primary);
    if !m.folded {
        row(l, &mut y, Btn::Convert, at.second);
    }
    if m.folded {
        if height < FOLDED_LOW && !ui.converting {
            row(l, &mut y, Btn::Convert, at.second);
            row(l, &mut y, Btn::Retry, at.plain);           // Pause and Stop have nothing to hold: their room is the ring's
        } else if height < FOLDED_LOW {
            // a line runs in a low window: what holds it comes before what adds to it (the last ones are the first left to « More »)
            for (btn, h) in [(Btn::Pause, at.plain), (Btn::Stop, at.plain), (Btn::Convert, at.second), (Btn::Retry, at.plain)] {
                row(l, &mut y, btn, h);
            }
        } else {
            row(l, &mut y, Btn::Convert, at.second);
            for btn in [Btn::Pause, Btn::Stop, Btn::Retry] {
                row(l, &mut y, btn, at.plain);
            }
        }
        return y;
    }
    let h = s.px(at.plain);
    let apart = s.px(8.0);
    let small = if middle { 0 } else { s.px(36.0) + apart };
    // a long « Resume » takes from « Stop », then from what is between them; « Pause » is as wide, so that a click on it moves nothing
    let mut wide = |key: &str| kit::button_width(text, s, &ui.strings.t(key), None, false) - 2 * s.px(5.0);
    let (first, last) = (wide("pause_word").max(wide("resume_word")), wide("stop"));
    let apart = if first + last + apart + small > w { s.px(4.0) } else { apart };
    let small = if small > 0 { s.px(36.0) + apart } else { 0 };
    let half = (w - small - apart) / 2;
    let first = first.min(2 * half - last).max(half);
    l.buttons.push((Btn::Pause, Rect::new(x, y, first, h)));
    l.buttons.push((Btn::Stop, Rect::new(x + first + apart, y, 2 * half - first, h)));
    if small > 0 {
        l.buttons.push((Btn::Retry, Rect::new(x + w - s.px(36.0), y, s.px(36.0), h)));
    }
    y += h + gap;
    if small == 0 {
        row(l, &mut y, Btn::Retry, at.plain);
    }
    y
}

/// The queue at a glance in `room`: `shown` 2 with its words, 1 without them, 0 the figures and the bar alone. Short of room the words that are said
/// elsewhere go first, as in today's card.
fn glance(ui: &Ui, text: &mut Text, s: Scale, room: Rect, shown: i32) -> Option<Glance> {
    let said = progress::said(ui)?;
    let (side, top, under) = match shown { 2 => (12.0, 11.0, 10.0), 1 => (12.0, 8.0, 8.0), _ => (12.0, 5.0, 7.0) };
    let inner = (room.x + hair(s) + s.px(side), room.w - 2 * (hair(s) + s.px(side)));
    let big = if shown == 0 { 14.0 } else { 19.0 };
    let words = plain(s, 12.5);
    let line = text.line_height(words);
    let figures = strong(s, 12.5);
    let mut left_out = 0;
    // as many words as fit; what is said elsewhere goes first
    let order = [progress::Kind::Refused, progress::Kind::Ignored, progress::Kind::Same, progress::Kind::There, progress::Kind::Phone, progress::Kind::Left, progress::Kind::Ready, progress::Kind::Failed];
    loop {
        let mut g = Glance { rect: Rect::new(room.x, room.y, room.w, 0), big, ..Glance::default() };
        g.head = room.y + hair(s) + s.px(top);
        let mut y = g.head + text.line_height(strong(s, big)) + s.px(if shown == 2 { 6.0 } else { 3.0 });
        g.track = Rect::new(inner.0, y, inner.1, s.px(6.0));
        y += s.px(6.0);
        if shown == 2 {
            let kept: Vec<_> = said.lines.iter().filter(|(kind, _, _)| !order[..left_out.min(order.len())].contains(kind)).collect();
            if !kept.is_empty() {
                y += s.px(8.0);
                let mut x = inner.0;
                for (index, (kind, name, value)) in kept.into_iter().enumerate() {
                    let wide = text.width(name, words) + s.px(4.0) + text.width(value, figures);
                    if index > 0 && x + wide > inner.0 + inner.1 {
                        (x, y) = (inner.0, y + line + s.px(2.0));
                    }
                    g.words.push((*kind, name.clone(), value.clone(), (x, y)));
                    x += wide + s.px(14.0);
                }
                y += line;
            }
        }
        if shown > 0 && (ui.converting || said.time.is_some()) {
            if shown == 2 {
                y += s.px(7.0);
                g.split = Some(y);
                y += hair(s);
            }
            y += s.px(if shown == 2 { 7.0 } else { 5.0 });
            if ui.converting {
                g.running = Some(y);
                y += line;
            }
            if let (Some(time), true) = (&said.time, shown == 2 && left_out <= order.len()) {
                y += if g.running.is_some() { s.px(3.0) } else { 0 };
                g.time = Some((time.clone(), y));
                let mark = s.px(16.0);
                g.info = Rect::new(inner.0 + inner.1 - mark, y + (line - mark) / 2, mark, mark);
                y += line;
            }
        }
        g.rect.h = y + s.px(under) + hair(s) - room.y;
        if g.rect.h <= room.h {
            return Some(g);
        }
        left_out += 1;
        if left_out > order.len() + 1 {
            return if shown > 0 { glance(ui, text, s, room, shown - 1) } else { None };
        }
    }
}

fn tip(ui: &Ui, text: &mut Text, s: Scale, l: &mut Layout, room: Rect) {
    let style = plain(s, 12.5);
    let words = crate::view::tip_text(ui);
    let lines = text.wrap(&words, room.w - 2 * s.px(12.0), style);
    let line = (18.0 * s.0).round() as i32;
    let h = s.px(10.0 + 24.0 + 4.0 + 10.0) + lines.len() as i32 * line;
    if h > room.h {
        return;
    }
    let cell = Rect::new(room.x, room.bottom() - h, room.w, h);
    let arrow = s.px(24.0);
    l.tip_arrow = Rect::new(cell.right() - s.px(8.0) - arrow, cell.y + s.px(10.0), arrow, arrow);
    (l.tip, l.tip_lines) = (Some(cell), lines);
}

/// The player at the foot: his portrait, his name and title; in a high window his figures and the two buttons too. The top reached.
#[allow(clippy::too_many_arguments)]
fn player(ui: &Ui, text: &mut Text, s: Scale, l: &mut Layout, m: &mut Placed, (x, w): (i32, i32), bottom: i32, full: bool) -> i32 {
    let player = &ui.player;
    // the portrait in its cell: smaller in a frame bought in the shop, so that both hold there (as in today's corner)
    let side = s.px(42.0);
    let hole = player.frame.as_ref().filter(|_| player.signed).map(|(_, hold)| hold.hole);
    let (portrait, _) = crate::account::portrait_size(s, hole, (50.0, 42.0));
    let centred = |x: i32, y: i32| Rect::new(x + (side - portrait) / 2, y + (side - portrait) / 2, portrait, portrait);
    let mut corner = Corner { name_size: 0.0, ..Corner::default() };
    if m.folded {
        let top = bottom - side - s.px(4.0);
        corner.portrait = centred(x + (w - side) / 2, top);
        m.account = Rect::new(x, top - s.px(4.0), w, side + s.px(8.0));
        l.buttons.push((Btn::Account, m.account));
        l.corner = corner;
        return m.account.y;
    }
    let (left, right) = (x + s.px(4.0), x + w - s.px(4.0));
    let mut y = bottom - s.px(4.0);
    // the two buttons, then the figures over them
    if full {
        let h = s.px(30.0);
        y -= h;
        let style = plain(s, SMALL);
        let words = [ui.tr("leaderboard"), ui.tr(if player.signed { "account_sign_out" } else { "account_sign_in" })];
        let own = words.each_ref().map(|word| text.width(word, style) + s.px(15.0 + 5.0 + 14.0));
        let gap = s.px(6.0);
        let (from, room) = (x + s.px(2.0), w - s.px(4.0));
        let spare = (room - gap - own[0] - own[1]).max(0) / 2;
        let first = (own[0] + spare).min(room - gap - s.px(60.0));
        l.buttons.push((Btn::Board, Rect::new(from, y, first, h)));
        l.buttons.push((Btn::Sign, Rect::new(from + first + gap, y, room - gap - first, h)));
        y -= s.px(8.0);
        let numbers = player.numbers(ui);
        if !numbers.is_empty() {
            let (value_h, word_h) = (text.line_height(strong(s, BODY)), text.line_height(plain(s, 10.5)));
            y -= value_h + word_h;
            let cell = (right - left - s.px(8.0)) / 3;
            for (index, (value, word)) in numbers.into_iter().enumerate() {
                let at = left + s.px(4.0) + index as i32 * cell;
                corner.numbers.push((value, word, Rect::new(at, y, cell - s.px(4.0), value_h), Rect::new(at, y + value_h, cell - s.px(4.0), word_h)));
            }
            y -= s.px(8.0);
        } else {
            // the invitation, a failure
            let style = plain(s, SMALL);
            let line = text.line_height(style);
            let lines: Vec<String> = player.notes(ui).iter().flat_map(|note| text.wrap(note, right - left - s.px(8.0), style)).take(3).collect();
            y -= lines.len() as i32 * line;
            for (index, note) in lines.into_iter().enumerate() {
                corner.notes.push((note, Rect::new(left + s.px(4.0), y + index as i32 * line, right - left - s.px(8.0), line)));
            }
            y -= s.px(6.0);
        }
    }
    let head = Rect::new(left, y - s.px(50.0), right - left, s.px(50.0));
    corner.portrait = centred(head.x + s.px(4.0), head.y + s.px(4.0));
    let from = head.x + s.px(4.0) + side + s.px(10.0);
    let room = head.right() - s.px(4.0) - from;
    let (name_font, title_font) = (strong(s, 14.0), plain(s, 11.5));
    let place = player.place().map(|place| place.to_string());
    let medal = place.as_ref().map_or(0, |place| s.px(18.0).max(text.width(place, strong(s, 10.5)) + s.px(8.0)));
    let looks = if player.signed { player.looks.clone() } else { crate::looks::Looks::default() };
    let badges = if looks.badges.is_empty() { 0 } else { crate::looks::badges_width(text, &looks.badges, badge_style(s), s.0) + s.px(10.0) };
    let title = if player.signed { title_in(&player.title, &ui.language) } else { String::new() };
    // the pseudonym's hint stands where the title would, until the player has chosen one
    let second = if !title.is_empty() { title } else if player.signed && corner.notes.is_empty() { player.notes(ui).into_iter().next().unwrap_or_default() } else { String::new() };
    let (name_h, title_h) = (text.line_height(name_font), text.line_height(title_font));
    let second_h = if second.is_empty() && looks.pin.is_none() { 0 } else { title_h + s.px(1.0) };
    let top = head.y + (head.h - name_h - second_h) / 2;
    let mut at = from;
    if let Some(place) = place {
        let side = s.px(18.0);
        corner.medal = Some((place, Rect::new(at, top + (name_h - side) / 2, medal, side)));
        at += medal + s.px(6.0);
    }
    let name = player.shown_name(ui);
    let name_w = text.width(&name, name_font).min((from + room - at - badges).max(s.px(20.0)));
    corner.name = Rect::new(at, top, name_w, name_h);
    if badges > 0 {
        corner.badge = Some(Rect::new(corner.name.right() + s.px(6.0), top, badges - s.px(10.0), name_h));
    }
    let mut at = from;
    if looks.pin.is_some() {
        let pin = s.px(crate::looks::PIN_SIZE);
        corner.pin = Some(Rect::new(at, top + name_h + s.px(1.0) + (title_h - pin) / 2, pin, pin));
        at += pin + s.px(5.0);
    }
    if !second.is_empty() {
        corner.title = Some((text.elide(&second, from + room - at, title_font), Rect::new(at, top + name_h + s.px(1.0), from + room - at, title_h)));
    }
    m.account = head;
    if !full {
        l.buttons.push((Btn::Account, head));
    }
    l.corner = corner;
    head.y
}

/// How `btn` stands: under the pointer, held, or greyed.
pub fn state_of(ui: &Ui, btn: Btn) -> State {
    let target = Target::Button(btn);
    State { hover: ui.hover == Some(target), pressed: ui.pressed == Some(target) && ui.hover == Some(target), disabled: !ui.enabled(btn), keyed: false }
}

pub fn paint(ui: &mut Ui, l: &Layout, m: &Placed, p: &mut Paint) {
    let t = p.tones();
    // --- the name or the logo
    if m.folded {
        let h = p.px(27.0);
        if let Some(logo) = &ui.logo {
            let w = (logo.width as f32 * h as f32 / logo.height.max(1) as f32).round() as i32;
            let key = (h, t.text, t.accent);
            let mut kept = ui.bar_logo.take().filter(|(made, _)| *made == key);
            if kept.is_none() {
                kept = Some((key, crate::looks::logo(&crate::png::resize(logo, w.max(1) as usize, h.max(1) as usize), &p.pal)));
            }
            if let Some((_, picture)) = &kept {
                p.c.image(picture, l.wordmark.0, l.wordmark.1);
            }
            ui.bar_logo = kept;
        }
    } else {
        let (x, y, cell) = l.wordmark;
        for (column, row, hyphen) in crate::theme::wordmark().0 {
            p.c.fill(Rect::new(x + column * cell, y + row * cell, cell, cell), if hyphen { t.accent } else { t.text });
        }
    }
    if let Some(at) = m.motto.filter(|_| ui.ready) {
        let style = plain(p.s, 10.5);
        let words = kit::airy(p.s, &ui.strings.t("brand_tagline"));
        p.text_centred(at, &words, style, t.muted);
    }
    for split in m.splits.iter().filter(|split| split.x < m.bar.right()) {
        if split.w > split.h {
            p.shaded(*split, false, &[(0.0, t.accent, 200), (0.4, t.line, 255), (1.0, t.line, 0)]);
        } else {
            p.c.fill(*split, t.line);
        }
    }
    if !ui.ready {
        return;
    }
    for (btn, rect) in l.buttons.iter().filter(|(_, rect)| rect.x < m.bar.right()) {
        button(ui, m, p, *btn, *rect);
    }
    if let Some(glance) = &m.glance {
        paint_glance(ui, glance, p);
    }
    paint_machines(ui, &m.machines, p);
    if let (Some(ring), Some(said)) = (m.ring, progress::said(ui)) {
        paint_ring(ring, &said, p);
    }
    if let (Some(voice), Some(doing)) = (m.voice, ui.doing()) {
        paint_voice(ui, voice, &doing, m.folded, p);
    }
    if let Some(cell) = l.tip {
        p.boxed(cell, 12.0, t.bar_faint, t.bar_lit);
        let head = Rect::new(cell.x + p.px(12.0), cell.y + p.px(10.0), cell.w - p.px(24.0), p.px(24.0));
        p.thin(Thin::Bulb, t.accent, 15.0, (head.x + p.px(7.5), head.y + head.h / 2));
        let style = plain(p.s, BODY);
        p.text_left(Rect::new(head.x + p.px(22.0), head.y, head.w - p.px(50.0), head.h), &ui.strings.t("tip_word"), style, t.text);
        let state = State { hover: ui.hover == Some(Target::TipArrow), ..State::default() };
        if state.hover {
            p.filled(l.tip_arrow, 8.0, t.control);
        }
        p.thin(Thin::Right, t.accent, 15.0, l.tip_arrow.centre());
        let style = plain(p.s, 12.5);
        let (step, mut y) = ((18.0 * p.s.0).round() as i32, head.bottom() + p.px(4.0));
        for line in &l.tip_lines {
            p.text.draw(p.c, line, head.x, y, style, t.muted);
            y += step;
        }
    }
    paint_player(ui, l, m, p);
}

/// How a button of the page's group looks, its picture, its word and the count behind it; None: another of the bar's.
pub(super) fn face(ui: &Ui, btn: Btn, ground: Rgb) -> Option<(Kind, Thin, &'static str, Option<String>)> {
    let count = |many: usize| (many > 0).then(|| many.to_string());
    Some(match btn {
        Btn::ConvertAll => (Kind::Primary, Thin::ConvertAll, "start_all_word", None),
        Btn::Convert => (Kind::Tinted, Thin::Convert, "start_word", count(ui.queue.selected.len())),
        Btn::Pause if ui.paused => (Kind::Outlined(ground), Thin::Resume, "resume_word", None),
        Btn::Pause => (Kind::Outlined(ground), Thin::Pause, "pause_word", None),
        Btn::Stop | Btn::GamesStop => (Kind::Outlined(ground), Thin::Stop, "stop", None),
        Btn::Retry => (Kind::Outlined(ground), Thin::Retry, "retry", count(ui.queue.failed_keys().len())),
        Btn::Play => (Kind::Primary, Thin::Play, "play", None),
        Btn::Reconvert => (Kind::Tinted, Thin::Retry, "reconvert", count(ui.games.chosen().len()).filter(|many| many != "1")),
        Btn::MpHost => (Kind::Primary, Thin::Multi, "mp_host", None),
        Btn::MpJoin => (Kind::Tinted, Thin::SignIn, "mp_join", None),
        _ => return None,
    })
}

/// The size of its word.
pub(super) fn word_size(kind: Kind) -> f32 {
    if kind == Kind::Primary { 14.5 } else { BODY }
}

/// A button too narrow for its word is its picture alone (« Retry » beside Pause and Stop in a low window).
pub(super) fn wordless(m: &Placed, s: Scale, btn: Btn, rect: Rect) -> bool {
    m.folded || btn == Btn::Retry && rect.w < s.px(60.0)
}

/// What goes on in a part, said on it from every page: the line's figures, or the players near; then whether a room stays open there
/// while its page is away.
pub(super) fn doing(ui: &Ui, btn: Btn) -> (Option<String>, bool) {
    let near = if ui.visible { ui.nearby_count.min(99) } else { 0 };
    let figures = || progress::said(ui).map(|said| format!("{}/{}", said.done, said.total));
    let count = match btn {
        Btn::Queue if ui.queue_converting() => figures(),
        Btn::Library if ui.converting && ui.games.reconverting => figures(),
        Btn::Multiplayer if near > 0 => Some(near.to_string()),
        _ => None,
    };
    (count, btn == Btn::Multiplayer && ui.mp.role.is_some() && !crate::band::present(ui, btn))
}

fn button(ui: &Ui, m: &Placed, p: &mut Paint, btn: Btn, rect: Rect) {
    let t = p.tones();
    let state = state_of(ui, btn);
    let focused = ui.band_focus == Some(btn);
    let word = |key: &str| if m.folded { String::new() } else { ui.strings.t(key) };
    if let Some((_, icon, key)) = PARTS.into_iter().find(|(part, _, _)| *part == btn) {
        return part(ui, m, p, btn, rect, (icon, &word(key)), state, focused);
    }
    if let Some((kind, icon, key, count)) = face(ui, btn, t.window) {
        let words = if wordless(m, p.s, btn, rect) { String::new() } else { word(key) };
        return p.thin_button(rect, kind, state, focused, &Said { icon, word: &words, count, px: word_size(kind) });
    }
    match btn {
        Btn::Visible | Btn::Phone => {
            let (icon, on, lit) = if btn == Btn::Visible { (Thin::Antenna, ui.visible, ui.visible) } else { (Thin::Phone, ui.phone.serving, ui.phone.here()) };
            p.thin_tool(rect, icon, 18.0, on, state);
            if on {
                p.dot((rect.right() - p.px(9.0), rect.y + p.px(9.0)), if btn == Btn::Phone && lit { t.green } else { t.accent }, t.window);
            }
            if focused {
                p.focus_ring(rect, 9.0);
            }
        }
        Btn::More => {
            // its own menu is open: the one that stands beside it (acts.rs)
            let held = matches!(&ui.overlay, Some(crate::overlay::Overlay::Menu(menu)) if menu.at == (m.bar.right() - 2, rect.bottom()));
            line_ground(p, rect, state, held);
            let news = ui.extras.news() && ui.enabled(Btn::Update);
            if m.folded {
                p.thin(Thin::More, if state.hover { t.accent } else { t.muted }, 18.0, rect.centre());
                if news {
                    p.dot((rect.right() - p.px(12.0), rect.y + p.px(10.0)), t.accent, t.window);
                }
            } else {
                p.thin(Thin::More, if state.hover { t.accent } else { t.muted }, 18.0, (rect.x + p.px(20.0), rect.y + rect.h / 2));
                let style = plain(p.s, BODY);
                let x = rect.x + p.px(40.0);
                let words = p.text.elide(&ui.strings.t("more_word"), rect.right() - x - p.px(20.0), style);
                p.line_left(Rect::new(x, rect.y, rect.right() - x, rect.h), &words, style, t.text);
                if news {
                    let at = x + p.text.width(&words, style) + p.px(11.0);
                    p.dot((at, rect.y + rect.h / 2), t.accent, if state.hover { t.bar_lit } else { t.window });
                }
            }
            if focused {
                p.focus_ring(rect, 10.0);
            }
        }
        Btn::Board | Btn::Sign => {
            let filled = btn == Btn::Sign && !ui.player.signed;
            let (edge, inside) = if filled { (t.control, t.control) } else { (t.line, if state.hover && !state.disabled { t.control } else { t.window }) };
            p.boxed(rect, 8.0, edge, inside);
            let lit = state.hover && !state.disabled;
            if lit {
                p.lit_line(rect, 8.0, t.accent);
            }
            let (icon, key) = match btn { Btn::Board => (Thin::Trophy, "leaderboard"), _ if ui.player.signed => (Thin::SignOut, "account_sign_out"), _ => (Thin::SignIn, "account_sign_in") };
            let style = plain(p.s, SMALL);
            let words = p.text.elide(&ui.strings.t(key), rect.w - p.px(15.0 + 5.0 + 12.0), style);
            let wide = p.px(15.0) + p.px(5.0) + p.text.width(&words, style);
            let x = rect.x + (rect.w - wide) / 2;
            let ink = if state.disabled { t.disabled } else { t.text };
            p.thin(icon, if state.disabled { t.disabled } else if lit { t.accent } else { t.muted }, 15.0, (x + p.px(7.5), rect.y + rect.h / 2));
            p.line_left(Rect::new(x + p.px(20.0), rect.y, rect.right() - x - p.px(20.0), rect.h), &words, style, ink);
        }
        Btn::Account => {
            if state.hover {
                p.filled(rect, 10.0, t.bar_lit);
            }
        }
        _ => {}
    }
}

/// A line of the bar: its ground when it is chosen, held or under the pointer, and the accent's rail beside a chosen one.
fn line_ground(p: &mut Paint, rect: Rect, state: State, chosen: bool) {
    let t = p.tones();
    if chosen || state.hover {
        p.filled(rect, 10.0, if chosen || state.pressed { t.control } else { t.bar_lit });
    }
    // the rail of the chosen line; under the pointer another line grows its own, from its middle
    let whole = rect.h - 2 * p.px(11.0);
    let tall = if chosen { whole } else if state.hover && !state.disabled { (whole as f32 * p.c.lit).round() as i32 } else { 0 };
    if tall > 1 {
        let rail = Rect::new(rect.x - p.px(7.0), rect.y + (rect.h - tall) / 2, p.px(3.0).max(2), tall);
        p.filled(rail, 2.0, if chosen { t.accent } else { t.soft_line });
    }
}

#[allow(clippy::too_many_arguments)]
fn part(ui: &Ui, m: &Placed, p: &mut Paint, btn: Btn, rect: Rect, (icon, word): (Thin, &str), state: State, focused: bool) {
    let t = p.tones();
    // with the multiplayer pane open over the list, its own part is the one shown
    let chosen = crate::band::present(ui, btn) && !(btn == Btn::Library && ui.multi_shown());
    line_ground(p, rect, state, chosen);
    if focused {
        p.focus_ring(rect, 10.0);
    }
    let ink = if chosen || state.hover && !state.disabled { t.accent } else { t.muted };
    let behind = if chosen { t.control } else if state.hover { t.bar_lit } else { t.window };
    let (count, kept) = doing(ui, btn);
    let running = matches!(btn, Btn::Queue | Btn::Library) && count.is_some();
    // a line paused is dim, on the count as on the dot
    let colour = if kept { t.green } else if running && ui.paused { t.muted } else { t.accent };
    if m.folded {
        p.thin(icon, ink, 18.0, rect.centre());
        if count.is_some() || kept {
            p.dot((rect.right() - p.px(11.0), rect.y + p.px(11.0)), colour, behind);
        }
        return;
    }
    p.thin(icon, ink, 18.0, (rect.x + p.px(20.0), rect.y + rect.h / 2));
    let mut right = rect.right() - p.px(11.0);
    if kept {
        p.dot((right - p.px(4.0), rect.y + rect.h / 2), t.green, behind);
        right -= p.px(14.0);
    }
    let x = rect.x + p.px(40.0);
    if let Some(count) = count {
        let style = plain(p.s, 11.0);
        let (w, h) = (p.text.width(&count, style) + 2 * p.px(7.0), p.text.line_height(style) + p.px(2.0));
        if x + p.text.width(word, plain(p.s, BODY)) > right - w - p.px(6.0) {
            // no room for the figures after a long name: the folded bar's dot (its hint says them)
            p.dot((right - p.px(4.0), rect.y + rect.h / 2), colour, behind);
            p.line_left(Rect::new(x, rect.y, right - p.px(14.0) - x, rect.h), word, plain(p.s, BODY), t.text);
            return;
        }
        let place = Rect::new(right - w, rect.y + (rect.h - h) / 2, w, h);
        p.c.round_rect(place, h / 2, t.soft);
        p.text_centred(place, &count, style, if running && ui.paused { t.muted } else { t.accent });
        right -= w + p.px(6.0);
    }
    let style = plain(p.s, BODY);
    p.line_left(Rect::new(x, rect.y, right - x, rect.h), word, style, t.text);
}

fn paint_glance(ui: &Ui, g: &Glance, p: &mut Paint) {
    let Some(said) = progress::said(ui) else { return };
    let t = p.tones();
    p.boxed(g.rect, 12.0, t.line, t.window);
    let (left, right) = (g.track.x, g.track.right());
    let (big, words, figures) = (strong(p.s, g.big), plain(p.s, 12.5), strong(p.s, 12.5));
    let line = p.text.line_height(words);
    let base = g.head + p.text.line_height(big) - line - p.px(1.0);
    let x = left + p.text.draw(p.c, &said.done, left, g.head, big, t.text);
    let percent = strong(p.s, BODY);
    let taken = p.text_right(right, base, right - x, &said.percent, percent, t.accent);
    let rest = p.text.elide(&format!(" / {}", said.total), right - x - taken - p.px(6.0), plain(p.s, BODY));
    p.text.draw(p.c, &rest, x + p.px(2.0), base, plain(p.s, BODY), t.muted);
    p.track(g.track, said.good, said.share);
    for (kind, name, value, (x, y)) in &g.words {
        let x = x + p.text.draw(p.c, name, *x, *y, words, t.muted) + p.px(4.0);
        let ink = match kind { progress::Kind::Failed => t.error, progress::Kind::Phone => t.accent, _ => t.text };
        p.text.draw(p.c, value, x, *y, figures, ink);
    }
    if let Some(y) = g.split {
        p.c.fill(Rect::new(left, y, right - left, hair(p.s)), t.bar_faint);
    }
    if let Some(y) = g.running {
        let ink = if ui.paused { t.muted } else { t.accent };
        p.turning((left + p.px(6.5), y + line / 2), 13.0, (!ui.held).then_some(ui.spin), ink, if ui.paused { t.line } else { t.soft_line });
        let x = left + p.px(20.0);
        let taken = said.elapsed.as_ref().map_or(0, |elapsed| p.text_right(right, y, right - x, elapsed, words, ink) + p.px(8.0));
        let mut state = ui.pill_text().unwrap_or_default();
        if ui.games.reconverting {
            state.truncate(state.rfind(" · ").unwrap_or(state.len()));       // its figures stand over it already
        }
        let shown = p.text.elide(&state, right - x - taken, words);
        p.text.draw(p.c, &shown, x, y, words, ink);
    }
    if let Some((time, y)) = &g.time {
        let end = g.info.x - p.px(6.0);
        let taken = p.text_right(end, *y, end - left, time, figures, t.text) + p.px(8.0);
        let name = p.text.elide(&ui.strings.t("panel_time"), end - left - taken, words);
        p.text.draw(p.c, &name, left, *y, words, t.muted);
        let lit = ui.hover == Some(Target::TimeInfo);
        p.thin(Thin::Info, if lit { t.accent } else { t.muted }, 16.0, g.info.centre());
    }
}

fn paint_machines(ui: &Ui, list: &Machines, p: &mut Paint) {
    if list.lines.is_empty() {
        return;
    }
    let (t, pal) = (p.tones(), p.pal);
    let gap = p.px(11.0);
    p.c.clipped(list.view, |c| {
        let p = &mut Paint { c, text: p.text, icons: p.icons, pal, s: p.s };
        let (body, small, caption) = (plain(p.s, BODY), plain(p.s, 11.5), plain(p.s, 10.5));
        for line in list.lines.iter().filter(|line| line.rect.bottom() > list.view.y && line.rect.y < list.view.bottom()) {
            let r = line.rect;
            let Some(index) = line.index else {
                let words = kit::airy(p.s, &line.words);
                p.text_left(Rect::new(r.x + gap, r.y + p.px(5.0), r.w - 2 * gap, r.h - p.px(5.0)), &words, caption, t.muted);
                continue;
            };
            let (chosen, lit) = (ui.games.console == index, ui.hover == Some(Target::GMachine(index)));
            if chosen || lit {
                p.filled(r, 10.0, if chosen { t.control } else { t.bar_lit });
            }
            let count = p.text.width(&line.count, small);
            p.line_left(Rect::new(r.right() - gap - count, r.y, count, r.h), &line.count, small, if chosen { t.accent } else { t.muted });
            let room = r.w - 3 * gap - count;
            let name = p.text.elide(&line.words, room, body);
            p.line_left(Rect::new(r.x + gap, r.y, room, r.h), &name, body, t.text);
            let used = p.text.width(&name, body) + gap;
            if used + p.text.width(&line.maker, small) <= room {
                p.line_left(Rect::new(r.x + gap + used, r.y, room - used, r.h), &line.maker, small, t.muted);
            }
        }
    });
    if list.most > 0 {
        // it goes on: a thin mark at its right edge says where it is
        let tall = (list.view.h as f32 * list.view.h as f32 / (list.view.h + list.most) as f32) as i32;
        let down = (list.view.h - tall) * ui.machines_down.clamp(0, list.most) / list.most;
        p.filled(Rect::new(list.view.right() + p.px(2.0), list.view.y + down, p.px(3.0).max(2), tall), 1.5, t.line_strong);
    }
}

/// A silent job: its sign turning, its words, and how far it is when that is known (a thin bar under the words; folded, the sign's own ring).
fn paint_voice(ui: &Ui, at: Rect, doing: &crate::doing::Doing, folded: bool, p: &mut Paint) {
    let t = p.tones();
    let phase = doing.turns.then_some(ui.spin);
    let ink = if doing.turns { t.accent } else { t.muted };
    if folded {
        let (x, y) = at.centre();
        match doing.share {
            Some(share) => {
                let (radius, wide) = (8.0 * p.s.0, 2.5 * p.s.0);
                p.c.ring(x as f32, y as f32, radius + wide / 2.0, wide, t.line);
                p.arc((x as f32, y as f32), radius, wide, -0.25, share.clamp(0.02, 1.0), ink);
            }
            None => p.turning((x, y), 18.0, phase, ink, t.soft_line),
        }
        return;
    }
    let style = plain(p.s, 12.5);
    let line = p.text.line_height(style);
    let left = at.x + p.px(8.0);
    let top = at.y + (at.h - line - if doing.share.is_some() { p.px(7.0) } else { 0 }) / 2;
    p.turning((left + p.px(6.5), top + line / 2), 13.0, phase, ink, t.soft_line);
    let x = left + p.px(21.0);
    let words = p.text.elide(&doing.words, at.right() - p.px(6.0) - x, style);
    p.text.draw(p.c, &words, x, top, style, t.text);
    if let Some(share) = doing.share {
        let track = Rect::new(x, top + line + p.px(3.0), at.right() - p.px(8.0) - x, p.px(3.0).max(2));
        p.c.round_rect(track, track.h / 2, t.line);
        let w = ((track.w as f32 * share).round() as i32).clamp(track.h, track.w);
        p.c.round_rect(Rect { w, ..track }, track.h / 2, ink);
    }
}

/// The queue's ring, the bar folded: how much is done, and its figures when they fit.
fn paint_ring(at: Rect, said: &progress::Said, p: &mut Paint) {
    let t = p.tones();
    let (x, y) = (at.x as f32 + at.w as f32 / 2.0, at.y as f32 + at.h as f32 / 2.0);
    let (radius, wide) = (16.0 * p.s.0, 4.0 * p.s.0);
    p.c.ring(x, y, radius + wide / 2.0, wide, t.line);
    for (share, colour) in [(if said.share > said.good { said.share } else { 0.0 }, t.error), (said.good, t.accent)] {
        if share > 0.0 {
            p.arc((x, y), radius, wide, -0.25, share.min(1.0), colour);
        }
    }
    let style = strong(p.s, 10.0);
    let figures = format!("{}/{}", said.done, said.total);
    let shown = if p.text.width(&figures, style) <= at.w - p.px(12.0) { figures } else { said.percent.clone() };
    p.text_centred(at, &shown, style, t.text);
}

fn paint_player(ui: &mut Ui, l: &Layout, m: &Placed, p: &mut Paint) {
    let t = p.tones();
    let corner = &l.corner;
    crate::account::paint_portrait(ui, corner, p);
    if m.folded {
        ui.names.corner = Vec::new();
        return;
    }
    let player = &ui.player;
    let behind = if m.short && ui.hover == Some(Target::Button(Btn::Account)) { t.bar_lit } else { t.window };
    let looks = if player.signed { player.looks.over(behind) } else { crate::looks::Looks::default() };
    if let Some((place, rect)) = &corner.medal {
        if rect.w == rect.h {
            let (x, y) = (rect.x as f32 + rect.w as f32 / 2.0, rect.y as f32 + rect.h as f32 / 2.0);
            p.c.ring(x, y, rect.w as f32 / 2.0, 1.5 * p.s.0, t.accent);
        } else {
            let line = hair(p.s);
            p.c.round_rect(*rect, rect.h / 2, t.accent);
            p.c.round_rect(rect.inset(line, line), rect.h / 2 - line, behind);
        }
        let style = strong(p.s, 10.5);
        p.text_centred(*rect, place, style, t.accent);
    }
    let style = strong(p.s, 14.0);
    let name = p.text.elide(&player.shown_name(ui), corner.name.w.max(1), style);
    let mut live = Vec::new();
    crate::name_looks::draw_name(p.c, p.text, &name, (corner.name.x, corner.name.y), style, t.text, looks.name_style, p.s.0, ui.names.clock(), &mut live);
    if let Some(rect) = corner.badge {
        crate::looks::draw_badges(p, rect.x, rect.y + rect.h / 2, &looks.badges, &looks.top, badge_style(p.s));
    }
    if let (Some(pin), Some(rect)) = (&looks.pin, corner.pin) {
        crate::looks::draw_pin(p.c, rect.x, rect.y, pin, p.s.0, behind);
    }
    if let Some((title, rect)) = &corner.title {
        p.text.draw(p.c, title, rect.x, rect.y, plain(p.s, 11.5), t.accent);
    }
    for (value, word, value_at, word_at) in &corner.numbers {
        p.text_left(*value_at, value, strong(p.s, BODY), t.text);
        let word = kit::airy(p.s, word);
        p.text_left(*word_at, &word, plain(p.s, 10.5), t.muted);
    }
    for (note, rect) in &corner.notes {
        p.text.draw(p.c, note, rect.x, rect.y, kit::plain(p.s, SMALL), t.muted);
    }
    ui.names.corner = live;
}
