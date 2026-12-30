//! What the front-end does with the keys, the pointer, the wheel and the gamepad (split from wall_app.rs): the keyboard, a press and
//! its drag, the scroll, and where the pad's events go (the pad's gate, its targets and parts).

use crate::app::{App, Drag, Pending, Ui};
use crate::wall_app::WPending;
use crate::games_app::GPending;
use crate::json::{obj, Json};
use crate::overlay::Overlay;
use crate::wall::{WAct, KEYBOARD, SEARCH};
use crate::view::Target;
use crate::wall_draw::{Tool, WHit};
use std::time::{Duration, Instant};
use winit::keyboard::{Key, NamedKey};


/// What a left press holds in the front-end: the covers, or the strip of consoles.
#[derive(Clone, Copy)]
pub(crate) struct Grab {
    hit: Option<WHit>,
    strip: bool,
    from: (i32, i32),
    scroll: i32,
    moved: bool,
    control: bool,
    shift: bool,
}

/// The pointer's travel, in design pixels, that makes a press a drag: less is a click, and starts no game.
const GRAB_LEAST: f32 = 8.0;

impl App {
    /// The pads act while the window is in front, no game runs, and the front-end or the list of converted games shows. The list
    /// took the pad in the Tk window until 1.15.0 (up and down move, A plays); the Rust window read it in the front-end only (a
    /// player's report, 16 December 2026: « the pad no longer moves through the interface »). Every turn of the loop.
    pub(crate) fn pad_gate(&mut self) {
        // a question that opens (a dialog of the window, a question of the front-end): the pads wait until they are at rest
        // again, so a press already under way never answers it (review of spec/pad-quit: a stray A on a delete card)
        let question = question_shown(&self.ui);
        if question.is_some() && question != self.ui.wall.pad_question && self.ui.wall.pad {
            self.request("pad_rest", Json::Obj(Vec::new()), Pending::Ignore);
        }
        self.ui.wall.pad_question = question;
        let enabled = pad_acts(&self.ui);
        if enabled == self.ui.wall.pad_enabled {
            return;
        }
        self.ui.wall.pad_enabled = enabled;
        // the bridge's reader opens the first time they show (the pad takes its light then, D61); it keeps trying by itself
        // afterwards and says so (`pad_ready`)
        if enabled && !self.ui.wall.pad {
            self.wall_request("pad", obj([("on", true.into())]), WPending::Pad);
        }
        // sent whether or not a library is open: it only says whether the reader's events count
        self.request("pad_enable", obj([("on", enabled.into())]), Pending::Ignore);
    }

    /// A pad's event: the front-end's own mapping, else the converter's (Arthur, 16 December 2026: « juste à la manette, pouvoir
    /// revenir dans le front-end et switcher sur la partie récomp »). In every part of the converter LB and RB go to the part
    /// before or after (Recomp., Play, Multiplayer), Start opens the front-end and Y switches « Visible on the network »; in a
    /// list the directions move, L2 and R2 a page, and A plays the chosen game in Play.
    pub(crate) fn pad_event(&mut self, button: &str, dx: i32, dy: i32) {
        self.ui.wall.other.by_pad = true;
        let target = pad_target(&self.ui);
        // as a click on another button does (app/acts.rs, Action::Btn): the bar on its way to the front-end's tile gives it up
        if !matches!(target, PadTarget::Wall | PadTarget::Window | PadTarget::Setup | PadTarget::Nothing) && matches!(button, "lb" | "rb" | "y" | "a" | "quit") {
            self.ui.band_motion.lead(None, Instant::now());
        }
        match (target, button) {
            (PadTarget::Wall, _) => self.wall_pad(button, dx, dy),
            (PadTarget::Nothing, _) => {}
            (PadTarget::Dialog, _) => self.pad_dialog(button, dx, dy),
            (PadTarget::Setup, _) => self.setup_pad(button, dx, dy),
            // B is Escape there, L3 and R3 ask to quit as everywhere; the rest waits until the window is closed
            (PadTarget::Window, "b") => self.ui.wall.pad_keys.push(NamedKey::Escape),
            (PadTarget::Window, "quit") => self.pad_quit(),
            (PadTarget::Window, _) => {}
            // over the front-end there is no list to give the pad back to: B goes back to the covers
            (PadTarget::Room, "b") if self.ui.mp.popup => self.mp_put_away(),
            (PadTarget::Room, "move" | "a" | "b") => self.mp_pad(button, dx, dy),
            (PadTarget::Room, "lb" | "rb" | "start" | "y") if self.ui.mp.popup => {}     // the front-end behind it stays as it is
            (PadTarget::List, "move") if dx != 0 && self.ui.room_shown() => self.mp_pad(button, dx, dy),
            (_, "quit") => self.pad_quit(),
            (_, "lb") => self.pad_part(-1),
            (_, "rb") => self.pad_part(1),
            (_, "start") => self.toggle_front_end(),
            (_, "y") => self.mp_visible(),
            (PadTarget::List, _) => self.games_pad(button, dy),
            (PadTarget::Queue, "move") if dy != 0 => self.move_selection(dy.signum()),
            (PadTarget::Queue, "l2" | "r2") => {
                let rows = self.layout.rows_shown.max(1) as i32;
                self.move_selection(if button == "l2" { -rows } else { rows });
            }
            _ => {}
        }
    }

    /// A dialog of the window (the closing card, a question): the directions move, A answers, B is Escape.
    fn pad_dialog(&mut self, button: &str, dx: i32, dy: i32) {
        let (files, folder) = match &self.ui.overlay {
            Some(Overlay::Picker(picker)) => (true, picker.on_folder()),
            _ => (false, false),
        };
        let key = match button {
            // the window's own file picker: left is the folder above, right goes into the one chosen, LB and RB another place
            "move" if files && dx < 0 => NamedKey::Backspace,
            "move" if files && dx > 0 && !folder => return,
            "move" if files && dx > 0 => NamedKey::Enter,
            "lb" | "rb" if files => NamedKey::Tab,
            "move" if dx < 0 => NamedKey::ArrowLeft,
            "move" if dx > 0 => NamedKey::ArrowRight,
            "move" if dy < 0 => NamedKey::ArrowUp,
            "move" => NamedKey::ArrowDown,
            "a" => NamedKey::Enter,
            "b" => NamedKey::Escape,
            _ => return,
        };
        self.ui.wall.pad_keys.push(key);
    }

    /// L3 and R3 held (front_end.GridPad), in the front-end as outside it: the card of the window's close button
    /// (app::closing_card), never a close at once, the safe answer chosen as in the games (HOST_KIT D16). A room open asks the
    /// room's own question.
    pub(crate) fn pad_quit(&mut self) {
        if self.ui.closing(self.close_when_idle) == crate::app::Closing::Room {
            self.mp_may_close(crate::mp_app::MAct::CloseApp);
        } else {
            self.ui.overlay = Some(Overlay::Dialog(crate::app::closing_card(&self.ui, self.close_when_idle)));
        }
        self.redraw();
    }

    /// LB and RB: the part of the converter before or after the one shown, in the band's order, without going round; from
    /// Options, LB goes to Recomp. and RB to Play. Play is the list alone: a Multiplayer pane left open (hidden under Recomp. or
    /// Options) folds, whatever the page shown, so both ways land on the same Play; Multiplayer opens it as its tile does.
    pub(crate) fn pad_part(&mut self, step: i32) {
        let Some(part) = pad_part_after(&self.ui, step) else { return };
        match part {
            Part::Recomp => self.show_games(false),
            Part::Play => {
                self.show_games(true);
                if self.ui.multi.open {
                    self.mp_fold();
                }
            }
            Part::Multi => self.mp_open(None, self.ui.nearby_count > 0 && self.ui.visible),
        }
    }

    pub(crate) fn wall_key(&mut self, key: &Key, typed: Option<&str>, control: bool, shift: bool) -> bool {
        let named = |name: NamedKey| matches!(key, Key::Named(found) if *found == name);
        if named(NamedKey::F11) {
            self.toggle_tv();
            return true;
        }
        if self.ui.wall.editing {
            match key {
                Key::Named(NamedKey::Enter) => self.finish_editing(),
                Key::Named(NamedKey::Escape) => self.close_search(),
                Key::Named(NamedKey::Backspace) => self.type_search("delete"),
                Key::Named(NamedKey::ArrowLeft) => self.wall_step(-1, 0),
                Key::Named(NamedKey::ArrowRight) => self.wall_step(1, 0),
                Key::Named(NamedKey::ArrowUp) => self.wall_step(0, -1),
                Key::Named(NamedKey::ArrowDown) => self.wall_step(0, 1),
                Key::Named(NamedKey::Space) => self.type_search("space"),
                _ => {
                    if let Some(text) = typed.filter(|text| !control && text.chars().all(|c| !c.is_control())) {
                        for c in text.chars() {
                            self.type_search(&c.to_string());
                        }
                    }
                }
            }
            return true;
        }
        match key {
            Key::Named(NamedKey::ArrowLeft) if control => self.switch(-1),
            Key::Named(NamedKey::ArrowRight) if control => self.switch(1),
            Key::Named(NamedKey::ArrowLeft) => self.wall_step(-1, 0),
            Key::Named(NamedKey::ArrowRight) => self.wall_step(1, 0),
            Key::Named(NamedKey::ArrowUp) => self.wall_step(0, -1),
            Key::Named(NamedKey::ArrowDown) => self.wall_step(0, 1),
            Key::Named(NamedKey::PageUp) => self.wall_page(-1),
            Key::Named(NamedKey::PageDown) => self.wall_page(1),
            Key::Named(NamedKey::Home) => self.wall_end(-1),
            Key::Named(NamedKey::End) => self.wall_end(1),
            Key::Named(NamedKey::Enter) => self.wall_accept(),
            Key::Named(NamedKey::Escape | NamedKey::Backspace) => self.wall_back(),
            Key::Named(NamedKey::Tab) => self.switch(if shift { -1 } else { 1 }),
            Key::Named(NamedKey::Space | NamedKey::ContextMenu) => self.open_menu(),
            Key::Named(NamedKey::F10) if shift => self.open_menu(),
            Key::Named(NamedKey::F3) => self.open_search(),
            Key::Character(text) if control && text.eq_ignore_ascii_case("f") => self.open_search(),
            Key::Character(text) if control && text.eq_ignore_ascii_case("a") => {
                let wall = &mut self.ui.wall;
                if wall.menu.is_none() && !wall.games.is_empty() {
                    wall.on_tab = false;
                    wall.selected = wall.games.iter().map(|&at| wall.list[at].key.clone()).filter(|key| key != crate::wall::ADD).collect();
                }
            }
            Key::Character(text) if text == "-" => self.change_columns(-1),
            Key::Character(text) if text == "+" || text == "=" => self.change_columns(1),
            Key::Character(text) if !control => self.wall_letter(text),
            _ => return false,
        }
        true
    }

    /// A left press on the covers or the strip takes hold of them (Arthur, 15 December 2026: for a mouse without a wheel). False
    /// where a press answers at once: a tool, a menu, the search's keyboard.
    pub(crate) fn wall_grabbed(&mut self, target: Option<Target>, at: (i32, i32)) -> bool {
        let Some(layout) = &self.layout.wall else { return false };
        if self.ui.wall.menu.is_some() || self.ui.wall.editing {
            return false;
        }
        let hit = match target {
            Some(Target::Wall(hit @ (WHit::Tile(_) | WHit::Wall | WHit::Tab(_)))) => Some(hit),
            None => None,
            _ => return false,
        };
        let strip = layout.strip.contains(at.0, at.1);
        if hit.is_none() && !strip {
            return false;
        }
        let (control, shift) = (self.mods.control_key() || self.mods.super_key(), self.mods.shift_key());
        self.drag = Some(Drag::WallGrab(Grab { hit, strip, from: at, scroll: self.ui.wall.scroll, moved: false, control, shift }));
        true
    }

    pub(crate) fn wall_grab_moved(&mut self, mut held: Grab, x: i32, y: i32) -> Grab {
        if !self.ui.wall.open || self.ui.wall.menu.is_some() || self.ui.wall.editing {
            return held;            // a key or the pad opened something meanwhile
        }
        let (dx, dy) = (x - held.from.0, y - held.from.1);
        if !held.moved {
            if (if held.strip { dx } else { dy }).abs() < self.s().px(GRAB_LEAST) {
                return held;
            }
            held.moved = true;
            self.ui.tooltip = None;
            self.hover_since = None;
            if let Some(window) = &self.window {
                window.set_cursor(winit::window::CursorIcon::Grabbing);
            }
        }
        if !held.strip {
            self.wall_scroll_to(held.scroll - dy);
            return held;
        }
        // the strip follows the pointer; past half the way to the next entry, that one is chosen and the hold goes on from it
        self.fresh_layout();
        let way = |app: &App, towards: i32| app.layout.wall.as_ref().and_then(|layout| {
            let middle = layout.tabs.first()?.1.centre().0;
            layout.tabs.iter().skip(1).filter(|(_, _, distance)| *distance == 1).map(|(_, rect, _)| rect.centre().0 - middle)
                .find(|way| way.signum() == towards)
        });
        match way(self, -dx.signum()) {
            Some(distance) if dx.abs() * 2 > distance.abs() && self.ui.wall.shelves.len() > 1 => {
                let count = self.ui.wall.shelves.len() as i32;
                let index = (self.ui.wall.shelf as i32 + distance.signum()).rem_euclid(count) as usize;
                self.select_shelf(index, false, false);
                held.from.0 -= distance;
            }
            _ => {}
        }
        self.ui.wall.strip.hold((x - held.from.0) as f32);
        held
    }

    pub(crate) fn wall_grab_released(&mut self, held: Grab) {
        let now = self.now();
        self.ui.wall.strip.let_go(now);
        if held.moved {
            if let Some(window) = &self.window {
                window.set_cursor(winit::window::CursorIcon::Default);
            }
            self.ui.hover = None;
        } else if let Some(hit) = held.hit {
            // the list may have changed under a still pointer, or a menu have opened: only what is still there answers
            self.fresh_layout();
            let (x, y) = self.mouse;
            let wall = &self.ui.wall;
            let there = wall.open && wall.menu.is_none() && !wall.editing && self.ui.overlay.is_none();
            if there && crate::view::hit(&self.ui, &self.layout, x, y) == Some(Target::Wall(hit)) {
                self.wall_press(hit, false, held.control, held.shift);
            }
        }
        self.redraw();
    }

    /// The window lost the focus, or its view, while the pointer held something: let go, and nothing is pressed.
    pub(crate) fn wall_grab_dropped(&mut self) {
        if matches!(self.drag, Some(Drag::WallGrab(_))) {
            self.drag = None;
            let now = self.now();
            self.ui.wall.strip.let_go(now);
            if let Some(window) = &self.window {
                window.set_cursor(winit::window::CursorIcon::Default);
            }
            self.redraw();
        }
    }

    pub(crate) fn wall_press(&mut self, hit: WHit, right: bool, control: bool, shift: bool) {
        let now = self.now();
        if self.ui.wall.editing {
            match hit {
                WHit::Key(..) | WHit::Box if right => return,
                WHit::Key(row, column) => {
                    self.ui.wall.kb = (row, column);
                    self.type_search(KEYBOARD[row][column]);
                    return;
                }
                WHit::Box => return,
                // its own button closes it
                WHit::Tool(Tool::Search) => {
                    self.finish_editing();
                    return;
                }
                _ => {}
            }
            // a click elsewhere closes the box and does what it does there; on the box's own tab, or where the wall changed, it only closes it
            self.finish_editing();
            let wall = &self.ui.wall;
            match hit {
                WHit::Tab(index) if wall.shelves.get(index).is_some_and(|shelf| shelf.id == SEARCH) => return,
                WHit::Tool(_) | WHit::Tab(_) => {}
                _ if wall.shelf_id() != SEARCH => return,
                _ => {}
            }
        }
        if self.ui.wall.menu.is_some() && !matches!(hit, WHit::Tool(_) | WHit::Tab(_)) {
            if right {
                return;
            }
            match hit {
                WHit::MenuMark(direction) => {
                    if let Some(menu) = &mut self.ui.wall.menu {
                        menu.page(direction, now);
                    }
                }
                WHit::MenuRow(index) => {
                    let Some(menu) = &mut self.ui.wall.menu else { return };
                    if index == menu.index || menu.plain {
                        menu.index = index;
                        self.wall_accept();
                    } else {
                        menu.go(index, now);
                    }
                }
                WHit::Menu => {}
                _ => self.ui.wall.menu = None,
            }
            return;
        }
        match hit {
            WHit::Tool(tool) => match tool {
                Tool::Screen => self.toggle_tv(),
                Tool::Close => self.leave_front_end(),
                Tool::Favorites => self.toggle_favorites(),
                Tool::Search => self.open_search(),
                Tool::Fewer => self.change_columns(-1),
                Tool::More => self.change_columns(1),
                Tool::Scan => {
                    if !self.ui.games.working {
                        self.ui.games.working = true;
                        self.ui.games.note = Some(self.ui.tr("scanning_games"));
                        // the machine shown only; every machine on « All machines » (Arthur, 17 Dec 2026)
                        let systems = self.ui.wall.shown_machines().map_or(Json::Null, |machines| machines.into());
                        self.games_request("games_scan", obj([("folder", Json::Null), ("systems", systems)]), GPending::Started);
                    }
                }
                Tool::WorkStop if !right => self.strip_cancel(),
                Tool::WorkPhone if !right => self.phone_act(crate::phone_app::PAct::Open),
                Tool::Count | Tool::Badge | Tool::Status | Tool::WorkStop | Tool::WorkPhone => {}
            },
            WHit::Tab(index) => {
                // the console shown, or a right click on any of them, opens the list of them all (Arthur, 14 Dec 2026)
                // the search's tab opens its box, as the search tool does (Arthur, 17 and 18 Dec 2026), from any shelf
                if !right && self.ui.wall.shelves.get(index).is_some_and(|shelf| shelf.id == SEARCH) {
                    self.open_search();
                } else if right || index == self.ui.wall.shelf {
                    self.open_consoles_menu();
                } else {
                    self.select_shelf(index, false, true);
                }
            }
            WHit::Tile(index) => {
                let key = self.ui.wall.list[self.ui.wall.games[index]].key.clone();
                if right {
                    if !self.ui.wall.selected.contains(&key) {
                        self.ui.wall.selected.clear();
                        self.ui.wall.anchor = index;
                    }
                    self.wall_go(index);
                    self.open_menu();
                    return;
                }
                let (control, shift) = if key == crate::wall::ADD { (false, false) } else { (control, shift) };
                let double = self.ui.wall.last_click.is_some_and(|(at, when)| at == index && when.elapsed() < Duration::from_millis(450));
                self.ui.wall.last_click = Some((index, now));
                let wall = &mut self.ui.wall;
                if control || shift {
                    if wall.selected.is_empty() && !shift {
                        if let Some(&at) = wall.games.get(wall.focus) {
                            wall.selected.insert(wall.list[at].key.clone());
                        }
                    }
                    if shift {
                        let (low, high) = (wall.anchor.min(index), wall.anchor.max(index));
                        for &at in &wall.games[low..=high.min(wall.games.len() - 1)] {
                            wall.selected.insert(wall.list[at].key.clone());
                        }
                    } else {
                        if !wall.selected.remove(&key) {
                            wall.selected.insert(key);
                        }
                        wall.anchor = index;
                    }
                } else {
                    wall.selected.clear();
                    wall.anchor = index;
                }
                let add = self.ui.wall.games.get(index).is_some_and(|&at| self.ui.wall.list[at].key == crate::wall::ADD);
                self.wall_go(index);
                if (double || add) && !control && !shift {
                    self.wall_act(WAct::Play);
                }
            }
            WHit::Magnifier if !right => self.open_search(),
            WHit::Wall if right => {}
            _ => {}
        }
    }

    pub(crate) fn wall_wheel(&mut self, lines: i32, over_strip: bool, control: bool) {
        let notches = if lines.abs() >= 3 { lines / 3 } else { lines.signum() };
        let now = self.now();
        if over_strip {
            for _ in 0..notches.abs() {
                self.switch(if notches > 0 { -1 } else { 1 });
            }
            return;
        }
        if control {
            self.change_columns(if notches > 0 { -1 } else { 1 });
            return;
        }
        if let Some(menu) = &mut self.ui.wall.menu {
            for _ in 0..notches.abs() {
                menu.step(if notches > 0 { -1 } else { 1 }, now);
            }
            return;
        }
        let step = (self.ui.wall.grid.tile_h / 3).max(40);
        self.wall_scroll_to(self.ui.wall.scroll - notches * step);
    }

    /// The wall scrolled to `to`, held within its ends before anything is drawn (a step past an end, clamped only at the next
    /// layout, shook the covers: Arthur, 13 Dec 2026). At an end nothing changes and no cover is asked again.
    pub(crate) fn wall_scroll_to(&mut self, to: i32) {
        let wall = &mut self.ui.wall;
        let to = wall_bounded(to, wall.grid.height(wall.games.len()), wall.view_h);
        if to != wall.scroll {
            wall.scroll = to;
            wall.asked_view = None;
        }
    }

    /// The gamepad (front_end.GridPad's events): the wall, the search's keyboard, the menu, or a dialog of the window.
    pub(crate) fn wall_pad(&mut self, button: &str, dx: i32, dy: i32) {
        if self.ui.overlay.is_some() {
            self.pad_dialog(button, dx, dy);
            return;
        }
        if self.ui.wall.editing && button != "move" {
            match button {
                "a" => {
                    let (row, column) = self.ui.wall.kb;
                    self.type_search(KEYBOARD[row][column]);
                }
                "x" => self.type_search("delete"),
                "y" => self.type_search("space"),
                "start" | "back" => self.finish_editing(),
                "b" => self.close_search(),
                _ => {}
            }
            return;
        }
        let menu = self.ui.wall.menu.is_some();
        match button {
            // L3 and R3 held, as in the games: the window's own quit card, the same in the front-end (Arthur, 16 December 2026)
            "quit" => {
                self.ui.wall.menu = None;
                self.pad_quit();
            }
            "move" => self.wall_step(dx, dy),
            "a" => self.wall_accept(),
            "b" => self.wall_back(),
            "l2" => self.change_columns(1),
            "r2" => self.change_columns(-1),
            "consoles" => self.open_consoles_menu(),
            "start" | "y" => self.open_menu(),
            "x" if !menu => self.toggle_tv(),
            "lb" | "rb" if menu => {
                let now = self.now();
                if let Some(menu) = &mut self.ui.wall.menu {
                    menu.page(if button == "lb" { -1 } else { 1 }, now);
                }
            }
            "lb" => self.switch(-1),
            "rb" => self.switch(1),
            // on the magnifier's tab A alone opens it (Arthur, 18 December 2026)
            "back" if !menu && !self.ui.wall.on_magnifier() => self.open_search(),
            _ => {}
        }
    }
}

/// A scroll held within a content `height` tall seen through `view_h`.
fn wall_bounded(to: i32, height: i32, view_h: i32) -> i32 {
    to.clamp(0, (height - view_h).max(0))
}

/// Where a pad's event goes: the front-end, the converter's list of games (Play, with or without the Multiplayer pane), its
/// queue (Recomp.), Options (only the buttons that change part), or nowhere.
#[derive(Debug, PartialEq, Clone, Copy)]
pub(crate) enum PadTarget {
    Wall,
    List,
    Queue,
    Options,
    /// A room's buttons (mp_app.rs, mp_pad): over the front-end at once, in the list's pane once the pad went to it (left or right).
    Room,
    /// A dialog of the window over the converter (the quit card, a question): the pad answers it, nothing behind it acts.
    Dialog,
    /// The first start's panels.
    Setup,
    /// A window over the front-end (box art, a multiplayer page that is no room, a panel): B closes it, the covers behind it are out of reach.
    Window,
    Nothing,
}

/// The parts of the converter LB and RB go through, in the band's order.
#[derive(Debug, PartialEq, Clone, Copy)]
pub(crate) enum Part {
    Recomp,
    Play,
    Multi,
}

/// The converter takes the pad only with nothing over it: a dialog, a menu, a panel (help, report, notes), the box-art,
/// memory-card or board view, a modal of multiplayer; and not while the player types (the search, a chat, a field of
/// Options). Nothing is ever launched from behind one of them, nor from behind a window over the front-end, where B closes it. « Games to explore » is a filter of the same list: the pad plays
/// from it as Enter does.
pub(crate) fn pad_target(ui: &Ui) -> PadTarget {
    let typing = ui.games.editing.is_some() || ui.mp.editing.is_some() || ui.options.editing.is_some();
    // the front-end's window stands over all that is there, its menu too; the pane is under any other window
    let reached = ui.mp.popup || ui.mp.pad.is_some() && ui.memory.is_none() && ui.board.is_none() && ui.covers.is_none();
    if ui.room_shown() && ui.overlay.is_none() && ui.extras.panels.is_empty() && reached {
        return if typing { PadTarget::Nothing } else { PadTarget::Room };
    }
    // the first start's panels are over everything, the front-end too; the folder picker they open is a dialog
    if crate::first_start_app::shown(ui).is_some() {
        return if ui.overlay.is_some() { PadTarget::Dialog } else { PadTarget::Setup };
    }
    if ui.wall.open {
        // (a card or a list is in front of them all: wall_pad gives it the pad)
        return if ui.overlay.is_none() && window_in_front(ui).is_some() { PadTarget::Window } else { PadTarget::Wall };
    }
    if matches!(ui.overlay, Some(Overlay::Dialog(_))) {
        return if typing { PadTarget::Nothing } else { PadTarget::Dialog };
    }
    let free = ui.overlay.is_none() && ui.extras.panels.is_empty() && ui.covers.is_none() && ui.memory.is_none()
        && ui.board.is_none() && !ui.mp.modal() && !typing;
    match (free, ui.options_open, ui.games.open) {
        (false, _, _) => PadTarget::Nothing,
        (true, true, _) => PadTarget::Options,
        (true, false, true) => PadTarget::List,
        (true, false, false) => PadTarget::Queue,
    }
}

/// The window that stands over the page, the one in front first: the order in which the keys go to them (app/input.rs, `key`) and they are drawn.
fn window_in_front(ui: &Ui) -> Option<&'static str> {
    if !ui.extras.panels.is_empty() {
        Some("panel")
    } else if ui.mp.modal() {
        Some("multiplayer")
    } else if ui.memory.is_some() {
        Some("memory")
    } else if ui.board.is_some() {
        Some("board")
    } else {
        ui.covers.is_some().then_some("covers")
    }
}

/// What a question shown says (a dialog of the window, a menu of the front-end), to know when a new one opens; a window over the front-end
/// counts as one: the box art opens by itself at the end of a batch, and a B under way must not close it.
pub(crate) fn question_shown(ui: &Ui) -> Option<String> {
    let window = window_in_front(ui).filter(|_| ui.wall.open);
    match (&ui.overlay, &ui.wall.menu) {
        (Some(Overlay::Dialog(dialog)), _) => Some(format!("{}\n{}", dialog.title, dialog.message)),
        (Some(Overlay::Program(card)), _) => Some(format!("program {}", card.draft)),
        (Some(Overlay::Picker(picker)), _) => Some(picker.words.title.clone()),
        (None, _) if crate::first_start_app::shown(ui).is_some() => Some("first start".into()),
        (None, _) if window.is_some() => window.map(|window| format!("window {window} {}", ui.extras.panels.len())),
        (None, Some(menu)) if ui.wall.open => Some(menu.heading.clone()),
        _ => None,
    }
}

/// The part shown (None: Options), and the one LB (-1) or RB (1) goes to; None when it would stay where it is.
pub(crate) fn pad_part_after(ui: &Ui, step: i32) -> Option<Part> {
    const PARTS: [Part; 3] = [Part::Recomp, Part::Play, Part::Multi];
    let shown = if ui.options_open {
        None
    } else if ui.multi_shown() {
        Some(2)
    } else if ui.games.open {
        Some(1)
    } else {
        Some(0)
    };
    let next = match shown {
        None => if step < 0 { 0 } else { 1 },
        Some(at) => (at as i32 + step).clamp(0, PARTS.len() as i32 - 1) as usize,
    };
    (shown != Some(next)).then_some(PARTS[next])
}

/// The pads act while the window is in front, no game runs, and the front-end or a part of the converter shows.
pub(crate) fn pad_acts(ui: &Ui) -> bool {
    pad_target(ui) != PadTarget::Nothing && ui.wall.focused_window && ui.games.playing.is_none()
}

#[cfg(test)]
pub(crate) mod tests {
    use super::{pad_acts, pad_part_after, pad_target, question_shown, wall_bounded, PadTarget, Part};
    use crate::app::Ui;
    use crate::theme::WindowStyle;
    use std::time::Instant;

    #[test]
    fn the_pad_moves_the_list_of_converted_games_too_and_waits_while_a_game_runs() {
        // a player's report (16 December 2026): the Tk window's list took the pad (up and down, A plays), the Rust window's did not
        let mut ui = Ui::default_for_tests();
        ui.wall.focused_window = true;
        assert_eq!(pad_target(&ui), PadTarget::Queue, "Recomp.: the queue");
        assert!(pad_acts(&ui));
        ui.games.open = true;
        assert_eq!(pad_target(&ui), PadTarget::List);
        assert!(pad_acts(&ui));
        ui.games.playing = Some("a game".into());
        assert!(!pad_acts(&ui), "a game runs: its pad is the game's");
        ui.games.playing = None;
        assert!(pad_acts(&ui), "the game ended: the pad acts again");
        ui.wall.focused_window = false;
        assert!(!pad_acts(&ui), "another window is in front");
        ui.wall.focused_window = true;
        ui.options_open = true;
        assert_eq!(pad_target(&ui), PadTarget::Options, "Options: only the buttons that change part");
        ui.options.editing = Some(crate::form::Editing::new("output".into(), ""));
        assert_eq!(pad_target(&ui), PadTarget::Nothing, "a field of Options is being typed in");
        ui.options.editing = None;
        ui.options_open = false;
        ui.extras.panels.push(crate::extras_app::Panel::Help(Default::default()));
        assert_eq!(pad_target(&ui), PadTarget::Nothing, "a panel over the list");
        ui.extras.panels.clear();
        ui.games.editing = Some(crate::form::Editing::new("search".into(), ""));
        assert_eq!(pad_target(&ui), PadTarget::Nothing, "the player types in the search field: nothing moves or launches");
        ui.games.editing = None;
        ui.wall.open = true;
        assert_eq!(pad_target(&ui), PadTarget::Wall, "the front-end over the list");
        ui.wall.open = false;
        assert!(pad_acts(&ui), "the front-end left: the list takes the pad at once");
    }

    #[test]
    fn the_pad_goes_to_a_rooms_buttons_and_back_to_the_list() {
        use crate::gfx::Rect;
        use crate::mp::{Area, Hit, Page, Player, Room};
        use crate::overlay::Overlay;
        let Some(mut app) = crate::app::App::for_tests() else { return };
        app.ui.wall.focused_window = true;
        (app.ui.games.open, app.ui.multi.open) = (true, true);
        let mp = &mut app.ui.mp;
        (mp.open, mp.page, mp.role) = (true, Page::Lobby, Some("host".into()));
        let player = |guest: i64, name: &str| Player { guest, seat: guest, name: name.into(), ..Default::default() };
        mp.room = Some(Room { phase: "lobby".into(), players: vec![player(0, "Arthur"), player(1, "Lucas"), player(2, "Zoe")], ..Default::default() });
        let at = |x: i32, y: i32| Rect::new(x, y, 80, 24);
        mp.buttons = vec![(at(700, 200), Hit::Leave, vec![]), (at(400, 20), Hit::Copy, vec![]), (at(400, 100), Hit::Kick(1), vec![Area::Seats]),
                          (at(300, 100), Hit::SeatDown(1), vec![Area::Seats]), (at(400, 150), Hit::Kick(2), vec![Area::Seats])];
        mp.extent.insert(Area::Seats, (Rect::new(0, 90, 600, 60), 200));            // the second row is below what its list shows
        assert_eq!(pad_target(&app.ui), PadTarget::List, "up and down stay the list's");
        app.pad_event("move", 1, 0);
        assert_eq!((app.ui.mp.pad, pad_target(&app.ui)), (Some(Hit::Copy), PadTarget::Room), "the first one");
        for (dx, dy, wanted) in [(0, 1, Hit::Kick(1)), (-1, 0, Hit::SeatDown(1)), (1, 0, Hit::Kick(1)), (0, 1, Hit::Kick(2)), (1, 0, Hit::Leave),
                                 (1, 0, Hit::Leave), (-1, 0, Hit::Kick(2))] {
            app.pad_event("move", dx, dy);
            assert_eq!(app.ui.mp.pad, Some(wanted), "({dx}, {dy})");
        }
        assert_eq!(app.ui.mp.scroll[&Area::Seats], 36, "its row came in view");
        app.pad_event("a", 0, 0);
        let Some(Overlay::Dialog(dialog)) = &app.ui.overlay else { panic!("the question") };
        assert!(matches!(&dialog.choices[1].action, crate::app::Action::Mp(crate::mp_app::MAct::Kick(2, name)) if name == "Zoe"));
        assert_eq!(pad_target(&app.ui), PadTarget::Dialog, "the pad answers it, No chosen first");
        app.ui.overlay = None;
        app.pad_event("b", 0, 0);
        assert_eq!((app.ui.mp.pad, pad_target(&app.ui)), (None, PadTarget::List));
        // over the front-end there is no list to go back to: the room has the pad at once, and typing keeps it out
        (app.ui.mp.popup, app.ui.wall.open) = (true, true);
        assert_eq!(pad_target(&app.ui), PadTarget::Room);
        app.ui.mp.editing = Some(crate::form::Editing::new("chat".into(), ""));
        assert_eq!(pad_target(&app.ui), PadTarget::Nothing);
        app.ui.mp.editing = None;
        app.ui.mp.page = Page::Entry;
        assert_eq!(pad_target(&app.ui), PadTarget::Window, "not in a room: the window has the pad, and nothing behind it");
    }

    #[test]
    fn lb_and_rb_change_the_part_shown_and_the_pane_follows_the_same_way_from_recomp_and_from_options() {
        // review of spec/pad-window: RB from Recomp. folded a pane left open, RB from Options did not (its save still pending)
        let Some(mut app) = crate::app::App::for_tests() else { return };
        app.ui.wall.focused_window = true;
        app.pad_part(1);
        assert!(app.ui.games.open && !app.ui.multi.open, "Recomp. → Play");
        app.pad_part(1);
        assert!(app.ui.multi_shown(), "Play → Multiplayer: the pane opens");
        app.pad_part(1);
        assert!(app.ui.multi_shown(), "Multiplayer is the last part");
        app.pad_part(-1);
        assert!(app.ui.games.open && !app.ui.multi.open, "Multiplayer → Play: the pane folds");
        app.pad_part(-1);
        assert!(!app.ui.games.open, "Play → Recomp.");
        // a pane left open under Recomp. folds on the way to Play
        app.ui.multi.open = true;
        app.pad_part(1);
        assert!(app.ui.games.open && !app.ui.multi.open, "Recomp. → Play: the list alone");
        // from Options (its save answered later): RB lands on the same Play, LB on Recomp.
        for (step, games) in [(1, true), (-1, false)] {
            (app.ui.options_open, app.ui.games.open, app.ui.multi.open) = (true, false, true);
            app.pad_part(step);
            app.options_answer(crate::app::Pending::SaveOptions, &crate::json::Json::Obj(Vec::new()), None);
            assert!(!app.ui.options_open, "Options saved and closed");
            assert_eq!(app.ui.games.open, games, "from Options, step {step}");
            if games {
                assert!(!app.ui.multi.open, "the pane folds as from Recomp.");
            }
        }
    }

    #[test]
    fn l3_and_r3_ask_to_quit_with_no_chosen_and_the_pad_answers_the_card() {
        // Arthur, 16 December 2026: the games' Quit combination closes Retro-Recomp too, after a question, never at once
        use crate::app::Action;
        use crate::overlay::{Outcome, Overlay};
        use winit::keyboard::{Key, NamedKey};
        let Some(mut app) = crate::app::App::for_tests() else { return };
        app.ui.failure = None;                  // a test has no converter: as if it were there
        app.ui.wall.focused_window = true;
        app.pad_event("quit", 0, 0);
        let Some(Overlay::Dialog(dialog)) = &mut app.ui.overlay else { panic!("the quit card") };
        assert_eq!(dialog.title, app.ui.strings.t("front_end_quit_question"));
        assert!(dialog.message.is_empty(), "nothing runs: nothing to say");
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Enter)), Outcome::Act(Action::None)), "No is chosen first, as in the games");
        dialog.key(&Key::Named(NamedKey::ArrowLeft));
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Enter)), Outcome::Act(Action::CloseNow)), "Yes quits");
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Escape)), Outcome::Act(Action::None)), "B (Escape) cancels");
        // with the card up the pad answers it, and nothing behind it acts
        assert_eq!(pad_target(&app.ui), PadTarget::Dialog);
        assert!(pad_acts(&app.ui));
        for (button, dx, dy, key) in [("move", -1, 0, NamedKey::ArrowLeft), ("move", 1, 0, NamedKey::ArrowRight), ("a", 0, 0, NamedKey::Enter),
                                      ("b", 0, 0, NamedKey::Escape)] {
            app.pad_event(button, dx, dy);
            assert_eq!(app.ui.wall.pad_keys.pop(), Some(key), "{button}");
        }
        for button in ["lb", "rb", "start", "y", "quit"] {
            app.pad_event(button, 0, 0);
            assert!(app.ui.wall.pad_keys.is_empty() && !app.ui.games.open && !app.ui.wall.open, "{button} does nothing under the card");
        }
        // a running line: the close button's card, stop now or let the games in hand end (chosen first); B still cancels
        app.ui.overlay = None;
        app.ui.converting = true;
        app.pad_event("quit", 0, 0);
        let Some(Overlay::Dialog(dialog)) = &mut app.ui.overlay else { panic!("the quit card") };
        assert_eq!(dialog.title, app.ui.strings.t("front_end_quit_question"));
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Enter)), Outcome::Act(Action::CloseWait)), "wait for the games in hand");
        dialog.key(&Key::Named(NamedKey::ArrowLeft));
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Enter)), Outcome::Act(Action::CloseNow)), "or stop now");
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Escape)), Outcome::Act(Action::None)));
        // an update: the close button's words, Yes or No
        (app.ui.overlay, app.ui.converting, app.ui.extras.updating) = (None, false, true);
        app.pad_event("quit", 0, 0);
        let Some(Overlay::Dialog(dialog)) = &app.ui.overlay else { panic!("the quit card") };
        assert_eq!(dialog.message, app.ui.strings.t("close_during_update"));
        // another window's dialog, a menu, a prompt or a picker open: no second card on top
        app.ui.extras.updating = false;
        let words = crate::overlay::PickerWords { title: String::new(), choose: String::new(), cancel: String::new(), all_files: String::new(),
                                                  rom_files: String::new() };
        for (name, overlay) in [("menu", Overlay::Menu(crate::overlay::Menu::new((10, 10), Vec::new()))),
                                ("prompt", Overlay::Prompt(crate::options_app::theme_card(&app.ui))),
                                ("picker", Overlay::Picker(crate::overlay::Picker::new(true, words, "C:/".into(), Vec::new())))] {
            app.ui.overlay = Some(overlay);
            app.pad_event("quit", 0, 0);
            assert!(!matches!(app.ui.overlay, Some(Overlay::Dialog(_))), "a {name} is open: no card");
        }
        app.ui.overlay = Some(Overlay::Dialog(crate::overlay::Dialog::new("Delete?".into(), String::new(), Vec::new(), Action::None)));
        app.pad_event("quit", 0, 0);
        let Some(Overlay::Dialog(dialog)) = &app.ui.overlay else { panic!() };
        assert_eq!(dialog.title, "Delete?", "a dialog open: the pad answers it, no card over it");
        // the player types, or a game runs: no card
        (app.ui.overlay, app.ui.extras.updating) = (None, false);
        app.ui.games.open = true;
        app.ui.games.editing = Some(crate::form::Editing::new("search".into(), ""));
        app.pad_event("quit", 0, 0);
        assert!(app.ui.overlay.is_none(), "typing in the search field");
        app.ui.games.editing = None;
        app.ui.games.playing = Some("a game".into());
        assert!(!pad_acts(&app.ui), "a game runs: the pad is the game's");
        app.ui.games.playing = None;
        // the front-end shows the same card (Arthur, 16 December 2026), its own menu closed; the pad then answers the card there too
        app.ui.wall.open = true;
        app.ui.converting = true;
        app.pad_event("quit", 0, 0);
        let Some(Overlay::Dialog(dialog)) = &mut app.ui.overlay else { panic!("the same card in the front-end") };
        assert_eq!(dialog.title, app.ui.strings.t("front_end_quit_question"));
        assert!(matches!(dialog.key(&Key::Named(NamedKey::Enter)), Outcome::Act(Action::CloseWait)), "the safe answer first");
        assert!(app.ui.wall.menu.is_none());
        app.pad_event("b", 0, 0);
        assert_eq!(app.ui.wall.pad_keys.pop(), Some(NamedKey::Escape), "B cancels in the front-end too");
    }

    pub(crate) const STYLES: [WindowStyle; 2] = [WindowStyle::Classic, WindowStyle::Modern];

    /// The front-end open on the Master System: Alex Kidd and Zelda favourites, three games, its layout made at `size`. None where no event loop can be
    /// built: the test then checks nothing, and says so past the harness, which keeps to itself what a test that passes prints.
    pub(crate) fn front_end(size: (i32, i32)) -> Option<crate::app::App> {
        let Some(mut app) = crate::app::App::for_tests() else {
            use std::io::Write;
            let _ = writeln!(std::io::stderr(), "NOT CHECKED (no event loop here): {}", std::thread::current().name().unwrap_or("a test of the front-end"));
            return None;
        };
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        app.text = Some(crate::text::Text::load(&assets, false).unwrap());
        app.ui.failure = None;          // its own search for the pictures found no folder: the ones above are there
        app.ui.strings = crate::i18n::Strings::of_repository("en");
        for (id, name) in [("nes", "NES"), ("sms", "Master System")] {
            app.ui.systems.insert(id.into(), crate::model::System { name: name.into(), label: name.into(), ..Default::default() });
        }
        app.ui.system_order = vec!["nes".into(), "sms".into()];
        app.ui.games.list = [("Alex Kidd", "sms", true), ("Sonic", "sms", false), ("Zelda", "nes", true)].map(|(title, system, favorite)| crate::games::Game {
            key: format!("/{system}/{title}"), title: title.into(), system: system.into(), favorite, status: "covered".into(), ..Default::default()
        }).to_vec();
        (app.ui.ready, app.ui.games.loaded, app.ui.wall.loaded, app.ui.wall.open) = (true, true, true, true);
        app.ui.wall.memory.order = "title".into();
        app.ui.wall.memory.console = "sms".into();
        app.wall_rebuild(false);
        assert_eq!(app.ui.wall.shelf_id(), "sms");
        lay(&mut app, size);
        Some(app)
    }

    /// The keys the pad pressed, given to the window in front as the loop does (app/input.rs, `key`).
    fn pressed(app: &mut crate::app::App) {
        use winit::keyboard::Key;
        for key in std::mem::take(&mut app.ui.wall.pad_keys) {
            let key = Key::Named(key);
            if app.panel_key(&key, None, false) {
            } else if app.ui.mp.modal() {
                app.mp_key(&key, None);
            } else if app.ui.covers.is_some() {
                app.covers_key(&key, None);
            } else {
                panic!("{key:?} reaches nothing in front");
            }
        }
    }

    /// Read in the code on 30 December 2026: with the box art or the multiplayer's window over the front-end, A started a game behind it and B asked under it
    /// whether to leave.
    #[test]
    fn b_closes_the_window_over_the_front_end_and_nothing_behind_it_acts() {
        use crate::json::Json;
        use crate::mp::{Mp, Page};
        use crate::theme::WindowStyle;
        let rows = Json::parse(r#"{"busy":false,"rows":[{"key":"sms/1","title":"Sonic","console":"","kind":"missing","state":"waiting","message":"","current":false,"thumb":null,"can_title":true}]}"#).unwrap();
        for style in WindowStyle::ALL {
            for window in ["covers", "entry", "host", "join", "typing", "details", "panel", "panel over covers"] {
                let Some(mut app) = front_end((1120, 940)) else { return };
                app.ui.style = style;
                app.ui.wall.focused_window = true;
                assert_eq!((pad_target(&app.ui), question_shown(&app.ui)), (PadTarget::Wall, None));
                if window.ends_with("covers") {
                    let mut covers = crate::covers::CoverWindow::default();
                    covers.update(&rows);
                    app.ui.covers = Some(covers);
                }
                if window.starts_with("panel") {
                    app.ui.extras.panels.push(crate::extras_app::Panel::Help(Default::default()));
                }
                let page = match window { "entry" | "typing" => Some(Page::Entry), "host" => Some(Page::Host), "join" => Some(Page::Join), "details" => Some(Page::Lobby), _ => None };
                if let Some(page) = page {
                    app.ui.mp = Mp { open: true, popup: true, page, ..Mp::default() };
                    app.ui.mp.editing = (window == "typing").then(|| crate::form::Editing::new(crate::mp::Field::Name.key(), ""));
                    (app.ui.mp.role, app.ui.mp.details_open) = ((window == "details").then(|| "host".into()), window == "details");
                }
                assert_eq!(pad_target(&app.ui), PadTarget::Window, "{window}");
                assert!(pad_acts(&app.ui) && question_shown(&app.ui).is_some(), "{window}: the pad waits until it is let go, then acts");
                app.sent.clear();
                let (focus, shelf) = (app.ui.wall.focus, app.ui.wall.shelf);
                for button in ["a", "x", "y", "start", "back", "lb", "rb", "l2", "r2", "consoles"] {
                    app.pad_event(button, 0, 0);
                }
                for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
                    app.pad_event("move", dx, dy);
                }
                assert!(app.sent.is_empty() && app.ui.wall.pad_keys.is_empty() && app.ui.overlay.is_none(), "{window}: no game starts, nothing is asked");
                assert_eq!((app.ui.wall.focus, app.ui.wall.shelf, app.ui.wall.open, app.ui.wall.menu.is_none(), app.ui.wall.fullscreen), (focus, shelf, true, true, false), "{window}");
                // L3 and R3 ask to quit as everywhere, and the card in front has the pad
                app.pad_event("quit", 0, 0);
                assert!(app.ui.overlay.is_some() && pad_target(&app.ui) == PadTarget::Wall, "{window}");
                app.pad_event("a", 0, 0);
                assert_eq!(app.ui.wall.pad_keys.pop(), Some(winit::keyboard::NamedKey::Enter), "{window}");
                app.ui.overlay = None;
                app.pad_event("b", 0, 0);
                pressed(&mut app);
                match window {
                    "details" => assert_eq!(pad_target(&app.ui), PadTarget::Room, "the details closed, the room has the pad"),
                    "typing" => assert!(app.ui.mp.editing.is_none() && pad_target(&app.ui) == PadTarget::Window, "the field first"),
                    "panel over covers" => assert!(app.ui.extras.panels.is_empty() && pad_target(&app.ui) == PadTarget::Window, "the one in front first"),
                    _ => {
                        assert_eq!(pad_target(&app.ui), PadTarget::Wall, "{window} closed: the covers again");
                        assert!(app.ui.wall.menu.is_none() && app.ui.wall.open, "{window}: B asked nothing of the front-end");
                    }
                }
            }
        }
    }

    #[test]
    fn a_room_over_the_front_end_is_put_away_by_b_and_left_by_its_own_button() {
        use crate::app::Action;
        use crate::mp::{Hit, Mp, Page};
        use crate::mp_app::MAct;
        use crate::overlay::Overlay;
        for style in crate::theme::WindowStyle::ALL {
            let Some(mut app) = front_end((1120, 940)) else { return };
            app.ui.style = style;
            app.ui.wall.focused_window = true;
            app.ui.mp = Mp { open: true, popup: true, loaded: true, page: Page::Lobby, role: Some("guest".into()), pad: Some(Hit::Leave), ..Mp::default() };
            app.ui.mp.buttons = vec![(crate::gfx::Rect::new(10, 10, 80, 24), Hit::Leave, vec![])];
            assert_eq!(pad_target(&app.ui), PadTarget::Room);
            // a call accepted while the front-end's menu shows: the room is in front of it
            app.open_consoles_menu();
            assert_eq!((app.ui.wall.menu.is_some(), pad_target(&app.ui)), (true, PadTarget::Room));
            app.ui.wall.menu = None;
            // B: the covers, the room goes on
            app.sent.clear();
            app.pad_event("b", 0, 0);
            assert!(app.ui.mp.open && app.ui.mp.role.is_some() && app.sent.is_empty() && app.ui.overlay.is_none(), "nothing is left nor asked");
            assert_eq!((app.ui.mp_shown(), app.ui.mp.pad, pad_target(&app.ui)), (false, None, PadTarget::Wall));
            app.multi_tick();
            assert!(app.ui.mp.open && app.ui.mp.role.is_some(), "it goes on");
            // « Multiplayer » of the front-end's menu: the same room
            app.wall_act(crate::wall::WAct::Multiplayer(None));
            assert_eq!((app.ui.mp.popup, app.ui.mp.page, pad_target(&app.ui)), (true, Page::Lobby, PadTarget::Room));
            // « Leave the room », Yes: the first page is a window of its own for the pad, and B closes it
            app.pad_event("move", 1, 0);
            app.ui.mp.buttons = vec![(crate::gfx::Rect::new(10, 10, 80, 24), Hit::Leave, vec![])];
            app.ui.mp.pad = Some(Hit::Leave);
            app.pad_event("a", 0, 0);
            let Some(Overlay::Dialog(dialog)) = app.ui.overlay.take() else { panic!("the question") };
            assert!(matches!(dialog.choices[1].action, Action::Mp(MAct::Leave(Page::Entry))));
            app.mp_act(MAct::Leave(Page::Entry));
            assert_eq!((app.ui.mp.role.is_none(), pad_target(&app.ui)), (true, PadTarget::Window));
            app.sent.clear();
            app.pad_event("a", 0, 0);
            assert!(app.sent.is_empty(), "no game starts behind it");
            app.pad_event("b", 0, 0);
            pressed(&mut app);
            assert_eq!((app.ui.mp.open, pad_target(&app.ui)), (false, PadTarget::Wall));
        }
    }

    #[test]
    fn a_window_over_the_pane_takes_the_pad_from_the_rooms_buttons() {
        use crate::mp::{Hit, Mp, Page};
        let mut ui = Ui::default_for_tests();
        (ui.games.open, ui.multi.open) = (true, true);
        ui.mp = Mp { open: true, page: Page::Lobby, role: Some("host".into()), pad: Some(Hit::Round), ..Mp::default() };
        assert_eq!(pad_target(&ui), PadTarget::Room);
        ui.covers = Some(crate::covers::CoverWindow::default());
        assert_eq!(pad_target(&ui), PadTarget::Nothing, "Launch is behind the box art");
        assert_eq!(question_shown(&ui), None, "over the converter the pad waits, as before");
    }

    pub(crate) fn lay(app: &mut crate::app::App, size: (i32, i32)) {
        app.layout = crate::view::layout(&app.ui, app.text.as_mut().unwrap(), crate::paint::Scale(1.0), size);
    }

    #[test]
    fn a_game_that_left_gives_its_place_and_one_on_an_absent_drive_stays_greyed_with_why() {
        // F-C1, Arthur, 18 December 2026
        use crate::json::Json;
        let Some(mut app) = front_end((1120, 940)) else { return };
        let answer = |titles: &[(&str, &str)]| Json::parse(&format!("{{\"games\":[{}]}}", titles.iter().map(|(title, status)| format!(
            r#"{{"key":"/sms/{title}","title":"{title}","system":"sms","status":"{status}"}}"#)).collect::<Vec<_>>().join(","))).unwrap();
        let told = |app: &mut crate::app::App, titles: &[(&str, &str)]| app.games_answer(crate::games_app::GPending::Games, &answer(titles), None);
        let chosen = |app: &crate::app::App| app.ui.wall.focused().unwrap().title.clone();
        told(&mut app, &[("A", "covered"), ("B", "covered"), ("C", "covered"), ("D", "covered")]);
        app.ui.wall.focus = 2;
        assert_eq!(chosen(&app), "C");
        told(&mut app, &[("B", "covered"), ("C", "covered"), ("D", "covered")]);
        assert_eq!(chosen(&app), "C", "another one left: the chosen game stays chosen");
        told(&mut app, &[("B", "covered"), ("D", "covered")]);
        assert_eq!(chosen(&app), "D", "it left: the one that took its place");
        told(&mut app, &[("B", "covered"), ("D", "missing")]);
        assert_eq!((app.ui.wall.games.len(), chosen(&app).as_str()), (2, "D"), "its drive is away: it stays");
        let before = app.ui.wall.memory.played.len();
        app.wall_act(crate::wall::WAct::Play);
        assert_eq!(app.ui.wall.memory.played.len(), before, "not counted as played");

        // the disks of this PC are asked while a list shows, never while a game plays
        app.sent.clear();
        app.games_present();
        assert_eq!(app.sent, [("games_present".to_string(), Json::Obj(Vec::new()))], "back in front: every drive");
        assert!(app.presence_tick().is_some());
        app.presence_due = Some(std::time::Instant::now());
        app.presence_tick();
        assert_eq!(app.sent[1], ("games_present".to_string(), crate::json::obj([("local", true.into())])));
        app.ui.games.playing = Some("/sms/B".into());
        assert!(app.presence_tick().is_none());
        app.ui.games.playing = None;
        (app.ui.wall.open, app.ui.games.open) = (false, false);
        assert!(app.presence_tick().is_none(), "no list shown: nothing is asked");
    }

    #[test]
    fn passing_over_the_magnifier_opens_nothing() {
        // Arthur, 18 December 2026: a small magnifier always left of the favourites; passing over it, even fast, opens nothing
        use crate::wall::{FAVORITES, SEARCH};
        use winit::keyboard::{Key, NamedKey};
        let Some(mut app) = front_end((1120, 940)) else { return };
        assert_eq!(app.ui.wall.shelves[0].id, SEARCH, "always there");
        assert_eq!(app.ui.wall.shelves[1].id, FAVORITES, "just left of the favourites");
        let count = app.ui.wall.shelves.len();
        let control = |app: &mut crate::app::App, name| app.wall_key(&Key::Named(name), None, true, false);
        let passes: [(&str, Box<dyn Fn(&mut crate::app::App)>); 7] = [
            ("LB", Box::new(|app| app.wall_pad("lb", 0, 0))), ("RB", Box::new(|app| app.wall_pad("rb", 0, 0))),
            ("Ctrl+Left", Box::new(move |app| { control(app, NamedKey::ArrowLeft); })), ("Ctrl+Right", Box::new(move |app| { control(app, NamedKey::ArrowRight); })),
            ("Tab", Box::new(|app| { app.wall_key(&Key::Named(NamedKey::Tab), None, false, false); })),
            ("the wheel up", Box::new(|app| app.wall_wheel(1, true, false))), ("the wheel down", Box::new(|app| app.wall_wheel(-1, true, false)))];
        for (name, pass) in passes {
            let mut stops = 0;
            for _ in 0..3 * count {
                pass(&mut app);
                assert!(!app.ui.wall.editing && app.ui.wall.menu.is_none(), "{name} opens nothing");
                stops += (app.ui.wall.shelf_id() == SEARCH) as usize;
            }
            assert_eq!(stops, 3, "{name} stops on the magnifier once a turn");
        }
        // on it, no button but A (Enter) starts a search
        let at = app.ui.wall.index_of(SEARCH);
        for button in ["x", "x", "y", "l2", "r2", "back", "start", "move"] {
            app.select_shelf(at, false, false);
            app.wall_pad(button, 0, 1);
            assert!(!app.ui.wall.editing, "{button} starts no search");
            app.ui.wall.menu = None;
        }
        app.select_shelf(at, false, false);
        app.wall_pad("a", 0, 0);
        assert!(app.ui.wall.editing, "A opens it");
        app.wall_pad("b", 0, 0);
        app.select_shelf(at, false, false);
        app.wall_key(&Key::Named(NamedKey::Enter), None, false, false);
        assert!(app.ui.wall.editing, "Enter opens it");
    }

    /// A left click (a tap) at (x, y): held on the covers or the strip, it answers once let go.
    pub(crate) fn click(app: &mut crate::app::App, (x, y): (i32, i32), size: (i32, i32)) {
        lay(app, size);
        app.mouse = (x, y);
        let target = crate::view::hit(&app.ui, &app.layout, x, y);
        if app.wall_grabbed(target, (x, y)) {
            let Some(crate::app::Drag::WallGrab(held)) = app.drag.take() else { panic!("held") };
            // let go, as wall_grab_released does; the layout is the one just made
            if let Some(hit) = held.hit {
                app.wall_press(hit, false, false, false);
            }
        } else if let Some(crate::view::Target::Wall(hit)) = target {
            app.wall_press(hit, false, false, false);
        }
        lay(app, size);
    }

    /// The places a click goes to: a tab, a tool, a key of the search, a game.
    fn place(app: &mut crate::app::App, wanted: super::WHit, size: (i32, i32)) -> (i32, i32) {
        lay(app, size);
        let wall = app.layout.wall.as_ref().unwrap();
        for y in (wall.area.y..wall.area.bottom()).step_by(2) {
            for x in (wall.area.x..wall.area.right()).step_by(2) {
                if crate::wall_draw::hit(&app.ui, wall, x, y) == Some(wanted) {
                    return (x + 2, y + 2);
                }
            }
        }
        panic!("{wanted:?} is nowhere at {size:?}");
    }

    #[test]
    fn the_magnifier_shows_beside_the_favourites_in_every_language_held_upright_too() {
        for (size, style) in [(1120, 940), (1060, 530), (554, 1230)].into_iter().flat_map(|size| STYLES.map(|style| (size, style))) {
            let Some(mut app) = front_end(size) else { return };
            app.ui.style = style;
            for number in 0..140 {      // a count of three figures beside its name
                let game = crate::games::Game { key: format!("/sms/{number}"), title: format!("Game {number}"), system: "sms".into(), favorite: true,
                                                status: "covered".into(), ..Default::default() };
                app.ui.games.list.push(game);
            }
            for language in ["en", "fr", "de", "es", "it", "ja", "ru", "zh"] {
                app.ui.strings = crate::i18n::Strings::of_repository(language);
                app.wall_rebuild(false);
                let favourites = app.ui.wall.index_of(crate::wall::FAVORITES);
                app.select_shelf(favourites, false, false);
                lay(&mut app, size);
                let tabs = &app.layout.wall.as_ref().unwrap().tabs;
                let of = |id: &str| tabs.iter().find(|(index, _, _)| app.ui.wall.shelves[*index].id == id).map(|(_, rect, _)| *rect);
                let (loupe, star) = (of(crate::wall::SEARCH), of(crate::wall::FAVORITES).unwrap());
                assert!(loupe.is_some_and(|loupe| loupe.right() < star.x), "{language} at {size:?}, {style:?}: {loupe:?} {star:?}");
            }
        }
    }

    #[test]
    fn the_magnifier_and_the_favourites_are_never_apart_and_nothing_touches_the_badges() {
        // Arthur, 18 December 2026: « toujours à gauche de l'onglet favori », wherever the strip turned; it opened between the two
        for size in [(1120, 940), (1060, 530), (1920, 1080), (700, 900), (554, 1230)] {
            for (consoles, style) in [2, 12].into_iter().flat_map(|consoles| STYLES.map(|style| (consoles, style))) {
                let Some(mut app) = front_end(size) else { return };
                app.ui.style = style;
                for number in 2..consoles {
                    let id = format!("m{number}");
                    app.ui.systems.insert(id.clone(), crate::model::System { name: id.clone(), label: format!("Machine {number}"), ..Default::default() });
                    app.ui.system_order.push(id.clone());
                    app.ui.games.list.push(crate::games::Game { key: id.clone(), title: id.clone(), system: id, status: "covered".into(), ..Default::default() });
                }
                for words in ["", "alex", "the legend of zelda a link to the past"] {
                    app.ui.wall.query = words.into();
                    app.wall_rebuild(false);
                    for shelf in 0..app.ui.wall.shelves.len() {
                        for slide in [0.0, 70.0, -70.0] {
                            app.ui.wall.strip = Default::default();
                            app.select_shelf(shelf, false, false);
                            app.ui.wall.strip.hold(slide);
                            lay(&mut app, size);
                            let wall = app.layout.wall.as_ref().unwrap();
                            let mut tabs: Vec<_> = wall.tabs.iter().map(|(index, rect, _)| (rect.x, *index, *rect)).collect();
                            tabs.sort_by_key(|(x, _, _)| *x);
                            let case = format!("{size:?}, {style:?}, {consoles} consoles, « {words} », shelf {shelf} held at {slide}: {tabs:?}");
                            if let Some(at) = tabs.iter().position(|(_, index, _)| *index == 1) {
                                assert!(at > 0 && tabs[at - 1].1 == 0, "the magnifier just left of the favourites, {case}");
                            }
                            if shelf > 1 {
                                assert_eq!(tabs.iter().any(|(_, index, _)| *index == 0), tabs.iter().any(|(_, index, _)| *index == 1), "both or none, {case}");
                            }
                            if slide == 0.0 {
                                // « Moderne »'s entries hold their own frame
                                let framed = if shelf == 0 && style == WindowStyle::Classic && !words.is_empty() { if size.0 <= 700 { 6 } else { 8 } } else { 0 };
                                let (first, last) = (tabs.first().unwrap().2, tabs.last().unwrap().2);
                                let frame = |rect: crate::gfx::Rect| if rect == wall.tabs[0].1 { framed } else { 0 };
                                assert!(first.x - frame(first) >= wall.shoulders.0 + 26 + 4, "the LB badge, {case}");
                                assert!(last.right() + frame(last) + 4 <= wall.shoulders.1, "the RB badge at {}, {case}", wall.shoulders.1);
                            }
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn a_search_shows_its_box_then_leaves_what_it_found_on_the_magnifier() {
        use super::{Tool, WHit};
        use crate::wall::{KEYBOARD, SEARCH};
        use winit::keyboard::{Key, NamedKey};
        let titles = |app: &crate::app::App| app.ui.wall.games.iter().map(|&at| app.ui.games.list[at].title.clone()).collect::<Vec<_>>();
        let found = |app: &crate::app::App, from: &str| {
            let wall = &app.ui.wall;
            assert_eq!((wall.shelf_id(), wall.editing, wall.query.as_str(), wall.on_tab), (SEARCH, false, "zel", false), "{from}");
            assert_eq!(titles(app), ["Zelda"], "{from}");
        };
        // the mouse and the finger, in the usual window and held upright: the magnifier, the keys, OK
        for (size, style) in [(1120, 940), (1060, 530), (554, 1230)].into_iter().flat_map(|size| STYLES.map(|style| (size, style))) {
            let Some(mut app) = front_end(size) else { return };
            app.ui.style = style;
            while app.ui.wall.shelf_id() != crate::wall::FAVORITES {
                app.switch(-1);
            }
            app.ui.wall.strip = Default::default();
            let tab = place(&mut app, WHit::Tab(0), size);
            click(&mut app, tab, size);
            assert!(app.ui.wall.editing && app.ui.wall.menu.is_none(), "{size:?}: a click on it opens the box, not the machines' list");
            let area = app.layout.wall.as_ref().unwrap();
            let box_at = area.keyboard.unwrap().0;
            assert!(box_at.x >= area.wall.x && box_at.right() <= area.wall.right() && box_at.y >= area.wall.y, "{size:?}: the box fits {box_at:?}");
            for wanted in ["Z", "E", "L", "done"] {
                let key = app.layout.wall.as_ref().unwrap().keys.iter().find(|(_, row, column)| KEYBOARD[*row][*column] == wanted).unwrap().0.centre();
                click(&mut app, key, size);
            }
            found(&app, "the mouse");
            // its button opens the box again with its words, a press between two keys does nothing, a click elsewhere closes it
            let tool = place(&mut app, WHit::Tool(Tool::Search), size);
            click(&mut app, tool, size);
            assert!(app.ui.wall.editing && app.ui.wall.query == "zel");
            let gap = app.layout.wall.as_ref().unwrap().keyboard.unwrap().0;
            click(&mut app, (gap.x + 3, gap.y + 3), size);
            assert!(app.ui.wall.editing, "{size:?}: the box's own edge");
            let tile = place(&mut app, WHit::Tile(0), size);
            click(&mut app, tile, size);
            found(&app, "a click elsewhere");
            // another tab: the box closes and the tab answers
            click(&mut app, tool, size);
            let (beside, _, _) = app.layout.wall.as_ref().unwrap().tabs[1];
            let tab = place(&mut app, WHit::Tab(beside), size);
            click(&mut app, tab, size);
            assert_eq!((app.ui.wall.editing, app.ui.wall.shelf, app.ui.wall.query.as_str()), (false, beside, "zel"));
        }
        // the pad: View from a machine, the words, Menu; A then plays what is chosen, up goes to the tab where A opens the box
        let Some(mut app) = front_end((1120, 940)) else { return };
        app.wall_pad("back", 0, 0);
        for key in ["Z", "E", "L"] {
            app.type_search(key);
        }
        app.wall_pad("start", 0, 0);
        found(&app, "the pad");
        assert_eq!(app.ui.wall.focused().map(|game| game.title.as_str()), Some("Zelda"));
        app.wall_pad("move", 0, -1);
        assert!(app.ui.wall.on_magnifier() && app.ui.wall.focused().is_none(), "up: the tab, no game to play");
        app.wall_pad("a", 0, 0);
        assert!(app.ui.wall.editing);
        app.wall_pad("x", 0, 0);
        app.wall_pad("b", 0, 0);
        assert_eq!((app.ui.wall.editing, app.ui.wall.query.as_str(), app.ui.wall.shelf_id()), (false, "zel", SEARCH), "B: the words it opened on");
        app.wall_pad("move", 0, 1);
        found(&app, "down");
        // B goes back to the machine the search was opened from, the words kept; the strip then finds what was found
        app.wall_pad("b", 0, 0);
        assert_eq!((app.ui.wall.shelf_id(), app.ui.wall.query.as_str()), ("sms", "zel"));
        while app.ui.wall.shelf_id() != SEARCH {
            app.wall_pad("lb", 0, 0);
        }
        assert!(app.ui.wall.on_magnifier() && titles(&app) == ["Zelda"], "still there, the tab chosen");
        app.wall_pad("b", 0, 0);
        assert!(app.ui.wall.menu.is_some(), "nothing to go back to: the front-end's own question");
        // the keyboard: Ctrl+F, words, Enter; nothing typed, or Escape: back where it was
        let Some(mut app) = front_end((1120, 940)) else { return };
        let press = |app: &mut crate::app::App, key: Key, typed: Option<&str>, control: bool| { app.wall_key(&key, typed, control, false); };
        press(&mut app, Key::Character("f".into()), None, true);
        press(&mut app, Key::Named(NamedKey::Enter), None, false);
        assert_eq!((app.ui.wall.shelf_id(), app.ui.wall.editing), ("sms", false), "nothing typed");
        press(&mut app, Key::Named(NamedKey::F3), None, false);
        press(&mut app, Key::Character("z".into()), Some("zel"), false);
        press(&mut app, Key::Named(NamedKey::Escape), None, false);
        assert_eq!((app.ui.wall.shelf_id(), app.ui.wall.query.as_str()), ("sms", ""), "cancelled");
        press(&mut app, Key::Character("f".into()), None, true);
        press(&mut app, Key::Character("z".into()), Some("zel"), false);
        press(&mut app, Key::Named(NamedKey::Enter), None, false);
        found(&app, "the keyboard");
        // the collection read again keeps the game chosen; nothing found: the tab, where Enter opens the box again
        app.wall_rebuild(true);
        found(&app, "read again");
        press(&mut app, Key::Character("f".into()), None, true);
        press(&mut app, Key::Character("q".into()), Some("q"), false);
        press(&mut app, Key::Named(NamedKey::Enter), None, false);
        assert!(app.ui.wall.on_magnifier() && titles(&app).is_empty());
        press(&mut app, Key::Named(NamedKey::Enter), None, false);
        assert!(app.ui.wall.editing && app.ui.wall.query == "zelq");
        // the star and back
        app.wall_pad("start", 0, 0);
        app.toggle_favorites();
        assert_eq!(app.ui.wall.shelf_id(), crate::wall::FAVORITES);
        app.toggle_favorites();
        assert_eq!(app.ui.wall.shelf_id(), SEARCH);
    }

    #[test]
    fn a_question_that_opens_is_seen_once_so_the_pad_waits_for_rest() {
        // review of spec/pad-quit: a stray A must not answer a delete or overwrite card that just opened
        let Some(mut app) = crate::app::App::for_tests() else { return };
        let card = |title: &str| crate::overlay::Overlay::Dialog(crate::overlay::Dialog::new(title.into(), String::new(), Vec::new(), crate::app::Action::None));
        assert_eq!(question_shown(&app.ui), None);
        app.ui.overlay = Some(card("Delete?"));
        assert_eq!(question_shown(&app.ui).as_deref(), Some("Delete?\n"));
        app.pad_gate();
        assert_eq!(app.ui.wall.pad_question.as_deref(), Some("Delete?\n"), "seen: one pad_rest, not one a frame");
        app.ui.overlay = Some(card("Replace?"));
        assert_ne!(question_shown(&app.ui), app.ui.wall.pad_question, "another card: the pad waits again");
        app.ui.overlay = None;
        app.ui.wall.open = true;
        app.ui.wall.menu = Some(crate::wall::WallMenu::new("Leave the front-end?".into(), Vec::new(), 0, true));
        assert_eq!(question_shown(&app.ui).as_deref(), Some("Leave the front-end?"), "a question of the front-end too");
        app.pad_gate();
        app.ui.wall.menu = None;
        app.pad_gate();
        assert_eq!(app.ui.wall.pad_question, None);
    }

    #[test]
    fn a_pad_button_takes_back_the_bars_way_to_the_front_end() {
        // review of spec/pad-window: Start, then LB, RB, Y or A before the bar arrived, still opened the front-end
        let Some(mut app) = crate::app::App::for_tests() else { return };
        app.ui.wall.focused_window = true;
        for button in ["lb", "rb", "y", "a"] {
            app.ui.band_motion.lead(Some(2), Instant::now());
            app.pad_event(button, 0, 0);
            assert!(app.ui.band_motion.led().is_none(), "{button} gives the front-end up");
        }
        app.ui.band_motion.lead(Some(2), Instant::now());
        app.pad_event("move", 0, 1);
        assert!(app.ui.band_motion.led().is_some(), "a move in the list does not, as a click in it does not");
    }

    #[test]
    fn lb_and_rb_go_through_recomp_play_and_multiplayer_without_going_round() {
        // Arthur, 16 December 2026: « quand on n'est pas sur le front-end, avec R1 et R2 on peut switcher »
        let mut ui = Ui::default_for_tests();
        assert_eq!(pad_part_after(&ui, -1), None, "Recomp. is the first part");
        assert_eq!(pad_part_after(&ui, 1), Some(Part::Play));
        ui.games.open = true;
        assert_eq!(pad_part_after(&ui, -1), Some(Part::Recomp));
        assert_eq!(pad_part_after(&ui, 1), Some(Part::Multi));
        ui.multi.open = true;
        assert_eq!(pad_part_after(&ui, -1), Some(Part::Play), "the pane folds");
        assert_eq!(pad_part_after(&ui, 1), None, "Multiplayer is the last part");
        ui.options_open = true;
        assert_eq!(pad_part_after(&ui, -1), Some(Part::Recomp), "from Options, LB: Recomp.");
        assert_eq!(pad_part_after(&ui, 1), Some(Part::Play), "from Options, RB: Play");
    }

    #[test]
    fn a_scroll_never_passes_an_end_even_before_the_layout() {
        assert_eq!(wall_bounded(900, 1000, 400), 600);
        assert_eq!(wall_bounded(-40, 1000, 400), 0);
        assert_eq!(wall_bounded(120, 300, 400), 0, "a list shorter than the view does not move");
    }
}
