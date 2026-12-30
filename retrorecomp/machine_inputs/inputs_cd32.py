"""The stamp inputs that the Amiga CD32 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # Akiko, and its window's words (docs/AMIGA_CD32.md). What it shares with the CDTV is in retrorecomp/stamp_inputs.py.
    ('cd32',): (
        'native/amiga_cd32/akiko.cpp',
        'native/amiga_cd32/akiko.h',
        'native/amiga_cd32/cd32_board.cpp',
        'native/hostkit/words/cd32.inc',        # its adapter's own game-menu words (tools/build_languages.word_file)
    ),
    # Its second core (machine_cores.py): RR-Chips in the place of vAmiga's chips.
    ('cd32/chips',): (
        'native/amiga_cd32/cd32_chips.cpp',
        'retrorecomp.amiga_cd32_chips',
    ),
}
