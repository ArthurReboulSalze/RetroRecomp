//! What only « Moderne » draws of the things over the window (overlay.rs): a menu's lines with their pictures and what stands at their right, and
//! the question whose answers explain themselves. The choices, the clicks and the keys are overlay.rs's, the same in both styles.

use super::*;

/// A menu's lines in « Moderne »: a line and a separator, the room around them, around a line's words, and what its picture takes.
const LINE: f32 = 36.0;
const LINE_LEAST: f32 = 22.0;
const PARTED: f32 = 13.0;
pub(super) const AROUND: f32 = 6.0;
pub(super) const INDENT: f32 = 10.0;
const SIGN: f32 = 29.0;
const NARROWEST: f32 = 236.0;
/// Between a menu and the window's edges.
const EDGE: f32 = 8.0;

impl Menu {
    fn layout_modern(&mut self, text: &mut Text, s: Scale, window: (i32, i32)) {
        let (style, bold, small) = (kit::plain(s, kit::BODY), kit::strong(s, kit::BODY), kit::plain(s, kit::SMALL));
        let (pad, edge) = (s.px(AROUND), s.px(EDGE));
        let sign = if self.items.iter().any(|item| item.picture().0.is_some()) { s.px(SIGN) } else { 0 };
        let mut width = s.px(NARROWEST);
        for (index, item) in self.items.iter().enumerate() {
            let Some((label, enabled)) = item_label(item) else { continue };
            let (right, news) = item.right();
            let end = if right.is_empty() { 0 } else { s.px(18.0) + text.width(right, small) + if news { s.px(13.0) } else { 0 } }
                + if matches!(item.bare(), Item::Cascade { .. }) { s.px(20.0) } else { 0 };
            let words = text.width(label, if self.accent == Some(index) && enabled { bold } else { style });
            width = width.max(2 * (pad + s.px(INDENT)) + sign + words + end + 2);
        }
        let width = width.min(window.0 - 2 * edge);
        // the lines are closer in a window too low for them all
        let parted = self.items.iter().filter(|item| matches!(item, Item::Separator)).count() as i32;
        let lines = (self.items.len() as i32 - parted).max(1);
        let room = window.1 - 2 * edge - 2 * pad - parted * s.px(PARTED);
        let line = s.px(LINE).min(room / lines).max(s.px(LINE_LEAST));
        let height = 2 * pad + lines * line + parted * s.px(PARTED);
        let x = self.at.0.min(window.0 - width - edge).max(edge);
        let y = if self.up || self.at.1 + height > window.1 - edge { self.at.1 - height } else { self.at.1 };
        let y = y.min(window.1 - edge - height).max(edge);
        self.frame = Rect::new(x, y, width, height);
        self.rects.clear();
        let mut top = y + pad;
        for item in &self.items {
            let h = if matches!(item, Item::Separator) { s.px(PARTED) } else { line };
            self.rects.push(Rect::new(x + pad, top, width - 2 * pad, h));
            top += h;
        }
    }

    pub(super) fn paint_modern(&mut self, p: &mut Paint, window: (i32, i32)) {
        self.layout_modern(p.text, p.s, window);
        let t = p.tones();
        p.boxed(self.frame, kit::CARD, t.line_strong, t.over);
        let (style, bold, small) = (kit::plain(p.s, kit::BODY), kit::strong(p.s, kit::BODY), kit::plain(p.s, kit::SMALL));
        let sign = if self.items.iter().any(|item| item.picture().0.is_some()) { p.px(SIGN) } else { 0 };
        for (index, item) in self.items.iter().enumerate() {
            let rect = self.rects[index];
            let Some((label, enabled)) = item_label(item) else {
                p.c.fill(Rect::new(rect.x + p.px(8.0), rect.y + rect.h / 2, rect.w - p.px(16.0), kit::hair(p.s)), t.line);
                continue;
            };
            if enabled && (self.hover == Some(index) || self.sub.as_ref().is_some_and(|(at, _)| *at == index)) {
                p.filled(rect, kit::LINE, t.control);
            }
            let middle = rect.y + rect.h / 2;
            let (picture, danger) = item.picture();
            let accent = self.accent == Some(index);
            let left = rect.x + p.px(INDENT);
            if let Some(picture) = picture {
                let ink = if !enabled { t.disabled } else if accent || picture == Thin::Check { t.accent } else { t.muted };
                p.thin(picture, ink, 18.0, (left + p.px(9.0), middle));
            }
            let mut end = rect.right() - p.px(INDENT);
            if let Item::Cascade { .. } = item.bare() {
                p.thin(Thin::Right, if enabled { t.muted } else { t.disabled }, 14.0, (end - p.px(7.0), middle));
                end -= p.px(20.0);
            }
            let (right, news) = item.right();
            if !right.is_empty() {
                let y = rect.y + (rect.h - p.text.line_height(small)) / 2;
                end -= p.text_right(end, y, rect.w / 2, right, small, t.muted);
                if news {
                    p.c.disc((end - p.px(9.0)) as f32, middle as f32, 3.5 * p.s.0, t.accent);
                    end -= p.px(13.0);
                }
                end -= p.px(18.0);
            }
            let ink = if !enabled { t.disabled } else if danger { t.error } else { t.text };
            p.text_left(Rect::new(left + sign, rect.y, end - left - sign, rect.h), label, if accent && enabled { bold } else { style }, ink);
        }
        if let Some((_, sub)) = &mut self.sub {
            sub.paint(p, window);
        }
    }
}

impl Dialog {
    /// « Moderne »: the answers that explain themselves, each a tile of its words; the others (« Close ») are buttons at the foot.
    pub(super) fn paint_tiles(&mut self, p: &mut Paint, window: (i32, i32), width: i32) {
        let t = p.tones();
        let (pad, side, above, apart) = (p.px(22.0), p.px(14.0), p.px(12.0), p.px(10.0));
        let inner = width - 2 * pad;
        let title_style = p.title_style(&self.title, inner);
        let (body, bold, note) = (p.body(), kit::strong(p.s, kit::BODY), kit::plain(p.s, 12.5));
        let (line, bold_line, note_line) = (p.text.line_height(body), p.text.line_height(bold), p.text.line_height(note) + p.px(1.0));
        let message = if self.message.is_empty() { Vec::new() } else { p.text.wrap(&self.message, inner, body) };
        let tiles: Vec<Option<(Vec<String>, Vec<String>, i32)>> = self.choices.iter().map(|choice| {
            (!choice.note.is_empty()).then(|| {
                let (label, words) = (p.text.wrap(&choice.label, inner - 2 * side, bold), p.text.wrap(&choice.note, inner - 2 * side, note));
                let h = 2 * above + label.len() as i32 * bold_line + p.px(3.0) + words.len() as i32 * note_line;
                (label, words, h)
            })
        }).collect();
        let button_h = p.px(34.0);
        let foot = if tiles.iter().any(Option::is_none) { apart + button_h } else { 0 };
        let height = 2 * pad + p.text.line_height(title_style) + p.px(14.0) + message.len() as i32 * line + if message.is_empty() { 0 } else { p.px(14.0) }
            + tiles.iter().flatten().map(|(_, _, h)| h + apart).sum::<i32>() - apart + foot;
        let height = height.min(window.1 - p.px(16.0));
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, t.line_strong, t.page);
        let (x, mut y) = (frame.x + pad, frame.y + pad);
        p.title(&self.title, x, y, title_style);
        y += p.text.line_height(title_style) + p.px(14.0);
        for text in &message {
            p.text.draw(p.c, text, x, y, body, t.text);
            y += line;
        }
        y += if message.is_empty() { 0 } else { p.px(14.0) };
        self.rects = vec![Rect::default(); self.choices.len()];
        for (index, tile) in tiles.iter().enumerate() {
            let Some((label, words, h)) = tile else { continue };
            let rect = Rect::new(x, y, inner, *h);
            self.rects[index] = rect;
            let lit = self.hover.unwrap_or(self.focus) == index;
            p.boxed(rect, 12.0, if lit { t.accent } else { t.line }, if lit { t.soft } else { t.page });
            let mut top = rect.y + above;
            for text in label {
                p.text.draw(p.c, text, rect.x + side, top, bold, t.text);
                top += bold_line;
            }
            top += p.px(3.0);
            for text in words {
                p.text.draw(p.c, text, rect.x + side, top, note, t.muted);
                top += note_line;
            }
            y += rect.h + apart;
        }
        let mut right = frame.right() - pad;
        for (index, choice) in self.choices.iter().enumerate().rev().filter(|(index, _)| tiles[*index].is_none()) {
            let w = (p.text.width(&choice.label, body) + p.px(28.0)).max(p.px(90.0));
            let rect = Rect::new(right - w, frame.bottom() - pad - button_h, w, button_h);
            let state = State { hover: self.hover == Some(index) || self.focus == index, keyed: self.hover != Some(index), ..State::default() };
            p.button(rect, &choice.label, if choice.primary { Look::Primary } else { Look::Plain }, state, body);
            self.rects[index] = rect;
            right -= w + p.px(8.0);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::gfx::Canvas;

    /// `draw` on a window of this size in « Moderne ».
    fn drawn(window: (i32, i32), scale: f32, draw: impl FnOnce(&mut Paint)) {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let (mut icons, mut pixels) = (crate::icons::Icons::default(), vec![0u32; (window.0 * window.1) as usize]);
        let mut canvas = Canvas::new(&mut pixels, window.0, window.1);
        canvas.modern = true;
        draw(&mut Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal: crate::theme::Palette::first(), s: Scale(scale) });
    }

    fn items(count: usize) -> Vec<Item> {
        let mut items: Vec<Item> = (0..count).map(|index| Item::With {
            icon: None, right: "right".into(), news: index == 0, hint: Some(format!("hint {index}")),
            item: Box::new(Item::Command { label: format!("Line {index}"), enabled: true, action: Action::SystemPicked(index) }),
        }).collect();
        items.insert(1, Item::Separator);
        items
    }

    #[test]
    fn a_menus_lines_answer_where_they_are_drawn_and_stay_in_the_window() {
        for (count, window, scale) in [(12, (1500, 950), 1.0), (22, (1060, 530), 1.0), (12, (2240, 1880), 2.0)] {
            let mut menu = Menu::new((40, window.1 - 60), items(count)).rising();
            drawn(window, scale, |p| menu.paint(p, window));
            assert!(menu.frame.y >= 0 && menu.frame.bottom() <= window.1, "{count} lines in {window:?}: {:?}", menu.frame);
            assert!(menu.rects.iter().all(|rect| rect.y >= menu.frame.y && rect.bottom() <= menu.frame.bottom()));
            for index in 0..count {
                let (x, y) = menu.rects[if index == 0 { 0 } else { index + 1 }].centre();
                assert!(matches!(menu.click(x, y), Outcome::Act(Action::SystemPicked(picked)) if picked == index));
                menu.hover(x, y);
                let (hint, place) = menu.tip().expect("its hint");
                assert_eq!((hint, place.0), (format!("hint {index}").as_str(), menu.frame.right()), "beside the menu, never over it");
            }
        }
        // its foot at the button's when it has the room
        let mut menu = Menu::new((40, 900), items(8)).rising();
        drawn((1500, 950), 1.0, |p| menu.paint(p, (1500, 950)));
        assert_eq!(menu.frame.bottom(), 900);
    }

    #[test]
    fn a_lists_rows_answer_where_they_are_drawn() {
        for anchor in [Rect::new(300, 100, 120, 34), Rect::new(300, 880, 120, 34)] {
            let open = Dropdown::new;       // (wheel_pick.rs counts the places of this file that open a list for the player: this is none)
            let mut list = open(anchor, (0..9).map(|index| format!("Entry {index}")).collect(), 2, Action::SystemPicked);
            list.footer = Some((crate::icons::Icon::Folder, "Folders".into()));
            drawn((1500, 950), 1.0, |p| list.paint(p, (1500, 950)));
            assert!(list.frame.intersect(anchor).is_empty() && list.frame.y >= 0 && list.frame.bottom() <= 950, "{:?} beside {anchor:?}", list.frame);
            for index in 0..9 {
                let y = list.frame.y + list.inset + index as i32 * list.row + list.row / 2;
                assert_eq!(list.at(anchor.x + 40, y), Some(index));
            }
            assert_eq!(list.at(anchor.x + 40, list.frame.bottom() - list.inset - 3), Some(9), "its last line");
            assert_eq!(list.at(anchor.x + 40, list.frame.y + 1), Some(0), "the room over the first row is the first row's");
        }
    }

    /// The answers that explain themselves are tiles, the others buttons: each one answers where it is, none over another.
    #[test]
    fn a_question_answers_on_its_tiles_and_its_buttons() {
        let choice = |index: usize, note: &str| Choice { label: format!("Choice {index}"), note: note.into(), primary: index == 0, action: Action::SystemPicked(index) };
        let mut dialog = Dialog::new("Question".into(), "Words.".into(), vec![choice(0, "What it does."), choice(1, "And this one."), choice(2, "")], Action::None);
        drawn((1500, 950), 1.0, |p| dialog.paint(p, (1500, 950)));
        for index in 0..3 {
            let (x, y) = dialog.rects[index].centre();
            assert!(dialog.frame.contains(x, y) && matches!(dialog.click(x, y), Outcome::Act(Action::SystemPicked(picked)) if picked == index));
        }
        assert!(dialog.rects[0].bottom() < dialog.rects[1].y && dialog.rects[1].bottom() < dialog.rects[2].y);
    }
}
