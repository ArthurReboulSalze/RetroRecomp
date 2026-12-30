//! The handle of a part of the window that the player pulls: the conversion's log, the cover beside the games, the multiplayer pane
//! under them (Arthur, 14 December 2026: the same gold bar and the same rules for the three). Pulled, the part takes the size under the
//! pointer, between its least and the most its neighbour leaves; low enough it folds at the window's edge, and opens again pulled back or
//! pressed. Where it was left is remembered, and a size the window has no room for now comes back when it has.

use crate::app::{App, Pending, Ui};
use crate::gfx::Rect;
use crate::json::{obj, Json};
use crate::paint::Paint;
use crate::view::{Layout, Target};

/// The bar, and the row it stands in between two parts one over the other.
const LONG: f32 = 52.0;
const THICK: f32 = 4.0;
pub const ROW: f32 = 12.0;
/// The most of the split the list takes: the log keeps its least height in the tallest window (1 was a folded log).
pub const LOG_MOST: f32 = 0.99;
/// The list's usual share of the split, as the window first shows it (and as the header's wordmark puts it back): the log
/// about a quarter of it, some 200 pixels in a window of 1113 x 964 (Arthur's picture, 16 December 2026: the logo and two or
/// three lines), and never lower than the logo with three lines (view.rs, LOG_USUAL_LINES). ui_bridge.LOG_USUAL is the same.
pub const LOG_USUAL: f32 = 0.735;
/// The same, as the preferences and the bridge write it.
pub const LOG_USUAL_SPLIT: f64 = 0.735;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Grip {
    Log,
    Card,
    Multi,
}

/// What is held: where its edge is from the pointer, whether it has moved, and the size the part had.
#[derive(Clone, Copy)]
pub struct Held {
    pub grip: Grip,
    pub grab: i32,
    pub moved: bool,
    pub had: f32,
}

/// A handle as the layout placed it: its room, the far edge of the part it sizes, and the most that part gets (pixels).
pub struct Placed {
    pub rect: Rect,
    pub end: i32,
    pub most: i32,
}

impl Grip {
    /// The size under which the part folds, its least and its usual one, in units of 1x.
    pub const fn sizes(self) -> (f32, f32, f32) {
        match self {
            Grip::Log => (30.0, 60.0, 200.0),
            Grip::Card => (100.0, 180.0, 320.0),
            Grip::Multi => (80.0, 150.0, 302.0),
        }
    }

    fn upright(self) -> bool {
        self == Grip::Card
    }

    /// The part's near edge, where its handle ends.
    fn edge(self, rect: Rect) -> i32 {
        if self.upright() { rect.right() } else { rect.bottom() }
    }

    /// The handle pulled so that its part is `to` units: `open` and `size` (0: the usual one) after it.
    pub fn pull(self, open: &mut bool, size: &mut f32, to: f32, most: f32) {
        let (fold, least, usual) = self.sizes();
        *open = to >= fold;
        let kept = if *size > 0.0 { *size } else { usual };
        // held at the most there is room for now, a larger size is not forgotten
        if *open && !(to >= most && kept > most) {
            *size = to.clamp(least, most.max(least)).round();
        }
    }
}

pub fn paint(ui: &Ui, grip: Grip, rect: Rect, p: &mut Paint) {
    let lit = ui.hover == Some(Target::Grip(grip)) || ui.gripped == Some(grip);
    let (long, thick) = (p.px(LONG), p.px(THICK).max(2));
    let (w, h) = if grip.upright() { (thick, long) } else { (long, thick) };
    let (x, y) = rect.centre();
    let colour = match (p.modern(), lit) {
        (true, false) => p.pal.border,          // quiet until the pointer is on it, as the log's (modern/page.rs)
        (true, true) | (false, false) => p.pal.gold,
        (false, true) => p.pal.gold_hover,
    };
    p.c.round_rect(Rect::new(x - w / 2, y - h / 2, w, h), thick / 2, colour);
}

impl Ui {
    /// Every part where the window first puts it (the header's wordmark, Arthur, 16 Dec 2026: « les ascenseurs, les différents
    /// volets en position standard »): the lists and the Options page at their top, the log following its last line, open at
    /// its usual share, the cover's pane open at its usual width, the multiplayer pane folded at its usual height. The handles
    /// whose place changed, to be kept. Nothing typed goes: a search keeps its words, and a pane in use (a room, a page being
    /// filled in) stays open, since folding it would close the converter's side and what was typed there.
    pub(crate) fn home_parts(&mut self) -> Vec<Grip> {
        self.table_first = 0;
        self.log.scroll = 0;
        self.games.first = 0;
        self.options.show(crate::options::Part::General);
        self.options.scroll = 0;
        self.mp.scroll.clear();
        let mut moved = Vec::new();
        if self.log_hidden || self.log_share != LOG_USUAL {
            moved.push(Grip::Log);
        }
        (self.log_hidden, self.log_share) = (false, LOG_USUAL);
        if self.games.card_closed || self.games.card_width != 0.0 {
            moved.push(Grip::Card);
        }
        (self.games.card_closed, self.games.card_width) = (false, 0.0);
        let multi = crate::mp_pane::Pane { open: self.multi.open && self.mp.open, height: 0.0 };
        if self.multi != multi {
            moved.push(Grip::Multi);
        }
        self.multi = multi;
        moved
    }

    fn folded(&self, grip: Grip) -> bool {
        match grip {
            Grip::Log => self.log_hidden,
            Grip::Card => self.games.card_closed,
            Grip::Multi => !self.multi.open,
        }
    }

    /// What is remembered of a part's size: its units, the log's share.
    fn gripped_size(&mut self, grip: Grip) -> &mut f32 {
        match grip {
            Grip::Log => &mut self.log_share,
            Grip::Card => &mut self.games.card_width,
            Grip::Multi => &mut self.multi.height,
        }
    }

    /// Let go: pulled, its place is to be kept (true); pressed alone, a folded part opens. Folded, it keeps the size it had before
    /// the pull.
    fn let_go(&mut self, held: Held) -> bool {
        let folded = self.folded(held.grip);
        if held.moved && folded {
            *self.gripped_size(held.grip) = held.had;
        }
        if !held.moved && folded {
            match held.grip {
                Grip::Log => self.log_hidden = false,
                Grip::Card => self.games.card_closed = false,
                Grip::Multi => self.multi.open = true,
            }
        }
        held.moved || folded
    }
}

impl App {
    pub(crate) fn grip_press(&mut self, grip: Grip) {
        if grip == Grip::Card && self.layout.games.as_ref().is_some_and(|games| games.under) {
            // under the list the card has one height: its chevron opens and closes it
            self.ui.games.card_closed = !self.ui.games.card_closed;
            return self.grip_kept(grip);
        }
        let Some(placed) = self.layout.grip(grip) else { return };
        let pointer = if grip.upright() { self.mouse.0 } else { self.mouse.1 };
        let had = *self.ui.gripped_size(grip);
        self.drag = Some(crate::app::Drag::Grip(Held { grip, grab: pointer - grip.edge(placed.rect), moved: false, had }));
        self.ui.gripped = Some(grip);
    }

    pub(crate) fn grip_moved(&mut self, held: Held, x: i32, y: i32) -> Held {
        let Held { grip, grab, moved, .. } = held;
        let Some(Placed { rect, end, most }) = self.layout.grip(grip) else { return held };
        let at = if grip.upright() { x } else { y } - grab;
        if !moved && (at - grip.edge(rect)).abs() <= 2 {
            return held;
        }
        let units = |pixels: i32| pixels as f32 / self.scale;
        let (to, most) = (units(end - at), units(most));
        let ui = &mut self.ui;
        match grip {
            Grip::Card => {
                let mut open = !ui.games.card_closed;
                grip.pull(&mut open, &mut ui.games.card_width, to, most);
                ui.games.card_closed = !open;
            }
            Grip::Multi => grip.pull(&mut ui.multi.open, &mut ui.multi.height, to, most),
            Grip::Log => {
                // the log keeps its share of the two, so that both grow with the window
                let (room, reference) = (units(self.layout.split_room), units(self.layout.split_reference));
                let mut open = !ui.log_hidden;
                let mut height = room - reference * ui.log_share;
                grip.pull(&mut open, &mut height, to, most);
                ui.log_hidden = !open;
                ui.log_share = ((room - height) / reference).clamp(0.05, LOG_MOST);
            }
        }
        Held { moved: true, ..held }
    }

    pub(crate) fn grip_released(&mut self, held: Held) {
        // its view may have been left meanwhile
        if !held.moved && self.layout.grip(held.grip).is_none() || !self.ui.let_go(held) {
            return;
        }
        self.grip_kept(held.grip);
        if held.grip == Grip::Multi {
            self.multi_released();
        }
    }

    /// Where the player left a part: its size and whether it is folded.
    pub(crate) fn grip_kept(&mut self, grip: Grip) {
        let ui = &self.ui;
        let values = match grip {
            Grip::Log => [("log_split", Json::Num((ui.log_share as f64 * 1000.0).round() / 1000.0)), ("log_closed", ui.log_hidden.into())],
            Grip::Card => [("card_width", Json::Num(ui.games.card_width as f64)), ("card_closed", ui.games.card_closed.into())],
            Grip::Multi => [("multi_height", Json::Num(ui.multi.height as f64)), ("multi_open", ui.multi.open.into())],
        };
        self.request("preferences", obj([("values", obj(values))]), Pending::Ignore);
    }
}

impl Layout {
    pub fn grip(&self, grip: Grip) -> Option<Placed> {
        if grip == Grip::Log {
            if self.split_reference == 0 {
                return None;        // the queue is not on screen
            }
            return Some(Placed { rect: self.handle, end: self.log.bottom(), most: self.log_most });
        }
        let games = self.games.as_ref()?;
        Some(match grip {
            Grip::Card => Placed { rect: games.card_handle, end: games.card_edge, most: games.card_most },
            _ => Placed { rect: games.multi_handle, end: games.multi_handle.bottom() + games.multi.h, most: games.multi_most },
        })
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn the_bridge_starts_the_log_at_the_same_usual_share() {
        // ui_bridge.LOG_USUAL is what a first start's hello carries: the same number, or the first start and the wordmark differ
        let bridge = std::fs::read_to_string(concat!(env!("CARGO_MANIFEST_DIR"), "/../retrorecomp/ui_bridge.py")).unwrap();
        assert!(bridge.contains(&format!("\nLOG_USUAL = {}\n", super::LOG_USUAL_SPLIT)), "ui_bridge.LOG_USUAL");
        assert_eq!(super::LOG_USUAL, super::LOG_USUAL_SPLIT as f32);
    }

    #[test]
    fn the_three_handles_follow_one_rule() {
        for grip in [Grip::Log, Grip::Card, Grip::Multi] {
            let (fold, least, usual) = grip.sizes();
            assert!(fold < least && least < usual);
            let (mut open, mut size) = (true, 0.0);
            grip.pull(&mut open, &mut size, least + 40.4, 500.0);
            assert_eq!((open, size), (true, least + 40.0));
            grip.pull(&mut open, &mut size, fold + 1.0, 500.0);
            assert_eq!((open, size), (true, least), "{grip:?}: never under what its buttons need");
            grip.pull(&mut open, &mut size, 9000.0, 500.0);
            assert_eq!((open, size), (true, 500.0), "{grip:?}: nor over what its neighbour leaves");
            grip.pull(&mut open, &mut size, fold - 1.0, 500.0);
            assert_eq!((open, size), (false, 500.0), "{grip:?}: folded, it keeps the size it opens at");
            // less room for now: the size comes back with the room, unless the player chooses a smaller one
            grip.pull(&mut open, &mut size, least + 100.0, least + 90.0);
            assert_eq!((open, size), (true, 500.0), "{grip:?}");
            grip.pull(&mut open, &mut size, least + 80.0, least + 90.0);
            assert_eq!(size, least + 80.0, "{grip:?}");
            size = 500.0;
            grip.pull(&mut open, &mut size, least - 5.0, least - 10.0);
            assert_eq!(size, 500.0, "{grip:?}: nor in a window with less than its least");
            size = 0.0;
            grip.pull(&mut open, &mut size, usual, usual - 20.0);
            assert_eq!(size, 0.0, "{grip:?}: the usual one too");
        }
    }

    #[test]
    fn a_part_folded_by_a_pull_opens_at_the_size_it_had() {
        let mut ui = Ui::new();
        (ui.log_share, ui.games.card_width, ui.multi.height, ui.multi.open) = (0.4, 250.0, 260.0, true);
        for (grip, had) in [(Grip::Log, 0.4), (Grip::Card, 250.0), (Grip::Multi, 260.0)] {
            let held = Held { grip, grab: 0, moved: true, had };
            // on its way to the edge the pull went by the least size
            *ui.gripped_size(grip) = 1.0;
            assert!(ui.let_go(held) && *ui.gripped_size(grip) == 1.0, "{grip:?}: let go open, it stays there");
            match grip {
                Grip::Log => ui.log_hidden = true,
                Grip::Card => ui.games.card_closed = true,
                Grip::Multi => ui.multi.open = false,
            }
            assert!(ui.let_go(held) && *ui.gripped_size(grip) == had && ui.folded(grip), "{grip:?}");
            assert!(ui.let_go(Held { moved: false, ..held }) && !ui.folded(grip), "{grip:?}: a press opens it");
            assert!(!ui.let_go(Held { moved: false, ..held }) && !ui.folded(grip), "{grip:?}: and a press on an open one does nothing");
        }
        assert!(Layout::default().grip(Grip::Log).is_none(), "the log's handle only while the queue is on screen");
    }

    #[test]
    fn home_puts_every_part_back_where_the_window_starts_and_keeps_what_was_typed() {
        let mut ui = Ui::new();
        assert!(ui.home_parts().is_empty(), "nothing moved: nothing to keep");
        (ui.table_first, ui.log.scroll, ui.log_hidden, ui.log_share) = (12, 7, true, 0.3);
        (ui.games.first, ui.games.card_closed, ui.games.card_width, ui.options.scroll) = (30, true, 250.0, 40);
        ui.multi = crate::mp_pane::Pane { open: true, height: 260.0 };
        ui.mp.scroll.insert(crate::mp::Area::Chat, 55);
        ui.games.search = "zelda".into();
        assert_eq!(ui.home_parts(), [Grip::Log, Grip::Card, Grip::Multi]);
        assert_eq!((ui.table_first, ui.log.scroll, ui.log_hidden, ui.log_share), (0, 0, false, LOG_USUAL));
        assert_eq!((ui.games.first, ui.games.card_closed, ui.games.card_width, ui.options.scroll), (0, false, 0.0, 0));
        assert!(ui.multi == crate::mp_pane::Pane::default() && ui.mp.scroll.is_empty());
        assert_eq!(ui.games.search, "zelda", "a search keeps its words");
        ui.table_first = 4;
        assert!(ui.home_parts().is_empty() && ui.table_first == 0, "a scroll alone is not a preference");
        // a pane in use stays open (folding it would close the multiplayer side and what was typed there): its usual height
        (ui.mp.open, ui.mp.invite) = (true, "RR2-typed".into());
        ui.multi = crate::mp_pane::Pane { open: true, height: 260.0 };
        assert_eq!(ui.home_parts(), [Grip::Multi]);
        assert!(ui.multi.open && ui.multi.height == 0.0 && ui.mp.invite == "RR2-typed");
    }
}
