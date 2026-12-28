"""A game of the second core of the Amiga 500 and of the Amiga 1200, RR-Chips (machine_cores.py): what that core takes on each (`MACHINES`),
and what it gives the machine's own conversion (`amiga_conversion.VAmiga`, the interface) so that the finished game runs on our chips (native/amiga_chips) and not on vAmiga.

The conversion and its proofs are the ones every Amiga game has: a fresh reference run, here of our own machine with every instruction
interpreted, then the native game, its compressed copy and its quick state against it. What this module adds is one comparison: the
delivered game's routes once more with the chips « like vAmiga » (native/amiga_chips/README.md) against vAmiga itself. Its figures go into
the report (`vamiga_comparison`) and are told. They say how near the two emulated machines are, nothing of the real one.
"""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
import json
import os
from pathlib import Path
import shutil

from .amiga_conversion import VAmiga

CORE = 'chips'
KICKSTART = 'needs a Kickstart, which this core does not run yet'
FLOPPY = 'is on floppy disks, which this core does not offer yet'   # its drive works (amiga_chips.py measures it): no such game was played by hand
NOTICE = 'licenses/rr-chips.md'             # in the place of vAmiga's page: of vAmiga, its games hold Moira alone


@dataclass(frozen=True)
class Machine:
    """What one of the two machines is on this core: the name its report gives it, its CPU, and what it runs."""
    name: str
    cpu: str
    video: str                  # the chip that draws
    kickstart: bool = False


MACHINES = {'amiga': Machine('Amiga 500 (OCS, 68000)', '68000', 'Denise'),
            'a1200': Machine('Amiga 1200 (AGA, 68EC020)', '68EC020', 'Lisa', kickstart=True)}


def core(system: str):
    """This core, as a machine declares it."""
    from .machine_cores import cores
    return next(core for core in cores(system) if core.id == CORE)


# ---- what it takes

def refusal(system: str, path, variant: str = '') -> str:
    """Why this core cannot run a game of a machine, in words after « it », '' when it can (`Core.refusal`). An unreadable file is no refusal: its
    conversion says what is wrong with it."""
    path = Path(path)
    try:
        state = path.stat()
        return _refusal(system, str(path), variant, state.st_size, state.st_mtime_ns)
    except Exception:       # the readers raise what they meet: the conversion that follows meets the same, and says it. Not kept: another program may have held the file
        return ''


@lru_cache(maxsize=4096)
def _refusal(system: str, path: str, variant: str, _size: int, _changed: int) -> str:
    from . import amiga_media, amiga_whdload
    from .amiga import read_input
    from .amiga_conversion import is_floppy
    from .amiga_kickstart import request_of_slave
    machine = MACHINES[system]
    source = read_input(path, variant)
    if is_floppy(source):
        return FLOPPY
    blob = source.data()
    chosen = amiga_whdload.install(blob, choose=source.slave_path).slave_path
    slave = amiga_media.extract(blob, next(member for member in amiga_media.members(blob) if member.name == chosen))
    return KICKSTART if request_of_slave(slave).mode and not machine.kickstart else ''


# ---- what it gives the conversion

class Chips(VAmiga):
    """One game's conversion on our machine."""
    shares = False      # a core that is not the primary reads no path of other players and sends none

    def __init__(self, system: str):
        self.system = system
        self.vamiga: Path | None = None         # vAmiga's reference player, for `checked`

    def reference(self, base, core_folder, stamp, emit, model):
        """Our machine's player without a game, one for each version of the core; vAmiga's gives the opcode table, which is Moira's."""
        from .compilation_inputs import input_fingerprints
        from .library import atomic_json, entry_lock
        self.vamiga, table = super().reference(base, core_folder, stamp, emit, model)
        import hashlib
        own = hashlib.sha256(repr([row for row in input_fingerprints(self.system, CORE) if row[0].startswith('native/')]).encode()).hexdigest()
        folder = base / f'core-{own[:12]}'
        with entry_lock(folder / 'lock', timeout=3600):
            ready = folder / 'ready.json'
            try:
                done = json.loads(ready.read_text(encoding='utf-8'))
                if done['stamp'] == own and Path(done['player']).is_file():
                    return Path(done['player']), table
            except (OSError, ValueError, KeyError):
                pass
            emit('Amiga (RR-Chips): building the reference machine (our chips, interpreted CPU).')
            player = build_player(folder / 'build', core_folder)
            atomic_json(ready, {'stamp': own, 'player': str(player)})
        return player, table

    def work(self, base, source, model):
        """A folder of its own, of the same shape: the same install may be converted on both cores."""
        import hashlib
        return base / hashlib.sha256(f'{source.sha256}:{CORE}:{self.system}'.encode()).hexdigest()[:16]

    def play_record(self, model, source, output, emit):
        from . import core_records
        from .amiga_conversion import FEEDBACK_KIND, is_floppy
        from .core import ConversionError
        if is_floppy(source):       # the first time the conversion shows the game it has read: `refusal` may not have been able to read it
            raise ConversionError(f'{core(self.system).label} cannot run this game: it {FLOPPY}.')
        self.identity = source.sha256
        return (core_records.ingest(self.system, source.sha256, core(self.system), output, emit=emit),
                core_records.records(self.system, source.sha256, core(self.system), FEEDBACK_KIND))

    def library(self, system):
        from .machine_cores import library_root
        return library_root(system, core(system))

    def notices(self, system):
        from .notices import notice_text
        from .paths import ASSETS
        from .systems import get_profile
        text = notice_text(system)
        read = lambda name: (ASSETS / name).read_text(encoding='utf-8').strip()
        for name in get_profile(system).notice_files:
            if read(name) not in text:
                raise ValueError(f'{name} is not in the notices of {system}.')
            text = text.replace('## ' + name.removeprefix('licenses/').removesuffix('.md') + '\n\n' + read(name), '## rr-chips\n\n' + read(NOTICE))
        return text

    def build(self, build, base, core_folder, *, emit, generated, payload, stamp):
        from . import core_records
        config = payload / 'runtime_feedback_config.h'
        if f'{self.identity}.{CORE}"' not in config.read_text(encoding='ascii'):
            core_records.tag(payload, self.system, self.identity, core(self.system))         # the player's record of this core, and of no other
        return build_player(build, core_folder, generated, payload, self.system)

    def checked(self, report, *, checks, game, install, scripts, ended, pad, emit, **_):
        import time
        from . import timings
        began = time.perf_counter()
        with timings.phase('reference_runs'):
            compared = self._compare(report['final_checks'], checks, game, install, scripts, ended, pad)
        emit('Amiga (RR-Chips): ' + told(compared))
        return completed(self.system, report, compared, round(time.perf_counter() - began, 1))

    def _compare(self, routes, checks, game, install, scripts, ended, pad) -> list[dict]:
        """Every route once more, side by side: the delivered game with the chips « like vAmiga », and vAmiga's interpreted reference."""
        from . import amiga_chips
        from .amiga_conversion import replay, route_workers
        import subprocess
        from .core import ConversionError, StopRequested
        from .delivery_evidence import replay_routes

        def run(job):
            route, ours = job
            name, frames = route['route'], route['frames']
            folder = checks / ('like-vamiga' if ours else 'vamiga') / name
            shutil.rmtree(folder, ignore_errors=True)
            folder.mkdir(parents=True)
            try:
                if not ours:
                    return replay(self.vamiga, folder, frames, scripts[name], install=install, reference=True, game_may_quit=True,
                                  extra=['--cd32-pad'] if pad else [])
                exported = folder / 'game.exe'
                shutil.copy2(game, exported)
                if os.name != 'nt':
                    exported.chmod(0o755)
                return amiga_chips.replay(exported, folder, frames, scripts[name], name in ended)
            except StopRequested:                   # the player's Stop, a ConversionError too: the conversion ends, nothing is published
                raise
            except subprocess.TimeoutExpired:       # a busy PC: the game passed every check of its own already
                return {'stopped': 'the comparison ran out of time'}
            except ConversionError as error:        # one of the two stopped: a figure of the comparison, no failure of the game
                return {'stopped': ' '.join(str(error).split())[:300]}
        jobs = [(route, ours) for route in routes for ours in (True, False)]
        results = replay_routes(jobs, run, workers=route_workers(len(jobs)))
        rows = []
        for route, mine, theirs in zip(routes, results[::2], results[1::2]):
            row = {'route': route['route']}
            stopped = {who: result['stopped'] for who, result in (('RR-Chips', mine), ('vAmiga', theirs)) if isinstance(result.get('stopped'), str)}
            if stopped:
                rows.append({**row, 'stopped': stopped, 'same': False})
                continue
            a, b = (checks / side / route['route'] for side in ('like-vamiga', 'vamiga'))
            row.update(amiga_chips.differences(a / 'trace.tsv', b / 'trace.tsv'),
                       resload_match=(a / 'resload.log').read_bytes() == (b / 'resload.log').read_bytes(),
                       disks_match=amiga_chips.drives_match(mine, theirs))
            rows.append({**row, 'same': amiga_chips.followed(row)})
        return rows


def told(rows: list[dict]) -> str:
    """The comparison in one line of the log."""
    frames = sum(row.get('frames', 0) for row in rows)
    if all(row['same'] for row in rows):
        return f'the same pictures, memory and CPU registers as vAmiga in all {frames} frames compared.'
    parts = []
    for row in rows:
        if 'stopped' in row:
            parts.append(f'{row["route"]}: stopped on {" and ".join(row["stopped"])}')
        elif not row['same']:
            count = row['frames_that_differ']
            parts.append(f'{row["route"]}: of {row["frames"]} frames the picture differs in {count["picture"]}, the memory in {count["ram"]}, '
                         f'the registers in {count["cpu_registers"]}' + ('' if row['same_length'] else ', and one run is shorter')
                         + ('' if row['resload_match'] else ', and the files are read otherwise')
                         + ('' if row['disks_match'] else ', and the disks are used otherwise'))
    return 'not the same as vAmiga everywhere (' + '; '.join(parts) + ').'


def state_schema() -> str:
    """The name of this core's quick states, as its session writes it in each."""
    import re
    from .paths import ASSETS
    return re.search(r'STATE_MAGIC\[16\] = "([^"]+)"', (ASSETS / 'native/amiga_chips/session/session.cpp').read_text(encoding='utf-8'))[1]


CHIP = 'emulated clock by clock by RR-Chips, our own code: not translated from a program'


def completed(system: str, report: dict, compared: list[dict], seconds: float) -> dict:
    """The report of a game on our machine: what it says of vAmiga replaced, and what this core does not have."""
    machine, states, here = report['machine'], report['game_states'], MACHINES[system]
    return {**report, 'status': core(system).status,           # the core's, not its machine's
            'machine': {**machine, 'model': f'{here.name}, memory laid out as WHDLoad lays it out',
                        'boot_rom': machine.get('boot_rom', '').removesuffix(' (vAmiga WOM)'),
                        'reference': 'RR-Chips (native/amiga_chips, MIT) with every instruction on Moira (MIT)',
                        'as_shipped': 'where the published hardware and vAmiga differ the chips follow the hardware (native/amiga_chips/README.md)'},
            # vAmiga's own counters (its Blitter's routines, its batches of slots) say nothing of chips that have none.
            'final_checks': [{key: value for key, value in row.items() if key not in ('blitter', 'agnus_denise')} for row in report['final_checks']],
            'hardware_devices': [{'id': name, 'kind': kind, 'mode': 'emulated', 'details': {'by': CHIP}}
                                 for name, kind in (('blitter', 'video_unit'), ('agnus_copper', 'video_unit'), (here.video.lower(), 'video_unit'),
                                                    ('paula', 'audio_unit'))],
            'vamiga_comparison': {'routes': compared, 'same': all(row['same'] for row in compared), 'seconds': seconds,
                                  'chips': 'the delivered game with RR_LIKE_VAMIGA=1; the game itself runs without it',
                                  'against': 'vAmiga Core at its pinned revision, interpreted CPU',
                                  'sound': 'counted, never the same sample for sample: two mixers, two filters',
                                  'means': 'how near two emulated machines are, not how near the real one'},
            'game_states': {**states, 'schema': state_schema(), 'machine': states.get('machine', '') + '-rr-chips'},
            'multiplayer': {'session': False, 'reason': core(system).no_match},
            'cpu_speed': f"the {here.cpu}'s own only"}


def build_player(build: Path, core_folder: Path, generated: Path | None = None, payload: Path | None = None, system: str = '') -> Path:
    """Our machine's player: a game with its translated code and its install, for its one Amiga; or neither (the reference, which reads an
    install's folder and is for both Amigas)."""
    from .amiga_chips import one_model
    from . import __version__, core_budget
    from .core import run, toolchain
    from .paths import ASSETS
    from .platforms import build_executable, cmake_target_args, sdl_install
    cmake, generator = toolchain()
    run([cmake, '-S', ASSETS / 'native/amiga_chips/session', '-B', build, '-G', generator, *cmake_target_args(),
         one_model(system) if system else '-DRR_CHIPS_MODEL=', f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}', f'-DRR_NATIVE={(ASSETS / "native").as_posix()}',
         f'-DRR_MOIRA={(core_folder / "Components/CPU/Moira").as_posix()}', f'-DRR_RECOMP_VERSION={__version__}',
         f'-DRR_AMIGA_GENERATED={generated.as_posix() if generated else ""}',
         f'-DRR_AMIGA_PAYLOAD_DIR={payload.as_posix() if payload else ""}'], log=build / 'build.log')
    run([cmake, '--build', build, '--config', 'Release', '--parallel', str(core_budget.compile_jobs())], log=build / 'build.log', timeout=3600)
    return build_executable(build, 'player')


def convert(path, *, profile=None, system='amiga', **options) -> Path:
    """The machine's conversion, on our machine (`Core.converter`)."""
    from .amiga_conversion import convert as machine_convert
    from .core import ConversionError
    if profile is not None:
        raise ConversionError('Amiga installs are read from their content; TOML cartridge profiles do not apply.')
    if reason := refusal(system, path, options.get('variant') or ''):
        raise ConversionError(f'{core(system).label} cannot run this game: it {reason}.')
    return machine_convert(path, machine=Chips(system), system=system, **options)


def convert_1200(path, **options) -> Path:
    """The same on the Amiga 1200, whose Kickstart has an option of its own (systems/amiga.py)."""
    return convert(path, system='a1200', amiga_kickstart=options.pop('a1200_kickstart', None), **options)
