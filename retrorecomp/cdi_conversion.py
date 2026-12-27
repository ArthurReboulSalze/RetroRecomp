"""Philips CD-i conversion (docs/CDI.md). Retro-Recomp's own code, MIT.

The same routes are played twice. First on a build without any native step (`--reference`: every instruction on the pinned machine's interpreter), which
also records each distinct instruction that ran. Then on the build whose native steps were written from that record (`cdi_codegen`): the per-field CPU, RAM,
picture and sound must be identical. Instructions without a step run on the interpreter, counted and reported; a step is guarded by its words in memory. The
code of the OS-9 modules of the ROM and of the disc that no route ran is built too (`cdi_static`): the candidates are counted apart.

Nothing of CD-RTOS is replaced: a route presses PLAY CD-I in the player's own menu, as the player does, and the same press serves every disc. The delivered
game is the last build followed by the disc (`disc_pack`), published as built: a compressed copy is not tried, the disc is most of the file. The player's
files are only read.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

from . import __version__, cdi, cdi_build, cdi_codegen, cdi_disc, cdi_engine, cdi_rom, cdi_static, cdi_translate, core_budget, disc_pack
from .core import ASSETS, ConversionError, executable_name
from .platforms import target_id
from .report_schema import write_report

NOT_YET = 'The Philips CD-i converter files are missing from this installation.'
BUTTON_1, BUTTON_2 = 1, 2
# The press that starts the disc from the player's menu: PLAY CD-I of the 220 F2's screen, which is up after three seconds.
PLAY = ((300, 572, 320, 0), (310, 572, 320, BUTTON_1), (320, 572, 320, 0))
WALK_START = 900            # the loading of the disc, its maker's logos
# With the Digital Video cartridge the player starts its drivers first: its menu is up at about field 390 (measured on the 220 F2), so a
# route of such a game presses everything this much later.
CARTRIDGE_LATE = 200
PLAY_FRAMES = 1800          # the shortest play route
# Discs whose own menus the walk does not get through: the places pressed with button 1 (field, x, y) before it, keyed by the disc's digest. Numbers about a disc, reviewed
# on pictures; a disc without a row only has the walk.
OPENINGS = {
    # Zelda's Adventure (Europe): the introduction skipped, CREATE, two letters, DONE, then PLAY once the save is written.
    '459d095ee1d877db894aab798c9259820f4387b95172bf77cd9000d3755d905b':
        ((1700, 384, 280), (1900, 384, 280), (2100, 384, 280), (2400, 192, 420), (2700, 160, 320), (2780, 330, 320), (2900, 618, 168), (3600, 192, 340), (3800, 192, 340)),
}
LONG_ROUTES = {'quick': 0, 'standard': 0, 'extended': 1, 'thorough': 2}
LONG_FRAMES = 18000
FEEDBACK_KIND = 22          # the Amiga's number in native/runtime_feedback.h: bytes of code
STATE_SETTLE = 600
ROUTE_PEAK_MB = 128          # core_budget: one headless run, counted generously (30 MB of working set at most, measured 3 December 2026 on two discs; the disc is read in place)
STOPPED_FIELDS = 100
QUIET_FIELDS = 1000          # twenty seconds without a new picture and without a sound, under a hand that moves the pointer and presses
NVRAM_BYTES, NVRAM_MAGIC, NVRAM_FRAMES = 0x1ff8, b'RRCDINV1', 60
LIVENESS_FIELDS = {key: key for key in ('frames', 'distinct_pictures', 'picture_changes', 'last_picture_change_frame', 'audible_frames', 'last_audible_frame')}


def converter_available() -> bool:
    """True when this installation carries the CD-i's own native files (a frozen converter keeps its Python modules inside the executable)."""
    names = (*cdi_engine.OWN_SOURCES, *cdi_engine.OWN_HEADERS, 'cdi_game.c', 'cdi_host.h')
    return all((ASSETS / 'native/cdi_machine' / name).is_file() for name in names)


# ------------------------------------------------------------------ the routes

def script_text(rows) -> str:
    """'frame x y buttons' lines (native/cdi_machine/cdi_game.c): the pointer is put there on that frame, the buttons are held from then on."""
    return ''.join(f'{frame} {x} {y} {buttons}\n' for frame, x, y, buttons in rows)


def play_rows(frames: int, seed: int, opening: tuple = ()) -> list[tuple[int, int, int, int]]:
    """PLAY CD-I, then a deterministic walk of the pointer: it goes to a place of the picture and presses (button 1 three times out of four), it is pushed
    in one direction for a while with button 1 tapped, as a pad does, or a button is held where it is (a short press never launches the ball of CD-i Pinball).
    The same walk for every disc; its seed is the disc's."""
    rows, state, frame, x, y = list(PLAY), seed & 0x7FFFFFFF or 1, WALK_START, 384, 280
    for at, x, y in opening:
        rows += [(at, x, y, 0), (at + 12, x, y, BUTTON_1), (at + 22, x, y, 0)]
        frame = at + 300
    while frame < frames - 180:
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        pick = state >> 8
        if pick & 1:
            x, y = 40 + (pick >> 1) % 688, 40 + (pick >> 11) % 480
            button = BUTTON_2 if pick >> 20 & 3 == 3 else BUTTON_1
            rows += [(frame, x, y, 0), (frame + 10, x, y, button), (frame + 18, x, y, 0)]
            frame += 40 + (pick >> 5) % 50
        elif not pick >> 18 & 3:
            held = 70 + (pick >> 4) % 70
            rows += [(frame, x, y, (BUTTON_1, BUTTON_2, BUTTON_1, BUTTON_1 | BUTTON_2)[pick >> 1 & 3]), (frame + held, x, y, 0)]
            frame += held + 20
        else:
            dx, dy = ((12, 0), (-12, 0), (0, 12), (0, -12), (12, -8), (-12, -8))[(pick >> 1) % 6]
            for step in range(20):
                x, y = min(727, max(40, x + dx)), min(519, max(40, y + dy))
                rows.append((frame + 2 * step, x, y, BUTTON_1 if step in (6, 7, 8, 14, 15, 16) else 0))
            rows.append((frame + 40, x, y, 0))
            frame += 50
    return [row for row in rows if row[0] < frames]


def delayed(rows, late: int) -> list:
    """The same presses, `late` fields later."""
    return [(frame + late, x, y, buttons) for frame, x, y, buttons in rows]


def routes(identity: str, *, frames: int, level: str, late: int = 0) -> list[tuple[str, int, str]]:
    """(name, fields, script): `attract` (PLAY CD-I, then nothing), `play`, then long routes at the extended and thorough levels; with
    `late`, every press and every end that much later."""
    seed = int(identity[:8], 16)
    rows = [] if level == 'quick' else [('attract', frames + late, script_text(delayed(PLAY, late)))]
    opening = OPENINGS.get(identity, ())
    play = max(frames, PLAY_FRAMES) + (opening[-1][0] - WALK_START if opening else 0)          # as many fields of walk as any disc
    rows.append(('play', play + late, script_text(delayed(play_rows(play, seed, opening), late))))
    for index in range(LONG_ROUTES[level]):
        rows.append((f'long-{index + 1}', LONG_FRAMES + late, script_text(delayed(play_rows(LONG_FRAMES, seed + 7919 * (index + 1), opening), late))))
    return rows


# ------------------------------------------------------------------ the runs

def spawn_game(executable: Path, folder: Path, frames: int, *extra: str):
    from .conversion_common import spawn
    return spawn([str(executable), '--headless', '--frames', str(frames), *extra], cwd=folder, timeout=max(600, frames // 3), capture_output=True, text=True)


def run(executable: Path, folder: Path, name: str, frames: int, script: Path, *extra: str, ends_at: int | None = None) -> dict:
    """One route on a build: its report, with the path of its per-field trace."""
    from .conversion_common import check_exit
    folder.mkdir(parents=True, exist_ok=True)
    report, trace = folder / (name + '.json'), folder / (name + '.csv')
    completed = spawn_game(executable, folder, frames, '--script', str(script), '--trace', str(trace), '--report', str(report), *extra)

    def failure(result):
        detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ['no output']
        return ConversionError(f'Philips CD-i {name} run failed ({result.returncode}): {detail[0]}')
    check_exit(completed, failure)
    result = json.loads(report.read_text(encoding='utf-8'))
    if result['frames'] != (frames if ends_at is None else ends_at) or result['save_failed']:
        raise ConversionError(f'Philips CD-i {name} run ended early or could not save its state.')
    return {**result, 'trace': trace}


def side_by_side(rows, replay) -> list:
    """Runs that need nothing from each other, as many at once as the PC's budget gives now (core_budget), their results in the order of `rows`: what is learned from
    them is folded in that order afterwards, so the game does not depend on which run ended first."""
    from .delivery_evidence import replay_routes
    rows = list(rows)
    return replay_routes(rows, replay, workers=core_budget.workers(len(rows), per_worker_mb=ROUTE_PEAK_MB))


def trace_rows(trace: Path):
    from .delivery_evidence import FrameRow, silent_hash
    for line in Path(trace).read_text(encoding='ascii').splitlines()[1:]:
        frame, _cpu, ram, image, sound, samples = line.split(',')
        yield FrameRow(int(frame), image, sound=sound, audible=sound != silent_hash(int(samples)), ram=ram)


def route_liveness(trace: Path) -> dict:
    from .delivery_evidence import liveness_summary, report_fields
    return report_fields(liveness_summary(trace_rows(trace)), LIVENESS_FIELDS)


def stopped_at(trace: Path) -> int | None:
    """The field from which memory no longer changes until the end of the route, when that lasts two seconds: CD-RTOS counts its ticks in memory a hundred times a
    second, waiting or not, so the machine has stopped. The comparison with the reference cannot see it: both stop at the same place."""
    rows = [row.ram for row in trace_rows(trace)]
    still = next((count for count, ram in enumerate(reversed(rows)) if ram != rows[-1]), len(rows))
    return len(rows) - still + 1 if still > STOPPED_FIELDS else None


def quiet_routes(rows: list[dict]) -> list[str]:
    """In words, the routes whose picture and sound both ended long before the route: a screen that waits, or a player that is stuck. Nothing else sees the second one:
    the machine's memory still moves, and the reference does the same (Link: The Faces of Evil, before the interrupt of a stopped read was dropped)."""
    found = []
    for row in rows:
        last = max(row['liveness']['last_picture_change_frame'] or 0, row['liveness']['last_audible_frame'] or 0)
        if row['frames'] - last > QUIET_FIELDS:
            found.append(f"route {row['name']}: no new picture and no sound after field {last} of {row['frames']}; look at what is on the screen there")
    return found


def damaged_states(state: bytes) -> dict[str, bytes]:
    """Damaged copies of a quick state by what is wrong with them (native/console16_state.c: magic, version, system, region, size, checksum, game, ABI, then the
    payload): the game must refuse every one. The PC Engine carries the same list; a third machine lifts it to a shared module."""
    def flipped(offset: int) -> bytes:
        data = bytearray(state)
        data[offset] ^= 0x80
        return bytes(data)
    fields = {'magic': 0, 'version': 8, 'system': 12, 'size': 20, 'checksum': 24, 'rom': 32, 'abi': 96, 'payload': len(state) - 1}
    return {'empty': b'', 'header-cut': state[:40], 'one-byte-short': state[:-1], 'body-cut': state[:len(state) // 2], 'not-a-state': b'not a state.' * 4096,
            **{label: flipped(offset) for label, offset in fields.items()}}


def check_states(executable: Path, folder: Path, frames: int, script: Path, expected: Path) -> dict:
    """F8 on a field of the play route, F9 in a fresh process: the continued timeline must match; every damaged state is refused (exit 4)."""
    from .conversion_gates import check_quick_states
    folder.mkdir(parents=True, exist_ok=True)
    at, state = max(60, frames - STATE_SETTLE - 60), folder / 'quick.rrstate'

    def continued():
        run(executable, folder, 'save', at + 1, script, '--save-state', str(state), '--save-at', str(at))
        run(executable, folder, 'load', STATE_SETTLE, script, '--load-state', str(state), ends_at=at + STATE_SETTLE)
        return Path(expected).read_text(encoding='ascii').splitlines()[1:], (folder / 'load.csv').read_text(encoding='ascii').splitlines()[1:]
    return check_quick_states(folder, state, machine='Philips CD-i', route='play', at=at, settle=STATE_SETTLE, continued=continued,
                              refused=lambda path: spawn_game(executable, folder, 1, '--load-state', str(path)).returncode == 4,
                              damaged=damaged_states, error=ConversionError)


def check_nvram(executable: Path, folder: Path, frames: int, script: Path, sha256: str) -> dict:
    """The battery memory beside the game, in fresh processes: no file is a blank memory, a valid file reaches the game, a damaged one is set aside whole and never
    blocks it, and what the play route leaves in the memory is there in the next process."""
    from .conversion_gates import cart_save_file, damaged_cart_saves, fnv64, require
    folder.mkdir(parents=True, exist_ok=True)

    def failure(text: str):
        return lambda: ConversionError(f'Philips CD-i battery memory: {text}')

    def start(name: str, path: Path) -> dict:
        return run(executable, folder, name, NVRAM_FRAMES, script, '--nvram', str(path))
    blank = f'{fnv64(bytes(NVRAM_BYTES)):016x}'
    first = start('nvram-none', folder / 'none.rrsram')
    require(first['nvram_start_hash'] == blank and not first['nvram_notice'], failure('without a file the game did not find a blank memory.'))
    memory = bytes(NVRAM_BYTES - 1) + b'\x5a'
    good, valid = cart_save_file(NVRAM_MAGIC, memory, sha256), folder / 'valid.rrsram'
    valid.write_bytes(good)
    loaded = start('nvram-valid', valid)
    require(loaded['nvram_start_hash'] == f'{fnv64(memory):016x}' and not loaded['nvram_notice'], failure('a valid file did not reach the game.'))
    damaged = damaged_cart_saves(good)
    for label, data in damaged.items():
        path = folder / f'damaged-{label}.rrsram'
        path.write_bytes(data)
        result = start(f'nvram-{label}', path)
        aside = path.with_name(path.name + '.unusable-1')
        require(result['nvram_notice'] == 1 and result['nvram_start_hash'] == blank, failure(f'a damaged file ({label}) was used.'))
        require(aside.is_file() and aside.read_bytes() == data, failure(f'a damaged file ({label}) was not kept as it was.'))
    route = folder / 'route.rrsram'
    played = run(executable, folder, 'nvram-route', frames, script, '--nvram', str(route))
    changed = played['nvram_hash'] != played['nvram_start_hash']
    require(route.exists() == changed, failure('the file does not follow what the game wrote on the play route.'))
    if changed:
        require(start('nvram-survived', route)['nvram_start_hash'] == played['nvram_hash'], failure('what was written did not survive into a fresh process.'))
    return {'play_route_wrote_memory': changed, 'written_memory_survives_a_fresh_process': changed or None, 'no_file_starts_blank': True,
            'valid_file_loaded': True, 'damaged_files_set_aside': sorted(damaged)}


# The tray is out and in again after about two seconds (a hundred fields, the player ROM's own pace). The reset comes after that and
# before the first press of PLAY (field 300), so nothing is pressed before it.
CHANGE_AT, RESET_AT, AFTER_RESET = 10, 280, 900


def check_disc_change(executable: Path, folder: Path, number: int) -> None:
    """In fresh processes. The change to disc `number` is made by the tray alone: out, the disc swapped, in, counted when the drive has
    closed on it, long before the reset. After a reset the game must then run, field for field, as one reset with that disc in the drive
    from the start. Both runs press nothing before the reset, and the reset of this check blanks the battery memory: the machine that
    follows it is a new one in both, so only the disc can set them apart."""
    folder.mkdir(parents=True, exist_ok=True)
    script = folder / 'play.txt'
    script.write_text(script_text(PLAY), encoding='ascii', newline='\n')

    def fields(name: str, tray_changes: int, *extra: str) -> list[str]:
        result = run(executable, folder, name, RESET_AT + AFTER_RESET, script, *extra, '--restart-at', str(RESET_AT), ends_at=AFTER_RESET)
        if result['disc'] != number or result['tray_changes'] != tray_changes:
            raise ConversionError(f'Philips CD-i: the change to disc {number} did not go through the tray (the drive holds disc '
                                  f'{result["disc"]} after {result["tray_changes"]} changes); existing export preserved.')
        return result['trace'].read_text(encoding='ascii').splitlines()[1 + RESET_AT:]
    started = fields(f'start-{number}', 0, '--start-disc', str(number))
    changed = fields(f'change-{number}', 1, '--change-disc', str(number), '--change-at', str(CHANGE_AT))
    if changed != started or len(changed) != AFTER_RESET:
        raise ConversionError(f'Philips CD-i: a reset after a change to disc {number} does not start that disc; existing export preserved.')


def played(identity: str, names: list[str]) -> set[tuple[int, ...]]:
    """The instructions the interpreter ran in the player's own game (F12), as steps to build: hints only, never recorded as seen by a route and never shared. A row that is
    not one whole instruction of this machine is left out."""
    from .feedback import records
    rows = set()
    for row in records('cdi', identity, FEEDBACK_KIND):
        words = tuple(int.from_bytes(row.data[at:at + 2], 'big') for at in range(0, len(row.data), 2))
        if not len(row.data) & 1 and not row.address and not row.auxiliary and names[words[0]] != 'op_illegal' and len(words) == cdi_codegen.words_of(words[0], names[words[0]]):
            rows.add(words)
    return rows


def read_handlers(executable: Path, target: Path) -> list[str]:
    from .conversion_common import check_exit, spawn
    check_exit(spawn([str(executable), '--handlers', str(target)], cwd=target.parent, timeout=120, capture_output=True, text=True),
               lambda result: ConversionError('The CD-i build did not list its instruction handlers.'))
    return cdi_codegen.read_handlers(target)


# ------------------------------------------------------------------ the conversion

def convert(path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None, passes=3, frames=3600, scan_level=None,
            standard_override=None, profile=None, cdi_player_rom=None, cdi_cartridge_rom=None,
            emit=print, **unused) -> Path:
    if not converter_available():
        raise ConversionError(NOT_YET)
    item = cdi.read_input(path)          # of a set of discs, all of them: `item.path` is the one the game starts from
    rom = cdi.player_rom(cdi_player_rom)
    if rom is None:
        raise ConversionError('The Philips CD-i needs your own player ROM (a CD-i 220 F2 or a CD-i 200): choose it in Options (a file, a ZIP or a folder; '
                              'it is checked by its hash and never shipped).')
    if profile is not None:
        raise ConversionError('CD-i discs are read from their content; TOML cartridge profiles do not apply.')
    if standard_override not in (None, 'auto', 'pal', 'ntsc'):
        raise ConversionError('The CD-i player is PAL or NTSC.')
    pal = standard_override != 'ntsc'
    started = time.perf_counter()
    from . import timings as stages
    from .conversion_common import resolve_scan_level
    from .conversion_gates import require, require_same_file
    from .delivery_evidence import deliver_packed, replay_packed, require_moving_picture, same_trace
    from .feedback import ingest
    from .library import atomic_json, entry_lock, file_sha256, library_root
    from .packing import refuse_compression
    from .paths import ROOT, games_directory
    from .systems.philips_cdi import PHILIPS_CDI
    from .toolchain import describe as toolchain_description
    level = resolve_scan_level(scan_level)
    title = title or item.title
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid CD-i game title.')
    output = Path(output or games_directory(system_id='cdi') / 'datas/reports' / item.sha256).resolve()
    output.mkdir(parents=True, exist_ok=True)
    feedback = ingest('cdi', item.sha256, output, emit=emit)
    field_count = max(1200, min(int(frames or 3600), 20000))
    # The cartridge, when the player's ROM of it is there and the disc holds MPEG: its boot moves the routes (CARTRIDGE_LATE).
    cartridge = cdi_rom.cartridge(cdi_cartridge_rom, cdi_player_rom)
    late = CARTRIDGE_LATE if cartridge is not None and cdi.holds_video(path, item.sha256) else 0
    plan = routes(item.disc_sha256, frames=field_count, level=level, late=late)
    # Each further disc the player can start from has a route of its own, started with it in the drive: its code is seen and compared too.
    starts = {}
    for number, (member, digest) in enumerate(zip(item.later, item.disc_digests[1:]), 2):
        if cdi.recognise(member) is True:
            name = f'disc-{number}'
            length = max(field_count, PLAY_FRAMES)
            plan.append((name, length + late, script_text(delayed(play_rows(length, int(digest[:8], 16)), late))))
            starts[name] = ('--start-disc', str(number))
    work, timings = ROOT / '.build' / 'cdi' / item.sha256[:12], {}
    suffix = '.exe' if os.name == 'nt' else ''
    with entry_lock(work, timeout=3600):
        checks, scripts = work / 'checks', {}
        shutil.rmtree(checks, ignore_errors=True)
        (checks / 'inputs').mkdir(parents=True)
        for name, _, text in plan:
            scripts[name] = checks / 'inputs' / (name + '.inputs')
            scripts[name].write_text(text, encoding='ascii', newline='\n')
        if item.discs > 1:
            emit(f'Philips CD-i: This game holds {item.discs} discs: change disc in play with « Change disc » (N); a reset starts the disc then in.')
        for number, name, why in item.left_out:
            emit(f'Philips CD-i: disc {number} of {item.discs + len(item.left_out)} is left out of the game ({name}): {why}.')
        emit(f'Philips CD-i: scan level {level}, routes ' + ', '.join(f'{name} ({count} fields)' for name, count, _ in plan) + '.')
        phase = time.perf_counter()
        pack = checks / 'disc.pack'
        discs = []
        try:
            discs.extend(cdi_disc.open_disc(member) for member in item.members)
            held = disc_pack.write_for_game(discs, pack, emit)
        except (disc_pack.PackError, cdi_disc.DiscError) as error:
            raise ConversionError(f'The CD-i disc cannot be read whole: {error}') from None
        finally:
            for disc in discs:
                disc.close()
        timings['disc'] = round(time.perf_counter() - phase, 3)
        emit(f'Philips CD-i: {held.describe()}')
        video = cdi_static.video_discs(pack)
        cartridge = cartridge if video else None
        if cartridge is not None:
            emit(f'Philips CD-i: This game holds MPEG video: it is built with the Digital Video cartridge ({cartridge.path.name}), which no real game has been played with yet.')
        elif video:
            emit('Philips CD-i: This game holds MPEG video: it needs the Digital Video cartridge, and no cartridge ROM was found (Options, Philips CD-i). Its films, or the whole game, will not play.')
        phase = time.perf_counter()
        presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover, 'online_cover': online_cover,
                        'boxart_dir': boxart_dir, 'emit': emit}
        checkout = cdi_engine.source(emit)
        cdi_engine.check_engine(checkout)
        emit('Philips CD-i: building the machine (everything interpreted, recording the instructions it runs).')
        with stages.phase('code_generation'):
            prepared = cdi_build.prepare_game(work, item, rom, title=title, pal=pal, checkout=checkout, presentation=presentation, cartridge=cartridge)
            written = cdi_build.write_steps(work, (), [''] * 65536)
        with stages.phase('compile'):
            observer = checks / ('observer' + suffix)
            shutil.copy2(cdi_build.build_game(work, emit), observer)
        timings['reference_build'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        reference, known, places = {}, set(), []
        names = read_handlers(observer, checks / 'handlers.txt')

        def learn(record: Path) -> None:
            known.update(row[:cdi_codegen.words_of(row[0], names[row[0]])] for row in cdi_codegen.read_seen(record))
        emit('Philips CD-i: fresh reference runs (every instruction interpreted).')
        with stages.phase('reference_runs'):
            reference.update(zip(scripts, side_by_side(plan, lambda row: run(
                observer, checks / 'reference', row[0], row[1], scripts[row[0]], '--reference', '--observe', str(checks / f'{row[0]}.seen'),
                '--places', str(checks / f'{row[0]}.places'), '--disc', str(pack), *starts.get(row[0], ())))))
        for name, _, _ in plan:
            learn(checks / f'{name}.seen')
            places += cdi_translate.read_places(checks / f'{name}.places')
            require(reference[name]['nonuniform_frames'] > 0, lambda: ConversionError(f'Philips CD-i {name}: no picture was produced.'))
            if name in starts:
                continue          # a further disc need not start a game on its own: what it shows is reported, not required
            require_moving_picture(route_liveness(reference[name]['trace']), lambda: ConversionError(
                f'Philips CD-i {name}: the picture never changed during the route; the game is stuck.'))
            stopped = stopped_at(reference[name]['trace'])
            require(stopped is None, lambda: ConversionError(f'Philips CD-i {name}: the machine stopped for good at field {stopped} of the route.'))
        timings['reference_runs'] = round(time.perf_counter() - phase, 3)
        with stages.phase('code_generation'):
            modules, static = cdi_static.read_modules(rom.data(), pack)
            candidates, more = cdi_static.candidates(modules, names)
            regions, translation = cdi_translate.plan(modules, places, names)
            static |= more
            hinted = played(item.sha256, names) - known - candidates
            candidates |= hinted
        emit(f'Philips CD-i: {len(known)} distinct instructions seen; {len(candidates - known)} more in the modules of the ROM and of the disc; {len(regions)} regions to translate.')
        attempts = max(1, min(int(passes or 1), 10))
        for attempt in range(attempts):
            stages.begin_pass(attempt + 1)
            phase = time.perf_counter()
            with stages.phase('code_generation'):
                written = cdi_build.write_steps(work, known | candidates, names, regions)
            emit(f'Philips CD-i: building the game with {written["translated"]["regions"]} translated regions and {written["steps"]} native steps (pass {attempt + 1}).')
            with stages.phase('compile'):
                executable = cdi_build.build_game(work, emit)
            timings[f'translate_and_build_{attempt + 1}'] = round(time.perf_counter() - phase, 3)
            phase, results = time.perf_counter(), {}
            before = len(known)
            with stages.phase('native_runs'):
                results.update(zip(scripts, side_by_side(plan, lambda row: run(
                    executable, checks / f'native-{attempt + 1}', row[0], row[1], scripts[row[0]], '--observe', str(checks / f'{row[0]}-{attempt + 1}.seen'),
                    '--disc', str(pack), *starts.get(row[0], ())))))
            for name, _, _ in plan:
                learn(checks / f'{name}-{attempt + 1}.seen')
                require_same_file(results[name]['trace'], reference[name]['trace'], lambda: ConversionError(
                    f'Philips CD-i {name}: native and reference CPU, RAM, picture and sound differ; existing export preserved.'))
            timings[f'routes_{attempt + 1}'] = round(time.perf_counter() - phase, 3)
            fallback = sum(result['interpreted_instructions'] for result in results.values())
            if not fallback or len(known) == before:
                break
        stages.end_passes()
        if fallback:
            emit(f'Philips CD-i: {fallback} interpreted instructions remain; they stay counted and reported.')
        if not any(result['nonzero_samples'] for result in results.values()):
            emit('Philips CD-i: no route produced sound (reported, not refused).')
        phase = time.perf_counter()
        game = checks / ('game-with-disc' + suffix)
        disc_pack.attach(executable, pack, game)
        refuse_compression(file_sha256(game), 'A CD-i game carries its disc after the program and is published as built.')
        packed = checks / ('packed-game' + suffix)
        delivered = deliver_packed(game, packed, 'Philips CD-i', emit)
        with stages.phase('packed_replays'):
            replayed = replay_packed(delivered, plan, lambda row: run(packed, checks / 'packed', row[0], row[1], scripts[row[0]], *starts.get(row[0], ())),
                                     same=lambda row, result: same_trace(result['trace'], reference[row[0]]['trace']),
                                     mismatch=lambda row: ConversionError(f'Philips CD-i {row[0]}: the delivered game differs from the reference.'),
                                     workers=core_budget.workers(len(plan), per_worker_mb=ROUTE_PEAK_MB))
        final = {row[0]: result for row, result in zip(plan, replayed)}
        timings['packed_replays'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        emit('Philips CD-i: checking F8/F9 and the battery memory in fresh processes, and refusing damaged files.')
        play = next(row for row in plan if row[0] == 'play')
        with stages.phase('state_checks'):
            states, nvram = side_by_side((lambda: check_states(packed, checks / 'states', play[1], scripts['play'], final['play']['trace']),
                                          lambda: check_nvram(packed, checks / 'nvram', play[1], scripts['play'], item.sha256)), lambda check: check())
        timings['state_checks'] = round(time.perf_counter() - phase, 3)
        if item.later:
            emit('Philips CD-i: checking that a change of disc followed by a reset starts the new disc.')
            phase = time.perf_counter()
            with stages.phase('state_checks'):
                for number in range(2, item.discs + 1):
                    check_disc_change(packed, checks / 'discs', number)
            timings['disc_change'] = round(time.perf_counter() - phase, 3)
    rows = []
    for name, count, text in plan:
        result = final[name]
        # Three counts, kept apart. `native_entries` is the common report's: what did not run on the interpreter, whichever way.
        translated, specialised, interpreted = (result[key] for key in ('translated_instructions', 'native_instructions', 'interpreted_instructions'))
        native = translated + specialised
        rows.append({'name': name, 'frames': count, 'translated_instructions': translated, 'specialised_instructions': specialised,
                     'native_entries': native, 'interpreted_opcodes': interpreted,
                     'interpreter_percent': round(100 * interpreted / max(1, native + interpreted), 6), 'reference_match': True,
                     **{key: result[key] for key in ('cpu_hash', 'ram_hash', 'image_hash', 'pcm_hash', 'nonzero_samples', 'nvram_hash', 'clocks')},
                     'liveness': route_liveness(result['trace']), 'trace_sha256': file_sha256(result['trace']),
                     'script_sha256': hashlib.sha256(text.encode('ascii')).hexdigest()})
    native_coverage = not any(row['interpreted_opcodes'] for row in rows)
    warnings = quiet_routes(rows)
    for text in warnings:
        emit(f'Philips CD-i: {text}.')
    player = rom.metadata() | {'kind': 'player'}
    report = {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
              'system': {'id': PHILIPS_CDI.id, 'name': PHILIPS_CDI.name, 'status': PHILIPS_CDI.status}, 'target': target_id(),
              'rom': item.metadata(), 'converted': True,
              # What the game asks of the player's machine that is not emulated: the window says it on the game's row.
              **({'missing_hardware': ['digital_video']} if video else {}),
              'disc': {'container': item.identity.container, 'title': item.identity.title, 'carried': 'appended to the executable and read in place', 'pack': held.metadata(),
                       **({'digital_video_discs': video} if video else {}),
                       **({'set': {'discs': item.discs, 'members': [member.name for member in item.members], 'change_disc': bool(item.later),
                                   'reset_starts_the_disc_in_the_drive': bool(item.later),
                                   'left_out': [{'disc': number, 'file': name, 'why': why} for number, name, why in item.left_out]}}
                          if item.later or item.left_out else {})},
              'firmware': {'player_rom': rom.metadata() | {'carried': 'embedded in the executable (resource 103); never shipped by Retro-Recomp'},
                           **({'digital_video_rom': {'name': cartridge.path.name, 'sha256': cartridge.sha256,
                                                     'carried': 'embedded in the executable (resource 104); never shipped by Retro-Recomp'}}
                              if cartridge is not None else {})},
              'bios': player,
              'compiler': {'engine': 'cdiPC (MIT)', 'engine_repository': cdi_engine.ENGINE_URL, 'engine_revision': cdi_engine.ENGINE_REV,
                           'native_cpu': 'two tiers, counted apart. Translated: the code the routes came to, CD-RTOS and the game alike, written in C by regions from the pinned machine\'s '
                                         'own semantics and run between two of its events. Specialised: one C function per distinct instruction, the body of the machine\'s own handler with all '
                                         'its words fixed. Both are found by the words in memory and compared with them each time they run'},
              'cdi_checks': {'translated_regions': {key: value for key, value in written['translated'].items() if key != 'files'} | translation,
                             'native_steps': written['steps'], 'instructions_seen': len(known), 'static_candidates': written['steps'] - len(known) - len(hinted - known), 'instructions_from_play': len(hinted), 'static_discovery': static,
                             'translation_units': len(written['files']), 'passes': attempt + 1,
                             'video_standard': 'pal' if pal else 'ntsc', 'digital_video_cartridge': 'present' if cartridge is not None else 'absent', 'start': 'a press on PLAY CD-I in the player\'s own menu'},
              'final_checks': rows, 'route_warnings': warnings,
              'native_validation': {'passed': True, **delivered.validation_fields(), 'reference_before_learning': True,
                                    'reference_kind': 'the same machine with every instruction on its interpreter', 'cpu_agreement': True, 'cpu_fidelity_validated': False,
                                    'independent_cpu_oracle': False, 'hardware_fidelity_validated': False, 'full_game_validated': False},
              'native_coverage': native_coverage,
              'video_model': {'standard': 'pal' if pal else 'ntsc', 'clock_hz': 15000000, 'clocks_per_line': 960},
              'audio_cpu': None, 'audio_model': {'kind': 'ADPCM and CD audio mixed by the machine', 'rate': 44100, 'channels': 2},
              'counter_unit': 'retired instructions', 'runtime_learning': False, 'runtime_feedback': feedback,
              'physical_latency_measured': False, 'latency_ms': None, 'hardware_accuracy_validated': False, 'full_game_validated': False,
              'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'compatibility': 'exact disc, player ROM, engine revision and machine sources',
                              'validation': states},
              'battery_memory': {'supported': True, 'bytes': NVRAM_BYTES, 'file': 'datas/saves/<game>-<disc>.rrsram', 'compatibility': 'exact disc; survives a rebuild',
                                 'model': 'the player\'s 8 KiB, without the clock\'s eight registers: the clock starts from the PC\'s date and time', 'validation': nvram},
              'artwork': prepared['artwork'], 'windows_metadata': prepared['windows_metadata'], 'executable': executable_name(title),
              'build_executable': str(game), 'toolchain': toolchain_description(), 'build_directory': str(work), **delivered.report_fields(),
              'scan_level': level, 'conversion_phases_seconds': timings, 'conversion_wall_seconds': round(time.perf_counter() - started, 3),
              'qualification_scope': {'controls': 'the pointing device and its two buttons, one player', 'universal_zero_fallback_claim': False}}
    write_report(output / 'conversion-report.json', report)
    summary = library_root('cdi') / item.sha256 / 'compilation.json'
    summary.parent.mkdir(parents=True, exist_ok=True)
    atomic_json(summary, {'schema': 1, 'title': title, 'system': 'cdi', 'game': item.sha256, 'rom_sha256': item.sha256, 'private_development_only': True,
                          'fresh_reference_passed': True, 'record': None, 'record_source': 'none yet: the CD-i records and shares no path'})
    emit(f'Philips CD-i: {title} ready ({"no interpreter on the routes played" if native_coverage else "interpreter fallback reported"}).')
    return game
