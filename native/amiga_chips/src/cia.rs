//! The two CIAs (MOS 8520): two timers, the 24-bit event counter, the serial port, interrupts and the ports.
//!
//! Original code (MIT), written from the published descriptions of the chip and of its cousin the 6526 (the timers' pipelines: counting
//! begins and ends some ticks after the register says so), and settled by observing vAmiga's CIAs from outside.
//!
//! `tick` is one tick of the E clock: five colour clocks. A CPU access comes after the tick it belongs to.

/// Interrupt sources, the bits of ICR.
const TIMER_A: u8 = 0x01;
const TIMER_B: u8 = 0x02;
const ALARM: u8 = 0x04;
const SERIAL: u8 = 0x08;
const FLAG: u8 = 0x10;

/// Control registers, bits both timers have.
const START: u8 = 0x01;
const SHOWN: u8 = 0x02;
const TOGGLE: u8 = 0x04;
const ONE_SHOT: u8 = 0x08;
const LOAD: u8 = 0x10;
/// CRA: count the CNT line, serial port as an output.
const A_COUNTS_CNT: u8 = 0x20;
const SERIAL_OUT: u8 = 0x40;
/// CRB: the alarm is written, not the counter.
const WRITE_ALARM: u8 = 0x80;

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
struct Timer {
    counter: u16,
    latch: u16,
    control: u8,
    /// The count signal of this tick (bit 3) and of the ones to come (2 to 0).
    count: u8,
    /// The counter was loaded in the last tick (bit 2), is loaded in this one (bit 1), or in the next (bit 0).
    load: u8,
    /// The control register asked for a single run, one tick ago (bit 1) or now (bit 0).
    single: u8,
    /// High from the start, over at every underflow. The pin follows it at writes to the control register only, and turns by itself in between.
    toggled: bool,
    /// The port B pin: a pulse of one tick, or a level that turns.
    pin: bool,
    falls: bool,
}

impl Timer {
    /// One tick. True when the counter runs out.
    fn tick(&mut self, counts_clock: bool) -> bool {
        if self.count & 8 != 0 {
            self.counter = self.counter.wrapping_sub(1);
        }
        let out = self.counter == 0 && self.count & 4 != 0;
        let falls = std::mem::take(&mut self.falls);
        if out {
            if (self.single | (self.control & ONE_SHOT) >> 3) & 1 != 0 {
                self.control &= !START;
                self.count &= !7;
            }
            self.toggled = !self.toggled;
            self.falls = self.control & (SHOWN | TOGGLE) == SHOWN;
            self.pin = !self.pin;
            self.load |= 2;
        }
        self.pin = self.falls || self.pin && !falls;
        if self.load & 2 != 0 {
            self.counter = self.latch;
            // The clock after a load does not count.
            self.count &= !4;
        }
        self.count = self.count << 1 & 15 | (counts_clock && self.control & START != 0) as u8;
        self.load = self.load << 1 & 7;
        self.single = self.single << 1 & 3 | (self.control & ONE_SHOT != 0) as u8;
        out
    }

    fn write_low(&mut self, value: u8) {
        self.latch = self.latch & 0xff00 | value as u16;
        // A counter that has just been loaded still follows its latch.
        if self.load & 4 != 0 {
            self.counter = self.counter & 0xff00 | value as u16;
        }
    }

    /// The high byte loads a timer that stands still, and in single runs starts it (the 8520's own rule).
    fn write_high(&mut self, value: u8, counts_clock: bool) -> bool {
        self.latch = self.latch & 0xff | (value as u16) << 8;
        if self.load & 4 != 0 {
            self.counter = self.counter & 0xff | (value as u16) << 8;
        }
        if self.control & START == 0 || self.control & ONE_SHOT != 0 && counts_clock {
            self.load |= 1;
        }
        self.control & ONE_SHOT != 0
    }

    fn run(&mut self, counts_clock: bool) {
        self.toggled |= self.control & START == 0;
        self.control |= START;
        if counts_clock {
            self.count |= 3;
        } else {
            self.count &= !3;
        }
    }

    fn write_control(&mut self, value: u8, counts_clock: bool) {
        self.toggled |= value & START != 0 && self.control & START == 0;
        self.pin = value & TOGGLE != 0 && self.toggled;
        self.control = value & !LOAD;
        if value & START != 0 && counts_clock {
            self.count |= 3;
        } else {
            self.count &= !3;
        }
        if value & LOAD != 0 {
            self.load |= 1;
        }
    }
}

/// The event counter ("time of day"): 24 bits, one more at every pulse of its pin.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
struct Events {
    counter: u32,
    alarm: u32,
    /// Reading the high byte holds what is read until the low byte is.
    held: Option<u32>,
    /// What programs read until the last pulse has worked its way through, and the ticks still to go.
    before: u32,
    settles: u8,
    stopped: bool,
    matching: bool,
}

impl Events {
    fn shown(&self) -> u32 {
        if self.settles > 0 {
            self.before
        } else {
            self.counter
        }
    }
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Cia {
    a: Timer,
    b: Timer,
    events: Events,
    mask: u8,
    pending: u8,
    /// The interrupt line is pulled down.
    line: bool,
    told: bool,
    /// Bit 7 of ICR, which stays a tick longer than the line.
    marked: bool,
    /// ICR was read: the line goes up, and then the bits read go.
    read: u8,
    seen: u8,
    /// Sources from outside, whose line follows a tick after their bit: in this tick, and in the next.
    coming: [u8; 2],
    serial_coming: u8,
    /// Port registers A and B, and their directions.
    port: [u8; 2],
    direction: [u8; 2],
    /// The pins, driven from outside; a pin nobody drives is high.
    pub outside: [u8; 2],
    /// Pin 6 of port A is what is outside, even when the program drives it, as vAmiga has it with a mouse there: for comparisons with it only.
    pub like_vamiga: bool,
    /// Ticks a pulse on the event counter's pin takes until programs read the new count.
    settling: u8,
    serial: u8,
    shift: u8,
    bits: u8,
    /// Sending: a byte waits (2: written in this tick), the turns of the clock line left, and the ticks until the interrupt.
    waits: u8,
    turns: u8,
    sent: u8,
    cnt: bool,
}

impl Default for Cia {
    fn default() -> Self {
        let timer = Timer {
            counter: 0xffff,
            latch: 0xffff,
            ..Default::default()
        };
        Cia {
            a: timer,
            b: timer,
            events: Events {
                counter: 0x01_0000,
                stopped: true,
                matching: true,
                ..Default::default()
            },
            mask: 0,
            pending: 0,
            line: false,
            told: false,
            marked: false,
            read: 0,
            seen: 0,
            coming: [0; 2],
            serial_coming: 0,
            port: [0; 2],
            direction: [0; 2],
            outside: [0xff; 2],
            like_vamiga: false,
            settling: 20,
            serial: 0,
            shift: 0,
            bits: 0,
            waits: 0,
            turns: 0,
            sent: 0,
            cnt: true,
        }
    }
}

impl Cia {
    /// CIA A, or the second one, CIA B, which differs in how long its event counter takes.
    pub fn new(second: bool) -> Self {
        Cia {
            settling: if second { 43 } else { 20 },
            ..Self::default()
        }
    }

    /// One tick of the E clock. True when the interrupt line goes down in it.
    pub fn tick(&mut self) -> bool {
        self.events.settles = self.events.settles.saturating_sub(1);
        let came = self.coming[0];
        // An alarm or a FLAG edge since the last tick.
        let arrives = std::mem::take(&mut self.coming[1]);
        self.pending |= arrives;
        self.coming[0] = arrives & self.mask;
        // The eighth bit of a byte: ICR three ticks later (four for one sent), then the byte and the line.
        if self.serial_coming & 4 != 0 || self.sent == 1 {
            self.pending |= SERIAL;
            self.coming[0] = SERIAL & self.mask;
        }
        self.sent = self.sent.saturating_sub(1);
        if self.serial_coming & 8 != 0 && !self.holds_serial_line() {
            self.serial = self.shift;
        }
        self.serial_coming = self.serial_coming << 1 & 15;
        // An ICR read some ticks ago.
        if self.read & 2 != 0 {
            self.pending &= !self.seen;
            self.seen = 0;
            self.marked = self.line || came & (TIMER_A | TIMER_B) != 0;
        }
        let rises = self.read & 1 != 0;
        if rises {
            self.line = false;
        }
        self.read = self.read << 1 & 3;
        let a = self.a.tick(self.a.control & A_COUNTS_CNT == 0);
        if a && (self.b.control & 0x60 == 0x40 || self.b.control & 0x60 == 0x60 && self.cnt)
            && self.b.control & START != 0
        {
            self.b.count |= 2;
        }
        self.send(a);
        let b = self.b.tick(self.b.control & 0x60 == 0);
        // What came from outside is in ICR already; the line follows now.
        let raised = (a as u8 * TIMER_A) | (b as u8 * TIMER_B);
        if rises {
            // The line is busy going up: a timer pulls it down again a tick later, and what came from outside is lost on it.
            self.pending |= raised;
            self.seen &= !raised;
            self.coming[0] |= raised & self.mask;
            self.marked |= came != 0;
        } else {
            self.raise(raised);
            if came != 0 {
                self.line = true;
                self.marked = true;
            }
        }
        !std::mem::replace(&mut self.told, self.line) && self.line
    }

    /// The serial port as an output: timer A turns the clock line, sixteen times for a byte.
    fn send(&mut self, turn: bool) {
        if turn && self.holds_serial_line() {
            if self.turns == 0 && self.waits == 1 {
                self.turns = 16;
                self.waits = 0;
            }
            if self.turns > 0 {
                self.turns -= 1;
                if self.turns == 1 {
                    self.sent = 4;
                }
            }
        }
        self.waits = self.waits.min(1);
    }

    fn raise(&mut self, sources: u8) {
        self.pending |= sources;
        self.seen &= !sources;
        if sources & self.mask != 0 {
            self.line = true;
            self.marked = true;
        }
    }

    /// The interrupt line is down.
    pub fn interrupts(&self) -> bool {
        self.line
    }

    /// The pins of port A or B (0 or 1).
    pub fn pins(&self, port: usize) -> u8 {
        let mut pins =
            self.port[port] & self.direction[port] | self.outside[port] & !self.direction[port];
        if port == 1 {
            for (timer, bit) in [(&self.a, 0x40), (&self.b, 0x80)] {
                if timer.control & SHOWN != 0 {
                    pins = pins & !bit | if timer.pin { bit } else { 0 };
                }
            }
        }
        if self.like_vamiga && port == 0 {
            pins = pins & !0x40 | self.outside[0] & 0x40;
        }
        pins
    }

    /// The serial line is held low by the CIA: how a program tells the keyboard that it took a key.
    pub fn holds_serial_line(&self) -> bool {
        self.a.control & SERIAL_OUT != 0
    }

    /// A pulse on the event counter's pin: CIA A counts frames, CIA B lines.
    pub fn count_event(&mut self) {
        if !self.events.stopped {
            self.events.before = self.events.counter;
            self.events.settles = self.settling;
            // The upper half counts after the lower one: in between, the alarm can match a number that is not there.
            if self.events.counter & 0xfff == 0xfff {
                self.events.counter &= 0xff_f000;
                self.check_alarm();
                self.events.counter += 0x1000 - 1;
            }
            self.events.counter = (self.events.counter + 1) & 0xff_ffff;
            self.check_alarm();
        }
    }

    /// A falling edge on the FLAG pin (CIA B: the disk's index).
    pub fn flag(&mut self) {
        self.coming[1] |= FLAG;
    }

    /// The CNT line rises with a bit on the serial line (the keyboard's clock and data).
    pub fn serial_bit(&mut self, bit: bool) {
        if self.a.control & (START | A_COUNTS_CNT) == START | A_COUNTS_CNT {
            self.a.count |= 2;
        }
        if self.b.control & (START | 0x60) == START | 0x20 {
            self.b.count |= 2;
        }
        if self.holds_serial_line() {
            return;
        }
        self.shift = self.shift << 1 | bit as u8;
        self.bits += 1;
        if self.bits == 8 {
            self.bits = 0;
            self.serial_coming |= 1;
        }
    }

    fn check_alarm(&mut self) {
        let matching = self.events.counter == self.events.alarm;
        if matching && !self.events.matching {
            self.coming[1] |= ALARM;
        }
        self.events.matching = matching;
    }

    /// A read of register 0 to 15, in the tick that has just passed.
    pub fn read(&mut self, register: u8) -> u8 {
        // The high byte holds the count for the reads that follow, unless the alarm is being set.
        if register & 15 == 10 && self.b.control & WRITE_ALARM == 0 && self.events.held.is_none() {
            self.events.held = Some(self.events.counter);
        }
        let mut value = self.look(register);
        if register & 15 == 13 && self.coming[0] & self.pending != 0 {
            value |= 0x80;
        }
        match register & 15 {
            8 => self.events.held = None,
            13 => {
                self.read |= 1;
                self.marked = value & 0x80 != 0;
                self.seen = self.pending;
            }
            _ => {}
        }
        value
    }

    /// What a read would give, without its effects.
    pub fn look(&self, register: u8) -> u8 {
        let events = self.events.held.unwrap_or(self.events.shown());
        match register & 15 {
            0 => self.pins(0),
            1 => self.pins(1),
            2 => self.direction[0],
            3 => self.direction[1],
            4 => self.a.counter as u8,
            5 => (self.a.counter >> 8) as u8,
            6 => self.b.counter as u8,
            7 => (self.b.counter >> 8) as u8,
            8 => events as u8,
            9 => (events >> 8) as u8,
            10 => (events >> 16) as u8,
            12 => self.serial,
            13 => self.pending | (self.marked as u8) << 7,
            14 => self.a.control,
            15 => self.b.control,
            _ => 0xff,
        }
    }

    /// A write to register 0 to 15, in the tick that has just passed.
    pub fn write(&mut self, register: u8, value: u8) {
        match register & 15 {
            0 => self.port[0] = value,
            1 => self.port[1] = value,
            2 => self.direction[0] = value,
            3 => self.direction[1] = value,
            4 => self.a.write_low(value),
            5 => {
                let counts_clock = self.a.control & A_COUNTS_CNT == 0;
                if self.a.write_high(value, counts_clock) {
                    self.a.run(counts_clock);
                }
            }
            6 => self.b.write_low(value),
            7 => {
                let counts_clock = self.b.control & 0x60 == 0;
                if self.b.write_high(value, counts_clock) {
                    self.b.run(counts_clock);
                }
            }
            register @ 8..=10 => {
                let shift = (register - 8) * 8;
                let set = |old: u32| old & !(0xff << shift) | (value as u32) << shift;
                if self.b.control & WRITE_ALARM != 0 {
                    self.events.alarm = set(self.events.alarm);
                } else {
                    self.events.counter = set(self.events.counter);
                    match register {
                        8 => self.events.stopped = false,
                        10 => self.events.stopped = true,
                        _ => {}
                    }
                }
                self.check_alarm();
            }
            12 => {
                self.serial = value;
                if self.holds_serial_line() && self.waits == 0 {
                    self.waits = 2;
                }
            }
            13 => {
                if value & 0x80 != 0 {
                    self.mask |= value & 0x1f;
                } else {
                    self.mask &= !value;
                }
                // A source that waited behind the mask pulls the line in the next tick.
                if self.read & 2 == 0 {
                    self.coming[0] |= self.pending & !self.seen & self.mask;
                }
            }
            14 => {
                if (self.a.control ^ value) & SERIAL_OUT != 0 {
                    self.bits = 0;
                    self.waits = 0;
                    self.turns = 0;
                    if self.sent > 2 {
                        self.sent = 0;
                    }
                }
                self.a.write_control(value, value & A_COUNTS_CNT == 0);
            }
            15 => self.b.write_control(value, value & 0x60 == 0),
            _ => {}
        }
    }
}
