"""A direction held in the in-game menus by a key, a gamepad's D-pad and its left stick, through the host kit's real loop, ROM-free
(tools/hostkit_menu_held/checks.c says what is checked: the same moves for the three, whatever the screen and the keyboard).

    python -B tools/hostkit_menu_held_selftest.py [--output DIR]

The clock and the screens are made up (tools/hostkit_made_up_pc.h): the figures are the same on any PC.
SDL's dummy drivers: a hidden window, no sound. Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written
outside DIR (default .build/hostkit-menu-held-selftest).
"""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import hostkit_fast_selftest as shared  # noqa: E402

ready = shared.ready_made_up_pc
SCREENS = 3


def run_checks(out: Path) -> tuple[int, str]:
    """Build in `out`, run once for each screen, return (the worst exit code, both outputs)."""
    executable = shared.build(out, 'menu_held', shared.wrapped('menu_held', 'PollEvent', 'PumpEvents'))
    worst, said = 0, []
    for screen in range(SCREENS):
        shutil.rmtree(executable.parent / 'datas', ignore_errors=True)      # the preferences beside the executable: fresh
        result = shared.launch(executable, str(screen), RETRORECOMP_HOST_TEST_FRAMES='1000000', RETRORECOMP_HOST_TEST_NO_AUDIO='1',
                               SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS='1')
        worst = max(worst, abs(result.returncode))
        said.append(result.stdout + result.stderr)
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    return worst, '\n'.join(said)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-menu-held-selftest')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    code, output = run_checks(args.output.resolve())
    print(f'exit {code}\n{output.strip()}')
    return 1 if code else 0


if __name__ == '__main__':
    sys.exit(main())
