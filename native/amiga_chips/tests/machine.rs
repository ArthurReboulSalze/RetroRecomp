//! The whole machine as the CPU sees it: memory map, waits, interrupts (no emulator needed).
use rr_amiga_chipset::machine::{Machine, Memory, PICTURE_LINES, PICTURE_WIDTH};

const CHIP: usize = 0x8_0000;

struct Board {
    chip: Vec<u8>,
    slow: Vec<u8>,
    fast: Vec<u8>,
    rom: Vec<u8>,
    picture: Vec<u16>,
    machine: Machine,
}

impl Board {
    /// Switched on, the ROM's overlay already off.
    fn new() -> Self {
        let mut board = Self::at_power_on();
        board.write(0xbf_e201, 3, true);
        board.write(0xbf_e001, 2, true);
        board
    }

    fn at_power_on() -> Self {
        let mut rom = vec![0; 0x4_0000];
        rom[..4].copy_from_slice(&[0x11, 0x11, 0x4e, 0xf9]);
        Board {
            chip: vec![0; CHIP],
            slow: vec![0; 0x8_0000],
            fast: vec![0; 0x10_0000],
            rom,
            picture: vec![0; PICTURE_WIDTH * PICTURE_LINES],
            machine: Machine::new(0, 0, 4),
        }
    }

    fn with<T>(&mut self, act: impl FnOnce(&mut Machine, &mut Memory) -> T) -> T {
        let mut memory = Memory {
            chip: &mut self.chip,
            slow: &mut self.slow,
            fast: &mut self.fast,
            rom: &self.rom,
            picture: &mut self.picture,
            samples: &mut [],
        };
        act(&mut self.machine, &mut memory)
    }

    fn read(&mut self, address: u32) -> (u16, u32) {
        self.with(|machine, memory| machine.read(memory, address, false))
    }

    fn write(&mut self, address: u32, value: u16, byte: bool) -> u32 {
        self.with(|machine, memory| machine.write(memory, address, value, byte))
    }

    fn custom(&mut self, register: u32, value: u16) {
        self.write(0xdf_f000 + register, value, false);
        self.clocks(2);
    }

    fn clocks(&mut self, count: usize) {
        for _ in 0..count {
            self.with(|machine, memory| machine.clock(memory));
        }
    }

    fn beam_to(&mut self, v: u16, h: u16) {
        while (self.machine.agnus.v, self.machine.agnus.h) != (v, h) {
            self.clocks(1);
        }
    }
}

#[test]
fn the_rom_answers_at_0_until_the_overlay_is_off() {
    let mut board = Board::at_power_on();
    assert_eq!(board.read(0).0, 0x1111);
    board.write(0xbf_e201, 3, true);
    board.write(0xbf_e001, 2, true);
    assert_eq!(board.read(0).0, 0);
    assert_eq!(board.read(0xfc_0002).0, 0x4ef9);
}

#[test]
fn an_overlay_that_is_over_never_comes_back() {
    let mut board = Board::at_power_on();
    board.machine.overlay_over = true;
    assert_eq!(board.read(0).0, 0);
    // The port's line as an input: high.
    board.write(0xbf_e201, 0, true);
    assert_eq!(board.read(0).0, 0);
    assert_eq!(board.read(0xfc_0002).0, 0x4ef9);
}

#[test]
fn every_memory_keeps_its_words_and_bytes() {
    let mut board = Board::new();
    for address in [0x1000, 0x20_1000, 0xc0_1000] {
        board.write(address, 0x1234, false);
        board.write(address + 1, 0x56, true);
        assert_eq!(board.read(address).0, 0x1256, "{address:x}");
    }
    assert_eq!(board.chip[0x1000..0x1002], [0x12, 0x56]);
    // Chip RAM is seen again above its end, and a write to the ROM does nothing.
    assert_eq!(board.read(0x1000 + CHIP as u32).0, 0x1256);
    board.write(0xfc_0000, 0, false);
    assert_eq!(board.read(0xfc_0000).0, 0x1111);
}

#[test]
fn the_cpu_waits_for_a_slot_of_the_chips_but_not_for_fast_ram() {
    let mut board = Board::new();
    // The memory refresh has clocks 1, 3 and 5 of every line.
    board.beam_to(40, 1);
    assert_eq!(board.read(0x20_0000).1, 0);
    assert_eq!(board.read(0x1000).1, 1);
    assert_eq!(board.machine.owners[2], 1);
    assert_eq!(board.read(0xc0_0000).1, 0);
    board.beam_to(40, 3);
    assert_eq!(board.read(0xc0_0000).1, 1);
}

#[test]
fn a_cia_answers_once_every_five_clocks() {
    let mut board = Board::new();
    let mut waits = Vec::new();
    for _ in 0..5 {
        waits.push(board.read(0xbf_e001).1);
        board.clocks(1);
    }
    // From a clock after an answer to the next one.
    assert_eq!(waits[1..], [4, 4, 4, 4]);
}

#[test]
fn a_blit_gives_the_cpu_a_slot_after_three_unless_it_is_greedy() {
    let mut longest = [0; 2];
    for (greedy, longest) in longest.iter_mut().enumerate() {
        let mut board = Board::new();
        board.custom(0x096, 0x8240 | (greedy as u16) << 10);
        board.beam_to(40, 0x20);
        board.custom(0x040, 0x0f00 | 0xf0);
        for pointer in [0x048, 0x04c, 0x050, 0x054] {
            board.custom(pointer, 1);
        }
        board.custom(0x058, 4 << 6 | 4);
        for _ in 0..20 {
            board.clocks(1);
            *longest = board.read(0x1000).1.max(*longest);
        }
    }
    assert!((3..=4).contains(&longest[0]), "{longest:?}");
    assert!(longest[1] > 20, "{longest:?}");
}

#[test]
fn a_timer_interrupts_the_cpu_and_its_reading_ends_that() {
    let mut board = Board::new();
    board.custom(0x09a, 0xc008);
    board.write(0xbf_ed01, 0x81, true);
    board.write(0xbf_e401, 10, true);
    board.write(0xbf_e501, 0, true);
    board.write(0xbf_ee01, 0x09, true);
    assert_eq!(board.machine.interrupt_level(), 0);
    board.clocks(100);
    assert_eq!(board.machine.interrupt_level(), 2);
    assert_eq!(board.read(0xbf_ed01 & !1).0 & 0xff, 0x81);
    board.clocks(10);
    board.custom(0x09c, 0x0008);
    board.clocks(8);
    assert_eq!(board.machine.interrupt_level(), 0);
}

#[test]
fn a_colour_written_by_the_cpu_is_in_the_picture_and_a_copy_is_a_snapshot() {
    let mut board = Board::new();
    board.custom(0x180, 0x0f00);
    board.beam_to(100, 0x80);
    board.custom(0x180, 0x000f);
    let saved = board.machine.clone();
    board.beam_to(102, 0);
    let row = |line: usize| line * PICTURE_WIDTH;
    assert_eq!(board.picture[row(100) + 0x60 * 4], 0xf00);
    assert_eq!(board.picture[row(100) + 0x90 * 4], 0x00f);
    let first = (board.picture.clone(), board.machine.owners);
    board.machine = saved;
    board.beam_to(102, 0);
    assert!(first == (board.picture.clone(), board.machine.owners));
}

#[test]
fn reading_a_register_that_only_takes_writes_writes_it() {
    let mut board = Board::new();
    board.custom(0x180, 0x0fff);
    // The word last seen on the chips' bus goes into the colour: here the zero read from chip RAM.
    board.read(0x1000);
    board.read(0xdf_f180);
    board.beam_to(100, 200);
    let drawn = board.picture[100 * PICTURE_WIDTH + 400] & 0xfff;
    assert_eq!(drawn, 0);
}

#[test]
fn the_ecs_and_sixty_hertz_show_in_the_registers_and_the_picture() {
    let mut board = Board::new();
    assert_eq!(board.read(0xdf_f07c).0, 0xffff);
    assert_eq!(board.machine.picture_width(), PICTURE_WIDTH);
    let mut board = Board::at_power_on();
    board.machine.model(true, true);
    assert_eq!(board.machine.picture_width(), 228 * 8);
    board.picture = vec![0; 228 * 8 * PICTURE_LINES];
    // DENISEID tells the ECS Denise; VPOSR's bit 7 is up in every other line.
    assert_eq!(board.read(0xdf_f07c).0, 0xfffc);
    let mut long = [0; 2];
    for _ in 0..20 {
        long[(board.read(0xdf_f004).0 >> 7 & 1) as usize] += 1;
        board.clocks(227);
    }
    assert!(long[0] > 5 && long[1] > 5, "{long:?}");
    // A frame of 263 lines, half of them a clock longer.
    let mut frames = Vec::new();
    for clock in 0u32..4 * 60_000 {
        if std::mem::take(&mut board.machine.frame_over) {
            frames.push(clock);
        }
        board.clocks(1);
    }
    let length = frames[2] - frames[1];
    assert!(
        (263 * 227 + 131..=263 * 227 + 132).contains(&length),
        "{length}"
    );
}

#[test]
fn the_window_of_a_frame_is_the_box_around_those_of_its_lines() {
    let mut board = Board::new();
    board.custom(0x08e, 0x2c81);
    board.custom(0x090, 0x2cc1);
    board.beam_to(100, 10);
    board.custom(0x08e, 0x2c71);
    board.beam_to(150, 10);
    board.custom(0x090, 0x2cd1);
    board.custom(0x08e, 0x2c81);
    board.beam_to(310, 0);
    assert_eq!(board.machine.window, [0x71, 0x2c, 0x1d1, 0x12c]);
}

#[test]
fn a_closed_window_is_not_noted() {
    let mut board = Board::new();
    board.beam_to(310, 0);
    assert_eq!(board.machine.window, [0; 4]);
}

#[test]
fn diwhigh_widens_the_window_noted() {
    let mut board = Board::new();
    board.machine.model(true, false);
    board.custom(0x08e, 0x2c81);
    board.custom(0x090, 0x2c40);
    // The window's start keeps its high bit clear; its stop loses the one DIWSTOP implies, then has it again.
    board.custom(0x1e4, 0x0100);
    board.beam_to(100, 10);
    assert_eq!(board.machine.window[..3], [0x81, 0x2c, 0x1ff]);
    board.machine.window = [0; 4];
    board.custom(0x1e4, 0x2100);
    board.beam_to(150, 0);
    assert_eq!(board.machine.window, [0x81, 100, 0x140, 150]);
}
