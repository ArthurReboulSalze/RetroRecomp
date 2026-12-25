//! The C interface (include/rr_amiga_chipset.h): what a host written in C or C++ calls.
use crate::agnus::{Agnus, Bus};
use crate::cia::Cia;
use crate::denise::{Denise, FINE_PIXELS, PIXELS};
use crate::keyboard::Keyboard;
use crate::machine::{Machine, Memory, PICTURE_LINES};
use crate::paula::{Paula, Requests};
use crate::ports::Port;
use crate::sound::Sound;
use crate::{Blitter, Registers, Slot};

#[repr(C)]
pub struct RrBlitSlot {
    /// 0 waiting, 1 idle, 2 taken, 3 read, 4 write.
    pub kind: u32,
    pub address: u32,
    pub data: u16,
}

/// Bytes a host must reserve (aligned to 8) for one Blitter.
#[no_mangle]
pub extern "C" fn rr_blitter_size() -> usize {
    std::mem::size_of::<Blitter>()
}

/// # Safety
/// `at` points to `rr_blitter_size()` writable bytes, aligned to 8.
#[no_mangle]
pub unsafe extern "C" fn rr_blitter_init(at: *mut Blitter) {
    at.write(Blitter::new());
}

/// # Safety
/// `blitter` was given to `rr_blitter_init`; `registers` is readable.
#[no_mangle]
pub unsafe extern "C" fn rr_blitter_start(blitter: *mut Blitter, registers: *const Registers) {
    let blitter = &mut *blitter;
    blitter.registers = *registers;
    blitter.write_b_data((*registers).data[1]);
    blitter.start();
}

/// # Safety
/// `blitter` was given to `rr_blitter_init`; `ram` holds `ram_size` bytes, a power of two.
#[no_mangle]
pub unsafe extern "C" fn rr_blitter_slot(
    blitter: *mut Blitter,
    ram: *mut u8,
    ram_size: usize,
    granted: i32,
    out: *mut RrBlitSlot,
) {
    let (kind, address, data) =
        match (*blitter).slot(std::slice::from_raw_parts_mut(ram, ram_size), granted != 0) {
            Slot::Waiting => (0, 0, 0),
            Slot::Idle => (1, 0, 0),
            Slot::Taken => (2, 0, 0),
            Slot::Read { address, data } => (3, address, data),
            Slot::Write { address, data } => (4, address, data),
        };
    *out = RrBlitSlot {
        kind,
        address,
        data,
    };
}

/// Bit 0: running, bit 1: busy, bit 2: zero.
///
/// # Safety
/// `blitter` was given to `rr_blitter_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_blitter_flags(blitter: *const Blitter) -> u32 {
    let blitter = &*blitter;
    blitter.running() as u32 | (blitter.busy() as u32) << 1 | (blitter.zero() as u32) << 2
}

/// # Safety
/// `blitter` was given to `rr_blitter_init`; `out` is writable.
#[no_mangle]
pub unsafe extern "C" fn rr_blitter_registers(blitter: *const Blitter, out: *mut Registers) {
    *out = (*blitter).registers;
}

#[repr(C)]
pub struct RrBus {
    pub owner: u32,
    pub address: u32,
    pub data: u16,
    pub register: u16,
}

#[no_mangle]
pub extern "C" fn rr_agnus_size() -> usize {
    std::mem::size_of::<Agnus>()
}

/// # Safety
/// `at` points to `rr_agnus_size()` writable bytes, aligned to 8.
#[no_mangle]
pub unsafe extern "C" fn rr_agnus_init(at: *mut Agnus, v: u16, h: u16) {
    let mut agnus = Agnus::new();
    (agnus.v, agnus.h) = (v, h);
    at.write(agnus);
}

/// # Safety
/// `agnus` was given to `rr_agnus_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_agnus_write(agnus: *mut Agnus, register: u16, value: u16) {
    (*agnus).write(register, value);
}

/// # Safety
/// `agnus` was given to `rr_agnus_init`; `ram` holds `ram_size` bytes, a power of two.
#[no_mangle]
pub unsafe extern "C" fn rr_agnus_clock(
    agnus: *mut Agnus,
    ram: *mut u8,
    ram_size: usize,
    out: *mut RrBus,
) {
    let Bus {
        owner,
        address,
        data,
        register,
    } = (*agnus).clock(std::slice::from_raw_parts_mut(ram, ram_size));
    *out = RrBus {
        owner: owner as u32,
        address,
        data,
        register,
    };
}

/// # Safety
/// `agnus` was given to `rr_agnus_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_agnus_beam(agnus: *const Agnus) -> u32 {
    ((*agnus).v as u32) << 16 | (*agnus).h as u32
}

/// Bit 0: the vertical display window is open. Bit 1: bitplane DMA is on. Bit 2: interlace (LACE) is on. Bit 3: the frame before this one
/// was a long one.
///
/// # Safety
/// `agnus` was given to `rr_agnus_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_agnus_flags(agnus: *const Agnus) -> u32 {
    (*agnus).window_is_open() as u32
        | ((*agnus).bitplane_dma() as u32) << 1
        | ((*agnus).interlaced() as u32) << 2
        | ((*agnus).was_long as u32) << 3
}

#[no_mangle]
pub extern "C" fn rr_denise_size() -> usize {
    std::mem::size_of::<Denise>()
}

/// # Safety
/// `at` points to `rr_denise_size()` writable bytes, aligned to 8.
#[no_mangle]
pub unsafe extern "C" fn rr_denise_init(at: *mut Denise) {
    at.write(Denise::new());
}

/// # Safety
/// `denise` was given to `rr_denise_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_denise_write(denise: *mut Denise, register: u16, value: u16) {
    (*denise).write(register, value);
}

/// # Safety
/// `denise` was given to `rr_denise_init`; `out` has room for four pixels.
#[no_mangle]
pub unsafe extern "C" fn rr_denise_clock(
    denise: *mut Denise,
    h: u16,
    register: u16,
    value: u16,
    out: *mut [u16; PIXELS],
) {
    *out = (*denise).clock(h, register, value);
}

/// The same clock as eight super high resolution pixels.
///
/// # Safety
/// `denise` was given to `rr_denise_init`; `out` has room for eight pixels.
#[no_mangle]
pub unsafe extern "C" fn rr_denise_clock_fine(
    denise: *mut Denise,
    h: u16,
    register: u16,
    value: u16,
    out: *mut [u16; FINE_PIXELS],
) {
    *out = (*denise).clock_fine(h, register, value);
}

/// Bit 0: the ECS's Denise. Bit 1: for comparisons with vAmiga only, sprites in super high resolution take colours 0 to 15.
///
/// # Safety
/// `denise` was given to `rr_denise_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_denise_kind(denise: *mut Denise, kind: u32) {
    (*denise).ecs = kind & 1 != 0;
    (*denise).like_vamiga = kind & 2 != 0;
}

/// CLXDAT as a read gives it; the read clears it.
///
/// # Safety
/// `denise` was given to `rr_denise_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_denise_collisions(denise: *mut Denise) -> u16 {
    (*denise).collisions()
}

/// What Paula asks for, after her clock or a CPU write to her registers.
///
/// # Safety
/// `agnus` was given to `rr_agnus_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_agnus_sound_requests(agnus: *mut Agnus, requests: u32) {
    (*agnus).sound_requests(requests as u8, (requests >> 8) as u8);
}

/// The interrupts Agnus raised in the clock that has just passed, as INTREQ bits.
///
/// # Safety
/// `agnus` was given to `rr_agnus_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_agnus_interrupts(agnus: *const Agnus) -> u16 {
    (*agnus).interrupts()
}

#[no_mangle]
pub extern "C" fn rr_paula_size() -> usize {
    std::mem::size_of::<Paula>()
}

/// # Safety
/// `at` points to `rr_paula_size()` writable bytes, aligned to 8.
#[no_mangle]
pub unsafe extern "C" fn rr_paula_init(at: *mut Paula) {
    at.write(Paula::new());
}

fn packed(requests: Requests) -> u32 {
    requests.words as u32 | (requests.restarts as u32) << 8
}

/// # Safety
/// `paula` was given to `rr_paula_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_paula_clock(
    paula: *mut Paula,
    h: u16,
    register: u16,
    value: u16,
    raised: u16,
) -> u32 {
    packed((*paula).clock(h, register, value, raised))
}

/// # Safety
/// `paula` was given to `rr_paula_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_paula_write(paula: *mut Paula, register: u16, value: u16) -> u32 {
    packed((*paula).write(register, value))
}

/// # Safety
/// `paula` was given to `rr_paula_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_paula_read(paula: *const Paula, register: u16) -> u16 {
    (*paula).read(register)
}

/// The interrupt level on the 68000's pins, 0 to 6.
///
/// # Safety
/// `paula` was given to `rr_paula_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_paula_interrupt_level(paula: *const Paula) -> u32 {
    (*paula).interrupt_level() as u32
}

/// # Safety
/// `paula` was given to `rr_paula_init`; `out` has room for four levels.
#[no_mangle]
pub unsafe extern "C" fn rr_paula_sound(paula: *const Paula, out: *mut [i16; 4]) {
    *out = (*paula).sound();
}

#[no_mangle]
pub extern "C" fn rr_sound_size() -> usize {
    std::mem::size_of::<Sound>()
}

/// # Safety
/// `at` points to `rr_sound_size()` writable bytes, aligned to 8.
#[no_mangle]
pub unsafe extern "C" fn rr_sound_init(at: *mut Sound, rate: u32, fixed_filter: i32) {
    at.write(Sound::new(rate, fixed_filter != 0));
}

/// 1 when a sample was due and written to `out`, else 0.
///
/// # Safety
/// `sound` was given to `rr_sound_init`; `levels` holds four levels, `out` has room for two samples.
#[no_mangle]
pub unsafe extern "C" fn rr_sound_clock(
    sound: *mut Sound,
    levels: *const [i16; 4],
    light_filter: i32,
    out: *mut [i16; 2],
) -> i32 {
    match (*sound).clock(*levels, light_filter != 0) {
        Some(sample) => {
            *out = sample;
            1
        }
        None => 0,
    }
}

/// The button lines of the two control ports that Paula reads, as bits 8 (left X), 10 (left Y: the mouse's right button), 12 and 14
/// (the same on the right) of POTGOR: a bit set is a button held.
///
/// # Safety
/// `paula` was given to `rr_paula_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_paula_buttons(paula: *mut Paula, held: u16) {
    (*paula).buttons = held;
}

#[no_mangle]
pub extern "C" fn rr_cia_size() -> usize {
    std::mem::size_of::<Cia>()
}

/// # Safety
/// `at` points to `rr_cia_size()` writable bytes, aligned to 8.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_init(at: *mut Cia, second: i32) {
    at.write(Cia::new(second != 0));
}

/// One tick of the E clock (five colour clocks): 1 when the interrupt line goes down in it.
///
/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_tick(cia: *mut Cia) -> i32 {
    (*cia).tick() as i32
}

/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_read(cia: *mut Cia, register: u8) -> u8 {
    (*cia).read(register)
}

/// A read without its effects.
///
/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_look(cia: *const Cia, register: u8) -> u8 {
    (*cia).look(register)
}

/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_write(cia: *mut Cia, register: u8, value: u8) {
    (*cia).write(register, value);
}

/// The pins of port A and B as the outside drives them; a pin nobody drives is 1.
///
/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_outside(cia: *mut Cia, a: u8, b: u8) {
    (*cia).outside = [a, b];
}

/// The pins of port A (0) or B (1).
///
/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_pins(cia: *const Cia, port: u32) -> u8 {
    (*cia).pins(port as usize & 1)
}

/// Bit 0: the interrupt line is down. Bit 1: the CIA holds the serial line.
///
/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_lines(cia: *const Cia) -> u32 {
    (*cia).interrupts() as u32 | ((*cia).holds_serial_line() as u32) << 1
}

/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_count_event(cia: *mut Cia) {
    (*cia).count_event();
}

/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_flag(cia: *mut Cia) {
    (*cia).flag();
}

/// # Safety
/// `cia` was given to `rr_cia_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_cia_serial_bit(cia: *mut Cia, bit: i32) {
    (*cia).serial_bit(bit != 0);
}

#[no_mangle]
pub extern "C" fn rr_keyboard_size() -> usize {
    std::mem::size_of::<Keyboard>()
}

/// `awake`: 0 if it gets power now, otherwise its start is over.
///
/// # Safety
/// `at` points to `rr_keyboard_size()` writable bytes, aligned to 16.
#[no_mangle]
pub unsafe extern "C" fn rr_keyboard_init(at: *mut Keyboard, awake: i32) {
    at.write(Keyboard::new(awake != 0));
}

/// A key goes down or up: its raw code, 0 to $77.
///
/// # Safety
/// `keyboard` was given to `rr_keyboard_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_keyboard_key(keyboard: *mut Keyboard, key: u8, down: i32) {
    (*keyboard).key(key, down != 0);
}

/// One colour clock: -1, or the bit for CIA A when the keyboard's clock line rises. `line_held`: bit 1 of CIA A's `rr_cia_lines`.
///
/// # Safety
/// `keyboard` was given to `rr_keyboard_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_keyboard_clock(keyboard: *mut Keyboard, line_held: i32) -> i32 {
    (*keyboard)
        .clock(line_held != 0)
        .map_or(-1, |bit| bit as i32)
}

/// Bit 0: control and both Amiga keys are held, the computer is to be reset. Bit 1: the light of Caps Lock.
///
/// # Safety
/// `keyboard` was given to `rr_keyboard_init`.
#[no_mangle]
pub unsafe extern "C" fn rr_keyboard_lines(keyboard: *const Keyboard) -> u32 {
    (*keyboard).resets() as u32 | ((*keyboard).caps_light() as u32) << 1
}

/// A control port, zeroed before its first use. `held`: 1 up, 2 down, 4 left, 8 right.
///
/// # Safety
/// `port` points to a `Port`.
#[no_mangle]
pub unsafe extern "C" fn rr_port_stick(port: *mut Port, held: u8) {
    (*port).stick(held);
}

/// # Safety
/// `port` points to a `Port`.
#[no_mangle]
pub unsafe extern "C" fn rr_port_mouse(port: *mut Port, x: i8, y: i8) {
    (*port).mouse(x, y);
}

/// A write to JOYTEST, for each of the two ports.
///
/// # Safety
/// `port` points to a `Port`.
#[no_mangle]
pub unsafe extern "C" fn rr_port_preset(port: *mut Port, value: u16) {
    (*port).preset(value);
}

/// JOY0DAT or JOY1DAT.
///
/// # Safety
/// `port` points to a `Port`.
#[no_mangle]
pub unsafe extern "C" fn rr_port_read(port: *const Port) -> u16 {
    (*port).read()
}

/// The caller's memory: sizes are powers of two, or 0 with a null pointer. `picture`: `rr_machine_picture_width()` times 313 pixels, or null.
#[repr(C)]
pub struct RrMemory {
    pub chip: *mut u8,
    pub slow: *mut u8,
    pub fast: *mut u8,
    pub rom: *const u8,
    pub chip_size: u32,
    pub slow_size: u32,
    pub fast_size: u32,
    pub rom_size: u32,
    pub picture: *mut u16,
    pub samples: *mut [i16; 2],
    pub sample_room: u32,
    /// 2: `picture` has room for two, and takes the frames in turn. Else one.
    pub pictures: u32,
}

unsafe fn slice<'a, T>(at: *mut T, size: usize) -> &'a mut [T] {
    if at.is_null() || size == 0 {
        &mut []
    } else {
        std::slice::from_raw_parts_mut(at, size)
    }
}

unsafe fn memory<'a>(m: *const RrMemory, machine: *const Machine) -> Memory<'a> {
    let (m, width) = (&*m, (*machine).picture_width());
    Memory {
        chip: slice(m.chip, m.chip_size as usize),
        slow: slice(m.slow, m.slow_size as usize),
        fast: slice(m.fast, m.fast_size as usize),
        rom: slice(m.rom as *mut u8, m.rom_size as usize),
        picture: slice(
            m.picture,
            width * PICTURE_LINES * m.pictures.clamp(1, 2) as usize,
        ),
        samples: slice(m.samples, m.sample_room as usize),
    }
}

#[no_mangle]
pub extern "C" fn rr_machine_size() -> usize {
    std::mem::size_of::<Machine>()
}

/// # Safety
/// `at` points to `rr_machine_size()` writable bytes, aligned to 16.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_init(at: *mut Machine, v: u16, h: u16, tick: u32, rate: u32) {
    let mut machine = Machine::new(v, h, tick as u8);
    machine.sound = (rate != 0).then(|| Sound::new(rate, true));
    at.write(machine);
}

/// # Safety
/// See `rr_machine_clock`. After `rr_machine_init`, before the first clock. Bit 0: the ECS Denise; bit 1: 60 Hz.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_model(m: *mut Machine, model: u32) {
    (*m).model(model & 1 != 0, model & 2 != 0);
}

/// # Safety
/// See `rr_machine_clock`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_picture_width(m: *const Machine) -> u32 {
    (*m).picture_width() as u32
}

/// # Safety
/// As for every function here: the pointers are valid, and `m` was initialised.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_clock(m: *mut Machine, mem: *const RrMemory) {
    (*m).clock(&mut memory(mem, m));
}

/// # Safety
/// See `rr_machine_clock`. `clocks` colour clocks, then `rr_machine_state`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_run(m: *mut Machine, mem: *const RrMemory, clocks: u32) -> u32 {
    let mut memory = memory(mem, m);
    for _ in 0..clocks {
        (*m).clock(&mut memory);
    }
    rr_machine_state(m)
}

/// # Safety
/// See `rr_machine_clock`. The interrupt level; bit 3: a frame has ended; bit 4: the last complete frame is in the second picture.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_state(m: *const Machine) -> u32 {
    (*m).interrupt_level() as u32 | ((*m).frame_over as u32) << 3 | (*m).whole_picture() << 4
}

/// # Safety
/// See `rr_machine_clock`. Clears bit 3 of `rr_machine_state`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_next_frame(m: *mut Machine) {
    (*m).frame_over = false;
}

/// # Safety
/// See `rr_machine_clock`; `window` has room for four. See `Machine::window`, which this clears.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_take_window(m: *mut Machine, window: *mut u16) {
    window.copy_from_nonoverlapping((*m).window.as_ptr(), 4);
    (*m).window = [0; 4];
}

/// # Safety
/// See `rr_machine_clock`. See `Machine::overlay_over`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_end_overlay(m: *mut Machine) {
    (*m).overlay_over = true;
}

/// # Safety
/// See `rr_machine_clock`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_like_vamiga(m: *mut Machine, on: i32, mouse: i32) {
    (*m).paula.like_vamiga = on & 1 != 0;
    (*m).agnus.like_vamiga = on & 1 != 0;
    (*m).keyboard.like_vamiga = on & 1 != 0;
    (*m).cia[0].like_vamiga = mouse != 0;
    (*m).denise.like_vamiga = on != 0;
}

/// # Safety
/// See `rr_machine_clock`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_read(
    m: *mut Machine,
    mem: *const RrMemory,
    address: u32,
    byte: i32,
    waited: *mut u32,
) -> u16 {
    let (value, clocks) = (*m).read(&mut memory(mem, m), address, byte != 0);
    *waited = clocks;
    value
}

/// # Safety
/// See `rr_machine_clock`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_write(
    m: *mut Machine,
    mem: *const RrMemory,
    address: u32,
    value: u16,
    byte: i32,
) -> u32 {
    (*m).write(&mut memory(mem, m), address, value, byte != 0)
}

/// # Safety
/// See `rr_machine_clock`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_interrupt_level(m: *const Machine) -> u32 {
    (*m).interrupt_level() as u32
}

/// # Safety
/// See `rr_machine_clock`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_owner(m: *const Machine) -> u32 {
    (*m).owner() as u32
}

/// # Safety
/// See `rr_machine_clock`. DMACONR now, without a read's wait.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_dmaconr(m: *const Machine) -> u16 {
    (*m).dmaconr()
}

/// # Safety
/// See `rr_machine_clock`. 257 owners, one per clock of the line.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_owners(m: *const Machine) -> *const u8 {
    (*m).owners.as_ptr()
}

/// # Safety
/// See `rr_machine_clock`. The count of samples since the last call.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_take_samples(m: *mut Machine) -> u32 {
    std::mem::take(&mut (*m).samples) as u32
}

/// # Safety
/// See `rr_machine_clock`. The chips inside, for the functions above.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_agnus(m: *mut Machine) -> *mut Agnus {
    &mut (*m).agnus
}

/// # Safety
/// See `rr_machine_agnus`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_paula(m: *mut Machine) -> *mut Paula {
    &mut (*m).paula
}

/// # Safety
/// See `rr_machine_agnus`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_cia(m: *mut Machine, second: u32) -> *mut Cia {
    &mut (*m).cia[(second & 1) as usize]
}

/// # Safety
/// See `rr_machine_agnus`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_keyboard(m: *mut Machine) -> *mut Keyboard {
    &mut (*m).keyboard
}

/// # Safety
/// See `rr_machine_agnus`.
#[no_mangle]
pub unsafe extern "C" fn rr_machine_port(m: *mut Machine, second: u32) -> *mut Port {
    &mut (*m).ports[(second & 1) as usize]
}
