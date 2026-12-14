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

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Grip {
    Log,
    Card,
    Multi,
}

/// What is held: where its edge is from the pointer, and whether it has moved.
#[derive(Clone, Copy)]
pub struct Held {
    pub grip: Grip,
    pub grab: i32,
    pub moved: bool,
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
        let most = most.max(least);
        let kept = if *size > 0.0 { *size } else { usual };
        // held at the most there is room for now, a larger size is not forgotten
        if *open && !(to >= most && kept > most) {
            *size = to.clamp(least, most).round();
        }
    }
}

pub fn paint(ui: &Ui, grip: Grip, rect: Rect, p: &mut Paint) {
    let lit = ui.hover == Some(Target::Grip(grip)) || ui.gripped == Some(grip);
    let (long, thick) = (p.px(LONG), p.px(THICK).max(2));
    let (w, h) = if grip.upright() { (thick, long) } else { (long, thick) };
    let (x, y) = rect.centre();
    let colour = if lit { p.pal.gold_hover } else { p.pal.gold };
    p.c.round_rect(Rect::new(x - w / 2, y - h / 2, w, h), thick / 2, colour);
}

impl App {
    pub(crate) fn grip_press(&mut self, grip: Grip) {
        let Some(placed) = self.layout.grip(grip) else { return };
        let pointer = if grip.upright() { self.mouse.0 } else { self.mouse.1 };
        self.drag = Some(crate::app::Drag::Grip(Held { grip, grab: pointer - grip.edge(placed.rect), moved: false }));
        self.ui.gripped = Some(grip);
    }

    pub(crate) fn grip_moved(&mut self, held: Held, x: i32, y: i32) -> Held {
        let Held { grip, grab, moved } = held;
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
                ui.log_share = ((room - height) / reference).clamp(0.05, 0.95);
            }
        }
        Held { grip, grab, moved: true }
    }

    /// Let go: pulled, its place is kept; pressed alone, a folded part opens.
    pub(crate) fn grip_released(&mut self, held: Held) {
        let folded = match held.grip {
            Grip::Log => &mut self.ui.log_hidden,
            Grip::Card => &mut self.ui.games.card_closed,
            Grip::Multi => {
                if !held.moved && self.ui.multi.open {
                    return;
                }
                self.ui.multi.open |= !held.moved;
                self.grip_kept(Grip::Multi);
                return self.multi_released();
            }
        };
        if !held.moved && !std::mem::take(folded) {
            return;
        }
        self.grip_kept(held.grip);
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
            size = 0.0;
            grip.pull(&mut open, &mut size, usual, usual - 20.0);
            assert_eq!(size, 0.0, "{grip:?}: the usual one too");
        }
    }
}
