//! What the header band's tiles do under the pointer or the keyboard's focus (Arthur, 14 December 2026). No fill: the picture and
//! its word pass to a lighter tint, and the picture plays once, each its own way, all on one clock and one curve: RECOMP.'s
//! arrows run, PLAY's triangle is pushed, FRONT-END's boxes light up one after the other, MULTI's waves go out. At rest
//! nothing is drawn again: a moving frame redraws its own tile only (App::paint).

use std::time::{Duration, Instant};

use crate::theme::{mix, Rgb};

/// The four tiles, then the radio sign.
pub const PARTS: usize = 5;
pub const RADIO: usize = 4;
/// One play, the same for all.
pub const PLAY: Duration = Duration::from_millis(440);
/// The passage to the lighter tint, and back.
const TINT: Duration = Duration::from_millis(160);

#[derive(Clone, Copy, Debug, Default)]
struct Part {
    lit: bool,
    /// The tint when `lit` last changed, and when.
    from: f32,
    since: Option<Instant>,
    started: Option<Instant>,
}

#[derive(Clone, Debug, Default)]
pub struct Motion {
    parts: [Part; PARTS],
    known: bool,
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
        (0..PARTS).filter(move |&index| {
            let part = &self.parts[index];
            self.play(index).is_some() || index != RADIO && part.since.is_some_and(|at| now.saturating_duration_since(at) < TINT)
        })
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
}

impl Pose {
    /// The colour of a shape the light reaches at `from` and leaves at `to`.
    pub fn lit(&self, from: f64, to: f64) -> Rgb {
        let way = share(self.time, from, to);
        mix(mix(self.before, self.after, smooth((way * 2.0).min(1.0)) as f32), self.light, 0.9 * swell(way) as f32)
    }

    /// A wave that goes out at `from`: dimmed when the play begins, then there again, with the light.
    pub fn wave(&self, from: f64) -> Rgb {
        let dim = smooth(share(self.time, 0.0, 0.14)) * (1.0 - smooth(share(self.time, from, from + 0.2)));
        mix(self.lit(from, (from + 0.45).min(1.0)), self.behind, 0.8 * dim as f32)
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
        let pose = |time| Pose { time, before: 0x102030, after: 0x405060, light: 0xffffff, behind: 0 };
        for from in [0.0, 0.2, 0.5] {
            assert_eq!(pose(0.0).lit(from, from + 0.5), 0x102030);
            assert_eq!(pose(1.0).lit(from, from + 0.5), 0x405060);
            assert_eq!((pose(0.0).wave(from), pose(1.0).wave(from)), (0x102030, 0x405060));
        }
        assert!(swell(0.0) == 0.0 && swell(1.0) < 1e-12 && smooth(0.0) == 0.0 && smooth(1.0) == 1.0);
    }
}
