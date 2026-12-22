"""The stamp inputs that Sega System 32 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Sega System 32 (in development, developer only): its catalogue and romset reader, the
    # staged V60 core of MAME with its stand-in for emu.h, the board with its picture and its sound, the V60 decoder and the generator of the
    # native steps. No game is delivered yet: these move only its own stamp.
    # Its bounded ZIP reading and its sound Z80 come from the shared groups its profile names (`stamp_groups`), its sound and I/O chips from the
    # neutral chips below.
    ('sys32',): (
        'native/sys32_machine/mame/corefloat.h',
        'native/sys32_machine/mame/emu.h',
        'native/sys32_machine/mame_v25/emu.h',
        'native/sys32_machine/mame_v25/endianness.h',
        'native/sys32_machine/mame_v25/logmacro.h',
        'native/sys32_machine/mame_v25/necdasm.h',
        'native/sys32_machine/sys32_arcade.cpp',
        'native/sys32_machine/sys32_board.c',
        'native/sys32_machine/sys32_board.h',
        'native/sys32_machine/sys32_eeprom.c',
        'native/sys32_machine/sys32_extra.c',
        'native/sys32_machine/sys32_extra.h',
        'native/sys32_machine/sys32_gun_save.c',
        'native/sys32_machine/sys32_native.cpp',
        'native/sys32_machine/sys32_native.h',
        'native/sys32_machine/sys32_sched.c',
        'native/sys32_machine/sys32_sched.h',
        'native/sys32_machine/sys32_sound.c',
        'native/sys32_machine/sys32_sound.h',
        'native/sys32_machine/sys32_state.c',
        'native/sys32_machine/sys32_state.h',
        'native/sys32_machine/sys32_v25.cpp',
        'native/sys32_machine/sys32_v25.h',
        'native/sys32_machine/sys32_v60.cpp',
        'native/sys32_machine/sys32_v60.h',
        'native/sys32_machine/sys32_video.c',
        'native/sys32_machine/sys32_video.h',
        'native/sys32_machine/sys32_walk.c',
        'retrorecomp.sys32',
        'retrorecomp.sys32_board',
        'retrorecomp.sys32_catalogue',
        'retrorecomp.sys32_codegen',
        'retrorecomp.sys32_machine',
        'retrorecomp.sys32_mame',
        'retrorecomp.sys32_v60',
    ),
}
