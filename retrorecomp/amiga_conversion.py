"""Commodore Amiga conversion (experimental): a WHDLoad install, or a game on floppy disks, becomes a standalone game (MIT).

Every conversion starts from a fresh reference run: the install (the slave and its data files, read from the player's archive)
runs on vAmiga's Core with every 68000 instruction on Moira's interpreter, and the instructions it runs from RAM are recorded.
Those become native code (`amiga_codegen`), per opcode: translated C for the forms the translator knows (`amiga_translate`, the bus functions staying the machine's), Moira's
code specialised for the others, each counted, chained from instruction to instruction behind the opcode the CPU has latched; anything not seen stays on the counted
interpreter; beyond the routes a sweep over images of memory adds more of the same, counted apart when it runs. The game executable (install, steps, the machine and the host kit) is then replayed headless, copied alone, and
its trace (picture, sound, RAM, CPU registers of every frame) must equal the reference's; so must the compressed copy that is
delivered, and a quick state saved by it must continue the same timeline in a fresh process. Nothing is claimed beyond those
bounded routes: the hardware fidelity is vAmiga's, unmeasured here, and the routes are scripts, not play.

A floppy game (`amiga_floppy`) takes the same road with other inputs: its disks and the player's Kickstart instead of a slave and its files,
longer routes (it loads at the drive's speed), and no resload call. The disk the native game leaves must equal the reference's too.

The private memory of this machine lives under `<library>/amiga/<game>/` (the archive's SHA-256): `compilation.json` and the
observations of the last conversion, which help the next one and never replace its fresh reference.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile
import time

from . import __version__, amiga_rows, timings
from .conversion_common import check_exit, resolve_scan_level, spawn
from .conversion_gates import check_quick_states, continuation_difference, require, require_same_file
from .core import ConversionError, executable_name, run, toolchain
from .delivery_evidence import (FrameRow, deliver_packed, liveness_summary, replay_packed, replay_routes, report_fields,
                                require_moving_picture, same_trace)
from .library import atomic_json, entry_lock, file_sha256, library_root
from .paths import ASSETS, ROOT, boxart_cache_directory
from .platforms import build_executable, cmake_target_args, sdl_install, target_id
from .report_schema import write_report
from .systems import get_profile
from .toolchain import describe as toolchain_description, suffix as toolchain_suffix

PLAYER = 'RetroRecomp-Amiga'
# Peak working set of one route run, 3,600 frames, 28 November 2026 (interpreted reference and packed game: Lotus 2 120 and 145 MiB,
# Pinball Illusions on the Amiga 1200 132 and 164 MiB), rounded up.
ROUTE_PEAK_MB = 200
# The notices every exported Amiga game carries (resource 203, as on the other machines): the vAmiga Core (MPL-2.0 per file) and
# Moira (MIT), SDL and the host kit's parts.
NOTICE_RESOURCE = 203
# The player's Kickstart in the player's own export (decision D1, 6 November 2026).
KICKSTART_RESOURCE = 298
OBSERVATIONS = 'converter-observations.txt'
FEEDBACK_KIND = 22       # The Amiga's kind in native/runtime_feedback.h and its profile's feedback_kinds (the Amiga 1200 shares it).


@dataclass(frozen=True)
class Model:
    """What differs between the two Amiga profiles this module converts for: the profile id, the model the session runs (install.txt
    `model`, the payload's RR_AMIGA_MODEL), the machine named in a quick state's schema, the CPU argument of the opcode-table tool and
    its table's name (`moira_map.cpp`), and the CPU's instruction lengths (`m68k_media_knowledge.InstructionSet`)."""
    system: str
    number: int
    machine: str
    table_cpu: str
    table_name: str

    @property
    def cpu(self) -> str:
        return '68EC020' if self.table_cpu else '68000'

    @property
    def description(self) -> str:
        """The machine the report names."""
        return 'Amiga 1200-class (AGA, 68EC020)' if self.table_cpu else 'Amiga 500-class (ECS, 68000)'

    @property
    def isa(self):
        if self.table_cpu:
            from .m68020_lengths import MC68EC020
            return MC68EC020
        from .m68k_media_knowledge import MC68000
        return MC68000

    @property
    def feedback(self) -> str:
        """The machine a player's record names: the profile's id (8 bytes at most, the size of the record's header field); the A1200 shares
        the A500's record kind, as the MSX2+ the MSX2's."""
        return self.system

    @property
    def knowledge(self):
        from . import amiga_knowledge
        return amiga_knowledge.knowledge_for(self.system)


MODELS = {'amiga': Model('amiga', 500, 'amiga500', '', 'moira-map-68000.txt'),
          'a1200': Model('a1200', 1200, 'amiga1200', '68ec020', 'moira-map-68ec020.txt')}
A500 = MODELS['amiga']
# The liveness keys of the report, from the common record of delivery_evidence.
LIVENESS_FIELDS = {'frames': 'frames', 'distinct_pictures': 'distinct_pictures', 'picture_changes': 'picture_changes',
                   'last_picture_change_frame': 'last_picture_change_frame', 'distinct_audio_blocks': 'distinct_sound_blocks',
                   'distinct_ram_states': 'distinct_ram_states', 'distinct_program_counters': 'distinct_program_counters'}


def sdk_stamp(part: str | None = None) -> str:
    """The identity of the Amiga's build inputs (its stamped files and the vAmiga adaptation); part='game' leaves the shell out."""
    from .compilation_inputs import engine_stamp, role_stamps
    from .amiga_vamiga_session import adaptation_digest
    value = hashlib.sha256(b'amiga-sdk-v1\0')
    value.update((role_stamps('amiga')['game'] if part == 'game' else engine_stamp('amiga')).encode())
    value.update(b'\0' + adaptation_digest().encode())
    return value.hexdigest()


def is_floppy(source) -> bool:
    """Whether the input is a game on a floppy disk (`amiga_floppy.FloppyInput`) and not a WHDLoad install."""
    return getattr(source, 'floppy', False) is True


def ntsc_install(source) -> bool:
    """An install made for an NTSC machine says so in its archive's name (WHDLoad's own default is the PAL machine)."""
    return 'ntsc' in source.path.stem.casefold()


# The CD32 pad (seven buttons, retrorecomp/amiga_vamiga_ports.py): what tells a CD32 install. Its slave names lowlevel.library (the
# game reads the pad through ReadJoyPort: 91 of the 211 CD32 installs of the maintainer's library, 27 Amiga 1200 and 6 Amiga 500 ones)
# or carries the word CD32 (its options, or the CD32 pad support a slave adds to a floppy game); or the install sits in a CD32 folder
# (the 86 CD32 installs left). In normal mode the pad is a two-button joystick, so a game that never reads it plays as before; the
# player then gets the CD32 table of controls (rrhk_amiga.inc), with four key rows instead of six.
CD32_WORDS = (b'lowlevel.library', b'cd32')


def cd32_pad(source, slave: bytes) -> bool:
    """Whether the install gets CD32 pads instead of joysticks (RR_AMIGA_CD32_PAD, --cd32-pad for the reference runs)."""
    from .systems.amiga import CD32_FOLDERS
    if is_floppy(source):
        return False
    lowered = slave.lower()
    return source.path.parent.name.lower() in CD32_FOLDERS or any(word in lowered for word in CD32_WORDS)


# ------------------------------------------------------------------------------------------------------------- the routes
def main_route(frames: int, key_exit: int) -> list[tuple[int, int, str, int, int]]:
    """A bounded script for every install: it waits, then presses the joystick's fire, moves it, clicks and moves the mouse and
    taps Space and Return, so that title screens and menus are left and the first moments of play are run. Never the slave's
    quit key. Frames are the machine's own."""
    events = []
    for start in range(250, frames - 20, 150):
        events.append((start, start + 8, 'joy', 4, 1))                     # fire
    for start, length, bit in ((900, 60, 3), (1100, 60, 2), (1300, 30, 0), (1400, 30, 1), (1600, 120, 3), (1900, 90, 2),
                               (2200, 60, 0), (2400, 120, 3), (2700, 60, 2)):
        if start + length < frames:
            events.append((start, start + length, 'joy', bit, 1))
    for start in (320, 1220, 2120):
        if start + 6 < frames:
            events.append((start, start + 6, 'mouse', 2, 1))                # left click
    if 1040 < frames:
        events.append((1000, 1040, 'mouse', 0, 3))
        events.append((1000, 1040, 'mouse', 1, 2))
    # Space, Return, and the keys 1 and 2 a menu of choices waits for (Civilization: "1) Mouse + Keyboard  2) Keyboard"; Arthur, 12 Nov).
    for start, key in ((400, 0x01), (500, 0x40), (800, 0x44), (1300, 0x02), (1700, 0x40)):
        if key != key_exit and start + 6 < frames:
            events.append((start, start + 6, 'key', key, 1))
    return sorted(events)


ROUTE_ANSWERS = amiga_rows.ROUTE_ANSWERS


ROUTE_STOPS = amiga_rows.ROUTE_STOPS


def listed_rows(identity: str) -> dict:
    """What the tables say of this install (amiga_rows.py), for its request (request_rows.py)."""
    return {'route_answer': ROUTE_ANSWERS.get(identity), 'route_stop': ROUTE_STOPS.get(identity),
            'route_player2': ROUTE_PLAYER2.get(identity), 'cpu_stock_only': CPU_STOCK_ONLY.get(identity)}


def route_stops(identity: str) -> list[str]:
    """The known stop of an install, as the words `route_warnings` carries: [] for an install that is not in the table."""
    note = ROUTE_STOPS.get(identity)
    return [f'known stop (panel of 13 November 2026): {note}'] if note else []


def answered_route(answer: dict, frames: int, key_exit: int, generic=None) -> list[tuple[int, int, str, int, int]]:
    """A route of an install that must answer a screen first: the answer, then a generic route (`generic(frames)`, the main route by
    default) from `then` on, without the kinds of event the answer drops."""
    then = answer['then']
    follow = generic(frames - then) if generic else main_route(frames - then, key_exit)
    return sorted(list(answer['events']) + [(begin + then, end + then, kind, code, value)
                                            for begin, end, kind, code, value in follow if kind not in answer.get('drop', ())])


def explore_route(frames: int, key_exit: int) -> list[tuple[int, int, str, int, int]]:
    """A second, denser script (standard level and above): long holds of each direction with the fire held at times."""
    events = []
    t, bits = 200, (3, 2, 0, 1)
    n = 0
    while t + 100 < frames:
        events.append((t, t + 90, 'joy', bits[n % 4], 1))
        if n % 2:
            events.append((t + 20, t + 50, 'joy', 4, 1))
        t += 110
        n += 1
    for start in range(400, frames - 10, 600):
        if key_exit != 0x40:
            events.append((start, start + 4, 'key', 0x40, 1))
    return sorted(events)


# The menu keys of a long route, Amiga raw codes: Return, Space, Y, 1, 2, and F1-F4 (Pinball Dreams picks its table with them).
LONG_ROUTE_KEYS = (0x44, 0x40, 0x15, 0x01, 0x02, 0x50, 0x51, 0x52, 0x53)


def long_route(identity: str, index: int, frames: int, key_exit: int) -> list[tuple[int, int, str, int, int]]:
    """A long varied route (extended level and above), fully determined by the exact install; never the slave's quit key. It does not finish a game."""
    from .computer_routes import long_events
    return long_events(f'amiga-long:{identity}:{index}', frames, tuple(key for key in LONG_ROUTE_KEYS if key != key_exit))


ROUTE_PLAYER2 = amiga_rows.ROUTE_PLAYER2


CPU_STOCK_ONLY = amiga_rows.CPU_STOCK_ONLY


def route_events(identity: str, name: str, frames: int, key_exit: int, answered: bool = True) -> list[tuple[int, int, str, int, int]]:
    """The input script of route `name` ('main', 'explore' or 'long-N') of the exact install, `frames` long, as the conversion plays it: an
    answered install (ROUTE_ANSWERS) starts every route with its answer, unless `answered` is false (a qualification script replaces the main
    route). One place for the conversion and the tools that replay its routes."""
    answer = ROUTE_ANSWERS.get(identity) if answered else None
    if name == 'main':
        generic = None
    elif name == 'explore':
        generic = (lambda n: explore_route(n, key_exit))
    elif name.startswith('long-'):
        generic = (lambda n, index=int(name.split('-')[1]) - 1: long_route(identity, index, n, key_exit))
    else:
        raise ValueError(f'unknown Amiga route {name!r}')
    if answer:
        events = answered_route(answer, frames, key_exit, generic)
    else:
        events = generic(frames) if generic else main_route(frames, key_exit)
    player2 = ROUTE_PLAYER2.get(identity) if answered and name == 'main' else None
    if player2:      # the two-player route replaces the generic main route, cut to the route's frames
        events = sorted((begin, min(end, frames), kind, code, value) for begin, end, kind, code, value in player2['events'] if begin < frames)
    return events


def write_events(path: Path, events) -> Path:
    if len(events) > 4096:
        raise ConversionError('Too many Amiga route events.')
    # Bytes, not text: the same LF file on every system, so a route's script_sha256 compares across systems (G13).
    path.write_bytes(''.join(f'{b} {e} {kind} {code} {value}\n' for b, e, kind, code, value in events).encode('ascii'))
    return path


# --------------------------------------------------------------------------------------------------------- building
def machine_core(base: Path, emit) -> Path:
    from . import amiga_vamiga, amiga_vamiga_session
    with entry_lock(base / 'vamiga-lock', timeout=1800):
        return amiga_vamiga_session.adapt(amiga_vamiga.source(emit), base / 'vamiga')


def core_targets(base: Path) -> Path:
    """The targets file the reference build exports for its vAmiga Core, which every game of this SDK stamp links (the Core takes nothing
    from a game: native/amiga_machine/CMakeLists.txt)."""
    return base / 'reference' / 'build' / 'vacore-targets.cmake'


def route_workers(count: int) -> int:
    """How many of a phase's independent routes run side by side: the phase's core budget, read as the phase starts (one run is one
    thread), never more than the routes nor than the free memory holds. The routes of a phase share nothing but the read-only install;
    their results are kept and judged in route order."""
    from . import core_budget
    return core_budget.workers(count, per_worker_mb=ROUTE_PEAK_MB)


def cmake_build(build: Path, core: Path, *, emit, generated: Path | None = None, payload: Path | None = None, tools: bool = False,
                stamp: str = '', prebuilt: Path | None = None) -> Path:
    cmake, generator = toolchain()
    targets = ['amiga_player'] + (['amiga_moira_map'] if tools else [])
    run([cmake, '-S', ASSETS / 'native/amiga_machine', '-B', build, '-G', generator, *cmake_target_args(),
         f'-DRR_VAMIGA_CORE={core.as_posix()}', f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}',
         f'-DRR_AMIGA_GENERATED={generated.as_posix() if generated else ""}',
         f'-DRR_AMIGA_PAYLOAD_DIR={payload.as_posix() if payload else ""}', f'-DRR_AMIGA_TOOLS={"ON" if tools else "OFF"}',
         f'-DRR_AMIGA_STATE_INPUT={stamp}', f'-DRR_RECOMP_VERSION={__version__}',
         f'-DRR_VAMIGA_PREBUILT={prebuilt.as_posix() if prebuilt else ""}'], log=build / 'build.log')
    # The vAmiga Core is about 280 files: an hour, as for the CPS-1, so a slower PC (a 2-core Linux laptop took over ten
    # minutes) finishes it instead of timing out.
    from . import core_budget
    run([cmake, '--build', build, '--config', 'Release', '--parallel', str(core_budget.compile_jobs()), '--target', *targets],
        log=build / 'build.log', timeout=3600)
    return build_executable(build, PLAYER)


def reference_build(base: Path, core: Path, stamp: str, emit, model: Model = A500) -> tuple[Path, Path]:
    """The generic reference player (no game, no native step; both models run in it) and the opcode table of the model's CPU, built once
    per SDK stamp."""
    folder = base / 'reference'

    def core_built() -> bool:
        return core_targets(base).is_file() and any((folder / 'build' / 'vacore').glob('*VACore*'))
    with entry_lock(base / 'reference-lock', timeout=3600):
        ready = folder / 'ready.json'
        table = folder / model.table_name
        try:
            done = json.loads(ready.read_text(encoding='utf-8'))
            if (done.get('sdk') == stamp and Path(done['player']).is_file() and Path(done['map']).is_file() and table.is_file()
                    and core_built()):
                return Path(done['player']), table
        except (OSError, ValueError, KeyError):
            pass
        player = None
        try:
            done = json.loads(ready.read_text(encoding='utf-8'))
            if done.get('sdk') == stamp and Path(done['player']).is_file() and Path(done['map']).is_file() and core_built():
                player = Path(done['player'])
        except (OSError, ValueError, KeyError):
            pass
        if player is None:
            emit('Amiga: building the reference machine (vAmiga Core, interpreted CPU).')
            folder.mkdir(parents=True, exist_ok=True)
            with timings.phase('compile'):
                player = cmake_build(folder / 'build', core, emit=emit, tools=True, stamp=stamp)
        tool = build_executable(folder / 'build', 'amiga_moira_map')
        for name, cpu in (('moira-map-68000.txt', ''), (model.table_name, model.table_cpu)):
            if name == table.name or not (folder / name).is_file():
                result = spawn([tool, folder / name, *([cpu] if cpu else [])], cwd=folder, timeout=600, capture_output=True)
                check_exit(result, lambda _: ConversionError(f'Amiga: the opcode table {name} could not be written.'))
        atomic_json(ready, {'sdk': stamp, 'player': str(player), 'map': str(folder / 'moira-map-68000.txt')})
        return player, table


class VAmiga:
    """The machine a game is converted for: everything the conversion asks of it. This one is vAmiga's; the Amiga 500's second core
    (machine_cores.py) gives its own, `amiga_chips_game.Chips`, to the same conversion."""
    shares = True       # whether its paths go to other players; the qualified ones are then its own, and so is the record of the library. It reads others' either way

    def reference(self, base: Path, core: Path, stamp: str, emit, model: Model) -> tuple[Path, Path]:
        """The player of the reference runs (every instruction interpreted) and the opcode table of the model's CPU."""
        return reference_build(base, core, stamp, emit, model)

    def work(self, base: Path, source, model: Model) -> Path:
        """The work folder: the archive's identity, or for the A1200 one derived from it and the model (the same archive may be converted as both)."""
        return base / (source.sha256[:16] if model is A500 else hashlib.sha256(f'{source.sha256}:{model.number}'.encode()).hexdigest()[:16])

    def play_record(self, model: Model, source, output: Path, emit) -> tuple[dict, list]:
        """The player's own record of this game (F12): the report's `runtime_feedback`, and the rows."""
        from .feedback import ingest, records
        return ingest(model.feedback, source.sha256, output, emit=emit), records(model.feedback, source.sha256, FEEDBACK_KIND)

    def library(self, system: str) -> Path:
        """Where it keeps what its conversions learned."""
        return library_root(system)

    def notices(self, system: str) -> str:
        """The licence notices its games embed."""
        from .notices import notice_text
        return notice_text(system)

    def build(self, build: Path, base: Path, core: Path, *, emit, generated: Path, payload: Path, stamp: str) -> Path:
        """The game: its translated code and its install, on this machine."""
        return cmake_build(build, core, emit=emit, generated=generated, payload=payload, stamp=stamp, prebuilt=core_targets(base))

    def checked(self, report: dict, **run) -> dict:
        """The finished report as this machine completes it, before it is written."""
        return report


VAMIGA = VAmiga()


def extract_install(source, folder: Path, model: Model = A500) -> dict:
    """The slave and the data files, extracted from the archive into `folder` with an `install.txt` the reference player reads."""
    from . import amiga_floppy, amiga_media, amiga_whdload
    if is_floppy(source):
        return amiga_floppy.extract(source, folder, ntsc_install(source), model.number)
    blob = source.data()
    install = amiga_whdload.install(blob, choose=source.slave_path)
    if folder.exists():
        shutil.rmtree(folder)
    (folder / 'files').mkdir(parents=True)
    slave = amiga_media.extract(blob, next(m for m in amiga_media.members(blob) if m.name == install.slave_path))
    (folder / 'game.slave').write_bytes(slave)
    custom = amiga_whdload.custom_options(blob, install)
    lines = ['slave game.slave', f'ntsc {int(ntsc_install(source))}', *([f'model {model.number}'] if model is not A500 else []),
             *(f'custom {k + 1} {value}' for k, value in enumerate(custom) if value)]
    names = {}
    for n, (name, member) in enumerate(sorted(install.files.items())):
        if '\t' in name or '\n' in name:
            raise ConversionError(f'Amiga: an install file name the player cannot carry: {name!r}.')
        data = amiga_media.extract(blob, member)
        stored = f'files/{n:05d}.bin'
        (folder / stored).write_bytes(data)
        names[name] = stored
        lines.append(f'file {name}\t{stored}')
    if install.folders:                 # told to the player as names that end in '/', without a byte: the resload layer reads its folders from the names
        (folder / 'files/folder').write_bytes(b'')
        lines += [f'file {name}\tfiles/folder' for name in install.folders]
    (folder / 'install.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return {'install': install, 'slave': slave, 'files': names, 'folders': install.folders, 'custom': custom}


def recovery_record(source, extracted: dict, folder: Path) -> dict:
    """What a later reconversion needs to take the install back from the exported game without its archive (rom_from_export):
    each file the game holds by name and SHA-256, the data folder, and the icon's ToolTypes the conversion reads (no game byte)."""
    from . import amiga_media, amiga_whdload
    if is_floppy(source):
        return {'disks': [disk.metadata() for disk in source.disks]}
    blob, install = source.data(), extracted['install']
    icon = amiga_whdload.slave_icon(amiga_media.members(blob), install.slave_path)
    tooltypes = [] if icon is None else [
        text for text in amiga_whdload.icon_strings(amiga_media.extract(blob, icon))
        if amiga_whdload._CUSTOM.match(text.strip()) or amiga_whdload._DATA_TOOLTYPE.match(text.strip())]
    return {'slave': [install.slave_path, hashlib.sha256(extracted['slave']).hexdigest()], 'data_dir': install.data_dir,
            **({'folders': list(install.folders)} if install.folders else {}),
            'files': [[name, hashlib.sha256((folder / stored).read_bytes()).hexdigest()] for name, stored in sorted(extracted['files'].items())],
            'icon': None if icon is None else icon.name, 'tooltypes': tooltypes}


# The picture's columns (RR_AMIGA_PICTURE_WIDTH), the standard window's in it (320 lores pixels), and the narrowest picture that says
# where a game draws: a title or a panel narrower than that is placed anywhere.
PICTURE_COLUMNS, STANDARD_COLUMNS, FULL_SCREEN_COLUMNS = 704, (32, 672), 560


def display_window(results) -> tuple[int, int, int, int] | None:
    """The union of the display windows the reference runs saw (their reports' `view`: x, y, w, h in picture columns and
    lines), which the exported game shows instead of the overscan border; None when no run opened one.

    A union wider than the standard window on one side only, because of some screens (the menu of Pinball Dreams), leaves the others
    beside the middle. It takes the wider side's margin on both when more of the full screens the runs drew (`shown`: first column and
    one past the last, every 50 frames) are nearer the middle that way. A game drawn off the middle keeps its window."""
    results = list(results)
    boxes = [r['view'] for r in results if r.get('view')]
    if not boxes:
        return None
    x0, y0 = min(b[0] for b in boxes), min(b[1] for b in boxes)
    x1, y1 = max(b[0] + b[2] for b in boxes), max(b[1] + b[3] for b in boxes)
    if x0 <= STANDARD_COLUMNS[0] and x1 >= STANDARD_COLUMNS[1]:
        votes = 0
        for left, right in (s for r in results for s in r.get('shown') or () if s[1] - s[0] >= FULL_SCREEN_COLUMNS):
            now, centred = abs(left + right - x0 - x1), abs(left + right - PICTURE_COLUMNS)      # twice the distances
            votes += (centred + 2 < now) - (now + 2 < centred)
        if votes > 0:
            x0 = min(x0, PICTURE_COLUMNS - x1)
            x1 = PICTURE_COLUMNS - x0
    return x0, y0, x1 - x0, y1 - y0


def payload(project: Path, source, extracted: dict, folder: Path, title: str, mouse_game: bool, artwork,
            view: tuple[int, int, int, int] | None = None, kickstart: Path | None = None, model: Model = A500, machine: VAmiga = VAMIGA) -> dict:
    """The resources of the exported game: its install (as embedded files) and the Windows metadata."""
    from .metadata import write_game_metadata
    from .resources import embed_resources
    project.mkdir(parents=True, exist_ok=True)
    resources = {}
    marker = b'[Retro-Recomp]\0' + source.sha256.encode() + b'\0'
    branding = project / 'export-marker.bin'
    branding.write_bytes(marker)
    resources[299] = branding
    notices = project / 'notices.txt'
    notices.write_text(machine.notices(model.system), encoding='utf-8')
    resources[NOTICE_RESOURCE] = notices
    if kickstart is not None:
        resources[KICKSTART_RESOURCE] = kickstart
    blobs = [disk.read_bytes() for disk in extracted['disks']] if is_floppy(source) else [extracted['slave']]
    for n, blob in enumerate(blobs):    # 300: the slave, or a floppy game's disks from there on (it has no data file)
        resources[300 + n] = project / f'blob-{300 + n:03d}.bin'
        resources[300 + n].write_bytes(blob)
    rows = []
    for n, (name, stored) in enumerate(sorted(extracted['files'].items())):
        identifier = 301 + n
        path = project / f'blob-{identifier:03d}.bin'
        shutil.copyfile(folder / stored, path)
        resources[identifier] = path
        rows.append('{' + json.dumps(name, ensure_ascii=True) + f',{identifier}' + '},')
    rows += ['{' + json.dumps(name, ensure_ascii=True) + ',0},' for name in extracted.get('folders', ())]      # no resource: a folder has no byte
    header = ['#ifndef RR_AMIGA_PAYLOAD_H', '#define RR_AMIGA_PAYLOAD_H',
              '#define RR_AMIGA_GAME_TITLE ' + json.dumps(title, ensure_ascii=True),
              '#define RR_AMIGA_SOURCE_IDENTITY ' + json.dumps(source.sha256),
              # The folder of the files the install saves: the archive's, shared by the games of an archive of several as by the
              # slaves of one WHDLoad folder (Bloodwych's Extended Levels transfer a Bloodwych position); quick states stay per game.
              '#define RR_AMIGA_SAVES_IDENTITY ' + json.dumps(source.archive_sha256 or source.sha256),
              f'#define RR_AMIGA_NTSC {int(ntsc_install(source))}', f'#define RR_AMIGA_MOUSE_GAME {int(mouse_game)}',
              *(['#define RR_AMIGA_MODEL RR_AMIGA_MODEL_A1200'] if model.number == 1200 else []),
              *(['#define RR_AMIGA_CPU_STOCK_ONLY 1'] if source.sha256 in CPU_STOCK_ONLY else []),
              *(['#define RR_AMIGA_CD32_PAD 1'] if cd32_pad(source, extracted['slave']) else []),
              *(['#define RR_AMIGA_CUSTOM {' + ','.join(f'{value}u' for value in extracted['custom']) + '}'] if not is_floppy(source) else []),
              *(f'#define RR_AMIGA_VIEW_{axis} {value}' for axis, value in zip('XYWH', view or (0, 0, 0, 0))),
              *(['#define RR_AMIGA_DISK_RESOURCE 300', f'#define RR_AMIGA_DISK_COUNT {len(source.disks)}', f'#define RR_AMIGA_DISK_START {source.start}']
                if is_floppy(source) else ['#define RR_AMIGA_SLAVE_RESOURCE 300']),
              *(['#define RR_AMIGA_DISK_CUES {' + ','.join(f'{{{int(kind == "picture")},0x{value:x}ull,{disk}u,{press}}}' for kind, value, disk, press in extracted['cues']) + '}']
                if extracted.get('cues') else []),
              *([f'#define RR_AMIGA_KICKSTART_RESOURCE {KICKSTART_RESOURCE}'] if kickstart is not None else []),
              'typedef struct {const char *name;unsigned resource;} RrAmigaPayloadFile;',
              'static const RrAmigaPayloadFile rr_amiga_files[]={', *rows, '{0,0}};',
              f'#define RR_AMIGA_FILE_COUNT {len(rows)}u',
              'static const volatile unsigned char rr_amiga_export_marker[]={' + ','.join(str(c) for c in marker) + '};', '#endif']
    (project / 'amiga_payload.h').write_text('\n'.join(header) + '\n', encoding='utf-8')
    (project / 'runtime_feedback_config.h').write_text(f'#define RR_FEEDBACK_SYSTEM "{model.feedback}"\n#define RR_FEEDBACK_IDENTITY "{source.sha256}"\n', encoding='ascii')
    if not (project / 'game.ico').is_file():
        shutil.copy2(ASSETS / 'assets/Retro-Recomp.ico', project / 'game.ico')
    metadata = write_game_metadata(project, title, executable_name(title), light_phaser=False, icon=True, standard='native', system_id=model.system)
    (project / 'game_metadata.rc').write_bytes((project / 'game_resources.rc').read_bytes())
    if os.name == 'nt':
        lines = ['#pragma code_page(65001)'] + [f'{identifier} RCDATA ' + json.dumps(path.as_posix(), ensure_ascii=False)
                                                for identifier, path in resources.items()]
        (project / 'game_resources.rc').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    else:
        embed_resources(project, resources)
    return metadata


def read_observations(path: Path, system: str = 'amiga') -> list[tuple[int, str]]:
    """The (pc, words) of an observation file, every one checked against the Amiga's apertures; one window kept per instruction.

    The player records 12 bytes at each pc (14 on the A1200), more than most instructions: the words after one are data or the next instruction, and the
    generator cuts them off (`amiga_codegen.write_steps`, `sweep`: only the instruction and its opcode count). So windows that start with the
    same instruction are one sample here (the lowest window kept), and the bound counts instructions. Armageddon Man (player's report 293,
    1.15.0): a `move.w` and an `rts` before a buffer its game rewrites gave 1,058,476 windows on one route for 1,248 addresses."""
    observed = get_profile(system).observed_code
    from .m68k_media_knowledge import exact
    isa = MODELS[system].isa
    samples: dict[tuple[int, str], str] = {}
    for line in path.read_text(encoding='ascii').splitlines():
        pc, words = line.split()
        pc = int(pc, 16)
        observed.check_sample(pc, words)
        # A window shorter than its instruction stays a sample of its own (the generator leaves it interpreted).
        key = (pc, exact(words, isa) or words)
        kept = samples.get(key)
        if kept is None or words < kept:
            samples[key] = words
        if len(samples) > 1048576:
            raise ConversionError('Amiga instruction observation bound exceeded.')
    return sorted((pc, words) for (pc, _), words in samples.items())


# The Kickstart code a game runs: its addresses only (never a byte) are kept, in the private memory beside the observations of
# that image. The words of each instruction come from this conversion's own runs (`<observations>.kick`, as they stand, a slave's
# patches included) and from the player's own image, both in the private work folder, when the steps are written, so the generated
# source and the game built from it belong to that player's image alone.
KICK_ADDRESSES = 'converter-kickstart-addresses.txt'
# The window a 256 KiB Kickstart (1.x) runs in, the one the machine's writable-ROM alias covers; the authored boot ROM below it is
# not the Kickstart.
KICK_WINDOW = (0xFC0000, 0x1000000)


def kick_window(kick) -> tuple[int, int]:
    """The window the player's Kickstart runs in: $FC0000 for a 256 KiB image (1.x), $F80000 for a 512 KiB one (3.x, the Amiga 1200's)."""
    return (0x1000000 - 0x80000, 0x1000000) if getattr(kick, 'size', None) == 0x80000 else KICK_WINDOW


def read_kick_addresses(path: Path, window: tuple[int, int] = KICK_WINDOW) -> set[int]:
    """The Kickstart addresses of an observation (`<observations>.kick`, or the private memory): one hex address a line."""
    found = set()
    for line in Path(path).read_text(encoding='ascii').splitlines():
        pc = int(line, 16)
        if pc & 1 or not window[0] <= pc < window[1]:
            raise ValueError('Unsupported Kickstart address.')
        found.add(pc)
        if len(found) > 262144:
            raise ConversionError('Amiga Kickstart observation bound exceeded.')
    return found


def read_kick_observation(path: Path, window: tuple[int, int] = KICK_WINDOW) -> set[tuple[int, str]]:
    """(address, words) of a run's `<observations>.kick`, in the private work folder: the Kickstart's instructions as they stood."""
    found = set()
    for line in Path(path).read_text(encoding='ascii').splitlines():
        address, words = line.split()
        pc = int(address, 16)
        if pc & 1 or not window[0] <= pc < window[1]:
            raise ValueError('Unsupported Kickstart address.')
        if not re.fullmatch('(?:[0-9a-f]{4}){1,8}', words):
            raise ValueError('Invalid Kickstart words.')
        found.add((pc, words))
        if len(found) > 262144:
            raise ConversionError('Amiga Kickstart observation bound exceeded.')
    return found


def kick_samples(addresses: set[int], image: bytes) -> set[tuple[int, str]]:
    """(address, words) of those Kickstart instructions with the words of the player's own image (256 KiB, at $FC0000). Made in
    memory for the generator; never stored. No address (an install without a Kickstart): nothing."""
    if not addresses:
        return set()
    if len(image) & (len(image) - 1) or not image:
        raise ConversionError('Amiga: the Kickstart image has an unexpected size.')
    samples = set()
    for pc in addresses:
        words = image[pc & (len(image) - 1):][:12]
        words = words[:len(words) // 2 * 2]
        if words:
            samples.add((pc, words.hex()))
    return samples


def read_memory_image(path: Path) -> list:
    """The regions a route's run left in memory (`--memory-image`): (start address, bytes), in the conversion's private work folder only."""
    data = Path(path).read_bytes()
    regions, at = [], 0
    while at < len(data):
        start, size = int.from_bytes(data[at:at + 4], 'big'), int.from_bytes(data[at + 4:at + 8], 'big')
        regions.append((start, data[at + 8:at + 8 + size]))
        at += 8 + size
    return regions


def blitter_counts(report: dict) -> dict:
    """The Blitter's counters of a run: native is a specialised routine, interpreted is vAmiga's microprogram. Words of a copy blit, steps of a line blit; a line blit is always interpreted."""
    shapes = [{'bltcon0': f'{con0:03x}', 'bltcon1': f'{con1:02x}', 'line': bool(con1 & 1), 'has_routine': bool(routine), 'native_blits': native_blits, 'native_words': native_words,
               'interpreted_blits': interpreted_blits, 'interpreted_words': interpreted_words}
              for con0, con1, routine, native_blits, native_words, interpreted_blits, interpreted_words in (report.get('blitter') or {}).get('shapes', ())
              if native_blits or interpreted_blits]
    copies = [shape for shape in shapes if not shape['line']]
    lines = [shape for shape in shapes if shape['line']]
    return {'native_blits': sum(shape['native_blits'] for shape in copies), 'native_words': sum(shape['native_words'] for shape in copies),
            'interpreted_blits': sum(shape['interpreted_blits'] for shape in copies), 'interpreted_words': sum(shape['interpreted_words'] for shape in copies),
            'line_blits': sum(shape['interpreted_blits'] for shape in lines), 'line_steps': sum(shape['interpreted_words'] for shape in lines),
            'left_midway': (report.get('blitter') or {}).get('left_midway', 0), 'shapes': shapes}


def display_counts(report: dict) -> dict:
    """Agnus's and Denise's counters of a run; both stay emulated. A batched line ran its bitplane slots behind barriers instead of one event each; a line given
    back went on vAmiga's events from a change of its plan on. A line passed in one loop wrote its texture row without the separate translate pass. An idle disk
    controller's events were caught up in one batch, at their own instant or at a barrier; an idle sprite's slot events were left out (Paula and Agnus stay emulated)."""
    counts = report.get('agnus_denise') or {}
    lines = list(counts.get('bitplane_lines', (0, 0, 0)))
    words = list(counts.get('bitplane_words', (0, 0)))
    passes = list(counts.get('line_pass', (0, 0)))
    disk = list(counts.get('disk_idle', (0, 0, 0, 0)))
    return {'bitplane_lines_batched': lines[0], 'bitplane_lines_on_events': lines[1], 'bitplane_lines_given_back': lines[2],
            'bitplane_words_batched': words[0], 'bitplane_words_on_events': words[1], 'visible_lines_one_pass': passes[0], 'visible_lines_general_pass': passes[1],
            'disk_idle_batches': disk[0], 'disk_idle_batches_at_event': disk[1], 'disk_idle_batches_at_barrier': disk[2], 'disk_events_held_back': disk[3],
            'sprite_slot_events_left_out': counts.get('sprite_slots_left_out', 0)}


def walk_record(windows: list, observed, system: str) -> tuple[list, list]:
    """The walk of a player's own record (retrorecomp/m68k_record_walk.py). The Amiga 500's goes through `amiga_codegen.walk_records`, the 68000's
    lengths by opcode. The 68EC020 of the Amiga 1200 also reads its extension words for a length (a full extension word makes an instruction longer
    than its first word says), so its walk takes `m68020_lengths.length`, the lengths its sweep and its translator use (1.7.7; before, an A1200
    record was walked with its opcodes' brief lengths and lost its alignment after such an instruction: guarded code that never ran, not wrong
    code). Kept here and not in `amiga_codegen`, a generator source pinned for the qualified paths, whose walk of the Amiga 500 does not change. The stops are `amiga_codegen.walk_records`' own: Moira's illegal, line A and line F handlers."""
    from . import amiga_codegen
    from .amiga_knowledge import SYSTEM_A1200
    if system != SYSTEM_A1200:
        return amiga_codegen.walk_records(windows, observed=observed)
    from .m68020_lengths import length
    from .m68k_record_walk import walk_windows
    return walk_windows(windows, observed=observed, words=amiga_codegen._WORDS.__getitem__,
                        stops=lambda opcode: amiga_codegen._MAP[opcode][0] in ('Illegal', 'LineA', 'LineF'), size=length)


def generate(project: Path, samples: list, table: Path, images: list = (), reports=(), windows: list = (), system: str = 'amiga') -> dict:
    """The native code of these observations, of what a sweep reaches from them over these images of memory, of the Blitter shapes these reports saw and of the windows of a player's own record (amiga_codegen)."""
    from . import amiga_codegen, m68k_observed
    observed = get_profile(system).observed_code
    amiga_codegen.load_opcode_map(table)
    project.mkdir(parents=True, exist_ok=True)
    m68k_observed.write_step_semantics(project, observed.load_bodies(None), observed.prefix, lambda text: text)
    learned, walked = walk_record(windows, observed, system)
    cut: dict = {}
    swept = amiga_codegen.sweep(samples, images, observed=observed, cut=cut)
    steps = amiga_codegen.write_steps(project, samples, observed=observed, swept=swept, shapes=amiga_codegen.blit_shapes(reports), learned=learned,
                                      walked=walked)
    return {**steps, 'opcode_table_sha256': file_sha256(table), 'sweep_cut': cut}


def no_picture_hint(source, model: Model) -> str:
    """What the message of a conversion without a picture suggests: the other Amiga. On the Amiga 500, some installs need a faster processor.
    On the Amiga 1200, an install whose slave asks for neither a 68020 nor AGA (`amiga.slave_wants_a1200`) was sent there by its folder or by
    the player, and may play on the Amiga 500: Alpha-1 (player's report 295, 1.15.0), one archive in both folders, plays there and stays
    black here."""
    if is_floppy(source):
        return ' Its disk may need another Kickstart, or its copy protection may not be in the image.'
    if model is A500:
        return ' Some installs need a faster processor: try it as an Amiga 1200 game.'
    from .amiga import slave_wants_a1200
    if not slave_wants_a1200(source.path, source.slave_path):
        return ' Its slave asks for neither a 68020 nor AGA: try it as an Amiga 500 game.'
    return ''


# ---------------------------------------------------------------------------------------------------------- replays
# A route the game ends itself (resload_Abort with TDREASON_OK: its own Quit) is a valid reference when it ran this long: every
# later run of that route (native passes, the compressed copy, the state continuation) may end the same way, and its trace and
# resload log, the final Abort included, must still equal the reference's.
MIN_ENDED_ROUTE_FRAMES = 1000


def read_result(path: Path) -> dict:
    """The player's report of a run. Its error may name a file of the install, written as the Amiga holds it, in Latin-1 (Cogans Run's
    program has a no-break space in its name): read as such when the report is not UTF-8, so that the error itself is told."""
    data = Path(path).read_bytes()
    try:
        return json.loads(data.decode('utf-8'))
    except UnicodeDecodeError:
        return json.loads(data.decode('latin-1'))


def replay(binary: Path, folder: Path, frames: int, events: Path, *, install: Path | None = None, reference: bool = False,
           observe: bool = False, extra=(), game_may_quit: bool = False) -> dict:
    folder.mkdir(parents=True, exist_ok=True)
    args = [str(binary), '--headless', '--frames', str(frames), '--report', str(folder / 'result.json'), '--trace', str(folder / 'trace.tsv'),
            '--input-events', str(events), '--resload-log', str(folder / 'resload.log'), '--capture', str(folder / 'frame.ppm')]
    if install:
        args += ['--install', str(install), '--saves', str(folder / 'saves')]
    if reference:
        args.append('--reference-cpu')
    if observe:
        args += ['--observations', str(folder / 'observations.txt')]
    args += [str(value) for value in extra]
    with (folder / 'stdout.log').open('wb') as out, (folder / 'stderr.log').open('wb') as err:
        result = spawn(args, cwd=folder, timeout=max(600, frames // 4), stdout=out, stderr=err)
    if result.returncode not in (0, 2):
        raise ConversionError(replay_failure(folder, result.returncode, frames))
    report = read_result(folder / 'result.json')
    if report.get('stopped') and game_may_quit and report.get('quit') and report.get('frames', 0) >= MIN_ENDED_ROUTE_FRAMES:
        report['ended_by_game'] = True
        return report
    if report.get('stopped'):
        raise ConversionError(f'Amiga: the install stopped at frame {report.get("frames")}: {report.get("error")}')
    if report.get('frames') != frames:
        raise ConversionError('Amiga validation returned an incomplete run.')
    return report


def with_disk_changes(source, routes, player: Path, install: Path, checks: Path) -> tuple[list, list, dict]:
    """The routes of a floppy game of several disks, its requests for a disk as cues of the player (written in `install`'s install.txt), and
    the changes each route then makes (`amiga_floppy.plan_changes`, `cues_at`), all found on the reference. A long route is planned like
    the others."""
    from . import amiga_floppy
    listing = install / 'install.txt'
    plain = listing.read_text(encoding='utf-8')

    def play(name, label, events, length):
        """One reference run: the report of its drive, and the picture and the address of each of its frames."""
        folder = checks / f'disks-{name}' / label
        folder.mkdir(parents=True, exist_ok=True)
        script = write_events(folder / 'inputs.txt', events)
        try:
            drive = replay(player, folder, length, script, install=install, reference=True)['drive']
            with (folder / 'trace.tsv').open(encoding='ascii') as trace:
                next(trace)
                rows = [(int(video, 16), int(pc, 16)) for _, video, _, _, pc, _ in (line.split('\t', 5) for line in trace)]
            return drive, rows
        finally:
            (folder / 'trace.tsv').unlink(missing_ok=True)

    def planned(route):
        name, frames, events = route
        last = {}

        def run(trials):
            def one(numbered):
                n, (changes, length) = numbered
                drive, rows = play(name, f'{len(changes)}-{length}-{n}', sorted([*events, *changes]), length)
                if length == frames:
                    last[len(changes)] = drive, rows
                return drive
            return replay_routes(list(enumerate(trials)), one, workers=route_workers(len(trials)))
        changes = amiga_floppy.plan_changes(run, len(source.disks), source.start, frames)
        drive, rows = last.get(len(changes)) or play(name, 'last', sorted([*events, *changes]), frames)
        made = sorted([(begin, disk, True) for begin, _, _, disk, _ in changes] + [(frame, disk, bool(press)) for frame, disk, press in drive['changed']])
        cues = [cue for frame, disk, press in made for cue in amiga_floppy.cues_at(rows, frame, disk, press)]
        return changes, made, cues
    plans = replay_routes(routes, planned, workers=route_workers(len(routes)))
    answers: dict = {}                  # a request met twice needs fire only if it did both times
    for kind, value, disk, press in (cue for _, _, cues in plans for cue in cues):
        answers[kind, value, disk] = min(press, answers.get((kind, value, disk), 1))
    found = [(*key, press) for key, press in answers.items()]
    choices = [found, [cue for cue in found if cue[0] == 'loop'], [cue for cue in found if cue[0] == 'picture'], []]
    for n, cues in enumerate(choices):
        cues = cues[:amiga_floppy.MOST_CUES]
        if cues in [other[:amiga_floppy.MOST_CUES] for other in choices[:n]]:
            continue
        listing.write_text(plain + ''.join(f'cue {kind} {value:x} {disk} {press}\n' for kind, value, disk, press in cues), encoding='utf-8')

        def checked(numbered):
            (name, frames, events), (changes, made, _) = numbered
            drive, _ = play(name, f'cues-{n}', events, frames)
            wanted = [change[:2] for change in made]
            if amiga_floppy.cues_hold(wanted, drive):
                return True, (name, frames, events), drive['changed']
            # The player does not make every change of this route by itself: they stay in the script.
            return not changes and drive['refused'][1] <= len(drive['changed']), (name, frames, sorted([*events, *changes])), [[frame, disk, 0] for frame, disk in wanted]
        results = replay_routes(list(zip(routes, plans)), checked, workers=route_workers(len(routes)))
        if all(result[0] for result in results) or not cues:
            return [route for _, route, _ in results], cues, {route[0]: made for _, route, made in results}
    raise AssertionError('the empty choice always returns')


def replay_failure(folder: Path, code: int, frames: int) -> str:
    """The message of a replay that ended with an error. The player writes a line on its error output before each of its own failures
    (`fail` in amiga_player.c), so an exit with nothing written there was not the player's: on Windows, code 1 with no message is what
    ending a process from outside gives (the Task Manager, a closed parent). Said as such, with the last frame its trace reached
    (1869, 16 November 2026: a reference run ended at frame 1145 that, run again, reached its 3,600 frames)."""
    message = (folder / 'stderr.log').read_text(encoding='utf-8', errors='replace').strip()[-2000:]
    if message:
        return f'Amiga replay failed (exit code {code}): {message}'
    reached = 0
    try:
        with (folder / 'trace.tsv').open('rb') as trace:
            reached = max(0, sum(1 for _ in trace) - 1)
    except OSError:
        pass
    return (f'Amiga replay ended with exit code {code} at frame {reached} of {frames}, with no message from the player: it was stopped from '
            'outside (a process ended from the Task Manager, or the converter closed), not by the game. Converting again normally passes.')


def trace_rows(path: Path):
    with path.open('r', encoding='ascii', newline='') as stream:
        next(stream)
        for line in stream:
            values = line.rstrip('\r\n').split('\t')
            yield FrameRow(int(values[0]), values[1], sound=values[2], ram=values[3], pc=values[4])


def trace_digests(path: Path) -> dict:
    """One digest per kind of evidence of a route's trace (CPU registers, RAM, picture, sound), over its frames in order."""
    rows = [line.split('\t') for line in Path(path).read_text(encoding='ascii').splitlines()]
    header, body = rows[0], rows[1:]
    registers = [i for i, name in enumerate(header) if name in ('PC', 'SR') or (name[:1] in ('D', 'A') and name[1:].isdigit())]
    columns = {'cpu_hash': registers, 'ram_hash': [header.index('ram')], 'image_hash': [header.index('video')], 'pcm_hash': [header.index('pcm')]}
    return {name: hashlib.sha256('\n'.join(' '.join(row[i] for i in indexes) for row in body).encode('ascii')).hexdigest()
            for name, indexes in columns.items()}


# What a resumed process is not compared on: nothing. vAmiga's snapshot leaves out the state of its sound path (the samplers' pending
# samples, the filters' memory, the sub-sample fraction, the volume ramps); the adapted core saves and restores exactly those, so the
# samples after a load equal an unbroken run's. The tuple stays for a column a later machine may have to exempt.
CONTINUATION_IGNORED = ()
# The quick state (G6): saved this many frames before the main route's end, continued by a fresh process to that end.
STATE_SETTLE = 600
# native/amiga_machine/amiga_session.cpp, StateHead: magic 16, ABI 72, the install's identity 72, frame 8, inputs 12, the
# snapshot's and the sound's sizes 8, reserved 4, checksum 8.
STATE_HEADER = 200
STATE_OFFSETS = {'magic': 0, 'abi': 16, 'identity': 88, 'frame': 160, 'joystick': 168, 'snapshot-size': 180, 'audio-size': 184, 'port1': 188,
                 'checksum': 192}


def damaged_states(state: bytes) -> dict[str, bytes]:
    """Damaged copies of an Amiga quick state, by what is wrong with them: the game must refuse every one (exit 4) and leave it as it
    was (conversion_gates.check_quick_states). A changed byte anywhere is caught by the checksum, a cut or a longer file by the sizes."""
    def flipped(offset: int) -> bytes:
        data = bytearray(state)
        data[offset] ^= 0x80
        return bytes(data)
    return {'empty': b'', 'header-cut': state[:STATE_HEADER // 2], 'one-byte-short': state[:-1], 'one-byte-longer': state + b'\0',
            'body-cut': state[:len(state) // 2], **{label: flipped(offset) for label, offset in STATE_OFFSETS.items()},
            'resload': flipped(STATE_HEADER), 'payload': flipped(len(state) // 2), 'last-byte': flipped(len(state) - 1),
            'not-a-state': b'not a state.' * 4096}


def trace_table(path: Path) -> list[tuple]:
    """A route's trace rows (frame numbers included, they are the machine's) on every column but CONTINUATION_IGNORED."""
    lines = Path(path).read_text(encoding='ascii').splitlines()
    header = lines[0].split('\t')
    keep = [i for i, name in enumerate(header) if name not in CONTINUATION_IGNORED]
    return [tuple(line.split('\t')[i] for i in keep) for line in lines[1:]]


def game_entry(source, kick=None, system: str = 'amiga', machine: VAmiga = VAMIGA) -> Path:
    """The private memory of a game; an install run with a Kickstart keeps its own per Kickstart (its SHA-256's first 16
    digits), so two players' different images never mix observations."""
    entry = machine.library(system) / source.game_key
    return entry / f'kick-{kick.sha256[:16]}' if kick is not None else entry


# The Amiga 1200's memory since 1.20.0 (Arthur, 20 December 2026: « Pour tous », after a ten-game measure): every ExpMem in the fast RAM
# at $200000 and the slave area at the start of the slow RAM (native/amiga_machine/amiga_session.cpp, exp_in_fast). Before, an ExpMem that
# fitted sat at $C00000 with the slave area after it. For those installs the code of ExpMem and of the slave area changed address, the chip
# RAM did not: an address of the slow RAM remembered or received from before means something else now, one of the chip RAM the same, and
# one of the fast RAM can only come from now (the old layout had no fast RAM for them). So what the library remembers, the paths offered
# (the shared base, imported files, the player's own record) and the player's F12 record lose their rows in the slow RAM for those installs;
# the fresh runs of each conversion observe the slave area again.
SLOW_RAM = (0xC00000, 0xD80000)


def moved_window(model: 'Model', exp_mem: int) -> tuple[int, int] | None:
    """The addresses (low, end) whose meaning the 1.20.0 layout changed for an install of `model` with this ws_ExpMem, or None when
    nothing moved: the Amiga 500, an install without ExpMem, or one whose ExpMem was already in fast RAM (too large for the slow RAM)."""
    size = abs(int(exp_mem or 0))
    if model.system != 'a1200' or not size:
        return None
    slave_area = (SLOW_RAM[0] + size + 0xFFF) & ~0xFFF
    return None if slave_area + 0x7FFF0 >= SLOW_RAM[1] else SLOW_RAM


def outside(window, pairs) -> list:
    """The (address, ...) pairs not in `window` (all of them when `window` is None)."""
    return [pair for pair in pairs if window is None or not window[0] <= pair[0] < window[1]]


def record_outside(model: 'Model', window, record):
    """The player's own record without its span rows in `window` (the Kickstart rows stay), or the record itself when it has none there
    or cannot be read; None when nothing would be left."""
    if window is None or not isinstance(record, dict):
        return record
    knowledge = model.knowledge
    try:
        knowledge.validate_record(record)
        hints = knowledge.hints(record)
    except (ValueError, KeyError, TypeError):
        return record
    kept = {(name, row) for name, row in hints if name != knowledge.span_path or not window[0] <= row[0] < window[1]}
    if kept == hints:
        return record
    return knowledge.rebuild(record, kept) if kept else None


def exact_pairs(pairs, isa=None) -> set:
    """The (pc, words) of observed 12-byte windows cut to the instruction each starts with (`m68k_media_knowledge.exact`): the form of a shared
    path, and of the instructions rebuilt from one. A window that does not hold a whole instruction is left out."""
    from .m68k_media_knowledge import MC68000, exact
    return {(pc, words) for pc, words in ((pc, exact(words, isa or MC68000)) for pc, words in pairs) if words}


def install_media(source) -> bytes | None:
    """The install's media as the shared paths count it (`amiga_knowledge.install_content`), or None when it cannot be read: the sharing is
    then left out and the conversion goes on."""
    from . import amiga_knowledge
    if is_floppy(source):
        return None                     # a floppy game's paths are not shared yet: they stay in the player's own library
    try:
        return amiga_knowledge.install_content(source.data(), source.slave_path)
    except (OSError, ValueError, KeyError, StopIteration):
        return None


def shared_hints(source, media, kick_image, *, use_library=True, model: Model = A500, moved=None, own=True) -> tuple[set, set, dict]:
    """(RAM rows, Kickstart addresses, info): the instructions the shared base, an imported file and this player's own record name for this
    install, rebuilt from the player's own install (and Kickstart), and what each gave or why it was ignored (`amiga_knowledge.shared_rows`).

    Build input only: the rows go to the generator and are never added to the observations the library keeps. They are read through the same
    checks as an observation file, so a record that names what the generator cannot take fails the conversion (and the batch then converts
    again without the imported discoveries; one that came from the player's own record is left out like the remembered observations).
    `moved` (`moved_window`): addresses whose meaning changed since the records were made; their rows are left out (`info['moved']`).
    `own`: False for a machine that is not the one these paths were qualified for (`VAmiga.shares`). A path names an instruction of the install, nothing of the
    chips, so every shared one is then a hint like another player's, and the library's record, which is the other machine's, is not read."""
    from . import amiga_knowledge, knowledge
    if media is None:
        return set(), set(), {'qualified': 0, 'library': 0, 'imported': 0, 'ignored': {'install': 'unreadable'}}
    qualified, imported = knowledge.qualified_game(model.system, source.game_key), knowledge.imported_game(model.system, source.game_key)
    rows, info = model.knowledge.shared_rows(source.game_key, media, kick_image, qualified=qualified if own else None, imported=imported,
                                             library=amiga_knowledge.library_record(source.game_key, model.system) if own and use_library else None)
    if not own and qualified:
        more, said = model.knowledge.shared_rows(source.game_key, media, kick_image, imported=qualified)
        rows, info = rows + more, {**info, 'imported': info['imported'] + said['imported'], 'ignored': {**said['ignored'], **info['ignored']}}
    if moved is not None:
        kept = outside(moved, rows)
        info['moved'] = len(rows) - len(kept)
        rows = kept
    observed = get_profile(model.system).observed_code
    ram, kick = set(), set()
    low, end = model.knowledge.firmware_window       # the Kickstart's window of this model: $FC0000 (A500), $F80000 (A1200)
    for pc, words in rows:
        if low <= pc < end:
            kick.add(pc)
        else:
            observed.check_sample(pc, words)
            ram.add((pc, words))
    return ram, kick, info


def played_pairs(windows) -> list[tuple[int, str]]:
    """The (pc, words) of the player's own record (F12, kind 22: 16-byte windows at an interpreted RAM instruction of a real session) in the
    form of an observation: the window as words, which `exact_pairs` cuts to the instruction that ran. The instructions a walk finds after it
    are not among them (nothing says they ran)."""
    return [(address, bytes(data[:len(data) // 2 * 2]).hex()) for address, data in windows or () if len(data) >= 2]


def promoted_record(source, media, kick_image, fresh_observed, fresh_kick, model: Model = A500, played=(), moved=None) -> tuple[dict | None, dict | None]:
    """(record, counts) of this conversion's fresh reference runs and of the instructions the player's game ran during play that this
    conversion made native (`played`, from `played_pairs`; 1.7.9, the owner's decision of 16 November 2026: play reaches code the routes do
    not, and other players gain it), merged with the player's own record of the install (`amiga_knowledge.promote`). `counts['play']` says
    what play added: the instructions it named that the fresh runs did not see (`new`) and how many of those sit in the install (`tied`,
    `anchored`) or stay private (code a game unpacks or builds). (None, None) when the media cannot be read or the record cannot be made (the
    conversion is not failed for it). `moved` (`moved_window`): the held record's rows there are dropped before the merge."""
    from . import amiga_knowledge
    if media is None:
        return None, None
    fresh = exact_pairs(fresh_observed, model.isa)
    play = exact_pairs(played, model.isa)
    new = sorted(play - fresh)
    try:
        record, counts = model.knowledge.promote(source.game_key, media, kick_image, [{'pc': pc, 'words': words} for pc, words in sorted(fresh | play)],
                                                 sorted(fresh_kick), previous=record_outside(model, moved, amiga_knowledge.library_record(source.game_key, model.system)))
        ram = model.knowledge.translate(media, None, [{'pc': pc, 'words': words} for pc, words in new], ())[2]['ram']
    except ValueError:
        return None, None
    counts['play'] = {'offered': len(play), 'new': len(new), 'tied': ram['tied'], 'anchored': ram['anchored'], 'private': ram['private']}
    return record, counts


# What a shared record is made of (the report's `knowledge.source`, the library's `record_source`).
RECORD_SOURCE = "fresh reference runs of this conversion and the instructions the player's game ran on the interpreter in play (F12) that it made native"


def knowledge_block(record, promotion, hints_used, received=None, model: Model = A500) -> dict:
    """The report's `knowledge` section. `shared` says whether the Amiga is in the sharing at all (`path_profiles.EXPERIMENTAL_SHARED`), not
    that this conversion shared anything. `received`: what the received paths gave (`m68k_media_knowledge.received_use`)."""
    from . import amiga_knowledge, path_profiles
    return {'machine_status': get_profile(model.system).status, 'shared': model.system in path_profiles.SHARED_SYSTEMS, 'record_format': amiga_knowledge.FORMAT,
            'cores': amiga_knowledge.engine(), 'record_sha256': amiga_knowledge.record_digest(record), 'paths': promotion['paths'],
            'promotion': {key: promotion[key] for key in ('ram', 'other_windows', 'malformed', 'kickstart', 'truncated', 'play')},
            'source': RECORD_SOURCE, 'use': dict(hints_used),
            'received': received or {'offered': 0, 'reached': 0, 'added': 0},
            'raw_words_stored': False, 'fresh_validation_required': True}


def keep_record(source, record, promotion, model: Model = A500) -> None:
    """The player's own record of the install (`amiga_knowledge.RECORD_FILE`), written under the game's lock: the paths of this conversion's
    fresh runs, merged with what the record already held (`promoted_record`)."""
    from . import amiga_knowledge
    entry = library_root(model.system) / source.game_key
    entry.mkdir(parents=True, exist_ok=True)
    with entry_lock(entry, timeout=1800):
        atomic_json(entry / amiga_knowledge.RECORD_FILE, {
            'schema': 1, 'system': model.system, 'game': source.game_key, 'private_development_only': True, 'fresh_reference_passed': True,
            'record': record, 'record_format': amiga_knowledge.FORMAT, 'cores': amiga_knowledge.engine(), 'record_source': RECORD_SOURCE,
            'record_counts': promotion})


def kickstart_fields(kick) -> dict:
    """The report's `kickstart` object: which image the install ran with, by numbers about it (never its bytes)."""
    known = kick.version or {}
    return {'used': True, 'version': known.get('version'), 'os': known.get('os'), 'model': known.get('model'), 'file': kick.file_name,
            'size': kick.size, 'crc16': kick.crc16, 'crc32': kick.crc32, 'sha256': kick.sha256, 'normalised': list(kick.normalisations),
            'player_supplied': True, 'stored_in_library': False, 'shared': False, 'embedded_in_export': True,
            'native': 'native code (Moira\'s code specialised) written from this player\'s own image in the conversion\'s private work folder; what still runs '
                      'on the interpreter is counted apart per route (final_checks.kickstart_interpreted)'}


def place_kickstart(folder: Path, kick) -> None:
    """The normalised image beside the extracted install (this conversion's private work folder), named in install.txt."""
    from . import amiga_kickstart
    (folder / 'kickstart.rom').write_bytes(amiga_kickstart.read_image(kick))
    with open(folder / 'install.txt', 'a', encoding='utf-8') as listing:
        listing.write('kickstart kickstart.rom\n')


# -------------------------------------------------------------------------------------------------------- conversion
def convert(path, **options):
    """One conversion. A conversion that fails after it merged what the library remembered of this install (earlier observations,
    Kickstart addresses) is tried once more without them, as a fresh one: remembered data only ever helps, so a file that is valid
    but wrong must not stop a game. On success the wrong data is dropped (the run's own replaces it in the library) and the report
    says so (`remembered_data`); a second failure is the failure."""
    trace: dict = {}
    try:
        return _convert_once(path, trace=trace, **options)
    except Exception as error:     # a failure anywhere after the remembered data was merged
        if not trace.get('remembered_used'):
            raise
        reason = ' '.join(str(error).split())[:240] or type(error).__name__
        options.get('emit', print)('Amiga: the conversion failed with the remembered observations (' + reason + '); '
                                   'trying once more without them.')
        return _convert_once(path, use_remembered=False, dropped_reason=reason, **options)


def cover_source(source, work: Path, title: str) -> Path:
    """The file the box search reads (artwork.resolve_cover keys its saved box by the file's SHA-256 and looks local images up by
    its name): the archive for an install of one game; for one game of an archive of several, a stand-in named after the game
    whose bytes are its identity, so that each game keeps a box of its own (review M1, 6 Dec 2026)."""
    if not source.variant:
        return source.path
    from .core import executable_name
    name = executable_name(title)
    name = name[:-4] if name.lower().endswith('.exe') else name       # Linux adds no suffix: never cut a title at its dot
    stand_in = work / 'cover-source' / (name + '.lha')
    stand_in.parent.mkdir(parents=True, exist_ok=True)
    stand_in.write_text(source.sha256, encoding='ascii')
    return stand_in


def load_remembered(memory: Path, kick, emit, moved=None) -> tuple[set, set, list]:
    """The (instructions, Kickstart addresses, what was ignored) the library remembers of this install; a file that cannot be read
    (damaged, or past the bounds of an observation) is ignored, never a reason to stop. `moved` (`moved_window`): addresses whose meaning
    changed since they were remembered, left out."""
    samples: set = set()
    addresses: set = set()
    ignored: list = []
    if kick is not None and (memory / KICK_ADDRESSES).is_file():
        try:
            addresses |= read_kick_addresses(memory / KICK_ADDRESSES, kick_window(kick))
        except (OSError, ValueError, ConversionError):
            ignored.append('kickstart addresses')
            emit('Amiga: the remembered Kickstart addresses are unreadable; this conversion uses its own only.')
    if (memory / OBSERVATIONS).is_file():
        try:
            remembered = read_observations(memory / OBSERVATIONS)
        except (OSError, ValueError, ConversionError):
            ignored.append('observations')
            emit('Amiga: the remembered observations are unreadable; this conversion uses its own only.')
        else:
            kept = outside(moved, remembered)
            if len(kept) < len(remembered):
                emit(f'Amiga: {len(remembered) - len(kept)} remembered instructions of the slow RAM are left out (the Amiga 1200\'s memory '
                     'changed in 1.20.0).')
            samples |= set(kept)
    return samples, addresses, ignored


def remembered_report(added_instructions: int, added_kick_addresses: int, dropped_reason: str | None, ignored: list | None = None) -> dict:
    """The report's `remembered_data`: what the library's memory added to this conversion, or why it was left out."""
    return {'used': bool(added_instructions or added_kick_addresses), 'added_instructions': added_instructions,
            'added_kickstart_addresses': added_kick_addresses, 'ignored_unreadable': list(ignored or []),
            'dropped_after_failure': dropped_reason is not None,
            **({'failure_with_remembered_data': dropped_reason} if dropped_reason is not None else {})}


def _convert_once(path, *, title=None, output=None, cover=None, use_cover=True, online_cover=True, passes=3, frames=3000, scan_level=None,
                  emit=print, qualification_events=None, use_remembered=True, dropped_reason=None, trace=None, system='amiga', variant='', machine: VAmiga = VAMIGA,
                  **unused):
    from .amiga import converter_available, read_input
    from . import amiga_whdload
    if not converter_available():
        raise ConversionError('The Amiga converter files are missing from this installation.')
    if unused.get('standard_override') not in (None, 'native', 'auto'):
        raise ConversionError('Amiga timing follows the install (PAL, or NTSC when its archive says so); PAL/NTSC overrides do not apply.')
    model = MODELS[system]
    started = time.perf_counter()
    level = resolve_scan_level(scan_level)
    source = read_input(path, variant)      # `variant`: one game of an archive of several (amiga.variants)
    # The player's own Kickstart, for an install that asks for one (slave header or resload_LoadKick): chosen from the
    # Options path by content, checked against the request, copied only into this conversion's work folder and the export.
    from . import amiga_floppy, amiga_kickstart
    floppy = is_floppy(source)
    disk_changes: dict = {}
    try:
        kick = amiga_floppy.kickstart(unused.get('amiga_kickstart'), source.title, model is not A500) if floppy else amiga_kickstart.require(unused.get('amiga_kickstart'), path, plain_68000=model is A500,
                                       slave=source.slave_path)
    except ValueError as exc:
        raise ConversionError(str(exc)) from None
    if kick is not None and model is A500 and not amiga_kickstart.runs_on_68000(kick):
        raise ConversionError(f'{source.title} asks for the Kickstart 3.1 of the Amiga 1200 or 4000, made for a 68020: the Amiga 500 cannot run it. Convert it for the Amiga 1200.')
    title = title or source.title
    if any(ord(c) < 32 for c in title) or len(title) > 160:
        raise ConversionError('Invalid Amiga game title.')
    stamp = sdk_stamp()
    # One folder per toolchain on Linux too: a build folder keeps its compiler in CMake's cache, so a conversion with the system's compilers
    # after one with Retro-Anvil (or the reverse) reused the other's and failed the same way (GitHub issue 22).
    base = ROOT / '.build/amiga' / (('win' if os.name == 'nt' else 'linux') + toolchain_suffix()) / stamp[:12]
    base.mkdir(parents=True, exist_ok=True)
    if not output:
        from .paths import games_directory
        output = games_directory(system_id=model.system) / 'datas/reports' / source.sha256
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=True)
    emit(f'Amiga: reading the game\'s floppy disks ({len(source.disks)}).' if floppy else 'Amiga: reading the WHDLoad install (slave and data files).')
    # The player's own record: only an interpreted instruction of a real session. It carries the same guard and counts apart; the routes below prove the game as usual.
    # The instruction each window starts with, once this conversion has made it native and passed, joins the shared record (`promoted_record`, 1.7.9).
    feedback, played = machine.play_record(model, source, output, emit)
    windows = [(row.address, row.data) for row in played] if use_remembered else []
    from .engine_checkouts import dependencies16
    dependencies16('md', emit)   # SDL and the shared 68000 decoder of the generator
    core = machine_core(base, emit)
    reference_player, table = machine.reference(base, core, stamp, emit, model)
    work = machine.work(base, source, model)
    with entry_lock(work / 'lock', timeout=3600):
        checks = Path(tempfile.mkdtemp(prefix='qa-', dir=work))
        extracted = extract_install(source, work / 'install', model)
        if kick is not None:
            place_kickstart(work / 'install', kick)
        slave: amiga_whdload.Slave = extracted['install'].slave
        moved = moved_window(model, slave.exp_mem)
        kept_windows = outside(moved, windows)
        if len(kept_windows) < len(windows):
            emit(f'Amiga: {len(windows) - len(kept_windows)} windows of the play record in the slow RAM are left out (the Amiga 1200\'s memory '
                 'changed in 1.20.0).')
        windows = kept_windows
        pad = cd32_pad(source, extracted['slave'])      # the reference runs hold the same pads as the exported game
        count = max(1000, min(int(frames or 3000), 36000))
        answer = ROUTE_ANSWERS.get(source.sha256) if qualification_events is None else None
        short = max(count, answer['frames']) if answer else count
        if floppy:
            count = short = max(short, amiga_floppy.MINIMUM_FRAMES if len(source.disks) == 1 else amiga_floppy.MINIMUM_FRAMES_SET)
        if qualification_events is None:
            routes = [('main', short, route_events(source.sha256, 'main', short, slave.key_exit))]
        else:
            routes = [('main', count, list(qualification_events))]
        if level != 'quick':
            routes.append(('explore', short, route_events(source.sha256, 'explore', short, slave.key_exit, answer is not None)))
        from .scan_levels import LONG_ROUTES, LONG_ROUTE_FRAMES
        for index in range(LONG_ROUTES.get(level, 0)):
            name = f'long-{index + 1}'
            routes.append((name, LONG_ROUTE_FRAMES, route_events(source.sha256, name, LONG_ROUTE_FRAMES, slave.key_exit, answer is not None)))
        if floppy and qualification_events is None:
            routes = [(name, frames_, events if name.startswith('long-') else amiga_floppy.repeated(
                lambda n, name=name: route_events(source.sha256, name, n, slave.key_exit), frames_)) for name, frames_, events in routes]
            if len(source.disks) > 1:
                emit('Amiga: finding when the game asks for its other disks.')
                with timings.phase('reference_runs'):
                    routes, extracted['cues'], disk_changes = with_disk_changes(source, routes, reference_player, work / 'install', checks)
                for name, _, events in routes:
                    scripted = any(kind == 'disk' for _, _, kind, _, _ in events)
                    changes = [f'disk {disk + 1} at frame {frame}{" (in the route)" if scripted else ""}' for frame, disk, _ in disk_changes[name]]
                    emit(f'Amiga: {name} route: {", ".join(changes) if changes else "no disk change"}.')
        scripts = {name: write_events(work / f'inputs-{name}.txt', events) for name, _, events in routes}
        emit(f'Amiga: fresh reference runs ({len(routes)} route(s) of {", ".join(str(f) for _, f, _ in routes)} frames, interpreted {model.cpu}).')
        def reference_run(route):
            name, frames_, _ = route
            return replay(reference_player, checks / f'reference-{name}', frames_, scripts[name], install=work / 'install',
                          reference=True, observe=True, game_may_quit=True,
                          extra=['--memory-image', checks / f'reference-{name}' / 'memory.bin', *(['--cd32-pad'] if pad else [])])
        with timings.phase('reference_runs'):
            expected = dict(zip((name for name, _, _ in routes),
                                replay_routes(routes, reference_run, workers=route_workers(len(routes)))))
        ended = {name: report['frames'] for name, report in expected.items() if report.get('ended_by_game')}
        for name, frames_ in ended.items():
            emit(f'Amiga: the game ended itself after {frames_} frames of the {name} route (its own Quit): the route ends there.')
        samples = set()
        for name, _, _ in routes:
            samples |= set(read_observations(checks / f'reference-{name}' / 'observations.txt', model.system))
        fresh_samples = len(samples)
        kick_addresses: set[int] = set()
        kick_observed: set[tuple[int, str]] = set()
        kick_image = b''
        if kick is not None:
            kick_image = (work / 'install' / 'kickstart.rom').read_bytes()
            for name, _, _ in routes:
                try:
                    kick_observed |= read_kick_observation(checks / f'reference-{name}' / 'observations.txt.kick', kick_window(kick))
                except (OSError, ValueError) as error:
                    raise ConversionError(f'Amiga {name}: the Kickstart addresses of the reference run are unreadable: {error}') from error
        # The fresh reference runs' own observations: with the player's play record that this conversion makes native, the sources of the shared record (`promoted_record`).
        fresh_observed, fresh_kick = set(samples), set(kick_observed)
        memory = game_entry(source, kick, model.system, machine)
        remembered = memory / OBSERVATIONS
        kick_addresses = {pc for pc, _ in kick_observed}
        before = (len(samples), len(kick_addresses))
        ignored: list = []
        if use_remembered:
            remembered_samples, remembered_addresses, ignored = load_remembered(memory, kick, emit, moved)
            samples |= remembered_samples
            kick_addresses |= remembered_addresses
        added = (len(samples) - before[0], len(kick_addresses) - before[1])
        if trace is not None and any(added):
            trace['remembered_used'] = True
        if dropped_reason is not None:
            emit('Amiga: the remembered observations are left out of this conversion; its own replace them in the library.')
        media = install_media(source)
        received_ram, received_kick, hints_used = shared_hints(source, media, kick_image or None, use_library=use_remembered, model=model, moved=moved, own=machine.shares)
        received_all = set(received_ram)           # for `knowledge.received`
        received_ram -= exact_pairs(samples, model.isa)      # what this conversion observed itself is generated from its own window
        if hints_used.get('library') and trace is not None:
            trace['remembered_used'] = True
        if received_ram or received_kick:
            emit(f'Amiga: {len(received_ram) + len(received_kick)} instructions named by shared or library paths are made native too '
                 '(rechecked like any other).')
        mouse_game = False
        from .artwork import prepare_icon
        payload_dir = work / 'payload'
        payload_dir.mkdir(parents=True, exist_ok=True)
        artwork = prepare_icon(payload_dir, cover_source(source, work, title), title, payload_dir, explicit=Path(cover) if cover else None, online=online_cover,
                               enabled=use_cover, system_id=model.system, cache_directory=boxart_cache_directory(model.system), emit=emit)
        view = display_window(expected.values())
        metadata = payload(payload_dir, source, extracted, work / 'install', title, mouse_game, artwork, view,
                           kickstart=work / 'install' / 'kickstart.rom' if kick is not None else None, model=model, machine=machine)
        project = work / 'native'
        candidate = generation = None
        results = {}
        for attempt in range(max(1, min(int(passes), 10))):
            timings.begin_pass(attempt + 1)
            with timings.phase('code_generation'):
                images = [read_memory_image(checks / f'reference-{name}' / 'memory.bin') for name, _, _ in routes]
                generation = generate(project, sorted(samples | received_ram | kick_observed | kick_samples(kick_addresses | received_kick, kick_image)),
                                      table, images, expected.values(), windows, model.system)
                if kick is not None:
                    generation['kickstart_addresses'] = len(kick_addresses)
            emit(f'Amiga: {generation["instructions"]} observed instructions and {generation["swept_instructions"]} swept, in {generation["forms"]} native forms; compiling the game.')
            with timings.phase('compile'):
                candidate = machine.build(work / 'build', base, core, emit=emit, generated=project, payload=payload_dir, stamp=stamp)
            run_dir = checks / f'native-{attempt + 1}'
            results = {}
            more = set()
            more_kick: set[tuple[int, str]] = set()
            def native_run(route):
                name, frames_, _ = route
                folder = run_dir / name
                folder.mkdir(parents=True, exist_ok=True)
                exported = folder / candidate.name
                shutil.copy2(candidate, exported)
                result = replay(exported, folder, frames_, scripts[name], observe=True, game_may_quit=name in ended)
                require_same_file(folder / 'trace.tsv', checks / f'reference-{name}' / 'trace.tsv',
                                  lambda: ConversionError(f'Amiga {name}: the native game and the fresh reference diverged; existing export preserved.'))
                if result.get('disk') != expected[name].get('disk'):
                    raise ConversionError(f'Amiga {name}: the native game left another disk than the fresh reference; existing export preserved.')
                require_same_file(folder / 'resload.log', checks / f'reference-{name}' / 'resload.log',
                                  lambda: ConversionError(f'Amiga {name}: the resload calls differ from the reference; existing export preserved.'))
                observed = set(read_observations(folder / 'observations.txt', model.system))
                observed_kick: set[tuple[int, str]] = set()
                if kick is not None:
                    try:
                        observed_kick = read_kick_observation(folder / 'observations.txt.kick', kick_window(kick))
                    except (OSError, ValueError) as error:
                        raise ConversionError(f'Amiga {name}: the Kickstart addresses of the native run are unreadable: {error}') from error
                return result, observed, observed_kick
            with timings.phase('native_runs'):
                for (name, _, _), (result, observed, observed_kick) in zip(
                        routes, replay_routes(routes, native_run, workers=route_workers(len(routes)))):
                    results[name] = result
                    more |= observed
                    more_kick |= observed_kick
            if not results['main']['nonblack_frames']:
                raise ConversionError('Amiga validation did not produce a usable picture.' + no_picture_hint(source, model))
            interpreted = sum(result['interpreted'] for result in results.values())
            # New code is a new instruction: a window whose words after the instruction changed adds nothing to generate.
            if not interpreted or not ((exact_pairs(more, model.isa) - exact_pairs(samples, model.isa) - received_ram) or (more_kick - kick_observed)):
                break
            emit(f'Amiga: {interpreted} instructions still interpreted; extending the native coverage.')
            samples |= more
            kick_observed |= more_kick
            kick_addresses |= {pc for pc, _ in more_kick}
        timings.end_passes()
        for name, _, _ in routes:       # The route's memory, the game's and the player's bytes: read for the sweep, not kept.
            (checks / f'reference-{name}' / 'memory.bin').unlink(missing_ok=True)
        # The delivered file: the compressed copy is replayed on every route against the same fresh reference.
        packed = work / ('packed-game.exe' if os.name == 'nt' else 'packed-game')
        delivered = deliver_packed(candidate, packed, 'Amiga', emit)
        state_frame = ended.get('main', routes[0][1]) - STATE_SETTLE
        packed_runs = [(name, checks / 'packed' / name, checks / f'reference-{name}', frames_,
                        ['--state-save-at', str(state_frame), '--state-slot', str(checks / 'packed' / name / 'quick.rrstate')] if name == 'main' else [])
                       for name, frames_, _ in routes]

        def replay_copy(run_):
            name, folder, _, frames_, extra = run_
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            target = folder / candidate.name
            shutil.copy2(packed, target)
            if os.name != 'nt':
                target.chmod(0o755)
            return replay(target, folder, frames_, scripts[name], extra=extra, game_may_quit=name in ended)
        with timings.phase('packed_replays'):
            packed_results = replay_packed(delivered, packed_runs, replay_copy,
                                           same=lambda run_, result: same_trace(run_[1] / 'trace.tsv', run_[2] / 'trace.tsv'),
                                           mismatch=lambda run_: ConversionError(f'Amiga {run_[0]}: the compressed executable differs from the fresh reference; existing export preserved.'),
                                           workers=route_workers(len(packed_runs)))
        liveness = [dict(route=name, **report_fields(liveness_summary(trace_rows(folder / 'trace.tsv')), LIVENESS_FIELDS),
                         nonblack_frames=result['nonblack_frames'], audible_frames=result['audible_frames'])
                    for (name, folder, _, _, _), result in zip(packed_runs, packed_results)]
        require_moving_picture(liveness[0], lambda: ConversionError('Amiga main route: the picture never changed.'))
        # The quick state, loaded by a genuinely fresh process of the delivered file, continues the saved timeline to the route's end;
        # every damaged copy is refused and left as it was, and a missing one is refused and creates nothing (conversion_gates).
        restart = checks / 'restart'
        restart.mkdir()
        fresh = restart / candidate.name
        shutil.copy2(packed, fresh)
        saved = checks / 'packed' / 'main' / 'quick.rrstate'
        timeline = trace_table(checks / 'packed' / 'main' / 'trace.tsv')

        def continued():
            replay(fresh, restart, STATE_SETTLE, scripts['main'], extra=['--state-load-start', '--state-slot', saved], game_may_quit='main' in ended)
            return timeline, trace_table(restart / 'trace.tsv')

        def refused(path: Path) -> bool:
            return spawn([str(fresh), '--headless', '--frames', '1', '--state-load-start', '--state-slot', str(path)],
                         cwd=restart, timeout=120, capture_output=True).returncode == 4
        with timings.phase('state_checks'):
            state_check = check_quick_states(restart, saved, machine='Amiga', route='main', at=state_frame + 1 - int(timeline[0][0]),
                                             settle=STATE_SETTLE, continued=continued, refused=refused, damaged=damaged_states,
                                             error=ConversionError)
        rows = []
        for (name, frames_, events), result in zip(routes, packed_results):
            native = results[name]['native']
            interpreted = results[name]['interpreted']
            folder = checks / 'packed' / name
            rows.append({'route': name, 'frames': frames_, 'native_entries': native, 'native_translated': results[name].get('translated', 0),
                         'native_moira_specialised': native - results[name].get('translated', 0), 'native_swept': results[name].get('swept', 0),
                         'native_learned': results[name].get('learned', 0), 'native_walked': results[name].get('walked', 0),
                         'blitter': blitter_counts(results[name]), 'agnus_denise': display_counts(results[name]),
                         'interpreted_opcodes': interpreted,
                         'interpreter_percent': 100 * interpreted / max(1, native + interpreted), 'reference_match': True,
                         **({'kickstart_interpreted': (results[name].get('kickstart') or {}).get('interpreted', 0),
                             'kickstart_native': (results[name].get('kickstart') or {}).get('native', 0)} if kick is not None else {}),
                         'packed_reference_match': True, 'resload_match': True, 'resload_calls': result['resload_calls'],
                         'trace_sha256': file_sha256(folder / 'trace.tsv'), **trace_digests(folder / 'trace.tsv'),
                         'steps': len(events), 'script_sha256': file_sha256(scripts[name]),
                         **({'ended_by_game': True, 'frames_run': ended[name]} if name in ended else {}),
                         **({'state_restart_match': True, 'state_frame': state_frame} if name == 'main' else {})})
        sound_routes = [name for (name, _, _), result in zip(routes, packed_results) if result['audible_frames']]
        # The shared path record: numbers about this install's own media (and Kickstart), made from the fresh reference runs of this
        # conversion and from the player's own play record it made native (every check above passed). What cannot be tied to them stays
        # private and is counted; received paths never enter it.
        record, promotion = promoted_record(source, media if machine.shares else None, kick_image or None, fresh_observed, fresh_kick, model, played_pairs(windows), moved)
        from .m68k_media_knowledge import received_use as _received_use
        received_use = _received_use(received_all | {('kickstart', pc) for pc in received_kick},
                                     exact_pairs(fresh_observed, model.isa) | {('kickstart', pc) for pc, _ in fresh_kick})
        report = {
            'tool': 'Retro-Recomp', 'version': __version__, 'created_utc': datetime.now(timezone.utc).isoformat(),
            'system': {'id': model.system, 'name': get_profile(model.system).name}, 'status': get_profile(model.system).status, 'private_development_only': False,
            'target': target_id(), 'rom': source.metadata(), 'source_identity': source.sha256, 'qualification_directory': str(checks),
            'source_rom': str(source.path), 'executable': executable_name(title), 'build_executable': str(candidate),
            'recovery': recovery_record(source, extracted, work / 'install'),
            'toolchain': toolchain_description(),
            # `whdload` is the key the report's readers know this writer by (ReportShape): None, a floppy game has no install.
            **({'whdload': None, 'floppy': {'disks': [disk.metadata() for disk in source.disks], 'start_disk': source.start + 1,
                           'changes': {name: [[frame, disk + 1] for frame, disk, _ in made] for name, made in disk_changes.items()},
                           'scripted_changes': sorted(name for name, _, events in routes if any(event[2] == 'disk' for event in events)),
                           'requests': [{'kind': kind, 'value': f'{value:x}', 'disk': disk + 1, 'fire': bool(press)} for kind, value, disk, press in extracted.get('cues', ())],
                           'drive': 'df0, 3.5 inch double density, vAmiga',
                           'video': 'NTSC' if ntsc_install(source) else 'PAL', 'pad': 'joystick',
                           'writes': {name: result.get('disk') for (name, _, _), result in zip(routes, packed_results)}}} if floppy else
               {'whdload': {'slave': source.slave_path, 'other_slaves': list(extracted['install'].other_slaves), 'slave_version': slave.version, 'flags': list(slave.flag_names), 'base_mem': slave.base_mem,
                        'exp_mem': slave.exp_mem, 'kickstart_required': kick is not None, 'whdload_used': False,
                        'resload': 'Retro-Recomp MIT resload layer (native/amiga_whdload)', 'video': 'NTSC' if ntsc_install(source) else 'PAL',
                        'data_files': len(extracted['files']), 'key_exit': slave.key_exit, 'pad': 'CD32 pad' if pad else 'joystick',
                        'custom_tooltypes': {f'CUSTOM{k + 1}': value for k, value in enumerate(extracted['custom']) if value}}}),
            'machine': {'model': f'{model.description}, {"512 KiB of chip RAM and 512 KiB of slow RAM" if model is A500 else "2 MiB of chip RAM"}' if floppy else
                                 f'{model.description}, memory laid out as WHDLoad lays it out', 'reference': 'vAmiga Core (MPL-2.0) at its pinned revision, adapted at build time',
                        'boot_rom': f"the player's Kickstart {kick.label()}, the machine's own ROM" if floppy else
                                    'authored boot ROM (no Kickstart)' if kick is None else
                                    f"authored boot ROM, then the player's Kickstart {kick.label()} in ExpMem and the ROM window (vAmiga WOM)"},
            **({'kickstart': kickstart_fields(kick)} if kick is not None else {}),
            'embedded_rom': True, 'static_sdl': True, 'no_external_firmware_required_after_export': True,
            'native_validation': {'passed': True, 'independent_cpu_oracle': False, **delivered.validation_fields(), 'sound_heard': bool(sound_routes), 'sound_routes': sound_routes,
                                  'scope': f'fresh same-machine reference (interpreted {model.cpu}): picture, sound, RAM and CPU registers of every frame, '
                                           'and the resload calls, on bounded joystick, mouse and keyboard scripts',
                                  'generation': generation, 'fresh_observed_instructions': fresh_samples},
            'remembered_data': remembered_report(*added, dropped_reason, ignored),
            'native_coverage': ("instructions seen running from RAM, and the Kickstart instructions of the player-supplied image when the install uses one, as native code per "
                                "opcode, chained, guarded by the latched opcode; anything not seen runs on the counted interpreter"),
            'native_code_is': ("translated C per opcode for the forms the translator knows, with the bus functions of the reference machine; the other forms are Moira's code "
                               "specialised, not a translation (final_checks.native_translated, native_moira_specialised)"),
            'native_forms': {'forms': generation['forms'], 'translated_forms': generation['translated_forms'], 'instructions': generation['native_instructions'],
                             'translated_instructions': generation['translated_instructions'], 'swept_instructions': generation['swept_instructions'],
                             'swept_means': 'reached by a sweep over images of memory, not seen running on a route: the same guard, no route proves them (final_checks.native_swept counts those that ran)',
                             'sweep_limit': (generation.get('sweep_cut') or {}).get('limit'),
                             'sweep_limit_reached': bool((generation.get('sweep_cut') or {}).get('reached')),
                             'sweep_reachable': (generation.get('sweep_cut') or {}).get('reachable'),
                             'sweep_left_out': (generation.get('sweep_cut') or {}).get('left_out', 0),
                             'sweep_buckets': (generation.get('sweep_cut') or {}).get('buckets', []),
                             'sweep_left_out_means': ('instructions the sweep reached and the bound left out (the bound is shared equally between each '
                                                      "image's branch walk and page fill: sweep_buckets gives image, phase, reached, kept); if one ever "
                                                      'runs, it runs on the counted interpreter'),
                             'learned_instructions': generation['learned_instructions'], 'walked_instructions': generation['walked_instructions'],
                             'learned_means': "an instruction a player's own session ran on the interpreter: the same guard, no route proves it (final_checks.native_learned counts those that ran)",
                             'walked_means': "reached by walking the window a player's session noted: it may never have run there, and no route proves it (final_checks.native_walked counts those that ran)"},
            'runtime_learning': True, 'runtime_feedback': feedback,
            'hardware_devices': [
                {'id': 'blitter', 'kind': 'video_unit', 'mode': 'copy blits of the shapes seen: specialised routines; line blits and other shapes: emulated',
                 'details': {'routines_are': ("vAmiga's Blitter microprogram compiled per shape (BLTCON0 and BLTCON1 without the shift fields), one step per bus slot, in the slots the reference uses: "
                                              "specialised routines, not a translated program"),
                             'shapes_with_a_routine': generation['blitter_shapes'], 'counts': 'final_checks.blitter, by shape, native and interpreted'}},
                {'id': 'agnus_copper', 'kind': 'video_unit', 'mode': 'emulated',
                 'details': {'by': 'vAmiga', 'copper': 'not compiled (docs/AMIGA.md)',
                             'bitplane_slots': ("a line's bitplane slots run in a batch behind barriers when its plan allows it, else one event each: the same work at fewer "
                                                "scheduled instants (final_checks.agnus_denise)"),
                             'sprite_slots': ("a sprite whose DMA is off on a line that is not its stop line has its two slot events left out of that line; a write "
                                              "to its SPRxPOS or SPRxCTL puts them back for the rest of the line: the same work (final_checks.agnus_denise)")}},
                {'id': 'denise', 'kind': 'video_unit', 'mode': 'emulated',
                 'details': {'by': 'vAmiga', 'line_pass': ('a quiet line (no sprite, no BPLCON change, no HAM, no super-hires) writes its row in one loop, '
                                                           'else vAmiga\'s line pass (final_checks.agnus_denise)')}},
                {'id': 'paula', 'kind': 'audio_unit', 'mode': 'emulated',
                 'details': {'by': 'vAmiga', 'disk': ("an idle disk controller's events are caught up in one batch, at the last one's instant or earlier when something "
                                                      "could see the controller (its registers, the CIA-B drive select and motor): the same work (final_checks.agnus_denise)")}}],
            'final_checks': rows, **delivered.report_fields(), 'liveness': liveness, 'route_warnings': route_stops(source.sha256), 'scan_level': level,
            **({'knowledge': knowledge_block(record, promotion, hints_used, received_use, model)} if record else
               {'received_paths': {**received_use, 'use': dict(hints_used)}} if received_use['offered'] else {}),
            'advanced_scan': {'enabled': any(name.startswith('long-') for name, _, _ in routes), 'level': level, 'scenario_frames': {name: frames_ for name, frames_, _ in routes},
                              'full_game': False, 'long_routes': [{'scenario': name, 'frames': frames_, 'steps': len(events), 'script_sha256': file_sha256(scripts[name]),
                                                                   'seed': f'amiga-long:{source.sha256}:{int(name.split("-")[1]) - 1}',
                                                                   'generator': 'computer_routes.long_events'} for name, frames_, events in routes if name.startswith('long-')]},
            'game_states': {'supported': True, 'save_key': 'F8', 'load_key': 'F9', 'fresh_process_verified': True, 'slots': 1,
                            'compatibility': 'the exact install and the build that wrote the state; refused between builds',
                            'schema': 'RRAMIGA-STATE-8', 'machine': model.machine, 'rom_identity': source.sha256,
                            'validation': {'process': 'fresh', 'compressed_copy': True, 'saved_at_frame': state_frame,
                                           'continuation_frames': STATE_SETTLE, 'continuation_matches': True,
                                           **{key: state_check[key] for key in ('fresh_process_match', 'truncated_state_rejected',
                                                                                 'damaged_states_refused', 'missing_state_creates_nothing', 'state_bytes')},
                                           'compared': 'CPU registers, RAM, picture and sound samples of every frame'}},
            'ordinary_saves': {'supported': True, 'scope': ('the tracks the game writes on its disk, kept beside the game (disk1.rrdisk, one file for each disk), never in the disk images' if floppy
                                                             else 'files the install writes through resload_SaveFile, kept beside the game'),
                               'path': 'datas/games/amiga-' + (source.archive_sha256 or source.sha256) + '/saves',
                               'validation': {'checked_in_this_conversion': False, 'evidence': 'tests/test_amiga_floppy.py (the save file)' if floppy
                                              else 'tests/test_amiga_resload.py (SaveFile, the save callback)'}},
            'display': {'shown': 'the display window the game opens (union of DIWSTRT/DIWSTOP)', 'window': list(view) if view else None,
                        'unit': 'picture columns (hires) and lines; the standard window when none was opened',
                        'measured_on': [name for name, _, _ in routes]},
            # A match starts every seat from the install's own files (amiga_session.cpp, open_floppy refuses it for a disk).
            **({'multiplayer': {'session': False, 'reason': 'a game on floppy disks has no multiplayer match yet'}} if floppy else {}),
            'input_players': 2, 'peripheral': {'joystick_ports': 2, 'mouse': 'port 1, captured on a click',
                                               'port1': 'the mouse or the second joystick: the device used last holds the port (Mouse port on player 2\'s pad page)',
                                               'keyboard': 'guest keyboard (Ctrl+Alt+K for full typing)'},
            'video_model': {'standard': 'NTSC' if ntsc_install(source) else 'PAL', 'frameskip': False, 'fps': packed_results[0]['fps'], 'fps_is': 'nominal'},
            'runtime_data': {'directory': 'datas', 'shared_config': 'datas/Retro-Recomp.ini', 'game_directory': 'datas/games/amiga-' + source.sha256},
            'artwork': artwork, 'windows_metadata': metadata,
            'hardware_accuracy_validated': False, 'full_game_validated': False, 'latency_ms': None,
            'qualification_scope': {'controls': 'bounded joystick, mouse and keyboard scripts', 'media': f"{len(source.disks)} floppy disk(s), with the player's own Kickstart" if floppy
                                    else 'WHDLoad installs (.lha), with the player-supplied Kickstart 1.x for the installs that ask for one',
                                    'universal_zero_fallback_claim': False},
            'conversion_wall_seconds': round(time.perf_counter() - started, 3)}
        report = machine.checked(report, base=base, core=core, stamp=stamp, game=packed, checks=checks, install=work / 'install', scripts=scripts, ended=ended,
                                 pad=pad, emit=emit)
        report['conversion_wall_seconds'] = round(time.perf_counter() - started, 3)
        write_report(output / 'conversion-report.json', report)
        # The private memory: the observations of this conversion's own runs (fresh reference and native), for the next one.
        memory.mkdir(parents=True, exist_ok=True)
        with entry_lock(memory, timeout=1800):
            text = ''.join(f'{pc:06x} {words}\n' for pc, words in sorted(samples))
            (memory / (OBSERVATIONS + '.tmp')).write_text(text, encoding='ascii')
            os.replace(memory / (OBSERVATIONS + '.tmp'), remembered)
            if kick is not None:
                (memory / (KICK_ADDRESSES + '.tmp')).write_text(''.join(f'{pc:06x}\n' for pc in sorted(kick_addresses)), encoding='ascii')
                os.replace(memory / (KICK_ADDRESSES + '.tmp'), memory / KICK_ADDRESSES)
            atomic_json(memory / 'compilation.json', {'schema': 1, 'title': title, 'system': model.system, 'game': source.game_key,
                                                      'rom_sha256': source.sha256, 'guarded_variants': len(samples), 'sdk': stamp,
                                                      'observations_sha256': file_sha256(remembered), 'private_development_only': True,
                                                      'fresh_reference_passed': True})
        if record is not None:
            keep_record(source, record, promotion, model)
        emit('Amiga: validated standalone game ready.')
        return candidate
