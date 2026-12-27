"""The stamp inputs that Konami 68000 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Konami 68000 boards (experimental, in development, docs/KONAMI.md): their own files.
    # The trunk, in every family's game, then each family's own file and module, then the chips that several families use (docs/KONAMI.md, section 8).
    ('konami',): (
        'native/konami_machine/konami_arcade.c',
        'native/konami_machine/konami_board.c',
        'native/konami_machine/konami_board.h',
        'native/konami_machine/konami_internal.h',
        'native/konami_machine/sprite_cell.h',
        'retrorecomp.konami_board',
        'retrorecomp.konami_catalogue',
        'retrorecomp.konami_machine',
        'retrorecomp.konami_sets',
        'retrorecomp.konami_unit',
    ),
    ('konami/base',): (
        'native/konami_machine/konami_board1.c',
        'retrorecomp.konami_base',
    ),
    ('konami/tmnt2',): (
        'native/konami_machine/k053245.c',
        'native/konami_machine/k053245.h',
        'native/konami_machine/k053260.c',
        'native/konami_machine/k053260.h',
        'native/konami_machine/k054000.c',
        'native/konami_machine/k054000.h',
        'native/konami_machine/konami_board2.c',
        'native/konami_machine/konami_zoom.h',
        'retrorecomp.konami_tmnt2',
    ),
    ('konami/xmen',): (
        'native/konami_machine/konami_board3.c',
        'retrorecomp.konami_xmen',
    ),
    ('konami/rungun',): (
        'native/konami_machine/k053936.h',
        'native/konami_machine/konami_board4.c',
        'retrorecomp.konami_rungun',
    ),
    ('konami/base', 'konami/tmnt2'): (
        'native/konami_machine/k051960.c',
        'native/konami_machine/k051960.h',
    ),
    ('konami/base', 'konami/tmnt2', 'konami/xmen'): (
        'native/konami_machine/k052109.c',
        'native/konami_machine/k052109.h',
    ),
    ('konami/tmnt2', 'konami/xmen'): (
        'native/konami_machine/konami_layers.c',
        'native/konami_machine/konami_layers.h',
    ),
    ('konami/tmnt2', 'konami/xmen', 'konami/rungun'): (
        'native/konami_machine/er5911.c',
        'native/konami_machine/er5911.h',
    ),
    ('konami/xmen', 'konami/rungun'): (
        'native/konami_machine/k053247.c',
        'native/konami_machine/k053247.h',
        'native/konami_machine/k054321.c',
        'native/konami_machine/k054321.h',
        'native/konami_machine/k054539.c',
        'native/konami_machine/k054539.h',
        'native/konami_machine/konami_volumes.h',
    ),
}
