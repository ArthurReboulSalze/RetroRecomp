"""A game's earlier exports (retrorecomp/earlier_exports.py): a PlayStation game converted one exe per disc before 1.15.7, met again as one
game. Synthetic folders, reports and cards only: no disc, no conversion."""
from pathlib import Path
from types import SimpleNamespace
from unittest import mock
import json
import os
import tempfile
import unittest

from retrorecomp import earlier_exports, game_names, game_removal, psx_cards
from retrorecomp.batch import BatchItem, _OutputNames, _replacing
from retrorecomp.earlier_exports import Earlier
from tests.test_psx_cards import card_with, save

EXE = '.exe' if os.name == 'nt' else ''
D1, D2, GAME = '1' * 64, '2' * 64, 'a' * 64


def names_for(folder: Path, owners: dict) -> _OutputNames:
    """An _OutputNames of `folder` whose exes are `owners` ({name: identity}), without reading reports."""
    names = _OutputNames.__new__(_OutputNames)
    names.output, names.reports, names.sources, names.reserved = folder, {}, {}, {}
    names.owners = {name.casefold(): {identity} for name, identity in owners.items()}
    names.original = [(folder / name, identity) for name, identity in owners.items()]
    names.existing = {name.casefold() for name in owners}
    return names


class ReserveTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.folder, ignore_errors=True))
        self.owners = {f'Command & Conquer{EXE}': D1, f'Command & Conquer (2){EXE}': D2}
        self.item = BatchItem(Path('C&C.m3u'), 'Command & Conquer', 'psx', GAME, earlier=(D1, D2))

    def test_keep_both_gives_the_game_a_name_of_its_own(self):
        target, previous = names_for(self.folder, self.owners).reserve(self.item)
        self.assertEqual((target.name, previous), (f'Command & Conquer (3){EXE}', []))

    def test_replace_takes_disc_one_s_name(self):
        first = Earlier(1, D1, self.folder / f'Command & Conquer{EXE}')
        target, previous = names_for(self.folder, self.owners).reserve(self.item, None, first)
        self.assertEqual((target.name, previous), (f'Command & Conquer{EXE}', []))

    def test_replace_never_moves_the_game_s_own_export(self):
        owners = {**self.owners, f'Command & Conquer (3){EXE}': GAME}
        first = Earlier(1, D1, self.folder / f'Command & Conquer{EXE}')
        target, _ = names_for(self.folder, owners).reserve(self.item, None, first)
        self.assertEqual(target.name, f'Command & Conquer (3){EXE}')

    def test_replace_keeps_an_export_that_is_not_ours(self):
        first = Earlier(1, D1, self.folder / f'Command & Conquer{EXE}')
        said = []
        item = BatchItem(Path('C&C.m3u'), 'Command & Conquer', 'psx', GAME, earlier=(D1, D2), replace_earlier=True)
        with mock.patch.object(earlier_exports, 'found', return_value=[first]), \
                mock.patch.object(earlier_exports, 'why_kept', return_value="not a converter's own export (x)"):
            self.assertIsNone(_replacing(item, self.folder, said.append))
        self.assertIn("(not a converter's own export (x)): the new game keeps its own name", said[0])
        with mock.patch.object(earlier_exports, 'found', return_value=[first]), \
                mock.patch.object(earlier_exports, 'why_kept', return_value=None):
            self.assertEqual(_replacing(item, self.folder, said.append), first)
            item.replace_earlier = False
            self.assertIsNone(_replacing(item, self.folder, said.append))


class RemovalTests(unittest.TestCase):
    def parts(self):
        return [Earlier(1, D1, Path('one' + EXE)), Earlier(2, D2, Path('two' + EXE))]

    def test_remove_deletes_each_game_through_game_removal_and_keeps_the_saves(self):
        plan = game_removal.Plan(None, files=[Path('exe'), Path('report')], saves=[Path('saves')], trash=True)
        with mock.patch.object(earlier_exports, '_plan', return_value=plan), mock.patch.object(game_removal, 'delete') as delete:
            outcome = earlier_exports.remove(self.parts(), [Path('.')])
        self.assertEqual((outcome.removed, outcome.kept, outcome.final), ([Path('one' + EXE), Path('two' + EXE)], [], []))
        self.assertEqual(delete.call_args_list, [mock.call(plan, with_saves=False)] * 2)      # one per game, never the saves

    def test_without_a_recycle_bin_remove_deletes_for_good(self):
        # the question said so first (delete_game_final); no Recycle Bin size or setting is read (Arthur, 21 December 2026)
        plan = game_removal.Plan(None, files=[Path('x')], trash=False)
        with mock.patch.object(earlier_exports, '_plan', return_value=plan), mock.patch.object(game_removal, 'delete') as delete:
            outcome = earlier_exports.remove(self.parts(), [Path('.')])
        self.assertEqual(outcome.final, outcome.removed)
        self.assertEqual(delete.call_count, 2)

    def test_replace_removes_disc_one_with_or_without_a_recycle_bin(self):
        # the player asked for it to be replaced: on a network or removable drive it is deleted for good (Arthur, 21 December 2026)
        for trash in (True, False):
            plan = game_removal.Plan(None, files=[Path('x')], trash=trash)
            with mock.patch.object(earlier_exports, '_plan', return_value=plan), mock.patch.object(game_removal, 'delete') as delete:
                self.assertTrue(earlier_exports.replaceable(self.parts()[0], [Path('.')]))
                self.assertIsNone(earlier_exports.retire(self.parts()[0], [Path('.')]))
            delete.assert_called_once_with(plan, with_saves=False)
        plan = game_removal.Plan(None, files=[Path('x')], trash=True)
        with mock.patch.object(earlier_exports, '_plan', return_value=plan), \
                mock.patch.object(game_removal, 'delete', side_effect=OSError('in use')):
            self.assertEqual(earlier_exports.retire(self.parts()[0], [Path('.')]), 'in use')

    def test_a_file_in_use_stays_and_the_others_go(self):
        plan = game_removal.Plan(None, files=[Path('x')], trash=True)
        with mock.patch.object(earlier_exports, '_plan', return_value=plan), \
                mock.patch.object(game_removal, 'delete', side_effect=[OSError('in use'), None]):
            outcome = earlier_exports.remove(self.parts(), [Path('.')])
        self.assertEqual((outcome.removed, outcome.kept), ([Path('two' + EXE)], [Path('one' + EXE)]))
        self.assertEqual(outcome.reason, 'one' + EXE + ': in use')

    def test_an_export_that_is_not_ours_stays(self):
        with mock.patch.object(earlier_exports, '_plan', side_effect=game_removal.Refused('no')):
            outcome = earlier_exports.remove(self.parts(), [Path('.')])
        self.assertEqual((outcome.removed, outcome.kept), ([], [Path('one' + EXE), Path('two' + EXE)]))
        self.assertIn("not a converter's own export", earlier_exports.retire(self.parts()[0], [Path('.')]))

    def test_a_record_comes_back_as_it_went(self):
        part = Earlier(2, D2, Path('two' + EXE), Path('r.json'), trash=False)
        self.assertEqual(Earlier.of(part.record()), part)
        self.assertTrue(Earlier.of({'disc': 1, 'identity': D1, 'executable': 'one'}).trash)      # a record without it: a Recycle Bin
        self.assertIsNone(Earlier.of({'disc': 'x'}))

    def test_the_machine_is_asked_once_per_row(self):
        item = BatchItem(Path('g.m3u'), 'G', 'psx', GAME)
        system = SimpleNamespace(earlier_games=mock.Mock(return_value=(D1, D2)))
        self.assertEqual(earlier_exports.identities(system, item), (D1, D2))
        self.assertEqual(earlier_exports.identities(system, item), (D1, D2))
        system.earlier_games.assert_called_once()
        self.assertEqual(earlier_exports.identities(SimpleNamespace(), BatchItem(Path('x'), 'x', 'nes', GAME)), ())


class ConversionTests(unittest.TestCase):
    def conversion(self, folder, target, earlier=(D1, D2)):
        from retrorecomp.batch import _Conversion
        said = []
        conversion = _Conversion.__new__(_Conversion)
        conversion.item = BatchItem(Path('C&C.m3u'), 'Command & Conquer', 'psx', GAME, earlier=earlier)
        conversion.game_output, conversion.target, conversion.emit, conversion.result = folder, target, said.append, {}
        conversion.system = SimpleNamespace()
        return conversion, said

    def test_replace_retires_disc_one_or_keeps_it_under_another_name(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
        first = Earlier(1, D1, folder / f'Command & Conquer{EXE}')
        first.executable.write_bytes(b'old')
        conversion, said = self.conversion(folder, first.executable)
        with mock.patch.object(earlier_exports, 'found', return_value=[first]), \
                mock.patch.object(earlier_exports, 'retire', return_value=None):
            conversion.take_over_earlier()
        self.assertEqual((conversion.target, conversion.earlier_taken), (first.executable, first))
        self.assertIn('went to the Recycle Bin; the game takes its name', said[0])
        final = Earlier(1, D1, first.executable, trash=False)                    # a network or removable drive
        conversion, said = self.conversion(folder, first.executable)
        with mock.patch.object(earlier_exports, 'found', return_value=[final]), \
                mock.patch.object(earlier_exports, 'retire', return_value=None):
            conversion.take_over_earlier()
        self.assertEqual((conversion.target, conversion.earlier_taken), (first.executable, final))
        self.assertIn('was deleted for good (no Recycle Bin on its drive); the game takes its name', said[0])
        conversion, said = self.conversion(folder, first.executable)
        with mock.patch.object(earlier_exports, 'found', return_value=[first]), \
                mock.patch.object(earlier_exports, 'retire', return_value='a file in use'):
            conversion.take_over_earlier()
        self.assertIn('(a file in use)', said[0])
        self.assertEqual((conversion.target.name, conversion.earlier_taken), (f'Command & Conquer (2){EXE}', None))
        self.assertEqual(first.executable.read_bytes(), b'old')

    def test_the_disc_exes_left_are_named_in_the_result(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
        parts = [Earlier(1, D1, folder / f'Command & Conquer{EXE}'), Earlier(2, D2, folder / f'Command & Conquer (2){EXE}')]
        conversion, said = self.conversion(folder, folder / f'Command & Conquer (3){EXE}')
        conversion.earlier_taken = None
        with mock.patch.object(earlier_exports, 'found', return_value=parts), \
                mock.patch.object(earlier_exports, 'carry_saves', return_value=['card line']) as carry:
            conversion.earlier_left()
        self.assertEqual([part['disc'] for part in conversion.result['earlier']], [1, 2])
        self.assertEqual(carry.call_args.args[4], parts)
        self.assertEqual(said[0], 'Command & Conquer: card line')
        # « Replace » took disc 1: its card still comes first (the new card's base)
        conversion, _ = self.conversion(folder, folder / f'Command & Conquer{EXE}')
        conversion.earlier_taken = parts[0]
        with mock.patch.object(earlier_exports, 'found', return_value=parts[1:]), \
                mock.patch.object(earlier_exports, 'carry_saves', return_value=[]) as carry:
            conversion.earlier_left()
        self.assertEqual([part.disc for part in carry.call_args.args[4]], [1, 2])
        self.assertEqual(conversion.result['earlier_replaced'], parts[0].executable.name)
        conversion, _ = self.conversion(folder, folder / 'x', earlier=())
        conversion.earlier_left()
        self.assertEqual(conversion.result, {})


class BridgeTests(unittest.TestCase):
    def test_remove_takes_the_disc_exes_of_the_converted_rows(self):
        from retrorecomp.ui_bridge_earlier import EarlierServices
        one = [Earlier(1, D1, Path('a' + EXE)), Earlier(2, D2, Path('b' + EXE))]
        two = [Earlier(2, '3' * 64, Path('c' + EXE))]
        said = []
        bridge = SimpleNamespace(saved={}, log=said.append,
                                 items={'r1': BatchItem(Path('x.m3u'), 'X', 'psx', GAME), 'r2': BatchItem(Path('y.m3u'), 'Y', 'psx', 'b' * 64),
                                        'r3': BatchItem(Path('z.m3u'), 'Z', 'psx', 'c' * 64)},
                                 results={'r1': {'status': 'success', 'earlier': [part.record() for part in one]},
                                          'r2': {'status': 'success', 'earlier': [part.record() for part in two]},
                                          'r3': {'status': 'error', 'earlier': [Earlier(1, D1, Path('z' + EXE)).record()]}})
        outcome = earlier_exports.Removal([one[0].executable, two[0].executable], [one[1].executable], final=[two[0].executable],
                                          reason='b: in use')
        with mock.patch('retrorecomp.ui_bridge.conversion_preferences', return_value={'output': 'C:/Games'}), \
                mock.patch.object(earlier_exports, 'remove', return_value=outcome) as remove:
            answer = EarlierServices.op_remove_earlier(bridge, ['r1', 'r2', 'r3'])
        remove.assert_called_once()
        self.assertEqual(remove.call_args.args[0], one + two)                  # never a failed row's
        self.assertEqual(answer, {'removed': ['a' + EXE, 'c' + EXE], 'kept': ['b' + EXE]})
        self.assertEqual([part['disc'] for part in bridge.results['r1']['earlier']], [2])
        self.assertEqual(bridge.results['r2']['earlier'], [])
        self.assertIn('Exes made one per disc kept: b: in use.', said)
        self.assertTrue(any(line.startswith('a' + EXE + ' went to the Recycle Bin') for line in said))
        self.assertTrue(any(line.startswith('c' + EXE + ' was deleted for good') for line in said))


class CardTests(unittest.TestCase):
    def test_the_new_card_is_made_once_from_the_disc_exes_cards(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
        saves = folder / 'datas' / 'saves'
        saves.mkdir(parents=True)
        (saves / f'Command & Conquer-{D1[:12]}.mcr').write_bytes(card_with(save('GDI', 1, 1)))
        (saves / f'Command & Conquer-{D2[:12]}.mcr').write_bytes(card_with(save('NOD', 1, 7)))
        lines = psx_cards.carry(folder, 'Command & Conquer', GAME, [D1, D2])
        target = psx_cards.card_file(folder, 'Command & Conquer', GAME)
        self.assertEqual(target.name, f'Command & Conquer-{GAME[:12]}.mcr')
        self.assertEqual(sorted(s.name for s in psx_cards.saves(target.read_bytes())), ['GDI', 'NOD'])
        self.assertIn('2 save(s)', lines[0])
        # never twice, never over the game's own card; the disc cards are left as they were
        before = target.read_bytes()
        (saves / f'Command & Conquer-{D2[:12]}.mcr').write_bytes(card_with(save('NEW', 1, 9)))
        self.assertEqual(psx_cards.carry(folder, 'Command & Conquer', GAME, [D1, D2]), [])
        self.assertEqual(target.read_bytes(), before)
        self.assertTrue((saves / f'Command & Conquer-{D1[:12]}.mcr').is_file())

    def test_no_disc_card_no_new_card(self):
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
        self.assertEqual(psx_cards.carry(folder, 'G', GAME, [D1]), [])
        self.assertFalse(psx_cards.card_file(folder, 'G', GAME).exists())


def listed(folder, key, title, identity, rom):
    report = folder / f'{key}.json'
    report.write_text(json.dumps({'rom': rom}), encoding='utf-8')
    return SimpleNamespace(key=key, title=title, system='psx', identity=identity, report=str(report), executable=str(folder / key))


class ListTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(self.folder, ignore_errors=True))
        self.whole = listed(self.folder, 'g', 'Command & Conquer', GAME, {'sha256': GAME, 'disc_games': [D1, D2]})
        self.one = listed(self.folder, 'd1', 'Command & Conquer', D1, {'sha256': D1, 'name': 'C&C (Disc 1).cue'})
        self.two = listed(self.folder, 'd2', 'Command & Conquer', D2, {'sha256': D2, 'name': 'C&C (Disc 2).cue'})

    def test_a_disc_alone_beside_its_whole_game_says_which_disc(self):
        shown = game_names.shown_titles([self.whole, self.one, self.two], {})
        self.assertEqual(shown, {'g': 'Command & Conquer', 'd1': 'Command & Conquer (Disc 1 of 2)',
                                 'd2': 'Command & Conquer (Disc 2 of 2)'})

    def test_without_the_whole_game_nothing_changes(self):
        self.assertEqual(game_names.disc_tags([self.one, self.two]), {})

    def test_a_given_name_keeps_the_disc(self):
        shown = game_names.shown_titles([self.whole, self.two], {game_names.key('psx', D2): 'Nod'})
        self.assertEqual(shown['d2'], 'Nod (Disc 2 of 2)')


class LobbyTests(unittest.TestCase):
    def library(self, entries):
        from retrorecomp.netplay.lobby_check import LocalLibrary
        library = LocalLibrary(SimpleNamespace(snapshot=lambda: entries))
        library._read = lambda entry: json.loads(Path(entry.report).read_text(encoding='utf-8'))
        return library

    def game(self, rom, title='Command & Conquer'):
        from retrorecomp.netplay import control
        zero = bytes(32)
        return control.Game(control.MODE_FULL, 3, 2, 'psx', (1, 15, 7), bytes.fromhex(rom), zero, zero, zero, zero, title)

    def test_the_whole_game_here_and_one_disc_there_is_another_version(self):
        from retrorecomp.netplay import control
        from retrorecomp.netplay.lobby_check import R_SCHEMA
        folder = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: __import__('shutil').rmtree(folder, ignore_errors=True))
        whole = listed(folder, 'g', 'Command & Conquer', GAME, {'sha256': GAME, 'disc_games': [D1, D2]})
        one = listed(folder, 'd1', 'Command & Conquer', D1, {'sha256': D1, 'name': 'C&C (France) (Disc 1).cue'})
        with mock.patch('retrorecomp.netplay.lobby_check.LocalLibrary.candidates', return_value=[]), \
                mock.patch('retrorecomp.netplay.lobby_check.LocalLibrary.unreported', return_value=[]):
            answer = self.library([whole]).check(self.game(D2))
            self.assertEqual((answer.status, answer.reasons, answer.found, answer.entry), (control.CHECK_OTHER, R_SCHEMA, None, None))
            self.assertEqual(self.library([one]).check(self.game(GAME)).status, control.CHECK_OTHER)
            self.assertEqual(self.library([one]).check(self.game(GAME, 'Red Alert')).status, control.CHECK_MISSING)
            self.assertEqual(self.library([]).check(self.game(GAME)).status, control.CHECK_MISSING)


if __name__ == '__main__':
    unittest.main()
