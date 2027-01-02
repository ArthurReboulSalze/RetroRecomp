//! A scan of Compiled Games the player asked: which machines it looks at, what it reads now, how far it is, what it found, its Stop, and the sentence it
//! leaves (Arthur, 2 January 2027: « on a aucune info quand ça scanne »). The figures are the converter's own (`games_progress`, `games_done`:
//! compiled_games.Scan): a total is shown once the folders are counted, never before. The list shows a panel at its foot, drawn here in both
//! styles; the front-end says the same on its line of what goes on (wall_draw/work.rs). A quiet refresh shows nothing.

use crate::app::Ui;
use crate::gfx::Rect;
use crate::i18n::Strings;
use crate::json::Json;
use crate::paint::{Look, Paint, Scale, State};
use crate::text::{Style, Text};
use crate::view::{Btn, Target};
use std::time::{Duration, Instant};

/// A scan that ends sooner is not shown running: a panel that comes and goes says nothing.
const SHORT: Duration = Duration::from_millis(350);

/// The files not recognised said in the panel; the log names them all.
const NAMED: usize = 3;
/// Why a file was not recognised (compiled_games.Scan): each has its words, `scan_why_<reason>`.
pub const REASONS: [&str; 5] = ["no_identity", "no_system", "not_ours", "later", "unreadable"];

/// What a press on the panel does.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Hit {
    Stop,
    /// After one machine's scan: every machine.
    All,
    Close,
}

/// What a scan looks at.
#[derive(Clone, Debug, Default, PartialEq)]
pub enum What {
    #[default]
    All,
    Machines(Vec<String>),
    /// A folder the player just added.
    Folder(String),
}

#[derive(Clone, Debug, Default)]
pub struct Scan {
    pub what: What,
    /// It runs; false: `end` says how it went.
    pub on: bool,
    pub stopping: bool,
    /// The folders found so far while they are counted; None once they are.
    pub counting: Option<usize>,
    /// The folder or the file read now.
    pub place: String,
    /// The machine whose folder that is, where a folder is one machine's.
    pub machine: String,
    /// That folder was last read by an earlier version: read again this once.
    pub again: bool,
    pub folders: (usize, usize),
    /// Files looked at, of how many.
    pub files: (f64, f64),
    pub games: usize,
    pub new: usize,
    /// Since when: one that ends at once shows its sentence alone (None: shown at once).
    pub since: Option<Instant>,
    pub end: Option<End>,
}

#[derive(Clone, Debug, Default)]
pub struct End {
    pub added: usize,
    pub same: usize,
    pub updated: usize,
    pub moved: usize,
    /// Listed, on a drive that is away.
    pub missing: usize,
    /// The folders that could not be read.
    pub away: Vec<String>,
    pub removed: usize,
    pub stopped: bool,
    pub failed: bool,
    /// How many files were not recognised, and the first of them: (the file's name, why).
    pub unrecognised: usize,
    pub unknown: Vec<(String, String)>,
}

impl Scan {
    pub fn begun(what: What) -> Scan {
        Scan { what, on: true, counting: Some(0), since: Some(Instant::now()), ..Scan::default() }
    }

    pub fn told(&mut self, event: &Json) {
        let count = |key: &str| event.get(key).num().max(0.0) as usize;
        self.counting = event.get("counting").bool().then(|| count("folders"));
        self.again = event.get("again").bool();
        (self.place, self.machine) = (event.get("place").str().into(), event.get("machine").str().into());
        (self.folders, self.files) = ((count("folder"), count("folders")), (event.get("done").num(), event.get("total").num()));
        (self.games, self.new) = (count("count"), count("new"));
    }

    pub fn ended(&mut self, event: &Json) {
        let said = event.get("summary");
        let count = |key: &str| said.get(key).num().max(0.0) as usize;
        (self.on, self.stopping) = (false, false);
        self.end = Some(End {
            added: count("added"), same: count("same"), updated: count("updated"), moved: count("moved"), missing: count("missing"), unrecognised: count("unrecognised").max(said.get("unknown").arr().len()),
            away: said.get("away").arr().iter().map(|place| place.str().into()).collect(), removed: count("removed"), stopped: said.get("stopped").bool(),
            failed: event.get("error").opt_str().is_some(),
            unknown: said.get("unknown").arr().iter().map(|file| (file.get("name").str().into(), file.get("why").str().into())).collect(),
        });
    }

    pub fn shown(&self) -> bool {
        self.end.is_some() || self.since.is_none_or(|since| since.elapsed() >= SHORT)
    }

    /// How far it is, 0 to 1; None while the folders are counted.
    pub fn share(&self) -> Option<f32> {
        (self.counting.is_none() && self.files.1 > 0.0).then(|| (self.files.0 / self.files.1).clamp(0.0, 1.0) as f32)
    }
}

/// A file, and why it is no game of the list where this version knows the reason.
fn why_said(words: &Strings, name: &str, why: &str) -> String {
    if REASONS.contains(&why) { format!("{name} ({})", words.t(&format!("scan_why_{why}"))) } else { name.to_string() }
}

/// The words of a scan: a headline, what stands at its right, then a quiet line and its right.
#[derive(Debug, Default, PartialEq)]
pub struct Words {
    pub title: String,
    pub figures: String,
    pub place: String,
    pub found: String,
}

impl Ui {
    /// The machine picked beside the list: what « Scan » looks at; None on « All systems ».
    pub fn scan_machine(&self) -> Option<&crate::model::System> {
        self.games.console.checked_sub(1).and_then(|at| self.system_order.get(at)).and_then(|id| self.systems.get(id))
    }

    /// The name of the scan button: « Scan PlayStation », or « Scan games ».
    pub fn scan_name(&self) -> String {
        self.scan_machine().map_or_else(|| self.tr("scan_games"), |system| self.strings.f("scan_system", &[("system", system.label.clone().into())]))
    }

    /// What a scan looks at, as it is called in a sentence.
    fn scan_of(&self, what: &What, words: &Strings) -> String {
        let name = |id: &String| self.systems.get(id).map_or(id.clone(), |system| system.label.clone());
        match what {
            What::All => words.t("all_consoles"),
            What::Machines(ids) => ids.iter().map(name).collect::<Vec<_>>().join(", "),
            What::Folder(folder) => folder.trim_end_matches(['/', '\\']).rsplit(['/', '\\']).next().unwrap_or(folder).to_string(),
        }
    }

    pub fn scan_words(&self, scan: &Scan) -> Words {
        self.scan_said(scan, &self.strings)
    }

    /// « Scanning PlayStation », as the log says it.
    pub fn scan_log_title(&self, what: &What) -> String {
        self.scan_said(&Scan { what: what.clone(), ..Scan::default() }, self.log_words()).title
    }

    /// What stands beside the scan button: Stop while it runs, every machine while one is picked.
    pub fn beside_scan(&self) -> Option<Btn> {
        if self.games.scan.as_ref().is_some_and(|scan| scan.on) { Some(Btn::ScanStop) } else { self.scan_machine().map(|_| Btn::ScanAll) }
    }

    /// How far the scan is, in the button: « 63 % », « … » before it is known; None when none runs.
    pub fn scan_share_words(&self) -> Option<String> {
        let scan = self.games.scan.as_ref().filter(|scan| scan.on)?;
        Some(scan.share().map_or("…".into(), |share| format!("{} %", (share * 100.0) as i32)))
    }

    /// The same with its word: « Scanning… 63 % ».
    pub fn scan_state(&self) -> String {
        let share = self.scan_share_words().filter(|share| share != "…").unwrap_or_default();
        format!("{} {share}", self.tr("scan_word")).trim_end().to_string()
    }

    fn scan_said(&self, scan: &Scan, words: &Strings) -> Words {
        let of = self.scan_of(&scan.what, words);
        let Some(end) = &scan.end else {
            let found = [scan.counting.is_none().then(|| words.f("games_count", &[("count", scan.games.into())])), (scan.new > 0).then(|| words.f("scan_new", &[("count", scan.new.into())]))];
            let figures = match (scan.counting, scan.share()) {
                _ if scan.stopping => words.t("stopping_word"),
                (Some(count), _) => words.f("scan_counting", &[("count", count.into())]),
                (None, share) => [Some(words.f("scan_folders", &[("done", scan.folders.0.into()), ("total", scan.folders.1.into())])),
                                  share.map(|share| format!("{} %", (share * 100.0) as i32))].into_iter().flatten().collect::<Vec<_>>().join(" · "),
            };
            // a scan of everything says which machine it is at
            let now = self.systems.get(&scan.machine).filter(|_| !matches!(&scan.what, What::Machines(ids) if ids.len() == 1)).map(|system| format!(" · {}", system.label));
            let title = if scan.what == What::All { words.t("scan_running_all") } else { words.f("scan_running", &[("system", of.into())]) };
            return Words { title: format!("{title}{}", now.unwrap_or_default()), figures, place: if scan.again { format!("{} · {}", words.t("scan_again"), scan.place) } else { scan.place.clone() },
                           found: found.into_iter().flatten().collect::<Vec<_>>().join(" · ") };
        };
        if end.failed {
            return Words { title: words.t("scan_failed"), ..Words::default() };
        }
        let mut title = words.f("scan_done", &[("system", of.into()), ("count", end.added.into()), ("same", end.same.into()), ("removed", end.removed.into())]);
        for (many, key) in [(end.moved, "scan_moved"), (end.updated, "scan_updated"), (end.missing, "scan_missing")] {
            if many > 0 {
                title = format!("{title}, {}", words.f(key, &[("count", many.into())]));
            }
        }
        if end.stopped {
            title = format!("{title} · {}", words.t("scan_stopped"));
        }
        let named = end.unknown.iter().take(NAMED).map(|(name, why)| why_said(words, name, why)).collect::<Vec<_>>().join(", ");
        let more = if end.unrecognised > NAMED { format!(", +{}", end.unrecognised - NAMED) } else { String::new() };
        let place = if named.is_empty() { String::new() } else { format!("{}{more}", words.f("scan_unknown", &[("names", named.into())])) };
        // a folder out of reach comes first: the figures beside it say little
        let place = match end.away.first() {
            Some(first) => {
                let more = if end.away.len() > 1 { format!(", +{}", end.away.len() - 1) } else { String::new() };
                let away = words.f("scan_away", &[("folder", format!("{first}{more}").into())]);
                if matches!(scan.what, What::Folder(_)) && end.added + end.same + end.missing == 0 {
                    return Words { title: away, ..Words::default() };
                }
                if place.is_empty() { away } else { format!("{away}  ·  {place}") }
            }
            None => place,
        };
        Words { title, place, ..Words::default() }
    }
}

/// The panel at the foot of the list.
#[derive(Clone, Debug, Default)]
pub struct Panel {
    pub rect: Rect,
    /// The room of the words, left of the buttons.
    words: Rect,
    bar: Option<Rect>,
    /// The quiet lines under the headline, wrapped.
    lines: Vec<String>,
    pub buttons: Vec<(Hit, Rect)>,
}

fn styles(s: Scale, modern: bool) -> (Style, Style) {
    let small = crate::paint::small_style(s, modern);
    (Style { bold: true, ..crate::paint::body_style(s, modern) }, small)
}

/// The panel at the foot of `area`; None: no scan to tell of.
pub fn layout(ui: &Ui, text: &mut Text, s: Scale, area: Rect) -> Option<Panel> {
    let scan = ui.games.scan.as_ref().filter(|scan| scan.shown())?;
    let (strong, small) = styles(s, ui.modern());
    let (pad, gap) = (s.px(12.0), s.px(8.0));
    let (high, button_h) = ((text.line_height(strong), text.line_height(small)), s.px(if ui.modern() { 30.0 } else { 26.0 }));
    let said = ui.scan_words(scan);
    let mut right = area.right() - pad;
    let mut buttons = Vec::new();
    let mut push = |hit: Hit, w: i32, right: &mut i32| {
        buttons.push((hit, Rect::new(*right - w, 0, w, button_h)));
        *right -= w + gap;
    };
    if scan.on {
        push(Hit::Stop, text.width(&ui.tr("stop"), small) + s.px(28.0), &mut right);
    } else {
        push(Hit::Close, button_h, &mut right);
        let w = text.width(&ui.tr("scan_all"), small) + s.px(24.0);
        // in a window held upright the sentence keeps the room
        if matches!(scan.what, What::Machines(_)) && right - area.x - pad - w > s.px(420.0) {
            push(Hit::All, w, &mut right);
        }
    }
    let room = right - s.px(6.0) - area.x - pad;
    let lines = if scan.on || said.place.is_empty() { Vec::new() } else {
        let mut lines = text.wrap(&said.place, room, small);
        if lines.len() > 2 {
            lines.truncate(2);
            let last = lines.pop().unwrap_or_default();
            lines.push(text.elide(&format!("{last} …"), room, small));
        }
        lines
    };
    // the sentence of a long language takes a second line rather than lose its figures
    let heads = if scan.on { 1 } else { text.wrap(&said.title, room, strong).len().clamp(1, 2) as i32 };
    let inner = if scan.on { high.0 + s.px(6.0) + s.px(6.0) + s.px(6.0) + high.1 } else { heads * high.0 + lines.len() as i32 * high.1 + if lines.is_empty() { 0 } else { s.px(3.0) } };
    let h = (inner + 2 * s.px(9.0)).max(button_h + 2 * s.px(5.0));
    let rect = Rect::new(area.x, area.bottom() - h, area.w, h);
    let words = Rect::new(rect.x + pad, rect.y + (h - inner) / 2, room, inner);
    let bar = scan.on.then(|| Rect::new(words.x, words.y + high.0 + s.px(6.0), room, s.px(6.0)));
    for (_, button) in &mut buttons {
        button.y = rect.y + (h - button_h) / 2;
    }
    Some(Panel { rect, words, bar, lines, buttons })
}

pub fn paint(ui: &Ui, panel: &Panel, p: &mut Paint) {
    let Some(scan) = &ui.games.scan else { return };
    let (pal, modern) = (p.pal, p.modern());
    let t = p.tones();
    if modern { p.boxed(panel.rect, 12.0, t.line, t.page) } else { p.card(panel.rect, pal.subtle_border, pal.field) }
    let (strong, small) = styles(p.s, modern);
    let said = ui.scan_words(scan);
    let failed = scan.end.as_ref().is_some_and(|end| end.failed);
    let at = panel.words;
    let (head, line) = (p.text.line_height(strong), p.text.line_height(small));
    let ink = if failed { t.error } else { pal.text };
    if let Some(bar) = panel.bar {
        let figures = p.text_right(at.right(), at.y + (head - line) / 2, at.w / 2, &said.figures, small, pal.text);
        let title = p.text.elide(&said.title, at.w - figures - p.px(14.0), strong);
        p.text.draw(p.c, &title, at.x, at.y, strong, ink);
        match scan.share() {
            Some(share) => p.track(bar, share, share),
            None => {
                p.track(bar, 0.0, 0.0);
                p.going(bar, false, ui.clock.elapsed().as_secs_f32());
            }
        }
        let y = bar.bottom() + p.px(6.0);
        let found = p.text_right(at.right(), y, at.w / 2, &said.found, small, if scan.new > 0 { t.accent } else { pal.muted });
        // the end of the path says most: the file, its folder
        let place = p.text.elide_folder(&said.place, at.w - found - p.px(14.0), small);
        p.text.draw(p.c, &place, at.x, y, small, pal.muted);
    } else {
        let mut y = at.y;
        for words in p.text.wrap(&said.title, at.w, strong).iter().take(2) {
            p.text.draw(p.c, words, at.x, y, strong, ink);
            y += head;
        }
        y += p.px(3.0);
        for words in &panel.lines {
            p.text.draw(p.c, words, at.x, y, small, pal.muted);
            y += line;
        }
    }
    for &(hit, rect) in &panel.buttons {
        let state = State { hover: ui.hover == Some(Target::Scan(hit)), disabled: hit == Hit::Stop && scan.stopping, ..State::default() };
        if hit == Hit::Close {
            if state.hover {
                p.c.round_rect(rect, p.px(6.0), t.control);
            }
            p.thin(crate::modern::pictures::Thin::Cross, if state.hover { t.text } else { t.muted }, 15.0, rect.centre());
            continue;
        }
        p.button_face(rect, Look::Plain, state);
        let words = ui.tr(if hit == Hit::Stop { "stop" } else { "scan_all" });
        p.text_centred(rect, &words, small, if state.disabled { pal.disabled } else { pal.text });
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::app::App;
    use crate::games_app::GPending;
    use crate::theme::WindowStyle;

    const RUNS: &str = r#"{"folder":1,"folders":2,"done":14,"total":20,"count":13,"new":1,"machine":"psx","place":"D:\\Games\\PlayStation\\Ridge Racer.exe"}"#;
    const ENDS: &str = r#"{"error":null,"waiting":false,"games":[],"unidentified":["b.exe"],"rebuilt":0,"summary":{"added":1,"same":19,"updated":0,"removed":0,"stopped":false,
                          "unknown":[{"name":"a.exe","why":"not_ours"},{"name":"b.exe","why":"no_identity"},{"name":"c.exe","why":"a reason of later"},{"name":"d.exe","why":"later"}]}}"#;

    fn app() -> Option<App> {
        let mut app = App::for_tests()?;
        app.ui.failure = None;
        (app.ui.ready, app.ui.games.open, app.ui.games.loaded) = (true, true, true);
        app.ui.strings = Strings::of_repository("en");
        for (id, label) in [("nes", "NES"), ("psx", "PlayStation")] {
            app.ui.systems.insert(id.into(), crate::model::System { id: id.into(), label: label.into(), name: label.into(), ..Default::default() });
            app.ui.system_order.push(id.into());
        }
        Some(app)
    }

    /// The last `games_scan` asked: its machines and its folder.
    fn asked(app: &App) -> Vec<(String, Json, Json)> {
        app.sent.iter().filter(|(op, _)| op.starts_with("games_scan")).map(|(op, fields)| (op.to_string(), fields.get("systems").clone(), fields.get("folder").clone())).collect()
    }

    fn event(app: &mut App, name: &str, fields: &str) {
        assert!(app.games_event(name, &Json::parse(fields).unwrap()));
    }

    #[test]
    fn the_button_scans_the_machine_picked_and_all_is_one_press_away() {
        let Some(mut app) = app() else { return };
        assert_eq!((app.ui.scan_name(), app.ui.scan_machine().is_some()), ("Scan games".into(), false));
        app.ui.games.console = 2;
        assert_eq!(app.ui.scan_name(), "Scan PlayStation");
        assert!(app.ui.tooltip_for(Target::Button(Btn::ScanGames)).unwrap().starts_with("Scan PlayStation\n"));
        assert!(app.ui.tooltip_for(Target::Button(Btn::ScanAll)).unwrap().starts_with("Scan all systems\n"));
        app.games_button(Btn::ScanGames);
        assert_eq!(asked(&app).last().unwrap().1.arr()[0].str(), "psx");
        assert!(!app.ui.enabled(Btn::ScanGames) && !app.ui.enabled(Btn::ScanAll));
        // Stop takes the place of « All », and the button says how far it is
        assert_eq!((app.ui.beside_scan(), app.ui.scan_state()), (Some(Btn::ScanStop), "Scanning…".into()));
        event(&mut app, "games_progress", RUNS);
        assert_eq!((app.ui.scan_state(), app.ui.enabled(Btn::ScanStop)), ("Scanning… 70 %".into(), true));
        assert!(app.ui.tooltip_for(Target::Button(Btn::ScanGames)).unwrap().ends_with("Wait for it, or stop it."));
        app.games_button(Btn::ScanAll);
        assert_eq!(asked(&app).len(), 1, "one at a time");
        event(&mut app, "games_done", ENDS);
        app.games_button(Btn::ScanAll);
        assert!(asked(&app).last().unwrap().1.is_null() && app.ui.games.scan.as_ref().unwrap().what == What::All);
    }

    #[test]
    fn it_says_what_it_reads_then_what_it_found_until_it_is_closed() {
        let Some(mut app) = app() else { return };
        app.ui.games.console = 2;
        app.games_button(Btn::ScanGames);
        let words = |app: &App| app.ui.scan_words(app.ui.games.scan.as_ref().unwrap());
        event(&mut app, "games_progress", r#"{"counting":true,"folders":12,"total":0}"#);
        assert_eq!((words(&app).figures.as_str(), words(&app).found.as_str(), app.ui.games.scan.as_ref().unwrap().share()), ("Counting folders: 12", "", None), "no total before it is known");
        event(&mut app, "games_progress", RUNS);
        assert_eq!(words(&app), Words { title: "Scanning PlayStation".into(), figures: "Folder 1 of 2 · 70 %".into(), place: r"D:\Games\PlayStation\Ridge Racer.exe".into(), found: "13 games · 1 new".into() });
        // elsewhere, the sign of what goes on says it
        assert!(app.ui.games.open);
        app.ui.games.open = false;
        app.ui.doing_tick(Instant::now() - Duration::from_secs(2));
        assert_eq!(app.ui.doing().map(|doing| (doing.words, doing.share)), Some(("Scanning PlayStation".into(), Some(0.7))));
        app.ui.games.open = true;
        app.scan_press(Hit::Stop);
        app.scan_press(Hit::Stop);
        assert_eq!(asked(&app).iter().filter(|(op, ..)| op == "games_scan_stop").count(), 1);
        assert_eq!(words(&app).figures, "Stopping…");
        event(&mut app, "games_done", ENDS);
        assert!(!app.ui.games.working);
        assert_eq!(words(&app).title, "PlayStation: 1 game added, 19 unchanged, 0 removed");
        assert_eq!(words(&app).place, "Not recognised: a.exe (not made by Retro-Recomp), b.exe (no game identity inside), c.exe, +1");
        assert!(!app.ui.games.status_text(&app.ui.strings).contains("b.exe"), "not said twice");
        let log = app.ui.log.lines.iter().cloned().collect::<Vec<_>>().join("\n");
        assert!(log.ends_with("Scanning PlayStation…"), "said at once; the converter says the rest: {log}");
        event(&mut app, "games_progress", RUNS);
        assert!(app.ui.games.scan.as_ref().unwrap().end.is_some(), "a late figure changes nothing");
        app.scan_press(Hit::Close);
        assert!(app.ui.games.scan.is_none());
    }

    #[test]
    fn a_scan_that_could_not_start_or_failed_does_not_stay_running() {
        let Some(mut app) = app() else { return };
        app.games_button(Btn::ScanGames);
        app.games_answer(GPending::Started, &Json::parse(r#"{"started":false}"#).unwrap(), None);
        assert!(app.ui.games.scan.is_none() && !app.ui.games.working);
        app.games_button(Btn::ScanGames);
        event(&mut app, "games_done", r#"{"error":"no","games":[],"summary":null}"#);
        assert_eq!(app.ui.scan_words(app.ui.games.scan.as_ref().unwrap()).title, "Scan could not finish. Check folder access.");
        // a quiet rescan of some rows has no panel
        app.ui.games.scan = None;
        app.ui.games.working = true;
        event(&mut app, "games_done", r#"{"error":null,"games":[],"summary":null}"#);
        assert!(app.ui.games.scan.is_none());
    }

    #[test]
    fn the_panel_holds_its_words_and_its_buttons_in_every_language_style_and_size() {
        let Some(mut app) = app() else { return };
        let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("..");
        app.ui.games.console = 2;
        for language in ["en", "fr", "it", "es", "de", "ja", "ru", "zh"] {
            let mut text = Text::load(&root.join("assets"), language == "zh").unwrap();
            app.ui.strings = Strings::of_repository(language);
            for style in [WindowStyle::Classic, WindowStyle::Modern] {
                app.ui.style = style;
                for (w, h) in [(1120, 940), (1060, 530), (560, 940), (520, 800), (1920, 1080)] {
                    for scale in [1.0f32, 1.5] {
                        let size = ((w as f32 * scale) as i32, (h as f32 * scale) as i32);
                        let before = { app.ui.games.scan = None; crate::view::layout(&app.ui, &mut text, Scale(scale), size) };
                        let all = before.buttons.iter().find(|(btn, _)| *btn == Btn::ScanAll).expect("« All »").1;
                        assert!(before.buttons.iter().filter(|(btn, _)| *btn != Btn::ScanAll).all(|(_, rect)| rect.x >= all.right() || rect.right() <= all.x || rect.bottom() <= all.y || rect.y >= all.bottom()), "{language} {style:?} {size:?}");
                        for ends in [false, true] {
                            let mut scan = Scan { since: None, ..Scan::begun(What::Machines(vec!["psx".into()])) };
                            if ends { scan.ended(&Json::parse(ENDS).unwrap()) } else { scan.told(&Json::parse(RUNS).unwrap()) }
                            app.ui.games.scan = Some(scan);
                            let at = format!("{language} {style:?} {size:?} {ends}");
                            let l = crate::view::layout(&app.ui, &mut text, Scale(scale), size);
                            let games = l.games.as_ref().unwrap();
                            let panel = games.scan.as_ref().unwrap();
                            assert!(games.table.bottom() <= panel.rect.y && panel.rect.bottom() <= games.status.y && games.rows_shown >= 2, "{at}: {} rows", games.rows_shown);
                            assert!(panel.words.w > Scale(scale).px(200.0) && panel.words.bottom() <= panel.rect.bottom() && panel.words.y >= panel.rect.y, "{at}");
                            for (hit, rect) in &panel.buttons {
                                assert!(rect.x >= panel.words.right() && rect.right() <= panel.rect.right(), "{at}");
                                let (x, y) = rect.centre();
                                assert_eq!(crate::view::hit(&app.ui, &l, x, y), Some(Target::Scan(*hit)), "{at}");
                            }
                            assert_eq!(panel.buttons[0].0, if ends { Hit::Close } else { Hit::Stop });
                        }
                    }
                }
            }
        }
    }

    #[test]
    fn a_folder_out_of_reach_is_said_before_the_figures() {
        let Some(mut app) = app() else { return };
        app.games_button(Btn::ScanGames);
        event(&mut app, "games_done", r#"{"error":null,"games":[],"summary":{"added":0,"same":0,"missing":2,"away":["/nas/Games","/old/Games"],"unknown":[{"name":"a.exe","why":"later"}],"unrecognised":240}}"#);
        let words = app.ui.scan_words(app.ui.games.scan.as_ref().unwrap());
        assert_eq!(words.title, "All systems: 0 games added, 0 unchanged, 0 removed, 2 out of reach");
        assert_eq!(words.place, "Cannot be read: /nas/Games, +1. Is its drive connected?  ·  Not recognised: a.exe (made by a later version), +237");
        app.scan_games(What::Folder(r"/old".into()));
        event(&mut app, "games_done", r#"{"error":null,"games":[],"summary":{"added":0,"same":0,"away":["/old"],"unknown":[]}}"#);
        assert_eq!(app.ui.scan_words(app.ui.games.scan.as_ref().unwrap()).title, "Cannot be read: /old. Is its drive connected?");
    }

    #[test]
    fn a_list_that_could_not_be_sent_and_a_converter_that_is_gone_leave_no_scan_running() {
        let Some(mut app) = app() else { return };
        app.ui.games.list = vec![crate::games::Game { key: "/a".into(), ..Default::default() }];
        app.games_button(Btn::ScanGames);
        event(&mut app, "games_done", r#"{"error":"a damaged row","games":null,"summary":null}"#);
        assert!(app.ui.enabled(Btn::ScanGames) && app.ui.games.list.len() == 1, "the list stays as it was");
        assert!(app.ui.games.scan.as_ref().unwrap().end.as_ref().unwrap().failed);
        app.games_button(Btn::ScanGames);
        app.bridge_closed("gone".into());
        assert!(app.ui.games.scan.is_none());
    }

    #[test]
    fn its_colours_are_the_players_theme_s() {
        assert!(!include_str!("scan.rs").split("mod tests").next().unwrap().contains("0x"), "no colour is written here");
        assert_eq!((crate::theme::Palette::first().background, crate::theme::Palette::first().gold), crate::theme::CUSTOM_START);
    }

    #[test]
    fn a_short_scan_shows_its_sentence_alone() {
        let mut scan = Scan::begun(What::All);
        assert!(!scan.shown());
        scan.ended(&Json::parse(ENDS).unwrap());
        assert!(scan.shown());
    }
}
