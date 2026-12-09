"""The conversion loop of every machine on the shared arcade player (docs/ARCADE_PLAYER.md).

The gates are the CPS-1's (`cps1_conversion`), for any number of processors. Every route runs twice in the same build: once with every processor that has native steps
interpreted (the fresh reference) and once native. Their traces of registers, RAM, pictures and sound must be identical, before and after the compression. A quick
state must continue the saved timeline in a fresh process, and the multiplayer snapshots must replay it. What is still interpreted is counted by processor and offered
to the next pass. Two processors are never added together.
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

from . import __version__, core_budget, timings as stages
from .arcade_game import build_game, controls, write_game
from .arcade_machine import ArcadeMachine
from .conversion_common import check_exit, resolve_scan_level, spawn
from .conversion_gates import continuation_difference, require, require_same_file, route_warnings
from .core import ConversionError, executable_name
from .delivery_evidence import FrameRow, deliver_packed, liveness_summary, replay_packed, report_fields, require_moving_picture, same_trace, silent_hash
from .library import atomic_json, entry_lock, file_sha256, library_root
from .paths import ROOT, games_directory
from .report_schema import write_report
from .systems import get_profile
from .toolchain import describe as toolchain_description

STATE_SETTLE = 600          # frames continued after a quick state is loaded
LIVENESS_FIELDS = {name: name for name in ('frames', 'distinct_pictures', 'picture_changes', 'last_picture_change_frame', 'audible_frames', 'last_audible_frame')}


def liveness(trace: Path) -> dict:
    """Picture and sound activity of a route, from its trace (frame, cpu, ram, image, sound, values). It says nothing about what is shown."""
    def rows():
        for line in trace.read_text(encoding='ascii').splitlines()[1:]:
            frame, _, _, image, sound, values = line.split(',')
            yield FrameRow(int(frame), image, sound=sound, audible=sound != silent_hash(int(values)))
    return report_fields(liveness_summary(rows()), LIVENESS_FIELDS)


def unanswered(traces: dict[str, Path]) -> list[str]:
    """Words about the routes that leave the game as « attract » does: every column equal, registers and RAM included, when nothing they pressed reached it; or the pictures
    alone, since many programs copy their input ports to RAM even when they ignore the player. Nothing without an attract route (see `routes_scope`)."""
    rows = {name: [line.split(',') for line in Path(trace).read_text(encoding='ascii').splitlines()] for name, trace in traces.items()}
    idle, found = rows.pop('attract', None), []
    for name, route in rows.items() if idle else ():
        image, frames = idle[0].index('image'), min(len(idle), len(route)) - 1
        pairs = list(zip(idle[1:], route[1:]))
        if all(one == other for one, other in pairs):
            found.append(f'{name}: the {frames} frames compared are those of attract: the game did not answer the controls')
        elif all(one[image] == other[image] for one, other in pairs):
            found.append(f"{name}: the picture never left attract's in the {frames} frames compared: the game may not have answered the controls")
    return found


def players_driven(scripts) -> str:
    """The players whose pads a script names: « frame p1 p2 [p3...] [analogue and gun positions] »."""
    count = max(sum('=' not in word for word in row.split()[1:]) for script in scripts for row in script.splitlines() if row.strip() and not row.startswith('#'))
    return 'player 1' if count < 2 else 'players 1 and 2' if count == 2 else f'players 1 to {count}'


def routes_scope(routes: list[str]) -> str:
    """The report's words on the routes. A level without an attract route has nothing to compare a play with, and says it."""
    return f"{', '.join(routes)}; " + ('each play is compared with attract (route_warnings)' if 'attract' in routes else
                                       'no attract route at this level, so whether the game answered the controls was not compared')


def pad_routes(machine: ArcadeMachine, game: dict, identity: str, level: str, frames: int) -> list[tuple[str, int, str]]:
    """(name, frames, script) of a machine played with pads: attract, a credited play route, the long routes. The vocabulary is the CPS boards'."""
    from .random_routes import cps1_script, long_route, long_routes
    from .scan_levels import cps1_budget
    budget, six = cps1_budget(level), any(action in (3, 4, 5) for _, _, action, _ in controls(machine, game))
    play = replace(long_route('cps1', identity, 1000, frames=max(frames, 1800), six_buttons=six), name='play')
    rows = [('attract', frames, '0 000 000\n')] if budget['attract'] else []
    rows.append(('play', play.frames, cps1_script(play)))
    return rows + [(route.name, route.frames, cps1_script(route))
                   for route in long_routes('cps1', identity, count=budget['route_count'], frames=budget['route_frames'], six_buttons=six)]


def run_game(executable: Path, folder: Path, name: str, frames: int, script: Path, *extra: str, label: str, ends_at: int | None = None) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    report, trace = folder / f'{name}.json', folder / f'{name}.csv'
    done = spawn([str(executable), '--headless', '--frames', str(frames), '--script', str(script), '--trace', str(trace), '--report', str(report), *extra],
                 cwd=folder, timeout=max(300, frames // 10), capture_output=True, text=True)

    def failure(result):
        detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ['no output']
        return ConversionError(f'{label} {name} run failed ({result.returncode}): {detail[0]}')
    check_exit(done, failure)
    result = json.loads(report.read_text(encoding='utf-8'))
    if result['frames'] != (frames if ends_at is None else ends_at) or result['save_failed']:
        raise ConversionError(f'{label} {name} run ended early or could not save its state.')
    if result.get('unknown_states') or result.get('unknown_words'):       # 0 on a plain board, or the board does not say them
        raise ConversionError(f'{label} {name}: the encrypted processor ran code that the decrypted images do not hold; the set cannot be converted as it is.')
    result['trace'] = trace
    return result


def require_native_steps(machine, game: dict, names: list, results: dict, reference: dict, label: str) -> None:
    """Every native processor that the reference saw at work ran native steps, after the last pass: one whose code is all in RAM (the System 24's disks) has none in the first."""
    for name in names:
        for row, other, cpu in zip(processors(machine, game, results[name]), processors(machine, game, reference[name]), machine.cpus(game)):
            if cpu.native and not row['native'] and other['interpreted']:
                raise ConversionError(f'{label} {name}: the {cpu.name} ({cpu.role}) ran no native step.')


def check_states(executable: Path, folder: Path, frames: int, script: Path, expected: Path, label: str) -> dict:
    """F8 at a frame, F9 in a fresh process: the continued timeline must match; a truncated state is refused."""
    at, state = max(60, frames - STATE_SETTLE - 60), folder / 'quick.rrstate'
    run_game(executable, folder, 'save', at + 1, script, '--save-state', str(state), '--save-at', str(at), label=label)
    run_game(executable, folder, 'load', STATE_SETTLE, script, '--load-state', str(state), label=label, ends_at=at + STATE_SETTLE)
    rows, resumed = (path.read_text(encoding='ascii').splitlines()[1:] for path in (expected, folder / 'load.csv'))
    require(continuation_difference(rows, resumed, at, STATE_SETTLE) is None,
            lambda: ConversionError(f'{label} F9 continuation differs from its saved timeline; existing export preserved.'))
    invalid = folder / 'invalid.rrstate'
    invalid.write_bytes(state.read_bytes()[:-17])
    rejected = spawn([str(executable), '--headless', '--frames', '1', '--load-state', str(invalid)], cwd=folder, timeout=120, capture_output=True)
    require(rejected.returncode == 4, lambda: ConversionError(f'{label} accepted a truncated quick state.'))
    return {'route': 'play', 'saved_at': at, 'continued_frames': STATE_SETTLE, 'fresh_process_match': True, 'truncated_state_rejected': True,
            'state_bytes': state.stat().st_size}


def check_snapshots(executable: Path, folder: Path, label: str) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    done = spawn([str(executable), '--snapshot-check'], cwd=folder, timeout=900, capture_output=True, text=True)
    check_exit(done, lambda result: ConversionError(f'{label}: the multiplayer snapshot check failed: {(result.stderr or result.stdout).strip()[:300]}'))
    result = json.loads(done.stdout.strip().splitlines()[-1])
    return {key: result[key] for key in ('passed', 'failed', 'snapshot_bytes', 'frames')}


def processors(machine: ArcadeMachine, game: dict, result: dict) -> list[dict]:
    """The run's counters against the machine's declaration: a processor that is missing, added or renamed is an error, never a smaller table."""
    declared = [(cpu.role, cpu.name) for cpu in machine.cpus(game)]
    if [(row['role'], row['name']) for row in result['processors']] != declared:
        raise ConversionError(f'{machine.label}: the game counts other processors than the profile declares.')
    return result['processors']


def check_row(machine: ArcadeMachine, game: dict, name: str, frames: int, text: str, result: dict) -> dict:
    """One route of the report. The main processor and the first sound one have the common fields; every processor is in `processors`."""
    rows = processors(machine, game, result)
    main = next(row for row in rows if row['role'] == 'main')
    sound = next((row for row in rows if row['role'] == 'sound'), None)
    return {'name': name, 'frames': frames, 'native_entries': main['native'], 'interpreted_opcodes': main['interpreted'],
            **({'audio_native_opcodes': sound['native'], 'audio_interpreted_opcodes': sound['interpreted']} if sound else {}),
            'interpreter_percent': round(100 * main['interpreted'] / max(1, main['native'] + main['interpreted']), 6),
            'processors': [{key: row[key] for key in row if key != 'pc'} for row in rows], 'reference_match': True, 'cpu_hash': result['cpu_hash'],
            'ram_hash': result['ram_hash'], 'image_hash': result['image_hash'], 'pcm_hash': result['pcm_hash'], 'nonzero_samples': result['nonzero_samples'],
            'liveness': liveness(Path(result['trace'])), 'trace_sha256': file_sha256(result['trace']), 'script_sha256': hashlib.sha256(text.encode('ascii')).hexdigest()}


def learned(machine: ArcadeMachine, memory: Path) -> dict:
    """The private observations of this player's earlier conversions of this exact set. They never leave the library."""
    known: dict = {}
    try:
        machine.merge(known, json.loads((memory / 'observations.json').read_text(encoding='utf-8')))
    except (OSError, ValueError, KeyError, TypeError):
        return {}
    return known


def convert(machine: ArcadeMachine, path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None, passes=3, frames=3600,
            scan_level=None, standard_override=None, profile=None, emit=print, **unused) -> Path:
    started, label = time.perf_counter(), machine.label
    level = resolve_scan_level(scan_level)
    if standard_override not in (None, 'arcade', 'auto'):
        raise ConversionError(f'{label} timing follows its board; PAL and NTSC overrides do not apply.')
    if profile is not None:
        raise ConversionError(f'{label} identifies romsets by CRC; TOML cartridge profiles do not apply.')
    found = machine.read_set(Path(path))
    game = machine.game(found)
    if (reason := machine.refusal(game)):
        raise ConversionError(f'{label} set {found.set_name}: {reason}')
    title = title or found.title
    if any(ord(letter) < 32 for letter in title) or len(title) > 160:
        raise ConversionError(f'Invalid {label} game title.')
    output = Path(output or games_directory(system_id=machine.system) / 'datas/reports' / found.sha256).resolve()
    output.mkdir(parents=True, exist_ok=True)
    memory = library_root(machine.system) / found.sha256
    observations = learned(machine, memory)
    from .feedback import ingest
    feedback = ingest(machine.system, found.sha256, output, emit=emit)
    # What the player's own game saw is given to the build only: it has no provenance, so the library keeps `observations` without it.
    offered, hints = deepcopy(observations), machine.hints(found.sha256) if machine.hints else {}
    hinted = bool(hints) and machine.merge(offered, hints)
    frames = max(600, min(int(frames or 3600), 10000))
    plan = (machine.routes(game, found.sha256, level, frames) if machine.routes else pad_routes(machine, game, found.sha256, level, frames))
    workers, timings = 1, {}
    work = ROOT / '.build' / machine.system / f'{found.set_name}-{found.sha256[:12]}'
    with entry_lock(work, timeout=1800):
        project, checks = work / 'native', work / 'checks'
        shutil.rmtree(checks, ignore_errors=True)
        scripts = {}
        for name, count, text in plan:
            scripts[name] = checks / 'inputs' / f'{name}.inputs'
            scripts[name].parent.mkdir(parents=True, exist_ok=True)
            scripts[name].write_text(text, encoding='ascii', newline='\n')
        emit(f'{label} {found.set_name}: scan level {level}, routes ' + ', '.join(f'{name} ({count} frames)' for name, count, _ in plan) + '.')
        presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover, 'online_cover': online_cover,
                        'boxart_dir': boxart_dir, 'emit': emit}
        reference, results, prepared, left = {}, {}, None, 0
        attempts = max(1, min(int(passes or 1), 10))
        for attempt in range(attempts):
            stages.begin_pass(attempt + 1)
            phase = time.perf_counter()
            emit(f'{label}: translating the processors (pass {attempt + 1}).')
            with stages.phase('code_generation'):
                try:
                    prepared = write_game(project, machine, found, game, title=title, observations=offered, presentation=presentation)
                except ValueError as error:             # a bound the rows exceed: the hints alone never stop a conversion
                    if not hinted:
                        raise
                    emit(f"{label}: the hints of the player's own game are left out ({error}).")
                    offered, hinted = deepcopy(observations), False
                    prepared = write_game(project, machine, found, game, title=title, observations=offered, presentation=presentation)
            with stages.phase('compile'):
                executable = build_game(project)
            timings[f'translate_and_build_{attempt + 1}'] = round(time.perf_counter() - phase, 3)
            phase = time.perf_counter()
            candidate = checks / f'pass-{attempt + 1}' / executable.name
            candidate.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(executable, candidate)
            jobs = [('native', name, count) for name, count, _ in plan]
            if not reference:
                emit(f'{label}: fresh reference runs (every instruction interpreted).')
                jobs = [('reference', name, count) for name, count, _ in plan] + jobs
            side_by_side = core_budget.workers(len(jobs), per_worker_mb=machine.probe_memory_mb)
            workers = max(workers, side_by_side)

            def replay(job):
                kind, name, count = job
                return run_game(candidate, checks / kind / f'pass-{attempt + 1}', name, count, scripts[name], *(['--reference'] if kind == 'reference' else []), label=label)
            with stages.phase('native_runs' if reference else 'reference_and_native_runs'), ThreadPoolExecutor(max_workers=side_by_side) as pool:
                for (kind, name, _), result in zip(jobs, pool.map(replay, jobs)):
                    (reference if kind == 'reference' else results)[name] = result
            for name, _, _ in plan:
                if any(row['native'] for row in processors(machine, game, reference[name])):
                    raise ConversionError(f'{label} {name}: the reference run used native steps.')
                require_same_file(results[name]['trace'], reference[name]['trace'], lambda: ConversionError(
                    f'{label} {name}: native and reference traces (processors, RAM, pictures, sound) differ; existing export preserved.'))
                if not results[name]['nonuniform_frames']:
                    raise ConversionError(f'{label} {name}: no picture was produced.')
                require_moving_picture(liveness(Path(results[name]['trace'])), lambda: ConversionError(
                    f'{label} {name}: the picture never changed during the route; the game is stuck.'))
            timings[f'routes_{attempt + 1}'] = round(time.perf_counter() - phase, 3)
            left = {(row['role'], row['name']): sum(processors(machine, game, results[name])[index].get('interpreted', 0) for name, _, _ in plan)
                    for index, row in enumerate(results[plan[0][0]]['processors']) if row['role'] != 'device'}
            remaining = ', '.join(f'{name} ({role}): {count}' for (role, name), count in left.items() if count)
            if not remaining:
                break
            for name, _, _ in plan:
                machine.merge(observations, results[name]['observed'])
            progress = [machine.merge(offered, results[name]['observed']) for name, _, _ in plan]
            if not any(progress) or attempt + 1 == attempts:
                emit(f'{label}: interpreted instructions remain, counted and reported: {remaining}.')
                break
            emit(f'{label}: interpreted instructions observed ({remaining}); extending the native code.')
        stages.end_passes()
        require_native_steps(machine, game, [name for name, _, _ in plan], results, reference, label)
        if not any(results[name]['nonzero_samples'] for name, _, _ in plan):
            raise ConversionError(f'{label} validation produced no sound on any route.')
        phase = time.perf_counter()
        packed = project / ('packed-game.exe' if os.name == 'nt' else 'packed-game')
        delivered = deliver_packed(executable, packed, label, emit)
        side_by_side = core_budget.workers(len(plan), per_worker_mb=machine.probe_memory_mb)
        workers = max(workers, side_by_side)
        with stages.phase('packed_replays'):
            final = {row[0]: result for row, result in zip(plan, replay_packed(
                delivered, plan, lambda row: run_game(packed, checks / 'packed', row[0], row[1], scripts[row[0]], label=label),
                same=lambda row, result: same_trace(result['trace'], reference[row[0]]['trace']),
                mismatch=lambda row: ConversionError(f'{label} {row[0]}: the compressed executable differs from the reference.'), workers=side_by_side))}
        timings['packed_replays'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        emit(f'{label}: checking F8/F9 in a fresh process, a damaged state and the multiplayer snapshots.')
        play = next(row for row in plan if row[0] == 'play')
        with stages.phase('state_checks'):
            states = check_states(packed, checks / 'states', play[1], scripts['play'], final['play']['trace'], label)
            snapshots = check_snapshots(packed, checks / 'states', label)
        timings['state_checks'] = round(time.perf_counter() - phase, 3)
        memory.mkdir(parents=True, exist_ok=True)
        atomic_json(memory / 'observations.json', observations)
        atomic_json(memory / 'compilation.json', {'schema': 1, 'system': machine.system, 'title': title, 'set': found.set_name, 'source_identity': found.sha256,
                                                  'fresh_reference_passed': True, 'version': __version__})
    rows = [check_row(machine, game, name, count, text, final[name]) for name, count, text in plan]
    covered = all(not row['interpreted'] for check in rows for row in check['processors'] if row['role'] != 'device')
    warnings = route_warnings([{**row, 'scenario': row['name']} for row in rows]) + unanswered({name: Path(final[name]['trace']) for name, _, _ in plan})
    for words in warnings:
        emit(f'{label}: {words}.')
    described = get_profile(machine.system)
    sound = next((cpu.name for cpu in machine.cpus(game) if cpu.role == 'sound'), None)
    report = {
        'tool': 'Retro-Recomp', 'version': __version__, 'status': 'completed' if covered and not described.experimental else 'experimental',
        'created_utc': datetime.now(timezone.utc).isoformat(), 'system': {'id': machine.system, 'name': described.name, 'board': found.board}, 'rom': found.metadata(),
        'compiler': {'board': machine.board_text, **machine.revisions()}, 'native_analysis': prepared['analysis'], 'final_checks': rows, 'route_warnings': warnings,
        'processors': [{'role': cpu.role, 'name': cpu.name, 'native_steps': cpu.native} for cpu in machine.cpus(game)],
        'native_validation': {'passed': True, **delivered.validation_fields(), 'reference_before_learning': True,
                              'reference_kind': 'the same board model with every instruction interpreted', 'cpu_agreement': True, 'hardware_fidelity_validated': False,
                              'full_game_validated': False},
        'native_coverage': covered, 'video_model': machine.video_model(game), **({'audio_cpu': sound} if sound else {}), 'audio_model': machine.audio_model(game),
        'counter_unit': 'retired instructions', 'runtime_learning': True, 'runtime_feedback': {**feedback, 'used': hinted}, 'physical_latency_measured': False, 'latency_ms': None,
        'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'compatibility': 'exact romset, board model and player', 'validation': states},
        **({'peripheral': {'device': 'cabinet_gun', 'guns': guns}} if (guns := int(machine.controls(game).get('guns', 0))) else {}),
        'multiplayer_snapshots': snapshots, 'artwork': prepared['artwork'], 'windows_metadata': prepared['windows_metadata'], 'executable': executable_name(title),
        'build_executable': str(executable), 'toolchain': toolchain_description(), 'build_directory': str(project), **delivered.report_fields(), 'scan_level': level,
        'validation_workers': workers, 'conversion_phases_seconds': timings, 'conversion_wall_seconds': round(time.perf_counter() - started, 3),
        **({'knowledge': machine.knowledge(found, game, reference)} if machine.knowledge else {}),
        'qualification_scope': {'controls': f'players 1 to {max(player for _, player, _, _ in controls(machine, game)) + 1}; the scripted routes drive {players_driven(text for _, _, text in plan)}',
                                'routes': routes_scope([name for name, _, _ in plan]),
                                'dip_switches': 'catalogue defaults during validation', 'universal_zero_fallback_claim': False}}
    write_report(output / 'conversion-report.json', report)
    emit(f'{label}: {title} ready ({"no interpreter on the routes played" if covered else "interpreter fallback reported"}).')
    return executable
