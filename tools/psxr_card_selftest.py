"""What the graphics card draws in a game on PSXRecomp, against the console's own video memory: no ROM, no visible window; needs a checkout of the
engine and a card with OpenGL 3.3. Windows only, as this core is.

    python -B tools/psxr_card_selftest.py [--output DIR]

In a game of ours the CPU draws the console's memory and the card draws beside it, only to be shown (native/psxr_machine/psxr_video.c). The checks of
a conversion compare the CPU's picture, so a wrong picture of the card is seen by none of them. Here the engine's renderer, with our corrections
(psxr_engine.FIXES), is given pictures, veils, lights and copies (tools/psxr_card/check.c), at 1x and 4x: each point the card shows must be the console's.
The same with the engine's renderer as it is at the pin, where a veil over a picture just sent was drawn twice: the check must see it.
At 8x on a card said to have textures of 4,096 points at most, the renderer must settle at 4x, with the setting the game gives it (psxr_main.c), and be right there."""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FILE, TEST = 'runtime/src/gpu_gl_renderer.c', 'runtime/tests/test_gl_readback_region.c'
BESIDE = ('gpu_sw_renderer', 'render_pass_plan', 'psx_openxr', 'host_time', 'render_thread', 'present_thread', 'host_overlay')
WAYS = ('corrected', 'as_it_is')
SMALL = {'PSX_GL_MAX_DIM': '4096', 'PSX_GL_HIRES_WINDOW': '0'}         # a smaller card; what psxr_main.c gives the engine
# What those files ask for and no scene here reaches.
STUBS = '''#include <stdint.h>
int g_psx_render_pass_active;
int psx_presentation_grid_slot(void) { return 0; }
int psx_host_vblank(uint64_t *a, uint64_t *b) { (void)a; (void)b; return 0; }
void gpu_hd_textures_track_upload(void) {} void gpu_hd_textures_begin_copy(void) {} void gpu_hd_textures_end_copy(void) {}
void gpu_hd_textures_begin_upload(void) {} void gpu_hd_textures_invalidate(void) {}
'''


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    if os.name != 'nt':
        return 'this core is built on Windows only'
    from retrorecomp import psxr_engine
    from retrorecomp.platforms import sdl_install_current
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    if not sdl_install_current():
        return 'the pinned static SDL2 is not built (.deps/SDL)'
    return None if (psxr_engine.checkout() / TEST).is_file() else f'no checkout of the engine ({psxr_engine.CHECKOUT})'


def build(out: Path) -> dict[str, Path]:
    from retrorecomp import psxr_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    engine, sdl = psxr_engine.checkout(), sdl_install()
    text = lambda name: (engine / name).read_bytes().decode('utf-8').replace('\r\n', '\n')
    opening, main, _ = text(TEST).partition('\nint main(')
    if not main:
        raise RuntimeError(f'{TEST} has no main at this pin')
    scenes = (ROOT / 'tools/psxr_card/check.c').read_text(encoding='utf-8')
    (out / 'stubs.c').write_text(STUBS, encoding='ascii', newline='\n')
    # Without `-w`: it is the engine's own C, not ours.
    lines = ['cmake_minimum_required(VERSION 3.24)', 'project(PsxrCard C)', 'set(CMAKE_C_STANDARD 11)', 'add_compile_options(-w -ffunction-sections)', 'find_package(SDL2 CONFIG REQUIRED)',
             'include_directories(' + ' '.join(f'"{folder.as_posix()}"' for folder in (
                 engine / 'runtime/tests', engine / 'runtime/include', engine / 'runtime/src', ROOT / 'native/psxr_machine', engine / psxr_engine.SUBMODULES / 'recomp-presentation-core/include', sdl / 'include/SDL2')) + ')',
             'add_compile_definitions(PSX_NO_DEBUG_TOOLS=1 SDL_MAIN_HANDLED ' + ' '.join(f'{old}={new}' for old, new in psxr_engine.SDL2_NAMES.items()) + ')']
    beside = ' '.join(f'"{(engine / "runtime/src" / name).as_posix()}.c"' for name in BESIDE)
    for way in WAYS:
        (out / way).mkdir()
        (out / way / 'gpu_gl_renderer.c').write_text(psxr_engine.corrected(FILE, text(FILE)) if way == 'corrected' else text(FILE), encoding='utf-8', newline='\n')
        (out / way / 'card.c').write_text(opening + '\n' + scenes, encoding='utf-8', newline='\n')       # it includes the renderer that is beside it
        lines += [f'add_executable({way} {way}/card.c stubs.c {beside})', f'target_link_libraries({way} PRIVATE SDL2::SDL2-static opengl32)', f'target_link_options({way} PRIVATE -Wl,--gc-sections)']
    (out / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release', f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}'], log=out / 'build.log')
    run([cmake, '--build', out / 'build', '--config', 'Release'], log=out / 'build.log')
    return {way: build_executable(out / 'build', way) for way in WAYS}


def drawn(program: Path, scale: int, samples: int = 0, **environment) -> tuple[int, dict[str, str]]:
    """How a check ended (0 every point right, 1 not, 3 no card) and what it said of each scene."""
    done = subprocess.run([str(program), str(scale), *([str(samples)] if samples else [])], capture_output=True, text=True, timeout=300, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0),
                          env={**{name: value for name, value in os.environ.items() if name != 'SDL_VIDEODRIVER' and not name.startswith('PSX_')}, **environment})
    return done.returncode, dict(line.split(': ', 1) for line in done.stdout.splitlines() if ': ' in line)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/psxr-card-selftest')
    out = parser.parse_args().output.resolve()
    reason = ready()
    if reason:
        print(f'SKIP: {reason}')
        return 0
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    ways, right = build(out), True
    for way in WAYS:
        for scale in (1, 4):
            code, said = drawn(ways[way], scale)
            if code == 3:
                print('SKIP: no card with OpenGL 3.3 here')
                return 0
            print(f'{way}, {scale}x: exit {code}\n  ' + '\n  '.join(f'{scene}: {what}' for scene, what in said.items()))
            right &= code == (0 if way == 'corrected' else 1)
    for scale, samples in ((1, 2), (1, 4), (2, 8), (4, 2), (4, 8)):
        code, said = drawn(ways['corrected'], scale, samples)
        print(f'corrected, {scale}x, {samples} samples: exit {code}\n  ' + '\n  '.join(f'{scene}: {what}' for scene, what in said.items()))
        right &= code == 0
    code, said = drawn(ways['corrected'], 8, **SMALL)
    print(f'corrected, 8x on a card of 4,096 points: exit {code}, drawn at {said["scale"]}x')
    return 0 if right and (code, said['scale']) == (0, '4') else 1


if __name__ == '__main__':
    raise SystemExit(main())
