//! What opens over the window: a menu (with one level of submenu), the list of a field, a dialog, and the file picker. One
//! at a time; each draws itself, answers the mouse and the keys, and tells the window what was chosen (`Outcome`).

use crate::app::Action;
use crate::bars::Bar;
use crate::form::{Edit, Editing};
use crate::gfx::Rect;
use crate::modern::{kit, pictures::Thin};
use crate::paint::{body_style, small_style, Look, Paint, Scale, State};
use crate::text::{Style, Text};
use std::time::{Duration, Instant};
use winit::keyboard::{Key, NamedKey};

mod modern;

use modern::{AROUND, INDENT};

pub enum Outcome {
    Nothing,
    Redraw,
    Close,
    Act(Action),
    /// Do this and keep the overlay open (a card waiting for the converter's answer).
    Stay(Action),
    /// A field asks for the clipboard's text.
    Paste,
    /// The picker asks for a folder's entries.
    Navigate(String),
    /// The picker's choice: files, or one folder.
    Picked(Vec<String>),
}

// --- menus ------------------------------------------------------------------------------------------------------------

pub enum Item {
    Command { label: String, enabled: bool, action: Action },
    Radio { label: String, checked: bool, enabled: bool, action: Action },
    /// A tick, on or off; the menu stays open after a click on it.
    Check { label: String, checked: bool, enabled: bool, action: Action },
    Cascade { label: String, enabled: bool, items: Vec<Item> },
    Separator,
    /// One of the above with what « Moderne » draws around its words: its picture, what stands at the right of its line (a dot before it when
    /// it is news), and its hint. The other style shows the words alone.
    With { icon: Option<Thin>, right: String, news: bool, hint: Option<String>, item: Box<Item> },
}

impl Item {
    fn bare(&self) -> &Item {
        if let Item::With { item, .. } = self { item } else { self }
    }

    fn bare_mut(&mut self) -> &mut Item {
        if let Item::With { item, .. } = self { item } else { self }
    }

    /// « Moderne »: its picture (the mark of a choice made comes first), and whether what it does cannot be undone.
    fn picture(&self) -> (Option<Thin>, bool) {
        let (own, danger) = match self.bare() {
            Item::Radio { checked: true, .. } | Item::Check { checked: true, .. } => return (Some(Thin::Check), false),
            Item::Command { action, .. } => crate::modern::acts::picture(action),
            _ => (None, false),
        };
        (if let Item::With { icon: Some(icon), .. } = self { Some(*icon) } else { own }, danger)
    }

    fn right(&self) -> (&str, bool) {
        if let Item::With { right, news, .. } = self { (right, *news) } else { ("", false) }
    }
}

pub struct Menu {
    pub at: (i32, i32),
    pub items: Vec<Item>,
    /// An entry shown in gold and bold: what the menu is mostly for (Knowledge › Sync).
    pub accent: Option<usize>,
    up: bool,
    hover: Option<usize>,
    sub: Option<(usize, Box<Menu>)>,
    rects: Vec<Rect>,
    frame: Rect,
}

fn item_label(item: &Item) -> Option<(&str, bool)> {
    match item.bare() {
        Item::Command { label, enabled, .. } | Item::Radio { label, enabled, .. } | Item::Check { label, enabled, .. } | Item::Cascade { label, enabled, .. } => Some((label, *enabled)),
        Item::Separator | Item::With { .. } => None,
    }
}

impl Menu {
    pub fn new(at: (i32, i32), items: Vec<Item>) -> Menu {
        Menu { at, items, accent: None, up: false, hover: None, sub: None, rects: Vec::new(), frame: Rect::default() }
    }

    fn layout(&mut self, text: &mut Text, s: Scale, window: (i32, i32)) {
        let (style, bold) = (Style::ui(s.pt(9.0)), Style::bold(s.pt(9.0)));
        let (row, separator, pad) = (s.px(26.0), s.px(9.0), s.px(12.0));
        let mark = s.px(18.0);
        // each label measured in the face it is drawn in: the accent entry is bold, so wider
        let accent = self.accent;
        let width = self.items.iter().enumerate()
            .filter_map(|(index, item)| item_label(item).map(|(label, enabled)| (index, label, enabled)))
            .map(|(index, label, enabled)| text.width(label, if accent == Some(index) && enabled { bold } else { style }))
            .max().unwrap_or(0)
            + 2 * pad + 2 * mark + 4;
        let width = width.min(window.0 - s.px(8.0));
        let height: i32 = self.items.iter().map(|item| if matches!(item, Item::Separator) { separator } else { row }).sum::<i32>() + s.px(8.0);
        let x = self.at.0.min(window.0 - width - 2).max(2);
        let y = if self.at.1 + height > window.1 - 2 { (self.at.1 - height).max(2) } else { self.at.1 };
        self.frame = Rect::new(x, y, width, height);
        self.rects.clear();
        let mut top = y + s.px(4.0);
        for item in &self.items {
            let h = if matches!(item, Item::Separator) { separator } else { row };
            self.rects.push(Rect::new(x + 1, top, width - 2, h));
            top += h;
        }
    }

    /// Its foot at `at`, not its head (the menus of « Moderne »'s side bar).
    pub fn rising(self) -> Menu {
        Menu { up: true, ..self }
    }

    pub fn paint(&mut self, p: &mut Paint, window: (i32, i32)) {
        if p.modern() {
            return self.paint_modern(p, window);
        }
        self.layout(p.text, p.s, window);
        let pal = p.pal;
        p.c.fill(self.frame, pal.border);
        p.c.fill(self.frame.inset(1, 1), pal.button);
        let style = p.ui(9.0);
        let (pad, mark) = (p.px(12.0), p.px(18.0));
        for (index, item) in self.items.iter().enumerate() {
            let rect = self.rects[index];
            let Some((label, enabled)) = item_label(item) else {
                let y = rect.y + rect.h / 2;
                p.c.fill(Rect::new(rect.x + pad / 2, y, rect.w - pad, 1), pal.subtle_border);
                continue;
            };
            let lit = enabled && (self.hover == Some(index) || self.sub.as_ref().is_some_and(|(at, _)| *at == index));
            if lit {
                p.c.fill(rect, pal.selected);
            }
            let accent = self.accent == Some(index) && enabled;
            let ink = if !enabled { pal.disabled } else if lit { pal.gold_hover } else if accent { pal.gold } else { pal.text };
            let text_rect = Rect::new(rect.x + pad + mark, rect.y, rect.w - 2 * pad - 2 * mark, rect.h);
            p.text_left(text_rect, label, if accent { p.bold(9.0) } else { style }, ink);
            if let Item::Radio { checked: true, .. } = item.bare() {
                p.c.disc((rect.x + pad + mark / 2) as f32, (rect.y + rect.h / 2) as f32, p.s.0 * 3.5, ink);
            }
            if let Item::Check { checked: true, .. } = item.bare() {
                let (cx, cy, r) = ((rect.x + pad + mark / 2 - p.px(2.0)) as f32, (rect.y + rect.h / 2) as f32, p.s.0 * 5.0);
                let ink = if enabled { pal.gold } else { ink };
                p.c.line((cx - r * 0.8, cy), (cx - r * 0.2, cy + r * 0.6), p.s.0 * 1.6, ink);
                p.c.line((cx - r * 0.2, cy + r * 0.6), (cx + r * 0.9, cy - r * 0.6), p.s.0 * 1.6, ink);
            }
            if let Item::Cascade { .. } = item.bare() {
                p.chevron((rect.right() - pad - mark / 2, rect.y + rect.h / 2), p.s.0 * 8.0, ink);
            }
        }
        if let Some((_, sub)) = &mut self.sub {
            sub.paint(p, window);
        }
    }

    /// A cascade shown open, for the offscreen pictures (preview.rs).
    #[cfg(test)]
    pub fn open(&mut self, index: usize) {
        self.open_sub(index);
    }

    fn open_sub(&mut self, index: usize) {
        if self.sub.as_ref().is_some_and(|(at, _)| *at == index) {
            return;
        }
        let rect = self.rects[index];
        if let Item::Cascade { items, enabled: true, .. } = self.items[index].bare_mut() {
            let items = std::mem::take(items);
            self.close_sub();
            self.sub = Some((index, Box::new(Menu::new((rect.right() - 2, rect.y - 4), items))));
        } else {
            self.close_sub();
        }
    }

    fn close_sub(&mut self) {
        if let Some((index, sub)) = self.sub.take() {
            if let Item::Cascade { items, .. } = self.items[index].bare_mut() {
                *items = sub.items;
            }
        }
    }

    /// The hint of the line under the pointer, if it has one, and the pointer's place that puts it beside the menu (view::paint_tooltip):
    /// never over the lines to choose from.
    pub fn tip(&self) -> Option<(&str, (i32, i32))> {
        let hover = self.hover.filter(|_| self.sub.is_none())?;
        let Item::With { hint: Some(hint), .. } = self.items.get(hover)? else { return None };
        Some((hint, (self.frame.right(), self.rects.get(hover)?.y - 12)))
    }

    pub fn contains(&self, x: i32, y: i32) -> bool {
        self.frame.contains(x, y) || self.sub.as_ref().is_some_and(|(_, sub)| sub.contains(x, y))
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        if let Some((_, sub)) = &mut self.sub {
            if sub.contains(x, y) {
                return sub.hover(x, y);
            }
        }
        let found = self.rects.iter().position(|rect| rect.contains(x, y)).filter(|&index| !matches!(self.items[index], Item::Separator));
        let changed = found != self.hover;
        self.hover = found;
        if let Some(index) = found {
            if matches!(self.items[index].bare(), Item::Cascade { .. }) {
                self.open_sub(index);
            } else if self.sub.is_some() {
                self.close_sub();
            }
            return true;
        }
        changed
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        if let Some((_, sub)) = &mut self.sub {
            if sub.contains(x, y) {
                return sub.click(x, y);
            }
        }
        if !self.frame.contains(x, y) {
            return Outcome::Close;
        }
        match self.rects.iter().position(|rect| rect.contains(x, y)).map(|index| (index, self.items[index].bare())) {
            Some((_, Item::Command { enabled: true, action, .. })) | Some((_, Item::Radio { enabled: true, action, .. })) => Outcome::Act(action.clone()),
            Some((_, Item::Check { enabled: true, action, .. })) => Outcome::Stay(action.clone()),
            Some((index, Item::Cascade { .. })) => {
                self.open_sub(index);
                Outcome::Redraw
            }
            _ => Outcome::Nothing,
        }
    }
}

// --- the list of a field ----------------------------------------------------------------------------------------------

pub struct Dropdown {
    pub anchor: Rect,
    pub items: Vec<String>,
    pub selected: usize,
    pub pick: fn(usize) -> Action,
    /// One more entry under the list, always in view (its index follows the last item's).
    pub footer: Option<(crate::icons::Icon, String)>,
    /// Headings drawn above some items (the families of the machines' lists): (the item it stands over, its words). They take a row
    /// each and cannot be picked; the items keep their indices.
    pub groups: Vec<(usize, String)>,
    /// Sub-headings under them (the machines' makers: Arthur, 16 December 2026), drawn after the group's heading over the same item,
    /// indented and quieter. A row each too, never picked.
    pub makers: Vec<(usize, String)>,
    /// A word on some items (a machine's: the Neo Geo's MVS or AES), shown as a tooltip while the pointer is on the item.
    pub tips: Vec<(usize, String)>,
    hover: Option<usize>,
    pub(crate) first: usize,
    frame: Rect,
    row: i32,
    /// Between its frame and its rows.
    inset: i32,
    shown: usize,
    /// Its scrollbar as drawn (none: every row shows), and whether the pointer is on it.
    track: Rect,
    over_bar: bool,
}

const DROPDOWN_ROWS: usize = 14;
/// How much further in the machines are drawn under their maker's sub-heading.
const MAKER_INDENT: f32 = 12.0;

impl Dropdown {
    pub fn new(anchor: Rect, items: Vec<String>, selected: usize, pick: fn(usize) -> Action) -> Dropdown {
        // the first row shown is set at the first layout, once the headings are known (`usize::MAX` until then)
        Dropdown { anchor, items, selected, pick, footer: None, groups: Vec::new(), makers: Vec::new(), tips: Vec::new(), hover: Some(selected), first: usize::MAX, frame: Rect::default(), row: 0, inset: 1,
                   shown: 0, track: Rect::default(), over_bar: false }
    }

    /// The list's rows: a heading (its words, and whether it is a maker's sub-heading) or an item (its index). `first` and `shown`
    /// count these rows.
    fn rows(&self) -> Vec<Result<usize, (&str, bool)>> {
        let mut rows = Vec::with_capacity(self.items.len() + self.groups.len() + self.makers.len());
        for index in 0..self.items.len() {
            rows.extend(self.groups.iter().filter(|(at, _)| *at == index).map(|(_, words)| Err((words.as_str(), false))));
            rows.extend(self.makers.iter().filter(|(at, _)| *at == index).map(|(_, words)| Err((words.as_str(), true))));
            rows.push(Ok(index));
        }
        rows
    }

    /// The tooltip of the item under the pointer, if it has one.
    pub fn tip(&self) -> Option<&str> {
        let hover = self.hover?;
        self.tips.iter().find(|(at, _)| *at == hover).map(|(_, words)| words.as_str())
    }

    /// The headings over item `index`: its group's and its maker's.
    fn headings_over(&self, index: usize) -> usize {
        self.groups.iter().chain(&self.makers).filter(|(at, _)| *at == index).count()
    }

    /// The row an item is drawn on.
    fn row_of(&self, index: usize) -> usize {
        index + self.groups.iter().chain(&self.makers).filter(|(at, _)| *at <= index && *at < self.items.len()).count()
    }

    fn layout(&mut self, text: &mut Text, s: Scale, window: (i32, i32), modern: bool) {
        let style = body_style(s, modern);
        self.row = s.px(if modern { 32.0 } else { 24.0 });
        self.inset = if modern { s.px(AROUND) } else { 1 };
        let heading = small_style(s, modern);
        // between the field and its list
        let apart = if modern { s.px(AROUND) } else { 1 };
        let widest = self.items.iter().map(|item| text.width(item, style)).max().unwrap_or(0);
        let widest = self.groups.iter().map(|(_, words)| text.width(words, heading)).fold(widest, i32::max);
        let widest = self.makers.iter().map(|(_, words)| text.width(words, heading) + s.px(10.0)).fold(widest, i32::max);
        let width = widest + if modern { 2 * (self.inset + s.px(INDENT)) + s.px(12.0) } else { s.px(28.0) } + if self.makers.is_empty() { 0 } else { s.px(MAKER_INDENT) };
        let foot_w = self.footer.as_ref().map_or(0, |(_, words)| text.width(words, style) + s.px(44.0));
        let foot = if self.footer.is_some() { self.row + s.px(7.0) } else { 0 };
        let width = width.max(foot_w).max(self.anchor.w).min(window.0 - 4);
        let below = window.1 - self.anchor.bottom() - 4 - foot - if modern { apart + 2 * self.inset } else { 0 };
        let above = self.anchor.y - 4 - foot - if modern { apart + 2 * self.inset } else { 0 };
        let total = self.rows().len();
        if self.first == usize::MAX {
            self.first = self.row_of(self.selected).saturating_sub(DROPDOWN_ROWS / 2);
        }
        let wanted = total.min(DROPDOWN_ROWS);
        let fit_below = (below / self.row).max(0) as usize;
        let fit_above = (above / self.row).max(0) as usize;
        let (shown, down) = if fit_below >= wanted || fit_below >= fit_above { (wanted.min(fit_below).max(1), true) } else { (wanted.min(fit_above).max(1), false) };
        self.shown = shown;
        self.first = self.first.min(total.saturating_sub(shown));
        let height = shown as i32 * self.row + 2 * self.inset + foot;
        let x = self.anchor.x.min(window.0 - width - 2).max(2);
        let y = if down { self.anchor.bottom() + apart } else { self.anchor.y - height - apart };
        self.frame = Rect::new(x, y, width, height);
    }

    pub fn paint(&mut self, p: &mut Paint, window: (i32, i32)) {
        let modern = p.modern();
        self.layout(p.text, p.s, window, modern);
        let (pal, t, inset) = (p.pal, p.tones(), self.inset);
        if modern {
            p.boxed(self.frame, kit::CARD, t.line_strong, t.over);
        } else {
            p.c.fill(self.frame, pal.gold);
            p.c.fill(self.frame.inset(1, 1), pal.field);
        }
        let style = p.body();
        let scrolls = self.rows().len() > self.shown;
        let bar = if scrolls { p.px(10.0) } else { 0 };
        self.track = if scrolls { Rect::new(self.frame.right() - inset - bar, self.frame.y + inset, bar, self.shown as i32 * self.row) } else { Rect::default() };
        let rows = self.rows();
        for slot in 0..self.shown {
            let Some(row) = rows.get(self.first + slot) else { break };
            let rect = Rect::new(self.frame.x + inset, self.frame.y + inset + slot as i32 * self.row, self.frame.w - 2 * inset - bar, self.row);
            let index = match row {
                Ok(index) => *index,
                Err((words, maker)) => {
                    let small = p.small();
                    let (indent, ink) = if modern {
                        (p.px(if *maker { INDENT + 6.0 } else { INDENT }), if *maker { t.muted } else { t.accent })
                    } else if *maker { (p.px(10.0), pal.muted) } else { (p.px(6.0), pal.gold) };
                    p.text_left(Rect::new(rect.x + indent, rect.y, rect.w - indent - p.px(4.0), rect.h), words, small, ink);
                    continue;
                }
            };
            let item = &self.items[index];
            let lit = self.hover == Some(index);
            if modern && (lit || index == self.selected) {
                p.filled(rect, kit::LINE, if index == self.selected { t.soft } else { t.control });
            } else if lit || index == self.selected {
                p.c.fill(rect, pal.selected);
            }
            let ink = if lit && !modern { pal.gold_hover } else { pal.text };
            // under the makers' sub-headings, the machines one step further in: family, maker, machine
            let indent = p.px(if modern { INDENT } else { 8.0 }) + if self.makers.is_empty() { 0 } else { p.px(MAKER_INDENT) };
            p.text_left(Rect::new(rect.x + indent, rect.y, rect.w - indent - p.px(4.0), rect.h), item, style, ink);
        }
        if scrolls {
            p.scrollbar(self.track, self.first as f32, self.shown as f32, rows.len() as f32, self.over_bar);
        }
        if let Some((icon, words)) = &self.footer {
            let rect = Rect::new(self.frame.x + inset, self.frame.bottom() - inset - self.row, self.frame.w - 2 * inset, self.row);
            let line = p.px(4.0);
            p.c.fill(Rect::new(rect.x + p.px(6.0), rect.y - line, rect.w - p.px(12.0), 1), pal.subtle_border);
            let lit = self.hover == Some(self.items.len());
            if lit && modern {
                p.filled(rect, kit::LINE, t.control);
            } else if lit {
                p.c.fill(rect, pal.selected);
            }
            let size = p.px(16.0);
            p.icon(*icon, pal.gold, size, false, (rect.x + p.px(16.0), rect.y + rect.h / 2));
            let words_rect = Rect::new(rect.x + p.px(30.0), rect.y, rect.w - p.px(32.0), rect.h);
            p.text_left(words_rect, words, style, if modern { t.text } else if lit { pal.gold_hover } else { pal.gold });
        }
    }

    /// Its scrollbar (bars.rs), None when every row shows.
    pub fn bar(&self) -> Option<Bar> {
        Bar::new(self.track, self.first, self.shown, self.rows().len())
    }

    fn at(&self, x: i32, y: i32) -> Option<usize> {
        if !self.frame.contains(x, y) || self.track.contains(x, y) {
            return None;
        }
        if self.footer.is_some() && y >= self.frame.y + self.inset + self.shown as i32 * self.row {
            return (y >= self.frame.bottom() - self.inset - self.row).then_some(self.items.len());
        }
        let slot = ((y - self.frame.y - self.inset).max(0) / self.row.max(1)) as usize;
        if slot >= self.shown {
            return None;
        }
        self.rows().get(self.first + slot).and_then(|row| row.ok())
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.at(x, y);
        let over_bar = self.track.contains(x, y);
        let changed = found.is_some() && found != self.hover || over_bar != self.over_bar;
        self.over_bar = over_bar;
        if found.is_some() {
            self.hover = found;
        }
        changed
    }

    pub fn wheel(&mut self, lines: i32) {
        let last = self.rows().len().saturating_sub(self.shown);
        self.first = (self.first as i32 - lines).clamp(0, last as i32) as usize;
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        match self.at(x, y) {
            Some(index) => Outcome::Act((self.pick)(index)),
            None if self.frame.contains(x, y) => Outcome::Nothing,
            None => Outcome::Close,
        }
    }

    pub fn key(&mut self, key: &Key) -> Outcome {
        let last = (self.items.len() + self.footer.is_some() as usize).saturating_sub(1);
        let current = self.hover.unwrap_or(self.selected);
        let next = match key {
            Key::Named(NamedKey::ArrowDown) => (current + 1).min(last),
            Key::Named(NamedKey::ArrowUp) => current.saturating_sub(1),
            Key::Named(NamedKey::Home) => 0,
            Key::Named(NamedKey::End) => last,
            Key::Named(NamedKey::Enter) | Key::Named(NamedKey::Space) => return Outcome::Act((self.pick)(current)),
            _ => return Outcome::Nothing,
        };
        self.hover = Some(next);
        if next < self.items.len() {
            // the heading over the first item of a group comes into view with it
            let row = self.row_of(next);
            let top = row - self.headings_over(next);
            if top < self.first {
                self.first = top;
            } else if row >= self.first + self.shown.max(1) {
                self.first = (row + 1).saturating_sub(self.shown.max(1));
            }
        }
        Outcome::Redraw
    }
}

// --- dialogs ----------------------------------------------------------------------------------------------------------

pub struct Choice {
    pub label: String,
    pub note: String,
    pub primary: bool,
    pub action: Action,
}

pub struct Dialog {
    pub title: String,
    pub message: String,
    pub choices: Vec<Choice>,
    /// What Escape and closing the dialog do.
    pub escape: Action,
    /// Two columns of buttons under the text (the update's choices, Arthur, 17 December 2026): the left one's choices stacked, one
    /// width, from the card's left margin; the right one's at its right margin, one width, the first on the top row and the last
    /// on the bottom one. None: the buttons in one row, right-aligned.
    pub columns: Option<(Vec<usize>, Vec<usize>)>,
    /// A picture at the left and small print (firmware_card.rs); None: the words alone.
    pub plate: Option<Box<crate::firmware_card::Plate>>,
    pub(crate) hover: Option<usize>,
    pub(crate) focus: usize,
    pub(crate) rects: Vec<Rect>,
    pub(crate) frame: Rect,
    /// When it was first drawn (`Overlay::takes`).
    pub(crate) since: Option<Instant>,
}

impl Dialog {
    pub fn new(title: String, message: String, choices: Vec<Choice>, escape: Action) -> Dialog {
        let focus = choices.iter().position(|choice| choice.primary).unwrap_or(0);
        Dialog { title, message, choices, escape, columns: None, plate: None, hover: None, focus, rects: Vec::new(), frame: Rect::default(), since: None }
    }

    pub fn with_columns(mut self, left: Vec<usize>, right: Vec<usize>) -> Dialog {
        self.columns = Some((left, right));
        self
    }

    #[cfg(test)]
    pub fn drawn(&self) -> (Rect, &[Rect]) {
        (self.frame, &self.rects)
    }

    /// A message with one OK button.
    /// A message the player reads, or None when it has no words: a box with a title and an OK and nothing to read is worse
    /// than none (a failure that carried no text showed one, 9 December 2026).
    pub fn notice(title: String, message: String, ok: String) -> Option<Dialog> {
        (!message.trim().is_empty()).then(|| Dialog::message(title, message, ok))
    }

    pub fn message(title: String, message: String, ok: String) -> Dialog {
        Dialog::new(title, message, vec![Choice { label: ok, note: String::new(), primary: true, action: Action::None }], Action::None)
    }

    pub fn paint(&mut self, p: &mut Paint, window: (i32, i32)) {
        if let Some(mut plate) = self.plate.take() {
            plate.paint(self, p, window);
            self.plate = Some(plate);
            return;
        }
        let (pal, modern) = (p.pal, p.modern());
        p.veil(window, 110);
        let pad = p.px(22.0);
        let (body, note) = (p.body(), p.body());
        let (gap, column_gap) = (p.px(8.0), p.px(24.0));
        // the columns' widths: the longest words of each, as wide as the language needs
        let column_w = |p: &mut Paint, indices: &[usize]| indices.iter()
            .map(|i| p.text.width(&self.choices[*i].label, body) + p.px(32.0)).max().unwrap_or(0).max(p.px(110.0));
        let columns = self.columns.clone().map(|(left, right)| {
            let (lw, rw) = (column_w(p, &left), column_w(p, &right));
            (left, right, lw, rw)
        });
        let width = match &columns {
            Some((_, _, lw, rw)) => (lw + column_gap + rw + 2 * pad).max(p.px(400.0)),
            None => p.px(if modern { 480.0 } else { 460.0 }),
        }.min(window.0 - p.px(24.0));
        let inner = width - 2 * pad;
        let title_style = p.title_style(&self.title, inner);
        let stacked = self.choices.iter().any(|choice| !choice.note.is_empty());
        if stacked && modern {
            return self.paint_tiles(p, window, width);
        }
        let line = p.text.line_height(body);
        let message_lines = if self.message.is_empty() { Vec::new() } else { p.text.wrap(&self.message, inner, body) };
        let button_h = p.px(if modern { 34.0 } else { 32.0 });
        let mut height = pad + p.text.line_height(title_style) + pad / 2 + message_lines.len() as i32 * line;
        let notes: Vec<Vec<String>> = self.choices.iter().map(|choice| p.text.wrap(&choice.note, inner, note)).collect();
        if stacked {
            for lines in &notes {
                height += p.px(14.0) + button_h + if lines.iter().any(|l| !l.is_empty()) { p.px(4.0) + lines.len() as i32 * line } else { 0 };
            }
        } else if let Some((left, right, _, _)) = &columns {
            let rows = left.len().max(right.len()).max(1) as i32;
            height += p.px(18.0) + rows * button_h + (rows - 1) * gap;
        } else {
            height += p.px(18.0) + button_h;
        }
        height += pad;
        let height = height.min(window.1 - p.px(16.0));
        let frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        self.frame = frame;
        p.card(frame, pal.gold, pal.panel);
        let mut y = frame.y + pad;
        p.title(&self.title, frame.x + pad, y, title_style);
        y += p.text.line_height(title_style) + pad / 2;
        for text in &message_lines {
            p.text.draw(p.c, text, frame.x + pad, y, body, pal.text);
            y += line;
        }
        self.rects.clear();
        if stacked {
            for (index, choice) in self.choices.iter().enumerate() {
                y += p.px(14.0);
                let rect = Rect::new(frame.x + pad, y, inner, button_h);
                self.rects.push(rect);
                let state = State { hover: self.hover == Some(index) || self.focus == index, keyed: self.hover != Some(index), ..State::default() };
                p.button(rect, &choice.label, if choice.primary { Look::Primary } else { Look::Plain }, state, body);
                y += button_h;
                if notes[index].iter().any(|l| !l.is_empty()) {
                    y += p.px(4.0);
                    for text in &notes[index] {
                        p.text.draw(p.c, text, frame.x + pad, y, note, pal.muted);
                        y += line;
                    }
                }
            }
        } else if let Some((left, right, lw, rw)) = columns {
            y += p.px(18.0);
            let rows = left.len().max(right.len()).max(1);
            // never wider than the card: the right column keeps its width, the left one takes what is left
            let rw = rw.min(inner / 2);
            let lw = lw.min(inner - column_gap - rw);
            let mut rects = vec![Rect::default(); self.choices.len()];
            for (row, index) in left.iter().enumerate() {
                rects[*index] = Rect::new(frame.x + pad, y + row as i32 * (button_h + gap), lw, button_h);
            }
            for (at, index) in right.iter().enumerate() {
                let row = if at + 1 == right.len() { rows - 1 } else { at };      // the last one on the bottom row
                rects[*index] = Rect::new(frame.right() - pad - rw, y + row as i32 * (button_h + gap), rw, button_h);
            }
            for (index, (choice, rect)) in self.choices.iter().zip(&rects).enumerate() {
                let state = State { hover: self.hover == Some(index) || self.focus == index, keyed: self.hover != Some(index), ..State::default() };
                p.button(*rect, &choice.label, if choice.primary { Look::Primary } else { Look::Plain }, state, body);
            }
            self.rects = rects;
        } else {
            y += p.px(18.0);
            let mut right = frame.right() - pad;
            let mut rects = Vec::new();
            // one width for every button of the row: the widest label's
            let widest = self.choices.iter().map(|choice| p.text.width(&choice.label, body)).max().unwrap_or(0);
            let room = (inner - gap * (self.choices.len() as i32 - 1).max(0)) / self.choices.len().max(1) as i32;
            let w = (widest + p.px(28.0)).max(p.px(90.0)).min(room);
            for _ in self.choices.iter().rev() {
                rects.push(Rect::new(right - w, y, w, button_h));
                right -= w + gap;
            }
            rects.reverse();
            for (index, (choice, rect)) in self.choices.iter().zip(&rects).enumerate() {
                let state = State { hover: self.hover == Some(index) || self.focus == index, keyed: self.hover != Some(index), ..State::default() };
                p.button(*rect, &choice.label, if choice.primary { Look::Primary } else { Look::Plain }, state, body);
            }
            self.rects = rects;
        }
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        let found = self.rects.iter().position(|rect| rect.contains(x, y));
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    pub fn click(&mut self, x: i32, y: i32) -> Outcome {
        match self.rects.iter().position(|rect| rect.contains(x, y)) {
            Some(index) => Outcome::Act(self.choices[index].action.clone()),
            // a press around the card is Escape: the answer that changes nothing (Arthur, 15 December 2026)
            None if !self.frame.is_empty() && !self.frame.contains(x, y) => Outcome::Act(self.escape.clone()),
            None => Outcome::Nothing,
        }
    }

    pub fn key(&mut self, key: &Key) -> Outcome {
        match key {
            Key::Named(NamedKey::Escape) => Outcome::Act(self.escape.clone()),
            Key::Named(NamedKey::Enter) | Key::Named(NamedKey::Space) => Outcome::Act(self.choices[self.focus].action.clone()),
            Key::Named(NamedKey::Tab) | Key::Named(NamedKey::ArrowDown) | Key::Named(NamedKey::ArrowRight) => {
                self.focus = (self.focus + 1) % self.choices.len().max(1);
                Outcome::Redraw
            }
            Key::Named(NamedKey::ArrowUp) | Key::Named(NamedKey::ArrowLeft) => {
                self.focus = (self.focus + self.choices.len().max(1) - 1) % self.choices.len().max(1);
                Outcome::Redraw
            }
            _ => Outcome::Nothing,
        }
    }
}

// --- the file picker ----------------------------------------------------------------------------------------------------

#[derive(Clone)]
pub struct Entry {
    pub name: String,
    pub dir: bool,
    pub size: u64,
}

/// The words the picker shows, in the interface language.
pub struct PickerWords {
    pub title: String,
    pub choose: String,
    pub cancel: String,
    pub all_files: String,
    pub rom_files: String,
}

pub struct Picker {
    pub folders_only: bool,
    pub words: PickerWords,
    pub path: String,
    pub parent: String,
    pub entries: Vec<Entry>,
    pub places: Vec<String>,
    pub patterns: Vec<String>,
    pub only_roms: bool,
    /// A shortcut chosen is wanted as itself, not as what it points to (other.rs).
    pub shortcuts: bool,
    selected: Vec<usize>,
    anchor: Option<usize>,
    pub(crate) first: usize,
    hover: Option<PickerHit>,
    last_click: Option<(usize, std::time::Instant)>,
    shown: Vec<usize>,
    // layout
    frame: Rect,
    list: Rect,
    row: i32,
    rows: usize,
    places_rects: Vec<Rect>,
    /// The column of places, and the first one shown in it: a long column (every drive, then the network's) scrolls in its frame.
    places_area: Rect,
    pub(crate) places_first: usize,
    places_fit: usize,
    /// The scrollbars of the entries and of the places, as drawn.
    track: Rect,
    places_track: Rect,
    pointer: (i32, i32),
    up: Rect,
    filter: Rect,
    choose: Rect,
    cancel: Rect,
    bar: Rect,
    /// The path being typed in the bar (a click on it, Ctrl+L, or a first « / » or « \\ »): Enter goes there, a network path included.
    editing: Option<Editing>,
    typed: String,
    pub error: Option<String>,
}

#[derive(Clone, Copy, PartialEq)]
enum PickerHit {
    Bar,
    Entry(usize),
    Place(usize),
    /// The scrollbar of the entries; of the places.
    Scroll,
    PlacesScroll,
    Up,
    Filter,
    Choose,
    Cancel,
}

impl Picker {
    pub fn new(folders_only: bool, words: PickerWords, start: String, patterns: Vec<String>) -> Picker {
        Picker { folders_only, words, path: start, parent: String::new(), entries: Vec::new(), places: Vec::new(), patterns,
                 only_roms: true, shortcuts: false, selected: Vec::new(), anchor: None, first: 0, hover: None, last_click: None, shown: Vec::new(),
                 frame: Rect::default(), list: Rect::default(), row: 0, rows: 0, places_rects: Vec::new(), places_area: Rect::default(),
                 places_first: 0, places_fit: usize::MAX, track: Rect::default(), places_track: Rect::default(), pointer: (-1, -1), up: Rect::default(),
                 filter: Rect::default(), choose: Rect::default(), cancel: Rect::default(), bar: Rect::default(), editing: None,
                 typed: String::new(), error: None }
    }

    /// A folder's entries arrived. A network folder (a UNC path) is remembered for the next pickers' column of places.
    pub fn show(&mut self, path: String, parent: String, entries: Vec<Entry>, mut places: Vec<String>) {
        if path.starts_with("\\\\") || path.starts_with("//") {
            *last_network() = path.clone();
        }
        let network = last_network().clone();
        if !network.is_empty() && !places.contains(&network) {
            // after the folders of the player (the first two), before the drives
            places.insert(places.len().min(2), network);
        }
        self.path = path;
        self.parent = parent;
        self.entries = entries;
        self.places = places;
        self.selected.clear();
        self.anchor = None;
        self.first = 0;
        self.error = None;
        self.editing = None;
        self.refilter();
    }

    /// The one entry chosen is a folder: what the gamepad's right goes into.
    pub fn on_folder(&self) -> bool {
        matches!(self.selected[..], [position] if self.shown.get(position).is_some_and(|&index| self.entries[index].dir))
    }

    fn matches(&self, entry: &Entry) -> bool {
        if entry.dir {
            return true;
        }
        if self.folders_only {
            return false;
        }
        if !self.only_roms {
            return true;
        }
        let name = entry.name.to_lowercase();
        self.patterns.iter().any(|pattern| pattern.strip_prefix('*').is_some_and(|suffix| name.ends_with(&suffix.to_lowercase())))
    }

    fn refilter(&mut self) {
        self.shown = (0..self.entries.len()).filter(|&index| self.matches(&self.entries[index])).collect();
        self.selected.clear();
        self.first = 0;
    }

    fn join(&self, name: &str) -> String {
        let separator = if self.path.contains('\\') && !self.path.contains('/') { '\\' } else { '/' };
        if self.path.ends_with(['/', '\\']) { format!("{}{name}", self.path) } else { format!("{}{separator}{name}", self.path) }
    }

    fn layout(&mut self, text: &mut Text, s: Scale, window: (i32, i32), modern: bool) {
        let width = s.px(760.0).min(window.0 - s.px(24.0));
        let height = s.px(520.0).min(window.1 - s.px(24.0));
        self.frame = Rect::new((window.0 - width) / 2, (window.1 - height) / 2, width, height);
        let pad = s.px(14.0);
        let side = s.px(170.0).min(width / 3);
        let top = self.frame.y + pad + s.px(24.0) + s.px(8.0);
        let bottom = self.frame.bottom() - pad - s.px(32.0) - s.px(10.0);
        self.up = Rect::new(self.frame.x + pad, top, s.px(32.0), s.px(28.0));
        self.bar = Rect::new(self.up.right() + s.px(6.0), top, width - 2 * pad - self.up.w - s.px(6.0), s.px(28.0));
        let list_top = top + s.px(28.0) + s.px(8.0);
        self.places_area = Rect::new(self.frame.x + pad, list_top, side - s.px(8.0), (bottom - list_top).max(s.px(28.0)));
        let place = s.px(if modern { 32.0 } else { 28.0 });
        self.places_fit = (self.places_area.h / place).max(1) as usize;
        self.places_first = self.places_first.min(self.places.len().saturating_sub(self.places_fit));
        let (first, fit) = (self.places_first, self.places_fit);
        self.places_rects = (0..self.places.len()).map(|index| {
            if index < first || index >= first + fit {
                return Rect::default();
            }
            Rect::new(self.frame.x + pad, list_top + (index - first) as i32 * place, side - s.px(8.0) - s.px(8.0), place - s.px(2.0))
        }).collect();
        self.list = Rect::new(self.frame.x + pad + side, list_top, width - 2 * pad - side, bottom - list_top);
        self.row = s.px(if modern { 30.0 } else { 24.0 });
        self.rows = (self.list.h / self.row).max(1) as usize;
        let button_y = self.frame.bottom() - pad - s.px(32.0);
        let style = body_style(s, modern);
        let choose_w = (text.width(&self.words.choose, style) + s.px(28.0)).max(s.px(100.0));
        let cancel_w = (text.width(&self.words.cancel, style) + s.px(28.0)).max(s.px(100.0));
        self.choose = Rect::new(self.frame.right() - pad - choose_w, button_y, choose_w, s.px(32.0));
        self.cancel = Rect::new(self.choose.x - s.px(8.0) - cancel_w, button_y, cancel_w, s.px(32.0));
        let filter_label = if self.only_roms { &self.words.rom_files } else { &self.words.all_files };
        let filter_w = text.width(filter_label, style) + s.px(40.0);
        self.filter = Rect::new(self.frame.x + pad, button_y, filter_w.min(self.cancel.x - self.frame.x - 2 * pad), s.px(32.0));
    }

    pub fn paint(&mut self, p: &mut Paint, window: (i32, i32)) {
        let modern = p.modern();
        self.layout(p.text, p.s, window, modern);
        let pal = p.pal;
        p.veil(window, 110);
        p.card(self.frame, pal.gold, pal.panel);
        let pad = p.px(14.0);
        let (style, title, ink) = (p.body(), p.title_style(&self.words.title, self.frame.w - 2 * pad), p.title_ink());
        p.text_left(Rect::new(self.frame.x + pad, self.frame.y + pad, self.frame.w - 2 * pad, p.px(24.0)), &self.words.title, title, ink);
        // the way up and the folder shown
        let up_state = State { hover: self.hover == Some(PickerHit::Up), ..State::default() };
        p.button_face(self.up, Look::Plain, up_state);
        let (cx, cy) = self.up.centre();
        let size = p.s.0 * 5.0;
        p.c.line((cx as f32 - size, cy as f32 + size / 2.0), (cx as f32, cy as f32 - size / 2.0), p.s.0 * 1.8, pal.text);
        p.c.line((cx as f32, cy as f32 - size / 2.0), (cx as f32 + size, cy as f32 + size / 2.0), p.s.0 * 1.8, pal.text);
        if self.editing.is_some() {
            let state = State { hover: true, ..State::default() };
            p.text_field(self.bar, &self.typed, false, style, state, self.editing.as_mut());
        } else {
            let lit = self.hover == Some(PickerHit::Bar);
            if modern {
                p.boxed(self.bar, kit::FIELD, if lit { pal.border } else { pal.subtle_border }, pal.field);
            } else {
                p.c.fill(self.bar, pal.field);
                p.c.frame(self.bar, if lit { pal.gold } else { pal.border }, 1);
            }
            let shown_path = self.path.clone();
            p.text_left(self.bar.inset(p.px(8.0), 0), &shown_path, style, pal.text);
        }
        // the places
        for (index, place) in self.places.iter().enumerate() {
            let rect = self.places_rects[index];
            if rect.w == 0 {
                continue;
            }
            if self.hover == Some(PickerHit::Place(index)) {
                p.c.round_rect(rect, p.px(if modern { kit::LINE } else { 3.0 }), if modern { pal.button } else { pal.hover });
            }
            let name = place.trim_end_matches(['/', '\\']).rsplit(['/', '\\']).next().filter(|n| !n.is_empty()).unwrap_or(place);
            p.icon(crate::icons::Icon::Folder, pal.muted, p.px(16.0), false, (rect.x + p.px(14.0), rect.y + rect.h / 2));
            p.text_left(Rect::new(rect.x + p.px(28.0), rect.y, rect.w - p.px(30.0), rect.h), name, style, pal.text);
        }
        self.places_track = Rect::new(self.places_area.right() - p.px(6.0), self.places_area.y, p.px(6.0), self.places_area.h);
        if self.places.len() > self.places_fit {
            let lit = self.hover == Some(PickerHit::PlacesScroll);
            p.scrollbar(self.places_track, self.places_first as f32, self.places_fit as f32, self.places.len() as f32, lit);
        }
        // the entries
        let under = p.list_ground(self.list, pal.border);
        let bar = p.px(12.0);
        let inner = Rect::new(self.list.x + 1, self.list.y + 1, self.list.w - 2 - bar, self.list.h - 2);
        // a folder that cannot be listed (not there, not reachable, no right) says so in place of the entries
        let failed = self.error.clone();
        if let Some(error) = &failed {
            p.paragraph(inner.inset(p.px(8.0), p.px(8.0)), error, style, pal.error);
        }
        let size_w = p.px(90.0);
        p.c.clipped(inner, |c| {
            let mut paint = Paint { c, text: p.text, icons: p.icons, pal, s: p.s };
            for slot in 0..if failed.is_some() { 0 } else { self.rows + 1 } {
                let Some(&index) = self.shown.get(self.first + slot) else { break };
                let entry = &self.entries[index];
                let rect = Rect::new(inner.x, inner.y + slot as i32 * self.row, inner.w, self.row);
                let position = self.first + slot;
                paint.row_ground(rect, self.selected.contains(&position), self.hover == Some(PickerHit::Entry(position)), false);
                let icon_x = rect.x + paint.px(14.0);
                if entry.dir {
                    paint.icon(crate::icons::Icon::Folder, pal.gold, paint.px(16.0), false, (icon_x, rect.y + rect.h / 2));
                }
                let name_rect = Rect::new(rect.x + paint.px(28.0), rect.y, rect.w - paint.px(32.0) - size_w, rect.h);
                paint.text_left(name_rect, &entry.name, style, pal.text);
                if !entry.dir {
                    let size = human_size(entry.size);
                    let y = rect.y + (rect.h - paint.text.line_height(style)) / 2;
                    paint.text_right(rect.right() - paint.px(8.0), y, size_w, &size, style, pal.muted);
                }
            }
        });
        self.track = Rect::new(self.list.right() - 1 - bar, self.list.y + 1, bar, self.list.h - 2);
        p.scrollbar(self.track, self.first as f32, self.rows as f32, self.shown.len() as f32, self.hover == Some(PickerHit::Scroll));
        p.list_end(self.list, under);
        // the buttons
        if !self.folders_only {
            let label = if self.only_roms { self.words.rom_files.clone() } else { self.words.all_files.clone() };
            let state = State { hover: self.hover == Some(PickerHit::Filter), ..State::default() };
            p.dropdown_field(self.filter, &label, style, state, pal.field);
        }
        let can_choose = self.folders_only || !self.selected.is_empty();
        let choose_state = State { hover: self.hover == Some(PickerHit::Choose), disabled: !can_choose, ..State::default() };
        p.button(self.choose, &self.words.choose, Look::Primary, choose_state, style);
        p.button(self.cancel, &self.words.cancel, Look::Plain, State { hover: self.hover == Some(PickerHit::Cancel), ..State::default() }, style);
    }

    /// The scrollbars of its entries and of its places (bars.rs), None when they all show.
    pub fn bar(&self) -> Option<Bar> {
        Bar::new(self.track, self.first, self.rows, self.shown.len())
    }

    pub fn places_bar(&self) -> Option<Bar> {
        Bar::new(self.places_track, self.places_first, self.places_fit, self.places.len())
    }

    fn hit(&self, x: i32, y: i32) -> Option<PickerHit> {
        for (bar, hit) in [(self.bar(), PickerHit::Scroll), (self.places_bar(), PickerHit::PlacesScroll)] {
            if bar.is_some_and(|bar| bar.track.contains(x, y)) {
                return Some(hit);
            }
        }
        if self.up.contains(x, y) {
            return Some(PickerHit::Up);
        }
        if self.bar.contains(x, y) {
            return Some(PickerHit::Bar);
        }
        if !self.folders_only && self.filter.contains(x, y) {
            return Some(PickerHit::Filter);
        }
        if self.choose.contains(x, y) {
            return Some(PickerHit::Choose);
        }
        if self.cancel.contains(x, y) {
            return Some(PickerHit::Cancel);
        }
        if let Some(index) = self.places_rects.iter().position(|rect| rect.contains(x, y)) {
            return Some(PickerHit::Place(index));
        }
        if self.list.contains(x, y) {
            let position = self.first + ((y - self.list.y - 1).max(0) / self.row.max(1)) as usize;
            if position < self.shown.len() {
                return Some(PickerHit::Entry(position));
            }
        }
        None
    }

    pub fn hover(&mut self, x: i32, y: i32) -> bool {
        self.pointer = (x, y);
        let found = self.hit(x, y);
        let changed = found != self.hover;
        self.hover = found;
        changed
    }

    pub fn wheel(&mut self, lines: i32) {
        if self.places_area.contains(self.pointer.0, self.pointer.1) {
            let last = self.places.len().saturating_sub(self.places_fit);
            self.places_first = (self.places_first as i32 - lines).clamp(0, last as i32) as usize;
            return;
        }
        let last = self.shown.len().saturating_sub(self.rows);
        self.first = (self.first as i32 - lines).clamp(0, last as i32) as usize;
    }

    fn finish(&self) -> Outcome {
        if self.folders_only {
            // the folder selected in the list, else the one shown
            let chosen = self.selected.first().map(|&position| self.join(&self.entries[self.shown[position]].name));
            return Outcome::Picked(vec![chosen.unwrap_or_else(|| self.path.clone())]);
        }
        let files: Vec<String> = self.selected.iter().map(|&position| &self.entries[self.shown[position]])
            .filter(|entry| !entry.dir).map(|entry| self.join(&entry.name)).collect();
        if files.is_empty() { Outcome::Nothing } else { Outcome::Picked(files) }
    }

    /// Start typing a path in the bar, the current one selected.
    fn start_typing(&mut self, first: Option<&str>) {
        self.typed = first.map(str::to_string).unwrap_or_else(|| self.path.clone());
        let mut editing = Editing::new("path".into(), &self.typed);
        // a path shown is selected, to be replaced by what is typed; a first character typed is the start of it
        editing.anchor = if first.is_none() { 0 } else { editing.cursor };
        self.editing = Some(editing);
    }

    /// Text from the clipboard, into the path being typed.
    pub fn paste(&mut self, text: &str) {
        if let Some(editing) = self.editing.as_mut() {
            editing.insert(&mut self.typed, text.lines().next().unwrap_or(""));
        }
    }

    pub fn click(&mut self, x: i32, y: i32, ctrl: bool, shift: bool) -> Outcome {
        let hit = self.hit(x, y);
        if hit == Some(PickerHit::Bar) {
            if self.editing.is_none() {
                self.start_typing(None);
            } else if let Some(editing) = self.editing.as_mut() {
                editing.anchor = editing.cursor; // a click in the path being typed keeps the keys, the selection ends
            }
            return Outcome::Redraw;
        }
        self.editing = None;
        match hit {
            Some(PickerHit::Bar | PickerHit::Scroll | PickerHit::PlacesScroll) => Outcome::Nothing,
            Some(PickerHit::Up) => Outcome::Navigate(self.parent.clone()),
            Some(PickerHit::Place(index)) => Outcome::Navigate(self.places[index].clone()),
            Some(PickerHit::Cancel) => Outcome::Close,
            Some(PickerHit::Choose) => self.finish(),
            Some(PickerHit::Filter) => {
                self.only_roms = !self.only_roms;
                self.refilter();
                Outcome::Redraw
            }
            Some(PickerHit::Entry(position)) => {
                let now = std::time::Instant::now();
                let double = self.last_click.is_some_and(|(at, when)| at == position && now.duration_since(when).as_millis() < 450);
                self.last_click = Some((position, now));
                let entry = &self.entries[self.shown[position]];
                if double {
                    if entry.dir {
                        return Outcome::Navigate(self.join(&entry.name));
                    }
                    self.selected = vec![position];
                    return self.finish();
                }
                if shift && !self.folders_only {
                    let start = self.anchor.unwrap_or(position);
                    self.selected = (start.min(position)..=start.max(position)).collect();
                } else if ctrl && !self.folders_only {
                    if let Some(at) = self.selected.iter().position(|&p| p == position) {
                        self.selected.remove(at);
                    } else {
                        self.selected.push(position);
                    }
                    self.anchor = Some(position);
                } else {
                    self.selected = vec![position];
                    self.anchor = Some(position);
                }
                Outcome::Redraw
            }
            None if !self.frame.is_empty() && !self.frame.contains(x, y) => Outcome::Close,     // as Cancel
            None => Outcome::Nothing,
        }
    }

    pub fn key(&mut self, key: &Key, typed: Option<&str>, control: bool, shift: bool) -> Outcome {
        if let Some(editing) = self.editing.as_mut() {
            return match key {
                Key::Named(NamedKey::Escape) => {
                    self.editing = None;
                    Outcome::Redraw
                }
                Key::Named(NamedKey::Enter) => {
                    // a path as Explorer copies it comes between quotes
                    let path = self.typed.trim().trim_matches('"').trim().to_string();
                    self.editing = None;
                    if path.is_empty() { Outcome::Redraw } else { Outcome::Navigate(path) }
                }
                _ => match editing.key(&mut self.typed, key, typed, control, shift, false) {
                    Edit::Paste => Outcome::Paste,
                    Edit::Nothing => Outcome::Nothing,
                    _ => Outcome::Redraw,
                },
            };
        }
        if let Key::Character(text) = key {
            if control && text.eq_ignore_ascii_case("l") {
                self.start_typing(None);
                return Outcome::Redraw;
            }
            if !control && matches!(text.as_str(), "/" | "\\" | "~") {
                self.start_typing(Some(text.as_str()));
                return Outcome::Redraw;
            }
        }
        match key {
            Key::Named(NamedKey::Escape) => Outcome::Close,
            Key::Named(NamedKey::Backspace) => Outcome::Navigate(self.parent.clone()),
            // the next of the places in the left column (a drive, the home folder): the gamepad's way to them
            Key::Named(NamedKey::Tab) if !self.places.is_empty() => {
                let here = |place: &String| self.path.to_lowercase().starts_with(&place.to_lowercase());
                let now = (0..self.places.len()).filter(|&at| here(&self.places[at])).max_by_key(|&at| self.places[at].len());
                Outcome::Navigate(self.places[now.map_or(0, |at| (at + 1) % self.places.len())].clone())
            }
            Key::Named(NamedKey::Enter) => {
                if let [position] = self.selected[..] {
                    let entry = &self.entries[self.shown[position]];
                    if entry.dir && !self.folders_only {
                        return Outcome::Navigate(self.join(&entry.name));
                    }
                }
                self.finish()
            }
            Key::Named(NamedKey::ArrowDown) | Key::Named(NamedKey::ArrowUp) => {
                if self.shown.is_empty() {
                    return Outcome::Nothing;
                }
                let current = self.selected.last().copied();
                let next = match (key, current) {
                    (Key::Named(NamedKey::ArrowDown), Some(at)) => (at + 1).min(self.shown.len() - 1),
                    (Key::Named(NamedKey::ArrowUp), Some(at)) => at.saturating_sub(1),
                    _ => 0,
                };
                if shift && !self.folders_only {
                    let start = self.anchor.unwrap_or(next);
                    self.selected = (start.min(next)..=start.max(next)).collect();
                } else {
                    self.selected = vec![next];
                    self.anchor = Some(next);
                }
                if next < self.first {
                    self.first = next;
                } else if next >= self.first + self.rows {
                    self.first = next + 1 - self.rows;
                }
                Outcome::Redraw
            }
            _ => Outcome::Nothing,
        }
    }
}

fn human_size(bytes: u64) -> String {
    const UNITS: [&str; 5] = ["B", "KB", "MB", "GB", "TB"];
    let mut value = bytes as f64;
    let mut unit = 0;
    while value >= 1024.0 && unit < UNITS.len() - 1 {
        value /= 1024.0;
        unit += 1;
    }
    if unit == 0 { format!("{bytes} B") } else { format!("{value:.1} {}", UNITS[unit]) }
}

/// The last network folder (UNC path) a picker listed this session: offered in the column of places.
fn last_network() -> std::sync::MutexGuard<'static, String> {
    static LAST: std::sync::Mutex<String> = std::sync::Mutex::new(String::new());
    LAST.lock().unwrap_or_else(|poisoned| poisoned.into_inner())
}

/// The open overlay.
pub enum Overlay {
    Menu(Menu),
    Dropdown(Dropdown),
    Dialog(Dialog),
    Picker(Picker),
    Sheet(crate::sheet::Sheet),
    Prompt(crate::prompt::Prompt),
    Bundle(Box<crate::bundle::Card>),
    Program(Box<crate::other_card::Card>),
    /// « My phone » (phone_card.rs).
    Phone(Box<crate::phone_card::Card>),
}

/// How long a card that asks for a decision is on the screen before it takes one.
pub(crate) const UNREAD: Duration = Duration::from_millis(500);

impl Overlay {
    /// A card with more than one answer: when it was first drawn. None for the others, a message with its OK included.
    fn decision(&mut self) -> Option<&mut Option<Instant>> {
        match self {
            Overlay::Dialog(dialog) if dialog.choices.len() > 1 => Some(&mut dialog.since),
            Overlay::Sheet(sheet) if sheet.buttons.len() > 1 => Some(&mut sheet.since),
            Overlay::Program(card) => Some(&mut card.since),
            _ => None,
        }
    }

    /// It was drawn, now.
    pub(crate) fn drawn_at(&mut self, now: Instant) {
        if let Some(since) = self.decision() {
            since.get_or_insert(now);
        }
    }

    /// Whether a press that began at `began` may answer. A card can open a moment after the press that led to it: the second press of a
    /// double one, or a key still held, would answer it unread (review of 26 December 2026).
    pub(crate) fn takes(&mut self, began: Instant) -> bool {
        self.decision().is_none_or(|since| since.is_some_and(|shown| began >= shown + UNREAD))
    }

    /// Whether a held key's repeat counts: never on a card that asks for a decision, but to move in its list.
    pub(crate) fn takes_repeat(&mut self, key: &Key) -> bool {
        let answers = matches!(key, Key::Named(NamedKey::Enter | NamedKey::Space | NamedKey::Escape | NamedKey::Tab));
        self.decision().is_none() || matches!(self, Overlay::Sheet(_)) && !answers
    }
}

#[cfg(test)]
mod decision_tests {
    use super::*;

    /// Every card that asks for a decision waits to be read; a message with its OK, a menu, and a list's arrows held do not.
    #[test]
    fn a_decision_is_not_taken_at_once() {
        let now = Instant::now();
        let choice = |primary| Choice { label: String::new(), note: String::new(), primary, action: Action::None };
        let sheet = |buttons| Overlay::Sheet(crate::sheet::Sheet::new(String::new(), String::new(), Vec::new(), buttons, Action::None));
        let dialog = |choices| Overlay::Dialog(Dialog::new(String::new(), String::new(), choices, Action::None));
        let (enter, down) = (Key::Named(NamedKey::Enter), Key::Named(NamedKey::ArrowDown));
        for (mut card, list) in [(dialog(vec![choice(false), choice(true)]), false), (sheet(vec![choice(false), choice(true)]), true)] {
            assert!(!card.takes(now), "not drawn yet");
            card.drawn_at(now);
            assert!(!card.takes(now) && !card.takes(now + UNREAD / 2) && card.takes(now + UNREAD));
            assert!(!card.takes_repeat(&enter));
            assert_eq!(card.takes_repeat(&down), list);
        }
        for mut other in [dialog(vec![choice(true)]), sheet(vec![choice(true)]), Overlay::Menu(Menu::new((0, 0), Vec::new()))] {
            other.drawn_at(now);
            assert!(other.takes(now) && other.takes_repeat(&enter));
        }
    }
}

#[cfg(test)]
mod picker_tests {
    use super::*;

    fn picker(places: usize) -> (Picker, Text) {
        let words = PickerWords { title: "Choose".into(), choose: "OK".into(), cancel: "Cancel".into(), all_files: "All".into(), rom_files: "ROMs".into() };
        let mut picker = Picker::new(true, words, "C:\\".into(), Vec::new());
        picker.show("C:\\".into(), "C:\\".into(), Vec::new(), (0..places).map(|index| format!("{}:\\", (b'A' + (index % 26) as u8) as char)).collect());
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        picker.layout(&mut text, Scale(1.0), (1120, 480), false);
        (picker, text)
    }

    #[test]
    fn a_long_column_of_places_stays_in_its_frame_and_scrolls() {
        // the drives overflowed the frame (9 Dec 2026): 40 places do not fit in a 480 px window
        let (mut picker, mut text) = picker(40);
        let total = picker.places.len();
        let shown = |picker: &Picker| picker.places_rects.iter().filter(|rect| rect.w > 0).count();
        assert!(shown(&picker) < total && shown(&picker) == picker.places_fit);
        assert!(picker.places_rects.iter().filter(|rect| rect.w > 0).all(|rect| rect.bottom() <= picker.places_area.bottom()), "inside the frame");
        let (x, y) = picker.places_area.centre();
        picker.hover(x, y);
        picker.wheel(-3);
        assert_eq!(picker.places_first, 3);
        picker.wheel(-1000);
        assert_eq!(picker.places_first, total - picker.places_fit, "no further than the last place");
        picker.layout(&mut text, Scale(1.0), (1120, 480), false);
        assert!(picker.places_rects[total - 1].w > 0 && picker.places_rects[0].w == 0, "the last places show, the first are scrolled out");
    }

    #[test]
    fn a_network_folder_is_chosen_like_any_and_offered_again() {
        // the NAS of Arthur's ROMs: the typed path is listed (here by a fake lister: the entries arrive as the window's list_dir gives them),
        // « Choose » takes it, and the next picker offers it among its places
        let (mut picker, _) = picker(3);
        let unc = r"\\192.168.1.33\Batocera\roms";
        let entries = vec![Entry { name: "nes".into(), dir: true, size: 0 }, Entry { name: "snes".into(), dir: true, size: 0 }];
        picker.show(unc.into(), r"\\192.168.1.33\Batocera".into(), entries, vec!["C:\\".into()]);
        assert_eq!(picker.path, unc);
        assert!(matches!(picker.finish(), Outcome::Picked(paths) if paths == vec![unc.to_string()]), "the folder shown is the one chosen");
        // a subfolder of it is chosen by its UNC path too
        picker.selected = vec![1];
        assert!(matches!(picker.finish(), Outcome::Picked(paths) if paths == vec![format!(r"{unc}\snes")]));
        let (next, _) = self::picker(2);
        assert!(next.places.iter().any(|place| place == unc), "offered again: {:?}", next.places);
    }

    #[test]
    fn a_folder_that_cannot_be_listed_says_so_in_place_of_the_entries() {
        let (mut picker, _) = picker(2);
        picker.show("C:\\".into(), "C:\\".into(), vec![Entry { name: "old".into(), dir: true, size: 0 }], Vec::new());
        picker.error = Some("\\nas\none: the network path was not found".into());
        // painted: the error and none of the previous folder's entries
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let mut icons = crate::icons::Icons::default();
        let mut pixels = vec![0u32; 1120 * 480];
        let mut canvas = crate::gfx::Canvas::new(&mut pixels, 1120, 480);
        let mut paint = Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal: crate::theme::Palette::named("retro"), s: Scale(1.0) };
        picker.paint(&mut paint, (1120, 480));
        assert!(picker.error.is_some());
    }

    #[test]
    fn a_typed_path_is_gone_to_a_network_one_included() {
        let (mut picker, _) = picker(3);
        let (x, y) = picker.bar.centre();
        assert!(matches!(picker.click(x, y, false, false), Outcome::Redraw));
        assert!(picker.editing.is_some(), "a click on the folder shown lets it be typed");
        let typed = "\\\\192.168.1.33\\Batocera\\roms";
        picker.paste(typed);
        assert!(matches!(picker.key(&Key::Named(NamedKey::Enter), None, false, false), Outcome::Navigate(path) if path == typed));
        assert!(picker.editing.is_none());
        // a first backslash starts the typing by itself
        assert!(matches!(picker.key(&Key::Character("\\".into()), Some("\\"), false, false), Outcome::Redraw));
        picker.paste("\\nas\\roms");
        assert!(matches!(picker.key(&Key::Named(NamedKey::Enter), None, false, false), Outcome::Navigate(path) if path == "\\\\nas\\roms"));
        // a path as Explorer copies it comes between quotes: they are dropped
        picker.key(&Key::Character("l".into()), Some("l"), true, false);
        picker.paste("\"D:\\roms\"");
        assert!(matches!(picker.key(&Key::Named(NamedKey::Enter), None, false, false), Outcome::Navigate(path) if path == "D:\\roms"));
        // Escape leaves the typing, not the picker
        picker.key(&Key::Character("l".into()), Some("l"), true, false);
        assert!(picker.editing.is_some());
        assert!(matches!(picker.key(&Key::Named(NamedKey::Escape), None, false, false), Outcome::Redraw));
        assert!(matches!(picker.key(&Key::Named(NamedKey::Escape), None, false, false), Outcome::Close));
    }
}

#[cfg(test)]
mod outside_tests {
    use super::*;

    #[test]
    fn a_press_around_a_dialog_is_its_escape() {
        let mut dialog = Dialog::new("T".into(), "M".into(), Vec::new(), Action::RemoveSelected);
        assert!(matches!(dialog.click(5, 5), Outcome::Nothing), "never drawn: nothing to miss");
        dialog.frame = Rect::new(100, 100, 300, 200);
        assert!(matches!(dialog.click(5, 5), Outcome::Act(Action::RemoveSelected)));
        assert!(matches!(dialog.click(150, 150), Outcome::Nothing));
    }
    #[test]
    fn a_heading_takes_a_row_and_is_never_picked() {
        let make = Dropdown::new;       // (a call written out here would count as a view's dropdown: wheel_pick's test)
        let mut list = make(Rect::default(), vec!["Auto".into(), "NES".into(), "CPS-1".into()], 0, Action::SystemPicked);
        list.groups = vec![(1, "Home consoles".into()), (2, "Arcade".into())];
        assert_eq!(list.rows().len(), 5);
        assert_eq!((list.row_of(0), list.row_of(1), list.row_of(2)), (0, 2, 4));
        (list.frame, list.row, list.shown, list.first) = (Rect::new(0, 0, 100, 102), 20, 5, 0);
        assert_eq!(list.at(10, 1 + 20 + 5), None, "the heading");
        assert_eq!(list.at(10, 1 + 40 + 5), Some(1));
        assert_eq!(list.at(10, 1 + 80 + 5), Some(2));
        // the keys go from item to item, over the headings
        list.hover = Some(1);
        list.key(&Key::Named(NamedKey::ArrowDown));
        assert_eq!(list.hover, Some(2));
        // a maker's sub-heading under the family's: a row of its own too, and the keys bring both into view
        list.makers = vec![(1, "Nintendo".into()), (2, "Capcom".into())];
        assert_eq!(list.rows().len(), 7);
        assert_eq!(list.rows()[1..3], [Err(("Home consoles", false)), Err(("Nintendo", true))]);
        assert_eq!((list.row_of(1), list.row_of(2)), (3, 6));
        (list.first, list.shown, list.hover) = (6, 1, Some(2));
        list.key(&Key::Named(NamedKey::ArrowUp));
        assert_eq!((list.hover, list.first), (Some(1), 1), "the family and the maker over NES come into view with it");
    }
}
