//! The mouse wheel over a closed dropdown changes its value (Arthur, 9 Dec 2026: Options' console choice did, the colour theme, the
//! Automatic field and the language did not). One behaviour for every dropdown of every view: the wheel opens the dropdown as a
//! click would (so each view's own opener stays the only place that knows its entries, its chosen one and what a pick does),
//! takes it back at once, moves its choice one place (up: the one before, down: the next, none past the ends) and applies the pick as
//! the list would have.

use crate::app::{Action, App};
use crate::view::Target;
use crate::options::Kind;
use crate::overlay::{Dropdown, Overlay};
use winit::event_loop::ActiveEventLoop;

/// The place a wheel of `lines` moves a choice from `selected` to, among `count`: none past the ends, the first (down) or the
/// last (up) when nothing is chosen yet.
pub fn step(selected: usize, count: usize, lines: i32) -> Option<usize> {
    if count < 2 || lines == 0 {
        return None;
    }
    let next = if selected >= count {
        if lines < 0 { 0 } else { count - 1 }
    } else {
        (selected as i64 - lines.signum() as i64).clamp(0, count as i64 - 1) as usize
    };
    (next != selected).then_some(next)
}

impl Dropdown {
    /// The pick a wheel of `lines` makes in this list, if it changes anything.
    pub fn wheel_pick(&self, lines: i32) -> Option<Action> {
        step(self.selected, self.items.len(), lines).map(|index| (self.pick)(index))
    }
}

impl App {
    /// A wheel over a closed dropdown of the view that shows: true when it was one (the value moved, or stopped at an end).
    pub(crate) fn wheel_dropdown(&mut self, lines: i32, event_loop: &ActiveEventLoop) -> bool {
        if self.ui.overlay.is_some() || !self.open_dropdown_under_pointer() {
            return false;
        }
        let Some(Overlay::Dropdown(list)) = self.ui.overlay.take() else { return false };
        let action = list.wheel_pick(lines);
        match action {
            Some(action) => self.act_pick(action, event_loop),
            // nothing moved: what the opener noted for the pick is not needed
            None => {
                self.ui.options.picking = None;
                self.ui.mp.picking = None;
            }
        }
        true
    }

    fn act_pick(&mut self, action: Action, event_loop: &ActiveEventLoop) {
        self.act(action, event_loop);
    }

    /// Open, as a click would, the dropdown under the pointer in the view that shows. False when the pointer is over none.
    fn open_dropdown_under_pointer(&mut self) -> bool {
        let (x, y) = self.mouse;
        let hover = self.ui.hover;
        if !self.ui.extras.panels.is_empty() || self.ui.board.is_some() || self.ui.covers.is_some() || self.ui.wall.open {
            return false;
        }
        if self.ui.mp.modal() {
            return self.mp_open_list_at(x, y);
        }
        if self.ui.memory.as_ref().is_some_and(|memory| memory.over_field(x, y)) {
            self.memory_ask(crate::memory::Ask::Pick);
            return true;
        }
        if self.ui.memory.is_some() {
            return false;
        }
        if self.ui.multi_shown() && hover == Some(Target::Multi) {
            return self.mp_open_list_at(x, y);
        }
        if self.ui.options_open {
            let Some(Target::Opt(number, index)) = hover else { return false };
            let Some(placed) = self.layout.options.as_ref() else { return false };
            let is_choice = placed.widget(number, index).is_some_and(|widget| widget.enabled && matches!(widget.kind, Kind::Choice { .. }));
            if is_choice {
                self.option_press(Target::Opt(number, index));
            }
            return is_choice;
        }
        if self.ui.games.open {
            return match hover {
                Some(target @ (Target::GConsole | Target::GState)) => {
                    self.games_press(target, false);
                    true
                }
                _ => false,
            };
        }
        match hover {
            Some(target @ (Target::SystemField | Target::LanguageField | Target::VideoField | Target::FormatField)) => {
                self.press(target);
                true
            }
            _ => false,
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_wheel_moves_the_choice_one_place_and_stops_at_the_ends() {
        assert_eq!(step(2, 5, 3), Some(1), "up: the one before");
        assert_eq!(step(2, 5, -3), Some(3), "down: the next");
        assert_eq!(step(0, 5, 1), None, "no further up than the first");
        assert_eq!(step(4, 5, -1), None, "no further down than the last");
        assert_eq!(step(0, 1, -1), None, "a list of one has nowhere to go");
        assert_eq!(step(0, 0, -1), None);
        assert_eq!(step(usize::MAX, 4, -1), Some(0), "nothing chosen yet: down takes the first");
        assert_eq!(step(usize::MAX, 4, 1), Some(3), "and up the last");
    }

    #[test]
    fn every_view_that_opens_a_dropdown_is_covered_by_the_wheel() {
        // the views whose opener `open_dropdown_under_pointer` calls: main window (app/input.rs: console, language, video timing), Compiled
        // Games, multiplayer, the memory window, Options. A dropdown opened from another file would not answer the wheel.
        let sources = [("app.rs", include_str!("app.rs")), ("games_app.rs", include_str!("games_app.rs")), ("mp_app.rs", include_str!("mp_app.rs")),
                       ("memory.rs", include_str!("memory.rs")), ("options_app.rs", include_str!("options_app.rs")),
                       ("extras_app.rs", include_str!("extras_app.rs")), ("account_app.rs", include_str!("account_app.rs")),
                       ("wall_app.rs", include_str!("wall_app.rs")), ("covers.rs", include_str!("covers.rs")), ("board.rs", include_str!("board.rs")),
                       ("overlay.rs", include_str!("overlay.rs")), ("prompt.rs", include_str!("prompt.rs")), ("view.rs", include_str!("view.rs"))];
        let covered = ["app.rs", "games_app.rs", "mp_app.rs", "memory.rs", "options_app.rs"];
        for (name, source) in sources {
            let opens = source.matches("Dropdown::new(").count();
            if !covered.contains(&name) {
                assert_eq!(opens, 0, "{name} opens a dropdown the wheel does not reach: add its view to open_dropdown_under_pointer");
            }
        }
    }

    #[test]
    fn a_dropdown_applies_the_pick_a_click_on_that_row_would() {
        let list = Dropdown::new(crate::gfx::Rect::default(), vec!["Retro".into(), "Dark".into(), "Light".into()], 1, Action::OptionPicked);
        assert!(matches!(list.wheel_pick(-1), Some(Action::OptionPicked(2))));
        assert!(matches!(list.wheel_pick(1), Some(Action::OptionPicked(0))));
        let last = Dropdown::new(crate::gfx::Rect::default(), vec!["a".into(), "b".into()], 1, Action::OptionPicked);
        assert!(last.wheel_pick(-1).is_none());
    }
}
