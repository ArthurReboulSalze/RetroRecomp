"""The stamp inputs that Amstrad CPC alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Amstrad CPC (in development, developer only): its disk reader and firmware table, its chips (CRTC, Gate Array, PPI and
    # keyboard) and the uPD765 with the DSK / EXTENDED DSK reader (machine-neutral, the CPC its first user; the ZX Spectrum +3
    # would make it a shared group). The game (cpc_player.c) is built by developers only so far: these move only the CPC's own
    # stamp.
    ('cpc',): (
        'native/hostkit/words/cpc.inc',         # its adapter's own game-menu words (tools/build_languages.word_file)
        'native/cpc_machine/cpc_boot_input.h',
        'native/cpc_machine/cpc_bus.h',
        'native/cpc_machine/cpc_crtc.c',
        'native/cpc_machine/cpc_crtc.h',
        'native/cpc_machine/cpc_gate_array.c',
        'native/cpc_machine/cpc_gate_array.h',
        'native/cpc_machine/cpc_glue.inc',
        'native/cpc_machine/cpc_headless.inc',
        'native/cpc_machine/cpc_machine.c',
        'native/cpc_machine/cpc_machine.h',
        'native/cpc_machine/cpc_native_main.c',
        'native/cpc_machine/cpc_player.c',
        'native/cpc_machine/cpc_reference_main.c',
        'native/cpc_machine/cpc_ppi.c',
        'native/cpc_machine/cpc_ppi.h',
        'native/cpc_machine/cpc_state.c',
        'native/cpc_machine/cpc_state_file.inc',
        'native/cpc_machine/cpc_state.h',
        'native/upd765/dsk_image.c',
        'native/upd765/dsk_image.h',
        'native/upd765/upd765.c',
        'native/upd765/upd765.h',
        'native/hostkit/adapters/rrhk_boot_keys.h',
        'native/hostkit/adapters/rrhk_cpc_keys.h',
        'retrorecomp.cpc_build',
        'retrorecomp.cpc_conversion',
        'retrorecomp.cpc_disk',
        'retrorecomp.cpc_firmware',
        'retrorecomp.cpc_keys',
        'retrorecomp.cpc_roms',
        'retrorecomp.cpc_routes',
        'retrorecomp.cpc_timing',
    ),
}
