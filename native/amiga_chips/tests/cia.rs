//! The CIAs, the keyboard and the ports, against the published rules (no emulator needed).
use rr_amiga_chipset::cia::Cia;
use rr_amiga_chipset::keyboard::Keyboard;
use rr_amiga_chipset::paula::Paula;
use rr_amiga_chipset::ports::{Port, DOWN, LEFT, RIGHT, UP};

fn ticks(cia: &mut Cia, count: usize) -> usize {
    (0..count).filter(|_| cia.tick()).count()
}

/// Timer A with `latch`, its interrupt allowed, started by `control`.
fn timer(latch: u16, control: u8) -> Cia {
    let mut cia = Cia::new(false);
    cia.write(13, 0x81);
    cia.write(4, latch as u8);
    cia.write(5, (latch >> 8) as u8);
    ticks(&mut cia, 4);
    cia.write(14, control);
    cia
}

#[test]
fn a_timer_runs_out_every_latch_plus_one_ticks() {
    let mut cia = timer(709, 0x01);
    let mut at = Vec::new();
    for tick in 0..4000 {
        if cia.tick() {
            at.push(tick);
            cia.read(13);
        }
    }
    assert!(at.len() >= 5);
    assert!(at.windows(2).all(|two| two[1] - two[0] == 710), "{at:?}");
}

#[test]
fn a_single_run_stops_by_itself() {
    let mut cia = timer(20, 0x09);
    assert_eq!(ticks(&mut cia, 1000), 1);
    assert_eq!(cia.look(14) & 1, 0);
    assert_eq!((cia.look(4), cia.look(5)), (20, 0));
}

#[test]
fn timer_b_counts_timer_a() {
    let mut cia = timer(9, 0x01);
    cia.write(13, 0x03);
    cia.write(13, 0x82);
    cia.write(6, 4);
    cia.write(7, 0);
    cia.write(15, 0x41);
    let first = (0..1000).find(|_| cia.tick()).unwrap();
    cia.read(13);
    assert!(first <= 60);
    assert_eq!((1..1000).find(|_| cia.tick()), Some(50));
}

#[test]
fn a_masked_source_is_seen_but_does_not_interrupt_and_a_read_clears_it() {
    let mut cia = timer(20, 0x09);
    cia.write(13, 0x01);
    assert_eq!(ticks(&mut cia, 100), 0);
    assert_eq!(cia.read(13), 0x01);
    ticks(&mut cia, 3);
    assert_eq!(cia.read(13), 0x00);
}

#[test]
fn a_line_still_down_asks_paula_again() {
    let mut paula = Paula::new();
    paula.clock(0, 0x1fe, 0, 0x0008);
    paula.write(0x09c, 0x0008);
    assert_eq!(paula.intreq & 0x0008, 0x0008);
    paula.clock(1, 0x1fe, 0, 0);
    paula.write(0x09c, 0x0008);
    assert_eq!(paula.intreq & 0x0008, 0);
}

fn set(cia: &mut Cia, value: u32) {
    for register in (8..=10).rev() {
        cia.write(register, (value >> ((register - 8) * 8)) as u8);
        cia.tick();
    }
}

#[test]
fn the_event_counter_holds_still_while_it_is_read_and_wakes_the_alarm() {
    let mut cia = Cia::new(true);
    cia.write(13, 0x84);
    set(&mut cia, 0x0123fe);
    cia.write(15, 0x80);
    set(&mut cia, 0x012401);
    cia.write(15, 0);
    let mut woke = Vec::new();
    for line in 1..=5 {
        cia.count_event();
        if ticks(&mut cia, 45) > 0 {
            woke.push(line);
        }
        if line == 1 {
            assert_eq!(cia.read(10), 0x01); // from here on the number is held
        }
    }
    assert_eq!(woke, [3]);
    assert_eq!((cia.read(9), cia.read(8)), (0x23, 0xff));
    assert_eq!((cia.read(9), cia.read(8)), (0x24, 0x03));
}

#[test]
fn port_pins_are_the_register_where_it_drives_and_the_outside_elsewhere() {
    let mut cia = Cia::new(false);
    cia.outside = [0x7f, 0xff]; // the fire button of the second port
    cia.write(2, 0x03);
    cia.write(0, 0x02);
    assert_eq!(cia.read(0), 0x7e);
}

/// Runs until the CIA has a byte; the key code in it.
fn received(keyboard: &mut Keyboard, cia: &mut Cia, clocks: usize) -> Option<u8> {
    for clock in 0..clocks {
        if clock % 5 == 0 {
            cia.tick();
        }
        if let Some(bit) = keyboard.clock(cia.holds_serial_line()) {
            cia.serial_bit(bit);
        }
        if cia.look(13) & 0x88 == 0x88 {
            cia.read(13);
            ticks(cia, 3);
            return Some(!cia.read(12).rotate_right(1));
        }
    }
    None
}

fn answer(keyboard: &mut Keyboard, cia: &mut Cia) {
    for control in [0x40, 0x00] {
        cia.write(14, control);
        received(keyboard, cia, 300);
    }
}

fn listening() -> Cia {
    let mut cia = Cia::new(false);
    cia.write(13, 0x88);
    cia
}

#[test]
fn keys_wait_for_the_answer_to_the_one_before() {
    let (mut keyboard, mut cia) = (Keyboard::new(true), listening());
    keyboard.key(0x45, true);
    keyboard.key(0x45, false);
    assert_eq!(received(&mut keyboard, &mut cia, 2000), Some(0x45));
    assert_eq!(received(&mut keyboard, &mut cia, 100_000), None);
    answer(&mut keyboard, &mut cia);
    assert_eq!(received(&mut keyboard, &mut cia, 2000), Some(0xc5));
}

#[test]
fn a_key_nobody_answered_comes_again() {
    let (mut keyboard, mut cia) = (Keyboard::new(true), listening());
    keyboard.key(0x20, true);
    assert_eq!(received(&mut keyboard, &mut cia, 2000), Some(0x20));
    // Eight single bits, 143 milliseconds apart, make a byte of ones.
    assert_eq!(received(&mut keyboard, &mut cia, 4_100_000), Some(0xff));
    for code in [0xf9, 0x20] {
        answer(&mut keyboard, &mut cia);
        assert_eq!(received(&mut keyboard, &mut cia, 2000), Some(code));
    }
    answer(&mut keyboard, &mut cia);
    assert_eq!(received(&mut keyboard, &mut cia, 10_000), None);
}

#[test]
fn the_start_reports_the_keys_held() {
    let (mut keyboard, mut cia) = (Keyboard::new(false), listening());
    keyboard.key(0x64, true);
    assert_eq!(received(&mut keyboard, &mut cia, 8_000_000), Some(0xff));
    for code in [0xfd, 0x64, 0xfe] {
        answer(&mut keyboard, &mut cia);
        assert_eq!(received(&mut keyboard, &mut cia, 2000), Some(code));
    }
}

#[test]
fn caps_lock_has_a_light_and_three_keys_reset() {
    let (mut keyboard, mut cia) = (Keyboard::new(true), listening());
    for code in [0x62, 0xe2] {
        keyboard.key(0x62, true);
        keyboard.key(0x62, false);
        assert_eq!(keyboard.caps_light(), code == 0x62);
        assert_eq!(received(&mut keyboard, &mut cia, 2000), Some(code));
        answer(&mut keyboard, &mut cia);
    }
    for key in [0x63, 0x66, 0x67] {
        assert!(!keyboard.resets());
        keyboard.key(key, true);
    }
    assert!(keyboard.resets());
}

#[test]
fn sticks_and_mice() {
    let mut port = Port::default();
    // The published test: right is bit 1, left bit 9, down bit 1 xor bit 0, up bit 9 xor bit 8.
    for held in 0..16u8 {
        port.stick(held);
        let read = port.read();
        assert_eq!(read >> 1 & 1 != 0, held & RIGHT != 0);
        assert_eq!(read >> 9 & 1 != 0, held & LEFT != 0);
        assert_eq!((read >> 1 ^ read) & 1 != 0, held & DOWN != 0);
        assert_eq!((read >> 9 ^ read >> 8) & 1 != 0, held & UP != 0);
    }
    port.stick(0);
    port.preset(0xffff);
    assert_eq!(port.read(), 0xfcfc);
    port.mouse(5, -1);
    assert_eq!(port.read(), 0xfb01);
}
