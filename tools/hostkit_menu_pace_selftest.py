"""How long an open menu takes to answer a key, a gamepad's button and its stick, through the host kit's real loop, ROM-free
(tools/hostkit_menu_pace/checks.c says what is checked: about one refresh when the game is locked to the screen, pad and key alike).

    python -B tools/hostkit_menu_pace_selftest.py [--output DIR]

The clock and the screen are made up (tools/hostkit_made_up_pc.h): the figures are the same on any PC.
SDL's dummy drivers: a hidden window, no sound. Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written
outside DIR (default .build/hostkit-menu-pace-selftest).
"""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import hostkit_fast_selftest as shared  # noqa: E402

ready = shared.ready_made_up_pc


def run_checks(out: Path) -> tuple[int, str]:
    """Build in `out`, run once, return (exit code, output)."""
    return shared.run_checks(out, name='menu_pace', options=shared.wrapped('menu_pace', 'PollEvent', 'PumpEvents'),
                             RETRORECOMP_HOST_TEST_FRAMES='100000', RETRORECOMP_HOST_TEST_NO_AUDIO='1',
                             SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS='1')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-menu-pace-selftest')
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
