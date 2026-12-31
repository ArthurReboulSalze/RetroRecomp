"""« Automatic », the first row of a machine's « Core », and « Reconvert with… » on one game (Arthur, 29 December 2026): the same rules for every machine
with several cores (machine_cores), the PlayStation's core in development included once it is offered. No ROM, no window, no sound, no conversion."""
from dataclasses import replace
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from retrorecomp import machine_cores, reconvert_run
from retrorecomp.compiled_games import Game
from retrorecomp.gui_common import run_options
from retrorecomp.i18n import tr
from retrorecomp.machine_cores import AUTOMATIC, REVISION, UNCHOSEN
from tests import test_take_back_safety as safety
from tests.test_default_core import BatchCase
from tests.test_machine_cores import command_line


def setUpModule():
    """The PlayStation's second core as it is while it is developer only, whatever its switch says and on both systems: these are the rules of any core. Where one is offered, a test says so."""
    beetle, second = machine_cores.CORES['psx']
    closed = patch.dict(machine_cores.CORES, {'psx': (beetle, replace(second, developer_only=True))})
    closed.start()
    unittest.addModuleCleanup(closed.stop)


def english(key, **values):
    return tr(key, 'en', **values)


def core(system, name):
    return next(core for core in machine_cores.cores(system) if core.id == name)


def everything_offered():
    """The installation of a developer: the PlayStation's second core too."""
    return patch('retrorecomp.psxr_engine.offered', return_value=True)


class SavedTests(unittest.TestCase):
    """What the options a player already has mean: a core named stays named, the one every save wrote becomes « Automatic »."""

    def shown(self, system, saved):
        return machine_cores.shown_choice(system, saved)

    def test_an_older_file(self):
        rev = {'coverage_default_revision': 2}
        for saved, sms in (({}, AUTOMATIC), ({'sms_core': 'banked'}, AUTOMATIC), ({'sms_core': 'functions'}, 'functions'), ({'sms_core': 'gone'}, AUTOMATIC),
                           ({**rev, 'backend': 'banked', 'sms_core': 'banked'}, AUTOMATIC),
                           ({**rev, 'backend': 'functions'}, 'functions'),                              # the box of before 1.15.2, unticked
                           ({**rev, 'backend': 'functions', 'sms_core': 'banked'}, 'banked')):          # and RR-Banked named since
            with self.subTest(saved=saved):
                self.assertEqual(self.shown('sms', saved), sms)
        with everything_offered():
            self.assertEqual(self.shown('psx', {'psx_core': 'beetle'}), AUTOMATIC)
            self.assertEqual(self.shown('psx', {'psx_core': 'psxrecomp'}), 'psxrecomp')
        for system in ('amiga', 'a1200'):
            for name in ('vamiga', 'chips'):
                self.assertEqual(self.shown(system, {f'{system}_core': name}), name, 'named by the player: kept')

    def test_a_file_saved_since(self):
        for system, name in (('sms', 'banked'), ('sms', 'functions'), ('amiga', 'vamiga'), ('amiga', 'chips')):
            self.assertEqual(self.shown(system, {REVISION: 1, f'{system}_core': name}), name, 'whichever it is, it was named')
        saved = {REVISION: 1, 'coverage_default_revision': 2, 'backend': 'functions', 'sms_core': None}
        self.assertEqual(self.shown('sms', saved), AUTOMATIC, 'the former box says nothing any more')
        self.assertEqual(machine_cores.former_backend(saved), 'banked')

    def test_reading_twice_changes_nothing(self):
        for saved in ({'sms_core': 'banked'}, {'sms_core': 'gone', 'amiga_core': 'gone'}, {'coverage_default_revision': 2, 'backend': 'functions', 'gg_core': 'banked'}):
            once = machine_cores.usable(saved)
            self.assertIs(machine_cores.usable(once), once)

    def test_a_run(self):
        """Every machine left on « Automatic » says so to the batch, with its default core; a machine whose core was named does not."""
        with everything_offered():
            options = run_options({'psx_core': None, 'sms_core': 'functions'})
            self.assertEqual({system: options[f'{system}_core'] for system in machine_cores.CORES},
                             {'sms': 'functions', 'gg': 'banked', 'psx': 'beetle', 'amiga': 'chips', 'a1200': 'chips', 'cd32': 'vamiga', 'cdtv': 'vamiga'})
            self.assertEqual(options[UNCHOSEN], ('gg', 'psx', 'amiga', 'a1200', 'cd32', 'cdtv'))
        self.assertNotIn('psx_core', run_options({}), 'one core offered here')
        self.assertIsNone(machine_cores.apply_default({'psx_core': AUTOMATIC})['psx_core'])

    def test_the_request_of_a_new_game_is_the_one_of_before(self):
        for system in ('sms', 'gg', 'psx'):
            with everything_offered():
                automatic, named = dict(run_options({})), {}
                automatic.pop(UNCHOSEN)
                self.assertEqual(machine_cores.resolve(system, automatic), machine_cores.resolve(system, named))
                self.assertNotIn(f'{system}_core', automatic)


class KeptTests(BatchCase):
    """« Convert all » under « Automatic » never switches a game's core (the Amiga's own cases: test_default_core.py)."""

    def test_a_game_asked_with_another_core_keeps_it_afterwards(self):
        for saved, made_with, expected in (({}, 'vamiga', 'vamiga'), ({}, 'chips', 'chips'), ({'amiga_core': 'chips'}, 'vamiga', 'chips')):
            self.assertEqual(self.conversion(run_options(saved), {'core': made_with}).core.id, expected)

    def test_every_machine(self):
        with everything_offered():
            for system in machine_cores.CORES:
                for each in machine_cores.offered(system):
                    self.assertEqual(machine_cores.made_with(system, {'core': each.id}), each)
                    options = machine_cores.choose(run_options({}), system, each.id)
                    self.assertNotIn(system, options[UNCHOSEN])
                    self.assertEqual(machine_cores.resolve(system, dict(options)), each)


class OfferTests(unittest.TestCase):
    def test_the_other_cores_that_can_make_the_game(self):
        chips, vamiga = core('amiga', 'chips'), core('amiga', 'vamiga')
        self.assertEqual(machine_cores.offers('amiga', vamiga, lambda core: ''), (chips,))
        self.assertEqual(machine_cores.offers('amiga', chips, lambda core: ''), (vamiga,))
        self.assertEqual(machine_cores.offers('amiga', vamiga, lambda core: 'needs a Kickstart' if core == chips else ''), ())
        self.assertEqual(machine_cores.offers('amiga', None, lambda core: ''), (), 'made with a core that is gone')
        self.assertEqual(machine_cores.offers('md', None, lambda core: ''), ())

    def test_one_row_each_with_more_than_two(self):
        third = machine_cores.Core('third', 'RR-Third')
        with patch.dict(machine_cores.CORES, {'sms': machine_cores.SEGA8 + (third,)}):
            self.assertEqual([core.id for core in machine_cores.offers('sms', third, lambda core: '')], ['banked', 'functions'])

    def test_a_core_in_development_is_nothing_to_a_player_and_opens_with_its_flag(self):
        beetle, second = machine_cores.PLAYSTATION
        with patch('retrorecomp.psxr_engine.offered', return_value=False):
            self.assertEqual(machine_cores.offers('psx', beetle, lambda core: ''), ())
        opened = replace(second, developer_only=False, available='')
        with patch.dict(machine_cores.CORES, {'psx': (beetle, opened)}):
            self.assertEqual(machine_cores.offers('psx', beetle, lambda core: ''), (opened,))
            self.assertEqual(run_options({})['psx_core'], 'beetle')
            self.assertIn('psx', run_options({})[UNCHOSEN])

    def test_a_core_some_systems_do_not_have_is_not_offered_there(self):
        here = replace(machine_cores.AMIGA[1], available=f'{__name__}:never')
        with patch.dict(machine_cores.CORES, {'amiga': (machine_cores.AMIGA[0], here)}):
            self.assertEqual(machine_cores.offered('amiga'), machine_cores.AMIGA[:1])
            self.assertEqual(machine_cores.default('amiga').id, 'vamiga')
            self.assertIsNone(machine_cores.usable({'amiga_core': 'chips'})['amiga_core'])


    def test_a_core_asked_for_where_it_is_not_says_why(self):
        beetle, second = machine_cores.PLAYSTATION
        said = replace(second, available=f'{__name__}:never', unavailable=f'{__name__}:reason')
        for opened in (replace(said, developer_only=False), said):
            with self.subTest(opened.developer_only), patch.dict(machine_cores.CORES, {'psx': (beetle, opened)}):
                told = not opened.developer_only                    # nobody is told of a core in development
                self.assertEqual(machine_cores.offered('psx'), (beetle,))
                self.assertIsNone(machine_cores.option_key(SimpleNamespace(id='psx')), 'one core left: no « Core » on the page')
                code, err, options = command_line(['convert', 'game', '--core', 'PSXRecomp'], systems=('psx',))
                self.assertEqual((code, options, reason() in err), (2, None, told), err)
                with self.assertRaises(ValueError) as refused:
                    machine_cores.chosen('psx', {'psx_core': 'psxrecomp'})
                self.assertEqual(str(refused.exception) == reason(), told)


    def test_the_playstation_s_record_the_day_its_flag_falls(self):
        """The record as it is, the flag aside: the row and its card, none for a light gun game, and the reason where the core cannot be built."""
        beetle, second = machine_cores.PLAYSTATION
        opened = replace(second, developer_only=False)
        menu = MenuTests('test_the_rows')
        menu.setUp()
        self.addCleanup(menu.doCleanups)
        with patch.dict(machine_cores.CORES, {'psx': (beetle, opened)}):
            with patch('retrorecomp.psxr_engine.unavailable', return_value=''):
                for gun, rows in (('', 1), ('is played with a light gun', 0)):
                    menu.games._refusals.clear()
                    with self.subTest(gun=gun), patch('retrorecomp.psxr_conversion.refusal', return_value=gun):
                        self.assertEqual(len(menu.cores('psx', {'core': 'beetle'})), rows)
            with patch('retrorecomp.psxr_engine.unavailable', return_value='On Windows only for now.'):
                self.assertEqual((machine_cores.offered('psx'), run_options({}).get('psx_core')), ((beetle,), None))
                code, err, options = command_line(['convert', 'game', '--core', 'psxrecomp'], systems=('psx',))
                self.assertEqual((code, options, 'On Windows only for now.' in err), (2, None, True), err)


def never():
    return False


def reason():
    return 'This core is built on Windows only.'


class WordsTests(unittest.TestCase):
    """The approved words (Human exanges/machine/rr-chips/6-core-by-default-texts.png), each said only where it is true."""

    def test_the_tooltip(self):
        amiga = ('Automatic: a new game gets RR-Chips, a game you have keeps its core. RR-Chips: our own chips, by Lorenzo Castelletta. '
                 'vAmiga: every game. If you choose one, your games are made again with it.')
        self.assertEqual({machine_cores.hint_words(system, english) for system in ('amiga', 'a1200')}, {amiga})
        self.assertEqual(machine_cores.hint_words('psx', english), 'Automatic: a new game gets Beetle PSX, a game you have keeps its core. '
                                                                   'If you choose one, your games are made again with it.')
        self.assertIn("gets RR-Banked, a game you have keeps its core. RR-Banked: code from every ROM bank, quick states. Functions: mstan's original",
                      machine_cores.hint_words('gg', english))
        self.assertNotIn('。 ', machine_cores.hint_words('sms', lambda key, **values: tr(key, 'ja', **values)))

    def test_the_card(self):
        said = lambda system, now, to, **more: machine_cores.change_words(core(system, now), core(system, to), english, **more)
        match = 'For a match over the network, both players need the same core.'
        for system in ('amiga', 'a1200'):       # amiga_two_cores.h: the same saves, quick states apart, each sets the other's session aside
            kept = '\n\nYour saves stay. Each core keeps its own quick states. The last session starts anew.'
            self.assertEqual(said(system, 'chips', 'vamiga'), f'The game is made again with vAmiga. {match}{kept}')
            self.assertEqual(said(system, 'vamiga', 'chips'), f'The game is made again with RR-Chips, our own chips. {match}{kept}')
        for system in ('cd32', 'cdtv'):         # the same, and no match on these two
            self.assertEqual(said(system, 'chips', 'vamiga', match=False), f'The game is made again with vAmiga.{kept}')
            self.assertEqual(said(system, 'vamiga', 'chips', match=False), f'The game is made again with RR-Chips, our own chips.{kept}')
        for system in ('sms', 'gg'):            # one save file; the banked engine alone has quick states
            self.assertEqual(said(system, 'banked', 'functions'), f'The game is made again with Functions. {match}\n\nYour saves stay. Functions has no quick states.')
            self.assertEqual(said(system, 'functions', 'banked'), f'The game is made again with RR-Banked. {match}\n\nYour saves stay.')
        # the PlayStation's second core makes no game while it is developer only; the day it does: a memory card each
        self.assertEqual(said('psx', 'beetle', 'psxrecomp'), 'PSXRecomp is in development: the game is measured, none is made, and yours stays as it is.')
        beetle, second = machine_cores.PLAYSTATION
        with patch.dict(machine_cores.CORES, {'psx': (beetle, replace(second, developer_only=False, carry_saves=''))}):
            for now, to, name in (('beetle', 'psxrecomp', 'PSXRecomp'), ('psxrecomp', 'beetle', 'Beetle PSX')):
                self.assertEqual(said('psx', now, to), f'The game is made again with {name}. {match}\n\nEach core keeps its own saves and quick states.')
        # its cards are copied across once, when the core that takes over has none (Core.carry_saves, on its record): said both ways
        carrying = replace(second, developer_only=False)
        self.assertTrue(carrying.carry_saves)
        with patch.dict(machine_cores.CORES, {'psx': (beetle, carrying)}):
            for now, to, name in (('beetle', 'psxrecomp', 'PSXRecomp'), ('psxrecomp', 'beetle', 'Beetle PSX')):
                self.assertEqual(said('psx', now, to).partition('\n\n')[2], f'If {name} has no saves for this game yet, yours are copied to it. '
                                                                            'Each core keeps its own saves and quick states.')
        self.assertNotIn('match', said('amiga', 'chips', 'vamiga', match=False))

    def test_what_the_card_says_is_what_the_games_do(self):
        root = Path(__file__).resolve().parents[1]
        text = lambda path: (root / path).read_text(encoding='utf-8')
        self.assertIn('"psxrecomp\\\\saves"', text('native/psxr_machine/psxr_main.c'), 'its card is apart: Core.own_saves')
        self.assertIn('4096, "saves"', text('native/psx_machine/psx_main.c'))
        self.assertIn('"supported": banked', text('retrorecomp/sega8_conversion.py'), 'Core.quick_states')
        self.assertIn('RR_AMIGA_OTHER_STATE_FILE="quick.rrstate"', text('native/amiga_chips/session/CMakeLists.txt'), 'Core.own_session')
        self.assertIn('STATE_FILE[] = "-rr-chips.rrstate"', text('native/amiga_cd32/cd32_game.cpp'), 'Core.own_session')

    def test_no_string_names_a_core(self):
        from retrorecomp.interface_strings.strings_options import STRINGS
        names = {machine_cores.short_name(each) for cores in machine_cores.CORES.values() for each in cores}
        ours = {key: words for key, words in STRINGS.items() if key.startswith(('option_core', 'core_')) or key == 'reconvert_with'}
        self.assertGreater(len(ours), 20)
        self.assertEqual([key for key, words in ours.items() if any(name in text for name in names for text in words)], [])


class MenuTests(unittest.TestCase):
    """What the right click of a game brings (ui_bridge_games.other_cores)."""

    def setUp(self):
        from retrorecomp import ui_bridge_games
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root, self.games = Path(folder.name), ui_bridge_games
        self.source = self.root / 'Game.lha'
        self.source.write_bytes(b'x')
        ui_bridge_games._refusals.clear()
        self.addCleanup(ui_bridge_games._refusals.clear)

    def cores(self, system, report, refusal='', **more):
        path = self.root / 'conversion-report.json'
        path.write_text(json.dumps(report), encoding='utf-8')
        (self.root / 'Game.exe').write_bytes(b'MZ')
        game = Game(str(self.root / 'Game.exe'), system, 'a' * 64, 'Game', str(path), source=str(self.source), **more)
        item = SimpleNamespace(error='', sha256='a' * 64, variant='')
        with patch('retrorecomp.batch.identify', return_value=item), patch('retrorecomp.amiga_chips_game.refusal', return_value=refusal) as self.asked:
            return self.games.GamesServices.other_cores(SimpleNamespace(tr=english), game)

    def test_the_rows(self):
        row, = self.cores('amiga', {'core': 'chips'})
        self.assertEqual((row['id'], row['name'], row['experimental']), ('vamiga', 'vAmiga', False))
        self.assertTrue(row['words'].startswith('The game is made again with vAmiga. For a match'))
        row, = self.cores('amiga', {'version': '1.15.6'})             # a game of before the cores
        self.assertEqual((row['id'], row['experimental']), ('chips', False))
        self.assertEqual(self.cores('sms', {'core': 'banked'})[0]['experimental'], True)
        self.assertEqual(self.cores('md', {}), [])
        self.assertEqual(self.cores('psx', {}), [], 'one core for a player')
        with everything_offered():
            self.assertEqual([(row['name'], row['experimental']) for row in self.cores('psx', {})], [('PSXRecomp', True)])
        self.assertEqual(self.cores('amiga', {'core': 'gone'}), [])
        self.assertEqual(self.cores('amiga', {'core': 'chips'}, target='android-arm64'), [], 'not converted here')

    def test_the_report_s_word_when_the_original_is_away(self):
        """Its last conversion was asked of that core, which could not make it: no row, until the original says otherwise."""
        settings = {'amiga_core': 'chips'}
        with patch('retrorecomp.amiga_chips_game.refusal', return_value='needs a Kickstart'):
            said = machine_cores.for_game('amiga', settings, self.source)[1]
        self.assertTrue(said)
        self.assertEqual(len(self.cores('amiga', {'core': 'vamiga', 'core_instead': said})), 1, 'the original is there, and refuses nothing now')
        self.games._refusals.clear()
        self.source.unlink()
        self.assertEqual(self.cores('amiga', {'core': 'vamiga', 'core_instead': said}), [])
        self.assertEqual(len(self.cores('amiga', {'core': 'vamiga', 'core_instead': 'Another core cannot run this game: it'})), 1)

    def test_a_drive_that_sleeps_has_one_reader(self):
        import threading
        free, reading = threading.Event(), []
        self.addCleanup(free.set)
        def asleep(path):
            reading.append(threading.current_thread())
            return free.wait(20)
        game = Game(str(self.root / 'Game.exe'), 'amiga', 'a' * 64, 'Game', source=str(self.source))
        ask = lambda: self.games.refused_in_time(core('amiga', 'chips'), game)
        item = SimpleNamespace(error='', sha256='a' * 64, variant='')
        with patch.object(self.games, 'REFUSAL_WAIT', 0.02), patch.object(Path, 'is_file', asleep), \
                patch('retrorecomp.batch.identify', return_value=item), patch('retrorecomp.amiga_chips_game.refusal', return_value='needs a Kickstart'):
            self.assertEqual([ask() for _ in range(5)], [''] * 5)
            self.assertEqual(len(reading), 1, 'five clicks, one reader')
            free.set()
            reading[0].join(20)
            self.assertEqual(ask(), 'needs a Kickstart', 'and its answer serves the next one')
            self.assertEqual((len(reading), self.games._refusal_readers), (1, {}))

    def test_one_archive_made_for_two_machines_is_read_for_each(self):
        """While the first is being read, the other machine's question waits for a reader of its own, and has its own answer."""
        import threading
        free, reading = threading.Event(), []
        self.addCleanup(free.set)
        def asleep(path):
            reading.append(threading.current_thread())
            return len(reading) > 1 or free.wait(20)
        games = {system: Game(str(self.root / f'{system}.exe'), system, 'a' * 64, 'Game', source=str(self.source)) for system in ('amiga', 'a1200')}
        item = SimpleNamespace(error='', sha256='a' * 64, variant='')
        said = lambda system, path, variant: f'is refused on {system}'
        with patch.object(Path, 'is_file', asleep), patch('retrorecomp.batch.identify', return_value=item), patch('retrorecomp.amiga_chips_game.refusal', side_effect=said):
            with patch.object(self.games, 'REFUSAL_WAIT', 0.02):
                self.assertEqual(self.games.refused_in_time(core('amiga', 'chips'), games['amiga']), '')
            with patch.object(self.games, 'REFUSAL_WAIT', 20):
                self.assertEqual(self.games.refused_in_time(core('a1200', 'chips'), games['a1200']), 'is refused on a1200')
                free.set()
                self.assertEqual(self.games.refused_in_time(core('amiga', 'chips'), games['amiga']), 'is refused on amiga')
        self.assertEqual(self.games._refusal_readers, {})

    def test_a_reader_that_cannot_start_is_tried_again(self):
        game = Game(str(self.root / 'Game.exe'), 'amiga', 'a' * 64, 'Game', source=str(self.source))
        report = {'core_instead': 'RR-Chips cannot run this game: it needs a Kickstart.'}
        with patch('threading.Thread.start', side_effect=RuntimeError("can't start new thread")), patch('retrorecomp.game_logs.record_failure'):
            self.assertEqual(self.games.refused_in_time(core('amiga', 'chips'), game, report), report['core_instead'])
        item = SimpleNamespace(error='', sha256='a' * 64, variant='')
        with patch('retrorecomp.batch.identify', return_value=item), patch('retrorecomp.amiga_chips_game.refusal', return_value='needs a disk drive'):
            self.assertEqual(self.games.refused_in_time(core('amiga', 'chips'), game, report), 'needs a disk drive')

    def test_a_game_the_core_refuses_has_no_row_and_is_asked_once(self):
        self.assertEqual(self.cores('amiga', {'core': 'vamiga'}, refusal='needs a Kickstart'), [])
        self.assertEqual(self.asked.call_count, 1)
        self.assertEqual(self.cores('amiga', {'core': 'vamiga'}), [])
        self.assertEqual(self.asked.call_count, 0)

    def test_an_original_that_cannot_be_read_holds_nothing(self):
        """The row is there, and the reconversion asks again once it has the original."""
        self.source.unlink()
        self.assertEqual(len(self.cores('amiga', {'core': 'vamiga'})), 1)
        self.source.write_bytes(b'x')
        import threading
        import time
        free = threading.Event()
        self.addCleanup(free.set)
        with patch.object(self.games, 'REFUSAL_WAIT', 0.05), patch.object(Path, 'is_file', lambda path: free.wait(20) if path == self.source else True):
            began = time.monotonic()
            game = Game(str(self.root / 'Game.exe'), 'amiga', 'b' * 64, 'Game', source=str(self.source))
            self.assertEqual(self.games.refused_in_time(core('amiga', 'chips'), game), '')
            self.assertLess(time.monotonic() - began, 10)
            free.set()
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-core-refusal':
                    thread.join(20)                 # it reads the original to its end: the scratch folder goes after it


class RecordAloneTests(unittest.TestCase):
    """The standing rule (Arthur, 29 December 2026): a machine that gains a second core has « Automatic », « Reconvert with… » and the card from its
    record in `machine_cores.CORES`, with no code of its own, in the window or anywhere."""
    PAIR = (machine_cores.Core('first', 'RR-First'),
            machine_cores.Core('second', 'Second (someone)', status='experimental', origin='someone', own_saves=True, quick_states=False))
    TIP = ('Automatic: a new game gets RR-First, a game you have keeps its core. If you choose one, your games are made again with it.')
    CARD = ('The game is made again with Second. For a match over the network, both players need the same core.\n\n'
            'Each core keeps its own saves. Second has no quick states.')

    def test_every_machine_of_one_core(self):
        """Each machine there is today, as if it gained the pair: what the converter hands the window."""
        from retrorecomp.gui_common import PROFILES
        from retrorecomp.ui_bridge_games import GamesServices
        from retrorecomp.ui_bridge_options import OptionsServices
        alone = [profile for profile in PROFILES if not machine_cores.cores(profile.id)]
        self.assertGreater(len(alone), 30)
        with tempfile.TemporaryDirectory() as folder:
            report = Path(folder) / 'conversion-report.json'
            report.write_text('{"version": "1.15.6"}', encoding='utf-8')      # a game of before the second core
            for profile in alone:
                name, game = f'{profile.id}_core', Game(str(Path(folder) / 'Game.exe'), profile.id, 'a' * 64, 'Game', str(report))
                with self.subTest(profile.id), patch.dict(machine_cores.CORES, {profile.id: self.PAIR}):
                    page = OptionsServices.machine_page(SimpleNamespace(tr=english, language='en'), profile, {}, ())
                    entry, = [entry for entry in page['options'] if entry['name'] == name]
                    self.assertEqual([(choice['value'], choice['text']) for choice in entry['choices']],
                                     [('automatic', 'Automatic · recommended'), ('first', 'RR-First'), ('second', 'Second (someone) · experimental')])
                    self.assertEqual((entry['tip'], entry['top'], entry['label']), (self.TIP, True, 'option_core'))
                    self.assertEqual(machine_cores.shown_choice(profile.id, {}), AUTOMATIC)
                    options = run_options({})
                    self.assertEqual((options[name], profile.id in options[UNCHOSEN]), ('first', True))
                    row, = GamesServices.other_cores(SimpleNamespace(tr=english), game)
                    words = self.CARD if profile.netplay_session else self.CARD.replace(' For a match over the network, both players need the same core.', '')
                    self.assertEqual(row, {'id': 'second', 'name': 'Second', 'experimental': True, 'words': words})

    def test_through_the_window_s_requests(self):
        """The same as the window asks it: the page, a core named, « Automatic » again, and the core a reconversion is given."""
        from retrorecomp import ui_bridge_games
        from retrorecomp.paths import load_preferences, save_preferences
        from tests.test_ui_bridge import Conversation
        self.addCleanup(save_preferences, load_preferences())
        with tempfile.TemporaryDirectory() as games, patch.dict(machine_cores.CORES, {'nes': self.PAIR}):
            window = Conversation()
            self.addCleanup(window.close)
            window.ask('preferences', values={'output': games, 'custom_output': True, 'language': 'en'})
            answer = window.ask('options')
            page, = [machine for machine in answer['machines'] if machine['id'] == 'nes']
            self.assertIn('nes_core', [entry['name'] for entry in page['options']])
            self.assertEqual(answer['values']['nes_core'], 'automatic')
            for shown, kept in (('second', 'second'), ('first', 'first'), ('automatic', None)):
                self.assertNotIn('error', window.ask('save_options', values={**answer['values'], 'nes_core': shown}))
                self.assertEqual((load_preferences()['nes_core'], window.ask('options')['values']['nes_core']), (kept, shown))
            game = Game(str(Path(games) / 'Game.exe'), 'nes', 'a' * 64, 'Game')
            with patch.object(ui_bridge_games.GamesServices, 'chosen_games', return_value=[game]), \
                    patch.object(ui_bridge_games.GamesServices, 'lookup_thread') as looked:
                self.assertTrue(window.ask('reconvert', keys=['x'], core='second')['started'])
                self.assertEqual(looked.call_args.args[1]['core'], 'second')
                window.ask('lookup_cancel')
                self.assertIn('error', window.ask('reconvert', keys=['x'], core='third'))

    def test_the_command_line(self):
        with patch.dict(machine_cores.CORES, {'nes': self.PAIR}):
            for argv, name, unchosen in (((), 'first', True), (('--core', 'Second'), 'second', False), (('--nes-core', 'automatic'), 'first', True)):
                code, err, options = command_line(['convert', 'game', *argv], systems=('nes',))
                self.assertEqual((code, options['nes_core'], 'nes' in options[UNCHOSEN]), (0, name, unchosen), err)

    def test_the_window_names_no_core(self):
        """Its sources, the tests and the pictures left out: a core named there would be a case the next one does not have."""
        import re
        names = {word for cores in machine_cores.CORES.values() for core in cores for word in (core.id, machine_cores.short_name(core))}
        found = []
        for path in sorted((Path(__file__).resolve().parents[1] / 'gui/src').glob('*.rs')):
            if path.name in ('core_scenes.rs', 'credits.rs') or path.name.endswith('_tests.rs'):
                continue
            code = path.read_text(encoding='utf-8').split('#[cfg(test)]\nmod tests')[0]
            code = re.sub(r'^\s*//.*$', '', code, flags=re.M)
            found += [(path.name, text) for text in re.findall(r'"([^"\\\n]*)"', code) if text in names]
        self.assertEqual(found, [])


class ReconvertTests(safety.Failures):
    """« Reconvert with… » on one game: its core whatever Options say, and nothing at all when that core cannot make it."""
    CORES = (machine_cores.Core('one', 'RR-One'), machine_cores.Core('two', 'RR-Two', refusal=f'{__name__}:refused'))

    def go(self, source, options, name='two', no=''):
        got = []

        def convert(*arguments, **_):
            got.append(arguments[-1])
            return {'status': 'measured', 'message': ''}
        side = reconvert_run.ReconvertSide(self.window, None)
        item = SimpleNamespace(error='', sha256=safety.IDENTITY, key='alpha', title='Alpha', system='sys16', standard_override=None, cover=None, variant='')
        with patch.dict(machine_cores.CORES, {'sys16': self.CORES}), patch.object(reconvert_run, 'identify', return_value=item), \
                patch(f'{__name__}.why', no), patch('retrorecomp.batch._convert_in_budget', side_effect=convert), patch('retrorecomp.game_details.Cards'), \
                patch('retrorecomp.rom_from_export.write', return_value=self.root / 'taken.zip'):
            (self.root / 'taken.zip').write_bytes(b'rebuilt')
            for _, _, work in side.tasks([(self.game(), source)], options, 1, {}, False, name):
                work()
        return side, got

    def test_it_wins_over_options_and_automatic(self):
        for options in ({'sys16_core': 'one'}, {'sys16_core': 'one', UNCHOSEN: ('sms', 'sys16')}):
            _, (given,) = self.go(self.root / 'x.zip', options)
            self.assertEqual((given['sys16_core'], 'sys16' in given.get(UNCHOSEN, ())), ('two', False))
        _, (given,) = self.go(self.root / 'x.zip', {'sys16_core': 'one', UNCHOSEN: ('sys16',)}, name=None)
        self.assertEqual((given['sys16_core'], given[UNCHOSEN]), ('one', ('sys16',)))

    def test_the_original_asked_for_afterwards_is_converted_with_that_core_and_level(self):
        """The export could not give its original back, so the player is asked for it: the whole way, to the core and the level (« Go further ») the last
        conversion is given."""
        import threading
        from retrorecomp import rom_from_export
        from retrorecomp.ui_bridge_games import GamesServices
        from retrorecomp.reconvert_run import reconvert_options
        for name, level in (('two', None), (None, 'thorough'), (None, None)):
            with self.subTest(name, level=level):
                begun, options = [], reconvert_options({'use_shared_base': False}, level)[0]
                host = SimpleNamespace(looking_up=False, lookup=None, lookup_cancel=threading.Event(), originals_asked=[], originals_lock=threading.Lock(),
                                       channel=SimpleNamespace(event=lambda *_, **__: None), saved={}, line=None, deferred_reconversions=[],
                                       log=lambda *_: None, log_tr=lambda *_, **__: None, saved_rom_folder=lambda system: '')
                host.lookup_thread = lambda work, state: work()
                host.set_preferences = host.saved.update
                host.begin_reconvert = lambda chosen, level=None, asked=None, core=None: begun.append((core, level)) or True
                for method in ('next_original', 'locate_missing', 'end_lookup', 'start_deferred', 'ask_original', 'op_lookup_answer'):
                    setattr(host, method, getattr(GamesServices, method).__get__(host))
                self.window.ask_original = host.ask_original
                side = reconvert_run.ReconvertSide(self.window, None)
                with patch.dict(machine_cores.CORES, {'sys16': self.CORES}), patch('retrorecomp.rom_from_export.write', side_effect=OSError('unreadable')):
                    for _, _, work in side.tasks([(self.game(), rom_from_export.Embedded())], options, 1, {}, False, name):
                        work()
                self.assertEqual(host.lookup['asking'], 'sys16')
                with patch('retrorecomp.rom_sources.RomSources.resolve', side_effect=lambda games, *_, **__: [(game, self.root / 'found.zip') for game in games]):
                    host.op_lookup_answer(folder=str(self.root))
                self.assertEqual(begun, [(name, level)])

    def test_a_game_the_core_cannot_make_stays_as_it_is(self):
        from retrorecomp import rom_from_export, take_back_marks
        for source in (self.root / 'x.zip', rom_from_export.Embedded()):
            side, got = self.go(source, {}, no='needs a disk drive')
            self.assertEqual((got, side.counts['failed'], side.errors), ([], 1, ['Alpha : RR-Two ne peut pas faire ce jeu, il reste comme il est.']))
            self.assertEqual((self.exe.read_bytes(), self.report.read_bytes()), self.before)
            self.assertEqual((self.asked, take_back_marks.marked('sys16', safety.IDENTITY)), ([], False), 'its original is good')


# the inherited cases are test_take_back_safety's own
for _name in [name for name in dir(safety.Failures) if name.startswith('test_')]:
    setattr(ReconvertTests, _name, None)

why = ''


def refused(system, path, variant):
    return why


class CommandLineTests(unittest.TestCase):
    def test_automatic(self):
        for flag, system in (('--core', 'amiga'), ('--amiga-core', 'amiga'), ('--core', 'sms'), ('--sms-core', 'sms')):
            for command in ('convert', 'batch'):
                for word in ('automatic', 'Automatic'):
                    saved = {REVISION: 1, 'amiga_core': 'vamiga', 'sms_core': 'functions'}
                    code, err, options = command_line([command, 'game', flag, word], saved, (system,))
                    self.assertEqual((code, options[f'{system}_core'], system in options[UNCHOSEN]), (0, machine_cores.default(system).id, True), err)
        code, err, options = command_line(['batch', 'game', '--core', 'automatic'], {'amiga_core': 'vamiga'}, ('md', 'amiga'))
        self.assertEqual((code, options['amiga_core']), (0, 'chips'), err)
        self.assertIn('left aside for Mega Drive', err)

    def test_where_it_says_nothing(self):
        for argv, systems in ((['convert', 'game', '--core', 'automatic'], ('md',)), (['convert', 'game', '--core', 'automatic'], ('psx',)),
                              (['convert', 'game', '--core', 'automatic', '--backend', 'banked'], ('sms',)),
                              (['convert', 'game', '--sms-core', 'automatic', '--backend', 'functions'], ('sms',)),
                              (['batch', 'game', '--gg-core', 'automatic', '--backend', 'functions'], ('sms', 'gg'))):
            code, err, options = command_line(argv, systems=systems)
            self.assertEqual((code, options), (2, None), err)

        code, err, options = command_line(['convert', 'game', '--amiga-core', 'automatic', '--backend', 'functions'], systems=('amiga', 'sms'))
        self.assertEqual((code, options['amiga_core'], options['sms_core']), (0, 'chips', 'functions'), err)     # --backend says nothing to the Amiga

    def test_the_commands_of_the_page_are_accepted(self):
        import re
        page = (Path(__file__).resolve().parents[1] / 'docs/COMMAND_LINE.md').read_text(encoding='utf-8')
        paragraph = page[page.index('**Cores.**'):]
        paragraph = paragraph[:paragraph.index('\n\n')]
        written = re.findall(r'`((?:convert|batch) GAME [^`]*)`', paragraph)
        self.assertTrue(written)
        for command in written:
            code, err, options = command_line(command.replace('GAME', 'game').replace('NAME', 'vamiga').split(), systems=('amiga',))
            self.assertEqual((code, options and options['amiga_core']), (0, 'vamiga'), command + err)

    def test_a_mode_names_its_machines_core_only(self):
        code, err, options = command_line(['batch', 'game', '--backend', 'banked'], {'amiga_core': 'vamiga'}, ('sms', 'amiga'))
        self.assertEqual((code, options['sms_core'], options['amiga_core']), (0, 'banked', 'vamiga'), err)
        self.assertFalse({'sms', 'amiga'} & set(options.get(UNCHOSEN, ())))

    def test_the_former_box_still_speaks_before_the_new_page_is_saved(self):
        saved = {'coverage_default_revision': 2, 'backend': 'functions'}
        for more, name, chosen in (({}, 'functions', True), ({REVISION: 1}, 'banked', False)):
            code, err, options = command_line(['convert', 'game'], {**saved, **more}, ('sms',))
            self.assertEqual((code, machine_cores.resolve('sms', dict(options)).id, 'sms' not in options.get(UNCHOSEN, ())), (0, name, chosen), err)


if __name__ == '__main__':
    unittest.main()
