"""The real gamepads kept out of a game nobody sees: the one list of SDL's switches (docs/COMMAND_LINE.md, `play --headless`).

Under SDL's `dummy` and `offscreen` video drivers a window that is shown has the keyboard focus for as long as it lives, whatever
the player does elsewhere, and SDL then gives the program every press of the PC's pads: the Quit combination of a pad someone plays
another game with opened « Quit? » in a hidden match, and answered it. A run with a test frame count keeps its window hidden, never
has the focus and hears no press; it still opens the pads and lights them.

`REAL_PADS_OFF` goes into the environment of every game started with no window. SDL's own virtual pads stay: the self-tests use them.
Nobody writes these names again (tests/test_hidden_runs.py): a driver SDL gains is added here.
"""

REAL_PADS_OFF = {
    # Windows: its five ways to a pad. RawInput, the one an Xbox pad takes, never looks at the list of ignored devices below.
    **{name: '0' for name in ('SDL_JOYSTICK_HIDAPI', 'SDL_JOYSTICK_RAWINPUT', 'SDL_XINPUT_ENABLED', 'SDL_JOYSTICK_WGI', 'SDL_DIRECTINPUT_ENABLED')},
    # Linux: its usual driver (evdev) has no switch; it leaves out every pad that is not on this list, and no pad is 0000:0000.
    'SDL_GAMECONTROLLER_IGNORE_DEVICES_EXCEPT': '0x0000/0x0000',
}
