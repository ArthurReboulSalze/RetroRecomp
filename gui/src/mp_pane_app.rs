//! What the Play view's multiplayer pane does (mp_pane.rs): it opens, folds and is pulled by its handle; the game it hosts follows the
//! list's selection while no room is open; and the window's converter side (mp_app.rs) lives as long as the pane or a room needs it.

use crate::app::{App, Pending};
use crate::extras_app::Panel;
use crate::grip::Grip;
use crate::json::{obj, Json};
use crate::mp::{Hit, Page};
use crate::view::Target;
use winit::keyboard::{Key, NamedKey};

impl crate::app::Ui {
    /// A line of the window's own, in the conversion's log and under the list of games.
    pub fn say(&mut self, text: &str) {
        self.log.push(text);
        self.games.log_line(text);
    }

    /// The Play view is on screen: neither the queue, Options nor the front-end.
    pub fn play_shown(&self) -> bool {
        self.games.open && !self.options_open && !self.wall.open
    }

    pub fn multi_shown(&self) -> bool {
        self.multi.open && self.play_shown()
    }

    /// `key` goes to the pane, not to the list: a field of its has the focus, or the player's last click was there and the key
    /// would start or delete the selected game, or move in a page. The arrows and the letters stay the list's.
    pub fn pane_takes(&mut self, key: &Key) -> bool {
        if !self.multi_shown() || !self.mp.open {
            return false;
        }
        if self.mp.editing.is_some() {
            return true;
        }
        let Key::Named(named) = key else { return false };
        if matches!(named, NamedKey::ArrowDown | NamedKey::ArrowUp) {
            self.multi_held = false;        // the player is back in the list
        }
        self.multi_held && match named {
            NamedKey::Enter => self.band_focus.is_none(),
            NamedKey::Delete | NamedKey::PageUp | NamedKey::PageDown => true,
            NamedKey::Tab => !self.mp.fields.is_empty() && self.band_focus.is_none(),
            _ => false,
        }
    }

    /// The multiplayer is on screen, in its pane or over the front-end.
    /// A room is on screen with nothing of its own over it: the pad can go to its buttons.
    pub fn room_shown(&self) -> bool {
        self.mp_shown() && self.mp.page == crate::mp::Page::Lobby && self.mp.role.is_some() && !self.mp.details_open && self.mp.call_dialog.is_none()
    }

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
            self.grip_kept(Grip::Multi);
        }
        // a call was accepted under another window: one that only shows something closes, the others stay and the log says where to look
        (self.ui.board, self.ui.memory) = (None, None);
        while matches!(self.ui.extras.panels.last(), Some(Panel::Help(_) | Panel::Credits(_) | Panel::Notices(_))) {
            self.close_panel();
        }
        if self.ui.covers.is_some() || !self.ui.extras.panels.is_empty() || self.ui.options_open {
            self.ui.say(&self.ui.log_tr("mp_behind"));
        }
    }

    /// Why a room ended, or could not open, while its page is not on screen.
    pub(crate) fn mp_said(&mut self, text: &str) {
        if !self.ui.mp_shown() {
            self.ui.say(text);
        }
    }

    /// The cross, or the tile again: the pane folds. A room stays open; without one, the converter's side closes.
    pub(crate) fn mp_fold(&mut self) {
        self.ui.multi.open = false;
        self.grip_kept(Grip::Multi);
        self.mp_folded();
    }

    /// B in the front-end's window with a room open: the covers again, and the room goes on as it does under a pane folded, or when the front-end opens over
    /// the pane. « Multiplayer » in the front-end's menu brings it back.
    pub(crate) fn mp_put_away(&mut self) {
        self.ui.mp.move_to(false);
        self.mp_folded();
        self.redraw();
    }

    fn mp_folded(&mut self) {
        self.ui.mp.editing = None;
        self.ui.mp.hover = None;
        self.ui.mp.pad = None;
        if self.ui.mp.open && self.ui.mp.role.is_none() {
            self.mp_close();
        }
    }

    /// The pane's handle let go (grip.rs).
    pub(crate) fn multi_released(&mut self) {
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
            // folded (its room ended meanwhile), it offers nothing to a PC nearby
            let chosen = crate::mp_pane::hostable(&self.ui).filter(|_| self.ui.multi.open);
            if self.ui.mp.host_game != chosen || self.ui.mp.told != chosen {
                let mp = &mut self.ui.mp;
                mp.host_console = chosen.as_deref().and_then(|key| mp.game(key)).map(|game| game.system.clone()).unwrap_or_default();
                mp.host_game = chosen.clone();
                mp.told = chosen.clone();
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
