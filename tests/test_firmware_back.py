"""The firmware a game needs, taken back from its own export at a reconversion (firmware_back, reconvert_run). No firmware here: the recognisers stand in
for the converter's own (their SHA-1 tables are about real images), and the resources are authored."""
import hashlib
import json
import queue
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import firmware_back, firmware_search, kept_original, reconvert_run, rom_from_export
from retrorecomp.compiled_games import Game
from retrorecomp.i18n import tr
from test_rom_from_export import pe_with_resources

BIOS = b'OS7 an authored firmware'.ljust(8192, b'\x01')
TOS = b'TOS an authored firmware'.ljust(0x30000, b'\x02')


def recognise(prefix, option):
    return firmware_search.Check(lambda size, suffix: True, lambda path: [(option, 'authored', (0,), '')] if path.read_bytes().startswith(prefix) else [])


def as_built(executable, scratch):
    return Path(executable).read_bytes()


class Firmware(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.exe = self.root / 'Game.exe'
        self.exe.write_bytes(pe_with_resources({103: b'the cartridge', 104: BIOS, 203: b'notices'}))
        self.scratch = self.root / 'scratch'
        for name, value in (('_unpack', as_built),):
            started = patch.object(rom_from_export, name, side_effect=value)
            started.start()
            self.addCleanup(started.stop)
        recognisers = {**firmware_search.RECOGNISERS,
                       'coleco_bios': firmware_search.Recogniser(recognise(b'OS7', 'coleco_bios'), 'authored'),
                       'atarist_tos': firmware_search.Recogniser(recognise(b'TOS', 'atarist_tos'), 'authored', target='folder'),
                       'qsound_rom': firmware_search.Recogniser(recognise(b'DSP', 'qsound_rom'), 'authored')}
        started = patch.object(firmware_search, 'RECOGNISERS', recognisers)
        started.start()
        self.addCleanup(started.stop)

    def game(self, system='coleco'):
        return Game(str(self.exe), system, 'a' * 64, 'Alpha', '')

    def test_an_empty_or_missing_option_takes_the_firmware_its_game_holds(self):
        for value in ('', str(self.root / 'gone.rom')):
            with self.subTest(value=value):
                found = firmware_back.complete(self.game(), {'coleco_bios': value, 'other': 1}, self.scratch / value[-4:])
                self.assertEqual(found.taken, ['coleco_bios'])
                self.assertEqual(Path(found.options['coleco_bios']).read_bytes(), BIOS)
                self.assertTrue(Path(found.options['coleco_bios']).is_relative_to(self.scratch))
                self.assertEqual(found.options['other'], 1)
        self.assertEqual(sorted(path.name for path in self.root.iterdir()), ['Game.exe', 'scratch'])

    def test_the_players_own_file_and_his_choice_of_the_free_replacement_win(self):
        own = self.root / 'mine.rom'
        own.write_bytes(b'his own')
        self.assertEqual(firmware_back.complete(self.game(), {'coleco_bios': str(own)}, self.scratch).options, {'coleco_bios': str(own)})
        self.assertEqual(firmware_back.complete(self.game(), {'coleco_bios': ''}, self.scratch, free=('coleco_bios',)).taken, [])

    def test_bytes_no_recogniser_knows_are_not_taken(self):
        self.exe.write_bytes(pe_with_resources({103: b'the cartridge', 104: b'something else'.ljust(8192)}))
        found = firmware_back.complete(self.game(), {'coleco_bios': ''}, self.scratch)
        self.assertEqual((found.taken, found.unproved, found.options['coleco_bios']), ([], [], ''))

    def test_a_firmware_known_by_its_header_only_needs_the_digest_the_report_recorded(self):
        self.exe.write_bytes(pe_with_resources({298: TOS}))
        found = firmware_back.complete(self.game('atarist'), {'atarist_tos': ''}, self.scratch / 'a')
        self.assertEqual((found.taken, found.unproved), ([], ['atarist_tos']))
        found = firmware_back.complete(self.game('atarist'), {'atarist_tos': ''}, self.scratch / 'b',
                                       report={'tos': {'sha256': hashlib.sha256(TOS).hexdigest()}})
        self.assertEqual(found.taken, ['atarist_tos'])
        self.assertTrue(Path(found.options['atarist_tos']).is_dir())          # the option names the folder the machine reads

    def test_two_roms_of_one_option_come_back_together_in_a_folder(self):
        first, second = b'KIC an authored ROM'.ljust(4096, b'\x01'), b'EXT another'.ljust(4096, b'\x02')
        roles = {b'KIC': 'kickstart', b'EXT': 'extended'}

        def known(path):
            role = roles.get(path.read_bytes()[:3])
            return [('cd32_roms', role, (0,), '')] if role else []
        both = {103: first, 104: second, 203: b'notices', 300: first}
        with patch.dict(firmware_search.RECOGNISERS, {'cd32_roms': firmware_search.Recogniser(
                firmware_search.Check(lambda size, suffix: size == 4096, known), 'authored', target='folder')}):
            self.exe.write_bytes(pe_with_resources(both))
            found = firmware_back.complete(self.game('cd32'), {'cd32_roms': ''}, self.scratch / 'a')
            self.assertEqual(found.taken, ['cd32_roms'])
            self.assertEqual(sorted(path.read_bytes() for path in Path(found.options['cd32_roms']).iterdir()), [second, first])
            del both[104]
            self.exe.write_bytes(pe_with_resources(both))
            found = firmware_back.complete(self.game('cd32'), {'cd32_roms': ''}, self.scratch / 'b')
            self.assertEqual((found.taken, found.unproved, found.options['cd32_roms']), ([], ['cd32_roms'], ''))      # one alone starts nothing
            (self.root / 'part').mkdir()
            (self.root / 'part' / 'one.rom').write_bytes(first)                    # nor does a field that names one of the two
            self.exe.write_bytes(pe_with_resources({**both, 104: second}))
            found = firmware_back.complete(self.game('cd32'), {'cd32_roms': str(self.root / 'part')}, self.scratch / 'c')
            self.assertEqual(found.taken, ['cd32_roms'])

    def test_the_games_own_digest_proves_no_firmware(self):
        # The report always records the game's identity: a blob with that digest (the cartridge) is never a firmware.
        self.exe.write_bytes(pe_with_resources({103: TOS}))
        found = firmware_back.complete(self.game('atarist'), {'atarist_tos': ''}, self.scratch,
                                       report={'rom': {'sha256': hashlib.sha256(TOS).hexdigest()}})
        self.assertEqual(found.taken, [])

    def test_a_path_saved_relative_to_the_export_folder_is_the_players(self):
        from retrorecomp import paths
        with patch.object(paths, 'export_directory', return_value=self.root):
            (self.root / 'bios').mkdir()
            (self.root / 'bios' / 'coleco.rom').write_bytes(b'his own')
            found = firmware_back.complete(self.game(), {'coleco_bios': 'bios/coleco.rom'}, self.scratch)
        self.assertEqual((found.taken, found.options['coleco_bios']), ([], 'bios/coleco.rom'))

    def test_the_whole_qsound_dump_kept_beside_a_new_game(self):
        dump = b'DSP an authored dump'.ljust(24576, b'\x03')
        self.exe.write_bytes(kept_original.insert(pe_with_resources({201: b'board'}), {firmware_back.QSOUND_KEPT: dump}))
        found = firmware_back.complete(self.game('cps2'), {'qsound_rom': ''}, self.scratch)
        self.assertEqual(Path(found.options['qsound_rom']).read_bytes(), dump)

    def test_a_disc_game_is_read_up_to_its_disc(self):
        program = pe_with_resources({104: BIOS})
        held = SimpleNamespace(program=program)
        self.exe.write_bytes(program + b'a disc of several gigabytes')
        with patch('retrorecomp.cover_apply.held_disc', return_value=held):
            found = firmware_back.complete(self.game(), {'coleco_bios': ''}, self.scratch)
        self.assertEqual(found.taken, ['coleco_bios'])

    def test_the_machines_that_fetch_their_own_firmware_are_left_alone(self):
        for system in firmware_back.SKIPPED:
            self.assertEqual(firmware_back.complete(self.game(system), {}, self.scratch).taken, [])


class Reconversion(unittest.TestCase):
    """The reconversion hands its conversion the options with the firmware taken back, and says what it did."""

    def test_the_queue_says_what_it_took_and_when_the_free_replacement_is_used(self):
        messages = queue.Queue()
        window = SimpleNamespace(cancel=threading.Event(), messages=messages, tr=lambda key, **values: tr(key, 'fr', **values),
                                 tr_en=lambda key, **values: tr(key, 'en', **values), saved={'bios_free': ['msx_bios']})
        side = reconvert_run.ReconvertSide(window, None)
        game = Game('C:/nowhere/Game.exe', 'psx', 'a' * 64, 'Alpha', '')
        outcome = firmware_back.Outcome({'psx_bios': 'C:/scratch/psx_bios', 'x': 1}, taken=['psx_bios'], unproved=[])
        with patch.object(firmware_back, 'complete', return_value=outcome) as complete, patch('retrorecomp.batch.newer_export', return_value=False):
            tasks = side.tasks([(game, Path('C:/nowhere/alpha.cue'))], {'psx_bios': ''}, 1, {}, False)
            # the conversion stops at once: only what the firmware step gave and said matters here
            closure = tasks[0][2]
            with patch.object(reconvert_run, 'identify', side_effect=RuntimeError('stop here')):
                closure()
        self.assertEqual(complete.call_args.args[1], {'psx_bios': ''})
        self.assertEqual(complete.call_args.args[3], ['msx_bios'])
        logged = [message[1] for message in list(messages.queue) if message[0] == 'log']
        self.assertTrue(any('read back from the exported game' in line for line in logged), logged)
        for line in logged:
            self.assertNotIn('OS7', line)

    def test_an_unproved_firmware_with_a_free_replacement_is_said(self):
        messages = queue.Queue()
        window = SimpleNamespace(cancel=threading.Event(), messages=messages, tr=lambda key, **values: tr(key, 'fr', **values),
                                 tr_en=lambda key, **values: tr(key, 'en', **values), saved={})
        side = reconvert_run.ReconvertSide(window, None)
        game = Game('C:/nowhere/Game.exe', 'psx', 'a' * 64, 'Alpha', '')
        outcome = firmware_back.Outcome({'psx_bios': ''}, taken=[], unproved=['psx_bios'])
        with patch.object(firmware_back, 'complete', return_value=outcome), patch('retrorecomp.batch.newer_export', return_value=False), \
                patch.object(reconvert_run, 'identify', side_effect=RuntimeError('stop here')):
            side.tasks([(game, Path('C:/nowhere/alpha.cue'))], {'psx_bios': ''}, 1, {}, False)[0][2]()
        logged = [message[1] for message in list(messages.queue) if message[0] == 'log']
        self.assertTrue(any('converted again without it' in line for line in logged), logged)


if __name__ == '__main__':
    unittest.main()
