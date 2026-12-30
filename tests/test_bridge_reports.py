"""What the old window's tests kept safe around a player's account and settings, asked of the bridge (1.15.0): a problem report says
what the player saw and is never lost, a preference never reaches a converter that does not know it, discoveries wait for a send."""
from __future__ import annotations

import inspect
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from retrorecomp import core_budget, gba_emibios, machine_cores, neogeo_neofree, online, report_queue, ui_bridge
from retrorecomp.batch import BatchItem, system_output
from retrorecomp.gui_common import INTERFACE_PREFERENCES, run_options
from retrorecomp.i18n import LANGUAGES, tr
from retrorecomp.reconvert_run import reconvert_options
from retrorecomp.systems import console_option_keys, get_profile
from tests.bridge_host import bridge, events
from tests.bridge_patching import patch_bridge

SHA = 'd' * 64
DOWN = online.ServiceConnectionError('offline')
INVALID = online.ServiceError(400, 'invalid_report')


class Reports(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.host = bridge(saved={'output': str(self.folder / 'Games'), 'custom_output': True})
        for context in (patch.object(report_queue, 'data_directory', return_value=self.folder), patch_bridge('SENDING_AVAILABLE', True),
                        patch.object(online, 'account', return_value={'token': 'rr1_x'})):
            context.__enter__()
            self.addCleanup(context.__exit__, None, None, None)
        item = BatchItem(self.folder / 'ROMS/mario.sfc', 'Mario', 'snes', SHA)
        self.host.items = {'row': item}
        self.host.results = {'row': {'status': 'error', 'message': 'Compilation failed: undefined symbol'}}
        report = system_output(self.folder / 'Games', 'snes') / 'datas/reports' / item.key / 'conversion-report.json'
        report.parent.mkdir(parents=True)
        report.write_text(json.dumps({'status': 'experimental', 'build_executable': str(self.folder / 'secret/build.exe')}), encoding='utf-8')

    def send(self, error=None):
        with patch.object(online, 'post_report', side_effect=error, return_value=7) as post, \
                patch.object(self.host, 'send_kept_reports'):
            answer = self.host.op_report_send('It fails at once', kind='conversion', key='row', log='[1/2 - Mario] scanning')
        return answer, post

    def test_a_failed_rows_report_carries_its_game_its_error_and_its_log_and_hides_the_folders(self):
        answer, post = self.send()
        self.assertEqual(answer['id'], 7)
        body = post.call_args.args[0]
        self.assertEqual((body['kind'], body['message'], body['language']), ('conversion', 'It fails at once', 'en'))
        self.assertEqual((body['game']['identity'], body['game']['title']), (SHA, 'Mario'))
        self.assertEqual(body['error'], 'Compilation failed: undefined symbol')
        self.assertIn('[1/2 - Mario] scanning', body['log'])
        self.assertEqual(body['report']['status'], 'experimental')
        self.assertNotIn('build_executable', body['report'])
        self.assertNotIn(str(self.folder), json.dumps(body, ensure_ascii=False).replace('\\\\', '\\'))
        shown = self.host.op_report_preview(kind='conversion', key='row', log='[1/2 - Mario] scanning')
        self.assertEqual((shown['title'], shown['game_error'], shown['required']), ('Mario', body['error'], False))
        self.assertIn('undefined symbol', shown['preview'], 'the player reads what leaves before sending it')

    def test_a_report_without_a_connection_is_kept_with_its_message_and_leaves_at_the_next_start(self):
        answer, _post = self.send(DOWN)
        self.assertTrue(answer['kept'])
        self.assertIn('kept on this PC', answer['text'])
        (waiting,) = report_queue.waiting()
        self.assertIn('It fails at once', waiting.read_text(encoding='utf-8'))
        with patch.object(online, 'post_report', return_value=41):
            self.host.send_kept_reports()
        self.assertEqual(report_queue.waiting(), [])
        self.assertIn('41', self.host.lines[-1])

    def test_a_refusal_or_no_room_is_said_and_keeps_the_form_honest(self):
        answer, _post = self.send(INVALID)
        self.assertEqual(answer['error'], tr('report_failed', 'en', error=tr('online_report_invalid', 'en')))
        self.assertEqual(report_queue.waiting(), [], 'what will never be taken is not kept')
        with patch.object(report_queue, 'keep', return_value=False):
            answer, _post = self.send(DOWN)
        self.assertNotIn('kept', answer)
        self.assertTrue(answer['error'])
        self.assertTrue(self.send(online.ServiceError(401, 'unauthorized'))[0]['signed_out'])

    def test_what_a_start_sent_or_lost_is_in_the_log_and_nothing_waiting_asks_nothing(self):
        with patch.object(report_queue, 'waiting', return_value=[Path('one')]), \
                patch.object(report_queue, 'send_waiting', return_value={'sent': [41, 42], 'refused': 1, 'left': 0}):
            self.host.send_kept_reports()
        self.assertIn('41, 42', self.host.lines[0])
        self.assertIn('refused: 1', self.host.lines[1])
        with patch.object(report_queue, 'waiting', return_value=[]), patch.object(report_queue, 'send_waiting') as send:
            self.host.send_kept_reports()
        send.assert_not_called()

    def test_every_refusal_of_the_service_has_its_sentence_in_every_language(self):
        for language in LANGUAGES:
            self.host.language = language
            for reason, key in (('too_large', 'online_report_too_large'), ('invalid_report', 'online_report_invalid'),
                                ('unauthorized', 'online_signed_out')):
                self.assertEqual(self.host.online_message(online.ServiceError(400, reason)), tr(key, language))


class Preferences(unittest.TestCase):
    """1.5.4 gave the Neo Geo converter a preference it did not know: every conversion of that machine failed."""

    def saved(self):
        """Every option at once, what another version wrote, and the block list (that list broke Neo Geo reconversions in 1.15.0)."""
        return {**{name: True for name in INTERFACE_PREFERENCES if name not in ('console_jobs', 'rom_paths', 'feedback_paths', 'theme',
                                                                               'object_store_gb', 'pad_light', 'front_end_menu')},
                'online_blocked': ['tag'], 'mp_online_blocked': ['tag'], 'an_option_of_a_later_version': 1, 'language': 'fr', 'passes': 4}

    def test_only_what_a_converter_knows_reaches_it_from_the_queue_and_from_compiled_games(self):
        from retrorecomp.neogeo_conversion import _convert
        accepted = set(inspect.signature(_convert).parameters)
        consumed = {'overwrite', 'force', 'rediscover', 'console_scan', 'scan_level', 'bios_unasked', 'cores_unchosen'} | (
            console_option_keys() - get_profile('ng').option_key_names)      # batch takes these out before the converter
        # A machine's core choice (machine_cores.py) is part of the request and the identity, so both paths keep it; the batch
        # takes it out before any converter (machine_cores.resolve, batch.convert_with; tests/test_machine_cores.py BatchTests).
        cores = machine_cores.option_names()
        consumed |= cores
        preferences = ui_bridge.conversion_preferences(self.saved())
        queue = run_options(preferences)
        again, _shared, _per_console = reconvert_options(preferences)
        # Every machine's core choice but the PlayStation's, whose second core is developer only: written here, not read from what
        # the converter offers, so that a core that is no longer offered by mistake fails this.
        developer_only = {'psx_core'}
        self.assertLessEqual(developer_only, cores)
        self.assertLessEqual(cores - developer_only, set(queue) & set(again), 'the request names the core on both paths')
        self.assertEqual(set(queue) - accepted - consumed, set())
        self.assertEqual(set(again) - accepted - consumed, set())
        same = {key: value for key, value in queue.items() if key not in ('overwrite', 'force')}
        self.assertEqual({key: again[key] for key in same}, same, 'a reconversion asks what the queue asks')

    def test_a_new_players_run_has_its_settings_and_a_machine_without_its_bios_says_so(self):
        """The whole of Bridge.settings, which the tests of the running line replace."""
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        host = bridge(saved={'output': folder.name, 'custom_output': True, 'online_blocked': ['tag'], 'jobs': 2},
                      items={'a': BatchItem(Path('C:/roms/a.sms'), 'A', 'sms', SHA), 'ng': BatchItem(Path('C:/roms/b.zip'), 'B', 'ng', SHA),
                             'gba': BatchItem(Path('C:/roms/c.gba'), 'C', 'gba', SHA), 'x68': BatchItem(Path('C:/roms/d.dim'), 'D', 'x68', SHA)})
        settings = host.settings(['a'])
        self.assertEqual((settings['output'], settings['jobs']), (Path(folder.name).resolve(), 2))
        self.assertEqual((settings['options']['language'], settings['options']['passes']), ('en', 3))
        self.assertFalse({'online_blocked', 'output', 'jobs', 'use_shared_base'} & set(settings['options']))
        with self.assertRaises(ValueError) as refused:
            host.settings(['a', 'x68'])
        self.assertIn('X68000', str(refused.exception))
        options = host.settings(['a', 'ng', 'gba'])['options']                      # they need none: the free ones are taken
        self.assertEqual((options['ng_bios'], options['gba_bios']), (str(neogeo_neofree.archive()), str(gba_emibios.archive())))

    def test_the_interfaces_own_preferences_stay_with_it(self):
        self.assertEqual(set(INTERFACE_PREFERENCES) & set(run_options(ui_bridge.conversion_preferences(self.saved()))), set())

    def test_games_at_once_per_console_are_checked_before_anything_is_saved(self):
        host = bridge()
        values = {'passes': '3', 'frames': '3600', 'jobs': '0', 'console_jobs/sms': ' 8 ', 'console_jobs/ng': '2', 'console_jobs/x68': ''}
        written = []

        def update(change):     # the Options save's change, made to the file as it is (paths.update_preferences)
            written.append(change({'kept': 'by another version'}))
            return written[-1]
        with patch.object(core_budget, 'max_conversions', return_value=8), \
                patch('retrorecomp.ui_bridge_options.read_preferences', return_value={'kept': 'by another version'}), \
                patch('retrorecomp.ui_bridge_options.update_preferences', side_effect=update) as save, \
                patch('retrorecomp.cover_settings.save_settings'):
            for bad in ('0', '9', 'two', '-1', '2.5'):
                with self.assertRaises(ValueError, msg=bad):
                    host.op_save_options({**values, 'console_jobs/ng': bad})
            save.assert_not_called()
            host.op_save_options(values)
        prefs = written[-1]
        self.assertEqual(prefs['console_jobs'], {'sms': 8, 'ng': 2})
        self.assertEqual(prefs['kept'], 'by another version', 'a save never loses what it does not know')
        self.assertNotIn('console_jobs', run_options(prefs))


class Sends(unittest.TestCase):
    def test_closing_sends_what_waits_or_leaves_it_for_the_next_start(self):
        import threading
        host = bridge(online_timer_lock=threading.Lock(), deferred_send=Mock(), auto_sending=False, discoveries_waiting=True,
                      knowledge_cancel=threading.Event(), send_new_discoveries=Mock())
        timer = host.deferred_send
        self.assertEqual(host.op_closing(), {'wait': 0})
        timer.cancel.assert_called_once()
        host.send_new_discoveries.assert_called_once()
        host.deferred_send, host.discoveries_waiting = Mock(), False     # the window killed before its send
        host.online_close()
        self.assertTrue(host.saved['discoveries_waiting'])
        self.assertIsNone(host.deferred_send)


if __name__ == '__main__':
    unittest.main()
