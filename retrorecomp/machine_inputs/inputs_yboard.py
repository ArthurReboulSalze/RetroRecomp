"""The stamp inputs that Sega Y Board alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Sega Y Board (in development, docs/SEGA_YBOARD.md).
    ('yboard',): (
        'native/sega_arcade/sega_ysprite.c',
        'native/sega_arcade/sega_ysprite.h',
        'native/yboard_board.c',
        'native/yboard_machine.c',
        'native/yboard_machine.h',
        'retrorecomp.yboard',
        'retrorecomp.yboard_board',
        'retrorecomp.yboard_catalogue',
    ),
}
