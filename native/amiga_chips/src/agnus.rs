//! Agnus (OCS/ECS, PAL and NTSC): the beam, and who has the chip bus at every colour clock.
//!
//! Original code (MIT), written from the published hardware description (fixed DMA slots, data fetch units, sprite DMA, the Copper's
//! instructions) and settled by observing vAmiga's Agnus from outside (register writes in, bus owner, address and data out).
//!
//! `clock` moves the beam by one colour clock and says what the bus did in it. What it does not use is the CPU's.

use crate::copper::Copper;
use crate::{Blitter, Slot};

/// Who had the bus. The numbers are the C interface's.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
#[repr(u8)]
pub enum Owner {
    Free = 0,
    Cpu = 1,
    Refresh = 2,
    Disk = 3,
    /// Audio channels 0 to 3: 4 to 7.
    Audio = 4,
    /// Bitplanes 1 to 6: 8 to 13.
    Bitplane = 8,
    /// Sprites 0 to 7: 16 to 23.
    Sprite = 16,
    Copper = 24,
    Blitter = 25,
    /// The Copper asked for the one clock nobody may have.
    Blocked = 26,
}

/// The address of a read whose word nobody uses (the Copper's, after a jump): not known, not needed.
pub const NO_ADDRESS: u32 = u32::MAX;

/// One colour clock of the bus.
#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub struct Bus {
    pub owner: u8,
    pub address: u32,
    pub data: u16,
    /// The custom register the word goes to (what the other chips listen to), or `NO_REGISTER`.
    pub register: u16,
}

/// Nothing for the other chips on the register bus.
pub const NO_REGISTER: u16 = 0x1fe;

impl Default for Bus {
    fn default() -> Self {
        Bus {
            owner: 0,
            address: 0,
            data: 0,
            register: NO_REGISTER,
        }
    }
}

pub(crate) const DMAEN: u16 = 0x0200;
const BPLEN: u16 = 0x0100;
pub(crate) const COPEN: u16 = 0x0080;
const BLTEN: u16 = 0x0040;
const BLTPRI: u16 = 0x0400;
const SPREN: u16 = 0x0020;

pub(crate) const POINTER_MASK: u32 = 0x1f_fffe;
/// Colour clocks of a PAL line, lines of a long frame.
pub(crate) const CLOCKS: u16 = 227;
const LINES: u16 = 313;
/// NTSC: lines of 227 and 228 clocks in turn, 263 lines in a long frame.
const NTSC_LINES: u16 = 263;
/// The longest line and the tallest frame any Agnus makes, and the shortest line that still has its four refresh slots.
pub const MOST_CLOCKS: usize = 257;
const FEWEST_CLOCKS: u16 = 16;
/// BEAMCON0 (ECS): PAL lines and frames; lines of the programmed length and frames of the programmed height; no long lines in NTSC.
const PAL: u16 = 0x0020;
const VARBEAM: u16 = 0x0080;
const NO_LONG_LINES: u16 = 0x0800;
/// BEAMCON0: the vertical blanking is the programmed one; bitplane fetches may begin and end anywhere in the line.
const VARVB: u16 = 0x1000;
const HARD_OFF: u16 = 0x4000;
/// BPLCON0: long frames (313 lines) and short ones (312) in turn.
const LACE: u16 = 0x0004;
/// Where the hardware lets bitplane fetches begin, and where it ends them.
const FETCH_FIRST: u16 = 0x18;
const FETCH_LAST: u16 = 0xd8;
/// Not a register: DDFSTRT is being changed.
const NO_START: u16 = 0x1092;
/// Not a register: the Blitter begins.
const START_BLIT: u16 = 0x1058;
/// INTREQ: a new frame, a blit done.
const VERTICAL_BLANK: u16 = 0x0020;
const BLIT_DONE: u16 = 0x0040;
/// First line of sprite DMA, PAL and NTSC.
const SPRITE_LINE: u16 = 25;
const SPRITE_LINE_NTSC: u16 = 19;
/// From this clock on the sprites' comparators look at the next line.
const SPRITE_NEXT: u16 = 0xe1;

/// The plane fetched at each clock of a fetch unit (0: none).
const LORES: [u8; 8] = [0, 4, 6, 2, 0, 3, 5, 1];
const HIRES: [u8; 8] = [4, 2, 3, 1, 4, 2, 3, 1];
const SUPER_HIRES: [u8; 8] = [2, 1, 2, 1, 2, 1, 2, 1];

/// A register write that takes effect some clocks later.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
struct Pending {
    at: u64,
    register: u16,
    value: u16,
}

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
struct Sprite {
    pointer: u32,
    start: u16,
    stop: u16,
    on: bool,
    /// When a write to SPRxCTL last took effect.
    written: u64,
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Agnus {
    pub now: u64,
    pub h: u16,
    pub v: u16,
    pub dmacon: u16,
    /// What vAmiga does and the hardware does not, for comparisons with it only: a Copper whose DMA comes on in an odd clock works in odd clocks
    /// until the end of the first line with an odd number of them,
    /// and a change of DMACON lets sprites fetch in the rest of its line, but for the very next clock, even at the top of the frame.
    pub like_vamiga: bool,
    dmacon_changed: u16,
    dmacon_changed_at: u64,
    /// DMACON two clocks and one clock ago.
    dmacon_before: [u16; 2],
    pub blitter: Blitter,
    pub copper: Copper,
    /// The CPU has waited long enough: the Blitter, unless it is told to be greedy, leaves it a slot.
    pub hold_blitter: bool,
    /// The write under way is the Copper's.
    by_copper: bool,
    pending: [Pending; 16],
    waiting: usize,
    bplcon0: u16,
    /// The ECS's beam control, HTOTAL and VTOTAL: the last clock of a line, the last line of a frame.
    pub beamcon0: u16,
    htotal: u16,
    vtotal: u16,
    vbstop: u16,
    /// LOL: this line is a long one (NTSC).
    pub long_line: bool,
    /// LOF: this frame is a long one; and the frame before.
    pub long: bool,
    pub was_long: bool,
    plane: [u32; 6],
    modulo: [i16; 2],
    /// First line, and the line after the last. Never written: 0 and 0, which open nothing.
    window: [u16; 2],
    window_open: bool,
    fetch_start: u16,
    fetch_stop: u16,
    /// The beam passed DDFSTRT and not DDFSTOP yet.
    fetch_wanted: bool,
    fetch_allowed: bool,
    fetch_edge: bool,
    /// DMA and window, as seen by the fetch units.
    fetch_enabled: bool,
    /// Fetch units keep sprites out, whatever they fetch. Observed on vAmiga: until the end of the line, and all
    /// through the next one if the last unit goes on into it.
    sprites_barred: bool,
    /// The last control word a sprite fetched: its register, and when.
    sprite_loaded: (u16, u64),
    /// Bitplane DMA now (bit 0) and in the clocks before.
    dma_past: u8,
    window_past: u8,
    /// The window opened with this line.
    window_opened: bool,
    fetch_ends: bool,
    fetching: bool,
    /// Fetch units go by without DMA. Observed on vAmiga: where the line before had no DDFSTOP, they start at $18 of this one with or
    /// without DMA, and DMA joins them at once.
    silent: bool,
    fetch_clock: u8,
    stop_asked: bool,
    last_unit: bool,
    sprite: [Sprite; 8],
    /// The sound channels' pointers, AUDxLC, and the channels that wait for a word.
    sound: [u32; 4],
    sound_start: [u32; 4],
    sound_wanted: u8,
    /// Interrupts for Paula, from this clock.
    raised: u16,
    raised_next: [u16; 2],
}

impl Default for Agnus {
    fn default() -> Self {
        Agnus {
            now: 0,
            h: 0,
            v: 0,
            dmacon: 0,
            like_vamiga: false,
            dmacon_changed: u16::MAX,
            dmacon_changed_at: 0,
            dmacon_before: [0; 2],
            blitter: Blitter::new(),
            copper: Copper::default(),
            hold_blitter: false,
            by_copper: false,
            pending: Default::default(),
            waiting: 0,
            bplcon0: 0,
            beamcon0: PAL,
            htotal: 0xff,
            vtotal: 0x7ff,
            vbstop: 0,
            long_line: false,
            long: true,
            was_long: true,
            plane: [0; 6],
            modulo: [0; 2],
            window: [0; 2],
            window_open: false,
            fetch_start: 0,
            fetch_stop: 0,
            fetch_wanted: false,
            fetch_allowed: true,
            fetch_edge: false,
            fetch_enabled: false,
            sprites_barred: false,
            sprite_loaded: (0, 0),
            dma_past: 0,
            window_past: 0,
            window_opened: false,
            fetch_ends: false,
            fetching: false,
            silent: false,
            fetch_clock: 0,
            stop_asked: false,
            last_unit: false,
            sprite: Default::default(),
            sound: [0; 4],
            sound_start: [0; 4],
            sound_wanted: 0,
            raised: 0,
            raised_next: [0; 2],
        }
    }
}

pub(crate) fn word(ram: &[u8], address: u32) -> u16 {
    let at = address as usize & (ram.len() - 1) & !1;
    u16::from_be_bytes([ram[at], ram[at + 1]])
}

impl Agnus {
    pub fn new() -> Self {
        Self::default()
    }

    pub(crate) fn dma(&self, channel: u16) -> bool {
        self.dmacon & DMAEN != 0 && self.dmacon & channel != 0
    }

    pub fn window_is_open(&self) -> bool {
        self.window_open
    }

    pub fn bitplane_dma(&self) -> bool {
        self.dma(BPLEN)
    }

    /// Lines of this frame.
    pub fn lines(&self) -> u16 {
        if self.beamcon0 & VARBEAM != 0 {
            return self.vtotal + 1 + (self.long && self.interlaced()) as u16;
        }
        let most = if self.pal() { LINES } else { NTSC_LINES };
        most - !self.long as u16
    }

    pub fn pal(&self) -> bool {
        self.beamcon0 & PAL != 0
    }

    /// Colour clocks of this line.
    pub fn clocks(&self) -> u16 {
        if self.beamcon0 & VARBEAM != 0 {
            (self.htotal + 1).max(FEWEST_CLOCKS) + self.long_line as u16
        } else {
            CLOCKS + self.long_line as u16
        }
    }

    /// Lines come long and short in turn.
    fn lines_alternate(&self) -> bool {
        self.beamcon0 & (PAL | NO_LONG_LINES) == 0
    }

    /// Bitplane fetches may begin and end anywhere in the line.
    fn no_limits(&self) -> bool {
        self.beamcon0 & HARD_OFF != 0
    }

    /// From this clock on the sprites' comparators look at the next line.
    fn sprite_next(&self) -> u16 {
        if self.beamcon0 & VARBEAM != 0 {
            self.clocks() - 2
        } else {
            SPRITE_NEXT
        }
    }

    fn sprite_line_first(&self) -> u16 {
        if self.beamcon0 & VARVB != 0 {
            self.vbstop
        } else if self.pal() {
            SPRITE_LINE
        } else {
            SPRITE_LINE_NTSC
        }
    }

    pub fn interlaced(&self) -> bool {
        self.bplcon0 & LACE != 0
    }

    /// Moves the beam by one colour clock.
    pub fn clock(&mut self, ram: &mut [u8]) -> Bus {
        self.now += 1;
        self.raised = std::mem::take(&mut self.raised_next[0]);
        self.raised_next.swap(0, 1);
        self.h += 1;
        let clocks = self.clocks();
        if self.h >= clocks {
            // Observed on vAmiga: a fetch unit counts one position more than a short line has (what it would fetch there is lost) and
            // goes on into the next line; the comparators of DDFSTRT and DDFSTOP see two positions more.
            // Long lines have that position, so theirs is one more.
            let past = clocks | 1;
            if past == clocks {
                self.fetch_step();
            }
            self.fetch_limits(past + (past == clocks) as u16);
            if self.fetch_edge
                && self.fetch_start == past + (past == clocks) as u16
                && !self.fetching
                && self.fetch_enabled
            {
                self.begin_fetching();
            }
            self.h = 0;
            self.next_line();
        }
        self.dmacon_before = [self.dmacon_before[1], self.dmacon];
        if self.waiting > 0 {
            self.apply_pending();
        }
        if self.h == self.sprite_next() {
            self.sprite_edges();
        }
        let plane = self.fetch_step();
        let mut bus = Bus::default();
        if plane != 0 {
            // An early or late fetch takes the slot of a refresh.
            bus = self.fetch_plane(ram, plane);
            if self.h == 1 {
                bus = Bus {
                    owner: Owner::Refresh as u8,
                    ..Default::default()
                };
            }
        } else if matches!(self.h, 0x01 | 0x03 | 0x05) || self.h == self.clocks() - 1 {
            bus.owner = Owner::Refresh as u8;
        } else if matches!(self.h, 0x0d | 0x0f | 0x11 | 0x13) {
            bus = self.sound_slot(ram);
        } else if (0x15..=0x33).contains(&self.h) && self.h & 1 == 1 && !self.sprites_barred {
            bus = self.sprite_slot(ram);
        }
        if bus.owner == 0 {
            bus = self.copper_slot(ram);
        } else {
            let mut copper = self.copper.clone();
            copper.passed_over(self, self.h);
            self.copper = copper;
        }
        let working = self.blitter.busy_for_copper();
        if self.blitter.running() {
            let blit = self.blitter_slot(ram, bus.owner == 0);
            if bus.owner == 0 {
                bus = blit;
            }
        }
        if working && !self.blitter.busy_for_copper() {
            self.raised_next[1] = BLIT_DONE;
        }
        bus
    }

    fn next_line(&mut self) {
        self.copper.line_ends(self.clocks());
        self.long_line = !self.long_line && self.lines_alternate();
        self.v += 1;
        if self.v >= self.lines() {
            self.v = 0;
            self.was_long = self.long;
            self.long ^= self.interlaced();
            self.dmacon_changed = u16::MAX;
            self.raised |= VERTICAL_BLANK;
            self.copper
                .vertical_blank(self.dmacon & (DMAEN | COPEN) == DMAEN | COPEN);
        }
        self.window_edges();
        if self.v == self.lines() - 1 {
            self.window_open = false;
        }
        self.window_past = if self.window_open { 0xff } else { 0 };
    }

    /// The vertical comparators of DIWSTRT and DIWSTOP: at the start of a line, and when one of the two is written.
    fn window_edges(&mut self) {
        let [start, stop] = self.window;
        if self.v == stop {
            self.window_open = false;
        } else if self.v == start {
            self.window_open = true;
        }
    }

    // ---- bitplanes

    /// The comparators of DDFSTRT and DDFSTOP. They run on every line, whether fetches are enabled or not.
    fn fetch_limits(&mut self, h: u16) {
        let start = h == self.fetch_start;
        let stop = h == self.fetch_stop;
        if start && (!stop || self.fetching || self.fetch_enabled) {
            self.fetch_edge = true;
        }
        if start || stop {
            // Both at once: the start is remembered only if there are fetches to stop.
            self.fetch_wanted = start && (!stop || self.fetching || self.fetch_enabled);
        }
        if stop {
            self.stop_asked = true;
        }
    }

    /// Bitplane DMA and the vertical window, as the fetch logic sees them: units may start two clocks after a change, on an even
    /// clock, and stop one clock later.
    fn fetch_gate(&mut self) {
        self.dma_past = self.dma_past << 1 | self.dma(BPLEN) as u8;
        self.window_past = self.window_past << 1 | self.window_open as u8;
        self.window_opened = false;
        let past = self.dma_past & self.window_past;
        if self.h & 1 == 0 && self.dma_past & 4 != 0 && self.window_past & 8 != 0 {
            if !self.fetch_enabled {
                self.fetch_enabled = true;
                self.window_opened = self.h == 0;
                // DMA coming on late in the line starts at once; the window doing so does not.
                self.fetch_edge |=
                    self.fetch_wanted && (self.h == 0 || self.dma_past & 0x18 != 0x18);
            }
        } else if self.h & 1 == 1 && past & 8 == 0 || self.window_past == 0 {
            self.fetch_enabled = false;
            self.fetching &= self.silent && self.window_past != 0;
        }
    }

    fn begin_fetching(&mut self) {
        self.fetching = true;
        self.fetch_ends = false;
        self.fetch_clock = 0;
        self.stop_asked = false;
        self.last_unit = false;
    }

    fn fetch_step(&mut self) -> u8 {
        self.fetch_edge = false;
        let mut began = false;
        match self.h {
            0 => self.fetch_allowed = self.no_limits(),
            FETCH_FIRST => self.fetch_allowed = true,
            _ => {}
        }
        self.fetch_limits(self.h);
        let first = self.h == FETCH_FIRST && !self.no_limits();
        if first {
            self.fetch_edge = self.fetch_wanted;
        }
        self.fetch_gate();
        if self.h == 1 {
            self.sprites_barred = false;
        }
        // A start that meets a unit still running, or ending in this very clock, is lost for this line.
        if self.fetching && self.fetch_ends {
            self.fetching = false;
            self.fetch_edge = false;
        }
        if !self.fetching && self.fetch_edge && self.fetch_allowed && self.fetch_enabled {
            self.begin_fetching();
            self.silent = first && self.fetch_start != FETCH_FIRST && self.dma_past & 8 == 0;
            began = true;
        }
        if self.silent
            && (self.fetch_enabled && self.dma_past & 8 != 0
                || self.h == self.fetch_start
                || self.h == self.fetch_stop)
        {
            self.silent = false;
            self.fetching &= self.fetch_enabled;
        }
        if first
            && self.fetch_start != FETCH_FIRST
            && self.fetch_wanted
            && !self.fetch_enabled
            && self.window_past != 0
        {
            self.begin_fetching();
            self.silent = true;
            began = true;
        }
        // Observed on vAmiga: a DDFSTRT before $18 gives the first line of the window one unit more, at its very beginning.
        if self.h == 0 && !self.fetching && self.window_opened && self.fetch_start < FETCH_FIRST {
            (
                self.fetching,
                self.fetch_ends,
                self.fetch_clock,
                self.last_unit,
            ) = (true, false, 0, true);
        }
        if self.h == FETCH_LAST && !self.no_limits() && self.fetching && !began {
            self.stop_asked = true;
            self.fetch_allowed = false;
        }
        if !self.fetching {
            return 0;
        }
        self.sprites_barred |= !self.silent;
        let clock = self.fetch_clock as usize;
        if clock == 0 && self.stop_asked && !began {
            self.last_unit = true;
        }
        self.fetch_clock = (self.fetch_clock + 1) & 7;
        if self.fetch_clock == 0 && self.last_unit {
            self.fetch_ends = true;
        }
        let planes = (self.bplcon0 >> 12 & 7) as u8;
        let (sequence, planes) = if self.bplcon0 & 0x0040 != 0 {
            (&SUPER_HIRES, if planes > 2 { 0 } else { planes })
        } else if self.bplcon0 & 0x8000 != 0 {
            (&HIRES, if planes > 4 { 0 } else { planes })
        } else {
            (&LORES, if planes > 6 { 4 } else { planes })
        };
        let plane = sequence[clock];
        // DMA has the last word on every slot, three clocks after a change.
        let given = if self.silent { 1 } else { 8 };
        if plane <= planes && self.dma_past & self.window_past & given != 0 {
            plane
        } else {
            0
        }
    }

    fn fetch_plane(&mut self, ram: &[u8], plane: u8) -> Bus {
        let n = plane as usize - 1;
        // Observed on vAmiga (and told of the hardware): a pointer written just before its fetch is lost to the fetch's own update.
        // In clock 1 the refresh has the bus, and the write stays.
        if self.h != 1 {
            self.lose_pending(0x0e0 + 4 * n as u16, true);
        }
        let address = self.plane[n];
        // `fetch_clock` is already the next one: 0 after the unit's last clock.
        let clock = self.fetch_clock.wrapping_sub(1) & 7;
        let per_plane = if self.bplcon0 & 0x0040 != 0 {
            2
        } else if self.bplcon0 & 0x8000 != 0 {
            4
        } else {
            8
        };
        let last = self.last_unit && clock >= 8 - per_plane;
        let step = 2 + if last { self.modulo[n & 1] as i32 } else { 0 };
        self.plane[n] = address.wrapping_add_signed(step) & POINTER_MASK;
        Bus {
            owner: Owner::Bitplane as u8 + n as u8,
            address,
            data: word(ram, address),
            register: 0x110 + 2 * n as u16,
        }
    }

    // ---- sound

    /// What Paula asks for after its own clock: words, and channels that begin their sample again (a bit per channel).
    pub fn sound_requests(&mut self, words: u8, restarts: u8) {
        self.sound_wanted |= words;
        for n in 0..4 {
            if restarts >> n & 1 != 0 {
                self.sound[n] = self.sound_start[n];
            }
        }
    }

    /// The interrupts Agnus raised in the clock that has just passed, as INTREQ bits.
    pub fn interrupts(&self) -> u16 {
        self.raised
    }

    fn sound_slot(&mut self, ram: &[u8]) -> Bus {
        let n = (self.h as usize - 0x0d) / 2;
        if self.sound_wanted >> n & 1 == 0 {
            return Bus::default();
        }
        self.sound_wanted &= !(1 << n);
        let address = self.sound[n];
        self.sound[n] = (address + 2) & POINTER_MASK;
        Bus {
            owner: Owner::Audio as u8 + n as u8,
            address,
            data: word(ram, address),
            register: 0x0aa + 0x10 * n as u16,
        }
    }

    // ---- sprites

    /// The line the sprites' comparators look at: the next one from $E1 on.
    fn sprite_line(&self) -> u16 {
        if self.h < self.sprite_next() {
            self.v
        } else if self.v + 1 < self.lines() {
            self.v + 1
        } else {
            0
        }
    }

    /// The sprites' vertical comparators, once per line (observed on vAmiga: at $E1 of the line before, all
    /// sprites going off at the last line of the frame, and none beginning before the first line of sprite DMA).
    fn sprite_edges(&mut self) {
        let v = self.sprite_line();
        let top = self.sprite_line_first();
        let first = v == top && self.dma(SPREN);
        let end = self.lines() - 1;
        for sprite in &mut self.sprite {
            if first {
                sprite.on = false;
                sprite.stop = v;
            }
            if v == end {
                sprite.on = false;
            }
            if v == sprite.start && v >= top {
                sprite.on = true;
            }
            if v == sprite.stop {
                sprite.on = false;
            }
        }
    }

    fn sprite_slot(&mut self, ram: &[u8]) -> Bus {
        // The slots are given out two clocks ahead: one whose DMA stopped meanwhile is lost to everybody.
        let given = self.dmacon_before[0] & (DMAEN | SPREN) == DMAEN | SPREN;
        let early = self.v < self.sprite_line_first()
            && !(self.like_vamiga
                && self.dmacon_changed == self.v
                && self.now > self.dmacon_changed_at + 1);
        if !given || early || self.v >= self.lines() - 1 {
            return Bus::default();
        }
        let n = (self.h as usize - 0x15) / 4;
        let second = self.h & 2 != 0;
        let sprite = &self.sprite[n];
        let last = self.v == sprite.stop;
        if !last && !sprite.on {
            return Bus::default();
        }
        // Observed on vAmiga: the word fetched right after a write to SPRxCTL took effect is not taken for a control word.
        let control = last && sprite.written + 1 != self.now;
        if !self.dma(SPREN) {
            return Bus {
                owner: Owner::Blocked as u8,
                ..Default::default()
            };
        }
        self.lose_pending(0x120 + 4 * n as u16, true);
        let sprite = &mut self.sprite[n];
        let address = sprite.pointer;
        sprite.pointer = (address + 2) & POINTER_MASK;
        let data = word(ram, address);
        let register = 0x140 + 8 * n as u16 + if control { 0 } else { 4 } + 2 * second as u16;
        if control {
            // As with the pointers: the word fetched wins over one written just before.
            self.lose_pending(register, false);
            self.sprite_loaded = (register, self.now);
            self.sprite_control(n, second, data);
        }
        Bus {
            owner: Owner::Sprite as u8 + n as u8,
            address,
            data,
            register,
        }
    }

    /// SPRxPOS (`second` false) and SPRxCTL (its bits 6 and 5 are the ECS's tenth position bits): only their vertical parts are Agnus's.
    fn sprite_control(&mut self, n: usize, second: bool, value: u16) {
        let v = self.sprite_line();
        let top = self.sprite_line_first();
        let sprite = &mut self.sprite[n];
        if second {
            sprite.start = sprite.start & 0xff | (value & 4) << 6 | (value & 0x40) << 3;
            sprite.stop = value >> 8 | (value & 2) << 7 | (value & 0x20) << 4;
        } else {
            sprite.start = sprite.start & 0x100 | value >> 8;
        }
        // Observed on vAmiga: a sprite does not begin on the very line DMA starts on.
        if v == sprite.start && v != top {
            sprite.on = true;
        }
        if v == sprite.stop {
            sprite.on = false;
        }
    }

    // ---- the Copper and the Blitter

    fn copper_slot(&mut self, ram: &[u8]) -> Bus {
        let mut copper = self.copper.clone();
        let mut bus = copper.slot(self, ram);
        self.copper = copper;
        if let Some((register, value)) = self.copper.moved.take() {
            bus.register = register;
            self.by_copper = true;
            self.write(register, value);
            self.by_copper = false;
        }
        bus
    }

    /// The CPU has waited long enough, and DMACON does not let the Blitter pass over it.
    fn holds_blitter(&self) -> bool {
        self.hold_blitter && self.dmacon & BLTPRI == 0
    }

    /// What a WAIT of the Copper sees. Observed on vAmiga: while the Blitter is held for the CPU with its last write to do, it is not done.
    pub(crate) fn blitter_works(&self) -> bool {
        self.blitter.busy_for_copper() || self.blitter.owes_a_word() && self.holds_blitter()
    }

    fn blitter_slot(&mut self, ram: &mut [u8], free: bool) -> Bus {
        let held = self.holds_blitter();
        match self.blitter.slot(ram, free && self.dma(BLTEN) && !held) {
            Slot::Waiting | Slot::Idle => Bus::default(),
            Slot::Taken => Bus {
                owner: Owner::Blitter as u8,
                ..Default::default()
            },
            Slot::Read { address, data } | Slot::Write { address, data } => Bus {
                owner: Owner::Blitter as u8,
                address,
                data,
                ..Default::default()
            },
        }
    }

    // ---- registers

    /// A write to a custom register ($000 to $1FE), by the CPU or the Copper, in the present colour clock.
    pub fn write(&mut self, register: u16, value: u16) {
        // A sprite's control word fetched in this very clock wins too.
        if self.sprite_loaded == (register, self.now) {
            return;
        }
        let delay = match register {
            0x100 => 4,
            // Between the old value and the new one DDFSTRT's comparator sees nothing for a clock.
            0x092 => {
                self.later(NO_START, 0, 4);
                5
            }
            0x094 => 5,
            0x08e | 0x090 | 0x1e4 => 3,
            0x096 | 0x0e0..=0x0ff | 0x108 | 0x10a | 0x120..=0x17f => 2,
            _ => 0,
        };
        if delay == 0 {
            self.apply(register, value);
        } else {
            self.later(register, value, delay);
        }
    }

    fn later(&mut self, register: u16, value: u16, delay: u64) {
        if self.waiting == self.pending.len() {
            let first = self.pending[0];
            self.pending.copy_within(1.., 0);
            self.waiting -= 1;
            self.apply(first.register, first.value);
        }
        self.pending[self.waiting] = Pending {
            at: self.now + delay,
            register,
            value,
        };
        self.waiting += 1;
    }

    fn lose_pending(&mut self, register: u16, both: bool) {
        for change in &mut self.pending[..self.waiting] {
            if change.register & if both { !2 } else { !0 } == register {
                change.register = 0;
            }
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
        let high = |pointer: &mut u32| {
            *pointer = (*pointer & 0xffff | (value as u32) << 16) & POINTER_MASK
        };
        let low =
            |pointer: &mut u32| *pointer = (*pointer & 0xffff_0000 | value as u32) & POINTER_MASK;
        match register {
            0x040..=0x074 => {
                self.blitter.write_register(register, value);
                if matches!(register, 0x058 | 0x05e) {
                    self.later(START_BLIT, 0, 2);
                }
            }
            START_BLIT => self.blitter.start_with_lead(),
            0x080..=0x086 => {
                let list = (register as usize >> 2) & 1;
                if register & 2 == 0 {
                    high(&mut self.copper.list[list]);
                } else {
                    low(&mut self.copper.list[list]);
                }
                self.copper.list_written(list);
            }
            0x088 => self.copper.jump(0, self.by_copper),
            0x08a => self.copper.jump(1, self.by_copper),
            0x02e => self.copper.danger = value & 2 != 0,
            0x08e | 0x090 => {
                // DIWHIGH counts until the next write to either.
                self.window[(register as usize & 0x10) >> 4] =
                    value >> 8 | ((register == 0x090 && value & 0x8000 == 0) as u16) << 8;
                // In the line's last clock the comparator is through with this line.
                if self.h < self.clocks() - 1 {
                    self.window_edges();
                }
            }
            // DIWHIGH (ECS): the window's upper vertical bits.
            0x1e4 => {
                self.window[0] = self.window[0] & 0xff | (value & 7) << 8;
                self.window[1] = self.window[1] & 0xff | value & 0x700;
                if self.h < self.clocks() - 1 {
                    self.window_edges();
                }
            }
            0x1dc => self.beamcon0 = value,
            0x1c0 => self.htotal = value & 0xff,
            0x1c8 => self.vtotal = value & 0x7ff,
            0x1ce => self.vbstop = value & 0x7ff,
            NO_START => self.fetch_start = u16::MAX,
            0x092 => self.fetch_start = value & 0xfe,
            0x094 => self.fetch_stop = value & 0xfe,
            0x096 => {
                let before = self.dmacon;
                if value & 0x8000 != 0 {
                    let copper = self.dma(COPEN);
                    self.dmacon |= value & 0x07ff;
                    if self.dma(COPEN) && !copper {
                        self.copper.dma_on(self.h & self.like_vamiga as u16);
                    }
                } else {
                    self.dmacon &= !(value & 0x07ff);
                }
                if self.dmacon != before {
                    self.dmacon_changed = self.v;
                    self.dmacon_changed_at = self.now;
                }
            }
            0x0a0..=0x0d2 if register & 0xc == 0 => {
                let n = (register as usize - 0x0a0) >> 4;
                if register & 2 == 0 {
                    high(&mut self.sound_start[n])
                } else {
                    low(&mut self.sound_start[n])
                }
            }
            0x0e0..=0x0f6 => {
                let n = (register as usize - 0x0e0) / 4;
                if register & 2 == 0 {
                    high(&mut self.plane[n])
                } else {
                    low(&mut self.plane[n])
                }
            }
            0x100 => self.bplcon0 = value,
            0x02a => self.long = value & 0x8000 != 0,
            0x108 => self.modulo[0] = (value & 0xfffe) as i16,
            0x10a => self.modulo[1] = (value & 0xfffe) as i16,
            0x120..=0x13e => {
                let n = (register as usize - 0x120) / 4;
                if register & 2 == 0 {
                    high(&mut self.sprite[n].pointer)
                } else {
                    low(&mut self.sprite[n].pointer)
                }
            }
            0x140..=0x17e if register & 4 == 0 => {
                self.sprite_control((register as usize - 0x140) / 8, register & 2 != 0, value);
                if register & 2 != 0 {
                    self.sprite[(register as usize - 0x140) / 8].written = self.now;
                }
            }
            _ => {}
        }
    }
}
