"""PlayStation conversion (experimental since 1.7.1; docs/PLAYSTATION.md). Retro-Recomp's own code, MIT.

The game executable is the Beetle PSX machine with the player's BIOS embedded (OpenBIOS when he gave none) and his disc
appended. The conversion first builds the observing machine (the interpreter alone, recording the R3000A code it runs) and plays
its routes on it: those runs are the reference. From the code they ran it writes the game's native steps (retrorecomp/psx_native.py:
the interpreter's handler bodies with each instruction word constant, its timing kept, the fetched word as guard), builds the game
with them, and plays every route again on the executable that is published (the disc inside it): each frame's picture, sound,
RAM and CPU state (registers, COP0, GTE) must be the reference's. The instructions the steps do not hold run on the interpreter
and are counted, each by address with its reason. It then checks F8/F9
in a fresh process and the refusal of a damaged state, and writes the report. A game that carries its disc after the program is
published as built: UPX would move the data the program reads.

An installation without the machine's files (`PLAYSTATION.available()`) refuses a conversion with `NOT_YET`. Nothing is written
beside the player's disc.
"""
from __future__ import annotations

from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import shutil
import time

from . import __version__
from .core import ConversionError
from .platforms import target_id
from .report_schema import write_report

NOT_YET = 'The PlayStation converter files are missing from this installation.'
STATE_SETTLE = 600              # frames continued after a quick state is loaded
LONG_ROUTES = {'quick': 0, 'standard': 0, 'extended': 1, 'thorough': 2}
LONG_FRAMES = 18000
# One headless run's memory, with a margin. Measured on 3 December 2026 on Strider and Ape Escape (3600, 3900 and 18000 frames): 66 MB of
# working set and 77 MB committed for the observed reference run, 65 and 53 MB for the native one, the same on the long route.
ROUTE_PEAK_MB = 128
BOOT_FRAMES = 1500              # the BIOS boot (logo and licence screen) before a disc's own code shows anything
LIVENESS_FIELDS = {'frames': 'frames', 'distinct_pictures': 'distinct_pictures', 'picture_changes': 'picture_changes',
                   'last_picture_change_frame': 'last_picture_change_frame', 'audible_frames': 'audible_frames',
                   'last_audible_frame': 'last_audible_frame'}
# The session's pad bits (native/psx_machine/psx_session.h): B = Cross, A = Circle.
CROSS, START, UP, DOWN, LEFT, RIGHT, CIRCLE = 0x001, 0x008, 0x010, 0x020, 0x040, 0x080, 0x100


def _script(rows) -> str:
    """'frame p1 p2' lines (hex pad words), each held from its frame on (native/psx_machine/psx_main.c)."""
    return ''.join(f'{frame} {p1:04x} {p2:04x}\n' for frame, p1, p2 in rows) or '0 0000 0000\n'


MENU_PERIOD = 900               # frames between two menu pushes of the walk


def play_rows(frames: int, seed: int) -> list:
    """Start and Cross pressed through the title screens once the BIOS has booted, then a deterministic walk: a held
    direction changing every second or so, with Cross and Circle tapped, or with Cross held (to accelerate, to run). Every
    MENU_PERIOD frames the walk pushes through a menu: Start twice, then Cross twice. In play the two Starts are a pause and
    its release; on a title, a name entry or a menu that the first screens did not get past (a title that comes late, a
    demo that loops), they are the steps a player takes. Nothing in it answers one game."""
    rows = []
    for at in range(BOOT_FRAMES, min(frames, BOOT_FRAMES + 1200), 240):
        rows += [(at, START, 0), (at + 8, 0, 0), (at + 120, CROSS, 0), (at + 128, 0, 0)]
    state = seed & 0xFFFFFFFF or 1
    directions = (RIGHT, RIGHT | UP, RIGHT | DOWN, LEFT, UP, DOWN, RIGHT)
    frame = BOOT_FRAMES + 1200
    menu = frame + MENU_PERIOD // 2
    while frame < frames:
        if frame >= menu:
            for offset, button in ((0, START), (40, START), (80, CROSS), (120, CROSS)):
                rows += [(frame + offset, button, 0), (frame + offset + 6, 0, 0)]
            frame += 160
            menu += MENU_PERIOD
            continue
        state = (state * 1103515245 + 12345) & 0x7FFFFFFF
        held = directions[state % len(directions)]
        span = 30 + (state >> 8) % 60
        if (state >> 20) & 1:
            rows.append((frame, held | CROSS, 0))
        else:
            for tap in range(0, span - 4, 12):
                button = CROSS if (state >> (tap % 7)) & 1 else CIRCLE
                rows += [(frame + tap, held | button, 0), (frame + tap + 4, held, 0)]
        frame += span
    rows = [row for row in rows if row[0] < frames]
    assert all(a[0] <= b[0] for a, b in zip(rows, rows[1:])), 'route frames must not go back'
    return rows


# What the routes of a disc are known to stop on before play, by the disc's SHA-256: words about a game, never its bytes, read on
# the captures of a panel and carried into the report's `route_warnings` (gate G9 names each panel disc whose routes do not reach
# play, with its reason). It changes nothing a conversion does: no route is chosen from it.
ROUTE_STOPS = {
    '229817221df105882cc2fc23fa20ec60747b21d5c878e106ad0617d5bf3640ad':
        'Metal Gear Solid: the routes pass its title, its menu and its level select, and the game goes back to its title '
        'screen; the 18,000-frame route never starts a mission',
    'cf687987dc11de870035643d5a4126a374b33c258eb925b2b2c81fda7bbff972':
        'Gran Turismo 2 (Simulation Mode disc): the routes reach its world map and then its credit pages, where the walk '
        'stays; no race is driven',
}


def route_stops(identity: str) -> list[str]:
    """The known stop of a disc, as the words `route_warnings` carries: [] for a disc that is not in the table."""
    note = ROUTE_STOPS.get(identity)
    return [f'known stop (panel of 14 November 2026): {note}'] if note else []


ISO_NOTE = ('an .iso holds the files of the disc only: the films, the XA sound and the CD audio of the game are missing from it, and a game that '
            'waits for one of them can stop there; a CUE/BIN, CHD or EBOOT of the same disc has them')


def liveness_moves(liveness) -> bool:
    """Whether a route's picture moved (delivery_evidence's own rule, without its refusal)."""
    from .delivery_evidence import frozen_route
    return not frozen_route(liveness)


TOC_NOTE = "the disc's table of contents was shorter than its data: the data was used"
AUDIO_NOTE = ('the EBOOT holds CD audio after its data, but its table of contents (a PSP tool\'s own) lists no music track: the game '
              'finds none, so that music is not heard (its other sounds play); a CUE/BIN or CHD of the same disc has the tracks')


def container_notes(discs, path=None) -> list[str]:
    """What a container cannot hold, or holds oddly (an EBOOT whose table of contents ends before its data: psx_pack.short_tables, and
    holds CD audio it does not list: psx_pack.unlisted_audio), said in the log and in the report's `route_warnings`."""
    from . import psx_disc, psx_pack
    notes = [ISO_NOTE] if any(disc.container == 'iso' for disc in discs) else []
    try:
        short = psx_pack.short_tables(path) if path is not None else []
        silent = psx_pack.unlisted_audio(path) if short else []
    except (psx_disc.DiscError, OSError, ValueError):
        short, silent = [], []

    def which(numbers):
        return f' (disc {", ".join(map(str, numbers))})' if len(discs) > 1 else ''
    if short:
        notes.append(TOC_NOTE + which(short))
    if silent:
        notes.append(AUDIO_NOTE + which(silent))
    return notes


def routes(identity: str, *, frames: int, level: str) -> list[tuple[str, int, str]]:
    """(name, frames, script): attract (no input), play, then long routes at the extended and thorough levels."""
    seed = int(identity[:8], 16)
    rows = [] if level == 'quick' else [('attract', frames, _script([]))]
    play = max(frames, BOOT_FRAMES + 2400)
    rows.append(('play', play, _script(play_rows(play, seed))))
    for index in range(LONG_ROUTES[level]):
        rows.append((f'long-{index + 1}', LONG_FRAMES, _script(play_rows(LONG_FRAMES, seed + 7919 * (index + 1)))))
    return rows


# The other discs of a game (20 December 2026: « Change disc » had never worked and no check had ever run it; every report only counted the
# discs). Each gets a route of its own, as a player does it: the change in the first seconds, then Restart, so the console starts on that disc.
DISC_SWAP_AT, DISC_RESET_AT = 300, 420          # the lid is open for 60 frames (psx_session.c)
DISC_BOOT_FRAMES = 2400                         # a disc with the first one's program: its boot and its title


def disc_routes(discs, plan) -> list[tuple[str, int, str]]:
    """(name, frames after the restart, script) of each disc after the first. A disc that holds another program than the first one's
    (Resident Evil 2: two characters, two programs) is played as long as it: its code is learned by no other route."""
    play, script = next((frames, text) for name, frames, text in plan if name == 'play')
    first = discs[0].exe_sha256
    return [(f'disc-{n}', play if disc.exe_sha256 != first else DISC_BOOT_FRAMES, script) for n, disc in enumerate(discs[1:], 2)]


def route_options(name: str) -> tuple[str, ...]:
    """What a route adds to its run: a disc's route changes to it and restarts."""
    if not name.startswith('disc-'):
        return ()
    return ('--disc-at', f'{DISC_SWAP_AT}:{name.removeprefix("disc-")}', '--reset-at', str(DISC_RESET_AT))


def run_route(executable: Path, folder: Path, route, script: Path, *extra: str) -> dict:
    """One route's run. A disc's route ends with that disc in the core's drive: else the change is ours that failed, and the game could not be
    finished. What the disc then does (it starts, shows a notice, waits) is the game's: it is written in the report, never refused."""
    name, frames, _ = route
    options = route_options(name)
    result = run(executable, folder, name, frames + (DISC_RESET_AT if options else 0), script, *options, *extra, ends_at=frames)
    if options:
        wanted = int(name.removeprefix('disc-'))
        if result['disc_in_drive'] != wanted:
            raise ConversionError(f'PlayStation: disc {wanted} is not in the drive after a disc change '
                                  f'({result["disc_in_drive"] or "no disc"}); the game could not be finished.')
    return result


# ------------------------------------------------------------------ runs and traces

# The per-frame trace a game writes with --trace (native/psx_machine/psx_main.c), by format: its header names its columns. Format 2
# (1.7.7) adds `vram`, the hash of the core's VRAM, which is what the console drew whichever renderer shows it (the Vulkan
# renderer's picture is the graphics card's own, never compared). Format 1 is the traces of 1.7.1 to 1.7.6.
TRACE_FORMATS = {
    1: 'frame,ram,image,pcm,samples,audible,size,cpu',
    2: 'frame,ram,image,pcm,samples,audible,size,cpu,vram',
}
TRACE_FORMAT = 2


def trace_format(trace: Path) -> int:
    """The format of a trace from its header; a trace of no known format is refused."""
    lines = Path(trace).read_text(encoding='ascii').splitlines()
    header = lines[0] if lines else ''
    for number, columns in TRACE_FORMATS.items():
        if header == columns:
            return number
    raise ConversionError(f'{Path(trace).name}: not a PlayStation trace of a known format (its header is "{header[:80]}").')


def trace_rows(trace: Path):
    from .delivery_evidence import FrameRow
    width = len(TRACE_FORMATS[trace_format(trace)].split(','))
    for line in Path(trace).read_text(encoding='ascii').splitlines()[1:]:
        fields = line.split(',')
        if len(fields) != width or not fields[0].isdigit():
            continue
        yield FrameRow(int(fields[0]), fields[2], sound=fields[3], audible=fields[5] == '1')


def trace_difference(actual: Path, expected: Path) -> int | None:
    """The first frame where two traces differ (None: the same RAM, picture, sound, CPU state and, from format 2, VRAM on every
    frame). Traces of two formats are never compared: one of them comes from another build."""
    from .conversion_gates import first_difference
    if trace_format(actual) != trace_format(expected):
        raise ConversionError('PlayStation traces of two formats cannot be compared (one comes from a build before 1.7.7).')
    one = Path(actual).read_text(encoding='ascii').splitlines()[1:]
    other = Path(expected).read_text(encoding='ascii').splitlines()[1:]
    return first_difference(one, other)


def route_liveness(trace: Path) -> dict:
    from .delivery_evidence import liveness_summary, report_fields
    return report_fields(liveness_summary(trace_rows(trace)), LIVENESS_FIELDS)


def run(executable: Path, folder: Path, name: str, frames: int, script: Path, *extra: str, ends_at: int | None = None) -> dict:
    from .conversion_common import check_exit, spawn
    folder.mkdir(parents=True, exist_ok=True)
    report, trace = folder / (name + '.json'), folder / (name + '.csv')
    completed = spawn([str(executable), '--headless', '--frames', str(frames), '--script', str(script),
                       '--trace', str(trace), '--report', str(report), *extra],
                      cwd=folder, timeout=max(900, frames // 3), capture_output=True, text=True)

    def failure(result):
        detail = (result.stderr or result.stdout).strip().splitlines()[-1:] or ['no output']
        return ConversionError(f'PlayStation {name} run failed ({result.returncode}): {detail[0]}')
    check_exit(completed, failure)
    result = json.loads(report.read_text(encoding='utf-8'))
    if result['frames'] != (frames if ends_at is None else ends_at) or result['save_failed']:
        raise ConversionError(f'PlayStation {name} run ended early or could not save its state.')
    result['trace'] = trace
    return result


def route_workers(count: int) -> int:
    """How many of a phase's independent routes run side by side: the phase's core budget, read as the phase starts (one run is one
    thread), never more than the routes nor than the free memory holds. The routes of a phase share nothing but the read-only game and
    disc (a headless run reads and writes no memory card); their results are kept and judged in route order."""
    from . import core_budget
    return core_budget.workers(count, per_worker_mb=ROUTE_PEAK_MB)


def side_by_side(plan, workers: int) -> str:
    """The routes of a phase and how they run, for the log: 'routes attract (3600 frames), play (3900 frames), 2 side by side'."""
    return ('route ' if len(plan) == 1 else 'routes ') + ', '.join(f'{name} ({count} frames)' for name, count, _ in plan) + (
        f', {workers} side by side' if workers > 1 else '')


INNER_MAGIC = b'RRPSXST2'      # psx_main.c: the PlayStation's payload inside console16_state.c's envelope
INNER_HEAD = 16                 # psx_main.c's head: the magic (8 bytes), the frame (4), the machine's length (4); the machine follows
MACHINE_HEAD = 8                # psx_session.c's machine: byte 0 the disc (and a change's target), bytes 1-2 the two guns, byte 3 the
                                # change's frames, bytes 4-7 the core's length; then the core's state, the picture's length (4) and state


def damaged_states(state: bytes) -> dict[str, bytes]:
    """Every damaged copy a PlayStation game must refuse (exit 4) and leave as it was: those of the envelope (console16_states), and
    states whose envelope is right but whose PlayStation payload is not, so that the machine's own check is the one that refuses:
    its magic, its length, a disc the game does not have, the core's state one byte short (not the core's size) and the picture's
    length one too many (the machine's lengths do not add up)."""
    from .console16_states import HEADER, damaged_states as envelope, rewrap
    variants = envelope(state)
    payload = state[HEADER:]
    if len(payload) <= INNER_HEAD + MACHINE_HEAD or payload[:8] != INNER_MAGIC:
        return variants

    def changed(offset: int, value: int) -> bytes:
        data = bytearray(payload)
        data[offset] = value
        return rewrap(state, bytes(data))
    machine = payload[INNER_HEAD:]
    core = int.from_bytes(machine[4:8], 'little')
    shorter = (machine[:4] + (core - 1).to_bytes(4, 'little') + machine[8:8 + core - 1] + machine[8 + core:])
    inner = payload[:12] + len(shorter).to_bytes(4, 'little') + shorter
    picture_length = INNER_HEAD + MACHINE_HEAD + core          # the picture's length follows the core's state
    variants.update({'inner-magic': changed(0, payload[0] ^ 0x80), 'inner-length': changed(12, payload[12] ^ 0x01),
                     'machine-disc': changed(INNER_HEAD, 0x0F), 'machine-cut': rewrap(state, inner),
                     'picture-length': changed(picture_length, payload[picture_length] ^ 0x01)})
    return variants


def check_states(executable: Path, folder: Path, name: str, frames: int, script: Path, expected: Path) -> dict:
    """F8 at a frame, F9 in a fresh process: the continued timeline must match; every damaged state is refused (exit 4) and left as it
    was; loading a missing state is refused and creates nothing (conversion_gates.check_quick_states, the PC Engine's check). The
    state of a disc's route is taken on that disc and loaded by a process that started with the first one."""
    from .conversion_common import spawn
    from .conversion_gates import check_quick_states
    at = max(60, frames - STATE_SETTLE - 60)
    state = folder / 'quick.rrstate'
    options = route_options(name)
    before = DISC_RESET_AT if options else 0       # rows of the first disc, before the restart

    def continued():
        run(executable, folder, 'save', before + at + 1, script, *options, '--save-state', str(state), '--save-at', str(at),
            ends_at=at + 1)
        run(executable, folder, 'load', STATE_SETTLE, script, '--load-state', str(state), ends_at=at + STATE_SETTLE)
        return (Path(expected).read_text(encoding='ascii').splitlines()[1 + before:],
                (folder / 'load.csv').read_text(encoding='ascii').splitlines()[1:])

    def refused(path: Path) -> bool:
        return spawn([str(executable), '--headless', '--frames', '1', '--load-state', str(path)],
                     cwd=folder, timeout=300, capture_output=True).returncode == 4
    return check_quick_states(folder, state, machine='PlayStation', route=name, at=at, settle=STATE_SETTLE,
                              continued=continued, refused=refused, damaged=damaged_states, error=ConversionError,
                              workers=route_workers(len(STATE_REFUSALS)))


# The labels of damaged_states on a real state, the missing state's refusal last: how many refusals may run side by side.
STATE_REFUSALS = ('empty', 'header-cut', 'one-byte-short', 'one-byte-long', 'body-cut', 'magic', 'version', 'system', 'region',
                  'size', 'checksum', 'identity', 'abi', 'payload', 'not-a-state', 'inner-magic', 'inner-length', 'machine-disc',
                  'machine-cut', 'picture-length', None)


def check_inputs(executable: Path, folder: Path) -> dict:
    """Every control of the game's pad, pressed alone on each player's pad, must reach exactly its own button of the console
    (the adapter's table, the session's libretro inputs and the core's pad mapping together; psx_main.c --input-check)."""
    from .conversion_common import spawn
    folder.mkdir(parents=True, exist_ok=True)
    completed = spawn([str(executable), '--headless', '--input-check'], cwd=folder, timeout=300, capture_output=True, text=True)
    rows = [json.loads(line) for line in completed.stdout.splitlines() if line.startswith('{')]
    wrong = [f"player {r['player']} {r['action']}" for r in rows if not r['ok']]
    if completed.returncode not in (0, 5) or not rows:
        raise ConversionError(f'PlayStation input check could not run ({completed.returncode}).')
    if wrong or completed.returncode:
        raise ConversionError('PlayStation controls that do not reach their own button of the console: ' + ', '.join(wrong)
                              + '; existing export preserved.')
    return {'controls_checked': len(rows), 'every_control_reaches_its_button': True}


def identification_report(item, level: str = 'standard') -> dict:
    """The writer's keys for a disc that was identified and not converted: no measure is reported."""
    from .systems.psx import PLAYSTATION
    return {'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
            # the profile's status (supported since 1.7.6), as the converted report says it; it read « experimental » until 1.15.7
            'system': {'id': 'psx', 'name': 'Sony PlayStation', 'status': PLAYSTATION.status}, 'target': target_id(),
            'rom': {'name': item.path.name, 'serial': item.serial, 'region': item.region}, 'scan_level': level,
            'converted': False, 'disc': [d.metadata() for d in item.discs],
            'native_validation': {'passed': False, 'scope': 'not converted: nothing was compared',
                                  'cpu_fidelity_validated': False, 'independent_cpu_oracle': False,
                                  'hardware_fidelity_validated': False, 'full_game_validated': False},
            'native_coverage': 'not converted', 'final_checks': [],
            'game_states': {'supported': False, 'fresh_process_verified': False},
            'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None}


def _require_portable_toolchain() -> None:
    """Beetle's C uses declarations after labels, which Visual C refuses: the machine builds with clang or GCC only."""
    import os
    if os.name != 'nt':
        return
    from .toolchain import active
    if active() == 'msvc':
        raise ConversionError('The PlayStation needs the portable build tools of Retro-Recomp (llvm-mingw); '
                              'Visual Studio cannot build its machine.')


# ------------------------------------------------------------------ the conversion

def convert(path: Path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, icon_tags=True, boxart_dir=None,
            frames=3600, scan_level=None, standard_override=None, profile=None, psx_bios=None, psx_static_discovery=False,
            emit=print, **unused) -> Path:
    from .systems.psx import PLAYSTATION
    from . import psx as psx_input
    from . import psx_beetle, psx_build, psx_native, psx_pack
    item = psx_input.read_input(path)
    if not PLAYSTATION.available():
        raise ConversionError(NOT_YET)
    _require_portable_toolchain()
    started = time.perf_counter()
    from . import timings as stages
    from .conversion_common import resolve_scan_level
    from .conversion_gates import require
    from .core import executable_name
    from .delivery_evidence import replay_routes, require_moving_picture
    from .library import entry_lock, file_sha256
    from .packing import refuse_compression
    from .paths import ROOT
    from .toolchain import describe as toolchain_description
    level = resolve_scan_level(scan_level)
    if profile is not None:
        raise ConversionError('PlayStation discs are read from their content; TOML cartridge profiles do not apply.')
    video_mode = psx_input.video_mode(item.path)
    if standard_override not in (None, 'auto', video_mode):
        raise ConversionError(f'This disc is {video_mode.upper()}; its standard cannot be changed.')
    title = title or item.title
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid PlayStation game title.')
    emit(f'PlayStation: {item.serial or item.path.name} ({(item.region or "unknown region").upper()}, '
         f'{len(item.discs)} disc(s), {item.discs[0].container}); reading the disc to identify it.')
    sha = item.sha256
    if output is None:
        from .paths import games_directory
        output = games_directory(system_id='psx') / 'datas/reports' / sha
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    from .feedback import ingest
    feedback = ingest('psx', sha, output, emit=emit)
    bios = psx_input.bios_for(item, psx_bios)
    if psx_bios and bios is None:
        raise ConversionError(f'No known {(item.region or "").upper()} PlayStation BIOS in {psx_bios}: the disc needs a BIOS '
                              'of its own region (or no BIOS option, for the free OpenBIOS).')
    if item.region is None:
        emit('PlayStation: the disc does not say its region (no licence text, no known serial): it runs as an NTSC-U disc, '
             'with an NTSC-U BIOS when the BIOS option names one.')
    emit('PlayStation: BIOS ' + (f'{bios.model} v{bios.version} (yours, embedded in the game).' if bios
                                  else 'OpenBIOS (free BIOS, built into the machine): no BIOS option was given.'))
    plan_frames = max(BOOT_FRAMES + 600, min(int(frames or 3600), 20000))
    plan = routes(sha, frames=plan_frames, level=level)
    plan += disc_routes(item.discs, plan)
    notes = container_notes(item.discs, item.path)
    for note in notes:
        emit(f'PlayStation: {note}.')
    timings = {}
    work = ROOT / '.build' / 'psx' / sha[:12]
    with entry_lock(work, timeout=3600):
        project, checks = work / 'g', work / 'checks'
        shutil.rmtree(checks, ignore_errors=True)
        scripts = {}
        for name, count, text in plan:
            scripts[name] = checks / 'inputs' / (name + '.inputs')
            scripts[name].parent.mkdir(parents=True, exist_ok=True)
            scripts[name].write_text(text, encoding='ascii', newline='\n')
        emit(f'PlayStation: scan level {level}, routes ' + ', '.join(f'{n} ({c} frames)' for n, c, _ in plan) + '.')
        presentation = {'rom_path': Path(path), 'cover': Path(cover) if cover else None, 'use_cover': use_cover,
                        'online_cover': online_cover, 'icon_tags': icon_tags, 'boxart_dir': boxart_dir, 'emit': emit}
        phase = time.perf_counter()
        with stages.phase('code_generation'):
            tree = psx_beetle.adapt(psx_beetle.source(emit), work / 'machine')
            from . import psx_guns
            prepared = psx_build.prepare_game(project, tree, title=title, game_sha256=sha, video_mode=video_mode, bios=bios,
                                              presentation=presentation, guns=psx_guns.devices(item.serial),
                                              gun_choice=psx_guns.choice(item.serial))
        emit('PlayStation: building the observing machine (the interpreter alone, recording the code it runs).')
        with stages.phase('compile'):
            observer = psx_build.build_game(project, emit, target='game_observe')
        pack = psx_pack.write_in_place(item.path, checks / 'disc.rrpack')
        timings['build'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        observations = [checks / 'observe' / (name + '.observe') for name, _, _ in plan]
        observations[0].parent.mkdir(parents=True, exist_ok=True)

        def reference_run(route):
            planned, observed = route
            name = planned[0]
            result = run_route(observer, checks / 'reference', planned, scripts[name], '--pack', str(pack), '--observe', str(observed))
            liveness = route_liveness(result['trace'])
            if route_options(name):
                # A further disc: whether it starts by itself is the game's (a notice, a disc that waits for another): reported only.
                result['disc_started'] = bool(result['nonuniform_frames']) and liveness_moves(liveness)
                return result
            if not result['nonuniform_frames']:
                raise ConversionError(f'PlayStation {name}: no picture was produced.')
            require_moving_picture(liveness, lambda: ConversionError(
                f'PlayStation {name}: the picture never changed during the route; the game is stuck.'))
            return result

        with stages.phase('reference_and_native_runs'):
            workers = route_workers(len(plan))
            emit(f'PlayStation: reference {side_by_side(plan, workers)}, interpreted and observed.')
            reference = dict(zip((name for name, _, _ in plan),
                                 replay_routes(zip(plan, observations), reference_run, workers=workers)))
        timings['reference_routes'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()
        with stages.phase('code_generation'):
            pairs, overflow = psx_native.read_observations(observations)
            own = dict(pairs)             # this conversion's own observations: the only words its record shares
            from .feedback import records
            hints = psx_native.add_hints(pairs, records('psx', sha, psx_native.HINT_KIND))
            from . import psx_knowledge
            bios_data = bios.data() if bios else None
            use = psx_knowledge.receive(sha, item.path, bios_data, pairs)
            # Static discovery (an option, off by default): code of the disc no route ran, added after `own` was copied, so it is
            # never recorded or shared.
            static = {'enabled': False}
            if psx_static_discovery:
                from . import psx_static
                static = psx_static.add_candidates(item.path, pairs, tree / 'mednafen' / 'psx' / 'cpu.c', discs=len(item.discs),
                                                   emit=emit)
            native = psx_native.write(tree / 'mednafen' / 'psx' / 'cpu.c', pairs, project)
            psx_build.set_native(project, tree, True)
        emit(f'PlayStation: {native["instructions"]} instructions in {native["steps"]} native steps'
             + (f' ({static.get("candidates", 0):,} of them static candidates, not run)' if static['enabled'] else ' (observed)')
             + '; building the game.')
        with stages.phase('compile'):
            program = psx_build.build_game(project, emit)
        final = project / executable_name(title)
        emit('PlayStation: appending the disc to the game.')
        psx_pack.write_embedded(item.path, program, final)
        timings['native_build'] = round(time.perf_counter() - phase, 3)
        phase = time.perf_counter()

        def native_run(route):
            name = route[0]
            result = run_route(final, checks / 'routes', route, scripts[name],
                               '--interpreted', str(checks / 'routes' / (name + '.interpreted')))
            difference = trace_difference(result['trace'], reference[name]['trace'])
            require(difference is None, lambda: ConversionError(
                f'PlayStation {name}: the native steps differ from the interpreter at frame {difference}; '
                'existing export preserved.'))
            return result

        with stages.phase('reference_and_native_runs'):
            workers = route_workers(len(plan))
            emit(f'PlayStation: {side_by_side(plan, workers)} on the game, native steps.')
            results = dict(zip((name for name, _, _ in plan), replay_routes(plan, native_run, workers=workers)))
            for name, result in results.items():
                result['interpreted_by_address'] = psx_native.explain_interpreted(
                    tree / 'mednafen' / 'psx' / 'cpu.c', pairs, checks / 'routes' / (name + '.interpreted'))
        timings['routes'] = round(time.perf_counter() - phase, 3)
        play = next(row for row in plan if row[0] == 'play')
        phase = time.perf_counter()
        emit('PlayStation: checking F8/F9 in a fresh process and rejecting an invalid state, and the controls.')
        with stages.phase('state_checks'):
            states = check_states(final, checks / 'states', 'play', play[1], scripts['play'], results['play']['trace'])
            disc_states = [check_states(final, checks / 'states' / name, name, count, scripts[name], results[name]['trace'])
                           for name, count, _ in plan if route_options(name)]
            inputs = check_inputs(final, checks / 'inputs-check')
        timings['state_checks'] = round(time.perf_counter() - phase, 3)
        knowledge = psx_knowledge.conclude(sha, item.path, item.disc_digests, bios_data, own, use, title)
    if not any(reference[name]['nonzero_samples'] for name, _, _ in plan):
        emit('PlayStation: no route produced sound (reported, not refused).')
    final_sha = file_sha256(final)
    refuse_compression(final_sha, 'A PlayStation game carries its disc after the program: it is published as built, '
                                  'uncompressed (UPX would move the data the program reads).')
    checks_rows = []
    for name, count, text in plan:
        r = results[name]
        ran = r['native_instructions'] + r['interpreted_instructions']
        checks_rows.append({'name': name, 'frames': count,
                            # the route's trace equals the interpreter's on every frame (native_run refuses the conversion otherwise)
                            'reference_match': True,
                            'native_entries': r['native_instructions'],
                            'interpreted_opcodes': r['interpreted_instructions'],
                            'interpreter_percent': round(100.0 * r['interpreted_instructions'] / ran, 4) if ran else 0.0,
                            'reference_interpreted_opcodes': reference[name]['interpreted_instructions'],
                            # each interpreted instruction of the route by address, with its reason (psx_native.REASONS)
                            'interpreted_by_address': r['interpreted_by_address'],
                            # fetches that ran no instruction (an interrupt taken, the CPU held by a DMA): neither count
                            'unrun_fetches': r['unrun_fetches'],
                            'image_hash': r['image_hash'], 'pcm_hash': r['pcm_hash'], 'nonzero_samples': r['nonzero_samples'],
                            'liveness': route_liveness(r['trace']), 'trace_sha256': file_sha256(r['trace']),
                            'script_sha256': hashlib.sha256(text.encode('ascii')).hexdigest()})
    report = {
        'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
        'system': {'id': 'psx', 'name': 'Sony PlayStation', 'status': PLAYSTATION.status}, 'private_development_only': False,
        'target': target_id(),
        'rom': item.metadata(), 'converted': True,
        'disc': {'discs': [d.metadata() for d in item.discs], 'container': item.discs[0].container,
                 'carried': 'appended to the executable and read in place',
                 # each disc after the first: put in by « Change disc », started by Restart, read by the core, its quick state loaded by
                 # a process that started with the first disc (the routes disc-2 and on, under the same checks as any route)
                 'changes': [{'disc': results[name]['disc_in_drive'], 'bytes_read': results[name]['disc_read'],
                              'started_by_itself': reference[name]['disc_started'],
                              'state_loaded_from_disc_1': state['fresh_process_match']}
                             for name, state in zip((name for name, _, _ in plan if route_options(name)), disc_states)]},
        'bios': (bios.metadata() | {'kind': 'player'}) if bios else {'kind': 'free', 'name': 'OpenBIOS (PCSX-Redux, MIT)'},
        'compiler': {'machine': 'Beetle PSX (GPL-2.0)', 'machine_revision': psx_beetle.BEETLE_REV,
                     'adaptation': psx_beetle.adaptation_digest(),
                     'native_cpu': 'guarded native steps of the observed R3000A code (the interpreter\'s handler bodies, its '
                                   'timing kept); the rest runs on the core interpreter and is counted'
                                   + ('; with static candidates of the disc\'s code (psx_static), guarded the same way'
                                      if static.get('candidates') else ''),
                     'native_steps': native | {'observation_overflow': overflow, 'runtime_hints_added': hints,
                                               'received_words_added': use.get('new_to_this_build', 0),
                                               'static_candidates_added': static.get('candidates', 0)}},
        'knowledge': knowledge,
        'final_checks': checks_rows,
        'route_warnings': route_stops(sha) + notes,
        'native_validation': {'passed': True, 'scope': 'every route played on the published game (native steps) gives the '
                                                        'same picture, sound, RAM and CPU state (R3000A registers, HI, LO, PC, '
                                                        'SR, CAUSE, EPC, GTE registers) on every frame as the interpreter alone '
                                                        '(the observing build, another process)',
                              'reference_kind': "the core's interpreter (Beetle PSX at the same revision)",
                              'cpu_fidelity_validated': False, 'independent_cpu_oracle': False,
                              'hardware_fidelity_validated': False, 'full_game_validated': False,
                              # The routes ran on the delivered file itself: a PlayStation game is published as built (no compression,
                              # no trailer, nothing kept after it), so the replay of the delivered file is the native run above.
                              'packed_reference_match': True},
        'native_coverage': 'observed main-RAM and BIOS code of the routes (up to four words per address), guarded by the fetched word'
                           + (' and, as asked, static candidates of the disc\'s code that no route is required to run'
                              if static.get('candidates') else ''),
        'static_discovery': static,
        'video_model': {'standard': video_mode, 'renderer': 'software, native resolution', 'display_aspect': '4:3',
                        'interlaced_pictures': 'shown progressive: the GPU draws both fields of the displayed frame (Beetle\'s '
                                               '"Off" deinterlacing; drawing time kept at the console\'s), which the console '
                                               'itself does not do; weave and bob show its fields (F3)',
                        'frame_pacing': 'the core\'s own rate: 59.826 Hz progressive, 59.94 Hz interlaced (PAL 49.761 / 50)'},
        'audio_cpu': None, 'audio_model': {'kind': 'SPU of the machine (Beetle)', 'rate': 44100, 'channels': 2},
        'counter_unit': 'retired instructions', 'runtime_learning': False, 'runtime_feedback': feedback,
        'hardware_fidelity': 'not measured' + ('' if bios else '; free BIOS (OpenBIOS) instead of the console\'s own'),
        'physical_latency_measured': False, 'latency_ms': None,
        'hardware_accuracy_validated': False, 'full_game_validated': False,
        'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9',
                        'compatibility': 'exact disc, BIOS, machine revision and session sources', 'validation': states},
        'artwork': prepared['artwork'], 'windows_metadata': prepared['windows_metadata'],
        'executable': executable_name(title), 'build_executable': str(final), 'toolchain': toolchain_description(),
        'build_directory': str(project), 'published_compressed': False, 'executable_sha256': final_sha,
        'executable_bytes': final.stat().st_size, 'scan_level': level, 'conversion_phases_seconds': timings,
        'conversion_wall_seconds': round(time.perf_counter() - started, 3),
        'input_check': inputs,
        # the light gun of each port (retrorecomp/psx_guns.py), None for a game read with the DualShock
        'light_guns': psx_guns.describe(item.serial),
        'qualification_scope': {'controls': 'DualShock pad (digital mode at power-on, as the console\'s pad; sticks, L2/R2 on '
                                            'the triggers, the Analog button), players 1 and 2; the validation routes drive '
                                            'player 1 with the digital buttons',
                                'universal_zero_fallback_claim': False}}
    write_report(output / 'conversion-report.json', report)
    shares = [row['interpreter_percent'] for row in checks_rows]
    emit(f'PlayStation: {title} ready (native steps; interpreter fallback {min(shares)}-{max(shares)} % of the routes\' '
         f'instructions, counted; {final.stat().st_size // 1048576} MB with the disc inside).')
    return final
