//! « Moderne », the window's second style (Arthur, 30 December 2026: approved mock-ups; Options › Appearance and the first start choose it). The same
//! buttons, words and services as today's window, in other places and drawn otherwise: this file fills the same `view::Layout`, which `view::hit` reads and
//! the app acts on, so nothing a button does is written twice. `side.rs` is the bar at the left, `page.rs` what stands beside it, `kit.rs` the
//! drawing pieces, `pictures.rs` the icons. Today's style never comes here.

pub mod acts;
pub mod kit;
mod page;
pub mod pictures;
mod side;
#[cfg(test)]
mod tests;

use crate::app::Ui;
use crate::gfx::Rect;
use crate::paint::{Paint, Scale};
use crate::text::Text;
use crate::view::{Btn, Layout, Target};

/// The bar open and folded, and the window's width under which it starts folded (the player opens it when he wants). A first window is 1120 wide: it
/// opens with its words.
const OPEN: f32 = 264.0;
const FOLDED: f32 = 68.0;
const STARTS_FOLDED: f32 = 1100.0;
const MARGIN: f32 = 10.0;
const FOOTER: f32 = 28.0;

/// What only this style places, beside the fields of `Layout` it shares with today's.
#[derive(Clone, Default, Debug)]
pub struct Placed {
    pub folded: bool,
    pub bar: Rect,
    pub page: Rect,
    /// The page's name, its count behind it, and the line under them.
    pub title: Rect,
    pub name_px: f32,
    pub head: Rect,
    /// The page's buttons in short words, where the whole ones do not fit.
    pub shortened: Vec<Btn>,
    /// The thin lines between groups, of the bar and of the page's head.
    pub splits: Vec<Rect>,
    /// The bar's words under the name, when the window is high enough.
    pub motto: Option<Rect>,
    /// The queue at a glance, and its ring when the bar is folded.
    pub glance: Option<side::Glance>,
    pub ring: Option<Rect>,
    pub account: Rect,
    /// The account in its short form: a click opens its small panel.
    pub short: bool,
    pub log_head: Rect,
    /// « List | Front-end » in the head of Compiled Games (kit.rs, view_switch): the whole of it; its front-end half is the button.
    pub switch: Option<Rect>,
    /// What goes on besides the queue (doing.rs): its line over « More », a sign alone when the bar is folded.
    pub voice: Option<Rect>,
    /// The machines of the games made, in the open bar.
    pub machines: side::Machines,
}

/// Whether the bar is folded in a window of this size: always in the upright one, else as the player left it, else by the width.
pub fn folded(ui: &Ui, size: (i32, i32), s: Scale) -> bool {
    crate::view::narrow(size, s) || ui.bar_closed.unwrap_or(size.0 < s.px(STARTS_FOLDED))
}

pub fn layout(ui: &Ui, text: &mut Text, s: Scale, size: (i32, i32)) -> Layout {
    let (width, height) = size;
    let mut l = Layout { size, narrow: crate::view::narrow(size, s), ..Layout::default() };
    let mut m = Placed { folded: folded(ui, size, s), ..Placed::default() };
    ui.bar_folded.set(m.folded);
    let foot = s.px(FOOTER);
    m.bar = Rect::new(0, 0, s.px(if m.folded { FOLDED } else { OPEN }), height - foot);
    let gap = s.px(MARGIN);
    m.page = Rect::new(m.bar.right(), gap, (width - m.bar.w - gap).max(s.px(200.0)), (height - foot - gap).max(s.px(200.0)));
    l.footer = Rect::new(s.px(18.0), height - foot, width - s.px(36.0), foot - s.px(2.0));
    l.strip_scale = s.0;
    side::layout(ui, text, s, &mut l, &mut m);
    page::layout(ui, text, s, &mut l, &mut m);
    l.modern = Some(m);
    l
}

/// The buttons the Tab key goes over, in order: the three parts, the front-end where its button shows, the network's and the phone's signs; « More » has their
/// place where a low bar, folded, has room for neither.
pub fn stops(l: &Layout) -> Vec<Btn> {
    let shown = |btn: &Btn| l.buttons.iter().any(|(one, _)| one == btn);
    let last = if shown(&Btn::Visible) { [Btn::Visible, Btn::Phone] } else { [Btn::More; 2] };
    let mut stops: Vec<Btn> = side::PARTS.iter().map(|(btn, _, _)| *btn).chain([Btn::FrontEnd]).chain(last).filter(shown).collect();
    stops.dedup();
    stops
}

/// What only this style has under the pointer: the bar's pieces that answer on every page.
pub fn hit(l: &Layout, m: &Placed, x: i32, y: i32) -> Option<Target> {
    if l.tip.is_some() && l.tip_arrow.inset(-4, -4).contains(x, y) {
        return Some(Target::TipArrow);
    }
    if m.voice.is_some_and(|voice| voice.contains(x, y)) {
        return Some(Target::Doing);
    }
    if m.machines.view.contains(x, y) {
        return m.machines.lines.iter().find(|line| line.rect.contains(x, y)).and_then(|line| line.index).map(Target::GMachine);
    }
    // the time's « i »; without it (a low window, the bar folded) the figures themselves give its hint
    let told = match (&m.glance, m.ring) {
        (Some(glance), _) if !glance.info.is_empty() => glance.info.inset(-4, -4),
        (Some(glance), _) => glance.rect,
        (None, ring) => ring.unwrap_or_default(),
    };
    told.contains(x, y).then_some(Target::TimeInfo)
}

/// The room a queue's cell has for its words, and how they are written: what its hint measures (app/frame.rs, `cut_cell`).
pub fn cell_room(ui: &Ui, row: &crate::model::Row, column: crate::model::Column, width: i32, s: Scale) -> (i32, crate::text::Style) {
    let signs = if column == crate::model::Column::Status { page::signs_width(ui, row, s) } else { 0 };
    (width - 2 * s.px(page::CELL) - signs, kit::plain(s, kit::BODY))
}

pub fn paint(ui: &mut Ui, l: &Layout, m: &Placed, p: &mut Paint) {
    let t = p.tones();
    p.c.fill(Rect::new(0, 0, l.size.0, l.size.1), t.window);
    // no frame round the page (Arthur, 30 December 2026: never a frame inside a frame): a thin line parts it from the bar, the accent where it meets
    // the line under the page's name, fading both ways
    let (line, meet) = (kit::hair(p.s), m.head.bottom() - kit::hair(p.s));
    let share = (meet as f32 / m.bar.h.max(1) as f32).clamp(0.02, 0.5);
    p.shaded(Rect::new(m.bar.right() - line, 0, line, m.bar.h), true, &[(0.0, t.accent, 0), (share, t.accent, 255), (share + 0.3, t.line, 255), (1.0, t.line, 0)]);
    side::paint(ui, l, m, p);
    if !ui.ready {
        if let Some(failure) = ui.failure.clone() {
            let style = kit::plain(p.s, kit::BODY);
            p.paragraph(m.page.inset(p.px(40.0), p.px(40.0)), &failure, style, t.error);
        }
        return;
    }
    page::paint(ui, l, m, p);
}
