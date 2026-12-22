"""The stamp inputs that Sega System 24 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Sega System 24 (in development, docs/SEGA_SYSTEM24.md).
    ('sys24',): (
        'native/sega_arcade/sega24_video.c',
        'native/sega_arcade/sega24_video.h',
        'native/sys24_board.c',
        'native/sys24_loader.c',
        'native/sys24_machine.c',
        'native/sys24_machine.h',
        'retrorecomp.sys24_board',
        'retrorecomp.sys24',
        'retrorecomp.sys24_catalogue',
    ),
}
