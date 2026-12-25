//! The Amiga keyboard, seen from the plug: codes sent bit by bit to CIA A, and the handshake a program answers with.
//!
//! Original code (MIT), from the published description of the keyboard's protocol; the length of its waits was settled by observing vAmiga's
//! keyboard from outside. All times are in colour clocks (PAL, 3.55 MHz).

/// One bit: the data line is set, the clock line falls 20 microseconds later, rises after 20 more, and 20 more pass.
const BIT: u32 = 210;
const RISE: u32 = 140;
/// Without an answer for 143 milliseconds the keyboard believes that the computer lost a bit.
const PATIENCE: u32 = 500_501;
const SELF_TEST: u32 = 3_499_966;
/// The shortest answer the keyboard must notice, one microsecond.
const ANSWER: u32 = 4;

const LAST_CODE_BAD: u8 = 0xf9;
const TOO_MANY: u8 = 0xfa;
const FIRST_HELD: u8 = 0xfd;
const LAST_HELD: u8 = 0xfe;
const CAPS_LOCK: u8 = 0x62;
const CONTROL_AMIGA_AMIGA: u128 = 1 << 0x63 | 1 << 0x66 | 1 << 0x67;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
enum State {
    /// Until `wait` is over.
    SelfTest,
    /// Single bits go out until the computer answers one.
    Lost,
    Sending,
    /// The code is out; the answer is not in.
    Asking,
    Idle,
}

#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Keyboard {
    state: State,
    wait: u32,
    /// The code on its way, and its bits still to go.
    code: u8,
    bits: u8,
    /// Clocks the computer has held the data line.
    held: u32,
    /// A code nobody answered: it comes again.
    bad: Option<u8>,
    /// The start is not over: it reports the keys held, those of `starting` still to come.
    starts: bool,
    starting: u128,
    typed: [u8; 10],
    count: usize,
    overflow: bool,
    down: u128,
    caps_light: bool,
    /// A code nobody answered makes it start again, as in vAmiga, and the code is lost; and it remembers nine codes, and does not
    /// tell when there were more: for comparisons with it only.
    pub like_vamiga: bool,
}

impl Default for Keyboard {
    fn default() -> Self {
        Keyboard {
            state: State::SelfTest,
            wait: SELF_TEST,
            code: FIRST_HELD,
            bits: 0,
            held: 0,
            bad: None,
            starts: true,
            starting: 0,
            typed: [0; 10],
            count: 0,
            overflow: false,
            down: 0,
            caps_light: false,
            like_vamiga: false,
        }
    }
}

impl Keyboard {
    /// `awake`: its start is long over and it waits for a key; otherwise it has just got power.
    pub fn new(awake: bool) -> Self {
        let state = if awake { State::Idle } else { State::SelfTest };
        Keyboard {
            state,
            starts: !awake,
            ..Self::default()
        }
    }

    /// A key (its raw code, 0 to $77) goes down or up. Caps Lock has a light: it reports each press, as down when the light goes on.
    pub fn key(&mut self, key: u8, down: bool) {
        let key = key & 0x7f;
        let was = self.down;
        self.down = if down {
            was | 1 << key
        } else {
            was & !(1 << key)
        };
        if self.down == was {
            return;
        }
        let mut up = !down;
        if key == CAPS_LOCK {
            if up {
                return;
            }
            self.caps_light = !self.caps_light;
            up = !self.caps_light;
        }
        if self.starts && !self.like_vamiga && matches!(self.state, State::SelfTest | State::Lost) {
            return; // the start reports what is held then
        }
        if self.count == self.typed.len() - self.like_vamiga as usize {
            self.overflow = !self.like_vamiga;
        } else {
            self.typed[self.count] = key | (up as u8) << 7;
            self.count += 1;
        }
    }

    pub fn caps_light(&self) -> bool {
        self.caps_light
    }

    /// Control and both Amiga keys are held: the keyboard resets the computer.
    pub fn resets(&self) -> bool {
        self.down & CONTROL_AMIGA_AMIGA == CONTROL_AMIGA_AMIGA
    }

    /// One colour clock. `line_held`: CIA A holds the serial line. A bit to give to CIA A when its clock line rises.
    pub fn clock(&mut self, line_held: bool) -> Option<bool> {
        let answered = !line_held && self.held >= ANSWER;
        self.held = if line_held { self.held + 1 } else { 0 };
        self.wait = self.wait.saturating_sub(1);
        match self.state {
            State::SelfTest => {
                if self.wait == 0 {
                    self.state = State::Lost;
                    self.wait = BIT;
                }
            }
            State::Lost => {
                if answered {
                    // A code nobody answered comes again, after a word of warning.
                    self.say(if self.bad.is_some() {
                        LAST_CODE_BAD
                    } else {
                        FIRST_HELD
                    });
                } else if self.wait == 0 {
                    self.wait = PATIENCE + BIT;
                } else if self.wait == BIT - RISE {
                    return Some(false);
                }
            }
            State::Sending => {
                if self.wait == BIT - RISE {
                    self.bits -= 1;
                    // Bits 6 to 0, then 7; a one pulls the line down.
                    return Some(self.code.rotate_left(1) >> self.bits & 1 == 0);
                }
                if self.wait == 0 {
                    self.wait = BIT;
                    if self.bits == 0 {
                        self.state = State::Asking;
                        self.wait = PATIENCE;
                    }
                }
            }
            State::Asking => {
                if answered {
                    self.next();
                } else if self.wait == 0 {
                    self.state = State::Lost;
                    self.wait = BIT;
                    if self.like_vamiga {
                        self.starts = true;
                    } else if !self.starts && self.code != LAST_CODE_BAD {
                        self.bad = Some(self.code);
                    }
                }
            }
            State::Idle => {
                if !line_held {
                    self.next();
                }
            }
        }
        None
    }

    fn say(&mut self, code: u8) {
        self.state = State::Sending;
        self.wait = BIT;
        self.code = code;
        self.bits = 8;
    }

    /// The last code was answered, or there was none.
    fn next(&mut self) {
        if let Some(bad) = self.bad.take() {
            self.say(bad);
        } else if self.starts {
            if self.code == FIRST_HELD {
                self.starting = if self.like_vamiga { 0 } else { self.down };
            }
            if self.starting != 0 {
                let key = self.starting.trailing_zeros() as u8;
                self.starting &= self.starting - 1;
                self.say(key);
            } else {
                self.starts = false;
                self.say(LAST_HELD);
            }
        } else if self.count > 0 {
            let code = self.typed[0];
            self.typed.copy_within(1.., 0);
            self.count -= 1;
            self.say(code);
        } else if std::mem::take(&mut self.overflow) {
            self.say(TOO_MANY);
        } else {
            self.state = State::Idle;
        }
    }
}
