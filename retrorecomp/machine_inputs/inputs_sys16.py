"""The stamp inputs that Sega System 16 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # Each machine's own boards: sys16_project is what they share.
    ('sys16',): (
        'native/mcs48/mcs48.c',
        'native/mcs48/mcs48.h',
        'native/sys16a_machine.c',
        'native/sys16b_machine.c',
        'retrorecomp.sys16_board',
    ),
}
