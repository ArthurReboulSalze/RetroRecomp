//! Paula and the sound output, against the published rules (no emulator needed).
use rr_amiga_chipset::agnus::Agnus;
use rr_amiga_chipset::paula::{Paula, State};
use rr_amiga_chipset::sound::{Sound, CLOCK_RATE};

struct Machine {
    ram: Vec<u8>,
    agnus: Agnus,
    paula: Paula,
}

impl Machine {
    fn new() -> Self {
        Machine {
            ram: vec![0; 0x80000],
            agnus: Agnus::new(),
            paula: Paula::new(),
        }
    }

    fn clock(&mut self) {
        let bus = self.agnus.clock(&mut self.ram);
        let asked = self.paula.clock(
            self.agnus.h,
            bus.register,
            bus.data,
            self.agnus.interrupts(),
        );
        self.agnus.sound_requests(asked.words, asked.restarts);
    }

    fn write(&mut self, register: u16, value: u16) {
        self.agnus.write(register, value);
        let asked = self.paula.write(register, value);
        self.agnus.sound_requests(asked.words, asked.restarts);
        self.clock();
        self.clock();
    }

    /// The changes of channel 0's level: the level, and how many clocks it lasted.
    fn heard(&mut self, clocks: usize) -> Vec<(i16, usize)> {
        let mut out = vec![(self.paula.sound()[0], 0)];
        for _ in 0..clocks {
            self.clock();
            let level = self.paula.sound()[0];
            if out.last().unwrap().0 == level {
                out.last_mut().unwrap().1 += 1;
            } else {
                out.push((level, 1));
            }
        }
        out
    }
}

#[test]
fn a_sample_plays_and_begins_again() {
    let mut m = Machine::new();
    m.ram[0x1000..0x1004].copy_from_slice(&[10, 20, 30, 0x80]);
    for (register, value) in [
        (0x0a0, 0),
        (0x0a2, 0x1000),
        (0x0a4, 2),
        (0x0a6, 200),
        (0x0a8, 64),
        (0x096, 0x8201),
    ] {
        m.write(register, value);
    }
    let heard = m.heard(5000);
    for (n, &(level, clocks)) in heard[1..heard.len() - 1].iter().enumerate() {
        assert_eq!(level, [10, 20, 30, -128][n % 4] * 64);
        assert_eq!(clocks, 200);
    }
    assert!(heard.len() > 20);
}

#[test]
fn the_first_interrupt_comes_with_the_first_word() {
    let mut m = Machine::new();
    for (register, value) in [(0x0a4, 100), (0x0a6, 200), (0x09a, 0xc080), (0x096, 0x8201)] {
        m.write(register, value);
    }
    while m.agnus.h != 0x0d || m.agnus.v != 1 {
        m.clock();
    }
    assert_eq!(m.paula.read(0x01e), 0);
    m.clock();
    assert_eq!(m.paula.read(0x01e), 0x0080);
    for _ in 0..10 {
        m.clock();
    }
    assert_eq!(m.paula.interrupt_level(), 4);
    m.write(0x09c, 0x0080);
    for _ in 0..10 {
        m.clock();
    }
    assert_eq!(m.paula.interrupt_level(), 0);
}

#[test]
fn a_word_written_by_the_cpu_plays_once() {
    let mut m = Machine::new();
    m.write(0x0a6, 300);
    m.write(0x0a8, 1);
    m.write(0x0aa, 0x05fb);
    assert_eq!(m.paula.read(0x01e), 0x0080);
    let heard = m.heard(1000);
    assert_eq!((heard[0].0, heard[1].0), (5, -5));
    // The interrupt was not cleared: nobody will bring another word.
    assert_eq!(m.paula.channel[0].state, State::Idle);
}

#[test]
fn every_interrupt_has_its_level() {
    for (bit, level) in [1, 1, 1, 2, 3, 3, 3, 4, 4, 4, 4, 5, 5, 6]
        .into_iter()
        .enumerate()
    {
        let mut m = Machine::new();
        m.write(0x09a, 0xffff);
        m.write(0x09c, 0x8000 | 1 << bit);
        for _ in 0..6 {
            m.clock();
        }
        assert_eq!(m.paula.interrupt_level(), level);
    }
}

#[test]
fn the_right_button_pulls_its_line_down() {
    let mut paula = Paula::new();
    paula.write(0x034, 0xff00);
    assert_eq!(paula.read(0x016), 0x5500);
    paula.buttons = 0x0400;
    assert_eq!(paula.read(0x016), 0x5100);
}

/// How loud a sine of `hertz` comes out, 1 for unchanged.
fn gain(hertz: f64, fixed: bool, light: bool) -> f64 {
    let mut sound = Sound::new(48_000, fixed);
    let (mut power, mut n) = (0f64, 0);
    for clock in 0..CLOCK_RATE / 2 {
        let level =
            (2.0 * std::f64::consts::PI * hertz * clock as f64 / CLOCK_RATE as f64).sin() * 8000.0;
        if let Some([left, _]) = sound.clock([level.round() as i16, 0, 0, 0], light) {
            n += 1;
            if n > 16_000 {
                power += (left as f64 / (8000.0 * 0.708)).powi(2);
            }
        }
    }
    (2.0 * power / (n - 16_000) as f64).sqrt()
}

#[test]
fn the_filters_follow_their_circuits() {
    let fixed = |f: f64| 1.0 / (1.0 + (f / 4420.97).powi(2)).sqrt();
    let light = |f: f64| {
        let (w, q) = (f / 3090.53, 0.5 * (6800.0f64 / 3900.0).sqrt());
        1.0 / ((1.0 - w * w).powi(2) + (w / q).powi(2)).sqrt()
    };
    for hertz in [100.0, 1000.0, 3000.0, 6000.0] {
        for (with_fixed, with_light) in [(false, false), (true, false), (false, true), (true, true)]
        {
            let wanted = if with_fixed { fixed(hertz) } else { 1.0 }
                * if with_light { light(hertz) } else { 1.0 };
            let found = gain(hertz, with_fixed, with_light);
            assert!(
                (found - wanted).abs() < 0.03,
                "{hertz} Hz, fixed {with_fixed}, light {with_light}: {found} instead of {wanted}"
            );
        }
    }
}

#[test]
fn the_sides_are_the_amigas() {
    let mut sound = Sound::new(48_000, true);
    let (mut last, mut samples) = ([0; 2], 0);
    for _ in 0..CLOCK_RATE / 100 {
        if let Some(sample) = sound.clock([1000, 0, 0, 1000], false) {
            last = sample;
            samples += 1;
        }
    }
    assert!(last[0] > 900 && last[1] == 0);
    assert!((479..=480).contains(&samples));
}
