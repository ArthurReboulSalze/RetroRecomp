"""How long an open menu takes to answer a key, a gamepad's button and its stick, through the host kit's real loop, ROM-free
(tools/hostkit_menu_pace/checks.c says what is checked: about one refresh when the game is locked to the screen, pad and key alike).

    python -B tools/hostkit_menu_pace_selftest.py [--output DIR]

The clock and the screen are made up by the check, through the linker's --wrap (so not with MSVC): the figures are the same on any PC.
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

WRAPPED = ('SDL_GetPerformanceFrequency', 'SDL_GetPerformanceCounter', 'SDL_GetTicks64', 'SDL_GetTicks', 'SDL_Delay',
           'SDL_RenderSetVSync', 'SDL_RenderPresent', 'SDL_PollEvent')


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    reason = shared.ready()
    if reason is None:
        from retrorecomp import toolchain
        if toolchain.active() == toolchain.MSVC:
            return 'the linker has no --wrap (MSVC)'
    return reason


def run_checks(out: Path) -> tuple[int, str]:
    """Build in `out`, run once, return (exit code, output)."""
    wrap = ' '.join(f'-Wl,--wrap={name}' for name in WRAPPED)
    return shared.run_checks(out, name='menu_pace', options=f'target_link_options(menu_pace PRIVATE {wrap})',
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
