//! What the front-end does (front_end_view.py, front_end_actions.py, gui_front_end.py): opening and leaving it, full screen,
//! moving on the wall with the keys, the pointer and the gamepad, the search and its keyboard, the actions menu and its
//! questions, the covers (asked of the services, decoded and scaled off the window's thread) and the box-art searches.

use crate::app::{Action, App, Drag, Pending, Ui, UserEvent};
use crate::games_app::GPending;
use crate::gfx::Image;
use crate::json::{obj, Json};
use crate::overlay::Overlay;
use crate::prompt::{Button, Field, Prompt};
use crate::wall::{fit, icon_key, keyboard_move, played_key, step, type_key, Cover, MenuRow, Search, WAct, WallMenu, ALL, FAVORITES,
                  FOCUS_GROWTH, KEYBOARD, MAX_COLUMNS, MIN_COLUMNS, ORDERS, SEARCH};
use crate::view::Target;
use crate::wall_draw::{entry_label, Tool, WHit};
use crate::cover_cache::{self, Disk};
use std::collections::{HashMap, HashSet, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant, SystemTime, UNIX_EPOCH};
use winit::event_loop::EventLoopProxy;
use winit::keyboard::{Key, NamedKey};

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
    /// A machine's icon, for its games without a cover.
    Icon(String),
}

/// What stands for a game whose machine has no icon: never the converter's own logo (Arthur, 13 Dec 2026).
pub const CARTRIDGE: &str = "Retro-Recomp-cartridge.png";
pub const ICON_SHARE: f32 = 0.86;

/// A cover decoded off the window's thread, at its slot's size and the chosen size; or, first of all, the PNG each game's
/// cover was read from at the last opening (cover_cache.rs).
pub struct Decoded {
    pub key: String,
    pub cover: Option<Cover>,
    pub ratio: Option<f32>,
    pub generation: usize,
    /// The PNG the cover was read from.
    pub path: String,
    /// The PNG could not be read at all (removed from the box-art cache meanwhile): not a PNG without a picture.
    pub missing: bool,
    pub remembered: Option<HashMap<String, String>>,
}

struct Job {
    key: String,
    path: String,
    bound: (i32, i32),
    /// The share of the slot the picture takes: a cover all of it, a machine's icon a little less.
    share: f32,
    generation: usize,
    /// False: only made and kept on disk for later (the rest of the shelf), nothing sent to the window.
    send: bool,
}

/// What the window gave the decoder: the covers on screen first, then the ones near them, then the rest of the shelf for the
/// disk; and the PNG each game's cover is read from, to remember.
#[derive(Default)]
struct Queue {
    urgent: VecDeque<Job>,
    later: VecDeque<Job>,
    paths: Vec<(String, Option<String>)>,
    /// The box-art cache's size chosen in Options (MB), and « Clear »: the folder follows on the decoder's thread.
    limit: Option<u64>,
    clear: bool,
    stop: bool,
}

/// The decoder's next step.
enum Work {
    Job(Job),
    Clear,
    Limit(u64),
    Save,
    Stop,
}

/// One thread reads the covers' PNG files and scales them, or reads them scaled from the disk (cover_cache.rs); a job of an
/// older size is skipped (the wall changed meanwhile). The window's thread only hands it jobs: it never waits on a file.
pub struct Decoder {
    shared: Arc<(Mutex<Queue>, Condvar)>,
    generation: Arc<AtomicUsize>,
    planner: Planner,
}

/// The view the jobs behind the screen are planned for: shelf, first and end of the tiles shown, size, generation.
type View = (String, usize, usize, (i32, i32), usize);

/// New PNGs known (the services' answers, one a game) plan the jobs behind the screen again at most this often: once an
/// answer, a shelf of 2,400 games would be gone over 2,400 times on the window's thread.
const KNOWN_PAUSE: Duration = Duration::from_millis(500);
/// The rest of the shelf is made for the disk once the size has stayed this long: not for every size a resize goes through.
const STEADY: Duration = Duration::from_millis(1500);

/// When the jobs behind the screen are planned again (wall_covers): at once for another view, after KNOWN_PAUSE for PNGs
/// learnt since, and with the rest of the shelf for the disk once the size is STEADY.
#[derive(Default)]
struct Planner {
    view: Option<View>,
    known: usize,
    at: Option<Instant>,
    /// The size shown and since when.
    size: Option<((i32, i32), Instant)>,
    /// The rest of the shelf was planned for this view.
    rest: bool,
    /// What the last call left to do, and when it is due.
    next: Option<Instant>,
}

impl Planner {
    /// Whether to plan again now: None, or Some(with the rest of the shelf for the disk).
    fn due(&mut self, view: &View, known: usize, now: Instant) -> Option<bool> {
        if self.size.is_none_or(|(size, _)| size != view.3) {
            self.size = Some((view.3, now));
        }
        let steady_at = self.size.map_or(now, |(_, since)| since + STEADY);
        let steady = now >= steady_at;
        let learnt_at = self.at.map_or(now, |at| at + KNOWN_PAUSE);
        let plan = if self.view.as_ref() != Some(view) {
            true
        } else if known != self.known {
            now >= learnt_at
        } else {
            steady && !self.rest
        };
        if plan {
            self.view = Some(view.clone());
            (self.known, self.at, self.rest) = (known, Some(now), steady);
        }
        // a wake for what waits: the PNGs learnt meanwhile, the rest of the shelf once the size is steady
        let learnt = (known != self.known).then(|| self.at.map_or(now, |at| at + KNOWN_PAUSE));
        let rest = (!self.rest).then_some(steady_at);
        self.next = learnt.into_iter().chain(rest).min();
        plan.then_some(self.rest)
    }
}

impl Drop for Decoder {
    fn drop(&mut self) {
        let (queue, wake) = &*self.shared;
        if let Ok(mut queue) = queue.lock() {
            queue.stop = true;
        }
        wake.notify_all();
    }
}

impl Decoder {
    fn start(proxy: EventLoopProxy<UserEvent>, folder: Option<PathBuf>) -> Decoder {
        let shared = Arc::new((Mutex::new(Queue::default()), Condvar::new()));
        let generation = Arc::new(AtomicUsize::new(0));
        let (inbox, current) = (shared.clone(), generation.clone());
        std::thread::Builder::new().name("retro-recomp-covers".into()).spawn(move || {
            let limit = folder.as_deref().map_or(cover_cache::DEFAULT_MB, cover_cache::chosen_mb);
            let mut disk = folder.map(|folder| Disk::open(folder, cover_cache::limit(limit)));
            let mut remembered = disk.as_ref().map(Disk::paths).unwrap_or_default();
            let first = Decoded { key: String::new(), cover: None, ratio: None, generation: usize::MAX, path: String::new(),
                                  missing: false, remembered: Some(remembered.clone()) };
            if proxy.send_event(UserEvent::Cover(Box::new(first))).is_err() {
                return;
            }
            let mut dirty = false;
            // the pictures made for the disk alone this run, at the size shown last: not read again when the view is planned anew
            let mut made: HashSet<String> = HashSet::new();
            let mut made_size = (0, 0);
            loop {
                let (queue, wake) = &*inbox;
                // what to do next, taken under the lock; the disk is touched once it is let go
                let work = {
                    let Ok(mut queue) = queue.lock() else { return };
                    loop {
                        for (key, path) in std::mem::take(&mut queue.paths) {
                            dirty |= match path {
                                Some(path) => remembered.insert(key, path.clone()).as_ref() != Some(&path),
                                None => remembered.remove(&key).is_some(),
                            };
                        }
                        if queue.stop {
                            break Work::Stop;
                        }
                        if std::mem::take(&mut queue.clear) {
                            break Work::Clear;
                        }
                        if let Some(mb) = queue.limit.take() {
                            break Work::Limit(mb);
                        }
                        if let Some(job) = queue.urgent.pop_front().or_else(|| queue.later.pop_front()) {
                            break Work::Job(job);
                        }
                        if dirty {
                            break Work::Save;
                        }
                        let Ok(waited) = wake.wait(queue) else { return };
                        queue = waited;
                    }
                };
                let job = match work {
                    Work::Job(job) => job,
                    Work::Clear => {
                        if let Some(disk) = &mut disk {
                            disk.clear();
                        }
                        made.clear();
                        continue;
                    }
                    Work::Limit(mb) => {
                        if let Some(disk) = &mut disk {
                            disk.set_limit(cover_cache::limit(mb));
                        }
                        continue;
                    }
                    Work::Save | Work::Stop => {
                        // the paths are written once the jobs are done, and at the end
                        if let (true, Some(disk)) = (dirty, &disk) {
                            disk.save_paths(&remembered);
                        }
                        dirty = false;
                        if matches!(work, Work::Stop) {
                            return;
                        }
                        continue;
                    }
                };
                if job.bound != made_size {
                    made.clear();
                    made_size = job.bound;
                }
                if job.generation != current.load(Ordering::Relaxed) || !job.send && (disk.is_none() || made.contains(&job.path)) {
                    continue;
                }
                let (cover, ratio, missing) = scaled(&job, disk.as_mut());
                if cover.is_some() {
                    made.insert(job.path.clone());
                }
                if job.send {
                    let done = Decoded { key: job.key, cover, ratio, generation: job.generation, path: job.path, missing, remembered: None };
                    if proxy.send_event(UserEvent::Cover(Box::new(done))).is_err() {
                        return;
                    }
                }
            }
        }).ok();
        Decoder { shared, generation, planner: Planner::default() }
    }

    /// The jobs still waiting behind the screen, taken back (the view changed): their keys.
    fn withdraw(&self) -> Vec<String> {
        let Ok(mut queue) = self.shared.0.lock() else { return Vec::new() };
        queue.later.drain(..).filter(|job| job.send).map(|job| job.key).collect()
    }

    fn submit(&self, urgent: Vec<Job>, later: Vec<Job>) {
        if let Ok(mut queue) = self.shared.0.lock() {
            queue.urgent.extend(urgent);
            queue.later.extend(later);
        }
        self.shared.1.notify_one();
    }

    /// The box-art cache's size saved in Options: over the window's share of it, the least recently used covers go.
    pub(crate) fn limit(&self, mb: u64) {
        if let Ok(mut queue) = self.shared.0.lock() {
            queue.limit = Some(mb);
        }
        self.shared.1.notify_one();
    }

    /// « Clear » of the box-art cache: every scaled cover on disk goes (those on screen stay until made again).
    pub(crate) fn clear(&self) {
        if let Ok(mut queue) = self.shared.0.lock() {
            queue.clear = true;
        }
        self.shared.1.notify_one();
    }

    /// The PNG a game's cover is read from now (None: it has none), for the next opening.
    fn remember(&self, key: String, path: Option<String>) {
        if let Ok(mut queue) = self.shared.0.lock() {
            queue.paths.push((key, path));
        }
        self.shared.1.notify_one();
    }
}

/// A job's pictures: from the disk when they were made before, else read from the PNG, scaled, and kept on the disk; and
/// whether the PNG could not be read at all. A thumbnail of the services read here is marked as used, as their own reads mark
/// it (box_art_cache.py keeps the most recently used).
fn scaled(job: &Job, mut disk: Option<&mut Disk>) -> (Option<Cover>, Option<f32>, bool) {
    let Some(file) = std::fs::read(&job.path).ok() else { return (None, None, true) };
    let source = Path::new(&job.path);
    if source.parent().and_then(Path::file_name).is_some_and(|folder| folder == cover_cache::THUMBNAILS) {
        if let Ok(opened) = std::fs::File::options().write(true).open(source) {
            let _ = opened.set_modified(SystemTime::now());
        }
    }
    let name = cover_cache::name(cover_cache::digest(&file), job.bound, job.share);
    if let Some(kept) = disk.as_deref_mut().and_then(|disk| disk.read(&name)).and_then(|bytes| cover_cache::decode(&bytes, job.bound)) {
        return (Some(kept.0), Some(kept.1), false);
    }
    let Some(image) = crate::png::decode(&file).filter(|image| image.width > 0 && image.height > 0) else { return (None, None, false) };
    let size = (image.width as i32, image.height as i32);
    let grown = ((job.bound.0 as f32 * FOCUS_GROWTH).round() as i32, (job.bound.1 as f32 * FOCUS_GROWTH).round() as i32);
    let scale = |bound: (i32, i32)| -> Image {
        let (w, h) = fit(size, ((bound.0 as f32 * job.share) as i32, (bound.1 as f32 * job.share) as i32));
        crate::png::resize(&image, w as usize, h as usize)
    };
    let cover = Cover { normal: scale(job.bound), grown: scale(grown), bound: job.bound };
    let ratio = image.width as f32 / image.height as f32;
    if let Some(disk) = disk {
        disk.write(&name, &cover_cache::encode(&cover, ratio));
    }
    (Some(cover), Some(ratio), false)
}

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
    fn wall_request(&mut self, op: &str, fields: Json, pending: WPending) {
        self.request(op, fields, Pending::Wall(pending));
    }

    fn now(&self) -> Instant {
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
        self.wall_rebuild(true);
        if !self.ui.games.loaded {
            self.reload_games();
        } else {
            self.wall_games_refresh();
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

    fn toggle_tv(&mut self) {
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
        let systems = self.ui.wall.shown_machines(&self.ui.games.list).map_or(Json::Null, |machines| machines.into());
        self.games_request("games_refresh", obj([("every", Json::Num(20.0)), ("systems", systems)]), GPending::Plain);
    }

    fn select_shelf(&mut self, index: usize, keep_focus: bool, slide: bool) {
        let now = self.now();
        let ui = &mut self.ui;
        let wall = &mut ui.wall;
        if wall.shelves.is_empty() {
            wall.games.clear();
            wall.focus = 0;
            return;
        }
        let index = index % wall.shelves.len();
        let previous = if keep_focus { wall.focused(&ui.games.list).map(|game| game.key.clone()) } else { None };
        if slide && index != wall.shelf {
            let count = wall.shelves.len();
            let forward = (index + count - wall.shelf) % count;
            let distance = 110.0 * if wall.fullscreen { 1.15 } else { 1.0 } * self.scale;
            wall.strip.start(if forward <= count - forward { distance } else { -distance }, now);
        }
        wall.shelf = index;
        let id = wall.shelves[index].id.clone();
        let ready = wall.loaded && ui.games.loaded;
        // placed for the first time (an opening): its machine checked too, as on a switch (a first visit is scanned once)
        let first = ready && !wall.placed;
        wall.placed |= ready;
        let changed = ready && id != SEARCH && id != wall.memory.console;
        if changed {
            wall.memory.console = id.clone();
        }
        wall.selected.clear();
        wall.games = wall.sorted(&wall.shelves[index].games, &ui.games.list);
        wall.focus = previous.and_then(|key| wall.games.iter().position(|&at| ui.games.list[at].key == key)).unwrap_or(0);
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

    fn switch(&mut self, direction: i32) {
        let wall = &self.ui.wall;
        if wall.menu.is_none() && !wall.shelves.is_empty() && !wall.editing {
            let count = wall.shelves.len() as i32;
            let index = (wall.shelf as i32 + direction).rem_euclid(count) as usize;
            self.select_shelf(index, false, true);
        }
    }

    fn toggle_favorites(&mut self) {
        if self.ui.wall.editing {
            self.finish_editing();
        }
        let wall = &mut self.ui.wall;
        if wall.shelf_id() == FAVORITES {
            let back = wall.index_of(&wall.return_shelf.clone());
            self.select_shelf(back, false, true);
        } else {
            if wall.shelf_id() != SEARCH {
                wall.return_shelf = wall.shelf_id().to_string();
            }
            let index = wall.index_of(FAVORITES);
            self.select_shelf(index, false, true);
        }
    }

    fn open_search(&mut self) {
        let wall = &mut self.ui.wall;
        wall.menu = None;
        if !wall.search_open {
            if wall.shelf_id() != FAVORITES {
                wall.return_shelf = wall.shelf_id().to_string();
            }
            wall.search_open = true;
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

    fn finish_editing(&mut self) {
        self.ui.wall.editing = false;
        if self.ui.wall.query.trim().is_empty() {
            self.close_search();
        }
    }

    fn close_search(&mut self) {
        let wall = &mut self.ui.wall;
        wall.editing = false;
        wall.search_open = false;
        wall.query.clear();
        let back = wall.return_shelf.clone();
        self.build_shelves();
        let index = self.ui.wall.index_of(&back);
        self.select_shelf(index, false, false);
    }

    fn type_search(&mut self, key: &str) {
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
        let focused = wall.focused(&self.ui.games.list).map(|game| game.key.clone());
        wall.games = wall.sorted(&wall.games, &self.ui.games.list);
        if let Some(key) = focused {
            wall.focus = wall.games.iter().position(|&at| self.ui.games.list[at].key == key).unwrap_or(0);
        }
        self.wall_request("front_end_save", obj([("order", order.into())]), WPending::Pad);
        let focus = self.ui.wall.focus;
        self.wall_see(focus);
    }

    fn change_columns(&mut self, change: i32) {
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

    fn wall_go(&mut self, index: usize) {
        let count = self.ui.wall.games.len();
        if count == 0 {
            return;
        }
        let index = index.min(count - 1);
        if index != self.ui.wall.focus {
            self.ui.wall.focus = index;
            self.wall_see(index);
        }
    }

    /// Scroll so the tile shows, its growth and frame included.
    fn wall_see(&mut self, index: usize) {
        let wall = &mut self.ui.wall;
        let grid = wall.grid;
        if grid.columns == 0 {
            wall.see_after_layout = true;
            return;
        }
        let px = |value: f32| (value * if wall.fullscreen { crate::wall::SCALE_TV } else { 1.0 } * self.scale).round() as i32;
        let (_, y) = grid.origin(index);
        let top = y - (grid.cover_h as f32 * (FOCUS_GROWTH - 1.0)).round() as i32 - px(8.0);
        let bottom = top + grid.tile_h + px(8.0);
        if top < wall.scroll {
            wall.scroll = top.max(0);
        } else if bottom > wall.scroll + wall.view_h {
            wall.scroll = (bottom - wall.view_h).max(0);
        }
    }

    fn wall_step(&mut self, dx: i32, dy: i32) {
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
        let target = step(wall.focus, wall.games.len(), wall.grid.columns, dx, dy);
        self.wall_go(target);
    }

    fn wall_page(&mut self, direction: i32) {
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

    fn wall_end(&mut self, direction: i32) {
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
    fn wall_letter(&mut self, typed: &str) {
        let Some(c) = typed.chars().next().filter(|c| !c.is_whitespace() && !c.is_control()) else { return };
        let wall = &self.ui.wall;
        if wall.menu.is_some() || wall.games.is_empty() {
            return;
        }
        let c = c.to_lowercase().to_string();
        let count = wall.games.len();
        for offset in 1..=count {
            let index = (wall.focus + offset) % count;
            if self.ui.games.list[wall.games[index]].title.to_lowercase().starts_with(&c) {
                self.wall_go(index);
                break;
            }
        }
    }

    // --- the actions menu -------------------------------------------------------------------------------------------------

    fn open_menu(&mut self) {
        let wall = &self.ui.wall;
        if wall.games.is_empty() || wall.editing {
            return;
        }
        if wall.menu.is_some() {
            self.ui.wall.menu = None;
            return;
        }
        let chosen = wall.chosen(&self.ui.games.list);
        if chosen.len() == 1 {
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
        let list = &ui.games.list;
        let Some(game) = wall.focused(list) else { return };
        let chosen = wall.chosen(list);
        let idle = self.can_reconvert();
        let free = !ui.games.working && !ui.converting;
        let covered = chosen.iter().any(|key| matches!(wall.covers.paths.get(key), Some(Some(_))));
        let missing = wall.missing(list);
        let row = |label: String, enabled: bool, act: WAct| MenuRow { label, enabled, act, note: None };
        let noted = |label: String, enabled: bool, act: WAct, note: &str| MenuRow { label, enabled, act, note: Some(ui.tr(note)) };
        let tv = ui.tr(if wall.fullscreen { "front_end_tv_leave" } else { "front_end_tv" });
        let find_missing = noted(ui.strings.f("front_end_find_missing", &[("count", missing.len().into())]), !missing.is_empty(),
                                 WAct::FindMissing, "front_end_only_note");
        let apply_shelf = row(ui.tr("front_end_apply_shelf"), !wall.games.is_empty(), WAct::ApplyShelf);
        // By use: to play, the wall itself, this game, its covers; deletion and leaving are always the last (Arthur, 14 December 2026)
        let leave = vec![row(ui.tr("front_end_leave"), true, WAct::Leave), row(ui.tr("front_end_quit"), true, WAct::Quit)];
        let groups = if chosen.len() > 1 {
            let favourite = chosen.iter().all(|key| ui.games.game(key).is_some_and(|game| game.favorite));
            let count = [("count", chosen.len().into())];
            vec![
                vec![row(ui.tr(if favourite { "favorite_remove" } else { "favorite_add" }), true, WAct::Favorite(chosen.clone(), !favourite)),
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
        } else {
            let key = game.key.clone();
            let info = info.cloned().unwrap_or(Json::Null);
            // Two rows for two intents: host this game at once (greyed, with why, on a console that has no multiplayer), and the
            // Multiplayer page, where one joins, looks at the online games or hosts (this game waits there for who hosts)
            let offered = ui.systems.get(&game.system).is_some_and(|system| system.session);
            let host = if offered { ui.tr("mp_host_this") } else { format!("{} ({})", ui.tr("mp_host_this"), ui.tr("mp_not_offered")) };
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
    fn open_consoles_menu(&mut self) {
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
            label: format!("{}  ({})", entry_label(&self.ui, index), shelf.games.len()), enabled: true, act: WAct::Shelf(index), note: None,
        }).collect();
        let index = rows.iter().position(|row| row.act == WAct::Shelf(wall.shelf)).unwrap_or(0);
        let mut menu = WallMenu::new(heading, rows, index, true);
        menu.consoles = true;
        self.ui.wall.menu = Some(menu);
    }

    fn wall_accept(&mut self) {
        if let Some(menu) = &self.ui.wall.menu {
            let row = &menu.rows[menu.index];
            if row.enabled {
                let act = row.act.clone();
                self.ui.wall.menu = None;
                self.wall_act(act);
            }
            return;
        }
        self.wall_act(WAct::Play);
    }

    fn wall_back(&mut self) {
        let wall = &mut self.ui.wall;
        if wall.menu.is_some() {
            wall.menu = None;
        } else if !wall.selected.is_empty() {
            wall.selected.clear();
        } else if wall.search_open && (wall.editing || wall.shelf_id() == SEARCH) {
            self.close_search();
        } else {
            self.wall_act(WAct::Leave);
        }
    }

    pub(crate) fn wall_act(&mut self, act: WAct) {
        match act {
            WAct::Play => {
                let Some(game) = self.ui.wall.focused(&self.ui.games.list) else { return };
                let (key, played) = (game.key.clone(), played_key(game));
                if self.ui.games.playing.is_some() {
                    return;
                }
                let now = SystemTime::now().duration_since(UNIX_EPOCH).map_or(0.0, |since| since.as_secs_f64());
                self.ui.wall.memory.played.insert(played, now);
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
                let missing = self.ui.wall.missing(&self.ui.games.list);
                let shelf = self.ui.wall.shelf_id().to_string();
                self.find_covers(missing, Some(shelf), String::new());
            }
            WAct::Apply(keys) => self.wall_request("covers_apply", obj([("keys", keys.clone().into())]), WPending::Apply(keys)),
            WAct::ApplyShelf => {
                let keys: Vec<String> = self.ui.wall.games.iter().map(|&at| self.ui.games.list[at].key.clone()).collect();
                self.wall_act(WAct::Apply(keys));
            }
            WAct::ApplyGo(keys) => self.games_request("covers_apply", obj([("keys", keys.into()), ("go", true.into())]), GPending::Plain),
            WAct::Undo(key) => {
                self.ui.wall.cover_watch = vec![key.clone()];
                self.games_request("cover_undo", obj([("key", key.into())]), GPending::Plain);
            }
            WAct::Favorite(keys, value) => {
                for game in self.ui.games.list.iter_mut().filter(|game| keys.contains(&game.key)) {
                    game.favorite = value;
                }
                self.games_request("favorite", obj([("keys", keys.into()), ("value", value.into())]), GPending::Plain);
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
                    self.ui.games.looking_up = true;
                    self.ui.games.note = Some(self.ui.tr("rom_searching"));
                    let fields = obj([("keys", keys.into()), ("level", Json::Null), ("skip_missing", false.into())]);
                    self.games_request("reconvert", fields, GPending::Reconvert);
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

    /// A cover came back from the decoder.
    pub(crate) fn wall_decoded(&mut self, done: Decoded) {
        let Some(decoder) = &self.wall_decoder else { return };
        let wall = &mut self.ui.wall;
        if let Some(remembered) = done.remembered {
            for (key, path) in remembered {
                if !wall.covers.paths.contains_key(&key) {
                    wall.covers.guesses.insert(key, path);
                }
            }
            self.redraw();
            return;
        }
        if done.generation != decoder.generation.load(Ordering::Relaxed) {
            return;
        }
        wall.covers.decoding.remove(&done.key);
        // read from the last opening's PNG, and the services have since given another, or none: read again, or not at all
        if wall.covers.source(&done.key).as_deref() != Some(done.path.as_str()) && !done.key.starts_with(&icon_key("")) {
            return;
        }
        if let Some(ratio) = done.ratio {
            wall.covers.ratios.insert(done.key.clone(), ratio);
        }
        match done.cover {
            Some(cover) => wall.covers.loaded(done.key, cover, done.path),
            None => {
                if let Some(system) = done.key.strip_prefix(&icon_key("")) {
                    let cartridge = self.assets.join(CARTRIDGE).to_string_lossy().into_owned();
                    wall.covers.icons.insert(system.to_string(), Some(cartridge));
                } else if wall.covers.unreadable(&done.key, done.missing) {
                    wall.asked_view = None;
                }
            }
        }
        if wall.settle_aspect(&self.ui.games.list) {
            self.ui.wall.see_after_layout = true;
        }
        self.redraw();
    }

    /// What must move on its own: covers to ask for and decode, the ring of recompilations, the pad's gate, the slides.
    /// How often the front-end draws while something of it moves (the strip, a menu, the recompilations' ring).
    pub(crate) fn wall_period(&self) -> Option<u64> {
        let now = self.now();
        let wall = &self.ui.wall;
        (wall.open && wall.animated(now)).then(|| if wall.badge.0 > 0 && !wall.strip.moving(now) { 50 } else { 16 })
    }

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
        let target = pad_target(&self.ui);
        // as a click on another button does (app.rs, Action::Btn): the bar on its way to the front-end's tile gives it up
        if !matches!(target, PadTarget::Wall | PadTarget::Nothing) && matches!(button, "lb" | "rb" | "y" | "a" | "quit") {
            self.ui.band_motion.lead(None, Instant::now());
        }
        match (target, button) {
            (PadTarget::Wall, _) => self.wall_pad(button, dx, dy),
            (PadTarget::Nothing, _) => {}
            (PadTarget::Dialog, _) => self.pad_dialog(button, dx, dy),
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
        let key = match button {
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

    pub(crate) fn wall_tick(&mut self) -> Option<Instant> {
        if !self.ui.wall.open {
            return None;
        }
        let now = self.now();
        if let Some(l) = &self.layout.wall {
            let (grid, view_h) = (l.grid, l.wall.h);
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
            wall.view_h = view_h;
            let most = (grid.height(wall.games.len()) - view_h).max(0);
            wall.scroll = wall.scroll.clamp(0, most);
            if wall.see_after_layout {
                wall.see_after_layout = false;
                let focus = wall.focus;
                self.wall_see(focus);
            }
            self.wall_covers(bound);
        }
        // the facts of the chosen game's saved card
        if let Some(game) = self.ui.wall.focused(&self.ui.games.list) {
            let key = game.key.clone();
            if !self.ui.wall.facts.contains_key(&key) {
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
        self.ui.wall.badge.1.into_iter().chain(planned).min()
    }

    /// Ask the services for the shelf's covers (the ones on screen first) and decode the ones on screen.
    fn wall_covers(&mut self, bound: (i32, i32)) {
        let wall = &self.ui.wall;
        let list = &self.ui.games.list;
        let visible = wall.grid.visible(wall.scroll, wall.view_h, wall.games.len());
        let view = (wall.shelf_id().to_string(), visible.start, wall.games.len());
        let unknown = |key: &String| !wall.covers.paths.contains_key(key);
        // « All machines » and a family read the covers of the rows that show, as they come; another shelf reads them all behind those
        let every = wall.shelf_id() != ALL && !wall.shelf_id().starts_with(crate::wall::FAMILY);
        if wall.asked_view.as_ref() != Some(&view) {
            let mut keys: Vec<String> = visible.clone().filter_map(|index| list.get(wall.games[index])).map(|game| game.key.clone())
                .filter(|key| unknown(key)).collect();
            let shown: HashSet<String> = keys.iter().cloned().collect();
            keys.extend(wall.games.iter().filter(|_| every).filter_map(|&at| list.get(at)).map(|game| game.key.clone())
                .filter(|key| unknown(key) && !shown.contains(key)));
            self.ui.wall.asked_view = Some(view);
            if !keys.is_empty() {
                for key in &keys {
                    self.ui.wall.covers.asked.insert(key.clone());
                }
                self.request("wall_covers", obj([("keys", keys.into())]), Pending::Ignore);
            }
        }
        let (wall, list) = (&self.ui.wall, &self.ui.games.list);
        // the machines whose games on screen have no cover: their icons stand in
        let bare: HashSet<String> = visible.clone().filter_map(|index| list.get(wall.games[index]))
            .filter(|game| matches!(wall.covers.paths.get(&game.key), Some(None))).map(|game| game.system.clone()).collect();
        let unasked: Vec<String> = bare.iter().filter(|system| !wall.covers.icons.contains_key(*system)).cloned().collect();
        let icons: Vec<(String, String)> = bare.iter().filter_map(|system| wall.covers.icons.get(system).cloned().flatten().map(|path| (icon_key(system), path)))
            .filter(|(key, _)| !wall.covers.fresh(key, bound) && !wall.covers.decoding.contains(key)).collect();
        for system in unasked {
            self.ui.wall.covers.icons.insert(system.clone(), None);
            self.wall_request("wall_icon", obj([("system", system.clone().into())]), WPending::Icon(system));
        }
        // the decoder starts with the front-end: its first word is the PNGs of the last opening's covers
        if self.wall_decoder.is_none() {
            let folder = crate::cover_cache::folder(self.root.as_deref().map(crate::local::data_folder).as_deref());
            self.wall_decoder = Some(Decoder::start(self.proxy.clone(), folder));
        }
        // the covers on screen first; then, once the view changed, those near it kept in memory, and the rest of the shelf made
        // for the disk only (cover_cache.rs)
        let generation = self.wall_decoder.as_ref().map_or(0, |decoder| decoder.generation.load(Ordering::Relaxed));
        let known = self.ui.wall.covers.paths.len() + self.ui.wall.covers.guesses.len();
        let view: View = (self.ui.wall.shelf_id().to_string(), visible.start, visible.end, bound, generation);
        let due = self.wall_decoder.as_mut().and_then(|decoder| decoder.planner.due(&view, known, Instant::now()));
        let (replan, with_rest) = (due.is_some(), due == Some(true));
        if replan {
            if let Some(decoder) = &self.wall_decoder {
                for key in decoder.withdraw() {
                    self.ui.wall.covers.decoding.remove(&key);
                }
            }
        }
        let (wall, list) = (&self.ui.wall, &self.ui.games.list);
        let wanted = |at: usize| -> Option<(String, String)> {
            let game = list.get(*wall.games.get(at)?)?;
            if wall.covers.fresh(&game.key, bound) || wall.covers.decoding.contains(&game.key) {
                return None;
            }
            wall.covers.source(&game.key).map(|path| (game.key.clone(), path))
        };
        let jobs: Vec<(String, String)> = visible.clone().filter_map(wanted).collect();
        let (mut near, mut rest) = (Vec::new(), Vec::new());
        if replan {
            // a screen before, two after, as many as the memory keeps beside the screen's; the rest for the disk
            let screen = visible.len().max(1);
            let room = crate::wall::Covers::room(bound).saturating_sub(2 * screen);
            let after = visible.end..wall.games.len();
            let before = (0..visible.start).rev();
            let order: Vec<usize> = after.clone().take(2 * screen).chain(before.clone().take(screen))
                .chain(after.skip(2 * screen)).chain(before.skip(screen)).collect();
            let near_count = room.min(3 * screen);
            for (rank, at) in order.into_iter().enumerate() {
                if rank >= near_count && !with_rest {
                    break;
                }
                if let Some(job) = wanted(at) {
                    if rank < near_count { near.push(job) } else { rest.push(job) }
                }
            }
        }
        if jobs.is_empty() && icons.is_empty() && near.is_empty() && rest.is_empty() && !replan {
            return;
        }
        let Some(decoder) = &mut self.wall_decoder else { return };
        let generation = decoder.generation.load(Ordering::Relaxed);
        let job = |(key, path): (String, String), share: f32, send: bool| Job { key, path, bound, share, generation, send };
        let urgent: Vec<Job> = jobs.into_iter().map(|pair| job(pair, 1.0, true)).chain(icons.into_iter().map(|pair| job(pair, ICON_SHARE, true))).collect();
        let later: Vec<Job> = near.into_iter().map(|pair| job(pair, 1.0, true)).chain(rest.into_iter().map(|pair| job(pair, 1.0, false))).collect();
        for job in urgent.iter().chain(&later).filter(|job| job.send) {
            self.ui.wall.covers.decoding.insert(job.key.clone());
        }
        decoder.submit(urgent, later);
    }

    // --- the services' answers and events -------------------------------------------------------------------------------

    pub(crate) fn wall_answer(&mut self, pending: WPending, answer: &Json, error: Option<String>) {
        match pending {
            // without an icon (an unknown machine, nothing cached while offline), Retro-Recomp's cartridge
            WPending::Icon(system) => {
                let icon = answer.get("path").opt_str().map(str::to_string);
                let path = icon.unwrap_or_else(|| self.assets.join(CARTRIDGE).to_string_lossy().into_owned());
                self.ui.wall.covers.icons.insert(system, Some(path));
                self.redraw();
            }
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
                if error.is_none() && self.ui.wall.open && self.ui.wall.focused(&self.ui.games.list).is_some_and(|game| game.key == key) {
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

    // --- keys, pointer, wheel, gamepad ------------------------------------------------------------------------------------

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
                if wall.menu.is_none() {
                    wall.selected = wall.games.iter().map(|&at| self.ui.games.list[at].key.clone()).collect();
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
        if self.ui.wall.editing && !right {
            if let WHit::Key(row, column) = hit {
                self.ui.wall.kb = (row, column);
                self.type_search(KEYBOARD[row][column]);
                return;
            }
            if !matches!(hit, WHit::Tool(_)) {
                self.finish_editing();
                if self.ui.wall.shelf_id() != SEARCH {
                    return;
                }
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
                Tool::Search => {
                    if self.ui.wall.editing {
                        self.finish_editing();
                    } else {
                        self.open_search();
                    }
                }
                Tool::Fewer => self.change_columns(-1),
                Tool::More => self.change_columns(1),
                Tool::Scan => {
                    if !self.ui.games.working {
                        self.ui.games.working = true;
                        self.ui.games.note = Some(self.ui.tr("scanning_games"));
                        // the machine shown only; every machine on « All machines » (Arthur, 17 Dec 2026)
                        let systems = self.ui.wall.shown_machines(&self.ui.games.list).map_or(Json::Null, |machines| machines.into());
                        self.games_request("games_scan", obj([("folder", Json::Null), ("systems", systems)]), GPending::Started);
                    }
                }
                Tool::Count | Tool::Badge | Tool::Status => {}
            },
            WHit::Tab(index) => {
                // the console shown, or a right click on any of them, opens the list of them all (Arthur, 14 Dec 2026)
                if right || index == self.ui.wall.shelf {
                    self.open_consoles_menu();
                } else {
                    self.select_shelf(index, false, true);
                }
            }
            WHit::Tile(index) => {
                let key = self.ui.games.list[self.ui.wall.games[index]].key.clone();
                if right {
                    if !self.ui.wall.selected.contains(&key) {
                        self.ui.wall.selected.clear();
                        self.ui.wall.anchor = index;
                    }
                    self.wall_go(index);
                    self.open_menu();
                    return;
                }
                let double = self.ui.wall.last_click.is_some_and(|(at, when)| at == index && when.elapsed() < Duration::from_millis(450));
                self.ui.wall.last_click = Some((index, now));
                let wall = &mut self.ui.wall;
                if control || shift {
                    if wall.selected.is_empty() && !shift {
                        if let Some(&at) = wall.games.get(wall.focus) {
                            wall.selected.insert(self.ui.games.list[at].key.clone());
                        }
                    }
                    if shift {
                        let (low, high) = (wall.anchor.min(index), wall.anchor.max(index));
                        for &at in &wall.games[low..=high.min(wall.games.len() - 1)] {
                            wall.selected.insert(self.ui.games.list[at].key.clone());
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
                self.wall_go(index);
                if double && !control && !shift {
                    self.wall_act(WAct::Play);
                }
            }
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
            "back" if !menu => self.open_search(),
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
    /// A dialog of the window over the converter (the quit card, a question): the pad answers it, nothing behind it acts.
    Dialog,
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
/// Options). Nothing is ever launched from behind one of them. « Games to explore » is a filter of the same list: the pad plays
/// from it as Enter does.
pub(crate) fn pad_target(ui: &Ui) -> PadTarget {
    if ui.wall.open {
        return PadTarget::Wall;
    }
    let typing = ui.games.editing.is_some() || ui.mp.editing.is_some() || ui.options.editing.is_some();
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

/// What a question shown says (a dialog of the window, a menu of the front-end), to know when a new one opens.
pub(crate) fn question_shown(ui: &Ui) -> Option<String> {
    match (&ui.overlay, &ui.wall.menu) {
        (Some(Overlay::Dialog(dialog)), _) => Some(format!("{}\n{}", dialog.title, dialog.message)),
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
mod tests {
    use super::{pad_acts, pad_part_after, pad_target, question_shown, wall_bounded, PadTarget, Part, Planner, View, KNOWN_PAUSE, STEADY};
    use crate::app::Ui;
    use std::time::{Duration, Instant};

    #[test]
    fn a_large_shelf_is_planned_a_few_times_not_once_an_answer() {
        // 2,400 games answered one every 2 ms, a tick each: the shelf is gone over a few times, not 2,400
        let (mut planner, start) = (Planner::default(), Instant::now());
        let view: View = ("all".into(), 0, 24, (150, 208), 0);
        let (mut plans, mut with_rest) = (0, 0);
        let mut last = start;
        for known in 0..=2400 {
            last = start + Duration::from_millis(2 * known as u64);
            if let Some(rest) = planner.due(&view, known, last) {
                plans += 1;
                with_rest += rest as usize;
            }
        }
        assert!(plans <= 4800 / KNOWN_PAUSE.as_millis() as usize + 2, "{plans} plans for 2,400 answers");
        assert_eq!(plans - with_rest, 3, "the rest of the shelf once the size had stayed {STEADY:?} (the plans at 0, 0.5 and 1 s go without)");
        // the last answers are planned when their pause is over (the window wakes then), and nothing waits after that
        let wake = planner.next.expect("the answers after the last plan wait");
        assert!(wake > last && wake <= last + KNOWN_PAUSE);
        assert_eq!(planner.due(&view, 2400, wake), Some(true));
        assert_eq!(planner.next, None);
        assert_eq!(planner.due(&view, 2400, wake + Duration::from_secs(5)), None, "nothing new: never again");
    }

    #[test]
    fn a_resize_writes_the_shelf_to_disk_for_the_size_it_stops_at_only() {
        let (mut planner, start) = (Planner::default(), Instant::now());
        // a drag through 30 sizes: each planned at once for the covers near the screen, none for the disk
        for step in 0..30 {
            let view: View = ("all".into(), 0, 24, (120 + step, 166 + step), step as usize);
            assert_eq!(planner.due(&view, 2400, start + Duration::from_millis(16 * step as u64)), Some(false));
        }
        let view: View = ("all".into(), 0, 24, (149, 195), 29);
        let stopped = start + Duration::from_millis(16 * 29);
        assert_eq!(planner.due(&view, 2400, stopped + STEADY / 2), None);
        assert_eq!(planner.next, Some(stopped + STEADY), "woken when the size is steady");
        assert_eq!(planner.due(&view, 2400, stopped + STEADY), Some(true), "then the rest of the shelf, once");
        assert_eq!(planner.due(&view, 2400, stopped + STEADY * 2), None);
    }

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
