//! The lists' columns as the player wants them, the ROM queue's and Compiled Games': the edge between two columns is dragged (a
//! player's remark of 15 December 2026: the Tk window let him, the Rust one did not) and the two share their width; a double-click
//! on an edge puts the designed widths back; a right click on the captions opens a menu that shows and hides columns (Arthur,
//! 23 December 2026). Kept in the preferences (`queue_columns`, `games_columns`) by the columns' names, never by their places: a
//! column added by a later version moves none of the player's choices.

use crate::app::{Action, App, Drag, Pending, Ui};
use crate::json::{obj, Json};
use crate::overlay::{Item, Menu, Overlay};
use crate::paint::Scale;
use std::collections::{BTreeMap, BTreeSet};

/// The game's name: the column that always stays, in both lists.
const TITLE: &str = "title";

/// A column of one of the two lists.
pub trait ListColumn: Copy + PartialEq + 'static {
    /// Every column of the list, in the order it is drawn.
    const ALL: &'static [Self];
    /// The columns of a list of widths, as the preferences kept them up to 1.15.6.
    const FORMER: [&'static str; 7];
    /// The columns an upright window goes without, the first to go first (`Own::fitting`).
    const SPARE: &'static [&'static str];
    /// What the preferences call it: never renamed.
    fn name(self) -> &'static str;
    /// Its design width, whether it takes the room left, and its least width.
    fn design(self) -> (f32, bool, f32);
    /// The key of its words in the columns' menu.
    fn words(self) -> &'static str;
}

/// A fair width for a column of titles, in design pixels.
const FAIR: f32 = 130.0;

/// What the player set of a list's columns: widths in design pixels (a column without any: as designed) and the hidden ones. A name
/// this version does not know (a later one's column) is kept as it is.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Own {
    pub widths: BTreeMap<String, f32>,
    pub hidden: BTreeSet<String>,
}

impl Own {
    /// As the preferences keep it: {"widths": {name: width}, "hidden": [name]}, or a list of widths up to 1.15.6.
    pub fn read<C: ListColumn>(saved: &Json) -> Own {
        let width = |value: &Json| value.opt_num().map(|width| width as f32);
        if let Json::Arr(widths) = saved {
            let widths: Vec<f32> = widths.iter().filter_map(width).collect();
            let named = C::FORMER.iter().map(|name| name.to_string()).zip(widths.iter().copied());
            return Own { widths: if widths.len() == C::FORMER.len() { named.collect() } else { BTreeMap::new() }, hidden: BTreeSet::new() };
        }
        Own { widths: saved.get("widths").obj().iter().filter_map(|(name, value)| Some((name.clone(), width(value)?))).collect(),
              hidden: saved.get("hidden").arr().iter().filter_map(Json::opt_str).filter(|name| *name != TITLE).map(str::to_string).collect() }
    }

    fn json(&self) -> Json {
        let widths = self.widths.iter().map(|(name, w)| (name.clone(), Json::Num((*w as f64 * 10.0).round() / 10.0))).collect();
        obj([("widths", Json::Obj(widths)), ("hidden", Json::Arr(self.hidden.iter().map(|name| name.as_str().into()).collect()))])
    }

    /// The columns shown, in their order.
    pub fn shown<C: ListColumn>(&self) -> Vec<C> {
        C::ALL.iter().copied().filter(|column| !self.hidden.contains(column.name())).collect()
    }

    /// One column's design. One pulled to its least is kept in whole pixels, so a little under it once divided by the scale (81
    /// pixels at 125 % for a least of 65: 64.8): it is its least.
    fn design<C: ListColumn>(&self, column: C) -> (f32, bool, f32) {
        let (width, stretch, least) = column.design();
        let own = self.widths.get(column.name()).copied().filter(|own| own.is_finite() && *own > least - 1.0);
        (own.map_or(width, |own| own.max(least)), stretch, least)
    }

    /// The columns shown, with their x and width in a list `room` wide.
    pub fn place<C: ListColumn>(&self, room: i32, s: Scale) -> Vec<(C, i32, i32)> {
        let shown = self.shown::<C>();
        let design: Vec<(f32, bool, f32)> = shown.iter().map(|column| self.design(*column)).collect();
        shown.into_iter().zip(crate::view::column_widths(&design, room, s)).map(|(column, (at, w))| (column, at, w)).collect()
    }

    /// The same in an upright window (view.rs, `narrow`): the columns the list can do without go, one by one, until the others have a fair
    /// width. What the player chose is not touched: a wider window shows it again.
    pub fn fitting<C: ListColumn>(&self, room: i32, s: Scale) -> Vec<(C, i32, i32)> {
        self.sparing(C::SPARE, room, s)
    }

    /// The same with these columns alone to go without.
    pub fn sparing<C: ListColumn>(&self, spares: &[&str], room: i32, s: Scale) -> Vec<(C, i32, i32)> {
        let mut own = self.clone();
        for spare in spares {
            let wanted: f32 = own.shown::<C>().iter().map(|column| {
                let (width, stretch, least) = own.design(*column);
                if stretch { width.min(FAIR).max(least) } else { width }
            }).sum();
            if s.px(wanted) <= room {
                break;
            }
            own.hidden.insert(spare.to_string());
        }
        own.place(room, s)
    }
}

/// What a drag needs of the columns as placed: name, width, least width.
type Placed = (&'static str, i32, f32);

fn placed<C: ListColumn>(columns: &[(C, i32, i32)]) -> Vec<Placed> {
    columns.iter().map(|&(column, _, w)| (column.name(), w, column.design().2)).collect()
}

/// The menu a right click on a list's captions opens: a tick per column, and the designed columns and widths back.
pub fn menu_items(ui: &Ui, games: bool) -> Vec<Item> {
    fn ticks<C: ListColumn>(ui: &Ui, own: &Own, games: bool) -> Vec<Item> {
        C::ALL.iter().map(|column| Item::Check { label: ui.tr(column.words()), checked: !own.hidden.contains(column.name()), enabled: column.name() != TITLE,
                                                 action: Action::Column(games, column.name()) }).collect()
    }
    let own = if games { &ui.games.columns } else { &ui.queue_columns };
    let mut items = if games { ticks::<crate::games::GCol>(ui, own, games) } else { ticks::<crate::model::Column>(ui, own, games) };
    items.push(Item::Separator);
    items.push(Item::Command { label: ui.tr("columns_reset"), enabled: *own != Own::default(), action: Action::ColumnsReset(games) });
    items
}

/// How near an edge the pointer must be: a sixth of the caption row, at least 3 pixels.
pub fn near(heading_h: i32) -> i32 {
    (heading_h / 6).max(3)
}

/// The edge under `x` (the one after column `index`), from the columns as placed: (x, width) from the list's left; `near` in pixels.
pub fn edge_at(columns: &[(i32, i32)], left: i32, x: i32, near: i32) -> Option<usize> {
    columns.iter().enumerate().take(columns.len().saturating_sub(1))
        .find(|(_, (at, w))| (left + at + w - x).abs() <= near).map(|(index, _)| index)
}

/// The widths after the edge after `index` moved `dx` pixels: the two columns share what they had, none under its least.
pub fn moved(widths: &[i32], least: &[i32], index: usize, dx: i32) -> Vec<i32> {
    let mut out = widths.to_vec();
    let (a, b) = (widths[index], widths[index + 1]);
    let first = (a + dx).clamp(least[index], (a + b - least[index + 1]).max(least[index]));
    out[index] = first;
    out[index + 1] = a + b - first;
    out
}

/// What a drag holds: which list, the edge, where it started, the columns then.
#[derive(Clone, Debug)]
pub struct Held {
    games: bool,
    edge: usize,
    from: i32,
    columns: Vec<Placed>,
}

impl App {
    /// A press on an edge: the drag starts; a second press soon after on the same edge puts the designed widths back.
    pub(crate) fn columns_pressed(&mut self, games: bool, edge: usize, x: i32) {
        let now = std::time::Instant::now();
        if self.columns_click.is_some_and(|(was, at)| was == (games, edge) && now.duration_since(at).as_millis() < 450) {
            self.columns_click = None;
            self.columns_of(games).widths.clear();
            self.save_columns(games);
            return;
        }
        self.columns_click = Some(((games, edge), now));
        let columns = if games { self.layout.games.as_ref().map(|l| placed(&l.columns)).unwrap_or_default() } else { placed(&self.layout.columns) };
        self.drag = Some(Drag::Columns(Held { games, edge, from: x, columns }));
    }

    pub(crate) fn columns_moved(&mut self, held: &Held, x: i32) {
        let s = Scale(self.scale);
        let (widths, least): (Vec<i32>, Vec<i32>) = held.columns.iter().map(|&(_, w, least)| (w, s.px(least))).unzip();
        let widths = moved(&widths, &least, held.edge, x - held.from);
        let kept = held.columns.iter().zip(widths).map(|(&(name, ..), w)| (name.to_string(), w as f32 / s.0));
        self.columns_of(held.games).widths.extend(kept);
    }

    pub(crate) fn columns_released(&mut self, held: &Held) {
        self.save_columns(held.games);
    }

    pub(crate) fn columns_menu(&mut self, games: bool) {
        self.ui.overlay = Some(Overlay::Menu(Menu::new(self.mouse, menu_items(&self.ui, games))));
    }

    /// A tick of the menu: the column shown or hidden, the menu still open. A list sorted by a column that goes is no longer sorted
    /// by it, since nothing would show it: the queue's rows stay where they are, Compiled Games goes back to the names.
    pub(crate) fn column_ticked(&mut self, games: bool, name: &'static str) {
        let own = self.columns_of(games);
        if !own.hidden.remove(name) {
            own.hidden.insert(name.to_string());
            if games && self.ui.games.sort.is_some_and(|(column, _)| column.name() == name) {
                self.ui.games.sort = None;
                self.refilter_games();
            } else if !games && self.ui.queue.sort.is_some_and(|(column, _)| column.name() == name) {
                self.ui.queue.sort = None;
            }
        }
        self.save_columns(games);
        let items = menu_items(&self.ui, games);
        if let Some(Overlay::Menu(menu)) = &mut self.ui.overlay {
            menu.items = items;
        }
        self.redraw();
    }

    pub(crate) fn columns_reset(&mut self, games: bool) {
        *self.columns_of(games) = Own::default();
        self.save_columns(games);
    }

    /// What the pointer resting on a caption says: the column's whole name, and where to choose the columns.
    pub(crate) fn column_tip(&self, games: bool, index: usize) -> Option<String> {
        let words = if games { self.layout.games.as_ref()?.columns.get(index)?.0.words() } else { self.layout.columns.get(index)?.0.words() };
        Some(format!("{}\n{}", self.ui.tr(words), self.ui.tr("tip_columns")))
    }

    fn columns_of(&mut self, games: bool) -> &mut Own {
        if games { &mut self.ui.games.columns } else { &mut self.ui.queue_columns }
    }

    fn save_columns(&mut self, games: bool) {
        let own = self.columns_of(games).json();
        let key = if games { "games_columns" } else { "queue_columns" };
        self.request("preferences", obj([("values", obj([(key, own)]))]), Pending::Ignore);
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::games::GCol;
    use crate::model::Column;

    fn own(json: &str) -> Own {
        Own::read::<Column>(&Json::parse(json).unwrap())
    }

    #[test]
    fn two_neighbours_share_their_width_and_none_goes_under_its_least() {
        let least = [10, 20, 10];
        assert_eq!(moved(&[100, 50, 30], &least, 0, 20), vec![120, 30, 30]);
        assert_eq!(moved(&[100, 50, 30], &least, 0, 80), vec![130, 20, 30], "the right one keeps its least");
        assert_eq!(moved(&[100, 50, 30], &least, 0, -200), vec![10, 140, 30], "the left one keeps its least");
        assert_eq!(moved(&[100, 50, 30], &least, 1, 5), vec![100, 55, 25]);
    }

    #[test]
    fn a_width_counts_when_it_reaches_the_columns_least() {
        let wide = |json: &str| own(json).design(Column::System).0;
        assert_eq!(wide(r#"{"widths":{"system":140}}"#), 140.0);
        assert_eq!(wide(r#"{"widths":{"system":35}}"#), Column::System.design().0, "under its least: as designed");
        assert_eq!(wide(r#"{"widths":{"system":59.2}}"#), 60.0, "its least, a pixel's rounding under");
        assert_eq!(wide("null"), Column::System.design().0);
    }

    #[test]
    fn a_column_pulled_to_its_least_stays_there_at_every_scale() {
        fn check<C: ListColumn>() {
            for scale in [1.0f32, 1.1, 1.25, 1.35, 1.5, 1.75, 2.0, 2.25, 3.0] {
                let s = Scale(scale);
                for column in C::ALL {
                    let least = s.px(column.design().2);
                    let mut own = Own::default();
                    // as a drag leaves it, then as the preferences keep it: one decimal
                    own.widths.insert(column.name().into(), least as f32 / scale);
                    assert_eq!(s.px(own.design(*column).0), least, "{} at {scale}", column.name());
                    assert_eq!(s.px(Own::read::<C>(&own.json()).design(*column).0), least, "{} at {scale}, kept", column.name());
                }
            }
        }
        check::<Column>();
        check::<GCol>();
    }

    #[test]
    fn a_list_of_widths_saved_up_to_1_15_6_is_carried_over_by_name() {
        let queue = own("[400,90,110,61,77,28,168]");
        assert_eq!(queue.widths.get("title"), Some(&400.0));
        assert_eq!(queue.design(Column::Status).0, 168.0);
        assert_eq!(queue.design(Column::File), Column::File.design(), "the new column: as designed");
        assert_eq!(queue.shown::<Column>(), Column::ALL, "nothing hidden");
        let games = Own::read::<GCol>(&Json::parse("[36,300,108,72,85,95,190.5]").unwrap());
        assert_eq!((games.design(GCol::Title).0, games.design(GCol::Status).0), (300.0, 190.5));
        assert_eq!(own("[1,2,3]"), Own::default(), "another number of widths: as designed");
        assert_eq!(own("null"), Own::default());
    }

    #[test]
    fn hidden_columns_are_kept_by_name_and_the_games_name_always_stays() {
        let kept = own(r#"{"widths":{"title":300,"later":80},"hidden":["size","title","later"]}"#);
        assert!(!kept.shown::<Column>().contains(&Column::Size));
        assert!(kept.shown::<Column>().contains(&Column::Title));
        assert_eq!(Own::read::<Column>(&kept.json()), kept, "a later version's column too");
        assert!(kept.widths.contains_key("later") && kept.hidden.contains("later"));
    }

    #[test]
    fn the_room_of_a_hidden_column_goes_to_the_stretching_ones() {
        fn check<C: ListColumn + std::fmt::Debug>(room: f32) {
            for scale in [1.0f32, 1.25, 1.5, 2.0] {
                let s = Scale(scale);
                let room = s.px(room);
                // each column alone hidden, then everything but the game's name
                let mut sets: Vec<Vec<C>> = C::ALL.iter().filter(|column| column.name() != TITLE).map(|column| vec![*column]).collect();
                sets.push(sets.concat());
                for hidden in sets {
                    let own = Own { hidden: hidden.iter().map(|column| column.name().to_string()).collect(), ..Own::default() };
                    let placed = own.place::<C>(room, s);
                    assert_eq!(placed.len() + hidden.len(), C::ALL.len());
                    assert_eq!(placed.iter().map(|(_, _, w)| w).sum::<i32>(), room, "the list is filled, never more: without {hidden:?} at {scale}");
                    for (column, _, w) in placed {
                        assert!(w >= s.px(column.design().2), "{column:?} under its least, without {hidden:?} at {scale}");
                    }
                }
            }
        }
        // the lists of the smallest window and of the first one
        for room in [860.0, 934.0] {
            check::<Column>(room);
        }
        for room in [620.0, 800.0] {
            check::<GCol>(room);
        }
    }

    #[test]
    fn the_core_goes_first_where_the_titles_need_the_room_and_the_players_choices_stay() {
        // widths and hidden columns saved before this one was there
        let kept = r#"{"widths":{"title":310,"version":90},"hidden":["hints"]}"#;
        let own = Own::read::<GCol>(&Json::parse(kept).unwrap());
        assert_eq!((own.design(GCol::Title).0, own.design(GCol::Version).0, own.shown::<GCol>().contains(&GCol::Hints)), (310.0, 90.0, false));
        assert!(own.shown::<GCol>().contains(&GCol::Core), "the new column is shown");
        assert_eq!(own.json().to_string(), Json::parse(kept).unwrap().to_string(), "nothing is written of it");
        for scale in [1.0f32, 1.25, 1.5, 2.0] {
            let s = Scale(scale);
            let names = |room: f32, spare: &[&str]| Own::default().sparing::<GCol>(spare, s.px(room), s).iter().map(|(column, _, _)| column.name()).collect::<Vec<_>>();
            assert_eq!(names(760.0, &["core"])[..4], ["favorite", "title", "system", "core"], "after the machine");
            let least = names(560.0, &["core"]);
            assert_eq!((least.len(), least.contains(&"core")), (GCol::ALL.len() - 1, false), "today's style: the core alone goes");
            let placed = Own::default().sparing::<GCol>(&["core"], s.px(560.0), s);
            assert_eq!(placed.iter().map(|(_, _, w)| w).sum::<i32>(), s.px(560.0));
            assert!(placed.iter().all(|(column, _, w)| *w >= s.px(column.design().2)));
        }
    }

    #[test]
    fn a_right_click_on_the_captions_shows_and_hides_columns() {
        let Some(mut app) = App::for_tests() else { return };
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        app.text = Some(crate::text::Text::load(&assets, false).unwrap());
        let ticked = |app: &App| match &app.ui.overlay {
            Some(Overlay::Menu(menu)) => menu.items.iter().filter(|item| matches!(item, Item::Check { checked: true, .. })).count(),
            _ => 0,
        };
        app.ui.queue.sort = Some((Column::Size, true));
        app.columns_menu(false);
        assert_eq!(ticked(&app), Column::ALL.len());
        app.column_ticked(false, "file");
        assert_eq!((ticked(&app), app.ui.queue.sort), (Column::ALL.len() - 1, Some((Column::Size, true))), "the menu stays, the order too");
        app.column_ticked(false, "size");
        assert!(app.ui.queue.sort.is_none(), "no order by a column nobody sees");
        app.column_ticked(false, "file");
        assert_eq!(app.ui.queue_columns.hidden.iter().map(String::as_str).collect::<Vec<_>>(), ["size"]);
        assert_eq!(app.ui.games.columns, Own::default(), "the other list keeps its own");
        app.columns_reset(false);
        assert_eq!(app.ui.queue_columns, Own::default());
        app.ui.games.sort = Some((GCol::Hints, false));
        app.columns_menu(true);
        app.column_ticked(true, "hints");
        assert!(app.ui.games.sort.is_none());
        assert_eq!(ticked(&app), GCol::ALL.len() - 1);
    }

    #[test]
    fn an_edge_is_found_near_the_line_between_two_columns() {
        let columns = [(0, 100), (100, 50), (150, 30)];
        assert_eq!(edge_at(&columns, 10, 110, 4), Some(0));
        assert_eq!(edge_at(&columns, 10, 163, 4), Some(1));
        assert_eq!(edge_at(&columns, 10, 130, 4), None);
        assert_eq!(edge_at(&columns, 10, 190, 4), None, "the last column's right side is no edge");
    }
}
