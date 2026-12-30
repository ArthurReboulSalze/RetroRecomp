"""The Android versions kept on the computer: what a phone is shown of them, and what the window's requests do; no phone, no ROM and no
compiler. The transfer itself is in test_phone_link.py."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import android_build, android_copies, android_kit, phone_link, queue_state
from retrorecomp.batch import BatchItem
from retrorecomp.compiled_games import Game
from retrorecomp.core import StopRequested
from tests.bridge_host import bridge, events

NES = 'Nintendo NES'


def dump(letter):
    return letter * 64


def key(letter):
    return f'nes:{dump(letter)}'


class Kept(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.copies = android_copies.Copies(self.root / 'datas/android')

    def made(self, letter, title='Duck Hunt', converted=None, contract=1, mark='m', data=b'', beside=''):
        """What android_build leaves: a folder with the game, its card and its cover."""
        folder = self.root / 'build/phone'
        folder.mkdir(parents=True)
        name = android_build.file_name(title)
        (folder / name).write_bytes(b'\x7fELF' + data)
        (folder / 'card.json').write_text(json.dumps({'system': 'nes', 'identity': dump(letter), 'title': title, 'file': name, 'console': NES, 'made': mark, 'contract': contract, 'beside': beside,
                                                      'sha256': f'{letter}{mark}', 'converted': converted or int(time.time() * 1000)}), encoding='utf-8')
        (folder / 'cover.png').write_bytes(b'png')
        return folder

    def put(self, letter, **card):
        return self.copies.put(self.made(letter, **card))


class FolderTests(Kept):
    def test_a_copy_is_kept_and_the_next_one_takes_its_place(self):
        one = self.put('a')
        self.assertEqual((one.key, one.file, one.folder.name, one.size > 0), (key('a'), 'Duck Hunt', 'nes-' + 'a' * 12, True))
        two = self.put('a', mark='n')
        self.assertEqual((self.copies.get(key('a')), two.made, [path.name for path in self.copies.folder.iterdir()]), (two, 'n', [two.folder.name]))
        self.assertEqual(android_copies.Copies(self.copies.folder).all(), {key('a'): two})

    def test_what_is_not_whole_is_no_copy_and_replaces_none(self):
        one, broken = self.put('a'), self.made('a')
        (broken / 'Duck Hunt').unlink()
        with self.assertRaises(RuntimeError):
            self.copies.put(broken)
        self.assertEqual(self.copies.get(key('a')), one)

    def test_a_folder_windows_holds_loses_no_copy(self):
        from retrorecomp import anvil
        one, real = self.put('a'), anvil._rename_retrying

        def held(source, target, *seconds):
            if source.name.endswith('.new'):
                raise PermissionError('in use')
            real(source, target, *seconds)
        fresh = self.made('a', mark='n')
        with patch.object(anvil, '_rename_retrying', held), self.assertRaises(PermissionError):
            self.copies.put(fresh)
        self.assertEqual((self.copies.get(key('a')), (one.folder / 'Duck Hunt').is_file()), (one, True))

    def test_a_converter_closed_in_the_middle_loses_no_copy(self):
        one = self.put('a')
        os.replace(one.folder, one.folder.with_name(one.folder.name + '.old'))
        one.folder.with_name('nes-bbbbbbbbbbbb.new').mkdir()
        again = android_copies.Copies(self.copies.folder)
        self.assertEqual(list(again.all()), [key('a')])
        self.assertEqual([path.name for path in self.copies.folder.iterdir()], [one.folder.name])

    def test_a_copy_that_is_being_sent_is_replaced_after(self):
        self.put('a')
        fresh, order = self.made('a', mark='n'), []
        with self.copies.reading(key('a')) as copy:
            thread = threading.Thread(target=lambda: (self.copies.put(fresh), order.append('put')))
            thread.start()
            time.sleep(0.2)
            order.append((copy.folder / 'Duck Hunt').is_file())
        thread.join(5)
        self.assertEqual((order, self.copies.get(key('a')).made), ([True, 'put'], 'n'))

    def test_removed_here_it_is_no_more(self):
        for letter in 'abc':
            self.put(letter, title=letter)
        self.assertGreater(self.copies.remove({key('a')}), 0)
        self.assertEqual(list(self.copies.all()), [key('b'), key('c')])
        self.copies.remove()
        self.assertEqual((self.copies.all(), list(self.copies.folder.iterdir())), ({}, []))


class RowTests(Kept):
    """The list a phone is given."""

    def game(self, letter, title):
        return {'key': key(letter), 'system': 'nes', 'identity': dump(letter), 'console': NES, 'file': title, 'title': title, 'ready': True, 'made': 'now'}

    def test_what_is_here_comes_first_and_says_which_version_it_is(self):
        self.put('c', title='C', converted=7)
        self.put('d', title='D', converted=8, contract=2)       # its PC game is not in the collection any more
        rows = self.copies.rows([self.game('a', 'A'), self.game('b', 'B'), self.game('c', 'C')])
        self.assertEqual([(row['title'], row['size'] > 0, row['sha256'], row['converted'], row['contract'], row['made']) for row in rows],
                         [('C', True, 'cm', 7, 1, 'now'), ('D', True, 'dm', 8, 2, 'm'), ('A', False, '', 0, android_build.CONTRACT, 'now'), ('B', False, '', 0, android_build.CONTRACT, 'now')])

    def test_two_games_of_one_name_are_two_games(self):
        self.assertEqual([(row['identity'][0], row['file']) for row in self.copies.rows([self.game('b', 'Sonic'), self.game('a', 'Sonic')])], [('a', 'Sonic'), ('b', 'Sonic (2)')])
        self.put('b', title='Sonic')                # ready: first in the list, under the name it had
        self.assertEqual([(row['identity'][0], row['file']) for row in self.copies.rows([self.game('b', 'Sonic'), self.game('a', 'Sonic')])], [('b', 'Sonic (2)'), ('a', 'Sonic')])


class Line:
    """The window's line of conversions: runs what it is given when told to."""
    batch_side = reconvert_side = None

    def __init__(self):
        self.tasks, self.held = [], {0}             # `held`: the rows it has not finished

    def pending_rows(self):
        return self.held

    def add_tasks(self, tasks):
        self.tasks += tasks
        return True

    def run(self):
        while self.tasks:
            self.tasks.pop(0)[2]()


class BridgeTests(Kept):
    def setUp(self):
        super().setUp()
        for target in (patch.object(android_kit, 'available', return_value=True), patch.object(android_kit, 'installed', return_value=True), patch.object(phone_link, 'known', return_value=[]),
                       patch.object(android_build, 'made', side_effect=lambda system, report, kept=None: report.get('mark', 'm')), patch.object(android_build, 'clean')):
            target.start()
            self.addCleanup(target.stop)
        self.line = Line()
        self.games = {}
        self.owner = bridge(line=self.line, joinable=lambda: True, cleaning=False, counts=Mock(), cancel=threading.Event(), items={}, log_tr=Mock(), phone_watch=Mock(),
                            compiled_inventory=SimpleNamespace(snapshot=lambda: list(self.games.values()), gun_games=lambda games: set()))
        self.owner.phone_setup()
        self.owner.phone_copies = self.copies
        self.owner.active, self.owner.running = ['r1'], set()
        self.owner.chosen_games = lambda keys: [self.games[one] for one in keys]
        self.owner.phone_make_now = self.make
        self.fails = None

    def game(self, letter, system='nes'):
        exe = self.root / f'{letter}.exe'
        exe.write_bytes(b'MZ')
        self.games[letter] = Game(str(exe), system, dump(letter), letter.upper())
        return self.games[letter]

    def make(self, game, progress=None):
        if self.fails:
            raise self.fails
        self.put(game.identity[0], title=game.title)

    def convert(self, *letters):
        answer = self.owner.op_phone_convert(list(letters))
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-phone-line':
                thread.join(5)
        return answer

    def states(self):
        return {row['title']: row['state'] for row in self.owner.op_phone()['games']}

    def test_games_are_made_and_kept(self):
        for letter in 'ab':
            self.game(letter)
        self.game('z', 'amiga')
        self.assertEqual(self.convert('a', 'b', 'z'), {'asked': 2, 'ready': 0, 'skipped': 1})
        self.assertEqual((self.states(), self.owner.op_phone()['ready']), ({'A': 'waiting', 'B': 'waiting'}, 0))
        self.assertEqual(self.convert('a')['asked'], 0)         # asked for twice: made once
        self.assertEqual(len(self.line.tasks), 2)
        self.line.run()
        self.assertEqual((self.states(), self.owner.op_phone()['ready'], self.owner.op_phone()['size'] > 0), ({}, 2, True))
        self.assertEqual((self.convert('a'), self.line.tasks), ({'asked': 0, 'ready': 1, 'skipped': 0}, []))         # its version here is up to date

    def test_a_game_that_cannot_be_made_says_why_and_stop_says_nothing(self):
        self.game('a')
        for self.fails, state in ((RuntimeError('no original'), {'A': 'failed'}), (StopRequested('stop'), {}), (phone_link.Stopped('stop'), {})):
            with self.subTest(type(self.fails)):
                self.convert('a')
                self.line.run()
                self.assertEqual((self.states(), self.owner.op_phone()['ready']), (state, 0))

    def test_the_line_that_ends_takes_what_it_did_not_begin(self):
        self.game('a')
        self.convert('a')
        self.owner.phone_line_over(object())
        self.assertEqual(self.states(), {'A': 'waiting'})
        self.owner.phone_line_over(self.line)
        self.assertEqual(self.states(), {})

    def test_the_cross(self):
        self.game('a')
        self.game('b')
        self.convert('a', 'b')
        self.assertEqual([row['title'] for row in self.owner.op_phone_drop(key('a'))['games']], ['B'])
        self.line.run()
        self.assertEqual((list(self.copies.all()), self.states()), ([key('b')], {}))
        for state, left in (('failed', {}), ('there', {}), ('making', {'A': 'making'}), ('sending', {'A': 'sending'})):
            self.owner.phone_ask_set(key('a'), 'A', 'nes', state)
            self.owner.op_phone_drop(key('a'))
            self.assertEqual(self.states(), left)

    def test_the_cross_of_a_row_that_waits_takes_its_choice_too(self):
        item = self.row()
        self.owner.op_row_android(['r1'])
        self.owner.phone_rows_asked(['r1'])
        self.owner.android_also(item)               # the line has taken it already
        self.owner.op_phone_drop(key('a'))
        self.assertEqual((item.also_for, self.states()), ((), {}))
        item.also_build({}, None)
        self.assertEqual((self.copies.all(), self.states()), ({}, {}))
        self.owner.op_row_android(['r1'])
        self.owner.phone_ask_set(key('a'), 'A', 'nes', 'failed')
        self.owner.op_phone_drop(key('a'))
        self.assertEqual(item.also_for, ('android',), 'it only leaves the card')

    def test_the_switch_is_off_at_first_turned_on_by_a_number_and_remembered(self):
        self.assertFalse(self.owner.op_phone()['serving'])
        phone = phone_link.Phone('p', 'Galaxy', 'w', '192.0.2.7')
        with patch.object(phone_link, 'search', return_value=[phone]), patch.object(phone_link, 'keep'), patch.object(phone_link.Link, 'pair', return_value=phone):
            self.owner.op_phone_pair('482915007')
        self.assertEqual((self.owner.op_phone()['serving'], self.owner.saved), (True, {'phone_serving': True}))
        visit = self.owner.phone_served['p'] = threading.Event()
        self.assertFalse(self.owner.op_phone_serve(False)['serving'])
        self.assertTrue(visit.is_set(), 'what is on its way ends')

    def test_off_no_question_on_the_network(self):
        del self.owner.phone_watch
        with patch.object(phone_link, 'known', return_value=[phone_link.Phone('p', 'Galaxy', 'w', '192.0.2.7')]), patch.object(phone_link, 'search', return_value=[]) as search, patch('retrorecomp.ui_bridge_phone.EVERY', 0.02):
            self.owner.phone_watch()
            self.assertIsNone(self.owner.phone_thread)
            for _ in range(3):
                self.owner.op_phone_serve(True)
                thread = self.owner.phone_thread
                for _ in range(200):
                    if search.called:
                        break
                    time.sleep(0.01)
                self.owner.op_phone_serve(False)
                thread.join(5)
                self.assertIsNone(self.owner.phone_thread)
                self.assertTrue(search.called)
                search.reset_mock()

    def test_the_window_is_told_and_not_at_each_byte(self):
        for share in range(50):
            self.owner.phone_ask_set(key('a'), 'A', 'nes', 'sending', share=share / 50)
        self.owner.phone_timer.join(5)
        told = events(self.owner, 'phone')
        self.assertEqual((len(told), told[0]['games'][0]['share'], told[0]['serving']), (1, 0.98, False))

    def test_the_copies_are_counted_and_removed(self):
        self.game('a')
        for letter in 'ab':
            self.put(letter, title=letter)
        said = self.owner.op_phone_copies()
        self.assertEqual((said['count'], said['alone'], said['size'] > 0, [(row['key'], row['alone']) for row in said['copies']]), (2, 1, True, [(key('a'), False), (key('b'), True)]))
        self.assertEqual(self.owner.op_phone_copies_remove(alone=True)['ready'], 1)
        self.assertEqual(self.owner.op_phone_copies_remove(['a'])['ready'], 0)
        self.put('c')
        self.assertGreater(self.owner.op_phone_copies_remove(copies=[key('c')])['freed'], 0)
        self.assertEqual(self.copies.all(), {})

    def test_a_version_is_older_once_the_pc_game_was_made_again_with_something_else(self):
        game = self.game('a')
        game.report = str(self.root / 'report.json')

        def report(host, when=0):
            Path(game.report).write_text(json.dumps({'export_receipt': {'game': 'g', 'host': host, 'request': str(when)}, 'when': 'x' * when}), encoding='utf-8')
        report('h')
        self.put('a', beside=android_build.beside(self.owner.phone_report(game)))
        self.assertEqual(self.owner.phone_games(), {game.key: 'ready'})
        report('h', 3)                              # converted again, the same
        self.assertEqual(self.owner.phone_games(), {game.key: 'ready'})
        report('h2')
        self.assertEqual((self.owner.phone_games(), self.owner.op_phone_copies()['copies'][0]['older']), ({game.key: 'older'}, True))
        self.put('a', beside=android_build.beside(self.owner.phone_report(game)))         # made again, to the same bytes
        self.assertEqual(self.owner.phone_games(), {game.key: 'ready'})

    def test_both_lists_are_told_what_changed_and_no_more(self):
        game, item = self.game('a'), self.row()
        told = lambda name: [event['rows'] for event in events(self.owner, name)]
        self.owner.phone_tell()
        self.assertEqual((told('games_android'), told('rows_android')), ([], []))
        self.owner.op_row_android(['r1'])
        self.owner.phone_ask_set(key('a'), 'A', 'nes', 'failed', why='no room')
        self.owner.phone_tell()
        self.assertEqual(told('rows_android'), [{'r1': {'android': True, 'android_state': 'failed', 'android_why': 'no room'}}])
        self.owner.phone_ask_end(key('a'))
        self.put('a')
        self.owner.phone_tell()
        self.owner.phone_tell()
        self.assertEqual((told('games_android'), told('rows_android')[1:]), ([{game.key: 'ready'}], [{'r1': {'android': True, 'android_state': 'ready'}}]))
        self.copies.remove()
        item.also_for = ()
        self.owner.phone_tell()
        self.assertEqual((told('games_android')[1:], told('rows_android')[2:]), ([{game.key: ''}], [{'r1': {}}]))

    # --- « PC and Android »

    def row(self, letter='a', system='nes', name='r1'):
        item = self.owner.items[name] = BatchItem(self.root / 'a.nes', letter.upper(), system, dump(letter))
        return item

    def test_the_choice_is_kept_with_the_row(self):
        item = self.row()
        self.owner.op_row_android(['r1', 'gone'])
        self.assertEqual((item.also_for, queue_state.queue_row(item)['also_for']), (('android',), ['android']))
        queue_state.save_queue(self.root / 'queue.json', [queue_state.queue_row(item), {**queue_state.queue_row(item), 'also_for': ['toaster', 3]}])
        self.assertEqual([row.get('also_for') for row in queue_state.saved_queue(self.root / 'queue.json')], [['android'], None])
        self.owner.op_row_android(['r1'], False)
        self.assertNotIn('also_for', queue_state.queue_row(item))
        other = self.row(system='amiga')
        self.owner.op_row_android(['r1'])
        self.assertEqual(other.also_for, ())

    def test_an_interrupted_run_keeps_the_choice(self):
        item = self.row()
        item.also_for = ('android',)
        queue_state.BatchJournal.create(self.root / 'runs', [item], self.root).close()
        runs = queue_state.recover(self.root / 'runs')
        self.addCleanup(runs.close)
        self.assertEqual([one.also_for for one in runs.pending_items()], [('android',)])

    def beside(self, item, built=None):
        """The end of a conversion: its hook, with the PC's game already in place."""
        self.owner.android_also(item)
        with patch('retrorecomp.compiled_games.game_from_report', return_value=self.game(item.sha256[0])), \
                patch.object(android_build, 'make_beside', side_effect=built or (lambda game, report, title, **more: SimpleNamespace(folder=self.made(game.identity[0], title=title)))) as make:
            item.also_build({'published_directory': str(self.root)}, self.root / 'report.json')
        return make

    def test_both_games_come_from_one_conversion(self):
        item = self.row()
        self.owner.android_also(item)
        self.assertIsNone(item.also_build)
        self.owner.op_row_android(['r1'])
        self.assertEqual(self.owner.phone_rows_asked(['r1']), {'r1': key('a')})
        self.assertEqual(self.states(), {'A': 'waiting'})
        self.beside(item).assert_called_once()
        self.assertEqual((self.states(), list(self.copies.all())), ({}, [key('a')]))

    def test_the_pc_game_is_good_whatever_happens_to_the_other(self):
        item = self.row()
        self.owner.op_row_android(['r1'])
        for error, state in ((RuntimeError('the linker'), {'A': 'failed'}), (StopRequested('stop'), {})):
            with self.subTest(error):
                self.owner.phone_rows_asked(['r1'])
                self.beside(item, Mock(side_effect=error))
                self.assertEqual(self.states(), state)
        self.assertEqual(self.copies.all(), {})

    def test_a_game_with_an_android_version_never_falls_behind_it(self):
        item = self.row()                           # converted again without the choice: a reconversion, or a row of the queue
        self.put('a', mark='old')
        self.beside(item)
        self.assertEqual(self.copies.get(key('a')).made, 'm')

    def test_a_row_whose_pc_game_was_up_to_date_gets_its_android_version(self):
        item, game = self.row(), self.game('a')
        self.owner.op_row_android(['r1'])
        self.owner.phone_rows_joined(self.owner.phone_rows_asked(['r1']), self.line)
        with patch('retrorecomp.compiled_games.game_from_report', return_value=game):
            for _ in range(2):                      # the second time it is there
                self.owner.android_after(item, {'status': 'current', 'report': 'r', 'executable': game.executable})
                for name in ('row', 'line'):
                    for thread in threading.enumerate():
                        if thread.name == 'retro-recomp-phone-' + name:
                            thread.join(5)
                self.line.run()
        self.assertEqual((self.states(), len(self.copies.all())), ({}, 1))
        self.copies.remove()
        self.owner.phone_rows_asked(['r1'])
        self.owner.android_after(item, {'status': 'error'})
        self.assertEqual(self.states(), {})

    def threads(self):
        for name in ('row', 'line'):
            for thread in threading.enumerate():
                if thread.name == 'retro-recomp-phone-' + name:
                    thread.join(5)

    def test_after_a_stop_nothing_is_begun_again(self):
        item = self.row()
        self.game('a')
        self.owner.op_row_android(['r1'])
        self.owner.phone_rows_asked(['r1'])
        self.owner.cancel.set()
        self.owner.android_after(item, {'status': 'success', 'report': 'r', 'executable': 'x'})
        self.threads()
        self.assertEqual((self.states(), self.line.tasks), ({}, []))

    def test_a_row_left_as_it_was_gets_its_android_version(self):
        item = self.row()                           # « overwrite » is off: no report comes with it
        self.game('a')
        self.owner.op_row_android(['r1'])
        self.owner.phone_rows_asked(['r1'])
        self.owner.android_after(item, {'status': 'existing', 'executable': 'x'})
        self.threads()
        self.line.run()
        self.assertEqual(list(self.copies.all()), [key('a')])

    def test_a_row_asked_again_waits_on_the_new_line(self):
        self.row()
        self.owner.op_row_android(['r1'])
        self.owner.phone_ask_set(key('a'), 'A', 'nes', 'failed', line=object())
        self.owner.phone_rows_joined(self.owner.phone_rows_asked(['r1']), self.line)
        self.owner.phone_line_over(self.line)
        self.assertEqual(self.states(), {})

    def test_a_row_the_line_does_not_hold_waits_for_nothing(self):
        self.row()                                  # finished in it already (« Convert all » during a run), or refused by it (a BIOS that is missing)
        self.owner.op_row_android(['r1'])
        for held, left in ((set(), {}), ({0}, {'A': 'waiting'})):
            self.line.held = held
            self.owner.phone_rows_joined(self.owner.phone_rows_asked(['r1']), self.line)
            self.assertEqual(self.states(), left)

    def test_convert_all_during_a_run_marks_no_row_the_line_has_finished(self):
        rows = {name: self.row(letter, name=name) for name, letter in (('r1', 'a'), ('r2', 'b'), ('r3', 'c'), ('r4', 'd'))}
        self.owner.op_row_android(['r4'])           # its own right-click stays
        self.owner.active, self.line.held = list(rows), {1}         # r1, r3 and r4 are finished, r2 waits
        self.owner.phone_ask_set(key('c'), 'C', 'nes', 'making')    # and the phone's game of r3 is made alone now
        self.owner.convert_rows, self.owner.copies_answered = Mock(return_value={}), Mock()
        self.owner.op_convert(list(rows), new_only=True, android=True)
        self.assertEqual([self.owner.phone_row(item).get('android', False) for item in rows.values()], [False, True, False, True])
        self.assertEqual(self.states(), {'B': 'waiting', 'C': 'making'})

    def test_a_refusal_leaves_nothing_waiting_while_another_line_runs(self):
        item = self.row()
        self.owner.active, self.line.held = ['another'], {0}
        self.owner.convert_rows, self.owner.copies_answered = Mock(side_effect=ValueError('no BIOS')), Mock()
        with self.assertRaises(ValueError):
            self.owner.op_convert(['r1'], android=True)
        self.assertEqual((self.states(), item.also_by_list), ({}, True))

    # --- « For »

    def test_pc_again_takes_the_list_s_mark_off_what_has_not_begun(self):
        rows = {name: self.row(letter, name=name) for name, letter in (('r1', 'a'), ('r2', 'b'), ('r3', 'c'))}
        self.owner.op_row_android(['r2'])           # its own right-click
        self.owner.active, self.line.held = list(rows), {0, 1, 2}
        self.owner.convert_rows, self.owner.copies_answered = Mock(return_value={}), Mock()
        self.owner.op_convert(list(rows), android=True)
        self.assertEqual(self.states(), {'A': 'waiting', 'B': 'waiting', 'C': 'waiting'})
        self.assertEqual([item.also_for for item in rows.values()], [(), ('android',), ()], 'the queue keeps the row\'s own choice only')
        for item in rows.values():
            self.owner.android_also(item)           # the line has taken them already
        self.owner.running = {'r3'}
        self.owner.op_preferences({'convert_android': False})
        self.assertEqual({name: self.owner.phone_row(item).get('android', False) for name, item in rows.items()}, {'r1': False, 'r2': True, 'r3': True})
        self.assertEqual(self.states(), {'B': 'waiting', 'C': 'waiting'})
        rows['r1'].also_build({}, None)             # nothing is made
        self.assertEqual(self.copies.all(), {})
        # the one that ran has ended: the list decides again
        self.owner.running = set()
        self.owner.android_after(rows['r3'], {'status': 'error'})
        self.assertFalse(self.owner.phone_wants(rows['r3']))
        self.owner.op_convert(list(rows))
        self.assertEqual([self.owner.phone_wants(item) for item in rows.values()], [False, True, False])

    def test_pc_again_leaves_what_compiled_games_asked_for(self):
        self.row()
        self.game('a')
        self.convert('a')
        self.owner.phone_list_marks(['r1'], True)
        self.owner.op_preferences({'convert_android': False})
        self.assertEqual(self.states(), {'A': 'waiting'})

    def test_both_chosen_during_a_run_is_for_the_rows_that_wait_in_it(self):
        rows = {name: self.row(letter, name=name) for name, letter in (('r1', 'a'), ('r2', 'b'), ('r3', 'c'))}
        self.owner.active, self.owner.running, self.line.held = ['r1', 'r2'], {'r1'}, {0, 1}
        self.owner.op_preferences({'convert_android': True})
        self.assertEqual([item.also_by_list for item in rows.values()], [False, True, False])
        self.assertEqual(self.states(), {'B': 'waiting'})

    def test_rows_no_line_took_wait_for_nothing(self):
        self.row()
        self.owner.op_row_android(['r1'])
        self.owner.phone_ask_set(key('b'), 'B', 'nes', 'making')        # a phone's own tick
        self.owner.phone_rows_joined(self.owner.phone_rows_asked(['r1']), None)
        self.assertEqual(self.states(), {'B': 'making'})

    # --- a visit

    def visit(self, during, contract=1):
        """The transfer replaced: what it is given by the window's side."""
        phone, stop = phone_link.Phone('A', 'Galaxy', 'w' * 32, '192.0.2.7'), threading.Event()
        self.owner.phone_served['A'] = stop

        class Transfer:
            def __init__(this, link, rows, copy, make, told, stop, progress, version, theme):
                this.parts = rows, copy, make, told

            def run(this):
                rows, copy, make, told = this.parts
                told('connected', contract=contract)
                during(told, rows, copy, make)
        with patch.object(phone_link, 'Transfer', Transfer):
            self.owner.phone_visit(phone, stop)
        return self.states()

    def test_the_window_s_colours_are_the_ones_said_to_a_phone(self):
        colours, given = dict.fromkeys(phone_link.COLOURS, 5), []
        self.owner.op_phone_colours('custom', colours)

        class Transfer:
            def __init__(self, *_, theme, **__):
                self.theme = theme

            def run(self):
                given.append(self.theme())
        with patch.object(phone_link, 'Transfer', Transfer):
            self.owner.phone_visit(phone_link.Phone('A', 'Galaxy', 'w' * 32, '192.0.2.7'), threading.Event())
            self.owner.op_phone_colours('custom', {'gold': 5})
            self.owner.phone_visit(phone_link.Phone('A', 'Galaxy', 'w' * 32, '192.0.2.7'), threading.Event())
        self.assertEqual(given, [{'name': 'custom', 'colours': colours}, None])

    def test_a_visit_what_is_here_is_sent_and_what_is_ticked_is_made_and_kept(self):
        self.game('a')
        self.game('b')
        self.convert('a')
        self.line.run()
        self.owner.phone_on_the_line = lambda game, work: work()
        seen = []

        def during(told, rows, copy, make):
            first, second = rows()
            self.assertEqual((first['title'], first['size'] > 0, second['title'], second['size']), ('A', True, 'B', 0))
            with copy(first) as folder:
                self.assertTrue((folder / 'A').is_file())
            told('sending', first, done=1, size=4)
            seen.append(self.owner.op_phone()['games'][0]['share'])
            told('received', first)
            told('making', second)
            seen.append(self.states())
            make(second)
            seen.append(self.states())
            self.assertTrue(all(row['size'] for row in rows()))
            with copy({'key': key('z')}) as folder:
                self.assertIsNone(folder)
        self.assertEqual(self.visit(during), {'A': 'there'})
        self.assertEqual((seen, self.owner.op_phone()['ready']), ([0.25, {'A': 'there', 'B': 'making'}, {'A': 'there'}], 2))

    def test_a_phone_that_goes_leaves_nothing_on_the_card(self):
        self.game('b')

        class Transfer:
            def __init__(this, link, rows, copy, make, told, *more, **named):
                this.told, this.rows = told, rows

            def run(this):
                self.game('c')
                self.owner.phone_ask_set(key('c'), 'C', 'nes', 'there', phone='A')
                this.told('making', this.rows()[0])         # and the phone is gone before anything is made
        with patch.object(phone_link, 'Transfer', Transfer):
            self.owner.phone_served['A'] = threading.Event()
            self.owner.phone_serve(phone_link.Phone('A', 'Galaxy', 'w', '192.0.2.7'))
        self.assertEqual((self.states(), self.owner.phone_served), ({}, {}))

    def test_what_was_asked_for_here_is_made_though_a_phone_fetches_the_older_one(self):
        self.game('a')
        self.put('a', title='A', mark='old')
        self.convert('a')

        def during(told, rows, copy, make):
            told('sending', rows()[0], done=1, size=4)
            told('received', rows()[0])
        self.assertEqual(self.visit(during), {'A': 'waiting'})
        self.line.run()
        self.assertEqual((self.states(), self.copies.get(key('a')).made), ({}, 'm'))

    def test_an_app_that_starts_fewer_games_is_to_be_updated(self):
        self.visit(lambda *parts: None, contract=0)
        self.assertEqual(self.owner.op_phone()['notice'], 'phone_app_old')

    def test_an_app_of_another_version_is_said_once(self):
        old = phone_link.Phone('A', 'Galaxy', 'w', '192.0.2.7', 2)
        self.assertTrue(self.owner.phone_told_older(old) and self.owner.phone_told_older(old))
        self.assertEqual((self.owner.log_tr.call_count, self.owner.op_phone()['notice']), (1, 'phone_app_old'))
        old.version = phone_link.VERSION
        self.assertFalse(self.owner.phone_told_older(old))
        self.assertEqual(self.owner.op_phone()['notice'], '')


if __name__ == '__main__':
    unittest.main()
