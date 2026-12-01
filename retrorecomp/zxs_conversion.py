"""ZX Spectrum conversion (docs/ZX_SPECTRUM.md).

A `.tap` tape is first loaded on the reference machine and snapshotted (retrorecomp/zxs_tape.py); from there it is converted as a
snapshot. `convert` reads the snapshot and the ROM (retrorecomp/zxs_roms.py: the player's own, or the pinned Amstrad images), chooses how the
play route starts on the reference interpreter (route_start, zxs_routes), translates the ROM and learns the code the snapshot runs
from RAM (zxs_build.learn), then compares every native route with the reference, field by field and frame by frame, and refuses the
conversion on any difference. Then the game is built, its delivered (compressed) file replayed on every route against the
reference, and its quick states checked in fresh processes (`deliver_game`). The report goes through the common builder; it states the hardware limits (the
documented contention and floating bus, the border drawn per line) and keeps the five measures apart.

The route (the maintainer's choice of 21 November 2026, route A): the shared banked Z80 chain the Master System and the MSX
use (smsggrecomp and z80-recomp-core, pinned; superzazu/z80 as the counted fallback's reference interpreter), and our own
MIT C for the rest, written from floooh/chips (zlib) and Clock Signal (MIT) as references only. No GPL part goes into a game.
"""
from __future__ import annotations

import dataclasses
from datetime import datetime, timezone
from pathlib import Path

from . import __version__
from .core import ConversionError
from .platforms import target_id
from .report_schema import write_report
from .systems import get_profile
from .zxs_snapshot import read_snapshot
from . import timings as stages


def skeleton_report(source, scenarios, level='standard') -> dict:
    """The writer's own keys for a conversion that ran `scenarios` (name, frames, native cycles, interpreted cycles).

    The marker key of this shape is ``zxs_checks``. Nothing here is measured: the real writer replaces the numbers with
    the ones its reference run produced. The five measures stay apart and unclaimed."""
    checks = [{'scenario': name, 'frames': frames, 'native_cycles': native, 'interpreted_cycles': interpreted,
               'interpreter_percent': 100 * interpreted / max(1, native + interpreted), 'reference_match': None}
              for name, frames, native, interpreted in scenarios]
    return {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
            'system': {'id': 'zxs', 'name': 'ZX Spectrum', 'model': source.model}, 'status': get_profile('zxs').status,
            'target': target_id(), 'rom': source.metadata(), 'scan_level': level,
            'native_validation': {'passed': None, 'scope': 'step 1 skeleton: nothing was compared',
                                  'cpu_fidelity_validated': False, 'independent_cpu_oracle': False},
            'native_coverage': 'not measured', 'final_checks': checks, 'zxs_checks': checks,
            'game_states': {'supported': False, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': False},
            'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None,
            # The hardware-fidelity limits every report states (docs/ZX_SPECTRUM.md, section 5).
            'hardware_limits': ['the floating bus follows the documented fetch timing, not measured against a real machine']}


def write_skeleton_report(path, source, scenarios, level='standard') -> dict:
    return write_report(path, skeleton_report(source, scenarios, level))


# ---- the conversion ---------------------------------------------------------------------------------------------------------
FRAMES = 3600                    # the batch's default route length (the profile's default_frames)
LIVENESS_FIELDS = {key: key for key in ('frames', 'distinct_pictures', 'picture_changes', 'last_picture_change_frame',
                                        'audible_frames', 'last_audible_frame', 'distinct_sound_blocks', 'distinct_ram_states',
                                        'distinct_program_counters')}
# The memory counted for one headless run of the Spectrum (the reference, the native check or the game replayed) when the pools
# of the start choice, the comparison and the packed replay are sized by the common CPU budget (retrorecomp/core_budget.py): the
# machine is small (eight RAM banks, a 320 x 240 byte picture); a reference run measured about 13 MB at its peak (28 Nov 2026).
RUN_MB = 64
CONTENTION = ('modelled: the ULA holds each bus cycle on 4000h-7FFFh (and the 128K\'s odd banks at C000h, and the I/O cases) '
              'by the documented pattern, through the chain\'s evaluator (docs/ZX_SPECTRUM.md, section 5)')


def firmware_identity(rom) -> dict:
    """The report's top-level `firmware` record (retrorecomp/netplay/lobby_check.py FIRMWARE_KEYS), as the multiplayer specialist
    asked on 22 Nov 2026: one SHA-256 over the model's ROMs in bank order (the set the lobby compares, so a room refuses two seats
    on different ROMs before the match), the model, and each 16 KiB bank's own SHA-256 and origin for the people reading."""
    import hashlib
    banks = [{'bank': n, 'sha256': hashlib.sha256(rom.data[n * 0x4000:(n + 1) * 0x4000]).hexdigest(), 'origin': rom.origin}
             for n in range(len(rom.data) // 0x4000)]
    return {'sha256': rom.sha256, 'model': rom.model, 'roms': banks}


def hardware_devices(snapshot) -> list:
    """The machine's devices as the common report lists them: what is modelled, by whom, and what is not."""
    devices = [{'id': 'ula', 'kind': 'video_unit', 'mode': 'c_model', 'model': 'our own C, line by line (border per line); '
                f'contention {CONTENTION}; the floating bus from the documented fetch timing'},
               {'id': 'beeper', 'kind': 'sound_unit', 'mode': 'c_model', 'model': 'port FEh bit 4, box-filtered to 44.1 kHz'},
               {'id': 'keyboard', 'kind': 'input', 'mode': 'c_model', 'model': 'the eight half-rows of port FEh'}]
    if snapshot.model == '128k':
        devices.append({'id': 'ay-3-8910', 'kind': 'sound_unit', 'mode': 'c_model',
                        'model': 'the shared chip (native/ay38910) at the CPU clock / 2, mixed with the beeper (levels stated, not measured)'})
        devices.append({'id': 'paging', 'kind': 'memory_mapper', 'mode': 'c_model', 'model': 'port 7FFDh: RAM bank, screen, ROM, lock'})
    if snapshot.joystick == 'kempston':
        devices.append({'id': 'kempston', 'kind': 'input', 'mode': 'c_model', 'model': 'port 1Fh'})
    return devices


def convert(path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None,
            zxs_rom48=None, zxs_rom128=None, frames=FRAMES, passes=3, scan_level=None, profile=None, emit=print,
            **unused) -> Path:
    import contextvars
    import hashlib
    import json
    import time
    from concurrent.futures import ThreadPoolExecutor
    from . import __version__, core_budget, z80_chain_build, route_start, zxs_build, zxs_roms, zxs_routes, zxs_starts, zxs_tape
    from .conversion_common import check_run_budget, resolve_scan_level
    from .core import ROOT, executable_name
    from .delivery_evidence import liveness_summary, replay_routes, report_fields, require_moving_picture
    from .library import entry_lock
    from .toolchain import describe as toolchain_description
    started = time.perf_counter()
    if profile is not None:
        raise ConversionError('ZX Spectrum snapshots are read from their content; TOML cartridge profiles do not apply.')
    # A tape is loaded on the reference machine once the work folder is held (zxs_tape.load); a snapshot is read at once.
    tape, snapshot = None, None
    try:
        if zxs_tape.is_tape(path) or (Path(path).suffix.casefold() == '.zip' and zxs_tape.zip_holds_tape(Path(path))):
            tape = zxs_tape.read_tape(path)
        else:
            snapshot = read_snapshot(path)
        media = tape or snapshot
        rom = zxs_roms.rom_for(media.model, {'zxs_rom48': zxs_rom48, 'zxs_rom128': zxs_rom128}, emit)
    except (OSError, ValueError) as error:
        raise ConversionError(str(error)) from None
    title = title or Path(path).stem
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid ZX Spectrum game title.')
    if output is None:
        from .paths import games_directory
        output = games_directory(system_id='zxs') / 'datas/reports' / media.sha256
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    fuller = zxs_starts.fuller_idle(media.sha256)
    reviewed_joystick = zxs_starts.joystick_for(media.sha256)
    if reviewed_joystick:
        # The interface the game's own menu uses (reviewed data): the image's joystick byte, the pads and the routes follow it.
        emit(f'ZX Spectrum: the joystick is the {reviewed_joystick[0]} interface (reviewed data of this snapshot, zxs_starts).')
    work = ROOT / '.build' / 'zxs' / f'{media.sha256[:12]}-{rom.sha256[:8]}'
    level = resolve_scan_level(scan_level)
    frames, passes = int(frames or FRAMES), int(passes or 3)
    check_run_budget(passes, frames, 'ZX Spectrum: a conversion runs 1 to 10 learning passes on routes of 1 to 10,000 frames.')
    timings = {}
    # `ahead` runs, beside the step in progress, the one step that does not need its result (it changes only the order, never what
    # is built or checked): the first generation and check build while the start is chosen, the game's build while the native
    # runs are compared. It is left (and waited for) before the work folder's lock.
    with entry_lock(work, timeout=1800), ThreadPoolExecutor(max_workers=1, thread_name_prefix='zxs-ahead') as ahead:
        work.mkdir(parents=True, exist_ok=True)
        rom_path = work / 'rom.bin'
        zxs_build.write_rom(rom_path, rom.data)
        folder = work / 'routes'
        folder.mkdir(parents=True, exist_ok=True)
        try:
            reference_exe = zxs_build.build_reference(work, emit)
        except zxs_build.ZxsBuildError as error:
            raise ConversionError(f'ZX Spectrum: {error}') from None
        tape_record = None
        if tape is not None:
            phase = time.perf_counter()
            try:
                loaded, tape_record = zxs_tape.load(tape, reference_exe, rom_path, work / 'tape', emit)
                snapshot = zxs_tape.snapshot_of(tape, loaded)
            except (zxs_build.ZxsBuildError, OSError, ValueError) as error:
                raise ConversionError(f'ZX Spectrum: {error}') from None
            timings['tape_load'] = round(time.perf_counter() - phase, 3)
        if reviewed_joystick:
            snapshot = dataclasses.replace(snapshot, joystick=reviewed_joystick[0])
        image = zxs_build.zxs_image(snapshot, fuller_idle=bool(fuller))
        # The first learning pass's generation and check build need no route: they run while the start is chosen.
        first_generation = ahead.submit(contextvars.copy_context().run, zxs_build.first_generation, work, rom.data, emit)

        def options(name: str, count: int, text: str) -> list[str]:
            """A route's options for every program (the check, the reference, the game): its length, its script."""
            script = folder / f'{name}.inputs'
            if not script.is_file() or script.read_text(encoding='ascii') != text:
                script.write_text(text, encoding='ascii', newline='\n')
            return ['--frames', str(count), '--script', str(script)]

        def reference_rows(name: str, count: int, text: str) -> tuple[dict, Path]:
            rows = folder / f'{name}-reference.csv'
            return zxs_build.run(reference_exe, rom_path, image, [*options(name, count, text), '--rows', str(rows)]), rows

        # The start (route_start, as the MSX): each variant played on the reference against the route without input; a snapshot
        # with reviewed start data (zxs_starts) plays its own presses instead, measured the same way.
        phase = time.perf_counter()
        with stages.phase('reference_runs'):
            play_frames = max(frames, zxs_routes.PLAY_FRAMES)
            seed = zxs_routes.route_seed(snapshot.sha256, 'play')
            reviewed = zxs_starts.start_for(snapshot.sha256)
            variants = [reviewed[0]] if reviewed else zxs_routes.candidates(play_frames)
            emit('ZX Spectrum: the play route starts with the reviewed presses of this snapshot (zxs_starts).' if reviewed else
                 f'ZX Spectrum: choosing how the play route starts ({len(variants)} variants on the reference).')
            try:
                played = replay_routes(
                    [('baseline', None), *((f'start-{zxs_routes.variant_name(v)}', v) for v in variants)],
                    lambda row: reference_rows(row[0], play_frames, '' if row[1] is None else
                                               zxs_routes.script(zxs_routes.events(play_frames, seed, row[1], snapshot.joystick))),
                    workers=core_budget.workers(1 + len(variants), per_worker_mb=RUN_MB))
            except zxs_build.ZxsBuildError as error:
                raise ConversionError(f'ZX Spectrum: {error}') from None

            def pictures(rows: Path) -> dict:
                return {row.frame: row.picture for row in zxs_build.frame_rows(rows)}
            baseline = pictures(played[0][1])
            results = {}
            for variant, (_result, rows) in zip(variants, played[1:]):
                mine = pictures(rows)
                results[variant] = {'liveness': report_fields(liveness_summary(zxs_build.frame_rows(rows)), LIVENESS_FIELDS),
                                    'divergence': route_start.divergence(mine, baseline),
                                    'reach': route_start.reach(mine, baseline, zxs_routes.walk_start(variant),
                                                               zxs_routes.QUIET_WALK)}
            chosen = variants[0] if reviewed else route_start.choose_start(results, play_frames, zxs_routes.variant_order)
            start_record = {'presses': [list(press) for press in chosen], 'name': zxs_routes.variant_name(chosen),
                            'source': 'reviewed' if reviewed else 'chosen',
                            'rule': f'reviewed start data of this snapshot (retrorecomp/zxs_starts.py): {reviewed[1]}' if reviewed else
                                    'alive until the last 120 frames, then most pictures the walk reached that no input showed, '
                                    'then most frames the input changed, then the fewest presses',
                            'variants': {zxs_routes.variant_name(v): r for v, r in results.items()}}
            emit(f'ZX Spectrum: the play route starts with {zxs_routes.variant_name(chosen)}.')
            routes = zxs_routes.routes(snapshot.sha256, frames=frames, level=level, variant=chosen, joystick=snapshot.joystick)
        timings['start_choice'] = round(time.perf_counter() - phase, 3)

        emit(f'ZX Spectrum: {title}: {snapshot.hardware} {'tape' if tape else 'snapshot'}, ROM {rom.origin}; translating the ROM, learning the RAM code on '
             f'{len(routes)} route(s) ({", ".join(name for name, _, _ in routes)}).')
        phase = time.perf_counter()
        try:
            check, pass_counts = zxs_build.learn(work, rom.data, image, [options(*route) for route in routes], emit,
                                                 passes=passes, generated=first_generation)
        except zxs_build.ZxsBuildError as error:
            raise ConversionError(f'ZX Spectrum: {error}') from None
        timings['translation_and_learning'] = round(time.perf_counter() - phase, 3)
        # The game needs only the last pass's bodies: it is built while the native runs are compared, and delivered only if they
        # all agree with the reference.
        presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover,
                        'online_cover': online_cover, 'boxart_dir': boxart_dir}
        built = ahead.submit(contextvars.copy_context().run, build_game, work, snapshot, rom, image, title, emit, timings,
                             presentation)
        phase = time.perf_counter()
        with stages.phase('reference_runs'):
            emit('ZX Spectrum: comparing the native runs with the reference interpreter, field by field and frame by frame.')

            def compare(route):
                name = route[0]
                rows_native = folder / f'{name}-native.csv'
                native = zxs_build.run(check, rom_path, image, [*options(*route), '--rows', str(rows_native)])
                reference, rows_reference = reference_rows(*route)
                differing = zxs_build.differences(native, reference)
                if rows_native.read_bytes() != rows_reference.read_bytes():
                    differing['frame_rows'] = ('native', 'reference')
                return native, reference, rows_reference, differing
            try:
                compared = dict(zip((route[0] for route in routes), replay_routes(
                    routes, compare, workers=core_budget.workers(len(routes), per_worker_mb=RUN_MB))))
            except zxs_build.ZxsBuildError as error:
                raise ConversionError(f'ZX Spectrum: {error}') from None
        timings['reference_comparison'] = round(time.perf_counter() - phase, 3)
        for name, (_native, _reference, _rows, differing) in compared.items():
            if differing:
                raise ConversionError(f'ZX Spectrum: on the {name} route the native run differs from the reference '
                                      f'({", ".join(sorted(differing))}); nothing was delivered.')
        liveness = {name: liveness_summary(zxs_build.frame_rows(rows)) for name, (_, _, rows, _) in compared.items()}
        for name, record in liveness.items():
            if name != 'attract':
                require_moving_picture(record, lambda name=name: ConversionError(
                    f'ZX Spectrum: {title}: the picture never changes on the {name} route; nothing was delivered.'))
        game = deliver_game(work, routes, options, compared, emit, timings, built.result())
    final_checks = []
    for name, count, text in routes:
        native = compared[name][0]
        executed = native['native_steps'] + native['fallback_steps']
        final_checks.append({
            'name': name, 'scenario': name, 'frames': native['frames'],
            'script_sha256': hashlib.sha256(text.encode('ascii')).hexdigest(), 'script_events': len(text.splitlines()),
            'native_steps': native['native_steps'], 'halt_steps': native['halt_steps'],
            'interpreted_steps': native['fallback_steps'], 'interpreted_cycles': native['fallback_cycles'],
            'guarded_steps': native['guarded_steps'],
            # The same counts under the names the common report reads (report_schema._main_scenario): Z80 instructions.
            'native_entries': native['native_steps'], 'interpreted_opcodes': native['fallback_steps'],
            'interpreter_cycles': native['fallback_cycles'],
            'interpreter_percent': round(100 * native['fallback_steps'] / max(1, executed), 6),
            'reference_match': True, 'compared_fields': list(zxs_build.COMPARED),
            'frame_trace': native['frame_trace'], 'ram_hash': native['ram_fnv'], 'image_hash': native['frame_fnv'],
            'pcm_hash': native['audio_fnv'], 'pcm_samples': native['audio_samples'], 'interrupts': native['interrupts'],
            'frame_rows_equal': True, 'packed_rows_equal': True, 'liveness': report_fields(liveness[name], LIVENESS_FIELDS)})
    report = {'tool': 'Retro-Recomp', 'version': __version__,
              'system': {'id': 'zxs', 'name': 'ZX Spectrum', 'model': snapshot.model}, 'status': get_profile('zxs').status,
              'rom': {**snapshot.metadata(), 'file': Path(path).name}, 'converted': True,
              'compiler': {'engine': 'the banked Z80 chain (retrorecomp/z80_chain.py), machine "zxs"',
                           'native_cpu': 'every instruction position of the Spectrum ROM translated ahead of time; the code the '
                                         'snapshot runs from RAM learned and translated with byte guards'},
              'firmware': firmware_identity(rom),
              'zxs_checks': {'machine': snapshot.hardware, 'model': snapshot.model, 'joystick': snapshot.joystick,
                             'joystick_rule': f'reviewed data of this snapshot (retrorecomp/zxs_starts.py): {reviewed_joystick[1]}'
                             if reviewed_joystick else
                             'a tape does not say: the cursor keys' if tape else 'the snapshot\'s header',
                             'fuller_idle': f'reviewed data of this snapshot (retrorecomp/zxs_starts.py): {fuller}' if fuller else None,
                             'rom': {'origin': rom.origin, 'sha256': rom.sha256,
                                     'source': None if rom.origin == 'player' else
                                     f'{zxs_roms.SOURCE_REPOSITORY} at {zxs_roms.SOURCE_COMMIT} (Amstrad\'s permission for emulators)'},
                             'learning_passes_fallback_steps': pass_counts,
                             **z80_chain_build.learning_record(work),
                             'tape': tape_record,
                             'contention': CONTENTION},
              'final_checks': final_checks, 'scan_level': level, 'route_start': start_record,
              'hardware_devices': hardware_devices(snapshot),
              'hardware_limits': ['ULA contention follows the documented pattern, not measured against a real machine; the '
                                  'refresh cycles and the +2A/+3 pattern are not modelled',
                                  'the floating bus follows the documented fetch timing (Ramsoft), not measured on a real machine',
                                  'border changes within a line are drawn at the line\'s end'],
              'route_warnings': route_warnings(final_checks),
              'route_stop': zxs_starts.route_stop(snapshot.sha256),
              'ordinary_saves': {'supported': False, 'reason': 'the ZX Spectrum has no battery save', 'scope': None,
                                 'path': None, 'validation': None},
              'sound_routes': {name: bool(record['audible_frames']) for name, record in liveness.items()},
              'native_validation': {'passed': True, 'reference_kind': 'the same machine with every instruction on the reference '
                                                                      'interpreter (corrected SuperZazu, 16-bit ports)',
                                    'cpu_agreement': True, 'cpu_fidelity_validated': False, 'independent_cpu_oracle': False,
                                    'hardware_fidelity_validated': False, 'full_game_validated': False,
                                    'sound_heard': any(record['audible_frames'] for record in liveness.values()),
                                    **game['validation_fields']},
              **game['report_fields'],
              'native_coverage': all(row['interpreted_steps'] == 0 for row in final_checks),
              'video_model': {'chip': 'the ULA (our own C, line by line)', 'standard': 'pal', 'display_aspect': '4:3'},
              'audio_cpu': None,
              'audio_model': {'kind': 'the beeper' + (' and the AY-3-8910 (the shared chip)' if snapshot.model == '128k' else '')
                                      + '; levels stated, not validated', 'rate': 44100, 'channels': 1},
              'counter_unit': 'cycles', 'physical_latency_measured': False, 'latency_ms': None,
              'hardware_accuracy_validated': False, 'full_game_validated': False,
              'game_states': game['game_states'],
              'artwork': game['artwork'], 'windows_metadata': game['windows_metadata'],
              'executable': executable_name(title), 'build_executable': str(game['executable']),
              'toolchain': toolchain_description(), 'build_directory': str(work),
              'conversion_phases_seconds': timings, 'conversion_wall_seconds': round(time.perf_counter() - started, 3),
              'qualification_scope': {'controls': 'pad 1 on the controls the snapshot was saved for (cursor keys, Kempston or '
                                                  'Sinclair Interface 2), and ENTER, SPACE, 0 and 1',
                                      'universal_zero_fallback_claim': False}}
    write_report(output / 'conversion-report.json', report)
    return Path(game['executable'])


def route_warnings(final_checks: list) -> list:
    """The routes whose picture stopped changing early, in words (the Master System's rule, shared by import)."""
    from .conversion_gates import route_warnings as words
    return words(final_checks)


STATE_SETTLE = 600               # frames a fresh process continues after it loaded a quick state


def build_game(work, snapshot, rom, image, title, emit, timings, presentation) -> tuple:
    """The game (native/zxs_machine/zxs_player.c, native/hostkit/adapters/rrhk_zxs.inc) built from the last learning pass's
    bodies: its resources, the staged sources, the `game` target. Returns (prepare_game's record, the executable). It builds
    only the game's own target, so the check and the reference may run meanwhile."""
    import time
    from . import zxs_build
    phase = time.perf_counter()
    emit('ZX Spectrum: building the game.')
    try:
        prepared = zxs_build.prepare_game(work, title, snapshot.sha256, rom.data, image, emit, presentation=presentation)
        zxs_build.stage_sources(work)
        executable = zxs_build.build(work, ('game',), emit)['game']
    except Exception as error:  # noqa: BLE001 - the build's own log names the cause
        raise ConversionError(f'ZX Spectrum: the game could not be built ({error}).') from None
    timings['game_build'] = round(time.perf_counter() - phase, 3)
    return prepared, executable


def deliver_game(work, routes, options, compared, emit, timings, built) -> dict:
    """The game's delivered (compressed) file replayed against the reference, its quick states: the player's part of the
    conversion, on the MSX's pattern. `built` is build_game's result; `compared` maps each route to (native report, reference
    report, reference rows, differences); `options(name, frames, script)` gives a route's options. Returns the build, the
    report's delivery fields and the quick states' record."""
    import time
    from . import core_budget, zxs_build
    from .delivery_evidence import deliver_packed, replay_packed, same_trace
    prepared, executable = built
    # The delivered file (G5): the compressed copy the player receives, replayed headless on every route and compared with the
    # fresh reference (report and every frame's row); delivery_evidence falls back to the build if the compression fails.
    phase = time.perf_counter()
    with stages.phase('packed_replays'):
        folder = work / 'routes'
        delivered = deliver_packed(executable, work / ('packed-' + executable.name), 'ZX Spectrum', emit)

        def replay(route):
            name = route[0]
            return zxs_build.run_game(delivered.path, [*options(*route), '--rows', str(folder / f'{name}-packed.csv')],
                                      folder / f'{name}-packed.json')

        def same(route, result):
            name = route[0]
            return not zxs_build.differences(result, compared[name][1]) and same_trace(folder / f'{name}-packed.csv', compared[name][2])
        try:
            replay_packed(delivered, routes, replay, same=same, workers=core_budget.workers(len(routes), per_worker_mb=RUN_MB),
                          mismatch=lambda route: ConversionError(
                f'ZX Spectrum: the delivered (compressed) game differs from the reference on the {route[0]} route; nothing was '
                'published.'))
        except zxs_build.ZxsBuildError as error:
            raise ConversionError(f'ZX Spectrum: {error}') from None
    timings['packed_replay'] = round(time.perf_counter() - phase, 3)
    # Quick states (G6) on the delivered file: saved near the play route's end, continued by a fresh process.
    phase = time.perf_counter()
    with stages.phase('state_checks'):
        emit('ZX Spectrum: checking quick states in a fresh process.')
        play = next(route for route in routes if route[0] == 'play')
        try:
            states = check_states(delivered.path, work / 'states', 'play', play[1], options(*play)[2:], folder / 'play-packed.csv')
        except zxs_build.ZxsBuildError as error:
            raise ConversionError(f'ZX Spectrum: {error}') from None
    timings['quick_states'] = round(time.perf_counter() - phase, 3)
    return {'executable': executable, 'artwork': prepared['artwork'], 'windows_metadata': prepared['windows_metadata'],
            'validation_fields': delivered.validation_fields(),
            'report_fields': {**delivered.report_fields(), 'delivered_file': delivered.kind},
            'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'schema': 'RRZXSST-1',
                            'compatibility': 'the exact snapshot, ROM and build', 'fresh_process_verified': True,
                            'validation': states}}


def check_states(game: Path, folder: Path, name: str, frames: int, route_rest: list[str], expected: Path) -> dict:
    """F8 at a frame of the route, F9 in a fresh process (conversion_gates.check_quick_states, as the MSX): the loaded process
    continues the uninterrupted trace `expected` for STATE_SETTLE frames; damaged states are refused and left as they were; a
    missing state is refused and creates nothing. `route_rest`: the route's options without its frame count."""
    from . import zxs_build
    from .conversion_gates import check_quick_states
    # The envelope is the one the Z80 machines share (native/state_envelope.h, the build binding at 88): the MSX's offsets.
    from .state_envelope import damaged_states
    folder.mkdir(parents=True, exist_ok=True)
    at = max(60, frames - STATE_SETTLE - 60)
    state = folder / 'quick.rrstate'
    state.unlink(missing_ok=True)

    def continued():
        zxs_build.run_game(game, ['--frames', str(at + 1), *route_rest, '--rows', str(folder / 'save.csv'),
                                  '--save-state', str(state), '--save-at', str(at)], folder / 'save.json')
        zxs_build.run_game(game, ['--frames', str(at + STATE_SETTLE), *route_rest, '--rows', str(folder / 'load.csv'),
                                  '--load-state', str(state)], folder / 'load.json')
        return (expected.read_text(encoding='ascii').splitlines()[1:],
                (folder / 'load.csv').read_text(encoding='ascii').splitlines()[1:])

    def refused(path: Path) -> bool:
        return zxs_build.game_exit_code(game, ['--frames', '1', '--load-state', str(path)]) == 4
    return check_quick_states(folder, state, machine='ZX Spectrum', route=name, at=at, settle=STATE_SETTLE, continued=continued,
                              refused=refused, damaged=damaged_states, error=ConversionError)
