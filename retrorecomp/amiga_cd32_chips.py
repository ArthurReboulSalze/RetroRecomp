"""A game of the second core of the Amiga CD32 and the CDTV, RR-Chips (machine_cores.py): what it gives the machine's own conversion (`amiga_cd32_conversion.VAmiga`, the
interface) so that the finished game runs on our Amiga chips (native/amiga_chips) and not on vAmiga. The board, its drive, the sound of the CD and the window are
the same files for both. Retro-Recomp's own code, MIT.

The conversion and its proofs are the ones every game of the two consoles has: a fresh reference run, here of our own machine with every instruction interpreted, then the native
game, its compressed copy, its quick states, its restart and its saves against it. What this module adds is one comparison, as for the Amiga 500 and 1200
(amiga_chips_game.py): the delivered game's routes once more with the chips « like vAmiga » (native/amiga_chips/README.md) against vAmiga's interpreted reference. Its figures
go into the report (`vamiga_comparison`) and are told. They say how near the two emulated machines are, nothing of the real one.
"""
from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import time

from .amiga_cd32_conversion import VAmiga

CHIPS = 'chips'
CHIP = 'emulated clock by clock by RR-Chips, our own code: not translated from a program'
# The picture vAmiga gives of a frame it did not finish, because the processor executed RESET in it: a pattern of its own, PAL and NTSC, by its number in a trace.
UNFINISHED = ('6c388c0040ec0233', '33e129cd805f56b1')


def core(system: str):
    """This core, as the machine declares it."""
    from .machine_cores import cores
    return next(core for core in cores(system) if core.id == CHIPS)


class Chips(VAmiga):
    """One game's conversion on our machine."""
    id = CHIPS
    folder, record_suffix = '-' + CHIPS, '.' + CHIPS        # a core's records are its own (core_records.py)

    @property
    def sources(self):
        from .compilation_inputs import input_fingerprints
        own = (row[0] for row in input_fingerprints(self.console.system, CHIPS))
        return ('native/amiga_cd32/cd32_chips.cpp', *sorted(name for name in own if name.startswith('native/amiga_chips/')))

    def ingest(self, identity, output, emit):
        from . import core_records
        return core_records.ingest(self.console.system, identity, core(self.console.system), output, emit=emit)

    def records(self, identity, kind):
        from . import core_records
        return core_records.records(self.console.system, identity, core(self.console.system), kind)

    def notices(self):
        """The machine's text with our chips' page in the place of vAmiga's: of vAmiga, these games hold Moira alone."""
        from .notices import notice_text
        from .paths import ASSETS
        page = lambda name: '## ' + name + '\n\n' + (ASSETS / f'licenses/{name}.md').read_text(encoding='utf-8').strip()
        text = notice_text(self.console.system)
        if page('vamiga') not in text:
            raise ValueError(f'vAmiga\'s page is not in the notices of {self.console.system}.')
        return text.replace(page('vamiga'), page('rr-chips'))

    def compared(self, plan, *, checks: Path, game: Path, reference, scripts: dict, emit) -> dict:
        from . import timings
        began = time.perf_counter()
        with timings.phase('compile'):
            vamiga = reference()
        with timings.phase('reference_runs'):
            rows = self._routes(plan, checks, game, vamiga, scripts)
        emit(f'{self.console.name} (RR-Chips): ' + told(rows))
        return {'routes': rows, 'same': all(row['same'] for row in rows), 'seconds': round(time.perf_counter() - began, 1),
                'chips': 'the delivered game with RR_LIKE_VAMIGA=1; the game itself runs without it',
                'against': 'vAmiga Core at its pinned revision, interpreted CPU, with the same board and drive',
                'sound': 'counted, never the same sample for sample: two mixers, two filters',
                'means': 'how near two emulated machines are, not how near the real one'}

    def _routes(self, plan, checks: Path, game: Path, vamiga: Path, scripts: dict) -> list[dict]:
        """Every route once more, side by side: the delivered game with the chips « like vAmiga », and vAmiga's interpreted reference."""
        from .amiga_cd32_conversion import run, side_by_side
        from .core import ConversionError, StopRequested

        def replay(job):
            (name, frames, _), ours = job
            folder = checks / ('like-vamiga' if ours else 'vamiga')
            try:
                if ours:
                    return run(game, folder, name, frames, scripts[name], env={**os.environ, 'RR_LIKE_VAMIGA': '1'})
                return run(vamiga, folder, name, frames, scripts[name], '--reference', '--disc', checks / 'disc.pack')
            except StopRequested:                   # the player's Stop, a ConversionError too: the conversion ends, nothing is published
                raise
            except subprocess.TimeoutExpired:       # a busy PC: the game passed every check of its own already
                return {'stopped': 'the comparison ran out of time'}
            except ConversionError as error:        # one of the two stopped: a figure of the comparison, no failure of the game
                return {'stopped': ' '.join(str(error).split())[:300]}
        results = side_by_side([(route, ours) for route in plan for ours in (True, False)], replay)
        rows = []
        for (name, _, _), mine, theirs in zip(plan, results[::2], results[1::2]):
            stopped = {who: result['stopped'] for who, result in (('RR-Chips', mine), ('vAmiga', theirs)) if isinstance(result.get('stopped'), str)}
            rows.append({'route': name, **({'stopped': stopped, 'same': False} if stopped else differences(mine['trace'], theirs['trace']))})
        return rows

    def completed(self, report: dict, compared: dict | None) -> dict:
        """The report of a game on our machine: what it says of vAmiga replaced."""
        console, states = self.console, report['game_states']
        return {**report, 'system': {**report['system'], 'status': core(console.system).status},           # the core's, not its machine's
                'machine': {**report['machine'],
                            'reference': 'RR-Chips (native/amiga_chips, MIT) with every instruction on Moira (MIT), with our own board and drive',
                            'as_shipped': 'where the published hardware and vAmiga differ the chips follow the hardware (native/amiga_chips/README.md)'},
                'hardware_devices': [{'id': name, 'kind': kind, 'mode': 'emulated', 'details': {'by': CHIP}} for name, kind in
                                     (('blitter', 'video_unit'), ('agnus_copper', 'video_unit'), (self.console.video.lower(), 'video_unit'), ('paula', 'audio_unit'))]
                                    + [device for device in report.get('hardware_devices', ()) if device['details'].get('by') != 'vAmiga'],         # the board and the drive
                'vamiga_comparison': compared, 'game_states': {**states, 'compatibility': states['compatibility'] + ', this core only'}}


def differences(ours: Path, reference: Path) -> dict:
    """How many frames of two traces differ, for each kind of evidence, and whether the two runs are the same (the sound is reported, not judged).

    Two things are no difference between the machines: the registers' number of the first frame, which holds the clock, before the first instruction (the two
    count the moment before it from another place), and the picture of a frame vAmiga did not finish (`UNFINISHED`), counted apart."""
    rows = [[line.split(',') for line in Path(path).read_text(encoding='ascii').splitlines()] for path in (ours, reference)]
    names = ('frame', 'cpu_registers', 'ram', 'picture', 'sound')
    count = dict.fromkeys(names[1:], 0)
    unfinished = 0
    for place, (mine, theirs) in enumerate(zip(rows[0][1:], rows[1][1:])):
        cut = theirs[3] in UNFINISHED
        unfinished += cut
        for at, kind in enumerate(names[1:], 1):
            count[kind] += mine[at] != theirs[at] and not (kind == 'cpu_registers' and place == 0) and not (kind == 'picture' and cut)
    same_length = len(rows[0]) == len(rows[1])
    return {'frames': min(map(len, rows)) - 1, 'same_length': same_length, 'frames_vamiga_did_not_finish': unfinished, 'frames_that_differ': count,
            'same': same_length and not any(times for kind, times in count.items() if kind != 'sound')}


def told(rows: list[dict]) -> str:
    """The comparison in one line of the log."""
    if all(row['same'] for row in rows):
        return f'the same pictures, memory and CPU registers as vAmiga in all {sum(row["frames"] for row in rows)} frames compared.'
    parts = []
    for row in rows:
        if 'stopped' in row:
            parts.append(f'{row["route"]}: stopped on {" and ".join(row["stopped"])}')
        elif not row['same']:
            count = row['frames_that_differ']
            parts.append(f'{row["route"]}: of {row["frames"]} frames the picture differs in {count["picture"]}, the memory in {count["ram"]}, '
                         f'the registers in {count["cpu_registers"]}' + ('' if row['same_length'] else ', and one run is shorter'))
    return 'not the same as vAmiga everywhere (' + '; '.join(parts) + ').'


def convert(path, *, system='cd32', **options) -> Path:
    """The machine's conversion, on our machine (`Core.converter`)."""
    from .amiga_cd32_build import CONSOLES
    from .amiga_cd32_conversion import convert as machine_convert
    options.setdefault('amiga_kickstart', options.pop(f'{system}_roms', None))              # as the profile's `convert` names it
    return machine_convert(path, system=system, engine=Chips(CONSOLES[system]), **options)


def convert_cdtv(path, **options) -> Path:
    """The same on the CDTV: a core's converter is given the player's options, and not its machine."""
    return convert(path, system='cdtv', **options)
