//! A finger on the window. A touch screen sends no mouse: winit gives the finger itself, so a tap is made a click here, a finger that slides
//! turns the wheel of what is under it, one that stays half a second before it is lifted is a right click. A bar, a handle, a slider and the
//! front-end's covers are held and pulled, as with the mouse. One finger at a time: the others are ignored.

use crate::app::App;
use crate::view::Target;
use std::time::{Duration, Instant};
use winit::event::{MouseButton, Touch, TouchPhase};
use winit::event_loop::ActiveEventLoop;

/// How far a finger goes before it slides, and what one line of the wheel is worth, in design pixels.
const SLIDE: f32 = 9.0;
const LINE: f32 = 24.0;
/// How far around the finger a handle is looked for: it is thinner than a finger.
const NEAR: f32 = 14.0;
/// A finger that stayed so long is a right click.
const LONG: Duration = Duration::from_millis(500);

#[derive(Clone, Copy, PartialEq, Debug)]
enum Doing {
    /// Down, and nothing said yet: a tap, a long press or a slide.
    Waiting,
    /// The wheel turns: the height it last counted from.
    Sliding(i32),
    /// The mouse's left button is down for it.
    Pulling,
}

#[derive(Clone, Copy)]
pub(crate) struct Finger {
    id: u64,
    from: (i32, i32),
    since: Instant,
    doing: Doing,
}

/// What a finger that went `(dx, dy)` from its first point does, `held` being whether that point is on something to pull.
fn begins(dx: i32, dy: i32, far: i32, held: bool) -> Option<bool> {
    (dx.abs().max(dy.abs()) > far).then_some(held)
}

/// The whole lines a finger slid since `last`, and where the next count starts: what is left of a line is not lost.
fn lines(last: i32, y: i32, line: i32) -> (i32, i32) {
    let turned = (y - last) / line.max(1);
    (turned, last + turned * line.max(1))
}

fn pulled(target: Option<Target>) -> bool {
    matches!(target, Some(Target::Grip(_) | Target::HeadingEdge(_) | Target::GHeadingEdge(_) | Target::TableBar | Target::LogBar | Target::GBar | Target::OptBar))
}

impl App {
    pub(crate) fn touched(&mut self, touch: Touch, event_loop: &ActiveEventLoop) {
        let at = (touch.location.x as i32, touch.location.y as i32);
        match touch.phase {
            TouchPhase::Started if self.finger.is_none() => self.finger_down(touch.id, at, event_loop),
            TouchPhase::Moved => self.finger_moved(touch.id, at, event_loop),
            TouchPhase::Ended => self.finger_up(touch.id, at, true, event_loop),
            TouchPhase::Cancelled => self.finger_up(touch.id, at, false, event_loop),
            TouchPhase::Started => {}
        }
    }

    fn finger_down(&mut self, id: u64, at: (i32, i32), event_loop: &ActiveEventLoop) {
        self.fresh_layout();
        let from = self.near_handle(at);
        self.pointer_moved(from.0, from.1);
        // the front-end's covers follow the finger from its first point, as they follow the mouse
        let covers = self.ui.wall.open && self.quiet();
        self.finger = Some(Finger { id, from, since: Instant::now(), doing: if covers { Doing::Pulling } else { Doing::Waiting } });
        if covers {
            self.pointer_pressed(MouseButton::Left, event_loop);
        }
    }

    fn finger_moved(&mut self, id: u64, at: (i32, i32), event_loop: &ActiveEventLoop) {
        let Some(mut finger) = self.finger.filter(|finger| finger.id == id) else { return };
        let px = |value: f32| (value * self.scale).round() as i32;
        let (far, line) = (px(SLIDE), px(LINE));
        if finger.doing == Doing::Waiting {
            let held = self.quiet() && (pulled(self.ui.hover) || self.on_slider(self.ui.hover));
            match begins(at.0 - finger.from.0, at.1 - finger.from.1, far, held) {
                Some(true) => {
                    self.pointer_pressed(MouseButton::Left, event_loop);
                    finger.doing = Doing::Pulling;
                }
                Some(false) => finger.doing = Doing::Sliding(finger.from.1),
                None => {}
            }
        }
        match finger.doing {
            Doing::Waiting => {}
            Doing::Pulling => self.pointer_moved(at.0, at.1),
            Doing::Sliding(last) => {
                let (turned, next) = lines(last, at.1, line);
                finger.doing = Doing::Sliding(next);
                if turned != 0 {
                    self.ui.tooltip = None;
                    self.wheel(turned, event_loop);
                }
            }
        }
        self.finger = Some(finger);
    }

    fn finger_up(&mut self, id: u64, at: (i32, i32), lifted: bool, event_loop: &ActiveEventLoop) {
        let Some(finger) = self.finger.filter(|finger| finger.id == id) else { return };
        self.finger = None;
        self.press_began = Some(finger.since);
        let far = (SLIDE * self.scale).round() as i32;
        let long = lifted && finger.since.elapsed() >= LONG && begins(at.0 - finger.from.0, at.1 - finger.from.1, far, false).is_none();
        match finger.doing {
            Doing::Pulling if long && self.ui.wall.open => {
                self.wall_grab_dropped();
                self.pointer_released(event_loop);
                self.pointer_pressed(MouseButton::Right, event_loop);
            }
            Doing::Pulling => {
                if !lifted {
                    self.wall_grab_dropped();
                }
                self.pointer_released(event_loop);
            }
            Doing::Waiting if long => self.pointer_pressed(MouseButton::Right, event_loop),
            Doing::Waiting if lifted => {
                self.pointer_pressed(MouseButton::Left, event_loop);
                self.pointer_released(event_loop);
            }
            _ => {}
        }
        self.press_began = None;
        // no finger, no pointer: nothing stays lit, no hint comes
        self.mouse = (-1, -1);
        if self.ui.overlay.is_none() {
            self.ui.hover = None;
        }
        self.ui.tooltip = None;
        self.hover_since = None;
        self.redraw();
    }

    /// Nothing is open over the page.
    pub(crate) fn quiet(&self) -> bool {
        let ui = &self.ui;
        ui.overlay.is_none() && ui.extras.panels.is_empty() && !ui.mp.modal() && ui.memory.is_none() && ui.board.is_none() && ui.covers.is_none()
    }

    /// The point a finger means: a handle close to it when it is on nothing to press.
    fn near_handle(&self, at: (i32, i32)) -> (i32, i32) {
        let hit = |y: i32| crate::view::hit(&self.ui, &self.layout, at.0, y);
        if !self.quiet() || matches!(hit(at.1), Some(Target::Button(_) | Target::Card(_) | Target::Opt(..) | Target::Grip(_))) {
            return at;
        }
        let near = (NEAR * self.scale).round() as i32;
        (1..=near).flat_map(|away| [at.1 - away, at.1 + away]).find(|y| matches!(hit(*y), Some(Target::Grip(_)))).map_or(at, |y| (at.0, y))
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_finger_that_hardly_moves_is_a_tap_and_one_that_slides_turns_the_wheel_or_pulls() {
        assert_eq!(begins(5, -8, 9, false), None);
        assert_eq!(begins(0, -10, 9, false), Some(false));
        assert_eq!(begins(12, 0, 9, true), Some(true));
        assert!(pulled(Some(Target::Grip(crate::grip::Grip::Log))) && pulled(Some(Target::GBar)));
        assert!(!pulled(Some(Target::Row(3))) && !pulled(None));
    }

    /// Down is a positive wheel (the list goes up, as the mouse's wheel turned away), and the pixels short of a line wait for the next move.
    #[test]
    fn the_list_follows_the_finger_line_by_line() {
        assert_eq!(lines(100, 171, 24), (2, 148));
        assert_eq!(lines(148, 172, 24), (1, 172));
        assert_eq!(lines(100, 80, 24), (0, 100));
        assert_eq!(lines(100, 27, 24), (-3, 28));
        let (mut last, mut all) = (0, 0);
        for y in 1..=240 {
            let (turned, next) = lines(last, y, 24);
            (last, all) = (next, all + turned);
        }
        assert_eq!(all, 10);
    }
}
