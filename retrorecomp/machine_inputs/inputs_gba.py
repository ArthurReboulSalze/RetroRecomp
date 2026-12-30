"""The stamp inputs that Game Boy Advance alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    ('gba',): (
        'native/gba_driver.h',
        'native/gba_machine.cpp',
        'native/gba_machine.h',
        'native/hostkit/words/gba.inc',      # its adapter's own game-menu words (tools/build_languages.word_file)
        'retrorecomp.gba',
        'retrorecomp.gba_analysis',
        'retrorecomp.gba_bios',
        'retrorecomp.gba_build',
        'retrorecomp.gba_conversion',
        'retrorecomp.gba_engine',
        'retrorecomp.gba_knowledge',
        'retrorecomp.gba_link',
        'retrorecomp.gba_patches',
        'retrorecomp.gba_player',
    ),
}
