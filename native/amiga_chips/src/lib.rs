//! The Blitter of the Amiga's Agnus (OCS/ECS), one bus slot at a time.
//!
//! Original code (MIT), written from the published description of the hardware: the registers, the channel sequences, the shifter,
//! the 256 logic functions, area fill and line mode. It is not a port of an emulator. Where the documents leave a choice open, the
//! choice was made by observing vAmiga's Blitter from outside (its registers in, its bus accesses out).
//!
//! The owner of the bus calls `slot` once per colour clock the blit is running, and says whether the Blitter may have the bus.

pub mod agnus;
pub mod capi;
pub mod cia;
mod copper;
pub mod denise;
pub mod keyboard;
pub mod machine;
pub mod paula;
pub mod ports;
pub mod sound;

/// What the Blitter did with a slot.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Slot {
    /// The bus was not free: nothing moved.
    Waiting,
    /// A slot of the sequence that leaves the bus alone.
    Idle,
    /// A slot that takes the bus and moves nothing (a line with channel B on).
    Taken,
    /// A word read from chip RAM.
    Read { address: u32, data: u16 },
    /// A word written to chip RAM.
    Write { address: u32, data: u16 },
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum Step {
    A,
    B,
    C,
    D,
    Idle,
    Taken,
}

const USE_A: u16 = 0x0800;
const USE_B: u16 = 0x0400;
const USE_D: u16 = 0x0100;

/// BLTCON1.
const LINE: u16 = 0x0001;
const DESCENDING: u16 = 0x0002;
const FILL_CARRY: u16 = 0x0004;
const FILL_INCLUSIVE: u16 = 0x0008;
const FILL_EXCLUSIVE: u16 = 0x0010;
/// BLTCON1 in line mode.
const LINE_ONE_DOT: u16 = 0x0002;
const LINE_AUL: u16 = 0x0004;
const LINE_SUL: u16 = 0x0008;
const LINE_SUD: u16 = 0x0010;
const LINE_SIGN: u16 = 0x0040;

/// The registers a program writes.
#[repr(C)]
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
pub struct Registers {
    pub con0: u16,
    pub con1: u16,
    pub first_mask: u16,
    pub last_mask: u16,
    /// Pointers of A, B, C and D, in bytes.
    pub pointer: [u32; 4],
    /// Modulos of A, B, C and D, in bytes.
    pub modulo: [i16; 4],
    /// Data registers of A, B and C.
    pub data: [u16; 3],
    /// Words per line and lines, 1 at least (a size of 0 in BLTSIZE is 64 words or 1,024 lines).
    pub width: u16,
    pub height: u16,
}

/// The slots of one word, by the channels in use (BLTCON0, bits 11 to 8). Fill adds a slot where D is used without C.
fn copy_sequence(channels: u16, fill: bool) -> &'static [Step] {
    use Step::*;
    match (channels, fill) {
        (0x0, _) => &[Idle, Idle],
        (0x1, false) => &[Idle, D],
        (0x1, true) => &[Idle, D, Idle],
        (0x2, _) => &[Idle, C],
        (0x3, _) => &[Idle, C, D],
        (0x4, _) => &[Idle, B, Idle],
        (0x5, false) => &[Idle, B, D],
        (0x5, true) => &[Idle, B, D, Idle],
        (0x6, _) => &[Idle, B, C],
        (0x7, _) => &[Idle, B, C, D],
        (0x8, _) => &[A, Idle],
        (0x9, false) => &[A, D],
        (0x9, true) => &[A, D, Idle],
        (0xa, _) => &[A, C],
        (0xb, _) => &[A, C, D],
        (0xc, _) => &[A, B, Idle],
        (0xd, false) => &[A, B, D],
        (0xd, true) => &[A, B, D, Idle],
        (0xe, _) => &[A, B, C],
        _ => &[A, B, C, D],
    }
}

/// The slots of one dot of a line, by channels B and C (A and D follow C, whatever their bits say).
fn line_sequence(channels: u16) -> &'static [Step] {
    use Step::*;
    match channels >> 1 & 3 {
        0 => &[Idle, Idle, Idle, Idle],
        1 => &[Idle, C, Idle, D],
        2 => &[Idle, B, Idle, Idle, Taken, Idle],
        _ => &[Idle, B, C, Idle, Taken, D],
    }
}

/// Any of the 256 functions of three inputs: bit n of the minterm answers for A, B, C = the bits of n.
fn logic(a: u16, b: u16, c: u16, minterm: u8) -> u16 {
    let mut out = 0;
    for n in 0..8 {
        if minterm >> n & 1 != 0 {
            out |= (if n & 4 != 0 { a } else { !a })
                & (if n & 2 != 0 { b } else { !b })
                & (if n & 1 != 0 { c } else { !c });
        }
    }
    out
}

/// Area fill, from bit 0 up: every set bit turns the fill on or off. Exclusive fill leaves out the bit that ends it.
fn fill(data: u16, carry: &mut bool, inclusive: bool) -> u16 {
    let mut out = 0;
    for bit in 0..16 {
        let set = data >> bit & 1 != 0;
        let shown = if inclusive {
            *carry | set
        } else {
            *carry ^ set
        };
        *carry ^= set;
        out |= (shown as u16) << bit;
    }
    out
}

/// The barrel shifter: `old` is the word before `new` in the direction of the blit.
fn shifted(new: u16, old: u16, shift: u16, descending: bool) -> u16 {
    if descending {
        (((new as u32) << 16 | old as u32) >> (16 - shift)) as u16
    } else {
        (((old as u32) << 16 | new as u32) >> shift) as u16
    }
}

/// Chip RAM as the Blitter sees it: big-endian words, the address wrapped to the RAM's size (a power of two).
fn read(ram: &[u8], address: u32) -> u16 {
    let at = address as usize & (ram.len() - 1) & !1;
    u16::from_be_bytes([ram[at], ram[at + 1]])
}

fn write(ram: &mut [u8], address: u32, data: u16) {
    let at = address as usize & (ram.len() - 1) & !1;
    ram[at..at + 2].copy_from_slice(&data.to_be_bytes());
}

/// The whole state of a blit under way: a plain value, so that a copy of it is a snapshot.
#[derive(Clone, PartialEq, Eq, Debug, Default)]
pub struct Blitter {
    pub registers: Registers,
    running: bool,
    busy: bool,
    zero: bool,
    /// The zero flag as DMACONR shows it, a clock later.
    zero_shown: bool,
    step: u8,
    /// Free slots a blit loses before its first one.
    lead: u8,
    /// Slots left after the last word: one idle, then the last word written.
    tail: u8,
    x: u16,
    y: u16,
    a_new: u16,
    a_old: u16,
    b_new: u16,
    b_old: u16,
    b_hold: u16,
    c_hold: u16,
    d_hold: u16,
    d_full: bool,
    carry: bool,
    negative: bool,
    dot_done: bool,
}

impl Blitter {
    pub fn new() -> Self {
        Self::default()
    }

    /// Writes BLTBDAT: the shifter takes the word at once, with the shift BLTCON1 holds then.
    pub fn write_b_data(&mut self, value: u16) {
        self.registers.data[1] = value;
        self.b_old = self.b_new;
        self.b_new = value;
        self.b_hold = shifted(
            self.b_new,
            self.b_old,
            self.registers.con1 >> 12,
            self.registers.con1 & DESCENDING != 0,
        );
    }

    /// A write to one of the Blitter's registers ($040 to $074). BLTSIZE and BLTSIZH set the size; `start` is the caller's, some
    /// clocks later.
    pub fn write_register(&mut self, register: u16, value: u16) {
        let r = &mut self.registers;
        let size = |value: u16, most: u16| {
            if value & (most - 1) == 0 {
                most
            } else {
                value & (most - 1)
            }
        };
        // Pointers and modulos stand in the order C, B, A, D.
        const ORDER: [usize; 4] = [2, 1, 0, 3];
        match register {
            0x040 => r.con0 = value,
            0x042 => r.con1 = value,
            0x044 => r.first_mask = value,
            0x046 => r.last_mask = value,
            0x048..=0x056 => {
                let pointer = &mut r.pointer[ORDER[((register - 0x048) >> 2) as usize]];
                *pointer = if register & 2 == 0 {
                    *pointer & 0xffff | (value as u32) << 16
                } else {
                    *pointer & 0xffff_0000 | value as u32
                };
                *pointer &= POINTER_MASK;
            }
            0x058 => (r.width, r.height) = (size(value & 0x3f, 64), size(value >> 6, 1024)),
            0x05a => r.con0 = r.con0 & 0xff00 | value & 0x00ff,
            0x05c => r.height = size(value & 0x7fff, 0x8000),
            0x05e => r.width = size(value & 0x07ff, 0x0800),
            0x060..=0x066 => {
                r.modulo[ORDER[((register - 0x060) >> 1) as usize]] = (value & 0xfffe) as i16
            }
            0x070 => r.data[2] = value,
            0x072 => self.write_b_data(value),
            0x074 => r.data[0] = value,
            _ => {}
        }
    }

    /// Starts the blit the registers describe (a write to BLTSIZE).
    pub fn start(&mut self) {
        let r = &self.registers;
        self.running = true;
        self.busy = true;
        (self.zero, self.zero_shown) = (true, true);
        self.step = 0;
        self.lead = 0;
        self.tail = 0;
        self.x = 0;
        self.y = 0;
        self.a_new = r.data[0];
        self.a_old = 0;
        self.b_new = 0;
        self.b_old = 0;
        self.c_hold = r.data[2];
        self.d_full = false;
        self.carry = r.con1 & FILL_CARRY != 0;
        self.negative = r.con1 & LINE_SIGN != 0;
        self.dot_done = false;
    }

    /// `start`, with the two free slots a blit begins with.
    pub fn start_with_lead(&mut self) {
        self.start();
        self.lead = 2;
    }

    /// The blit still needs slots.
    pub fn running(&self) -> bool {
        self.running
    }

    /// The busy flag of DMACONR, which falls before the last word is written.
    pub fn busy(&self) -> bool {
        self.busy
    }

    /// What a WAIT of the Copper sees: the busy flag, a slot later.
    pub fn busy_for_copper(&self) -> bool {
        self.busy || self.tail == 2
    }

    /// The zero flag of DMACONR: no word written so far had a bit set.
    pub fn zero(&self) -> bool {
        self.zero_shown
    }

    /// One colour clock. `granted`: the bus is free and nobody is before the Blitter.
    #[inline]
    pub fn slot(&mut self, ram: &mut [u8], granted: bool) -> Slot {
        if !self.running {
            return Slot::Idle;
        }
        self.zero_shown = self.zero;
        // Once the last word is through, only its write needs the bus.
        if !granted && !self.passes_without_bus() {
            return Slot::Waiting;
        }
        if self.lead > 0 {
            self.lead -= 1;
            return Slot::Idle;
        }
        if self.registers.con1 & LINE != 0 {
            self.line_slot(ram)
        } else {
            self.copy_slot(ram)
        }
    }

    fn passes_without_bus(&self) -> bool {
        match self.tail {
            2 => true,
            // Without a write, only a line with B on still waits.
            1 => !self.last_write() && !(self.registers.con1 & LINE != 0 && self.uses(USE_B)),
            _ => false,
        }
    }

    fn uses(&self, channel: u16) -> bool {
        self.registers.con0 & channel != 0
    }

    fn fetch(&mut self, ram: &[u8], channel: usize) -> (u32, u16) {
        let address = self.registers.pointer[channel];
        let data = read(ram, address);
        self.registers.data[channel] = data;
        (address, data)
    }

    /// A pointer after a word: the next one, and the modulo at the end of a line.
    fn advance(&mut self, channel: usize, line_end: bool) {
        let backwards = self.registers.con1 & DESCENDING != 0;
        let mut by = 2i32;
        if line_end {
            by += self.registers.modulo[channel] as i32;
        }
        let pointer = &mut self.registers.pointer[channel];
        *pointer = pointer.wrapping_add_signed(if backwards { -by } else { by }) & POINTER_MASK;
    }

    fn copy_slot(&mut self, ram: &mut [u8]) -> Slot {
        if self.tail > 0 {
            return self.tail_slot(ram);
        }
        let (con0, con1) = (self.registers.con0, self.registers.con1);
        let sequence = copy_sequence(
            con0 >> 8 & 15,
            con1 & (FILL_INCLUSIVE | FILL_EXCLUSIVE) != 0,
        );
        let last_word = self.x + 1 >= self.registers.width;
        let mut done = Slot::Idle;
        match sequence[self.step as usize % sequence.len()] {
            Step::A => {
                let (address, data) = self.fetch(ram, 0);
                self.a_new = data;
                self.advance(0, last_word);
                done = Slot::Read { address, data };
            }
            Step::B => {
                let (address, data) = self.fetch(ram, 1);
                self.b_old = self.b_new;
                self.b_new = data;
                self.b_hold = shifted(self.b_new, self.b_old, con1 >> 12, con1 & DESCENDING != 0);
                self.advance(1, last_word);
                done = Slot::Read { address, data };
            }
            Step::C => {
                let (address, data) = self.fetch(ram, 2);
                self.c_hold = data;
                self.advance(2, last_word);
                done = Slot::Read { address, data };
            }
            // D writes the word before this one: the first word has none.
            Step::D => {
                if self.d_full {
                    done = self.store(ram);
                }
            }
            Step::Idle | Step::Taken => {}
        }
        self.step += 1;
        if self.step as usize >= sequence.len() {
            self.step = 0;
            if con0 & 0x0f00 != 0 {
                self.combine();
            }
            if last_word {
                self.x = 0;
                self.y += 1;
                // Observed on vAmiga, not documented: without D the carry runs on from line to line (only the zero flag shows it).
                if self.uses(USE_D) {
                    self.carry = con1 & FILL_CARRY != 0;
                }
                if self.y >= self.registers.height {
                    self.busy = false;
                    self.tail = 2;
                }
            } else {
                self.x += 1;
            }
        }
        done
    }

    /// The word of this position through the masks, the shifter, the logic function and the fill.
    fn combine(&mut self) {
        let (con0, con1) = (self.registers.con0, self.registers.con1);
        let mut a = self.a_new;
        if self.x == 0 {
            a &= self.registers.first_mask;
        }
        if self.x + 1 >= self.registers.width {
            a &= self.registers.last_mask;
        }
        let a_hold = shifted(a, self.a_old, con0 >> 12, con1 & DESCENDING != 0);
        self.a_old = a;
        let mut d = logic(a_hold, self.b_hold, self.c_hold, con0 as u8);
        if con1 & (FILL_INCLUSIVE | FILL_EXCLUSIVE) != 0 {
            d = fill(d, &mut self.carry, con1 & FILL_EXCLUSIVE == 0);
        }
        // The zero flag looks at the word after the fill, whether D writes it or not.
        if d != 0 {
            self.zero = false;
        }
        self.d_hold = d;
        self.d_full = true;
    }

    fn store(&mut self, ram: &mut [u8]) -> Slot {
        let (address, data) = (self.registers.pointer[3], self.d_hold);
        write(ram, address, data);
        // The word written is the one before this position: the last of its line when this one is the first of the next.
        self.advance(3, self.x == 0);
        Slot::Write { address, data }
    }

    /// Everything is through but the last write.
    pub fn owes_a_word(&self) -> bool {
        self.tail == 1 && self.last_write()
    }

    fn last_write(&self) -> bool {
        self.uses(USE_D) && self.registers.con1 & LINE == 0
    }

    fn tail_slot(&mut self, ram: &mut [u8]) -> Slot {
        self.tail -= 1;
        if self.tail > 0 {
            return Slot::Idle;
        }
        self.running = false;
        if self.last_write() {
            self.store(ram)
        } else {
            Slot::Idle
        }
    }

    fn line_slot(&mut self, ram: &mut [u8]) -> Slot {
        if self.tail > 0 {
            return self.tail_slot(ram);
        }
        let sequence = line_sequence(self.registers.con0 >> 8 & 15);
        let mut done = Slot::Idle;
        match sequence[self.step as usize % sequence.len()] {
            Step::B => {
                let (address, data) = self.fetch(ram, 1);
                self.b_new = data;
                self.registers.pointer[1] =
                    address.wrapping_add_signed(self.registers.modulo[1] as i32) & POINTER_MASK;
                done = Slot::Read { address, data };
            }
            Step::C => {
                let (address, data) = self.fetch(ram, 2);
                self.c_hold = data;
                self.dot();
                done = Slot::Read { address, data };
            }
            Step::D => {
                // One dot per row (BLTCON1's SING): the other dots of the row take their slot and write nothing.
                let hidden = self.registers.con1 & LINE_ONE_DOT != 0 && self.dot_done;
                self.dot_done = true;
                done = if hidden {
                    Slot::Taken
                } else {
                    let (address, data) = (self.registers.pointer[3], self.d_hold);
                    write(ram, address, data);
                    Slot::Write { address, data }
                };
            }
            Step::Taken => done = Slot::Taken,
            Step::A | Step::Idle => {}
        }
        self.step += 1;
        if self.step as usize >= sequence.len() {
            self.step = 0;
            if !sequence.contains(&Step::D) {
                self.dot();
                self.dot_done = true;
            }
            self.next_dot();
            self.y += 1;
            if self.y >= self.registers.height {
                self.busy = false;
                self.tail = 2;
            }
        }
        done
    }

    /// The word that holds this dot: A is the dot, B the texture (one bit of it for the whole word), C what was there.
    fn dot(&mut self) {
        let (con0, con1) = (self.registers.con0, self.registers.con1);
        let a = shifted(self.a_new & self.registers.first_mask, 0, con0 >> 12, false);
        self.b_hold = self.registers.data[1].rotate_right((con1 >> 12) as u32);
        let b = if self.b_hold & 1 != 0 { 0xffff } else { 0 };
        self.d_hold = logic(a, b, self.c_hold, con0 as u8);
        if self.d_hold != 0 {
            self.zero = false;
        }
    }

    /// Bresenham's step: the error term lives in A's pointer, the octant in BLTCON1.
    fn next_dot(&mut self) {
        let con1 = self.registers.con1;
        let (major_down, minor_down) = (con1 & LINE_AUL == 0, con1 & LINE_SUL == 0);
        if con1 & LINE_SUD != 0 {
            self.horizontal(major_down);
            if !self.negative {
                self.vertical(minor_down);
            }
        } else {
            self.vertical(major_down);
            if !self.negative {
                self.horizontal(minor_down);
            }
        }
        if self.uses(USE_A) {
            let by = self.registers.modulo[if self.negative { 1 } else { 0 }] as i32;
            self.registers.pointer[0] =
                self.registers.pointer[0].wrapping_add_signed(by) & POINTER_MASK;
        }
        self.negative = self.registers.pointer[0] & 0x8000 != 0;
        self.registers.con1 = con1.wrapping_sub(0x1000);
        // From the second dot on, D writes where C reads.
        self.registers.pointer[3] = self.registers.pointer[2];
    }

    fn horizontal(&mut self, right: bool) {
        let shift = self.registers.con0 >> 12;
        let pointer = &mut self.registers.pointer[2];
        if right && shift == 15 {
            *pointer = pointer.wrapping_add(2) & POINTER_MASK;
        } else if !right && shift == 0 {
            *pointer = pointer.wrapping_sub(2) & POINTER_MASK;
        }
        self.registers.con0 = if right {
            self.registers.con0.wrapping_add(0x1000)
        } else {
            self.registers.con0.wrapping_sub(0x1000)
        };
    }

    fn vertical(&mut self, down: bool) {
        let modulo = self.registers.modulo[2] as i32;
        let pointer = &mut self.registers.pointer[2];
        *pointer = pointer.wrapping_add_signed(if down { modulo } else { -modulo }) & POINTER_MASK;
        self.dot_done = false;
    }
}

/// Pointers hold 21 bits (2 MiB), bit 0 always clear.
const POINTER_MASK: u32 = 0x1f_fffe;
