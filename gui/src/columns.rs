//! The lists' columns resized by hand (a player's remark of 15 December 2026: the Tk window let him, the Rust one did not): the edge
//! between two columns is dragged, the two share their width, and the widths are kept in the preferences (`queue_columns`,
//! `games_columns`), in design pixels. Double-click on an edge: the widths as designed.

use crate::app::{App, Drag, Pending};
use crate::json::{obj, Json};
use crate::paint::Scale;

/// How near an edge the pointer must be: a sixth of the caption row, at least 3 pixels.
pub fn near(heading_h: i32) -> i32 {
    (heading_h / 6).max(3)
}

/// The design widths of a list's columns: the player's own when they fit the list, else the list's. One pulled to its least is kept
/// in whole pixels, so a little under it once divided by the scale (81 pixels at 125 % for a least of 65: 64.8): it is its least.
pub fn design(own: &[f32], list: &[(f32, bool, f32)]) -> Vec<(f32, bool, f32)> {
    if own.len() != list.len() {
        return list.to_vec();
    }
    list.iter().zip(own).map(|(&(w, stretch, least), &mine)| (if mine.is_finite() && mine > least - 1.0 { mine.max(least) } else { w }, stretch, least)).collect()
}

/// The queue's widths as saved: those of a list without the File column (before 23 December 2026) keep theirs, File taking its designed one.
pub fn queue_widths(mut own: Vec<f32>) -> Vec<f32> {
    use crate::model::{Column, COLUMNS};
    if let Some(at) = COLUMNS.iter().position(|column| *column == Column::File).filter(|_| own.len() + 1 == COLUMNS.len()) {
        own.insert(at, Column::File.caption().1 as f32);
    }
    own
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

/// What a drag holds: which list, the edge, where it started, the widths then.
#[derive(Clone, Debug)]
pub struct Held {
    pub games: bool,
    pub edge: usize,
    pub from: i32,
    pub widths: Vec<i32>,
}

impl App {
    fn list_columns(&self, games: bool) -> (Vec<(i32, i32)>, Vec<f32>) {
        if games {
            let columns = self.layout.games.as_ref().map(|l| l.columns.iter().map(|&(_, at, w)| (at, w)).collect()).unwrap_or_default();
            (columns, crate::games::GCOLUMNS.iter().map(|&(.., least)| least).collect())
        } else {
            let least = crate::model::COLUMNS.iter().map(|column| crate::view::least_width(*column)).collect();
            (self.layout.columns.iter().map(|&(_, at, w)| (at, w)).collect(), least)
        }
    }

    /// A press on an edge: the drag starts; a second press soon after on the same edge puts the designed widths back.
    pub(crate) fn columns_pressed(&mut self, games: bool, edge: usize, x: i32) {
        let now = std::time::Instant::now();
        if self.columns_click.is_some_and(|(was, at)| was == (games, edge) && now.duration_since(at).as_millis() < 450) {
            self.columns_click = None;
            *self.widths_of(games) = Vec::new();
            self.save_columns(games);
            return;
        }
        self.columns_click = Some(((games, edge), now));
        let widths = self.list_columns(games).0.iter().map(|&(_, w)| w).collect();
        self.drag = Some(Drag::Columns(Held { games, edge, from: x, widths }));
    }

    pub(crate) fn columns_moved(&mut self, held: &Held, x: i32) {
        let s = Scale(self.scale);
        let least: Vec<i32> = self.list_columns(held.games).1.iter().map(|w| s.px(*w)).collect();
        let widths = moved(&held.widths, &least, held.edge, x - held.from);
        *self.widths_of(held.games) = widths.iter().map(|w| *w as f32 / self.scale).collect();
    }

    pub(crate) fn columns_released(&mut self, held: &Held) {
        self.save_columns(held.games);
    }

    fn widths_of(&mut self, games: bool) -> &mut Vec<f32> {
        if games { &mut self.ui.games.widths } else { &mut self.ui.queue_widths }
    }

    fn save_columns(&mut self, games: bool) {
        let widths: Vec<Json> = self.widths_of(games).iter().map(|w| Json::Num((*w as f64 * 10.0).round() / 10.0)).collect();
        let key = if games { "games_columns" } else { "queue_columns" };
        self.request("preferences", obj([("values", obj([(key, Json::Arr(widths))]))]), Pending::Ignore);
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn two_neighbours_share_their_width_and_none_goes_under_its_least() {
        let least = [10, 20, 10];
        assert_eq!(moved(&[100, 50, 30], &least, 0, 20), vec![120, 30, 30]);
        assert_eq!(moved(&[100, 50, 30], &least, 0, 80), vec![130, 20, 30], "the right one keeps its least");
        assert_eq!(moved(&[100, 50, 30], &least, 0, -200), vec![10, 140, 30], "the left one keeps its least");
        assert_eq!(moved(&[100, 50, 30], &least, 1, 5), vec![100, 55, 25]);
    }

    #[test]
    fn the_players_widths_count_only_when_they_fit_the_list() {
        let list = [(100.0, true, 60.0), (50.0, false, 40.0)];
        assert_eq!(design(&[], &list), list.to_vec());
        assert_eq!(design(&[120.0, 35.0], &list), vec![(120.0, true, 60.0), (50.0, false, 40.0)], "35 is under its least");
        assert_eq!(design(&[120.0, 39.2], &list), vec![(120.0, true, 60.0), (40.0, false, 40.0)], "its least, a pixel's rounding under");
        assert_eq!(design(&[1.0, 2.0, 3.0], &list), list.to_vec(), "another number of columns: the list's");
    }

    #[test]
    fn a_column_pulled_to_its_least_stays_there_at_every_scale() {
        let lists: [Vec<(f32, bool, f32)>; 2] = [
            crate::games::GCOLUMNS.iter().map(|&(_, _, w, stretch, least)| (w, stretch, least)).collect(),
            crate::model::COLUMNS.iter().map(|column| (column.caption().1 as f32, column.caption().2, crate::view::least_width(*column))).collect()];
        for list in lists {
            for scale in [1.0f32, 1.1, 1.25, 1.35, 1.5, 1.75, 2.0, 2.25, 3.0] {
                let s = Scale(scale);
                let least: Vec<i32> = list.iter().map(|(_, _, least)| s.px(*least)).collect();
                for index in 0..list.len() {
                    let mut own: Vec<f32> = list.iter().map(|(w, _, _)| *w).collect();
                    // as a drag leaves it, then as the preferences keep it: one decimal
                    for kept in [least[index] as f32 / scale, (least[index] as f32 / scale * 10.0).round() / 10.0] {
                        own[index] = kept;
                        assert_eq!(s.px(design(&own, &list)[index].0), least[index], "column {index} at {scale}");
                    }
                }
            }
        }
    }

    #[test]
    fn the_widths_saved_before_the_path_column_are_kept() {
        let list: Vec<(f32, bool, f32)> = crate::model::COLUMNS.iter()
            .map(|column| (column.caption().1 as f32, column.caption().2, crate::view::least_width(*column))).collect();
        let old = vec![400.0, 90.0, 110.0, 61.0, 77.0, 28.0, 168.0];
        let own = queue_widths(old.clone());
        let at = crate::model::COLUMNS.iter().position(|column| *column == crate::model::Column::File).unwrap();
        let (mut kept, path) = (design(&own, &list).iter().map(|(w, _, _)| *w).collect::<Vec<_>>(), list[at].0);
        assert_eq!(kept.remove(at), path);
        assert_eq!(kept, old);
        assert_eq!(queue_widths(own.clone()), own, "eight widths: as saved");
        assert!(queue_widths(Vec::new()).is_empty(), "none: the designed ones");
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
