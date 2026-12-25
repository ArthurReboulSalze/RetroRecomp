//! The two control ports: joysticks and mice as JOY0DAT and JOY1DAT show them.
//!
//! Original code (MIT), from the published hardware description. Each port has two counters driven by four lines, two for each direction. A
//! mouse sends pulses; a joystick's four switches sit on the same lines, so a program reads its directions from the lowest bits.

pub const UP: u8 = 1;
pub const DOWN: u8 = 2;
pub const LEFT: u8 = 4;
pub const RIGHT: u8 = 8;

#[derive(Clone, Copy, PartialEq, Eq, Debug, Default)]
#[repr(C)]
pub struct Port {
    x: u8,
    y: u8,
}

impl Port {
    /// The directions a joystick is held in. Its lines drive the two lowest bits; the counters above them stay.
    pub fn stick(&mut self, held: u8) {
        let lines = |first: u8, second: u8| {
            ((held & first != 0) as u8) << 1 | ((held & first != 0) != (held & second != 0)) as u8
        };
        self.x = self.x & !3 | lines(RIGHT, DOWN);
        self.y = self.y & !3 | lines(LEFT, UP);
    }

    /// A mouse moves: right and down count up.
    pub fn mouse(&mut self, x: i8, y: i8) {
        self.x = self.x.wrapping_add(x as u8);
        self.y = self.y.wrapping_add(y as u8);
    }

    /// A write to JOYTEST sets the six upper bits of all counters.
    pub fn preset(&mut self, value: u16) {
        self.x = self.x & 3 | value as u8 & !3;
        self.y = self.y & 3 | (value >> 8) as u8 & !3;
    }

    /// JOY0DAT or JOY1DAT.
    pub fn read(&self) -> u16 {
        (self.y as u16) << 8 | self.x as u16
    }
}
