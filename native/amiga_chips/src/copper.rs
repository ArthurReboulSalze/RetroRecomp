//! The Copper: three instructions (MOVE, WAIT, SKIP), two words each, read on every other colour clock.
use crate::agnus::{word, Agnus, Bus, Owner, COPEN, NO_ADDRESS, POINTER_MASK};

/// The end of a line with an odd number of clocks (PAL, and every other line in NTSC): in the first of these the Copper gets nothing, and nobody
/// else does; the second is its last. A line with an even number has no such clock: every even one is the same.
fn line_end(agnus: &Agnus) -> (u16, u16) {
    let clocks = agnus.clocks();
    if clocks & 1 != 0 {
        (clocks.wrapping_sub(3), clocks.wrapping_sub(2))
    } else {
        (u16::MAX, u16::MAX)
    }
}

/// What the Copper does in the next clock it may use.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
enum State {
    /// No list started yet, or stopped by a forbidden register.
    #[default]
    Stopped,
    /// Loses a clock after a jump by the CPU.
    Restart,
    /// Reads a word nobody uses, then loses a clock (after a jump of its own) or not (at the top of the frame).
    Dummy {
        then_lose: bool,
    },
    Lost,
    First,
    Second,
    /// Loses a clock before the first comparison of a WAIT or a SKIP.
    Compare,
    /// The first comparison.
    Compared,
    /// Compares until the beam comes.
    Waiting,
    /// The beam is there, the Blitter is not done.
    ForBlitter,
    /// The Blitter was done in the line's last clocks: the next word waits for clock 0.
    NextLine,
}

#[derive(Clone, PartialEq, Eq, Debug, Default)]
pub struct Copper {
    pub(crate) list: [u32; 2],
    pub(crate) danger: bool,
    pub(crate) moved: Option<(u16, u16)>,
    /// 1: it works in odd clocks (see `Agnus::like_vamiga`).
    odd: u16,
    /// Which of the two lists it runs, and whether it has had DMA since the top of the frame. Until then a write to that list's address
    /// goes through to the counter.
    which: usize,
    active: bool,
    counter: u32,
    words: [u16; 2],
    skip: bool,
    state: State,
}

impl Copper {
    /// The address of a list has been written.
    pub(crate) fn list_written(&mut self, list: usize) {
        if !self.active && self.which == list {
            self.counter = self.list[list];
        }
    }

    /// Two clocks after an odd one, in a line with an odd number of clocks, is an even one of the next.
    pub(crate) fn line_ends(&mut self, clocks: u16) {
        self.odd &= !clocks & 1;
    }

    /// Copper DMA comes on.
    pub(crate) fn dma_on(&mut self, odd: u16) {
        self.active = true;
        // A jump made without DMA waits for an even clock even there.
        self.odd = if self.state == State::Restart { 0 } else { odd };
    }

    pub(crate) fn vertical_blank(&mut self, dma: bool) {
        self.odd = 0;
        self.which = 0;
        self.active = dma;
        self.counter = self.list[0];
        self.skip = false;
        self.state = if dma {
            State::Dummy { then_lose: false }
        } else {
            State::First
        };
    }

    pub(crate) fn jump(&mut self, list: usize, by_copper: bool) {
        self.odd = 0;
        self.which = list;
        self.counter = self.list[list];
        self.skip = false;
        self.state = if by_copper {
            State::Dummy { then_lose: true }
        } else {
            State::Restart
        };
    }

    /// Has the beam reached the position of a WAIT or SKIP? The comparator looks two clocks ahead
    /// (observed on vAmiga, at the end of a line: 0 of the next line for a SKIP, of the same line for a WAIT, and in a long line one use earlier); it has no vertical bit 8.
    pub(crate) fn beam_reached(&self, agnus: &Agnus) -> bool {
        let mask = self.words[1] & 0x7ffe | 0x8000;
        let skip = self.words[1] & 1 != 0;
        // The last clock the Copper uses in this line, and the one before.
        let clocks = agnus.clocks();
        let last = clocks - 2;
        let before = (clocks & !1) - 4;
        let (v, h) = match agnus.h {
            h if h == last && skip => (agnus.v + 1, 2),
            h if h == last => (
                agnus.v,
                2 * (clocks & 1 == 0 && self.state == State::Waiting) as u16,
            ),
            h if h == before && (skip || clocks & 1 == 0) => (agnus.v, 0),
            h if skip => (agnus.v, h + 4),
            h => (agnus.v, h + 2),
        };
        let beam = (v & 0xff) << 8 | h & 0xfe;
        beam & mask >= self.words[0] & 0xfffe & mask
    }

    fn blitter_done(&self, agnus: &Agnus) -> bool {
        self.words[1] & 0x8000 != 0 || !agnus.blitter_works()
    }

    /// A WAIT whose beam has come and whose Blitter has not.
    fn waits_for_blitter(&self, agnus: &Agnus) -> bool {
        self.words[1] & 1 == 0 && self.beam_reached(agnus) && !self.blitter_done(agnus)
    }

    /// The line's last clock after a Blitter done at $E0. The comparator, back at 0, may find the beam before its place again.
    fn after_the_line(&self, agnus: &Agnus) -> State {
        if self.beam_reached(agnus) {
            State::First
        } else {
            State::Waiting
        }
    }

    fn reached(&self, agnus: &Agnus) -> bool {
        self.beam_reached(agnus) && self.blitter_done(agnus)
    }

    /// A clock somebody else took. The word nobody uses does not wait for a free one, and neither does the comparator.
    pub(crate) fn passed_over(&mut self, agnus: &Agnus, h: u16) {
        let (blocked, last) = line_end(agnus);
        if h == last && self.state == State::NextLine {
            self.state = self.after_the_line(agnus);
        }
        if h & 1 != self.odd || h > blocked {
            return;
        }
        match self.state {
            State::Dummy { then_lose } => {
                self.state = if then_lose { State::Lost } else { State::First }
            }
            State::Waiting if h < blocked && self.reached(agnus) => self.state = State::Compared,
            State::Compared if self.waits_for_blitter(agnus) => self.state = State::ForBlitter,
            _ => {}
        }
    }

    /// One clock nobody before the Copper took. It uses the even ones; the line ends with $E1 in place of $E0.
    pub(crate) fn slot(&mut self, agnus: &Agnus, ram: &[u8]) -> Bus {
        let h = agnus.h;
        let (blocked, last) = line_end(agnus);
        if h & 1 != self.odd && h != last || h > last || self.state == State::Stopped {
            return Bus::default();
        }
        // Without DMA only the word nobody uses and the end of a wait go on.
        let dma = agnus.dma(COPEN);
        if !dma && !matches!(self.state, State::Dummy { .. } | State::ForBlitter) {
            self.passed_over(agnus, h);
            return Bus::default();
        }
        if h >= blocked {
            match self.state {
                State::Waiting => return Bus::default(),
                State::ForBlitter if h == blocked => {}
                State::ForBlitter => return Bus::default(),
                State::Restart if h == last => return Bus::default(),
                State::Dummy { .. } => {}
                _ if h == blocked && dma => {
                    return Bus {
                        owner: Owner::Blocked as u8,
                        ..Default::default()
                    }
                }
                _ => {}
            }
        }
        match self.state {
            State::Stopped => {}
            State::Restart | State::Lost => self.state = State::First,
            State::NextLine => self.state = self.after_the_line(agnus),
            State::Dummy { then_lose } => {
                self.state = if then_lose { State::Lost } else { State::First };
                return Bus {
                    owner: Owner::Copper as u8,
                    address: NO_ADDRESS,
                    ..Default::default()
                };
            }
            State::First => {
                let bus = self.fetch(ram);
                self.words[0] = bus.data;
                self.state = State::Second;
                return bus;
            }
            State::Second => {
                let bus = self.fetch(ram);
                self.words[1] = bus.data;
                self.decode();
                return bus;
            }
            State::Compare => {
                self.state = if self.words[1] & 0x8001 != 0 || !agnus.blitter.busy() {
                    State::Compared
                } else if self.beam_reached(agnus) {
                    State::ForBlitter
                } else {
                    State::Waiting
                };
            }
            State::ForBlitter => {
                if !self.beam_reached(agnus) {
                    // The beam's low eight bits of line went round meanwhile.
                    self.state = State::Waiting;
                } else if self.blitter_done(agnus) {
                    // A Blitter done at $E0 gives the next word at 0, not in the line's last clock.
                    self.state = if h == blocked {
                        State::NextLine
                    } else {
                        State::First
                    };
                }
            }
            State::Compared | State::Waiting => {
                let reached = self.reached(agnus);
                if self.words[1] & 1 != 0 {
                    self.skip = reached;
                    self.state = State::First;
                } else {
                    self.state = if reached {
                        State::First
                    } else if self.beam_reached(agnus) {
                        State::ForBlitter
                    } else {
                        State::Waiting
                    };
                }
            }
        }
        Bus::default()
    }

    fn fetch(&mut self, ram: &[u8]) -> Bus {
        let address = self.counter;
        self.counter = (address + 2) & POINTER_MASK;
        Bus {
            owner: Owner::Copper as u8,
            address,
            data: word(ram, address),
            ..Default::default()
        }
    }

    fn decode(&mut self) {
        self.state = State::First;
        let skip = std::mem::take(&mut self.skip);
        if self.words[0] & 1 != 0 {
            self.state = State::Compare;
            return;
        }
        let register = self.words[0] & 0x1fe;
        // Registers below $80 stop the Copper unless its danger bit is set, which on the ECS opens them all.
        if register < 0x80 && !self.danger {
            self.state = State::Stopped;
        } else if !skip {
            self.moved = Some((register, self.words[1]));
        }
    }
}
