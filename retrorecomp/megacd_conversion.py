"""Conversion of Mega-CD discs (docs/MEGACD.md). Retro-Recomp's own code, MIT.

Each route runs on the machine that interprets everything (the reference), which records the distinct instructions both 68000 ran. They become native steps, and
the same routes must give, frame by frame, the same machine: both 68000, the memories, the VDP, the picture and every sound event. What a step does not
cover runs on the interpreter, counted per processor. The Z80's code is made native the same way (z80_boards). The executable holds the program, the player's BIOS and the disc.

The profile is developer-only: no installation lists it, and a conversion is started by its developer.
The route: the devices, the scheduler and the interpreter of mstan's segacdrecomp, with the Genesis engine it pins, in checkouts of their own (PolyForm
Noncommercial; parts of ares under ISC); the machine around them, the native code and the player are ours. No GPL part goes into a game.
"""
from __future__ import annotations

from datetime import datetime, timezone
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import time

from . import __version__
from .core import ConversionError
from .megacd import bios_for, read_input
from .platforms import target_id
from .report_schema import write_report

CPUS = ('main', 'sub', 'sound')
RUN_TIMEOUT = 3600
# Memory counted for one headless run when the routes go side by side (core_budget.workers): 35 MB measured for the interpreting probe, 22 for a delivered game.
RUN_MB = 64


def _system() -> dict:
    from .systems import get_profile
    profile = get_profile('megacd')
    return {'id': profile.id, 'name': profile.name, 'status': profile.status}


def check_row(name: str, frames: int, native, interpreted, match) -> dict:
    """One route of a report: the three processors apart, never added (`native` and `interpreted`: main 68000, the CD unit's 68000, the Z80)."""
    return {'scenario': name, 'name': name, 'frames': frames, 'native_entries': native[0], 'interpreted_opcodes': interpreted[0],
            'sub_native_entries': native[1], 'sub_interpreted_opcodes': interpreted[1], 'audio_native_opcodes': native[2], 'audio_interpreted_opcodes': interpreted[2],
            'interpreter_percent': round(100 * interpreted[0] / max(1, native[0] + interpreted[0]), 6),
            'sub_interpreter_percent': round(100 * interpreted[1] / max(1, native[1] + interpreted[1]), 6), 'reference_match': match}


def base_report(item, level: str, checks: list[dict]) -> dict:
    """What every report of the machine says, whatever ran. The five measures stay apart and unclaimed."""
    return {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(), 'system': _system(), 'status': 'experimental',
            'target': target_id(), 'rom': item.metadata(), 'scan_level': level, 'audio_cpu': 'Z80', 'final_checks': checks, 'megacd_checks': checks,
            'game_states': {'supported': False, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': False},
            'physical_latency_measured': False, 'latency_ms': None, 'hardware_accuracy_validated': False, 'full_game_validated': False}


def skeleton_report(item, scenarios, level='standard') -> dict:
    """A report of runs nobody compared: (name, frames, then native and interpreted instructions of each processor) per scenario."""
    checks = [check_row(name, frames, counts[0::2], counts[1::2], None) for name, frames, *counts in scenarios]
    return {**base_report(item, level, checks), 'native_coverage': 'not measured',
            'native_validation': {'passed': None, 'scope': 'nothing was compared', 'cpu_fidelity_validated': False, 'independent_cpu_oracle': False}}


def write_skeleton_report(path, item, scenarios, level='standard') -> dict:
    return write_report(path, skeleton_report(item, scenarios, level))


def machine_rows(path: Path) -> list[str]:
    """The digest of the machine at each frame, from a trace of the probe ("frame digest") or of a game (a CSV whose second column it is)."""
    rows = []
    for line in Path(path).read_text(encoding='ascii').splitlines():
        cells = line.replace(',', ' ').split()
        if cells and cells[0].isdigit():
            rows.append(cells[1])
    return rows


def first_difference(reference: Path, other: Path) -> int | None:
    """The first frame where two runs differ (a missing frame differs), None when they are the same machine throughout."""
    a, b = machine_rows(reference), machine_rows(other)
    return next((n for n, (x, y) in enumerate(zip(a, b)) if x != y), None if len(a) == len(b) and a else min(len(a), len(b)))


def _run(command: list, report: Path | None, label: str) -> dict:
    from .core import run_process
    done = run_process([str(part) for part in command], stdout=subprocess.PIPE, stderr=subprocess.PIPE, encoding='utf-8', errors='replace', timeout=RUN_TIMEOUT,
                       creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    text = report.read_text(encoding='utf-8') if report and report.is_file() else done.stdout
    try:
        result = json.loads(text)
    except ValueError:
        raise ConversionError(f'Mega-CD {label}: the machine did not start ({done.stderr.strip()[-400:]}).') from None
    if result.get('fault'):
        raise ConversionError(f'Mega-CD {label}: the machine stopped at frame {result["frames"]}: {result["fault"]}.')
    if done.returncode:
        raise ConversionError(f'Mega-CD {label}: the run failed ({done.returncode}) {done.stderr.strip()[-400:]}')
    return result


LIVENESS = ('frames', 'distinct_pictures', 'picture_changes', 'last_picture_change_frame', 'audible_frames', 'last_audible_frame')
SWING = 16
BACKUP_BYTES, BACKUP_MAGIC = 8192, b'RRMCDBR1'          # native/megacd_machine/megacd_backup.c
BACKUP_FRAMES = 60                                      # frames of a run that only checks what a file gave the game at the start


def liveness(trace: Path) -> dict:
    """Picture and sound activity of a route of the delivered game, from its trace. An audible frame is one whose left channel moves by more than
    SWING of 65,536: at rest the chips give a constant level, not zeros. It says nothing about what is shown."""
    from .delivery_evidence import FrameRow, liveness_summary, report_fields

    def rows():
        for line in Path(trace).read_text(encoding='ascii').splitlines()[1:]:
            frame, _machine, image, sound, _samples, swing = line.split(',')
            yield FrameRow(int(frame), image, sound=sound, audible=int(swing) > SWING)
    return report_fields(liveness_summary(rows()), {name: name for name in LIVENESS})


def damaged_states(state: bytes) -> dict[str, bytes]:
    """Damaged copies of a quick state (the 16-bit family's header: magic, version, system, region, size, checksum, identity, ABI, then the machine), by what
    is wrong with them: the game must refuse every one."""
    def flipped(offset: int) -> bytes:
        data = bytearray(state)
        data[offset] ^= 0x80
        return bytes(data)
    return {'empty': b'', 'header-cut': state[:40], 'one-byte-short': state[:-1], 'body-cut': state[:len(state) // 2], 'magic': flipped(0), 'version': flipped(8),
            'system': flipped(12), 'size': flipped(20), 'checksum': flipped(24), 'disc': flipped(32), 'abi': flipped(96), 'machine': flipped(len(state) - 1),
            'not-a-state': b'not a state.' * 4096}


def state_check(game: Path, checks: Path, row, script: Path, expected: Path) -> dict:
    """A quick state of the delivered game at half of a route, then the rest of the route in a fresh process: the same machine as the reference, frame by frame. Then
    every damaged copy, and a missing file, must be refused (`conversion_gates.check_quick_states`)."""
    from .conversion_common import spawn
    from .conversion_gates import check_quick_states
    name, count, _text = row
    half, folder = count // 2, checks / 'state'
    folder.mkdir(parents=True, exist_ok=True)
    file = folder / 'game.rrstate'

    def continued():
        for label, frames, more in (('save', half, ['--save-state', file, '--save-frame', half]), ('load', count - half, ['--load-state', file])):
            _run([game, '--headless', '--frames', frames, '--script', script, '--trace', folder / f'{label}.csv', '--report', folder / f'{label}.json', *more],
                 folder / f'{label}.json', f'{name} (quick state, {label})')
        return machine_rows(expected), machine_rows(folder / 'load.csv')

    def refused(path: Path) -> bool:
        done = spawn([str(game), '--headless', '--frames', '1', '--load-state', str(path)], cwd=folder, timeout=300, capture_output=True)
        return done.returncode == 3 and b'the quick state is refused' in done.stderr
    found = check_quick_states(folder, file, machine='Mega-CD', route=name, at=half, settle=count - half, continued=continued, refused=refused, damaged=damaged_states,
                               error=ConversionError)
    shutil.rmtree(folder, ignore_errors=True)
    return {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': True, 'saved_at_frame': half, 'compared_frames': count - half,
            'bytes': found['state_bytes'], **found}


def backup_check(game: Path, checks: Path, identity: str, played: dict, file: Path) -> dict:
    """The backup memory's file in fresh processes: a valid one reaches the game, damaged ones are set aside whole and the game starts with its formatted memory,
    and what the first route wrote (`played`, `file`) is there in the next process."""
    from .conversion_gates import cart_save_file, damaged_cart_saves, fnv64, require
    folder = checks / 'backup'
    folder.mkdir(parents=True, exist_ok=True)

    def failure(text: str):
        return lambda: ConversionError(f'Mega-CD backup memory: {text}; existing export preserved.')

    def start(label: str, path: Path) -> dict:
        report = folder / f'{label}.json'
        return _run([game, '--headless', '--frames', BACKUP_FRAMES, '--backup', path, '--report', report], report, f'backup memory ({label})')
    formatted = start('none', folder / 'none.rrsram')
    require(not formatted['backup_notice'] and not (folder / 'none.rrsram').exists(), failure('a file was written though the game wrote nothing'))
    seeded = bytes(range(256)) * (BACKUP_BYTES // 256)
    good = cart_save_file(BACKUP_MAGIC, seeded, identity)
    valid = folder / 'valid.rrsram'
    valid.write_bytes(good)
    loaded = start('valid', valid)
    require(loaded['backup_start_hash'] == f'{fnv64(seeded):016x}' and not loaded['backup_notice'], failure('a valid file did not reach the game'))
    damaged = damaged_cart_saves(good)
    for label, data in damaged.items():
        path = folder / f'damaged-{label}.rrsram'
        path.write_bytes(data)
        result = start(label, path)
        aside = path.with_name(path.name + '.unusable-1')
        require(result['backup_notice'] == 1 and result['backup_start_hash'] == formatted['backup_start_hash'], failure(f'a damaged file ({label}) was used'))
        require(aside.is_file() and aside.read_bytes() == data, failure(f'a damaged file ({label}) was not kept as it was'))
    changed = played['backup_hash'] != played['backup_start_hash']
    require(file.exists() == changed, failure('the file does not follow what the game wrote on its first route'))
    if changed:
        require(start('route', file)['backup_start_hash'] == played['backup_hash'], failure('what the game wrote did not survive into a fresh process'))
    shutil.rmtree(folder, ignore_errors=True)
    return {'supported': True, 'bytes': BACKUP_BYTES, 'formatted_without_a_save': True, 'valid_file_loaded': True, 'damaged_files_set_aside': sorted(damaged),
            'route_wrote_memory': changed, 'written_memory_survives_a_fresh_process': changed or None}


def hints(rows, bios: bytes) -> tuple[set[bytes], dict]:
    """What the player's own game interpreted, in the form of a run's observations (the 28 bytes of `Seen`, megacd_machine.c, and the Z80's places). A hint only says where to
    make native code: a step runs when the words in memory are its own, and the conversion checks the result like any other. A row that is not one of ours is left out."""
    seen, ram = set(), {}
    for row in rows:
        cpu, rest, size = row.auxiliary >> 24, row.auxiliary & 0xFFFFFF, len(row.data)
        if rest or row.address >= 1 << 24:
            continue
        if row.kind == 7 and cpu == 2 and size == 4 and row.address < 0x2000:
            ram[row.address, row.data.hex()] = {'address': row.address, 'bytes': row.data.hex()}
            continue
        words = b''
        if row.kind == 5 and cpu == 0 and size == 1 and 1 <= row.data[0] <= 5 and row.address + 2 * row.data[0] <= len(bios):
            words = bios[row.address:row.address + 2 * row.data[0]]
        elif row.kind == 6 and cpu in (0, 1) and 2 <= size <= 10 and not size & 1:
            words = row.data
        if words and not row.address & 1:
            values = [int.from_bytes(words[n:n + 2], 'big') for n in range(0, len(words), 2)]
            seen.add(struct.pack('<BBHI10H', cpu, len(values), 0, row.address, *values, *[0] * (10 - len(values))))
    return seen, {'rom': [], 'ram': [ram[key] for key in sorted(ram)], 'truncated': 0}


def convert(path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None, scan_level=None, frames=None,
            megacd_bios=None, engine=None, emit=print, **unused) -> Path:
    """The executable of one disc. `engine`: a checkout of the pinned engine, when not the converter's own."""
    from . import core_budget, disc_pack, guns16, megacd_build, megacd_disc, megacd_engine, megacd_player, megacd_routes, timings as stages
    from .conversion_common import resolve_scan_level
    from .core import executable_name
    from .delivery_evidence import deliver_packed, replay_packed, replay_routes
    from .library import entry_lock, file_sha256
    from .packing import refuse_compression
    from .paths import ROOT, games_directory
    from .toolchain import describe as toolchain_description
    started = time.perf_counter()
    item = read_input(Path(path))
    bios = bios_for(item, megacd_bios)
    level = resolve_scan_level(scan_level)
    title = title or item.title
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid Mega-CD game title.')
    output = Path(output or games_directory(system_id='megacd') / 'datas/reports' / item.sha256).resolve()
    output.mkdir(parents=True, exist_ok=True)
    from .feedback import ingest, records
    feedback = ingest('megacd', item.sha256, output, emit=emit)           # the record of the player's own game, and what an export's receipt needs
    bios_bytes = bios.path.read_bytes()
    offered, offered_z80 = hints(records('megacd', item.sha256), bios_bytes)
    from . import megacd_knowledge
    received, hints_used = megacd_knowledge.receive(item.sha256, item.path, bios_bytes)     # shared, imported and library paths: build input only
    video = item.identity.video
    gun = guns16.disc_gun(item.identity.serial)
    gun_notice = guns16.disc_gun_notice(item.identity.serial, 'G' in item.identity.devices)
    if gun_notice:
        emit(f'Mega-CD: {gun_notice}')
    plan = megacd_routes.routes(item.sha256, level, max(600, min(int(frames), 20000)) if frames else megacd_routes.PLAY_FRAMES, gun=gun is not None)
    work = ROOT / '.build' / 'megacd' / item.sha256[:12]
    timings = {}
    with entry_lock(work, timeout=1800):
        checks = work / 'checks'
        shutil.rmtree(checks, ignore_errors=True)
        (checks / 'inputs').mkdir(parents=True)
        scripts = {}
        for name, _count, text in plan:
            scripts[name] = checks / 'inputs' / f'{name}.txt'
            scripts[name].write_text(text, encoding='ascii', newline='\n')
        source = Path(engine) if engine else megacd_engine.checkout(emit)
        emit(f'Mega-CD: {item.zone.upper()} disc, {video.upper()}, scan level {level}, routes ' + ', '.join(f'{name} ({count} frames)' for name, count, _ in plan) + '.')
        phase = time.perf_counter()
        with stages.phase('compile'):
            reference, generator = megacd_build.reference(source, work / 'reference', video, emit, gun=gun)
        pack = checks / 'disc.pack'
        disc = megacd_disc.open_disc(item.path)
        try:
            held = disc_pack.write_for_game([disc], pack, emit)
        except disc_pack.PackError as error:
            raise ConversionError(f'The Mega-CD disc cannot be held by the game: {error}') from None
        finally:
            disc.close()
        emit(f'Mega-CD: {held.describe()}')
        timings['reference_build'] = round(time.perf_counter() - phase, 3)

        def probe(exe: Path, folder: str, row, *more) -> dict:
            name, count, _text = row
            (checks / folder).mkdir(parents=True, exist_ok=True)
            trace = checks / folder / f'{name}.trace'
            result = _run([exe, '--bios', bios.path, '--zone', item.zone, '--disc', pack, '--frames', count, '--input', scripts[name], '--trace', trace,
                           '--pads', 6 if item.identity.six_buttons else 3, *more],
                          None, f'{name} ({folder})')
            return result | {'trace': trace}

        def side_by_side(count: int) -> int:
            return core_budget.workers(count, per_worker_mb=RUN_MB)
        phase = time.perf_counter()
        emit('Mega-CD: reference runs (every instruction interpreted).')
        expected, observed = {}, checks / 'observed.bin'
        seen: set[bytes] = set()
        z80_parts = []
        with stages.phase('reference_and_native_runs'):
            # Side by side, each run with files of its own; what they observed is read afterwards, in route order.
            runs = replay_routes(plan, lambda row: probe(reference, 'reference', row, '--observe', checks / f'{row[0]}.observed', '--observe-z80', checks / f'{row[0]}.z80.json'),
                                 workers=side_by_side(len(plan)))
            for row, result in zip(plan, runs):
                part = checks / f'{row[0]}.observed'
                expected[row[0]] = result
                z80_parts.append(json.loads((checks / f'{row[0]}.z80.json').read_text(encoding='ascii')))
                data = part.read_bytes()
                seen.update(data[at:at + 28] for at in range(0, len(data), 28))
        played = len(seen)
        fresh = set(seen)
        seen |= offered
        if len(seen) > played or offered_z80['ram']:
            emit(f'Mega-CD: {len(seen) - played} instructions of the 68000s and {len(offered_z80["ram"])} places of the Z80 more, from the record of your own game.')
        before = len(seen)
        fed = before > played or bool(offered_z80['ram'])          # what the player's own record added, not the shared paths
        seen |= received
        if len(seen) > before:
            emit(f'Mega-CD: {len(seen) - before} instructions of the 68000s more, from shared paths rebuilt from your own disc and BIOS.')
        observed.write_bytes(b''.join(sorted(seen)))
        z80_seen = megacd_build.merge_z80([*z80_parts, offered_z80])
        timings['reference_runs'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        emit(f'Mega-CD: {len(seen)} distinct instructions of the 68000s and {len(z80_seen["ram"])} of the Z80 observed; emitting guarded native code.')
        with stages.phase('code_generation'):
            native, counted = megacd_build.native(source, work / 'native', video, generator, observed, z80_seen, emit, gun=gun)
        timings['native_build'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        with stages.phase('reference_and_native_runs'):
            for row, result in zip(plan, replay_routes(plan, lambda row: probe(native, 'native', row), workers=side_by_side(len(plan)))):
                at = first_difference(expected[row[0]]['trace'], result['trace'])
                if at is not None:
                    raise ConversionError(f'Mega-CD {row[0]}: the native code and the interpreter differ from frame {at}; existing export preserved.')
        timings['native_runs'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        emit('Mega-CD: building the game.')
        project = work / 'game'
        with stages.phase('compile'):
            prepared = megacd_player.prepare(source, project, item, bios, title=title, steps=work / 'native/steps', z80_seen=z80_seen, presentation={
                'cover': Path(cover) if cover else None, 'use_cover': use_cover, 'online_cover': online_cover, 'boxart_dir': boxart_dir, 'emit': emit})
            program = megacd_player.build(project, emit)
        suffix = '.exe' if os.name == 'nt' else ''
        game = megacd_player.with_disc(program, pack, project / f'game-with-disc{suffix}')
        pack.unlink()
        refuse_compression(file_sha256(game), 'A Mega-CD game carries its disc after the program: it is published as built, uncompressed '
                                              '(a compressed copy would move the bytes the program reads).')
        packed = project / f'packed-game{suffix}'
        delivered = deliver_packed(game, packed, 'Mega-CD', emit)
        timings['game_build'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()

        def play(row) -> dict:
            name, count, _text = row
            (checks / 'game').mkdir(parents=True, exist_ok=True)
            trace, report = checks / 'game' / f'{name}.csv', checks / 'game' / f'{name}.json'
            saved = checks / 'game' / f'{name}.rrsram'
            saved.unlink(missing_ok=True)
            return _run([packed, '--headless', '--frames', count, '--script', scripts[name], '--trace', trace, '--report', report, '--backup', saved], report,
                        f'{name} (game)') | {'trace': trace, 'backup_file': saved}
        emit('Mega-CD: playing the routes once more on the delivered game.')
        with stages.phase('packed_replays'):
            final = dict(zip((row[0] for row in plan), replay_packed(
                delivered, plan, play, workers=side_by_side(len(plan)), same=lambda row, result: first_difference(expected[row[0]]['trace'], result['trace']) is None,
                mismatch=lambda row: ConversionError(f'Mega-CD {row[0]}: the delivered game differs from the reference; existing export preserved.'))))
        timings['packed_replays'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        emit('Mega-CD: quick states and the backup memory in fresh processes, damaged files included.')
        with stages.phase('packed_replays'):
            wrote = next((row[0] for row in plan if final[row[0]]['backup_hash'] != final[row[0]]['backup_start_hash']), plan[0][0])
            quick_state, backup = replay_routes((lambda: state_check(packed, checks, plan[0], scripts[plan[0][0]], expected[plan[0][0]]['trace']),
                                                 lambda: backup_check(packed, checks, item.sha256, final[wrote], final[wrote]['backup_file'])),
                                                lambda check: check(), workers=side_by_side(2))
        timings['quick_state'] = round(time.perf_counter() - phase, 3)
    rows = []
    for name, count, _text in plan:
        result = final[name]
        if not result['moving_pictures']:
            raise ConversionError(f'Mega-CD {name}: no moving picture was produced; existing export preserved.')
        rows.append(check_row(name, count, result['native'], result['interpreted'], True) | {
            key: result[key] for key in ('open_bus', 'address_errors', 'cdda_faults', 'unknown_command', 'nonzero_samples', 'moving_pictures', 'pcm_hash', 'backup_written')} | {'liveness': liveness(result['trace'])})
    from .conversion_gates import route_warnings
    warnings = route_warnings(rows)                    # a route that never left the BIOS or a title says so
    for text in warnings:
        emit(f'Mega-CD {text}: the game may not have started on this route.')
    phase = time.perf_counter()
    knowledge = megacd_knowledge.conclude(item.sha256, item.path, bios_bytes, fresh, offered, received, hints_used, len(z80_seen['ram']), title)
    timings['knowledge'] = round(time.perf_counter() - phase, 3)
    covered = all(not row['interpreted_opcodes'] and not row['sub_interpreted_opcodes'] and not row['audio_interpreted_opcodes'] for row in rows)
    report = {**base_report(item, level, rows), 'status': 'completed' if covered else 'experimental', 'converted': True, 'native_coverage': covered, 'route_warnings': warnings, 'game_states': quick_state,
              'disc': {'container': item.identity.container, 'zone': item.zone, 'carried': 'appended to the executable and read in place (disc_pack)', 'pack': held.metadata()},
              'bios': {**bios.metadata(), 'kind': 'player'},
              'firmware': {'mega_cd_bios': {**bios.metadata(), 'carried': 'embedded in the executable (resource 103); never shipped by Retro-Recomp'}},
              'compiler': {'engine': megacd_engine.SEGACD_REPO, 'engine_revision': megacd_engine.SEGACD_REV, 'genesis_revision': megacd_engine.GENESIS_REV,
                           'm68k_revision': megacd_engine.M68K_REV, 'native_cpu': 'guarded steps of both 68000 and of the Z80, made from observed runs',
                           'observed_instructions': counted['observed'], 'native_steps': counted['native'],
                           'z80_observed_places': counted['z80_steps'], 'z80_observations_lost': z80_seen['truncated']},
              'native_validation': {'passed': True, **delivered.validation_fields(), 'reference_before_learning': True, 'cpu_agreement': True,
                                    'reference_kind': 'the same machine with every instruction through the engine\'s interpreter',
                                    'cpu_fidelity_validated': False, 'independent_cpu_oracle': False, 'hardware_fidelity_validated': False, 'full_game_validated': False},
              'video_model': {'standard': video, 'lines': 313 if video == 'pal' else 262, 'display_aspect': '4:3'},
              'audio_model': {'kind': 'YM2612 (ymfm) and PSG as in the Mega Drive games, RF5C164 and CD audio; levels not compared with a console', 'rate': 44100, 'channels': 2},
              'counter_unit': 'retired instructions', 'runtime_learning': False, 'runtime_feedback': {**feedback, 'used': fed},
              'backup_ram': backup, 'input_players': 2, 'knowledge': knowledge,
              'peripheral': {'pad': 'six_button' if item.identity.six_buttons else 'three_button', 'gun_device': gun.device if gun else None,
                             'header_names_a_gun': 'G' in item.identity.devices, **({'gun_notice': gun_notice} if gun_notice else {}),
                             **({'device': gun.device, 'port': 2, 'host_input': 'mouse', 'guns': gun.guns,
                                 'evidence': 'the header of a disc at hand' if guns16.disc_number(item.identity.serial) in guns16.MEGACD_READ else 'listed'} if gun else {})},
              'artwork': prepared['artwork'], 'windows_metadata': prepared['windows_metadata'], 'executable': executable_name(title), 'build_executable': str(game),
              'toolchain': toolchain_description(), 'build_directory': str(project), **delivered.report_fields(),
              'conversion_phases_seconds': timings, 'conversion_wall_seconds': round(time.perf_counter() - started, 3),
              'qualification_scope': {'controls': ('six' if item.identity.six_buttons else 'three') + '-button pads; the routes drive player 1', 'universal_zero_fallback_claim': False}}
    write_report(output / 'conversion-report.json', report)
    emit(f'Mega-CD: {title} ready; ' + ('no interpreted instruction on the routes played.' if covered else 'the interpreter was used on the routes played (counted per processor).'))
    return game


def converter_available() -> bool:
    """True when this installation carries the Mega-CD's own native files (a frozen converter keeps its Python modules inside the executable)."""
    from . import megacd_build, megacd_player
    from .paths import ASSETS
    names = (*megacd_build.MACHINE, *megacd_build.MACHINE_HEADERS, 'megacd_no_steps.c', *megacd_player.PLAYER)
    return all((ASSETS / 'native/megacd_machine' / name).is_file() for name in names)
