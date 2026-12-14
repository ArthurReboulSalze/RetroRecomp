//! The names that move (name_looks.rs), in the corner of the header or in the leaderboard: their next frame is their letters drawn
//! again over the window as it stands. A name moves while the pointer is over it, from its start, as the portrait does (Arthur,
//! 14 December 2026); the others are at rest. Nothing moves while the window is not in front or is minimised, nor behind a panel.

use std::num::NonZeroU32;
use std::time::{Duration, Instant};

use crate::app::{App, Ui};
use crate::gfx::{Canvas, Rect};
use crate::name_looks::{LiveName, FRAME_MS};

/// Between two frames where each one draws the whole window.
const WHOLE_MS: u64 = 150;

/// The names that can move on view: the leaderboard's while it is open, else the corner's. None under anything that stands over them.
pub fn on_view(ui: &mut Ui) -> Option<&mut Vec<LiveName>> {
    if ui.wall.open || ui.mp.modal() || ui.mp.popup && ui.mp.open || ui.overlay.is_some() || ui.covers.is_some() || ui.memory.is_some() || !ui.extras.panels.is_empty() {
        return None;
    }
    let live = match &mut ui.board {
        Some(board) => board.live.get_mut(),
        None => &mut ui.names.corner,
    };
    (!live.is_empty()).then_some(live)
}

impl App {
    /// Asks for the names' next frame when it is due, and says when the one after is.
    pub(crate) fn names_tick(&mut self) -> Option<Instant> {
        let seen = self.ui.wall.focused_window && !self.window.as_ref()?.is_minimized().unwrap_or(false);
        let over = if seen { under(&mut self.ui, self.mouse) } else { None };
        if over != self.ui.names.over.map(|(rect, _)| rect) {
            // the name left goes back to rest, with the whole window
            if self.ui.names.over.is_some() {
                self.redraw();
            }
            self.ui.names.over = over.map(|rect| (rect, Instant::now()));
            self.names_next = None;
        }
        over?;
        let (now, step) = (Instant::now(), Duration::from_millis(if self.names_whole { WHOLE_MS } else { FRAME_MS }));
        let due = self.names_next.unwrap_or(now + step);
        if due > now {
            self.names_next = Some(due);
            return Some(due);
        }
        self.names_frame.set(true);
        self.window.as_ref()?.request_redraw();
        self.names_next = Some(now + step);
        self.names_next
    }

    /// One frame of the names alone. False when the last picture is not there any more: the whole window is then drawn.
    pub(crate) fn paint_names(&mut self) -> bool {
        let (Some(window), Some(surface)) = (&self.window, &mut self.surface) else { return false };
        let size = window.inner_size();
        let dimensions = (size.width as i32, size.height as i32);
        if dimensions != self.layout.size {
            return false;
        }
        let Ok(mut buffer) = surface.buffer_mut() else { return false };
        self.names_whole = buffer.age() != 1;
        if self.names_whole || buffer.len() != (dimensions.0 * dimensions.1) as usize {
            return false;
        }
        let places = frame(&mut self.ui, &mut Canvas::new(&mut buffer, dimensions.0, dimensions.1));
        let damage: Vec<softbuffer::Rect> = places.into_iter().filter_map(|place| Some(softbuffer::Rect {
            x: place.x as u32, y: place.y as u32, width: NonZeroU32::new(place.w as u32)?, height: NonZeroU32::new(place.h as u32)?,
        })).collect();
        damage.is_empty() || buffer.present_with_damage(&damage).is_ok()
    }
}

/// The box of the name under the pointer, when its style moves.
pub fn under(ui: &mut Ui, (x, y): (i32, i32)) -> Option<Rect> {
    on_view(ui)?.iter().map(|name| name.rect).find(|rect| rect.contains(x, y))
}

/// The names that move, each at this moment: the boxes that changed.
pub fn frame(ui: &mut Ui, c: &mut Canvas) -> Vec<Rect> {
    let clock = ui.names.clock();
    on_view(ui).map_or(Vec::new(), |live| live.iter_mut().filter_map(|name| name.frame(c, clock.of(name.rect)?)).collect())
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::json::Json;
    use crate::name_looks::NameStyle;
    use crate::paint::{Paint, Scale};
    use crate::text::Text;

    const SIZE: (i32, i32) = (1120, 940);

    /// The whole window, its names stopped at `seconds`.
    fn window(ui: &mut Ui, text: &mut Text, seconds: f32) -> Vec<u32> {
        ui.names.frozen = Some(seconds);
        let layout = crate::view::layout(ui, text, Scale(1.0), SIZE);
        let mut pixels = vec![0u32; (SIZE.0 * SIZE.1) as usize];
        let mut canvas = Canvas::new(&mut pixels, SIZE.0, SIZE.1);
        let pal = ui.pal;
        crate::view::paint(ui, &layout, &mut Paint { c: &mut canvas, text, icons: &mut Default::default(), pal, s: Scale(1.0) });
        pixels
    }

    #[test]
    fn a_frame_of_the_names_is_the_window_drawn_whole_at_that_moment() {
        let assets = std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets");
        let mut text = Text::load(&assets, false).unwrap();
        let mut ui = Ui::new();
        ui.ready = true;
        ui.player.signed = true;
        ui.player.name = "Arthur".into();
        let style = NameStyle::from_json(&Json::parse(r#"{"style":"sparkle","look":"molten"}"#).unwrap());
        ui.player.looks.name_style = style;
        for board in [false, true] {
            if board {
                let mut open = crate::board::Board::new(&assets);
                let entries: Vec<String> = (1..=12).map(|rank| format!(r#"{{"rank":{rank},"name":"Player {rank}","total":{},"looks":{{"name_style":{{"style":"gold","look":"{}"}}}}}}"#,
                    1000 - rank, crate::name_looks::SHOP[rank - 1 - rank / 12])).collect();
                let event = Json::parse(&format!(r#"{{"ticket":0,"kind":"board","entries":[{}]}}"#, entries.join(","))).unwrap();
                assert!(open.take(&event, &ui.strings, "en"));
                open.settle();
                ui.board = Some(open);
            }
            let mut pixels = window(&mut ui, &mut text, 0.5);
            let before = pixels.clone();
            ui.names.frozen = Some(2.3);
            let places = frame(&mut ui, &mut Canvas::new(&mut pixels, SIZE.0, SIZE.1));
            assert!(if board { places.len() >= 3 } else { places.len() == 1 }, "{} names move", places.len());
            assert!(pixels != before);
            let whole = window(&mut ui, &mut text, 2.3);
            // the corner under the board's veil stays as the board found it: the board's own names alone move
            let differs = (0..pixels.len()).filter(|&at| pixels[at] != whole[at]).map(|at| (at as i32 % SIZE.0, at as i32 / SIZE.0)).collect::<Vec<_>>();
            assert!(differs.iter().all(|&(_, y)| board && y < 80), "{:?}", differs.first());
        }
    }

    #[test]
    fn nothing_moves_under_what_stands_over_it() {
        let mut text = Text::load(&std::path::Path::new(env!("CARGO_MANIFEST_DIR")).join("../assets"), false).unwrap();
        let mut ui = Ui::new();
        ui.ready = true;
        ui.player.signed = true;
        ui.player.name = "Arthur".into();
        ui.player.looks.name_style = NameStyle::from_json(&Json::parse(r#"{"style":"gold","look":"scanline"}"#).unwrap());
        window(&mut ui, &mut text, 0.0);
        assert!(on_view(&mut ui).is_none(), "a style that is still asks for no frame");
        ui.player.looks.name_style = NameStyle::from_json(&Json::parse(r#"{"style":"gold","look":"starfield"}"#).unwrap());
        window(&mut ui, &mut text, 0.0);
        let place = on_view(&mut ui).expect("it can move")[0].rect;
        assert!(under(&mut ui, (place.x - 1, place.y)).is_none() && under(&mut ui, place.centre()) == Some(place), "under the pointer only");
        (ui.names.frozen, ui.names.over) = (None, None);
        let mut pixels = vec![0u32; (SIZE.0 * SIZE.1) as usize];
        assert!(frame(&mut ui, &mut Canvas::new(&mut pixels, SIZE.0, SIZE.1)).is_empty(), "at rest, no frame");
        ui.wall.open = true;
        assert!(on_view(&mut ui).is_none(), "the front-end has no corner");
        ui.wall.open = false;
        ui.player.signed = false;
        window(&mut ui, &mut text, 0.0);
        assert!(on_view(&mut ui).is_none(), "signed out");
    }
}
