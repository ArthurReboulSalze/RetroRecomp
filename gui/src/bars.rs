//! The scrollbars of what is drawn over the window's pages, held and dragged as the lists' own: the drop-down lists, the file picker
//! (its entries, its places), the list sheets, the box-art window, Game memory and the multiplayer window's areas (a player's report,
//! 19 December 2026: these only paged or jumped, and a press on a drop-down's bar chose the row beside it).
//!
//! A press on the thumb holds it until the button is let go; above or under it, a page. One arithmetic for them all (`Bar`).

use crate::app::{App, Drag};
use crate::gfx::Rect;
use crate::mp::{Area, Hit};
use crate::overlay::Overlay;
use crate::paint::thumb;

/// Whose bar it is.
#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Whose {
    Overlay,
    /// The file picker's column of places, beside its entries.
    Places,
    Memory,
    Covers,
    Multi(Area),
}

/// A bar as drawn: rows, or pixels for a page that scrolls by them.
#[derive(Clone, Copy, Debug)]
pub struct Bar {
    pub track: Rect,
    pub first: i32,
    pub shown: i32,
    pub total: i32,
    /// What a press above or under the thumb scrolls by.
    pub page: i32,
}

/// What a press on a bar does: the thumb is held (how far under its top), or the list goes to this first row.
#[derive(Debug, PartialEq)]
pub enum Press {
    Held(i32),
    To(i32),
}

impl Bar {
    /// None when there is nothing to scroll, or nothing drawn yet.
    pub fn new(track: Rect, first: usize, shown: usize, total: usize) -> Option<Bar> {
        (total > shown && !track.is_empty()).then_some(Bar { track, first: first as i32, shown: shown as i32, total: total as i32, page: (shown as i32).max(1) })
    }

    fn most(&self) -> i32 {
        (self.total - self.shown).max(0)
    }

    pub fn press(&self, y: i32) -> Press {
        let (top, h) = thumb(self.track, self.first as f32, self.shown as f32, self.total as f32);
        if y >= top && y < top + h {
            return Press::Held(y - top);
        }
        Press::To((self.first + if y < top { -self.page } else { self.page }).clamp(0, self.most()))
    }

    /// The first row when the thumb, held `grab` under its top, follows the pointer to `y`.
    pub fn follow(&self, grab: i32, y: i32) -> i32 {
        let (_, h) = thumb(self.track, 0.0, self.shown as f32, self.total as f32);
        let room = (self.track.h - h).max(1) as f32;
        let share = ((y - grab - self.track.y) as f32 / room).clamp(0.0, 1.0);
        (share * self.most() as f32).round() as i32
    }
}

impl App {
    fn bar(&self, whose: Whose) -> Option<Bar> {
        match (whose, &self.ui.overlay) {
            (Whose::Overlay, Some(Overlay::Dropdown(list))) => list.bar(),
            (Whose::Overlay, Some(Overlay::Picker(picker))) => picker.bar(),
            (Whose::Overlay, Some(Overlay::Sheet(sheet))) => sheet.bar(),
            (Whose::Overlay, Some(Overlay::Bundle(card))) => card.bar(),
            (Whose::Overlay, Some(Overlay::Phone(card))) => card.bar(),
            (Whose::Places, Some(Overlay::Picker(picker))) => picker.places_bar(),
            (Whose::Overlay | Whose::Places, _) => None,
            (Whose::Memory, _) => self.ui.memory.as_ref()?.bar(),
            (Whose::Covers, _) => self.ui.covers.as_ref()?.bar(),
            (Whose::Multi(area), _) => {
                let mp = &self.ui.mp;
                let (room, content) = mp.extent.get(&area)?;
                let (track, _) = mp.hits.iter().find(|(_, hit)| *hit == Hit::Bar(area))?;
                let bar = Bar::new(*track, mp.scroll.get(&area).copied().unwrap_or(0).max(0) as usize, room.h.max(0) as usize, (*content).max(0) as usize)?;
                Some(Bar { page: room.h * 9 / 10, ..bar })         // pixels: a line stays in view, as with the keys
            }
        }
    }

    fn bar_to(&mut self, whose: Whose, first: i32) {
        let row = first.max(0) as usize;
        match (whose, &mut self.ui.overlay) {
            (Whose::Overlay, Some(Overlay::Dropdown(list))) => list.first = row,
            (Whose::Overlay, Some(Overlay::Picker(picker))) => picker.first = row,
            (Whose::Overlay, Some(Overlay::Sheet(sheet))) => sheet.first = row,
            (Whose::Overlay, Some(Overlay::Bundle(card))) => card.first = row,
            (Whose::Overlay, Some(Overlay::Phone(card))) => card.first = row,
            (Whose::Places, Some(Overlay::Picker(picker))) => picker.places_first = row,
            (Whose::Overlay | Whose::Places, _) => {}
            (Whose::Memory, _) => {
                if let Some(memory) = &mut self.ui.memory {
                    memory.first = row;
                }
            }
            (Whose::Covers, _) => {
                if let Some(covers) = &mut self.ui.covers {
                    covers.first = row;
                }
            }
            (Whose::Multi(area), _) => {
                self.ui.mp.scroll.insert(area, first);
            }
        }
    }

    /// The left button pressed: true when it was on the bar of the card on top (the multiplayer window finds its own, `mp_pressed`).
    pub(crate) fn card_bar_pressed(&mut self) -> bool {
        let on_top: &[Whose] = if self.ui.overlay.is_some() { &[Whose::Overlay, Whose::Places] }
                               else if !self.ui.extras.panels.is_empty() || self.ui.mp.modal() { &[] }
                               else if self.ui.memory.is_some() { &[Whose::Memory] }
                               else if self.ui.board.is_some() { &[] }
                               else { &[Whose::Covers] };
        let (x, y) = self.mouse;
        let Some(whose) = on_top.iter().copied().find(|whose| self.bar(*whose).is_some_and(|bar| bar.track.contains(x, y))) else { return false };
        self.bar_pressed(whose);
        true
    }

    pub(crate) fn bar_pressed(&mut self, whose: Whose) {
        let Some(bar) = self.bar(whose) else { return };
        match bar.press(self.mouse.1) {
            Press::Held(grab) => self.drag = Some(Drag::Bar(whose, grab)),
            Press::To(first) => self.bar_to(whose, first),
        }
    }

    pub(crate) fn bar_moved(&mut self, whose: Whose, grab: i32) {
        if let Some(bar) = self.bar(whose) {
            self.bar_to(whose, bar.follow(grab, self.mouse.1));
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::app::Action;
    use crate::gfx::Canvas;
    use crate::json::Json;
    use crate::overlay::{Choice, Dropdown, Entry, Outcome, Picker, PickerWords};
    use crate::paint::{Paint, Scale};
    use crate::sheet::{Sheet, SheetRow};
    use crate::text::Text;

    const WINDOW: (i32, i32) = (1120, 940);

    fn drawn(app: &mut App) {
        let root = std::path::PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("..");
        let mut text = Text::load(&root.join("assets"), false).unwrap();
        let mut icons = crate::icons::Icons::default();
        let mut pixels = vec![0u32; (WINDOW.0 * WINDOW.1) as usize];
        let mut canvas = Canvas::new(&mut pixels, WINDOW.0, WINDOW.1);
        let pal = app.ui.pal;
        let mut p = Paint { c: &mut canvas, text: &mut text, icons: &mut icons, pal, s: Scale(1.0) };
        match &mut app.ui.overlay {
            Some(Overlay::Dropdown(list)) => list.paint(&mut p, WINDOW),
            Some(Overlay::Picker(picker)) => picker.paint(&mut p, WINDOW),
            Some(Overlay::Sheet(sheet)) => sheet.paint(&mut p, WINDOW),
            _ => {
                if let Some(covers) = &mut app.ui.covers {
                    covers.paint(&mut p, &app.ui.strings, WINDOW);
                }
                if let Some(mut memory) = app.ui.memory.take() {
                    memory.paint(&mut p, &app.ui, WINDOW);
                    app.ui.memory = Some(memory);
                }
            }
        }
    }

    /// The bar's thumb taken and carried to both ends, the pointer anywhere beside it; then a page by a press under it.
    fn follows(app: &mut App, whose: Whose) {
        let first = |app: &App| app.bar(whose).expect("a bar").first;
        app.bar_to(whose, 0);
        let bar = app.bar(whose).expect("a bar");
        let press = |app: &mut App, x: i32, y: i32| {
            app.drag = None;
            app.mouse = (x, y);
            match whose {
                Whose::Multi(_) => app.mp_pressed(x, y),
                _ => assert!(app.card_bar_pressed(), "{whose:?}: a press on its bar"),
            }
        };
        let x = bar.track.x + bar.track.w / 2;
        press(app, x, bar.track.y + 3);
        assert!(matches!(app.drag, Some(Drag::Bar(held, 3)) if held == whose), "{whose:?}: the thumb is held");
        assert_eq!(first(app), 0, "{whose:?}: taken where it is");
        app.pointer_moved(x - 90, bar.track.bottom());
        assert_eq!(first(app), bar.total - bar.shown, "{whose:?}: at the foot, the end");
        app.pointer_moved(x + 90, bar.track.y + bar.track.h / 2);
        assert!((1..bar.total - bar.shown).contains(&first(app)), "{whose:?}: half-way");
        app.pointer_moved(x, bar.track.y - 50);
        assert_eq!(first(app), 0, "{whose:?}: back at the top");
        press(app, x, bar.track.bottom() - 1);
        assert!(app.drag.is_none(), "{whose:?}: under the thumb, nothing is held");
        assert_eq!(first(app), bar.page.min(bar.total - bar.shown), "{whose:?}: a page further");
        app.pointer_moved(x, bar.track.y);
        assert_eq!(first(app), bar.page.min(bar.total - bar.shown), "{whose:?}: nothing held, nothing moves");
    }

    #[test]
    fn a_drop_downs_bar_scrolls_and_never_picks_the_row_beside_it() {
        let Some(mut app) = App::for_tests() else { return };
        let make = Dropdown::new;       // (a call written out here would count as a view's dropdown: wheel_pick's test)
        let list = make(Rect::new(100, 100, 200, 26), (0..60).map(|i| format!("item {i}")).collect(), 0, Action::SystemPicked);
        app.ui.overlay = Some(Overlay::Dropdown(list));
        drawn(&mut app);
        follows(&mut app, Whose::Overlay);
        let bar = app.bar(Whose::Overlay).unwrap().track;
        let Some(Overlay::Dropdown(list)) = &mut app.ui.overlay else { panic!() };
        for y in [bar.y, bar.y + bar.h / 2, bar.bottom() - 1] {
            assert!(matches!(list.click(bar.x, y), Outcome::Nothing), "on the bar");
            assert!(matches!(list.click(bar.x - 1, y), Outcome::Act(Action::SystemPicked(_))), "beside it, the row");
        }
    }

    #[test]
    fn the_pickers_two_bars_scroll_their_own_list_and_select_nothing() {
        let Some(mut app) = App::for_tests() else { return };
        let word = |text: &str| text.to_string();
        let words = PickerWords { title: word("t"), choose: word("c"), cancel: word("x"), all_files: word("a"), rom_files: word("r") };
        let mut picker = Picker::new(false, words, "D:/R".into(), vec!["*.sms".into()]);
        let entries = (0..200).map(|i| Entry { name: format!("game {i}.sms"), dir: false, size: 0 }).collect();
        picker.show("D:/R".into(), "D:/".into(), entries, (0..40).map(|i| format!("P{i}:/")).collect());
        app.ui.overlay = Some(Overlay::Picker(picker));
        drawn(&mut app);
        let places = app.bar(Whose::Places).unwrap().first;
        follows(&mut app, Whose::Overlay);
        assert_eq!(app.bar(Whose::Places).unwrap().first, places);
        let entries = app.bar(Whose::Overlay).unwrap().first;
        follows(&mut app, Whose::Places);
        assert_eq!(app.bar(Whose::Overlay).unwrap().first, entries);
        let track = app.bar(Whose::Overlay).unwrap().track;
        let Some(Overlay::Picker(picker)) = &mut app.ui.overlay else { panic!() };
        assert!(matches!(picker.click(track.x + 2, track.bottom() - 2, false, false), Outcome::Nothing));
    }

    #[test]
    fn a_sheet_the_box_art_window_and_game_memory_scroll_by_their_bar() {
        let Some(mut app) = App::for_tests() else { return };
        let rows = (0..60).map(|i| SheetRow { cells: vec![format!("row {i}"), "Mega Drive".into()], tick: Some(false), indent: false }).collect();
        let keep = vec![Choice { label: "Keep".into(), note: String::new(), primary: true, action: Action::None }];
        app.ui.overlay = Some(Overlay::Sheet(Sheet::new("t".into(), "m".into(), rows, keep, Action::None)));
        drawn(&mut app);
        follows(&mut app, Whose::Overlay);
        app.ui.overlay = None;
        let row = |i: i32| format!(r#"{{"key":"sms/{i}","title":"G{i}","console":"S","kind":"missing","state":"waiting","message":"","can_title":true}}"#);
        let mut covers = crate::covers::CoverWindow::default();
        covers.update(&Json::parse(&format!(r#"{{"busy":false,"rows":[{}]}}"#, (0..60).map(row).collect::<Vec<_>>().join(","))).unwrap());
        app.ui.covers = Some(covers);
        drawn(&mut app);
        follows(&mut app, Whose::Covers);
        app.ui.overlay = Some(Overlay::Sheet(Sheet::new("t".into(), String::new(), Vec::new(), Vec::new(), Action::None)));
        assert!(!app.card_bar_pressed(), "a card over it: its bar is out of reach");
        app.ui.overlay = None;
        app.ui.covers = None;
        assert!(!app.card_bar_pressed());
        let mut memory = crate::memory::Memory::default();
        memory.rows = crate::memory::rows_for_tests(80);
        app.ui.memory = Some(memory);
        drawn(&mut app);
        follows(&mut app, Whose::Memory);
    }

    #[test]
    fn an_area_of_the_multiplayer_window_scrolls_by_its_bar() {
        let Some(mut app) = App::for_tests() else { return };
        let (room, track) = (Rect::new(100, 100, 300, 200), Rect::new(394, 100, 6, 200));
        app.ui.mp.extent.insert(Area::Chat, (room, 1000));
        app.ui.mp.hits = vec![(room, Hit::Scroll(Area::Chat)), (track, Hit::Bar(Area::Chat))];
        follows(&mut app, Whose::Multi(Area::Chat));
    }
}
