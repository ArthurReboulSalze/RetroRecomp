"""The games already reported (retrorecomp/reports_sent.py) and the reports of several games at once (ui_bridge_extras)."""
from pathlib import Path
import tempfile
import types
import unittest
from unittest.mock import patch

from retrorecomp import online, report_queue, reports_sent
from retrorecomp.ui_bridge_extras import ExtrasServices

SHA = {name: name * 64 for name in 'abcdef'}
BUSY = online.ServiceError(429, 'rate_limited')


class Base(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        for module in (reports_sent, report_queue):
            patcher = patch.object(module, 'data_directory', return_value=Path(folder.name))
            patcher.start()
            self.addCleanup(patcher.stop)


class Marks(Base):
    def test_a_report_of_this_version_is_marked_and_one_of_before_may_leave_again(self):
        self.assertEqual(reports_sent.Marks().of('nes', SHA['a'], 'A'), '')
        reports_sent.note('nes', SHA['a'], 'A')
        self.assertEqual(reports_sent.Marks().of('nes', SHA['a'], 'A'), reports_sent.SENT)
        with patch.object(reports_sent, '__version__', '99.0'):
            self.assertEqual(reports_sent.Marks().of('nes', SHA['a'], 'A'), reports_sent.OLD)

    def test_the_sites_list_marks_by_machine_and_title(self):
        reports_sent.merge([{'id': 3, 'game': {'system': 'nes', 'title': 'Alien 3'}, 'status': 'open'},
                            {'id': 2, 'game': {'system': 'md', 'title': 'Sonic'}, 'status': 'fixed'},
                            {'id': 1, 'game': {'system': 'nes', 'title': 'Alien 3'}, 'status': 'fixed'}, {'id': 0, 'game': None}])
        marks = reports_sent.Marks()
        self.assertEqual(marks.of('nes', SHA['a'], 'alien 3 '), reports_sent.SENT, 'the newest one still waits for its answer')
        self.assertEqual(marks.of('md', SHA['b'], 'Sonic'), reports_sent.OLD, 'answered: a new failure may be reported')
        self.assertEqual(marks.of('gb', SHA['a'], 'Alien 3'), '')
        reports_sent.clear()
        self.assertEqual(reports_sent.Marks().of('md', SHA['b'], 'Sonic'), '')

    def test_what_the_converter_says_it_does_not_support(self):
        for text in ('System 32 set orunners: not supported (multi32).', 'This set has a mahjong panel that the converter does not support yet.',
                     'The microcontroller program of this set has never been dumped.', 'Bootleg, modified and decrypted sets are outside the Sega System 16 scope.'):
            self.assertTrue(reports_sent.unsupported(text), text)
        for text in ('[cyc] unsupported mapper 30; see runner/cyc/MAPPERS.md', 'the game is stuck', None):
            self.assertFalse(reports_sent.unsupported(text), text)


class Calls(Base):
    """The site is asked for the account's reports once a day at most, and only with a failed game in the queue."""
    def test_once_a_day_and_only_with_a_failure(self):
        host = object.__new__(ExtrasServices)
        host.saved, host.results, host.items = {}, {'a': {'status': 'success'}}, {}
        host.set_preferences = host.saved.update
        host.channel = types.SimpleNamespace(event=lambda name, **fields: None)
        with patch('retrorecomp.ui_bridge_extras.SENDING_AVAILABLE', True), patch.object(online, 'account', return_value={'token': 't'}), \
                patch.object(online, 'my_reports', return_value=[]) as asked:
            host.refresh_reported()
            self.assertEqual(asked.call_count, 0, 'nothing failed: nothing to mark')
            host.results['b'] = {'status': 'error'}
            host.refresh_reported()
            host.refresh_reported()
            self.assertEqual(asked.call_count, 1, 'once a day')
            host.saved['reports_checked'] -= 86401
            host.refresh_reported()
            self.assertEqual(asked.call_count, 2)
            host.saved['reports_checked'] -= 86401
            host.saved['reports_site_answers'] = True
            host.refresh_reported()
            self.assertEqual(asked.call_count, 2, 'a site that answers « known » is never asked for the list')


class Grouped(Base):
    def host(self, **messages):
        host = object.__new__(ExtrasServices)
        host.items = {key: types.SimpleNamespace(system='nes', sha256=SHA[key], title=f'Game {key}', error=None) for key in messages}
        host.results = {key: {'status': 'error', 'message': text} for key, text in messages.items()}
        host.language, host.logged, host.events = 'en', [], []
        host.tr = lambda key, **values: key + ''.join(f' {value}' for value in values.values())
        host.tr_en, host.en = host.tr, host         # the log's English: the same stand-in
        host.log = host.logged.append
        host.log_tr = lambda key, **values: host.log(host.tr(key, **values))
        host.channel = types.SimpleNamespace(event=lambda name, **fields: host.events.append((name, fields)))
        host.report_context = lambda key, game, log: {'game': {'system': 'nes', 'identity': SHA[key], 'title': f'Game {key}'},
                                                      'error': messages[key], 'log': log, 'report': None, 'roots': []}
        host.service_problem = str
        return host

    def send(self, host, post, confirmed=True):
        with patch('retrorecomp.ui_bridge_extras.SENDING_AVAILABLE', True), patch.object(online, 'post_report', side_effect=post) as call:
            answer = host.op_reports_send(list(host.items), {'a': 'line of a'}, confirmed)
        return answer, call

    def test_nothing_leaves_before_the_yes_and_the_counts_say_what_is_left_out(self):
        host = self.host(a='broken', b='not supported (multi32)', c='broken')
        reports_sent.note('nes', SHA['c'], 'Game c')
        answer, post = self.send(host, [], confirmed=False)
        self.assertEqual(answer, {'send': 1, 'known': 1, 'unsupported': 1})
        post.assert_not_called()

    def test_each_report_leaves_once_with_its_own_log(self):
        host = self.host(a='broken', b='stuck')
        answer, post = self.send(host, [11, 12])
        self.assertEqual((answer['sent'], answer['kept']), (2, 0))
        self.assertEqual([(call.args[0]['error'], call.args[0]['log'], call.args[0]['message']) for call in post.call_args_list],
                         [('broken', 'line of a', ''), ('stuck', None, '')])
        self.assertEqual(host.events[-1], ('reported', {'rows': {'a': 'sent', 'b': 'sent'}}))
        self.assertEqual(self.send(host, [], confirmed=False)[0], {'send': 0, 'known': 2, 'unsupported': 0})

    def test_the_same_game_twice_in_the_queue_is_one_report_and_one_that_cannot_be_written_stops_nothing(self):
        host = self.host(a='1', b='2', c='3')
        host.items['b'].sha256 = SHA['a']
        written = host.report_context
        host.report_context = lambda key, game, log: {} if key == 'a' else written(key, game, log)
        answer, post = self.send(host, [11])
        self.assertEqual((answer['sent'], post.call_count, post.call_args.args[0]['error']), (1, 1, '3'))
        self.assertEqual(host.events[-1][0], 'reported', 'the marks are told whatever happened')

    def test_past_the_days_limit_the_rest_waits_without_asking_again(self):
        host = self.host(a='1', b='2', c='3', d='4')
        answer, post = self.send(host, [11, BUSY])
        self.assertEqual((answer['sent'], answer['kept'], post.call_count), (1, 3, 2))
        self.assertEqual(len(report_queue.waiting()), 3)

    def test_a_lost_sign_in_stops_there_and_marks_nothing_more(self):
        host = self.host(a='1', b='2')
        answer, post = self.send(host, [online.ServiceError(401, 'unauthorized')])
        self.assertEqual((answer['sent'], answer['kept'], post.call_count), (0, 0, 1))
        self.assertIn('report_failed', answer['text'])
        self.assertEqual(host.events[-1], ('reported', {'rows': {'a': '', 'b': ''}}))


if __name__ == '__main__':
    unittest.main()
