//! A short tune of our own, played by Agnus and Paula alone: `cargo run --release --example tune -- tune.wav`.
//! The samples are computed here; a player writes the registers once per frame, as a game's does.
use rr_amiga_chipset::agnus::Agnus;
use rr_amiga_chipset::paula::Paula;
use rr_amiga_chipset::sound::Sound;
use std::f64::consts::TAU;

const RATE: u32 = 48_000;
const FRAMES: usize = 50 * 20;
/// Frames of one step of the tune.
const STEP: usize = 6;

/// AUDxPER for a note (0 is the C two octaves under middle C) with a wave of `length` bytes.
fn period(note: i32, length: usize) -> u16 {
    let hertz = 65.406 * 2f64.powf(note as f64 / 12.0);
    (3_546_895.0 / (hertz * length as f64)).round() as u16
}

struct Machine {
    ram: Vec<u8>,
    agnus: Agnus,
    paula: Paula,
}

impl Machine {
    fn write(&mut self, register: u16, value: u16) {
        self.agnus.write(register, value);
        let asked = self.paula.write(register, value);
        self.agnus.sound_requests(asked.words, asked.restarts);
    }

    fn sample(&mut self, at: usize, length: usize, wave: impl Fn(f64) -> f64) {
        for n in 0..length {
            self.ram[at + n] =
                (wave(n as f64 / length as f64).clamp(-1.0, 1.0) * 120.0) as i8 as u8;
        }
    }
}

fn main() -> std::io::Result<()> {
    let mut m = Machine {
        ram: vec![0; 0x80000],
        agnus: Agnus::new(),
        paula: Paula::new(),
    };
    let mut sound = Sound::new(RATE, true);
    // One turn of a soft lead, a bass and a hollow chord, then a drum and a hiss.
    m.sample(0x1000, 32, |t| {
        0.7 * (TAU * t).sin() + 0.25 * (2.0 * TAU * t).sin() + 0.15 * (3.0 * TAU * t).sin()
    });
    m.sample(0x1100, 64, |t| {
        0.8 * (1.0 - 2.0 * t) + 0.3 * (TAU * t).sin()
    });
    m.sample(0x1200, 32, |t| if t < 0.3 { 0.55 } else { -0.35 });
    m.sample(0x2000, 2048, |t| {
        (1.0 - t).powi(2) * (TAU * 22.0 * t.powf(0.45)).sin()
    });
    let noise = std::cell::Cell::new(0x1357_9bdfu32);
    m.sample(0x3000, 2048, |t| {
        let mut x = noise.get();
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        noise.set(x);
        (1.0 - t).powi(3) * (x as f64 / u32::MAX as f64 * 2.0 - 1.0) * 0.8
    });
    // A silent word, where a drum goes on when it is over.
    let chords = [[0, 3, 7], [-4, 0, 3], [3, 7, 10], [-2, 2, 5]];
    let lead = [
        24, -1, 27, 31, -1, 29, 27, -1, 24, -1, 20, 24, -1, 27, 24, -1, 27, -1, 31, 34, -1, 31, 29,
        27, 26, -1, 29, 26, -1, 22, 19, 22,
    ];
    let mut samples: Vec<[i16; 2]> = Vec::new();
    let mut frame = 0;
    let (mut loud_lead, mut queue) = (0i32, Vec::new());
    m.write(0x0a4, 16);
    m.write(0x0c4, 16);
    let mut now = 0u64;
    while frame < FRAMES {
        let bus = m.agnus.clock(&mut m.ram);
        let raised = m.agnus.interrupts();
        let asked = m.paula.clock(m.agnus.h, bus.register, bus.data, raised);
        m.agnus.sound_requests(asked.words, asked.restarts);
        if raised & 0x0020 != 0 {
            let step = frame / STEP;
            let bar = step / 16 % 4;
            let chord = chords[bar];
            if frame == 0 {
                queue.extend([
                    (0x0a0, 0),
                    (0x0a2, 0x1000),
                    (0x0b0, 0),
                    (0x0b2, 0x1100),
                    (0x0b4, 32),
                    (0x0c0, 0),
                    (0x0c2, 0x1200),
                    (0x096, 0x8207),
                ]);
            }
            // The chord, a note a frame: the old trick of three notes on one channel.
            queue.push((0x0c6, period(24 + chord[frame % 3], 32)));
            queue.push((0x0c8, if step % 4 == 3 { 8 } else { 15 }));
            loud_lead = (loud_lead - 1).max(0);
            if frame % STEP == 0 {
                let note = lead[step / 2 % 32];
                if step % 2 == 0 && note >= 0 && step >= 32 {
                    queue.push((0x0a6, period(note + 12, 32)));
                    loud_lead = 46;
                }
                let octave = if step % 4 == 2 { 12 } else { 0 };
                queue.push((0x0b6, period(chord[0] + octave, 64)));
                queue.push((0x0b8, if step % 2 == 0 { 52 } else { 30 }));
                // A drum: DMA off, the new sample, DMA on in the next frame.
                if step % 2 == 0 {
                    queue.push((0x096, 0x0008));
                }
            } else if frame % STEP == 1 && step % 2 == 0 {
                let (at, speed, volume) = if step % 8 == 0 {
                    (0x2000, 300, 64)
                } else if step % 8 == 4 {
                    (0x3000, 260, 40)
                } else {
                    (0x3400, 140, 16)
                };
                queue.extend([
                    (0x0d0, 0),
                    (0x0d2, at),
                    (0x0d4, 512),
                    (0x0d6, speed),
                    (0x0d8, volume),
                    (0x096, 0x8208),
                ]);
            } else if frame % STEP == 2 && step % 2 == 0 {
                queue.extend([(0x0d2, 0x4000), (0x0d4, 1)]);
            }
            queue.push((
                0x0a8,
                (loud_lead - (FRAMES as i32 - 50 - frame as i32).min(0).abs()).max(0) as u16,
            ));
            frame += 1;
        }
        now += 1;
        // The CPU's writes, four clocks apart.
        if now % 4 == 0 && !queue.is_empty() {
            let (register, value) = queue.remove(0);
            m.write(register, value);
        }
        if let Some(sample) = sound.clock(m.paula.sound(), false) {
            samples.push(sample);
        }
    }
    let fade = RATE as usize;
    let total = samples.len();
    // The Amiga puts two channels wholly on each side; for loudspeakers and headphones, a third of each goes to the other.
    let bytes: Vec<u8> = samples
        .iter()
        .enumerate()
        .flat_map(|(n, &[l, r])| {
            let (l, r, end) = (
                l as f64,
                r as f64,
                (total - n).min(fade) as f64 / fade as f64,
            );
            [(l * 0.67 + r * 0.33) * end, (r * 0.67 + l * 0.33) * end]
        })
        .flat_map(|x| (x as i16).to_le_bytes())
        .collect();
    let mut wav = Vec::new();
    wav.extend(b"RIFF");
    wav.extend((36 + bytes.len() as u32).to_le_bytes());
    wav.extend(b"WAVEfmt \x10\0\0\0\x01\0\x02\0");
    wav.extend(RATE.to_le_bytes());
    wav.extend((RATE * 4).to_le_bytes());
    wav.extend(b"\x04\0\x10\0data");
    wav.extend((bytes.len() as u32).to_le_bytes());
    wav.extend(bytes);
    std::fs::write(std::env::args().nth(1).unwrap_or("tune.wav".into()), wav)
}
