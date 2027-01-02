"""One game, one version, whichever core (one_version, the owner's decision of 2 January 2027): a game made again with another core the
player named replaces the version made with the former one, once the new one is in place. On installs and programs the test writes."""
import json
import os
from pathlib import Path
import subprocess
import threading
import time
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import __version__, amiga, batch, export_identity, machine_cores, player_copies
from retrorecomp.compiled_games import Game, Inventory, scan
from retrorecomp.core import ConversionError, StopRequested
from tests.test_amiga_same_game import DATA, Machine, archive
from tests.test_player_copies import EXT, program

CORES = {'vamiga': 'vAmiga', 'chips': 'RR-Chips'}
LINE = 'Game: the vAmiga version was replaced by the RR-Chips one.'


class Case(unittest.TestCase):
    """A machine's folder whose games a stand-in converter makes, as a conversion leaves them: the exe with its marker and its identity
    record, its report."""

    def setUp(self):
        self.machine = Machine(self)
        self.folder = self.machine.folder
        self.folder.mkdir(parents=True)
        self.failure, self.standard, self.meanwhile, self.log = None, 'PAL', None, []
        for patcher in (patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.machine.root / 'knowledge'),
                                                'RETRO_RECOMP_DATA_DIR': str(self.machine.root / 'data')}),
                        patch('retrorecomp.publishing.compact_executable'), patch('retrorecomp.anvil.check_glibc_ceiling'),
                        patch('retrorecomp.freshness._no_new_hints', return_value=True),
                        patch('retrorecomp.amiga.converter_available', return_value=True),
                        patch('retrorecomp.game_removal.trash_available', return_value=False),
                        patch('retrorecomp.amiga_chips_game.refusal', side_effect=lambda *_: self.refusal)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.refusal, self.one_at_a_time = '', threading.Lock()         # Machine.report has one work folder
        self.rom = self.machine.write('first/Game.lha', archive())

    def compiler(self, core):
        def convert(path, *, output, title, **options):
            with self.one_at_a_time:
                made = self.machine.report(path, 'built' + EXT)
            report = {**made, 'tool': 'Retro-Recomp', 'version': __version__, 'system': {'id': 'amiga'},
                      'runtime_feedback': {'identity': 'x', 'fingerprint': 'none'}, 'video_model': {'standard': self.standard}, 'final_checks': [{'interpreter_percent': 0}]}
            output.mkdir(parents=True, exist_ok=True)
            (output / 'conversion-report.json').write_text(json.dumps(report), encoding='utf-8')
            if self.failure is not None:
                raise self.failure
            exe = output / ('built' + EXT)
            exe.write_bytes(program(report['rom']['sha256'], core.encode()))
            if self.meanwhile:
                self.meanwhile()
            return exe
        return convert

    def convert(self, *roms, core='chips', **options):
        """A batch of these files, the core named by the player; `core=None`: « Automatic »."""
        self.log = []
        named = {'amiga_core': core} if core else {}
        with patch('retrorecomp.systems.amiga.AmigaProfile.convert', side_effect=self.compiler('vamiga')), \
                patch('retrorecomp.amiga_chips_game.convert', side_effect=self.compiler('chips')):
            return batch.convert_batch([item for rom in roms for item in batch.identify_all(rom)], self.machine.output, emit=self.log.append,
                                       use_cover=False, **machine_cores.apply_default({**named, **options}))['games']

    def exe(self, name='Game'):
        return self.folder / (name + EXT)

    def games(self):
        """{name of each exe: the core its own end names}."""
        return {path.name[:len(path.name) - len(EXT)]: machine_cores.core_of_report('amiga', export_identity.read(path) or {}).id
                for path in self.folder.iterdir() if path.is_file() and path.suffix != '.desktop'}

    def copy(self, name, of='Game'):
        self.exe(name).write_bytes(self.exe(of).read_bytes())
        return self.exe(name)

    def rename(self, name, of='Game'):
        self.exe(of).rename(self.exe(name))
        return self.exe(name)

    def scanned(self):
        inventory = Inventory(self.machine.root / 'data/compiled-games.json')
        scan(inventory, [self.machine.output], {})
        return inventory

    def reports(self):
        return sorted((self.folder / 'datas/reports').glob('*/conversion-report.json'))

    def said(self, text):
        self.assertEqual([line for line in self.log if text in line][1:], [], 'once')
        self.assertTrue(any(text in line for line in self.log), self.log)


class SameDump(Case):
    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')
        self.assertEqual(self.games(), {'Game': 'vamiga'})

    def test_the_new_one_takes_its_place_and_the_log_says_so(self):
        self.convert(self.rom)
        self.assertEqual(self.games(), {'Game': 'chips'})
        self.said(LINE)
        self.convert(self.rom, force=True)
        self.assertNotIn(LINE, self.log, 'the same core: nothing was replaced')

    def test_a_renamed_game_keeps_the_name_the_player_gave(self):
        self.rename('Lotus for Tom')
        game, = self.convert(self.rom)
        self.assertEqual((game['status'], self.games()), ('success', {'Lotus for Tom': 'chips'}), game)
        self.said(LINE)

    def test_a_renamed_game_the_list_knows_keeps_it_too(self):
        self.rename('Lotus for Tom')
        self.scanned()                              # its report follows the name
        self.convert(self.rom)
        self.assertEqual(self.games(), {'Lotus for Tom': 'chips'})
        for core in ('chips', None):                # and it is not made again for its name
            game, = self.convert(self.rom, core=core)
            self.assertEqual((game['status'], self.games()), ('current', {'Lotus for Tom': 'chips'}))
        self.convert(self.rom, core=None, force=True)
        self.assertEqual(self.games(), {'Lotus for Tom': 'chips'})
        item, = batch.identify_all(self.rom)
        self.assertEqual(player_copies.offered([item], self.machine.output, self.scanned().snapshot(), options={})[0], [])

    def test_a_renamed_game_whose_report_is_missing(self):
        self.rename('Lotus for Tom')
        for report in self.reports():
            report.unlink()
        self.convert(self.rom)
        self.assertEqual(self.games(), {'Lotus for Tom': 'chips'})
        self.said(LINE)

    def test_copies_made_with_the_former_core_go_without_a_question(self):
        self.copy('Game - Copy')
        self.copy('Lotus for Tom')
        for report in self.reports():
            report.unlink()
        game, = self.convert(self.rom)
        self.assertEqual(self.games(), {'Game': 'chips'})
        self.said('the vAmiga version was replaced by the RR-Chips one.')
        self.assertTrue(all(name + EXT in ' '.join(self.log) for name in ('Game - Copy', 'Lotus for Tom')), self.log)
        self.assertEqual({Path(row['path']).name for row in game['versions_replaced']}, {'Game - Copy' + EXT, 'Lotus for Tom' + EXT})

    def test_a_copy_of_the_same_core_stays_as_today(self):
        self.convert(self.rom)
        self.copy('Lotus for Tom')
        self.convert(self.rom, force=True)
        self.assertEqual(self.games(), {'Game': 'chips', 'Lotus for Tom': 'chips'})
        self.said('it was not asked about')

    def test_a_game_up_to_date_clears_what_an_earlier_run_had_to_leave(self):
        self.copy('Lotus for Tom')
        with patch.object(player_copies, '_running', side_effect=lambda path: path.stem.startswith('Lotus')):
            self.convert(self.rom)
        self.assertEqual(self.games(), {'Game': 'chips', 'Lotus for Tom': 'vamiga'})
        self.said('stays (it is running)')
        game, = self.convert(self.rom)
        self.assertEqual((game['status'], self.games()), ('current', {'Game': 'chips'}))

    def test_another_video_standard_keeps_two_games(self):
        self.copy('Game PAL')
        self.standard = 'NTSC'
        self.convert(self.rom)
        self.assertEqual(self.games(), {'Game': 'chips', 'Game PAL': 'vamiga'})
        self.assertFalse([row for row in self.log if 'Game PAL' in row and 'removed' in row.lower()], self.log)

    def test_automatic_changes_nothing(self):
        self.copy('Lotus for Tom')
        self.convert(self.rom, core=None, force=True)
        self.assertEqual(self.games(), {'Game': 'vamiga', 'Lotus for Tom': 'vamiga'})
        self.convert(self.rom)
        self.convert(self.rom, core='vamiga')
        self.convert(self.rom, core='chips')
        self.copy('Lotus for Tom')
        self.convert(self.rom, core=None, force=True)
        self.assertEqual(self.games(), {'Game': 'chips', 'Lotus for Tom': 'chips'})

    def test_a_file_that_is_not_proved_stays(self):
        identity = json.loads(self.reports()[0].read_text(encoding='utf-8'))['rom']['sha256']
        self.exe('No record').write_bytes(program(identity))                # an export of it, whose end names no core
        self.exe('Notes').write_bytes(b'MZ of something else')
        self.convert(self.rom)
        self.assertTrue(self.exe('No record').is_file() and self.exe('Notes').is_file())

    def test_a_conversion_that_gives_no_game_leaves_the_former_one_whole(self):
        self.copy('Lotus for Tom')
        before = {path: path.read_bytes() for path in (*self.reports(), self.exe(), self.exe('Lotus for Tom'))}
        for failure, status in ((ConversionError('no'), 'error'), (StopRequested(), 'stopped')):
            self.failure = failure
            game, = self.convert(self.rom)
            self.assertEqual(game['status'], status)
            self.assertEqual({path: path.read_bytes() for path in before}, before, 'its report too: it was written before the failure')
        self.failure = None
        with patch.object(batch, 'publish_build', side_effect=OSError('disk full')):
            self.assertEqual(self.convert(self.rom)[0]['status'], 'error')
        self.assertEqual({path: path.read_bytes() for path in before}, before)

    def test_a_game_the_named_core_cannot_run_loses_nothing(self):
        self.copy('Lotus for Tom')
        self.refusal = 'needs a Kickstart'
        self.convert(self.rom, force=True)
        self.assertEqual(self.games(), {'Game': 'vamiga', 'Lotus for Tom': 'vamiga'})
        self.assertFalse([line for line in self.log if 'was replaced' in line])

    def test_a_game_that_waits_for_the_running_one_removes_nothing_yet(self):
        self.copy('Lotus for Tom')
        real = batch.publish_build

        def waits(temporary, target, report, **named):
            real(temporary, target, report, **named)
            return True
        with patch.object(batch, 'publish_build', side_effect=waits), patch('retrorecomp.publishing.job_path', return_value=self.exe()), \
                patch.object(batch._Conversion, 'record_receipt'):
            self.convert(self.rom)
        self.assertTrue(self.exe('Lotus for Tom').is_file())
        self.assertFalse([line for line in self.log if 'was replaced' in line])


class PackedAgain(Case):
    """The same install in another file: another identity, the same game (same_game)."""

    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')
        self.again = self.machine.write('amigavision/Game AV.lha', archive('Game AV'))
        self.old, self.new = (amiga.read_input(path).sha256 for path in (self.rom, self.again))
        self.assertNotEqual(self.old, self.new)

    def own(self, identity):
        return self.folder / 'datas/games' / f'amiga-{identity}'

    def saves(self, identity, text='mine'):
        folder = self.own(identity) / 'saves'
        folder.mkdir(parents=True)
        (folder / 'highs').write_text(text, encoding='utf-8')
        (self.own(identity) / 'cpu.cfg').write_text('2', encoding='utf-8')
        (self.own(identity) / 'quick.rrstate').write_text('a state', encoding='utf-8')
        return folder

    def test_it_takes_the_place_and_the_name_of_the_former_one(self):
        self.rename('Lotus for Tom')
        self.scanned()
        game, = self.convert(self.again)
        self.assertEqual((game['status'], self.games()), ('success', {'Lotus for Tom': 'chips'}), game)
        report, = self.reports()
        self.assertEqual(json.loads(report.read_text(encoding='utf-8'))['rom']['sha256'], self.new)
        self.said('the vAmiga version was replaced by the RR-Chips one.')

    def test_what_is_the_players_goes_with_it(self):
        from retrorecomp import game_names
        from retrorecomp.game_details import Cards
        from retrorecomp.game_profiles import profile_path
        former = self.saves(self.old)
        profile = profile_path(self.exe())
        profile.parent.mkdir(parents=True)
        profile.write_text('[Retro-Recomp.Profile]\nenabled=1\n', encoding='utf-8')
        game = Game(str(self.exe()), 'amiga', self.old, 'Game')
        from io import BytesIO
        from PIL import Image
        picture = BytesIO()
        Image.new('RGB', (8, 8), 'red').save(picture, format='PNG')
        cards = Cards()
        cards.set_cover(game, picture.getvalue(), override=True)
        game_names.rename('amiga', self.old, 'My Lotus', 'Game')
        self.convert(self.again)
        now = Game(str(self.exe()), 'amiga', self.new, 'Game')
        self.assertEqual((self.own(self.new) / 'saves/highs').read_text(encoding='utf-8'), 'mine')
        self.assertEqual((self.own(self.new) / 'cpu.cfg').read_text(encoding='utf-8'), '2')
        self.assertFalse((self.own(self.new) / 'quick.rrstate').exists(), 'a state is its build\'s')
        self.assertTrue((former / 'highs').is_file(), 'the former saves stay where they are')
        self.assertTrue(profile.is_file(), 'its custom settings')
        self.assertEqual(cards.override(now).read_bytes(), cards.override(game).read_bytes())
        self.assertEqual(game_names.names()[game_names.key('amiga', self.new)], 'My Lotus')
        again, = self.convert(self.again)
        self.assertEqual(again['status'], 'current', 'what was carried is no change of the request')

    def test_saves_the_new_file_has_already_are_never_written_over(self):
        self.saves(self.old)
        self.saves(self.new, 'newer')
        self.convert(self.again)
        self.assertEqual((self.own(self.new) / 'saves/highs').read_text(encoding='utf-8'), 'newer')

    def test_the_list_keeps_the_favourite_and_the_last_date_played(self):
        from retrorecomp import one_version
        from retrorecomp.front_end import Memory
        inventory, memory = self.scanned(), Memory()
        row, = inventory.snapshot()
        row.favorite = row.custom_settings = True
        inventory.save()
        memory.mark_played(row, 1000.0)
        result, = self.convert(self.again)
        fresh = Game(str(self.exe()), 'amiga', self.new, 'Game')
        one_version.enlist(inventory, result, fresh, memory)
        row, = inventory.snapshot()
        self.assertEqual((row.identity, row.favorite, row.custom_settings), (self.new, True, True))
        self.assertEqual(memory.played[f'amiga:{self.new}'], 1000.0)
        # the command line has no list open: what it leaves in the files is found by the next scan
        one_version.enlist_later([result])
        row, = self.scanned().snapshot()
        self.assertEqual((row.identity, row.favorite, row.custom_settings), (self.new, True, True))
        self.assertEqual(Memory().played[f'amiga:{self.new}'], 1000.0)

    def test_a_conversion_that_gives_no_game_leaves_the_former_one_whole(self):
        before = {path: path.read_bytes() for path in (*self.reports(), self.exe())}
        for failure in (ConversionError('no'), StopRequested()):
            self.failure = failure
            self.convert(self.again)
            self.assertEqual(({path: path.read_bytes() for path in before}, self.games()), (before, {'Game': 'vamiga'}))
        self.failure = None
        with patch.object(batch, 'publish_build', side_effect=OSError('disk full')):
            self.assertEqual(self.convert(self.again)[0]['status'], 'error')
        self.assertEqual(({path: path.read_bytes() for path in before}, self.games()), (before, {'Game': 'vamiga'}))

    def test_a_game_the_named_core_cannot_run_is_the_one_that_is_there(self):
        self.refusal = 'needs a Kickstart'
        game, = self.convert(self.again)
        self.assertEqual((game['status'], self.games()), ('duplicate', {'Game': 'vamiga'}))

    def test_a_game_that_runs_is_kept_and_goes_the_next_time(self):
        running = self.exe().read_bytes()
        with patch.object(player_copies, 'game_running', side_effect=lambda paths: any(Path(path) == self.exe() for path in paths)):
            self.convert(self.again)
        self.assertEqual((self.games(), self.exe().read_bytes()), ({'Game': 'vamiga', 'Game AV (2)': 'chips'}, running))
        self.said('the game is running')
        self.assertFalse([line for line in self.log if 'was replaced' in line])
        game, = self.convert(self.again)
        self.assertEqual((game['status'], self.games()), ('current', {'Game AV (2)': 'chips'}))
        self.said('the vAmiga version was replaced by the RR-Chips one.')

    def test_a_game_that_really_runs(self):
        sleeper = self.exe('Sleeper')
        import shutil
        shutil.copyfile(os.path.join(os.environ['SystemRoot'], 'System32', 'ping.exe') if os.name == 'nt' else '/bin/sleep', sleeper)
        sleeper.chmod(0o755)
        sleeper.write_bytes(sleeper.read_bytes() + self.exe().read_bytes())        # the game's marker and record at its end
        os.replace(sleeper, self.exe())
        process = subprocess.Popen([str(self.exe()), *(['-n', '60', '127.0.0.1'] if os.name == 'nt' else ['60'])], stdout=subprocess.DEVNULL,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            time.sleep(0.5)
            self.assertIsNone(process.poll())
            self.convert(self.again)
            self.assertTrue(self.exe().is_file(), self.log)
            self.said('the game is running')
        finally:
            process.kill()
            process.wait()

    def test_a_version_another_row_of_the_line_makes_again_is_left_to_it(self):
        from retrorecomp import report_folders
        before = {path: path.read_bytes() for path in (*self.reports(), self.exe())}
        with report_folders.converting(self.old):
            self.convert(self.again)
        self.assertEqual({path: path.read_bytes() for path in before}, before)
        self.said('it is being converted')

    def test_both_files_in_one_line(self):
        records = self.convert(self.rom, self.again, jobs=1)
        self.assertEqual(([game['status'] for game in records], self.games()), (['success', 'duplicate'], {'Game': 'chips'}))
        # side by side, neither knows the other: each is made, and nothing is lost
        for name in self.games():
            self.exe(name).unlink()
        self.convert(self.rom, core='vamiga', force=True)
        records = self.convert(self.rom, self.again, jobs=2)
        self.assertFalse([game for game in records if game['status'] == 'error'], self.log)
        self.assertEqual(set(self.games().values()), {'chips'})

    def test_a_game_that_differs_by_more_than_its_core_stays(self):
        for name, blob in (('Game NTSC.lha', archive('Game AV')), ('cd32/Game.lha', archive('Game AV')),
                           ('Other.lha', archive(data=(DATA[0], ('data/Disk.2', b'\x03' * 32))))):
            with self.subTest(name):
                self.convert(self.machine.write(f'other/{name}', blob))
                self.assertEqual(self.games()['Game'], 'vamiga')

    def test_two_versions_an_earlier_release_left_become_one(self):
        with patch('retrorecomp.same_game.other_core_exports', return_value=[], create=True):
            self.convert(self.again)                                         # as 1.20.0 did
        self.assertEqual(len(self.games()), 2)
        self.convert(self.again, force=True)
        self.assertEqual(list(self.games().values()), ['chips'])
        self.said('the vAmiga version was replaced by the RR-Chips one.')

    def test_games_there_are_left_when_the_player_asked_for_it(self):
        game, = self.convert(self.again, overwrite=False)
        self.assertEqual((game['status'], self.games()), ('duplicate', {'Game': 'vamiga'}))

    def test_automatic_finds_the_game_as_it_did(self):
        game, = self.convert(self.again, core=None)
        self.assertEqual((game['status'], self.games()), ('duplicate', {'Game': 'vamiga'}))

    def test_an_export_that_is_not_the_converters_stays(self):
        self.exe().write_bytes(program('e' * 64))
        self.convert(self.again)
        self.assertEqual(self.exe().read_bytes(), program('e' * 64))


class Window(Case):
    """Reconvert, and the question before a line."""

    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')
        self.inventory = self.scanned()

    def row(self, name='Game'):
        return next(row for row in self.inventory.snapshot() if Path(row.executable) == self.exe(name))

    def reconvert(self, *names, core='chips', options=None, roms={}):
        from retrorecomp.reconvert_run import ReconvertSide
        said = []
        window = SimpleNamespace(compiled_inventory=self.inventory, cancel=SimpleNamespace(is_set=lambda: False), saved={'write_gamelist': False},
                                 messages=SimpleNamespace(put=said.append), tr=lambda key, **_: key, tr_en=lambda key, **_: key, language='en',
                                 shared_rom_keys=lambda *_: [], prepare_shared_paths=lambda *_: {}, share_source=Mock(), note_conversion=Mock(),
                                 place_folder_icons=Mock(), forget_rejected_shared=Mock())
        side = ReconvertSide(window, None)
        options = machine_cores.apply_default({'use_cover': False, 'force': True, 'rediscover': False, **(options or {})})
        with patch('retrorecomp.systems.amiga.AmigaProfile.convert', side_effect=self.compiler('vamiga')), \
                patch('retrorecomp.amiga_chips_game.convert', side_effect=self.compiler('chips')):
            for _, _, work in side.tasks([(self.row(name), roms.get(name, self.rom)) for name in names], options, 1, {}, False, core):
                work()
        self.log = [message[1] for message in said if message[0] == 'log']
        return side

    def test_reconvert_with_another_core_leaves_one_version(self):
        self.copy('Lotus for Tom')
        self.inventory = self.scanned()
        side = self.reconvert('Game')
        self.assertEqual((side.errors, self.games()), ([], {'Game': 'chips'}))
        self.said('the vAmiga version was replaced by the RR-Chips one.')
        self.assertEqual([Path(row.executable).name for row in self.inventory.snapshot()], ['Game' + EXT])

    def test_the_renamed_copy_reconverted_takes_the_games_place(self):
        self.copy('Lotus for Tom')
        self.inventory = self.scanned()
        self.reconvert('Lotus for Tom')
        self.assertEqual(self.games(), {'Lotus for Tom': 'chips'})

    def test_reconvert_of_the_twin_from_another_file_leaves_one_version(self):
        again = self.machine.write('amigavision/Game AV.lha', archive('Game AV'))
        with patch('retrorecomp.same_game.other_core_exports', return_value=[], create=True):
            self.convert(again)
        self.inventory = self.scanned()
        first, self.rom = self.rom, again
        self.reconvert('Game AV')
        self.assertEqual(self.games(), {'Game AV': 'chips'})
        self.assertEqual([Path(row.executable).name for row in self.inventory.snapshot()], ['Game AV' + EXT])
        # both chosen at once: the one just replaced is not made again
        with patch('retrorecomp.same_game.other_core_exports', return_value=[]):
            self.convert(first, core='vamiga')
        self.inventory = self.scanned()
        side = self.reconvert('Game AV', 'Game', roms={'Game': first})
        self.assertEqual((side.errors, self.games()), ([], {'Game AV': 'chips'}))
        self.said('it is not made again')

    def test_two_copies_chosen_together_are_both_made(self):
        self.copy('Lotus for Tom')
        self.inventory = self.scanned()
        side = self.reconvert('Game', 'Lotus for Tom')
        self.assertEqual((side.errors, self.games()), ([], {'Game': 'chips', 'Lotus for Tom': 'chips'}))

    def test_reconvert_on_automatic_keeps_every_copy(self):
        self.copy('Lotus for Tom')
        self.inventory = self.scanned()
        self.reconvert('Game', core=None)
        self.assertEqual(self.games(), {'Game': 'vamiga', 'Lotus for Tom': 'vamiga'})

    def test_the_question_is_about_the_copies_of_the_same_core_only(self):
        item, = batch.identify_all(self.rom)
        self.copy('Lotus for Tom')
        rows = self.scanned().snapshot()
        named = lambda core: machine_cores.apply_default({'amiga_core': core} if core else {})
        for core, asked in (('chips', []), ('vamiga', ['Lotus for Tom' + EXT]), (None, ['Lotus for Tom' + EXT])):
            with self.subTest(core=core):
                found, _ = player_copies.offered([item], self.machine.output, rows, options=named(core))
                self.assertEqual([Path(copy['path']).name for copy in found], asked)
                game = next(row for row in rows if Path(row.executable) == self.exe())
                found, _ = player_copies.beside([game], rows, options=named(core))
                self.assertEqual([Path(copy['path']).name for copies in found.values() for copy in copies], asked)
        self.refusal = 'needs a Kickstart'
        found, _ = player_copies.offered([item], self.machine.output, rows, options=named('chips'))
        self.assertEqual([Path(copy['path']).name for copy in found], ['Lotus for Tom' + EXT], 'that core makes none: as today')


class AnyMachine(unittest.TestCase):
    """The rule is the cores' (machine_cores), never one machine's."""

    def test_what_names_a_core(self):
        from retrorecomp.one_version import named_core
        for system in ('sms', 'gg', 'amiga', 'a1200', 'cd32', 'cdtv'):
            for core in machine_cores.offered(system):
                options = machine_cores.apply_default({machine_cores.option_name(system): core.id})
                self.assertEqual(named_core(system, options), core)
            self.assertIsNone(named_core(system, machine_cores.apply_default({})), 'Automatic')
            self.assertIsNone(named_core(system, {}), 'nothing said')
        self.assertEqual(named_core('sms', machine_cores.apply_default({'backend': 'functions'})).id, 'functions', 'the former switch')
        self.assertIsNone(named_core('md', {'md_core': 'x'}))
        with patch('retrorecomp.knowledge.recipe_directory', return_value=Path('x')):
            self.assertIsNone(named_core('amiga', {'amiga_core': 'chips'}), 'a match\'s recipe removes nothing')

    def test_another_machine_with_two_cores(self):
        from tests.test_player_copies import Scratch
        case = Scratch()
        case.setUp()
        self.addCleanup(case.doCleanups)
        item = case.item()
        with patch('retrorecomp.game_removal.trash_available', return_value=False):
            case.convert([item], **machine_cores.apply_default({'sms_core': 'banked'}))
            (case.console / ('Sonic for Tom' + EXT)).write_bytes((case.console / ('Sonic' + EXT)).read_bytes())
            case.convert([item], **machine_cores.apply_default({'sms_core': 'functions'}))
        self.assertEqual(case.names(), {'Sonic'})
        self.assertTrue([line for line in case.log if line.startswith('Sonic: the RR-Banked version was replaced by the Functions one.')], case.log)


if __name__ == '__main__':
    unittest.main()
