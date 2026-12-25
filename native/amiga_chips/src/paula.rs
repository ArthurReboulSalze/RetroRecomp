//! Paula (OCS/ECS): the four sound channels, the interrupts and the mouse and joystick buttons read through POTGOR.
//!
//! Original code (MIT), written from the published hardware description: each channel is the state diagram printed there, with its
//! own names for the states. What it leaves open (delays, above all) was settled by observing vAmiga's Paula from outside.
//!
//! `clock` moves Paula by one colour clock, right after Agnus's; a CPU write comes after the `clock` it belongs to.

const LEVEL_DELAY: u32 = 3;

/// INTENA's master switch.
const INTEN: u16 = 0x4000;
/// First of the four sound interrupts.
const AUD0: u16 = 0x0080;
/// The CIAs' interrupts, PORTS and EXTER.
const CIAS: u16 = 0x2008;
const DMAEN: u16 = 0x0200;
/// Highest volume.
const LOUDEST: u16 = 64;

/// The states of a channel, by the numbers of the published diagram.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
#[repr(u8)]
pub enum State {
    #[default]
    Idle = 0,
    /// DMA is on: the first word asked for is thrown away (it only starts the length counter).
    FirstWord = 1,
    /// The second word asked for is the first one heard.
    SecondWord = 5,
    /// The high byte of the word is heard.
    High = 2,
    /// The low byte is.
    Low = 3,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Channel {
    pub state: State,
    /// AUDxLEN, AUDxPER, AUDxVOL and AUDxDAT, as written.
    length: u16,
    period: u16,
    volume: u16,
    data: u16,
    /// Words still to come before the sample begins again.
    pub words_left: u16,
    /// The word being heard and the volume it is heard at.
    pub playing: u16,
    pub loudness: u16,
    /// The clock at which the byte being heard is over.
    ends: u64,
    /// A word is wanted from Agnus.
    pub wants: bool,
    /// The sample began again: the next word heard raises the interrupt.
    pub began_again: bool,
    /// What the converter holds, from -128 to 127.
    byte: i8,
}

#[derive(Clone, PartialEq, Eq, Debug, Default)]
pub struct Paula {
    now: u64,
    pub channel: [Channel; 4],
    /// DMACON's sound bits, 0 without its master switch.
    on: u16,
    dmacon: u16,
    pub adkcon: u16,
    pub intreq: u16,
    pub intena: u16,
    /// The CIAs' lines that are down.
    held: u16,
    /// Sound interrupts of the next clock.
    coming: u16,
    /// The interrupt level of the last clocks, four bits each.
    levels: u32,
    /// Writes on their way, oldest first: the clock they count from, register and value.
    pending: [(u64, u16, u16); 8],
    waiting: usize,
    potgo: u16,
    /// Buttons held, as POTGOR's data bits (8, 10, 12, 14).
    pub buttons: u16,
    /// The buttons' lines cannot be driven low, as vAmiga has it with a mouse or a stick there: for comparisons with it only.
    pub like_vamiga: bool,
}

/// What Agnus must know after a clock: a bit per channel.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Requests {
    /// A word is wanted.
    pub words: u8,
    /// The channel's pointer goes back to AUDxLC.
    pub restarts: u8,
}

fn set_or_clear(old: u16, value: u16) -> u16 {
    if value & 0x8000 != 0 {
        old | value & 0x7fff
    } else {
        old & !value
    }
}

impl Paula {
    pub fn new() -> Self {
        Self::default()
    }

    /// One colour clock. `h`: Agnus's; `register` and `value`: what is on the register bus (a DMA word, or a Copper MOVE);
    /// `raised`: interrupts the other chips ask for in this clock, as INTREQ bits.
    pub fn clock(&mut self, h: u16, register: u16, value: u16, raised: u16) -> Requests {
        self.now += 1;
        let mut out = Requests::default();
        if h == 0 {
            for n in 0..4 {
                out.words |= (std::mem::take(&mut self.channel[n].wants) as u8) << n;
            }
        }
        if self.waiting > 0 {
            self.apply_pending();
        }
        self.intreq |= raised;
        self.held = raised & CIAS;
        // The diagram looks at INTREQ as it was: a sound interrupt of the clock before is not there yet.
        let coming = std::mem::take(&mut self.coming);
        self.write_as(register, value, true, &mut out);
        for n in 0..4 {
            if self.channel[n].ends == self.now {
                self.byte_over(n);
            }
        }
        self.intreq |= coming;
        self.levels = self.levels << 4 | self.level() as u32;
        out
    }

    /// A CPU write, in the clock that has just passed.
    pub fn write(&mut self, register: u16, value: u16) -> Requests {
        let mut out = Requests::default();
        self.write_as(register, value, false, &mut out);
        out
    }

    fn write_as(&mut self, register: u16, value: u16, by_bus: bool, out: &mut Requests) {
        match register {
            0x034 => self.potgo = value,
            0x096 => self.later(2, register, value),
            0x09a | 0x09c if by_bus => self.later(1, register, value),
            0x09a..=0x09e => self.apply(register, value),
            0x0a0..=0x0df => {
                let n = (register as usize - 0x0a0) >> 4;
                match register & 0xe {
                    0x4 => self.channel[n].length = value,
                    0x6 => self.channel[n].period = value,
                    0x8 => self.channel[n].volume = volume(value),
                    0xa => self.word(n, value, by_bus, out),
                    _ => {}
                }
            }
            _ => {}
        }
    }

    fn later(&mut self, clocks: u64, register: u16, value: u16) {
        if self.waiting == self.pending.len() {
            let (_, first, old) = self.pending[0];
            self.pending.copy_within(1.., 0);
            self.waiting -= 1;
            self.apply(first, old);
        }
        self.pending[self.waiting] = (self.now + clocks, register, value);
        self.waiting += 1;
    }

    fn apply_pending(&mut self) {
        let mut kept = 0;
        for n in 0..self.waiting {
            let (at, register, value) = self.pending[n];
            if at <= self.now {
                self.apply(register, value);
            } else {
                self.pending[kept] = self.pending[n];
                kept += 1;
            }
        }
        self.waiting = kept;
    }

    fn apply(&mut self, register: u16, value: u16) {
        match register {
            0x096 => {
                self.dmacon = set_or_clear(self.dmacon, value);
                self.switch();
            }
            0x09a => self.intena = set_or_clear(self.intena, value),
            // A CIA whose line is still down asks again at once.
            0x09c => self.intreq = set_or_clear(self.intreq, value) | self.held,
            0x09e => self.adkcon = set_or_clear(self.adkcon, value),
            _ => {}
        }
    }

    /// INTREQR, INTENAR, ADKCONR and POTGOR; 0 for what this Paula does not answer.
    pub fn read(&self, register: u16) -> u16 {
        match register {
            0x010 => self.adkcon,
            0x016 => {
                // A line that is not driven is pulled up; a button held pulls it down, driven or not.
                let driven = if self.like_vamiga {
                    0
                } else {
                    (self.potgo & 0xaa00) >> 1
                };
                (self.potgo & driven | 0x5500 & !driven) & !self.buttons
            }
            0x01c => self.intena,
            0x01e => self.intreq,
            _ => 0,
        }
    }

    /// The interrupt level on the 68000's pins, 0 to 6.
    pub fn interrupt_level(&self) -> u8 {
        (self.levels >> (4 * LEVEL_DELAY) & 7) as u8
    }

    /// What the four converters give now: byte times volume, from -8192 to 8128. Channels 0 and 3 are the left side.
    pub fn sound(&self) -> [i16; 4] {
        self.channel.map(|c| c.byte as i16 * c.loudness as i16)
    }

    fn level(&self) -> u8 {
        if self.intena & INTEN == 0 {
            return 0;
        }
        match self.intreq & self.intena & 0x3fff {
            0 => 0,
            pending => {
                [1, 1, 1, 2, 3, 3, 3, 4, 4, 4, 4, 5, 5, 6][15 - pending.leading_zeros() as usize]
            }
        }
    }

    // ---- the state diagram

    fn is_on(&self, n: usize) -> bool {
        self.on >> n & 1 != 0
    }

    /// Channel `n` works on the next channel's volume instead of being heard.
    fn shapes_volume(&self, n: usize) -> bool {
        self.adkcon >> n & 1 != 0
    }

    /// The same for the next channel's period.
    fn shapes_period(&self, n: usize) -> bool {
        self.adkcon >> (n + 4) & 1 != 0
    }

    /// Both halves of a word ask for the next one when it shapes the period; else only the high half does.
    fn asks_with_high(&self, n: usize) -> bool {
        !self.shapes_period(n) || self.shapes_volume(n)
    }

    fn interrupt(&mut self, n: usize, late: bool) {
        if late {
            self.coming |= AUD0 << n;
        } else {
            self.intreq |= AUD0 << n;
        }
    }

    /// DMACON changed.
    fn switch(&mut self) {
        let before = self.on;
        self.on = if self.dmacon & DMAEN != 0 {
            self.dmacon & 15
        } else {
            0
        };
        for n in 0..4 {
            let now_on = self.is_on(n);
            if now_on == (before >> n & 1 != 0) {
                continue;
            }
            let channel = &mut self.channel[n];
            match (channel.state, now_on) {
                (State::Idle, true) => {
                    channel.words_left = channel.length;
                    channel.wants = true;
                    channel.state = State::FirstWord;
                }
                (State::FirstWord | State::SecondWord, false) => channel.state = State::Idle,
                _ => {}
            }
        }
    }

    /// AUDxDAT is written, by DMA or by the CPU.
    fn word(&mut self, n: usize, value: u16, by_bus: bool, out: &mut Requests) {
        let on = self.is_on(n);
        self.channel[n].data = value;
        match self.channel[n].state {
            State::Idle => {
                if !on && self.intreq & AUD0 << n == 0 {
                    self.start_word(n);
                    self.interrupt(n, by_bus);
                }
            }
            State::FirstWord => {
                self.interrupt(n, by_bus);
                out.restarts |= 1 << n;
                let channel = &mut self.channel[n];
                if channel.words_left != 1 {
                    channel.words_left = channel.words_left.wrapping_sub(1);
                }
                channel.wants = true;
                channel.state = State::SecondWord;
            }
            State::SecondWord => {
                self.start_word(n);
                self.channel[n].wants |= self.asks_with_high(n);
            }
            State::High | State::Low => {
                if on {
                    self.count_word(n, out);
                }
            }
        }
    }

    fn count_word(&mut self, n: usize, out: &mut Requests) {
        let channel = &mut self.channel[n];
        if channel.words_left != 1 {
            channel.words_left = channel.words_left.wrapping_sub(1);
        } else {
            channel.words_left = channel.length;
            channel.began_again = true;
            out.restarts |= 1 << n;
        }
    }

    /// The word in AUDxDAT begins: its high byte is heard, at the volume of the moment.
    fn start_word(&mut self, n: usize) {
        self.take_word(n);
        let now = self.now;
        let channel = &mut self.channel[n];
        channel.loudness = channel.volume;
        channel.ends = now + period(channel.period);
        channel.state = State::High;
        self.hear(n, 8);
    }

    /// The word goes to the converter, or to the next channel's volume.
    fn take_word(&mut self, n: usize) {
        let data = self.channel[n].data;
        if !self.shapes_volume(n) {
            self.channel[n].playing = data;
        } else if n < 3 {
            self.channel[n + 1].volume = volume(data);
        }
    }

    fn hear(&mut self, n: usize, shift: u32) {
        let channel = &mut self.channel[n];
        channel.byte = (channel.playing >> shift) as i8;
    }

    fn byte_over(&mut self, n: usize) {
        let on = self.is_on(n);
        let next = self.now + period(self.channel[n].period);
        match self.channel[n].state {
            State::High => {
                if self.shapes_period(n) {
                    if n < 3 {
                        self.channel[n + 1].period = self.channel[n].data;
                    }
                    let again = on && std::mem::take(&mut self.channel[n].began_again);
                    self.channel[n].wants |= on;
                    if again || !on {
                        self.interrupt(n, true);
                    }
                }
                self.channel[n].ends = next;
                self.channel[n].state = State::Low;
                self.hear(n, 0);
            }
            State::Low => {
                if !on && self.intreq & AUD0 << n != 0 {
                    self.channel[n].state = State::Idle;
                    self.channel[n].began_again = false;
                    return;
                }
                self.start_word(n);
                if self.asks_with_high(n) {
                    let again = on && std::mem::take(&mut self.channel[n].began_again);
                    self.channel[n].wants |= on;
                    if again || !on {
                        self.interrupt(n, true);
                    }
                }
            }
            _ => {}
        }
    }
}

/// AUDxPER in colour clocks: 0 counts the longest.
fn period(register: u16) -> u64 {
    if register == 0 {
        0x10000
    } else {
        register as u64
    }
}

/// AUDxVOL: bit 6 alone is the loudest.
fn volume(register: u16) -> u16 {
    if register & 0x40 != 0 {
        LOUDEST
    } else {
        register & 0x3f
    }
}
