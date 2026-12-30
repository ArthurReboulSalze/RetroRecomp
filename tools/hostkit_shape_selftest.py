"""« Picture shape: Square pixels / TV » (docs/HOST_KIT.md D74) through the host kit's real loop, ROM-free (tools/hostkit_shape/checks.c says what is
checked): in both shapes what is drawn at a point of the screen is what the gun is told there, on each console that offers the row, in every display mode.

    python -B tools/hostkit_shape_selftest.py [--output DIR]

The Master System places its picture itself: the two functions of its adapter are cut from native/hostkit/adapters/rrhk_sms.c and run as they are.
SDL's dummy drivers: a hidden window, no sound. Needs the C toolchain and the pinned static SDL2 of `.deps`; nothing is written outside DIR (default
.build/hostkit-shape-selftest). A minute and a half, more on a busy PC.
"""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import shutil
import struct
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import hostkit_fast_selftest as shared  # noqa: E402

ready = shared.ready_made_up_pc


def sms_placement() -> str:
    """The Master System adapter's `tv_width` and `game_rect`, under names of their own."""
    text = (ROOT / 'native/hostkit/adapters/rrhk_sms.c').read_text(encoding='utf-8')
    found = re.search(r'(?ms)^#ifndef RETRO_GAME_GEAR\nstatic int tv_width\(void\).*?^static bool game_rect\(.*?^\}\n', text)
    if not found:
        raise ValueError('rrhk_sms.c: its placement is not where it was')
    return re.sub(r'\b(tv_width|game_rect)\b', r'sms_\1', found[0]).replace('rrhk_sms_tv_width', 'rrhk_tv_width')


def wrong_shots(folder: Path) -> list[str]:
    """The screenshots of a frame that could not be read back (a 224-line, 50 Hz Super Nintendo): the shape changes nothing, 512 columns have their rows doubled."""
    sizes = {' '.join(path.stem.split()[:2]): struct.unpack('>II', path.read_bytes()[16:24]) for path in folder.rglob('*.png')}
    wanted = {'512 TV': (512, 448), '512 square': (512, 448), '256 TV': (256, 224), '256 square': (256, 224)}
    return [] if sizes == wanted else [f'the machine\'s own picture saved as {sizes}, wanted {wanted}']


def run_checks(out: Path) -> tuple[int, str]:
    """Build in `out`, run once, return (exit code, output)."""
    out.mkdir(parents=True, exist_ok=True)
    (out / 'shape_sms.h').write_text(sms_placement(), encoding='utf-8')
    options = ('target_link_options(shape PRIVATE -Wl,--wrap=SDL_GetMouseState -Wl,--wrap=SDL_GetWindowFlags -Wl,--wrap=SDL_RenderReadPixels)\n'
               f'target_include_directories(shape PRIVATE "{out.as_posix()}")')
    executable = shared.build(out, 'shape', options)
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)      # the preferences beside the executable: fresh
    pictures = out / 'pictures'                                          # never the player's own Pictures folder
    shutil.rmtree(pictures, ignore_errors=True)
    pictures.mkdir()
    results = [shared.launch(executable, *more, timeout=600, RETRORECOMP_HOST_TEST_FRAMES='1000000', RETRORECOMP_HOST_TEST_NO_AUDIO='1', RETRORECOMP_HOST_TEST_UNPACED='1',
                             SDL_JOYSTICK_ALLOW_BACKGROUND_EVENTS='1', RETRORECOMP_HOST_PICTURES=str(pictures)) for more in ((), ('next',), ('pal',))]
    shutil.rmtree(executable.parent / 'datas', ignore_errors=True)
    wrong = [f'FAIL {line}\n' for line in wrong_shots(pictures)]
    return max(len(wrong), *(abs(result.returncode) for result in results)), ''.join([*(result.stdout + result.stderr for result in results), *wrong])


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-shape-selftest')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    code, output = run_checks(args.output.resolve())
    print('\n'.join(line for line in output.splitlines() if not line.startswith(('[host]', '{'))))
    return 1 if code else 0


if __name__ == '__main__':
    sys.exit(main())
