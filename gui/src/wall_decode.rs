//! The covers' decoder (split from wall_app.rs): one thread reads the covers' PNG files and scales them, or reads them scaled from
//! the disk (cover_cache.rs); the planner of the jobs behind the screen; what the window does with a decoded cover and what it asks
//! the services and the decoder to show the covers of a shelf.

use crate::app::{App, Pending, UserEvent};
use crate::wall_app::WPending;
use crate::gfx::Image;
use crate::json::obj;
use crate::wall::{fit, icon_key, Cover, ALL, FOCUS_GROWTH};
use crate::cover_cache::{self, Disk};
use std::collections::{HashMap, HashSet, VecDeque};
use std::path::{Path, PathBuf};
use std::sync::atomic::{AtomicUsize, Ordering};
use std::sync::{Arc, Condvar, Mutex};
use std::time::{Duration, Instant, SystemTime};
use winit::event_loop::EventLoopProxy;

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
    pub(crate) generation: Arc<AtomicUsize>,
    pub(crate) planner: Planner,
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
pub(crate) struct Planner {
    view: Option<View>,
    known: usize,
    at: Option<Instant>,
    /// The size shown and since when.
    size: Option<((i32, i32), Instant)>,
    /// The rest of the shelf was planned for this view.
    rest: bool,
    /// What the last call left to do, and when it is due.
    pub(crate) next: Option<Instant>,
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
    pub(crate) fn remember(&self, key: String, path: Option<String>) {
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

impl App {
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
                    wall.covers.icons.insert(system.to_string(), (!system.starts_with("other:")).then_some(cartridge));
                } else if wall.covers.unreadable(&done.key, done.missing) {
                    wall.asked_view = None;
                }
            }
        }
        if wall.settle_aspect() {
            self.ui.wall.see_after_layout = true;
        }
        self.redraw();
    }

    /// Ask the services for the shelf's covers (the ones on screen first) and decode the ones on screen.
    pub(crate) fn wall_covers(&mut self, bound: (i32, i32)) {
        let wall = &self.ui.wall;
        let list = &self.ui.wall.list;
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
        let (wall, list) = (&self.ui.wall, &self.ui.wall.list);
        // the machines whose games on screen have no cover: their icons stand in
        let bare: HashSet<String> = visible.clone().filter_map(|index| list.get(wall.games[index]))
            .filter(|game| matches!(wall.covers.paths.get(&game.key), Some(None))).map(|game| crate::wall::stand_in_of(game).to_string()).collect();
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
        let (wall, list) = (&self.ui.wall, &self.ui.wall.list);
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
}

#[cfg(test)]
mod tests {
    use super::{Planner, View, KNOWN_PAUSE, STEADY};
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
}
