"""Problem reports that met an unreachable service: kept on the PC, sent later, never kept for ever."""
import json
import tempfile
import unittest
from pathlib import Path
from queue import Queue
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import online, report_queue
from retrorecomp.gui import Application
from tools.gui_patching import patch_gui

NOW = 1_800_000_000.0
DOWN, BUSY, BROKEN = online.ServiceConnectionError(), online.ServiceError(429, 'rate_limited'), online.ServiceError(503, 'error')
INVALID, SIGNED_OUT = online.ServiceError(400, 'invalid_report'), online.ServiceError(401, 'unauthorized')


class QueueTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for item in (patch.object(report_queue, 'data_directory', return_value=Path(temp.name)),
                     patch.object(online, 'account', return_value={'token': 'rr1_x'})):
            item.start()
            self.addCleanup(item.stop)

    def body(self, text='hello'):
        return online.build_report('manual', message=text)

    def test_what_may_pass_later_is_kept_and_what_never_will_is_not(self):
        self.assertTrue(all(report_queue.worth_keeping(error) for error in (DOWN, BUSY, BROKEN)))
        self.assertFalse(any(report_queue.worth_keeping(error) for error in (INVALID, SIGNED_OUT, ValueError('x'))))

    def test_kept_reports_leave_oldest_first_as_they_were_shown(self):
        self.assertTrue(report_queue.keep(self.body('second'), NOW + 5))
        self.assertTrue(report_queue.keep(self.body('first é'), NOW))
        with patch.object(online, 'post_report', side_effect=[11, 12]) as post:
            result = report_queue.send_waiting(NOW + 10)
        self.assertEqual(result, {'sent': [11, 12], 'refused': 0, 'left': 0})
        self.assertEqual([call.args[0]['message'] for call in post.call_args_list], ['first é', 'second'])
        self.assertEqual(report_queue.waiting(NOW + 10), [])

    def test_a_service_still_away_keeps_them_all_and_is_asked_once(self):
        for second in range(3):
            report_queue.keep(self.body(), NOW + second)
        for error in (DOWN, BUSY, SIGNED_OUT):
            with self.subTest(error=error), patch.object(online, 'post_report', side_effect=error) as post:
                self.assertEqual(report_queue.send_waiting(NOW + 10), {'sent': [], 'refused': 0, 'left': 3})
                post.assert_called_once()

    def test_a_refused_report_is_removed_and_the_next_ones_go(self):
        for second in range(2):
            report_queue.keep(self.body(), NOW + second)
        with patch.object(online, 'post_report', side_effect=[INVALID, 5]):
            self.assertEqual(report_queue.send_waiting(NOW + 10), {'sent': [5], 'refused': 1, 'left': 0})

    def test_two_workers_never_send_the_same_file(self):
        report_queue.keep(self.body(), NOW)
        with report_queue._SENDING, patch.object(online, 'post_report') as post:
            self.assertEqual(report_queue.send_waiting(NOW), {'sent': [], 'refused': 0, 'left': 0})
        post.assert_not_called()
        self.assertEqual(len(report_queue.waiting(NOW)), 1)

    def test_signing_out_removes_what_waits(self):
        import time
        report_queue.keep(self.body(), time.time())
        with patch.object(online, 'account', return_value=None), patch.object(online, '_save_account'):
            online.sign_out()
        self.assertEqual(report_queue.waiting(), [])

    def test_nothing_leaves_without_an_account(self):
        report_queue.keep(self.body(), NOW)
        with patch.object(online, 'account', return_value=None), patch.object(online, 'post_report') as post:
            self.assertEqual(report_queue.send_waiting(NOW)['left'], 1)
        post.assert_not_called()

    def test_it_is_bounded_in_number_and_in_time_and_a_damaged_file_goes(self):
        for number in range(report_queue.KEEP_FILES):
            self.assertTrue(report_queue.keep(self.body(), NOW + number))
        self.assertFalse(report_queue.keep(self.body(), NOW + 99))
        late = NOW + report_queue.KEEP_DAYS * 86400 + 5
        self.assertEqual(len(report_queue.waiting(late)), report_queue.KEEP_FILES - 5)
        path = report_queue.waiting(late)[0]
        path.write_text('{"kind": ', encoding='utf-8')
        with patch.object(online, 'post_report', return_value=1) as post:
            report_queue.send_waiting(late)
        self.assertEqual(post.call_count, report_queue.KEEP_FILES - 6)
        self.assertFalse(path.exists())


class WindowTests(unittest.TestCase):
    def window(self):
        app = Application.__new__(Application)
        app.language, app.messages, app.app, app.reporting = 'en', Queue(), Mock(), False
        app.sending_started = app.sending_finished = Mock()
        app.report_dialog = Mock(return_value='It fails')
        app.service_problem = lambda error: 'no connection'
        return app

    def send(self, app, error, kept=True):
        with patch_gui('SENDING_AVAILABLE', True), patch.object(online, 'account', return_value={'token': 'rr1_x'}), \
                patch.object(online, 'post_report', side_effect=error), patch.object(report_queue, 'keep', return_value=kept) as keep:
            app.report_problem('manual')
            return app.messages.get(timeout=5), keep

    def test_a_report_without_a_connection_is_kept_with_its_message(self):
        app = self.window()
        event, keep = self.send(app, DOWN)
        self.assertEqual(event, ('report_kept', DOWN))
        self.assertEqual(keep.call_args.args[0]['message'], 'It fails')
        with patch('tkinter.messagebox.showinfo') as info, patch('tkinter.messagebox.showerror') as failed:
            app.report_kept(DOWN)
        self.assertIn('kept on this PC', info.call_args.args[1])
        failed.assert_not_called()
        self.assertFalse(app.reporting)

    def test_a_refusal_or_no_room_is_the_error_it_was(self):
        self.assertEqual(self.send(self.window(), INVALID)[0], ('report_sent', None, INVALID))
        self.assertEqual(self.send(self.window(), DOWN, kept=False)[0], ('report_sent', None, DOWN))

    def test_the_start_sends_what_waits_and_the_log_says_it(self):
        app = self.window()
        result = {'sent': [41, 42], 'refused': 1, 'left': 0}
        with patch_gui('SENDING_AVAILABLE', True), patch.object(online, 'account', return_value={'token': 'rr1_x'}), \
                patch.object(report_queue, 'waiting', return_value=[Path('one')]), \
                patch.object(report_queue, 'send_waiting', return_value=result):
            app.send_kept_reports()
            self.assertEqual(app.messages.get(timeout=5), ('kept_reports', result))
        app.kept_reports_done(result)
        lines = [app.messages.get_nowait()[1] for _ in range(2)]
        self.assertIn('41, 42', lines[0])
        self.assertIn('refused: 1', lines[1])

    def test_nothing_waits_nothing_is_asked(self):
        app = self.window()
        with patch_gui('SENDING_AVAILABLE', True), patch.object(online, 'account', return_value={'token': 'rr1_x'}), \
                patch.object(report_queue, 'waiting', return_value=[]), patch.object(report_queue, 'send_waiting') as send:
            app.send_kept_reports()
        send.assert_not_called()


if __name__ == '__main__':
    unittest.main()
