## Hidden games no longer hear the pads (1.20.0)

- `play --headless` starts a game with no window, and that game still answered every press of the PC's gamepads: played with elsewhere, a pad could open its « Quit? » and close it. It reads no real pad any more, on Windows and Linux.
- SDL's switches for this are in one place, `retrorecomp/hidden_runs.py`, used by the command line, the checks of matches between hidden games and the self-tests.
- **What moves:** no game. The PlayStation's own core (`psxr_conversion.py`) reads the same list, so its game stamp moves, as already declared for this release.
