//! The « ROM folders » sheet (Arthur's item 3.1, 13 December 2026): the player's main folder, an optional folder model (how a
//! front-end names its folders) and each machine's folder, with the search of the BIOS files. The converter holds it all
//! (retrorecomp/ui_bridge_roms.py), reads the disk away from this thread and answers the whole state after each change.
//! Every change applies at once; Cancel puts back what the sheet found when it opened. Only « Create » writes on the disk.

use crate::app::{Action, App, Pending};
use crate::extras::{button, button_width, buttons_right, frame, Hits, XAct};
use crate::extras_app::{Panel, XPending};
use crate::form::{Edit, Editing};
use crate::gfx::Rect;
use crate::i18n::{Arg, Strings};
use crate::icons::Icon;
use crate::json::{obj, Json};
use crate::overlay::{Dropdown, Overlay, Picker, PickerWords};
use crate::paint::{thumb, Look, Paint, State};
use std::collections::{BTreeSet, HashMap};
use std::time::Instant;
use winit::keyboard::{Key, NamedKey};

#[derive(Clone, Debug, Default, PartialEq)]
pub struct Machine {
    pub id: String,
    pub name: String,
    /// The name every list shows (console_menu.menu_label), its family and maker (the sheet's headings, as in the menus).
    pub label: String,
    pub family: String,
    pub maker: String,
    /// Its folder inside the main one: typed, or the model's; empty when neither names one.
    pub folder: String,
    pub custom: bool,
    pub exists: bool,
}

/// What the player chose: what Cancel puts back.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Choices {
    pub root: String,
    pub model: String,
    pub folders: Vec<(String, String)>,
}

/// An entry of a machine's « Browse… » list.
#[derive(Clone, Debug, PartialEq)]
enum Entry {
    Default,
    Folder(String),
    Create,
}

#[derive(Default)]
pub struct Roms {
    pub root: String,
    pub root_ok: bool,
    pub model: String,
    pub models: Vec<(String, String)>,
    pub machines: Vec<Machine>,
    /// The first state read: None until the converter has answered.
    before: Option<Choices>,
    /// The word a machine's row shows after its games were asked for.
    notes: HashMap<String, String>,
    pub message: String,
    /// The machine whose folder is being chosen and what its list offers.
    list: Option<(String, Vec<Entry>)>,
    /// The machine whose folder is being typed, and its text so far.
    typing: Option<(String, String, Editing)>,
    /// Something was changed since the opening, and the machines whose folder was.
    changed: bool,
    named: BTreeSet<String>,
    scroll: i32,
    view: Rect,
    bar: Rect,
    content: i32,
    drag: Option<i32>,
    pub hits: Hits,
    /// The gleam that runs once over a « Recomp » button: whose, since when (under the pointer, then at the press).
    gleam: Option<(String, Instant)>,
    /// Games joined the queue from here: the sheet closed, the queue shows.
    joined: bool,
}

/// How long the gleam takes to cross the button, and how often it is drawn.
const GLEAM: f32 = 0.45;
const GLEAM_MS: u64 = 20;

impl Roms {
    /// The period of what moves, while something does.
    pub fn moving(&self) -> Option<u64> {
        self.gleam.as_ref().filter(|(_, since)| since.elapsed().as_secs_f32() < GLEAM).map(|_| GLEAM_MS)
    }

    fn gleam_on(&mut self, id: &str) {
        self.gleam = Some((id.to_string(), Instant::now()));
    }

    /// The converter's state, after the opening or a change.
    pub fn take(&mut self, answer: &Json) {
        self.root = answer.get("root").str().to_string();
        self.root_ok = answer.get("root_ok").bool();
        self.model = answer.get("model").str().to_string();
        self.models = answer.get("models").arr().iter()
            .map(|model| (model.get("id").str().to_string(), model.get("label").str().to_string())).collect();
        self.machines = answer.get("machines").arr().iter().map(|machine| Machine {
            id: machine.get("id").str().to_string(), name: machine.get("name").str().to_string(),
            label: machine.get("label").str().to_string(), family: machine.get("family").str().to_string(),
            maker: machine.get("maker").str().to_string(),
            folder: machine.get("folder").str().to_string(), custom: machine.get("custom").bool(), exists: machine.get("exists").bool(),
        }).collect();
        // the converter's order, every list's (console_menu.alphabetical); an older answer without families by name
        if self.machines.iter().any(|machine| machine.family.is_empty()) {
            self.machines.sort_by_cached_key(|machine| machine.name.to_lowercase());
        }
        if self.before.is_none() {
            self.before = Some(self.choices());
        }
    }

    fn choices(&self) -> Choices {
        Choices {
            root: self.root.clone(), model: self.model.clone(),
            folders: self.machines.iter().filter(|machine| machine.custom).map(|machine| (machine.id.clone(), machine.folder.clone())).collect(),
        }
    }

    /// The request that puts back what the sheet opened with; None when nothing was changed. It goes by what was asked, not by
    /// what was answered: an answer may still be on its way.
    fn undo(&self) -> Option<Json> {
        let before = self.before.as_ref().filter(|_| self.changed)?;
        let mut folders: Vec<(String, Json)> = self.named.iter().filter(|id| !before.folders.iter().any(|(kept, _)| kept == *id))
            .map(|id| (id.clone(), "".into())).collect();
        folders.extend(before.folders.iter().map(|(id, name)| (id.clone(), name.clone().into())));
        Some(obj([("root", before.root.clone().into()), ("model", before.model.clone().into()), ("folders", Json::Obj(folders))]))
    }

    /// A click on a model: the one to set, none when it was the chosen one.
    fn model_clicked(&self, id: &str) -> String {
        if self.model == id { String::new() } else { id.to_string() }
    }

    /// The machines whose folder is named and not on the disk.
    fn missing(&self) -> Vec<String> {
        if !self.root_ok {
            return Vec::new();
        }
        self.machines.iter().filter(|machine| !machine.exists && !machine.folder.is_empty()).map(|machine| machine.id.clone()).collect()
    }

    fn machine(&self, id: &str) -> Option<&Machine> {
        self.machines.iter().find(|machine| machine.id == id)
    }

    /// What « Browse… » offers for a machine: its default back, creating the folder it names, and the main folder's folders.
    fn entries(&self, id: &str, folders: &[String]) -> Vec<Entry> {
        let Some(machine) = self.machine(id) else { return Vec::new() };
        let mut entries = Vec::new();
        if machine.custom {
            entries.push(Entry::Default);
        }
        if !machine.exists && !machine.folder.is_empty() {
            entries.push(Entry::Create);
        }
        entries.extend(folders.iter().cloned().map(Entry::Folder));
        entries
    }

    /// The folder of `id` is being typed.
    fn typing_in(&self, id: &str) -> bool {
        self.typing.as_ref().is_some_and(|(typing, _, _)| typing == id)
    }

    /// Give the keys to a machine's folder, its name selected; a second click on it changes nothing.
    fn type_in(&mut self, id: &str) {
        if self.typing_in(id) {
            return;
        }
        if let Some(folder) = self.machine(id).map(|machine| machine.folder.clone()) {
            let editing = Editing::new(id.to_string(), &folder);
            self.typing = Some((id.to_string(), folder, editing));
        }
    }

    /// The typing ends: the machine and the name to set; None when it says what the row already shows, so that a model's name is
    /// never saved as the player's own.
    fn typed(&mut self) -> Option<(String, String)> {
        let (id, text, _) = self.typing.take()?;
        let text = text.trim().to_string();
        (self.machine(&id)?.folder != text).then_some((id, text))
    }

    fn most(&self) -> i32 {
        (self.content - self.view.h).max(0)
    }

    pub fn wheel(&mut self, lines: i32, step: i32) {
        self.scroll = (self.scroll - lines * step).clamp(0, self.most());
    }

    /// A press: on the scrollbar (held there), or on something that answers.
    pub fn press(&mut self, x: i32, y: i32) -> Option<XAct> {
        if self.bar.contains(x, y) && self.most() > 0 {
            let (top, height) = thumb(self.bar, self.scroll as f32, self.view.h as f32, self.content as f32);
            if y >= top && y < top + height {
                self.drag = Some(y - top);
            } else {
                let page = self.view.h * 9 / 10;
                self.scroll = (self.scroll + if y < top { -page } else { page }).clamp(0, self.most());
            }
            return None;
        }
        self.hits.at(x, y)
    }

    pub fn release(&mut self) {
        self.drag = None;
    }

    /// No scrollbar held: a press outside the card is a press of its own, not the end of a drag.
    pub fn drag_free(&self) -> bool {
        self.drag.is_none()
    }

    pub fn moved(&mut self, x: i32, y: i32) -> bool {
        if let Some(grip) = self.drag {
            let (_, height) = thumb(self.bar, 0.0, self.view.h as f32, self.content as f32);
            let room = (self.bar.h - height).max(1);
            let scroll = ((y - grip - self.bar.y) as f32 / room as f32 * self.most() as f32).round() as i32;
            self.scroll = scroll.clamp(0, self.most());
            return true;
        }
        let before = self.hits.hover.clone();
        let changed = self.hits.moved(x, y);
        if let Some(XAct::RomsAdd(id)) = self.hits.hover.clone().filter(|act| before.as_ref() != Some(act)) {
            self.gleam_on(&id);
        }
        changed
    }

    /// The hint of what is under the pointer.
    pub fn tip(&self, strings: &Strings) -> Option<String> {
        let key = match self.hits.hover.as_ref()? {
            XAct::RomsInfo => "roms_model_tip",
            XAct::RomsOpen => "open_folder",
            XAct::RomsAdd(_) => "roms_add_tip",
            XAct::RomsCreate => "roms_create_tip",
            XAct::RomsCopy => "firmware_copy_tip",
            _ => return None,
        };
        Some(strings.t(key))
    }

    /// `copy`: the BIOS files found are copied into the converter's folder; `may_add`: games may join the queue now.
    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32), strings: &Strings, copy: bool, may_add: bool) {
        self.hits.clear();
        let pal = p.pal;
        let t = |key: &str| strings.t(key);
        let height = p.px(640.0);
        let card = frame(p, size, 760.0, height, pal.panel);
        self.hits.card = card;
        let pad = p.px(20.0);
        let inner = card.inset(pad, pad);
        let (title, body, small) = (p.bold(12.0), p.ui(9.0), p.ui(8.0));
        let (line, small_line) = (p.text.line_height(body), p.text.line_height(small));
        let control = line + p.px(10.0);
        let ready = self.before.is_some();
        // the main folder
        p.text.draw(p.c, &t("roms_title"), inner.x, inner.y, title, pal.gold);
        let mut y = inner.y + p.text.line_height(title) + p.px(10.0);
        p.text.draw(p.c, &t("roms_root"), inner.x, y, small, pal.muted);
        if ready && !self.root.is_empty() && !self.root_ok {
            let words = t("roms_root_lost");
            let x = inner.right() - p.text.width(&words, small);
            p.text.draw(p.c, &words, x, y, small, pal.error);
        }
        y += small_line + p.px(3.0);
        let browse = t("browse");
        let choose_w = button_width(p, &browse);
        // the field, the folder shown in the file manager (Arthur, 16 December 2026), then « Choose… »
        let field = Rect::new(inner.x, y, inner.w - choose_w - control - p.px(16.0), control);
        let room = field.w - p.px(14.0);
        let shown = p.text.elide(&self.root, room, body);
        p.text_field(field, &shown, false, body, State::default(), None);
        let open = Rect::new(field.right() + p.px(8.0), y, control, control);
        let found = ready && !self.root.is_empty() && self.root_ok;
        p.button_face(open, Look::Plain, State { hover: self.hits.is(&XAct::RomsOpen), disabled: !found, ..State::default() });
        p.icon(Icon::Folder, if found { pal.text } else { pal.disabled }, p.px(16.0), false, open.centre());
        if found {
            self.hits.push(open, XAct::RomsOpen);
        }
        let rect = Rect::new(open.right() + p.px(8.0), y, choose_w, control);
        button(p, &mut self.hits, rect, &browse, XAct::RomsRoot, ready && self.root.is_empty(), !ready);
        y += control + p.px(12.0);
        // the model, optional, with its « i »
        let end = inner.x + p.text.draw(p.c, &t("roms_model"), inner.x, y, small, pal.muted);
        let mark = p.px(15.0);
        let info = Rect::new(end + p.px(6.0), y + (small_line - mark) / 2, mark, mark);
        p.note_mark(info, self.hits.is(&XAct::RomsInfo));
        let grown = p.px(4.0);
        self.hits.push(info.inset(-grown, -grown), XAct::RomsInfo);
        y += small_line + p.px(4.0);
        let mut x = inner.x;
        for (id, label) in &self.models {
            let w = button_width(p, label);
            let act = XAct::RomsModel(id.clone());
            let rect = Rect::new(x, y, w, control);
            button(p, &mut self.hits, rect, label, act, *id == self.model, false);
            x += w + p.px(8.0);
        }
        y += control + p.px(14.0);
        // the foot, from the bottom: the buttons, the BIOS box
        let foot = inner.bottom() - control;
        let check_h = line.max(p.px(15.0));
        let check_top = foot - p.px(12.0) - check_h;
        // the machines
        let folder_x = p.px(220.0);
        let bar_w = p.px(12.0);
        let browse_w = p.text.width(&browse, body) + p.px(18.0);
        let recomp = t("roms_recomp");
        let add_w = p.text.width(&recomp, p.bold(9.0)) + p.px(46.0);
        let right = inner.right() - bar_w - p.px(6.0);
        let buttons_x = right - add_w - p.px(6.0) - browse_w;
        let state_w = p.px(96.0);
        let state_x = buttons_x - state_w;
        for (key, at) in [("roms_machine", inner.x + p.px(4.0)), ("roms_folder", inner.x + folder_x), ("roms_state", state_x)] {
            p.text.draw(p.c, &t(key), at, y, small, pal.muted);
        }
        y += small_line + p.px(4.0);
        p.c.fill(Rect::new(inner.x, y, inner.w, 1), pal.subtle_border);
        y += 1;
        let row_h = control + p.px(6.0);
        self.view = Rect::new(inner.x, y, inner.w - bar_w, (check_top - p.px(12.0) - y).max(row_h));
        self.bar = Rect::new(inner.right() - bar_w, y, bar_w, self.view.h);
        // the machines by family, then maker, under their headings as in the menus (Arthur, 16 December 2026)
        let heading_h = small_line + p.px(8.0);
        let mut lines: Vec<(Option<(String, bool)>, usize)> = Vec::new();
        let mut last = ("", "");
        for (index, machine) in self.machines.iter().enumerate() {
            let here = (machine.family.as_str(), machine.maker.as_str());
            if !here.0.is_empty() && here.0 != last.0 {
                lines.push((Some((t(&format!("family_{}", here.0)), false)), index));
            }
            if !here.1.is_empty() && here != last {
                lines.push((Some((here.1.to_string(), true)), index));
            }
            last = here;
            lines.push((None, index));
        }
        let makers = self.machines.iter().any(|machine| !machine.maker.is_empty());
        self.content = lines.iter().map(|(heading, _)| if heading.is_some() { heading_h } else { row_h }).sum();
        self.scroll = self.scroll.clamp(0, self.most());
        let mut rows = Hits::default();
        rows.hover = self.hits.hover.clone();
        let view = self.view;
        let (text, icons, s) = (&mut *p.text, &mut *p.icons, p.s);
        p.c.clipped(view, |c| {
            let mut p = Paint { c, text, icons, pal, s };
            let mut top = view.y - self.scroll;
            for (heading, index) in &lines {
                let height = if heading.is_some() { heading_h } else { row_h };
                let here = top;
                top += height;
                if here + height <= view.y || here >= view.bottom() {
                    continue;
                }
                if let Some((words, maker)) = heading {
                    let (indent, ink) = if *maker { (p.px(12.0), pal.muted) } else { (p.px(4.0), pal.gold) };
                    p.text_left(Rect::new(view.x + indent, here + p.px(4.0), folder_x, small_line), words, small, ink);
                    continue;
                }
                let (index, top) = (*index, here);
                let machine = &self.machines[index];
                let row = Rect::new(view.x, top, view.w, row_h);
                if index % 2 == 1 {
                    p.c.fill(row, pal.odd_row);
                }
                let inset = p.px(4.0) + if makers { p.px(20.0) } else { 0 };
                let name_room = folder_x - inset - p.px(10.0);
                let shown = if machine.label.is_empty() { &machine.name } else { &machine.label };
                let name = p.text.elide(shown, name_room, body);
                p.text_left(Rect::new(row.x + inset, row.y, folder_x, row.h), &name, body, pal.text);
                let cell = Rect::new(row.x + folder_x, row.y + p.px(3.0), state_x - p.px(12.0) - row.x - folder_x, control);
                let room = cell.w - p.px(14.0);
                let folder = p.text.elide(&machine.folder, room, body);
                let act = XAct::RomsType(machine.id.clone());
                let state = State { hover: rows.is(&act), disabled: !self.root_ok, ..State::default() };
                match self.typing.as_mut().filter(|(id, _, _)| *id == machine.id) {
                    Some((_, text, editing)) => p.text_field(cell, text, false, body, state, Some(editing)),
                    None => p.text_field(cell, &folder, false, body, state, None),
                }
                if self.root_ok {
                    rows.push(cell, act);
                }
                let (state, ink) = match self.notes.get(&machine.id) {
                    Some(note) => (note.clone(), pal.gold),
                    None if machine.exists => (t("roms_found"), pal.success),
                    None if machine.folder.is_empty() => (t("roms_unset"), pal.disabled),
                    None => (t("roms_missing"), pal.muted),
                };
                let room = state_w - p.px(8.0);
                let state = p.text.elide(&state, room, body);
                p.text_left(Rect::new(state_x, row.y, state_w, row.h), &state, body, ink);
                let rect = Rect::new(buttons_x, cell.y, browse_w, control);
                button(&mut p, &mut rows, rect, &browse, XAct::RomsBrowse(machine.id.clone()), false, !self.root_ok);
                let add = Rect::new(right - add_w, cell.y, add_w, control);
                let (act, enabled) = (XAct::RomsAdd(machine.id.clone()), machine.exists && may_add);
                p.button_face(add, Look::Primary, State { hover: rows.is(&act), disabled: !enabled, ..State::default() });
                if let Some((_, since)) = self.gleam.as_ref().filter(|(id, _)| enabled && *id == machine.id) {
                    gleam(p.c, add, since.elapsed().as_secs_f32() / GLEAM, pal.gold_hover);
                }
                let ink = if enabled { pal.gold_text } else { pal.disabled };
                let icon = p.px(16.0);
                p.icon(Icon::AddRoms, ink, icon, false, (add.x + p.px(10.0) + icon / 2, add.centre().1));
                p.text_left(Rect::new(add.x + p.px(32.0), add.y, add.w - p.px(34.0), add.h), &recomp, p.bold(9.0), ink);
                if enabled {
                    rows.push(add, act);
                }
            }
        });
        rows.retain_inside(view);
        self.hits.join(rows);
        if self.content > view.h {
            p.scrollbar(self.bar, self.scroll as f32, view.h as f32, self.content as f32, self.drag.is_some());
        }
        // the BIOS box and what the last order did
        let label = t("firmware_copy");
        let w = p.px(24.0) + p.text.width(&label, body);
        let check = Rect::new(inner.x, check_top, w.min(inner.w), check_h);
        p.check_box(check, &label, copy, body, State { hover: self.hits.is(&XAct::RomsCopy), ..State::default() });
        self.hits.push(check, XAct::RomsCopy);
        if !self.message.is_empty() {
            let room = (inner.right() - check.right() - p.px(16.0)).max(0);
            let message = p.text.elide(&self.message, room, small);
            let x = inner.right() - p.text.width(&message, small);
            p.text.draw(p.c, &message, x, check.y + (check.h - small_line) / 2, small, pal.gold);
        }
        let words = t("roms_bios");
        let w = button_width(p, &words);
        button(p, &mut self.hits, Rect::new(inner.x, foot, w, control), &words, XAct::RomsBios, false, !ready);
        let missing = self.missing().len();
        if missing > 0 {
            let words = strings.f("roms_create", &[("count", missing.into())]);
            let rect = Rect::new(inner.x + w + p.px(8.0), foot, button_width(p, &words), control);
            button(p, &mut self.hits, rect, &words, XAct::RomsCreate, false, false);
        }
        buttons_right(p, &mut self.hits, inner.right(), foot, control,
                      &[(t("roms_save"), XAct::RomsSave, true, !ready), (t("knowledge_cancel"), XAct::RomsCancel, false, false)]);
    }
}

/// A slanted band of light crossing a gold button from left to right, `at` from 0 to 1.
fn gleam(c: &mut crate::gfx::Canvas, rect: Rect, at: f32, gold: crate::theme::Rgb) {
    if !(0.0..1.0).contains(&at) {
        return;
    }
    let inner = rect.inset(2, 2);
    let band = (inner.h as f32 * 0.9) as i32;
    let start = inner.x - band - inner.h / 2 + ((inner.w + 2 * band + inner.h) as f32 * at) as i32;
    for row in 0..inner.h {
        let x = start + (inner.h - row) / 2;
        for (part, strength) in [(0, 0.35), (1, 0.7), (2, 0.35)] {
            let piece = Rect::new(x + part * band / 3, inner.y + row, band / 3, 1).intersect(inner);
            if !piece.is_empty() {
                c.fill(piece, crate::theme::mix(gold, 0xffffff, strength));
            }
        }
    }
}

#[cfg(test)]
impl Roms {
    /// A name under the fingers, for the pictures (preview.rs).
    pub fn typing_for_preview(&mut self, id: &str, name: &str) {
        self.type_in(id);
        if let Some((_, text, editing)) = &mut self.typing {
            editing.insert(text, name);
        }
    }
}

impl App {
    /// The sheet while it is open, under whatever panel covers it.
    fn roms(&mut self) -> Option<&mut Roms> {
        self.ui.extras.panels.iter_mut().rev().find_map(|panel| match panel {
            Panel::Roms(roms) => Some(&mut **roms),
            _ => None,
        })
    }

    fn roms_close(&mut self) {
        if self.roms().is_some_and(|roms| roms.joined) {
            self.ui.games.open = false;         // asked from the Play view too: the games added are in the queue
        }
        self.ui.extras.panels.retain(|panel| !matches!(panel, Panel::Roms(_)));
        self.ui.tooltip = None;
    }

    pub(crate) fn roms_open(&mut self) {
        self.ui.extras.panels.push(Panel::Roms(Box::default()));
        self.x_request("rom_library", Json::Obj(Vec::new()), XPending::Roms);
    }

    fn roms_set(&mut self, fields: Json) {
        if let Some(roms) = self.roms() {
            roms.changed = true;
            roms.named.extend(fields.get("folders").obj().iter().map(|(id, _)| id.clone()));
        }
        self.x_request("rom_library_set", fields, XPending::Roms);
    }

    /// The state after the opening, a change or a creation.
    pub(crate) fn roms_answer(&mut self, answer: &Json, error: Option<String>) {
        let failed = answer.get("failed").arr().len();
        let failure = if failed > 0 { self.ui.strings.f("roms_create_failed", &[("count", failed.into())]) } else { String::new() };
        if let Some(error) = error {
            // without a first answer there is nothing to show; a name refused after Save is said all the same
            if self.roms().is_some_and(|roms| roms.before.is_none()) {
                self.roms_close();
            }
            self.message(error);
            return;
        }
        let Some(roms) = self.roms() else { return };
        roms.take(answer);
        roms.message = failure;
    }

    /// The main folder was chosen in the picker.
    pub(crate) fn roms_root_picked(&mut self, paths: Vec<String>) {
        if let Some(root) = paths.into_iter().next() {
            self.roms_set(obj([("root", root.into())]));
        }
    }

    /// A press in the sheet: a name being typed ends there, set unless the press is Cancel.
    pub(crate) fn roms_pressed(&mut self, act: &Option<XAct>) {
        let same = matches!(act, Some(XAct::RomsType(id)) if self.roms().is_some_and(|roms| roms.typing_in(id)));
        if *act != Some(XAct::RomsCancel) && !same {
            self.roms_typed();
        }
    }

    fn roms_typed(&mut self) {
        if let Some((id, name)) = self.roms().and_then(|roms| roms.typed()) {
            self.roms_set(obj([("folders", Json::Obj(vec![(id, name.into())]))]));
        }
    }

    /// A key for the name being typed, else Escape, which is Cancel.
    pub(crate) fn roms_key(&mut self, key: &Key, typed: Option<&str>) {
        let (control, shift) = (self.mods.control_key() || self.mods.super_key(), self.mods.shift_key());
        let escape = matches!(key, Key::Named(NamedKey::Escape));
        let Some(roms) = self.roms() else { return };
        let Some((_, text, editing)) = &mut roms.typing else {
            if escape {
                self.roms_act(XAct::RomsCancel);
            }
            return;
        };
        match editing.key(text, key, typed, control, shift, false) {
            Edit::Done if escape => roms.typing = None,
            Edit::Done | Edit::Next(_) => self.roms_typed(),
            Edit::Paste => self.x_request("clipboard_get", Json::Obj(Vec::new()), XPending::RomsPaste),
            Edit::Copy(chosen) => self.request("clipboard_set", obj([("text", chosen.into())]), Pending::Ignore),
            Edit::Nothing | Edit::Changed | Edit::Moved => {}
        }
    }

    pub(crate) fn roms_paste(&mut self, pasted: &str) {
        let pasted: String = pasted.trim().chars().filter(|c| !c.is_control()).collect();
        if let Some((_, text, editing)) = self.roms().and_then(|roms| roms.typing.as_mut()) {
            editing.insert(text, &pasted);
        }
    }

    pub(crate) fn roms_act(&mut self, act: XAct) {
        match act {
            XAct::RomsType(id) => {
                if let Some(roms) = self.roms() {
                    roms.type_in(&id);
                }
            }
            XAct::RomsOpen => {
                if let Some(root) = self.roms().filter(|roms| roms.root_ok).map(|roms| roms.root.clone()) {
                    crate::local::open_folder(std::path::Path::new(&root));
                }
            }
            XAct::RomsRoot => {
                let ui = &self.ui;
                let words = PickerWords {
                    title: ui.tr("roms_root"), choose: ui.tr("picker_choose"), cancel: ui.tr("picker_cancel"),
                    all_files: ui.tr("picker_all_files"), rom_files: ui.tr("picker_all_files"),
                };
                // a folder that did not answer is not where the picker starts
                let root = self.roms().filter(|roms| roms.root_ok).map(|roms| roms.root.clone());
                let start = root.unwrap_or_else(|| self.home_dir.clone());
                self.ui.picker_for = Some("rom_root".into());
                self.show_picker(Picker::new(true, words, start.clone(), Vec::new()), start);
            }
            XAct::RomsModel(id) => {
                if let Some(model) = self.roms().map(|roms| roms.model_clicked(&id)) {
                    self.roms_set(obj([("model", model.into())]));
                }
            }
            XAct::RomsInfo => {
                let text = self.ui.tr("roms_model_tip");
                self.ui.tooltip = Some((text, self.mouse));
            }
            XAct::RomsBrowse(id) => self.x_request("rom_library_list", Json::Obj(Vec::new()), XPending::RomsList(id)),
            XAct::RomsFolder(index) => self.roms_folder(index),
            XAct::RomsAdd(id) => {
                if self.ui.may_add() {
                    if let Some(roms) = self.roms() {
                        roms.gleam_on(&id);
                    }
                    self.x_request("rom_library_add", obj([("system", id.clone().into())]), XPending::RomsAdd(id));
                }
            }
            XAct::RomsCreate => {
                let missing = self.roms().map(|roms| roms.missing()).unwrap_or_default();
                if !missing.is_empty() {
                    self.x_request("rom_library_create", obj([("ids", missing.into())]), XPending::Roms);
                }
            }
            XAct::RomsCopy => self.ui.options.firmware_in_place = !self.ui.options.firmware_in_place,
            XAct::RomsBios if self.ui.options_open => self.firmware_pick(),
            // the paths already set are read first: the search shows them, and what it finds is saved beside them
            XAct::RomsBios => self.x_request("options", Json::Obj(Vec::new()), XPending::RomsOptions),
            XAct::RomsCancel => {
                if let Some(undo) = self.roms().and_then(|roms| roms.undo()) {
                    self.request("rom_library_set", undo, Pending::Ignore);
                }
                self.roms_close();
            }
            XAct::RomsSave => self.roms_close(),
            _ => {}
        }
    }

    /// The main folder's folders: the list of one machine, under its button.
    pub(crate) fn roms_listed(&mut self, id: String, answer: &Json, error: Option<String>) {
        if let Some(error) = error {
            self.message(error);
            return;
        }
        let folders: Vec<String> = answer.get("folders").arr().iter().map(|name| name.str().to_string()).collect();
        let empty = self.ui.tr("roms_no_folder");
        let Some(roms) = self.roms() else { return };
        let entries = roms.entries(&id, &folders);
        if entries.is_empty() {
            roms.message = empty;
            return;
        }
        let Some(machine) = roms.machine(&id).cloned() else { return };
        // its button may have scrolled away meanwhile
        let Some(anchor) = roms.hits.rect_of(&XAct::RomsBrowse(id.clone())) else { return };
        let chosen = entries.iter().position(|entry| matches!(entry, Entry::Folder(name) if machine.exists && *name == machine.folder)).unwrap_or(0);
        roms.list = Some((id, entries.clone()));
        let labels = entries.into_iter().map(|entry| match entry {
            Entry::Default => self.ui.tr("roms_default"),
            Entry::Create => self.ui.strings.f("roms_new", &[("name", Arg::S(machine.folder.clone()))]),
            Entry::Folder(name) => name,
        }).collect();
        self.ui.tooltip = None;
        self.ui.overlay = Some(Overlay::Dropdown(Dropdown::new(anchor, labels, chosen, |index| Action::Extra(XAct::RomsFolder(index)))));
    }

    fn roms_folder(&mut self, index: usize) {
        let Some((id, entries)) = self.roms().and_then(|roms| roms.list.take()) else { return };
        let name = match entries.into_iter().nth(index) {
            Some(Entry::Folder(name)) => name,
            Some(Entry::Default) => String::new(),
            Some(Entry::Create) => {
                self.x_request("rom_library_create", obj([("ids", vec![id].into())]), XPending::Roms);
                return;
            }
            None => return,
        };
        self.roms_set(obj([("folders", Json::Obj(vec![(id, name.into())]))]));
    }

    /// A machine's games were asked for: they join the queue as the converter reads them.
    pub(crate) fn roms_added(&mut self, id: String, answer: &Json, error: Option<String>) {
        if let Some(error) = error {
            self.message(error);
            return;
        }
        let note = self.ui.tr(if answer.get("count").num() > 0.0 { "roms_added" } else { "roms_no_games" });
        if let Some(roms) = self.roms() {
            roms.notes.insert(id, note);
            roms.joined |= answer.get("count").num() > 0.0;
        }
    }

    /// The BIOS search found what to use while Options are closed: the paths are saved as that page would.
    pub(crate) fn roms_bios_found(&mut self, count: usize) {
        let values = self.ui.options.to_json();
        self.x_request("save_options", obj([("values", values)]), XPending::RomsSaved(count));
    }

    pub(crate) fn roms_bios_saved(&mut self, count: usize, error: Option<String>) {
        if let Some(error) = error {
            self.message(error);
            return;
        }
        let text = self.ui.strings.f("roms_bios_done", &[("count", count.into())]);
        if let Some(roms) = self.roms() {
            roms.message = text;
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn state(model: &str, gb: &str) -> Json {
        Json::parse(&format!(r#"{{"root":"D:/Retro","root_ok":true,"model":"{model}","models":[{{"id":"batocera","label":"Batocera"}}],
            "machines":[{{"id":"snes","name":"Super Nintendo","folder":"snes","custom":false,"exists":false}},
                        {{"id":"gb","name":"Game Boy","folder":"{gb}","custom":{},"exists":true}},
                        {{"id":"cdi","name":"CD-i","folder":"","custom":false,"exists":false}}]}}"#, gb != "gb")).unwrap()
    }

    #[test]
    fn a_click_on_the_chosen_model_takes_it_away() {
        let mut roms = Roms::default();
        roms.take(&state("", "gb"));
        assert_eq!(roms.model_clicked("batocera"), "batocera");
        roms.take(&state("batocera", "gb"));
        assert_eq!(roms.model_clicked("batocera"), "");
    }

    #[test]
    fn cancel_puts_back_what_the_sheet_opened_with() {
        let mut roms = Roms::default();
        assert!(roms.undo().is_none(), "nothing read yet");
        roms.take(&state("", "gb"));
        assert!(roms.undo().is_none(), "nothing changed");
        roms.take(&state("batocera", "handheld"));
        (roms.changed, roms.named) = (true, ["gb".to_string()].into());
        let undo = roms.undo().expect("a change to put back");
        assert_eq!((undo.get("root").str(), undo.get("model").str()), ("D:/Retro", ""));
        assert_eq!(undo.get("folders").obj().len(), 1);
        assert_eq!(undo.get("folders").get("gb").opt_str(), Some(""), "a folder named since is cleared, never frozen");
    }

    #[test]
    fn a_typed_name_is_set_and_a_models_name_left_alone_is_not() {
        let mut roms = Roms::default();
        roms.take(&state("batocera", "gb"));
        roms.type_in("snes");
        assert_eq!(roms.typed(), None, "the model's own name is not the player's");
        roms.type_in("cdi");
        let (_, text, editing) = roms.typing.as_mut().expect("a machine without a folder is typed too");
        editing.insert(text, " Mes CD-i ");
        roms.type_in("cdi");
        assert_eq!(roms.typed(), Some(("cdi".into(), "Mes CD-i".into())));
        assert!(roms.typing.is_none());
        roms.type_in("gb");
        let (_, text, editing) = roms.typing.as_mut().unwrap();
        editing.insert(text, "");
        assert_eq!(roms.typed(), Some(("gb".into(), String::new())), "an emptied name is cleared");
    }

    #[test]
    fn only_a_named_folder_that_is_not_there_is_created() {
        let mut roms = Roms::default();
        roms.take(&state("batocera", "gb"));
        assert_eq!(roms.missing(), vec!["snes".to_string()]);
        assert_eq!(roms.entries("snes", &["nes".into()]), vec![Entry::Create, Entry::Folder("nes".into())]);
        assert_eq!(roms.entries("cdi", &["nes".into()]), vec![Entry::Folder("nes".into())]);
        roms.take(&state("batocera", "handheld"));
        assert_eq!(roms.entries("gb", &[]), vec![Entry::Default]);
        roms.root_ok = false;
        assert!(roms.missing().is_empty(), "nothing is created under a folder that cannot be read");
    }
}
