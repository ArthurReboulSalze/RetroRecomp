"""The CRT looks on the graphics card (HOST_KIT D35, stage 2), through the host kit's real shell (needs a C compiler, the pinned
SDL2 and a screen session; the windows are hidden test-run windows, never shown).

    python -B tools/crt_shader_selftest.py

Builds `tools/crt_shader_probe/probe.c` around the shell and runs it per renderer (Direct3D 11 on Windows, OpenGL everywhere)
with the look off, CRT flat and CRT curved. For a renderer whose pass draws ("[host] CRT look: drawn by the graphics card"), it
checks the picture is there and stays inside the game's rectangle, the curved corner is black, the tone map keeps the
brightness near the plain picture's, and Direct3D 11 and OpenGL agree. A renderer that falls back (no graphics card, a CPU
rasterizer, no screen) is reported, never failed: the stage-1 look then draws, which tools/crt_look_selftest.py checks.

The stage-1 looks (CRT flat, CRT curved, the LCD's real screen and grid, drawn with SDL_Renderer alone) are run on the same
real renderers too, Direct3D 12 included, with the pass turned off for the test run (RETRORECOMP_HOST_TEST_CRT_PASS=0): their
render targets, triangle grid and custom blend under a graphics driver, the same checks, and the renderers agreeing with each
other.

Every CRT check runs in the four styles (RETRORECOMP_HOST_TEST_CRT_STYLE: soft, sharp, arcade, light), in both stages: the sharp
style keeps more of a fine black and white pattern than the soft one, the arcade style's mask is stronger (read flat). The LCD's real screen
is read on a black frame after a lit one: its slow response leaves the last picture there, the grid none.

The LCD styles on the card (16 December 2026): SameBoy and Authentic GBC (RETRORECOMP_HOST_TEST_LCD_STYLE 3 and 4), on each
renderer whose pass draws: drawn by the card, the picture there and inside the rectangle, its brightness kept, neither the plain
picture nor the other style nor the real screen, the real screen's slow response kept, Direct3D 11 and OpenGL agreeing; with the
pass off (or on Direct3D 12) each draws exactly the real screen.

Hyllian (RETRORECOMP_HOST_TEST_CRT_STYLE=4, 16 December 2026), flat and curved: drawn by the card with its own shader, the
picture there and its brightness kept, unlike every other style's, the curved corner black, the 4x picture's stripes kept,
Direct3D 11 and OpenGL agreeing; with the pass off, stage 1's stand-in.

The 3D machines (D35, 30 November 2026): the probe's picture drawn four times larger for its 224 lines, with a graphics page
(CRT_PROBE_SCALE=4), its stripes one pixel of that larger picture wide. The pass keeps the internal resolution: in every style,
flat and curved, the picture is there, the stripes keep some contrast (none before: the pass rebuilt the picture on the
console's grid), the sharp style keeps more than the soft one, and the brightness is the 1x run's within 5 %. With
« CRT picture: Console resolution » (RETRORECOMP_HOST_TEST_CRT_PICTURE=1) the 4x picture is reduced to the console's lines by
a true average (mip levels on the card, halvings in stage 1): a band lit one pixel in four comes out a quarter lit (picking
one texel would show it black), the one-pixel stripes lose their contrast, the brightness stays; at 1x the row changes nothing.
"""
from __future__ import annotations
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))  # tools/, also when imported as tools.<name>
from retrorecomp import hostkit
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args, sdl_install
from hostkit_capabilities_selftest import REAL_PADS_OFF

DRIVERS = ('direct3d11', 'opengl') if os.name == 'nt' else ('opengl',)
STAGE1_DRIVERS = ('direct3d11', 'direct3d12', 'opengl') if os.name == 'nt' else ('opengl',)


def build(project: Path) -> Path:
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    probe = (ROOT / 'tools/crt_shader_probe/probe.c').as_posix()
    project.mkdir(parents=True, exist_ok=True)
    (project / 'CMakeLists.txt').write_text('\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(CrtShaderProbe C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(probe "{probe}" {shell} "{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(probe PRIVATE "{native}")',
        'target_compile_definitions(probe PRIVATE _CRT_SECURE_NO_WARNINGS RR_RECOMP_VERSION="crt-probe")',
        'target_link_libraries(probe PRIVATE SDL2::SDL2-static)']) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    log = project / 'build.log'
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=log, timeout=900)
    return build_executable(project / 'build', 'probe')


STYLES = ('soft', 'sharp', 'arcade', 'light')
HYLLIAN = 4                                       # scanlines.h RR_CRT_HYLLIAN
LCD_CARD = ((3, 'sameboy'), (4, 'gbc'))           # the LCD styles on the card (scanlines.h RR_LCD_SAMEBOY, RR_LCD_GBC)
LCD_CARD_FLOOR = {'sameboy': 0.6, 'gbc': 0.4}     # their brightness against the plain picture's, at least


def probe_run(exe: Path, box: Path, driver: str, look: int, stage1: bool = False, crt_style: int = 0, lcd_style: int = 0,
              flicker: bool = False, scale: int = 1, crt_picture: int = 0, crt_mask: int = 0, true: int = 0, size: str = '') -> tuple[dict | None, str]:
    shutil.rmtree(box / 'datas', ignore_errors=True)
    env = dict(os.environ, SDL_AUDIODRIVER='dummy', SDL_RENDER_DRIVER=driver, RETRORECOMP_HOST_TEST_FRAMES='1000',
               SDL_RENDER_VSYNC='0', RETRORECOMP_HOST_TEST_UNPACED='1', **REAL_PADS_OFF)
    env.pop('SDL_VIDEODRIVER', None)
    for name in ('RETRORECOMP_HOST_TEST_FILTER', 'RETRORECOMP_HOST_TEST_CRT_PASS', 'CRT_PROBE_FLICKER', 'CRT_PROBE_SCALE'):
        env.pop(name, None)
    if scale > 1:
        env['CRT_PROBE_SCALE'] = str(scale)
    env['RETRORECOMP_HOST_TEST_CRT_STYLE'] = str(crt_style)
    env['RETRORECOMP_HOST_TEST_LCD_STYLE'] = str(lcd_style)
    env['RETRORECOMP_HOST_TEST_CRT_PICTURE'] = str(crt_picture)
    env['RETRORECOMP_HOST_TEST_CRT_MASK'] = str(crt_mask)
    if size:
        env['RETRORECOMP_HOST_TEST_WINDOW'] = size
    env['RETRORECOMP_TRUE_COLOURS'] = str(true)
    if look:
        env['RETRORECOMP_HOST_TEST_FILTER'] = str(look)
    if stage1:
        env['RETRORECOMP_HOST_TEST_CRT_PASS'] = '0'
    if flicker:
        env['CRT_PROBE_FLICKER'] = '1'
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    done = subprocess.run([str(exe)], cwd=box, env=env, capture_output=True, text=True, timeout=120, **flags)
    shutil.rmtree(box / 'datas', ignore_errors=True)
    line = next((text for text in done.stdout.splitlines() if text.startswith('{')), None)
    return (json.loads(line) if line else None), done.stderr


def run_checks(project: Path | None = None) -> dict:
    project = project or ROOT / '.build' / 'crt-shader-selftest'
    exe = build(project)
    box = project / 'box'
    box.mkdir(exist_ok=True)
    result = {'passed': 0, 'failed': 0, 'drawn': [], 'fallback': {}, 'failures': [], 'blocks': {}, 'metrics': {}}

    def check(ok: bool, what: str) -> None:
        result['passed' if ok else 'failed'] += 1
        if not ok:
            result['failures'].append(what)

    def look_checks(label: str, run_: dict | None, plain: dict, floor: float, curved: bool) -> bool:
        check(bool(run_ and run_.get('read')), f'{label}: read back')
        if not run_ or not run_.get('read'):
            return False
        area = run_['dst'][2] * run_['dst'][3]
        check(run_['lit'] > area * (0.5 if floor > 0.5 else 0.4), f'{label}: the picture is there ({run_["lit"]} of {area})')
        check(run_['outside'] == 0, f'{label}: nothing outside the game rectangle')
        check(run_['mean'] > plain['mean'] * floor, f'{label}: brightness kept ({run_["mean"]:.1f} vs {plain["mean"]:.1f})')
        check(run_['block'] != plain['block'], f'{label}: not the plain picture')
        if curved:
            check(run_['corner'] == 0, f'{label}: the corner is black')
        result['metrics'][label] = {'mean': run_['mean'], 'detail': run_['detail'], 'mask': run_['mask']}
        return True

    def console_checks(label: str, plain4: dict, internal: dict, stage1: bool = False) -> None:
        """« CRT picture: Console resolution » on a 4x picture: averaged to the console's lines, not picked."""
        inner = internal.get('soft')
        for look, name in ((4, 'flat'), (5, 'curved')):
            what = f'{label} {name} soft 4x console resolution'
            run_, log = probe_run(exe, box, driver, look, stage1=stage1, scale=4, crt_picture=1)
            check(('drawn by the graphics card' in log) != stage1, f'{what}: drawn by {"stage 1" if stage1 else "the card"}')
            if not look_checks(what, run_, plain4, 0.3 if stage1 else 0.6, name == 'curved') or name == 'curved':
                continue
            check(run_['band'] > 10.0, f'{what}: the one-in-four band is averaged, not picked ({run_["band"]:.1f})')
            if inner:
                check(run_['band'] > 0.5 * inner['band'], f'{what}: the band keeps its light ({run_["band"]:.1f} vs {inner["band"]:.1f})')
                check(run_['detail'] < inner['detail'], f'{what}: the one-pixel stripes averaged ({run_["detail"]:.4f} vs {inner["detail"]:.4f})')
                check(abs(run_['mean'] - inner['mean']) <= 0.1 * inner['mean'],
                      f'{what}: the brightness of the internal resolution ({run_["mean"]:.1f} vs {inner["mean"]:.1f})')
        # at 1x the row changes nothing: the same picture to the byte
        same, _ = probe_run(exe, box, driver, 4, stage1=stage1, crt_picture=1)
        before, _ = probe_run(exe, box, driver, 4, stage1=stage1)
        if same and before and same.get('read') and before.get('read'):
            check(same['block'] == before['block'] and same['mean'] == before['mean'], f'{label} flat soft 1x: the row changes nothing')
        else:
            check(False, f'{label} flat soft 1x: read back')

    def style_checks(label: str, runs: dict, plain: dict | None = None) -> None:
        soft, sharp, arcade, light = (runs.get(name) for name in STYLES)
        if soft and sharp:
            check(sharp['detail'] > soft['detail'] * 1.1, f'{label}: sharp keeps more detail ({sharp["detail"]:.3f} vs {soft["detail"]:.3f})')
        if soft and arcade and 'curved' not in label:   # curved: the vignette and the curve weigh on the edge it is read at
            check(arcade['mask'] > soft['mask'], f'{label}: arcade has the stronger mask ({arcade["mask"]:.3f} vs {soft["mask"]:.3f})')
        if soft and light:
            check(light['mean'] > soft['mean'], f'{label}: light is brighter than soft ({light["mean"]:.1f} vs {soft["mean"]:.1f})')
            if 'curved' not in label:
                check(light['mask'] < soft['mask'], f'{label}: light has the fainter mask ({light["mask"]:.3f} vs {soft["mask"]:.3f})')
                if plain:
                    check(light['mean'] > plain['mean'] * 0.85, f'{label}: light keeps the brightness ({light["mean"]:.1f} vs {plain["mean"]:.1f})')
        blocks = [run_['block'] for run_ in runs.values()]
        check(len(set(blocks)) == len(blocks), f'{label}: each style its own picture')

    for driver in DRIVERS:
        plain, _ = probe_run(exe, box, driver, 0)
        if not plain or not plain.get('read') or plain.get('renderer') != driver:
            result['fallback'][driver] = 'no window or renderer here'
            continue
        first, first_log = probe_run(exe, box, driver, 4)
        if 'drawn by the graphics card' not in first_log:
            reason = next((text for text in first_log.splitlines() if 'CRT look' in text), 'the pass was not tried')
            result['fallback'][driver] = reason
            continue
        result['drawn'].append(driver)
        for look, name in ((4, 'flat'), (5, 'curved')):
            runs = {}
            for index, style in enumerate(STYLES):
                run_, log = (first, first_log) if (look, index) == (4, 0) else probe_run(exe, box, driver, look, crt_style=index)
                check('drawn by the graphics card' in log, f'{driver} {name} {style}: drawn by the graphics card')
                if look_checks(f'{driver} {name} {style}', run_, plain, 0.6, name == 'curved'):
                    runs[style] = run_
                    result['blocks'][f'{driver}-{name}-{style}'] = run_['block']
            style_checks(f'{driver} {name}', runs, plain)
    # « CRT mask » (26 December 2026): the stripes of each size make another picture of the same light, by the card and without it
    for driver in DRIVERS:
        for stage1 in (False, True) if driver in result['drawn'] else (True,) if driver not in result['fallback'] else ():
            for style, name in ((0, 'soft'), (HYLLIAN, 'hyllian')):
                sizes = [probe_run(exe, box, driver, 4, stage1=stage1, crt_style=style, crt_mask=mask, size='1600x1344')[0] for mask in range(2)]
                label = f'{driver} {name} {"stage 1" if stage1 else "card"} mask'
                if not all(one and one.get('read') for one in sizes):
                    check(False, f'{label}: read back')
                    continue
                check(len({one['block'] for one in sizes}) == 2, f'{label}: each size its own picture')
                check(all(abs(one['mean'] / sizes[0]['mean'] - 1) < 0.03 for one in sizes),
                      f'{label}: the same light ({[round(one["mean"], 1) for one in sizes]})')
            true, _ = probe_run(exe, box, driver, 4, stage1=True, true=1)      # a phone's one gain for the three colours: another picture, a little darker
            usual, _ = probe_run(exe, box, driver, 4, stage1=True)
            check(bool(true and usual and true.get('read') and usual.get('read')) and true['block'] != usual['block'] and
                  0.75 < true['mean'] / usual['mean'] <= 1.0, f'{driver} true colours ({true and true.get("mean")} for {usual and usual.get("mean")})')
    # the LCD styles on the card (16 December 2026): SameBoy and Authentic GBC
    for driver in result['drawn']:
        plain, _ = probe_run(exe, box, driver, 0)
        real, _ = probe_run(exe, box, driver, 6, lcd_style=0)
        runs = {}
        for lcd_style, name in LCD_CARD:
            label = f'{driver} lcd {name}'
            run_, log = probe_run(exe, box, driver, 6, lcd_style=lcd_style)
            check('LCD look: drawn by the graphics card' in log, f'{label}: drawn by the graphics card')
            if not plain or not look_checks(label, run_, plain, LCD_CARD_FLOOR[name], False):
                continue
            runs[name] = run_
            result['blocks'][f'{driver}-lcd-{name}'] = run_['block']
            if real and real.get('read'):
                check(run_['block'] != real['block'], f'{label}: not the real screen')
            dark, _ = probe_run(exe, box, driver, 6, lcd_style=lcd_style, flicker=True)
            check(bool(dark and dark.get('read') and dark['mean'] > 2.0),
                  f'{label}: the real screen\'s slow response kept ({dark["mean"] if dark and dark.get("read") else None})')
        if len(runs) == 2:
            check(runs['sameboy']['block'] != runs['gbc']['block'], f'{driver} lcd: each style its own picture')
    # Hyllian (16 December 2026): its own shader, flat and curved, at 1x and on a 3D machine's 4x picture
    for driver in result['drawn']:
        for scale in (1, 4):
            plain, _ = probe_run(exe, box, driver, 0, scale=scale)
            for look, name in ((4, 'flat'), (5, 'curved')):
                label = f'{driver} hyllian {name} {scale}x'
                run_, log = probe_run(exe, box, driver, look, crt_style=HYLLIAN, scale=scale)
                check('CRT look: drawn by the graphics card' in log and ', Hyllian' in log, f'{label}: drawn by its own shader')
                if not plain or not look_checks(label, run_, plain, 0.6, name == 'curved'):
                    continue
                result['blocks'][f'{driver}-hyllian-{name}-{scale}'] = run_['block']
                others = [result['blocks'].get(f'{driver}-{name}-{style}') for style in STYLES] if scale == 1 else []
                check(run_['block'] not in others, f'{label}: its own picture')
                if scale == 4:
                    check(run_['detail'] > 0.03, f'{label}: the stripes keep their contrast ({run_["detail"]:.4f})')
    # the 3D machines: a picture drawn at 4x keeps its internal resolution under the pass
    for driver in result['drawn']:
        plain4, _ = probe_run(exe, box, driver, 0, scale=4)
        if not plain4 or not plain4.get('read'):
            check(False, f'{driver} 4x: the plain picture reads back')
            continue
        for look, name in ((4, 'flat'), (5, 'curved')):
            runs = {}
            for index, style in enumerate(STYLES):
                label = f'{driver} {name} {style} 4x'
                run_, log = probe_run(exe, box, driver, look, crt_style=index, scale=4)
                check('drawn by the graphics card' in log, f'{label}: drawn by the graphics card')
                if not look_checks(label, run_, plain4, 0.6, name == 'curved'):
                    continue
                runs[style] = run_
                check(run_['detail'] > 0.03, f'{label}: the stripes keep their contrast ({run_["detail"]:.4f})')
                at_1x = result['metrics'].get(f'{driver} {name} {style}')
                if at_1x:
                    check(abs(run_['mean'] - at_1x['mean']) <= 0.05 * at_1x['mean'],
                          f'{label}: the brightness of 1x ({run_["mean"]:.1f} vs {at_1x["mean"]:.1f})')
            style_checks(f'{driver} {name} 4x', runs, plain4)
        console_checks(f'{driver}', plain4, runs)
    # stage 1 on the real renderers
    result['stage1'] = []
    stage1_blocks: dict[str, dict[str, int]] = {}
    for driver in STAGE1_DRIVERS:
        plain, _ = probe_run(exe, box, driver, 0, stage1=True)
        if not plain or not plain.get('read') or plain.get('renderer') != driver:
            result['fallback'][f'{driver} (stage 1)'] = 'no window or renderer here'
            continue
        result['stage1'].append(driver)
        # the 3D machines in stage 1: a 4x picture, its internal resolution kept, then Console resolution (halvings)
        os_plain4, _ = probe_run(exe, box, driver, 0, stage1=True, scale=4)
        if os_plain4 and os_plain4.get('read'):
            inner, _ = probe_run(exe, box, driver, 4, stage1=True, scale=4)
            if look_checks(f'{driver} stage 1 flat soft 4x', inner, os_plain4, 0.4, False):
                console_checks(f'{driver} stage 1', os_plain4, {'soft': inner}, stage1=True)
        else:
            check(False, f'{driver} stage 1 4x: the plain picture reads back')
        for look, name, floor in ((4, 'flat', 0.4), (5, 'curved', 0.3)):
            runs = {}
            for index, style in enumerate((*STYLES, 'hyllian')):     # Hyllian (style 4): its stand-in without the card
                run_, log = probe_run(exe, box, driver, look, stage1=True, crt_style=index)
                check('drawn by the graphics card' not in log, f'{driver} stage 1 {name} {style}: drawn without the pass')
                if look_checks(f'{driver} stage 1 {name} {style}', run_, plain, floor, name == 'curved'):
                    runs[style] = run_
                    stage1_blocks.setdefault(f'{name} {style}', {})[driver] = run_['block']
            style_checks(f'{driver} stage 1 {name}', runs, plain)
        lcd = {}
        for lcd_style, name in ((0, 'lcd real'), (1, 'lcd grid'), (2, 'lcd soft')):
            run_, log = probe_run(exe, box, driver, 6, stage1=True, lcd_style=lcd_style)
            if look_checks(f'{driver} stage 1 {name}', run_, plain, 0.6, False):
                lcd[name] = run_
                stage1_blocks.setdefault(name, {})[driver] = run_['block']
        # the styles on the card, the pass off here: exactly the real screen
        for lcd_style, name in LCD_CARD:
            run_, log = probe_run(exe, box, driver, 6, stage1=True, lcd_style=lcd_style)
            check('drawn by the graphics card' not in log, f'{driver} stage 1 lcd {name}: drawn without the pass')
            check(bool(run_ and run_.get('read') and 'lcd real' in lcd and run_['block'] == lcd['lcd real']['block']
                       and run_['mean'] == lcd['lcd real']['mean']), f'{driver} stage 1 lcd {name}: the real screen instead')
        if len(lcd) == 3:
            check(lcd['lcd real']['block'] != lcd['lcd grid']['block'], f'{driver} stage 1: the real screen is not the grid')
            # the soft screen (7 December 2026): its own picture, neither the real screen nor the grid
            check(lcd['lcd soft']['block'] not in (lcd['lcd real']['block'], lcd['lcd grid']['block']),
                  f'{driver} stage 1: the soft screen is its own picture')
        # the slow response: a black frame after a lit one keeps some of it on the real screen, none on the grid
        real, _ = probe_run(exe, box, driver, 6, stage1=True, lcd_style=0, flicker=True)
        grid, _ = probe_run(exe, box, driver, 6, stage1=True, lcd_style=1, flicker=True)
        if real and grid and real.get('read') and grid.get('read'):
            check(grid['mean'] < 1.0 and real['mean'] > 2.0,
                  f'{driver} stage 1: the real screen responds slowly (black frame: {real["mean"]:.2f} vs grid {grid["mean"]:.2f})')
            result['metrics'][f'{driver} stage 1 lcd response'] = {'real': real['mean'], 'grid': grid['mean']}
        else:
            check(False, f'{driver} stage 1: the flicker runs read back')
    for name, blocks in stage1_blocks.items():
        if len(blocks) > 1:
            low, high = min(blocks.values()), max(blocks.values())
            check(high - low <= 0.05 * high, f'stage 1 {name}: the renderers agree ({blocks})')
    if {'direct3d11', 'opengl'} <= set(result['drawn']):
        for name in ('flat', 'curved'):
            for scale in (1, 4):
                a, b = result['blocks'].get(f'direct3d11-hyllian-{name}-{scale}'), result['blocks'].get(f'opengl-hyllian-{name}-{scale}')
                if a and b:
                    check(abs(a - b) <= 0.02 * max(a, b), f'hyllian {name} {scale}x: Direct3D 11 and OpenGL agree ({a} vs {b})')
        for _, name in LCD_CARD:
            a, b = result['blocks'].get(f'direct3d11-lcd-{name}'), result['blocks'].get(f'opengl-lcd-{name}')
            if a and b:
                check(abs(a - b) <= 0.02 * max(a, b), f'lcd {name}: Direct3D 11 and OpenGL agree ({a} vs {b})')
        for name in ('flat', 'curved'):
            for style in STYLES:
                a, b = result['blocks'].get(f'direct3d11-{name}-{style}'), result['blocks'].get(f'opengl-{name}-{style}')
                if a and b:
                    check(abs(a - b) <= 0.02 * max(a, b), f'{name} {style}: Direct3D 11 and OpenGL agree ({a} vs {b})')
    return result


def main() -> int:
    result = run_checks()
    print(f"{result['passed']} checks passed, {result['failed']} failed; drawn by the card on {result['drawn'] or 'none'}; "
          f"stage 1 run on {result.get('stage1') or 'none'}; fallback: {result['fallback'] or 'none'}")
    for failure in result['failures']:
        print('FAIL', failure)
    return 0 if not result['failed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
