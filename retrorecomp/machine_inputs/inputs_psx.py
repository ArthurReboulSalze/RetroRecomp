"""The stamp inputs that Sony PlayStation alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Sony PlayStation (experimental, docs/PLAYSTATION.md): its disc and BIOS readers, its input module, the pack of the disc,
    # the preparation of the pinned Beetle PSX machine, the session that drives it and the machine's notices.
    ('psx',): (
        'native/hostkit/words/psx.inc',         # its adapter's own game-menu words (tools/build_languages.word_file)
        'native/psx_controls.h',                # the controls of both cores (hostkit/adapters/rrhk_psx.c, psxr_machine/psxr_main.c)
        'native/psx_machine/CMakeLists.txt',
        'native/psx_machine/psx_main.c',
        'native/psx_machine/psx_observe.c',
        'native/psx_machine/psx_reference.c',
        'native/psx_machine/psx_session.c',
        'native/psx_machine/psx_session.h',
        # the resource layout of the Vulkan renderer's prebuilt shaders, in place of upstream's SPIRV-Cross (Apache-2.0)
        'native/psx_machine/psx_spirv_reflect.c',
        # HDR switched off for the Vulkan renderer (its upstream transform and tables are not compiled)
        'native/psx_machine/psx_hdr_none.c',
        'retrorecomp.psx',
        'retrorecomp.psx_beetle',
        'retrorecomp.psx_bios',
        'retrorecomp.psx_build',
        'retrorecomp.psx_conversion',
        # the damaged copies of a quick state on console16_state.c's envelope (RR16ST1); the PC Engine, the Mega-CD and the CD-i join
        # when their stamps may move (they carry copies of the same list)
        'retrorecomp.psx_native',
        'retrorecomp.psx_knowledge',
        'retrorecomp.psx_pack',
        # the light gun of each port for the games that read one (a reviewed table by serial)
        'retrorecomp.psx_guns',
        # static candidates of the disc's code (trial of 28 November 2026; no conversion calls it yet)
        'retrorecomp.psx_static',
        # the converter's CHD reader (libchdr, the PC Engine CD's pin): a CHD's sectors for the game key and the disc pack
    ),
    # PSXRecomp, the PlayStation's second core (machine_cores.py): its stamps only, never the primary core's.
    ('psx/psxrecomp',): (
        'retrorecomp.psxr_engine',
        'retrorecomp.psxr_conversion',
        'retrorecomp.psxr_window',
        'retrorecomp.psxr_report',
        'retrorecomp.psxr_script',
        'retrorecomp.psxr_parts',
        'native/psxr_machine/psxr_main.c',      # our main over the host kit, in place of the engine's front end
        'native/psxr_machine/psxr_video.c', 'native/psxr_machine/psxr_video.h',    # its picture and its graphics page
        # pieces of the engine written again from the hardware's documentation (psxr_parts.py)
        'native/psxr_machine/clean/psxr_drive.h', 'native/psxr_machine/clean/psxr_edges.h', 'native/psxr_machine/clean/psxr_notice.h', 'native/psxr_machine/clean/psxr_polyline.h',
        'native/psxr_machine/clean/psxr_scanout.h', 'native/psxr_machine/clean/psxr_voice.h',
        'native/psxr_machine/psxr_rows.h',      # the engine's CPU picture, a row at a time (psxr_engine.OURS)
        'native/psxr_machine/psxr_card.h',      # the card's picture, filled and reduced by the card (the same)
        'native/psxr_machine/psxr_match.inc',       # a match: the digest and the host's card (psxr_main.c includes it)
        'native/psxr_machine/psxr_gun.inc',     # the light gun (the same)
        'native/psxr_machine/psxr_display.h',       # where the picture stands on a television's screen (the same)
        'native/psxr_machine/psxr_translated.h',        # the clock inside translated code (the same)
        'native/psxr_machine/psxr_break.h',     # a BREAK that the game handles itself (the same)
        'native/psxr_machine/psxr_precision.h',         # PGXP inside translated code (the same)
        'native/psxr_machine/psxr_pack.cpp', 'native/psxr_machine/psxr_pack.hpp',      # its discs, read out of the game's own file
        'licenses/psxrecomp-game.md',           # the page its games open their notices with
    ),
}
