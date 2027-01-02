//! What the front-end does (front_end_view.py, front_end_actions.py, gui_front_end.py): opening and leaving it, full screen,
//! moving on the wall with the keys, the pointer and the gamepad, the search and its keyboard, the actions menu and its
//! questions, the covers (asked of the services, decoded and scaled off the window's thread) and the box-art searches.

use crate::app::{Action, App, Pending};
use crate::games_app::GPending;
use crate::json::{obj, Json};
use crate::overlay::Overlay;
use crate::prompt::{Button, Field, Prompt};
use crate::wall::{keyboard_move, played_key, step, type_key, MenuRow, Search, WAct, WallMenu, FAVORITES, FOCUS_GROWTH, MAX_COLUMNS, MIN_COLUMNS, ORDERS, SEARCH};
use crate::wall_draw::entry_label;
use std::sync::atomic::Ordering;
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};

pub use crate::wall_decode::{Decoded, Decoder, CARTRIDGE};
pub(crate) use crate::wall_input::Grab;

/// What an answer of the services is for.
pub enum WPending {
    Memory,
    Menu(String),
    Find,
    Facts(String),
    Pad,
    Apply(Vec<String>),
    /// « Remove the box art » was asked for these games.
    RemoveCover(Vec<String>),
    /// What deleting these games would take (games_app's plan), before the question.
    DeletePlan(Vec<String>),
    /// A machine's icon, for its games without a cover; a program's own (its key).
    Icon(String),
    Other(crate::other::OPending),
}

impl App {
    pub(crate) fn wall_request(&mut self, op: &str, fields: Json, pending: WPending) {
        self.request(op, fields, Pending::Wall(pending));
    }

    pub(crate) fn now(&self) -> Instant {
        Instant::now()
    }

    // --- opening, leaving, full screen ----------------------------------------------------------------------------------

    pub(crate) fn toggle_front_end(&mut self) {
        if self.ui.wall.open {
            self.leave_front_end();
        } else if self.ui.options_open {
            // Options are saved and closed first, then the front-end opens in their place (options_answer)
            self.ui.then_front_end = true;
            self.toggle_options();
        } else if self.layout.band.tiles.is_empty() {
            self.enter_front_end(false);
        } else {
            // the bar goes to the front-end's tile first; the front-end opens when it is there (App::band_tick)
            let tile = crate::band::TILES.iter().position(|(btn, _)| *btn == crate::view::Btn::FrontEnd);
            self.ui.band_motion.lead(tile, Instant::now());
        }
    }

    pub(crate) fn enter_front_end(&mut self, fullscreen: bool) {
        if self.ui.wall.open || self.ui.options_open || !self.ui.ready {
            return;
        }
        let wall = &mut self.ui.wall;
        wall.open = true;
        wall.from_games = self.ui.games.open;
        wall.menu = None;
        self.ui.games.open = false;
        self.ui.games.editing = None;
        self.ui.hover = None;
        self.ui.tooltip = None;
        if !self.ui.wall.loaded {
            self.wall_request("front_end", Json::Obj(Vec::new()), WPending::Memory);
        }
        self.load_programs();
        self.wall_rebuild(true);
        if !self.ui.games.loaded {
            self.reload_games();
        } else {
            self.wall_games_refresh();
            self.games_present();
        }
        self.wall_request("pad", obj([("on", true.into())]), WPending::Pad);
        if fullscreen {
            self.set_wall_fullscreen(true);
        }
    }

    pub(crate) fn leave_front_end(&mut self) {
        if !self.ui.wall.open {
            return;
        }
        if self.ui.wall.fullscreen {
            self.set_wall_fullscreen(false);
        }
        let wall = &mut self.ui.wall;
        wall.open = false;
        wall.menu = None;
        wall.editing = false;
        self.ui.games.open = wall.from_games;
        self.ui.hover = None;
        self.ui.tooltip = None;
        // the pad stays read: the list of converted games takes it too (pad_gate)
        if self.ui.games.open {
            self.card_follow();
        }
    }

    pub(crate) fn set_wall_fullscreen(&mut self, on: bool) {
        self.ui.wall.fullscreen = on;
        if let Some(window) = &self.window {
            window.set_fullscreen(on.then_some(winit::window::Fullscreen::Borderless(None)));
            window.focus_window();
        }
        self.ui.tooltip = None;
        self.redraw();
    }

    pub(crate) fn toggle_tv(&mut self) {
        let on = !self.ui.wall.fullscreen;
        self.set_wall_fullscreen(on);
    }

    // --- the shelves ----------------------------------------------------------------------------------------------------

    /// The shelves read again from the collection (it changed, or the language did), the shelf shown kept.
    pub(crate) fn wall_rebuild(&mut self, keep_focus: bool) {
        // the shelf left last time until it could be shown: the collection may answer after the front-end's memory
        let wall = &self.ui.wall;
        let (current, placed) = if wall.placed { (wall.shelf_id().to_string(), true) } else { (wall.memory.console.clone(), false) };
        self.build_shelves();
        let index = if placed { self.ui.wall.index_of(&current) } else { self.ui.wall.opening_index(&current) };
        self.select_shelf(index, keep_focus, false);
    }

    fn build_shelves(&mut self) {
        let ui = &mut self.ui;
        (ui.wall.other.name, ui.wall.other.add) = (ui.strings.t("other_title"), ui.strings.t("other_add"));
        let names = ui.systems.iter().map(|(id, system)| (id.clone(), system.name.clone())).collect();
        // the machines by family, then by name, as every list of machines the window shows (the services' order)
        let order = ui.system_order.clone();
        let mut families: Vec<(String, String, Vec<String>)> = Vec::new();
        for id in &order {
            let family = ui.systems.get(id).map_or("", |system| system.family.as_str());
            match families.iter_mut().find(|(known, _, _)| known == family) {
                Some((_, _, machines)) => machines.push(id.clone()),
                None if !family.is_empty() => families.push((family.to_string(), ui.strings.t(&format!("family_{family}")), vec![id.clone()])),
                None => {}
            }
        }
        let words = ["front_end_favorites", "front_end_search", "front_end_all_machines", "front_end_shoot"].map(|key| ui.strings.t(key));
        ui.wall.build_shelves(&ui.games.list, &order, &names, words.each_ref().map(String::as_str), &families);
    }

    /// The games of the machine shown read again where their files changed (a scan of its folder when it changed), at most
    /// every 20 s for one machine; every machine's on « All machines ».
    fn wall_games_refresh(&mut self) {
        let machines = self.ui.wall.shown_machines();
        if machines.as_ref().is_some_and(Vec::is_empty) {
            return;                         // « Other », or no game: nothing of a machine is shown
        }
        let systems = machines.map_or(Json::Null, |machines| machines.into());
        self.games_request("games_refresh", obj([("every", Json::Num(20.0)), ("systems", systems)]), GPending::Plain);
    }

    pub(crate) fn select_shelf(&mut self, index: usize, keep_focus: bool, slide: bool) {
        let now = self.now();
        let ui = &mut self.ui;
        let wall = &mut ui.wall;
        if wall.shelves.is_empty() {
            wall.games.clear();
            wall.focus = 0;
            return;
        }
        let index = index % wall.shelves.len();
        let stays = keep_focus && index == wall.shelf;
        if index != wall.shelf {
            ui.games.scan.take_if(|scan| !scan.on);          // what it found was said of the shelf that leaves: a pad has no × to press
        }
        let previous = if keep_focus { wall.focused().map(|game| game.key.clone()) } else { None };
        if slide && index != wall.shelf {
            let count = wall.shelves.len();
            let forward = (index + count - wall.shelf) % count;
            let distance = 110.0 * if wall.fullscreen { 1.15 } else { 1.0 } * self.scale;
            wall.strip.start(if forward <= count - forward { distance } else { -distance }, now);
        }
        wall.shelf = index;
        let id = wall.shelves[index].id.clone();
        // the strip reached the magnifier: its tab is chosen, whatever was found before
        wall.on_tab = id == SEARCH && (wall.on_tab || !stays);
        if id != SEARCH {
            wall.search_from = None;
        }
        let ready = wall.loaded && ui.games.loaded;
        // placed for the first time (an opening): its machine checked too, as on a switch (a first visit is scanned once)
        let first = ready && !wall.placed;
        wall.placed |= ready;
        let changed = ready && id != SEARCH && id != wall.memory.console;
        if changed {
            wall.memory.console = id.clone();
        }
        wall.selected.clear();
        wall.games = wall.sorted(&wall.shelves[index].games);
        wall.focus = previous.and_then(|key| wall.games.iter().position(|&at| wall.list[at].key == key)).unwrap_or(0);
        wall.menu = None;
        wall.scroll = 0;
        if changed {
            self.wall_request("front_end_save", obj([("console", id.into())]), WPending::Pad);
        }
        if changed || first {
            // another machine shown: its rows checked, and its folder scanned again only if it changed or was never scanned
            // (at most every 20 s a machine)
            self.wall_games_refresh();
        }
        self.wall_see(self.ui.wall.focus);
    }

    pub(crate) fn switch(&mut self, direction: i32) {
        let wall = &self.ui.wall;
        if wall.menu.is_none() && !wall.shelves.is_empty() && !wall.editing {
            let count = wall.shelves.len() as i32;
            let index = (wall.shelf as i32 + direction).rem_euclid(count) as usize;
            self.select_shelf(index, false, true);
        }
    }

    pub(crate) fn toggle_favorites(&mut self) {
        if self.ui.wall.editing {
            self.finish_editing();
        }
        let wall = &mut self.ui.wall;
        if wall.shelf_id() == FAVORITES {
            let back = wall.index_of(&wall.return_shelf.clone());
            self.select_shelf(back, false, true);
        } else {
            wall.return_shelf = wall.shelf_id().to_string();
            let index = wall.index_of(FAVORITES);
            self.select_shelf(index, false, true);
        }
    }

    /// The search box and its keyboard over the magnifier's shelf, with the words typed last time.
    pub(crate) fn open_search(&mut self) {
        let wall = &mut self.ui.wall;
        wall.menu = None;
        if !wall.editing {
            let from = wall.shelf_id().to_string();
            if from != SEARCH {
                wall.search_from = Some(from.clone());
            }
            wall.search_was = (from, wall.query.clone());
        }
        wall.editing = true;
        wall.kb = (0, 0);
        self.refresh_search();
    }

    fn refresh_search(&mut self) {
        self.build_shelves();
        self.ui.wall.aspects.remove(SEARCH);
        let index = self.ui.wall.index_of(SEARCH);
        self.select_shelf(index, false, false);
    }

    /// The search is done (OK, Enter, a click elsewhere): the box closes, what was found and its words stay on the magnifier's
    /// shelf, the first game chosen. Nothing typed: back to the shelf the box opened on.
    pub(crate) fn finish_editing(&mut self) {
        let wall = &mut self.ui.wall;
        if !wall.editing {
            return;
        }
        if wall.query.trim().is_empty() {
            wall.search_was.1.clear();
            self.close_search();
        } else {
            wall.editing = false;
            wall.on_tab = wall.games.is_empty();
        }
    }

    /// The search box cancelled (B, Escape): the shelf and the words it opened on are back.
    pub(crate) fn close_search(&mut self) {
        let wall = &mut self.ui.wall;
        wall.editing = false;
        let (back, query) = std::mem::take(&mut wall.search_was);
        wall.query = query;
        self.refresh_search();
        let index = self.ui.wall.index_of(&back);
        if index != self.ui.wall.shelf {
            self.select_shelf(index, false, false);
        }
    }

    pub(crate) fn type_search(&mut self, key: &str) {
        if key == "done" {
            self.finish_editing();
            return;
        }
        let query = type_key(&self.ui.wall.query, key);
        if query != self.ui.wall.query {
            self.ui.wall.query = query;
            self.refresh_search();
        }
    }

    fn set_order(&mut self, order: &str) {
        let wall = &mut self.ui.wall;
        wall.memory.order = order.to_string();
        let focused = wall.focused().map(|game| game.key.clone());
        wall.games = wall.sorted(&wall.games);
        if let Some(key) = focused {
            wall.focus = wall.games.iter().position(|&at| wall.list[at].key == key).unwrap_or(0);
        }
        self.wall_request("front_end_save", obj([("order", order.into())]), WPending::Pad);
        let focus = self.ui.wall.focus;
        self.wall_see(focus);
    }

    pub(crate) fn change_columns(&mut self, change: i32) {
        let wall = &mut self.ui.wall;
        if wall.shelves.is_empty() || wall.menu.is_some() {
            return;
        }
        let current = self.layout.wall.as_ref().map_or(wall.grid.columns, |l| l.grid.columns).max(MIN_COLUMNS);
        let columns = (current as i32 + change).clamp(MIN_COLUMNS as i32, MAX_COLUMNS as i32) as usize;
        if columns == current {
            return;
        }
        let shelf = wall.shelf_id().to_string();
        wall.memory.columns.insert(shelf.clone(), columns);
        let fields = obj([("columns", Json::Obj(vec![(shelf, Json::Num(columns as f64))]))]);
        self.wall_request("front_end_save", fields, WPending::Pad);
        self.ui.wall.see_after_layout = true;
    }

    // --- moving -----------------------------------------------------------------------------------------------------------

    pub(crate) fn wall_go(&mut self, index: usize) {
        let count = self.ui.wall.games.len();
        if count == 0 {
            return;
        }
        self.ui.wall.on_tab = false;
        let index = index.min(count - 1);
        if index != self.ui.wall.focus {
            self.ui.wall.focus = index;
            self.wall_see(index);
        }
    }

    /// Scroll so the tile shows, its growth and frame included.
    pub(crate) fn wall_see(&mut self, index: usize) {
        if self.ui.wall.grid.columns == 0 {
            self.ui.wall.see_after_layout = true;
            return;
        }
        let (top, bottom) = self.tile_span(index);
        let wall = &mut self.ui.wall;
        if top < wall.scroll {
            wall.scroll = top.max(0);
        } else if bottom > wall.scroll + wall.view_h {
            wall.scroll = (bottom - wall.view_h).max(0);
        }
    }

    /// From where to where a tile is seen whole in the wall, its growth and frame included.
    fn tile_span(&self, index: usize) -> (i32, i32) {
        let wall = &self.ui.wall;
        let grid = wall.grid;
        let growth = if self.ui.modern() { 0.0 } else { FOCUS_GROWTH - 1.0 };       // « Moderne » has an edge round it
        let px = |value: f32| (value * if wall.fullscreen { crate::wall::SCALE_TV } else { 1.0 } * self.scale).round() as i32;
        let (_, y) = grid.origin(index);
        let top = y - (grid.cover_h as f32 * growth).round() as i32 - px(8.0);
        (top, top + grid.tile_h + px(8.0))
    }

    /// Its cover and its title are all in a wall `view_h` high; the empty gap under the title does not count.
    fn seen_whole(&self, index: usize, view_h: i32) -> bool {
        let wall = &self.ui.wall;
        let y = wall.grid.origin(index).1 - wall.scroll;
        y >= 0 && y + wall.grid.tile_h - wall.grid.gap <= view_h
    }

    pub(crate) fn wall_step(&mut self, dx: i32, dy: i32) {
        let now = self.now();
        let wall = &mut self.ui.wall;
        if wall.editing {
            wall.kb = keyboard_move(wall.kb.0, wall.kb.1, dx, dy);
            return;
        }
        if let Some(menu) = &mut wall.menu {
            menu.step(if dy != 0 { dy } else { dx }, now);
            return;
        }
        // the magnifier's tab stands over what was found: up from the first row goes to it, any other way comes back to the games
        if wall.on_magnifier() {
            if dy >= 0 {
                self.wall_go(self.ui.wall.focus);
            }
            return;
        }
        if dy < 0 && wall.shelf_id() == SEARCH && wall.focus < wall.grid.columns.max(1) {
            wall.on_tab = true;
            self.wall_scroll_to(0);
            return;
        }
        let target = step(wall.focus, wall.games.len(), wall.grid.columns, dx, dy);
        self.wall_go(target);
    }

    pub(crate) fn wall_page(&mut self, direction: i32) {
        let now = self.now();
        let wall = &mut self.ui.wall;
        if let Some(menu) = &mut wall.menu {
            menu.page(direction, now);
            return;
        }
        let rows = (wall.view_h / wall.grid.tile_h.max(1)).max(1) as i32;
        let target = (wall.focus as i32 + direction * rows * wall.grid.columns.max(1) as i32).clamp(0, wall.games.len().max(1) as i32 - 1);
        self.wall_go(target as usize);
    }

    pub(crate) fn wall_end(&mut self, direction: i32) {
        let now = self.now();
        let wall = &mut self.ui.wall;
        if let Some(menu) = &mut wall.menu {
            let last = menu.rows.len() as i32 - 1;
            menu.select(if direction < 0 { 0 } else { last }, -direction, now);
        } else {
            let last = wall.games.len().saturating_sub(1);
            self.wall_go(if direction < 0 { 0 } else { last });
        }
    }

    /// A letter or digit jumps to the next game whose title starts with it.
    pub(crate) fn wall_letter(&mut self, typed: &str) {
        let Some(c) = typed.chars().next().filter(|c| !c.is_whitespace() && !c.is_control()) else { return };
        let wall = &self.ui.wall;
        if wall.menu.is_some() || wall.games.is_empty() {
            return;
        }
        let c = c.to_lowercase().to_string();
        let count = wall.games.len();
        for offset in 1..=count {
            let index = (wall.focus + offset) % count;
            if self.ui.wall.list[wall.games[index]].title.to_lowercase().starts_with(&c) {
                self.wall_go(index);
                break;
            }
        }
    }

    // --- the actions menu -------------------------------------------------------------------------------------------------

    pub(crate) fn open_menu(&mut self) {
        let wall = &self.ui.wall;
        if wall.games.is_empty() || wall.editing {
            return;
        }
        if wall.menu.is_some() {
            self.ui.wall.menu = None;
            return;
        }
        let chosen = wall.chosen();
        if chosen.len() == 1 && wall.game(&chosen[0]).is_some_and(crate::wall::is_other) {
            self.other_menu();
        } else if chosen.len() == 1 {
            // what only the game's files say (custom settings, the undo of a cover) is asked first
            let key = chosen[0].clone();
            self.wall_request("game_menu", obj([("key", key.clone().into())]), WPending::Menu(key));
        } else {
            self.show_menu(None);
        }
    }

    fn show_menu(&mut self, info: Option<&Json>) {
        let ui = &self.ui;
        let wall = &ui.wall;
        let Some(game) = wall.focused() else { return };
        let chosen = wall.chosen();
        let idle = self.can_reconvert();
        let free = !ui.games.working && !ui.converting;
        let covered = chosen.iter().any(|key| matches!(wall.covers.paths.get(key), Some(Some(_))));
        let missing = wall.missing();
        let row = |label: String, enabled: bool, act: WAct| MenuRow { label, enabled, act, note: None };
        let noted = |label: String, enabled: bool, act: WAct, note: &str| MenuRow { label, enabled, act, note: Some(ui.tr(note)) };
        let tv = ui.tr(if wall.fullscreen { "front_end_tv_leave" } else { "front_end_tv" });
        let find_missing = noted(ui.strings.f("front_end_find_missing", &[("count", missing.len().into())]), !missing.is_empty(),
                                 WAct::FindMissing, "front_end_only_note");
        let apply_shelf = row(ui.tr("front_end_apply_shelf"), !wall.games.is_empty(), WAct::ApplyShelf);
        // By use: to play, the wall itself, this game, its covers; deletion and leaving are always the last (Arthur, 14 December 2026)
        let leave = vec![row(ui.tr("front_end_leave"), true, WAct::Leave), row(ui.tr("front_end_quit"), true, WAct::Quit)];
        let groups = if chosen.len() > 1 {
            let favourite = chosen.iter().all(|key| wall.game(key).is_some_and(|game| game.favorite));
            let count = [("count", chosen.len().into())];
            let favourites = row(ui.tr(if favourite { "favorite_remove" } else { "favorite_add" }), true, WAct::Favorite(chosen.clone(), !favourite));
            if chosen.iter().any(|key| wall.game(key).is_some_and(crate::wall::is_other)) {
                // programs of the player's own among them: what both can do
                vec![vec![favourites], vec![row(ui.tr("front_end_select_none"), true, WAct::SelectNone), row(tv, true, WAct::Tv)], leave]
            } else {
            vec![
                vec![favourites,
                     row(ui.tr("reconvert"), idle, WAct::Reconvert(chosen.clone()))],
                vec![row(ui.tr("front_end_select_none"), true, WAct::SelectNone), row(tv, true, WAct::Tv)],
                vec![row(ui.strings.f("front_end_choose_covers", &count), true, WAct::ChooseCovers(chosen.clone())),
                     noted(ui.strings.f("front_end_find_covers", &count), true, WAct::Find(chosen.clone()), "front_end_only_note"),
                     row(ui.tr("front_end_apply_selection"), true, WAct::Apply(chosen.clone())),
                     apply_shelf,
                     find_missing,
                     noted(ui.tr("front_end_refresh_cover"), true, WAct::Refresh(chosen.clone()), "front_end_refresh_note"),
                     noted(ui.tr("cover_remove"), covered, WAct::RemoveCover(chosen.clone()), "cover_remove_note")],
                vec![row(ui.tr("delete_game"), free, WAct::Delete(chosen.clone()))],
                leave,
            ]
            }
        } else {
            let key = game.key.clone();
            let info = info.cloned().unwrap_or(Json::Null);
            // Two rows for two intents: host this game at once (greyed, with why, on a console that has no multiplayer), and the
            // Multiplayer page, where one joins, looks at the online games or hosts (this game waits there for who hosts)
            let refused = game.not_hosted(&ui.systems);
            let offered = refused.is_none();
            let host = refused.map_or_else(|| ui.tr("mp_host_this"), |why| format!("{} ({})", ui.tr("mp_host_this"), ui.tr(why)));
            let play = vec![row(ui.tr("play"), true, WAct::Play),
                            row(host, offered, WAct::Host(key.clone())),
                            row(ui.tr(if game.favorite { "favorite_remove" } else { "favorite_add" }), true, WAct::Favorite(vec![key.clone()], !game.favorite))];
            let next = ORDERS[(ORDERS.iter().position(|order| *order == wall.memory.order).unwrap_or(0) + 1) % ORDERS.len()];
            let order = ui.tr(&format!("front_end_order_{next}"));
            let look = vec![row(ui.tr("front_end_search_open"), true, WAct::OpenSearch),
                            row(ui.tr("mp_title"), true, WAct::Multiplayer(offered.then(|| key.clone()))),
                            row(ui.strings.f("front_end_next_order", &[("order", order.into())]), true, WAct::NextOrder),
                            row(tv, true, WAct::Tv)];
            let hint = info.get("custom_hint").opt_str().map(str::to_string);
            let tick = if info.get("custom_on").bool() { "[x] " } else { "[ ] " };
            let mut own = vec![MenuRow { label: format!("{tick}{}", ui.tr("custom_settings")), enabled: hint.is_none() && !info.is_null(),
                                         act: WAct::Custom(key.clone()), note: hint.map(|hint| ui.tr(&hint)) }];
            if info.get("custom_profile").bool() {
                own.push(row(ui.tr("custom_settings_reset"), true, WAct::CustomReset(key.clone())));
            }
            own.push(row(ui.tr("game_rename"), true, WAct::Rename(key.clone())));
            own.push(row(ui.tr("reconvert"), idle, WAct::Reconvert(vec![key.clone()])));
            own.push(row(ui.tr("open_folder"), true, WAct::OpenFolder(key.clone())));
            let mut cover = vec![row(ui.tr("card_choose_cover"), true, WAct::ChooseCovers(vec![key.clone()])),
                                 noted(ui.tr("front_end_find_cover"), true, WAct::Find(vec![key.clone()]), "front_end_only_note"),
                                 noted(ui.tr("front_end_find_by_title"), true, WAct::FindTitle(key.clone()), "front_end_only_note"),
                                 row(ui.tr("front_end_apply_cover"), true, WAct::Apply(vec![key.clone()])),
                                 apply_shelf,
                                 find_missing,
                                 noted(ui.tr("front_end_refresh_cover"), true, WAct::Refresh(vec![key.clone()]), "front_end_refresh_note")];
            if info.get("undo_cover").bool() {
                cover.push(row(ui.tr("front_end_undo_cover"), true, WAct::Undo(key.clone())));
            }
            cover.push(noted(ui.tr("cover_remove"), covered, WAct::RemoveCover(vec![key.clone()]), "cover_remove_note"));
            vec![play, look, own, cover, vec![row(ui.tr("delete_game"), free, WAct::Delete(vec![key]))], leave]
        };
        let heading = if wall.selected.len() > 1 {
            ui.strings.f("front_end_selected", &[("count", wall.selected.len().into())])
        } else {
            game.title.clone()
        };
        let plain = wall.list_menu;
        self.ui.wall.menu = Some(WallMenu::grouped(heading, groups, 0, plain));
    }

    /// A question in the menu's place: Yes / No (or OK alone), `no_first` choosing No at first.
    pub(crate) fn ask(&mut self, heading: String, yes: Option<WAct>, no_first: bool) {
        let ui = &self.ui;
        let rows = match yes {
            Some(act) => vec![MenuRow { label: ui.tr("front_end_yes"), enabled: true, act, note: None },
                              MenuRow { label: ui.tr("front_end_no"), enabled: true, act: WAct::Nothing, note: None }],
            None => vec![MenuRow { label: ui.tr("front_end_ok"), enabled: true, act: WAct::Nothing, note: None }],
        };
        let index = if no_first && rows.len() == 2 { 1 } else { 0 };
        self.ui.wall.menu = Some(WallMenu::new(heading, rows, index, true));
    }

    /// X and Y together on the pad, a click on the console shown or a right click on any: every entry of the strip, the chosen one on its row.
    pub(crate) fn open_consoles_menu(&mut self) {
        let heading = self.ui.tr("front_end_consoles");
        let wall = &self.ui.wall;
        if wall.editing || wall.shelves.is_empty() {
            return;
        }
        if let Some(menu) = &wall.menu {
            if menu.consoles {
                self.ui.wall.menu = None;
            }
            return;
        }
        let rows: Vec<MenuRow> = wall.shelves.iter().enumerate().filter(|(_, shelf)| shelf.id != SEARCH).map(|(index, shelf)| MenuRow {
            label: format!("{}  ({})", entry_label(&self.ui, index), shelf.count()), enabled: true, act: WAct::Shelf(index), note: None,
        }).collect();
        let index = rows.iter().position(|row| row.act == WAct::Shelf(wall.shelf)).unwrap_or(0);
        let mut menu = WallMenu::new(heading, rows, index, true);
        menu.consoles = true;
        self.ui.wall.menu = Some(menu);
    }

    pub(crate) fn wall_accept(&mut self) {
        if let Some(menu) = &self.ui.wall.menu {
            let row = &menu.rows[menu.index];
            if row.enabled {
                let act = row.act.clone();
                self.ui.wall.menu = None;
                self.wall_act(act);
            }
            return;
        }
        if self.ui.wall.on_magnifier() {
            self.open_search();
            return;
        }
        self.wall_act(WAct::Play);
    }

    pub(crate) fn wall_back(&mut self) {
        let wall = &mut self.ui.wall;
        if wall.menu.is_some() {
            wall.menu = None;
        } else if !wall.selected.is_empty() {
            wall.selected.clear();
        } else if wall.editing {
            self.close_search();
        } else if let Some(from) = wall.search_from.take().filter(|_| wall.shelf_id() == SEARCH) {
            // from what was found, back to the shelf the search was opened from; the words stay on the magnifier
            let index = wall.index_of(&from);
            self.select_shelf(index, false, true);
        } else {
            self.wall_act(WAct::Leave);
        }
    }

    pub(crate) fn wall_act(&mut self, act: WAct) {
        match act {
            WAct::Play => {
                let Some(game) = self.ui.wall.focused() else { return };
                let (key, played) = (game.key.clone(), played_key(game));
                if crate::wall::is_other(game) {
                    return self.other_play(&key);
                }
                if self.ui.games.playing.is_some() {
                    return;
                }
                if game.status != "missing" {
                    let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |since| since.as_secs_f64());
                    self.ui.wall.memory.played.insert(played, now);
                }
                self.games_request("play", obj([("key", key.clone().into())]), GPending::Play(key));
            }
            WAct::ChooseCovers(keys) => {
                self.ui.wall.cover_watch = keys.clone();
                self.games_request("covers_open", obj([("keys", keys.into()), ("kind", "card".into())]), GPending::Plain);
            }
            WAct::Refresh(keys) => {
                for key in &keys {
                    self.ui.wall.refreshing.insert(key.clone());
                    self.ui.wall.covers.forget(key);
                }
                self.ui.wall.asked_view = None;
            }
            WAct::Find(keys) => self.find_covers(keys, None, String::new()),
            WAct::FindTitle(key) => {
                let Some(game) = self.ui.games.game(&key) else { return };
                let title = game.real_title.clone(); // box art is searched under the real title, never a name the player gave
                let ui = &self.ui;
                let buttons = vec![
                    Button { label: ui.tr("cover_title_search"), primary: true, action: Action::Wall(WAct::FindTyped(key)) },
                    Button { label: ui.tr("knowledge_cancel"), primary: false, action: Action::None },
                ];
                let intro = ui.strings.f("cover_title_ask", &[("title", title.as_str().into())]);
                let mut card = Prompt::new(ui.tr("cover_title_window"), intro, buttons, Action::None);
                card.fields = vec![Field { label: String::new(), text: title, shown: true, width: 416.0 }];
                card.focus(0);
                self.ui.overlay = Some(Overlay::Prompt(card));
            }
            WAct::Rename(key) => self.ask_rename(key),
            WAct::FindTyped(key) => {
                let typed = match &self.ui.overlay {
                    Some(Overlay::Prompt(card)) => card.field(0).trim().to_string(),
                    _ => String::new(),
                };
                self.ui.overlay = None;
                if !typed.is_empty() {
                    self.find_covers(vec![key], None, typed);
                }
            }
            WAct::FindMissing => {
                let missing = self.ui.wall.missing();
                let shelf = self.ui.wall.shelf_id().to_string();
                self.find_covers(missing, Some(shelf), String::new());
            }
            WAct::Apply(keys) => self.wall_request("covers_apply", obj([("keys", keys.clone().into())]), WPending::Apply(keys)),
            WAct::ApplyShelf => {
                let keys: Vec<String> = self.ui.wall.games.iter().map(|&at| self.ui.wall.list[at].key.clone()).collect();
                self.wall_act(WAct::Apply(keys));
            }
            WAct::ApplyGo(keys) => self.games_request("covers_apply", obj([("keys", keys.into()), ("go", true.into())]), GPending::Plain),
            WAct::Undo(key) => {
                self.ui.wall.cover_watch = vec![key.clone()];
                self.games_request("cover_undo", obj([("key", key.into())]), GPending::Plain);
            }
            WAct::Favorite(keys, value) => {
                let programs = self.ui.wall.other.games.iter_mut();
                for game in self.ui.games.list.iter_mut().chain(programs).filter(|game| keys.contains(&game.key)) {
                    game.favorite = value;
                }
                let (programs, keys): (Vec<String>, Vec<String>) = keys.into_iter().partition(|key| key.starts_with("other:"));
                if !programs.is_empty() {
                    self.other_request("program_favorite", obj([("keys", programs.into()), ("value", value.into())]), crate::other::OPending::Plain);
                }
                if !keys.is_empty() {
                    self.games_request("favorite", obj([("keys", keys.into()), ("value", value.into())]), GPending::Plain);
                }
                self.refilter_games();
                let focus = self.ui.wall.focus;
                let on_favourites = self.ui.wall.shelf_id() == FAVORITES;
                self.wall_rebuild(true);
                if on_favourites {
                    let last = self.ui.wall.games.len().saturating_sub(1);
                    self.ui.wall.focus = focus.min(last);
                }
            }
            WAct::Host(key) => self.mp_open(Some(key), false),
            WAct::Multiplayer(key) => self.mp_open_with(key),
            WAct::OpenSearch => self.open_search(),
            WAct::NextOrder => {
                let index = ORDERS.iter().position(|order| *order == self.ui.wall.memory.order).unwrap_or(0);
                self.set_order(ORDERS[(index + 1) % ORDERS.len()]);
            }
            WAct::Tv => self.toggle_tv(),
            WAct::OpenFolder(key) => {
                // the file manager would open behind a full-screen wall
                if self.ui.wall.fullscreen {
                    self.set_wall_fullscreen(false);
                }
                self.open_game_folder(&key);
            }
            WAct::Custom(key) => self.games_request("custom_settings", obj([("key", key.into())]), GPending::Custom),
            WAct::CustomReset(key) => {
                if self.ui.games.playing.is_some() {
                    self.games_request("custom_settings_reset", obj([("key", key.into())]), GPending::Custom);
                } else {
                    let question = self.ui.tr("custom_settings_reset_question");
                    self.ask(question, Some(WAct::CustomResetGo(key)), true);
                }
            }
            WAct::CustomResetGo(key) => self.games_request("custom_settings_reset", obj([("key", key.into())]), GPending::Custom),
            WAct::Reconvert(keys) => {
                if !keys.is_empty() && self.can_reconvert() {
                    if self.ui.converting {
                        self.reconvert_now(keys, None, false, None, None);        // joins the line: not asked about
                    } else {
                        self.ask_firmware(crate::firmware_app::Start::FrontEnd(keys));
                    }
                }
            }
            WAct::RemoveCover(keys) => {
                let fields = obj([("keys", keys.clone().into())]);
                self.wall_request("cover_remove", fields, WPending::RemoveCover(keys));
            }
            WAct::Delete(keys) => {
                let fields = obj([("keys", keys.clone().into())]);
                self.wall_request("delete_plan", fields, WPending::DeletePlan(keys));
            }
            // the saves stay: only Compiled Games' own window offers to take them too
            WAct::DeleteGo => self.games_request("delete", obj([("with_saves", false.into())]), GPending::Delete),
            WAct::SelectNone => self.ui.wall.selected.clear(),
            WAct::Leave => {
                let question = self.ui.tr("front_end_leave_question");
                self.ask(question, Some(WAct::LeaveGo), false);
            }
            WAct::LeaveGo => self.leave_front_end(),
            WAct::Quit => {
                let question = self.ui.tr("front_end_quit_question");
                self.ask(question, Some(WAct::QuitGo), true);
            }
            // through the window's own closing (a running conversion asks first, the sends end), in about_to_wait
            WAct::QuitGo => self.ui.wall.quit = true,
            WAct::Shelf(index) => self.select_shelf(index, false, true),
            WAct::Other(act) => self.other_act(act),
            WAct::Nothing => {}
        }
    }

    // --- covers -----------------------------------------------------------------------------------------------------------

    /// Search each game's box art online, one search at a time; a request made meanwhile waits, the same one is asked once.
    fn find_covers(&mut self, keys: Vec<String>, identity: Option<String>, typed: String) {
        if keys.is_empty() {
            return;
        }
        let mut identity = identity.unwrap_or_else(|| {
            let mut sorted = keys.clone();
            sorted.sort();
            sorted.join("|")
        });
        if !typed.is_empty() {
            identity = format!("{identity}\u{1}{typed}");
        }
        let wall = &mut self.ui.wall;
        if wall.search_now.as_ref().is_some_and(|now| now.identity == identity) || wall.search_queue.iter().any(|waiting| waiting.identity == identity) {
            return;
        }
        let search = Search { identity, keys, typed };
        if wall.searching.is_some() {
            wall.search_queue.push_back(search);
            return;
        }
        self.start_search(search);
    }

    fn start_search(&mut self, search: Search) {
        let wall = &mut self.ui.wall;
        wall.searching = Some((0, search.keys.len(), 0));
        wall.search_result = None;
        wall.search_keys = search.keys.iter().cloned().collect();
        let fields = obj([("keys", search.keys.clone().into()), ("typed", search.typed.clone().into())]);
        wall.search_now = Some(search);
        self.wall_request("wall_find", fields, WPending::Find);
    }

    fn next_search(&mut self) {
        self.ui.wall.search_now = None;
        if let Some(search) = self.ui.wall.search_queue.pop_front() {
            self.start_search(search);
        }
    }

    /// What must move on its own: covers to ask for and decode, the ring of recompilations, the pad's gate, the slides.
    /// How often the front-end draws while something of it moves (the strip, a menu, the recompilations' ring).
    pub(crate) fn wall_period(&self) -> Option<u64> {
        let now = self.now();
        let ui = &self.ui;
        let wall = &ui.wall;
        if !wall.open {
            return None;
        }
        // the line of what goes on (wall_draw/work.rs), and « Moderne »'s Refresh picture that turns
        let line = ui.strip.moving().then_some(33);
        let doing = (crate::wall_draw::says_doing(ui) && ui.doing().is_some_and(|doing| doing.turns)).then_some(50);
        let turns = (ui.modern() && (ui.games.working || wall.refresh_turn(now).is_some())).then_some(33);
        let own = wall.animated(now).then(|| if wall.badge.0 > 0 && !wall.strip.moving(now) { 50 } else { 16 });
        own.into_iter().chain(line).chain(doing).chain(turns).min()
    }

    pub(crate) fn wall_tick(&mut self) -> Option<Instant> {
        if !self.ui.wall.open {
            return None;
        }
        let now = self.now();
        if let Some(l) = &self.layout.wall {
            let (grid, view_h, worked) = (l.grid, l.wall.h, crate::wall_draw::work_lines(l));
            let painted = self.ui.wall.scroll;
            let wall = &mut self.ui.wall;
            let bound = (grid.cover_w, grid.cover_h);
            if grid != wall.grid {
                if bound != (wall.grid.cover_w, wall.grid.cover_h) {
                    wall.covers.resized();
                    if let Some(decoder) = &self.wall_decoder {
                        decoder.generation.fetch_add(1, Ordering::Relaxed);
                    }
                }
                wall.grid = grid;
            }
            // the line of what goes on takes its height from the wall: the chosen cover, seen whole before, still is
            let (comes, before) = (worked > wall.worked, wall.view_h);
            (wall.view_h, wall.worked) = (view_h, worked);
            if comes {
                let focus = self.ui.wall.focus;
                self.ui.wall.see_after_layout |= self.seen_whole(focus, before) && self.tile_span(focus).1 - self.ui.wall.scroll > view_h;
            }
            let wall = &mut self.ui.wall;
            let most = (grid.height(wall.games.len()) - view_h).max(0);
            wall.scroll = wall.scroll.clamp(0, most);
            if wall.see_after_layout {
                wall.see_after_layout = false;
                let focus = wall.focus;
                self.wall_see(focus);
            }
            if self.ui.wall.scroll != painted {
                self.redraw();              // the frame on the screen has the other place: a click would not find what it shows
            }
            self.wall_covers(bound);
        }
        // the facts of the chosen game's saved card
        if let Some(game) = self.ui.wall.focused() {
            let key = game.key.clone();
            if !crate::wall::is_other(game) && !self.ui.wall.facts.contains_key(&key) {
                self.ui.wall.facts.insert(key.clone(), Vec::new());
                let language = self.ui.language.clone();
                self.wall_request("wall_facts", obj([("key", key.clone().into()), ("language", language.into())]), WPending::Facts(key));
            }
        }
        // a cover given in the box-art window: read again once it closes
        if self.ui.covers.is_none() && !self.ui.wall.cover_watch.is_empty() {
            for key in std::mem::take(&mut self.ui.wall.cover_watch) {
                self.ui.wall.covers.forget(&key);
            }
            self.ui.wall.asked_view = None;
        }
        // the recompilations' ring: their number while they run, a green tick 3 s once done
        let count = if self.ui.converting { self.ui.counts.2.saturating_sub(self.ui.counts.1) } else { 0 };
        let wall = &mut self.ui.wall;
        if count != wall.badge.0 {
            wall.badge = (count, if count == 0 && wall.badge.0 > 0 { Some(now + Duration::from_secs(3)) } else { None });
        }
        if wall.badge.1.is_some_and(|until| until <= now) {
            wall.badge.1 = None;
            self.redraw();
        }
        // the green tick goes away by itself; the covers behind the screen are planned again when due
        let planned = self.wall_decoder.as_ref().and_then(|decoder| decoder.planner.next).filter(|at| *at > now);
        let wall = &mut self.ui.wall;
        let turns = wall.quiet_refresh.map(|(since, _)| since + crate::wall::TURNS_AFTER);
        if turns.is_some_and(|at| at <= now) && wall.refresh_turn(now).is_none() {
            wall.quiet_refresh = None;                  // its last turn is over: the picture at rest
            self.redraw();
        }
        self.ui.wall.badge.1.into_iter().chain(planned).chain(turns.filter(|at| *at > now)).min()
    }

    // --- the services' answers and events -------------------------------------------------------------------------------

    pub(crate) fn wall_answer(&mut self, pending: WPending, answer: &Json, error: Option<String>) {
        match pending {
            // without an icon (an unknown machine, nothing cached while offline), Retro-Recomp's cartridge
            WPending::Icon(system) => {
                let icon = answer.get("path").opt_str().map(str::to_string);
                if icon.is_none() && system.starts_with("other:") {
                    return self.redraw();           // a program without an icon: its name on its tile
                }
                let path = icon.unwrap_or_else(|| self.assets.join(CARTRIDGE).to_string_lossy().into_owned());
                self.ui.wall.covers.icons.insert(system, Some(path));
                self.redraw();
            }
            WPending::Other(pending) => self.other_answer(pending, answer, error),
            WPending::Memory => {
                let wall = &mut self.ui.wall;
                wall.loaded = true;
                wall.memory.console = crate::wall::FrontEnd::opening(answer.get("console").str());
                wall.placed = false;
                let order = answer.get("order").str();
                wall.memory.order = if ORDERS.contains(&order) { order.to_string() } else { ORDERS[0].to_string() };
                wall.memory.columns = answer.get("columns").obj().iter()
                    .map(|(system, count)| (system.clone(), (count.num() as usize).clamp(MIN_COLUMNS, MAX_COLUMNS))).collect();
                wall.memory.played = answer.get("played").obj().iter().map(|(key, stamp)| (key.clone(), stamp.num())).collect();
                wall.list_menu = answer.get("menu").str() == "list";
                wall.online_cover = answer.get("online_cover").bool();
                if wall.open {
                    self.wall_rebuild(false);
                }
            }
            WPending::Menu(key) => {
                if error.is_none() && self.ui.wall.open && self.ui.wall.focused().is_some_and(|game| game.key == key) {
                    self.show_menu(Some(answer));
                }
            }
            WPending::Find => {
                if error.is_some() || !answer.get("started").bool() {
                    self.ui.wall.searching = None;
                    self.next_search();
                }
            }
            WPending::Facts(key) => {
                let facts = answer.get("facts").arr().iter().map(|fact| fact.str().to_string()).collect();
                self.ui.wall.facts.insert(key, facts);
            }
            WPending::Pad => {
                if matches!(answer.get("available"), Json::Bool(_)) {
                    self.ui.wall.pad = answer.get("available").bool();
                }
            }
            WPending::Apply(keys) => {
                if let Some(error) = error {
                    self.message(error);
                    return;
                }
                let text = answer.get("text").str().to_string();
                let go = (answer.get("ready").num() > 0.0).then_some(WAct::ApplyGo(keys));
                self.ask(text, go, true);
            }
            WPending::RemoveCover(keys) => {
                if let Some(error) = error {
                    self.ask(error, None, false);
                    return;
                }
                self.covers_removed(&keys);
            }
            WPending::DeletePlan(keys) => {
                if self.ui.wall.open {
                    self.ask_delete(&keys, answer, error);
                }
            }
        }
    }

    /// Their box art was removed: read again, the machine's icon stands for them.
    pub(crate) fn covers_removed(&mut self, keys: &[String]) {
        for key in keys {
            self.ui.wall.covers.forget(key);
        }
        self.ui.wall.asked_view = None;
        if self.ui.games.card.key.as_ref().is_some_and(|key| keys.contains(key)) {
            self.card_again();
            self.ui.games.card.message = self.ui.tr("cover_removed");
        }
        self.redraw();
    }

    /// « Delete game… » in the front-end (Arthur, 14 Dec 2026): a question that names the game and says what goes, No chosen at
    /// first, answered with the pad as with the mouse.
    fn ask_delete(&mut self, keys: &[String], plan: &Json, error: Option<String>) {
        let ui = &self.ui;
        let refused: Vec<&str> = plan.get("refused").arr().iter().map(|title| title.str()).collect();
        let plans = plan.get("plans").arr();
        if let Some(error) = error {
            return self.ask(error, None, false);
        }
        if plans.is_empty() || plans.len() < keys.len() {
            let text = ui.strings.f("delete_game_refused", &[("titles", refused.join(", ").into())]);
            return self.ask(text, None, false);
        }
        let heading = match plans {
            [one] => ui.strings.f("front_end_delete_question", &[("title", one.get("title").str().into())]),
            _ => ui.strings.f("front_end_delete_several", &[("count", plans.len().into())]),
        };
        let note = ui.tr(if plan.get("trash").bool() { "front_end_delete_note" } else { "front_end_delete_final" });
        self.ask(heading, Some(WAct::DeleteGo), true);
        if let Some(menu) = &mut self.ui.wall.menu {
            for row in &mut menu.rows {
                row.note = Some(note.clone());
            }
            menu.rows[0].label = self.ui.strings.t("delete_game_confirm");
            menu.rows[1].label = self.ui.strings.t("knowledge_cancel");
        }
    }

    pub(crate) fn wall_event(&mut self, name: &str, event: &Json) -> bool {
        match name {
            "wall_cover" => {
                let key = event.get("key").str().to_string();
                let wall = &mut self.ui.wall;
                wall.covers.asked.remove(&key);
                let path = event.get("path").opt_str().map(str::to_string);
                if path.is_none() && wall.refreshing.remove(&key) && wall.online_cover {
                    // « Refresh »: a cover still missing is searched online when the online covers are on
                    self.find_covers(vec![key.clone()], None, String::new());
                }
                self.ui.wall.refreshing.remove(&key);
                let covers = &mut self.ui.wall.covers;
                if event.get("removed").bool() {
                    covers.removed.insert(key.clone());
                } else {
                    covers.removed.remove(&key);
                }
                // the picture shown came from another PNG (the last opening's, or one since replaced): it is read again
                if covers.sources.get(&key).is_some_and(|source| Some(source) != path.as_ref()) {
                    covers.drop_image(&key);
                }
                if covers.guesses.remove(&key).as_ref() != path.as_ref() {
                    if let Some(decoder) = &self.wall_decoder {
                        decoder.remember(key.clone(), path.clone());
                    }
                }
                self.ui.wall.covers.paths.insert(key, path);
            }
            "wall_found" => {
                let key = event.get("key").str().to_string();
                let (done, total, found) = (event.get("done").num() as usize, event.get("total").num() as usize, event.get("found").num() as usize);
                let wall = &mut self.ui.wall;
                if event.get("path").opt_str().is_some() {
                    wall.covers.forget(&key);
                    wall.asked_view = None;
                }
                if let Some(limit) = event.get("limit").opt_str() {
                    wall.limit = Some(limit.to_string());
                } else if done >= total {
                    wall.limit = None;
                }
                if done >= total {
                    wall.searching = None;
                    wall.search_result = Some((total, total, found));
                    self.next_search();
                } else {
                    wall.searching = Some((done, total, found));
                }
            }
            "pad" => {
                let button = event.get("button").str().to_string();
                self.pad_event(&button, event.get("dx").num() as i32, event.get("dy").num() as i32);
            }
            "games_refreshing" => {
                let now = self.now();
                self.ui.wall.refresh_told(event.get("on").bool(), now);
            }
            "programs_changed" => {
                if self.ui.wall.open {
                    self.load_programs();           // else when the front-end opens
                }
            }
            "pad_ready" => {
                self.ui.wall.pad = true;
            }
            _ => return false,
        }
        self.redraw();
        true
    }

    /// The collection changed (a scan, a reconversion, favourites): the shelves follow; after a scan every cover is read again.
    pub(crate) fn wall_list_changed(&mut self, scanned: bool) {
        if scanned {
            let wall = &mut self.ui.wall;
            wall.covers.clear();
            wall.aspects.clear();
            wall.facts.clear();
            wall.asked_view = None;
            if let Some(decoder) = &self.wall_decoder {
                decoder.generation.fetch_add(1, Ordering::Relaxed);
            }
        }
        if self.ui.wall.open {
            self.wall_rebuild(true);
            self.ui.wall.asked_view = None;
        }
    }

}
