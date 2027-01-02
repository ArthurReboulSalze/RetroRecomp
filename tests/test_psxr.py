"""PSXRecomp, the PlayStation's second core (in development): what our side of it does. No ROM, no engine, no build."""
from __future__ import annotations

import base64
import dataclasses
import hashlib
import importlib.util
import io
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import tomllib
import unittest
from dataclasses import replace
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from retrorecomp import machine_cores, psxr_conversion, psxr_engine, psxr_gate, psxr_window, stamp_inputs
from retrorecomp.core import ConversionError


def program(words, load=0x80010000, entry=0x80010008) -> bytes:
    text = b''.join(struct.pack('<I', word) for word in words).ljust(0x800, b'\0')
    head = bytearray(0x800)
    head[:8] = b'PS-X EXE'
    struct.pack_into('<I', head, 0x10, entry)
    struct.pack_into('<2I', head, 0x18, load, len(text))
    struct.pack_into('<I', head, 0x30, 0x801FFFF0)
    return bytes(head) + text


class CoreDeclaration(unittest.TestCase):
    def core(self):
        return next(core for core in machine_cores.CORES['psx'] if core.id == 'psxrecomp')

    def declared(self, **facts):
        """machine_cores.py with this core declared otherwise."""
        beetle, core = machine_cores.CORES['psx']
        return patch.dict(machine_cores.CORES, psx=(beetle, dataclasses.replace(core, **facts)))

    def test_beetle_stays_the_primary_core(self):
        with self.declared(developer_only=True), patch.dict(os.environ, {psxr_engine.CHECKOUT: ''}):
            self.assertEqual([core.id for core in machine_cores.offered('psx')], ['beetle'])
            self.assertEqual(machine_cores.chosen('psx', {}).id, 'beetle')
            self.assertRaises(ValueError, machine_cores.chosen, 'psx', {'psx_core': 'psxrecomp'})
            settings = {'psx_core': 'beetle', 'psx_bios': 'x'}
            machine_cores.resolve('psx', settings)
            self.assertEqual(settings, {'psx_bios': 'x'})        # a game of the primary core keeps the request it had

    def test_a_player_is_offered_it_where_it_is_built(self):
        with self.declared(developer_only=False), patch.object(psxr_gate, 'PROVENANCE_CLEARED', psxr_engine.PSXRECOMP_REV), patch.dict(os.environ, {psxr_engine.CHECKOUT: ''}):
            for name, machine, offered in (('nt', 'AMD64', True), ('nt', 'ARM64', False), ('posix', 'x86_64', False)):
                with patch.object(psxr_engine, 'os', SimpleNamespace(name=name, environ=os.environ)), patch('platform.machine', return_value=machine):
                    self.assertEqual((psxr_engine.offered(), not psxr_engine.unavailable()), (offered, offered), (name, machine))
                    if not offered:
                        self.assertIn('Beetle PSX', psxr_engine.unavailable())
        # half of the switch: nothing may be published, so nothing is offered, and asking for it by name says why
        with self.declared(developer_only=False), patch.object(psxr_gate, 'PROVENANCE_CLEARED', ''), patch.object(psxr_engine, 'os', SimpleNamespace(name='nt', environ=os.environ)), \
                patch('platform.machine', return_value='AMD64'):
            self.assertEqual((psxr_engine.offered(), psxr_engine.unavailable()), (False, psxr_engine.publication_bar()))
        with patch.object(psxr_engine, 'unavailable', return_value='not here'), self.assertRaisesRegex(ConversionError, 'not here'):
            psxr_conversion.trial(Path('disc.cue'))

    @unittest.skipUnless(os.name == 'nt', 'the core is built on Windows')
    def test_a_developer_s_checkout_offers_it(self):
        with self.declared(developer_only=True), tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {psxr_engine.CHECKOUT: folder}):
            self.assertFalse(psxr_engine.offered())
            runtime = Path(folder) / 'runtime'
            runtime.mkdir()
            (runtime / 'runtime.cmake').write_text('', encoding='ascii')
            self.assertTrue(psxr_engine.offered())
            self.assertEqual([core.id for core in machine_cores.offered('psx')], ['beetle', 'psxrecomp'])

    def test_it_has_a_converter_of_its_own_and_the_primary_keeps_the_machine_s(self):
        profile = SimpleNamespace(convert='the machine')
        self.assertEqual(machine_cores.converter(machine_cores.primary('psx'), profile), 'the machine')
        self.assertEqual(machine_cores.converter(None, profile), 'the machine')
        self.assertIs(machine_cores.converter(self.core(), profile), psxr_conversion.convert)

    def test_its_files_are_in_its_own_stamps_only(self):
        owner = stamp_inputs.unit_owner('psx', 'psxrecomp')
        self.assertEqual(set(stamp_inputs.INPUTS[(owner,)]), {'retrorecomp.psxr_engine', 'retrorecomp.psxr_conversion', 'retrorecomp.psxr_window', 'retrorecomp.psxr_report', 'retrorecomp.psxr_script', 'retrorecomp.psxr_parts',
                                                              *('native/' + name for name in (*psxr_window.VIDEO, *psxr_window.PACK)), *psxr_engine.OURS.values(),
                                                                  'native/' + psxr_window.MAIN, psxr_engine.GAME_PAGE})
        self.assertFalse(any('psxr' in name for name in stamp_inputs.INPUTS[('psx',)]))

    def test_it_publishes_nothing_while_it_is_barred(self):
        item = SimpleNamespace(path=Path('disc.cue'), title='Game', sha256='ab' * 32, region='ntsc-u')
        with patch.object(psxr_conversion, 'trial', return_value={'report': 'here'}) as trial, patch.object(psxr_conversion, 'bars', return_value=['barred']), \
                patch('retrorecomp.psx.read_input', return_value=item), patch('retrorecomp.psx.bios_for', return_value=None), \
                patch('retrorecomp.toolchain.active', return_value='llvm'), \
                patch('retrorecomp.disc_zip.disc_path', return_value=Path('inside.bin')), \
                patch('retrorecomp.psx.playable', return_value=Path('disc.cue')) as playable, \
                patch('retrorecomp.psx.video_mode', return_value='ntsc'):
            with self.assertRaises(psxr_conversion.NothingPublished) as stopped:
                psxr_conversion.convert('disc.zip', title='Game', cover=None)
            playable.assert_called_once_with(Path('inside.bin'))         # opened as the machine's own converter opens it
            self.assertEqual(trial.call_args.args, (Path('disc.cue'),))
            unknown = SimpleNamespace(free=False, sha256='0' * 64, model='SCPH-7001', version='4.1', path=Path('my bios.bin'))
            with patch('retrorecomp.psx.bios_for', return_value=unknown), self.assertRaisesRegex(ConversionError, 'SCPH-7001 v4.1.*SCPH-5501'):       # before anything is built
                psxr_conversion.convert('disc.zip', title='Game', cover=None, psx_bios='folder')
            for refused in ({'standard_override': 'pal'}, {'profile': 'x.toml'}):       # asked for and not done: never silently
                with self.assertRaises(ConversionError) as stop:
                    psxr_conversion.convert('disc.zip', **refused)
                self.assertNotIsInstance(stop.exception, psxr_conversion.NothingPublished)
            self.assertEqual(trial.call_count, 1)
        self.assertIn('Nothing was published', str(stopped.exception))
        self.assertIn('here', str(stopped.exception))

    def test_a_playable_game_is_still_barred_by_the_engine_s_provenance(self):
        for revision in ('', '0' * 40):                 # none, or another than the pin, which says nothing of it
            with patch.object(psxr_gate, 'PROVENANCE_CLEARED', revision):
                self.assertEqual(psxr_conversion.bars(), [psxr_engine.publication_bar()])
                self.assertIn('PROVENANCE', psxr_engine.publication_bar())
        with patch.object(psxr_gate, 'PROVENANCE_CLEARED', psxr_engine.PSXRECOMP_REV):
            self.assertEqual(psxr_conversion.bars(), [])

    def test_only_a_game_of_the_justifier_alone_is_the_other_core_s(self):
        from retrorecomp import psx_guns
        guns = {serial: psx_guns.JUSTIFIER in psx_guns.devices(serial) and not psx_guns.choice(serial) for serial in psx_guns.GUNS}
        self.assertIn(True, guns.values())
        with patch('retrorecomp.disc_zip.disc_path', side_effect=lambda path: path), patch('retrorecomp.psx.playable', side_effect=lambda path: path):
            for serial, refused in {**guns, 'SLUS-00001': False}.items():
                with patch('retrorecomp.psx_disc.describe', return_value=[SimpleNamespace(serial=serial, exe_sha256='a')]):
                    self.assertEqual(bool(psxr_conversion.refusal('psx', 'game.cue')), refused, serial)
            with patch('retrorecomp.psx_disc.describe', side_effect=OSError('another program holds it')):
                self.assertEqual(psxr_conversion.refusal('psx', 'game.cue'), '')

    def test_a_gun_game_s_ports_and_its_report(self):
        """A GunCon where psx_guns.py has one; a game of the Justifier keeps the pad; a match is offered with pads (gun_modes.py)."""
        from retrorecomp import psx_guns, psxr_report
        from retrorecomp.netplay import gun_modes
        for serial in psx_guns.GUNS:
            (one, two), choice = psxr_conversion.guns_of(serial)
            self.assertEqual((one, two), tuple(int(device == psx_guns.GUNCON) for device in psx_guns.devices(serial)))
            self.assertEqual(choice, psx_guns.choice(serial) if one or two else 0)
            said = psxr_report.light_guns(serial)
            self.assertEqual(said is not None, bool(one or two), serial)
            self.assertEqual(gun_modes.guns_of_report({'light_guns': said}), one + two)
            self.assertEqual(gun_modes.of_report({'light_guns': said}, 'psx'), gun_modes.NONE)
        self.assertEqual(psxr_conversion.guns_of('SLUS-01015'), ((0, 1), 1))        # Die Hard Trilogy 2: the pad in port 1, the gun in port 2
        self.assertEqual(psxr_conversion.guns_of('SLUS-00119'), ((0, 0), 0))        # Die Hard Trilogy: the Justifier, or the pad
        self.assertEqual((psxr_conversion.guns_of(None), psxr_report.light_guns(None)), (((0, 0), 0), None))

    def test_the_gun_s_row_says_what_the_other_core_s_says(self):
        """Two copies of ten words, for Beetle's host stamp not to move: the day it moves, they go in one file."""
        native = psxr_window.ASSETS / 'native'
        def words(name):
            text = (native / name).read_text(encoding='utf-8')
            return re.findall(r'(?s)label\[2\]\[5\] = (\{.*?\}\});', text), re.findall(r'const pad\[5\] = (\{.*?\});', text), re.findall(r'codes\[5\] = (\{.*?\});', text)
        ours, theirs = ([re.sub(r'\s+', ' ', part) for part in sum(words(name), [])] for name in ('psxr_machine/psxr_gun.inc', 'hostkit/adapters/rrhk_psx.c'))
        self.assertEqual((len(ours), ours), (3, theirs))

    def test_a_set_whose_disc_has_another_program_is_the_other_core_s(self):
        """Resident Evil 2, Driver 2, Grand Theft Auto: the second disc's program would be interpreted. Final Fantasy VII's three discs hold the same one, Abe's Exoddus one word of another."""
        def program(pages, load=0x80010000):
            text = b''.join(bytes([page]) * 4096 for page in pages)
            return b'PS-X EXE'.ljust(16, b'\0') + struct.pack('<4I', load, 0, load, len(text)).ljust(0x800 - 16, b'\0') + text
        base = bytes(range(1, 101))
        same = psxr_conversion.pages_that_differ
        self.assertEqual(same(program(base), program(base)), 0)
        self.assertEqual(same(program(base), program(b'\xFF' + base[1:])), 0.01)                  # one page of a hundred
        self.assertEqual(same(program(base), program(base[:50])), 0)                                # shorter, the same as far as it goes
        self.assertEqual(same(program(base[:50]), program(base)), 0.5)
        self.assertEqual(same(program(base), program(base, 0x80110000)), 1)                         # elsewhere in RAM
        self.assertEqual(same(program(b'\1' * 8, 0x80010800), program(b'\1' * 8, 0x80010800)), 0)    # pages are the RAM's, not the file's
        self.assertEqual(same(program(b'\1' * 8, 0x80010800), program(b'\1' * 8, 0x80010000)), 1)         # another address in the same page: no function is where it was
        with patch('retrorecomp.disc_zip.disc_path', side_effect=lambda path: path), patch('retrorecomp.psx.playable', side_effect=lambda path: path):
            held = {'a': program(base), 'b': program(bytes(100)), 'c': program(b'\xFF' + base[1:])}
            for programs, disc in (('a', None), ('aa', None), ('aaa', None), ('ab', 2), ('aab', 3), ('ac', None), ('acb', 3)):
                with (patch('retrorecomp.psx_disc.describe', return_value=[SimpleNamespace(serial='SLUS-00001', exe_sha256=name) for name in programs]),
                      patch.object(psxr_conversion, 'boot_program', side_effect=lambda path, index=0, programs=programs: ('X', held[programs[index]]))):
                    self.assertEqual(psxr_conversion.refusal('psx', 'game.pbp'), psxr_conversion.OTHER_PROGRAM.format(disc=disc, share=100) if disc else '', programs)

    def test_a_game_that_shows_nothing_and_says_nothing_is_refused_by_name(self):
        def row(lit, heard):
            return {'frames': 2760, 'pictures_not_black': lit, 'frames_with_sound': heard}
        with self.assertRaises(psxr_conversion.NeedsOtherCore) as refused:
            psxr_conversion.refuse_nothing_shown(1, {'attract': row(0, 0), 'play': row(0, 0)})
        self.assertIn('Beetle PSX', str(refused.exception))
        self.assertIn('attract (2760 frames), play (2760 frames)', refused.exception.detail)
        for played in ({'attract': row(0, 0), 'play': row(1, 0)}, {'attract': row(0, 1), 'play': row(0, 0)}, {}):      # one sign, or one route, is enough
            psxr_conversion.refuse_nothing_shown(1, played)

    def test_its_python_step_runs_inside_the_converter(self):
        from retrorecomp import psxr_script
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / psxr_script.SCRIPT
            script.parent.mkdir()
            (script.parent / 'beside.py').write_text('WORD = "beside it"', encoding='utf-8')
            script.write_text('import sys, beside\nprint(sys.argv[1:], beside.WORD, __name__)\nsys.exit(3)', encoding='utf-8')
            done = subprocess.run([*map(str, psxr_script.command(Path(folder))), '--static', *psxr_script.ONE_JOB], capture_output=True, text=True, timeout=120)
            self.assertEqual((done.returncode, done.stdout.strip()), (3, "['--static', '--jobs', '1'] beside it __main__"), done.stderr)
            self.assertEqual(sorted(path.name for path in script.parent.iterdir()), ['beside.py', 'compile_overlays.py'])      # nothing written in our copy of the engine
        with patch.object(psxr_script.sys, 'frozen', True, create=True):
            self.assertEqual(psxr_script.command(Path('engine')), [sys.executable, psxr_script.COMMAND, Path('engine')])


class InABatch(unittest.TestCase):
    """What the player's folder is after the batch ran this core on a game it already has, made by Beetle PSX."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.sha, self.said = 'ab' * 32, []
        root = self.root = Path(folder.name)
        self.checkout, self.output = root / 'engine', root / 'games'
        self.reports = self.output / 'datas' / 'reports' / self.sha
        (self.checkout / 'runtime').mkdir(parents=True)
        (self.checkout / 'runtime' / 'runtime.cmake').write_text('', encoding='ascii')
        saves = self.output / 'datas' / 'saves' / 'Game'
        for made in (self.reports, saves):
            made.mkdir(parents=True)
        self.rom, self.target, self.cover = root / 'game.cue', self.output / 'Game.exe', root / 'cover.png'
        self.rom.write_bytes(b'not a disc')
        self.cover.write_bytes(b'cover')
        self.target.write_bytes(b'MZ the game Beetle PSX made')
        self.report = self.reports / 'conversion-report.json'
        self.report.write_text(json.dumps({'core': 'beetle', 'rom': {'sha256': self.sha}}), encoding='utf-8')
        (saves / 'card1.mcd').write_bytes(b'a save')
        self.before = {path: path.read_bytes() for path in (self.target, self.report, saves / 'card1.mcd')}

    def converted(self, *, trial=None, paused=False, converter=None):
        """(the row, how many times the core tried the game), with paths another player shared; `paused`: the window's Pause held it."""
        from retrorecomp import batch, knowledge
        from retrorecomp.systems import get_profile
        item = batch.BatchItem(self.rom, 'Game', 'psx', self.sha, 9, cover=self.cover, video_hint='ntsc')
        clock = iter(range(1000)) if paused else None
        with patch.dict(os.environ, {psxr_engine.CHECKOUT: str(self.checkout)}), \
                patch.object(psxr_conversion, 'trial', **(trial or {'return_value': {'report': 'here'}})) as tried, \
                patch.object(psxr_conversion, 'convert', converter or psxr_conversion.convert), patch.object(psxr_conversion, 'bars', return_value=['barred']), \
                patch('retrorecomp.psx.read_input', side_effect=lambda path: SimpleNamespace(path=path, title='Game', sha256=self.sha, region='ntsc-u', serial='SLUS-00001')), \
                patch('retrorecomp.psx.bios_for', return_value=None), patch('retrorecomp.psxr_engine.unavailable', return_value=''), \
                patch('retrorecomp.toolchain.active', return_value='llvm'), \
                patch('retrorecomp.disc_zip.disc_path', side_effect=lambda path: path), \
                patch('retrorecomp.psx.playable', side_effect=lambda path: path), \
                patch.object(knowledge, 'imported_game', return_value=b'paths another player shared'), \
                patch('retrorecomp.core_budget.paused_seconds', side_effect=lambda: next(clock) if clock else 0):
            result = batch._convert_admitted(1, 0, item, 1, get_profile('psx'), self.output, self.reports, self.target, [], self.said.append,
                                             {'psx_core': 'psxrecomp', 'use_cover': False, 'language': 'en', 'passes': 3, 'force': True})
        return result, tried.call_count

    def untouched(self):
        self.assertEqual({path: path.read_bytes() for path in self.before}, self.before)
        self.assertEqual(sorted(path.name for path in self.output.glob('*.exe')), ['Game.exe'])

    def test_it_runs_once_and_the_present_export_its_report_and_its_saves_stay(self):
        result, tries = self.converted(paused=True)
        self.assertEqual((result['status'], tries), ('measured', 1), (result, self.said))
        self.assertIn('Nothing was published', result['message'])
        self.assertNotIn('_trace', result)
        self.untouched()

    def test_a_failure_of_its_own_is_not_tried_again_without_paths_it_does_not_read(self):
        failure = {'side_effect': ConversionError('the introduction did not end')}
        result, tries = self.converted(trial=failure)
        self.assertEqual((result['status'], tries), ('error', 1), self.said)
        result, tries = self.converted(trial=failure, paused=True)
        self.assertEqual((result['status'], tries), ('error', 2), 'once more after a pause, as every machine')
        self.untouched()

    def test_a_game_that_needs_the_other_core_says_so_and_keeps_what_it_has(self):
        """The player named PSXRecomp: no other core is used without being asked, and the present game, its report and its saves stay."""
        needs = psxr_conversion.NeedsOtherCore(psxr_conversion.OWN_BREAK, 'the long one, at 0x80010040')
        with patch('retrorecomp.psx_conversion.convert', side_effect=AssertionError('the other core was used')):
            result, tries = self.converted(trial={'side_effect': needs})
        self.assertEqual((result['status'], tries), ('error', 1), self.said)
        self.assertIn(psxr_conversion.OWN_BREAK, result['message'])
        self.assertNotIn('0x', result['message'])
        self.assertTrue(any('the long one, at 0x80010040' in line for line in self.said), self.said)
        self.untouched()

    def test_a_core_that_reads_them_is_tried_without_them(self):
        self.assertTrue(machine_cores.reads_imported('psx', {}))
        self.assertFalse(machine_cores.reads_imported('sms', {'sms_core': 'functions'}), 'convert_checked sets them aside')
        self.assertTrue(machine_cores.reads_imported('md', {}))
        with patch.dict(os.environ, {psxr_engine.CHECKOUT: str(self.checkout)}), patch.object(psxr_engine, 'unavailable', return_value=''):       # on Linux too
            self.assertFalse(machine_cores.reads_imported('psx', {'psx_core': 'psxrecomp'}))

    def test_the_batch_publishes_no_game_of_a_developer_s_core_whatever_its_converter_returns(self):
        beetle, second = machine_cores.CORES['psx']
        closed = patch.dict(machine_cores.CORES, {'psx': (beetle, replace(second, developer_only=True))})
        closed.start()
        self.addCleanup(closed.stop)
        built, given = self.root / 'build' / 'RetroPsxr.exe', []

        def makes_a_game(path, *, output, **options):
            built.parent.mkdir(exist_ok=True)
            built.write_bytes(b'MZ a game of the core in development')
            given.append(output)
            self.assertEqual(list(output.iterdir()), [])
            for name in ('conversion-report.json', 'other-file.json'):
                (output / name).write_text(json.dumps({'core': 'psxrecomp', 'executable': str(built)}), encoding='utf-8')
            if self.report.is_file():
                self.untouched()                # now, not once it returned: a converter killed here leaves the export as it was
            return built
        result, _ = self.converted(converter=makes_a_game)
        self.assertEqual(result['status'], 'measured', (result, self.said))
        self.assertIn(str(built), result['message'])
        self.assertNotIn('executable', result)
        self.assertTrue(built.is_file())
        self.untouched()

        def dies(path, **options):
            makes_a_game(path, **options)
            raise ConversionError('after its report')
        self.assertEqual(self.converted(converter=dies)[0]['status'], 'error')
        self.untouched()
        self.assertEqual(sorted(path.name for path in self.reports.iterdir()), ['conversion-report.json'])
        self.assertFalse(any(folder.exists() for folder in given), 'the folder it was given stays')
        # and where the game was never converted: no report of a game that is not there
        self.report.unlink()
        self.target.unlink()
        self.assertEqual(self.converted(converter=makes_a_game)[0]['status'], 'measured')
        self.assertFalse(self.report.exists() or self.target.exists())

    def test_a_report_names_its_core_only_where_there_is_a_choice(self):
        from retrorecomp import batch
        from retrorecomp.systems import get_profile
        for offered in (False, True):
            item = batch.BatchItem(self.rom, 'Game', 'psx', self.sha, 9)
            conversion = batch._Conversion('1/1', item, get_profile('psx'), self.output, self.reports, self.target, [], self.said.append, {}, {})
            conversion.settings, conversion.core, conversion.other_core = {}, machine_cores.primary('psx'), False
            self.report.write_text('{}', encoding='utf-8')
            with patch.object(psxr_engine, 'offered', return_value=offered), patch('retrorecomp.simulation_identity.for_conversion', return_value={}), \
                    patch.object(batch, 'fallback_summary', return_value={'interpreter_percent': 0}), \
                    patch('retrorecomp.route_verdict.verdict', return_value=None):
                conversion.complete_report()
            self.assertEqual(conversion.report.get('core'), 'beetle' if offered else None)


class HiddenRun(unittest.TestCase):
    """The hidden game answers to the window's Stop, and few questions are asked of it."""

    class Game:
        """A process that runs until it is killed."""
        code = None

        def poll(self):
            return self.code

        def wait(self, limit=None):
            return self.code

        def kill(self):
            self.code = 1

    def run_it(self, answers, script='', **more):
        from retrorecomp import core
        game, registered = self.Game(), []

        class Link:
            def __init__(self, process, port, log, clock):
                pass

            def ask(self, command, **fields):
                return answers(command, game, **fields)
        with tempfile.TemporaryDirectory() as folder, patch.object(psxr_conversion.subprocess, 'Popen', return_value=game) as started, \
                patch.object(psxr_conversion, 'Link', Link), \
                patch.object(core, 'core_process', side_effect=lambda process, add=True: registered.append(add)):
            try:
                psxr_conversion.run_route(Path('game.exe'), Path(folder), Path('bios'), Path(folder) / 'run', 600, script, 0, **more)
            finally:
                self.environment = started.call_args.kwargs['env']
                self.assertEqual(registered, [True, False])
                self.assertIsNotNone(game.poll(), 'the hidden game is still there')

    def test_a_scripted_cross_pushes_no_stick(self):
        """The engine's scripted pad pushes its left stick with the cross: in Legend of Mana the checked run then parted from the played game, which has a console's pad."""
        main = (psxr_window.ASSETS / 'native' / psxr_window.MAIN).read_text(encoding='utf-8')
        hidden = main[main.index('static void end_frame(void) {'):]
        hidden = hidden[hidden.index('    if (!windowed) {'):hidden.index('        return;')]
        self.assertLess(hidden.index('engine_frame();'), hidden.index('sio_set_pad_sticks(0, 0x80, 0x80, 0x80, 0x80);'))

    def test_a_break_met_only_in_a_longer_check_of_the_finished_game_refuses_it_too(self):
        """psxr_main.c's own words (rr_own_break): every hidden run of the finished game passes by there."""
        words = re.search(r'"(The game came to a BREAK[^"]*)\\n"', (psxr_window.ASSETS / 'native' / psxr_window.MAIN).read_text(encoding='utf-8'))[1]
        said = words.replace('%08X', '80012340').replace('%05X', '0FB42')

        def game(command, *, cwd, stdout, **more):
            stdout.write(said.encode() + b'\n')
            (Path(cwd) / 'answer').write_text('{}', encoding='utf-8')
            return SimpleNamespace(returncode=0)
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.core.run_process', side_effect=game):
            executable = Path(folder) / 'made' / 'game.exe'
            executable.parent.mkdir()
            executable.write_bytes(b'MZ')
            with self.assertRaises(psxr_conversion.NeedsOtherCore) as refused:
                psxr_conversion.hidden_game(executable, Path(folder), '--state-check', 'answer', 10, 5)
        self.assertIn('at 0x80012340, code 0x0FB42', refused.exception.detail)

    def test_a_game_that_uses_break_for_itself_is_refused_by_name(self):
        """One that its own handler cannot answer (psxr_break.h): the checks' build stops at it, in the engine's own words in the log. One that is answered refuses nothing."""
        for code, words in ((0xFB42, 'needs Beetle PSX.*BREAK'), (7 << 10, 'stopped during its route')):       # a division by zero: a console stops too
            with patch.object(psxr_conversion, 'refuse_own_break', side_effect=lambda folder, real=psxr_conversion.refuse_own_break: (
                    (Path(folder) / 'run.log').write_bytes(f'FATAL: BREAK @ PC=0x80010040, code=0x{code:05X} \u2014 emulation halted; TCP debug server stays live\n'.encode()), real(folder))):
                self.assertRaisesRegex(ConversionError, words, self.run_it, lambda command, game, **fields: {'frame': 5} if command == 'pause' else self.gone())
        with tempfile.TemporaryDirectory() as folder:
            psxr_conversion.refuse_own_break(Path(folder))
            (Path(folder) / 'run.log').write_bytes(b'FATAL: BREAK @ PC=0x80020000, code=0x0FB42\n')
            with self.assertRaises(psxr_conversion.NeedsOtherCore) as refused:
                psxr_conversion.refuse_own_break(Path(folder))
            self.assertIn('at 0x80020000, code 0x0FB42', refused.exception.detail)
            self.assertNotIn('0x', str(refused.exception))

    def gone(self):
        raise ConversionError('the game stopped during its route (exit 1)')

    def test_stop_ends_it(self):
        from retrorecomp import core
        with patch.object(core, 'stop_requested', return_value=True):
            self.assertRaises(core.StopRequested, self.run_it, lambda command, game, **fields: {'frame': 5})
        self.assertEqual(self.environment['PSX_BENCH_EXIT'], '1')            # and it ends by itself if the converter is killed
        self.assertEqual(self.environment['PSX_BENCH_WINDOW'], '1:4800')
        self.assertEqual(self.environment[psxr_conversion.CONVERTER], str(os.getpid()))

    def test_it_ends_with_its_converter(self):
        """Held before its first frame, it has no frame limit: our main watches the converter, in both builds and before anything else."""
        main = OurWindow.MAIN[OurWindow.MAIN.index('int main(int argc'):]
        self.assertRegex(main, rf'converter = getenv\("{psxr_conversion.CONVERTER}"\);\s+if \(converter && \*converter\) \{{')
        self.assertLess(main.index('watch_converter'), main.index('SDL_main('))
        self.assertRegex(OurWindow.MAIN, r'while \(WaitForSingleObject\(converter, \d+\) == WAIT_TIMEOUT\) fflush\(stdout\);\s+TerminateProcess\(GetCurrentProcess\(\)')

    def test_only_the_game_that_holds_the_port_is_asked(self):
        """Two games started together can be given one port: the engine holds it alone and says so, or says that it could not."""
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'run.log'

            def link(said, code=None):
                log.write_text(said, encoding='ascii')
                game = self.Game()
                game.code = code
                return psxr_conversion.Link(game, 5000, log, patience=0)
            line = 'psxrecomp: debug server {}\n'
            self.assertEqual(link('start\n' + line.format('LISTENING on 127.0.0.1:5000')).port, 5000)
            with self.assertRaisesRegex(ConversionError, 'another program may have it'):
                link(line.format('bind(5000) FAILED'))
            for unsaid in ('', line.format('LISTENING on 127.0.0.1:50001'), line.format('LISTENING on 127.0.0.1:5000').rstrip()):
                with self.assertRaisesRegex(ConversionError, 'before its first frame'):       # another's port, or a line half written
                    link(unsaid, code=1)

    def test_a_run_that_breaks_off_is_a_conversion_error(self):
        """The row then says what happened, not Python's own words."""
        with self.assertRaisesRegex(ConversionError, 'left no report'):
            self.run_it(lambda command, game, at=[0], **fields: game.kill() or {} if command == 'quit' else {'frame': at.append(at[-1] + fields.get('frames', 0)) or at[-1]})
        with self.assertRaisesRegex(ConversionError, 'did not end'):
            psxr_conversion.wait_for_end(self.Game(), 5, iter(range(0, 100, 3)).__next__)
        link = psxr_conversion.Link.__new__(psxr_conversion.Link)
        link.process, link.port, link.count, link.clock = self.Game(), 1, 0, lambda: 0
        sock = MagicMock()
        sock.__enter__.return_value.recv.side_effect = [b'{"frame": 6', b'']
        with patch.object(psxr_conversion.socket, 'create_connection', return_value=sock), self.assertRaisesRegex(ConversionError, 'was cut'):
            link.ask('frame')

    def played(self, every=0, observed=False, script='', first=0, lost=()):
        """What a run asks of a game that does as it is told; `lost`: the steps, by their frame, that the engine leaves unanswered."""
        said, at = [], [first]

        def answer(command, game, **fields):
            if command == 'quit':
                game.kill()
            if command == 'step':
                said.append(at[0])
                at[0] += fields['frames']
                return {'ok': at[0] not in lost}
            if command not in ('frame', 'pause'):
                said.append((command, at[0]) if command != 'input_route_append' else command)
            return {'ok': True, 'frame': at[0]}
        with self.assertRaisesRegex(ConversionError, 'left no report'):
            self.run_it(answer, script, every=every, observed=observed)
        return said

    def test_two_runs_ask_the_same_at_the_same_frames(self):
        """Two conversions of a game are one version to the room only when the code they saw is the same: nothing may depend on the PC's pace."""
        stops = [step for step in range(0, 600, 60)]
        self.assertEqual([step for step in self.played() if isinstance(step, int)], stops)
        seen = self.played(observed=True)
        self.assertEqual([at for what, at in (row for row in seen if isinstance(row, tuple)) if what == 'overlay_capture_dump'], [*range(60, 601, 60)])
        self.assertEqual(seen[-2:], [('audio_wav', 600), ('quit', 600)])
        self.assertEqual(self.played(observed=True, lost=(120, 600)), seen)
        pictures = [at for what, at in (row for row in self.played(every=250) if isinstance(row, tuple)) if what == 'screenshot']
        self.assertEqual(pictures, [250, 500])
        self.assertEqual(self.environment['PSX_X_DEBUG_PAUSE'], '1h')
        self.assertEqual(Path(self.environment['RR_PSXR_TRACE']).name, 'trace.txt')

    def test_the_game_waits_while_it_is_given_its_route(self):
        """A route that arrives after its first press would play another game than the window's."""
        script = '20 0001 0\n30 0000 0\n'
        self.assertEqual(self.played(script=script, first=1)[:4], [*['input_route_append'] * 2, ('input_route_start', 1), 1])
        with self.assertRaisesRegex(ConversionError, 'came too late'):
            self.run_it(lambda command, game, **fields: {'ok': True, 'frame': 20}, script)
        with self.assertRaisesRegex(ConversionError, 'did not wait'):
            self.run_it(lambda command, game, **fields: {'ok': True, 'frame': 61})

    def test_a_game_that_does_not_stop_where_it_was_told_is_refused(self):
        link = MagicMock()
        link.halted.return_value = ''
        link.ask.side_effect = lambda command, **fields: {'frame': 130}
        with self.assertRaisesRegex(ConversionError, 'at frame 130, it was to stop at frame 120'):
            psxr_conversion.advance(link, 60, 120)
        link.ask.side_effect = lambda command, **fields: {'frame': 90}
        with patch.object(psxr_conversion.time, 'sleep'), self.assertRaisesRegex(ConversionError, 'at frame 90'):
            psxr_conversion.advance(link, 60, 120, iter(range(0, 3000, 100)).__next__)

    def test_a_console_the_engine_holds_for_good_is_not_waited_for(self):
        """Its own words on an operation it does not know (four of the hardware test programs, 29 December 2026): it answers for ever and the frame never comes."""
        link = psxr_conversion.Link.__new__(psxr_conversion.Link)
        with tempfile.TemporaryDirectory() as folder, patch.object(psxr_conversion.Link, 'ask', lambda self, command, **fields: {'frame': 684}):
            link.log = Path(folder) / 'run.log'
            link.log.write_text('tty: gpu/gp0-e1\nFATAL: GPU GP1 unknown command 0x09 (word 0x09000000) \u2014 emulation halted; TCP debug server stays live on port 58307 '
                                'for post-mortem ring queries.\n', encoding='utf-8')
            self.assertRaisesRegex(ConversionError, r'at frame 684 \(GPU GP1 unknown command 0x09', psxr_conversion.advance, link, 660, 720)


class OurWindow(unittest.TestCase):
    """The game a player would open: our main over the host kit, the engine's own program under it."""
    MAIN = (psxr_window.ASSETS / 'native' / psxr_window.MAIN).read_text(encoding='utf-8')

    # Written out: a name that leaves psxr_window.HOOKS must be missed here.
    HOOKS = {'gpu_set_vblank_callback': 'rr_psxr_vblank', 'spu_output_pop': 'rr_psxr_sound', 'memcard_init_slots': 'rr_psxr_cards',
             'debug_server_set_shutdown_callback': 'rr_psxr_stop', 'freeze_heartbeat_start': 'rr_psxr_watch', 'GetModuleFileNameW': 'rr_psxr_module',
             'psx_frontend_on_savestate_loaded': 'rr_psxr_restored'}

    def function(self, name: str) -> str:
        """The body of one function of our main."""
        head = re.search(rf'(?m)^\w[^\n;]*\b{name}\([^\n;]*\) \{{', self.MAIN)
        body = self.MAIN[head.end():]
        line = body.split('\n', 1)[0]
        return line if line.endswith('}') else body.split('\n}', 1)[0]

    def test_each_name_given_to_our_file_is_there_and_calls_the_real_one(self):
        self.assertEqual(psxr_window.HOOKS, self.HOOKS)
        lines = '\n'.join(psxr_window.cmake(Path('window'), Path('sdl'), 'psx-game', checked=False))
        for theirs, ours in self.HOOKS.items():
            self.assertRegex(lines, rf'COMPILE_DEFINITIONS .*\b{theirs}={ours}\b')
            if theirs == 'psx_frontend_on_savestate_loaded':        # main.cpp has this one, and the engine calls it: ours has the engine's name
                theirs, ours = ours, theirs
            self.assertIn(f'{theirs}(', self.function(ours))
        self.assertRegex(lines, r'/runtime/src/savestate.c" APPEND PROPERTY COMPILE_DEFINITIONS cdrom_accelerate_after_savestate=rr_psxr_drive_as_saved\)')
        self.assertIn('void rr_psxr_drive_as_saved(void) {}', self.MAIN)            # the drive goes on as it was saved
        for source in ('boot_state', 'boot_state_capture_jobs'):                    # and the state holds the whole console
            self.assertIn(f'/runtime/src/{source}.c" APPEND PROPERTY COMPILE_DEFINITIONS getenv=rr_psxr_setting)', lines)
            self.assertIn(f'/runtime/src/{source}.c" APPEND PROPERTY COMPILE_OPTIONS -UPSX_NO_DEBUG_TOOLS)', lines)
        self.assertIn('"PSX_TAS_SAVE_STATE_AT") ? yes : NULL', self.function('rr_psxr_setting'))
        self.assertLessEqual({'18', '1a', '1f'}, set(psxr_conversion.STATE_PARTS))
        self.assertEqual(lines.count('set_property(SOURCE'), 6)
        self.assertIn('/runtime/src/main.cpp"', lines)

    def test_the_disc_in_the_drive(self):
        change, start = self.function('change_disc'), self.function('describe_game')
        self.assertLess(change.index('if (loading) return;'), change.index('cdrom_disc_select('))
        self.assertLess(change.index('if (!fntrace_is_game_started())'), change.index('cdrom_disc_select('))        # psx_disc_tray.h: the BIOS stops for good
        self.assertIn('"Disc %d/%d cannot be read"', change)
        finish, reset = self.function('finish'), self.function('reset')
        self.assertLess(reset.index('rrhk_environment(START_DISC, disc)'), reset.index('rrhk_start_again(NULL)'))  # Restart keeps it, as the other core does: the new program is made at once
        self.assertIn('getenv(START_DISC)', start)
        self.assertIn('ferror(f)', start)
        main = self.function('main')
        self.assertIn('if (!opened) refuse(', main)
        self.assertLess(main.index('atexit(stopped)'), main.index('SDL_main(', main.index('atexit(stopped)')))    # and a game its engine ends says so
        self.assertTrue(finish.lstrip().startswith('ended = true;'))

    def test_a_quick_state_of_an_empty_drive_is_not_saved(self):
        body = self.function('state_file')              # it would take the place of a good one, and no load could put its disc back
        self.assertLess(body.index('several_discs() && !snapshot.disc'), body.index('write_whole('))

    def test_a_quick_state_that_is_not_there_has_no_size(self):
        self.assertTrue(self.function('read_whole').lstrip().startswith('*size = 0;'))

    def test_the_game_a_player_opens_has_no_diagnostics_and_the_checked_one_no_window(self):
        def build(checked):
            return '\n'.join((psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'X', Path('C:/sdl'), Path('C:/b'), {}, checked=checked),
                              *psxr_window.cmake(Path('window'), Path('sdl'), 'psx-game', checked=checked)))
        for word in ('TCP_DEBUG_RELEASE', 'DIAG_RINGS_RELEASE', 'RR_PSXR_CHECKED=1 '):
            self.assertIn(word, build(True))
            self.assertNotIn(word, build(False))
        self.assertIn('set(PSX_BUILD_MODE release CACHE STRING "" FORCE)', build(False))       # in any other mode the words above are ignored
        self.assertNotIn('PSX_BUILD_MODE release', build(True))
        self.assertIn('RR_PSXR_CHECKED=0 ', build(False))
        checked, played = self.function('main').split('windowed = true;')
        self.assertRegex(checked, r'if \(RR_PSXR_CHECKED\) \{\s+if \(hidden\) return SDL_main\(argc, argv\);[^}]*return 2;\s+\}')
        self.assertIn('"--headless"', played)

    def test_nothing_of_the_other_core_is_in_the_window(self):
        from retrorecomp import psx_build
        own = {*psx_build.MACHINE_FILES, 'psx_host.c', 'console16_state.c'}
        lines = '\n'.join(psxr_window.cmake(Path('window'), Path('sdl'), 'psx-game', checked=False))
        for name in own:
            self.assertNotIn(name, psxr_window.FILES)
            self.assertNotIn(f'/{name}"', lines)
        self.assertNotIn('rrhk_psx', lines)

    def test_the_engine_s_files_stay_under_the_game_s_datas(self):
        """The engine writes beside the program and looks up to three folders above it for a catalogue that starts another program."""
        folders = re.search(r'parts\[\] = \{(.*?)\};', self.function('own_folder'))[1].split(', ')
        self.assertEqual(folders, ['L"\\\\datas"', 'L"\\\\psxrecomp"', 'disc', 'L"\\\\engine"'])
        self.assertIn('L"%ls\\\\game.exe", home', self.function('rr_psxr_module'))
        self.assertIn('PSX_OVERLAY_CAPTURES=%ls', self.function('own_folder'))

    def test_the_engine_is_started_in_that_folder_and_its_watch_is_off(self):
        folder = self.function('own_folder')
        self.assertRegex(folder, r'\|\| _wputenv\(notes\)\) return false;')
        self.assertIn('return !_wchdir(home);', folder)
        self.assertIn(' if (!windowed) freeze_heartbeat_start(name); }', self.function('rr_psxr_watch'))

    def test_a_card_of_the_wrong_size_is_set_aside_and_one_that_cannot_be_read_is_left_alone(self):
        """Never opened by the engine, which would write over it; no card at all when it cannot be read or set aside. The reading is save_read.h's
        (tests/test_held_saves.py): a card held by another program is not a damaged one."""
        cards = self.function('rr_psxr_cards')
        self.assertIn('found = rr_save_read(file, MEMCARD_SIZE, &tries, &data, &size);', cards)
        self.assertIn('if (found == RR_SAVE_HELD) card_notice = 3; ', cards)
        aside = 'else if (found == RR_SAVE_READ && size != MEMCARD_SIZE) card_notice = !in_match() && rr_save_set_aside(file) ? 1 : 3;'        # in a match, not a file is touched
        self.assertRegex(cards, re.escape(aside) + r'\s+usable = card_notice != 3;')
        self.assertLess(cards.index(aside), cards.index('if (!usable) ours[0].enabled = 0;'))
        self.assertLess(cards.index('ours[0].enabled = 0;'), cards.rindex('memcard_init_slots('))

    def test_a_card_the_engine_could_not_open_is_said(self):
        cards = self.function('rr_psxr_cards')
        self.assertIn('strlen(path) < CARD_PATH', cards)
        after = cards.split('memcard_init_slots(', 1)[1]
        self.assertRegex(after, r'if \(usable && !memcard_is_present\(0\)\) \{[^\n]*\n\s+card_notice = 2;')
        self.assertRegex(after, r'if \(in_match\(\)\) \{[^\n]*\n\s+ours\[0\] = \(MemcardSlotConfig\)\{"match.mcr", 1\};\n\s+memcard_init_slots\(folder, ours\);')      # a match has its blank card there too

    def test_the_card_s_name_is_the_one_an_export_has(self):
        """The title's file name and the disc, as the other core writes them, in this core's folder."""
        from retrorecomp import psx_cards
        self.assertRegex(self.MAIN, r'saves", RR_PSXR_STATE_NAME, RR_PSXR_DISC_SHA, "\.mcr"\)')
        with tempfile.TemporaryDirectory() as folder:
            staged = psxr_window.stage(Path(folder), title='A: "game" (USA)', identity='ab' * 32, description='[game]\n', sheets=['disc1.cue'])
            names = dict(re.findall(r'#define RR_PSXR_(\w+) (".*")', (staged / 'psxr_game.h').read_text(encoding='utf-8')))
        name = json.loads(names['STATE_NAME']) + '-' + json.loads(names['DISC_SHA'])[:12] + '.mcr'
        self.assertEqual(name, psx_cards.card_file(Path(), 'A: "game" (USA)', 'ab' * 32).name)

    def test_the_card_is_never_the_other_core_s(self):
        """Same disc, same folder: each core has its card in a folder of its own, so none opens or sets aside the other's."""
        other = (psxr_window.ASSETS / 'native/psx_machine/psx_main.c').read_text(encoding='utf-8')
        folders = [re.findall(r'rr_game_data_file\([^;]*?"([^"]+)", *\w+, *\w+, "\.mcr"\)', text) for text in (self.MAIN, other)]
        self.assertEqual(folders, [['psxrecomp\\\\saves'], ['saves']])
        self.assertNotIn('"saves"', self.MAIN)

    def test_the_known_differences_of_its_console_are_in_the_report_and_on_the_page(self):
        page = (psxr_window.ASSETS / 'docs/PLAYSTATION.md').read_text(encoding='utf-8').split('Known differences of its console')[1].split('\n## ')[0]
        self.assertIn("'known_hardware_differences': list(HARDWARE_DIFFERENCES)", Path(psxr_conversion.__file__).read_text(encoding='utf-8'))
        self.assertEqual(page.count('\n- **'), len(psxr_conversion.HARDWARE_DIFFERENCES))
        for figure in ('49.75', '0.5 %', '1.33 times', 'three quarters', 'dithering'):
            self.assertIn(figure, page.lower() if figure == 'dithering' else page)
            self.assertIn(figure, ' '.join(psxr_conversion.HARDWARE_DIFFERENCES))
        self.assertIn('machine.frame_seconds = (double)g_psx_vblank_cycles / CLOCK', self.MAIN)        # the kit's clock follows the engine's frame

    def test_a_player_s_controls_are_the_other_core_s(self):
        """One table for both cores: neither has a key, a button or a name of its own, so their defaults cannot differ."""
        native = psxr_window.ASSETS / 'native'
        shared, other = ((native / name).read_text(encoding='utf-8') for name in ('psx_controls.h', 'hostkit/adapters/rrhk_psx.c'))
        rows = re.findall(r'\{"([\w ]+)", L"\w+", (\w+), RRHK_\w+, \w+, \{SDL_SCANCODE_\w+, SDL_SCANCODE_\w+\}, PADS\(\w+\)\}', shared)
        self.assertEqual((len(rows), rows[-1]), (18, ('Change disc', '0')))
        for source in (self.MAIN, other):
            code = re.sub(r'/\*.*?\*/', '', source, flags=re.S)
            self.assertIn('#include "psx_controls.h"', code)
            self.assertIn('.actions = actions, .action_count =', code)
            self.assertNotRegex(code, r'\bRrhkAction\b|\bPADS\(|\bSDLK_')
        self.assertNotIn('SDL_SCANCODE_', other)
        self.assertEqual(re.search(r'enum \{ CONTROLS = (\w+) \}', self.MAIN).group(1), 'DISC')         # all but Change disc, the last
        self.assertEqual(psxr_conversion.CONTROLS, len(rows) - 1)
        section = [re.findall(r'\.ini_section = (L"\w+")', text) for text in (self.MAIN, other)]     # where a player's controls are kept
        self.assertEqual(section[0], ['L"PlayStation"'])
        self.assertEqual(*section)
        # this core's bits are the console's own, those the other core's check expects of each control
        console = [int(bit) for bit in re.search(r'ps_bits\[ACTIONS\] = \{([^}]*)\}', other).group(1).split(',')]
        ours = {name: int(bit) for name, bit in re.findall(r'(RR_PSX_PAD_\w+) = 1 << (\d+)', self.MAIN)}
        self.assertEqual([ours.get(bit) for _, bit in rows[:16]], console[:16])

    def test_its_keys_reach_its_pad(self):
        """Real key messages, through SDL and the kit, to the word the engine is handed: tools/psxr_controls_selftest.py."""
        spec = importlib.util.spec_from_file_location('psxr_controls_selftest', psxr_window.ASSETS / 'tools' / 'psxr_controls_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:        # its own: another suite may run in this checkout
            answer = selftest.check(Path(folder).resolve())
            matches = selftest.match(Path(folder).resolve())
            guns = selftest.light_guns(Path(folder).resolve())
        self.assertEqual(matches, selftest.MATCHES)         # two of it in a match, on the host's card
        self.assertEqual(guns, dict.fromkeys(guns, True))       # the GunCon: its buttons, its aim in each shape of the picture, its shot off the screen
        for name in ('whole', 'russian'):           # a keyboard with no Latin letter stops nothing
            self.assertIsInstance(answer[name], dict, answer[name])
            self.assertEqual([answer[name][part] for part in ('checked', 'with_a_key', 'skipped', 'focus_checked')], [34, 31, 0, False])
        # no graphics card, or one that stops giving pictures: the CPU draws and the game goes on to its last frame
        for name in ('no card', 'lost card'):
            self.assertEqual(answer[name], {'exit': 0, 'renderer': 'cpu', 'card_refused': True, 'scale': 4, 'drawn': 4, 'frames': 90}, name)
        self.assertIn('The path of this game is too long', answer['long path'])
        self.assertEqual(answer['free bios'], [(0, 30), (0, 30)])       # a player with no BIOS: the free one is where the engine looks for it
        self.assertEqual(answer['shapes'], selftest.SHAPES)       # Aspect ratio and Overscan crop
        self.assertEqual(answer['heavy'], {'resolution=0': 0, 'resolution=1': 1})        # a resolution too heavy for the PC is said, once
        # a pad that loses a button, and a pad whose mode never changes, are seen
        self.assertIn('player 1 Cross, player 1 Analog, player 2 Cross,', answer['broken'])
        # what a player's own run says of itself; a hidden window is never in front
        for line in ('ended by itself or by the player after', 'NEVER in front', 'F1 to F12 included: 31', 'taken by the engine 1, its mode changed 1 times, analog now',
                     '  Right: frames held by the keyboard 1, by the gamepad\'s button 0, by its stick 0; in the engine\'s pad 1'):
            self.assertIn(line, answer['log'])

    def test_its_graphics_rows_are_the_other_core_s(self):
        """The same names, keys, values and starting values, but the word in brackets: this card draws with OpenGL. Values it lacks are the last of a row."""
        def rows(text):
            values = {name: re.findall(r'"([^"]*)"', said) for name, said in re.findall(r'(?m)^static const char \*const (\w+)\[\] = \{(.*)\};', text)}
            return {key: (name, values[given][:int(count)], int(start)) for name, key, given, count, start in
                    re.findall(r'\{"([^"]+)", L"(\w+)", (\w+), (\d), (\d)\}', text)}
        native = psxr_window.ASSETS / 'native'
        ours = rows((native / psxr_window.VIDEO[1]).read_text(encoding='utf-8'))
        theirs = rows((native / 'hostkit/adapters/rrhk_psx.c').read_text(encoding='utf-8'))
        self.assertEqual([*ours], ['renderer', 'resolution', 'antialiasing', 'texture_filter', 'pgxp', 'pgxp_texture', 'dithering', 'aspect', 'crop'])
        self.assertEqual([*ours], [key for key in theirs if key in ours])                   # and in the same order
        for key, (name, values, start) in ours.items():
            self.assertEqual((name, start), (theirs[key][0], theirs[key][2]))
            self.assertEqual([value.replace('OpenGL', 'Vulkan') for value in values], theirs[key][1][:len(values)])

    def test_the_checks_draw_with_the_cpu_and_nothing_else(self):
        """What a conversion compares is the reference: its CPU at 1x (each row's own start), without the card or PGXP; a player's game starts with both."""
        text = (psxr_window.ASSETS / 'native' / psxr_window.VIDEO[1]).read_text(encoding='utf-8')
        self.assertIn('values[] = {"renderer=1", "pgxp=0", "pgxp_texture=0", "aspect=2"};', text)
        self.assertIn('if (getenv("RETRORECOMP_HOST_TEST_FRAMES")) video_checks(rrhk_adapter());', self.MAIN)
        self.assertLess(self.MAIN.index('video_checks(rrhk_adapter())'), self.MAIN.index('rrhk_open(rrhk_adapter()'))
        # the console's own memory is drawn by the CPU, without an enhancement, whatever the rows ask
        self.assertIn('    sw_set_faithful_authority(1);', text)
        self.assertNotIn('gl_renderer_set_cpu_auth_dual(0)', text)
        self.assertNotIn('sw_set_faithful_authority(0)', text)
        for checked in (True, False):           # both builds have the hooks: they are compared
            made = psxr_conversion.project_cmake(Path('e'), Path('p'), 'BOOT', Path('sdl'), Path('b'), {}, checked=checked)
            self.assertIn('    PRELOADED_MODS_DIR NONE\n    PGXP', made)

    def test_its_window_starts_as_the_other_core_s(self):
        """Restart is a new program here: the kit makes it and brings its window to the front (rrhk_restart.inc), once the card and the rest are written."""
        finish = self.MAIN[self.MAIN.index('static void finish('):self.MAIN.index('/* The end of a frame of the console')]
        for step in ('engine_stop();', 'rrhk_close();'):
            self.assertLess(finish.index(step), finish.index('rrhk_start_again_now()'))
        self.assertNotIn('CreateProcess', self.MAIN)

    def test_a_key_that_reaches_nothing_stops_the_conversion(self):
        def check(rows, status=0):
            def game(args, **rest):
                Path(args[2]).write_text('\n'.join(json.dumps(row) for row in rows), encoding='utf-8')
                self.assertEqual(args[1], '--input-check')
                self.assertNotIn('RETRORECOMP_HOST_TEST_INPUT', rest['env'])    # a script would answer in the keyboard's place
                return SimpleNamespace(returncode=status)
            with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.core.run_process', side_effect=game):
                exe = Path(folder) / 'RetroPsxr.exe'
                exe.write_bytes(b'')
                return psxr_conversion.input_check(exe, Path(folder) / 'keys', {})
        good = [{'player': 1, 'action': 'Cross', 'key': 'X', 'skipped': False, 'mode_locked_by_the_game': False, 'ok': True}] * 34
        self.assertEqual(check(good)['failed'], 0)
        some = check([*good[1:], {**good[0], 'skipped': True}])
        self.assertEqual((some['with_a_key'], some['skipped']), (33, 1))
        for rows, status in ((good[1:], 0), (good, 5), ([*good[1:], {**good[0], 'ok': False}], 0), ([], 0)):
            self.assertRaises(ConversionError, check, rows, status)

    def play(self, *, held=False, **row):
        status = row.pop('status', 0)

        def game(args, *, cwd, env, **rest):
            self.seen = env, (cwd / 'input.txt').read_text(encoding='ascii')
            self.ran = Path(args[0]), cwd, rest['creationflags']
            Path(args[2]).write_text(json.dumps({'frames': 100, 'card_notice': 0, 'height': 224, 'shown_width': 299, **row}), encoding='utf-8')
            return SimpleNamespace(returncode=status)
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.core.run_process', side_effect=game), \
                patch.dict(os.environ, {'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'loud'}):
            exe = Path(folder) / 'RetroPsxr.exe'
            exe.write_bytes(b'')
            result = psxr_conversion.run_window(exe, Path(folder) / 'run', 100, '20 0001 0\n30 0000 0\n', 10, {})
            self.assertEqual((Path(folder) / 'run' / exe.name).exists(), held)
            return result

    def test_its_check_is_hidden_silent_and_plays_the_route(self):
        self.assertEqual(self.play()['frames'], 100)
        env, script = self.seen
        self.assertEqual({name: env.get(name) for name in ('SDL_AUDIODRIVER', 'SDL_VIDEODRIVER', 'RETRORECOMP_HOST_TEST_FRAMES', 'RETRORECOMP_HOST_TEST_UNPACED',
                                                           'RETRORECOMP_NO_RESUME')},
                         {'SDL_AUDIODRIVER': 'dummy', 'SDL_VIDEODRIVER': None, 'RETRORECOMP_HOST_TEST_FRAMES': '99', 'RETRORECOMP_HOST_TEST_UNPACED': '1',
                          'RETRORECOMP_NO_RESUME': '1'})        # the kit stops at the blank after its last frame
        self.assertEqual(env.get(psxr_conversion.CONVERTER), str(os.getpid()))
        self.assertEqual(env.get('RR_PSXR_AT_THE_GAME'), '1')   # as the checked run it is compared with: a player's game starts with the BIOS's introduction
        self.assertIn('getenv("RR_PSXR_AT_THE_GAME") ? NULL : strstr(described, at_the_game)', (psxr_engine.ROOT / 'native/psxr_machine/psxr_main.c').read_text(encoding='utf-8'))
        executable, folder, flags = self.ran
        self.assertEqual(executable.parent, folder)             # a copy, with its data beside it: never the one that was built
        self.assertEqual(flags, psxr_conversion.HIDDEN)
        if os.name == 'nt':
            self.assertTrue(flags & subprocess.CREATE_NO_WINDOW)
        self.assertEqual(script.splitlines()[1:], ['10 1 0x4000', '20 1 0x0000'])

    def test_a_window_that_closes_early_or_saves_nothing_stops_the_conversion(self):
        for wrong in ({'frames': 40}, {'card_notice': 2}, {'status': 1}, {'shown_width': 320}):
            with self.assertRaises(ConversionError):
                self.play(**wrong)

    def test_a_copy_still_held_never_hides_how_the_run_ended(self):
        from retrorecomp import core
        with patch.object(Path, 'unlink', side_effect=PermissionError('held by an antivirus')):
            self.assertEqual(self.play(held=True)['frames'], 100)
            with self.assertRaisesRegex(ConversionError, '40'):
                self.play(held=True, frames=40)
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder, \
                    patch.object(core, 'run_process', side_effect=core.StopRequested('Stop')):
                exe = Path(folder) / 'RetroPsxr.exe'
                exe.write_bytes(b'')
                self.assertRaises(core.StopRequested, psxr_conversion.run_window, exe, Path(folder) / 'run', 100, '', 0, {})

    def test_the_checked_console_is_watched_without_the_engine_s_sampler(self):
        """The sampler moves the moments at which the devices are looked at, so the console with it is not the one a player gets."""
        with tempfile.TemporaryDirectory() as folder, patch.object(psxr_conversion.subprocess, 'Popen', side_effect=InterruptedError) as started:
            self.assertRaises(InterruptedError, psxr_conversion.run_route, Path('game.exe'), Path(folder), Path('bios'), Path(folder) / 'run', 60, '', 0,
                              environment={'PSX_BIOS_HLE': '0'})
        given = started.call_args.kwargs['env']
        self.assertEqual((given['PSX_GCP_PERIOD'], given['PSX_BIOS_HLE'], given['SDL_VIDEODRIVER']), ('0', '0', 'dummy'))

    def test_the_played_game_must_do_what_the_checked_one_did(self):
        one = {blank: (str(blank * 9), '0', f'ram{blank}', 'sound', 'picture') for blank in (60, 120, 180, 240)}
        idle = {**one, 180: ('1620', '0', 'other', 'sound', 'picture')}
        played = {blank: row for blank, row in one.items() if blank < 240}
        self.assertEqual(psxr_conversion.same_console(one, played, idle, 200),
                         {'compared': list(psxr_conversion.TRACE), 'at_frames': [60, 180, 3], 'the_presses_act_by_frame': 180,
                          'the_presses': 'they changed the run by frame 180, the same in both builds'})
        for without, why in ((one, 'ran the same without them'), ({}, 'no route without a press')):
            unproved = psxr_conversion.same_console(one, played, without, 200)
            self.assertIsNone(unproved['the_presses_act_by_frame'])
            self.assertIn(why, unproved['the_presses'])
        for part, name in enumerate(psxr_conversion.TRACE):
            wrong = list(one[120])
            wrong[part] = 'x'
            with self.assertRaisesRegex(ConversionError, rf'by frame 120 \({name}\)'):
                psxr_conversion.same_console(one, {**played, 120: tuple(wrong)}, idle, 200)
        for short in ({}, {60: one[60], 120: one[120]}):            # a run that wrote nothing, or stopped before the end
            with self.assertRaisesRegex(ConversionError, 'cannot be compared'):
                psxr_conversion.same_console(one, short, idle, 200)
        with self.assertRaisesRegex(ConversionError, 'cannot be compared'):
            psxr_conversion.same_console({60: one[60]}, played, idle, 200)
        self.assertEqual(self.MAIN.count('trace_frame();'), 2)      # both builds write it
        window = self.function('end_frame').split('if (!opened)')[1]
        self.assertLess(window.index('++frame;'), window.index('rrhk_frame_done()'))      # else a press comes a frame later than in the check
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / 'trace.txt'
            self.assertEqual(psxr_conversion.read_trace(file), {})
            file.write_text('60 540 0 a b c\n120 10', encoding='ascii')
            self.assertEqual(psxr_conversion.read_trace(file), {60: ('540', '0', 'a', 'b', 'c')})


class Licences(unittest.TestCase):
    def ninja(self, *objects) -> Path:
        path = Path(self.folder.name) / 'build.ninja'
        lines = [f'build {name}: CXX {name.removesuffix(".obj").removesuffix(".o")} | made.h || {"beetle_later"}' for name in objects]
        lines.append('build beetle_oracle.exe: LINK mednafen_psx.c.obj')                    # another target of the engine's build
        path.write_text('\n'.join([*lines, 'build game.exe other.map: LINK $\n ' + ' '.join(objects)]) + '\n', encoding='utf-8')
        return path

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_a_comparison_emulator_never_reaches_a_game(self):
        for name in ('beetle_libretro.cpp.obj', 'src/beetle_main.cpp.o', 'x/mednafen_psx.c.obj', 'duckstation_oracle.cpp.obj',
                     'mednafen/psx/spu.cpp.obj', 'beetle-psx/libretro.cpp.obj', 'beetle_main.cxx.obj', 'mednafen_cpu.S.obj', 'lib/libbeetle_psx.a',
                     'C$:/other/Beetle$ PSX/gpu.c.obj'):
            with self.subTest(name):
                self.assertRaises(ConversionError, psxr_engine.check_link_inputs, self.ninja('gpu.c.obj', name), 'game.exe')

    def test_the_folder_retro_recomp_is_in_is_not_an_emulator_s(self):
        with patch.object(psxr_engine, 'ROOT', Path('C:/duckstation/work')):
            psxr_engine.check_link_inputs(self.ninja('C$:/Duckstation/work/gpu.c.obj', 'x/C_/duckstation/work/spu.c.obj'), 'game.exe')

    def test_a_build_that_does_not_say_what_the_game_is_made_from_is_refused(self):
        self.assertRaises(ConversionError, psxr_engine.check_link_inputs, self.ninja('gpu.c.obj'), 'another.exe')

    def test_the_engine_s_own_reader_of_a_texture_pack_format_is_its_own_code(self):
        psxr_engine.check_link_inputs(self.ninja('gpu.c.obj', 'src/duckstation_texture_pack.cpp.obj', 'spu.c.obj'), 'game.exe')


    def test_a_player_s_build_with_the_engine_s_diagnostics_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            ninja = Path(folder) / 'build.ninja'

            def check(*flags):
                ninja.write_text(''.join(f'build a.obj: C\n  DEFINES = -DX=1 {one}\n' for one in flags), encoding='ascii')
                psxr_engine.check_player_build(ninja)
            plain = '-DPSX_HAS_DIAGNOSTIC_RINGS=0 -DPSX_HAS_TCP_DEBUG=0'
            check(plain, plain)
            for wrong in (plain.replace('RINGS=0', 'RINGS=1'), plain.replace('DEBUG=0', 'DEBUG=1')):
                self.assertRaises(ConversionError, check, plain, wrong)
            for unsaid in ('', '-DPSX_HAS_TCP_DEBUG=0', '-DPSX_HAS_DIAGNOSTIC_RINGS=0'):
                self.assertRaises(ConversionError, check, unsaid)


@unittest.skipUnless(os.name == 'nt', 'this core is built on Windows only')
class WholeTrial(unittest.TestCase):
    """`trial` from end to end with the tools, the engine and the games stood in for: which build is played, and what is compared."""

    def tried(self, level='standard', *, obeys=True, window=None, discs=1, started_on=None, changed=None, pictures=7):
        from retrorecomp import conversion_common, core, library, paths, platforms, psx, psx_pack
        self.played, self.sheets, self.changed = [], [], []

        def run(args, **options):
            words = [str(word) for word in args]
            if '-S' in words:                       # the engine's own rule: the diagnostics are out in its release mode alone
                source, build = (Path(words[words.index(word) + 1]) for word in ('-S', '-B'))
                build.mkdir(parents=True, exist_ok=True)
                on = int(not (obeys and 'set(PSX_BUILD_MODE release ' in (source / 'CMakeLists.txt').read_text(encoding='utf-8')))
                (build / 'build.ninja').write_text(f'  DEFINES = -DPSX_HAS_TCP_DEBUG={on} -DPSX_HAS_DIAGNOSTIC_RINGS={on}\n', encoding='ascii')
                return '-- BIOS backends linked: OpenBIOS\n-- Retro-Recomp: 9 files of translated code'
            if '--build' in words:
                build = Path(words[words.index('--build') + 1])
                (build / 'RetroPsxr.exe').write_bytes(b'played' if 'played' in build.parts else b'checked')
            return ''

        def trace(folder, frames, acted, ram='same'):
            folder.mkdir(parents=True, exist_ok=True)
            (folder / 'trace.txt').write_text(''.join(f'{at} {at} 0 {ram}{int(bool(acted) and at >= 720)} s p\n' for at in range(60, frames + 1, 60)), encoding='ascii')

        def route(executable, project, bios, folder, frames, script, skipped, **options):
            self.assertEqual(executable.read_bytes(), b'checked')
            self.sheets.append((folder.parent.name, folder.name, options['sheet']) if 'sheet' in options else ())
            trace(folder, frames, psxr_conversion.route_segments(script, frames, skipped)[1])
            return {'bios_run': 'OpenBIOS', 'frames': frames, 'interpreted_dispatches_by_place': {}, 'breaks_given_to_its_own_handler': 0, 'interpreted_entries': [], 'native_entries': 1, 'interpreted_opcodes': 0, 'interpreter_percent': 0.0}

        def in_the_window(executable, folder, frames, script, skipped, files=None):
            self.played.append((folder.name, executable.read_bytes()))
            trace(folder, frames, psxr_conversion.route_segments(script, frames, skipped)[1], window or 'same')
            return {'frames': frames, 'picture_changes': pictures, 'last_picture_change': frames, 'pictures_not_black': frames, 'frames_with_sound': 9, 'last_sound': 99, 'disc': started_on or int((files or {}).get('RR_PSXR_DISC', 1)), 'native_entries': 5, 'interpreted_opcodes': 1}

        def change(executable, folder, option, answer, frames, timeout, *more, **environment):
            self.changed.append((executable.read_bytes(), option, more))
            return SimpleNamespace(returncode=0), '' if changed == 0 else json.dumps({'disc': changed or int(more[0]), 'presses': 1, 'key_checked': True})
        item = SimpleNamespace(path=Path('disc.cue'), title='Game', sha256='ab' * 32, serial='SLUS-00001', region='ntsc-u', discs=[SimpleNamespace(exe_sha256='a')] * discs)
        def packed(disc, program, game):
            game.write_bytes(program.read_bytes() + b' with its disc')
            return game
        with tempfile.TemporaryDirectory() as folder, patch.object(paths, 'ROOT', Path(folder)), patch.object(psx_pack, 'write_embedded', packed), \
                patch.multiple(psx, read_input=lambda path: item, video_mode=lambda path: 'ntsc', bios_for=lambda *a: None), \
                patch.multiple(core, run=run, toolchain=lambda: ('cmake', 'Ninja')), \
                patch.multiple(platforms, sdl_install=lambda *a: Path('sdl'), build_executable=lambda build, name: build / f'{name}.exe'), \
                patch.object(library, 'entry_lock', lambda *a, **k: MagicMock()), \
                patch.multiple(psxr_engine, tools=lambda emit: (Path(folder), Path(folder)), bios_code=lambda *a: Path('bios'), notices=lambda engine: '',
                               cache=lambda: Path('cache'), cmake_values=lambda cache: [], check_link_inputs=lambda *a: None, revision=lambda: 'pin'), \
                patch.multiple(psxr_conversion, write_discs=lambda *a: [f'disc{n}.cue' for n in range(1, discs + 1)], hidden_game=change, boot_program=lambda path: ('SLUS_000.01', program([0])), \
                               translated=lambda *a: {}, overlay_code=lambda *a: (None, {}), introduction=lambda *a: {}, run_route=route, run_window=in_the_window,
                               state_check=lambda game, folder, keys, at: {'player_start': {**psxr_conversion.ran(3360, 7, 3), 'and_further': psxr_conversion.ran(4460, 1, 1)}, 'same': True, 'saved_at_frame': at, 'route': keys.parent.name}, input_check=lambda game, folder, guns: {'with_a_key': 31, 'skipped': 0, 'pressed_in': game.read_bytes().decode()}):
            self.said = []
            with patch.object(psxr_engine, 'unavailable', return_value=''):
                return psxr_conversion.trial(Path('disc.cue'), scan_level=level, emit=self.said.append)

    def test_the_plain_build_is_what_plays_in_the_window_and_is_compared(self):
        report = self.tried()
        self.assertEqual(report['input_check']['pressed_in'], 'played with its disc')
        self.assertEqual(self.played, [(route, b'played with its disc') for route in ('attract', 'play')])       # every route, in the finished file
        rows = {row['name']: row for row in report['final_checks']}
        self.assertEqual(rows['play']['finished_game']['same_console']['the_presses_act_by_frame'], 720)
        self.assertEqual(rows['play']['liveness'], {'frames': rows['play']['finished_game']['frames'], 'picture_changes': 7, 'last_picture_change_frame': rows['play']['finished_game']['frames'],
                                                    'nonblack_frames': rows['play']['finished_game']['frames'], 'audible_frames': 9, 'last_audible_frame': 99})
        self.assertTrue(all(row['reference_match'] for row in rows.values()))
        self.assertRaisesRegex(ConversionError, 'the picture never changed', self.tried, pictures=0)
        self.assertRaisesRegex(ConversionError, r'not the checked one by frame 60 \(RAM\)', self.tried, window='other')

    def test_the_report_and_the_log_say_what_the_file_holds_and_what_a_player_s_start_interprets(self):
        report = self.tried()
        self.assertEqual(report['holds'], psxr_conversion.HOLDS_FREE)          # this trial has no BIOS of the player's
        self.assertNotIn('own disc and BIOS', psxr_conversion.HOLDS_FREE)
        self.assertEqual((report['player_start']['interpreted_opcodes'], 'player_start' in report['quick_states']), (3, False))
        self.assertTrue(any('3360 frames with the introduction: 7 native instructions, 3 interpreted (30.0 %), counted' in line for line in self.said))
        self.assertTrue(any('4460 frames, a quick state loaded in them: 1 native instructions, 1 interpreted (50.0 %), counted' in line for line in self.said))
        self.assertIn(psxr_conversion.HOLDS_FREE, self.said[-1])
        page, notice = ((psxr_engine.ROOT / name).read_text(encoding='utf-8') for name in ('docs/PLAYSTATION.md', 'licenses/psxrecomp-game.md'))
        for text in (psxr_conversion.HOLDS, page.split('Its game opens in')[1].split('Known differences')[0], notice):
            for word in ('BIOS', 'bios.bin', 'disc', 'shared'):
                self.assertIn(word, text)
        self.assertTrue(all('OpenBIOS' in text for text in (psxr_conversion.HOLDS_FREE, page, notice)))

    def test_the_other_discs_are_changed_to_started_and_compared(self):
        report = self.tried('quick', discs=2)
        self.assertEqual(self.sheets[:4], [('observation', 'play', ''), ('observation', 'disc-2', 'disc2.cue'), ('routes', 'play', ''), ('routes', 'disc-2', 'disc2.cue')])
        self.assertEqual(self.changed, [(b'played with its disc', '--disc-check', ('2',))])
        row, = report['disc_changes']
        self.assertEqual((row['disc'], row['route'], row['started_on_it'], row['interpreted_opcodes']), (2, 'disc-2', True, 1))
        self.assertEqual(self.tried('quick')['disc_changes'], [])
        self.assertEqual(report['quick_states'], self.tried('quick')['quick_states'])      # saved at the first disc's moment, not in another's route
        self.assertEqual(report['final_checks'][1]['against_the_interpreter']['first_difference'], dict.fromkeys(('instructions', 'RAM', 'sound', 'pictures')))

    def test_where_translated_code_parts_from_the_interpreter_is_counted(self):
        interpreted = {60: ('10', '5', 'r', 's', 'p'), 120: ('20', '9', 'r2', 's2', 'p2'), 180: ('30', '9', 'r3', 's3', 'p3')}
        translated = {60: ('15', '0', 'r', 's', 'p'), 120: ('29', '0', 'other', 's2', 'p2'), 180: ('38', '0', 'r3', 's3', 'p3'), 240: ('0', '0', '', '', '')}
        self.assertEqual(psxr_conversion.parted(interpreted, translated),
                         {'compared_up_to_frame': 180, 'first_difference': {'instructions': 180, 'RAM': 120, 'sound': None, 'pictures': None}})
        self.assertEqual(psxr_conversion.parted({}, translated)['compared_up_to_frame'], 0)
        self.assertRaisesRegex(ConversionError, 'disc 2 is not in the drive after a disc change \\(1', self.tried, 'quick', discs=2, changed=1)
        self.assertRaisesRegex(ConversionError, 'the game stopped', self.tried, 'quick', discs=2, changed=0)
        self.assertRaisesRegex(ConversionError, 'started on disc 1 after a change to disc 2', self.tried, 'quick', discs=2, started_on=1)

    def test_a_build_that_keeps_the_diagnostics_stops_the_conversion(self):
        self.assertRaisesRegex(ConversionError, 'diagnostics', self.tried, obeys=False)
        self.assertEqual(self.played, [])

    def test_the_quick_level_says_that_no_press_was_shown_to_act(self):
        compared = self.tried('quick')['final_checks'][0]['finished_game']['same_console']
        self.assertIsNone(compared['the_presses_act_by_frame'])
        self.assertIn('quick scan level', compared['the_presses'])


class Origin(unittest.TestCase):
    """Where the engine's code comes from, and what of it our games and our repository hold (29 December 2026, psxr_parts.py)."""
    OURS = ('native/psxr_machine', 'native/psx_controls.h', 'retrorecomp', 'tools', 'tests')

    def files(self):
        listed = (psxr_engine.ROOT / 'tools' / 'public-files.txt').read_text(encoding='utf-8').splitlines()
        return [psxr_engine.ROOT / name for name in listed if 'psxr' in name and name.startswith(self.OURS) and (psxr_engine.ROOT / name).is_file()]

    def test_the_engine_is_fetched_from_its_authors_at_the_pin(self):
        self.assertEqual(psxr_engine.PSXRECOMP_URL, 'https://github.com/RetroPortingToolKit/psxrecomp.git')
        with tempfile.TemporaryDirectory() as folder, patch.object(psxr_engine, 'ROOT', Path(folder)), patch.dict(os.environ, {psxr_engine.CHECKOUT: ''}), \
                patch('retrorecomp.core.follow_pin') as follow, patch('retrorecomp.core.run'), patch.object(psxr_engine, 'download') as download, patch('retrorecomp.core.serialized_setup', side_effect=lambda work: work):
            self.assertEqual(psxr_engine.fetch(), Path(folder) / '.deps' / 'psxrecomp')
        self.assertEqual(follow.call_args.args[1:3], (psxr_engine.PSXRECOMP_URL, psxr_engine.PSXRECOMP_REV))
        download.assert_called_once()
        sources = json.loads((psxr_engine.ROOT / 'assets/anvil-sources.json').read_text(encoding='utf-8'))['sources']        # what serves a player without git
        self.assertEqual([name for name in sources if 'psxrecomp' in name], [f'RetroPortingToolKit/psxrecomp@{psxr_engine.PSXRECOMP_REV}'])

    def test_the_engine_comes_whole_or_not_at_all(self):
        """Without its history, and beside its place until all of it is there: a line cut in the middle leaves nothing that the next start would take for the engine."""
        from retrorecomp import core
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            folder, said = Path(folder).resolve(), []
            origin, path, log = folder / 'origin', folder / 'psxrecomp', folder / 'log'
            git = lambda *words: core.run(['git', '-C', origin, '-c', 'user.name=t', '-c', 'user.email=t@t.invalid', *words], log=log)
            core.run(['git', 'init', '-q', origin], log=log)
            git('config', 'uploadpack.allowAnySHA1InWant', 'true')
            for words in ('one', 'two'):
                (origin / 'engine.c').write_text(words, encoding='utf-8')
                git('add', '.')
                git('commit', '-q', '--no-gpg-sign', '-m', words)
            pin = git('rev-parse', 'HEAD').strip()
            with patch.object(psxr_engine, 'PSXRECOMP_URL', origin.as_uri()), patch.object(psxr_engine, 'SUBMODULE_UPDATE', ('status',)):
                with patch.object(psxr_engine, 'PSXRECOMP_REV', '0' * 40), self.assertRaises(ConversionError):
                    psxr_engine.download(path, log, said.append)
                self.assertFalse(path.exists())
                with patch.object(psxr_engine, 'PSXRECOMP_REV', pin):
                    psxr_engine.download(path, log, said.append)
            self.assertEqual((path / 'engine.c').read_text(encoding='utf-8'), 'two')
            self.assertEqual(core.run(['git', '-C', path, 'rev-list', '--count', 'HEAD']).strip(), '1')
            self.assertEqual([item.name for item in folder.iterdir() if item.name.startswith('psxrecomp')], ['psxrecomp'])
            self.assertEqual(said[-1], f'PlayStation (PSXRecomp): downloading its engine, once: about {psxr_engine.DOWNLOAD_MB} MB.')

    def test_no_file_of_the_engine_is_in_the_list_of_what_we_publish(self):
        """The public list is what the repository shows and what the packaged converter is made from."""
        names = {file.name for file in self.files()}
        self.assertTrue({'psxr_parts.py', 'psxr_edges.h', 'psxr_rows.h'} <= names, names)
        theirs = {Path(name).name for name, *_ in psxr_engine.FIXES} | {'psx_icache.c', 'psx_cycles.c', 'mdec.c', 'dma.c', 'memory.c', 'gpu_uv.h', 'spu_gauss.h', 'compile_overlays.py'}
        self.assertFalse(names & theirs)

    def test_each_part_taken_out_says_its_place_and_nothing_of_its_text(self):
        from retrorecomp import psxr_parts
        for name, digest, passages in psxr_parts.TAKEN_OUT:
            row = next(added for file, sha, added in psxr_engine.FIXES if (file, sha) == (name, digest))
            for passage in passages:
                if len(passage) == 2:
                    continue
                first, last, ours = passage
                self.assertLessEqual(first, last)
                self.assertIn((last, '#endif\n' + ours), row)
                self.assertFalse([line for line, _ in row if first <= line < last], (name, first))        # no correction of ours inside a part that is gone
        for engine_file, ours in psxr_parts.CLEAN.items():
            text = (psxr_engine.ROOT / ours).read_text(encoding='utf-8')
            self.assertIn('PSX-SPX', text, ours)
            self.assertNotRegex(text.casefold(), 'duckstation|beetle|mednafen|pcsx', ours)
            self.assertEqual(psxr_engine.OURS[engine_file], ours)

    @unittest.skipUnless(os.environ.get(psxr_engine.CHECKOUT), 'needs a checkout of PSXRecomp at the pin')
    def test_nothing_of_those_parts_is_in_our_files(self):
        """Line by line, spaces aside: the parts taken out, and every file that its authors say follows an emulator's source."""
        from retrorecomp import psxr_parts
        engine = Path(os.environ[psxr_engine.CHECKOUT])

        def code(lines):
            told = (re.sub(r'\s+', ' ', line).strip() for line in lines)
            return {line for line in told if len(line) > 24 and re.search('[=(]', line) and not line.startswith(('#include', '//', '/*', '* '))}
        gone = set()
        for name, _, passages in psxr_parts.TAKEN_OUT:
            text = (engine / name).read_text(encoding='utf-8').splitlines()
            for passage in passages:
                if len(passage) == 3:
                    gone |= code(text[passage[0] - 1:passage[1]])
        self.assertGreater(len(gone), 200)
        for name in ('spu.c', 'mdec.c', 'psx_icache.c', 'psx_cycles.c', 'dma.c', 'gpu_uv.h'):       # and what follows Beetle PSX: the clock is psx_cyc.h's, read where it is
            gone |= code((engine / 'runtime/src' / name).read_text(encoding='utf-8').splitlines())
        gone |= code((engine / 'runtime/include/psx_cyc.h').read_text(encoding='utf-8').splitlines())
        for file in self.files():
            text = file.read_text(encoding='utf-8')
            written = [*text.splitlines(), *(piece.replace('\\n', '') for piece in re.findall(r"'((?:[^'\\\n]|\\.)*)'", text))]
            shared = {line for line in code(written) & gone if not re.fullmatch(r'for \(\w+ (\w+) = 0; \1 < \w+; (\+\+\1|\1\+\+)\) \{?', line)}
            self.assertFalse(shared - {'extern uint64_t psx_cycle_count;'}, file.name)

    def test_the_notices_name_the_parts_and_what_they_follow(self):
        for name in ('licenses/psxrecomp.md', psxr_engine.GAME_PAGE):
            text = (psxr_engine.ROOT / name).read_text(encoding='utf-8')
            for word in ('Beetle PSX', 'DuckStation', 'PROVENANCE.md', 'psxr_parts.py'):
                self.assertIn(word, text, name)

    def test_the_pieces_written_again_answer_right(self):
        spec = importlib.util.spec_from_file_location('psxr_clean_selftest', psxr_window.ASSETS / 'tools' / 'psxr_clean_selftest.py')
        check = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(check)
        if reason := check.ready():
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            found = check.played(Path(folder))
        self.assertEqual(len(found), 2 * len(list(check.HEADERS.glob('*.h'))))
        self.assertEqual({name: code for name, (code, _) in found.items() if code}, {})


class CardsBetweenCores(unittest.TestCase):
    """psxr_cards.carry: a player changes core and the newest card that holds a save goes on; no card is ever lost (title_saves: the other cases are
    in tests/test_one_version_safety.py)."""
    def cards(self):
        from tests.test_psx_cards import card_with, save
        return [card_with(save('GAME', 1, number)) for number in (1, 2)]

    def test_the_newest_card_goes_on_and_the_other_gets_a_dated_name(self):
        from retrorecomp import psx_cards, psxr_cards
        title, identity = 'A: "game" (USA)', 'ab' * 32
        name = psx_cards.card_file(Path(), title, identity).name
        mine, other = self.cards()
        for core, back in (('psxrecomp', 'beetle'), ('beetle', 'psxrecomp')):
            with tempfile.TemporaryDirectory() as folder:
                games = Path(folder)
                here, there = games / psxr_cards.PLACES[core] / name, games / psxr_cards.PLACES[back] / name
                self.assertEqual(psxr_cards.carry(games, title, identity, core), '')
                self.assertFalse(here.parent.exists())
                there.parent.mkdir(parents=True)
                there.write_bytes(other)
                os.utime(there, (1000, 1000))
                self.assertIn('a copy of', psxr_cards.carry(games, title, identity, core))
                self.assertEqual((here.read_bytes(), there.read_bytes(), [file.name for file in here.parent.iterdir()]), (other, other, [name]))
                here.write_bytes(mine)
                os.utime(here, (2000, 2000))
                self.assertIn('its newest save; the other stays in', psxr_cards.carry(games, title, identity, core))
                self.assertEqual((here.read_bytes(), there.read_bytes()), (mine, other))
                os.utime(there, (3000, 3000))
                self.assertIn('the one that was there is now', psxr_cards.carry(games, title, identity, core))
                aside, = [file for file in here.parent.iterdir() if file != here]
                self.assertEqual((here.read_bytes(), there.read_bytes(), aside.read_bytes()), (other, other, mine))
                here.unlink()
                there.write_bytes(other[:-1])
                self.assertEqual(psxr_cards.carry(games, title, identity, core), '', 'not a whole card')
                self.assertFalse(here.exists())

    def test_a_copy_that_does_not_end_is_no_card_and_one_that_appeared_is_kept(self):
        """As Windows does it (a rename refuses a file that is there), as Linux does (a link does), and on a disk without links."""
        from retrorecomp import psx_cards, psxr_cards, title_saves

        def windows(source, target):
            if Path(target).exists():
                raise FileExistsError(target)
            os.replace(source, target)

        def without_links(source, target):
            raise PermissionError(source)
        name = psx_cards.card_file(Path(), 'Game', 'ab' * 32).name
        other, newer = self.cards()
        for ways in ({'name': 'nt', 'rename': windows}, {'name': 'posix', 'link': os.link, 'rename': os.replace}, {'name': 'posix', 'link': without_links, 'rename': os.replace}):
            system = SimpleNamespace(path=os.path, **ways)
            for happens in ('nothing', 'a card appears', 'the disk is full'):
                with self.subTest(ways=ways, happens=happens), tempfile.TemporaryDirectory() as folder, patch.object(psxr_cards, 'os', system):
                    games = Path(folder)
                    there, here = games / psxr_cards.PLACES['beetle'] / name, games / psxr_cards.PLACES['psxrecomp'] / name
                    there.parent.mkdir(parents=True)
                    there.write_bytes(other)

                    def meanwhile(source, target):
                        if happens == 'a card appears':
                            here.write_bytes(newer)
                        elif happens == 'the disk is full':
                            raise OSError(28, 'No space left on device')
                    with patch.object(title_saves.shutil, 'copystat', side_effect=meanwhile):
                        if happens == 'nothing':
                            self.assertIn('a copy of', psxr_cards.carry(games, 'Game', 'ab' * 32, 'psxrecomp'))
                        else:                           # said by the batch, which looks again at the next conversion
                            self.assertRaises(OSError, psxr_cards.carry, games, 'Game', 'ab' * 32, 'psxrecomp')
                    self.assertEqual({file.name: file.read_bytes() for file in here.parent.iterdir()},
                                     {'nothing': {name: other}, 'a card appears': {name: newer}, 'the disk is full': {}}[happens])
                    self.assertEqual(there.read_bytes(), other)

    def test_the_folders_are_the_ones_the_games_use(self):
        from retrorecomp import psxr_cards
        for core, source, said in (('beetle', 'psx_machine/psx_main.c', '"saves"'), ('psxrecomp', 'psxr_machine/psxr_main.c', '"psxrecomp\\\\saves"')):
            self.assertIn(said, (psxr_window.ASSETS / 'native' / source).read_text(encoding='utf-8'))
            self.assertEqual(psxr_cards.PLACES[core].as_posix(), 'datas/' + said.strip('"').replace('\\\\', '/'))
        self.assertEqual(set(psxr_cards.PLACES), {core.id for core in machine_cores.CORES['psx']})


class PublishedReport(unittest.TestCase):
    """psxr_report.common: the report every tool reads, and no claim that was not shown."""
    def report(self):
        from retrorecomp import psxr_report
        played = {'frames': 2760, 'picture_changes': 900, 'last_picture_change': 2700, 'pictures_not_black': 2500, 'frames_with_sound': 2000, 'last_sound': 2750}
        row = {'frames': 2760, 'native_entries': 900, 'interpreted_opcodes': 100, 'interpreter_percent': 10.0, 'interpreted_dispatches_by_place': {}, 'breaks_given_to_its_own_handler': 3, 'against_the_interpreter': {}, 'finished_game': played}
        rows = psxr_report.final_checks([{**row, 'name': name} for name in ('attract', 'play')], dict.fromkeys(('attract', 'play'), ('900', '100', 'ram', 'sound', 'picture')), {'attract': '', 'play': 'x'})
        disc = SimpleNamespace(metadata=lambda: {'container': 'cue'}, container='cue')
        item = SimpleNamespace(metadata=lambda: {'sha256': 'ab' * 32}, discs=[disc], path=Path('disc.cue'))
        found = dict.fromkeys(('title', 'serial', 'known_hardware_differences', 'holds', 'introduction', 'player_start', 'input_check', 'counter_unit', 'video_mode'), 'x') | {
            'overlays': {'images_left_to_the_interpreter': 2},
            'measures': {}, 'simulation_identity': {'schema': 3, 'identity': 'cd' * 32}, 'engine_revision': 'pin', 'engine_with_our_corrections': 'pin-ours', 'final_checks': rows, 'disc_changes': [],
            'quick_states': {'same': True, 'another_process': True}, 'phases_seconds': {}, 'wall_seconds': 1.0, 'build_directory': 'here'}
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.psx_conversion.container_notes', return_value=[]), patch('retrorecomp.toolchain.describe', return_value={}):
            final = Path(folder) / 'Game.exe'
            final.write_bytes(b'MZ')
            return psxr_report.common(found, item=item, bios=None, level='standard', dressed={'artwork': {}, 'windows_metadata': {}}, final=final)

    def test_the_release_check_reads_it(self):
        from tools.release_check import check_report
        checked = check_report(self.report(), 'psx', 'standard', 100, require_packed=True, require_states=True)
        self.assertEqual(checked['problems'], [])
        self.assertEqual({name: gate['status'] for name, gate in checked['gates'].items()},
                         {'conversion': 'pass', 'native_reference': 'pass', 'fallback': 'pass', 'device': 'absent', 'packed': 'pass', 'states': 'pass'})
        self.assertTrue(check_report(self.report(), 'psx', 'standard', 99)['problems'])         # the interpreter's share is seen

    def test_it_claims_nothing_that_was_not_shown(self):
        from retrorecomp.report_schema import read_report
        report = self.report()
        said = read_report(report)['validation']
        self.assertEqual((said['cpu_fidelity']['validated_flag'], said['cpu_fidelity']['independent_cpu_oracle'], said['hardware_fidelity']['validated'], said['gameplay']['validated'], said['latency']['measured']),
                         (False,) * 5)
        self.assertIn('not that the processor is right', said['cpu_fidelity']['reference'])
        self.assertEqual((report['core'], report['simulation_identity']['identity'], report['core_details']['overlays']), ('psxrecomp', 'cd' * 32, {'images_left_to_the_interpreter': 2}))
        self.assertIn('2 image(s) of that code could not be translated and are interpreted', report['native_coverage'])

    def test_the_batch_keeps_the_identity_this_core_wrote(self):
        """The machine's own files and options say nothing of a game of this core: two different games would be one in a room (29 December 2026)."""
        from retrorecomp import batch, simulation_identity
        beetle, core = machine_cores.CORES['psx']
        for chosen, kept in ((core, True), (beetle, False)):
            with tempfile.TemporaryDirectory() as folder, patch.object(simulation_identity, 'for_conversion', return_value={'identity': 'the machine\'s'}):
                run = object.__new__(batch._Conversion)
                run.report_path = Path(folder) / 'conversion-report.json'
                run.report_path.write_text(json.dumps(self.report()), encoding='utf-8')
                run.core, run.other_core, run.core_instead = chosen, chosen is core, ''
                run.inherited = run.shared_used = run.known_used = None
                run.system, run.item, run.settings, run.publish_emit = SimpleNamespace(id='psx'), SimpleNamespace(sha256='ab' * 32), {}, print
                run.complete_report()
                self.assertEqual(run.report['simulation_identity']['identity'], 'cd' * 32 if kept else 'the machine\'s')

    def test_a_still_game_is_named(self):
        from retrorecomp import route_verdict
        report = self.report()
        self.assertIsNone(route_verdict.verdict(report))
        for row in report['final_checks']:
            row['liveness'] |= {'last_picture_change_frame': 9}
        self.assertEqual(route_verdict.verdict(report)['kind'], 'still')


class Notices(unittest.TestCase):
    """What a game of this core tells a player about its licences, in the executable itself."""

    def engine(self, folder) -> Path:
        for title, name in psxr_engine.LICENCES:
            path = Path(folder) / name
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(f'terms of {title}\n', encoding='utf-8')
        return Path(folder)

    def test_it_opens_with_the_noncommercial_terms_and_the_permission(self):
        with tempfile.TemporaryDirectory() as folder:
            text = psxr_engine.notices(self.engine(folder))
        opening = text.partition('## ')[0]
        for word in ('PolyForm Noncommercial License 1.0.0', 'additional permissions', 'Matthew', 'Nobody may sell', 'corrections of its own'):
            self.assertIn(word, ' '.join(opening.split()))
        self.assertLess(text.index('terms of PSXRecomp: PolyForm'), text.index('terms of PSXRecomp: additional permissions'))
        for title, _ in psxr_engine.LICENCES:
            self.assertIn(f'terms of {title}', text)
        for name in ('Retro-Recomp', 'zlib', 'SDL2', 'llvm-mingw'):
            self.assertIn(f'\n## {name}\n', text)

    def test_it_never_carries_the_other_core_s_notice(self):
        with tempfile.TemporaryDirectory() as folder:
            # named as the source of some of the engine's passages (psxrecomp-game.md), never as a part of the game
            self.assertNotIn('beetle-psx-libretro', psxr_engine.notices(self.engine(folder)))

    def test_a_missing_licence_text_stops_the_build(self):
        with tempfile.TemporaryDirectory() as folder:
            (self.engine(folder) / 'PERMISSIONS.md').unlink()
            self.assertRaisesRegex(ConversionError, 'PERMISSIONS', psxr_engine.notices, Path(folder))


class Corrections(unittest.TestCase):
    """Our corrections to the engine (`FIXES`)."""
    FILE, TEXT = 'runtime/src/authored.c', 'int one;\nint two;\nint three;\n'

    def fixes(self):
        digest = hashlib.sha256(self.TEXT.encode()).hexdigest()
        return patch.object(psxr_engine, 'FIXES', ((self.FILE, digest, ((1, 'int ours;\n'), (3, 'int last;\n'))),))

    def test_our_lines_go_after_the_lines_named_or_the_build_stops(self):
        with self.fixes():
            self.assertEqual(psxr_engine.corrected(self.FILE, self.TEXT), 'int one;\nint ours;\nint two;\nint three;\nint last;\n')
            self.assertRaisesRegex(ConversionError, 'authored.c is not the file of the pin', psxr_engine.corrected, self.FILE,
                                   self.TEXT.replace('two', 'deux'))
            self.assertEqual(psxr_engine.corrected('another.c', 'as it is'), 'as it is')

    @unittest.skipUnless(os.environ.get(psxr_engine.CHECKOUT), 'needs a checkout of PSXRecomp at the pin')
    def test_the_pin_is_corrected_as_it_was_tested(self):
        """The engine of 29 December 2026 with our corrections, and without what follows DuckStation: the files the drive's check and the panel are made from."""
        tried = {'recompiler/src/code_generator.cpp': '46278f37627a1c663a2fbf70675f45d5fe35b36071733e8e763fbc716cfa3eca',
                 'runtime/include/display_scanout.h': '8ca047e1e943225a8d039767bb2e1bb90fddd01ffad080d2f435f7d28581a904',
                 'runtime/include/psx_cyc.h': 'ee2e1e15acb2983a76559a27ee10062e250336d8ba4d850e6f451526f752a678',
                 'runtime/src/cdrom.c': 'fb65284f7ab480a276324ca91e65cce89f171122e1c2f7a9d996750f7ec8d516',
                 'runtime/src/debug_server.c': '068367637117d085fd155d7cd1cd0b0350d699ce29a928a15477d2837c4eca6d',
                 'runtime/src/dirty_ram_interp.c': '7e2dc3b9f39fa7a14fd2402d7c39ab238b5875341a5bb1d119b40db994912557',
                 'runtime/src/execution_counts.c': '6573983c82710b2fd158b5c866e52cef23c054d3c058741d4c84fe0511861e4c',
                 'runtime/src/gpu.c': 'e187eb67c84004c6a3bf59e7e4bc624d7bbc036bdbdb33acb647b8cafa74e4fc',
                 'runtime/src/gpu_gl_renderer.c': 'b51a34bf53ceb1f6ec3c118ff1907708d305071647b69376004d59a72b99f370',
                 'runtime/src/gpu_sw_edges.h': '310a255e7734095a7963edf3397d721f2829c566b88d8d0bf025af171a0f77ec',
                 'runtime/src/gpu_sw_renderer.c': 'ca3ba8cf590b0917b36f7050c2445be72d018b3eed11697d62ce28c141fd267f',
                 'runtime/src/gte.cpp': '85c3ba08bf4bf4c030555eab570d9674b973e9ef8813d386c63abf9bbb7387f6',
                 'runtime/src/memcard.c': '6e2274051e91c71fb77a6d9902ab83c654206b230448a3f566be203b00409d63',
                 'runtime/src/pgxp.cpp': '91ac8015e4766c376d2604c38c757420bf1ef7b7b0fa7ae3aeccceb11e8045f5',
                 'runtime/src/sio.c': '646b660acf896fb884a3f59f132dbf74e78c58e36dfe53a31ff8538930dc19cb',
                 'runtime/src/spu.c': 'c521e1433336b3356bd6d5e9e4fcd1c62669db23fbe72f4428a51d5bd7140548',
                 'runtime/src/traps.c': 'b30b5ad63642fb84f2ff459e2d3134609ac5889a0890f1fbbd3762b2af72f3e8'}
        self.assertEqual({name for name, _, _ in psxr_engine.FIXES}, set(tried))
        for name, digest in tried.items():
            text = (psxr_engine.checkout() / name).read_bytes().decode('utf-8').replace('\r\n', '\n')
            self.assertEqual(hashlib.sha256(psxr_engine.corrected(name, text).encode('utf-8')).hexdigest(), digest)

    def test_the_drive_reads_what_the_game_asks(self):
        """The engine's own drive with our rules, by its registers: tools/psxr_drive_selftest.py. A Setloc sent during a seek was lost before 29 December 2026."""
        spec = importlib.util.spec_from_file_location('psxr_drive_selftest', psxr_window.ASSETS / 'tools' / 'psxr_drive_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            found = selftest.check(selftest.build(Path(folder).resolve()))
        self.assertTrue(found['passed'], found['said']['drive'])
        self.assertEqual(found['not_seen'], [], {name: found['said'][name][:600] for name in found['not_seen']})

    def test_what_the_translator_writes_compiles_and_gives_a_load_after_the_next_instruction(self):
        """Random programs, translated and interpreted: tools/psxr_translator_selftest.py, shorter. Its first two did not compile for an hour on 29 December 2026."""
        spec = importlib.util.spec_from_file_location('psxr_translator_selftest', psxr_window.ASSETS / 'tools' / 'psxr_translator_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            found = selftest.check(Path(folder).resolve(), 7, 60)
        self.assertEqual((found['runs'], found['unexplained']), (720, []))
        self.assertTrue(found['named'], 'the programs are not hard enough')

    def test_a_break_is_given_to_the_games_own_handler_and_nothing_else_is_taken_for_an_answer(self):
        """tools/psxr_break_selftest.py: a handler that comes back just after the BREAK is the one case translated code goes on from."""
        spec = importlib.util.spec_from_file_location('psxr_break_selftest', psxr_window.ASSETS / 'tools' / 'psxr_break_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        import psxr_translator_selftest
        if reason := psxr_translator_selftest.ready():
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            found = selftest.check(Path(folder).resolve())
        self.assertEqual({name: fault for name, fault in found.items() if fault}, {})
        self.assertGreater(len(found), 12)

    @unittest.skipUnless(os.name == 'nt', 'Windows reads a .bat in the code page of its console')
    def test_the_engine_is_built_in_a_folder_with_accents(self):
        """CMake puts a step longer than a Windows command line in a .bat, in UTF-8 (the packaged converter, 29 December 2026, stopped there)."""
        from retrorecomp import core, toolchain
        try:
            cmake, generator = core.toolchain()
        except ConversionError as error:
            self.skipTest(str(error))
        if generator != 'Ninja' or toolchain.requested() == toolchain.MSVC:
            self.skipTest('not the portable tools')
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            source, build, log = Path(folder).resolve() / '\u00c9t\u00e9 (2026) & co' / 'source', Path(folder).resolve() / '\u00c9t\u00e9 (2026) & co' / 'build', Path(folder) / 'log'
            source.mkdir(parents=True)
            words = ' '.join(f'"${{CMAKE_CURRENT_BINARY_DIR}}/{n:04d}"' for n in range(200))
            (source / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(accents NONE)\nadd_custom_command(OUTPUT done.txt '
                                                   f'COMMAND ${{CMAKE_COMMAND}} -E echo {words}\n COMMAND ${{CMAKE_COMMAND}} -E touch done.txt VERBATIM)\n'
                                                   'add_custom_target(all_of_it DEPENDS done.txt)\n', encoding='utf-8')
            core.run([cmake, '-S', source, '-B', build, '-G', generator], log=log)
            self.assertTrue(list(build.rglob('*.bat')), 'the step is not long enough')
            psxr_engine.build_target(cmake, build, 'all_of_it', log=log)
            self.assertTrue((build / 'done.txt').is_file())

    def test_what_is_quicker_gives_what_the_engine_gives(self):
        """Random primitives and random instructions through both ways: tools/psxr_speed_selftest.py, shorter."""
        spec = importlib.util.spec_from_file_location('psxr_speed_selftest', psxr_window.ASSETS / 'tools' / 'psxr_speed_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            games = selftest.build(Path(folder).resolve())
            rows, said, places = selftest.check(games, 8), selftest.clocks(games, 400), selftest.precisions(games, 200, (1, 2))
        self.assertEqual([(row['digests'] >= 8, row['differ']) for row in rows], [(True, 0)] * 3)
        self.assertTrue(selftest.clocks_agree(said), said)
        self.assertEqual([(digests, differ, found != '0 places') for _, digests, differ, found in places], [(200, 0, True)] * 2)

    def test_every_file_of_translated_code_and_no_other_has_our_clock(self):
        texts = {checked: psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'BOOT', Path('C:/sdl'), Path('C:/b'), {}, Path('C:/p/overlays/all.c'), checked=checked)
                 for checked in (True, False)}
        for checked, text in texts.items():
            for folder in ('C:/p/generated', 'C:/b', 'C:/p/overlays'):
                self.assertIn(f'rr_folder STREQUAL "{folder}"', text)
            self.assertIn(psxr_engine.TRANSLATED, text)
            self.assertEqual('RR_CLOCK_CHECKED' in text, checked)       # the checks' builds prove it at each charge; a player's does not pay for that
        self.assertEqual(psxr_conversion.translated_files('-- Retro-Recomp: 188 files of translated code\n'), 188)
        self.assertEqual(psxr_conversion.translated_files('nothing said'), 0)

    @unittest.skipUnless(os.environ.get(psxr_engine.CHECKOUT), 'needs a checkout of PSXRecomp at the pin')
    def test_the_switch_translated_code_reads_is_pgxps_own(self):
        """psxr_translated.h asks `psx_pgxp_plain_enabled`; the engine must write it with its own switch, and its five functions must do nothing without that."""
        text = (psxr_engine.checkout() / 'runtime/src/pgxp.cpp').read_text(encoding='utf-8')
        self.assertEqual(re.findall(r'^.*\bg_pgxp_active\s*=[^=].*$', text, re.M)[1:], ['    g_pgxp_active = ((s_enabled || s_source_tracking) && s_suppress == 0) ? 1 : 0;'])
        self.assertEqual(len(re.findall(r'\bpsx_pgxp_plain_enabled\s*=[^=]', text)), 2)       # where it is made, and:
        self.assertIn('? 1 : 0;\n    psx_pgxp_plain_enabled = g_pgxp_active;\n', text.replace('\r\n', '\n'))
        for name in ('load', 'store', 'alu', 'muldiv', 'cop2'):
            self.assertRegex(text, rf'void psx_pgxp_{name}\(struct CPUState \*cpu,[^{{]*\{{\s*\(void\)cpu;\s*if \(!g_pgxp_active\) return;')

    def test_the_room_compares_the_games_of_this_core_and_names_the_other(self):
        """Two games of one disc: the same when all that runs is; another title is the same game, another translation is not; a game of Beetle PSX is told by its core."""
        from retrorecomp.netplay import lobby_check
        described = '[runtime]\nbios_hle = true\n\n[game]\nname = "{}"\nid = "SLUS-00402"\n'

        def game(folder, title='Tekken 3', code='int a;', bios='b' * 64, core='psxrecomp', record=None):
            project = Path(folder)
            (project / 'generated').mkdir(parents=True)
            (project / 'generated' / 'BOOT_full_00.c').write_text(code)
            (project / 'disc').mkdir()
            if record is not None:
                (project / 'disc' / 'disc1.sbi').write_bytes(record)
            (project / psxr_conversion.COMPUTES).write_text(psxr_conversion.what_it_runs(described.format(title)))
            told = psxr_conversion.match_identity(project, 'a' * 64, 'ntsc')
            if core != 'psxrecomp':         # the primary core names itself nowhere (simulation_identity.run_options)
                told = {**told, 'options': {name: value for name, value in told['options'].items() if name != 'psx_core'}}
            found = lobby_check.game_from_report({'system': {'id': 'psx'}, 'version': '1.20.0', 'core': core, 'title': title, 'rom': {'sha256': 'a' * 64},
                                                  'bios': {'sha256': bios}, 'simulation_identity': told})
            self.assertIsNotNone(found.game, found.reason)
            return found.game
        with tempfile.TemporaryDirectory() as folder:
            host = game(f'{folder}/1')
            self.assertEqual(lobby_check.compare(host, game(f'{folder}/2', title='Tekken Three')), 0)
            self.assertEqual(lobby_check.reason_names(lobby_check.compare(host, game(f'{folder}/3', code='int b;'))), ['learned paths'])
            self.assertEqual(lobby_check.reason_names(lobby_check.compare(host, game(f'{folder}/4', bios='c' * 64))), ['firmware'])
            protected = game(f'{folder}/6', record=b'SBI')          # the record of a protection beside the disc: its own words, not « learned paths »
            self.assertEqual(lobby_check.reason_names(lobby_check.compare(host, protected)), ['options'])
            self.assertEqual(lobby_check.compare(protected, game(f'{folder}/7', record=b'SBI')), 0)
            self.assertNotEqual(lobby_check.compare(protected, game(f'{folder}/8', record=b'SBJ')), 0)
            from retrorecomp.ui_bridge_multiplayer import MultiplayerServices
            (row,) = MultiplayerServices.mp_differs(None, lobby_check.option_differences(protected.run_options, host.run_options), 'psx')
            self.assertEqual((row['label'], row['label_is_key'], row['here']), ('Disc protection files (.sbi)', False, '0'))
            self.assertRegex(row['there'], r'^1 \([0-9a-f]{8}\)$')
            other = game(f'{folder}/5', core='beetle')
            for mine, theirs in ((other, protected), (protected, other)):       # Beetle PSX never says it: only « Core », no « 0 » for what is not known
                (row,) = MultiplayerServices.mp_differs(None, lobby_check.option_differences(theirs.run_options, mine.run_options), 'psx')
                self.assertEqual((row['name'], row['label_is_key']), ('psx_core', True))
            self.assertIn('options', lobby_check.reason_names(lobby_check.compare(host, other)))
            (option, here, there), = lobby_check.option_differences(host.run_options, other.run_options)
            self.assertEqual((option, *lobby_check.cores_named(option, here, there)), ('psx_core', 'Beetle PSX', 'PSXRecomp'))

    def test_a_match_writes_no_card_and_asks_no_option(self):
        """native/psxr_machine/psxr_match.inc: every hook of a match is given to the kit, none of an option, and the engine's card is held before it is opened."""
        folder = psxr_window.ASSETS / 'native/psxr_machine'
        match, main = ((folder / name).read_text(encoding='utf-8') for name in ('psxr_match.inc', 'psxr_main.c'))
        for hook in ('digest', 'side_effects', 'session_save', 'session_save_put', 'session_save_commit', 'session_no_restart'):
            self.assertIn(f'm->{hook} = ', match)
        self.assertNotIn('m->session_option', match)
        self.assertNotIn('m->snap_', match)
        cards = main[main.index('void rr_psxr_cards('):]
        self.assertLess(cards.index('rr_card_held = match_asked();'), cards.index('rr_save_read('))

    def test_a_reference_game_leaves_our_quicker_ways_out(self):
        def made():
            text = psxr_conversion.project_cmake(Path('e'), Path('p'), 'BOOT', Path('sdl'), Path('b'), {}, checked=False)
            calls = [re.search(rf'set\({name} (\w+) ', text)[1] for name in ('PSX_NATIVE_STATIC_CALLS', 'PSX_NATIVE_TAIL_CHAINS')]
            self.assertEqual('-flto=thin' in text, 'RR_REFERENCE' not in text)
            return ('RR_REFERENCE' in text, *calls), psxr_conversion.state_build()
        with patch.dict(os.environ):
            os.environ.pop(psxr_engine.REFERENCE, None)
            usual = made()
            os.environ[psxr_engine.REFERENCE] = '1'
            reference = made()
        self.assertEqual((usual[0], reference[0]), ((False, 'ON', 'ON'), (True, 'OFF', 'OFF')))
        self.assertNotEqual(usual[1], reference[1])       # a quick state of one is refused by the other

    def test_the_card_shows_what_the_console_drew(self):
        """A veil over a picture just sent, on a real card in a window that never shows: tools/psxr_card_selftest.py."""
        spec = importlib.util.spec_from_file_location('psxr_card_selftest', psxr_window.ASSETS / 'tools' / 'psxr_card_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            ways = selftest.build(Path(folder).resolve())
            code, said = selftest.drawn(ways['corrected'], 4)
            if code == 3:
                self.skipTest('no card with OpenGL 3.3 here')
            self.assertEqual({scene: what for scene, what in said.items() if what.endswith('apart') and not what.startswith('0 ')}, {})
            self.assertEqual((code, said['scale']), (0, '4'))
            self.assertEqual(selftest.drawn(ways['as_it_is'], 1)[0], 1)       # the check sees what it is for
            code, said = selftest.drawn(ways['corrected'], 2, 4)       # MSAA: the same points, but on slanted edges
            self.assertEqual({scene: what for scene, what in said.items() if what.endswith('apart') and not what.startswith('0 ')}, {})
            self.assertEqual(code, 0, said)
            code, said = selftest.drawn(ways['corrected'], 8, **selftest.SMALL)
            self.assertEqual((code, said['scale']), (0, '4'))       # 8x on a smaller card
        name, value = 'PSX_GL_HIRES_WINDOW', selftest.SMALL['PSX_GL_HIRES_WINDOW']
        self.assertIn(f'_putenv("{name}={value}");', (psxr_engine.ROOT / 'native' / psxr_window.MAIN).read_text(encoding='utf-8'))

    def test_the_checkout_is_never_written(self):
        with tempfile.TemporaryDirectory() as folder, self.fixes():
            engine, held = Path(folder) / 'engine', Path(folder) / 'cache'
            path = engine / self.FILE
            path.parent.mkdir(parents=True)
            path.write_text(self.TEXT, encoding='utf-8', newline='\r\n')            # as git writes it on Windows
            (engine / '.git').mkdir()
            before = {path: path.read_bytes() for path in engine.rglob('*') if path.is_file()}
            with patch.object(psxr_engine, 'cache', lambda: held):
                copy = psxr_engine.source(engine, lambda *_: None)
            self.assertEqual(before, {path: path.read_bytes() for path in engine.rglob('*') if path.is_file()})
            self.assertIn('int ours;', (copy / self.FILE).read_text(encoding='utf-8'))
            self.assertFalse((copy / '.git').exists())


class SharedArchive(unittest.TestCase):
    """zlib, from the engine's own list of archives (`psxr_engine.zlib`)."""

    def test_an_archive_that_is_not_the_pinned_one_is_removed_alone(self):
        with tempfile.TemporaryDirectory() as folder:
            engine, held = Path(folder) / 'engine', Path(folder) / 'cache'
            (engine / 'third_party').mkdir(parents=True)
            (engine / 'third_party' / 'deps.manifest').write_text(
                f'{psxr_engine.ZLIB} zlib.tar.gz {"0" * 64} https://example.invalid/zlib.tar.gz\n', encoding='utf-8')
            for name in ('zlib/include/zlib.h', 'another.tar.gz', 'source/rr-built.txt'):
                (held / name).parent.mkdir(parents=True, exist_ok=True)
                (held / name).write_bytes(b'kept')
            files = lambda: {path: path.read_bytes() for path in Path(folder).rglob('*') if path.is_file()}
            before = files()
            with patch.object(psxr_engine, 'cache', lambda: held), \
                    patch('urllib.request.urlopen', side_effect=lambda *_, **__: io.BytesIO(b'a cut transfer')) as fetched:
                for _ in range(2):          # fetched again at the next run, never kept
                    self.assertRaisesRegex(ConversionError, 'not the archive PSXRecomp pins', psxr_engine.zlib, engine, lambda *_: None)
                self.assertEqual((files(), fetched.call_count), (before, 2))
                # the checkout's own copy is the developer's: refused, and left there
                (engine / 'third_party' / 'zlib.tar.gz').write_bytes(b'another archive')
                before = files()
                self.assertRaisesRegex(ConversionError, 'not the archive PSXRecomp pins', psxr_engine.zlib, engine, lambda *_: None)
                self.assertEqual((files(), fetched.call_count), (before, 2))


class Bioses(unittest.TestCase):
    def test_the_preferred_bios_of_each_region_has_a_profile(self):
        from retrorecomp import psx_bios
        self.assertEqual(len(psxr_engine.BIOS_PROFILES), len(psx_bios.PREFERRED))

    def test_no_bios_is_the_free_one_and_an_unknown_one_is_refused_by_name(self):
        self.assertEqual(psxr_engine.bios_profile(None), 'OpenBIOS')
        known = SimpleNamespace(free=False, sha256=next(iter(psxr_engine.BIOS_PROFILES)), model='', version='')
        self.assertEqual(psxr_engine.bios_profile(known), 'SCPH5500')
        with self.assertRaises(ConversionError) as refused:
            psxr_engine.bios_profile(SimpleNamespace(free=False, sha256='0' * 64, model='DTL-H1001', version='2.0', path=Path('scph1001.bin')))
        self.assertIn('the BIOS scph1001.bin (DTL-H1001 v2.0)', str(refused.exception))        # the name on the player's file, and the image it is


class Routes(unittest.TestCase):
    def test_the_console_s_word_is_active_low(self):
        self.assertEqual(psxr_conversion.console_word(0), 0xFFFF)
        self.assertEqual(psxr_conversion.console_word(1 << 3), 0xFFF7)       # Start
        self.assertEqual(psxr_conversion.console_word(1 << 0), 0xBFFF)       # Cross
        self.assertEqual(psxr_conversion.console_word(1 << 7), 0xFFDF)       # right
        self.assertEqual(psxr_conversion.console_word(0xFFFF), 0)            # sixteen buttons, sixteen different bits

    def test_a_route_is_moved_by_the_introduction_this_core_skips(self):
        first, rows = psxr_conversion.route_segments('0 0000 0000\n1500 0008 0000\n1508 0000 0000\n1620 0001 0000\n', 1000, 840)
        self.assertEqual(first, 1)
        self.assertEqual(rows, [(659, 0xFFFF), (8, 0xFFF7), (112, 0xFFFF), (220, 0xBFFF)])
        self.assertEqual(first + sum(held for held, _ in rows), 1000)

    def test_a_route_without_input_gives_nothing_to_hold(self):
        self.assertEqual(psxr_conversion.route_segments('0 0000 0000\n', 1000, 840), (0, []))


class Introduction(unittest.TestCase):
    """The start through the player's BIOS: it reaches the game, or the conversion says so."""

    def read(self, line):
        row = {'bios_run': 'SCPH-5501', 'frames': 1200, 'pictures': [], 'native_entries': 5, 'interpreted_opcodes': 7}
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'run.log').write_text(f'first line\npsxrecomp: bios phase: {line} disp_interp=9 shell=9\n', encoding='utf-8')
            return psxr_conversion.introduction(Path(folder), row)

    def test_it_says_when_the_game_was_entered_and_counts_the_shell(self):
        started = self.read('end=game_entry frame=789')
        self.assertEqual((started['game_entered_at_frame'], started['interpreted_opcodes']), (789, 7))

    def test_a_start_that_stops_in_the_bios_is_refused(self):
        self.assertRaisesRegex(ConversionError, 'introduction of the BIOS SCPH-5501', self.read, 'end=exit_no_game_entry frame=386')


class Captures(unittest.TestCase):
    """The code seen in RAM: every variant kept, the same code seen twice joined, and the entries of the run's report given back."""

    def record(self, words, ran, load=0x80114000):
        named = [f'0x{load + index * 4:08X}' for index in ran]
        return {'load_addr': f'0x{load:08X}', 'size': len(words) * 4, 'bytes_b64': base64.b64encode(struct.pack(f'<{len(words)}I', *words)).decode('ascii'),
                'executed_pcs': named, 'dispatch_entry_pcs': named[:1], 'dispatch_entry_segments': {'kseg0': named[:1]}, 'seeds': named[:1]}

    def merged(self, *records, entries=()):
        with tempfile.TemporaryDirectory() as folder:
            store = Path(folder) / 'seen.json'
            history = Path(folder) / 'seen.json.d'
            history.mkdir()
            store.write_text('[]', encoding='ascii')            # the last run saw nothing: what the others saw still counts
            for index, record in enumerate(records):
                (history / f'{index}.json').write_text(json.dumps([record]), encoding='ascii')
            return psxr_conversion.merged_captures(store, entries)

    def test_the_same_code_beside_other_data_is_one_variant(self):
        rows = self.merged(self.record([1, 2, 3, 70, 0], [0, 1]), self.record([1, 2, 3, 80, 0], [1, 2]))
        self.assertEqual([row['executed_pcs'] for row in rows], [['0x80114000', '0x80114004', '0x80114008']])
        self.assertEqual(rows[0]['dispatch_entry_segments'], {'kseg0': ['0x80114000', '0x80114004']})

    def test_other_code_at_the_same_place_stays_apart(self):
        self.assertEqual(len(self.merged(self.record([1, 2, 3, 0], [0, 1]), self.record([1, 9, 3, 0], [0, 1]))), 2)

    def test_an_entry_of_the_report_joins_the_page_it_is_in(self):
        row, = self.merged(self.record([5, 6, 7, 0, 0], [1]), entries=(0x00114000, 0x0011400C, 0x00200000))
        self.assertEqual(row['dispatch_entry_pcs'], ['0x80114000', '0x80114004'])        # not the empty word, not the other page
        self.assertEqual(row['executed_pcs'], ['0x80114000', '0x80114004'])

    def test_the_last_word_of_a_page_can_be_an_entry(self):
        row, = self.merged(self.record([5, 6, 7], [1]), entries=(0x00114008, 0x0011400C))
        self.assertEqual(row['executed_pcs'], ['0x80114004', '0x80114008'])


class OwnBreak(unittest.TestCase):
    def test_only_a_break_that_is_no_check_of_a_division_is_kept(self):
        """The translator's own line at the pin, written after a function's other lines and in the slot of a branch."""
        def line(code, pc):
            return f'    /* break({code}) \u2014 trap, no-op in recompiler */  /* 0x{pc:08X}: 0x{code << 6 | 13:08X} */\n'
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / 'game_full_00.c', Path(folder) / 'game_full_01.c'
            checks = ''.join(line(code, 0x80010000 + code) for code in (6, 7, 6 << 10, 7 << 10))
            first.write_text(checks, encoding='utf-8', newline='\n')
            second.write_text(checks + line(0xFB42, 0x80010040) + line(1, 0x80010080), encoding='utf-8', newline='\n')
            before = first.stat().st_mtime_ns
            self.assertEqual(psxr_conversion.keep_own_breaks([first, second]), 2)
            self.assertEqual((first.read_text(encoding='utf-8'), first.stat().st_mtime_ns), (checks, before))
            said = second.read_text(encoding='utf-8')
            self.assertIn('RR_OWN_BREAK(0x0FB42u, 0x80010040u);  /* 0x80010040:', said)
            self.assertTrue(said.startswith(checks) and said.count('RR_OWN_BREAK(') == 2)
            self.assertEqual(psxr_conversion.keep_own_breaks([second]), 0)


class Shell(unittest.TestCase):
    """The introduction of the BIOS, given to the overlay tool from the player's image (a made-up one here)."""

    def image(self, words: dict):
        shell = [0] * (psxr_conversion.SHELL_BYTES // 4)
        for address, word in words.items():
            shell[(address - 0x80030000) // 4] = word
        return b'k' * 0x18000 + struct.pack(f'<{len(shell)}I', *shell) + b'after'

    def test_the_functions_are_those_the_image_names(self):
        image = self.image({
            0x80030000: 0x0C00C010, 0x80030004: 0x0C001000,                                     # JAL 80030040; JAL 80004000, the kernel's
            0x80030010: 0x3C048003, 0x80030014: 0, 0x80030018: 0x24840080,                      # lui a0, 8003; addiu a0, a0, 80: 80030080
            0x80030020: 0x3C058004, 0x80030024: 0x24A5FF00,                                     # lui a1, 8004; addiu a1, a1, -100: 8003FF00
            0x80030078: 0x03E00008, 0x8003FEF8: 0x03E00008, 0x800300F8: 0x03E00008,             # a function ends just before 80030080, 8003FF00, 80030100
            0x80030200: 0x80030100, 0x80070000: 0x80030300, 0x800302F8: 0x03E00008,             # a table in the code, one far behind it
            0x80070004: 0x80030204, 0x80070008: 0x80030301})                                    # not behind a function's end; not an instruction
        row = psxr_conversion.shell_record(image)
        self.assertEqual(row['function_entry_pcs'], ['0x80030000', '0x80030040', '0x80030080', '0x80030100', '0x80030300', '0x8003FF00'])
        self.assertEqual((row['load_addr'], row['size'], row['dispatch_entry_pcs']), ('0x80030000', 0x2B000, ['0x80030000']))
        self.assertEqual(base64.b64decode(row['bytes_b64']), image[0x18000:0x18000 + 0x2B000])

    def test_it_is_translated_even_when_the_disc_brought_no_code(self):
        given = {}

        def tool(command, **_):
            given['records'] = json.loads(Path(command[command.index('--captures') + 1]).read_text(encoding='utf-8'))
        shell = psxr_conversion.shell_record(self.image({0x80030000: 0x0C00C010}))
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.core.run', tool), patch.object(psxr_conversion.psxr_engine, 'tool', lambda *a: 'x'), \
                patch('retrorecomp.platforms.cmake_target_args', lambda: []):
            place = Path(folder)
            made = [psxr_conversion.overlay_code(place, place, place, place / 'none.json', (), place / 'log', given_shell) for given_shell in (None, shell)]
        self.assertEqual(made[0], (None, {'captured_images': 0, 'captured_bytes': 0}))          # the free BIOS: no introduction to translate
        self.assertEqual((made[1][1]['captured_images'], made[1][1]['bios_introduction_functions']), (0, 2))
        self.assertEqual(given['records'], [shell])

    @unittest.skipUnless(os.environ.get(psxr_engine.CHECKOUT), 'needs a checkout of PSXRecomp at the pin')
    def test_a_packaged_converter_takes_along_what_the_engine_s_program_imports(self):
        import ast
        from retrorecomp import psxr_script

        def imported(source):
            tree = ast.parse(source)
            return {name.name.partition('.')[0] for node in ast.walk(tree) if isinstance(node, ast.Import) for name in node.names} | {
                node.module.partition('.')[0] for node in ast.walk(tree) if isinstance(node, ast.ImportFrom) and node.module and not node.level}
        program = imported((psxr_engine.checkout() / psxr_script.SCRIPT).read_text(encoding='utf-8-sig'))
        beside = {path.stem for path in (psxr_engine.checkout() / psxr_script.SCRIPT).parent.glob('*.py')}      # its own modules are read from the engine
        ours = imported(Path(psxr_script.__file__).read_text(encoding='utf-8'))
        self.assertEqual(program - beside - ours - {'__future__', '_ctypes', 'fcntl', 'tomli'}, set())        # fcntl: not on Windows; tomli: before Python 3.11; _ctypes: ctypes brings it

    def test_code_the_tool_cannot_translate_is_left_to_the_interpreter(self):
        """The words of the tool at the pin, on the 31 hardware test programs of 29 December 2026: one holds instructions of a chip the console has not."""
        from retrorecomp import psxr_script
        said = ('Commande interrompue (2).\n=== SHARD BUILD SUMMARY ===\n  built OK : 30\n  FAILED   : {n}\n    - audit: {n}\n{more}'
                'PSX_SHARD_RESULT ok=30 failed={n} skipped=1 capacity_fastpath=0\nDone.\n')
        shell = psxr_conversion.shell_record(self.image({0x80030000: 0x0C00C010}))
        line = '    ! [{}] overlay 0x800{}0000 crc 06FF3435: {} unknown_bad, {} unsupported\n'.format
        nothing_built = said.format(n=2, more=line('audit', 1, 0, 17) + line('audit', 2, 0, 3)).replace('ok=30', 'ok=0').replace('built OK : 30', 'built OK : 0')
        for words, left in ((said.format(n=1, more=line('audit', 1, 0, 17)), 1), (nothing_built, 2), (said.format(n=1, more=line('audit', 1, 1, 0)), 0), (said.format(n=1, more=line('audit', 1, 1, 17)), 0),
                            (said.format(n=2, more=line('audit', 1, 0, 17)), 0), (said.format(n=2, more=line('audit', 1, 0, 17) + '    ! [compile] overlay 0x80020000: error\n'), 0),
                            ('Commande interrompue (1).\nTraceback', 0)):
            self.assertEqual(psxr_script.left_out(words), left)
            with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.core.run', side_effect=ConversionError(words)), \
                    patch.object(psxr_conversion.psxr_engine, 'tool', lambda *a: 'x'), patch('retrorecomp.platforms.cmake_target_args', lambda: []):
                place = Path(folder)
                ask = lambda: psxr_conversion.overlay_code(place, place, place, place / 'none.json', (), place / 'log', shell)
                if left:
                    self.assertEqual(ask()[1]['images_left_to_the_interpreter'], left)
                else:
                    self.assertRaises(ConversionError, ask)


class Programs(unittest.TestCase):
    def test_the_starting_points_come_from_the_program(self):
        exe = program([0x0C004010, 0, 0x0C004000 | 0x1FF, 0x0C000000, 0x03E00008])
        # the entry, and the JAL targets inside the text (0x80010040 and 0x800107FC); 0x80000000 is outside
        self.assertEqual([hex(seed) for seed in psxr_conversion.jal_seeds(exe)], ['0x80010008', '0x80010040', '0x800107fc'])

    def test_the_build_names_the_player_s_bios_and_says_what_it_linked(self):
        # Without its image the engine's build leaves a profile out with a warning, and the game runs on the free BIOS unseen.
        text = psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'SLUS_000.01', Path('C:/sdl'), Path('C:/b'), {'SCPH5501': Path('C:/my/bios.bin')}, checked=True)
        self.assertIn('set(PSXRECOMP_BIOS_SCPH5501_IMAGE "C:/my/bios.bin" CACHE FILEPATH "" FORCE)', text)
        self.assertIn('"OpenBIOS;SCPH5501"', text)
        self.assertIn('set(PSX_NATIVE_CPU_SPANS OFF CACHE BOOL "" FORCE)', text)          # translated and interpreted code: one clock
        free = psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'SLUS_000.01', Path('C:/sdl'), Path('C:/b'), {}, checked=True)
        self.assertIn('set(PSXRECOMP_BIOS_STEMS "OpenBIOS" ', free)
        self.assertEqual(psxr_conversion.linked_bioses('x\n-- BIOS backends linked: OpenBIOS;SCPH5501\n'), {'OpenBIOS', 'SCPH5501'})
        self.assertEqual(psxr_conversion.linked_bioses('nothing'), set())

    def test_what_the_translator_could_not_translate_is_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'x_full_00.c'
            source.write_text('void func_1(CPUState* cpu)\n{\n    psx_unknown_dispatch(cpu, 0x80010000u, 0x00010000u);\n}\n'
                              'void func_2(CPUState* cpu)\n{\n    cpu->pc = 0;\n}\n', encoding='utf-8')
            said = '✓ Generated 5 functions:\n...\n✓ Generated 7473 functions\n'
            source.write_text(source.read_text(encoding='utf-8') + '    cpu->gpr[29] = x;  /* Retro-Recomp: read too early: 0x80010008 */\n' * 2, encoding='utf-8')     # the translator writes a function twice at times
            self.assertEqual(psxr_conversion.translated(said, [source]), {'functions': 7473, 'functions_left_as_a_stop': 1, 'loads_read_too_early': ['0x80010008']})

    def test_the_configuration_is_whole_paths_and_says_nothing_of_one_title(self):
        project = Path('C:/work/p')
        text = psxr_conversion.game_config(project, SimpleNamespace(serial='SLUS-00001'), 'Jeu « à » 2: "x"', 'SLUS_000.01', program([0]),
                                           ['disc1.cue', 'disc2.cue'], Path('C:/engine/bios/OpenBIOS.toml'))
        read = tomllib.loads(text)
        self.assertEqual(read['game']['entry_pc'], '0x80010008')
        self.assertEqual(read['game']['id'], 'SLUS-00001')
        self.assertEqual(len(read['game']['discs']), 2)
        for value in (read['game']['exe'], *read['game']['discs'], read['recompiler']['out_dir'], read['recompiler']['seeds'], read['runtime']['memcard_dir']):
            self.assertTrue(value.startswith('C:/work/p/'), value)       # the translator looks for a git root above a relative path

    def test_a_disc_is_written_as_the_engine_reads_it(self):
        from tests.test_psx_disc import DiscReaders, SECTOR
        case = DiscReaders('test_pbp_single_and_multi_disc')
        case.setUp()
        self.addCleanup(case.tearDown)
        (case.dir / 'game.pbp').write_bytes(case.pbp_image(1))
        self.assertEqual(psxr_conversion.write_discs(case.dir / 'game.pbp', case.dir / 'out'), ['disc1.cue'])
        image = (case.dir / 'out' / 'disc1-1.bin').read_bytes()
        self.assertEqual(image[:len(case.raw + case.audio)], case.raw + case.audio)      # an EBOOT gives back the disc's own sectors
        self.assertEqual(len(image) % SECTOR, 0)
        for name in ('disc1.sbi', 'disc3-1.part', 'mine.sbi'):          # the record of a protection the player took away; not ours
            (case.dir / 'out' / name).write_bytes(b'x')
        psxr_conversion.write_discs(case.dir / 'game.pbp', case.dir / 'out')
        self.assertEqual(sorted(path.name for path in (case.dir / 'out').iterdir()), ['disc1-1.bin', 'disc1.cue', 'mine.sbi'])
        self.assertIn('TRACK 02 AUDIO', (case.dir / 'out' / 'disc1.cue').read_text(encoding='ascii'))
        self.assertEqual(psxr_conversion.boot_program(case.dir / 'game.pbp')[1], case.exe)
        (case.dir / 'two.pbp').write_bytes(case.pbp_image(2))
        self.assertEqual(psxr_conversion.write_discs(case.dir / 'two.pbp', case.dir / 'two'), ['disc1.cue', 'disc2.cue'])
        self.assertEqual(sorted(path.name for path in (case.dir / 'two').iterdir()), ['disc1-1.bin', 'disc1.cue', 'disc2-1.bin', 'disc2.cue'])

    def test_a_record_replaced_by_another_of_the_same_size_is_written_again(self):
        from tests.test_psx_disc import DiscReaders
        case = DiscReaders('test_cue_single_bin_with_audio')
        case.setUp()
        self.addCleanup(case.tearDown)
        (case.dir / 'g.bin').write_bytes(case.raw)
        (case.dir / 'g.cue').write_text('FILE "g.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        out, times = case.dir / 'out', []
        for record in (b'SBI\0' + bytes(14), b'SBI\0' + bytes([1]) * 14):
            (case.dir / 'g.sbi').write_bytes(record)
            psxr_conversion.write_discs(case.dir / 'g.cue', out)
            self.assertEqual((out / 'disc1.sbi').read_bytes(), record)
            times.append((out / 'disc1-1.bin').stat().st_mtime_ns)
        self.assertEqual(*times)            # hundreds of megabytes: an image that is there is kept
        self.assertEqual(sorted(path.name for path in out.iterdir()), ['disc1-1.bin', 'disc1.cue', 'disc1.sbi'])

    def test_a_player_s_description_names_no_place_and_leaves_its_discs_to_the_game(self):
        text = psxr_conversion.game_config(None, SimpleNamespace(serial='SLUS-00001'), 'Game', 'SLUS_000.01', program([0]), ['disc1.cue'], None)
        self.assertNotRegex(text, r'[A-Za-z]:|/')                # no path of the PC that made it
        read = tomllib.loads(text + 'discs = ["D:/games/disc/disc1.cue"]\n')              # as describe_game ends it
        self.assertEqual(read['game']['discs'], ['D:/games/disc/disc1.cue'])
        self.assertEqual((read['game']['exe'], read['runtime']['bios_hle']), ('SLUS_000.01', True))


class ItsOwnFile(unittest.TestCase):
    """A game of this core is one file: its program, the BIOS in it, and the discs after it, read there."""

    def test_the_engine_reads_every_image_out_of_the_game(self):
        spec = importlib.util.spec_from_file_location('psxr_pack_selftest', psxr_window.ASSETS / 'tools' / 'psxr_pack_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            answer = selftest.check(Path(folder).resolve())
        self.assertEqual(answer, {
            'three.cue': [f'disc1-{n}.bin the same' for n in (1, 2, 3)], 'three.cue names': sorted(['disc1-1.bin', 'disc1-2.bin', 'disc1-3.bin', 'disc1.cue', *selftest.KEPT]),
            'two.pbp': ['disc1-1.bin the same', 'disc2-1.bin the same'], 'two.pbp names': sorted(['disc1-1.bin', 'disc1.cue', 'disc2-1.bin', 'disc2.cue', 'discs.m3u', *selftest.KEPT]),
            'cut': ['refused']})

    def test_only_the_game_a_player_opens_holds_the_bios(self):
        made = {checked: psxr_conversion.project_cmake(Path('e'), Path('p'), 'BOOT', Path('sdl'), Path('b'), {}, checked=checked) for checked in (True, False)}
        self.assertEqual([psxr_conversion.BIOS_RC in made[checked] for checked in (True, False)], [False, True])
        main = (psxr_engine.ROOT / 'native' / psxr_window.MAIN).read_text(encoding='utf-8')
        self.assertIn(f'enum {{ BIOS_RESOURCE = {psxr_conversion.BIOS_RESOURCE} }};', main)
        for text in made.values():              # every C++ file of the engine, or two would disagree on what a stream is
            self.assertLess(text.index('-include'), text.index('psxrecomp_add_runtime_target'))


class QuickStates(unittest.TestCase):
    """What the converter asks of the played game's quick states: the console that was saved, at the instant of each load and in the frames after it,
    in another process too."""
    PARTS = sorted(psxr_conversion.STATE_PARTS)
    ENTERED = 'psxrecomp: bios phase: end=game_entry frame=848 kernel=0'

    def checked(self, change=None, said=ENTERED, keys='# none\n'):
        calls = []

        def game(executable, folder, option, answer, frames, timeout, *more, **environment):
            calls.append((option, more))
            (folder / 'run.log').write_text(said, encoding='utf-8')
            engine = folder / 'datas/psxrecomp/ab/engine'
            engine.mkdir(parents=True, exist_ok=True)
            (engine / 'psx_last_run_report.json').write_text(json.dumps({'frame': frames, 'native_share': {'native_instructions': 999, 'interpreted_instructions': 1}}), encoding='utf-8')
            lines = []
            for run in (0, 1, 2) if answer == 'first.txt' else (2,):
                # a snapshot is asked before a load too, of the console the load then takes away
                lines += [f'saved {part} {"5" if run == 0 else "6" + answer}' for part in self.memories_first()]
                lines += [f'restored {part} 5' for part in self.memories_first() if run]
                lines += [f'{run} {n} {n:016x} {n:016x}' for n in range(1, psxr_conversion.STATE_FRAMES + 1)]
                lines += ['played 3360 900 100'] if run == 0 else []
            if change and answer == change[0]:
                lines = change[1](lines)
            return SimpleNamespace(returncode=0), '\n'.join(lines) + '\n'
        with tempfile.TemporaryDirectory() as folder, patch.object(psxr_conversion, 'hidden_game', game):
            (Path(folder) / 'input.txt').write_text(keys, encoding='ascii')
            row = psxr_conversion.state_check(Path('game.exe'), Path(folder) / 'states', Path(folder) / 'input.txt', 3060, {})
        self.assertEqual(calls, [('--state-check', ('3060',)), ('--state-check', ('3260',))])       # the other process has gone further when it loads
        return row

    def memories_first(self):
        return ['RAM', 'VRAM', *(part for part in self.PARTS if part not in ('RAM', 'VRAM'))]

    def refused(self, said, answer, change):
        self.assertRaisesRegex(ConversionError, said, self.checked, (answer, change))

    def test_the_same_console_after_every_load(self):
        row = self.checked()
        self.assertEqual((row['loads'], row['same'], row['saved_at_frame'], row['parts_compared_at_the_load']), (3, True, 3060, len(self.PARTS)))
        self.assertEqual((len(self.PARTS), row['different_pictures']), (23, psxr_conversion.STATE_FRAMES))
        self.assertEqual(row['not_compared'], ['the sound that comes out'])
        self.assertEqual(row['player_start'], {'frames': 3360, 'native_entries': 900, 'interpreted_opcodes': 100, 'interpreter_percent': 10.0, 'and_further': {
            'frames': 3260 + 4 * psxr_conversion.STATE_FRAMES, 'native_entries': 999, 'interpreted_opcodes': 1, 'interpreter_percent': 0.1, 'loads_in_it': 1}})
        self.refused('not all saved and loaded', 'first.txt', lambda lines: [line for line in lines if line[:6] != 'played'])

    def test_a_state_of_another_build_is_refused(self):
        """Its end names the engine and the settings of the build: a change of the clock, of our corrections or of the snapshot's hooks makes another."""
        made = psxr_conversion.state_build()
        self.assertRegex(made, '^[0-9a-f]{16}$')
        self.assertEqual(made, psxr_conversion.state_build())
        whole, others = psxr_conversion.project_cmake, set()
        for change in (patch.object(psxr_engine, 'FIXES', psxr_engine.FIXES[:-1]), patch.object(psxr_window, 'SNAPSHOT_HOOKS', {}),
                       patch.object(psxr_conversion, 'project_cmake', lambda *a, **k: whole(*a, **k).replace('PSX_NATIVE_CPU_SPANS OFF', 'PSX_NATIVE_CPU_SPANS ON'))):
            with change:
                others.add(psxr_conversion.state_build())
        self.assertEqual(len(others | {made}), 4)
        with patch('retrorecomp.__version__', '99.0'):          # a release of ours alone changes nothing
            self.assertEqual(psxr_conversion.state_build(), made)
        self.assertIn('STATE_MARK[] = "RRPSXRS2" RR_PSXR_STATE_BUILD;', OurWindow.MAIN)
        with tempfile.TemporaryDirectory() as folder:
            staged = psxr_window.stage(Path(folder), title='Game', identity='ab' * 32, description='[game]\n', sheets=['disc1.cue'])
            self.assertIn(f'#define RR_PSXR_STATE_BUILD "{made}"', (staged / 'psxr_game.h').read_text(encoding='utf-8'))

    def test_a_console_wrong_the_same_way_after_every_load_stops_the_conversion(self):
        """What the check let through until 26 December 2026: it compared the loads with one another only."""
        def every(lines):
            return [line.replace(' ', ' 9', 1) if line[:2] in ('1 ', '2 ') else line for line in lines]
        self.refused("'process 1, load 1': 1, 'process 1, load 2': 1, 'process 2, load 2': None", 'first.txt', every)
        self.refused("'process 1, load 1': \\['VRAM'\\]", 'first.txt', lambda lines: [line.replace('restored VRAM 5', 'restored VRAM 0') for line in lines])

    def test_each_part_that_does_not_come_back_is_named(self):
        for part in self.PARTS:
            self.refused(f"'process 2, load 2': \\['{part}'\\]", 'second.txt', lambda lines: [f'restored {part} 4' if line == f'restored {part} 5' else line for line in lines])
        self.refused("'process 2, load 2': \\['b'\\]", 'second.txt', lambda lines: [line for line in lines if line != 'restored b 5'])
        for part in self.PARTS:                     # one that a later pin of the engine would no longer give
            self.refused(f"not all saved and loaded .*not given: \\['{part}'\\]", 'first.txt', lambda lines: [line for line in lines if f' {part} ' not in line])

    def test_a_state_is_not_saved_while_the_route_presses(self):
        self.checked(keys='# frame, player, pad word\n3059 1 0x0008\n')
        self.assertRaisesRegex(ConversionError, 'at frame 3060: the route still presses at frame 3060', self.checked, keys='20 1 0x0008\n3060 1 0x0000\n')

    def test_a_console_that_stands_still_is_not_checked(self):
        still = lambda lines: [' '.join([*line.split()[:2], 'aa', '0']) if line[0] in '012' else line for line in lines]
        self.refused('stood still for 300 frames', 'first.txt', still)

    def test_a_game_that_does_not_go_on_as_the_one_saved_stops_the_conversion(self):
        self.refused("'process 1, load 1': 7, 'process 1, load 2': 7, 'process 2, load 2': 7", 'first.txt', lambda lines: [line.replace('0 7 ', '0 7 x') if line[:4] == '0 7 ' else line for line in lines])
        self.refused("'process 2, load 2': 300", 'second.txt', lambda lines: [*lines[:-1], '2 300 0 0'])

    def test_a_load_that_did_nothing_stops_the_conversion(self):
        self.refused('not all saved and loaded', 'first.txt', lambda lines: [*lines[:301 + len(self.PARTS)], 'run 1: nothing in 600 frames'])

    def test_a_game_that_stays_in_the_introduction_stops_the_conversion(self):
        self.assertRaisesRegex(ConversionError, 'not reached through the introduction of the BIOS, in the game a player opens', self.checked, None, 'bios phase: end=timeout frame=4000')

    def test_the_program_and_the_converter_count_the_same_frames(self):
        self.assertIn(f'STATE_FRAMES = {psxr_conversion.STATE_FRAMES},', OurWindow.MAIN)


if __name__ == '__main__':
    unittest.main()
