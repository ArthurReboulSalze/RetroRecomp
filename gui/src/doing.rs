//! What the program is busy with that neither the queue's figures nor the strip's line (strip.rs) says: long jobs that showed in the log alone,
//! or nowhere (30 December 2026). It draws nothing and knows no place: `Ui::doing`, asked at each frame, by the style that shows
//! it. Each state is read where it is known (a request sent and not answered yet, the scan's figures, the converter's own events): nothing here
//! has a clock of its own that could outlive the job.

use crate::app::{Pending, Ui};
use crate::bundle_app::BPending;
use crate::copies::Waiting;
use crate::extras_app::XPending;
use crate::firmware_app::Start;
use crate::games_app::GPending;
use crate::i18n::Arg;
use crate::json::Json;
use crate::strip;
use std::time::{Duration, Instant};

/// A job that ends sooner is never shown: a word that comes and goes at each press is noise. What follows it without a break is the same press.
const SHORT: Duration = Duration::from_millis(333);

/// The steps of a preparation that the strip's line says (Ui::base_progress).
const OF_THE_STRIP: [&str; 8] = ["base_plan", "base_delta", "base_full", "base_follow", "base_check", "base_install", "fetch", "fetch_more"];

#[derive(Clone, Debug, PartialEq)]
pub struct Doing {
    pub words: String,
    /// How far it is, 0 to 1; None: not known.
    pub share: Option<f32>,
    /// It works now: its sign turns (`Ui::spin`), also with a share, which one long file holds still. False: held by a pause.
    pub turns: bool,
}

/// What the window keeps to say it, beside the states other parts have already.
#[derive(Default)]
pub struct Jobs {
    /// « Wait for the running games » was the answer to Stop.
    pub stop_waits: bool,
    /// A ROM lookup waits for the player's folder: nothing works.
    pub asks_folder: bool,
    /// The list was cleared while its scan ran: what that scan still reads is for nothing.
    pub scan_dropped: bool,
    /// The number of the last line that ended: its last `counts` can come after its `line_done`.
    pub line_over: f64,
    /// Games or bundles being deleted: how many are done, of how many (0, 0: the converter has not begun).
    deleting: Option<(f64, f64)>,
    /// A machine's folder of ROMs is walked before its scan starts (ROM folders › Add).
    adding: bool,
    /// Box art written into games: asked, then how far the converter says it is.
    covers_asked: bool,
    covers: Option<(f64, f64)>,
    /// The preparation's step (`prep`), with its figures.
    prep: Option<(String, Vec<(String, Arg)>)>,
    /// Since when something goes on without a break, and whether it was shown at the last look (`Ui::doing_tick`).
    since: Option<Instant>,
    shown: bool,
}

fn part(done: f64, total: f64) -> Option<f32> {
    (total > 0.0).then(|| (done / total).clamp(0.0, 1.0) as f32)
}

impl Jobs {
    /// A request leaves: those that are a long job from then to their answer. One door (App::request), whatever part of the window asked.
    pub(crate) fn asked(&mut self, op: &str, fields: &Json) {
        match op {
            "delete" | "bundle_delete" => self.deleting = Some((0.0, 0.0)),
            "covers_apply" if fields.get("go").bool() => self.covers_asked = true,
            "rom_library_add" => self.adding = true,
            _ => {}
        }
    }

    /// Its answer, a failure too.
    pub(crate) fn answered(&mut self, pending: &Pending) {
        match pending {
            Pending::Games(GPending::Delete | GPending::Bundle(BPending::Delete)) => self.deleting = None,
            Pending::Games(GPending::CoversWritten) => self.covers_asked = false,
            Pending::Extra(XPending::RomsAdd(_)) => self.adding = false,
            _ => {}
        }
    }

    /// The converter's figures of a deletion or of a run of covers; false for any other event.
    pub(crate) fn told(&mut self, name: &str, event: &Json) -> bool {
        let figures = (event.get("done").num(), event.get("total").num());
        match name {
            "deleting" => self.deleting = self.deleting.map(|_| figures),
            "covers_writing" => self.covers = (figures.0 < figures.1).then_some(figures),
            _ => return false,
        }
        true
    }

    /// `prep`: the step that runs, or none any more.
    pub(crate) fn preparing(&mut self, event: &Json) {
        let stage = event.get("stage").str();
        self.prep = (!matches!(stage, "" | "base_done")).then(|| (stage.to_string(), crate::app::json_args(event.get("figures"))));
    }

    /// A line ended, whatever ended it.
    pub(crate) fn line_done(&mut self, line: &Json) {
        self.line_over = line.opt_num().unwrap_or(self.line_over);
        (self.stop_waits, self.prep) = (false, None);
    }
}

impl Ui {
    /// What goes on now, in the player's language; None: nothing that is not said elsewhere. For every style.
    pub fn doing(&self) -> Option<Doing> {
        self.doing_at(Instant::now())
    }

    fn doing_at(&self, now: Instant) -> Option<Doing> {
        // a Stop is the answer to a press on something already on the screen: never a second of doubt
        let long = self.jobs.since.is_some_and(|since| now.saturating_duration_since(since) >= SHORT);
        self.going_on().filter(|_| long || self.converting && self.stopping)
    }

    /// Whatever its age, the last thing pressed first.
    fn going_on(&self) -> Option<Doing> {
        if self.failure.is_some() {
            return None;                    // the converter is gone, with what it was doing
        }
        let turning = |words: String, share: Option<f32>| Some(Doing { words, share, turns: true });
        let jobs = &self.jobs;
        if self.converting && self.stopping {
            return turning(self.tr(if jobs.stop_waits { "stopping_wait_word" } else { "stopping_word" }), None);
        }
        // a press of Convert or Reconvert: the converter looks at the tools, the BIOS, the player's copies, the ROMs. A card on the screen waits for
        // the player: nothing works then
        let bios = self.extras.bios.looks();
        let copies = self.extras.copies.looks();
        if self.extras.tools_checking || matches!(bios, Some(Start::Line(Waiting::Queue { .. }) | Start::Room { .. })) || matches!(copies, Some(Waiting::Queue { .. })) {
            return turning(self.tr("tools_preparing"), None);
        }
        if bios.is_some() || copies.is_some() || self.games.looking_up && !jobs.asks_folder {
            return turning(self.tr("rom_searching"), None);
        }
        if let Some((done, total)) = jobs.deleting {
            return turning(self.tr("deleting_word"), part(done, total));
        }
        if let Some((found, done, total)) = self.scanning.filter(|_| !self.scan.silent()).or(jobs.adding.then_some((0, 0, 0))) {
            return match total {
                _ if self.scanning.is_some() && jobs.scan_dropped => turning(self.tr("stopping_word"), None),
                0 => turning(self.strings.f("import_scanning", &[("count", found.into())]), None),
                _ => turning(self.strings.f("import_reading", &[("done", done.into()), ("total", total.into())]), part(done as f64, total as f64)),
            };
        }
        if jobs.covers_asked || jobs.covers.is_some() {
            return turning(self.tr("cover_ask_applying"), jobs.covers.and_then(|(done, total)| part(done, total)));
        }
        // a scan of the games made, from another page than the ones that show it whole (scan.rs)
        if let Some(scan) = self.games.scan.as_ref().filter(|scan| scan.on && !self.games.open && !self.wall.open) {
            return turning(self.scan_words(scan).title, scan.share());
        }
        if let Some((words, share)) = self.prepared() {
            return Some(Doing { words, share, turns: !self.held });
        }
        // a line that has begun no game yet: its settings, its BIOS, its journal; what it downloads is the strip's
        let first = self.converting && !self.paused && (self.counts.0, self.counts.1) == (0, 0);
        let on_the_strip = self.strip.items.iter().any(|item| matches!(item.tag, strip::BASE | strip::PATHS | "sources" | "file"));
        if first && !on_the_strip { turning(self.tr("tools_preparing"), None) } else { None }
    }

    /// The step of a preparation, when the converter names it and the strip does not.
    fn prepared(&self) -> Option<(String, Option<f32>)> {
        let (stage, figures) = self.jobs.prep.as_ref()?;
        if stage == "base_ask" {            // a look alone: the strip shows it only once something is downloaded
            return (!self.strip.has(strip::BASE) && !self.extras.base_cancelled).then(|| (self.tr("base_progress_check"), None));
        }
        let key = format!("prep_{stage}");
        if OF_THE_STRIP.contains(&stage.as_str()) || !self.strings.has(&key) {
            return None;
        }
        let values: Vec<(&str, Arg)> = figures.iter().map(|(name, value)| (name.as_str(), value.clone())).collect();
        let number = |wanted: &str| figures.iter().find_map(|(name, value)| match value {
            Arg::N(number) if name == wanted => Some(*number),
            _ => None,
        });
        Some((self.strings.f(&key, &values), number("done").zip(number("total")).and_then(|(done, total)| part(done, total))))
    }

    /// « Moderne » shows it, and its sign turns: the window draws again by itself.
    pub(crate) fn doing_turns(&self) -> bool {
        self.modern() && self.doing().is_some_and(|doing| doing.turns)
    }

    /// At every turn of the event loop (App::next_wake): whether it has just come or gone, and when a job that began is old enough to be shown.
    pub(crate) fn doing_tick(&mut self, now: Instant) -> (bool, Option<Instant>) {
        self.jobs.since = self.going_on().map(|_| self.jobs.since.unwrap_or(now));
        let shown = self.doing_at(now).is_some();
        let changed = std::mem::replace(&mut self.jobs.shown, shown) != shown;
        (changed, self.jobs.since.filter(|_| !shown).map(|since| since + SHORT))
    }

    /// For the pictures and the tests of what draws it: what goes on now has lasted long enough.
    #[cfg(test)]
    pub(crate) fn doing_settled(&mut self) {
        let now = Instant::now();
        self.jobs.since = Some(now.checked_sub(SHORT).unwrap_or(now));
    }
}

#[cfg(test)]
#[path = "doing_tests.rs"]
mod tests;
