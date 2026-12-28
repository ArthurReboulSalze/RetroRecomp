"""The Android versions kept on the computer: what a phone is given by itself, what it is shown, and what the window's requests do; no phone, no ROM and no
compiler. The transfer itself is in test_phone_link.py."""
import contextlib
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
ROOM = 1 << 40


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

    def made(self, letter, title='Duck Hunt', converted=None, contract=1, mark='m', data=b''):
        """What android_build leaves: a folder with the game, its card and its cover."""
        folder = self.root / 'build/phone'
        folder.mkdir(parents=True)
        name = android_build.file_name(title)
        (folder / name).write_bytes(b'\x7fELF' + data)
        (folder / 'card.json').write_text(json.dumps({'system': 'nes', 'identity': dump(letter), 'title': title, 'file': name, 'console': NES, 'made': mark, 'contract': contract,
                                                      'sha256': f'{letter}{mark}', 'converted': converted or int(time.time() * 1000)}), encoding='utf-8')
        (folder / 'cover.png').write_bytes(b'png')
        return folder

    def put(self, letter, **card):
        return self.copies.put(self.made(letter, **card))

    def heard(self, phone='A', *games, without=()):
        self.copies.heard(phone, {'games': [{'system': 'nes', 'identity': dump(letter), 'console': NES, 'file': file, 'made': mark, 'sha256': sha, 'converted': when} for letter, file, mark, sha, when in games], 'without': list(without)})

    def goes(self, phone='A'):
        return [copy.identity[0] for copy in self.copies.goes(phone)]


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

    def test_removed_here_it_goes_nowhere_and_is_asked_again_like_a_new_one(self):
        for letter in 'ab':
            self.put(letter, title=letter)
            self.copies.ask(key(letter))
        self.assertGreater(self.copies.remove({key('a')}), 0)
        self.assertEqual((list(self.copies.all()), self.goes()), ([key('b')], ['b']))
        self.copies.remove()
        self.assertEqual((self.copies.all(), self.goes()), ({}, []))


class RuleTests(Kept):
    """What goes by itself to a phone."""

    def test_only_what_was_asked_for_here(self):
        self.put('a')
        self.put('b', title='B')                    # made because another phone ticked it
        self.copies.ask(key('a'))
        self.assertEqual(self.goes(), ['a'])

    def test_a_game_deleted_on_the_phone_never_comes_back_by_itself(self):
        copy = self.put('a')
        self.copies.ask(key('a'))
        self.heard()
        self.copies.received('A', copy, NES, copy.file)
        self.assertEqual(self.goes(), [])
        for _ in range(3):                          # at its next visits, and after the game is converted again
            self.heard(without=[key('a')])
            self.assertEqual(self.goes(), [])
            self.put('a', mark='n')
        self.copies.ask(key('a'))                   # asked for again here
        self.assertEqual(self.goes(), ['a'])
        self.heard(without=[key('a')])              # the phone still says so, until it has it
        self.assertEqual(self.goes(), ['a'])
        self.copies.received('A', self.copies.get(key('a')), NES, 'Duck Hunt')
        self.heard(without=[key('a')])              # deleted there again
        self.assertEqual(self.goes(), [])

    def test_a_newer_one_takes_the_place_whatever_the_clock_says(self):
        copy = self.put('a', converted=9_000_000_000_000)       # this computer's clock was ahead
        self.heard()
        self.copies.received('A', copy, NES, copy.file)
        self.put('a', mark='n')
        self.heard('A', ('a', 'Duck Hunt', 'm', copy.sha256, 9_000_000_000_000))
        self.assertEqual(self.goes(), ['a'])

    def test_a_newer_one_of_another_computer_is_left_alone(self):
        self.put('a', converted=1000)
        self.copies.ask(key('a'))
        self.heard('A', ('a', 'Duck Hunt', 'm', 'theirs', 2000))
        self.assertEqual(self.goes(), [])
        self.heard('A', ('a', 'Duck Hunt', 'm', 'theirs', 500))
        self.assertEqual(self.goes(), ['a'])

    def test_a_second_phone_gets_what_is_made_from_then_on_and_is_shown_the_rest(self):
        old = self.put('a', converted=1000)
        self.copies.ask(key('a'))
        self.heard('A')
        self.copies.received('A', old, NES, old.file)
        self.heard('B')
        self.assertEqual(self.goes('B'), [])
        row = self.copies.rows('B', [], ROOM, 1)[0][0]
        self.assertEqual((row['tick'], row['send'], row['state']), (True, False, 'new'))
        self.put('b', title='B', converted=int(time.time() * 1000) + 5)
        self.copies.ask(key('b'))
        self.assertEqual((self.goes('A'), self.goes('B')), (['b'], ['b']))

    def test_the_first_phone_gets_what_waited_for_it(self):
        self.put('a', converted=1000)
        self.copies.ask(key('a'))
        self.assertEqual(self.goes(''), ['a'])      # no phone is known yet
        self.heard('A')
        self.assertEqual(self.goes('A'), ['a'])

    def test_the_cross_keeps_the_copy_here(self):
        copy = self.put('a')
        self.copies.ask(key('a'))
        self.copies.drop(key('a'))
        self.assertEqual((self.goes(), self.copies.get(key('a'))), ([], copy))
        self.heard('A', ('a', 'Duck Hunt', 'm', 'older', 1))
        self.assertEqual(self.goes(), [], 'an update is one too')
        self.copies.ask(key('a'))
        self.assertEqual(self.goes(), ['a'])

    def test_what_the_phones_said_is_there_at_the_next_start(self):
        copy = self.put('a')
        self.copies.ask(key('a'))
        self.heard()
        self.copies.received('A', copy, NES, copy.file)
        again = android_copies.Copies(self.copies.folder)
        self.assertEqual((again.on('A')[key('a')]['sha256'], again.goes('A'), [one.key for one in again.goes('B')]), (copy.sha256, [], []))
        (self.copies.folder / 'phones.json').write_text('{"asked": 3, "phones": [1]}', encoding='utf-8')
        self.assertEqual(android_copies.Copies(self.copies.folder).goes('A'), [])
        self.copies.forget('A')
        self.assertEqual(self.copies.on('A'), {})


class RowTests(Kept):
    """The list a phone is given."""

    def game(self, letter, title='Duck Hunt', ready=True, mark='m'):
        return {'key': key(letter), 'system': 'nes', 'identity': dump(letter), 'console': NES, 'file': title, 'title': title, 'ready': ready, 'made': mark}

    def rows(self, *games, room=ROOM, contract=1, refused=()):
        rows, held = self.copies.rows('A', list(games), room, contract, refused)
        return {row['identity'][0]: row for row in rows}, held

    def test_the_states(self):
        self.put('b', title='B')
        self.put('c', title='C', mark='n')
        self.heard('A', ('b', 'B', 'm', 'bm', 5), ('c', 'C', 'm', 'old', 5), ('d', 'D', 'm', 'x', 5), ('e', 'E', 'm', 'x', 5))
        rows, _ = self.rows(self.game('a', 'A'), self.game('b', 'B', mark='later'), self.game('c', 'C', mark='n'), self.game('d', 'D', mark='n'), self.game('e', 'E'), self.game('f', 'F', ready=False))
        self.assertEqual({one: (row['state'], row['send'], row['tick'], row['ready']) for one, row in rows.items()}, {
            'a': ('new', False, False, True),
            'b': ('same', False, False, True),       # the converter is newer: the version kept here is still the one there, and nothing is made again by itself
            'c': ('update', True, False, True),
            'd': ('update', False, False, True),     # to be made: only a tick does it
            'e': ('same', False, False, True), 'f': ('new', False, False, False)})

    def test_two_games_of_one_name_never_take_each_others_place(self):
        self.put('b')
        self.copies.ask(key('b'))
        self.heard('A', ('a', 'Duck Hunt', 'm', 'x', 5))
        rows, _ = self.rows(self.game('b'), self.game('c'), self.game('a'))
        self.assertEqual({one: row['file'] for one, row in rows.items()}, {'a': 'Duck Hunt', 'b': 'Duck Hunt (2)', 'c': 'Duck Hunt (3)'})

    def test_a_game_keeps_the_name_it_has_there(self):
        self.put('a', title='Duck Hunt (World)', mark='n')
        self.heard('A', ('a', 'Duck Hunt', 'm', 'old', 5))
        self.assertEqual((self.rows()[0]['a']['file'], self.rows()[0]['a']['send']), ('Duck Hunt', True))

    def test_no_room_and_an_app_that_is_behind_send_nothing_and_say_so(self):
        for letter, contract in (('a', 1), ('b', 1), ('c', 2)):
            self.put(letter, title=letter, contract=contract, data=b'x' * 1000)
            self.copies.ask(key(letter))
        self.heard()
        rows, held = self.rows(room=android_copies.ROOM_LEFT + 1500)
        self.assertEqual((held, [one for one, row in rows.items() if row['send']]), ({key('b'): 'no_room', key('c'): 'app_old'}, ['a']))
        self.assertFalse(rows['c']['ready'])

    def test_what_failed_is_not_sent_again_in_the_same_visit(self):
        self.put('a')
        self.copies.ask(key('a'))
        self.assertFalse(self.rows(refused={key('a')})[0]['a']['send'])

    def test_what_is_sent_comes_first_in_the_order_it_was_asked_for(self):
        for letter in 'abc':
            self.put(letter, title=letter)
        for letter in 'cb':
            self.copies.ask(key(letter))
        self.assertEqual([row['identity'][0] for row in self.copies.rows('A', [self.game('d', 'A0')], ROOM, 1)[0]], ['c', 'b', 'a', 'd'])


class Line:
    """The window's line of conversions: runs what it is given when told to."""

    def __init__(self):
        self.tasks = []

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

    def test_games_are_made_kept_and_wait_for_the_phone(self):
        for letter in 'ab':
            self.game(letter)
        self.game('z', 'amiga')
        self.assertEqual(self.convert('a', 'b', 'z'), {'asked': 2, 'skipped': 1})
        self.assertEqual((self.states(), self.owner.op_phone()['waiting']), ({'A': 'waiting', 'B': 'waiting'}, 2))
        self.convert('a')                           # asked for twice: made once
        self.assertEqual(len(self.line.tasks), 2)
        self.line.run()
        self.assertEqual((self.states(), self.owner.op_phone()['waiting'], self.goes('')), ({'A': 'ready', 'B': 'ready'}, 2, ['a', 'b']))
        self.convert('a')                           # its version here is up to date: only sent
        self.assertEqual(self.line.tasks, [])

    def test_a_game_that_cannot_be_made_says_why_and_stop_says_nothing(self):
        self.game('a')
        for self.fails, state in ((RuntimeError('no original'), {'A': 'failed'}), (StopRequested('stop'), {}), (phone_link.Stopped('stop'), {})):
            with self.subTest(type(self.fails)):
                self.convert('a')
                self.line.run()
                self.assertEqual((self.states(), self.owner.op_phone()['waiting']), (state, 0))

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
        self.owner.op_phone_drop(key('a'))
        self.line.run()
        self.assertEqual((list(self.copies.all()), self.states()), ([key('b')], {'B': 'ready'}))
        self.assertEqual(self.owner.op_phone_drop(key('b'))['games'], [])
        self.assertEqual(list(self.copies.all()), [key('b')])

    def test_the_window_is_told_and_not_at_each_byte(self):
        for share in range(50):
            self.owner.phone_ask_set(key('a'), 'A', 'nes', 'sending', share=share / 50)
        self.owner.phone_timer.join(5)
        told = events(self.owner, 'phone')
        self.assertEqual((len(told), told[0]['games'][0]['share'], told[0]['waiting']), (1, 0.98, 1))

    def test_the_copies_are_counted_and_removed(self):
        self.game('a')
        for letter in 'ab':
            self.put(letter, title=letter)
        said = self.owner.op_phone_copies()
        self.assertEqual((said['count'], said['alone'], said['size'] > 0), (2, 1, True))
        self.assertEqual(self.owner.op_phone_copies_remove(alone=True)['count'], 1)
        self.assertEqual(self.owner.op_phone_copies_remove(['a'])['count'], 0)

    # --- « PC and Android »

    def row(self, letter='a', system='nes'):
        item = self.owner.items['r1'] = BatchItem(self.root / 'a.nes', letter.upper(), system, dump(letter))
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
        self.assertEqual(self.owner.phone_rows_asked(['r1']), [key('a')])
        self.assertEqual(self.states(), {'A': 'waiting'})
        self.beside(item).assert_called_once()
        self.assertEqual((self.states(), self.goes('')), ({'A': 'ready'}, ['a']))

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
        self.put('a')
        self.heard('A')
        self.beside(item)
        self.assertEqual(self.goes(), [], 'made again, and asked for by nobody')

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
        self.assertEqual((self.states(), len(self.copies.all())), ({'A': 'ready'}, 1))
        self.copies.remove()
        self.owner.phone_rows_asked(['r1'])
        self.owner.android_after(item, {'status': 'error'})
        self.assertEqual(self.states(), {})

    def test_rows_no_line_took_wait_for_nothing(self):
        self.row()
        self.owner.op_row_android(['r1'])
        self.owner.phone_ask_set(key('b'), 'B', 'nes', 'making')        # a phone's own tick
        self.owner.phone_rows_joined(self.owner.phone_rows_asked(['r1']), None)
        self.assertEqual(self.states(), {'B': 'making'})

    # --- a visit

    def visit(self, have, during=lambda told, rows: None):
        """The transfer replaced: what it is given by the window's side."""
        phone, visit = phone_link.Phone('A', 'Galaxy', 'w' * 32, '192.0.2.7'), None
        from retrorecomp.ui_bridge_phone import Visit
        self.owner.phone_served['A'] = visit = Visit()

        class Transfer:
            def __init__(this, link, rows, copy, make, told, stop, progress, version):
                this.refused, this.parts = set(), (rows, copy, make, told)

            def run(this):
                rows, copy, make, told = this.parts
                told('connected')
                during(told, {row['title']: row for row in rows({'games': [], 'without': [], 'room': ROOM, 'contract': 1, **have}, this.refused)})
        with patch.object(phone_link, 'Transfer', Transfer), patch.object(phone_link, 'known', return_value=[phone]):
            self.owner.phone_visit(phone, visit)
            return self.states()

    def test_a_visit_from_ready_to_there(self):
        self.game('a')
        self.game('b')
        self.convert('a')
        self.line.run()
        seen = []

        def during(told, rows):
            self.assertEqual((rows['A']['send'], rows['B']['send'], rows['B']['size']), (True, False, 0))
            told('sending', rows['A'], done=1, size=4)
            seen.append(self.owner.op_phone()['games'][0]['share'])
            told('received', rows['A'])
        self.assertEqual((self.visit({}, during), seen), ({'A': 'there'}, [0.25]))
        self.assertEqual((self.goes(), self.owner.op_phone()['waiting']), ([], 0))
        self.assertEqual(self.visit({'games': [{'system': 'nes', 'identity': dump('a'), 'console': NES, 'file': 'A', 'made': 'm', 'sha256': 'am', 'converted': 1}]}), {}, 'seen the last time')

    def test_a_game_taken_off_the_card_stops_on_its_way(self):
        self.game('a')
        self.convert('a')
        self.line.run()

        def during(told, rows):
            self.owner.op_phone_drop(key('a'))
            with self.assertRaises(phone_link.Unwanted):
                told('sending', rows['A'], done=1, size=4)
        self.assertEqual(self.visit({}, during), {})

    def test_a_full_phone_is_said_on_the_card(self):
        self.game('a')
        self.convert('a')
        self.line.run()
        self.assertEqual(self.visit({'room': 5}), {'A': 'no_room'})

    def test_a_phone_that_does_not_say_what_it_holds_gets_nothing(self):
        for have in ({'games': None}, {'room': 'x'}, {'contract': None}):
            with self.subTest(have), self.assertRaises(phone_link.Lost):
                self.visit(have)

    def test_an_app_of_another_version_is_said_once(self):
        old = phone_link.Phone('A', 'Galaxy', 'w', '192.0.2.7', 2)
        self.assertTrue(self.owner.phone_told_older(old) and self.owner.phone_told_older(old))
        self.assertEqual((self.owner.log_tr.call_count, self.owner.op_phone()['notice']), (1, 'phone_app_old'))
        old.version = phone_link.VERSION
        self.assertFalse(self.owner.phone_told_older(old))
        self.assertEqual(self.owner.op_phone()['notice'], '')


if __name__ == '__main__':
    unittest.main()
