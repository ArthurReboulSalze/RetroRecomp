//! The Options page placed (options.rs draws it): the list of the parts on the left, the panel of the one chosen on the right
//! (Arthur, 23 December 2026; three columns before). The panel has a fixed heading, the machines' list in the Machines part's,
//! and scrolls under it when it is taller than the window. Its controls stand in two halves where that reads well, each half's
//! labels sharing one width so that the controls line up.

use crate::app::Ui;
use crate::gfx::Rect;
use crate::i18n::{Arg, Strings};
use crate::options::{space_words, Act, Column, Kind, Opt, OptKind, Part, Pick, Placed, Widget, CORNERS, SAVED_THEME, STYLE};
use crate::paint::Scale;
use crate::text::{Style, Text};
use crate::theme::WindowStyle;

const GAP: f32 = 8.0;
const PAD: f32 = 10.0;
const NOTE: f32 = 16.0;
const CHECK: f32 = 15.0;
/// The parts' list: the room around it, and where a part's name starts, after its picture. The panel's title, in points.
const LIST_PAD: f32 = 6.0;
pub const PART_TEXT: f32 = 46.0;
pub const TITLE: f32 = 12.0;
/// The room between the two halves of a panel, and the widest a panel's contents go: a large window leaves the rest free.
const HALVES: f32 = 32.0;
const WIDEST: f32 = 1040.0;
/// A path's field at its widest, and at its least before its button goes to the next line.
const FIELD_MOST: f32 = 460.0;
const FIELD_LEAST: f32 = 150.0;

/// A piece of a line of controls.
enum Piece {
    Label(String),
    Note(String),
    Button(Act, String, bool, Option<String>),
    Choice(Pick, Vec<String>, usize, bool, Option<String>),
    Field(String, bool, bool, Option<String>),
    Number(String, i64, i64, i64, bool, Option<String>),
    Spinner,
    /// A square button with a picture: what it does, its picture, enabled, its tip.
    Icon(Act, crate::icons::Icon, bool, Option<String>),
}

struct Flow<'a> {
    modern: bool,
    text: &'a mut Text,
    s: Scale,
    style: Style,
    line: i32,
    control: i32,
    left: i32,
    right: i32,
    y: i32,
    widgets: Vec<Widget>,
    sections: Vec<(usize, i32, i32, i32)>,
}

impl Flow<'_> {
    fn px(&self, value: f32) -> i32 {
        self.s.px(value)
    }

    fn push(&mut self, rect: Rect, kind: Kind, enabled: bool, tip: Option<String>) {
        self.widgets.push(Widget { rect, kind, enabled, tip });
    }

    fn space(&mut self, value: f32) {
        self.y += self.px(value);
    }

    fn paragraph(&mut self, words: &str, muted: bool) {
        if words.trim().is_empty() {
            return;
        }
        let room = self.right - self.left;
        let lines = self.text.wrap(words, room, self.style);
        let h = lines.len() as i32 * self.line;
        self.push(Rect::new(self.left, self.y, room, h), Kind::Text { lines, muted }, true, None);
        self.y += h + self.px(GAP);
    }

    /// A label, then a slider taking the rest of its line, then an « i » when `note` is given (17 December 2026).
    fn slider(&mut self, key: &str, label: String, (least, most): (i64, i64), enabled: bool, tip: Option<String>,
              note: Option<String>) {
        let note_w = if note.is_some() { self.px(NOTE + GAP) } else { 0 };
        let room = self.right - self.left;
        let label_w = self.text.width(&label, self.style).min(room / 2);
        let h = self.control;
        self.push(Rect::new(self.left, self.y, label_w, h), Kind::Text { lines: vec![label], muted: false }, true, None);
        let x = self.left + label_w + self.px(14.0);
        self.push(Rect::new(x, self.y, self.right - x - note_w, h), Kind::Slider { key: key.to_string(), least, most }, enabled, tip);
        if let Some(note) = note {
            let size = self.px(NOTE);
            self.push(Rect::new(self.right - size, self.y + (h - size) / 2, size, size), Kind::Note, true, Some(note));
        }
        self.y += h + self.px(GAP);
    }

    /// A check box (its label wrapped beside it), with an « i » after it when `note` is given.
    fn check(&mut self, key: &str, label: String, enabled: bool, tip: Option<String>, note: Option<String>, indent: f32) {
        let x = self.left + self.px(indent);
        let note_w = if note.is_some() { self.px(NOTE + GAP) } else { 0 };
        let room = self.right - x - self.px(CHECK + 7.0) - note_w;
        let lines = self.text.wrap(&label, room.max(self.px(40.0)), self.style);
        let widest = lines.iter().map(|line| self.text.width(line, self.style)).max().unwrap_or(0);
        let h = (lines.len() as i32 * self.line).max(self.px(CHECK));
        let w = self.px(CHECK + 7.0) + widest;
        self.push(Rect::new(x, self.y, w, h), Kind::Check { key: key.to_string(), label: lines }, enabled, tip);
        if let Some(note) = note {
            let size = self.px(NOTE);
            let top = self.y + (self.line.max(self.px(CHECK)) - size) / 2;
            self.push(Rect::new(x + w + self.px(GAP), top, size, size), Kind::Note, true, Some(note));
        }
        self.y += h + self.px(GAP);
    }

    /// Two groups side by side, both from here down; one under the other when there is no room for two.
    fn halves(&mut self, first: impl FnOnce(&mut Self), second: impl FnOnce(&mut Self)) {
        let (left, right, top) = (self.left, self.right, self.y);
        let half = (right - left - self.px(HALVES)) / 2;
        // (« Moderne » writes larger, beside its own bar: one under the other sooner, so that no name is cut)
        if half < self.px(if self.modern { 400.0 } else { 240.0 }) {
            first(self);
            second(self);
            return;
        }
        self.right = left + half;
        first(self);
        let bottom = std::mem::replace(&mut self.y, top);
        (self.left, self.right) = (right - half, right);
        second(self);
        (self.left, self.y) = (left, self.y.max(bottom));
    }

    /// The width of a list: its longest entry and its arrow.
    fn choice_width(&mut self, entries: &[String]) -> i32 {
        let widest = entries.iter().map(|entry| self.text.width(entry, self.style)).max().unwrap_or(0);
        (widest + self.px(34.0)).max(self.px(70.0))
    }

    /// Labels and their controls, one row each, the controls lined up after the widest label; a label wraps rather than cut a
    /// control.
    fn rows(&mut self, rows: Vec<(String, Vec<Piece>)>) {
        let room = self.right - self.left;
        let controls = rows.iter().map(|(_, pieces)| pieces.iter().map(|piece| self.px(GAP) + match piece {
            Piece::Choice(_, entries, _, _, _) => self.choice_width(entries),
            Piece::Number(..) => self.px(84.0),
            _ => self.px(NOTE),
        }).sum::<i32>()).max().unwrap_or(0);
        let most = (room - controls - self.px(6.0)).max(room * 2 / 5);
        let widest = rows.iter().map(|(label, _)| self.text.width(label, self.style)).max().unwrap_or(0).min(most);
        let left = self.left;
        for (label, pieces) in rows {
            let lines = self.text.wrap(&label, widest, self.style);
            let (top, h) = (self.y, (lines.len() as i32 * self.line).max(self.control));
            self.push(Rect::new(left, top, widest, h), Kind::Text { lines, muted: false }, true, None);
            self.left = left + widest + self.px(14.0);
            self.y += (h - self.control) / 2;
            self.line(pieces);
            self.left = left;
            self.y = self.y.max(top + h + self.px(GAP));
        }
    }

    /// Controls side by side, wrapped to the next line when one does not fit; a field takes what the ones after it leave.
    fn line(&mut self, pieces: Vec<Piece>) {
        let gap = self.px(GAP);
        let mut x = self.left;
        let mut bottom = self.y;
        let room = self.right - self.left;
        // the square buttons after a list stay on its line: the list gives them its room (the theme's disk and cross)
        let icons = pieces.iter().filter(|piece| matches!(piece, Piece::Icon(..))).count() as i32;
        // what stands after a field on its line: its buttons
        let after: i32 = pieces.iter().map(|piece| match piece {
            Piece::Button(_, label, _, _) => self.text.width(label, self.style) + self.px(24.0) + gap,
            Piece::Note(_) => self.px(NOTE) + gap,
            _ => 0,
        }).sum();
        for piece in pieces {
            let (w, h) = match &piece {
                Piece::Label(words) => (self.text.width(words, self.style).min(room), self.control),
                Piece::Note(_) => (self.px(NOTE), self.control),
                Piece::Button(_, label, _, _) => ((self.text.width(label, self.style) + self.px(24.0)).min(room), self.control),
                Piece::Choice(_, entries, _, _, _) => {
                    let w = self.choice_width(entries).min(room);
                    let left = self.right - x - icons * (self.control + gap);
                    (if icons > 0 { w.min(left.max(self.px(70.0))) } else { w }, self.control)
                }
                Piece::Field(..) => {
                    let beside = self.right - x - after;
                    (if beside >= self.px(FIELD_LEAST) { beside } else { room }.min(self.px(FIELD_MOST)), self.control)
                }
                Piece::Number(..) => (self.px(84.0).min(room), self.control),
                Piece::Spinner | Piece::Icon(..) => (self.control, self.control),
            };
            if x > self.left && x + w > self.right {
                x = self.left;
                self.y = bottom + self.px(6.0);
            }
            let rect = Rect::new(x, self.y, w, h);
            match piece {
                Piece::Label(words) => {
                    let words = self.text.elide(&words, w, self.style);
                    self.push(rect, Kind::Text { lines: vec![words], muted: false }, true, None);
                }
                Piece::Note(tip) => {
                    let size = self.px(NOTE);
                    self.push(Rect::new(x, self.y + (h - size) / 2, size, size), Kind::Note, true, Some(tip));
                }
                Piece::Button(act, label, enabled, tip) => self.push(rect, Kind::Button { act, label }, enabled, tip),
                Piece::Choice(pick, entries, chosen, enabled, tip) => self.push(rect, Kind::Choice { pick, entries, chosen }, enabled, tip),
                Piece::Field(key, secret, enabled, tip) => self.push(rect, Kind::Field { key, secret }, enabled, tip),
                Piece::Number(key, least, most, empty, enabled, tip) => self.push(rect, Kind::Number { key, least, most, empty }, enabled, tip),
                Piece::Spinner => self.push(rect, Kind::Spinner, true, None),
                Piece::Icon(act, icon, enabled, tip) => self.push(rect, Kind::Icon { act, icon }, enabled, tip),
            }
            x += w + gap;
            bottom = bottom.max(self.y + h);
        }
        self.y = bottom + self.px(GAP);
    }

    /// A framed section with a title; its content is indented until `end`.
    fn section(&mut self, title: String) {
        let index = self.widgets.len();
        self.sections.push((index, self.y, self.left, self.right));
        self.push(Rect::default(), Kind::Section(title), true, None);
        self.y += self.line / 2 + self.px(12.0);
        self.left += self.px(PAD);
        self.right -= self.px(PAD);
    }

    fn end(&mut self) {
        let Some((index, top, left, right)) = self.sections.pop() else { return };
        self.y = self.y - self.px(GAP) + self.px(PAD);
        self.widgets[index].rect = Rect::new(left, top, right - left, self.y - top);
        self.left = left;
        self.right = right;
        self.y += self.px(14.0);
    }
}

fn tip(strings: &Strings, key: &str) -> Option<String> {
    (!key.is_empty() && strings.has(key)).then(|| strings.t(key))
}

/// The entries of a list of values and the chosen one.
fn entries(values: &[String], words: impl Fn(&str) -> String, chosen: &str) -> (Vec<String>, usize) {
    (values.iter().map(|value| words(value)).collect(), values.iter().position(|value| value == chosen).unwrap_or(0))
}

/// Place the page in `area` (the room under the toolbar).
pub fn build(ui: &Ui, text: &mut Text, s: Scale, area: Rect) -> Placed {
    let style = crate::paint::body_style(s, ui.modern());
    let line = text.line_height(style);
    let control = line + s.px(10.0);
    let foot = control + s.px(12.0);
    let top = area.y + s.px(6.0);
    let height = (area.h - foot - s.px(6.0)).max(s.px(100.0));
    let o = &ui.options;
    let mut stays: Vec<Widget> = Vec::new();
    // the list: every part, as wide as its longest name in the language; the lines closer in a small window
    let names = Part::ALL.map(|part| ui.strings.t(part.name()));
    let widest = names.iter().map(|name| text.width(name, Style { bold: true, ..style })).max().unwrap_or(0);
    let list_w = (widest + s.px(PART_TEXT + 22.0)).clamp(s.px(176.0), s.px(250.0));
    let row = s.px(40.0).min((height - 2 * s.px(LIST_PAD)) / Part::ALL.len() as i32);
    for (index, (part, name)) in Part::ALL.into_iter().zip(names).enumerate() {
        let rect = Rect::new(area.x + s.px(LIST_PAD), top + s.px(LIST_PAD) + index as i32 * row, list_w - 2 * s.px(LIST_PAD), row - s.px(2.0));
        stays.push(Widget { rect, kind: Kind::Part { part, name }, enabled: true, tip: None });
    }
    let list = Rect::new(area.x, top, list_w, height);
    let panel = Rect::new(list.right() + s.px(10.0), top, area.right() - list.right() - s.px(10.0), height);
    // the heading: the part's title, and in Machines the list of them; it stays while the panel scrolls
    let heading_h = control + s.px(16.0);
    let left = panel.x + s.px(18.0);
    let title = ui.strings.t(o.part.title());
    let title_style = Style::bold(s.pt(TITLE));
    let title_w = text.width(&title, title_style).min(panel.w - s.px(36.0));
    stays.push(Widget { rect: Rect::new(left, panel.y + s.px(8.0), title_w, control), kind: Kind::Title(title), enabled: true, tip: None });
    let mut flow = Flow { text: &mut *text, s, style, line, control, left: left + title_w + s.px(18.0), right: panel.right() - s.px(18.0),
                          y: panel.y + s.px(8.0), widgets: stays, sections: Vec::new(), modern: ui.modern() };
    if o.part == Part::Machines {
        let titles: Vec<String> = o.machines.iter().map(|machine| machine.title(&ui.strings)).collect();
        let chosen = o.machines.iter().position(|machine| machine.id == o.machine).unwrap_or(0);
        let note = o.current().map(|machine| ui.strings.t(&machine.note)).unwrap_or_default();
        flow.line(vec![Piece::Choice(Pick::Machine, titles, chosen, true, None), Piece::Note(note)]);
    }
    let close_label = ui.strings.t("close_options");
    let close_w = (flow.text.width(&close_label, style) + s.px(40.0)).max(s.px(200.0)).min(area.w);
    flow.push(Rect::new(area.right() - close_w, area.bottom() - foot + s.px(8.0), close_w, control), Kind::Button { act: Act::Close, label: close_label },
              true, None);
    let stays = flow.widgets;
    // the panel's contents, scrolling under the heading
    let view = Rect::new(panel.x + 1, panel.y + heading_h, panel.w - 2, panel.h - heading_h - s.px(4.0));
    let bar_w = s.px(10.0);
    let right = (view.right() - bar_w - s.px(12.0)).min(left + s.px(WIDEST));
    let mut flow = Flow { text, s, style, line, control, left, right, y: view.y + s.px(10.0), widgets: Vec::new(), sections: Vec::new(), modern: ui.modern() };
    match o.part {
        Part::General => general(ui, &mut flow),
        Part::Firmware => firmware(ui, &mut flow),
        Part::Conversion => conversion(ui, &mut flow),
        Part::Appearance => appearance(ui, &mut flow),
        Part::BoxArt => box_art(ui, &mut flow),
        Part::Machines => machine_page(ui, &mut flow),
        Part::DiskSpace => disk_space(ui, &mut flow),
        Part::Account => account(ui, &mut flow),
    }
    // to the last thing placed, a little air under it: no scrollbar for the room kept before a next one
    let last = flow.widgets.iter().map(|widget| widget.rect.bottom()).max().unwrap_or(view.y);
    let content = last + s.px(5.0) - view.y;
    let bar = Rect::new(view.right() - bar_w - s.px(2.0), view.y + 2, bar_w, view.h - 4);
    Placed { list, panel, heading_h, columns: vec![
        Column { view, content, widgets: flow.widgets, bar, scrolls: content > view.h },
        Column { view: area, content: 0, widgets: stays, bar: Rect::default(), scrolls: false },
    ] }
}

/// General, in four framed groups (Arthur, 23 December 2026): where games go and what is written there, what a start does, the
/// front-end, the window itself.
fn general(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    let custom = o.flag("custom_output");
    let checks = |f: &mut Flow, keys: &[&str]| {
        for key in keys {
            f.check(key, t(key), free, tip(&ui.strings, &format!("tip_{key}")), None, 0.0);
        }
    };
    f.halves(|f| {
        f.section(t("options_folders"));
        f.paragraph(&t("output"), false);
        checks(f, &["custom_output"]);
        f.line(vec![Piece::Field("output".into(), false, custom && free, tip(&ui.strings, "tip_output")),
                    Piece::Button(Act::BrowseOutput, t("browse"), custom && free, tip(&ui.strings, "tip_output"))]);
        // the ROM folders beside the games folder: the entry under the machine list alone was not found (Arthur, 14 Dec 2026)
        f.line(vec![Piece::Button(Act::RomFolders, t("roms_title"), free, tip(&ui.strings, "tip_rom_folders"))]);
        checks(f, &["write_gamelist"]);
        f.line(vec![Piece::Button(Act::WriteGamelist, t("write_gamelist_now"), free, tip(&ui.strings, "tip_write_gamelist"))]);
        checks(f, &["folder_icons"]);
        f.end();
        f.section(t("options_window"));
        // the same list as at the foot of the main window (Arthur, 14 Dec 2026)
        let chosen = ui.languages.iter().position(|(code, _)| *code == ui.language).unwrap_or(0);
        let names = ui.languages.iter().map(|(_, name)| name.clone()).collect();
        f.rows(vec![(t("language"), vec![Piece::Choice(Pick::Language, names, chosen, free, tip(&ui.strings, "tip_language"))])]);
        checks(f, &["internet_warning", "show_tips"]);
        f.end();
    }, |f| {
        f.section(t("options_startup"));
        checks(f, &["load_roms_at_start", "restore_queue_at_start", "use_shared_base", "startup_update_check", "beta_channel"]);
        f.line(vec![Piece::Button(Act::Setup, t("setup_again"), free, tip(&ui.strings, "tip_setup_again"))]);
        f.end();
        f.section(t("front_end"));
        checks(f, &["start_front_end"]);
        f.check("start_front_end_fullscreen", t("start_front_end_fullscreen"), free && o.flag("start_front_end"),
                tip(&ui.strings, "tip_start_front_end_fullscreen"), None, 24.0);
        let (menus, menu) = entries(&o.menus, |menu| t(&format!("front_end_menu_{menu}")), o.text("front_end_menu"));
        let (lights, light) = entries(&o.pad_lights, |light| t(&format!("pad_light_{light}")), o.text("pad_light"));
        f.rows(vec![
            (t("front_end_menu_style"), vec![Piece::Choice(Pick::Value("front_end_menu".into(), o.menus.clone()), menus, menu, free,
                                                           tip(&ui.strings, "tip_front_end_menu_style"))]),
            (t("pad_light"), vec![Piece::Choice(Pick::Value("pad_light".into(), o.pad_lights.clone()), lights, light, free, tip(&ui.strings, "tip_pad_light"))]),
        ]);
        f.end();
    });
}

/// The search of the firmware in a folder; what it does is said in full, there is room for it.
fn firmware(ui: &Ui, f: &mut Flow) {
    let t = |key: &str| ui.strings.t(key);
    let right = f.right;
    f.right = right.min(f.left + f.px(620.0));
    f.paragraph(&t("firmware_search_explain"), false);
    f.space(4.0);
    f.line(vec![Piece::Button(Act::FirmwareSearch, t("firmware_search"), !ui.options.cleaning, tip(&ui.strings, "tip_firmware_search"))]);
    f.right = right;
}

/// How conversions run, and the limits every machine shares.
fn conversion(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    f.halves(|f| {
        for (key, label, hint, note) in [("overwrite", "overwrite", "tip_overwrite", None), ("force", "force", "tip_force", None),
                                         ("low_priority_conversions", "low_priority", "tip_low_priority", None),
                                         ("compress_games", "compress_games", "compress_games_note", Some("compress_games_note"))] {
            f.check(key, t(label), free, tip(&ui.strings, hint), note.map(t), 0.0);
        }
    }, |f| {
        let passes: Vec<String> = (1..=10).map(|n| n.to_string()).collect();
        let chosen = passes.iter().position(|value| value == o.text("passes")).unwrap_or(2);
        let mut jobs: Vec<String> = vec!["0".into()];
        jobs.extend((1..=o.max_jobs).map(|n| n.to_string()));
        let mut job_words = vec![ui.strings.f("jobs_automatic", &[("count", o.automatic_jobs.into())])];
        job_words.extend((1..=o.max_jobs).map(|n| n.to_string()));
        let job_chosen = jobs.iter().position(|value| value == o.text("jobs")).unwrap_or(0);
        f.rows(vec![
            (t("passes"), vec![Piece::Choice(Pick::Value("passes".into(), passes.clone()), passes, chosen, free, tip(&ui.strings, "tip_passes"))]),
            (t("frames"), vec![Piece::Number("frames".into(), 1, 10000, 3600, free, tip(&ui.strings, "tip_frames"))]),
            (t("jobs"), vec![Piece::Choice(Pick::Value("jobs".into(), jobs), job_words, job_chosen, free, tip(&ui.strings, "tip_jobs"))]),
        ]);
    });
}

/// The custom theme's two colours (1.15.2): a label, a swatch, the hex field and the system's colour dialog, one row each, their
/// labels `widest` wide as the theme's; a line when the accent was moved to read on the background.
fn custom_rows(ui: &Ui, f: &mut Flow, free: bool, widest: i32) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let rows = [("theme_background", t("theme_background")), ("theme_accent", t("theme_accent"))];
    let pick = t("theme_pick_colour");
    let gap = f.px(8.0);
    for (key, label) in rows {
        let label = f.text.elide(&label, widest, f.style);
        f.push(Rect::new(f.left, f.y, widest, f.control), Kind::Text { lines: vec![label], muted: false }, true, None);
        let mut x = f.left + widest + f.px(14.0);
        f.push(Rect::new(x, f.y + f.px(3.0), f.control - f.px(6.0), f.control - f.px(6.0)), Kind::Swatch { key: key.into() }, true, None);
        x += f.control + gap;
        let field = f.text.width("#DDDDDD", f.style) + f.px(18.0);
        f.push(Rect::new(x, f.y, field, f.control), Kind::Field { key: key.into(), secret: false }, free, tip(&ui.strings, "tip_theme_hex"));
        x += field + gap;
        let w = f.text.width(&pick, f.style) + f.px(24.0);
        if !o.no_colour_dialog && x + w <= f.right {
            f.push(Rect::new(x, f.y, w, f.control), Kind::Button { act: Act::PickColour(key.into()), label: pick.clone() }, free, None);
        }
        f.y += f.control + f.px(6.0);
    }
    let (background, accent) = (crate::theme::parse_colour(o.text("theme_background")), crate::theme::parse_colour(o.text("theme_accent")));
    if let (Some(background), Some(accent)) = (background, accent) {
        let shown = crate::theme::readable_accent(background, accent);
        if shown != accent {
            let words = ui.strings.f("theme_accent_moved", &[("colour", Arg::S(crate::theme::hex(shown)))]);
            f.paragraph(&words, true);
        }
    } else {
        // the window keeps the last two colours that were colours, and so does the save
        f.paragraph(&t("theme_colour_invalid"), true);
    }
    f.y += f.px(2.0);
}

/// The window's appearance: its style and its theme, and beside them the corners and the log's times.
fn appearance(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    // the presets, the custom theme, then the player's own (their group's heading: Options::theme_groups)
    let mut names: Vec<String> = crate::theme::names().map(str::to_string).collect();
    names.push(crate::theme::CUSTOM.into());
    let (mut themes, mut chosen) = entries(&names, |name| t(&format!("theme_{name}")), o.text("theme"));
    let custom_at = names.len() - 1;
    for (name, _) in &o.saved_themes {
        names.push(format!("{SAVED_THEME}{name}"));
        themes.push(name.clone());
    }
    let shown = o.saved_theme_shown();
    if let Some(index) = shown {
        chosen = custom_at + 1 + index;
    }
    let mut line = vec![Piece::Choice(Pick::Value("theme".into(), names), themes, chosen, free, tip(&ui.strings, "tip_theme"))];
    if o.text("theme") == crate::theme::CUSTOM {
        line.push(Piece::Icon(Act::SaveTheme, crate::icons::Icon::Floppy, free, tip(&ui.strings, "tip_theme_save")));
    }
    if let Some(index) = shown {
        let name = o.saved_themes[index].0.clone();
        line.push(Piece::Icon(Act::DeleteTheme(name), crate::icons::Icon::Cross, free, tip(&ui.strings, "tip_theme_delete")));
    }
    let styles: Vec<String> = WindowStyle::ALL.map(|style| style.name().to_string()).to_vec();
    let (style_words, style) = entries(&styles, |name| t(&format!("window_style_{name}")), o.text(STYLE));
    let modern = WindowStyle::ALL[style] == WindowStyle::Modern;
    let style_line = vec![Piece::Choice(Pick::Value(STYLE.into(), styles), style_words, style, free, tip(&ui.strings, "tip_window_style"))];
    let colours = |f: &mut Flow| {
        // the style's row, the theme's and the custom colours' share the width of their labels
        let custom = o.text("theme") == crate::theme::CUSTOM;
        let labels: &[&str] = if custom { &[STYLE, "theme", "theme_background", "theme_accent"] } else { &[STYLE, "theme"] };
        let widest = labels.iter().map(|label| f.text.width(&t(label), f.style)).max().unwrap_or(0).min((f.right - f.left) / 3);
        let left = f.left;
        for (label, line) in [(STYLE, style_line), ("theme", line)] {
            let label = f.text.elide(&t(label), widest, f.style);
            f.push(Rect::new(left, f.y, widest, f.control), Kind::Text { lines: vec![label], muted: false }, true, None);
            f.left += widest + f.px(14.0);
            f.line(line);
            f.left = left;
        }
        if custom {
            custom_rows(ui, f, free, widest);
        }
        f.check("theme_random", t("theme_random"), free, tip(&ui.strings, "tip_theme_random"), None, 0.0);
    };
    let shapes = |f: &mut Flow| {
        // Arthur, 17 December 2026: how round, from square to pills (the « Rounded corners » box before). « Moderne » has its own, fixed: the
        // player's are kept for the other style, and saved with the page, shown or not
        if !modern {
            f.slider(CORNERS, t("corner_strength"), (0, i64::from(crate::gfx::CORNERS_PILL)), free, tip(&ui.strings, "tip_corner_strength"),
                     Some(t("corner_strength_note")));
        }
        // Zungaru, 17 December 2026: the time of each line of the log, in its margin
        f.check("log_timestamps", t("log_timestamps"), free, tip(&ui.strings, "tip_log_timestamps"), None, 0.0);
    };
    // without the slider one box is left at the right: it goes under the others, which have the whole width beside the side bar
    if modern {
        colours(f);
        shapes(f);
    } else {
        f.halves(colours, shapes);
    }
}

/// The account: who is signed in, signing in or out, the account's pages on the site.
fn account(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    let (available, email) = &o.account;
    let status = if !available { t("account_coming") } else if let Some(email) = email {
        ui.strings.f("account_signed_as", &[("email", Arg::S(email.clone()))])
    } else { t("account_invite") };
    f.paragraph(&status, false);
    let sign = t(if email.is_some() { "account_sign_out" } else { "account_sign_in" });
    f.line(vec![Piece::Button(Act::AccountSign, sign, *available && free, None),
                Piece::Button(Act::AccountSite, t("account_open_site"), *available, None)]);
    if email.is_some() {
        // the RR coins, spent in the site's shop; the converter only draws what the account equips
        let coins = o.coins.map_or("–".to_string(), |coins| crate::looks::compact_number(coins, &ui.language, 100_000));
        f.space(4.0);
        f.line(vec![Piece::Label(ui.strings.f("account_balance", &[("coins", Arg::S(coins))])),
                    Piece::Button(Act::AccountShop, t("account_shop_site"), true, tip(&ui.strings, "tip_account_shop")),
                    Piece::Button(Act::AccountItems, t("account_items_site"), true, tip(&ui.strings, "tip_account_items"))]);
        f.space(4.0);
        f.check("send_after_batch", t("send_after_batch"), free, tip(&ui.strings, "tip_send_after_batch"), None, 0.0);
    }
}

/// The games' box art: what is wanted on the left, the services that give it on the right.
fn box_art(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    f.halves(|f| {
        for (key, label, hint) in [("use_cover", "icon", "tip_icon"), ("icon_tags", "icon_tags", "tip_icon_tags"),
                                   ("machine_icon_always", "machine_icon_always", "tip_machine_icon_always"),
                                   ("online_cover", "online", "tip_online"), ("cover_box_3d", "cover_box_3d", "tip_cover_box_3d"),
                                   ("ask_missing_cover", "cover_ask_option", "tip_cover_ask_option")] {
            f.check(key, t(label), free, tip(&ui.strings, hint), None, 0.0);
        }
    }, |f| {
        let names: Vec<String> = o.providers.iter().map(|provider| provider.name.clone()).collect();
        f.line(vec![Piece::Choice(Pick::Provider, names, o.provider, free, None), Piece::Note(t("cover_sources_note"))]);
        if let Some(provider) = o.providers.get(o.provider) {
            // each field beside its label, or under it when a label needs more than half the room (no label is cut)
            let labels: Vec<String> = provider.fields.iter().map(|(field, _)| t(&format!("cover_field_{field}"))).collect();
            let widest = labels.iter().map(|label| f.text.width(label, f.style)).max().unwrap_or(0);
            let note = f.px(NOTE + GAP);
            let beside = widest <= (f.right - f.left - note) / 2;
            let first_y = f.y;
            for ((field, secret), label) in provider.fields.iter().zip(labels) {
                let key = format!("cover/{}/{field}", provider.id);
                if beside {
                    f.push(Rect::new(f.left, f.y, widest, f.control), Kind::Text { lines: vec![label], muted: false }, true, None);
                    let x = f.left + widest + f.px(14.0);
                    f.push(Rect::new(x, f.y, (f.right - x - note).max(f.px(60.0)), f.control), Kind::Field { key, secret: *secret }, free, None);
                    f.y += f.control + f.px(6.0);
                } else {
                    f.paragraph(&label, false);
                    f.y -= f.px(4.0);
                    f.push(Rect::new(f.left, f.y, f.right - f.left - note, f.control), Kind::Field { key, secret: *secret }, free, None);
                    f.y += f.control + f.px(8.0);
                }
            }
            if !provider.fields.is_empty() {
                // the « i » that says where the keys are kept, at the first field's end
                let size = f.px(NOTE);
                let top = if beside { first_y } else { first_y + f.line };
                f.push(Rect::new(f.right - size, top + (f.control - size) / 2, size, size), Kind::Note, true, Some(t("cover_secrets_note")));
            }
            f.space(4.0);
            f.line(vec![Piece::Button(Act::CoverLink(provider.id.clone()), t("cover_api_link"), free, None),
                        Piece::Note(t(&format!("cover_note_{}", provider.id)))]);
        }
        if o.credential_error {
            f.paragraph(&t("cover_unlock_failed"), false);
        }
    });
}

/// Disk space: what can be freed on the left, the two caches and their sizes on the right.
fn disk_space(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    f.halves(|f| {
        let (status, label, ready) = space_words(ui, "disk");
        f.line(vec![Piece::Button(Act::FreeDisk, label, ready && free, tip(&ui.strings, "tip_disk_space")), Piece::Note(t("disk_space_note"))]);
        f.y -= f.px(2.0);
        f.paragraph(&status, true);
        // what the last automatic clean-up freed (leftovers.py), in the page's language already
        if let Some(text) = o.space.get("disk").and_then(|state| state.get("cleaned").opt_str()).filter(|text| !text.is_empty()) {
            f.paragraph(&ui.strings.f("leftovers_last", &[("text", Arg::S(text.to_string()))]), true);
        }
        if o.tools_space && o.space.get("tools").is_none_or(|state| state.get("phase").str() != "unavailable") {
            f.space(6.0);
            let (status, label, ready) = space_words(ui, "tools");
            f.line(vec![Piece::Button(Act::RemoveTools, label, ready && free, tip(&ui.strings, "tip_tools_space")), Piece::Note(t("tools_space_note"))]);
            f.y -= f.px(2.0);
            f.paragraph(&status, true);
        }
        f.space(6.0);
        f.line(vec![Piece::Button(Act::ClearDiscoveries, t("discoveries_cache_clear"), free, tip(&ui.strings, "tip_discoveries_cache")),
                    Piece::Note(t("discoveries_cache_note"))]);
        if let Some(status) = o.statuses.get("discoveries") {
            f.y -= f.px(2.0);
            f.paragraph(status, true);
        }
    }, |f| {
        f.check("object_store", t("object_store_enabled"), free, tip(&ui.strings, "tip_object_store"), Some(t("object_store_note")), 0.0);
        let (status, label, ready) = space_words(ui, "store");
        f.line(vec![Piece::Label(t("object_store_size")),
                    Piece::Number("object_store_gb".into(), 1, 1_000_000, 5, free, tip(&ui.strings, "tip_object_store")),
                    Piece::Button(Act::ClearStore, label, ready && free, None)]);
        f.y -= f.px(2.0);
        f.paragraph(&status, true);
        // the covers the window shows: its scaled ones and the services' thumbnails, one size for both (box_art_cache.py)
        f.space(6.0);
        let (status, label, ready) = space_words(ui, "boxart");
        f.line(vec![Piece::Label(t("box_art_cache_size")),
                    Piece::Number("box_art_cache_mb".into(), crate::cover_cache::LEAST_MB as i64, crate::cover_cache::MOST_MB as i64,
                                  crate::cover_cache::DEFAULT_MB as i64, free, tip(&ui.strings, "tip_box_art_cache")),
                    Piece::Button(Act::ClearBoxArt, label, ready && free, None)]);
        f.y -= f.px(2.0);
        f.paragraph(&status, true);
    });
}

/// The page of the machine chosen in the heading's list (gui_options.build_console_tab): its core, its scan and its folders on
/// the left, its own options on the right; a machine without any has its folders there.
fn machine_page(ui: &Ui, f: &mut Flow) {
    let o = &ui.options;
    let Some(machine) = o.current() else { return };
    let t = |key: &str| ui.strings.t(key);
    let free = !o.cleaning;
    let id = machine.id.clone();
    let label = |option: &Opt| if option.label_key { t(&option.label) } else { option.label.clone() };
    let choice = |f: &mut Flow, option: &Opt| {
        let values: Vec<String> = option.choices.iter().map(|(value, _, _)| value.clone()).collect();
        let words: Vec<String> = option.choices.iter()
            .map(|(value, key, text)| key.as_ref().map_or_else(|| text.clone().unwrap_or_else(|| value.clone()), |key| t(key))).collect();
        let chosen = values.iter().position(|value| value == o.text(&option.name)).unwrap_or(0);
        f.line(vec![Piece::Choice(Pick::Value(option.name.clone(), values), words, chosen, free, option.tip.clone().or_else(|| tip(&ui.strings, &option.hint)))]);
    };
    let path = |f: &mut Flow, option: &Opt| {
        f.paragraph(&label(option), false);
        f.y -= f.px(4.0);
        // one button stands beside its field, as in General (the MSX2+ has five files); several go under it, the path keeps its room
        let mut pieces = Vec::new();
        if option.folder || option.check {
            f.push(Rect::new(f.left, f.y, f.right - f.left, f.control), Kind::Field { key: option.name.clone(), secret: false }, free, None);
            f.y += f.control + f.px(6.0);
        } else {
            pieces.push(Piece::Field(option.name.clone(), false, free, None));
        }
        pieces.push(Piece::Button(Act::Browse { key: option.name.clone(), folder: false }, t("browse"), free, None));
        if option.folder {
            pieces.push(Piece::Button(Act::Browse { key: option.name.clone(), folder: true }, t("browse_folder"), free, None));
        }
        if option.check {
            pieces.push(Piece::Button(Act::CheckFirmware(option.name.clone()), t(&format!("{}_check", option.name)), free, None));
        }
        f.line(pieces);
        if let Some(status) = o.statuses.get(&option.name).filter(|status| !status.is_empty()) {
            f.space(4.0);
            f.paragraph(status, true);
        }
    };
    let core = |f: &mut Flow| {
        // the machine's core first, above the scan settings: it must be seen at once (Arthur, 16 December 2026)
        for option in machine.options.iter().filter(|option| option.top) {
            f.section(label(option));
            choice(f, option);
            // what this choice alone needs (the Neo Geo's BIOS file, for a player's own)
            let needed = |file: &&Opt| file.when.as_ref().is_some_and(|(name, value)| *name == option.name && value == o.text(name));
            for file in machine.options.iter().filter(needed) {
                f.space(4.0);
                path(f, file);
            }
            f.end();
        }
    };
    let scan = |f: &mut Flow| {
        if !machine.scan {
            return;
        }
        f.section(t("scan_section"));
        let level = o.text(&format!("scan_level/{id}")).to_string();
        let (levels, chosen) = entries(&o.levels, |level| t(&format!("scan_{level}")), &level);
        let timing = o.estimates.get(&format!("{id}/{level}")).cloned().unwrap_or_default();
        let mut pieces = vec![Piece::Choice(Pick::Value(format!("scan_level/{id}"), o.levels.clone()), levels, chosen, free, tip(&ui.strings, "tip_scan_level")),
                              Piece::Note(t(&format!("scan_note_{id}")))];
        if !timing.is_empty() {
            pieces.push(Piece::Note(timing));
        }
        let mut rows = vec![(t("scan_level"), pieces)];
        let shared_jobs = if o.text("jobs") == "0" { o.automatic_jobs.to_string() } else { o.text("jobs").to_string() };
        for (key, value, most, shared) in [("scan_passes", "scan_passes", 10, o.text("passes").to_string()),
                                           ("scan_frames", "scan_frames", 10000, o.text("frames").to_string()),
                                           ("scan_jobs", "console_jobs", o.max_jobs as i64, shared_jobs)] {
            let empty = shared.parse().unwrap_or(1);
            rows.push((ui.strings.f(key, &[("default", Arg::S(shared))]),
                       vec![Piece::Number(format!("{value}/{id}"), 1, most, empty, free, tip(&ui.strings, &format!("tip_{key}")))]));
        }
        f.rows(rows);
        f.end();
    };
    let own = |f: &mut Flow| {
        for option in machine.options.iter().filter(|option| option.kind == OptKind::Flag) {
            f.check(&option.name, label(option), free, tip(&ui.strings, &option.hint), None, 0.0);
        }
        for option in machine.options.iter().filter(|option| option.kind == OptKind::Path && option.when.is_none()) {
            f.space(4.0);
            path(f, option);
        }
        for option in machine.options.iter().filter(|option| option.kind == OptKind::Choice && !option.top) {
            f.space(4.0);
            f.paragraph(&label(option), false);
            f.y -= f.px(4.0);
            choice(f, option);
        }
        for option in machine.options.iter().filter(|option| option.kind == OptKind::Action) {
            f.section(t(&option.label));
            let (phase, said) = o.actions.get(&option.name).cloned().unwrap_or_default();
            let working = phase == "working";
            let mut pieces = vec![Piece::Button(Act::Action(id.clone(), option.name.clone()), t(&format!("{}_button", option.label)),
                                                free && !working, tip(&ui.strings, &option.hint)),
                                  Piece::Note(t(&format!("{}_note", option.label)))];
            if working {
                pieces.push(Piece::Spinner);
            }
            f.line(pieces);
            f.paragraph(&said, true);
            f.end();
        }
    };
    let folders = |f: &mut Flow| {
        for (folder, title, note, import) in [("rom_paths", "rom_folder", "rom_folder_note", false),
                                              ("feedback_paths", "feedback_folder", "feedback_folder_note", true)] {
            let key = format!("{folder}/{id}");
            f.section(t(title));
            f.push(Rect::new(f.left, f.y, f.right - f.left, f.control), Kind::Field { key: key.clone(), secret: false }, free, None);
            f.y += f.control + f.px(6.0);
            f.line(vec![Piece::Button(Act::Browse { key: key.clone(), folder: true }, t("browse"), free, None),
                        Piece::Button(Act::Default(key.clone()), t("feedback_default"), free, None), Piece::Note(t(note))]);
            if import {
                let busy = o.importing.contains(&id);
                f.space(4.0);
                f.line(vec![Piece::Button(Act::FeedbackImport(id.clone()), t("feedback_import"), free && !busy, None)]);
                if let Some(status) = o.statuses.get(&format!("feedback/{id}")) {
                    f.paragraph(status, true);
                }
            }
            f.end();
        }
    };
    if machine.options.iter().any(|option| !option.top && option.when.is_none()) {
        f.halves(|f| {
            core(f);
            scan(f);
            folders(f);
        }, own);
    } else {
        f.halves(|f| {
            core(f);
            scan(f);
        }, folders);
    }
}
