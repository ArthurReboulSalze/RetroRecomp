//! Game memory (Knowledge › Game memory, memory_view.py): what each converted game of a console has learned, console by
//! console: its title, identity and how many entries its record holds (or the size of its trace). The window reads the
//! records itself (the converter used to: memory_index.py), off its thread as a local request (local.rs), with a cache of what did not
//! change in the data folder; where each machine keeps them comes from its profile, in the converter's hello (`Layout`).
//! Display summaries only: nothing here ever enters a compiler.

use crate::app::{Action, App, Pending, Ui};
use crate::bars::Bar;
use crate::gfx::Rect;
use crate::i18n::Arg;
use crate::json::{obj, Json};
use crate::paint::{Look, Paint, State};
use std::collections::{HashMap, HashSet};
use std::io::BufRead;
use std::path::{Path, PathBuf};
use winit::keyboard::{Key, NamedKey};

#[derive(Clone, Debug, PartialEq)]
pub struct MemoryRow {
    pub title: String,
    /// The game's SHA-256 (64 hex figures); the list shows its first 12.
    pub identity: String,
    pub entries: Option<i64>,
    pub kib: f64,
}

/// Where a console's game memory is, from its machine's library layout (systems/specs.LibraryLayout, sent in the hello).
#[derive(Clone, Debug, PartialEq)]
pub struct Layout {
    /// The machine's folder of the private library (library.library_root).
    pub folder: PathBuf,
    /// The record summarised, from that folder: `/`-separated parts, `*` and `?` as in a glob.
    pub glob: String,
    /// The game's key names the folder above the record's (else it follows the last hyphen of the record's folder).
    pub grandfolder: bool,
    /// A second file whose size and time enter the cache's stamp, beside the record.
    pub companion: Option<String>,
}

impl Layout {
    /// The hello's `memory` field of a machine: None when it keeps no memory the window can summarise.
    pub fn from_json(value: &Json) -> Option<Layout> {
        let (folder, glob) = (value.get("folder").opt_str()?, value.get("glob").opt_str()?);
        (!folder.is_empty() && !glob.is_empty()).then(|| Layout {
            folder: PathBuf::from(folder), glob: glob.to_string(), grandfolder: value.get("identity").str() == "grandfolder",
            companion: value.get("companion").opt_str().filter(|name| !name.is_empty()).map(str::to_string),
        })
    }

    fn to_json(&self) -> Json {
        obj([("folder", self.folder.to_string_lossy().as_ref().into()), ("glob", self.glob.as_str().into()),
             ("identity", if self.grandfolder { "grandfolder" } else { "folder_suffix" }.into()), ("companion", self.companion.clone().into())])
    }
}

// --- reading the records ------------------------------------------------------------------------------------------------

/// The cache of the summaries, one file per console in the data folder.
const INDEX_FOLDER: &str = "memory-index";
/// A record larger than this is not read (compiled_games.MAX_JSON's bound for the memory: 64 MiB).
const LARGEST_RECORD: u64 = 64 * 1024 * 1024;

/// `name` matches one part of a glob: `*` any run, `?` one character. Like Python's glob, a hidden name (a leading dot)
/// only matches a part that starts with a dot itself.
fn matches(part: &str, name: &str) -> bool {
    fn step(part: &[char], name: &[char]) -> bool {
        match part.split_first() {
            None => name.is_empty(),
            Some(('*', rest)) => (0..=name.len()).any(|skip| step(rest, &name[skip..])),
            Some(('?', rest)) => !name.is_empty() && step(rest, &name[1..]),
            Some((c, rest)) => name.first() == Some(c) && step(rest, &name[1..]),
        }
    }
    (!name.starts_with('.') || part.starts_with('.')) && step(&part.chars().collect::<Vec<_>>(), &name.chars().collect::<Vec<_>>())
}

/// The files `pattern` names below `root`, parts separated by `/`; every part but the last must be a folder.
fn glob(root: &Path, pattern: &str) -> Vec<PathBuf> {
    let parts: Vec<&str> = pattern.split('/').filter(|part| !part.is_empty()).collect();
    let mut found = vec![root.to_path_buf()];
    for (index, part) in parts.iter().enumerate() {
        let last = index + 1 == parts.len();
        let mut next = Vec::new();
        for base in &found {
            if !part.contains(['*', '?']) {
                let path = base.join(part);
                if if last { path.exists() } else { path.is_dir() } {
                    next.push(path);
                }
                continue;
            }
            for entry in std::fs::read_dir(base).into_iter().flatten().flatten() {
                let path = entry.path();
                if matches(part, &entry.file_name().to_string_lossy()) && (last || path.is_dir()) {
                    next.push(path);
                }
            }
        }
        found = next;
    }
    found
}

/// The game's key a record's place gives, when it is one (64 lowercase hex figures).
fn identity_of(path: &Path, layout: &Layout) -> Option<String> {
    let folder = if layout.grandfolder { path.parent()?.parent()? } else { path.parent()? };
    let name = folder.file_name()?.to_string_lossy();
    let key = if layout.grandfolder { &*name } else { name.rsplit('-').next()? };
    (key.len() == 64 && key.bytes().all(|b| matches!(b, b'0'..=b'9' | b'a'..=b'f'))).then(|| key.to_string())
}

/// A file's time (ns since 1970) and size, as Python's `st_mtime_ns` and `st_size`.
fn stamp_of(path: &Path) -> Option<[f64; 2]> {
    let meta = std::fs::metadata(path).ok()?;
    let since = meta.modified().ok()?.duration_since(std::time::UNIX_EPOCH).ok()?;
    Some([since.as_nanos() as f64, meta.len() as f64])
}

/// The lines of a file that hold more than blanks.
fn lines_with_text(path: &Path) -> std::io::Result<i64> {
    let mut reader = std::io::BufReader::new(std::fs::File::open(path)?);
    let (mut count, mut line) = (0, Vec::new());
    while reader.read_until(b'\n', &mut line)? > 0 {
        count += line.iter().any(|b| !matches!(b, b' ' | b'\t'..=b'\r')) as i64;
        line.clear();
    }
    Ok(count)
}

fn read_record(path: &Path) -> Option<Json> {
    if std::fs::metadata(path).ok()?.len() > LARGEST_RECORD {
        return None;
    }
    let value = Json::parse(&std::fs::read_to_string(path).ok()?)?;
    matches!(value, Json::Obj(_)).then_some(value)
}

/// A record's summary, read from its files: (title it gives itself, entries, bytes). How many entries a record holds
/// depends on the machine that wrote it.
fn summarise(system: &str, path: &Path, size: u64) -> Option<(Option<String>, Option<i64>, u64)> {
    if system == "nes" {
        return Some((None, Some(lines_with_text(path).ok()?), size));
    }
    let value = read_record(path)?;
    let title = value.get("title").opt_str().filter(|title| !title.is_empty()).map(str::to_string);
    let count = |key: &str| value.get(key).arr().len() as i64;
    let (entries, bytes) = match system {
        "sms" | "gg" => {
            let observations = path.with_file_name("observations.log");
            let entries = if observations.is_file() {
                lines_with_text(&observations).ok()?
            } else {
                value.get("generations").arr().last().map_or(0.0, |last| last.get("learning").get("observations").num()) as i64
            };
            (Some(entries), size)
        }
        "gb" => (None, std::fs::metadata(path.with_file_name("entries.trace")).map_or(0, |meta| meta.len())),
        "md" => (Some(count("entries") + count("ram_variants")), size),
        "snes" => (Some(count("ram_variants")), size),
        "x68" => (Some(value.get("guarded_variants").num() as i64), size),
        _ => (Some(value.get("record").obj().iter().map(|(_, list)| list.arr().len() as i64).sum()), size),
    };
    Some((title, entries, bytes))
}

fn row_json(row: &MemoryRow, own_title: &str, bytes: f64, system: &str) -> Json {
    obj([("identity", row.identity.as_str().into()), ("title", own_title.into()), ("entries", row.entries.map(|n| n as f64).into()),
         ("bytes", Json::Num(bytes)), ("system", system.into())])
}

/// A console's rows, by title ignoring case, the cache in `data`/memory-index brought up to date. `titles` (by identity)
/// win over the titles the records give themselves. A record that cannot be read is left out.
pub fn read(system: &str, layout: &Layout, data: &Path, titles: &HashMap<String, String>) -> Vec<MemoryRow> {
    let file = data.join(INDEX_FOLDER).join(format!("{system}.json"));
    let cache = std::fs::read_to_string(&file).ok().and_then(|text| Json::parse(&text)).unwrap_or_default();
    let cached = cache.get("entries");
    let (mut rows, mut kept, mut seen) = (Vec::new(), Vec::new(), HashSet::new());
    for path in glob(&layout.folder, &layout.glob) {
        let Some(identity) = identity_of(&path, layout) else { continue };
        if !seen.insert(identity.clone()) {
            continue;
        }
        let Some(mut stamp) = stamp_of(&path).map(Vec::from) else { continue };
        if let Some(extra) = layout.companion.as_ref().map(|name| path.with_file_name(name)).filter(|extra| extra.is_file()) {
            stamp.extend(stamp_of(&extra).unwrap_or_default());
        }
        let key = path.to_string_lossy().into_owned();
        let old = cached.get(&key);
        let same = old.get("stamp").arr().iter().map(Json::num).eq(stamp.iter().copied());
        let (row, own, bytes) = if same && matches!(old.get("row"), Json::Obj(_)) {
            let row = old.get("row");
            (MemoryRow { title: String::new(), identity: identity.clone(), entries: row.get("entries").opt_num().map(|n| n as i64),
                         kib: row.get("bytes").num() / 1024.0 },
             row.get("title").str().to_string(), row.get("bytes").num())
        } else {
            let Some((own, entries, bytes)) = summarise(system, &path, stamp[1] as u64) else { continue };
            let own = own.unwrap_or_else(|| identity[..12].to_string());
            (MemoryRow { title: String::new(), identity: identity.clone(), entries, kib: bytes as f64 / 1024.0 }, own, bytes as f64)
        };
        kept.push((key, obj([("stamp", Json::Arr(stamp.into_iter().map(Json::Num).collect())), ("row", row_json(&row, &own, bytes, system))])));
        rows.push(MemoryRow { title: titles.get(&identity).cloned().unwrap_or(own), ..row });
    }
    rows.sort_by_cached_key(|row| row.title.to_lowercase());
    let text = obj([("schema", Json::Num(1.0)), ("entries", Json::Obj(kept))]).to_string();
    let _ = write_atomically(&file, &text);
    rows
}

/// Write `text` to a sibling first, then put it in place: a reader never sees half a file.
fn write_atomically(file: &Path, text: &str) -> std::io::Result<()> {
    std::fs::create_dir_all(file.parent().unwrap_or(Path::new(".")))?;
    let temporary = file.with_extension(format!("{}.tmp", std::process::id()));
    std::fs::write(&temporary, text)?;
    std::fs::rename(&temporary, file).inspect_err(|_| {
        let _ = std::fs::remove_file(&temporary);
    })
}

/// The local `memory` request: `system`, its `layout` and the `titles` known; the answer's `rows`.
pub fn answer(fields: &Json, data: &Path) -> Json {
    let Some(layout) = Layout::from_json(fields.get("layout")) else { return obj([("rows", Json::Arr(Vec::new()))]) };
    let titles = fields.get("titles").obj().iter().map(|(key, title)| (key.clone(), title.str().to_string())).collect();
    let rows = read(fields.get("system").str(), &layout, data, &titles);
    obj([("rows", Json::Arr(rows.iter().map(|row| obj([
        ("title", row.title.as_str().into()), ("identity", row.identity.as_str().into()),
        ("entries", row.entries.map(|n| n as f64).into()), ("kib", Json::Num(row.kib)),
    ])).collect()))])
}

#[derive(Default)]
pub struct Memory {
    /// The console listed (its id), the machines that keep a memory, in the console field's order.
    pub system: String,
    pub rows: Vec<MemoryRow>,
    pub status: String,
    pub loading: bool,
    pub first: usize,
    hover: Option<Hit>,
    // where things were drawn
    frame: Rect,
    pub field: Rect,
    rescan: Rect,
    open: Rect,
    close: Rect,
    list: Rect,
    bar: Rect,
    row_h: i32,
    shown: usize,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Hit {
    Field,
    Rescan,
    Open,
    Close,
    Bar,
}

pub enum Ask {
    Nothing,
    Redraw,
    Pick,
    Load,
    Open,
    Close,
}

/// The consoles with a game memory, as the console field lists them.
pub fn consoles(ui: &Ui) -> Vec<String> {
    ui.system_order.iter().filter(|id| ui.systems.get(*id).is_some_and(|system| system.memory.is_some())).cloned().collect()
}

impl Memory {
    pub fn paint(&mut self, p: &mut Paint, ui: &Ui, size: (i32, i32)) {
        let pal = p.pal;
        p.veil(size, 110);
        let width = p.px(860.0).min(size.0 - p.px(24.0));
        let height = p.px(510.0).min(size.1 - p.px(24.0));
        let frame = Rect::new((size.0 - width) / 2, (size.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.background);
        let pad = p.px(16.0);
        let inner = frame.inset(pad, pad);
        let (body, title) = (p.body(), p.title_style(&ui.tr("memory"), inner.w));
        let line = p.text.line_height(body);
        let mut y = inner.y;
        p.title(&ui.tr("memory"), inner.x, y, title);
        y += p.text.line_height(title) + p.px(6.0);
        y += p.paragraph(Rect::new(inner.x, y, inner.w, line * 4), &ui.tr("memory_intro"), body, pal.text) + p.px(10.0);
        // the console, Rescan, and the state at the right
        let control = line + p.px(10.0);
        let name = ui.systems.get(&self.system).map_or(String::new(), |system| system.label.clone());
        let field_w = consoles(ui).iter().filter_map(|id| ui.systems.get(id)).map(|system| p.text.width(&system.label, body)).max()
            .unwrap_or(p.px(120.0)) + p.px(32.0);
        self.field = Rect::new(inner.x, y, field_w.min(inner.w / 2), control);
        p.dropdown_field(self.field, &name, body, State { hover: self.hover == Some(Hit::Field), ..State::default() }, pal.field);
        let rescan_words = ui.tr("rescan");
        self.rescan = Rect::new(self.field.right() + p.px(8.0), y, p.text.width(&rescan_words, body) + p.px(28.0), control);
        let free = !self.loading;
        button(p, self.rescan, &rescan_words, self.hover == Some(Hit::Rescan), !free);
        p.text_right(inner.right(), y + (control - line) / 2, inner.right() - self.rescan.right() - p.px(12.0), &self.status, body, pal.muted);
        y += control + p.px(10.0);
        // the foot: open the folder, Close
        let button_h = p.px(30.0);
        let foot = inner.bottom() - button_h;
        let open_words = ui.tr("open_memory");
        self.open = Rect::new(inner.x, foot, p.text.width(&open_words, body) + p.px(28.0), button_h);
        button(p, self.open, &open_words, self.hover == Some(Hit::Open), self.system.is_empty());
        let close_words = ui.tr("close");
        let close_w = p.text.width(&close_words, body) + p.px(36.0);
        self.close = Rect::new(inner.right() - close_w, foot, close_w, button_h);
        button(p, self.close, &close_words, self.hover == Some(Hit::Close), false);
        // the list: console, game, identity, entries
        let table = Rect::new(inner.x, y, inner.w, foot - p.px(10.0) - y);
        let bar_w = p.px(10.0);
        let list_w = table.w - bar_w - p.px(2.0);
        let mut captions = vec![(ui.tr("console"), 0, p.px(130.0)), (ui.tr("game"), 0, 0), (ui.tr("identity"), 0, p.px(120.0)),
                                (ui.tr("observations"), 0, p.px(145.0))];
        let fixed: i32 = captions.iter().map(|(_, _, w)| *w).sum();
        captions[1].2 = (list_w - fixed).max(p.px(120.0));
        let mut x = 0;
        for caption in captions.iter_mut() {
            caption.1 = x;
            x += caption.2;
        }
        let heading = Rect::new(table.x, table.y, list_w, line + p.px(10.0));
        let under = if p.modern() { p.list_ground(table, pal.border) } else { None };
        crate::view::paint_heading(p, heading, Rect::new(table.x + list_w + p.px(2.0), table.y, bar_w, heading.h), &captions, None, None);
        self.row_h = line + p.px(8.0);
        self.list = Rect::new(table.x, heading.bottom(), list_w, table.bottom() - heading.bottom());
        self.bar = Rect::new(table.x + list_w + p.px(2.0), heading.bottom(), bar_w, self.list.h);
        if !p.modern() {
            p.c.fill(self.list, pal.field);
        }
        self.shown = (self.list.h / self.row_h.max(1)).max(1) as usize;
        self.first = self.first.min(self.rows.len().saturating_sub(self.shown));
        let console = ui.systems.get(&self.system).map_or(String::new(), |system| system.name.clone());
        for (offset, row) in self.rows.iter().skip(self.first).take(self.shown).enumerate() {
            let top = self.list.y + offset as i32 * self.row_h;
            p.row_ground(Rect::new(self.list.x, top, self.list.w, self.row_h), false, false, (self.first + offset) % 2 == 1);
            let count = match row.entries {
                Some(entries) => entries.to_string(),
                None => ui.strings.f("trace_size", &[("kib", Arg::N(row.kib))]),
            };
            let identity = row.identity.get(..12).unwrap_or(&row.identity).to_string();
            for ((_, at, w), text) in captions.iter().zip([&console, &row.title, &identity, &count]) {
                let pad = p.px(crate::games::cell_pad(p.modern()));
                let cell = Rect::new(self.list.x + at + pad, top, w - 2 * pad, self.row_h);
                p.text_left(cell, text, body, pal.text);
            }
        }
        if self.rows.len() > self.shown {
            p.scrollbar(self.bar, self.first as f32, self.shown as f32, self.rows.len() as f32, self.hover == Some(Hit::Bar));
        }
        p.list_end(table, under);
    }

    /// A press on the dimmed window around the card, which closes it (as Help and the credits).
    fn outside(&self, x: i32, y: i32) -> bool {
        !self.frame.is_empty() && !self.frame.contains(x, y)
    }

    /// Its scrollbar (bars.rs), None when every row shows.
    pub fn bar(&self) -> Option<Bar> {
        Bar::new(self.bar, self.first, self.shown, self.rows.len())
    }

    fn hit(&self, x: i32, y: i32) -> Option<Hit> {
        [(self.field, Hit::Field), (self.rescan, Hit::Rescan), (self.open, Hit::Open), (self.close, Hit::Close), (self.bar, Hit::Bar)]
            .into_iter().find(|(rect, _)| rect.contains(x, y)).map(|(_, hit)| hit)
    }

    /// The pointer is over the console field (closed), which a wheel changes.
    pub fn over_field(&self, x: i32, y: i32) -> bool {
        !self.loading && self.field.contains(x, y)
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.hit(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    pub fn click(&mut self, x: i32, y: i32) -> Ask {
        match self.hit(x, y) {
            Some(Hit::Field) if !self.loading => Ask::Pick,
            Some(Hit::Rescan) if !self.loading => Ask::Load,
            Some(Hit::Open) if !self.system.is_empty() => Ask::Open,
            Some(Hit::Close) => Ask::Close,
            None if self.outside(x, y) => Ask::Close,
            _ => Ask::Nothing,
        }
    }

    pub fn scroll(&mut self, rows: i32) {
        let most = self.rows.len().saturating_sub(self.shown) as i32;
        self.first = (self.first as i32 + rows).clamp(0, most.max(0)) as usize;
    }

    pub fn key(&mut self, key: &Key) -> Ask {
        match key {
            Key::Named(NamedKey::Escape) => Ask::Close,
            Key::Named(NamedKey::ArrowDown) => self.scrolled(1),
            Key::Named(NamedKey::ArrowUp) => self.scrolled(-1),
            Key::Named(NamedKey::PageDown) => self.scrolled(self.shown as i32),
            Key::Named(NamedKey::PageUp) => self.scrolled(-(self.shown as i32)),
            _ => Ask::Nothing,
        }
    }

    fn scrolled(&mut self, rows: i32) -> Ask {
        self.scroll(rows);
        Ask::Redraw
    }
}

fn button(p: &mut Paint, rect: Rect, words: &str, hover: bool, disabled: bool) {
    let style = p.body();
    p.button(rect, words, Look::Plain, State { hover, disabled, ..State::default() }, style);
}

impl App {
    /// Read the chosen console's memory (the first console with one when none is chosen yet).
    pub(crate) fn memory_load(&mut self) {
        let list = consoles(&self.ui);
        let Some(memory) = &mut self.ui.memory else { return };
        if memory.system.is_empty() || !list.contains(&memory.system) {
            memory.system = list.first().cloned().unwrap_or_default();
        }
        if memory.system.is_empty() {
            return;
        }
        memory.loading = true;
        memory.rows.clear();
        memory.first = 0;
        memory.status = self.ui.strings.t("memory_loading");
        let system = memory.system.clone();
        let Some(layout) = self.ui.systems.get(&system).and_then(|entry| entry.memory.clone()) else { return };
        let titles = Json::Obj(self.memory_titles(&system).into_iter().map(|(identity, title)| (identity, title.into())).collect());
        let fields = obj([("system", system.as_str().into()), ("layout", layout.to_json()), ("titles", titles)]);
        self.request("memory", fields, Pending::Account(crate::account_app::APending::Memory(system)));
    }

    /// The titles the window knows for a console's games, by identity: Compiled Games', then the queue's on top.
    fn memory_titles(&self, system: &str) -> HashMap<String, String> {
        let games = self.ui.games.list.iter().filter(|game| game.system == system).map(|game| (&game.identity, &game.title));
        let queued = self.ui.queue.rows.iter().filter(|row| row.system == system).map(|row| (&row.sha256, &row.title));
        games.chain(queued).filter(|(identity, title)| !identity.is_empty() && !title.is_empty())
            .map(|(identity, title)| (identity.clone(), title.clone())).collect()
    }

    /// Compiled Games read (after the window opened): their titles replace those the records give themselves.
    pub(crate) fn memory_retitle(&mut self) {
        let Some(system) = self.ui.memory.as_ref().filter(|memory| !memory.loading).map(|memory| memory.system.clone()) else { return };
        let titles = self.memory_titles(&system);
        let Some(memory) = &mut self.ui.memory else { return };
        for row in &mut memory.rows {
            if let Some(title) = titles.get(&row.identity) {
                row.title.clone_from(title);
            }
        }
        memory.rows.sort_by_cached_key(|row| row.title.to_lowercase());
    }

    pub(crate) fn memory_answer(&mut self, system: String, answer: &Json, error: Option<String>) {
        let strings = &self.ui.strings;
        let Some(memory) = &mut self.ui.memory else { return };
        if memory.system != system {
            return; // a newer reading (another console) wins
        }
        memory.loading = false;
        if error.is_some() {
            memory.status = strings.t("memory_failed");
            return;
        }
        memory.rows = answer.get("rows").arr().iter().map(|row| MemoryRow {
            title: row.get("title").str().to_string(), identity: row.get("identity").str().to_string(),
            entries: row.get("entries").opt_num().map(|entries| entries as i64), kib: row.get("kib").num(),
        }).collect();
        memory.status = strings.f("games_count", &[("count", Arg::N(memory.rows.len() as f64))]);
    }

    pub(crate) fn memory_ask(&mut self, ask: Ask) {
        match ask {
            Ask::Nothing | Ask::Redraw => {}
            Ask::Close => self.ui.memory = None,
            Ask::Load => self.memory_load(),
            Ask::Open => {
                let layout = self.ui.memory.as_ref().and_then(|memory| self.ui.systems.get(&memory.system)).and_then(|system| system.memory.as_ref());
                if let Some(layout) = layout {
                    // made when missing, as the converter makes it on the first game it learns
                    if std::fs::create_dir_all(&layout.folder).is_ok() {
                        crate::local::open_folder(&layout.folder);
                    }
                }
            }
            Ask::Pick => {
                let list = consoles(&self.ui);
                let Some(memory) = &self.ui.memory else { return };
                let names: Vec<String> = list.iter().filter_map(|id| self.ui.systems.get(id)).map(|system| system.label.clone()).collect();
                let chosen = list.iter().position(|id| *id == memory.system).unwrap_or(0);
                let mut dropdown = crate::overlay::Dropdown::new(memory.field, names, chosen,
                                                                  |index| Action::Account(crate::account_app::AAct::MemoryPick(index)));
                dropdown.groups = crate::model::family_groups(&self.ui.systems, &list, 0, &self.ui.strings);
                dropdown.makers = crate::model::maker_groups(&self.ui.systems, &list, 0);
                dropdown.tips = crate::model::machine_tips(&self.ui.systems, &list, 0);
                self.ui.overlay = Some(crate::overlay::Overlay::Dropdown(dropdown));
            }
        }
    }

    pub(crate) fn memory_pick(&mut self, index: usize) {
        let list = consoles(&self.ui);
        if let (Some(memory), Some(system)) = (&mut self.ui.memory, list.get(index))
            && memory.system != *system {
            memory.system = system.clone();
            self.memory_load();
        }
    }
}

#[cfg(test)]
pub(crate) fn rows_for_tests(count: usize) -> Vec<MemoryRow> {
    (0..count).map(|i| MemoryRow { identity: format!("{i:064}"), title: format!("Game {i}"), entries: Some(i as i64), kib: 1.0 }).collect()
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_press_outside_the_window_closes_it() {
        let mut memory = Memory::default();
        assert!(matches!(memory.click(5, 5), Ask::Nothing), "never drawn: nothing to miss");
        memory.frame = Rect::new(100, 100, 300, 200);
        assert!(matches!(memory.click(5, 5), Ask::Close));
        assert!(matches!(memory.click(150, 150), Ask::Nothing));
    }

    fn scratch(name: &str) -> PathBuf {
        let folder = std::env::temp_dir().join(format!("retro-recomp-memory-{name}-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&folder);
        std::fs::create_dir_all(&folder).unwrap();
        folder
    }

    fn layout(folder: &Path, glob: &str, grandfolder: bool, companion: Option<&str>) -> Layout {
        Layout { folder: folder.to_path_buf(), glob: glob.into(), grandfolder, companion: companion.map(str::to_string) }
    }

    fn put(path: PathBuf, text: &str) {
        std::fs::create_dir_all(path.parent().unwrap()).unwrap();
        std::fs::write(path, text).unwrap();
    }

    #[test]
    fn a_glob_part_matches_as_python_s_does() {
        assert!(matches("*", "game-ab"));
        assert!(!matches("*", ".hidden"), "a hidden name is left out");
        assert!(matches(".*", ".hidden"));
        assert!(matches("*.json", "compilation.json"));
        assert!(!matches("*.json", "compilation.jsonl"));
        assert!(matches("tr?ce.json", "trace.json"));
        assert!(matches("compilation.json", "compilation.json"));
    }

    #[test]
    fn the_records_of_a_console_become_rows_by_title() {
        let (library, data) = (scratch("library"), scratch("data"));
        let (a, b, c) = ("a".repeat(64), "b".repeat(64), "c".repeat(64));
        put(library.join(format!("Zeta-{a}")).join("compilation.json"), r#"{"title":"Zeta","guarded_variants":42}"#);
        put(library.join(b.as_str()).join("compilation.json"), r#"{"guarded_variants":3}"#);
        put(library.join(format!("same-{a}")).join("compilation.json"), r#"{"title":"Zeta","guarded_variants":42}"#); // its twin: one row
        put(library.join("not-a-key").join("compilation.json"), "{}");
        put(library.join(c.as_str()).join("compilation.json"), "[1, 2]");
        let x68 = layout(&library, "*/compilation.json", false, None);
        let rows = read("x68", &x68, &data, &HashMap::new());
        assert_eq!(rows.len(), 2, "one row a game; no key, or not an object: left out ({rows:?})");
        assert_eq!(rows[0].title, b[..12], "a record without a title: its identity's start, sorted with the titles");
        assert_eq!((rows[0].entries, rows[1].entries), (Some(3), Some(42)));
        assert_eq!(rows[1].identity, a);
        let titles = HashMap::from([(b.clone(), "Alpha".to_string())]);
        let again = read("x68", &x68, &data, &titles);
        assert_eq!(again[0].title, "Alpha", "a known title wins over the record's");
        assert!(data.join("memory-index/x68.json").is_file());
        let other = read("ng", &layout(&library, "*/compilation.json", false, None), &data, &HashMap::new());
        assert!(other.iter().all(|row| row.entries == Some(0)), "the plain records count their lists: none here");
        let _ = std::fs::remove_dir_all(&library);
        let _ = std::fs::remove_dir_all(&data);
    }

    #[test]
    fn each_machine_counts_its_own_entries() {
        let (library, data) = (scratch("machines"), scratch("machines-data"));
        let key = "d".repeat(64);
        let none = HashMap::new();
        put(library.join("sms").join(format!("x-{key}")).join("compilation.json"),
            r#"{"generations":[{"learning":{"observations":1}},{"learning":{"observations":7}}]}"#);
        let sms = layout(&library.join("sms"), "*/compilation.json", false, Some("observations.log"));
        assert_eq!(read("sms", &sms, &data, &none)[0].entries, Some(7), "the last generation's observations");
        put(library.join("sms").join(format!("x-{key}")).join("observations.log"), "1\n\n  \n2\n3");
        assert_eq!(read("sms", &sms, &data, &none)[0].entries, Some(3), "the journal's lines, read again: the companion changed");
        put(library.join("gb").join(key.as_str()).join("trace.json"), "{}");
        put(library.join("gb").join(key.as_str()).join("entries.trace"), &"x".repeat(2048));
        let gb = read("gb", &layout(&library.join("gb"), "*/trace.json", false, Some("entries.trace")), &data, &none);
        assert_eq!((gb[0].entries, gb[0].kib), (None, 2.0), "the Game Boy: the trace's size");
        put(library.join("nes").join(key.as_str()).join("run").join("cycle-seeds.trace"), "a\nb\n\nc\n");
        let nes = read("nes", &layout(&library.join("nes"), "*/*/cycle-seeds.trace", true, None), &data, &none);
        assert_eq!((nes[0].entries, nes[0].identity.as_str()), (Some(3), key.as_str()), "the NES: the folder above names it");
        put(library.join("md").join(key.as_str()).join("native-entries.json"), r#"{"entries":[1,2],"ram_variants":[3]}"#);
        assert_eq!(read("md", &layout(&library.join("md"), "*/native-entries.json", false, None), &data, &none)[0].entries, Some(3));
        put(library.join("ng").join(key.as_str()).join("compilation.json"), r#"{"record":{"a":[1,2],"b":[3],"c":5}}"#);
        assert_eq!(read("ng", &layout(&library.join("ng"), "*/compilation.json", false, None), &data, &none)[0].entries, Some(3));
        let _ = std::fs::remove_dir_all(&library);
        let _ = std::fs::remove_dir_all(&data);
    }

    #[test]
    fn an_unchanged_record_is_taken_from_the_cache() {
        let (library, data) = (scratch("cache"), scratch("cache-data"));
        let record = library.join("e".repeat(64)).join("compilation.json");
        put(record.clone(), r#"{"title":"Kept","guarded_variants":5}"#);
        let x68 = layout(&library, "*/compilation.json", false, None);
        assert_eq!(read("x68", &x68, &data, &HashMap::new())[0].entries, Some(5));
        // the cache now answers for it: its figure there is what the list shows while the record's time and size stay
        let index = data.join("memory-index/x68.json");
        let cached = std::fs::read_to_string(&index).unwrap().replace("\"entries\":5", "\"entries\":9");
        std::fs::write(&index, cached).unwrap();
        let rows = read("x68", &x68, &data, &HashMap::new());
        assert_eq!((rows[0].entries, rows[0].title.as_str()), (Some(9), "Kept"));
        let _ = std::fs::remove_dir_all(&library);
        let _ = std::fs::remove_dir_all(&data);
    }

    #[test]
    fn the_hello_s_layout_reads_back() {
        let value = Json::parse(r#"{"folder":"/lib/nes","glob":"*/*/cycle-seeds.trace","identity":"grandfolder","companion":null}"#).unwrap();
        let layout = Layout::from_json(&value).unwrap();
        assert!(layout.grandfolder && layout.companion.is_none());
        assert_eq!(Layout::from_json(&layout.to_json()), Some(layout));
        assert_eq!(Layout::from_json(&Json::Null), None);
        assert_eq!(Layout::from_json(&Json::Bool(true)), None, "an older start file's `memory: true`");
    }
}
