//! The panels of a first start (Arthur, 29 December 2026; drawn for his word on the 30th): the language, the colours, the style, the ROM
//! folder, the BIOS, and the Android app where it can be had, over the real window; the same once after the update that brings them, each on the player's present
//! choice, and again from Options. A new player may skip them all from the first one.
//! This file holds them and draws them; first_start_app.rs asks the converter (retrorecomp/ui_bridge_setup.py) and applies what is chosen, at
//! once. The ROM folder is only kept: nothing here, nor behind, looks at a game.

use crate::app::Ui;
use crate::extras::Hits;
use crate::extras::XAct;
use crate::form::{Edit, Editing};
use crate::gfx::{Image, Rect, CORNERS_USUAL};
use crate::i18n::{Arg, Strings};
use crate::icons::Icon;
use crate::json::Json;
use crate::options::Part;
use crate::paint::{Look, Paint, Scale, State};
use crate::phone::{AppFile, Fetch};
use crate::text::Style;
use crate::theme::{hex, parse_colour, Palette, Rgb, WindowStyle, CUSTOM};
use winit::keyboard::{Key, NamedKey};

/// The card, in design pixels: it fits the least window (1060 x 530) and never grows, so every panel is laid out once. In a window that is
/// smaller still (a screen held upright) the whole card is drawn smaller.
const CARD: (f32, f32) = (840.0, 498.0);
const SIDE: f32 = 208.0;
const PAD: f32 = 30.0;
const FOOT: f32 = 62.0;

pub const LANGUAGE: usize = 0;
pub const COLOURS: usize = 1;
pub const STYLE: usize = 2;
pub const ROMS: usize = 3;
pub const BIOS: usize = 4;
pub const PHONE: usize = 5;
/// The panels in their order, the phone's among them only where the app can be had: `Setup::steps`, which their count is asked of.
const STEPS: [(&str, Icon); 6] = [("setup_language", Icon::Globe), ("setup_colours", Icon::Palette), ("setup_style", Icon::Window), ("setup_roms", Icon::Folder),
                                      ("setup_bios", Icon::Chip), ("setup_phone", Icon::Phone)];

/// What a press asks.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum SAct {
    Language(usize),
    Theme(usize),
    Own,
    /// The window's style, by its place in WindowStyle::ALL.
    Style(usize),
    /// The value of a colour, typed; the system's own chooser. 0: the background, 1: the accent.
    Field(usize),
    Colour(usize),
    RomFolder,
    BiosSearch,
    BiosFolder,
    BiosStop,
    BiosCopy,
    PhoneGet,
    PhoneStop,
    PhoneShow,
    Back,
    Skip,
    Next,
    Keep,
    /// The first panel's way out of all of them, for a new player: as « Skip and finish » on the last one.
    SkipAll,
}

#[derive(Clone, Copy, PartialEq, Debug)]
pub enum Search {
    Before,
    /// The files looked at so far.
    Running(u64),
    /// The machines whose BIOS was found and may be copied, those that have theirs already, those whose BIOS the player must choose; and the
    /// files looked at when the search stopped before the end of the folder, else 0.
    Done { found: usize, already: usize, choose: usize, limited: usize },
    /// The search, or the copy, ended on an error: the log says which.
    Failed { copy: bool },
    Copying,
    Copied { copied: usize, failed: usize },
}

/// The ROM folder as the converter keeps it (first_start.rom_folder).
#[derive(Clone, Default, PartialEq, Debug)]
pub struct RomFolder {
    pub path: String,
    pub answered: bool,
    /// The front-end that sorts so, and the folder it gives each machine; '' when it is not known.
    pub model: String,
    pub machines: Vec<(String, String)>,
    /// The installation's own ROMS folder, which an option puts in the list at each start.
    pub listed: bool,
}

pub struct Bios {
    /// The folder proposed or searched, and whether it was found beside the ROM folder.
    pub folder: Option<(String, bool)>,
    pub search: Search,
    /// The machines that start only with the player's own, then those that ask for it in some games: whether each has it.
    pub own: Vec<(String, bool)>,
    pub some: Vec<(String, bool)>,
}

pub struct Setup {
    pub step: usize,
    /// The version, for a player who had an earlier one.
    pub updated: Option<String>,
    /// Asked for from Options.
    pub again: bool,
    /// The language of this PC, or of its installer.
    pub pc: String,
    /// The language asked for here: the window takes it when its words arrive.
    pub asked: Option<String>,
    /// The two colours as typed.
    pub colours: [String; 2],
    pub editing: Option<(usize, Editing)>,
    /// The system has no dialog for a colour.
    pub no_chooser: bool,
    pub roms: Option<RomFolder>,
    /// The folder just given, while its names are read.
    pub looking: Option<String>,
    pub bios: Bios,
    /// The Android app's file, as the window knows it (phone_app.rs says each change). None: it cannot be had, and it has no panel.
    pub app: Option<AppFile>,
    /// Where the app's code was drawn at the last paint; empty: it was not (the tests ask).
    pub code_at: Rect,
    /// One line about what was just dropped, until something else is done.
    pub note: Option<&'static str>,
    /// What the keyboard and the gamepad are on; None while the mouse is used.
    pub focus: Option<SAct>,
    pub hits: Hits,
    places: Vec<(SAct, Rect)>,
    /// The logo at its drawn size, and in the theme's text colour and accent when « Moderne » shows it: made once for these.
    logo: ((i32, i32, Option<(Rgb, Rgb)>), Image),
    /// Words that did not fit where they were drawn, for the tests.
    #[cfg(test)]
    pub cut: Vec<String>,
}

fn rows(value: &Json) -> Vec<(String, bool)> {
    value.arr().iter().map(|row| (row.at(0).str().to_string(), row.at(1).bool())).collect()
}

impl Setup {
    pub fn new(updated: Option<String>, again: bool, custom: (Rgb, Rgb), app: Option<AppFile>) -> Setup {
        Setup {
            step: 0, updated, again, app, code_at: Rect::default(), pc: String::new(), asked: None, colours: [hex(custom.0), hex(custom.1)], editing: None, no_chooser: false, roms: None, looking: None,
            bios: Bios { folder: None, search: Search::Before, own: Vec::new(), some: Vec::new() },
            note: None, focus: None, hits: Hits::default(), places: Vec::new(), logo: ((0, 0, None), Image::default()),
            #[cfg(test)]
            cut: Vec::new(),
        }
    }

    /// The player's two colours, when both are colours.
    pub fn custom(&self) -> Option<(Rgb, Rgb)> {
        parse_colour(&self.colours[0]).zip(parse_colour(&self.colours[1]))
    }

    /// The folder kept, as the converter answers; '' is none.
    pub fn take_roms(&mut self, answer: &Json) {
        self.looking = None;
        let path = answer.get("root").str().to_string();
        self.roms = (!path.is_empty()).then(|| RomFolder {
            path, answered: answer.get("answered").bool(), model: answer.get("model").str().into(), listed: answer.get("listed_at_start").bool(),
            machines: answer.get("machines").arr().iter().map(|row| (row.at(0).str().into(), row.at(1).str().into())).collect(),
        });
        // the BIOS folder beside it is proposed, unless the player chose one of their own or it was searched
        let proposed = self.bios.folder.as_ref().is_none_or(|(_, beside)| *beside);
        if proposed && self.bios.search == Search::Before {
            self.bios.folder = Some(answer.get("bios").str()).filter(|path| !path.is_empty()).map(|path| (path.into(), true));
        }
    }

    /// The folder just given could not be asked about: it was kept before anything else, and is shown as one that does not answer.
    pub fn roms_silent(&mut self) {
        if let Some(path) = self.looking.take() {
            self.roms = Some(RomFolder { path, ..RomFolder::default() });
        }
    }

    pub fn take_machines(&mut self, answer: &Json) {
        let machines = answer.get("machines");
        if !machines.is_null() {
            (self.bios.own, self.bios.some) = (rows(machines.get("own")), rows(machines.get("some")));
        }
    }

    pub fn steps(&self) -> &'static [(&'static str, Icon)] {
        if self.app.is_some() { &STEPS } else { &STEPS[..PHONE] }
    }

    /// Where the app's file stands.
    fn fetch(&self) -> Fetch {
        self.app.as_ref().map_or(Fetch::Before, |app| app.fetch)
    }

    /// The way out of all of them: a new player's, on the first one. Later, « Keep my settings » is it.
    fn may_skip_all(&self) -> bool {
        self.step == LANGUAGE && self.updated.is_none() && !self.again
    }

    /// Whether this panel's choice is made: always for the language, the colours and the style.
    fn settled(&self) -> bool {
        match self.step {
            LANGUAGE | COLOURS | STYLE => true,
            ROMS => self.roms.is_some(),
            BIOS => matches!(self.bios.search, Search::Copied { copied: 1.., .. } | Search::Done { found: 0, already: 1.., choose: 0, .. }),
            // asked for: it goes on by itself once they are closed
            PHONE => matches!(self.fetch(), Fetch::Running(_) | Fetch::There),
            step => unreachable!("panel {step}"),
        }
    }

    /// The panel's main button, what Enter is for while nothing is chosen with the keyboard: none while a search, a copy or a download runs. The last
    /// panel's « Skip and finish » is never it.
    fn main(&self) -> Option<SAct> {
        match (self.step, &self.bios.search) {
            (ROMS, _) if self.roms.is_none() => Some(SAct::RomFolder),
            (BIOS, Search::Running(_) | Search::Copying) => None,
            (BIOS, Search::Before) if self.bios.folder.is_some() => Some(SAct::BiosSearch),
            (BIOS, Search::Done { found: 1.., .. }) => Some(SAct::BiosCopy),
            (BIOS, _) if !self.settled() => Some(SAct::BiosFolder),
            (PHONE, _) => match self.fetch() {
                Fetch::Before | Fetch::Failed => Some(SAct::PhoneGet),
                Fetch::Running(_) => None,
                // the file is there: Enter goes on, as on every panel that is settled (« Show the file » stays a press or an arrow away)
                Fetch::There => Some(SAct::Next),
            },
            _ => Some(SAct::Next),
        }
    }

    /// Enter with nothing lit. What a search, a copy or a download left may have come under the player's finger: the first press only lights its button.
    fn enter_pressed(&mut self) -> Option<SAct> {
        let main = self.main();
        if self.step == BIOS && self.bios.search != Search::Before || self.step == PHONE && self.fetch() != Fetch::Before {
            self.focus = main;
            return None;
        }
        main
    }

    /// Another panel: nothing of the last one is held.
    pub fn go(&mut self, step: usize) {
        (self.step, self.focus, self.editing, self.note) = (step, None, None, None);
        self.hits.hover = None;
    }

    pub fn moved(&mut self, x: i32, y: i32) -> bool {
        self.hits.moved(x, y)
    }

    /// The word under the pointer.
    pub fn tip(&self) -> Option<&'static str> {
        self.hits.is(&XAct::Setup(SAct::SkipAll)).then_some("tip_setup_skip_all")
    }

    pub fn press(&mut self, x: i32, y: i32) -> Option<XAct> {
        (self.focus, self.note) = (None, None);
        let act = self.hits.at(x, y);
        if !matches!(act, Some(XAct::Setup(SAct::Field(_)))) {
            self.editing = None;
        }
        act
    }

    /// The place next to the one lit, in the direction of an arrow: the nearest, what is in line first.
    fn towards(&self, dx: i32, dy: i32) -> Option<SAct> {
        let from = self.focus.and_then(|act| self.places.iter().find(|(place, _)| *place == act)).map(|(_, rect)| *rect)?;
        let (cx, cy) = from.centre();
        self.places.iter().filter_map(|(act, rect)| {
            let (x, y) = rect.centre();
            let (along, aside) = if dx != 0 { ((x - cx) * dx, (rect.y - from.bottom()).max(from.y - rect.bottom()).max(0)) }
                                 else { ((y - cy) * dy, (rect.x - from.right()).max(from.x - rect.right()).max(0)) };
            (along > 0).then_some((aside * 4 + along, *act))
        }).min_by_key(|(far, _)| *far).map(|(_, act)| act)
    }

    fn lit(&self) -> bool {
        self.focus.is_some_and(|act| self.places.iter().any(|(place, _)| *place == act))
    }

    /// The first place lit: the choice made on this panel, else its main button.
    fn enter(&mut self, ui: (&str, &str, WindowStyle), languages: &[(String, String)]) {
        let chosen = match self.step {
            LANGUAGE => languages.iter().position(|(code, _)| code == ui.0).map(SAct::Language),
            COLOURS if ui.1 == CUSTOM => Some(SAct::Own),
            COLOURS => crate::theme::names().position(|name| name == ui.1).map(SAct::Theme),
            STYLE => WindowStyle::ALL.iter().position(|style| *style == ui.2).map(SAct::Style),
            // ROMS, BIOS, PHONE: nothing to choose among, their main button
            _ => None,
        };
        self.focus = chosen.or_else(|| self.main()).or(Some(SAct::Next));
    }

    /// Whether a held key counts: to move, and to type; one press of anything else is one action.
    pub fn takes_repeat(&self, key: &Key) -> bool {
        match key {
            Key::Named(NamedKey::ArrowLeft | NamedKey::ArrowRight | NamedKey::ArrowUp | NamedKey::ArrowDown | NamedKey::Tab) => true,
            Key::Named(NamedKey::Enter | NamedKey::Escape | NamedKey::BrowserBack) => false,
            _ => self.editing.is_some(),
        }
    }

    /// A key: what it asks. `Err`: what the field being typed wants of the clipboard, or that its colour changed.
    pub fn key(&mut self, key: &Key, typed: Option<&str>, control: bool, shift: bool, ui: (&str, &str, WindowStyle), languages: &[(String, String)]) -> Result<Option<XAct>, Edit> {
        let act = |act: SAct| Ok(Some(XAct::Setup(act)));
        self.note = None;
        if let Some((at, editing)) = &mut self.editing {
            let leaves = matches!(key, Key::Named(NamedKey::ArrowUp | NamedKey::ArrowDown));
            if !leaves {
                match editing.key(&mut self.colours[*at], key, typed, control, shift, false) {
                    Edit::Done => {
                        self.focus = Some(SAct::Field(*at));
                        self.editing = None;
                        return Ok(None);
                    }
                    Edit::Next(_) => {}
                    other => return Err(other),
                }
            }
            self.focus = Some(SAct::Field(*at));
            self.editing = None;
        }
        let Key::Named(named) = key else { return Ok(None) };
        match named {
            NamedKey::Escape => return Ok(Some(XAct::Close)),
            NamedKey::Enter | NamedKey::Space => return Ok(self.focus.filter(|_| self.lit()).or_else(|| self.enter_pressed()).map(XAct::Setup)),
            NamedKey::BrowserBack if self.step > 0 => return act(SAct::Back),
            NamedKey::Tab => {
                let at = self.places.iter().position(|(place, _)| Some(*place) == self.focus);
                let count = self.places.len();
                match at {
                    Some(at) if count > 0 => self.focus = Some(self.places[(at + if shift { count - 1 } else { 1 }) % count].0),
                    _ => self.enter(ui, languages),
                }
            }
            NamedKey::ArrowLeft | NamedKey::ArrowRight | NamedKey::ArrowUp | NamedKey::ArrowDown => {
                let (dx, dy) = match named { NamedKey::ArrowLeft => (-1, 0), NamedKey::ArrowRight => (1, 0), NamedKey::ArrowUp => (0, -1), _ => (0, 1) };
                if self.lit() {
                    self.focus = self.towards(dx, dy).or(self.focus);
                } else {
                    self.enter(ui, languages);
                }
            }
            _ => {}
        }
        Ok(None)
    }
}

fn tick(p: &mut Paint, centre: (i32, i32), size: f32, colour: Rgb) {
    let (x, y, s) = (centre.0 as f32, centre.1 as f32, size * p.s.0);
    let width = p.s.0 * 1.8;
    p.c.line((x - 0.5 * s, y), (x - 0.12 * s, y + 0.38 * s), width, colour);
    p.c.line((x - 0.12 * s, y + 0.38 * s), (x + 0.52 * s, y - 0.36 * s), width, colour);
}

/// How wide an icon is drawn in a place this high: the first style's phone is upright, 12 by 20, and its size is its width.
fn icon_size(p: &Paint, icon: Icon, high: f32) -> i32 {
    p.px(if icon == Icon::Phone && !p.modern() { high * 0.6 } else { high })
}

/// The gold disc with a tick: what is chosen.
fn chosen_mark(p: &mut Paint, centre: (i32, i32)) {
    let (pal, r) = (p.pal, 8.5 * p.s.0);
    p.c.disc(centre.0 as f32, centre.1 as f32, r, pal.gold);
    tick(p, centre, 9.0, pal.gold_text);
}

/// A word in small: a line of its ink.
fn stroke(p: &mut Paint, x: i32, y: i32, wide: i32, colour: Rgb) {
    let high = p.px(3.0).max(1);
    p.c.fill(Rect::new(x, y - high / 2, wide, high), colour);
}

/// The rows of a list in small, down to its foot, the second one chosen; `lit`: its colour, over the row's whole width.
fn small_rows(p: &mut Paint, list: Rect, lit: Rgb) {
    let (pal, pitch) = (p.pal, p.px(13.0));
    let shares = [0.34, 0.42, 0.28, 0.38, 0.31, 0.44, 0.26, 0.36];
    for (row, share) in shares.into_iter().enumerate().take_while(|(row, _)| (*row as i32 + 1) * pitch <= list.h) {
        let y = list.y + row as i32 * pitch;
        if row == 1 {
            p.c.fill(Rect::new(list.x, y, list.w, pitch), lit);
        }
        let ink = if row == 1 { pal.text } else { pal.muted };
        stroke(p, list.x + p.px(7.0), y + pitch / 2, (list.w as f32 * share) as i32, ink);
        let end = p.px(20.0);
        stroke(p, list.right() - end - p.px(7.0), y + pitch / 2, end, if row == 0 { pal.gold } else { ink });
    }
}

/// The log in small: a few lines from its foot up.
fn small_log(p: &mut Paint, log: Rect) {
    let (muted, pitch) = (p.pal.muted, p.px(8.0));
    for (line, share) in [0.55, 0.4, 0.62].into_iter().enumerate() {
        let y = log.bottom() - p.px(7.0) - line as i32 * pitch;
        if y > log.y + p.px(3.0) {
            stroke(p, log.x + p.px(7.0), y, (log.w as f32 * share) as i32, muted);
        }
    }
}

/// The first style in small: the header with its tiles over the whole width, the buttons at the left, the list and the log.
fn classic_window(p: &mut Paint, window: Rect) {
    let pal = p.pal;
    let edge = p.px(1.0).max(1);
    p.c.fill(window, pal.background);
    let header = Rect { h: p.px(24.0), ..window };
    p.c.fill(header, pal.header);
    let middle = header.centre().1;
    stroke(p, header.x + p.px(8.0), middle, p.px(34.0), pal.text);
    // its four tiles between their slanted lines, the first one lit
    let (tile, start) = (p.px(22.0), header.x + p.px(56.0));
    for at in 0..5 {
        let x = (start + at * tile) as f32;
        let (lean, half) = (p.s.0 * 3.0, p.s.0 * 9.0);
        p.c.line((x + lean, middle as f32 - half), (x - lean, middle as f32 + half), p.s.0.max(1.0), pal.border);
        if at < 4 {
            let side = p.px(8.0);
            p.c.fill(Rect::new(start + at * tile + (tile - side) / 2, middle - side / 2, side, side), if at == 0 { pal.gold } else { pal.muted });
        }
    }
    p.c.disc((header.right() - p.px(14.0)) as f32, middle as f32, p.s.0 * 6.0, pal.gold);
    p.c.fill(Rect::new(header.x, header.bottom() - edge, header.w, edge), pal.subtle_border);
    // the toolbar, Convert all and its neighbours
    let (gap, left) = (p.px(6.0), window.x + p.px(8.0));
    let side = p.px(11.0);
    for at in 0..5 {
        let rect = Rect::new(left + at * (side + p.px(4.0)), header.bottom() + gap, side, side);
        p.c.round_rect(rect, p.px(2.0), pal.border);
        p.c.round_rect(rect.inset(edge, edge), p.px(1.0), pal.button);
    }
    let top = header.bottom() + 2 * gap + side;
    let big = Rect::new(left, top, p.px(32.0), p.px(30.0));
    p.c.round_rect(big, p.px(3.0), pal.gold);
    p.c.round_rect(big.inset(edge, edge), p.px(2.0), pal.button);
    let mark = p.px(12.0);
    p.c.fill(Rect::new(big.centre().0 - mark / 2, big.centre().1 - mark / 2, mark, mark), pal.gold);
    for at in 0..3 {
        let rect = Rect::new(big.right() + p.px(4.0), top + at * (side + p.px(3.0)), side, side);
        p.c.round_rect(rect, p.px(2.0), pal.border);
        p.c.round_rect(rect.inset(edge, edge), p.px(1.0), pal.button);
    }
    let list_x = big.right() + side + p.px(12.0);
    let list = Rect::new(list_x, top, window.right() - p.px(8.0) - list_x, window.bottom() - top - p.px(44.0));
    let log = Rect::new(list_x, list.bottom() + gap, list.w, window.bottom() - p.px(8.0) - list.bottom() - gap);
    for rect in [list, log] {
        p.c.round_rect(rect, p.px(4.0), pal.border);
        p.c.round_rect(rect.inset(edge, edge), p.px(3.0), pal.field);
    }
    small_rows(p, list.inset(edge, p.px(3.0)), pal.selected);
    small_log(p, log);
    p.c.frame(window, pal.border, edge);
}

/// « Moderne » in small: the bar at the left with its parts and its bright button, the page beside it as one large rounded card.
fn modern_window(p: &mut Paint, window: Rect) {
    let pal = p.pal;
    let edge = p.px(1.0).max(1);
    p.c.round_rect(window, p.px(8.0), pal.border);
    p.c.round_rect(window.inset(edge, edge), p.px(7.0), pal.header);
    let left = window.x + p.px(8.0);
    let bar = p.px(58.0);
    stroke(p, left + p.px(8.0), window.y + p.px(14.0), bar - p.px(16.0), pal.text);
    // the three parts, the first one chosen
    for at in 0..3 {
        let rect = Rect::new(left, window.y + p.px(24.0 + 15.0 * at as f32), bar, p.px(13.0));
        if at == 0 {
            p.c.round_rect(rect, p.px(4.0), pal.button);
        }
        let ink = if at == 0 { pal.gold } else { pal.muted };
        p.c.disc((rect.x + p.px(8.0)) as f32, rect.centre().1 as f32, p.s.0 * 2.5, ink);
        stroke(p, rect.x + p.px(15.0), rect.centre().1, p.px([30.0, 36.0, 26.0][at as usize]), if at == 0 { pal.text } else { pal.muted });
    }
    // Convert all, bright, then the two that share a line
    let all = Rect::new(left, window.y + p.px(74.0), bar, p.px(17.0));
    p.c.round_rect(all, p.px(5.0), pal.gold);
    stroke(p, all.x + p.px(13.0), all.centre().1, all.w - p.px(26.0), pal.gold_text);
    let half = (bar - p.px(4.0)) / 2;
    for x in [left, left + bar - half] {
        let rect = Rect::new(x, all.bottom() + p.px(4.0), half, p.px(12.0));
        p.c.round_rect(rect, p.px(4.0), pal.border);
        p.c.round_rect(rect.inset(edge, edge), p.px(3.0), pal.header);
    }
    // the player, at the foot
    let foot = window.bottom() - p.px(16.0);
    p.c.disc((left + p.px(8.0)) as f32, foot as f32, p.s.0 * 6.0, pal.gold);
    stroke(p, left + p.px(19.0), foot, p.px(28.0), pal.text);
    // one ground: a thin line parts the bar from the page, another stands under the page's name (no frame inside a frame)
    let page = Rect::new(left + bar + p.px(8.0), window.y + p.px(6.0), window.right() - left - bar - p.px(14.0), window.h - p.px(12.0));
    let inside = page.inset(p.px(8.0), p.px(8.0));
    let (beside, under) = (page.x, inside.y + p.px(14.0));
    p.c.fill(Rect::new(beside, window.y + edge, edge, window.h - 2 * edge), pal.border);
    p.c.fill(Rect::new(beside, under, window.right() - edge - beside, edge), pal.border);
    stroke(p, inside.x, inside.y + p.px(5.0), p.px(34.0), pal.text);
    for at in 0..3 {
        let w = p.px(16.0);
        let rect = Rect::new(inside.right() - w - at * (w + p.px(4.0)), inside.y, w, p.px(10.0));
        p.c.round_rect(rect, p.px(4.0), pal.border);
        p.c.round_rect(rect.inset(edge, edge), p.px(3.0), pal.header);
    }
    let top = inside.y + p.px(18.0);
    let list = Rect::new(inside.x, top, inside.w, inside.bottom() - top - p.px(38.0));
    let log = Rect::new(inside.x, list.bottom() + p.px(6.0), inside.w, inside.bottom() - list.bottom() - p.px(6.0));
    for rect in [list, log] {
        p.c.round_rect(rect, p.px(6.0), pal.border);
        p.c.round_rect(rect.inset(edge, edge), p.px(5.0), pal.field);
    }
    small_rows(p, list.inset(edge, p.px(4.0)), pal.selected);
    small_log(p, log);
}

/// The place of a file in a panel: framed in today's style; in « Moderne » a plate a little lighter than the card, without an edge (the card has one, its
/// button another: never a frame inside a frame).
fn plate(p: &mut Paint, rect: Rect) {
    let pal = p.pal;
    if p.modern() {
        let ground = p.tones().bar_lit;
        return p.filled(rect, 10.0, ground);
    }
    p.c.round_rect(rect, p.px(6.0), pal.panel);
    p.c.round_frame(rect, p.px(6.0), 1, pal.subtle_border);
}

/// How wide a button of these words is.
fn wide(p: &mut Paint, label: &str) -> i32 {
    let style = p.ui(9.5);
    (p.text.width(label, style) + p.px(30.0)).max(p.px(88.0))
}

/// What the panels read of the window while they are drawn.
struct View<'a> {
    strings: &'a Strings,
    languages: &'a [(String, String)],
    language: &'a str,
    theme: &'a str,
    style: WindowStyle,
    /// The corners' strength the player has in the first style, whichever is shown.
    corners: u8,
    logo: Option<&'a Image>,
    /// A gamepad leads: it can neither answer nor close a dialog of the system's.
    pad: bool,
}

impl View<'_> {
    fn t(&self, key: &str) -> String {
        self.strings.t(key)
    }

    fn count(&self, key: &str, count: usize) -> String {
        self.strings.f(key, &[("count", count.into())])
    }

    /// « Options › Machines », as the window calls them.
    fn place(&self, part: Part) -> Arg {
        Arg::S(format!("{} › {}", self.t("options"), self.t(part.title())))
    }
}

impl Setup {
    /// A text on one line, cut to its room; a test hears of each that was.
    fn line(&mut self, p: &mut Paint, rect: Rect, text: &str, style: Style, colour: Rgb) {
        self.whole(p, text, rect.w, style);
        p.text_left(rect, text, style, colour);
    }

    fn whole(&mut self, p: &mut Paint, text: &str, room: i32, style: Style) {
        #[cfg(test)]
        if p.text.width(text, style) > room {
            self.cut.push(text.to_string());
        }
        #[cfg(not(test))]
        let _ = (p, text, room, style);
    }

    /// A text over several lines; those past the bottom are not drawn, and said to a test.
    fn words(&mut self, p: &mut Paint, rect: Rect, text: &str, style: Style, colour: Rgb) -> i32 {
        #[cfg(test)]
        if p.text.wrap(text, rect.w, style).len() as i32 * p.text.line_height(style) > rect.h {
            self.cut.push(text.to_string());
        }
        p.paragraph(rect, text, style, colour)
    }

    /// Where `act` is pressed, under the pointer or with the keyboard.
    fn place(&mut self, p: &mut Paint, rect: Rect, act: SAct) -> bool {
        self.hits.push(rect, XAct::Setup(act));
        self.places.push((act, rect));
        if self.focus == Some(act) {
            // a frame a little outside, for the keyboard and the gamepad
            let out = p.px(4.0);
            let colour = p.pal.text;
            p.c.round_frame(rect.inset(-out, -out), p.px(7.0), p.px(1.5).max(1), colour);
        }
        self.hits.is(&XAct::Setup(act))
    }

    fn button(&mut self, p: &mut Paint, rect: Rect, label: &str, act: SAct, look: Look, disabled: bool) {
        let hover = !disabled && self.hits.is(&XAct::Setup(act));
        p.button_face(rect, look, State { hover, disabled, ..State::default() });
        let (style, pal) = (p.ui(9.5), p.pal);
        self.whole(p, label, rect.w - p.px(8.0), style);
        p.text_centred(rect, label, style, if disabled { pal.disabled } else if look == Look::Primary { pal.gold_text } else { pal.text });
        if !disabled {
            self.place(p, rect, act);
        }
    }

    /// The card over the window. `ui`: the window under it, its panels taken out for the time of the drawing.
    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32), ui: &Ui) {
        let v = View { strings: &ui.strings, languages: &ui.languages, language: &ui.language, theme: &ui.theme, style: ui.style, corners: ui.corners, logo: ui.logo.as_ref(), pad: ui.wall.other.by_pad };
        self.hits.clear();
        self.places.clear();
        crate::extras_app::dim(p, size);
        let window = p.s;
        let room = |full: i32, card: f32| (full - window.px(8.0)) as f32 / (card * window.0);
        p.s = Scale(window.0 * room(size.0, CARD.0).min(room(size.1, CARD.1)).min(1.0));
        self.card(p, size, &v);
        p.s = window;
    }

    fn card(&mut self, p: &mut Paint, size: (i32, i32), v: &View) {
        let (w, h) = (p.px(CARD.0), p.px(CARD.1));
        let card = Rect::new((size.0 - w) / 2, (size.1 - h) / 2, w, h);
        self.hits.card = card;
        let pal = p.pal;
        let under = p.c.corners_under(card, p.card_radius());
        p.c.fill(card, pal.background);
        let side = Rect::new(card.x, card.y, p.px(SIDE), card.h);
        self.sidebar(p, side, v);
        let page = Rect::new(side.right() + p.px(PAD), card.y + p.px(26.0), card.w - side.w - 2 * p.px(PAD), card.h - p.px(26.0) - p.px(FOOT));
        let (title, words) = self.heading(v);
        let bold = p.bold(16.0);
        let line = p.text.line_height(bold);
        self.line(p, Rect::new(page.x, page.y, page.w, line), &title, bold, pal.text);
        let mut y = page.y + line + p.px(5.0);
        let style = p.ui(9.5);
        y += self.words(p, Rect::new(page.x, y, page.w, p.px(60.0)), &words, style, pal.muted) + p.px(14.0);
        let body = Rect::new(page.x, y, page.w, page.bottom() - y);
        match self.step {
            LANGUAGE => self.language(p, body, v),
            COLOURS => self.theme(p, body, v),
            STYLE => self.styles(p, body, v),
            ROMS => self.rom_folder(p, body, v),
            BIOS => self.firmware(p, body, v),
            PHONE => self.phone(p, body, v),
            step => unreachable!("panel {step}"),
        }
        self.footer(p, Rect::new(side.right(), card.bottom() - p.px(FOOT), card.w - side.w, p.px(FOOT)), v);
        p.close_card(card, pal.gold, &under);
    }

    fn heading(&self, v: &View) -> (String, String) {
        let (title, words) = match self.step {
            LANGUAGE if self.updated.is_some() => ("setup_glance", "setup_glance_new"),
            LANGUAGE if self.again => ("setup_glance", "setup_glance_words"),
            LANGUAGE => ("setup_welcome", "setup_welcome_words"),
            COLOURS => ("setup_colours_title", "setup_colours_words"),
            STYLE => ("setup_style_title", "setup_style_words"),
            ROMS => ("setup_roms_title", "setup_roms_words"),
            BIOS => ("setup_bios_title", "setup_bios_words"),
            PHONE => ("setup_phone_title", "setup_phone_words"),
            step => unreachable!("panel {step}"),
        };
        (v.t(title), v.t(words))
    }

    /// The logo, then the steps on one trace, as on a circuit board: done, here, to come.
    fn sidebar(&mut self, p: &mut Paint, side: Rect, v: &View) {
        let pal = p.pal;
        p.c.fill(side, pal.header);
        p.c.fill(Rect::new(side.right() - 1, side.y, 1, side.h), pal.subtle_border);
        let left = side.x + p.px(26.0);
        if let Some(logo) = v.logo {
            let w = p.px(58.0);
            let h = (logo.height as f32 * w as f32 / logo.width as f32).round() as i32;
            // « Moderne » has it in the theme's colours, as its bar; the other style as it was drawn
            let made = (w, h, (v.style == WindowStyle::Modern).then_some((pal.text, pal.gold)));
            if self.logo.0 != made {
                let whole = crate::png::resize(logo, w as usize, h as usize);
                self.logo = (made, if made.2.is_some() { crate::looks::logo(&whole, &pal) } else { whole });
            }
            // its white letter needs a dark ground: a light theme gives it one
            if made.2.is_none() && Palette::contrast(0xffffff, pal.header) < 3.0 {
                let ground = Rect::new(left, side.y + p.px(26.0), w, h).inset(-p.px(9.0), -p.px(8.0));
                p.c.round_rect(ground, p.px(6.0), 0x232323);
            }
            p.c.image(&self.logo.1, left, side.y + p.px(26.0));
        }
        // six stand closer: « Version … » is under them after an update
        let steps = self.steps();
        let (node, pitch, top) = (p.px(30.0), p.px(if steps.len() > 5 { 50.0 } else { 58.0 }), side.y + p.px(112.0));
        let x = left + node / 2;
        let trace = p.px(2.0).max(1);
        for at in 0..steps.len() - 1 {
            let from = top + at as i32 * pitch + node;
            p.c.fill(Rect::new(x - trace / 2, from, trace, pitch - node), if at < self.step { pal.gold } else { pal.border });
        }
        for (at, (name, icon)) in steps.iter().enumerate() {
            let y = top + at as i32 * pitch;
            let rect = Rect::new(left, y, node, node);
            let (here, done) = (at == self.step, at < self.step);
            let radius = p.px(5.0);
            if here {
                p.c.round_rect(rect, radius, pal.gold);
            } else {
                p.c.round_rect(rect, radius, pal.header);
                p.c.round_frame(rect, radius, trace, if done { pal.gold } else { pal.border });
            }
            if done {
                tick(p, rect.centre(), 11.0, pal.gold);
            } else {
                let size = icon_size(p, *icon, 18.0);
                p.icon(*icon, if here { pal.gold_text } else { pal.muted }, size, false, rect.centre());
            }
            let style = if here { p.bold(10.0) } else { p.ui(10.0) };
            let words = Rect::new(rect.right() + p.px(12.0), y, side.right() - rect.right() - p.px(16.0), node);
            self.line(p, words, &v.t(name), style, if here { pal.text } else { pal.muted });
        }
        // what is true on every panel, or the way out of all of them
        let foot = side.bottom() - p.px(FOOT);
        let style = p.ui(8.5);
        if self.updated.is_some() || self.again {
            if let Some(version) = &self.updated {
                let line = p.text.line_height(style);
                let words = v.strings.f("setup_version", &[("version", version.clone().into())]);
                self.line(p, Rect::new(left, foot - line - p.px(10.0), side.w - p.px(30.0), line), &words, style, pal.muted);
            }
            let rect = Rect::new(side.x + p.px(18.0), foot + p.px(15.0), side.w - p.px(36.0), p.px(32.0));
            self.button(p, rect, &v.t("setup_keep"), SAct::Keep, Look::Plain, false);
        } else {
            self.words(p, Rect::new(left, foot + p.px(4.0), side.w - p.px(38.0), p.px(FOOT - 6.0)), &v.t("setup_later"), style, pal.muted);
        }
    }

    fn footer(&mut self, p: &mut Paint, foot: Rect, v: &View) {
        let pal = p.pal;
        p.c.fill(Rect::new(foot.x, foot.y, foot.w, 1), pal.subtle_border);
        let (h, y) = (p.px(32.0), foot.y + p.px(15.0));
        // the last panel has one way out, which says so when something is left aside; the ROM folder's Next waits for a folder
        let (last, settled) = (self.step == self.steps().len() - 1, self.settled());
        let mut left_end = foot.x + p.px(PAD);
        let mut skip_all = None;
        if self.may_skip_all() {
            // a link where the other panels have Back: the button beside it stays the way on
            let (words, style) = (v.t("setup_skip_all"), p.ui(9.5));
            let rect = Rect::new(left_end - p.px(8.0), y, p.text.width(&words, style) + p.px(16.0), h);
            left_end = rect.right() + p.px(14.0);
            skip_all = Some((rect, words, style));
        }
        if self.step > 0 {
            let (left, back, style) = (foot.x + p.px(PAD), v.t("setup_back"), p.ui(9.5));
            let rect = Rect::new(left - p.px(8.0), y, p.text.width(&back, style) + p.px(32.0), h);
            let hover = self.place(p, rect, SAct::Back);
            left_end = rect.right() + p.px(14.0);
            let ink = if hover { pal.gold } else { pal.text };
            let (cx, cy, r) = ((left + p.px(3.0)) as f32, (y + h / 2) as f32, 4.5 * p.s.0);
            p.c.line((cx + r / 2.0, cy - r), (cx - r / 2.0, cy), p.s.0 * 1.6, ink);
            p.c.line((cx - r / 2.0, cy), (cx + r / 2.0, cy + r), p.s.0 * 1.6, ink);
            p.text_left(Rect::new(left + p.px(14.0), y, rect.w, h), &back, style, ink);
        }
        let next = v.t(if !last { "setup_next" } else if settled { "setup_finish" } else { "setup_skip_finish" });
        let w = wide(p, &next).max(p.px(108.0));
        let rect = Rect::new(foot.right() - p.px(PAD) - w, y, w, h);
        let mut right_end = rect.x;
        if !settled && !last {
            let skip = v.t("setup_skip");
            let w = wide(p, &skip);
            right_end = rect.x - p.px(10.0) - w;
            self.button(p, Rect::new(right_end, y, w, h), &skip, SAct::Skip, Look::Plain, false);
        }
        if let Some(note) = self.note {
            let words = v.strings.f(note, &[("panel", v.t("setup_roms").into())]);
            let (style, w) = (p.ui(8.5), right_end - left_end - p.px(14.0));
            let lines = p.text.wrap(&words, w, style).len() as i32 * p.text.line_height(style);
            let room = Rect::new(left_end, foot.y + (foot.h - lines) / 2, w, (foot.h + lines) / 2);
            self.words(p, room, &words, style, pal.gold);
        }
        self.button(p, rect, &next, SAct::Next, if settled { Look::Primary } else { Look::Plain }, !settled && !last);
        // the last place a key comes to
        if let Some((rect, words, style)) = skip_all {
            let hover = self.place(p, rect, SAct::SkipAll);
            p.text_left(Rect::new(rect.x + p.px(8.0), y, rect.w, h), &words, style, if hover { pal.gold } else { pal.muted });
        }
    }

    fn language(&mut self, p: &mut Paint, body: Rect, v: &View) {
        let pal = p.pal;
        let gap = p.px(10.0);
        let rows = (v.languages.len() as i32 + 1) / 2;
        let h = p.px(60.0).min((body.h - p.px(12.0) - (rows - 1) * gap) / rows.max(1));
        let w = (body.w - gap) / 2;
        for (at, (code, name)) in v.languages.iter().enumerate() {
            let (column, row) = (at as i32 / rows, at as i32 % rows);
            let rect = Rect::new(body.x + column * (w + gap), body.y + row * (h + gap), w, h);
            let chosen = code == v.language;
            let radius = p.px(6.0);
            let hover = self.hits.is(&XAct::Setup(SAct::Language(at)));
            p.c.round_rect(rect, radius, if chosen { pal.selected } else if hover { pal.button } else { pal.panel });
            p.c.round_frame(rect, radius, if chosen { p.px(2.0) } else { 1 }, if chosen || hover { pal.gold } else { pal.subtle_border });
            let style = if chosen { p.bold(13.0) } else { p.ui(13.0) };
            let mut right = rect.right() - p.px(18.0);
            if chosen {
                chosen_mark(p, (right - p.px(7.0), rect.centre().1));
                right -= p.px(26.0);
            }
            let mut room = right - rect.x - p.px(24.0);
            if *code == self.pc {
                let (small, words) = (p.ui(8.0), v.t("setup_this_pc"));
                let y = rect.y + (rect.h - p.text.line_height(small)) / 2;
                self.whole(p, &words, p.px(110.0), small);
                room -= p.text_right(right, y, p.px(110.0), &words, small, pal.muted) + p.px(8.0);
            }
            self.line(p, Rect::new(rect.x + p.px(18.0), rect.y, room, rect.h), name, style, pal.text);
            self.place(p, rect, SAct::Language(at));
        }
    }

    /// A theme as a small window of its own colours, its name at the foot.
    fn theme_tile(&mut self, p: &mut Paint, rect: Rect, name: &str, look: Palette, chosen: bool, act: SAct) {
        let radius = p.px(6.0);
        p.c.round_rect(rect, radius, look.background);
        p.c.clipped(Rect::new(rect.x, rect.y, rect.w, p.px(15.0)), |c| c.round_rect(rect, radius, look.header));
        let s = p.s;
        let px = |value: f32| s.px(value).max(1);
        // the header's word and its lit tile
        p.c.fill(Rect::new(rect.x + px(9.0), rect.y + px(6.0), px(20.0), px(3.0)), look.text);
        p.c.fill(Rect::new(rect.x + px(30.0), rect.y + px(6.0), px(4.0), px(3.0)), look.gold);
        p.c.fill(Rect::new(rect.x, rect.y + px(15.0), rect.w * 2 / 5, px(1.5)), look.gold);
        // Convert, and the list with a chosen row
        let convert = Rect::new(rect.x + px(9.0), rect.y + px(25.0), px(20.0), px(20.0));
        p.c.round_rect(convert, px(2.0), look.gold);
        p.c.round_rect(convert.inset(px(1.0), px(1.0)), px(1.0), look.button);
        let list = Rect::new(convert.right() + px(5.0), convert.y, rect.right() - px(9.0) - convert.right() - px(5.0), px(20.0));
        p.c.fill(list, look.field);
        p.c.fill(Rect::new(list.x, list.y, list.w, px(7.0)), look.selected);
        for (row, share, ink) in [(2.5, 0.5, look.text), (9.0, 0.35, look.muted), (15.0, 0.42, look.muted)] {
            p.c.fill(Rect::new(list.x + px(4.0), list.y + px(row), (list.w as f32 * share) as i32, px(2.0)), ink);
        }
        // a long name is written a little smaller (Japanese's « Anthracite and gold »)
        let (room, usual) = (rect.w - px(13.0), p.ui(8.5));
        let style = if p.text.width(name, usual) > room { p.ui(7.0) } else { usual };
        self.line(p, Rect::new(rect.x + px(9.0), rect.bottom() - px(23.0), room, px(20.0)), name, style, look.text);
        self.tile_edge(p, rect, chosen, act);
    }

    fn tile_edge(&mut self, p: &mut Paint, rect: Rect, chosen: bool, act: SAct) {
        let (radius, pal) = (p.px(6.0), p.pal);
        let hover = self.hits.is(&XAct::Setup(act));
        p.c.round_frame(rect, radius, if chosen { p.px(2.0) } else { 1 }, if chosen || hover { pal.gold } else { pal.border });
        if chosen {
            chosen_mark(p, (rect.right() - p.px(13.0), rect.y + p.px(13.0)));
        }
        self.place(p, rect, act);
    }

    fn theme(&mut self, p: &mut Paint, body: Rect, v: &View) {
        let (gap, h) = (p.px(9.0), p.px(76.0));
        let w = (body.w - 3 * gap) / 4;
        let spot = |at: i32| Rect::new(body.x + (at % 4) * (w + gap), body.y + (at / 4) * (h + gap), w, h);
        let mut count = 0;
        for name in crate::theme::names() {
            self.theme_tile(p, spot(count), &v.t(&format!("theme_{name}")), Palette::named(name), name == v.theme, SAct::Theme(count as usize));
            count += 1;
        }
        // the player's own: as wide as two, its two colours shown beside their names
        let own = v.theme == CUSTOM;
        let rect = Rect { w: 2 * w + gap, ..spot(count) };
        let (background, accent) = self.custom().unwrap_or(crate::theme::CUSTOM_START);
        let look = Palette::custom(background, accent);
        p.c.round_rect(rect, p.px(6.0), look.background);
        let r = 15.0 * p.s.0;
        let (cx, cy) = ((rect.x + p.px(33.0)) as f32, rect.centre().1 as f32);
        for (x, colour) in [(cx + r * 1.15, look.gold), (cx, background)] {
            p.c.disc(x, cy, r, look.border);
            p.c.disc(x, cy, r - p.s.0, colour);
        }
        let (style, small) = (p.bold(9.5), p.ui(8.5));
        let (line, below) = (p.text.line_height(style), p.text.line_height(small));
        let (x, y) = (rect.x + p.px(80.0), rect.y + (rect.h - line - below) / 2);
        let room = rect.right() - x - p.px(26.0);
        self.line(p, Rect::new(x, y, room, line), &v.t("setup_own"), style, look.text);
        self.line(p, Rect::new(x, y + line, room + p.px(18.0), below), &v.t("setup_own_words"), small, look.muted);
        self.tile_edge(p, rect, own, SAct::Own);
        if own {
            self.own_colours(p, Rect::new(body.x, rect.bottom() + p.px(14.0), body.w, body.bottom() - rect.bottom() - p.px(14.0)), v);
        }
    }

    /// The two colours, each with its swatch, its value to type and the system's own chooser, all as wide as each other; then what the
    /// window makes of them when it is not what was typed.
    fn own_colours(&mut self, p: &mut Paint, area: Rect, v: &View) {
        let pal = p.pal;
        let labels = [v.t("theme_background"), v.t("theme_accent")];
        let (style, between, h) = (p.ui(9.5), p.px(26.0), p.px(30.0));
        let words: i32 = labels.iter().map(|label| p.text.width(label, style)).sum();
        let field_w = p.text.width("#DDDDDD", style) + p.px(16.0);
        let choose = ((area.w - between - words) / 2 - p.px(54.0) - field_w).min(p.px(110.0));
        let mut x = area.x;
        for (at, label) in labels.iter().enumerate() {
            let width = p.text.width(label, style);
            p.text_left(Rect::new(x, area.y, width, h), label, style, pal.text);
            let swatch = Rect::new(x + width + p.px(12.0), area.y, p.px(30.0), h);
            p.c.round_rect(swatch, p.px(4.0), pal.border);
            p.c.round_rect(swatch.inset(1, 1), p.px(3.0), parse_colour(&self.colours[at]).unwrap_or(pal.field));
            let field = Rect::new(swatch.right() + p.px(6.0), area.y, field_w, h);
            let hover = self.hits.is(&XAct::Setup(SAct::Field(at)));
            let typing = self.editing.as_mut().filter(|(number, _)| *number == at).map(|(_, editing)| editing);
            p.text_field(field, &self.colours[at], false, style, State { hover, ..State::default() }, typing);
            self.place(p, field, SAct::Field(at));
            x = field.right() + p.px(6.0);
            if !self.no_chooser && !v.pad {
                self.button(p, Rect::new(x, area.y, choose, h), &v.t("theme_pick_colour"), SAct::Colour(at), Look::Plain, false);
                x += choose;
            }
            x += between;
        }
        let said = match self.custom() {
            None => v.t("theme_colour_invalid"),
            Some((background, accent)) => match crate::theme::readable_accent(background, accent) {
                shown if shown != accent => v.strings.f("theme_accent_moved", &[("colour", hex(shown).into())]),
                _ => return,
            },
        };
        let small = p.ui(8.5);
        self.words(p, Rect::new(area.x, area.y + h + p.px(5.0), area.w, area.h - h), &said, small, pal.muted);
    }

    /// The two styles side by side: the window in small, in the colours just chosen, its name under it.
    fn styles(&mut self, p: &mut Paint, body: Rect, v: &View) {
        let pal = p.pal;
        let gap = p.px(14.0);
        let (w, h) = ((body.w - gap) / 2, p.px(236.0).min(body.h - p.px(12.0)));
        for (at, style) in WindowStyle::ALL.into_iter().enumerate() {
            let rect = Rect::new(body.x + at as i32 * (w + gap), body.y, w, h);
            let (act, chosen) = (SAct::Style(at), style == v.style);
            let hover = self.hits.is(&XAct::Setup(act));
            p.c.round_rect(rect, p.px(6.0), if chosen { pal.selected } else if hover { pal.button } else { pal.panel });
            let foot = p.px(46.0);
            let window = Rect::new(rect.x + p.px(14.0), rect.y + p.px(14.0), rect.w - p.px(28.0), rect.h - p.px(14.0) - foot);
            // each in its own corners, whatever the window has now
            let kept = p.c.corners;
            p.c.corners = if style == WindowStyle::Modern { CORNERS_USUAL } else { v.corners };
            if style == WindowStyle::Modern { modern_window(p, window) } else { classic_window(p, window) }
            p.c.corners = kept;
            let name = if chosen { p.bold(12.0) } else { p.ui(12.0) };
            self.line(p, Rect::new(window.x, rect.bottom() - foot, window.w - p.px(26.0), foot), &v.t(&format!("window_style_{}", style.name())), name, pal.text);
            // the mark beside the name: in the corner it would hide a part of the drawing
            p.c.round_frame(rect, p.px(6.0), if chosen { p.px(2.0) } else { 1 }, if chosen || hover { pal.gold } else { pal.subtle_border });
            if chosen {
                chosen_mark(p, (window.right() - p.px(9.0), rect.bottom() - foot / 2));
            }
            self.place(p, rect, act);
        }
    }

    fn rom_folder(&mut self, p: &mut Paint, body: Rect, v: &View) {
        let pal = p.pal;
        // what is promised, true in every case: a folder is kept, no game is read
        let (style, own) = (p.ui(9.0), self.roms.as_ref().is_some_and(|folder| folder.listed));
        let line = p.text.line_height(style);
        let foot = body.bottom() - line - p.px(16.0);
        let promise = v.t(if own { "setup_roms_own" } else { "setup_roms_promise" });
        tick(p, (body.x + p.px(6.0), foot + line / 2), 10.0, pal.success);
        self.line(p, Rect::new(body.x + p.px(20.0), foot, body.w - p.px(20.0), line), &promise, style, pal.muted);
        let path = self.looking.clone().or(self.roms.as_ref().map(|folder| folder.path.clone()));
        let Some(path) = path else {
            // where a folder can be dropped, or chosen
            let area = Rect::new(body.x, body.y, body.w, foot - body.y - p.px(16.0));
            p.c.round_rect(area, p.px(8.0), pal.panel);
            p.c.dashed_frame(area.inset(p.px(5.0), p.px(5.0)), pal.border, p.px(6.0));
            let (icon, middle) = (p.px(44.0), area.centre());
            p.icon(Icon::RomFolder, pal.gold, icon, false, (middle.0, middle.1 - p.px(42.0)));
            let (style, words) = (p.ui(10.5), v.t("setup_roms_drop"));
            self.whole(p, &words, area.w - p.px(24.0), style);
            p.text_centred(Rect::new(area.x, middle.1 - p.px(12.0), area.w, p.px(24.0)), &words, style, pal.text);
            let choose = v.t("setup_choose_folder");
            let w = wide(p, &choose);
            self.button(p, Rect::new(middle.0 - w / 2, middle.1 + p.px(22.0), w, p.px(32.0)), &choose, SAct::RomFolder, Look::Convert, false);
            return;
        };
        // the folder chosen
        let (h, change) = (p.px(34.0), v.t("setup_change"));
        let change_w = wide(p, &change);
        let field = Rect::new(body.x, body.y, body.w - change_w - p.px(8.0), h);
        p.c.round_rect(field, p.px(4.0), pal.border);
        p.c.round_rect(field.inset(1, 1), p.px(3.0), pal.field);
        let icon = p.px(18.0);
        p.icon(Icon::Folder, pal.gold, icon, false, (field.x + p.px(19.0), field.centre().1));
        let (style, room) = (p.ui(10.0), field.w - p.px(48.0));
        let shown = p.text.elide_folder(&path, room, style);
        p.text_left(Rect::new(field.x + p.px(38.0), field.y, room, h), &shown, style, pal.text);
        self.button(p, Rect::new(field.right() + p.px(8.0), body.y, change_w, h), &change, SAct::RomFolder, Look::Plain, false);
        // what its subfolders' names say
        let mut y = field.bottom() + p.px(16.0);
        let (bold, small) = (p.bold(10.0), p.ui(9.0));
        let line = p.text.line_height(bold);
        let folder = self.roms.clone().filter(|_| self.looking.is_none());
        let Some(folder) = folder.filter(|folder| !folder.machines.is_empty()) else {
            let (title, words) = match &self.roms {
                _ if self.looking.is_some() => ("setup_roms_looking", ""),
                Some(folder) if folder.answered => ("setup_roms_kept", "setup_roms_unknown"),
                _ => ("setup_roms_kept", "setup_roms_silent"),
            };
            self.line(p, Rect::new(body.x, y, body.w, line), &v.t(title), bold, pal.text);
            y += line + p.px(6.0);
            if !words.is_empty() {
                let words = v.strings.f(words, &[("button", v.t("roms_title").into())]);
                self.words(p, Rect::new(body.x, y, body.w, foot - y), &words, small, pal.muted);
            }
            return;
        };
        let title = v.count("setup_roms_found", folder.machines.len());
        let width = p.text.draw(p.c, &title, body.x, y, bold, pal.text);
        if !folder.model.is_empty() {
            let x = body.x + width + p.px(12.0);
            let sorted = v.strings.f("setup_roms_sorted", &[("model", folder.model.clone().into())]);
            self.line(p, Rect::new(x, y + p.px(1.0), body.right() - x, line), &sorted, small, pal.muted);
        }
        y += line + p.px(10.0);
        let (gap, chip, columns) = (p.px(7.0), p.px(26.0), 3);
        let w = (body.w - (columns - 1) * gap) / columns;
        let rows = ((foot - p.px(12.0) - y + gap) / (chip + gap)).clamp(1, 5);
        let fits = (rows * columns) as usize;
        let more = folder.machines.len() > fits;
        let shown = if more { fits - 1 } else { folder.machines.len() };
        for at in 0..shown + usize::from(more) {
            let rect = Rect::new(body.x + (at as i32 % columns) * (w + gap), y + (at as i32 / columns) * (chip + gap), w, chip);
            p.c.round_rect(rect, p.px(4.0), pal.panel);
            let inside = rect.inset(p.px(8.0), 0);
            let Some((name, own)) = folder.machines.get(at).filter(|_| at < shown) else {
                self.line(p, inside, &v.count("setup_roms_more", folder.machines.len() - shown), small, pal.muted);
                continue;
            };
            // the machine's name whole, its folder in what is left
            let top = rect.y + (rect.h - p.text.line_height(small)) / 2;
            let words = p.text.draw(p.c, name, inside.x, top, small, pal.text);
            p.text_right(inside.right(), top, (inside.w - words - p.px(4.0)).max(0), own, small, pal.muted);
        }
    }

    fn firmware(&mut self, p: &mut Paint, body: Rect, v: &View) {
        let pal = p.pal;
        // the folder, and what is done with it
        let card = Rect::new(body.x, body.y, body.w, p.px(58.0));
        plate(p, card);
        let (h, middle) = (p.px(32.0), card.centre().1);
        let folder = self.bios.folder.clone();
        let search = self.bios.search;
        let known = folder.is_some();
        let (path, beside) = folder.unwrap_or_default();
        let by_content = v.t("setup_bios_by_content");
        // its two lines, then its buttons from the right: the main one first
        let (top, below, buttons): (String, String, Vec<(&str, SAct, Look)>) = match search {
            Search::Before if known => (path, if beside { v.t("setup_bios_beside") } else { by_content },
                                        vec![("setup_bios_search", SAct::BiosSearch, Look::Convert), ("setup_bios_other", SAct::BiosFolder, Look::Plain)]),
            Search::Before => (v.t("setup_bios_any"), by_content, vec![("setup_choose_folder", SAct::BiosFolder, Look::Convert)]),
            Search::Running(files) => (v.count("setup_bios_searching", files as usize), path, vec![("setup_bios_stop", SAct::BiosStop, Look::Plain)]),
            Search::Done { found: 0, choose: choose @ 1.., .. } => (v.count("setup_bios_choose", choose), v.strings.f("setup_bios_choose_words", &[("place", v.place(Part::Machines))]),
                                                                    vec![("setup_bios_other", SAct::BiosFolder, Look::Convert)]),
            Search::Done { found: 0, already: 1.., .. } => (v.t("setup_bios_nothing_new"), v.t("setup_bios_already"), vec![("setup_bios_other", SAct::BiosFolder, Look::Plain)]),
            Search::Done { found: 0, limited: limited @ 1.., .. } => (v.count("setup_bios_limited", limited), v.t("setup_bios_limited_words"),
                                                                      vec![("setup_bios_other", SAct::BiosFolder, Look::Convert)]),
            Search::Done { found: 0, .. } => (v.t("setup_bios_none"), v.t("setup_bios_none_words"), vec![("setup_bios_other", SAct::BiosFolder, Look::Convert)]),
            Search::Failed { copy } => (v.t(if copy { "setup_bios_copy_failed" } else { "setup_bios_search_failed" }), v.t("setup_bios_log"),
                                        vec![("setup_bios_other", SAct::BiosFolder, Look::Convert)]),
            Search::Done { found, choose, .. } => (v.count("setup_bios_found", found), if choose > 0 { v.count("setup_bios_choose_also", choose) } else { v.t("setup_bios_found_words") },
                                           vec![("setup_bios_copy", SAct::BiosCopy, Look::Primary), ("setup_bios_other", SAct::BiosFolder, Look::Plain)]),
            Search::Copying => (v.t("setup_bios_copying"), v.t("setup_bios_found_words"), Vec::new()),
            Search::Copied { copied, failed } => (v.count("setup_bios_copied", copied), if failed > 0 { v.count("setup_bios_failed", failed) } else { v.t("setup_bios_copied_words") },
                                                  vec![("setup_bios_other", SAct::BiosFolder, Look::Plain)]),
        };
        let mut right = card.right() - p.px(13.0);
        for (label, act, look) in buttons {
            let label = v.t(label);
            let w = wide(p, &label);
            self.button(p, Rect::new(right - w, middle - h / 2, w, h), &label, act, look, false);
            right -= w + p.px(8.0);
        }
        let icon_at = (card.x + p.px(28.0), middle);
        match search {
            Search::Running(_) | Search::Copying => p.spinner(icon_at, 11.0 * p.s.0, spin(), pal.gold),
            Search::Copied { failed: 0, .. } => {
                p.c.disc(icon_at.0 as f32, icon_at.1 as f32, 12.0 * p.s.0, pal.success);
                tick(p, icon_at, 12.0, pal.background);
            }
            _ => {
                let size = p.px(24.0);
                p.icon(if matches!(search, Search::Before) { Icon::Folder } else { Icon::Chip }, pal.gold, size, false, icon_at);
            }
        }
        let (style, small) = (p.bold(9.5), p.ui(8.5));
        let x = card.x + p.px(54.0);
        let room = right - x - p.px(4.0);
        let y = card.y + (card.h - p.text.line_height(style) - p.text.line_height(small)) / 2;
        // a path is cut in its middle; words must be whole
        for (words, style, y, ink, is_path) in [(top, style, y, if matches!(search, Search::Copied { failed: 0, .. }) { pal.success } else { pal.text }, known && search == Search::Before),
                                                (below, small, y + p.text.line_height(style), pal.muted, matches!(search, Search::Running(_)))] {
            if !is_path {
                self.whole(p, &words, room, style);
            }
            let shown = p.text.elide_folder(&words, room, style);
            p.text.draw(p.c, &shown, x, y, style, ink);
        }
        // the machines, on one board that the search fills
        let looked = !matches!(search, Search::Before | Search::Running(_) | Search::Failed { .. });
        let mut y = card.bottom() + p.px(13.0);
        // the rows stand as far apart as they may: a longer list is set closer
        let (small, columns) = (p.ui(8.5), 4);
        let line = p.text.line_height(small);
        let rows = |machines: &[(String, bool)]| (machines.len() as i32 + columns - 1) / columns;
        let room = body.bottom() - y - 2 * (line + p.px(9.0)) - line - p.px(2.0);
        let pitch = (room / (rows(&self.bios.own) + rows(&self.bios.some)).max(1)).clamp(p.px(19.0), p.px(34.0));
        for (title, machines) in [("setup_bios_own", self.bios.own.clone()), ("setup_bios_some", self.bios.some.clone())] {
            if machines.is_empty() {
                continue;
            }
            let style = p.ui(8.5);
            let line = p.text.line_height(style);
            self.line(p, Rect::new(body.x, y, body.w, line), &v.t(title), style, pal.muted);
            y += line + p.px(5.0);
            let gap = p.px(7.0);
            let (chip, w) = (pitch - gap.min(pitch / 5), (body.w - (columns - 1) * gap) / columns);
            for (at, (name, held)) in machines.iter().enumerate() {
                let rect = Rect::new(body.x + (at as i32 % columns) * (w + gap), y + (at as i32 / columns) * pitch, w, chip);
                let radius = p.px(4.0);
                let missing = looked && !held;
                if missing {
                    p.c.round_frame(rect, radius, 1, pal.subtle_border);
                } else {
                    p.c.round_rect(rect, radius, pal.panel);
                }
                // the tick has its own room, whether it is there or not: a name never touches it
                self.line(p, Rect::new(rect.x + p.px(8.0), rect.y, rect.w - p.px(30.0), rect.h), name, style, if missing { pal.muted } else { pal.text });
                if *held {
                    tick(p, (rect.right() - p.px(12.0), rect.centre().1), 9.0, pal.success);
                }
            }
            y += rows(&machines) * pitch + p.px(4.0);
        }
        let words = v.strings.f(if looked { "setup_bios_rest" } else { "setup_bios_add" }, &[("place", v.place(Part::Machines))]);
        let style = p.ui(8.5);
        self.words(p, Rect::new(body.x, y + p.px(1.0), body.w, body.bottom() - y), &words, style, pal.muted);
    }

    /// The app. A phone gets it by itself from the code (scan, open, allow); « or » the PC fetches the file, and the cable's way is said once that is asked.
    fn phone(&mut self, p: &mut Paint, body: Rect, v: &View) {
        let pal = p.pal;
        let app = self.app.clone().unwrap_or_default();
        let there = app.fetch == Fetch::There;
        let code = app.code().filter(|_| matches!(app.fetch, Fetch::Before | Fetch::Failed));
        self.code_at = Rect::default();
        let small = p.ui(8.5);
        let Some(code) = code else {
            // the PC's way, asked for (or no code to show): the file, then the three things to do with a cable
            let card = Rect::new(body.x, body.y, body.w, p.px(66.0));
            self.app_plate(p, card, &app, v);
            let last = self.steps_of(p, Rect::new(body.x + p.px(15.0), card.bottom() + p.px(26.0), body.w - p.px(15.0), 0), p.px(48.0), "setup_phone_cable", there, v);
            let x = body.x + p.px(54.0);
            self.words(p, Rect::new(x, last + p.px(24.0), body.right() - x, body.bottom() - last - p.px(24.0)), &v.t("setup_phone_note"), small, pal.muted);
            return;
        };
        // the code at the left, the three things to do beside it
        let module = p.code_module();
        let side = Paint::code_side(&code, module);
        p.code(&code, body.x, body.y, module);
        self.code_at = Rect::new(body.x, body.y, side, side);
        let beside = body.x + side + p.px(20.0);
        let pitch = p.px(40.0).min((side - p.px(26.0)) / 2);
        self.steps_of(p, Rect::new(beside, body.y + (side - 2 * pitch - p.px(26.0)) / 2, body.right() - beside, 0), pitch, "setup_phone", false, v);
        // « or »: a thin line with the word in it, then the PC's way
        let (style, y) = (p.ui(9.5), body.y + side + p.px(12.0));
        let (or, line) = (v.t("setup_phone_or"), p.text.line_height(style));
        let wide = p.text.width(&or, style);
        let middle = body.x + body.w / 2;
        for (from, to) in [(body.x, middle - wide / 2 - p.px(10.0)), (middle + wide / 2 + p.px(10.0), body.right())] {
            p.c.fill(Rect::new(from, y + line / 2, (to - from).max(0), 1), pal.subtle_border);
        }
        p.text.draw(p.c, &or, middle - wide / 2, y, style, pal.muted);
        let card = Rect::new(body.x, y + line + p.px(10.0), body.w, p.px(58.0));
        self.app_plate(p, card, &app, v);
        self.words(p, Rect::new(body.x, card.bottom() + p.px(10.0), body.w, body.bottom() - card.bottom() - p.px(10.0)), &v.t("setup_phone_note"), small, pal.muted);
    }

    /// The three things to do, on one trace as the panels are, from `at` (its width: the room of the words), `pitch` apart; lit once `done`. The foot of the last.
    fn steps_of(&mut self, p: &mut Paint, at: Rect, pitch: i32, key: &str, done: bool, v: &View) -> i32 {
        let pal = p.pal;
        let disc = p.px(26.0);
        let (style, number) = (p.ui(10.5), p.bold(9.5));
        let (edge, thick) = (if done { pal.gold } else { pal.border }, p.px(2.0).max(1));
        for step in 0..3 {
            let rect = Rect::new(at.x, at.y + step * pitch, disc, disc);
            let (cx, cy) = rect.centre();
            if step < 2 {
                p.c.fill(Rect::new(cx - thick / 2, rect.bottom(), thick, pitch - disc), edge);
            }
            p.c.disc(cx as f32, cy as f32, disc as f32 / 2.0, edge);
            p.c.disc(cx as f32, cy as f32, disc as f32 / 2.0 - thick as f32, pal.background);
            p.text_centred(rect, &(step + 1).to_string(), number, if done { pal.gold } else { pal.muted });
            let x = at.x + p.px(39.0);
            self.line(p, Rect::new(x, rect.y, at.right() - x, disc), &v.t(&format!("{key}_{}", step + 1)), style, pal.text);
        }
        at.y + 2 * pitch + disc
    }

    /// The app's file in its plate: what it is, how far it is, where it is, and the button of what can be done with it.
    fn app_plate(&mut self, p: &mut Paint, card: Rect, app: &AppFile, v: &View) {
        let pal = p.pal;
        let there = app.fetch == Fetch::There;
        plate(p, card);
        let (label, act, look) = match app.fetch {
            Fetch::Before | Fetch::Failed => ("setup_phone_get", SAct::PhoneGet, Look::Convert),
            Fetch::Running(_) => ("setup_bios_stop", SAct::PhoneStop, Look::Plain),
            Fetch::There => ("setup_phone_show", SAct::PhoneShow, Look::Convert),
        };
        let (h, middle, label) = (p.px(32.0), card.centre().1, v.t(label));
        let w = wide(p, &label);
        let right = card.right() - p.px(13.0) - w;
        self.button(p, Rect::new(right, middle - h / 2, w, h), &label, act, look, false);
        let icon_at = (card.x + p.px(28.0), middle);
        if there {
            p.c.disc(icon_at.0 as f32, icon_at.1 as f32, 12.0 * p.s.0, pal.success);
            tick(p, icon_at, 12.0, pal.background);
        } else {
            let size = icon_size(p, Icon::Phone, 28.0);
            p.icon(Icon::Phone, if app.fetch == Fetch::Failed { pal.error } else { pal.gold }, size, false, icon_at);
        }
        let (style, small) = (p.bold(9.5), p.ui(8.5));
        let (line, below) = (p.text.line_height(style), p.text.line_height(small));
        let x = card.x + p.px(54.0);
        let room = right - x - p.px(12.0);
        if app.fetch == Fetch::Failed {
            let words = v.t("setup_phone_failed");
            let high = p.text.wrap(&words, room, small).len() as i32 * below;
            self.words(p, Rect::new(x, middle - high / 2, room, card.bottom() - middle + high / 2), &words, small, pal.text);
        } else {
            let y = middle - (line + below + p.px(2.0)) / 2;
            // a file's name, a folder: cut in the middle, not in a word
            let name = p.text.elide_folder(&app.name(), room, style);
            p.text.draw(p.c, &name, x, y, style, if there { pal.success } else { pal.text });
            let y = y + line + p.px(2.0);
            match app.fetch {
                Fetch::Running(share) => {
                    let words = v.strings.f("phone_share", &[("share", Arg::N((share * 100.0).floor() as f64))]);
                    let (number, high) = (p.px(42.0), p.px(4.0).max(2));
                    self.whole(p, &words, number, small);
                    p.text_right(x + room, y, number, &words, small, pal.muted);
                    let bar = Rect::new(x, y + (below - high) / 2, room - number, high);
                    p.c.round_rect(bar, high / 2, pal.border);
                    let done = Rect { w: ((bar.w as f32 * share) as i32).clamp(high, bar.w), ..bar };
                    p.c.round_rect(done, high / 2, pal.gold);
                }
                Fetch::There => {
                    let folder = p.text.elide_folder(&app.folder(), room, small);
                    p.text.draw(p.c, &folder, x, y, small, pal.muted);
                }
                _ if app.bytes > 0.0 => {
                    let size = crate::bundle::megabytes(v.strings, v.language, app.bytes);
                    self.line(p, Rect::new(x, y, room, below), &size, small, pal.muted);
                }
                _ => {}
            }
        }
    }

    #[cfg(test)]
    pub fn places(&self) -> Vec<(SAct, Rect)> {
        self.places.clone()
    }

    /// The period of what moves on this panel; a download's events draw it again themselves.
    pub fn moving(&self) -> Option<u64> {
        (self.step == BIOS && matches!(self.bios.search, Search::Running(_) | Search::Copying)).then_some(40)
    }
}

/// The spinner's place, a turn a second.
fn spin() -> f32 {
    if cfg!(test) {
        return 0.1;
    }
    (std::time::SystemTime::now().duration_since(std::time::UNIX_EPOCH).map_or(0, |now| now.as_millis() % 1000) as f32) / 1000.0
}
