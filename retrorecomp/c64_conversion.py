"""Commodore 64 conversion: a game's disk images become a standalone game (MIT; the executable it builds is linked with VirtualC64's
core and reSID, and is distributed under the GPL: licenses/virtualc64.md).

Every conversion starts from a fresh reference run: the game (its disks and the player's own ROMs) runs on the staged core in the
reference player, every instruction of the 6510 and of the drive's 6502 counted. The game executable (the disks, the ROMs, the machine
and the host kit) is then replayed headless, copied alone, and its trace (picture, sound, RAM, the drive's RAM and the CPU registers of
every frame) must equal the reference's; so must the compressed copy that is delivered, and a quick state saved by it must go on in a
fresh process as the run that saved it did. The exported game starts where its first program does: the state that the reference run of the
load reaches at that frame is embedded, and a run of the delivered copy from it must equal the reference's frames after it.

The reference is Peddle, the core's interpreter, on both CPUs, every instruction counted. The exported game runs the 6510 on generated code
(retrorecomp/c64_cpu_forms.py) and its frames must equal the reference's: that is the gate. What the report counts as native is smaller than what the
generated code runs (retrorecomp/c64_shapes.py): the addresses and opcodes the main route taught, and what a walk through the code it left in memory reached,
counted apart from the instructions of a program the table did not see. So with the drive's own 6502 (retrorecomp/c64_drive_forms.py), counted apart: the
code a game sends it, its DOS ROM on a line of its own. The counters of both must add up to what the reference ran. Nothing is claimed beyond the bounded routes: the hardware fidelity is VirtualC64's, unmeasured here, and the routes are scripts, not play.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
import time

from . import __version__, c64_firmware, c64_routes, c64_shapes, timings
from .c64_build import ROM_OPTIONS, SYSTEM, extract_game, game_arguments, machine_core, payload, player_build, reference_build, sdk_stamp, shell_dependencies
from .conversion_common import resolve_scan_level, spawn
from .conversion_gates import require_same_file
from .core import ConversionError, executable_name
from .delivery_evidence import FrameRow, deliver_packed, liveness_summary, replay_packed, replay_routes, report_fields, require_moving_picture, same_trace
from .library import atomic_json, entry_lock, file_sha256, library_root
from .paths import ROOT, boxart_cache_directory
from .platforms import target_id
from .report_schema import write_report
from .systems import get_profile
from .toolchain import describe as toolchain_description, suffix as toolchain_suffix

STANDARDS = ('pal', 'ntsc')
# The first program starts after its load, at the real drive's speed: how long a conversion waits for it, and how long a route plays after it, at the least:
# the intro, the trainer and the title take 3,500 frames to answer (c64_routes), and many games load again after them. The load run ends where the program
# starts, so a long wait costs only the disks that need it; below the five minutes after which the session gives the machine back (c64_session.cpp, START_GIVES_UP).
LOAD_FRAMES = 14900
PLAY_FRAMES = 6000
MAX_ROUTE_FRAMES = 30000
STARTED_FRAMES = 1500                # how long the copy started after the load is compared with the reference
ROUTE_PEAK_MB = 160
PEDDLE = ('--peddle-cpu', '--peddle-drive')         # a reference run: both processors on the core's own interpreter
LIVENESS_FIELDS = {'frames': 'frames', 'distinct_pictures': 'distinct_pictures', 'distinct_audio_blocks': 'distinct_sound_blocks',
                   'distinct_ram_states': 'distinct_ram_states', 'distinct_program_counters': 'distinct_program_counters',
                   'picture_changes': 'picture_changes', 'last_picture_change_frame': 'last_picture_change_frame'}
# The chips of the machine, all run by the core (no native code). The video and the sound unit are the report's own kinds; the others are
# named in `machine.other_devices`.
HARDWARE_DEVICES = (
    {'id': 'vic_ii', 'kind': 'video_unit', 'mode': 'emulated',
     'details': {'by': 'VirtualC64 (Components/VICII)', 'what': 'the VIC-II 6569 (PAL) or 6567 (NTSC), cycle by cycle: the picture, the sprites '
                                                               'and their collisions, the cycles it takes from the CPU'}},
    {'id': 'sid_6581', 'kind': 'audio_unit', 'mode': 'emulated',
     'details': {'by': 'reSID, as VirtualC64 carries it', 'what': 'the SID 6581 with its filter'}})
OTHER_DEVICES = (
    {'id': 'cia_6526', 'mode': 'emulated', 'by': 'VirtualC64 (Components/CIA)', 'what': 'both CIAs: timers, interrupts, the keyboard and the joysticks'},
    {'id': 'drive_1541', 'mode': 'emulated', 'by': 'VirtualC64 (Peripherals/Drive)',
     'what': "the drive's VIAs and the disk as the head reads it (GCR bits); its own 6502 runs the player's drive ROM on generated code and is counted as a "
             'processor (cpus, sub)'})


def route_workers(count: int) -> int:
    from . import core_budget
    return core_budget.workers(count, per_worker_mb=ROUTE_PEAK_MB)


def firmware(options: dict) -> dict:
    try:
        return c64_firmware.firmware_set({option: options.get(option) for option in ROM_OPTIONS})
    except ValueError as error:
        raise ConversionError(str(error)) from None


# ---------------------------------------------------------------------------------------------------------- replays
def replay_failure(folder: Path, code: int) -> str:
    """The message of a run that gave no result: what the player wrote, its exit code, and the last frame of its trace."""
    message = (folder / 'stderr.log').read_text(encoding='utf-8', errors='replace').strip()[-2000:]
    reached = 0
    if (folder / 'trace.tsv').is_file():
        with (folder / 'trace.tsv').open('rb') as trace:
            reached = max(0, sum(1 for _ in trace) - 1)
    shown = f'{code} (0x{code & 0xFFFFFFFF:08X})' if code < 0 or code > 255 else str(code)
    return f'Commodore 64 replay failed (exit code {shown}, {reached} frames in its trace): {message or "the player gave no message"}'


def replay(binary: Path, folder: Path, frames: int, events: Path, *, game=(), extra=(), whole=True) -> dict:
    """One headless run; `game` is what the reference player is told, nothing for an exported game. `whole`: it must run all its frames."""
    folder.mkdir(parents=True, exist_ok=True)
    args = [str(binary), '--headless', '--frames', str(frames), '--report', str(folder / 'result.json'), '--trace', str(folder / 'trace.tsv'),
            '--input-events', str(events), '--capture', str(folder / 'frame.ppm'), *(str(value) for value in (*game, *extra))]
    (folder / 'result.json').unlink(missing_ok=True)
    with (folder / 'stdout.log').open('wb') as out, (folder / 'stderr.log').open('wb') as err:
        result = spawn(args, cwd=folder, timeout=max(900, frames // 4), stdout=out, stderr=err)
    if result.returncode not in (0, 2) or not (folder / 'result.json').is_file():
        raise ConversionError(replay_failure(folder, result.returncode))
    report = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    if report['stopped']:
        raise ConversionError(f'Commodore 64: the machine stopped at frame {report["frames"]}: {report["error"]}')
    if whole and report['frames'] != frames:
        raise ConversionError('Commodore 64 validation returned an incomplete run.')
    return report


def nothing_started(command: str, result: dict, trace: Path, start_file: str) -> str:
    """The refusal of a disk whose load ended nowhere: where the 6510, the drive and the picture were at the last frame."""
    frames, pc, line = result['frames'], result['pc'], result['basic_line']
    place = 'BASIC' if 0xA000 <= pc < 0xC000 else 'the KERNAL' if pc >= 0xE000 else "BASIC's page zero" if 0x73 <= pc <= 0x8A else 'its RAM'
    header, rows = _table(trace)
    pictures = [row[header.index('video')] for row in rows]
    changed = next((int(rows[n][0]) for n in range(len(rows) - 1, 0, -1) if pictures[n] != pictures[n - 1]), 0)
    return (f'Commodore 64: {command} started nothing in {frames} frames. At the end the processor was at ${pc:04X}, in {place}'
            + (f', in line {line} of a BASIC program' if line >= 0 else '')
            + f"; the drive's motor was {'on' if result['drive_turning'] else 'off'}, its head on track {result['drive_track']:g}; the picture last changed at frame "
            f'{changed}. The command a player types can be given in a file « {start_file} » beside the disk.')


def native_share(native: int, total: int) -> float | None:
    """A share for a reader, None when there was nothing to run: never shown as 100 while one instruction is outside it."""
    if not total:
        return None
    return 100.0 if native == total else min(round(100.0 * native / total, 2), 99.99)


def route_counts(result: dict, taught: bool) -> dict:
    """What one run of the exported game says of its 6510, by the table of shapes. The game's native share leaves out the KERNAL and BASIC, which run at fifty
    hertz whatever the game is. `main_interpreted_opcodes` is the fallback of the common report: what the interpreter ran and what the generated code ran without
    the table knowing it (`fast_interpreted_opcodes`, an address it never saw; `native_reused`, another program); each is beside it on its own."""
    native = result['native_observed'] + result['native_swept']
    others = result['native_reused'] + result['fast_interpreted'] + result['interpreted']
    total = native + others
    return {'native_entries': native, 'main_interpreted_opcodes': others, 'native_observed': result['native_observed'], 'native_swept': result['native_swept'],
            'native_reused': result['native_reused'],
            'rom_native': result['rom_native'], 'rom_interpreted': result['rom_interpreted'], 'interrupt_entries': result['native_entries'],
            'peddle_interrupt_entries': result['peddle_entries'],
            'peddle_flagged_instructions': result['peddle_flagged'], 'peddle_opcodes': result['peddle_opcodes'], 'fast_interpreted_opcodes': result['fast_interpreted'],
            'interpreted_opcodes': result['interpreted'], 'translated': native + result['native_reused'] + result['rom_native'], 'peddle_specialised': 0,
            **drive_counts(result), 'game_instructions': total, 'native_percent': native_share(native, total) or 0.0,
            'interpreter_percent': round(100.0 * others / total, 6) if total else 100.0, 'taught_the_table': taught}


def drive_counts(result: dict) -> dict:
    """The same of the disk drive's own 6502, by its own table, by the same rule: the figures are those of the code the game sends to the drive, and the drive's
    DOS ROM is apart (`drive_rom_native`, `drive_rom_unlisted`), in none of them. `sub_*` are the names the common report reads for a second processor. A game
    that sends no code to the drive has 0 and 0 there, and no share (`drive_native_percent` None)."""
    native = result['drive_observed'] + result['drive_swept']
    others = result['drive_reused'] + result['drive_ram_unlisted'] + result['drive_interpreted']
    return {'sub_native_entries': native, 'sub_interpreted_opcodes': others, 'drive_game_instructions': native + others,
            'drive_native_percent': native_share(native, native + others), 'drive_native_reused': result['drive_reused'],
            'drive_unlisted': result['drive_ram_unlisted'], 'drive_interpreted_opcodes': result['drive_interpreted'],
            'drive_rom_native': result['drive_rom_native'], 'drive_rom_unlisted': result['drive_rom_unlisted'], 'drive_interrupt_entries': result['drive_entries']}


# Every instruction and every interrupt entry of a run is in one of these, and in one only (`interpreted` holds the entries and the instructions left to Peddle).
MAIN_COUNTERS = ('native_observed', 'native_swept', 'native_reused', 'fast_interpreted', 'rom_native', 'rom_interpreted', 'native_entries', 'interpreted')
DRIVE_COUNTERS = ('drive_observed', 'drive_swept', 'drive_reused', 'drive_ram_unlisted', 'drive_rom_native', 'drive_rom_unlisted', 'drive_entries', 'drive_interpreted')


def require_whole_counts(route: str, result: dict, reference: dict) -> None:
    """The counters of a run add up to what the reference, all of it on the interpreter, ran on the same route, for both processors: nothing is counted twice,
    and nothing that ran is missing from the report."""
    for processor, counters, total in (('6510', MAIN_COUNTERS, 'interpreted'), ("drive's 6502", DRIVE_COUNTERS, 'drive_interpreted')):
        counted = sum(result[name] for name in counters)
        if counted != reference[total]:
            raise ConversionError(f'Commodore 64 {route}: the counters of the {processor} hold {counted} instructions, the reference ran {reference[total]}; '
                                  'existing export preserved.')
    for name in ('jams', 'drive_jams'):
        if result[name] != reference[name]:
            raise ConversionError(f'Commodore 64 {route}: {result[name]} JAM opcodes ({name}), the reference ran {reference[name]}; existing export preserved.')


def drive_text(row: dict) -> str:
    """What the report says of the drive's own processor on one route."""
    rom = f"its DOS ROM is counted apart ({row['drive_rom_native']} instructions on generated code)"
    if not row['drive_game_instructions']:
        return f"the drive's own 6502 runs on generated code too; this game sends it no code of its own on that route, so there is no native share to give, and {rom}"
    return (f"the drive's own 6502 runs on generated code too and is counted apart, by the same rule on its own table: {row['drive_native_percent']} % of the "
            f"{row['drive_game_instructions']} instructions of the code the game sends it on that route, {row['drive_interpreted_opcodes']} on Peddle; {rom}")


def trace_rows(path: Path):
    with path.open('r', encoding='ascii', newline='') as stream:
        next(stream)
        for line in stream:
            values = line.rstrip('\r\n').split('\t')
            yield FrameRow(int(values[0]), values[1], sound=values[2], ram=values[3], pc=values[5])


def _table(path: Path) -> tuple[list[str], list[list[str]]]:
    lines = [line.split('\t') for line in Path(path).read_text(encoding='ascii').splitlines()]
    return lines[0], lines[1:]


def trace_digests(path: Path) -> dict:
    """One digest per kind of evidence of a route's trace, over its frames in order."""
    header, body = _table(path)
    columns = {'cpu_hash': ('PC', 'A', 'X', 'Y', 'SP', 'P'), 'ram_hash': ('ram', 'drive'), 'image_hash': ('video',), 'pcm_hash': ('pcm',)}
    return {name: hashlib.sha256('\n'.join(' '.join(row[header.index(c)] for c in wanted) for row in body).encode('ascii')).hexdigest()
            for name, wanted in columns.items()}


def continuation(timeline: Path, resumed: Path) -> dict:
    """How a fresh process that loaded the state goes on: its rows against the same frames of the run that saved it, every column."""
    header, later = _table(resumed)
    earlier = {row[0]: row for row in _table(timeline)[1]}
    equal = sum(1 for row in later if earlier.get(row[0]) == row)
    differing = sorted({header[i] for row in later if row[0] in earlier for i in range(len(header)) if row[i] != earlier[row[0]][i]})
    return {'frames': len(later), 'equal_frames': equal, 'matches': bool(later) and equal == len(later), 'differing_columns': differing}


# ------------------------------------------------------------------------------------------------------- conversion
def play_frames(asked) -> int:
    """How long the main routes play after the load: what was asked, never less than PLAY_FRAMES (the command line's general default is shorter)."""
    return min(max(int(asked or 0), PLAY_FRAMES), MAX_ROUTE_FRAMES)


def routes_of(began: int, play: int, level: str) -> list[tuple[str, int]]:
    """(name, frames) of the routes of a conversion at `level`: each starts with the load, so its length counts from there."""
    from .scan_levels import LONG_ROUTES, LONG_ROUTE_FRAMES
    routes = [('main', began + play)]
    if level != 'quick':
        routes.append(('explore', began + play))
    return routes + [(f'long-{n + 1}', began + LONG_ROUTE_FRAMES) for n in range(LONG_ROUTES.get(level, 0))]


def convert(path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, passes=1, frames=None, scan_level=None, emit=print, **unused):
    from .c64_disk import read_input, video_standard
    started = time.perf_counter()
    level = resolve_scan_level(scan_level)
    try:
        source = read_input(path)
    except ValueError as error:
        raise ConversionError(str(error)) from None
    roms = firmware(unused)
    title = title or source.title
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid Commodore 64 game title.')
    asked = unused.get('standard_override')
    standard, standard_reason = (asked, 'chosen in Options') if asked in STANDARDS else video_standard(source.path)
    stamp = sdk_stamp()
    base = ROOT / '.build/c64' / (('win' + toolchain_suffix()) if os.name == 'nt' else 'linux') / stamp[:12]
    base.mkdir(parents=True, exist_ok=True)
    if not output:
        from .paths import games_directory
        output = games_directory(system_id=SYSTEM) / 'datas/reports' / source.sha256
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    emit(f'Commodore 64: {len(source.disks)} disk(s), {standard.upper()}; start command: {source.start.command} ({source.start.reason}).')
    shell_dependencies(emit)
    tree, library = machine_core(base.parent, emit)
    reference_player = reference_build(base, tree, library, stamp, emit)
    roms_tag = hashlib.sha256((standard + ''.join(roms[option].sha256 for option in ROM_OPTIONS)).encode()).hexdigest()[:12]
    work = base / source.sha256[:16] / roms_tag
    work.mkdir(parents=True, exist_ok=True)
    with entry_lock(work / 'lock', timeout=3600):
        checks = Path(tempfile.mkdtemp(prefix='qa-', dir=work))
        disks, rom_files = extract_game(source, roms, work / 'media')
        game = game_arguments(source, disks, rom_files, standard)
        # The load first, alone: the frame the first program starts at is where every route begins.
        emit("Commodore 64: loading the game at the real drive's speed (reference run).")
        nothing = work / 'inputs-none.txt'
        nothing.write_text('', encoding='ascii')
        with timings.phase('reference_runs'):
            loading = replay(reference_player, checks / 'loading', LOAD_FRAMES, nothing, game=game, whole=False,
                             extra=[*PEDDLE, '--started-state', checks / 'loading' / 'started.bin', '--until-started'])
        began = loading['started_frame']
        if not began:
            raise ConversionError(nothing_started(source.start.command, loading, checks / 'loading' / 'trace.tsv', f'{source.path.stem}.start.txt'))
        routes = routes_of(began, play_frames(frames), level)
        main_frames = routes[0][1]
        scripts = {}
        for name, count in routes:
            scripts[name] = work / f'inputs-{name}.txt'
            scripts[name].write_text(c64_routes.script(c64_routes.route(source.sha256, name, began, count)), encoding='ascii')
        emit(f'Commodore 64: the first program starts at frame {began}; fresh reference runs ({len(routes)} route(s), the main one {main_frames} frames).')

        shapes_file = checks / 'reference-main' / 'shapes.bin'

        def reference_run(route):
            # The reference is Peddle's, every route. The main one teaches the table of shapes on the way (it changes nothing the machine does).
            teach = ['--record-shapes', shapes_file] if route[0] == 'main' else []
            return replay(reference_player, checks / f'reference-{route[0]}', route[1], scripts[route[0]], game=game, extra=[*PEDDLE, *teach])
        with timings.phase('reference_runs'):
            expected = dict(zip((name for name, _ in routes), replay_routes(routes, reference_run, workers=route_workers(len(routes)))))
        from .artwork import prepare_icon
        payload_dir = work / 'payload'
        payload_dir.mkdir(parents=True, exist_ok=True)
        artwork = prepare_icon(payload_dir, source.path, title, payload_dir, explicit=Path(cover) if cover else None, online=online_cover,
                               enabled=use_cover, system_id=SYSTEM, cache_directory=boxart_cache_directory(SYSTEM), emit=emit)
        if not shapes_file.is_file():
            raise ConversionError('Commodore 64: the main route made no table of shapes.')
        shapes_bytes = shapes_file.read_bytes()
        try:
            shapes, drive_shapes = map(c64_shapes.summary, c64_shapes.split(shapes_bytes))
        except ValueError as error:
            raise ConversionError(f'Commodore 64: {error}.') from None
        metadata = payload(payload_dir, source, disks, rom_files, title, standard, checks / 'loading' / 'started.bin', shapes_file)
        emit('Commodore 64: compiling the game.')
        with timings.phase('compile'):
            candidate = player_build(work / 'build', tree, library, payload=payload_dir, stamp=stamp)
        # The game's own file on its main route, then the compressed copy that is delivered on every route, each against the same fresh reference.
        with timings.phase('native_runs'):
            folder = checks / 'game'
            folder.mkdir(parents=True)
            exported = folder / candidate.name
            shutil.copy2(candidate, exported)
            replay(exported, folder, main_frames, scripts['main'])
            require_same_file(folder / 'trace.tsv', checks / 'reference-main' / 'trace.tsv',
                              lambda: ConversionError('Commodore 64: the game and the fresh reference diverged; existing export preserved.'))
        packed = work / ('packed-game.exe' if os.name == 'nt' else 'packed-game')
        delivered = deliver_packed(candidate, packed, 'Commodore 64', emit)
        # The main route saves a quick state on the way: a save leaves the machine as it was, so the trace must still equal the reference.
        state_frame = main_frames - 600
        packed_runs = [(name, checks / 'packed' / name, checks / f'reference-{name}', count,
                        ['--state-save-at', str(state_frame), '--state-slot', str(checks / 'packed' / name / 'quick.rrstate')] if name == 'main' else [])
                       for name, count in routes]

        def replay_copy(run_):
            name, folder, _, count, extra = run_
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            target = folder / candidate.name
            shutil.copy2(packed, target)
            if os.name != 'nt':
                target.chmod(0o755)
            return replay(target, folder, count, scripts[name], extra=extra)
        with timings.phase('packed_replays'):
            results = replay_packed(delivered, packed_runs, replay_copy,
                                    same=lambda run_, result: same_trace(run_[1] / 'trace.tsv', run_[2] / 'trace.tsv'),
                                    mismatch=lambda run_: ConversionError(f'Commodore 64 {run_[0]}: the compressed executable differs from the fresh reference; '
                                                                          'existing export preserved.'),
                                    workers=route_workers(len(packed_runs)))
        liveness = [dict(route=name, **report_fields(liveness_summary(trace_rows(folder / 'trace.tsv')), LIVENESS_FIELDS),
                         nonblack_frames=result['nonblack_frames'], audible_frames=result['audible_frames'])
                    for (name, folder, _, _, _), result in zip(packed_runs, results)]
        require_moving_picture(liveness[0], lambda: ConversionError('Commodore 64 main route: the picture never changed.'))
        from .conversion_gates import route_warnings
        warnings = route_warnings([{'scenario': entry['route'], 'liveness': entry} for entry in liveness])
        restart = checks / 'restart'
        restart.mkdir()
        fresh = restart / candidate.name
        shutil.copy2(packed, fresh)
        with timings.phase('state_checks'):
            replay(fresh, restart, 400, scripts['main'], extra=['--state-load-start', '--state-slot', checks / 'packed' / 'main' / 'quick.rrstate'])
        resumed = continuation(checks / 'packed' / 'main' / 'trace.tsv', restart / 'trace.tsv')
        if not resumed['matches']:
            raise ConversionError('Commodore 64: a quick state does not go on as the run that saved it in a fresh process; existing export preserved.')
        quick = checks / 'started'
        quick.mkdir()
        fresh = quick / candidate.name
        shutil.copy2(packed, fresh)
        with timings.phase('state_checks'):
            replay(fresh, quick, STARTED_FRAMES, scripts['main'], extra=['--from-started'])
        after_load = continuation(checks / 'reference-main' / 'trace.tsv', quick / 'trace.tsv')
        if not after_load['matches']:
            raise ConversionError('Commodore 64: the game started after its load does not go on as the one that loads; existing export preserved.')
        rows = []
        for (name, count), result in zip(routes, results):
            require_whole_counts(name, result, expected[name])
            trace = checks / 'packed' / name / 'trace.tsv'
            rows.append({'route': name, 'frames': count, **route_counts(result, name == 'main'),
                         'reference_match': True, 'packed_reference_match': True,
                         'reference_interpreted_opcodes': expected[name]['interpreted'], 'drive_reference_interpreted_opcodes': expected[name]['drive_interpreted'], 'trace_sha256': file_sha256(trace), **trace_digests(trace),
                         'steps': len(scripts[name].read_text(encoding='ascii').splitlines()), 'script_sha256': file_sha256(scripts[name]), 'jams': result['jams'], 'drive_jams': result['drive_jams'],
                         **({'state_saved_at': state_frame, 'state_restart_match': True} if name == 'main' else {})})
        sound_routes = [name for (name, _), result in zip(routes, results) if result['audible_frames']]
        profile = get_profile(SYSTEM)
        # A play leaves no record yet (the table is the main route's): the section says so, and the batch knows by it that this export is up to date.
        untaught = [row for row in rows if not row['taught_the_table']]
        headline_row = min(untaught, key=lambda row: row['native_percent']) if untaught else rows[0]
        native_text = (f"the 6510 runs on generated code, equal to Peddle's frame by frame on every route; it counts as native only where the table of shapes "
                       f"holds the address and the opcode: {headline_row['native_percent']} % of the game's instructions on the route « {headline_row['route']} » "
                       f"({'a route that taught nothing' if untaught else 'the route that taught the table, so near 100 % by construction'}); "
                       + drive_text(headline_row))
        from .feedback import ingest
        feedback = ingest(SYSTEM, source.sha256, output, emit=emit)
        report = {
            'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
            'system': {'id': SYSTEM, 'name': profile.name}, 'status': profile.status, 'private_development_only': False, 'target': target_id(),
            'rom': source.metadata(), 'source_identity': source.sha256, 'qualification_directory': str(checks), 'source_rom': str(source.path),
            'executable': executable_name(title), 'build_executable': str(candidate), 'toolchain': toolchain_description(),
            'floppy': {'disks': [d.name for d in source.disks], 'formats': sorted({d.format for d in source.disks}),
                       'disk_changes': 'Ctrl+Alt+Page Up/Down in the game; none in the routes',
                       'start': {'command': source.start.command, 'program': source.start.program, 'reason': source.start.reason, 'started_frame': began,
                                 'embedded_state': {'frame': began + 1, 'what': 'the exported game starts there, without the wait for the load', 'compared_frames': after_load['frames'],
                                                    'equal_frames': after_load['equal_frames'], 'from_power_on': 'the option --power-on of the game'}}},
            'machine': {'model': 'Commodore 64 with a 1541 drive', 'standard': standard, 'standard_reason': standard_reason,
                        'reference': 'VirtualC64 at its pinned revision, adapted at build time, on its 6510 interpreter; accuracy against hardware is not measured here',
                        'other_devices': [dict(entry) for entry in OTHER_DEVICES],
                        'firmware': {option: {'used': roms[option].label, 'sha256': roms[option].sha256, 'player_supplied': True, 'stored_in_library': False,
                                              'shared': False, 'embedded_in_export': True} for option in ROM_OPTIONS}},
            'runtime_learning': False, 'runtime_feedback': feedback,
            'embedded_rom': True, 'static_sdl': True, 'no_external_firmware_required_after_export': True,
            'native_validation': {'passed': True, 'independent_cpu_oracle': False, **delivered.validation_fields(), 'sound_heard': bool(sound_routes),
                                  'sound_routes': sound_routes,
                                  'scope': "fresh same-machine reference (the interpreted machine in the reference player): picture, sound, RAM, the drive's RAM and the "
                                           'CPU registers of every frame, on bounded joystick and keyboard scripts'},
            'native_coverage': native_text,
            'native_shapes': {'table': shapes, 'drive_table': drive_shapes, 'sha256': hashlib.sha256(shapes_bytes).hexdigest(), 'taught_by': 'the main route, on Peddle (the reference)',
                              'headline_route': headline_row['route'], 'headline_native_percent': headline_row['native_percent'],
                              'means': c64_shapes.MEANS},
            'hardware_devices': [dict(entry, details=dict(entry['details'])) for entry in HARDWARE_DEVICES],
            'final_checks': rows, **delivered.report_fields(), 'liveness': liveness, 'route_warnings': warnings, 'scan_level': level,
            'game_states': {'supported': True, 'save_key': 'Ctrl+F8', 'load_key': 'Ctrl+F9', 'fresh_process_verified': True, 'slots': 1,
                            'compatibility': 'the exact game, ROMs and build that wrote the state; refused between builds',
                            'schema': 'RRC64-STATE-2', 'machine': SYSTEM, 'rom_identity': source.sha256,
                            'validation': {'process': 'fresh', 'compressed_copy': True, 'saved_at_frame': state_frame, 'continuation_frames': resumed['frames'],
                                           'continuation_matches': True, 'equal_frames': resumed['equal_frames'], 'differing_columns': [],
                                           'saving_leaves_the_timeline': True,
                                           'compared': "CPU registers, RAM, the drive's RAM, picture and sound samples of every frame"}},
            'ordinary_saves': {'supported': True, 'scope': 'the tracks a game writes to its disks are kept in datas/games/c64-<game>/disk-writes.bin beside the quick '
                               'state; the images are never changed; a blank formatted disk can be put in the drive for games that save to a separate one',
                               'routes_with_writes': {name: result['disk_writes'] for (name, _), result in zip(routes, results) if result['disk_writes']}},
            'input_players': 2, 'peripheral': {'joystick_ports': 2, 'player_1': 'port 2 (Ctrl+Alt+J swaps the ports)',
                                               'keyboard': 'guest keyboard (Ctrl+Alt+K for full typing)'},
            'video_model': {'standard': standard.upper(), 'frameskip': False, 'fps': results[0]['fps']},
            'runtime_data': {'directory': 'datas', 'shared_config': 'datas/Retro-Recomp.ini', 'game_directory': f'datas/games/{SYSTEM}-' + source.sha256},
            'artwork': artwork, 'windows_metadata': metadata, 'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None,
            'licence': {'executable': "GPL (linked with reSID, GPL-2.0-or-later, and VirtualC64, MPL-2.0; Retro-Recomp's own files keep their MIT notice)",
                        'notices': list(profile.notice_files)},
            'qualification_scope': {'controls': 'bounded joystick and keyboard scripts', 'media': 'disk images (D64, G64)', 'universal_zero_fallback_claim': False},
            'conversion_wall_seconds': round(time.perf_counter() - started, 3)}
        write_report(output / 'conversion-report.json', report)
        memory = library_root(SYSTEM) / source.game_key
        memory.mkdir(parents=True, exist_ok=True)
        with entry_lock(memory, timeout=1800):
            atomic_json(memory / 'compilation.json', {'schema': 1, 'title': title, 'system': SYSTEM, 'game': source.game_key, 'rom_sha256': source.sha256,
                                                      'sdk': stamp, 'standard': standard, 'started_frame': began, 'private_development_only': True,
                                                      'fresh_reference_passed': True})
        emit('Commodore 64: validated standalone game ready.')
        return candidate
