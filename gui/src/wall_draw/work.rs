//! What goes on while the player is in the front-end: a conversion or a reconversion (progress.rs) and what the strip of the other pages says
//! (`Ui::strip_line`), on one slim line over the details line. The wall is that much less high, so no cover is under it; nothing runs, no line. In both
//! styles: until 30 December 2026 a job was seen from every page but this one.

use super::*;
use crate::i18n::Arg;
use crate::modern::kit::hair;
use crate::modern::pictures::Thin;
use crate::strip::Fill;

const HEIGHT: f32 = 26.0;
/// The widest a piece is, and its bar.
const WIDEST: f32 = 620.0;
const BAR: f32 = 260.0;

/// One of the two things the line can say, ready to be drawn.
#[derive(Clone, Debug, Default)]
pub struct Piece {
    pub rect: Rect,
    words: String,
    figures: String,
    /// How far it is, and how far without its failures; None: not known.
    share: Option<(f32, f32)>,
    /// Something goes along the bar: its share is not known, or can stand still a while.
    moving: bool,
    failed: bool,
    /// How many others go on behind it.
    more: usize,
    /// Its ×, and whether its words open « My phone ».
    pub stop: Option<Rect>,
    pub phone: bool,
}

/// `short`: without the time left, where the line has two things to say in a narrow window.
fn conversion(ui: &Ui, short: bool) -> Option<Piece> {
    let said = crate::progress::said(ui).filter(|_| ui.converting)?;
    let words = ui.strings.f("games_converting", &[("done", Arg::S(said.done)), ("total", Arg::S(said.total))]);
    let words = if ui.paused { format!("{} · {words}", ui.tr(if ui.held { "paused_word" } else { "pausing_word" })) } else { words };
    let figures = [Some(said.percent), said.time.filter(|_| !short)].into_iter().flatten().collect::<Vec<_>>().join(" · ");
    Some(Piece { words, figures, share: Some((said.share, said.good)), ..Piece::default() })
}

fn transfer(ui: &Ui) -> Option<Piece> {
    let line = ui.strip_line()?;
    let share = match line.fill {
        Fill::Share(share) | Fill::ShareMoving(share) => Some(ui.strip.drawn(share)),
        Fill::Moving | Fill::Failed => None,
    };
    let figures = if line.figures.is_empty() { share.map(|share| format!("{} %", (share * 100.0) as i32)).unwrap_or_default() } else { line.figures };
    Some(Piece { words: line.text, figures, share: share.map(|share| (share, share)), moving: matches!(line.fill, Fill::Moving | Fill::ShareMoving(_)), failed: line.fill == Fill::Failed,
                 more: line.more, stop: line.stoppable.then(Rect::default), phone: line.opens == Some(crate::strip::Opens::Phone), ..Piece::default() })
}

/// The row over the details line and what it says; None: nothing runs.
pub(super) fn layout(ui: &Ui, z: &Sizes, details: Rect) -> Option<(Rect, Vec<Piece>)> {
    let mut pieces: Vec<Piece> = conversion(ui, details.w < z.cx(900.0) && ui.strip.shown().is_some()).into_iter().chain(transfer(ui)).collect();
    if pieces.is_empty() {
        return None;
    }
    let row = Rect::new(details.x, details.y - z.cx(HEIGHT), details.w, z.cx(HEIGHT));
    let (margin, apart) = (z.cx(16.0), z.cx(28.0));
    let count = pieces.len() as i32;
    let width = ((row.w - 2 * margin - (count - 1) * apart) / count).min(z.cx(WIDEST));
    let mut x = row.x + margin;
    for piece in &mut pieces {
        piece.rect = Rect::new(x, row.y, width, row.h);
        x += width + apart;
        let side = z.cx(20.0);
        piece.stop = piece.stop.map(|_| Rect::new(piece.rect.right() - side, row.y + (row.h - side) / 2, side, side));
    }
    Some((row, pieces))
}

pub(super) fn paint(ui: &Ui, row: Rect, pieces: &[Piece], z: &Sizes, p: &mut Paint) {
    let t = p.tones();
    p.c.fill(row, t.window);
    p.c.fill(Rect::new(row.x, row.y, row.w, hair(p.s)), t.line);
    // the foot's own edge would cut the line from it: both are one ground
    p.c.fill(Rect::new(row.x, row.bottom(), row.w, hair(p.s)), t.bar_faint);
    for piece in pieces {
        paint_piece(ui, piece, z, p);
    }
}

fn paint_piece(ui: &Ui, piece: &Piece, z: &Sizes, p: &mut Paint) {
    let t = p.tones();
    let (rect, middle, gap) = (piece.rect, piece.rect.y + piece.rect.h / 2, z.cx(10.0));
    let mut right = rect.right();
    if let Some(cross) = piece.stop {
        let lit = hovered(ui, Tool::WorkStop);
        if lit {
            p.c.round_rect(cross, z.cx(6.0), t.control);
        }
        p.thin(Thin::Cross, if lit { t.text } else { t.muted }, 15.0 * z.bars, cross.centre());
        right = cross.x - z.cx(6.0);
    }
    let style = z.details().0;
    let high = p.text.line_height(style);
    let y = middle - high / 2 - hair(p.s);
    if piece.more > 0 {
        let (words, small) = (format!("+{}", piece.more), z.key());
        let (w, h) = (p.text.width(&words, small) + z.cx(12.0), p.text.line_height(small));
        let pill = Rect::new(right - w, middle - h / 2, w, h);
        p.c.round_rect(pill, h / 2, t.soft);
        p.text_centred(pill, &words, small, t.accent);
        right -= w + gap;
    }
    // the words, the bar beside them, then its figures; a long sentence leaves the bar a sixth of the line, the figures are never cut
    let figures = p.text.width(&piece.figures, style);
    let counted = if figures == 0 { 0 } else { figures + gap };
    let room = (right - rect.x - counted).max(0);
    let wanted = p.text.width(&piece.words, style);
    let most = z.cx(BAR).min(room / 2);
    let bar = if piece.failed { 0 } else { (room - wanted - gap).clamp((room / 6).min(most), most) };
    let words = p.text.elide(&piece.words, (room - bar - if bar > 0 { gap } else { 0 }).max(0), style);
    let ink = if piece.failed { t.error } else if piece.phone && hovered(ui, Tool::WorkPhone) { t.text } else { t.muted };
    let said = p.text.draw(p.c, &words, rect.x, y, style, ink);
    if bar == 0 {
        return;
    }
    let track = Rect::new(rect.x + said + gap, middle - z.cx(5.0) / 2, bar, z.cx(5.0));
    let (done, good) = piece.share.unwrap_or_default();
    if piece.moving {
        p.track(track, 0.0, 0.0);
        p.going(track, piece.share.is_some(), ui.clock.elapsed().as_secs_f32());
        if done > 0.0 {
            let w = ((track.w as f32 * done).round() as i32).max(track.h);
            p.c.round_rect(Rect::new(track.x, track.y, w, track.h), track.h / 2, t.accent);
        }
    } else {
        p.track(track, good, done);
    }
    p.text.draw(p.c, &piece.figures, track.right() + gap, y, style, t.text);
}
