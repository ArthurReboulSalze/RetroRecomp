//! Denise (OCS, 8362): the words Agnus fetches and the colours become pixels.
//!
//! Original code (MIT), written from the published hardware description (parallel to serial converters, scroll comparators, the
//! display window, sprite converters, the priority control) and settled by observing vAmiga's Denise from outside (register writes and
//! fetched words in, pixels out).
//!
//! `clock` draws one colour clock: four high resolution pixels. It listens to the chips' register bus, like the chip.

/// No register on the bus.
pub const NO_REGISTER: u16 = 0x1fe;
/// High resolution pixels of a colour clock.
pub const PIXELS: usize = 4;

/// A half-brite pixel: this bit, and the colour at full strength.
pub const HALF: u16 = 0x8000;

/// The colour clock a line of the picture begins with (horizontal blanking).
const LINE: u16 = 0x12;
const HAM: u16 = 0x0800;
const DUAL: u16 = 0x0400;
const HIRES: u16 = 0x8000;
/// Not a register: BPLCON0 again, for the resolution of new words.
const RESOLUTION: u16 = 0x1100;

/// One sprite's registers and serial converters.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
struct Sprite {
    start: u16,
    attached: bool,
    data: [u16; 2],
    armed: bool,
    shift: [u16; 2],
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
struct Pending {
    /// In low resolution pixels, like `now`.
    at: u64,
    register: u16,
    value: u16,
}

#[derive(Clone, PartialEq, Eq, Debug, Default)]
pub struct Denise {
    now: u64,
    /// The horizontal position, in low resolution pixels.
    x: u16,
    con: [u16; 3],
    /// New words are high resolution.
    hires: bool,
    /// BPLCON0 as the colour decoder sees it: at once, before the converters do.
    mode: u16,
    window: [u16; 2],
    window_open: bool,
    /// BPL1DAT was written in this line: before that everything is border.
    planes_seen: bool,
    /// BPL1DAT is being written in this very clock: its last pixel is display already (observed on vAmiga).
    planes_come: bool,
    data: [u16; 6],
    /// All the words as they were when BPL1DAT was written.
    latch: [u16; 6],
    /// Words waiting for the scroll comparators (odd planes, even planes).
    ready: [bool; 2],
    shift: [u16; 6],
    /// The words now in the converters are high resolution (odd planes, even planes).
    fine: [bool; 2],
    colour: [u16; 32],
    /// The colour a hold-and-modify pixel changes.
    hold: u16,
    sprite: [Sprite; 8],
    pending: [Pending; 16],
    waiting: usize,
    clxcon: u16,
    clxdat: u16,
    /// What `collide` was last asked: the same again adds nothing.
    collided: Option<[u16; 5]>,
    /// The sprites, one bit each, that are armed or have pixels left.
    busy: u8,
}

impl Denise {
    pub fn new() -> Self {
        Self::default()
    }

    /// One colour clock, `h` in the line: the register on the bus, its word, and the pixels ($0RGB) that come out.
    pub fn clock(&mut self, h: u16, register: u16, value: u16) -> [u16; PIXELS] {
        // The counter goes from $1C7 to 2: the first colour clock of a line still belongs to the line before.
        self.x = if h == 0 { 0x1c6 } else { 2 * h };
        self.write(register, value);
        self.planes_come = register == 0x110;
        if h == LINE {
            self.planes_seen = false;
        }
        let mut out = [0; PIXELS];
        for half in out.chunks_exact_mut(2) {
            if self.waiting > 0 {
                self.apply_pending();
            }
            self.low_resolution_pixel(half);
            self.x += 1;
            self.now += 1;
        }
        out
    }

    /// The columns DIWSTRT and DIWSTOP name: the first inside the display window, and the first after it.
    pub fn window(&self) -> [u16; 2] {
        self.window
    }

    /// A register write, by the CPU, the Copper or a fetch, in the present colour clock. A colour counts at once; the delays of the
    /// others, in low resolution pixels, were observed on vAmiga.
    pub fn write(&mut self, register: u16, value: u16) {
        let delay = match register {
            0x100 => {
                self.mode = value;
                self.later(RESOLUTION, value, 9);
                3
            }
            0x102 | 0x110..=0x11a => 3,
            0x104 => 4,
            0x08e | 0x090 => 2,
            0x140..=0x17e if register & 4 == 0 => 3,
            0x140..=0x17e => 2,
            _ => 0,
        };
        if delay == 0 {
            self.apply(register, value);
        } else {
            self.later(register, value, delay);
        }
    }

    fn later(&mut self, register: u16, value: u16, delay: u64) {
        if self.waiting < self.pending.len() {
            self.pending[self.waiting] = Pending {
                at: self.now + delay,
                register,
                value,
            };
            self.waiting += 1;
        }
    }

    fn apply_pending(&mut self) {
        let mut kept = 0;
        for n in 0..self.waiting {
            let change = self.pending[n];
            if change.at <= self.now {
                self.apply(change.register, change.value);
            } else {
                self.pending[kept] = change;
                kept += 1;
            }
        }
        self.waiting = kept;
    }

    fn apply(&mut self, register: u16, value: u16) {
        match register {
            0x08e => self.window[0] = value & 0xff,
            0x090 => self.window[1] = value & 0xff | 0x100,
            0x098 => self.clxcon = value,
            0x100 | 0x102 | 0x104 => self.con[(register as usize - 0x100) / 2] = value,
            RESOLUTION => self.hires = value & HIRES != 0,
            0x110..=0x11a => {
                self.data[(register as usize - 0x110) / 2] = value;
                if register == 0x110 {
                    self.latch = self.data;
                    self.ready = [true; 2];
                }
            }
            0x140..=0x17e => {
                let sprite = &mut self.sprite[(register as usize - 0x140) / 8];
                match register & 6 {
                    0 => sprite.start = sprite.start & 1 | (value & 0xff) << 1,
                    2 => {
                        sprite.start = sprite.start & 0x1fe | value & 1;
                        sprite.attached = value & 0x80 != 0;
                        sprite.armed = false;
                    }
                    4 => {
                        sprite.data[0] = value;
                        sprite.armed = true;
                        self.busy |= 1 << ((register as usize - 0x140) / 8);
                    }
                    _ => sprite.data[1] = value,
                }
            }
            0x180..=0x1be => self.colour[(register as usize - 0x180) / 2] = value & 0xfff,
            _ => {}
        }
    }

    fn low_resolution_pixel(&mut self, out: &mut [u16]) {
        if self.x == self.window[0] {
            self.window_open = true;
        }
        if self.x == self.window[1] {
            self.window_open = false;
        }
        // The scroll comparators load the converters.
        let phase = self.x.wrapping_sub(1) & if self.hires { 7 } else { 15 };
        let count = (self.con[0] >> 12 & 7) as usize;
        for set in 0..2 {
            let scroll = self.con[1] >> (4 * set) & if self.hires { 7 } else { 15 };
            if self.ready[set] && phase == scroll {
                self.ready[set] = false;
                self.fine[set] = self.hires;
                for n in (set..6).step_by(2) {
                    self.shift[n] = if n < count { self.latch[n] } else { 0 };
                }
            }
        }
        let sprites = self.sprite_pixels();
        let mut planes = 0;
        // In low resolution the second pixel is the first again, unless BPL1DAT comes in between.
        if self.fine == [false; 2] && (self.planes_seen || !self.planes_come) {
            if self.shift != [0; 6] {
                for (n, shift) in self.shift.iter_mut().enumerate() {
                    planes |= (*shift >> 15) << n;
                    *shift <<= 1;
                }
            }
            out.fill(self.colour_of(planes, sprites));
            if self.planes_seen {
                self.collide(planes, sprites);
            }
            return;
        }
        for (half, pixel) in out.iter_mut().enumerate() {
            for n in 0..6 {
                if half == 0 || self.fine[n & 1] {
                    planes = planes & !(1 << n) | (self.shift[n] >> 15) << n;
                    self.shift[n] <<= 1;
                }
            }
            if half == 1 && self.x & 1 == 1 {
                self.planes_seen |= self.planes_come;
            }
            *pixel = self.colour_of(planes, sprites);
            if self.planes_seen {
                self.collide(planes, if half == 1 { sprites } else { 0 });
            }
        }
    }

    /// The pixels of the eight sprites, two bits each.
    fn sprite_pixels(&mut self) -> u16 {
        let mut pixels = 0;
        if self.busy == 0 {
            return pixels;
        }
        for (n, sprite) in self.sprite.iter_mut().enumerate() {
            if self.busy & 1 << n == 0 {
                continue;
            }
            if sprite.armed && self.x == sprite.start + 1 {
                sprite.shift = sprite.data;
            }
            pixels |= ((sprite.shift[0] >> 15) | (sprite.shift[1] >> 15) << 1) << (2 * n);
            sprite.shift[0] <<= 1;
            sprite.shift[1] <<= 1;
            if !sprite.armed && sprite.shift == [0; 2] {
                self.busy &= !(1 << n);
            }
        }
        pixels
    }

    /// CLXDAT, which reading clears.
    pub fn collisions(&mut self) -> u16 {
        self.collided = None;
        std::mem::take(&mut self.clxdat) | 0x8000
    }

    /// CLXCON (planes that count and the bits they must show, odd sprites that count) and CLXDAT.
    fn collide(&mut self, planes: u16, sprites: u16) {
        let shown = self.window_open;
        let asked = Some([planes, sprites, self.clxcon, self.mode, shown as u16]);
        if self.collided == asked {
            return;
        }
        self.collided = asked;
        let counts = self.clxcon >> 6 & 0x3f;
        let wrong = (planes ^ self.clxcon) & counts;
        let (odd, even) = (shown && wrong & 0x15 == 0, shown && wrong & 0x2a == 0);
        let mut pairs = 0;
        for pair in 0..4 {
            let mask = if self.clxcon >> (12 + pair) & 1 != 0 {
                15
            } else {
                3
            };
            pairs |= u16::from(sprites >> (4 * pair) & mask != 0) << pair;
        }
        let mut seen = u16::from(odd && even);
        // Outside dual playfield the odd planes count only where the even ones match too (observed on vAmiga).
        if odd && (even || self.mode & DUAL != 0) {
            seen |= pairs << 1;
        }
        if even {
            seen |= pairs << 5;
        }
        for (bit, both) in [3, 5, 9, 6, 10, 12].into_iter().enumerate() {
            seen |= u16::from(pairs & both == both) << (9 + bit);
        }
        self.clxdat |= seen;
    }

    fn colour_of(&mut self, planes: u16, sprites: u16) -> u16 {
        if !self.window_open || !self.planes_seen {
            self.hold = self.colour[0];
            return self.hold;
        }
        let con0 = self.mode;
        let con2 = self.con[2];
        let (first, second) = (con2 & 7, con2 >> 3 & 7);
        // The colour of the playfields, and how many pairs of sprites go before the one in front.
        let (mut index, behind) = if con0 & DUAL != 0 {
            let one = planes & 1 | planes >> 1 & 2 | planes >> 2 & 4;
            let two = planes >> 1 & 1 | planes >> 2 & 2 | planes >> 3 & 4;
            if two != 0 && (one == 0 || con2 & 0x40 != 0) {
                (two | 8, second)
            } else if one != 0 {
                (one, first)
            } else {
                (0, 8)
            }
        } else {
            (planes, if planes != 0 { second } else { 8 })
        };
        let mut colour = if con0 & (HAM | DUAL | HIRES) == HAM {
            let value = planes & 15;
            self.hold = match planes >> 4 {
                0 => self.colour[value as usize],
                1 => self.hold & 0xff0 | value,
                2 => self.hold & 0x0ff | value << 8,
                _ => self.hold & 0xf0f | value << 4,
            };
            self.hold
        } else if index >= 32 {
            self.colour[index as usize - 32] | HALF
        } else {
            self.colour[index as usize]
        };
        if sprites == 0 {
            return colour;
        }
        for pair in 0..4u16 {
            let pixel = sprites >> (4 * pair) & 15;
            if pixel == 0 {
                continue;
            }
            if pair < behind {
                index = if self.sprite[pair as usize * 2 + 1].attached {
                    16 + pixel
                } else if pixel & 3 != 0 {
                    16 + 4 * pair + (pixel & 3)
                } else {
                    16 + 4 * pair + (pixel >> 2)
                };
                colour = self.colour[index as usize];
            }
            break;
        }
        colour
    }
}
