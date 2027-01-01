//! What goes on while the player is in the front-end: a conversion or a reconversion (progress.rs), or what else the program is busy with (doing.rs),
//! and what the strip of the other pages says (`Ui::strip_line`), on one slim line over the details line, two where it is too narrow for both. The wall is that much less high, so no cover is under it; nothing runs, no line. In both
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
/// The shortest bar two things side by side leave each other, and how thick one is.
const LEAST_BAR: f32 = 40.0;
const TRACK: f32 = 5.0;
/// The room of a ×, and between the words, the bar and the figures.
const CROSS: f32 = 20.0;
const GAP: f32 = 10.0;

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
    /// A sentence alone: no bar.
    silent: bool,
    /// How many others go on behind it.
    more: usize,
    /// Its ×, and whether its words open « My phone ».
    pub stop: Option<Rect>,
    pub phone: bool,
    /// It is the scan's: its × is Tool::ScanStop.
    pub scan: bool,
}

#[cfg(test)]
impl Piece {
    /// Its words and its figures.
    pub(super) fn said(&self) -> (&str, &str) {
        (&self.words, &self.figures)
    }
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

/// What goes on besides (doing.rs: a deletion, box art written, ROMs read...), where no conversion runs: the front-end asks for some of it itself.
fn silent(ui: &Ui) -> Option<Piece> {
    let doing = ui.doing()?;
    Some(Piece { words: doing.words, share: doing.share.map(|share| (share, share)), moving: doing.turns, ..Piece::default() })
}

/// The scan the player asked, then what it found (scan.rs), until its × or another scan.
fn scan(ui: &Ui) -> Option<Piece> {
    let scan = ui.games.scan.as_ref().filter(|scan| scan.shown())?;
    let said = ui.scan_words(scan);
    if let Some(end) = &scan.end {
        let words = if said.place.is_empty() { said.title } else { format!("{} · {}", said.title, said.place) };
        return Some(Piece { words, silent: true, failed: end.failed, stop: Some(Rect::default()), scan: true, ..Piece::default() });
    }
    let words = [said.title, said.found].join(" · ");
    Some(Piece { words, figures: said.figures, share: scan.share().map(|share| (share, share)), moving: scan.share().is_none(), stop: Some(Rect::default()), scan: true, ..Piece::default() })
}

/// The line says what `Ui::doing` does: while it turns, the front-end draws again for it (App::wall_period).
pub fn says_doing(ui: &Ui) -> bool {
    conversion(ui, true).is_none() && ui.doing().is_some()
}

/// The room at the end of a piece for its × and its « +N ».
fn tail(text: &mut Text, piece: &Piece, z: &Sizes) -> (i32, i32) {
    let cross = if piece.stop.is_some() { z.cx(CROSS) + z.cx(6.0) } else { 0 };
    let pill = if piece.more > 0 { text.width(&format!("+{}", piece.more), z.key()) + z.cx(12.0) } else { 0 };
    (cross, pill)
}

/// The width a piece needs to say its words whole, beside a bar that still reads as one and its figures.
fn need(text: &mut Text, piece: &Piece, z: &Sizes) -> i32 {
    let (style, gap) = (z.details().0, z.cx(GAP));
    let after = |width: i32| if width > 0 { gap + width } else { 0 };
    let (cross, pill) = tail(text, piece, z);
    text.width(&piece.words, style) + after(if piece.failed || piece.silent { 0 } else { z.cx(LEAST_BAR) }) + after(text.width(&piece.figures, style)) + after(pill) + cross
}

/// How many lines the pieces take.
pub(super) fn lines(pieces: &[Piece]) -> usize {
    pieces.first().zip(pieces.last()).map_or(0, |(first, last)| if first.rect.y == last.rect.y { 1 } else { pieces.len() })
}

/// The row over the details line and what it says; None: nothing runs. Two things stand side by side where both can say what they are, else one over the
/// other (upright, « Kirby's Dream Land for the phone » was « K… », and a line that does not say what runs says nothing).
pub(super) fn layout(ui: &Ui, text: &mut Text, z: &Sizes, details: Rect) -> Option<(Rect, Vec<Piece>)> {
    let short = details.w < z.cx(900.0) && ui.strip.shown().is_some();
    let mut pieces: Vec<Piece> = conversion(ui, short).or_else(|| silent(ui)).into_iter().chain(scan(ui)).chain(transfer(ui)).collect();
    if pieces.is_empty() {
        return None;
    }
    let (margin, apart, high) = (z.cx(16.0), z.cx(28.0), z.cx(HEIGHT));
    let (whole, count) = (details.w - 2 * margin, pieces.len() as i32);
    let mut width = ((whole - (count - 1) * apart) / count).min(z.cx(WIDEST));
    let stacked = count > 1 && pieces.iter().any(|piece| need(text, piece, z) > width);
    if stacked {
        width = whole.min(z.cx(WIDEST));
        // a line of its own has room for the time left
        if let Some(long) = conversion(ui, false).filter(|long| short && need(text, long, z) <= width) {
            pieces[0] = long;
        }
    }
    let tall = if stacked { count * high } else { high };
    let row = Rect::new(details.x, details.y - tall, details.w, tall);
    for (piece, at) in pieces.iter_mut().zip(0..) {
        piece.rect = if stacked { Rect::new(row.x + margin, row.y + at * high, width, high) } else { Rect::new(row.x + margin + at * (width + apart), row.y, width, high) };
        let side = z.cx(CROSS);
        if piece.silent {
            // a sentence and its ×, together
            piece.rect.w = need(text, piece, z).min(width);
        }
        piece.stop = piece.stop.map(|_| Rect::new(piece.rect.right() - side, piece.rect.y + (high - side) / 2, side, side));
    }
    Some((row, pieces))
}

/// How the width of a piece is shared: its words as shown and their width, its bar (0: none), where its figures start, its « +N », and (for the tests) the end of the room for all.
pub(super) struct Shares {
    pub words: String,
    pub said: i32,
    pub bar: i32,
    pub figures: i32,
    #[cfg(test)]
    pub right: i32,
    pub pill: Option<Rect>,
}

pub(super) fn shares(text: &mut Text, piece: &Piece, z: &Sizes) -> Shares {
    let (rect, gap, style) = (piece.rect, z.cx(GAP), z.details().0);
    let (cross, pill) = tail(text, piece, z);
    let mut right = rect.right() - cross;
    let pill = (pill > 0).then(|| {
        let h = text.line_height(z.key());
        let at = Rect::new(right - pill, rect.y + rect.h / 2 - h / 2, pill, h);
        right = at.x - gap;
        at
    });
    // the words, the bar beside them, then the figures; a long sentence leaves the bar a sixth of the line, the figures are never cut
    let figures = text.width(&piece.figures, style);
    let room = (right - rect.x - if figures == 0 { 0 } else { figures + gap }).max(0);
    let most = z.cx(BAR).min(room / 2);
    let bar = if piece.failed || piece.silent { 0 } else { (room - text.width(&piece.words, style) - gap).clamp((room / 6).max(z.cx(LEAST_BAR)).min(most), most) };
    let bar = if bar < z.cx(TRACK) { 0 } else { bar };
    let words = text.elide(&piece.words, (room - bar - if bar > 0 { gap } else { 0 }).max(0), style);
    let said = text.width(&words, style);
    let figures = rect.x + said + gap + if bar > 0 { bar + gap } else { 0 };
    Shares {
        words, said, bar, figures, pill,
        #[cfg(test)]
        right,
    }
}

/// What the row stands on, and today's style's edges round it (« Moderne »'s: modern.rs, `paint_foot_edge`).
pub(super) fn paint_ground(row: Rect, z: &Sizes, p: &mut Paint) {
    let t = p.tones();
    p.c.fill(row, if z.modern { t.page } else { t.window });
}

pub(super) fn paint(ui: &Ui, row: Rect, pieces: &[Piece], z: &Sizes, p: &mut Paint) {
    let t = p.tones();
    if !z.modern {
        p.c.fill(Rect::new(row.x, row.y, row.w, hair(p.s)), t.line);
        // the foot's own edge would cut the line from it: both are one ground
        p.c.fill(Rect::new(row.x, row.bottom(), row.w, hair(p.s)), t.bar_faint);
    }
    for piece in pieces {
        paint_piece(ui, piece, z, p);
    }
}

fn paint_piece(ui: &Ui, piece: &Piece, z: &Sizes, p: &mut Paint) {
    let t = p.tones();
    let (rect, middle) = (piece.rect, piece.rect.y + piece.rect.h / 2);
    if let Some(cross) = piece.stop {
        let lit = hovered(ui, if piece.scan { Tool::ScanStop } else { Tool::WorkStop });
        if lit {
            p.c.round_rect(cross, z.cx(6.0), t.control);
        }
        p.thin(Thin::Cross, if lit { t.text } else { t.muted }, 15.0 * z.bars, cross.centre());
    }
    let shares = shares(p.text, piece, z);
    if let Some(pill) = shares.pill {
        p.c.round_rect(pill, pill.h / 2, t.soft);
        p.text_centred(pill, &format!("+{}", piece.more), z.key(), t.accent);
    }
    let style = z.details().0;
    let y = middle - p.text.line_height(style) / 2 - hair(p.s);
    let ink = if piece.failed { t.error } else if piece.phone && hovered(ui, Tool::WorkPhone) || piece.silent { t.text } else { t.muted };
    p.text.draw(p.c, &shares.words, rect.x, y, style, ink);
    p.text.draw(p.c, &piece.figures, shares.figures, y, style, t.text);
    if shares.bar == 0 {
        return;
    }
    let track = Rect::new(rect.x + shares.said + z.cx(GAP), middle - z.cx(TRACK) / 2, shares.bar, z.cx(TRACK));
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
}
