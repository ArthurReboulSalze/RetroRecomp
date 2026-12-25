"""The stamp inputs that Commodore Amiga alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # RR-Chips, the Amiga 500's second core (machine_cores.py): its stamps only, never the primary core's.
    ('amiga/chips',): (
        'retrorecomp.amiga_chips',
        'native/amiga_chips/Cargo.lock',
        'native/amiga_chips/Cargo.toml',
        'native/amiga_chips/check/cpu68000/SubComponent.h',
        'native/amiga_chips/check/cpu68000/utl/hints.h',
        'native/amiga_chips/check/cpu68000/utl/support/Bits.h',
        'native/amiga_chips/check/cpu68000/vaconfig.h',
        'native/amiga_chips/include/rr_amiga_chipset.h',
        'native/amiga_chips/session/CMakeLists.txt',
        'native/amiga_chips/session/RrBlitterShape.h',
        'native/amiga_chips/session/game_cpu.cpp',
        'native/amiga_chips/session/game_cpu.h',
        'native/amiga_chips/session/session.cpp',
        'native/amiga_chips/src/agnus.rs',
        'native/amiga_chips/src/capi.rs',
        'native/amiga_chips/src/cia.rs',
        'native/amiga_chips/src/copper.rs',
        'native/amiga_chips/src/denise.rs',
        'native/amiga_chips/src/keyboard.rs',
        'native/amiga_chips/src/lib.rs',
        'native/amiga_chips/src/machine.rs',
        'native/amiga_chips/src/paula.rs',
        'native/amiga_chips/src/ports.rs',
        'native/amiga_chips/src/sound.rs',
    ),
}
