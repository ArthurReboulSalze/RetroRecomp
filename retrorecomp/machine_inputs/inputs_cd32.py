"""The stamp inputs that the Amiga CD32 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # Its discs, its ROMs, the machine and its board, Akiko (docs/AMIGA_CD32.md).
    ('cd32',): (
        'native/amiga_cd32/CMakeLists.txt',
        'native/amiga_cd32/cd32_code.cpp',
        'native/amiga_cd32/cd32_code.h',
        'native/amiga_cd32/cd32_disc.cpp',
        'native/amiga_cd32/cd32_disc.h',
        'native/amiga_cd32/cd32_game.cpp',
        'native/amiga_cd32/cd32_host.h',
        'native/amiga_cd32/cd32_machine.cpp',
        'native/amiga_cd32/cd32_machine.h',
        'native/amiga_cd32/cd32_reference.cpp',
        'native/amiga_cd32/cd32_sound.cpp',
        'native/amiga_cd32/cd32_sound.h',
        'native/amiga_cd32/cd32_view.h',
        'native/amiga_cd32/cd_board.h',
        'native/hostkit/adapters/rrhk_amiga_cd.inc',
        'native/hostkit/adapters/rrhk_amiga_keys.h',
        'retrorecomp.amiga_cd32',
        'retrorecomp.amiga_cd32_build',
        'retrorecomp.amiga_cd32_conversion',
        'retrorecomp.amiga_cd32_disc',
        'retrorecomp.amiga_cd32_rom',
        'retrorecomp.amiga_cd32_vamiga',
        'retrorecomp.quick_state_damage',
        'native/amiga_cd32/akiko.cpp',
        'native/amiga_cd32/akiko.h',
        'native/amiga_cd32/cd32_board.cpp',
        'native/hostkit/words/cd32.inc',        # its adapter's own game-menu words (tools/build_languages.word_file)
    ),
}
