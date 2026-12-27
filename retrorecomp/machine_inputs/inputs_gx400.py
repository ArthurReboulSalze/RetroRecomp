"""The stamp inputs that Konami GX400 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # Konami's GX400 family (experimental, in development, docs/KONAMI_GX400.md), and what it shares with the Konami 68000 boards.
    ('gx400',): (
        'native/gx400_machine/gx400_arcade.c',
        'native/gx400_machine/gx400_board.c',
        'native/gx400_machine/gx400_board.h',
        'native/gx400_machine/gx400_psg.c',
        'native/gx400_machine/gx400_psg.h',
        'native/gx400_machine/gx400_video.c',
        'native/gx400_machine/gx400_video.h',
        'native/k051649/k051649.c',       # neutral: a machine that takes one adds its id
        'native/k051649/k051649.h',
        'native/ym_opl/ym_opl.cpp',
        'native/ym_opl/ym_opl.h',
        'retrorecomp.ym_opl',
        'native/gx400_machine/vlm5030.c',
        'native/gx400_machine/vlm5030.h',
        'native/gx400_machine/vlm5030_tables.h',
        'retrorecomp.gx400',
        'retrorecomp.gx400_board',
        'retrorecomp.gx400_catalogue',
    ),
}
