"""Conversion of a Sega 32X cartridge (docs/SEGA_32X.md): the loop, its checks and its report.

1. The machine that interprets everything plays the routes (the reference) and records what the 68000 and the two SH-2 ran.
2. A game with native code made from that plays the same routes: every frame, sound and memory must be the reference's. What it still interpreted (the Z80's code is
   only recorded by such a run) is learned, and the pass is made again, a few times at most.
3. The file a player receives plays them once more, and loads a quick state in a fresh process.
The routes of one phase run side by side (core_budget); what they show is put together in the order of the plan.
Each processor's interpreted instructions are counted apart. The reference is our own interpreters on one model of the machine: no hardware is compared.
"""
from __future__ import annotations

import csv
import json
import re
import shutil
import time
from dataclasses import replace
from datetime import datetime, timezone
from functools import cache
from pathlib import Path

from . import __version__, core_budget, s32x_build, s32x_sh2, timings as stages
from .console16 import md_ordinary_saves, reference_differences
from .conversion_common import probe_environment, resolve_scan_level, spawn
from .conversion_gates import STALLED_SHARE, route_warnings
from .core import ConversionError
from .delivery_evidence import FNV_BASIS, FNV_MASK, FNV_PRIME, FrameRow, liveness_summary, report_fields
from .platforms import target_id
from .random_routes import MD_BITS, long_routes, write_route
from .report_schema import write_report
from .scan_levels import console16_budget

PASSES = 4
RUN_TIMEOUT = 3600
PROBE_MB = 128        # core_budget; the peak committed memory of one run, measured on 3 December 2026 (Doom, 11 runs): 60 to 84 MB
LIVENESS_FIELDS = {name: name for name in ('frames', 'distinct_pictures', 'picture_changes', 'last_picture_change_frame', 'distinct_sound_blocks')}
LATE_STOP = 2 / 3     # a picture that stops for good before this share of a route is said too: Virtua Racing Deluxe froze after 80 seconds
COUNTS = ('native', 'interpreted', 'jumped', 'main_jumped', 'observed', 'observed_lost')     # how a run was made, and the totals of a process: nothing two runs must share


def _system() -> dict:
    from .systems import get_profile
    profile = get_profile('s32x')
    return {'id': profile.id, 'name': profile.name, 'status': profile.status}


def probe(executable: Path, folder: Path, name: str, frames: int, *, reference=False, observe: Path | None = None, script: Path | None = None, more=()) -> dict:
    """One run without a window: the report with the path of its trace."""
    folder.mkdir(parents=True, exist_ok=True)
    report, trace = folder / f'{name}.json', folder / f'{name}.csv'
    report.unlink(missing_ok=True)
    command = [executable, '--frames', frames, '--report', report, '--trace', trace, *(['--input-script', script] if script else []), *more]
    values = {'GENESIS_FORCE_INTERP': '1'} if reference else {}
    if observe:
        values['RR_S32X_OBSERVE'] = str(observe)
    done = spawn(command, cwd=folder, env=probe_environment(remove=('GENESIS_FORCE_INTERP', 'RR_S32X_OBSERVE'), **values), timeout=RUN_TIMEOUT,
                 phase='reference_runs' if reference else 'native_runs', capture_output=True, text=True, encoding='utf-8', errors='replace')
    (folder / f'{name}.log').write_text(done.stdout + done.stderr, encoding='utf-8')
    if done.returncode == 8 and '--save-state' in more:
        raise NotReady(f'Sega 32X {name}: no quick state can be taken at frame {frames}.')
    if done.returncode or not report.is_file():
        raise ConversionError(f'Sega 32X {name}: the run stopped with code {done.returncode} ({done.stderr.strip()[-300:]}). See {folder}.')
    data = json.loads(report.read_text(encoding='utf-8'))
    if data['frames'] != frames or data['execution_fault']:
        raise ConversionError(f'Sega 32X {name}: the run stopped at frame {data["frames"]}. See {folder}.')
    return {'scenario': name, **data, 'trace': trace}


def rows_of(trace: Path) -> list[dict]:
    with open(trace, encoding='ascii', newline='') as file:
        return [{key: value for key, value in row.items() if key not in COUNTS} for row in csv.DictReader(file)]


def differences(run: dict, reference: dict) -> list[str]:
    """What a run and its reference do not have in common: the Mega Drive half's own fields, the adapter's, then each frame."""
    found = reference_differences('md', run, reference)
    ours, theirs = run['s32x'], reference['s32x']
    for key, value in theirs.items():
        if isinstance(value, dict):
            found += [f'{key} {name}' for name, what in value.items() if name not in COUNTS and what != ours[key][name]]
            if sum(value[name] for name in ('native', 'interpreted')) != sum(ours[key][name] for name in ('native', 'interpreted')):
                found.append(f'{key} instruction count')
        elif key not in COUNTS and value != ours[key]:
            found.append(key)
    a, b = rows_of(run['trace']), rows_of(reference['trace'])
    first = next((number for number, (x, y) in enumerate(zip(a, b), 1) if x != y), None)
    if len(a) != len(b) or first:
        found.append(f'frame {first or min(len(a), len(b))}')
    return found


@cache
def black_pictures() -> frozenset:
    """The hashes the trace gives a picture that is all black (native/console16_video.h: the geometry, then each point), for every size the machine shows."""
    found = set()
    for width in (256, 320):
        for lines, raster in ((224, 224), (240, 240), (448, 224), (480, 240)):
            value = FNV_BASIS
            for part in (width, lines, raster, *[0xff000000] * (width * lines)):
                value = (value ^ part) * FNV_PRIME & FNV_MASK
            found.add(f'{value:016x}')
    return frozenset(found)


def liveness(trace: Path) -> dict:
    """What moved on a route, from its trace. No audible frame is claimed: at rest the FM gives a constant level, not zeros, and the PWM is not in the trace's counts. The first
    picture after power-on is partly undrawn memory: it counts as one that is not black. Nothing is said of what is shown."""
    rows = rows_of(trace)
    return {**report_fields(liveness_summary(FrameRow(int(row['frame']), row['frame_hash'], sound=row['audio_hash']) for row in rows), LIVENESS_FIELDS),
            'nonblack_frames': sum(row['frame_hash'] not in black_pictures() for row in rows)}


def stopped_routes(rows: list[dict]) -> tuple[list[str], list[str]]:
    """Words about the routes whose picture stopped for good: (for the report, for the log). Before a tenth of the route they are the common ones; after it, ours. When every route
    stopped that early, batch.py says it of the whole game (route_verdict.py), and the log is not told twice."""
    early = route_warnings(rows)
    late = [f'{row["scenario"]}: the picture stopped changing at frame {last} of {frames}: a still screen, or a game that hangs'
            for row in rows for frames, last in [(row['liveness']['frames'], row['liveness']['last_picture_change_frame'])] if frames * STALLED_SHARE <= last < frames * LATE_STOP]
    return early + late, [] if len(early) == len(rows) else early + late


class NotReady(ConversionError):
    """A quick state was asked at a frame where a processor is inside a bus access: the player's shell waits for the next frame."""


class Learned:
    """What the runs of one conversion showed of each processor's code. Nothing is kept for the next one: the reference runs see it again."""

    def __init__(self):
        self.entries: set[int] = set()
        self.ram: dict[tuple, dict] = {}
        self.z80: dict[tuple, dict] = {}
        self.sh2: dict[tuple, int] = {}

    def size(self) -> tuple:
        return len(self.entries), len(self.ram), len(self.z80), len(self.sh2)

    def add(self, run: dict, observed: Path | None = None) -> None:
        self.entries |= set(run['rom_entries'])
        self.ram |= {(row['address'], row['bytes'].lower()): row for row in run['ram_variants']}
        found = list(run.get('z80_variants', ()))
        for raw in run.get('z80_driver_images', ())[:4]:             # every position of a driver the 68000 put in the Z80's RAM, as the Mega Drive learns it
            if isinstance(raw, str) and re.fullmatch('[0-9a-fA-F]{16384}', raw):
                image = bytes.fromhex(raw)
                window = image + image[:3]
                found += [{'address': pc, 'bytes': window[pc:pc + 4].hex()} for pc in range(8192)]
        self.z80 |= {(row['address'], row['bytes'].lower()): row for row in found}
        for pc, word, count, slot, line in s32x_sh2.read_rows(observed) if observed else ():
            self.sh2[pc, word, slot, line] = self.sh2.get((pc, word, slot, line), 0) + count

    def arguments(self) -> dict:
        return {'entries': frozenset(self.entries), 'ram_variants': [self.ram[key] for key in sorted(self.ram)], 'z80_variants': [self.z80[key] for key in sorted(self.z80)],
                'sh2_rows': [(pc, word, count, slot, line) for (pc, word, slot, line), count in sorted(self.sh2.items())]}


def check_row(run: dict, match) -> dict:
    """One route of the report: four processors, four pairs of counts, never added."""
    master, slave = run['s32x']['master'], run['s32x']['slave']
    percent = lambda native, interpreted: round(100 * interpreted / max(1, native + interpreted), 6)
    return {'scenario': run['scenario'], 'name': run['scenario'], 'frames': run['frames'], 'native_entries': run['native_entries'], 'interpreted_opcodes': run['interpreted_opcodes'],
            'sub_native_entries': master['native'], 'sub_interpreted_opcodes': master['interpreted'], 'sub2_native_entries': slave['native'], 'sub2_interpreted_opcodes': slave['interpreted'],
            'audio_native_opcodes': run['audio_native_opcodes'], 'audio_interpreted_opcodes': run['audio_interpreted_opcodes'],
            'audio_native_cycles': run['audio_native_cycles'], 'audio_interpreted_cycles': run['audio_interpreted_cycles'],
            'interpreter_percent': percent(run['native_entries'], run['interpreted_opcodes']), 'sub_interpreter_percent': percent(master['native'], master['interpreted']),
            'sub2_interpreter_percent': percent(slave['native'], slave['interpreted']), 'reference_match': match,
            'last_picture_change_frame': run['last_picture_change_frame'], **{name: run['s32x'][name] for name in ('pwm_changes', 'pwm_peak', 'fm_peak', 'mix_clipped')},
            'adapter_counts': {name: run['s32x'][name] for name in ('fb_refused', 'fifo_lost', 'fifo_surplus', 'stopped', 'pwm_lost', 'late_accesses', 'late_most')}
            | {f'{cpu}_{name}': run['s32x'][cpu][name] for cpu in ('master', 'slave') for name in ('refused', 'exceptions')}}


def base_report(rom, level: str, checks: list[dict]) -> dict:
    """What every report of the machine says, whatever ran. The five measures stay apart and unclaimed."""
    return {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(), 'system': _system(), 'status': _system()['status'],
            'target': target_id(), 'rom': rom.metadata(), 'scan_level': level, 'audio_cpu': 'Z80', 'final_checks': checks, 's32x_checks': checks,
            'game_states': {'supported': False, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': False},
            'physical_latency_measured': False, 'latency_ms': None, 'hardware_accuracy_validated': False, 'full_game_validated': False}


def menu_route(frames: int) -> str:
    """Start every two seconds with a button in between, for 25 seconds (a 32X game shows its logos first), then a direction and a button: the lines of an input script."""
    up, down, left, right, b, c, a, start = (MD_BITS[name] for name in ('up', 'down', 'left', 'right', 'b', 'c', 'a', 'start'))
    rows = [(at + later, pad) for at in range(300, 1800, 120) for later, pad in ((0, start), (4, 0), (60, a), (64, 0))]
    moves = (right | b, b, left | b, up | b, right | c, b, right | a, down | b)
    rows += [(at + later, pad) for number, at in enumerate(range(1830, frames - 75, 90)) for later, pad in ((0, moves[number % len(moves)]), (75, b))]
    return ''.join(f'{at} {pad} 0\n' for at, pad in rows if at < frames)


def plan_of(rom, level: str, frames: int, folder: Path) -> list[tuple[str, int, Path | None]]:
    """(name, frames, script): no input, a way through the menus, short pseudo-random play of this exact dump (not at the quick level), and longer play of that kind from the extended level on.
    The two short ones do not find the same code: on nine cartridges each was far ahead of the other on some. The Mega Drive's own short play presses Start too early, while a 32X game still
    shows its logos: on three of the nine its pictures were those of the route without input."""
    budget, options = console16_budget(level, frames), {'six_buttons': b'6' in rom.data[0x190:0x1a0], 'chain': False}
    menus = folder / 'play-inputs.txt'
    menus.write_text(menu_route(frames), encoding='ascii', newline='\n')
    routes = [] if level == 'quick' else [replace(route, name='random') for route in long_routes('md', rom.sha256 + ':short', count=1, frames=frames, **options)]
    if budget['advanced'] and budget['route_count']:
        routes += long_routes('md', rom.sha256, count=budget['route_count'], frames=budget['route_frames'], **options)
    return [('demo', budget['demo_frames'], None), ('play', frames, menus), *((route.name, route.frames, write_route(route, folder)) for route in routes)]


def state_check(game: Path, folder: Path, expected: dict, frames: int) -> dict:
    """A quick state of the delivered game at half of the route without input, then the rest in a fresh process: the reference's frames."""
    half, file = frames // 2, folder / 'game.rrstate'
    folder.mkdir(parents=True, exist_ok=True)
    for tries in range(60):
        try:
            probe(game, folder, 'save', half, more=('--save-state', file))
            break
        except NotReady:
            if tries == 59:
                raise
            half += 1
    run = probe(game, folder, 'load', frames - half, more=('--load-state', file, '--frame-offset', half))
    same = rows_of(run['trace']) == rows_of(expected['trace'])[half:]
    size = file.stat().st_size
    file.unlink()
    if not same:
        raise ConversionError('Sega 32X: the game loaded from a quick state differs from the reference; existing export preserved.')
    return {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'slots': 1, 'fresh_process_verified': True, 'saved_at_frame': half, 'frames_not_ready_before_it': tries, 'compared_frames': frames - half, 'bytes': size}


def rollback_check(game: Path, folder: Path, expected: dict, frames: int) -> dict:
    """Every half second eight frames are played, taken back and played again (the snapshot of a multiplayer match): the same digests, pictures, sound and snapshot each time,
    and the route is the reference's, sound included."""
    run = probe(game, folder, 'rollback', frames, more=('--rollback-check',))
    if rows_of(run['trace']) != rows_of(expected['trace'])[:frames]:
        raise ConversionError('Sega 32X: a run that was taken back differs from the reference; existing export preserved.')
    return {'checked': True, 'frames': frames, 'taken_back': (frames - 8) // 30 + 1, 'replayed_frames_each': 8}


def convert(path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None, scan_level=None, frames=None, standard_override=None,
            dependencies=None, emit=print, **unused) -> Path:
    """The executable of one cartridge. `dependencies`: (engine, its compiler, the SDL installation), when not the converter's own."""
    from .engine_checkouts import dependencies16
    from .console16 import stop_after_failure
    from .core import executable_name
    from .delivery_evidence import deliver_packed, replay_packed, replay_routes
    from .library import entry_lock
    from .paths import ROOT, games_directory
    from .s32x import read_32x_rom, save_memory
    from .toolchain import describe as toolchain_description
    started = time.perf_counter()
    rom = read_32x_rom(Path(path))
    level = resolve_scan_level(scan_level)
    title = title or rom.title
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid Sega 32X game title.')
    standard = standard_override or ('pal' if rom.standard == 'pal' else 'ntsc')
    frames = max(600, min(int(frames or 3600), 20000))
    output = Path(output or games_directory(system_id='s32x') / 'datas/reports' / rom.sha256).resolve()
    output.mkdir(parents=True, exist_ok=True)
    work = ROOT / '.build' / 's32x' / rom.sha256[:12]
    timings, history, learned, references, side_by_side = {}, [], Learned(), {}, 1
    with entry_lock(work, timeout=1800):
        checks, project = work / 'checks', work / 'project'
        shutil.rmtree(checks, ignore_errors=True)
        checks.mkdir(parents=True)
        project.mkdir(exist_ok=True)
        plan = plan_of(rom, level, frames, checks)
        engine, compiler, sdl = dependencies or dependencies16('md', emit)[:3]
        emit(f'Sega 32X: {standard.upper()}, scan level {level}, routes ' + ', '.join(f'{name} ({count} frames)' for name, count, _ in plan) + '.')
        presentation = {'cover': cover, 'use_cover': use_cover, 'online_cover': online_cover, 'boxart_dir': boxart_dir}

        def workers(count: int) -> int:
            """How many runs go side by side, asked again at each phase: each is a process of its own, without a battery file, and writes its own files."""
            nonlocal side_by_side
            found = core_budget.workers(count, per_worker_mb=PROBE_MB)
            side_by_side = max(side_by_side, found)
            return found

        def built(what: str, optimize: bool = False) -> tuple[Path, dict]:
            phase = time.perf_counter()
            analysis = s32x_build.stage(project, rom, engine, compiler, standard=standard, title=title, presentation=presentation, emit=emit, **learned.arguments())
            game = s32x_build.build(project, sdl, optimize=optimize, emit=emit)
            timings[what] = round(time.perf_counter() - phase, 3)
            return game, analysis
        game, _ = built('reference_build')
        emit('Sega 32X: reference runs (every instruction of the four processors interpreted).')
        phase = time.perf_counter()

        def observed(name: str) -> Path:
            return checks / 'reference' / f'{name}.observed'
        with stages.phase('reference_runs'):
            runs = replay_routes(plan, stop_after_failure(
                lambda row: probe(game, checks / 'reference', row[0], row[1], reference=True, observe=observed(row[0]), script=row[2])), workers=workers(len(plan)))
        for (name, _, _), run in zip(plan, runs):                    # what was seen is put together in the order of the routes, whichever ended first
            references[name] = run
            if run['s32x']['observed_lost']:
                raise ConversionError(f'Sega 32X {name}: more SH-2 code was seen than the table of observations holds.')
            learned.add(run, observed(name))
        timings['reference_runs'] = round(time.perf_counter() - phase, 3)
        for number in range(1, PASSES + 1):
            known = learned.size()
            game, analysis = built(f'native_build_{number}', optimize=number > 1)        # the first one teaches the Z80's code; the file a player gets comes from a later one
            phase = time.perf_counter()
            with stages.phase('native_runs'):
                runs = replay_routes(plan, stop_after_failure(lambda row: probe(game, checks / 'native', row[0], row[1], script=row[2])), workers=workers(len(plan)))
            for (name, _, _), run in zip(plan, runs):
                wrong = differences(run, references[name])
                if wrong:
                    raise ConversionError(f'Sega 32X {name}: the native code and the interpreters differ ({", ".join(wrong[:6])}); existing export preserved. See {checks}.')
                learned.add(run)
            timings[f'native_runs_{number}'] = round(time.perf_counter() - phase, 3)
            history.append({'pass': number, 'checks': [check_row(run, True) for run in runs]})
            emit(f'Sega 32X pass {number}: the routes match the reference; interpreted 68000 {sum(run["interpreted_opcodes"] for run in runs)}, '
                 + ', '.join(f'{cpu} SH-2 {sum(run["s32x"][cpu]["interpreted"] for run in runs)}' for cpu in ('master', 'slave'))
                 + f', Z80 {sum(run["audio_interpreted_opcodes"] for run in runs)}.')
            if learned.size() == known and number > 1:
                break
        phase = time.perf_counter()
        packed = project / ('packed-game' + game.suffix)
        delivered = deliver_packed(game, packed, 'Sega 32X', emit)
        with stages.phase('packed_replays'):
            final = dict(zip((row[0] for row in plan), replay_packed(
                delivered, plan, lambda row: probe(packed, checks / 'packed', row[0], row[1], script=row[2]),
                same=lambda row, run: not differences(run, references[row[0]]),
                mismatch=lambda row: ConversionError(f'Sega 32X {row[0]}: the delivered game differs from the reference; existing export preserved.'), workers=workers(len(plan)))))
        emit('Sega 32X: a quick state written by the delivered game, then loaded by a fresh one.')
        with stages.phase('state_checks'):
            quick_state, rollback = replay_routes(((state_check, plan[0][1]), (rollback_check, min(900, plan[0][1]))),
                                                  lambda row: row[0](packed, checks / 'state', references['demo'], row[1]), workers=workers(2))
        timings['delivered_runs'] = round(time.perf_counter() - phase, 3)
    for name, run in final.items():
        if not run['s32x']['adapter'] or run['last_picture_change_frame'] < 2:
            raise ConversionError(f'Sega 32X {name}: the adapter was never on, or the picture never moved; existing export preserved.')
        if run['s32x']['master']['exceptions'] + run['s32x']['slave']['exceptions']:
            emit(f'Warning: on the route {name} a SH-2 took an exception (an address error or an illegal instruction): the game may have stopped. To be looked at.')
    rows = [{**check_row(final[name], True), 'liveness': liveness(final[name]['trace'])} for name, _, _ in plan]
    warnings, said = stopped_routes(rows)
    for words in said:
        emit(f'Warning: {words}. To be looked at.')
    covered = all(not row[key] for row in rows for key in ('interpreted_opcodes', 'sub_interpreted_opcodes', 'sub2_interpreted_opcodes', 'audio_interpreted_opcodes'))
    from .engine_checkouts import REPOSITORIES
    from .console16 import md_controls, md_multitap
    from .sh2_core import REVISION as SH2_REVISION
    memory = save_memory(rom)
    report = {**base_report(rom, level, rows), 'converted': True, 'native_coverage': covered, 'route_warnings': warnings, 'passes': history, 'game_states': quick_state, 'rollback_snapshot': rollback,
              'compiler': {'engine': REPOSITORIES['md'][0], 'engine_revision': REPOSITORIES['md'][1], 'license': 'PolyForm Noncommercial 1.0.0', 'sh2_core_revision': SH2_REVISION,
                           'native_cpu': 'guarded code of the four processors, made from observed runs', **{key: analysis[key] for key in ('translated_instructions', 'guarded_ram_variants')},
                           **{key: value for key, value in analysis.items() if key.startswith('sh2_')},
                           **{key: value for key, value in json.loads((project / 'hardware-optimization.json').read_text(encoding='utf-8')).items() if key in ('profile_guided', 'compiler_profile', 'profile_source')}},
              'firmware': {'boot': 'a replacement written for Retro-Recomp, driven by the cartridge\'s module header; no Sega file is used'},
              'native_validation': {'passed': True, **delivered.validation_fields(), 'reference_before_learning': True, 'cpu_agreement': True,
                                    'reference_kind': 'the same machine with every instruction interpreted', 'cpu_fidelity_validated': False, 'independent_cpu_oracle': False,
                                    'hardware_fidelity_validated': False, 'full_game_validated': False},
              'video_model': {'standard': standard, 'lines': 313 if standard == 'pal' else 262, 'visible_pixels': [final['play']['visible_width'], final['play']['visible_height']]},
              'audio_model': {'kind': 'YM2612 (ymfm) and PSG as in the Mega Drive games, PWM at the share ares gives it; levels not compared with a console'},
              'counter_unit': 'retired instructions', 'runtime_learning': False, 'cartridge_memory': memory, 'ordinary_saves': md_ordinary_saves(memory),
              'artwork': analysis['artwork'], 'windows_metadata': analysis['windows_metadata'], 'executable': executable_name(title), 'build_executable': str(game),
              'toolchain': toolchain_description(), 'build_directory': str(project), **delivered.report_fields(),
              'validation_workers': side_by_side, 'conversion_phases_seconds': timings, 'conversion_wall_seconds': round(time.perf_counter() - started, 3),
              'input_players': md_multitap(rom)['players'], 'multitap': md_multitap(rom)['multitap'],
              'qualification_scope': {'controls': md_controls(rom), 'routes': 'no input, a way through the menus, pseudo-random pads of this exact dump, longer from the extended level on: not a full playthrough',
                                      'universal_zero_fallback_claim': False}}
    write_report(output / 'conversion-report.json', report)
    emit(f'Sega 32X: {title} ready; ' + ('no interpreted instruction on the routes played.' if covered else 'the interpreter was used on the routes played (counted per processor).'))
    return game
