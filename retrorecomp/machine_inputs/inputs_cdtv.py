"""The stamp inputs that the Commodore CDTV alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # Its board and its drive, and its window's words (docs/AMIGA_CDTV.md). What it shares with the CD32 is in retrorecomp/stamp_inputs.py.
    ('cdtv',): (
        'native/amiga_cdtv/cdtv_board.cpp',
        'native/amiga_cdtv/cr511.cpp',
        'native/amiga_cdtv/cr511.h',
        'native/amiga_cdtv/tpi6525.h',
        'native/hostkit/words/cdtv.inc',        # its adapter's own game-menu words (tools/build_languages.word_file)
    ),
}
