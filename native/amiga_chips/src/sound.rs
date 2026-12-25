//! From Paula's four converters to a PC's stereo sound: the analogue end of an Amiga, and the change of rate.
//!
//! Original code (MIT). The filters are the circuit's, from its published component values, and run at the colour clock's own rate,
//! where the converters change; an output sample is the average of its stretch of colour clocks. No emulator's code or tables.

use std::f64::consts::PI;

/// Colour clocks per second, PAL.
pub const CLOCK_RATE: u32 = 3_546_895;
pub const CLOCK_RATE_NTSC: u32 = 3_579_545;

/// The Amiga 500's fixed filter: 360 ohms and 0.1 microfarads.
const FIXED: f64 = 1.0 / (2.0 * PI * 360.0 * 0.1e-6);
/// The filter of the power light: two times 10 kilohms, 6800 and 3900 picofarads. Its corner is `1 / (2 pi R sqrt(C1 C2))`.
const LIGHT_R: f64 = 10_000.0;
const LIGHT_C1: f64 = 6800.0e-12;
const LIGHT_C2: f64 = 3900.0e-12;
/// The capacitor at the output, which keeps a steady level out: 22 microfarads and about 1390 ohms.
const OUTPUT: f64 = 1.0 / (2.0 * PI * 1390.0 * 22.0e-6);

/// Steps of a sample for one of `Paula::sound`: two channels at their loudest stay within 16 bits, whatever the filters add.
const LOUDNESS: f64 = 0.708;

#[derive(Clone, Copy, PartialEq, Debug, Default)]
struct Side {
    fixed: f64,
    light: [f64; 2],
    steady: f64,
    sum: f64,
}

#[derive(Clone, PartialEq, Debug)]
pub struct Sound {
    rate: u32,
    /// Colour clocks per second.
    clock_rate: u32,
    phase: u32,
    clocks: u32,
    /// The Amiga 500 has the fixed filter; the Amiga 1200 does not.
    fixed_filter: bool,
    fixed_step: f64,
    output_step: f64,
    light: [f64; 3],
    side: [Side; 2],
}

impl Sound {
    pub fn new(rate: u32, fixed_filter: bool) -> Self {
        Self::with(rate, fixed_filter, CLOCK_RATE)
    }

    /// The same in an Amiga of another clock, from silence.
    pub fn at_clock_rate(&self, clock_rate: u32) -> Self {
        Self::with(self.rate, self.fixed_filter, clock_rate)
    }

    fn with(rate: u32, fixed_filter: bool, clock_rate: u32) -> Self {
        let per_clock = 1.0 / clock_rate as f64;
        // The angles are so small that a tangent is its angle. `product` is C1 C2, and 1/Q is 2 sqrt(C2 / C1).
        let product = LIGHT_C1 * LIGHT_C2;
        let g = per_clock / (2.0 * LIGHT_R * product.sqrt());
        let a1 = 1.0 / (1.0 + g * (g + 2.0 * (LIGHT_C2 / LIGHT_C1).sqrt()));
        Sound {
            rate: rate.clamp(1, clock_rate),
            clock_rate,
            phase: 0,
            clocks: 0,
            fixed_filter,
            fixed_step: step(FIXED, per_clock),
            output_step: step(OUTPUT, per_clock),
            light: [a1, g * a1, g * g * a1],
            side: Default::default(),
        }
    }

    /// One colour clock. `levels`: `Paula::sound`; `light_filter`: the power light is bright (CIA A's port A, bit 1, is 0). Gives a
    /// sample, left and right, when one is due.
    pub fn clock(&mut self, levels: [i16; 4], light_filter: bool) -> Option<[i16; 2]> {
        let [a1, a2, a3] = self.light;
        let both = [
            levels[0] as i32 + levels[3] as i32,
            levels[1] as i32 + levels[2] as i32,
        ];
        for (side, level) in self.side.iter_mut().zip(both) {
            let mut x = level as f64;
            if self.fixed_filter {
                side.fixed += self.fixed_step * (x - side.fixed);
                x = side.fixed;
            }
            if light_filter {
                let [band, low] = side.light;
                let v3 = x - low;
                let v1 = a1 * band + a2 * v3;
                let v2 = low + a2 * band + a3 * v3;
                side.light = [2.0 * v1 - band, 2.0 * v2 - low];
                x = v2;
            } else {
                side.light = [0.0, x];
            }
            side.steady += self.output_step * (x - side.steady);
            side.sum += x - side.steady;
        }
        self.clocks += 1;
        self.phase += self.rate;
        if self.phase < self.clock_rate {
            return None;
        }
        self.phase -= self.clock_rate;
        let count = self.clocks as f64;
        self.clocks = 0;
        Some(
            [0, 1]
                .map(|n| (std::mem::take(&mut self.side[n].sum) / count * LOUDNESS).round() as i16),
        )
    }
}

/// What a filter of one resistor and one capacitor moves by in one clock.
fn step(corner: f64, per_clock: f64) -> f64 {
    let angle = PI * corner * per_clock;
    2.0 * angle / (1.0 + angle)
}
