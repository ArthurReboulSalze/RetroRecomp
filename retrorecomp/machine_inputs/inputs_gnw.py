"""The stamp inputs that the LCD handhelds (Game & Watch) alone own (machine_inputs/__init__.py)."""

INPUTS = {
    # Its own player (native/gamewatch_player) is the machine, as ScummVM's runtime is: game role. The engine is known by its pin, in gamewatch_build.
    ('gnw',): (
        'native/gamewatch_player/gw_archive.c',
        'native/gamewatch_player/gw_engine.c',
        'native/gamewatch_player/gw_main.c',
        'native/gamewatch_player/gw_phone.inc',
        'native/gamewatch_player/gw_picture.c',
        'native/gamewatch_player/gw_player.h',
        'native/gamewatch_player/gw_window.c',
        'native/hostkit/words/gamewatch.inc',
        'retrorecomp.gamewatch_build',
        'retrorecomp.gamewatch_conversion',
        'retrorecomp.gamewatch_rom',
    ),
}
