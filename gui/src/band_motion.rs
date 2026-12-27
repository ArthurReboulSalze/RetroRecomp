//! What the header band's tiles do under the pointer or the keyboard's focus (Arthur, 14 December 2026). No fill: the picture and
//! its word pass to a lighter tint, and the picture plays once, all on one clock and one curve: each gives the same little push
//! while the light passes over it, and plays its own way: RECOMP.'s arrows run, PLAY's triangle slides, a shot is played on
//! FRONT-END's cabinet, MULTI's waves go out. At rest
//! nothing is drawn again: a moving frame redraws its own tile only (App::paint). And the marks at the tiles' foot: the present
//! page's bar slides to the next page, the multiplayer pane's three strokes come out of it, each with a little run-up and a
//! little bounce.

use std::time::{Duration, Instant};

use crate::theme::{mix, Rgb};

/// The four tiles, then the radio sign.
pub const PARTS: usize = 5;
pub const RADIO: usize = 4;
/// One play, the same for all.
pub const PLAY: Duration = Duration::from_millis(440);
/// A lit tile's light rises from its foot row by row, and goes down again (Arthur, 22 December 2026: faster, it was 200 ms).
const TINT: Duration = Duration::from_millis(110);
/// The marks at the tiles' foot, which are drawn again as one part: the present page's bar and the pane's three strokes.
pub const MARKS: usize = PARTS;
/// A mark's way from a place to the next, and how long after a stroke the next one leaves.
const SLIDE: Duration = Duration::from_millis(320);
const AFTER: Duration = Duration::from_millis(60);

#[derive(Clone, Copy, Debug, Default)]
struct Part {
    lit: bool,
    /// The tint when `lit` last changed, and when.
    from: f32,
    since: Option<Instant>,
    started: Option<Instant>,
}

/// What was last aimed at: the tile the bar is under and whether the strokes are out; where the bar was when its tile
/// changed, and when each last changed.
#[derive(Clone, Copy, Debug, Default)]
struct Marks {
    aimed: bool,
    bar: Option<usize>,
    from: f32,
    slid: Option<Instant>,
    strokes: bool,
    turned: Option<Instant>,
    /// A tile the bar is led to before its page opens, and when it is there.
    led: Option<(usize, Instant)>,
}

#[derive(Clone, Debug, Default)]
pub struct Motion {
    parts: [Part; PARTS],
    known: bool,
    marks: Marks,
    /// The previews' clock: one frame of a play.
    pub frozen: Option<Instant>,
}

impl Motion {
    pub fn now(&self) -> Instant {
        self.frozen.unwrap_or_else(Instant::now)
    }

    /// What is lit at `now`: a tile newly lit plays once. One left early ends its play and only its tint goes back, so no
    /// picture ever jumps; one lit again meanwhile goes on.
    pub fn follow(&mut self, lit: [bool; PARTS], now: Instant) {
        for (index, (part, lit)) in self.parts.iter_mut().zip(lit).enumerate() {
            if part.started.is_some_and(|at| now.saturating_duration_since(at) >= PLAY) {
                part.started = None;
            }
            if lit != part.lit {
                part.from = tint(part, now);
                part.lit = lit;
                part.since = Some(now);
                // a radio already on when the window opens says nothing
                if lit && part.started.is_none() && (self.known || index != RADIO) {
                    part.started = Some(now);
                }
            }
        }
        self.known = true;
    }

    /// How far the play is, 0 to 1; None at rest.
    pub fn play(&self, index: usize) -> Option<f64> {
        let at = self.parts[index].started?;
        let part = self.now().saturating_duration_since(at).as_secs_f64() / PLAY.as_secs_f64();
        (part < 1.0).then_some(part)
    }

    /// The tint's way to the lighter one, 0 to 1.
    pub fn tint(&self, index: usize) -> f32 {
        tint(&self.parts[index], self.now())
    }

    /// The parts that must be drawn again for the next frame.
    pub fn moving(&self) -> impl Iterator<Item = usize> + '_ {
        let now = self.now();
        let within = move |since: Option<Instant>, time: Duration| since.is_some_and(|at| now.saturating_duration_since(at) < time);
        let marks = within(self.marks.slid, SLIDE) || within(self.marks.turned, SLIDE + 2 * AFTER);
        (0..PARTS).filter(move |&index| {
            let part = &self.parts[index];
            self.play(index).is_some() || index != RADIO && within(part.since, TINT)
        }).chain(marks.then_some(MARKS))
    }

    /// Where the marks are to be at `now`: the bar under tile `bar` (none on a page without a tile), the strokes out or not. A
    /// bar that changes tile slides there from where it is; one that appears or goes does so at once. Nothing moves at the
    /// first call: the window opens with its marks in place.
    pub fn aim(&mut self, bar: Option<usize>, strokes: bool, now: Instant) {
        let marks = self.marks;
        if marks.aimed && bar != marks.bar {
            let at = self.bar_at(marks.bar, now);
            self.marks.slid = at.zip(bar).map(|_| now);
            self.marks.from = at.map_or(0.0, |(at, _)| at);
        }
        if marks.aimed && strokes != marks.strokes {
            self.marks.turned = Some(now);
        }
        (self.marks.bar, self.marks.strokes, self.marks.aimed) = (bar, strokes, true);
    }

    /// The bar goes to `tile` before the page of that tile opens: the front-end takes the whole window, so its bar would
    /// never be seen to go there (Arthur, 14 December 2026). None: nothing is led any more.
    pub fn lead(&mut self, tile: Option<usize>, now: Instant) {
        self.marks.led = tile.map(|tile| (tile, now + SLIDE));
        if tile.is_some() {
            self.aim(tile, self.marks.strokes, now);
        }
    }

    /// The tile the bar is led to, and when it is there.
    pub fn led(&self) -> Option<(usize, Instant)> {
        self.marks.led
    }

    /// The bar of the page under tile `present`, or of the tile it is led to: where it is, in tiles from the first, and its
    /// length beside the one it has at rest (it stretches a little on its way).
    pub fn bar(&self, present: Option<usize>) -> Option<(f32, f32)> {
        let wanted = self.marks.led.map(|(tile, _)| tile).or(present);
        // a page changed and the next tick has not aimed there yet: the bar stays where it was, then slides (Arthur, 15 December
        // 2026: a frame drawn in between showed the end of the move before the move)
        let shown = if self.marks.aimed && wanted != self.marks.bar { self.marks.bar } else { wanted };
        self.bar_at(shown, self.now())
    }

    fn bar_at(&self, present: Option<usize>, now: Instant) -> Option<(f32, f32)> {
        let to = present?;
        let way = self.marks.slid.filter(|_| self.marks.bar == Some(to))
            .map(|since| now.saturating_duration_since(since).as_secs_f64() / SLIDE.as_secs_f64()).filter(|way| *way < 1.0);
        Some(match way {
            Some(way) => (self.marks.from + (to as f32 - self.marks.from) * spring(way) as f32, 1.0 + 0.35 * swell(way) as f32),
            None => (to as f32, 1.0),
        })
    }

    /// The pane's three strokes, left to right: how far each is from the bar it came out of (0) to its own place (1), a little
    /// before or past them on its way; None for one still in the bar, and for the three when none is out. Opened, the one that
    /// goes the farthest leaves first; folded, the nearest goes back first.
    pub fn strokes(&self, out: bool) -> Option<[Option<f32>; 3]> {
        if self.marks.aimed && out != self.marks.strokes {
            // the pane opened or folded and the next tick has not aimed yet: as they were, until their move starts
            return (!out).then_some([Some(1.0); 3]);
        }
        let passed = self.marks.turned.filter(|_| self.marks.strokes == out).map(|since| self.now().saturating_duration_since(since));
        let ways = [0u32, 1, 2].map(|index| {
            let Some(passed) = passed else { return out.then_some(1.0) };
            let wait = AFTER * if out { 2 - index } else { index };
            let way = (passed.saturating_sub(wait).as_secs_f64() / SLIDE.as_secs_f64()).min(1.0);
            match out {
                true => (passed > wait).then(|| spring(way) as f32),
                false => (way < 1.0).then(|| 1.0 - spring(way) as f32),
            }
        });
        ways.iter().any(Option::is_some).then_some(ways)
    }
}

fn tint(part: &Part, now: Instant) -> f32 {
    let to = if part.lit { 1.0 } else { 0.0 };
    let Some(since) = part.since else { return to };
    let way = smooth((now.saturating_duration_since(since).as_secs_f64() / TINT.as_secs_f64()).min(1.0)) as f32;
    part.from + (to - part.from) * way
}

/// The one curve: still at both ends, no bounce.
pub fn smooth(t: f64) -> f64 {
    t * t * t * (t * (t * 6.0 - 15.0) + 10.0)
}

/// The marks' curve (Arthur, 14 December 2026): a little back to take a run, fast, a little past the end and back to it. Very
/// light: a twentieth of the way each side.
pub fn spring(t: f64) -> f64 {
    const BACK: f64 = 1.1 * 1.525;
    let t = t.clamp(0.0, 1.0);
    if t < 0.5 {
        let u = 2.0 * t;
        u * u * ((BACK + 1.0) * u - BACK) / 2.0
    } else {
        let u = 2.0 * t - 2.0;
        (u * u * ((BACK + 1.0) * u + BACK) + 2.0) / 2.0
    }
}

/// Out and back, still at both ends.
pub fn swell(t: f64) -> f64 {
    if (0.0..=1.0).contains(&t) { (std::f64::consts::PI * t).sin().powi(2) } else { 0.0 }
}

/// `t` within a share of the play.
pub fn share(t: f64, from: f64, to: f64) -> f64 {
    ((t - from) / (to - from)).clamp(0.0, 1.0)
}

/// One picture of a play: its time and its colours.
#[derive(Clone, Copy, Debug)]
pub struct Pose {
    pub time: f64,
    /// The ink before the light has passed, the ink after, the light itself, and what is behind the picture.
    pub before: Rgb,
    pub after: Rgb,
    pub light: Rgb,
    pub behind: Rgb,
    /// The touch of another colour some shapes have: the light does not pass over it.
    pub touch: Rgb,
}

impl Pose {
    /// The colour of a shape the light reaches at `from` and leaves at `to`.
    pub fn lit(&self, from: f64, to: f64) -> Rgb {
        let way = share(self.time, from, to);
        mix(mix(self.before, self.after, smooth((way * 2.0).min(1.0)) as f32), self.light, 0.9 * swell(way) as f32)
    }

    /// A wave that goes out at `from`: dimmed when the play begins, then there again, with the light.
    pub fn wave(&self, from: f64) -> Rgb {
        self.dimmed(from, self.lit(from, (from + 0.45).min(1.0)))
    }

    /// A wave of `colour` that goes out at `from`: dimmed when the play begins, then there again.
    pub fn dimmed(&self, from: f64, colour: Rgb) -> Rgb {
        let dim = smooth(share(self.time, 0.0, 0.14)) * (1.0 - smooth(share(self.time, from, from + 0.2)));
        mix(colour, self.behind, 0.8 * dim as f32)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    const NONE: [bool; PARTS] = [false; PARTS];
    const PLAYED: [bool; PARTS] = [false, true, false, false, false];

    fn after(motion: &mut Motion, start: Instant, ms: u64) -> Instant {
        let at = start + Duration::from_millis(ms);
        motion.frozen = Some(at);
        at
    }

    #[test]
    fn a_tile_plays_once_then_only_its_tint_stays() {
        let (start, mut motion) = (Instant::now(), Motion::default());
        motion.follow(NONE, start);
        motion.follow(PLAYED, start);
        let at = after(&mut motion, start, 100);
        motion.follow(PLAYED, at);
        assert!(motion.play(1).is_some() && motion.moving().eq([1]) && motion.tint(1) > 0.0);
        let at = after(&mut motion, start, 5000);
        motion.follow(PLAYED, at);
        assert!(motion.play(1).is_none() && motion.tint(1) == 1.0, "it rests, in the lighter tint");
        assert_eq!(motion.moving().count(), 0, "and asks for no frame");
    }

    #[test]
    fn leaving_early_never_jumps() {
        let (start, mut motion) = (Instant::now(), Motion::default());
        motion.follow(NONE, start);
        let mut before = 0.0;
        let mut plays = Vec::new();
        for ms in 0..1200u64 {
            let at = after(&mut motion, start, ms);
            // in, out early, in again before the end, out
            motion.follow(if (0..90).contains(&ms) || (150..260).contains(&ms) { PLAYED } else { NONE }, at);
            assert!((motion.tint(1) - before).abs() < 0.05, "at {ms}: {before} then {}", motion.tint(1));
            before = motion.tint(1);
            plays.extend(motion.play(1));
        }
        assert!(plays.windows(2).all(|pair| pair[1] > pair[0]), "one play, to its end: coming back does not start it again");
        assert!(motion.tint(1) == 0.0 && motion.moving().count() == 0);
    }

    #[test]
    fn a_radio_already_on_at_the_start_is_still() {
        let (start, mut motion) = (Instant::now(), Motion::default());
        let on = [false, false, false, false, true];
        motion.follow(on, start);
        assert!(motion.play(RADIO).is_none());
        motion.follow(NONE, start);
        assert!(motion.play(RADIO).is_none(), "turned off, nothing");
        motion.follow(on, start);
        motion.frozen = Some(start);
        assert!(motion.play(RADIO).is_some(), "turned on, its waves go out");
    }

    #[test]
    fn a_play_ends_as_it_began() {
        let pose = |time| Pose { time, before: 0x102030, after: 0x405060, light: 0xffffff, behind: 0, touch: 0x778899 };
        for from in [0.0, 0.2, 0.5] {
            assert_eq!(pose(0.0).lit(from, from + 0.5), 0x102030);
            assert_eq!(pose(1.0).lit(from, from + 0.5), 0x405060);
            assert_eq!((pose(0.0).wave(from), pose(1.0).wave(from)), (0x102030, 0x405060));
            assert_eq!((pose(0.0).dimmed(from, 0x778899), pose(1.0).dimmed(from, 0x778899)), (0x778899, 0x778899));
        }
        assert!(swell(0.0) == 0.0 && swell(1.0) < 1e-12 && smooth(0.0) == 0.0 && smooth(1.0) == 1.0);
    }

    #[test]
    fn the_bar_takes_a_run_slides_and_bounces_a_little() {
        let (start, mut motion) = (Instant::now(), Motion::default());
        assert_eq!(motion.bar(Some(2)), Some((2.0, 1.0)), "never aimed: under the present page");
        motion.aim(Some(0), false, start);
        motion.frozen = Some(start);
        assert!(motion.bar(Some(0)) == Some((0.0, 1.0)) && motion.moving().count() == 0, "the window opens with its bar in place");
        motion.aim(Some(1), false, start);
        let (mut low, mut high, mut longest) = (0f32, 0f32, 1f32);
        for ms in 0..SLIDE.as_millis() as u64 {
            after(&mut motion, start, ms);
            let (at, stretch) = motion.bar(Some(1)).unwrap();
            (low, high, longest) = (low.min(at), high.max(at), longest.max(stretch));
            assert!(motion.moving().eq([MARKS]), "at {ms} ms");
        }
        assert!((-0.08..-0.02).contains(&low), "a little back first: {low}");
        assert!((1.02..1.08).contains(&high), "a little past its place: {high}");
        assert!((1.2..1.4).contains(&longest), "it stretches on its way: {longest}");
        after(&mut motion, start, SLIDE.as_millis() as u64);
        assert!(motion.bar(Some(1)) == Some((1.0, 1.0)) && motion.moving().count() == 0, "then it rests");
        // a page without a tile: the bar goes at once, and comes back at once
        let at = after(&mut motion, start, 1000);
        motion.aim(None, false, at);
        assert!(motion.bar(None).is_none() && motion.moving().count() == 0);
        motion.aim(Some(1), false, at);
        assert!(motion.bar(Some(1)) == Some((1.0, 1.0)) && motion.moving().count() == 0);
        // turned again in the middle of a slide, it leaves from where it is
        motion.aim(Some(3), false, at);
        let at = after(&mut motion, start, 1000 + SLIDE.as_millis() as u64 / 2);
        let (middle, _) = motion.bar(Some(3)).unwrap();
        motion.aim(Some(0), false, at);
        assert!((1.5..2.5).contains(&middle) && (motion.bar(Some(0)).unwrap().0 - middle).abs() < 1e-3, "no jump: {middle}");
    }

    #[test]
    fn the_bar_is_led_to_a_tile_before_its_page_opens() {
        let (start, mut motion) = (Instant::now(), Motion::default());
        motion.aim(Some(1), false, start);
        motion.lead(Some(2), start);
        assert_eq!(motion.led(), Some((2, start + SLIDE)));
        after(&mut motion, start, SLIDE.as_millis() as u64 / 2);
        let (at, _) = motion.bar(Some(1)).unwrap();
        assert!((1.2..1.8).contains(&at) && motion.moving().eq([MARKS]), "on its way while the page is still the old one: {at}");
        // there: the page opens, and the bar does not move again
        let at = after(&mut motion, start, SLIDE.as_millis() as u64);
        motion.lead(None, at);
        motion.aim(Some(2), false, at);
        assert!(motion.bar(Some(2)) == Some((2.0, 1.0)) && motion.moving().count() == 0);
        // given up on the way: it goes back
        motion.lead(Some(0), at);
        let at = after(&mut motion, start, SLIDE.as_millis() as u64 + 200);
        motion.lead(None, at);
        motion.aim(Some(2), false, at);
        assert!(motion.moving().eq([MARKS]) && motion.bar(Some(2)).unwrap().0 < 1.5);
    }

    #[test]
    fn the_strokes_come_out_of_the_bar_one_by_one_and_go_back() {
        let (start, mut motion) = (Instant::now(), Motion::default());
        assert!(motion.strokes(false).is_none() && motion.strokes(true) == Some([Some(1.0); 3]), "never aimed: where they belong");
        motion.aim(Some(1), false, start);
        motion.frozen = Some(start);
        assert!(motion.strokes(true).is_none(), "opened, a frame drawn before the tick: none out yet, never all three at once");
        assert_eq!(motion.bar(Some(2)).unwrap().0, 1.0, "another page before the tick: the bar where it was");
        motion.frozen = None;
        motion.aim(Some(1), true, start);
        motion.frozen = Some(start);
        assert!(motion.strokes(true).is_none(), "all three still in the bar");
        after(&mut motion, start, AFTER.as_millis() as u64 + 20);
        let ways = motion.strokes(true).unwrap();
        assert!(ways[0].is_none() && ways[1].is_some() && ways[2].is_some() && motion.moving().eq([MARKS]), "the farthest first: {ways:?}");
        after(&mut motion, start, (SLIDE + 2 * AFTER).as_millis() as u64);
        assert!(motion.strokes(true) == Some([Some(1.0); 3]) && motion.moving().count() == 0);
        let at = after(&mut motion, start, 2000);
        motion.aim(Some(1), false, at);
        assert_eq!(motion.strokes(false), Some([Some(1.0); 3]), "folded: they leave from their places");
        after(&mut motion, start, 2000 + SLIDE.as_millis() as u64);
        let ways = motion.strokes(false).unwrap();
        assert!(ways[0].is_none() && ways[1].is_some() && ways[2].is_some(), "the nearest is back first: {ways:?}");
        after(&mut motion, start, 2000 + (SLIDE + 2 * AFTER).as_millis() as u64);
        assert!(motion.strokes(false).is_none() && motion.moving().count() == 0);
    }
}
