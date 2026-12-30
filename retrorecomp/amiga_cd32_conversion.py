"""Amiga CD32 and CDTV conversion (experimental: docs/AMIGA_CD32.md, docs/AMIGA_CDTV.md). Retro-Recomp's own code, MIT.

The same routes are played twice. First on a build without native code (every instruction on the interpreter of the machine's Core), which also records each
distinct instruction that ran, in the game and in the console's ROMs. Then on the build whose native code was written from that record and from what a sweep
of the memory reaches from it (`amiga_codegen`, the Amiga's generator): processor, memory, picture and sound must be the same on every frame. An
instruction without native code runs on the interpreter, counted and reported.

The game's own program runs, on the player's own ROMs, from the start of the console: nothing of it is replaced or changed. The delivered game is the last build
followed by the disc (`disc_pack`), whatever file it came in. The player's files are only read, and the memory read for the sweep is erased at the end.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import shutil
import time

from . import __version__, amiga_cd32, amiga_cd32_build, amiga_cd32_disc, amiga_cd32_rom, core_budget, disc_pack
from .core import ConversionError, executable_name
from .platforms import target_id
from .report_schema import write_report

UP, DOWN, LEFT, RIGHT, RED, BLUE, YELLOW, GREEN, FORWARD, REVERSE, PLAY = (1 << bit for bit in range(11))
MOUSE_STEP = 3                  # a frame, on the walk of a CDTV
REMOTE_KEYS = ((PLAY, 0x43), (YELLOW, 0x1D), (GREEN, 0x6C))       # Enter, 1, Play: raw codes
WALK_START = 700                # the console's own start, then the first files of the disc
PLAY_FRAMES = 4500              # ninety seconds: most titles are passed by then
LONG_ROUTES = {'quick': 0, 'standard': 0, 'extended': 1, 'thorough': 2}
LONG_FRAMES = 18000
FEEDBACK_KIND = 22              # the Amiga's number in native/runtime_feedback.h: the bytes at an instruction
ROUTE_PEAK_MB = 400             # core_budget: one run, its memory and the disc's
STATE_SETTLE = 600
RESTART_AT, RESTART_FRAMES = 900, 1200
SAVES_FRAMES = 60
ANSWERS_LESS = 20               # `acts_as`: a pad that shows this many times fewer new pictures than the mouse does nothing
OBSERVED_LIMIT = 1048576


# ------------------------------------------------------------------ the routes

def play_rows(frames: int, seed: int) -> list[tuple[int, int]]:
    """(frame, buttons held from then on): a walk of the first pad, the same for every disc but for its seed. It presses Red or Play to pass titles and menus, then
    moves in a direction with Red tapped or held, and now and then presses another button."""
    rows, state, frame = [], seed & 0x7FFFFFFF or 1, WALK_START
    while frame < frames - 200:
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        pick = state >> 8
        if frame < WALK_START + 1500 or not pick & 7:
            rows += [(frame, PLAY if pick >> 3 & 3 == 3 else RED), (frame + 8, 0)]
            frame += 60 + (pick >> 5) % 60
        elif pick & 7 == 1:
            rows += [(frame, (BLUE, YELLOW, GREEN, BLUE)[pick >> 3 & 3]), (frame + 10, 0)]
            frame += 40
        else:
            way = (RIGHT, LEFT, UP, DOWN, RIGHT, RIGHT | UP, LEFT | DOWN, RIGHT | DOWN)[pick >> 3 & 7]
            held = 20 + (pick >> 6) % 50
            rows += [(frame, way), (frame + 6, way | RED), (frame + 6 + held // 2, way), (frame + 6 + held, 0)]
            frame += held + 12
    return rows


def script_text(rows, remote: bool = False, *, mouse: bool = True, pad_too: bool = True) -> str:
    """'frame pad second' lines (native/amiga_cd32/cd32_game.cpp), followed for a console with a remote control (the CDTV) by 'dx dy buttons key': some of its titles listen to the joystick, others to
    the mouse, and its remote control is either, as its player sets it. The walk holds both, or the joystick alone without `mouse`; its other buttons are keys of the remote control.
    Without `pad_too`, the mouse alone and no key, on either console."""
    if not remote and pad_too:
        return ''.join(f'{frame} {pad} 0\n' for frame, pad in rows)
    lines = []
    for frame, pad in rows:
        dx, dy = (MOUSE_STEP * (bool(pad & more) - bool(pad & less)) for more, less in ((RIGHT, LEFT), (DOWN, UP)))
        key = next((code for button, code in REMOTE_KEYS if pad & button), -1) if pad_too else -1
        moved = (dx, dy, bool(pad & RED) + 2 * bool(pad & BLUE)) if mouse else (0, 0, 0)
        lines.append(' '.join(map(str, (frame, pad & (UP | DOWN | LEFT | RIGHT | RED | BLUE) if pad_too else 0, 0, *moved, key))) + '\n')
    return ''.join(lines)


def routes(identity: str, *, frames: int, level: str, remote: bool = False) -> list[tuple[str, int, str]]:
    """(name, frames, script): `play`; but at the quick level, `attract` (nothing touched) and, with a remote control (the CDTV), `joystick` (`play` without the mouse: Tie Break
    stays on a black screen when the mouse clicks while it starts), or without one (the CD32) `mouse`, that one alone (few discs are made for it: `acts_as`); then the long routes of the extended and thorough levels."""
    seed, play = int(identity[:8], 16), max(frames, PLAY_FRAMES)
    rows = [('play', play, script_text(play_rows(play, seed), remote))]
    if level != 'quick':
        rows.append(('attract', frames, ''))
        if remote:
            rows.append(('joystick', play, script_text(play_rows(play, seed), remote, mouse=False)))
        else:
            rows.append(('mouse', play, script_text(play_rows(play, seed), pad_too=False)))
    for index in range(LONG_ROUTES[level]):
        rows.append((f'long-{index + 1}', LONG_FRAMES, script_text(play_rows(LONG_FRAMES, seed + 7919 * (index + 1)), remote)))
    return rows


# ------------------------------------------------------------------ the runs

def spawn_game(executable: Path, folder: Path, frames: int, *extra, env: dict | None = None):
    from .conversion_common import spawn
    return spawn([executable, '--headless', '--frames', frames, *extra], cwd=folder, timeout=max(600, frames), env=env, capture_output=True, text=True)


def run(executable: Path, folder: Path, name: str, frames: int, script: Path, *extra, ends_at: int | None = None, env: dict | None = None) -> dict:
    """One route on a build: its report, with the path of its per-frame trace."""
    from .conversion_common import check_exit
    folder.mkdir(parents=True, exist_ok=True)
    report, trace = folder / (name + '.json'), folder / (name + '.csv')

    def failure(result):
        detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ['no output']
        return ConversionError(f'The {name} run failed ({result.returncode}): {detail[0]}')
    check_exit(spawn_game(executable, folder, frames, '--script', script, '--trace', trace, '--report', report, *extra, env=env), failure)
    result = json.loads(report.read_text(encoding='utf-8'))
    if result['frames'] != (frames if ends_at is None else ends_at) or result['save_failed']:
        raise ConversionError(f'The {name} run ended early or could not save its state.')
    return {**result, 'trace': trace}


def side_by_side(rows, replay) -> list:
    """Independent runs, as many at once as the PC's budget gives now, their results in the order of `rows`."""
    from .delivery_evidence import replay_routes
    rows = list(rows)
    return replay_routes(rows, replay, workers=core_budget.workers(len(rows), per_worker_mb=ROUTE_PEAK_MB))


def trace_rows(trace: Path):
    from .delivery_evidence import FrameRow
    for line in Path(trace).read_text(encoding='ascii').splitlines()[1:]:
        frame, cpu, ram, image, sound, audible = line.split(',')
        yield FrameRow(int(frame), image, sound=sound, audible=audible == '1', ram=ram, pc=cpu)


def route_liveness(trace: Path) -> dict:
    from .delivery_evidence import liveness_summary, report_fields
    return report_fields(liveness_summary(trace_rows(trace)), {key: key for key in (
        'frames', 'distinct_pictures', 'picture_changes', 'last_picture_change_frame', 'audible_frames', 'last_audible_frame')})


def acts_as(console, traces: dict[str, Path]) -> dict:
    """What player 1's pad is when the game is first played (`acts_as`: joystick, mouse or both), from the pictures of each route that `attract`, nothing touched, never shows, up
    to its end. The CDTV: both, as its remote control is either, but the joystick alone where the mouse holds the game back, and the mouse alone where nothing else is
    heard. The CD32: the joystick, whose games read the mouse's port as a second pad; the mouse where the pad does nothing and the mouse does. `sure` is
    false when neither did anything: the game says then where the choice is."""
    usual = 'both' if console.remote else 'joystick'
    if 'attract' not in traces:
        return {'acts_as': usual, 'sure': True, 'answers': None}
    pictures = {name: [row.picture for row in trace_rows(trace)] for name, trace in traces.items() if name in ('play', 'attract', 'joystick', 'mouse')}
    end, still = len(pictures['attract']), set(pictures.pop('attract'))
    answers = {name: len(set(rows[:end]) - still) for name, rows in pictures.items()}
    pad, mouse = (answers['joystick'], answers['play']) if console.remote else (answers['play'], answers['mouse'])
    if mouse and pad * ANSWERS_LESS < mouse:
        return {'acts_as': 'mouse', 'sure': True, 'answers': answers}
    if console.remote and mouse * 2 < pad:
        return {'acts_as': 'joystick', 'sure': True, 'answers': answers}
    return {'acts_as': usual, 'sure': bool(pad or mouse), 'answers': answers}


# ------------------------------------------------------------------ what the runs saw

def read_observations(console, paths) -> list[tuple[int, str]]:
    """The (address, words) of these observation files, each checked against the machine's memory, one window kept for each instruction (the words after it are
    data or the next one)."""
    from .m68k_media_knowledge import exact
    from .m68k_media_knowledge import MC68000
    from .m68020_lengths import MC68EC020
    observed, isa = console.profile.observed_code, MC68000 if console.cpu == '68000' else MC68EC020
    samples: dict[tuple[int, str], str] = {}
    for path in paths:
        for line in Path(path).read_text(encoding='ascii').splitlines():
            address, words = line.split()
            pc = int(address, 16)
            observed.check_sample(pc, words)
            key = (pc, exact(words[:2 * isa.longest], isa) or words)
            if key not in samples or words < samples[key]:
                samples[key] = words
        if len(samples) > OBSERVED_LIMIT:
            raise ConversionError('A run executed more distinct instructions than a conversion can hold.')
    return sorted((pc, words) for (pc, _), words in samples.items())


def read_memory(path: Path) -> list[tuple[int, bytes]]:
    """The chip RAM at the end of a run (`Machine::write_memory`): an address and a size, big-endian, then the bytes."""
    data = Path(path).read_bytes()
    return [(int.from_bytes(data[:4], 'big'), data[8:8 + int.from_bytes(data[4:8], 'big')])]


class VAmiga:
    """What a conversion asks of the core it is made for: here the primary one's answers, vAmiga's. RR-Chips has its own (amiga_cd32_chips.Chips)."""
    id = amiga_cd32_build.VAMIGA
    sources = (amiga_cd32_build.MACHINE,)           # its own files of ours, for a quick state's
    folder = record_suffix = ''                     # what its work folder and its play records are named with: nothing

    def __init__(self, console):
        self.console = console

    def ingest(self, identity: str, output: Path, emit) -> dict:
        """The player's own records of this game, taken in: what the report says of them."""
        from .feedback import ingest
        return ingest(self.console.system, identity, output, emit=emit)

    def records(self, identity: str, kind: int) -> list:
        from .feedback import records
        return records(self.console.system, identity, kind)

    def notices(self) -> str:
        from .notices import notice_text
        return notice_text(self.console.system)

    def compared(self, plan, *, checks: Path, game: Path, reference, scripts: dict, emit) -> dict | None:
        """The delivered game's routes against another core: none, vAmiga is the one the others are compared with. `reference()`: vAmiga's own player, built."""
        return None

    def completed(self, report: dict, compared: dict | None) -> dict:
        return report


def played(engine: VAmiga, identity: str) -> list[tuple[int, str]]:
    """The instructions the interpreter ran in the player's own game (F12): hints, native code to build, never recorded as seen by a route and never shared."""
    console, found = engine.console, set()
    for row in engine.records(identity, FEEDBACK_KIND):
        try:
            console.profile.observed_code.check_sample(row.address, row.data.hex())
        except ValueError:
            continue
        found.add((row.address, row.data.hex()))
    return sorted(found)


def hardware_devices(console, blitter_shapes: int) -> list[dict]:
    """The chips of the machine in the common report: none is a processor of its own, none has a count or a fallback."""
    drive = {'by': 'Retro-Recomp', 'sound': 'the disc\'s samples on the console\'s clock, brought to 48,000 a second and added to Paula\'s',
             'times': 'modelled, never compared with a console'}
    if console.remote:
        board = [{'id': 'cd_drive', 'kind': 'audio_unit', 'mode': 'emulated', 'details': {**drive, 'board': 'the DMA controller, the 6525 and the CR-511 drive, rewritten from MAME (licenses/mame-cdtv.md)'}}]
    else:
        board = [{'id': 'akiko', 'kind': 'video_unit', 'mode': 'emulated',
                  'details': {'by': 'Retro-Recomp', 'is': 'the chunky-to-planar converter, the memory of the saves and the drive\'s controller, rewritten from CopperScreen (licenses/copperscreen.md)'}},
                 {'id': 'cd_drive', 'kind': 'audio_unit', 'mode': 'emulated', 'details': drive}]
    return [{'id': 'blitter', 'kind': 'video_unit', 'mode': 'copy blits of the shapes seen: specialised routines; line blits and other shapes: emulated',
             'details': {'by': 'vAmiga', 'shapes_with_a_routine': blitter_shapes}},
            {'id': 'agnus_copper', 'kind': 'video_unit', 'mode': 'emulated', 'details': {'by': 'vAmiga', 'copper': 'not compiled'}},
            {'id': 'denise', 'kind': 'video_unit', 'mode': 'emulated', 'details': {'by': 'vAmiga'}},
            {'id': 'paula', 'kind': 'audio_unit', 'mode': 'emulated', 'details': {'by': 'vAmiga'}},
            *board]


def generate(console, project: Path, samples: list, opcodes: Path, images: list, blitter: list[dict], hints: list) -> dict:
    """The native code of these observations, of what a sweep reaches from them in these memories and of the blits these runs made."""
    from . import amiga_codegen, m68k_observed
    observed = console.profile.observed_code
    amiga_codegen.load_opcode_map(opcodes)
    project.mkdir(parents=True, exist_ok=True)
    m68k_observed.write_step_semantics(project, observed.load_bodies(None), observed.prefix, lambda text: text)
    cut: dict = {}
    swept = amiga_codegen.sweep(samples, images, observed=observed, cut=cut)
    return {**amiga_codegen.write_steps(project, samples, observed=observed, swept=swept, learned=hints,
                                        shapes=amiga_codegen.blit_shapes([{'blitter': row} for row in blitter])), 'sweep_cut': cut}


# ------------------------------------------------------------------ the checks of the delivered file

def check_states(console, executable: Path, folder: Path, frames: int, script: Path, expected: Path) -> dict:
    """F8 on a frame of the play route, F9 in a fresh process: the timeline goes on the same; every damaged state is refused (exit 4)."""
    from .console16_states import damaged_states
    from .conversion_gates import check_quick_states
    folder.mkdir(parents=True, exist_ok=True)
    at, state = frames - STATE_SETTLE - 60, folder / 'quick.rrstate'

    def rows(path: Path) -> list[str]:
        return path.read_text(encoding='ascii').splitlines()[1:]

    def continued():
        run(executable, folder, 'save', at + 1, script, '--save-state', state, '--save-at', at)
        run(executable, folder, 'load', STATE_SETTLE, script, '--load-state', state, ends_at=at + STATE_SETTLE)
        return rows(expected), rows(folder / 'load.csv')
    return check_quick_states(folder, state, machine=console.name, route='play', at=at, settle=STATE_SETTLE, continued=continued,
                              refused=lambda path: spawn_game(executable, folder, 1, '--load-state', path).returncode == 4,
                              damaged=damaged_states, error=ConversionError)


def check_restart(executable: Path, folder: Path, script: Path) -> dict:
    """The console switched off and on in the middle of the play route is the run of a fresh start. A restart keeps the saves, and the console's own ROM writes in a
    blank memory when it first starts: so the fresh start is given the memory as it stood when the other was restarted."""
    from .conversion_gates import require
    kept = folder / 'kept.rrsram'
    kept.unlink(missing_ok=True)
    before = run(executable, folder, 'before', RESTART_AT, script, '--nvram', kept)
    fresh = run(executable, folder, 'fresh', RESTART_FRAMES, script, '--nvram', kept)
    require(fresh['nvram_start_hash'] == before['nvram_hash'], lambda: ConversionError('The saves of a restart did not reach a fresh start.'))
    again = run(executable, folder, 'restart', RESTART_AT + RESTART_FRAMES, script, '--restart-at', RESTART_AT, ends_at=RESTART_FRAMES)

    def rows(result: dict) -> list[str]:
        return result['trace'].read_text(encoding='ascii').splitlines()[1:]
    require(rows(again)[RESTART_AT:] == rows(fresh), lambda: ConversionError('A restart is not the run of a fresh start.'))
    return {'at': RESTART_AT, 'frames': RESTART_FRAMES, 'goes_on': True, 'same_as_a_fresh_start': True,
            'saves_written_before': before['nvram_hash'] != before['nvram_start_hash']}


def check_saves(console, executable: Path, folder: Path, frames: int, script: Path, sha256: str) -> dict:
    """The console's memory for saves, a file beside the game, in fresh processes: no file is a blank memory, a valid file reaches the game, a damaged one is set
    aside whole and stops nothing, and what the play route wrote is there in the next process."""
    from .conversion_gates import cart_save_file, damaged_cart_saves, fnv64, require
    folder.mkdir(parents=True, exist_ok=True)

    def failure(text: str):
        return lambda: ConversionError(f'{console.name} saves: {text}')

    def start(name: str, path: Path) -> dict:
        return run(executable, folder, 'saves-' + name, SAVES_FRAMES, script, '--nvram', path)
    none = start('none', folder / 'none.rrsram')
    blank = none['nvram_start_hash']
    require(not none['nvram_notice'], failure('a missing file was announced as damaged.'))
    memory = bytes(console.saves_bytes - 1) + b'\x5a'
    good, valid = cart_save_file(console.saves_magic, memory, sha256), folder / 'valid.rrsram'
    valid.write_bytes(good)
    loaded = start('valid', valid)
    require(loaded['nvram_start_hash'] == f'{fnv64(memory):016x}' and not loaded['nvram_notice'], failure('a valid file did not reach the game.'))
    damaged = damaged_cart_saves(good)
    for label, data in damaged.items():
        path = folder / f'damaged-{label}.rrsram'
        path.write_bytes(data)
        result, aside = start(label, path), path.with_name(path.name + '.unusable-1')
        require(result['nvram_notice'] == 1 and result['nvram_start_hash'] == blank, failure(f'a damaged file ({label}) was used.'))
        require(aside.is_file() and aside.read_bytes() == data, failure(f'a damaged file ({label}) was not kept as it was.'))
    route = folder / 'route.rrsram'
    result = run(executable, folder, 'saves-route', frames, script, '--nvram', route)
    changed = result['nvram_hash'] != result['nvram_start_hash']
    require(route.exists() == changed, failure('the file does not follow what the game wrote on the play route.'))
    if changed:
        require(start('survived', route)['nvram_start_hash'] == result['nvram_hash'], failure('what was written did not survive into a fresh process.'))
    return {'play_route_wrote_memory': changed, 'written_memory_survives_a_fresh_process': changed or None, 'no_file_starts_blank': True,
            'valid_file_loaded': True, 'damaged_files_set_aside': sorted(damaged)}


# ------------------------------------------------------------------ the conversion

def convert(path, *, system='cd32', title=None, output=None, cover=None, use_cover=True, online_cover=True, boxart_dir=None, frames=3000, scan_level=None,
            standard_override=None, amiga_kickstart=None, emit=print, engine: VAmiga | None = None, **unused) -> Path:
    console = amiga_cd32_build.CONSOLES[system]
    engine = engine or VAmiga(console)
    if not amiga_cd32_build.converter_available(console):
        raise ConversionError(f'The {console.name} converter files are missing from this installation.')
    if standard_override not in (None, 'auto', 'native', 'pal', 'ntsc'):
        raise ConversionError(f'The {console.name} is PAL or NTSC.')
    ntsc = standard_override == 'ntsc'
    item = amiga_cd32.read_input(path, system)
    try:
        roms = amiga_cd32_rom.chosen(amiga_kickstart, system)
    except amiga_cd32_rom.RomsMissing as error:
        raise ConversionError(f'{error} In Options, set « {console.name} ROMs » to the folder that holds them, or to one file with both; they are checked and never shared.') from None
    title = title or item.title
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError(f'Invalid {console.name} game title.')
    started = time.perf_counter()
    from . import timings as stages
    from .conversion_common import resolve_scan_level
    from .conversion_gates import require, require_same_file
    from .delivery_evidence import deliver_packed, replay_packed, require_moving_picture, same_trace
    from .library import entry_lock, file_sha256
    from .packing import refuse_compression
    from .paths import ROOT, games_directory
    from .toolchain import describe as toolchain_description
    level = resolve_scan_level(scan_level)
    output = Path(output or games_directory(system_id=system) / 'datas/reports' / item.sha256).resolve()
    output.mkdir(parents=True, exist_ok=True)
    feedback = engine.ingest(item.sha256, output, emit)
    plan = routes(item.sha256, frames=max(1500, min(int(frames or 3000), 20000)), level=level, remote=console.remote)
    play_frames = plan[0][1]
    base = ROOT / '.build' / system
    work, timings, suffix = base / (item.sha256[:12] + engine.folder), {}, '.exe' if os.name == 'nt' else ''

    def timed(name: str, since: float) -> float:
        timings[name] = round(time.perf_counter() - since, 3)
        return time.perf_counter()
    with entry_lock(work, timeout=3600):
        checks, scripts = work / 'checks', {}
        shutil.rmtree(checks, ignore_errors=True)
        (checks / 'inputs').mkdir(parents=True)
        for name, _, text in plan:
            scripts[name] = checks / 'inputs' / (name + '.txt')
            scripts[name].write_text(text, encoding='ascii', newline='\n')
        emit(f'{console.name}: scan level {level}, routes ' + ', '.join(f'{name} ({count} frames)' for name, count, _ in plan) + '.')
        phase, pack = time.perf_counter(), checks / 'disc.pack'
        try:
            disc = amiga_cd32_disc.open_disc(item.path)
            try:
                held = disc_pack.write_for_game([disc], pack, emit)
            finally:
                disc.close()
        except (disc_pack.PackError, amiga_cd32_disc.DiscError) as error:
            raise ConversionError(f'The {console.name} disc cannot be read whole: {error}') from None
        emit(f'{console.name}: {held.describe()}')
        phase = timed('disc', phase)
        with stages.phase('compile'):
            shared = amiga_cd32_build.shared_machine(ROOT / '.build/cd32/machine', emit)
        phase = timed('machine_build', phase)
        presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover, 'online_cover': online_cover,
                        'boxart_dir': boxart_dir, 'emit': emit}
        prepared = amiga_cd32_build.payload(console, work / 'payload', item, roms, title=title, ntsc=ntsc, presentation=presentation, engine=engine)
        with stages.phase('compile'):
            observer = checks / ('observer' + suffix)
            shutil.copy2(amiga_cd32_build.game(console, work / 'observer', shared, work / 'payload', emit=emit, core=engine.id), observer)
        phase = timed('reference_build', phase)
        emit(f'{console.name}: fresh reference runs (every instruction interpreted).')
        seen = checks / 'seen'
        seen.mkdir()
        with stages.phase('reference_runs'):
            reference = dict(zip(scripts, side_by_side(plan, lambda row: run(
                observer, checks / 'reference', row[0], row[1], scripts[row[0]], '--reference', '--disc', pack, '--observe', seen / f'{row[0]}.txt',
                '--memory', seen / f'{row[0]}.memory', '--blitter', seen / f'{row[0]}.json'))))
        for name, result in reference.items():
            require(result['lit_frames'] > 0, lambda: ConversionError(f'{console.name} {name}: no picture was produced.'))
        require_moving_picture(route_liveness(reference['play']['trace']), lambda: ConversionError(
            f'{console.name}: the picture never changed during the play route; the game is stuck.'))
        controls = acts_as(console, {name: result['trace'] for name, result in reference.items()})
        amiga_cd32_build.pad_config(work / 'payload', controls)
        emit(f"{console.name}: player 1's pad is " + {'joystick': 'the joystick', 'mouse': 'the mouse', 'both': 'the joystick and the mouse'}[controls['acts_as']] + ' at first.')
        phase = timed('reference_runs', phase)
        with stages.phase('code_generation'):
            samples = read_observations(console, (seen / f'{name}.txt' for name in scripts))
            hints = played(engine, item.sha256)
            generation = generate(console, work / 'native', samples, shared['opcodes-' + console.cpu], [read_memory(seen / f'{name}.memory') for name in scripts],
                                  [json.loads((seen / f'{name}.json').read_text(encoding='ascii')) for name in scripts], hints)
        shutil.rmtree(seen)             # the game's memory and words: read for the native code, not kept
        emit(f'{console.name}: {generation["instructions"]} instructions seen and {generation["swept_instructions"]} more reached by the sweep, in '
             f'{generation["forms"]} forms of native code; compiling the game.')
        phase = timed('code_generation', phase)
        with stages.phase('compile'):
            executable = amiga_cd32_build.game(console, work / 'game', shared, work / 'payload', work / 'native', emit, engine.id)
        phase = timed('native_build', phase)
        with stages.phase('native_runs'):
            native = dict(zip(scripts, side_by_side(plan, lambda row: run(
                executable, checks / 'native', row[0], row[1], scripts[row[0]], '--disc', pack))))
        for name, result in native.items():
            require_same_file(result['trace'], reference[name]['trace'], lambda: ConversionError(
                f'{console.name} {name}: native and reference processor, memory, picture and sound differ; existing export preserved.'))
        phase = timed('native_runs', phase)
        fallback = sum(result['game_interpreted'] + result['rom_interpreted'] for result in native.values())
        if fallback:
            emit(f'{console.name}: {fallback} interpreted instructions remain; they stay counted and reported.')
        if not any(result['audible_frames'] for result in native.values()):
            emit(f'{console.name}: no route produced sound (reported, not refused).')
        game = checks / ('game-with-disc' + suffix)
        disc_pack.attach(executable, pack, game)
        refuse_compression(file_sha256(game), f'{console.name}: a game carries its disc after the program and is published as built.')
        packed = checks / ('packed-game' + suffix)
        delivered = deliver_packed(game, packed, console.name, emit)
        with stages.phase('packed_replays'):
            replayed = replay_packed(delivered, plan, lambda row: run(packed, checks / 'packed', row[0], row[1], scripts[row[0]]),
                                     same=lambda row, result: same_trace(result['trace'], reference[row[0]]['trace']),
                                     mismatch=lambda row: ConversionError(f'{console.name} {row[0]}: the delivered game differs from the reference.'),
                                     workers=core_budget.workers(len(plan), per_worker_mb=ROUTE_PEAK_MB))
        final = dict(zip(scripts, replayed))
        phase = timed('packed_replays', phase)
        emit(f'{console.name}: checking F8/F9, the restart and the saves in fresh processes, and refusing damaged files.')
        with stages.phase('state_checks'):
            states, restart, saves = side_by_side((lambda: check_states(console, packed, checks / 'states', play_frames, scripts['play'], final['play']['trace']),
                                          lambda: check_restart(packed, checks / 'restart', scripts['play']),
                                          lambda: check_saves(console, packed, checks / 'saves', play_frames, scripts['play'], item.sha256)), lambda check: check())
        phase = timed('state_checks', phase)
        compared = engine.compared(plan, checks=checks, game=packed, scripts=scripts, emit=emit,
                                   reference=lambda: amiga_cd32_build.game(console, work / 'vamiga', shared, work / 'payload', emit=emit))
        timed('core_comparison', phase)
    rows = []
    for name, count, text in plan:
        result = final[name]
        ran, interpreted = (result['game_' + kind] + result['rom_' + kind] for kind in ('native', 'interpreted'))
        rows.append({'name': name, 'frames': count, 'native_entries': ran, 'native_translated': result['translated'], 'native_moira_specialised': ran - result['translated'],
                     'native_swept': result['swept'], 'interpreted_opcodes': interpreted, 'interpreter_percent': round(100 * interpreted / max(1, ran + interpreted), 6),
                     'game_native': result['game_native'], 'game_interpreted': result['game_interpreted'], 'rom_native': result['rom_native'],
                     'rom_interpreted': result['rom_interpreted'], 'reference_match': True, 'packed_reference_match': True,
                     'liveness': route_liveness(result['trace']), 'trace_sha256': file_sha256(result['trace']),
                     'script_sha256': hashlib.sha256(text.encode('ascii')).hexdigest()})
    native_coverage = not any(row['interpreted_opcodes'] for row in rows)
    standard = 'ntsc' if ntsc else 'pal'
    report = {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
              'system': {'id': system, 'name': console.name, 'status': console.profile.status}, 'target': target_id(), 'rom': item.metadata(), 'converted': True,
              'private_development_only': False,
              'disc': {'carried': 'appended to the executable and read in place', 'pack': held.metadata()},
              'firmware': {'kickstart_sha256': hashlib.sha256(roms.kickstart).hexdigest(), 'extended_sha256': hashlib.sha256(roms.extended).hexdigest(),
                           'carried': 'the player\'s own, embedded in the player\'s executable (resources 103 and 104); never shipped by Retro-Recomp'},
              'machine': {'model': console.machine, 'reference': console.reference},
              'native_code_is': "Moira's code specialised for each opcode, or translated C for the forms the translator knows (final_checks.native_translated)",
              console.profile.report_shape.marker: {'instructions_seen': len(samples), 'instructions_from_play': len(hints), 'generation': generation, 'video_standard': standard},
              'final_checks': rows, 'native_coverage': native_coverage,
              'native_validation': {'passed': True, **delivered.validation_fields(), 'reference_before_learning': True,
                                    'reference_kind': 'the same machine with every instruction on its interpreter', 'cpu_agreement': True, 'cpu_fidelity_validated': False,
                                    'independent_cpu_oracle': False, 'hardware_fidelity_validated': False, 'full_game_validated': False},
              'video_model': {'standard': standard}, 'audio_cpu': None, 'audio_model': {'kind': 'Paula and the CD\'s sound, mixed', 'rate': 48000, 'channels': 2},
              'hardware_devices': hardware_devices(console, generation['blitter_shapes']),
              'counter_unit': 'retired instructions', 'runtime_learning': False, 'runtime_feedback': feedback,
              'physical_latency_measured': False, 'latency_ms': None, 'hardware_accuracy_validated': False, 'full_game_validated': False,
              'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'compatibility': 'exact disc, ROMs, machine sources and target', 'validation': states},
              'battery_memory': {'supported': True, 'bytes': console.saves_bytes, 'file': 'datas/saves/<game>-<disc>.rrsram', 'compatibility': 'exact disc; survives a rebuild',
                                 'validation': saves},
              'restart': {'supported': True, 'validation': restart}, 'controls': controls,
              **prepared, 'executable': executable_name(title), 'build_executable': str(game), 'toolchain': toolchain_description(), 'build_directory': str(work),
              **delivered.report_fields(), 'scan_level': level, 'conversion_phases_seconds': timings,
              'conversion_wall_seconds': round(time.perf_counter() - started, 3),
              'qualification_scope': {'controls': 'bounded scripts: ' + ('the joystick with and without the mouse, three keys of the remote control' if console.remote else 'the first pad'), 'universal_zero_fallback_claim': False}}
    report = engine.completed(report, compared)
    write_report(output / 'conversion-report.json', report)
    emit(f'{console.name}: {title} ready ({"no interpreter on the routes played" if native_coverage else "interpreter fallback reported"}).')
    return game
