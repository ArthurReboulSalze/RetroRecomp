"""The second core of the Amiga 500 (OCS or ECS) and of the Amiga 1200 (AGA), 50 or 60 Hz, RR-Chips: a machine of our own (native/amiga_chips) in the place of vAmiga's. A player's
game on it is made by amiga_chips_game.py; this module measures the core for a developer and publishes nothing (docs/AMIGA.md « A second core: RR-Chips »).

`convert` runs the machine's own conversion, unchanged, in a
process of its own that writes in this core's work folder and keeps a library of its own there; then it builds that game a second time, the
same translated 68000 code and the same install on our machine, plays the conversion's routes on it, hidden, and compares every frame with
the conversion's fresh vAmiga reference run. It ends with its report's place and no game: the present export is untouched.

What the figures say: equal to vAmiga on those routes, never « exact ». vAmiga is not the hardware; in the few places where our chips follow
the published description and vAmiga does not, the comparison runs them as vAmiga does (RR_LIKE_VAMIGA, native/amiga_chips/README.md).
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from .core import ConversionError
from .paths import ASSETS, ROOT

SWITCH = 'RETRO_RECOMP_AMIGA_CHIPS'     # a developer who runs Retro-Recomp from its source sets it to 1
ECS = 'RR_ECS'  # the same developer sets it to 1 for the ECS Denise, which the reference (OCS) does not have; session.cpp reads it
A1200 = 'a1200'
CHIPS = ASSETS / 'native/amiga_chips'
PASSED_ON = ('title', 'variant', 'scan_level', 'frames', 'passes', 'amiga_kickstart', 'standard_override')       # the options the conversion takes from the batch
ATTEMPTS = 3        # how many times the game is converted when others convert it too at the same moment
MEASURED = 'Nothing was published, the present export is untouched. {result} What this core measured: {report}'


class NothingPublished(ConversionError):
    """The end of a conversion that measured the game and publishes nothing: no failure, and never converted again (batch.py)."""
    nothing_published = True


def offered() -> bool:
    """Whether this installation may show the core: a developer asked for it, from the source."""
    return os.environ.get(SWITCH) == '1' and not getattr(sys, 'frozen', False) and (CHIPS / 'CMakeLists.txt').is_file()


def refused(source, kick, system: str = 'amiga') -> str:
    """Why this machine cannot take an install, '' when it can: said before the long part of the conversion."""
    from .amiga_conversion import is_floppy
    if is_floppy(source):
        return ''       # the player's Kickstart is the machine's ROM then, and `kick` is an install's
    if system != A1200 and kick is not None:
        return 'RR-Chips has not run an Amiga 500 install that needs a Kickstart yet.'
    return ''


def ecs_denise() -> bool:
    """Whether our machine of this measure has the ECS Denise."""
    return os.environ.get(ECS) == '1'


def chips_tests(folder: Path) -> Path:
    """The chips' own tests (native/amiga_chips/tests), built: a program that answers 0 when all of them pass."""
    from .core import run, toolchain
    from .platforms import build_executable, build_jobs, cmake_target_args
    cmake, generator = toolchain()
    folder.mkdir(parents=True, exist_ok=True)
    run([cmake, '-S', CHIPS, '-B', folder, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=folder / 'build.log')
    run([cmake, '--build', folder, '--config', 'Release', '--parallel', build_jobs()], log=folder / 'build.log', timeout=1200)
    return build_executable(folder, 'amiga_chips_tests')


def one_model(system: str) -> str:
    """The chips built for this Amiga alone, which costs less than a player for either (session/CMakeLists.txt); '' would be for either."""
    return f'-DRR_CHIPS_MODEL={1200 if system == A1200 else 500}'


def build_player(build: Path, moira: Path, work: Path, system: str) -> Path:
    """The game of one conversion's work folder on our machine: its translated code and its payload, as they are."""
    from .core import run, toolchain
    from .core_budget import compile_jobs
    from .platforms import build_executable, cmake_target_args, sdl_install
    cmake, generator = toolchain()
    run([cmake, '-S', CHIPS / 'session', '-B', build, '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}',
         one_model(system), f'-DRR_NATIVE={(ASSETS / "native").as_posix()}', f'-DRR_MOIRA={moira.as_posix()}',
         f'-DRR_AMIGA_GENERATED={(work / "native").as_posix()}', f'-DRR_AMIGA_PAYLOAD_DIR={(work / "payload").as_posix()}'], log=build / 'build.log')
    run([cmake, '--build', build, '--config', 'Release', '--parallel', str(compile_jobs())], log=build / 'build.log', timeout=3600)
    return build_executable(build, 'player')


def replay(game: Path, folder: Path, frames: int, events: Path, may_quit: bool) -> dict:
    """One route on our machine, hidden, as amiga_conversion.replay plays it on today's; the chips « like vAmiga » (the module's docstring)."""
    from .amiga_conversion import read_result
    from .conversion_common import spawn
    result = spawn([game, '--headless', '--frames', frames, '--report', folder / 'result.json', '--trace', folder / 'trace.tsv', '--input-events', events,
                    '--resload-log', folder / 'resload.log', '--capture', folder / 'frame.ppm'], cwd=folder, timeout=max(600, frames // 4),
                   env={**os.environ, 'RR_LIKE_VAMIGA': '1', ECS: str(int(ecs_denise()))}, capture_output=True, encoding='utf-8', errors='replace')
    if result.returncode not in (0, 2):
        raise ConversionError(f'RR-Chips: the game stopped (exit {result.returncode}). {result.stderr[-1000:]}')
    report = read_result(folder / 'result.json')
    if report.get('stopped') and not (may_quit and report.get('quit')):
        raise ConversionError(f'RR-Chips: the install stopped at frame {report.get("frames")}: {report.get("error")}')
    return report


def differences(ours: Path, reference: Path) -> dict:
    """How many frames of two traces differ, for each kind of evidence; the sound apart, which two mixers never give sample for sample."""
    first, second = ([line.split('\t') for line in path.read_text(encoding='ascii').splitlines()] for path in (ours, reference))
    if first[0] != second[0]:
        raise ConversionError('RR-Chips: the two traces do not have the same columns.')
    kinds = {'picture': ('video',), 'sound': ('pcm',), 'ram': ('ram',)}
    named = {name for names in kinds.values() for name in names} | {'frame'}
    kinds['cpu_registers'] = tuple(name for name in first[0] if name not in named)
    columns = {kind: [first[0].index(name) for name in names] for kind, names in kinds.items()}
    rows = list(zip(first[1:], second[1:]))
    return {'frames': len(rows), 'same_length': len(first) == len(second),
            'frames_that_differ': {kind: sum(any(a[i] != b[i] for i in indexes) for a, b in rows) for kind, indexes in columns.items()}}


def drives_match(ours: dict, reference: dict) -> bool:
    """Whether two runs of a floppy game changed the same disks at the same frames and wrote on as many tracks; so do two runs of an install, which has none."""
    def seen(result: dict) -> tuple:
        return (result.get('drive') or {}).get('changed'), (result.get('disk') or {}).get('changed_tracks')
    return seen(ours) == seen(reference)


def followed(row: dict) -> bool:
    """Whether a route's pictures, RAM and registers were the reference's in every frame, and its resload calls and its disks too (the sound is reported, not judged)."""
    return row['same_length'] and row['resload_match'] and row['disks_match'] and not any(count for kind, count in row['frames_that_differ'].items() if kind != 'sound')


def still_there(checks: Path) -> bool:
    """Whether a conversion's work folder holds what it left there: each one starts by making a checks folder (qa-*), and they stay.
    Asked under the folder's lock, which today's conversion of the same game takes too."""
    return max(checks.parent.glob('qa-*'), key=lambda folder: folder.stat().st_mtime_ns) == checks


def trial(path: Path, *, emit=print, system='amiga', **options) -> dict:
    """One game converted and measured on our machine. Returns the report, also written as `chips-report.json` in the work folder."""
    from . import amiga_kickstart
    from .amiga import read_input
    from .amiga_conversion import MODELS, is_floppy, ntsc_install, read_result
    from .core import run_process
    from .library import atomic_json, entry_lock
    began = time.perf_counter()
    source = read_input(Path(path), options.get('variant') or '')
    try:
        kick = None if is_floppy(source) else amiga_kickstart.require(options.get('amiga_kickstart'), Path(path), plain_68000=system != A1200, slave=source.slave_path)
    except ValueError as error:
        raise ConversionError(str(error)) from None
    if reason := refused(source, kick, system):
        raise ConversionError(reason)
    home = ROOT / '.build' / 'amiga-chips'
    project = home / (source.sha256[:16] + ('-' + system if system == A1200 else ''))     # one archive may be converted for both machines
    with entry_lock(project, timeout=3600):
        emit('Amiga (RR-Chips): converting the game as today, for its translated code and its reference runs.')
        settings = {name: options[name] for name in PASSED_ON if options.get(name) is not None}
        asked = project / 'conversion.json'
        asked.write_text(json.dumps({'path': str(path), 'output': str(project / 'conversion'), 'system': system, **settings}, default=str), encoding='utf-8')
        for attempt in range(ATTEMPTS):
            if attempt:
                emit('Amiga (RR-Chips): another conversion of this game came in between; converting it again.')
            said = run_process([sys.executable, '-B', '-m', 'retrorecomp.amiga_chips', str(asked)], cwd=ROOT, capture_output=True, encoding='utf-8',
                               errors='replace', timeout=4 * 3600, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0,
                               env={**os.environ, 'RETRO_RECOMP_LIBRARY_DIR': str(home / 'library')})
            (project / 'conversion.log').write_text(said.stdout + said.stderr, encoding='utf-8')
            if said.returncode:
                raise ConversionError('RR-Chips: the conversion it starts from failed: ' + (said.stderr.strip() or said.stdout.strip())[-1500:])
            base = json.loads((project / 'conversion' / 'conversion-report.json').read_text(encoding='utf-8'))
            checks = Path(base['qualification_directory'])
            work = checks.parent
            # Its work folder is the one of every conversion of this game, and its lock was free since it ended: another may have written there.
            with entry_lock(work / 'lock', timeout=3600):
                if still_there(checks):
                    emit('Amiga (RR-Chips): building the same game on our machine.')
                    player = build_player(project / 'build', work.parent / 'vamiga' / 'Core/Components/CPU/Moira', work, system)
                    inputs = project / 'inputs'
                    shutil.rmtree(inputs, ignore_errors=True)
                    inputs.mkdir()
                    for route in base['final_checks']:
                        shutil.copy2(work / f'inputs-{route["route"]}.txt', inputs / f'{route["route"]}.txt')
                    break
        else:
            raise ConversionError('RR-Chips: other conversions of this game kept changing its work folder. Try again when they are over.')
        routes = []
        for route in base['final_checks']:
            name = route['route']
            folder = project / 'runs' / name
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            exported = folder / player.name         # the game keeps its saves beside itself: a folder of its own for each run
            shutil.copy2(player, exported)
            result = replay(exported, folder, route['frames'], inputs / f'{name}.txt', bool(route.get('ended_by_game')))
            reference = checks / f'reference-{name}'
            native, interpreted = result['native'], result['interpreted']
            routes.append({'route': name, **differences(folder / 'trace.tsv', reference / 'trace.tsv'),
                           'resload_match': (folder / 'resload.log').read_bytes() == (reference / 'resload.log').read_bytes(),
                           'disks_match': drives_match(result, read_result(reference / 'result.json')),
                           'native_entries': native, 'interpreted_opcodes': interpreted,
                           'interpreter_percent': 100 * interpreted / max(1, native + interpreted), 'nonblack_frames': result['nonblack_frames']})
        report = {'tool': 'Retro-Recomp', 'core': 'chips', 'system': system, 'title': base['executable'], 'source_identity': source.sha256, 'disks': len(source.disks) if is_floppy(source) else 0,
                  'published': False, 'game': str(player), 'model': MODELS[system].description, 'video': 'NTSC' if ntsc_install(source) else 'PAL',
                  'denise': 'Lisa' if system == A1200 else 'ECS' if ecs_denise() else 'OCS', 'routes': routes, 'followed_the_reference': all(map(followed, routes)),
                  'reference': 'this conversion\'s fresh vAmiga runs (interpreted CPU); our chips in « like vAmiga » mode',
                  'native_code': 'final_checks of the conversion it starts from, and `routes` here for the counted interpreter',
                  'chips': ('Alice, Copper, Blitter, Lisa' if system == A1200 else 'Agnus, Copper, Blitter, Denise') + ', Paula, CIAs, floppy drive: our own code, run clock by clock, not translated from a program',
                  'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None,
                  'conversion_report': str(project / 'conversion' / 'conversion-report.json'), 'wall_seconds': round(time.perf_counter() - began, 3)}
        atomic_json(project / 'chips-report.json', report)
        return {**report, 'report': project / 'chips-report.json'}


def convert(path, *, profile=None, emit=print, system='amiga', **options) -> Path:
    """The batch's converter for this core on the Amiga 500: it measures, and publishes nothing."""
    if profile is not None:
        raise ConversionError('Amiga installs are read from their content; TOML cartridge profiles do not apply.')
    done = trial(Path(path), emit=emit, system=system, **options)
    frames = sum(row['frames'] for row in done['routes'])
    result = (f'{frames} frames: pictures, RAM and CPU registers all as in the reference.' if done['followed_the_reference'] else
              'Some frames are not as in the reference.')
    raise NothingPublished(MEASURED.format(result=result, report=done['report']))


def convert_1200(path, **options) -> Path:
    """The same on the Amiga 1200, whose Kickstart has an option of its own (systems/amiga.py)."""
    return convert(path, system=A1200, amiga_kickstart=options.pop('a1200_kickstart', None), **options)


def _conversion(settings: Path) -> int:
    """The process `trial` starts: today's conversion, without a cover and without what the library or other players know of the game."""
    from .amiga_conversion import convert as today
    given = json.loads(settings.read_text(encoding='utf-8'))
    try:
        today(given.pop('path'), use_cover=False, online_cover=False, use_remembered=False, **given)
    except ConversionError as error:
        print(error, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(_conversion(Path(sys.argv[1])))
