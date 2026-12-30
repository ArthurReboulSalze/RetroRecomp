//! Help (gui_window.show_help): how Retro-Recomp works in five steps, each beside the toolbar buttons it names; the pad in this
//! window; the keys every game shares; how to play together; then the guides, a problem report and the FAQ. One page on the scene's colours that
//! scrolls when the window is shorter than it.

use crate::extras::{button, button_width, Hits, Scene, XAct};
use crate::gfx::{Image, Rect};
use crate::i18n::Strings;
use crate::icons::Icon;
use crate::modern::kit;
use crate::paint::{thumb, Paint};
use crate::text::Style;
use crate::theme::Rgb;
use winit::keyboard::{Key, NamedKey};

/// Each step and the buttons it names, as in the window: Add ROMs, Convert all (gold), the band's Play and Front-end, New
/// paths, Knowledge.
const STEPS: [&[(Icon, bool)]; 5] = [&[(Icon::AddRoms, false)], &[(Icon::TileRecomp, true)], &[(Icon::TilePlay, true), (Icon::TileFrontEnd, true)],
                                     &[(Icon::NewPaths, false)], &[(Icon::BookIn, false)]];
/// The keys every game shares (the host kit's own): caps as on the keyboard, never translated.
const KEYS: [(&str, &str); 8] = [("F1", "help_key_help"), ("F2", "help_key_menu"), ("Home", "help_key_pad"), ("F3", "help_key_filters"),
                                 ("F4", "help_key_fullscreen"), ("F8 F9", "help_key_states"), ("F12", "help_key_learning"),
                                 ("Ctrl+Alt+K", "help_key_keyboard")];
/// The pad in the converter's window, outside the front-end (wall_app.pad_event): caps as the pads print them.
const PAD: [(&str, &str); 6] = [("LB RB", "help_pad_parts"), ("Start", "front_end"), ("Y", "help_pad_visible"), ("L2 R2", "help_pad_page"),
                                ("A", "help_pad_play"), ("L3+R3", "help_pad_quit")];
const WAYS: [&str; 3] = ["help_mp_local", "help_mp_internet", "help_mp_vpn"];
const MODES: [(&str, &str); 3] = [("mp_sharing_per_player", "help_mp_link_note"), ("mp_sharing_everyone", "mp_sharing_everyone_help"),
                                  ("mp_sharing_turns", "help_mp_turns_note")];
const WIDTH: f32 = 680.0;
/// The logo's height, beside the title and the first words (84 until Arthur found it too big, 17 December 2026).
const LOGO: f32 = 56.0;

#[derive(Default)]
pub struct Help {
    pub scroll: i32,
    content_h: i32,
    view: Rect,
    bar: Rect,
    drag: Option<i32>,
    /// The logo at its drawn height.
    logo: Option<(i32, Image)>,
    pub hits: Hits,
}

/// Draws at `y` (already scrolled) and says the height a piece takes: the same code measures and paints.
struct Pen<'p, 'a, 'b> {
    p: &'p mut Paint<'a, 'b>,
    x: i32,
    y: i32,
    room: i32,
}

impl Pen<'_, '_, '_> {
    fn lines(&mut self, text: &str, x: i32, room: i32, style: Style, colour: Rgb) -> i32 {
        let line = self.p.text.line_height(style);
        let mut y = self.y;
        for shown in self.p.text.wrap(text, room, style) {
            self.p.text.draw(self.p.c, &shown, x, y, style, colour);
            y += line;
        }
        y - self.y
    }

    /// An entry of a section: its name in bold over its sentence, the theme's bar along both. The height it takes.
    fn entry(&mut self, name: &str, sentence: &str, x: i32, room: i32, scene: &Scene) -> i32 {
        let (bold, small) = (self.p.bold(9.0), self.p.ui(8.0));
        let top = self.y;
        let inset = self.p.px(12.0);
        self.y += self.lines(name, x + inset, room - inset, bold, scene.text);
        self.y += self.lines(sentence, x + inset, room - inset, small, scene.muted);
        let h = self.y - top;
        self.p.c.fill(Rect::new(x, top, self.p.px(3.0).max(1), h), scene.gold);
        self.y = top;
        h
    }

    /// A key cap: words in gold on the scene's background with the tile's edge.
    fn cap(&mut self, x: i32, y: i32, words: &str, scene: &Scene) -> (i32, i32) {
        let style = self.p.bold(8.0);
        let w = self.p.text.width(words, style) + self.p.px(12.0);
        let h = self.p.text.line_height(style) + self.p.px(2.0);
        let rect = Rect::new(x, y, w, h);
        let edge = if self.p.modern() { self.p.pal.border } else { scene.tile };
        self.p.block(rect, edge, scene.background, 5.0);
        self.p.text_centred(rect, words, style, scene.gold);
        (w, h)
    }
}

impl Help {
    #[cfg(test)]
    pub fn at_the_end() -> Help {
        Help { scroll: i32::MAX / 2, content_h: 100_000, ..Help::default() }
    }

    pub fn paint(&mut self, p: &mut Paint, size: (i32, i32), strings: &Strings, sending: bool, logo: Option<&Image>) {
        self.hits.clear();
        let side = p.px(LOGO);
        if let Some(logo) = logo.filter(|_| self.logo.as_ref().is_none_or(|(drawn, _)| *drawn != side)) {
            let width = (logo.width as f32 * side as f32 / logo.height as f32).round().max(1.0);
            self.logo = Some((side, crate::looks::logo(&crate::png::resize(logo, width as usize, side as usize), &p.pal)));
        }
        let scene = Scene::of(&p.pal);
        p.veil(size, 110);
        let width = p.px(WIDTH).min(size.0 - p.px(24.0));
        let most_h = size.1 - p.px(24.0);
        let height = if self.content_h > 0 { self.content_h.min(most_h) } else { most_h };
        let frame = Rect::new((size.0 - width) / 2, (size.1 - height) / 2, width, height);
        let under = p.c.corners_under(frame, p.card_radius());
        p.card(frame, scene.gold, scene.background);
        self.hits.card = frame;
        let bar_w = p.px(10.0);
        self.view = frame.inset(1, 1);
        let scrolls = self.content_h > self.view.h;
        self.scroll = self.scroll.clamp(0, (self.content_h - self.view.h).max(0));
        let pad = p.px(24.0);
        let room = self.view.w - 2 * pad - if scrolls { bar_w } else { 0 };
        let saved = p.c.clip;
        p.c.clip = saved.intersect(self.view);
        let top = self.view.y + p.px(12.0) - self.scroll;
        let mut pen = Pen { p, x: frame.x + pad, y: top, room };
        self.body(&mut pen, &scene, strings, sending);
        self.content_h = pen.y + p_px(&pen, 14.0) - top + p_px(&pen, 12.0);
        let p = pen.p;
        p.c.clip = saved;
        self.bar = Rect::new(self.view.right() - bar_w, self.view.y, bar_w, self.view.h);
        if scrolls {
            p.scrollbar(self.bar, self.scroll as f32, self.view.h as f32, self.content_h as f32, self.drag.is_some());
            p.close_card(frame, scene.gold, &under);
        }
        // what lies outside the view cannot be clicked
        let view = self.view;
        self.hits.retain_inside(view);
    }

    fn body(&mut self, pen: &mut Pen, scene: &Scene, strings: &Strings, sending: bool) {
        let t = |key: &str| strings.t(key);
        // the logo at the left, the title and the first words beside it (Arthur, 14 Dec 2026)
        pen.y += pen.p.px(4.0);
        let top = pen.y;
        let (aside, logo_h) = self.logo.as_ref().map_or((0, 0), |(height, logo)| (logo.width as i32 + pen.p.px(16.0), *height));
        let title = pen.p.bold(13.0);
        let (x, room) = (pen.x, pen.room);
        let style = pen.p.ui(10.0);
        // the logo and the words beside it centred on each other: the shorter of the two blocks takes the middle of the taller
        let block_h = pen.p.text.line_height(title) + pen.p.px(2.0)
            + pen.p.text.wrap(&t("help_intro"), room - aside, style).len() as i32 * pen.p.text.line_height(style);
        if let Some((_, logo)) = &self.logo {
            pen.p.c.image(logo, pen.x, top + ((block_h - logo_h) / 2).max(0));
        }
        pen.y = top + ((logo_h - block_h) / 2).max(0);
        pen.p.title(&t("help_title"), pen.x + aside, pen.y, title);
        pen.y += pen.p.text.line_height(title) + pen.p.px(2.0);
        pen.y += pen.lines(&t("help_intro"), x + aside, room - aside, style, scene.text);
        pen.y = pen.y.max(top + logo_h) + pen.p.px(12.0);
        for (index, buttons) in STEPS.iter().enumerate() {
            self.step(pen, scene, strings, index + 1, buttons);
            pen.y += pen.p.px(6.0);
        }
        pen.y += pen.p.px(6.0);
        self.caps(pen, scene, strings, ("help_pad", "help_pad_lead", "help_pad_note"), &PAD);
        pen.y += pen.p.px(10.0);
        self.caps(pen, scene, strings, ("help_keys", "help_keys_lead", "help_keys_note"), &KEYS);
        pen.y += pen.p.px(10.0);
        self.together(pen, scene, strings);
        pen.y += pen.p.px(10.0);
        self.saves(pen, scene, strings);
        pen.y += pen.p.px(14.0);
        // the foot: what never leaves the PC, then the buttons
        let button_h = pen.p.px(30.0);
        let small = pen.p.ui(8.0);
        let mut right = pen.x + pen.room;
        let mut list = vec![(t("close"), XAct::Close, false), (t("help_guides"), XAct::Open(crate::extras::HELP_URL), false)];
        if sending {
            list.push((t("report_title"), XAct::Report, false));
        }
        for (words, act, primary) in list {
            let w = button_width(pen.p, &words);
            right -= w;
            button(pen.p, &mut self.hits, Rect::new(right, pen.y, w, button_h), &words, act, primary, false);
            right -= pen.p.px(8.0);
        }
        let private = t("help_private");
        let room = right - pen.x - pen.p.px(8.0);
        let lines = pen.p.text.wrap(&private, room.max(pen.p.px(80.0)), small);
        let line_h = pen.p.text.line_height(small);
        let mut y = pen.y + (button_h - line_h * lines.len() as i32).max(0) / 2;
        for line in &lines {
            pen.p.text.draw(pen.p.c, line, pen.x, y, small, scene.muted);
            y += line_h;
        }
        pen.y = y.max(pen.y + button_h) + pen.p.px(10.0);
        // the FAQ: the site's page in the player's language, else docs/FAQ.md
        let link = pen.p.ui(9.0);
        let words = t("help_faq");
        let w = pen.p.text.width(&words, link);
        let h = pen.p.text.line_height(link);
        let colour = if self.hits.is(&XAct::Faq) { scene.gold_hover } else { scene.gold };
        pen.p.text.draw(pen.p.c, &words, pen.x, pen.y, link, colour);
        pen.p.c.fill(Rect::new(pen.x, pen.y + h - pen.p.px(2.0), w, pen.p.px(1.0).max(1)), colour);
        self.hits.push(Rect::new(pen.x, pen.y, w, h), XAct::Faq);
        pen.y += h;
    }

    /// A step: its number and buttons on the left, its title and text on the right.
    fn step(&mut self, pen: &mut Pen, scene: &Scene, strings: &Strings, number: usize, buttons: &[(Icon, bool)]) {
        let p = &mut *pen.p;
        let pad = p.px(10.0);
        let (head, body) = (p.bold(10.0), p.ui(9.0));
        let left = p.px(63.0);
        let text_x = pen.x + pad + left + p.px(8.0);
        let text_room = pen.room - 2 * pad - left - p.px(8.0);
        let title = p.text.wrap(&strings.t(&format!("help_step{number}")), text_room, head);
        let text = p.text.wrap(&strings.t(&format!("help_step{number}_text")), text_room, body);
        let text_h = title.len() as i32 * p.text.line_height(head) + text.len() as i32 * p.text.line_height(body) + p.px(2.0);
        let badge_h = p.px(4.0) + p.px(42.0) * buttons.len() as i32;
        let h = 2 * pad + text_h.max(badge_h);
        let card = Rect::new(pen.x, pen.y, pen.room, h);
        p.block(card, scene.edge, scene.card, kit::LIST);
        let number_style = p.bold(9.0);
        p.text.draw(p.c, &number.to_string(), card.x + pad + p.px(2.0), card.y + pad, number_style, scene.gold);
        let mut top = card.y + pad + p.px(2.0);
        for (icon, gold) in buttons {
            // one face for all, as wide as the band's tiles need (Arthur, 14 Dec 2026); the gold ones stand out by their edge
            let tile = matches!(icon, Icon::TilePlay | Icon::TileFrontEnd);
            let face = Rect::new(card.x + pad + p.px(14.0), top, p.px(48.0), p.px(36.0));
            let edge = if *gold { p.px(2.0) } else { p.px(1.0) }.max(1);
            if p.modern() {
                p.filled(face, kit::FIELD, scene.face);
                if *gold {
                    p.focus_ring(face, kit::FIELD);
                }
            } else {
                p.c.fill(face, if *gold { scene.gold } else { scene.rim });
                p.c.fill(face.inset(edge, edge), scene.face);
            }
            // a width: the cabinet is taller than wide, its height is what the face holds
            let size = p.px(if *icon == Icon::TileFrontEnd { 22.0 } else if tile { 38.0 } else if *gold { 32.0 } else { 26.0 });
            p.icon(*icon, if *gold { scene.gold } else { scene.text }, size, false, face.centre());
            top += p.px(42.0);
        }
        let mut y = card.y + pad + p.px(2.0);
        for line in &title {
            p.text.draw(p.c, line, text_x, y, head, scene.text);
            y += p.text.line_height(head);
        }
        for line in &text {
            p.text.draw(p.c, line, text_x, y, body, scene.muted);
            y += p.text.line_height(body);
        }
        pen.y += h;
    }

    /// A card of caps (the keys every game shares, the pad in this window): its title, a lead line, each cap over its word in as
    /// many rows as the width needs, then a note.
    fn caps(&mut self, pen: &mut Pen, scene: &Scene, strings: &Strings, words: (&str, &str, &str), caps: &[(&str, &str)]) {
        let (title, lead_key, note_key) = words;
        let pad = pen.p.px(12.0);
        let start = pen.y;
        let (head, word, small) = (pen.p.bold(9.0), pen.p.ui(8.0), pen.p.ui(8.0));
        // measure: the cells' widths, then rows that fit
        let cells: Vec<(i32, String)> = caps.iter().map(|(cap, key)| {
            let label = strings.t(key);
            let cap_w = pen.p.text.width(cap, pen.p.bold(8.0)) + pen.p.px(12.0);
            (cap_w.max(pen.p.text.width(&label, word)), label)
        }).collect();
        let room = pen.room - 2 * pad;
        let gap = pen.p.px(16.0);
        let mut rows: Vec<Vec<usize>> = vec![Vec::new()];
        let mut used = 0;
        for (index, (w, _)) in cells.iter().enumerate() {
            let last = rows.last_mut().unwrap();
            if !last.is_empty() && used + gap + w > room {
                rows.push(vec![index]);
                used = *w;
            } else {
                used += if last.is_empty() { *w } else { gap + w };
                last.push(index);
            }
        }
        let (lead_font, note) = (pen.p.ui(9.0), pen.p.text.wrap(&strings.t(note_key), room, small));
        let lead = pen.p.text.wrap(&strings.t(lead_key), room, lead_font);
        let lead_h = lead.len() as i32 * pen.p.text.line_height(lead_font) + pen.p.px(8.0);
        let cap_h = pen.p.text.line_height(pen.p.bold(8.0)) + pen.p.px(2.0);
        let row_h = cap_h + pen.p.px(3.0) + pen.p.text.line_height(word) + pen.p.px(6.0);
        let h = 2 * pad + pen.p.text.line_height(head) + pen.p.px(3.0) + lead_h + rows.len() as i32 * row_h + pen.p.px(2.0)
            + note.len() as i32 * pen.p.text.line_height(small);
        let card = Rect::new(pen.x, start, pen.room, h);
        let edge = if pen.p.modern() { pen.p.pal.subtle_border } else { scene.tile };
        pen.p.block(card, edge, scene.card, kit::LIST);
        let x0 = card.x + pad;
        let mut y = card.y + pad;
        pen.p.text.draw(pen.p.c, &strings.t(title), x0, y, head, scene.gold);
        y += pen.p.text.line_height(head) + pen.p.px(3.0);
        // what a new player needs first: F1 says everything, Home opens the menus
        pen.y = y;
        pen.lines(&lead.join("\n"), x0, room, lead_font, scene.text);
        y += lead_h;
        for row in &rows {
            let mut x = x0;
            for &index in row {
                let (w, label) = &cells[index];
                let cap = caps[index].0;
                let cap_w = pen.p.text.width(cap, pen.p.bold(8.0)) + pen.p.px(12.0);
                pen.cap(x + (w - cap_w) / 2, y, cap, scene);
                let label_w = pen.p.text.width(label, word);
                pen.p.text.draw(pen.p.c, label, x + (w - label_w) / 2, y + cap_h + pen.p.px(3.0), word, scene.text);
                x += w + gap;
            }
            y += row_h;
        }
        y += pen.p.px(2.0);
        for line in &note {
            pen.p.text.draw(pen.p.c, line, x0, y, small, scene.muted);
            y += pen.p.text.line_height(small);
        }
        pen.y = card.bottom();
    }

    /// Saving in every game, from its menus.
    fn saves(&mut self, pen: &mut Pen, scene: &Scene, strings: &Strings) {
        let pad = pen.p.px(12.0);
        let (head, body) = (pen.p.bold(9.0), pen.p.ui(9.0));
        let room = pen.room - 2 * pad;
        let text = strings.t("help_saves_text");
        let lines = pen.p.text.wrap(&text, room, body).len() as i32;
        let title_h = pen.p.text.line_height(head) + pen.p.px(3.0);
        let card = Rect::new(pen.x, pen.y, pen.room, 2 * pad + title_h + lines * pen.p.text.line_height(body));
        let edge = if pen.p.modern() { pen.p.pal.subtle_border } else { scene.tile };
        pen.p.block(card, edge, scene.card, kit::LIST);
        pen.p.text.draw(pen.p.c, &strings.t("help_saves"), card.x + pad, card.y + pad, head, scene.gold);
        pen.y = card.y + pad + title_h;
        pen.lines(&text, card.x + pad, room, body, scene.text);
        pen.y = card.bottom();
    }

    /// Playing together: the same game in the same version, the three ways to meet, the controller modes, the guide.
    fn together(&mut self, pen: &mut Pen, scene: &Scene, strings: &Strings) {
        let pad = pen.p.px(12.0);
        let start = pen.y;
        let x0 = pen.x + pad;
        let room = pen.room - 2 * pad;
        // drawn twice: once to measure (off the canvas), once in place on its card
        let measure = self.together_body(pen, scene, strings, x0, room, start + pad, false);
        let h = measure - start + pad;
        let card = Rect::new(pen.x, start, pen.room, h);
        let edge = if pen.p.modern() { pen.p.pal.subtle_border } else { scene.tile };
        pen.p.block(card, edge, scene.card, kit::LIST);
        self.together_body(pen, scene, strings, x0, room, start + pad, true);
        pen.y = card.bottom();
    }

    fn together_body(&mut self, pen: &mut Pen, scene: &Scene, strings: &Strings, x0: i32, room: i32, top: i32, draw: bool) -> i32 {
        let (head, body) = (pen.p.bold(9.0), pen.p.ui(9.0));
        let saved = pen.p.c.clip;
        if !draw {
            pen.p.c.clip = Rect::new(0, 0, 0, 0);
        }
        let mut y = top;
        pen.p.text.draw(pen.p.c, &strings.t("help_mp_title"), x0, y, head, scene.gold);
        y += pen.p.text.line_height(head) + pen.p.px(3.0);
        pen.y = y;
        y += pen.lines(&strings.t("help_mp_intro"), x0, room, body, scene.text) + pen.p.px(6.0);
        for key in WAYS {
            pen.y = y;
            y += pen.entry(&strings.t(key), &strings.t(&format!("{key}_text")), x0, room, scene) + pen.p.px(5.0);
        }
        y += pen.p.px(3.0);
        // the controller modes, entries as the ways above (Arthur, 18 December 2026: boxed names in an uneven grid before)
        pen.p.text.draw(pen.p.c, &strings.t("help_mp_controls"), x0, y, head, scene.gold);
        y += pen.p.text.line_height(head) + pen.p.px(3.0);
        for (mode, sentence) in MODES {
            pen.y = y;
            y += pen.entry(&strings.t(mode), &strings.t(sentence), x0, room, scene) + pen.p.px(5.0);
        }
        y += pen.p.px(3.0);
        let words = strings.t("help_mp_guide");
        let w = button_width(pen.p, &words);
        let h = pen.p.px(28.0);
        if draw {
            button(pen.p, &mut self.hits, Rect::new(x0, y, w, h), &words, XAct::Open(crate::extras::MULTIPLAYER_URL), false, false);
        }
        pen.p.c.clip = saved;
        y + h
    }

    pub fn moved(&mut self, x: i32, y: i32) -> bool {
        if let Some(grab) = self.drag {
            let (_, h) = thumb(self.bar, 0.0, self.view.h as f32, self.content_h as f32);
            let room = (self.bar.h - h).max(1) as f32;
            let share = ((y - grab - self.bar.y) as f32 / room).clamp(0.0, 1.0);
            self.scroll = (share * (self.content_h - self.view.h).max(0) as f32).round() as i32;
            return true;
        }
        self.hits.moved(x, y)
    }

    /// A press: a button's act, or the scrollbar's page or thumb.
    pub fn press(&mut self, x: i32, y: i32) -> Option<XAct> {
        if self.content_h > self.view.h && self.bar.contains(x, y) {
            let (top, h) = thumb(self.bar, self.scroll as f32, self.view.h as f32, self.content_h as f32);
            if y < top {
                self.scroll -= self.view.h;
            } else if y >= top + h {
                self.scroll += self.view.h;
            } else {
                self.drag = Some(y - top);
            }
            return None;
        }
        self.hits.at(x, y)
    }

    pub fn release(&mut self) {
        self.drag = None;
    }

    pub fn wheel(&mut self, lines: i32, step: i32) {
        self.scroll -= lines * step;
    }

    pub fn key(&mut self, key: &Key, step: i32) -> Option<XAct> {
        match key {
            Key::Named(NamedKey::Escape) => return Some(XAct::Close),
            Key::Named(NamedKey::ArrowDown) => self.scroll += step,
            Key::Named(NamedKey::ArrowUp) => self.scroll -= step,
            Key::Named(NamedKey::PageDown) => self.scroll += self.view.h * 4 / 5,
            Key::Named(NamedKey::PageUp) => self.scroll -= self.view.h * 4 / 5,
            Key::Named(NamedKey::Home) => self.scroll = 0,
            Key::Named(NamedKey::End) => self.scroll = self.content_h,
            _ => {}
        }
        None
    }
}

fn p_px(pen: &Pen, value: f32) -> i32 {
    pen.p.px(value)
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The Multiplayer section (Arthur, 18 December 2026: one controller mode had no words under it): every way to meet and every
    /// controller mode has its name and its sentence, in the eight languages.
    #[test]
    fn every_multiplayer_entry_has_its_sentence_in_every_language() {
        for language in ["en", "fr", "de", "es", "it", "ja", "ru", "zh"] {
            let strings = Strings::of_repository(language);
            let ways = WAYS.iter().map(|key| (key.to_string(), format!("{key}_text")));
            let modes = MODES.iter().map(|(name, sentence)| (name.to_string(), sentence.to_string()));
            for (name, sentence) in ways.chain(modes) {
                for key in [name, sentence] {
                    assert!(strings.has(&key) && !strings.t(&key).trim().is_empty(), "{language}: {key}");
                }
            }
        }
    }
}
