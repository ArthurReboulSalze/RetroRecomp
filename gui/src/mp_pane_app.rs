//! What the Play view's multiplayer pane does (mp_pane.rs): it opens, folds and is pulled by its handle; the game it hosts follows the
//! list's selection while no room is open; and the window's converter side (mp_app.rs) lives as long as the pane or a room needs it.

use crate::app::{App, Pending};
use crate::json::{obj, Json};
use crate::mp::{Hit, Page};
use crate::view::Target;

impl crate::app::Ui {
    /// The Play view is on screen: neither the queue, Options nor the front-end.
    pub fn play_shown(&self) -> bool {
        self.games.open && !self.options_open && !self.wall.open
    }

    pub fn multi_shown(&self) -> bool {
        self.multi.open && self.play_shown()
    }

    /// The multiplayer is on screen, in its pane or over the front-end.
    pub fn mp_shown(&self) -> bool {
        self.mp.open && if self.mp.popup { self.wall.open } else { self.multi_shown() }
    }
}

impl App {
    /// The Multiplayer tile: the Play view with its pane; pressed again, the pane folds.
    pub(crate) fn mp_tile(&mut self) {
        if self.ui.multi_shown() {
            self.mp_fold();
        } else {
            self.mp_open(None, self.ui.nearby_count > 0 && self.ui.visible);
        }
    }

    /// The multiplayer comes forward where the player is: over the front-end, else in the Play view's pane.
    pub(crate) fn mp_front(&mut self) {
        if self.ui.mp.popup != self.ui.wall.open {
            self.ui.mp.move_to(self.ui.wall.open);
        }
        if self.ui.wall.open {
            return;
        }
        self.show_games(true);
        if !std::mem::replace(&mut self.ui.multi.open, true) {
            self.multi_kept();
        }
    }

    /// The cross, or the tile again: the pane folds. A room stays open; without one, the converter's side closes.
    pub(crate) fn mp_fold(&mut self) {
        self.ui.multi.open = false;
        self.multi_kept();
        self.mp_folded();
    }

    fn mp_folded(&mut self) {
        self.ui.mp.editing = None;
        self.ui.mp.hover = None;
        if self.ui.mp.open && self.ui.mp.role.is_none() {
            self.mp_close();
        }
    }

    /// Where the player left the pane.
    fn multi_kept(&mut self) {
        let values = [("multi_height", Json::Num(self.ui.multi.height as f64)), ("multi_open", self.ui.multi.open.into())];
        self.request("preferences", obj([("values", obj(values))]), Pending::Ignore);
    }

    /// The pane's handle let go: pulled, its place is kept; pressed alone, a folded pane opens.
    pub(crate) fn multi_released(&mut self, moved: bool) {
        if !moved {
            if self.ui.multi.open {
                return;
            }
            self.ui.multi.open = true;
        }
        self.multi_kept();
        if !self.ui.multi.open {
            self.mp_folded();
        }
    }

    /// The pointer is over the pane: its buttons light. True when something changed.
    pub(crate) fn multi_hover(&mut self, x: i32, y: i32) -> bool {
        if self.ui.hover == Some(Target::Multi) {
            return self.mp_hover(x, y);
        }
        self.ui.mp.hover.take().is_some()
    }

    /// What follows from the window's state, at every turn of its loop.
    pub(crate) fn multi_tick(&mut self) {
        if !self.ui.ready {
            return;
        }
        // the front-end closed under its window: a room goes on, in the pane
        if self.ui.mp.popup && !self.ui.wall.open {
            self.ui.mp.move_to(false);
            if self.ui.mp.open && self.ui.mp.role.is_none() && !self.ui.multi.open {
                self.mp_close();
            }
        }
        // the pane was left open, or the front-end's window closed the converter's side: it is asked again
        if self.ui.multi_shown() && !self.ui.mp.open {
            self.mp_start(None, Page::Entry);
        }
        let mp = &self.ui.mp;
        if mp.open && !mp.popup && mp.loaded && mp.role.is_none() && mp.call_dialog.is_none() {
            let chosen = crate::mp_pane::hostable(&self.ui);
            if self.ui.mp.host_game != chosen {
                let mp = &mut self.ui.mp;
                mp.host_console = chosen.as_deref().and_then(|key| mp.game(key)).map(|game| game.system.clone()).unwrap_or_default();
                mp.host_game = chosen.clone();
                // what a PC nearby is offered when it asks to join
                self.request("mp_host_choice", obj([("key", chosen.map_or(Json::Null, Json::from))]), Pending::Ignore);
                self.redraw();
            }
        }
        // the online list is read while it is on screen
        let shown = self.ui.mp_shown() && self.ui.mp.page == Page::Online;
        if self.ui.mp.online_shown != shown {
            self.ui.mp.online_shown = shown;
            self.request("online_shown", obj([("shown", shown.into())]), Pending::Ignore);
        }
    }

    /// The pane's own buttons; false: another one's.
    pub(crate) fn multi_press(&mut self, hit: Hit) -> bool {
        match hit {
            Hit::Fold => self.mp_fold(),
            // the room goes to the game selected in the list
            Hit::LobbySwitch => {
                if let Some(key) = crate::mp_pane::hostable(&self.ui).filter(|_| self.ui.mp.host()) {
                    self.mp_pick(key);
                }
            }
            _ => return false,
        }
        true
    }
}
