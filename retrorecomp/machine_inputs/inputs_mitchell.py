"""The stamp inputs that Mitchell's Kabuki board alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # Mitchell's Kabuki board (experimental, in development, docs/MITCHELL.md).
    ('mitchell',): (
        'native/mitchell_machine/mitchell_arcade.c',
        'native/mitchell_machine/mitchell_board.c',
        'native/mitchell_machine/mitchell_board.h',
        'native/mitchell_machine/mitchell_video.c',
        'native/mitchell_machine/mitchell_video.h',
        'native/ym_opll/ym_opll.cpp',       # neutral: a machine that takes the YM2413 adds its id
        'native/ym_opll/ym_opll.h',
        'retrorecomp.ym_opll',
        'retrorecomp.mitchell',
        'retrorecomp.mitchell_board',
        'retrorecomp.mitchell_catalogue',
    ),
}
