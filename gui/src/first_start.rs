//! The panels of a first start (Arthur, 29 December 2026): the language, the colours, the ROM folder, the BIOS, over the real window, and the
//! same four once after an update, each on the player's present choice. DESIGN ONLY: this file draws them from `Setup`, in English, for his
//! word on the pictures (first_start_scenes.rs). Nothing of the window opens it yet. The panels will ask with the requests that exist:
//! `strings`, `preferences`, `rom_library_set`, `firmware_search`, `firmware_fetch`; the words go to interface_strings then.

use crate::gfx::{Image, Rect};
use crate::icons::Icon;
use crate::paint::{Look, Paint, State};
use crate::theme::{hex, Palette, Rgb, CUSTOM};

/// The card, in design pixels: it fits the least window (1060 x 530) and never grows, so every panel is laid out once.
const CARD: (f32, f32) = (840.0, 498.0);
const SIDE: f32 = 208.0;
const PAD: f32 = 30.0;
const FOOT: f32 = 62.0;

const STEPS: [(&str, Icon); 4] = [("Language", Icon::Globe), ("Colours", Icon::Palette), ("ROM folder", Icon::Folder), ("BIOS", Icon::Chip)];

/// What of a machine's BIOS is known.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Held {
    /// Nothing was looked for.
    Unknown,
    Found,
    Missing,
}

#[derive(Clone, PartialEq, Debug)]
pub enum Search {
    Before,
    /// The files looked at so far, and the spinner's place.
    Running(u64, f32),
    /// The files found.
    Done(u32),
    /// Copied into the converter's own folder.
    Copied(u32),
}

pub struct RomFolder {
    pub path: String,
    /// The family of folders recognised.
    pub model: String,
    /// The machines whose folder is there, with their games when they were counted in time.
    pub machines: Vec<(String, Option<u32>)>,
    /// « Also add these games to the list »: not decided (None: not offered).
    pub add: Option<bool>,
}

pub struct Bios {
    /// The folder proposed, and why.
    pub folder: Option<(String, String)>,
    pub search: Search,
    /// The machines that start only with the player's own, then those that ask for it in some games.
    pub needs: Vec<(String, Held)>,
    pub some: Vec<(String, Held)>,
}

/// What the keyboard and the gamepad are on.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Focus {
    /// The mouse is used: no frame.
    Nothing,
    Next,
    Tile(usize),
}

pub struct Setup {
    pub step: usize,
    /// The version, for a player who had an earlier one.
    pub updated: Option<String>,
    pub languages: Vec<(String, String)>,
    pub language: String,
    /// The one of this PC.
    pub detected: String,
    pub theme: String,
    pub custom: (Rgb, Rgb),
    pub themes: Vec<(String, String)>,
    pub roms: Option<RomFolder>,
    pub bios: Bios,
    pub focus: Focus,
}

fn thousands(count: u64) -> String {
    let digits = count.to_string();
    let mut out = String::new();
    for (at, digit) in digits.chars().enumerate() {
        if at > 0 && (digits.len() - at) % 3 == 0 {
            out.push(',');
        }
        out.push(digit);
    }
    out
}

fn tick(p: &mut Paint, centre: (i32, i32), size: f32, colour: Rgb) {
    let (x, y, s) = (centre.0 as f32, centre.1 as f32, size * p.s.0);
    let width = p.s.0 * 1.8;
    p.c.line((x - 0.5 * s, y), (x - 0.12 * s, y + 0.38 * s), width, colour);
    p.c.line((x - 0.12 * s, y + 0.38 * s), (x + 0.52 * s, y - 0.36 * s), width, colour);
}

/// The gold disc with a tick: what is chosen.
fn chosen_mark(p: &mut Paint, centre: (i32, i32)) {
    let (pal, r) = (p.pal, 8.5 * p.s.0);
    p.c.disc(centre.0 as f32, centre.1 as f32, r, pal.gold);
    tick(p, centre, 9.0, pal.gold_text);
}

/// The frame of the keyboard and the gamepad, a little outside what it is on.
fn focus_ring(p: &mut Paint, rect: Rect) {
    let out = p.px(4.0);
    let colour = p.pal.text;
    p.c.round_frame(rect.inset(-out, -out), p.px(7.0), p.px(1.5).max(1), colour);
}

fn button(p: &mut Paint, rect: Rect, label: &str, look: Look) {
    p.button_face(rect, look, State::default());
    let (style, ink) = (p.ui(9.5), if look == Look::Primary { p.pal.gold_text } else { p.pal.text });
    p.text_centred(rect, label, style, ink);
}

/// How wide a button of these words is.
fn wide(p: &mut Paint, label: &str) -> i32 {
    let style = p.ui(9.5);
    (p.text.width(label, style) + p.px(30.0)).max(p.px(88.0))
}

pub fn paint(setup: &Setup, logo: Option<&Image>, p: &mut Paint, size: (i32, i32)) {
    crate::extras_app::dim(p, size);
    let (w, h) = (p.px(CARD.0), p.px(CARD.1));
    let card = Rect::new((size.0 - w) / 2, (size.1 - h) / 2, w, h);
    let pal = p.pal;
    let under = p.c.corners_under(card, p.px(crate::paint::CARD_RADIUS));
    p.c.fill(card, pal.background);
    let side = Rect::new(card.x, card.y, p.px(SIDE), card.h);
    sidebar(setup, logo, p, side);
    let page = Rect::new(side.right() + p.px(PAD), card.y + p.px(26.0), card.w - side.w - 2 * p.px(PAD), card.h - p.px(26.0) - p.px(FOOT));
    let (title, words) = heading(setup);
    let bold = p.bold(16.0);
    p.text.draw(p.c, &title, page.x, page.y, bold, pal.text);
    let mut y = page.y + p.text.line_height(bold) + p.px(5.0);
    let style = p.ui(9.5);
    y += p.paragraph(Rect::new(page.x, y, page.w, page.h), &words, style, pal.muted) + p.px(16.0);
    let body = Rect::new(page.x, y, page.w, page.bottom() - y);
    match setup.step {
        0 => language(setup, p, body),
        1 => colours(setup, p, body),
        2 => roms(setup, p, body),
        _ => bios(setup, p, body),
    }
    footer(setup, p, Rect::new(side.right(), card.bottom() - p.px(FOOT), card.w - side.w, p.px(FOOT)));
    p.close_card(card, pal.gold, &under);
}

fn heading(setup: &Setup) -> (String, String) {
    let (title, words) = match setup.step {
        0 if setup.updated.is_some() => ("Your settings, at a glance", "New in this version: these four choices in one place. Yours are already selected, so going through them changes nothing."),
        0 => ("Welcome to Retro-Recomp", "Four quick choices and you are ready. First, your language."),
        1 => ("Pick your colours", "The window changes as you choose. You can also make your own from two colours."),
        2 => ("Do you have a ROM folder?", "If all your games are already in one folder, show it here: each machine will find its own inside. If not, skip this and drop your games on the window whenever you like."),
        _ => ("BIOS files, if you have any", "Most machines need nothing from you: the Neo Geo starts with NeoFree BIOS, which is built in. The ones below ask for your own files."),
    };
    (title.into(), words.into())
}

/// The logo, then the four steps on one trace, as on a circuit board: done, here, to come.
fn sidebar(setup: &Setup, logo: Option<&Image>, p: &mut Paint, side: Rect) {
    let pal = p.pal;
    p.c.fill(side, pal.header);
    p.c.fill(Rect::new(side.right() - 1, side.y, 1, side.h), pal.subtle_border);
    let left = side.x + p.px(26.0);
    if let Some(logo) = logo {
        let w = p.px(58.0);
        let h = (logo.height as f32 * w as f32 / logo.width as f32).round() as i32;
        let small = crate::png::resize(logo, w as usize, h as usize);
        // its white letter needs a dark ground: a light theme gives it one
        if Palette::contrast(0xffffff, pal.header) < 3.0 {
            let ground = Rect::new(left, side.y + p.px(26.0), w, h).inset(-p.px(9.0), -p.px(8.0));
            p.c.round_rect(ground, p.px(6.0), 0x232323);
        }
        p.c.image(&small, left, side.y + p.px(26.0));
    }
    let (node, pitch, top) = (p.px(30.0), p.px(58.0), side.y + p.px(112.0));
    let x = left + node / 2;
    let trace = p.px(2.0).max(1);
    for at in 0..STEPS.len() - 1 {
        let from = top + at as i32 * pitch + node;
        let lit = at < setup.step;
        p.c.fill(Rect::new(x - trace / 2, from, trace, pitch - node), if lit { pal.gold } else { pal.border });
    }
    for (at, (name, icon)) in STEPS.iter().enumerate() {
        let y = top + at as i32 * pitch;
        let rect = Rect::new(left, y, node, node);
        let (here, done) = (at == setup.step, at < setup.step);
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
            let icon_size = p.px(18.0);
            p.icon(*icon, if here { pal.gold_text } else { pal.muted }, icon_size, false, rect.centre());
        }
        let style = if here { p.bold(10.0) } else { p.ui(10.0) };
        let words = Rect::new(rect.right() + p.px(12.0), y, side.right() - rect.right() - p.px(20.0), node);
        p.text_left(words, name, style, if here { pal.text } else { pal.muted });
    }
    // what is true on every panel, or the way out of all of them
    let foot = side.bottom() - p.px(FOOT);
    if let Some(version) = &setup.updated {
        let style = p.ui(8.5);
        let line = p.text.line_height(style);
        p.text.draw(p.c, &format!("Version {version}"), left, foot - line - p.px(10.0), style, pal.muted);
        let rect = Rect::new(side.x + p.px(18.0), foot + p.px(15.0), side.w - p.px(36.0), p.px(32.0));
        button(p, rect, "Keep my settings", Look::Plain);
    } else {
        let style = p.ui(8.5);
        p.paragraph(Rect::new(left, foot + p.px(8.0), side.w - p.px(44.0), p.px(FOOT)), "Everything here can be changed later, in Options.", style, pal.muted);
    }
}

fn footer(setup: &Setup, p: &mut Paint, foot: Rect) {
    let pal = p.pal;
    p.c.fill(Rect::new(foot.x, foot.y, foot.w, 1), pal.subtle_border);
    let (h, y) = (p.px(32.0), foot.y + p.px(15.0));
    let last = setup.step == STEPS.len() - 1;
    // the last panel has one way out, which says so when something is left aside; the ROM folder's Next waits for a folder
    let settled = match setup.step { 2 => setup.roms.is_some(), 3 => matches!(setup.bios.search, Search::Copied(_)), _ => true };
    let next = if !last { "Next" } else if settled { "Finish" } else { "Skip and finish" };
    let w = wide(p, next).max(p.px(108.0));
    let right = foot.right() - p.px(PAD);
    let rect = Rect::new(right - w, y, w, h);
    if settled || last {
        button(p, rect, next, if settled { Look::Primary } else { Look::Plain });
    } else {
        p.button_face(rect, Look::Plain, State { disabled: true, ..State::default() });
        let style = p.ui(9.5);
        p.text_centred(rect, next, style, pal.disabled);
    }
    if setup.focus == Focus::Next {
        focus_ring(p, rect);
    }
    let style = p.ui(9.5);
    // nothing to skip where a choice is always made
    if !settled && !last {
        let w = wide(p, "Skip");
        button(p, Rect::new(rect.x - p.px(10.0) - w, y, w, h), "Skip", Look::Plain);
    }
    if setup.step > 0 {
        let left = foot.x + p.px(PAD);
        let (cx, cy) = ((left + p.px(3.0)) as f32, (y + h / 2) as f32);
        let r = 4.5 * p.s.0;
        p.c.line((cx + r / 2.0, cy - r), (cx - r / 2.0, cy), p.s.0 * 1.6, pal.muted);
        p.c.line((cx - r / 2.0, cy), (cx + r / 2.0, cy + r), p.s.0 * 1.6, pal.muted);
        p.text_left(Rect::new(left + p.px(14.0), y, p.px(120.0), h), "Back", style, pal.text);
    }
}

fn language(setup: &Setup, p: &mut Paint, body: Rect) {
    let pal = p.pal;
    let (gap, h) = (p.px(10.0), p.px(60.0));
    let w = (body.w - gap) / 2;
    for (at, (code, name)) in setup.languages.iter().enumerate() {
        let (column, row) = ((at / 4) as i32, (at % 4) as i32);
        let rect = Rect::new(body.x + column * (w + gap), body.y + row * (h + gap), w, h);
        let chosen = *code == setup.language;
        let radius = p.px(6.0);
        p.c.round_rect(rect, radius, if chosen { pal.selected } else { pal.panel });
        p.c.round_frame(rect, radius, if chosen { p.px(2.0) } else { 1 }, if chosen { pal.gold } else { pal.subtle_border });
        let style = if chosen { p.bold(13.0) } else { p.ui(13.0) };
        p.text_left(Rect::new(rect.x + p.px(18.0), rect.y, rect.w - p.px(120.0), rect.h), name, style, pal.text);
        let mut right = rect.right() - p.px(18.0);
        if chosen {
            chosen_mark(p, (right - p.px(7.0), rect.centre().1));
            right -= p.px(26.0);
        }
        if *code == setup.detected {
            let small = p.ui(8.0);
            let y = rect.y + (rect.h - p.text.line_height(small)) / 2;
            p.text_right(right, y, p.px(90.0), "This PC", small, pal.muted);
        }
        if setup.focus == Focus::Tile(at) {
            focus_ring(p, rect);
        }
    }
}

/// A theme as a small window of its own colours, its name at the foot.
fn theme_tile(p: &mut Paint, rect: Rect, name: &str, look: Palette, chosen: bool) {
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
    let style = p.ui(8.5);
    p.text_left(Rect::new(rect.x + px(9.0), rect.bottom() - px(23.0), rect.w - px(14.0), px(20.0)), name, style, look.text);
    let (edge, pal) = (if chosen { p.px(2.0) } else { 1 }, p.pal);
    p.c.round_frame(rect, radius, edge, if chosen { pal.gold } else { pal.border });
    if chosen {
        chosen_mark(p, (rect.right() - p.px(13.0), rect.y + p.px(13.0)));
    }
}

fn colours(setup: &Setup, p: &mut Paint, body: Rect) {
    let pal = p.pal;
    let (gap, h) = (p.px(9.0), p.px(76.0));
    let w = (body.w - 3 * gap) / 4;
    for (at, (name, label)) in setup.themes.iter().enumerate() {
        let rect = Rect::new(body.x + (at % 4) as i32 * (w + gap), body.y + (at / 4) as i32 * (h + gap), w, h);
        theme_tile(p, rect, label, Palette::named(name), *name == setup.theme);
        if setup.focus == Focus::Tile(at) {
            focus_ring(p, rect);
        }
    }
    // the player's own: as wide as two, its two colours shown beside their names
    let own = setup.theme == CUSTOM;
    let at = setup.themes.len() as i32;
    let rect = Rect::new(body.x + (at % 4) * (w + gap), body.y + (at / 4) * (h + gap), 2 * w + gap, h);
    let look = Palette::custom(setup.custom.0, setup.custom.1);
    let radius = p.px(6.0);
    p.c.round_rect(rect, radius, look.background);
    let r = 15.0 * p.s.0;
    let (cx, cy) = ((rect.x + p.px(33.0)) as f32, rect.centre().1 as f32);
    p.c.disc(cx + r * 1.15, cy, r, look.border);
    p.c.disc(cx + r * 1.15, cy, r - p.s.0, look.gold);
    p.c.disc(cx, cy, r, look.border);
    p.c.disc(cx, cy, r - p.s.0, setup.custom.0);
    let (style, small) = (p.bold(9.5), p.ui(8.5));
    let x = rect.x + p.px(80.0);
    let top = rect.y + (rect.h - p.text.line_height(style) - p.text.line_height(small)) / 2;
    p.text.draw(p.c, "My own colours", x, top, style, look.text);
    let below = top + p.text.line_height(style);
    p.text.draw(p.c, "A background and an accent", x, below, small, look.muted);
    p.c.round_frame(rect, radius, if own { p.px(2.0) } else { 1 }, if own { pal.gold } else { pal.border });
    if own {
        chosen_mark(p, (rect.right() - p.px(13.0), rect.y + p.px(13.0)));
        let y = rect.bottom() + p.px(14.0);
        let rows = [("Background", setup.custom.0), ("Accent", setup.custom.1)];
        // the two choosers as wide as each other, whatever the words before them
        let (style, between) = (p.ui(9.5), p.px(26.0));
        let words: i32 = rows.iter().map(|(label, _)| p.text.width(label, style)).sum();
        let choose = (body.w - between - words) / 2 - p.px(54.0) - p.text.width("#DDDDDD", style) - p.px(16.0);
        let mut x = body.x;
        for (label, colour) in rows {
            x = colour_row(p, Rect::new(x, y, body.w, p.px(30.0)), label, colour, choose) + between;
        }
    }
}

/// One of the two colours: its swatch, its value to type, and the system's own chooser, `choose` wide. Where it ends.
fn colour_row(p: &mut Paint, row: Rect, label: &str, colour: Rgb, choose: i32) -> i32 {
    let pal = p.pal;
    let style = p.ui(9.5);
    let mut x = row.x + p.text.width(label, style);
    p.text_left(row, label, style, pal.text);
    x += p.px(12.0);
    let swatch = Rect::new(x, row.y, p.px(30.0), row.h);
    p.c.round_rect(swatch, p.px(4.0), pal.border);
    p.c.round_rect(swatch.inset(1, 1), p.px(3.0), colour);
    x = swatch.right() + p.px(6.0);
    let value = hex(colour);
    let field = Rect::new(x, row.y, p.text.width("#DDDDDD", style) + p.px(16.0), row.h);
    p.c.round_rect(field, p.px(3.0), pal.border);
    p.c.round_rect(field.inset(1, 1), p.px(2.0), pal.field);
    p.text_left(field.inset(p.px(7.0), 0), &value, style, pal.text);
    let rest = Rect::new(field.right() + p.px(6.0), row.y, choose, row.h);
    button(p, rest, "Choose…", Look::Plain);
    rest.right()
}

/// A line with a tick: what is promised.
fn promise(p: &mut Paint, x: i32, y: i32, words: &str) {
    let (style, pal) = (p.ui(9.0), p.pal);
    let line = p.text.line_height(style);
    tick(p, (x + p.px(6.0), y + line / 2), 10.0, pal.success);
    p.text.draw(p.c, words, x + p.px(20.0), y, style, pal.muted);
}

fn roms(setup: &Setup, p: &mut Paint, body: Rect) {
    let pal = p.pal;
    let line = { let style = p.ui(9.0); p.text.line_height(style) };
    let foot = body.bottom() - line - p.px(16.0);
    promise(p, body.x, foot, "Your folder is only read: nothing in it is moved, renamed or converted.");
    let Some(folder) = &setup.roms else {
        // where a folder can be dropped, or chosen
        let area = Rect::new(body.x, body.y, body.w, foot - body.y - p.px(16.0));
        p.c.round_rect(area, p.px(8.0), pal.panel);
        p.c.dashed_frame(area.inset(p.px(5.0), p.px(5.0)), pal.border, p.px(6.0));
        let icon = p.px(44.0);
        let middle = area.centre();
        p.icon(Icon::RomFolder, pal.gold, icon, false, (middle.0, middle.1 - p.px(42.0)));
        let style = p.ui(10.5);
        p.text_centred(Rect::new(area.x, middle.1 - p.px(12.0), area.w, p.px(24.0)), "Drop your folder here, or", style, pal.text);
        let w = wide(p, "Choose a folder…");
        button(p, Rect::new(middle.0 - w / 2, middle.1 + p.px(22.0), w, p.px(32.0)), "Choose a folder…", Look::Convert);
        return;
    };
    // the folder chosen
    let h = p.px(34.0);
    let change = wide(p, "Change…");
    let field = Rect::new(body.x, body.y, body.w - change - p.px(8.0), h);
    p.c.round_rect(field, p.px(4.0), pal.border);
    p.c.round_rect(field.inset(1, 1), p.px(3.0), pal.field);
    let icon = p.px(18.0);
    p.icon(Icon::Folder, pal.gold, icon, false, (field.x + p.px(19.0), field.centre().1));
    let style = p.ui(10.0);
    let room = field.w - p.px(48.0);
    let shown = p.text.elide_folder(&folder.path, room, style);
    p.text_left(Rect::new(field.x + p.px(38.0), field.y, room, h), &shown, style, pal.text);
    button(p, Rect::new(field.right() + p.px(8.0), body.y, change, h), "Change…", Look::Plain);
    // what is in it
    let mut y = field.bottom() + p.px(16.0);
    let bold = p.bold(10.0);
    let found = format!("{} machines found", folder.machines.len());
    let width = p.text.draw(p.c, &found, body.x, y, bold, pal.text);
    let small = p.ui(9.0);
    p.text.draw(p.c, &format!("Sorted as {} does", folder.model), body.x + width + p.px(12.0), y + p.px(1.5), small, pal.muted);
    p.text_right(body.right() - p.px(10.0), y + p.px(1.5), p.px(140.0), "games", small, pal.muted);
    y += p.text.line_height(bold) + p.px(10.0);
    let (gap, chip) = (p.px(7.0), p.px(26.0));
    let columns = 3;
    let w = (body.w - (columns - 1) * gap) / columns;
    let rows = ((foot - p.px(if folder.add.is_some() { 48.0 } else { 14.0 }) - y + gap) / (chip + gap)).clamp(1, 4);
    let fits = (rows * columns) as usize;
    let more = folder.machines.len().saturating_sub(fits);
    let shown = if more > 0 { fits - 1 } else { folder.machines.len() };
    for at in 0..shown + usize::from(more > 0) {
        let rect = Rect::new(body.x + (at as i32 % columns) * (w + gap), y + (at as i32 / columns) * (chip + gap), w, chip);
        p.c.round_rect(rect, p.px(4.0), pal.panel);
        let inside = rect.inset(p.px(10.0), 0);
        let Some((name, count)) = folder.machines.get(at).filter(|_| at < shown) else {
            p.text_left(inside, &format!("and {} more", more + 1), small, pal.muted);
            continue;
        };
        p.text_left(Rect::new(inside.x, inside.y, inside.w - p.px(44.0), inside.h), name, small, pal.text);
        if let Some(count) = count {
            let top = rect.y + (rect.h - p.text.line_height(small)) / 2;
            p.text_right(inside.right(), top, p.px(60.0), &thousands(u64::from(*count)), small, pal.gold);
        }
    }
    if let Some(on) = folder.add {
        let top = foot - p.px(34.0);
        let square = Rect::new(body.x, top, p.px(17.0), p.px(17.0));
        p.c.round_rect(square, p.px(3.0), if on { pal.gold } else { pal.border });
        if on {
            tick(p, square.centre(), 10.0, pal.gold_text);
        } else {
            p.c.round_rect(square.inset(1, 1), p.px(2.0), pal.field);
        }
        let style = p.ui(9.5);
        p.text_left(Rect::new(square.right() + p.px(9.0), top - p.px(4.0), body.w, p.px(25.0)), "Also put these games in the list, ready to convert", style, pal.text);
    }
}

fn bios(setup: &Setup, p: &mut Paint, body: Rect) {
    let (pal, bios) = (p.pal, &setup.bios);
    // the folder, and what is done with it
    let card = Rect::new(body.x, body.y, body.w, p.px(58.0));
    p.c.round_rect(card, p.px(6.0), pal.panel);
    p.c.round_frame(card, p.px(6.0), 1, pal.subtle_border);
    let (h, middle) = (p.px(32.0), card.centre().1);
    let mut right = card.right() - p.px(13.0);
    let press = |p: &mut Paint, label: &str, look: Look, right: &mut i32| {
        let w = wide(p, label);
        button(p, Rect::new(*right - w, middle - h / 2, w, h), label, look);
        *right -= w + p.px(8.0);
    };
    let (top, below, ink) = match (&bios.search, &bios.folder) {
        (Search::Before, Some((path, why))) => {
            press(p, "Search it", Look::Convert, &mut right);
            press(p, "Other folder…", Look::Plain, &mut right);
            (path.clone(), why.clone(), pal.text)
        }
        (Search::Before, None) => {
            press(p, "Choose a folder…", Look::Convert, &mut right);
            ("A folder with your BIOS files".into(), "They are recognised by what is in them, not by name.".into(), pal.text)
        }
        (Search::Running(files, _), folder) => {
            press(p, "Stop", Look::Plain, &mut right);
            (format!("Searching… {} files looked at", thousands(*files)), folder.as_ref().map(|(path, _)| path.clone()).unwrap_or_default(), pal.text)
        }
        (Search::Done(0), _) => {
            press(p, "Other folder…", Look::Convert, &mut right);
            ("No BIOS known to Retro-Recomp there".into(), "Try another folder, or go on without.".into(), pal.text)
        }
        (Search::Done(found), _) => {
            press(p, "Copy them", Look::Primary, &mut right);
            press(p, "Other folder…", Look::Plain, &mut right);
            (format!("{found} files found"), "Retro-Recomp keeps copies; yours stay in place.".into(), pal.text)
        }
        (Search::Copied(count), _) => {
            press(p, "Other folder…", Look::Plain, &mut right);
            (format!("{count} files copied"), "Retro-Recomp has its own copies now.".into(), pal.success)
        }
    };
    let icon_at = (card.x + p.px(28.0), middle);
    match bios.search {
        Search::Running(_, phase) => p.spinner(icon_at, 11.0 * p.s.0, phase, pal.gold),
        Search::Copied(_) => {
            p.c.disc(icon_at.0 as f32, icon_at.1 as f32, 12.0 * p.s.0, pal.success);
            tick(p, icon_at, 12.0, pal.background);
        }
        _ => {
            let size = p.px(24.0);
            p.icon(if matches!(bios.search, Search::Done(_)) { Icon::Chip } else { Icon::Folder }, pal.gold, size, false, icon_at);
        }
    }
    let (style, small) = (p.bold(9.5), p.ui(8.5));
    let x = card.x + p.px(54.0);
    let room = right - x - p.px(4.0);
    let (first, second) = (p.text.elide_folder(&top, room, style), p.text.elide_folder(&below, room, small));
    let y = card.y + (card.h - p.text.line_height(style) - p.text.line_height(small)) / 2;
    p.text.draw(p.c, &first, x, y, style, ink);
    let y = y + p.text.line_height(style);
    p.text.draw(p.c, &second, x, y, small, pal.muted);
    // the machines, on one board that the search fills
    let mut y = card.bottom() + p.px(15.0);
    for (title, machines) in [("Need your own", &bios.needs), ("Need it for some games", &bios.some)] {
        let style = p.ui(8.5);
        p.text.draw(p.c, title, body.x, y, style, pal.muted);
        y += p.text.line_height(style) + p.px(5.0);
        let (gap, chip, columns) = (p.px(7.0), p.px(27.0), 4);
        let w = (body.w - (columns - 1) * gap) / columns;
        for (at, (name, held)) in machines.iter().enumerate() {
            let rect = Rect::new(body.x + (at as i32 % columns) * (w + gap), y + (at as i32 / columns) * (chip + gap), w, chip);
            let radius = p.px(4.0);
            match held {
                Held::Missing => p.c.round_frame(rect, radius, 1, pal.subtle_border),
                _ => p.c.round_rect(rect, radius, pal.panel),
            }
            let found = *held == Held::Found;
            let words = Rect::new(rect.x + p.px(9.0), rect.y, rect.w - p.px(if found { 30.0 } else { 14.0 }), rect.h);
            let style = p.ui(9.0);
            p.text_left(words, name, style, if *held == Held::Missing { pal.muted } else { pal.text });
            if found {
                tick(p, (rect.right() - p.px(13.0), rect.centre().1), 10.0, pal.success);
            }
        }
        y += (machines.len() as i32 + columns - 1) / columns * (chip + gap) + p.px(6.0);
    }
    let words = if matches!(bios.search, Search::Before | Search::Running(..)) { "You can also add them one by one later: Options › Machines." }
                else { "The others can wait: add them one by one in Options › Machines." };
    let style = p.ui(8.5);
    p.text.draw(p.c, words, body.x, y + p.px(1.0), style, pal.muted);
}
