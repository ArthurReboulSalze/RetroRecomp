"""A/B runs of the windowed host shell of a game (Mega Drive, SNES, Neo Geo, CPS-1, NES, X68000, Master System, Game Gear, Game Boy).

    python tools/hostkit_ab.py build PROJECT WORK [--plain] [--state-config FILE] [--kit nes]
    python tools/hostkit_ab.py build-x68 KEPT_BUILD WORK [--tree TREE]                     the X68000 (see below)
    python tools/hostkit_ab.py build-sms KEPT_BUILD WORK [--tree TREE]                     Master System, Game Gear (see below)
    python tools/hostkit_ab.py build-gb PROJECT WORK                                        Game Boy (see below)
    python tools/hostkit_ab.py run EXE SCRIPT OUT [--timeout S]
    python tools/hostkit_ab.py compare OUT_A OUT_B
    python tools/hostkit_ab.py script FAMILY SCRIPT                           the standard battery
    python tools/hostkit_ab.py pads SCENARIO SCRIPT                           a pad slot scenario (writes SCRIPT.probes)
    python tools/hostkit_ab.py check-pads OUT SCRIPT.probes FAMILY            which player each probe drove

PROJECT is the folder of a kept build (`--keep-build`) holding CMakeLists.txt. `build`
copies it, builds target `game` and prints the executable (`--kit nes` puts the host kit's NES
adapter in place of the NES host the project was converted with); with the harness
(tools/hostkit_ab/hooks.c) the host sources are compiled against a virtual clock, a modelled
audio device, a scripted keyboard, mouse and controllers, and a picture read back at every
frame. `run` plays a script (see hooks.c) in an empty folder with the dummy SDL drivers and
keeps the frame hashes, the audio and window log, the preferences file and the state files.
`compare` says whether two runs agree, byte for byte.

The X68000 is built from the repository, not from a project: `build-x68` takes the CMake folder of a kept
conversion (`.build/x68/win/<hash>/<hash>/native/build`) and compiles its host sources against the harness, from the
working tree (the kit) or from an unpacked archive of the release tag (`native` and `tools`: the former host).
`script x68 --x68 play|autofire|keyboard|mouse|states|ui` writes its scripts; `run --arg=--trace --arg=datas/trace.tsv`
makes the game write the per-frame trace of the machine (video, sound and RAM hashes, CPU registers), which is what proves
the machine saw the same inputs. The former host presents nothing for its first frame, so the script of the kit side is
written with `--shift 1`.

The Master System and the Game Gear (phase 4) are built from the repository like the X68000: `build-sms` takes the CMake folder of a
kept conversion (`.build/<system>_<game>_<crc>_<sha>_banked/build-native`: its cache names the generated game and the engine)
and compiles `native` of a tree against the harness, once from the working tree (the kit) and once from an unpacked
`git archive <before> native` (the former `host.c`, `controls.c` and `ui.c`). The guest owns the loop there, so the harness also
logs the pad byte each player is handed (`G iteration player byte`, when it changes) and the Light Phaser. The former host handles
one event per pass of its menu loop and draws between them; the harness drains the pending events there, as the kit does, so
that the iteration numbers of the two sides match (the only change made to the former host). `script sms` and `script gg`
write `--sms play|autofire|states|ui`.

The Game Boy (phase 5) is built from a project, like the 16-bit consoles, but its host is the platform file of the runtime
(`runtime/src/platform_sdl.cpp`) and, once on the kit, the kit's shell beside it: `build-gb` compiles those against the harness
and renames `gb_run_cycles` in the generated main, so that the harness logs the joypad registers the cartridge is handed (`G
iteration dpad buttons`, active low, when they change). PROJECT is a kept conversion (`--keep-build`), whose host is the one
of the converter that made it: the project of the tree before the change is A, the same project with the host files of the
tree after it (or a conversion made with that tree) is B. `script gb --gb play|autofire|states|ui` writes the scripts. The window
of a Game Boy export has the offscreen driver's window ID 1, which `GetKeyboardFocus` answers.

The scripts reach the pages of F2 through its tiles (1.7.4, one Controls tile since 1.9.0: `Script.pages`). Between 1.7.4 and 3 December 2026 they did not: what they
pressed in the menus was not what they say, and since 1.9.0 a game could end at the Quit tile long before the end of its script. `run` now says so (exit
code 4) when a game ends before the script does. The former scripts, for a build before the tiles, are those of the release of that build.

A host refactor is "unchanged" when the old and the new build of the SAME game give the same
runs. Both sides must be built the same way, from the same project, with the same
retro16_state_config.h (--state-config), so that quick states cross over.

Neo Geo: the clock of the board follows the wall clock, so two runs of one build already differ in saves,
states and audio. Fix it on both sides with --patch neogeo_reference.c "int rr_ng_test_clock_enabled;"
"int rr_ng_test_clock_enabled=1;" and --patch neogeo_reference.c "int64_t rr_ng_test_clock;"
"int64_t rr_ng_test_clock=1760000000;".
"""
import argparse
import filecmp
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# The SDL calls of the host, renamed to the harness's versions in the host sources only.
SDL_CALLS = ('PollEvent', 'GetKeyboardState', 'GetMouseState', 'GetWindowFlags', 'GetPerformanceFrequency',
             'GetPerformanceCounter', 'GetTicks64', 'Delay', 'OpenAudioDevice', 'QueueAudio',
             'GetQueuedAudioSize', 'PauseAudioDevice', 'ClearQueuedAudio', 'CloseAudioDevice',
             'LockAudioDevice', 'UnlockAudioDevice', 'SetWindowTitle', 'SetWindowFullscreen', 'ShowCursor',
             'RenderPresent', 'GetTicks', 'GetDisplayUsableBounds')
# The X68000 host also reads the captured mouse; its frontend answers the core through libretro callbacks.
X68_SDL_CALLS = (*SDL_CALLS, 'GetRelativeMouseState', 'SetRelativeMouseMode')
# The Master System / Game Gear host waits for events in its menus and asks which window has the focus.
SMS_SDL_CALLS = (*SDL_CALLS, 'WaitEventTimeout', 'GetKeyboardFocus', 'GetMouseFocus')
# The Game Boy host asks which window has the focus (its former host read the keyboard only while it had it).
GB_SDL_CALLS = (*SDL_CALLS, 'GetKeyboardFocus', 'GetMouseFocus')
# The host sources of a project: the 16-bit shell before the kit, the kit, and the NES host before the kit.
HOST_SOURCE = re.compile(r'console16_host_ui\.c|hostkit/(?:shell|adapters)/rrhk_\w+\.c|\$\{RETRO_NATIVE_DIR\}/nes_host_ui\.c')
NES_OLD_HOST = '${RETRO_NATIVE_DIR}/nes_host_ui.c'


def rehome(work: Path, project: Path) -> None:
    """A NES project names its own folder in its CMake files: point them at the copy."""
    old = project.as_posix().encode()
    new = work.as_posix().encode()
    for path in work.rglob('*'):
        if path.is_file() and path.relative_to(work).parts[0] != 'build' and path.stat().st_size < 4_000_000:
            data = path.read_bytes()
            if old in data:
                path.write_bytes(data.replace(old, new))


def build(project: Path, work: Path, plain: bool, state_config: Path | None, refresh_kit: Path | bool = False,
          patches=(), legacy_host: Path | None = None, kit: str | None = None, also=()) -> Path:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args, sdl_install
    if work.exists():
        shutil.rmtree(work)
    shutil.copytree(project, work, ignore=shutil.ignore_patterns('build', 'build.log', 'entry.lock'))
    nes = (work / 'cyc_host.c').is_file()
    if nes:
        rehome(work, project)
    if state_config:
        shutil.copyfile(state_config, work / 'retro16_state_config.h')
    if refresh_kit and (work / 'hostkit').is_dir():
        tree = ROOT if refresh_kit is True else refresh_kit   # a tree of the repository, e.g. `git archive main native`
        shutil.rmtree(work / 'hostkit')   # the kit as it stands in that tree, not as the kept project has it
        shutil.copytree(tree / 'native/hostkit', work / 'hostkit')
        for catalogue in (work / 'runtime_catalog.inc', work / 'native/runtime_catalog.inc'):   # the kit's strings
            if catalogue.is_file():
                shutil.copyfile(tree / 'native/runtime_catalog.inc', catalogue)
    for name, old, new in patches:   # a property of the game for the variant under test (six buttons, a gun)
        text = (work / name).read_text(encoding='utf-8')
        if old not in text:
            raise SystemExit(f'{name} has no {old!r}')
        (work / name).write_text(text.replace(old, new), encoding='utf-8')
    cmake_file = work / 'CMakeLists.txt'
    text = cmake_file.read_text(encoding='utf-8')
    if kit:   # the NES host of the kit instead of the one the project was converted with
        from retrorecomp import hostkit
        if kit != 'nes' or NES_OLD_HOST not in text:
            raise SystemExit('--kit nes needs a NES project converted with the host of before the kit')
        text = text.replace(NES_OLD_HOST, ' '.join(hostkit.stage(work, kit)))
    if legacy_host:   # the host as it was before the kit, over the same generated project
        shutil.rmtree(work / 'hostkit', ignore_errors=True)
        shutil.copyfile(legacy_host, work / 'console16_host_ui.c')
        text = re.sub(r'(?:hostkit/(?:shell|adapters)/rrhk_\w+\.c\s*)+', 'console16_host_ui.c ', text)
    if not plain:
        hosts = [*sorted(set(HOST_SOURCE.findall(text))), *also]   # `also`: other files of the project that talk to the sound device (the Mega Drive engine's audio.c)
        if not hosts:
            raise SystemExit('no host source in CMakeLists.txt')
        shutil.copyfile(ROOT / 'tools/hostkit_ab/hooks.c', work / 'rrab_hooks.c')
        calls = [f'SDL_{name}=rrab_{name}' for name in SDL_CALLS] + ['rr16_frame=rrab_frame']
        own = []
        if nes:
            calls = [c for c in calls if not c.startswith('rr16_')] + ['cyc_set_controller=rrab_set_controller',
                                                                      'rr_nes_zapper_aim=rrab_zapper_aim']
            own.append('RRAB_NES=1')
        if 'RR16_CPS1=1' in text:
            calls.append('rr_cps1_set_extra_pads=rrab_extra_pads'); own.append('RRAB_CPS1=1')
        if 'gun16.c' in text:
            calls.append('rr16_gun_input=rrab_gun_input'); own.append('RRAB_GUN=1')
        text += (f'\ntarget_sources(game PRIVATE rrab_hooks.c)\n'
                 f'set_source_files_properties({" ".join(hosts)} PROPERTIES COMPILE_DEFINITIONS "{";".join(calls)}")\n'
                 f'set_source_files_properties(rrab_hooks.c PROPERTIES COMPILE_DEFINITIONS "{";".join(own) or "RRAB_NONE=1"}")\n')
    cmake_file.write_text(text, encoding='utf-8')
    cmake, generator = toolchain()
    sdl = sdl_install()
    log = work / 'build.log'
    run([cmake, '-S', work, '-B', work / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}'], log=log)
    run([cmake, '--build', work / 'build', '--config', 'Release', '--target', 'game', '--parallel', build_jobs()],
        log=log, timeout=3600)
    return build_executable(work / 'build', 'game')


def build_x68(tree: Path, kept: Path, work: Path) -> Path:
    """The X68000 export of a kept build (its CMake cache says where its payload, CPU and machine sources are), compiled from
    the host sources of `tree` against the harness. `tree` is the working tree for the host kit, or an unpacked `git archive`
    of the release tag (native and tools) for the former host: both sides are built the same way, from the same kept build."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args, sdl_install
    cache = {}
    for line in (kept / 'CMakeCache.txt').read_text(encoding='utf-8', errors='replace').splitlines():
        match = re.match(r'([A-Za-z0-9_]+):[A-Z]+=(.*)', line)
        if match:
            cache[match.group(1)] = match.group(2)
    if work.exists():
        shutil.rmtree(work)
    work.mkdir(parents=True)
    hooks = ROOT / 'tools/hostkit_ab/hooks.c'
    host = [tree / 'native/x68000_reference/reference_host.c', *sorted((tree / 'native/hostkit/shell').glob('rrhk_*.c'))]
    calls = ';'.join([f'SDL_{name}=rrab_{name}' for name in X68_SDL_CALLS] + ['retro_set_input_state=rrab_set_input_state'])
    text = ('cmake_minimum_required(VERSION 3.20)\nproject(RrabX68 LANGUAGES C CXX)\n'
            f'add_subdirectory("{(tree / "native/x68000_native").as_posix()}" native)\n'
            f'target_sources(x68000_reference_host PRIVATE "{hooks.as_posix()}")\n'
            f'set_source_files_properties("{hooks.as_posix()}" TARGET_DIRECTORY x68000_reference_host PROPERTIES COMPILE_DEFINITIONS "RRAB_X68=1")\n'
            f'set_source_files_properties({" ".join(chr(34) + p.as_posix() + chr(34) for p in host)} TARGET_DIRECTORY x68000_reference_host '
            f'PROPERTIES COMPILE_DEFINITIONS "{calls}")\n')
    (work / 'CMakeLists.txt').write_text(text, encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    defines = [f'-D{name}={cache[name]}' for name in ('RR_X68000_GENERATED', 'RR_X68000_PAYLOAD_DIR', 'RR_X68000_B74_TREE',
                                                      'RR_X68000_TOOL_STAMP', 'RR_B74_SOURCE', 'RR_GEOLITH_DIR', 'RR_RECOMP_VERSION')
               if name in cache]
    log = work / 'build.log'
    run([cmake, '-S', work, '-B', work / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}', *defines], log=log)
    run([cmake, '--build', work / 'build', '--config', 'Release', '--target', 'x68000_reference_host', '--parallel', build_jobs()],
        log=log, timeout=3600)
    return build_executable(work / 'build' / 'native' / 'reference', 'RetroRecomp-X68000-Native')


def build_sms(tree: Path, kept: Path, work: Path) -> Path:
    """The Master System / Game Gear export of a kept build (its CMake cache names the generated game, the engine and the
    system), compiled from `native` of `tree` against the harness. `tree` is the working tree for the host kit, or an unpacked
    `git archive` of an earlier tree for the former host: both sides are built the same way, from the same kept build."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args, sdl_install
    cache = {}
    for line in (kept / 'CMakeCache.txt').read_text(encoding='utf-8', errors='replace').splitlines():
        match = re.match(r'([A-Za-z0-9_]+):[A-Z]+=(.*)', line)
        if match:
            cache[match.group(1)] = match.group(2)
    if work.exists():
        shutil.rmtree(work)
    source = work / 'native'
    source.mkdir(parents=True)
    for path in (tree / 'native').iterdir():
        if path.is_file():
            shutil.copyfile(path, source / path.name)
    if (tree / 'native/hostkit').is_dir():
        shutil.copytree(tree / 'native/hostkit', source / 'hostkit')
    former = 'hostkit/adapters/rrhk_sms.c' not in (source / 'CMakeLists.txt').read_text(encoding='utf-8')
    if former:   # the former host: one event per pass of its menu loop becomes the pending events of the pass
        text = (source / 'host.c').read_text(encoding='utf-8')
        old = 'if (SDL_WaitEventTimeout(&e, 16)) keep = handle_event(&e);'
        if old not in text:
            raise SystemExit('host.c has no menu wait to drain')
        (source / 'host.c').write_text(text.replace(old, 'if (SDL_WaitEventTimeout(&e, 16)) { keep = handle_event(&e); while (keep && SDL_PollEvent(&e)) keep = handle_event(&e); }'),
                                       encoding='utf-8', newline='\n')
        hosts = ['host.c', 'controls.c']
    else:
        hosts = [*sorted(f'hostkit/shell/{p.name}' for p in (source / 'hostkit/shell').glob('rrhk_*.c')), 'hostkit/adapters/rrhk_sms.c']
    shutil.copyfile(ROOT / 'tools/hostkit_ab/hooks.c', source / 'rrab_hooks.c')
    calls = ';'.join([f'SDL_{name}=rrab_{name}' for name in SMS_SDL_CALLS] +
                     ['glue_set_pad1=rrab_set_pad1', 'glue_set_pad2=rrab_set_pad2', 'lightphaser_pointer=rrab_phaser'])
    cmake_file = source / 'CMakeLists.txt'
    text = cmake_file.read_text(encoding='utf-8')
    text += ('\ntarget_sources(${GAME_NAME} PRIVATE rrab_hooks.c)\n'
             f'set_source_files_properties({" ".join(hosts)} PROPERTIES COMPILE_DEFINITIONS "{calls}")\n'
             'set_source_files_properties("${GAME_DIR}/runtime_main.c" PROPERTIES COMPILE_DEFINITIONS '
             '"main=sms_backend_main;glue_set_pad1=rrab_set_pad1;glue_set_pad2=rrab_set_pad2")\n'
             'set_source_files_properties(rrab_hooks.c PROPERTIES COMPILE_DEFINITIONS "RRAB_SMS=1")\n')
    cmake_file.write_text(text, encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    defines = [f'-D{name}={cache[name]}' for name in ('ENGINE_DIR', 'GAME_DIR', 'GAME_NAME', 'GAME_SYSTEM', 'SMSRECOMP_BANKED_AOT',
                                                      'RETRO_RECOMP_VERSION') if name in cache]
    log = work / 'build.log'
    run([cmake, '-S', source, '-B', work / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}', f'-DSMSRECOMP_BUILD_JOBS={build_jobs()}', *defines], log=log)
    run([cmake, '--build', work / 'build', '--config', 'Release', '--target', cache['GAME_NAME'], '--parallel', build_jobs()],
        log=log, timeout=3600)
    return build_executable(work / 'build', cache['GAME_NAME'])


def build_gb(project: Path, work: Path) -> Path:
    """The Game Boy export of a kept build, its host sources (the runtime's platform file and, on the kit, the kit's shell)
    compiled against the harness. The work folder is kept between calls and only the files that differ are copied, so that
    a second build compiles what changed."""
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args, sdl_install
    work.mkdir(parents=True, exist_ok=True)
    for path in sorted(project.rglob('*')):
        relative = path.relative_to(project)
        if relative.parts[0] in ('build', 'build.log', 'entry.lock') or path.is_dir():
            continue
        target = work / relative
        if target.is_file() and target.stat().st_size == path.stat().st_size and target.read_bytes() == path.read_bytes():
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)
    for path in sorted(work.rglob('*')):      # a file the project no longer has
        relative = path.relative_to(work)
        if relative.parts[0] != 'build' and path.is_file() and not (project / relative).is_file() and relative.name != 'rrab_hooks.c':
            path.unlink()
    shutil.copyfile(ROOT / 'tools/hostkit_ab/hooks.c', work / 'rrab_hooks.c')
    cmake_file = work / 'CMakeLists.txt'
    text = cmake_file.read_text(encoding='utf-8')
    hosts = ['${GBRT_DIR}/src/platform_sdl.cpp', *re.findall(r'\$\{CMAKE_CURRENT_SOURCE_DIR\}/hostkit/shell/rrhk_\w+\.c', text)]
    calls = ';'.join(f'SDL_{name}=rrab_{name}' for name in GB_SDL_CALLS)
    text += ('\ntarget_sources(game PRIVATE rrab_hooks.c)\n'
             f'set_source_files_properties({" ".join(hosts)} PROPERTIES COMPILE_DEFINITIONS "{calls}")\n'
             'set_source_files_properties(game_main.c PROPERTIES COMPILE_DEFINITIONS "gb_run_cycles=rrab_gb_run_cycles")\n'
             'set_source_files_properties(rrab_hooks.c PROPERTIES COMPILE_DEFINITIONS "RRAB_GB=1")\n')
    cmake_file.write_text(text, encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    log = work / 'build.log'
    run([cmake, '-S', work, '-B', work / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', work / 'build', '--config', 'Release', '--target', 'game', '--parallel', build_jobs()],
        log=log, timeout=3600)
    return build_executable(work / 'build', 'game')


def play(exe: Path, script: Path, out: Path, timeout: int, extra=(), seed: Path | None = None,
         seed_datas: Path | None = None, arguments=()) -> int:
    if out.exists():
        shutil.rmtree(out)
    box = out / 'box'
    box.mkdir(parents=True)
    shutil.copy2(exe, box / exe.name)
    if seed_datas:   # the whole datas folder (preferences included) another run left behind
        shutil.copytree(seed_datas, box / 'datas')
    if seed:   # quick states (datas/states) another run left behind
        shutil.copytree(seed, box / 'datas' / 'states', dirs_exist_ok=True)
    # RETRORECOMP_NO_REWIND (HOST_KIT D53): no Rewind row on the machines that offer it, so a build of before D53 and one after
    # show the same pages and the scripts' row counts (COMBO_ROWS) hold on both sides of a comparison.
    environment = {**os.environ, 'SDL_VIDEODRIVER': 'offscreen', 'SDL_RENDER_DRIVER': 'software',
                   'SDL_AUDIODRIVER': 'dummy', 'RRAB_SCRIPT': str(script), 'RRAB_OUT': str(out), 'RETRORECOMP_NO_REWIND': '1'}
    for name in ('RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_HOST_TEST_FILTER', 'RETRORECOMP_TIMING_REPORT',
                 'RETRORECOMP_HOST_TEST_NO_AUDIO'):
        environment.pop(name, None)
    for pair in extra:   # NAME=VALUE; @OUT@ stands for the output folder
        name, value = pair.split('=', 1)
        environment[name] = value.replace('@OUT@', str(out))
    done = subprocess.run([str(box / exe.name), *arguments], cwd=box, env=environment, capture_output=True, timeout=timeout)
    (out / 'stderr.txt').write_bytes(done.stderr)
    (out / 'returncode.txt').write_text(str(done.returncode))
    return done.returncode


def ended_early(script: Path, out: Path) -> str:
    """Why this run proves less than its script says: the game ended before the script's last command. '' when it did not."""
    last = int(script.read_text(encoding='ascii').splitlines()[-1].split()[0])
    log = out / 'frames.log'
    seen = [int(line.split()[1]) for line in log.read_text(encoding='ascii').splitlines() if line.startswith('P ')] if log.is_file() else []
    reached = max(seen, default=0)
    return f'ENDED EARLY: the last picture is of iteration {reached}, the script goes on to {last}' if reached < last - 2 else ''


def collect(out: Path) -> dict:
    """Everything a run left behind, by name."""
    result = {}
    for name in ('frames.log', 'events.log', 'stderr.txt', 'returncode.txt', 'timing.json', 'run.log'):
        path = out / name
        result[name] = path.read_bytes() if path.is_file() else b''
    # Every family prints the same honesty line since the NES moved to the kit (decision D8).
    result['stderr.txt'] = result['stderr.txt'].replace(b'; physical latency unmeasured', b'')
    datas =out / 'box' / 'datas'
    if datas.is_dir():
        for path in sorted(datas.rglob('*')):
            if path.is_file():
                result['datas/' + path.relative_to(datas).as_posix()] = path.read_bytes()
    for path in sorted(out.glob('*.bmp')):
        result[path.name] = path.read_bytes()
    return result


def compare(a: Path, b: Path, ignore_events: tuple = (), ignore_files: tuple = ()) -> int:
    """`ignore_events` drops the lines of events.log (and frames.log when 'P') that start with one of the
    prefixes, `ignore_files` skips files: both are for differences a change documents on purpose."""
    first, second = collect(a), collect(b)
    for run in (first, second):
        for name in ('events.log', 'frames.log'):
            if ignore_events or ignore_files:
                run[name] = b''.join(line for line in run[name].splitlines(True)
                                     if not line.startswith(tuple(p.encode() + b' ' for p in ignore_events)))
        for name in [n for n in run if n in ignore_files]:
            del run[name]
    differing = []
    for name in sorted(set(first) | set(second)):
        if first.get(name) != second.get(name):
            differing.append(name)
    frames = first['frames.log'].count(b'\n')
    pushes = [line.split() for line in first['events.log'].splitlines() if line.startswith(b'A q ')]
    samples = sum(int(push[3]) for push in pushes) // 4          # stereo 16-bit frames
    states = [n for n in first if n.startswith('datas/states/')]
    others = second['frames.log'].count(b'\n')
    print(f'frames presented: {frames} (second run {others}); audio pushes: {len(pushes)}, {samples} stereo samples; '
          f'state files: {len(states)}; pictures saved: {sum(n.endswith(".bmp") for n in first)}; '
          f'files compared: {len(set(first) | set(second))}')
    for name in differing:
        print('DIFFERENT:', name)
    if not differing:
        print('IDENTICAL')
    return 1 if differing else 0


PLAYER1_KEYS = ('S', 'D', 'F', 'V', 'E', 'R', 'T', 'Q', 'W', 'Return', 'Left_Shift', 'Right_Shift', 'Up', 'Down', 'Left', 'Right')
PLAYER2_KEYS = ('Keypad_8', 'Keypad_9', 'Keypad_6', 'Keypad_4', 'Keypad_7', 'Keypad_0', 'Keypad_.', 'Keypad_Enter',
                'Keypad_/', 'Keypad_*', 'Keypad_+', 'Keypad_5', 'Keypad_2', 'Keypad_1', 'Keypad_3')
PAD_BUTTONS = ('a', 'b', 'x', 'y', 'back', 'start', 'leftshoulder', 'rightshoulder', 'leftstick', 'rightstick',
               'dpup', 'dpdown', 'dpleft', 'dpright')
LANGUAGES = 5               # player 1's keys above and below are the defaults since 1.7.6 (S D F / E R T; W X C / A S D before)
KEYBOARD_ROW = 6            # X68000: the options row Keyboard, from the first one (F3, CRT style, F4, Sync to display, F6, F7, Keyboard)
# The rows at the end of a control page, from the last one up: Restore defaults, the Gamepad row (gamepad pages), then player 1's combinations, Quit the farthest
# (rrhk_page_rows; a machine with sticks has its dead zone row before Restore defaults). The number of Up presses from the first row.
COMBO_ROWS = int(re.search(r'#define RRHK_COMBO_ROWS (\d+)', (ROOT / 'native/hostkit/hostkit_internal.h').read_text(encoding='utf-8')).group(1))
DEVICE_ROW_UPS = 2
VIEW_ROWS = 4              # Picture, Previous look, Display and Frame (F3, Shift+F3, F4 and Ctrl+F4 on the pad, 15 and 16 December 2026), after the nine
QUIT_PAD_UPS, QUIT_KEY_UPS = COMBO_ROWS + VIEW_ROWS + 2, COMBO_ROWS + VIEW_ROWS + 1


class Script:
    """Builds a script: `at(n)` moves the clock, `say` adds a command at the current iteration."""

    def __init__(self):
        self.lines, self.now = [], 0

    def at(self, iteration):
        self.now = max(self.now, iteration)
        return self

    def say(self, command, after=0):
        self.lines.append(f'{self.now} {command}')
        self.now += after
        return self

    def tap(self, key, after=2, shift=False):
        return self.say(f'press {key}' + (' shift' if shift else ''), after)

    def hold(self, key, frames):
        self.say(f'hold {key}', frames)
        return self.say(f'release {key}', 1)

    def jump(self, key, count, after=3):
        """`count` presses of a key in ONE iteration: F2 pages in between are never drawn."""
        for _ in range(count):
            self.say(f'press {key}')
        self.now += after
        return self

    def pages(self, after=4):
        """From the game to the first page of F2, player 1's keyboard: F2 (the tiles of 1.7.4), Return on Controls (the first tile, 1.9.0), Return
        on player 1's keyboard. From there Left and Right turn every page in the order they always had (the players', the machine's own, the options),
        and F2 closes. Left and Right on the tiles only move the selection: a script that turns pages without this ends at the Quit tile."""
        return self.tap('F2', 4).tap('Return', 4).tap('Return', after)

    def text(self):
        return '\n'.join(self.lines) + '\n'


def battery(family: str, players: int = 2, gun: bool = False, pages: int = 5, lead: int = 40, soak: int = 2400) -> str:
    """One long script for the whole shell: input, menus in every language, preferences, states.

    `pages` is the number of F2 pages (2 per player, the machine's own page, the options). The pages are reached through the tiles (`Script.pages`), so
    both sides of a comparison must be builds of 1.9.0 or later; a comparison with an earlier build uses the script of its own release."""
    s = Script()
    s.at(lead)
    # Controllers appear while the game runs (hot-plug), one per player.
    for p in range(players):
        s.say(f'attach {p}', 3)
    # 1. Every keyboard default of both players, one key at a time.
    for key in (*PLAYER1_KEYS, *PLAYER2_KEYS):
        s.hold(key, 3)
    # 2. Every button of the controllers, then the stick around its threshold.
    for p in range(players):
        for button in PAD_BUTTONS:
            s.say(f'button {p} {button} 1', 3).say(f'button {p} {button} 0', 2)
        for axis, value in (('leftx', -32000), ('leftx', -16001), ('leftx', -15999), ('leftx', 16000), ('leftx', 16001),
                            ('leftx', 32000), ('lefty', -16001), ('lefty', 15999), ('lefty', 16001), ('lefty', 32000)):
            s.say(f'axis {p} {axis} {value}', 3).say(f'axis {p} {axis} 0', 2)
    # 3. Opposite directions cancel; two buttons at once.
    s.say('hold Left', 0).say('hold Right', 0).say('hold Up', 0).say('hold Down', 0).say('hold S', 0).say('hold D', 3)
    for key in ('Left', 'Right', 'Up', 'Down', 'S', 'D'):
        s.say(f'release {key}', 0)
    s.at(s.now + 3)
    # 4. Autofire: off, on, held for 24 iterations, off again.
    s.hold('S', 12).tap('F6', 3).hold('S', 24).hold('Right_Shift', 6).tap('F6', 3).hold('S', 10)
    # 4b. A few thousand iterations of play: a key now and then, as a person would.
    keys = ('Return', 'S', 'Right', 'D', 'Left', 'F', 'Down', 'Up', 'R', 'Return')
    for n in range(soak // 40):
        s.hold(keys[n % len(keys)], 5).at(s.now + 34)
    # 5. Filters and display modes, with a few frames of each.
    for _ in range(4):
        s.tap('F3', 8)
    for _ in range(3):
        s.tap('F4', 6)
    s.tap('F4', 4).at(s.now + 130)       # long enough for the notice of the last key to expire
    # 6. State: save, play on, load, reset, save again.
    s.tap('F8', 12).hold('Right', 15).tap('F9', 12).tap('F1', 2, shift=True).at(s.now + 20).tap('F8', 12).at(s.now + 130)
    # 7. The menus in each language: help, the tiles, every F2 page, back to the game.
    for language in range(LANGUAGES):
        s.tap('F1', 4).say(f'capture help-{language}.bmp', 2).tap('F1', 4)
        s.tap('F2', 4).say(f'capture tiles-{language}.bmp', 2).tap('Return', 4).say(f'capture tiles-controls-{language}.bmp', 2)
        s.tap('Return', 4).say(f'capture f2-{language}-0.bmp', 2)
        for page in range(1, pages):
            s.tap('Right', 3).say(f'capture f2-{language}-{page}.bmp', 2)
        s.tap('F2', 4)
        s.tap('F7', 5)        # next language; five turns come back to the first
    # 8. Bindings: rebind a key and a controller button of player 1, the quit combinations, a key of player 2; then used in play.
    s.pages().tap('Down', 2).tap('Return', 3).tap('J', 3).say('capture bound-key.bmp', 2)
    s.tap('Down', 2).tap('Return', 3).tap('Escape', 3).tap('Up', 2).tap('Up', 2)
    s.jump('Up', QUIT_KEY_UPS).say('capture quit-key.bmp', 2).tap('Return', 3).say('hold K', 4).say('release K', 4)
    s.say('capture combo.bmp', 2).tap('Delete', 3).say('capture combo-cleared.bmp', 2).jump('Down', QUIT_KEY_UPS)
    s.tap('Right', 3).tap('Return', 3).say('button 0 leftstick 1', 2).say('button 0 leftstick 0', 4)
    s.say('capture bound-pad.bmp', 2).tap('Down', 2).tap('Return', 3).say('button 0 rightstick 1', 2).say('button 0 rightstick 0', 4).tap('Up', 2)
    s.jump('Up', QUIT_PAD_UPS).say('capture quit-pad.bmp', 2).tap('Return', 3).say('button 0 back 1', 3).say('button 0 back 0', 4)
    s.say('capture combo-pad.bmp', 2).jump('Down', QUIT_PAD_UPS)
    if players > 1:
        s.tap('Right', 3).tap('Down', 2).tap('Return', 3).tap('L', 3).say('capture bound-key-2.bmp', 2)
    s.tap('F2', 4).say('capture after-bindings.bmp', 2).hold('J', 6).hold('L', 6).hold('Down', 6)
    for button in ('leftstick', 'rightstick', 'dpup'):
        s.say(f'button 0 {button} 1', 5).say(f'button 0 {button} 0', 5)
    # 9. The machine's own page (CPS-1: the DIP switches) and the options.
    if family == 'cps1':
        s.pages()
        for _ in range(pages - 2):
            s.tap('Right', 3)
        s.say('capture machine-page.bmp', 2)
        for _ in range(4):
            s.tap('Down', 2).tap('Return', 3)
        s.tap('-', 3).tap('Return', 3).tap('Up', 2).tap('Return', 3).tap('-', 3)
        s.say('capture machine-page-2.bmp', 2).tap('F2', 4)
    s.pages()
    for _ in range(pages - 1):
        s.tap('Right', 3)
    s.say('capture options.bmp', 2)
    for _ in range(2):      # the two rows after the filter; not the next one, Sync to display: it measures the screen, which the harness does not model
        s.tap('Down', 2).tap('Return', 3)
    s.say('capture options-2.bmp', 2).tap('F2', 4)
    # 10. Pointer: aim, fire, secondary, aux, leave the window; then the pointer page of F2.
    if gun:
        shots = ((300, 200, 0), (300, 200, 1), (450, 250, 2), (450, 250, 4), (600, 300, 1), (10, 10, 0), (2000, 2000, 1))
        for n, (x, y, mask) in enumerate(shots):
            s.say(f'mouse {x} {y} {mask}', 4).say(f'capture pointer-{n}.bmp', 3)
        # every row the two sides have, changed and put back; then the reticle in play; then the next shape kept, in every display mode
        s.say('mouse 300 200 0', 3).pages()
        for _ in range(2 * players):
            s.tap('Right', 3)
        s.say('capture pointer-page.bmp', 2)
        for row in range(3):                   # shape, size, colour
            s.tap('Return', 3).say(f'capture pointer-row-{row}.bmp', 2).tap('-', 3).tap('Down', 2)
        s.tap('F2', 4).say('mouse 400 300 1', 4).say('capture pointer-new.bmp', 3).say('mouse 400 300 0', 8).pages()
        for _ in range(2 * players):
            s.tap('Right', 3)
        s.tap('Return', 3).say('capture pointer-page-2.bmp', 2).tap('F2', 4)
        for n in range(4):
            s.tap('F4', 6).say('mouse 400 300 1', 4).say(f'capture pointer-display-{n}.bmp', 3).say('mouse 400 300 0', 8)
    # 10a. NES: sprite flicker reduction on and off.
    if family == 'nes':
        s.tap('F5', 6).say('capture sprites.bmp', 2).tap('F5', 6)
    # 10b. Neo Geo: enhanced mode on and off; the AES/MVS switch restarts the game, so it comes last.
    if family == 'ng':
        s.tap('F5', 6).say('capture enhanced.bmp', 2).tap('F5', 6).tap('F11', 6).say('capture aes.bmp', 2)
    # 11. Close like a user: the window's close button.
    s.at(s.now + 20).say('capture end.bmp', 2).say('quit')
    return s.text()


def x68_script(kind: str) -> str:
    """Scripts for the Sharp X68000 (HOST_KIT.md phase 3). The player is a libretro frontend whose F2 pages, notices and
    audio priming differ from the former host on purpose, so the scripts are split by what they prove:

    play       the machine's input and the pictures: keys, controllers, sticks (beyond the dead zone of both hosts),
               filters and display modes with the pictures taken after the notices are gone. The traces of the two
               hosts must agree to the bit.
    autofire   F6 and Ctrl+Alt+F, a held button, the bound key and the second player's pad (decision D4: the common rule).
    keyboard   the guest keyboard (Ctrl+Alt+K): keys, function keys and Escape reach the guest, the host keys do not.
    keyrow     the same switch from the F2 options row, back with Ctrl+Alt+O, and the choice kept in player.cfg.
    mouse      a click captures the mouse, Ctrl+Alt+M releases it, motion and buttons are handed on.
    states     F9 with no state, F8, F9: the machine resumes what followed the save (read the trace).
    ui         help and its second page, every F2 page and the options in the five languages, pause, rebinding, clearing,
               the Pause binding, quit combinations, Ctrl+Alt chords: the pictures are read by eye."""
    s = Script()
    s.at(40)
    if kind == 'play':
        for p in range(2):
            s.say(f'attach {p}', 3)
        for key in ('Up', 'Down', 'Left', 'Right', 'S', 'D', 'Return', 'Z', 'F'):
            s.hold(key, 4)
        for p in range(2):
            for button in ('a', 'b', 'dpup', 'dpdown', 'dpleft', 'dpright', 'start', 'x', 'y', 'back', 'leftshoulder', 'leftstick'):
                s.say(f'button {p} {button} 1', 3).say(f'button {p} {button} 0', 2)
            for axis, value in (('leftx', -32000), ('leftx', -16001), ('leftx', 16001), ('leftx', 32000),
                                ('lefty', -32000), ('lefty', -16001), ('lefty', 16001), ('lefty', 32000)):
                s.say(f'axis {p} {axis} {value}', 3).say(f'axis {p} {axis} 0', 2)
        s.say('hold S', 0).say('hold D', 3).say('release S', 0).say('release D', 3)
        keys = ('Return', 'S', 'Right', 'D', 'Left', 'Down', 'Up', 'Return')
        for n in range(40):
            s.hold(keys[n % len(keys)], 5).at(s.now + 20)
        for shot in range(4):                    # sharp, xBR, Scale2x, scanlines
            s.tap('F3', 8).at(s.now + 230).say(f'capture filter-{shot}.bmp', 2)
        for shot in range(3):                    # pixel, fit, window
            s.tap('F4', 8).at(s.now + 230).say(f'capture display-{shot}.bmp', 2)
        s.tap('F4', 8).at(s.now + 230).say('capture display-3.bmp', 2)
    elif kind == 'autofire':
        s.say('attach 0', 3).say('attach 1', 3)
        s.hold('S', 12).tap('F6', 3).hold('S', 24).hold('D', 24).hold('Return', 24)
        s.say('button 0 a 1', 0).say('button 1 a 1', 20).say('button 0 a 0', 0).say('button 1 a 0', 4)
        s.say('hold S', 0).say('button 0 a 1', 10).say('release S', 0).say('button 0 a 0', 4)
        s.tap('F6', 3).hold('S', 12)
        s.say('press F ctrlalt', 3).hold('S', 24).say('press F ctrlalt', 3).hold('S', 12)
    elif kind == 'states':
        # F8 at 100, F9 at 200, with no input: the machine after the load runs again what followed the save. F9 with no state first.
        s.at(60).tap('F9', 4).at(100).tap('F8', 4).at(200).tap('F9', 4).at(300)
    elif kind == 'keyboard':
        s.say('press K ctrlalt', 4)
        for key in ('S', 'D', 'Return', 'Escape', 'F2', 'F5', 'F8', 'F9', 'F10', 'E', 'Space', 'Tab', 'Left_Shift'):
            s.hold(key, 4)
        s.tap('F8', 4).tap('F9', 4)
        s.say('press K ctrlalt', 4)
        for key in ('S', 'D', 'F8', 'F9'):
            s.hold(key, 4)
    elif kind == 'keyrow':
        # The F2 row Keyboard (1.6.9): the options page is the last of five.
        # Enter hands the keyboard to the computer: S, D and Enter then reach the guest, not the pad. F2 itself belongs to
        # the guest in that mode, so Ctrl+Alt+O opens the options to give the keyboard back; player.cfg keeps the choice.
        s.pages().jump('Right', 4).say('capture keyrow-game.bmp', 2)
        s.jump('Down', KEYBOARD_ROW).tap('Return', 4).say('capture keyrow-computer.bmp', 2).tap('F2', 4)      # F2: Escape would go back to the tiles
        for key in ('S', 'D', 'Return'):
            s.hold(key, 4)
        s.say('press O ctrlalt', 4).say('capture keyrow-reopened.bmp', 2).tap('Return', 4)
        s.say('capture keyrow-back.bmp', 2).tap('Escape', 4)
        for key in ('S', 'D'):
            s.hold(key, 4)
        s.say('press K ctrlalt', 4)
    elif kind == 'mouse':
        s.say('attach 0', 3).say('mouse 300 200 0', 4).say('click', 4).say('mouse 330 190 0', 4).say('mouse 340 180 1', 4)
        s.say('mouse 340 180 0', 4).say('mouse 300 200 2', 4).say('mouse 300 200 0', 4)
        s.say('press M ctrlalt', 6).say('mouse 400 300 1', 4).say('mouse 400 300 0', 4).say('press M ctrlalt', 6)
        s.say('mouse 410 310 1', 4).say('mouse 410 310 0', 4)
    elif kind == 'ui':
        for language in range(LANGUAGES):
            s.tap('F1', 4).say(f'capture ui-help-{language}.bmp', 2).tap('Tab', 4).say(f'capture ui-help2-{language}.bmp', 2).tap('Tab', 3).tap('F1', 4)
            s.tap('F2', 4).say(f'capture ui-tiles-{language}.bmp', 2).tap('Return', 4).say(f'capture ui-controls-{language}.bmp', 2)
            s.tap('Return', 4).say(f'capture ui-f2-{language}-0.bmp', 2)
            for page in range(1, 5):
                s.tap('Right', 3).say(f'capture ui-f2-{language}-{page}.bmp', 2)
            s.tap('F2', 4)
            s.tap('F11', 4).say(f'capture ui-pause-{language}.bmp', 2).tap('F11', 4)
            s.tap('F7', 5)
        # rebinding: a key and a button of player 1, then Delete clears them; the Pause binding
        s.pages().tap('Down', 2).tap('Down', 2).tap('Down', 2).tap('Down', 2).tap('Down', 2).tap('Down', 2).tap('Down', 2)   # the Pause row
        s.tap('Return', 3).tap('P', 3).say('capture ui-bound-key.bmp', 2)
        s.tap('Right', 3).tap('Return', 3).say('attach 0', 3).say('button 0 leftstick 1', 2).say('button 0 leftstick 0', 4)
        s.say('capture ui-bound-pad.bmp', 2).tap('Delete', 3).say('capture ui-cleared.bmp', 2).tap('Left', 3).tap('F2', 4)
        s.tap('P', 4).say('capture ui-pause-key.bmp', 2).tap('P', 4)
        s.say('press H ctrlalt', 4).say('capture ui-chord-help.bmp', 2).say('press H ctrlalt', 4)
        s.say('press O ctrlalt', 4).say('capture ui-chord-options.bmp', 2).tap('F2', 4)
        s.say('press Return ctrlalt', 6).say('press Return ctrlalt', 6)
    else:
        raise SystemExit(f'unknown X68000 script {kind}')
    s.at(s.now + 20).say('capture end.bmp', 2).say('quit')
    return s.text()


def sms_script(kind: str, gg: bool = False, gun: bool = False) -> str:
    """Scripts for the Master System (two players) and the Game Gear (one) on the kit (HOST_KIT.md phase 4). The shell of the
    former host and the kit differ on purpose in the pictures of menus and notices, so the scripts are split by what they prove:

    play       the machine's input and the pictures: every key and button of the players, the sticks around both thresholds,
               opposite directions, filters and display modes, a few hundred frames of play. The pictures are taken after the
               notices are gone: they must agree to the bit, and so must the pad bytes the guest was handed.
    autofire   F6, held buttons, the second player (decision D4 and the shared notice).
    states     F9 with nothing saved, F8, play on, F9, F8 again: the state files are compared.
    ui         help, F2 pages and options in the five languages, the Pause menu, rebinding, the combinations, restart by
               Shift+F1 and the window after it: the pictures are read by eye."""
    s = Script()
    s.at(170)      # the notice of the start is gone
    players = 1 if gg else 2
    if kind == 'play':
        for p in range(players):
            s.say(f'attach {p}', 3)
        keys = ('Up', 'Down', 'Left', 'Right', 'S', 'D') + (('Return',) if gg else ())
        for key in keys:
            s.hold(key, 4)
        if not gg:
            for key in ('Keypad_5', 'Keypad_2', 'Keypad_1', 'Keypad_3', 'Keypad_8', 'Keypad_9'):
                s.hold(key, 4)
        for p in range(players):
            for button in ('a', 'b', 'dpup', 'dpdown', 'dpleft', 'dpright') + (('start',) if gg else ()):
                s.say(f'button {p} {button} 1', 3).say(f'button {p} {button} 0', 2)
            for axis, value in (('leftx', -32000), ('leftx', -16001), ('leftx', -15999), ('leftx', -12001), ('leftx', -11999),
                                ('leftx', 12001), ('leftx', 15999), ('leftx', 16001), ('lefty', -16001), ('lefty', -15999),
                                ('lefty', 12001), ('lefty', 16001), ('lefty', 32000)):
                s.say(f'axis {p} {axis} {value}', 3).say(f'axis {p} {axis} 0', 2)
        s.say('hold Left', 0).say('hold Right', 0).say('hold Up', 0).say('hold Down', 0).say('hold S', 0).say('hold D', 3)
        for key in ('Left', 'Right', 'Up', 'Down', 'S', 'D'):
            s.say(f'release {key}', 0)
        s.at(s.now + 3)
        order = ('S', 'Right', 'D', 'Left', 'Down', 'Up', 'S', 'D') + (('Return',) if gg else ())
        for n in range(60):
            s.hold(order[n % len(order)], 5).at(s.now + 20)
        for shot in range(4):                    # sharp, xBR, Scale2x, scanlines
            s.tap('F3', 8).at(s.now + 190).say(f'capture filter-{shot}.bmp', 2)
        for shot in range(3):                    # pixel, fit, window
            s.tap('F4', 8).at(s.now + 190).say(f'capture display-{shot}.bmp', 2)
        s.tap('F4', 8).at(s.now + 190).say('capture display-3.bmp', 2)
    elif kind == 'autofire':
        s.say('attach 0', 3).say('attach 1', 3)
        s.hold('S', 12).tap('F6', 3).at(s.now + 190).hold('S', 24).hold('D', 24)
        s.say('button 0 a 1', 0).say('button 0 b 1', 20).say('button 0 a 0', 0).say('button 0 b 0', 4)
        if not gg:
            s.hold('Keypad_8', 24).say('button 1 a 1', 20).say('button 1 a 0', 4)
        s.hold('Return' if gg else 'Keypad_9', 6)
        s.tap('F6', 3).at(s.now + 190).hold('S', 12)
    elif kind == 'states':
        # F9 with no state, F8 at 260, play, F9 at 400 and again after more play, no input from the player.
        s.at(60).tap('F9', 4).at(s.now + 190).say('capture states-nothing.bmp', 2)
        s.hold('Right', 30).tap('F8', 4).at(s.now + 190).hold('Left', 30).hold('Right', 12).tap('F9', 4).at(s.now + 190)
        s.say('capture states-loaded.bmp', 2).hold('D', 6).tap('F8', 4).at(s.now + 40)
    elif kind == 'ui':
        for language in range(LANGUAGES):
            s.tap('F1', 4).say(f'capture ui-help-{language}.bmp', 2).tap('F1', 4)
            s.tap('F2', 4).say(f'capture ui-tiles-{language}.bmp', 2).tap('Return', 4).say(f'capture ui-controls-{language}.bmp', 2)
            s.tap('Return', 4).say(f'capture ui-f2-{language}-0.bmp', 2)
            for page in range(1, 2 * players + 1 + gun):      # the players', the Light Phaser's, the options
                s.tap('Right', 3).say(f'capture ui-f2-{language}-{page}.bmp', 2)
            s.tap('F2', 4)
            s.tap('P' if gg else 'Return', 4).say(f'capture ui-pause-{language}.bmp', 2).tap('F1', 4)
            s.say(f'capture ui-pause-help-{language}.bmp', 2).tap('F1', 4).tap('P' if gg else 'Return', 4)
            s.tap('F7', 5)
        # rebinding: a key and a button of player 1, the combinations; Shift+F1 restarts the guest and the window comes back.
        s.pages().tap('Down', 2).tap('Return', 3).tap('J', 3).say('capture ui-bound-key.bmp', 2)
        s.tap('Right', 3).tap('Return', 3).say('attach 0', 3).say('button 0 leftstick 1', 2).say('button 0 leftstick 0', 4)
        s.say('capture ui-bound-pad.bmp', 2)
        s.tap('F2', 4)
        s.tap('F5', 6).at(s.now + 190).say('capture ui-sprites.bmp', 2).tap('F5', 6).at(s.now + 190)
        s.tap('F1', 2, shift=True).at(s.now + 60).say('capture ui-after-reset.bmp', 2)
    else:
        raise SystemExit(f'unknown Master System script {kind}')
    s.at(s.now + 20).say('capture end.bmp', 2).say('quit')
    return s.text()


def gb_script(kind: str) -> str:
    """Scripts for the Game Boy (one player) on the kit (HOST_KIT.md phase 5). The shell of the former host and the kit differ on
    purpose in the pictures of menus and notices and in the sound device, so the scripts are split by what they prove:

    play       the machine's input and the pictures: every key and button, the sticks around the threshold, opposite directions,
               filters and display modes with the pictures taken after the notices are gone. The joypad registers the cartridge
               was handed (`G` lines) and the pictures must agree to the bit.
    autofire   F6, held buttons (decision D4 and the shared notice).
    states     F9 with nothing saved, F8, play on, F9, F8 again: the state files are compared.
    ui         help, F2 pages and options in the five languages, the Pause menu, rebinding, the combinations, the palette, restart by
               Shift+F1: the pictures are read by eye."""
    s = Script()
    s.at(60)
    if kind == 'play':
        s.say('attach 0', 3)
        for key in ('Up', 'Down', 'Left', 'Right', 'S', 'D', 'Return', 'Left_Shift', 'Right_Shift'):
            s.hold(key, 4)
        for button in ('a', 'b', 'back', 'start', 'dpup', 'dpdown', 'dpleft', 'dpright'):   # the shoulders were a second binding of A and B on the former host
            s.say(f'button 0 {button} 1', 3).say(f'button 0 {button} 0', 2)
        for axis, value in (('leftx', -32000), ('leftx', -16001), ('leftx', -15999), ('leftx', -12001), ('leftx', 12001),
                            ('leftx', 15999), ('leftx', 16001), ('lefty', -16001), ('lefty', -15999), ('lefty', 16001),
                            ('lefty', 32000)):
            s.say(f'axis 0 {axis} {value}', 3).say(f'axis 0 {axis} 0', 2)
        order = ('S', 'Right', 'D', 'Left', 'Down', 'Up', 'S', 'D', 'Return', 'Right_Shift')
        for n in range(60):
            s.hold(order[n % len(order)], 5).at(s.now + 20)
        for shot in range(4):                    # sharp, xBR, Scale2x, scanlines
            s.tap('F3', 8).at(s.now + 190).say(f'capture filter-{shot}.bmp', 2)
        for shot in range(3):                    # pixel, fit, window
            s.tap('F4', 8).at(s.now + 190).say(f'capture display-{shot}.bmp', 2)
        s.tap('F4', 8).at(s.now + 190).say('capture display-3.bmp', 2)
    elif kind == 'opposite':      # opposite directions cancel in the kit's pad word (the former host sent both to the cartridge)
        s.say('hold Left', 0).say('hold Right', 0).say('hold Up', 0).say('hold Down', 0).say('hold S', 0).say('hold D', 3)
        for key in ('Left', 'Right', 'Up', 'Down', 'S', 'D'):
            s.say(f'release {key}', 0)
        s.at(s.now + 3)
    elif kind == 'autofire':
        s.say('attach 0', 3)
        s.hold('S', 12).tap('F6', 3).at(s.now + 190).hold('S', 24).hold('D', 24)
        s.say('button 0 b 1', 0).say('button 0 a 1', 20).say('button 0 b 0', 0).say('button 0 a 0', 4)
        s.hold('Return', 6)
        s.tap('F6', 3).at(s.now + 190).hold('S', 12)
    elif kind == 'states':
        s.at(60).tap('F9', 4).at(s.now + 190).say('capture states-nothing.bmp', 2)
        s.hold('Right', 30).tap('F8', 4).at(s.now + 190).hold('Left', 30).hold('Right', 12).tap('F9', 4).at(s.now + 190)
        s.say('capture states-loaded.bmp', 2).hold('D', 6).tap('F8', 4).at(s.now + 40)
    elif kind == 'load':          # a state written by the other host (--seed-datas): load it and watch the continuation
        s.at(60).tap('F9', 4).at(s.now + 190)
        for shot in range(4):
            s.say(f'capture load-{shot}.bmp', 2).at(s.now + 40)
    elif kind == 'ui':
        for language in range(LANGUAGES):
            s.tap('F1', 4).say(f'capture ui-help-{language}.bmp', 2).tap('F1', 4)
            s.tap('F2', 4).say(f'capture ui-tiles-{language}.bmp', 2).tap('Return', 4).say(f'capture ui-controls-{language}.bmp', 2)
            s.tap('Return', 4).say(f'capture ui-f2-{language}-0.bmp', 2)
            for page in range(1, 3):
                s.tap('Right', 3).say(f'capture ui-f2-{language}-{page}.bmp', 2)
            s.tap('F2', 4)
            s.tap('P', 4).say(f'capture ui-pause-{language}.bmp', 2).tap('F1', 4)
            s.say(f'capture ui-pause-help-{language}.bmp', 2).tap('F1', 4).tap('P', 4)
            s.tap('F7', 5)
        # rebinding: a key and a button of player 1, the combinations; Shift+F1 restarts the machine.
        s.pages().tap('Down', 2).tap('Return', 3).tap('J', 3).say('capture ui-bound-key.bmp', 2)
        s.tap('Right', 3).tap('Return', 3).say('attach 0', 3).say('button 0 leftstick 1', 2).say('button 0 leftstick 0', 4)
        s.say('capture ui-bound-pad.bmp', 2)
        s.tap('F2', 4)
        s.tap('F5', 6).at(s.now + 190).say('capture ui-palette.bmp', 2).tap('F5', 6).at(s.now + 190)
        s.tap('F1', 2, shift=True).at(s.now + 60).say('capture ui-after-reset.bmp', 2)
    else:
        raise SystemExit(f'unknown Game Boy script {kind}')
    s.at(s.now + 20).say('capture end.bmp', 2).say('quit')
    return s.text()


PAD_A = '4369 4369 Pad One'          # attachx: vendor 0x1111, product 0x1111, name
PAD_B = '8738 8738 Pad Two'          # vendor 0x2222
PAD_TWIN = '13107 13107 Twin Pad'    # two pads with this identity share a GUID and a name


def pad_scenario(name: str) -> tuple[str, list]:
    """Scripts for the pad slot policy (HOST_KIT.md divergence 10): which player a virtual controller drives, how
    the Gamepad row of the F2 gamepad pages changes it, hot-plug, and the capture on a player without a pad.

    Returns the script and its probes: (iteration, expected) where a probe presses button A of a virtual
    controller (and, for 'kb+pad', the first player's S key) and `expected` is the set of players
    whose pad word must show it. `check_pads` reads them back from events.log. Use a game without a gun: in a gun game the first
    player's A fires the gun and is left out of the pad word (28 November 2026), so every probe of player 1 reads WRONG there."""
    s, probes, shots = Script(), [], []

    def probe(slot, expect, key=False):
        probes.append((s.now, sorted(expect)))
        if key:
            s.say('hold S', 0)
        s.say(f'button {slot} a 1', 2)
        s.say(f'button {slot} a 0', 0)
        if key:
            s.say('release S', 0)
        s.at(s.now + 3)

    def row(page_presses, *steps):
        """The pages of F2, `page_presses` times Right (page 1 is player 1's gamepad, 3 player 2's), Up to the Gamepad row, then steps."""
        s.pages()
        for _ in range(page_presses):
            s.tap('Right', 3)
        s.jump('Up', DEVICE_ROW_UPS)
        for step in steps:
            if step == 'capture':
                shots.append(1)
                s.say(f'capture {name}-{len(shots)}.bmp', 2)
            else:
                s.tap(step, 3)
        s.tap('F2', 4)

    s.at(40)
    if name == 'one':          # one pad: Automatic gives it to player 1; player 1 on None gives it to player 2
        s.say(f'attachx 0 {PAD_A}', 4)
        probe(0, [0])
        row(1, 'capture', 'Return', 'capture', 'Return', 'capture')
        probe(0, [1])                     # player 1 None: the pad drives player 2
        probe(0, [0, 1], key=True)        # ... and the keyboard still drives player 1
        row(1, 'Return', 'capture')       # None -> Automatic
        probe(0, [0])
        row(1, 'Delete')
    elif name == 'two':        # two different pads: pinning the second to player 1 swaps them
        s.say(f'attachx 0 {PAD_A}', 4).say(f'attachx 1 {PAD_B}', 4)
        probe(0, [0]); probe(1, [1])
        row(1, 'capture', 'Return', 'Return', 'capture')        # Automatic -> Pad One -> Pad Two (taken from player 2)
        probe(1, [0]); probe(0, [1])
        row(3, 'capture')
        row(1, 'Delete'); probe(0, [0]); probe(1, [1])           # back to Automatic: the pads are dealt again in plug order
    elif name == 'twin':       # two identical pads: numbered; pinning the second one to player 1 swaps them
        s.say(f'attachx 0 {PAD_TWIN}', 4).say(f'attachx 1 {PAD_TWIN}', 4)
        probe(0, [0]); probe(1, [1])
        row(1, 'capture', 'Return', 'Return', 'capture')
        probe(1, [0]); probe(0, [1])
    elif name == 'twin-unplug':  # both players pinned to identical pads: unplugging one never moves the other
        s.say(f'attachx 0 {PAD_TWIN}', 4).say(f'attachx 1 {PAD_TWIN}', 4)
        row(3, 'Return', 'Return')                               # player 2: Automatic -> Twin #1 -> Twin #2
        row(1, 'Return', 'capture')                              # player 1: Automatic -> Twin #1
        probe(0, [0]); probe(1, [1])
        s.say('detach 0', 4)
        probe(1, [1])                                            # player 2 keeps its pad; player 1 has none
        row(1, 'capture')                                        # "Twin Pad (disconnected)"
        s.say(f'attachx 0 {PAD_TWIN}', 4)
        probe(0, [0]); probe(1, [1])                             # plugged in again: back to player 1
    elif name == 'next-missing':  # Enter on a pinned pad that is missing goes on with the connected pads, then None
        s.say(f'attachx 0 {PAD_A}', 4).say(f'attachx 1 {PAD_B}', 4)
        row(3, 'Return', 'Return')                               # player 2: Automatic -> Pad One -> Pad Two
        s.say('detach 1', 4)
        row(3, 'Return', 'capture')                              # missing Pad Two -> Pad One (taken from player 1)
        probe(0, [1])
        row(3, 'Return', 'capture')                              # Pad One is the last pad -> None
        probe(0, [0])                                            # player 1, automatic, gets Pad One back
    elif name == 'combo':      # the quit combination is captured from the selected player's own pad only
        s.say(f'attachx 0 {PAD_A}', 4).say(f'attachx 1 {PAD_B}', 4)
        s.pages().tap('Right', 3).jump('Up', QUIT_PAD_UPS)                    # player 1's gamepad page, Quit row
        s.tap('Return', 3)
        s.say('button 1 b 1', 2).say('button 1 b 0', 4)                       # player 2's pad: ignored
        shots.append(1)
        s.say(f'capture {name}-waiting.bmp', 2)
        s.say('button 0 a 1', 2).say('button 0 a 0', 4)                       # player 1's pad: bound (quit_pad = A)
        s.say(f'capture {name}-bound.bmp', 2).tap('F2', 4)
    elif name == 'replug':     # player 2 pinned to a pad that is unplugged and plugged again; another pad stands in meanwhile
        s.say(f'attachx 0 {PAD_A}', 4).say(f'attachx 1 {PAD_B}', 4)
        probe(0, [0]); probe(1, [1])
        row(3, 'Return', 'Return', 'capture')                    # player 2: Automatic -> Pad One -> Pad Two
        probe(1, [1]); probe(0, [0])
        s.say('detach 1', 4)
        probe(0, [0])
        row(1, 'Return', 'Return', 'capture')                    # player 1: Automatic -> Pad One -> None
        probe(0, [1])                                            # player 2's pad is missing: Pad One stands in (27 Nov 2026)
        row(3, 'capture')                                        # "Pad One (in place of Pad Two)"
        s.say(f'attachx 1 {PAD_B}', 4)
        probe(1, [1]); probe(0, [])                              # plugged in again: back to player 2, the stand-in to nobody
        row(3, 'capture')
    elif name == 'persist':    # a second run on the preferences of 'replug': the pads plug in the other order
        s.say(f'attachx 1 {PAD_B}', 4).say(f'attachx 0 {PAD_A}', 4)
        probe(1, [1]); probe(0, [])
        row(1, 'capture'); row(3, 'capture')
    elif name == 'gb-replug':  # one player pinned to a pad that is unplugged and plugged again; another pad stands in meanwhile
        s.say(f'attachx 0 {PAD_A}', 4).say(f'attachx 1 {PAD_B}', 4)
        probe(0, [0]); probe(1, [])                               # the first pad is player 1's, the second one nobody's
        row(1, 'Return', 'capture')                               # Automatic -> Pad One
        probe(0, [0]); probe(1, [])
        s.say('detach 0', 4)
        probe(1, [0])                                             # the pinned pad is missing: Pad Two stands in (27 Nov 2026)
        row(1, 'capture')                                         # "Pad Two (in place of Pad One)"
        s.say(f'attachx 0 {PAD_A}', 4)
        probe(0, [0]); probe(1, [])                               # plugged in again: back to player 1
    elif name == 'gb-persist':  # a second run on the preferences of 'gb-replug': the pads plug in the other order
        s.say(f'attachx 0 {PAD_B}', 4).say(f'attachx 1 {PAD_A}', 4)
        probe(1, [0]); probe(0, [])                               # Pad One is pinned to player 1 wherever it is plugged
        row(1, 'capture')
    elif name == 'capture':    # the F2 binding of a player without a pad says so
        s.pages().tap('Right', 3).tap('Return', 3).say(f'capture {name}-p1.bmp', 2).tap('Escape', 3)
        s.say(f'capture {name}-p1-after.bmp', 2)
        s.tap('Right', 3).tap('Right', 3).tap('Return', 3).say(f'capture {name}-p2.bmp', 2).tap('Escape', 3).tap('F2', 4)
        s.say(f'attachx 0 {PAD_A}', 4)
        s.pages().tap('Right', 3).tap('Right', 3).tap('Right', 3).tap('Return', 3).say(f'capture {name}-p2-with-pad1.bmp', 2)
        s.tap('Escape', 3).tap('Left', 3).tap('Left', 3).tap('Return', 3).say(f'capture {name}-p1-with-pad.bmp', 2)
        s.say('button 0 leftstick 1', 2).say('button 0 leftstick 0', 4).say(f'capture {name}-p1-bound.bmp', 2).tap('F2', 4)
    else:
        raise SystemExit(f'unknown scenario {name}')
    s.at(s.now + 20).say(f'capture {name}-end.bmp', 2).say('quit')
    return s.text(), probes


def check_pads(out: Path, probes: list, family: str) -> int:
    """(family 'gb': one player, a line `G iteration dpad buttons` with the active-low registers; a pad that drives no player shows
    nowhere, so the expected players of a probe are only those that exist.)"""
    """Each probe must show up in the pad words of exactly the expected players (and nowhere else)."""
    words = {}
    for line in (out / 'events.log').read_text(encoding='ascii').splitlines():
        part = line.split()
        if part and part[0] == 'G':
            iteration = int(part[1])
            if family == 'x68':       # one line per answer to the core: G iteration port device id value (device 1: the joypad)
                if int(part[3]) == 1 and int(part[2]) < 2:
                    words.setdefault(iteration, [0, 0])[int(part[2])] |= 1
            elif family == 'nes':     # one line per port: G iteration port byte
                words.setdefault(iteration, [0, 0])[int(part[2])] = int(part[3], 16)
            elif family == 'gb':      # a line when the registers change: G iteration dpad buttons (active low)
                words[iteration] = [(~int(part[2], 16) | ~int(part[3], 16) << 4) & 0xFF, 0]
            elif family == 'sms':     # a line when a player's byte changes: G iteration player byte
                words.setdefault(iteration, [0, 0])[int(part[2]) - 1] |= int(part[3], 16)
            else:                     # G iteration p1 p2
                words[iteration] = [int(part[2], 16), int(part[3], 16)]
    failures = 0
    for iteration, expected in probes:
        if family == 'gb':
            expected = [player for player in expected if player < 1]
        seen = [0, 0]
        for n in (iteration, iteration + 1):
            for player, word in enumerate(words.get(n, [0, 0])):
                seen[player] |= word
        got = [player for player in (0, 1) if seen[player]]
        verdict = 'ok' if got == expected else 'WRONG'
        failures += got != expected
        print(f'iteration {iteration:4d}: expected players {expected}, saw {got} (words {seen[0]:04x} {seen[1]:04x}) {verdict}')
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='command', required=True)
    p = sub.add_parser('build'); p.add_argument('project', type=Path); p.add_argument('work', type=Path)
    p.add_argument('--plain', action='store_true', help='no harness: the executable as the game ships it (unpacked)')
    p.add_argument('--state-config', type=Path)
    p.add_argument('--patch', nargs=3, action='append', default=[], metavar=('FILE', 'OLD', 'NEW'),
                   help='replace text in a project file before building, e.g. retro_gun_game.h "RR16_GUN 0" "RR16_GUN 3"')
    p.add_argument('--legacy-host', type=Path, help='build the old console16_host_ui.c over this project instead of the kit')
    p.add_argument('--refresh-kit', nargs='?', const=True, default=False, type=Path, metavar='TREE',
                   help="copy native/hostkit (and the runtime catalogue) of this tree, or of TREE, over the kit of the project")
    p.add_argument('--also', action='append', default=[], metavar='FILE', help='another source of the project to build against the harness (native/audio.c: the Mega Drive engine plays through its own device)')
    p.add_argument('--kit', choices=('nes',), help="build the host kit's adapter of this machine over a project converted before the kit")
    p = sub.add_parser('build-x68', help='the X68000 export of a kept build, host sources of TREE, against the harness')
    p.add_argument('kept', type=Path, help='the kept build folder holding CMakeCache.txt (.build/x68/win/<hash>/<hash>/native/build)')
    p.add_argument('work', type=Path); p.add_argument('--tree', type=Path, default=ROOT, help='working tree, or an unpacked archive of the release tag (native and tools)')
    p = sub.add_parser('build-sms', help='the Master System / Game Gear export of a kept build, native of TREE, against the harness')
    p.add_argument('kept', type=Path, help='the kept build folder holding CMakeCache.txt (.build/<system>_<game>_..._banked/build-native)')
    p.add_argument('work', type=Path); p.add_argument('--tree', type=Path, default=ROOT, help='working tree, or an unpacked archive holding native')
    p = sub.add_parser('build-gb', help='the Game Boy export of a kept build, its host sources against the harness')
    p.add_argument('project', type=Path, help='the kept build folder holding CMakeLists.txt (.build/gb_...)')
    p.add_argument('work', type=Path, help='kept between calls: a second build compiles what changed')
    p = sub.add_parser('run'); p.add_argument('exe', type=Path); p.add_argument('script', type=Path)
    p.add_argument('out', type=Path); p.add_argument('--timeout', type=int, default=900)
    p.add_argument('--arg', action='append', default=[], help='command-line argument of the game (e.g. --trace datas/trace.tsv)')
    p.add_argument('--seed-states', type=Path, help='a datas/states folder (of another run) to start from')
    p.add_argument('--seed-datas', type=Path, help='a whole datas folder (of another run, preferences included) to start from')
    p.add_argument('--env', action='append', default=[], metavar='NAME=VALUE', help='extra environment; @OUT@ is the output folder')
    p = sub.add_parser('pads', help='write the script of a pad slot scenario (one, two, twin, replug, persist, capture); probes go to OUT.probes')
    p.add_argument('scenario'); p.add_argument('out', type=Path)
    p = sub.add_parser('check-pads', help='check the probes of a pad scenario against the events.log of a run')
    p.add_argument('out', type=Path, help='the run folder'); p.add_argument('probes', type=Path); p.add_argument('family', choices=('md', 'snes', 'ng', 'cps1', 'nes', 'x68', 'sms', 'gb'))
    p = sub.add_parser('compare'); p.add_argument('a', type=Path); p.add_argument('b', type=Path)
    p.add_argument('--ignore-events', nargs='*', default=[], metavar='TAG', help='events.log line tags to leave out, e.g. C (cursor)')
    p.add_argument('--ignore-files', nargs='*', default=[], metavar='NAME', help='files to leave out, e.g. f2-0-4.bmp')
    p = sub.add_parser('script', help='write the standard battery of the shell for one machine')
    p.add_argument('family', choices=('md', 'snes', 'ng', 'cps1', 'nes', 'x68', 'sms', 'gg', 'gb')); p.add_argument('out', type=Path)
    p.add_argument('--gb', choices=('play', 'opposite', 'autofire', 'states', 'load', 'ui'), default='play', help='the Game Boy script to write')
    p.add_argument('--sms', choices=('play', 'autofire', 'states', 'ui'), default='play', help='the Master System / Game Gear script to write')
    p.add_argument('--x68', choices=('play', 'autofire', 'keyboard', 'keyrow', 'mouse', 'ui', 'states'), default='play', help='the X68000 script to write')
    p.add_argument('--shift', type=int, default=0, help='X68000: add this to every iteration (the former host presents nothing for its first frame, the kit does)')
    p.add_argument('--players', type=int, default=2); p.add_argument('--gun', action='store_true')
    p.add_argument('--soak', type=int, default=2400, help='iterations of play between the sweeps and the menus')
    p.add_argument('--pages', type=int, default=0, help='F2 pages (default: 2 per player, the machine page, the options)')
    args = parser.parse_args()
    if args.command == 'script' and args.family in ('sms', 'gg'):
        args.out.write_text(sms_script(args.sms, args.family == 'gg', args.gun), encoding='ascii')
        return 0
    if args.command == 'script' and args.family == 'gb':
        args.out.write_text(gb_script(args.gb), encoding='ascii')
        return 0
    if args.command == 'script' and args.family == 'x68':
        text = x68_script(args.x68)
        if args.shift:
            text = ''.join(f'{int(line.split(" ", 1)[0]) + args.shift} {line.split(" ", 1)[1]}' for line in text.splitlines(True))
        args.out.write_text(text, encoding='ascii')
        return 0
    if args.command == 'script':
        pages = args.pages or 2 * args.players + (1 if args.gun or args.family == 'cps1' else 0) + 1
        args.out.write_text(battery(args.family, args.players, args.gun, pages, soak=args.soak), encoding='ascii')
        return 0
    if args.command == 'pads':
        text, probes = pad_scenario(args.scenario)
        args.out.write_text(text, encoding='ascii')
        lines = [' '.join(map(str, [i, *e])) for i, e in probes]
        args.out.with_name(args.out.name + '.probes').write_text('\n'.join(lines) + '\n', encoding='ascii')
        return 0
    if args.command == 'check-pads':
        probes = [(int(line.split()[0]), [int(n) for n in line.split()[1:]]) for line in args.probes.read_text(encoding='ascii').splitlines() if line.strip()]
        return check_pads(args.out.resolve(), probes, args.family)
    if args.command == 'build-gb':
        print(build_gb(args.project.resolve(), args.work.resolve()))
        return 0
    if args.command == 'build-sms':
        print(build_sms(args.tree.resolve(), args.kept.resolve(), args.work.resolve()))
        return 0
    if args.command == 'build-x68':
        print(build_x68(args.tree.resolve(), args.kept.resolve(), args.work.resolve()))
        return 0
    if args.command == 'build':
        print(build(args.project.resolve(), args.work.resolve(), args.plain, args.state_config,
                     args.refresh_kit if args.refresh_kit is True or not args.refresh_kit else args.refresh_kit.resolve(), args.patch, args.legacy_host, args.kit, args.also))
        return 0
    if args.command == 'run':
        code = play(args.exe.resolve(), args.script.resolve(), args.out.resolve(), args.timeout, args.env, args.seed_states, args.seed_datas, args.arg)
        print('exit', code)
        short = ended_early(args.script.resolve(), args.out.resolve())
        if short:
            print(short)
            return 4
        return 0 if code == 0 else 1
    return compare(args.a.resolve(), args.b.resolve(), tuple(args.ignore_events), tuple(args.ignore_files))


if __name__ == '__main__':
    raise SystemExit(main())
