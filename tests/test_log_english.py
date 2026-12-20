"""The log panel is English in every language (the owner's rule, 1.15.7), and a failure nobody is told about leaves a trace in
datas/logs/bridge.log (A5-1, A5-2 of the review of 1.15.6). The same scenarios run with the interface in English, Japanese and
French: the lines must come out identical."""
from __future__ import annotations

import ast
import os
import queue
import re
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import conversion_run, game_logs, i18n, ui_bridge
from retrorecomp.queue_import import expand_paths

from tests.bridge_host import bridge, events

ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = ('en', 'ja', 'fr')


def logging_bridge(language, **attributes):
    """A bare bridge whose `log` is the real one (the funnel): what it says is read from the 'log' events."""
    host = bridge(language=language, **attributes)
    host.log = ui_bridge.Bridge.log.__get__(host)
    return host


def said(host):
    return [line for event in events(host, 'log') for line in event['lines']]


class EveryLanguageSaysTheSame(unittest.TestCase):
    def run_scenario(self, scenario):
        results = {}
        for language in LANGUAGES:
            host = logging_bridge(language)
            scenario(host)
            results[language] = said(host)
        self.assertTrue(results['en'], 'the scenario says something')
        for language in ('ja', 'fr'):
            self.assertEqual(results[language], results['en'], language)
            for line in results[language]:
                self.assertTrue(line.replace('…', '').replace('→', '').isascii(), f'{language}: {line!r}')
        return results['en']

    def test_an_import(self):
        def scenario(host):
            with tempfile.TemporaryDirectory() as folder:
                empty = Path(folder) / 'empty'
                empty.mkdir()
                files, logs = expand_paths([empty], host.tr_en, lambda count: None, None, lambda key: host.log_tr(key), [])
                for line in logs:
                    host.log(line)
                host.log_tr('start_roms_converted', count=3)
                host.log_tr('titles_readable', count=2)
        self.run_scenario(scenario)

    def test_a_batch_with_a_success_a_failure_and_a_skipped_row(self):
        def scenario(host):
            host.announce({'requested': 3, 'succeeded': 1, 'failed': 1, 'elapsed_seconds': 75})
            run = mock.Mock(language=host.language, messages=queue.Queue())
            for line in ('[1/3 - Wonder Boy] Exécutable créé : C:/Jeux/wonder.exe',
                         '[2/3 - Bad Game] Icône de cover indisponible : Aucune cover locale correspondante ; '
                         'téléchargement désactivé. La conversion continue.',
                         "Command '['cmake', '--build', 'x']' timed out after 1800.0 seconds",
                         'Vérification du mode strict…'):
                conversion_run.RunHost.batch_line(run, line)
            while not run.messages.empty():
                host.log(run.messages.get()[1])
        lines = self.run_scenario(scenario)
        self.assertIn('[1/3 - Wonder Boy] Executable created: C:/Jeux/wonder.exe', lines)

    def test_a_line_the_core_already_wrote_in_the_interface_language_is_turned_back(self):
        sentence = i18n.tr('newer_export', 'ja')
        self.assertNotEqual(sentence, i18n.tr('newer_export', 'en'))
        self.assertEqual(i18n.log_text(i18n.log_back(sentence, 'ja'), 'en'), i18n.tr('newer_export', 'en'))
        line = '[1/2 - Game] ' + sentence
        self.assertEqual(i18n.log_text(i18n.log_back(line, 'ja'), 'en'), '[1/2 - Game] ' + i18n.tr('newer_export', 'en'))
        self.assertEqual(i18n.log_back('[1/2 - Game] Executable created: x', 'ja'), '[1/2 - Game] Executable created: x')

    def test_a_pause_and_a_resume(self):
        def scenario(host):
            host.line, host.cancel, host.conversion_pause = object(), threading.Event(), None
            host.counts, host.watch_pause, host.resume = mock.Mock(), mock.Mock(), lambda: True
            with mock.patch('retrorecomp.conversion_pause.Pause'), mock.patch.object(threading, 'Thread'):
                host.op_pause()
            host.op_resume()
        lines = self.run_scenario(scenario)
        self.assertEqual(len(lines), 2)

    def test_a_base_update(self):
        def scenario(host):
            host.log(host.en.base_update_line({'version': '1.2', 'source': 'online', 'downloaded_bytes': 4096}))
            host.log(host.en.base_update_line({'version': '1.2'}))
            host.log(host.en.base_update_line({'cancelled': True}))
            host.log(host.en.base_update_line({'error': 'offline'}))
        self.run_scenario(scenario)

    def test_an_online_and_a_multiplayer_message(self):
        def scenario(host):
            host.log_tr('signed_out')
            host.log_tr('pseudonym_saved', name='Karl')
            host.log_tr('auto_send_failed', error=host.en.service_problem(ConnectionError('offline')))
            host.log_tr('mp_started') if 'mp_started' in i18n.STRINGS else None
        self.run_scenario(scenario)

    def test_the_failure_of_a_request_is_said_in_english_for_the_log_and_in_the_language_for_the_dialog(self):
        said_error = i18n.SaidError(i18n.tr('queue_save_failed', 'ja'), i18n.tr('queue_save_failed', 'en'))
        answer = ui_bridge.failure_answer(said_error, 'ja')
        self.assertEqual(answer['error_log'], i18n.tr('queue_save_failed', 'en'))
        self.assertFalse(answer['error'].isascii())
        self.assertEqual(ui_bridge.failure_answer(ValueError('Exécutable créé : C:/x.exe'), 'ja')['error_log'], 'Executable created: C:/x.exe')

    def test_the_window_gets_the_english_catalogue_only_when_it_is_not_in_english(self):
        self.assertEqual(ui_bridge.log_strings('en'), {})
        for language in ('ja', 'fr'):
            catalogue = ui_bridge.log_strings(language)
            self.assertEqual(catalogue['paused_log'], i18n.tr('paused_log', 'en'))
            self.assertNotEqual(catalogue['paused_log'], ui_bridge.interface_strings(language)['paused_log'])

    def test_the_conversion_log_file_is_english_too(self):
        with tempfile.TemporaryDirectory() as folder:
            path = game_logs.write_conversion_log('Wonder Boy', ['[1/1 - Wonder Boy] Exécutable créé : C:/x.exe'],
                                                  {'status': 'success', 'message': 'Exécutable créé : C:/x.exe'}, 'ja', None,
                                                  folder=Path(folder))
            text = path.read_text(encoding='utf-8')
        self.assertIn('Executable created: C:/x.exe', text)
        self.assertNotIn('Exécutable', text)


class NoFrenchLineOfTheCoreReachesTheLog(unittest.TestCase):
    ACCENTED = re.compile('[éèêëàâùûôîïç]')

    def sentences_of(self, name):
        """Every French sentence of a module (a string with an accent and three words, outside docstrings; an f-string's fields
        become a plain word): what batch.py and core.py can hand to the log, in a line or in a result's message."""
        tree = ast.parse((ROOT / 'retrorecomp' / name).read_text(encoding='utf-8'))
        skip = set()
        for node in ast.walk(tree):
            if isinstance(node, (ast.Module, ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and node.body \
                    and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant):
                skip.add(id(node.body[0].value))
            if isinstance(node, ast.JoinedStr):
                skip.update(id(part) for part in node.values)
        found = []
        for node in ast.walk(tree):
            if id(node) in skip:
                continue
            if isinstance(node, ast.JoinedStr):
                text = ''.join(part.value if isinstance(part, ast.Constant) else 'Word' for part in node.values)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                text = node.value
            else:
                continue
            if self.ACCENTED.search(text) and len(text.split()) >= 3:
                found.append((node.lineno, text))
        return found

    def test_no_french_sentence_of_batch_or_core_survives_log_text(self):
        untranslated, count = [], 0
        for name in ('batch.py', 'core.py'):
            for number, text in self.sentences_of(name):
                count += 1
                if self.ACCENTED.search(i18n.log_text(text, 'en')):
                    untranslated.append(f'{name}:{number}: {text}')
        self.assertGreater(count, 20, 'the scan finds the core\'s French')
        self.assertEqual(untranslated, [], 'a French line of the core with no English entry in i18n.LOG_TRANSLATIONS or LOG_PATTERNS')


class TheLogIsNotFedByTheInterfaceLanguage(unittest.TestCase):
    """A guard: a new `self.log(self.tr(` (or its Rust equivalent) is the log in the player's language again."""

    def test_no_python_call_writes_a_translated_sentence_in_the_log(self):
        bad = []
        pattern = re.compile(r"""(\.log\(\s*(self\.|bridge\.|window\.)?tr\(|messages\.put\(\(\s*'log',\s*(self\.|bridge\.|window\.)?tr\()""")
        for path in sorted((ROOT / 'retrorecomp').rglob('*.py')):
            for number, line in enumerate(path.read_text(encoding='utf-8').splitlines(), 1):
                if pattern.search(line):
                    bad.append(f'{path.relative_to(ROOT)}:{number}: {line.strip()}')
        self.assertEqual(bad, [], 'use log_tr / tr_en (the log is English in every language)')

    def test_no_rust_site_writes_the_interface_language_in_the_log(self):
        bad = []
        sink = re.compile(r'(log\.push|games\.log_line|\.say|log_line)\(&?([A-Za-z_][A-Za-z_0-9.()]*)')
        source = re.compile(r'(\.tr\(|\bstrings\.(f|t)\(|self\.ui\.tr\(|ui\.tr\()')
        for path in sorted((ROOT / 'gui' / 'src').glob('*.rs')):
            lines = path.read_text(encoding='utf-8').splitlines()
            tests_at = next((i for i, line in enumerate(lines) if line.startswith('#[cfg(test)]')), len(lines))
            for number, line in enumerate(lines[:tests_at]):
                found = sink.search(line)
                if not found:
                    continue
                text = found.group(2)
                if source.search(line):
                    bad.append(f'{path.name}:{number + 1}: {line.strip()}')
                    continue
                if re.fullmatch(r'[a-z_]+', text):
                    for before in reversed(lines[max(0, number - 8):number]):
                        if re.search(rf'\blet (mut )?{re.escape(text)}\b', before):
                            if source.search(before) and 'log_words' not in before and 'log_tr' not in before:
                                bad.append(f'{path.name}:{number + 1}: {text} from {before.strip()}')
                            break
        self.assertEqual(bad, [], 'use ui.log_tr / log_f / both (the log is English in every language)')


class BridgeLog(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        for patcher in (mock.patch.dict(os.environ, {'RETRO_RECOMP_DATA_DIR': self.folder.name}),
                        mock.patch.object(game_logs, '_SWALLOWED', set()), mock.patch.object(game_logs, '_PLACES', {}),
                        mock.patch.object(game_logs, '_BRIDGE_STATE', {'cut': False, 'lines': 0, 'full': False})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.path = Path(self.folder.name) / 'logs' / 'bridge.log'

    def test_a_swallowed_failure_is_written_with_its_place_without_a_stderr(self):
        try:
            raise TypeError('a bug')
        except TypeError as error:
            with mock.patch.object(sys, 'stderr', None):
                game_logs.swallowed('somewhere', error)
        text = self.path.read_text(encoding='utf-8')
        self.assertIn('[somewhere] TypeError: a bug', text)
        self.assertIn('test_log_english.py', text, 'the place, from the traceback')

    def test_it_is_also_on_stderr_when_there_is_one(self):
        import io
        with mock.patch.object(sys, 'stderr', io.StringIO()) as stream:
            game_logs.swallowed('somewhere', TypeError('a bug'))
        self.assertEqual(stream.getvalue(), '[somewhere] TypeError: a bug\n')

    def test_a_normal_failure_leaves_nothing(self):
        game_logs.swallowed('somewhere', ConnectionError('offline'))
        game_logs.swallowed('somewhere', ValueError('expected'), ValueError)
        self.assertFalse(self.path.exists())

    def test_no_secret_token_or_address_is_written(self):
        error = RuntimeError('sign-in as arthur@example.com failed (code 404): token=abcdef123456 password: hunter2 '
                             'Authorization: Bearer abc.def key ABCDEFGHIJKLMNOPQRSTUVWXYZ012345')
        with mock.patch.object(sys, 'stderr', None):
            game_logs.swallowed('online', error)
        text = self.path.read_text(encoding='utf-8')
        for secret in ('arthur@example.com', 'abcdef123456', 'hunter2', 'abc.def', 'ABCDEFGHIJKLMNOPQRSTUVWXYZ012345'):
            self.assertNotIn(secret, text)
        self.assertIn('code 404', text, 'an ordinary number after the word « code » is not a secret')

    def test_an_error_at_each_frame_or_each_file_does_not_fill_the_file(self):
        stream = mock.patch.object(sys, 'stderr', None)
        stream.start()
        self.addCleanup(stream.stop)
        for number in range(500):
            game_logs.swallowed('each frame', ValueError(f'frame {number}'))
            game_logs.swallowed(f'place {number}', ValueError('same'))
        lines = self.path.read_text(encoding='utf-8').splitlines()
        self.assertLessEqual(len(lines), 2 * (game_logs.PER_RUN + 2) + 10)
        self.assertLess(sum('each frame' in line for line in lines), 10)

    def test_the_file_is_cut_at_the_start(self):
        self.path.parent.mkdir(parents=True)
        self.path.write_bytes(b'x' * (game_logs.KEEP_BYTES * 3))
        with mock.patch.object(threading, 'excepthook', threading.excepthook), mock.patch.object(sys, 'excepthook', sys.excepthook), \
                mock.patch.dict(game_logs._BRIDGE_STATE, {'hooks': False}):
            game_logs.start_bridge_log()
        self.assertLessEqual(self.path.stat().st_size, game_logs.KEEP_BYTES + 1024)

    def test_an_uncaught_thread_error_is_written(self):
        with mock.patch.object(threading, 'excepthook', lambda args: None), mock.patch.object(sys, 'excepthook', lambda *a: None), \
                mock.patch.dict(game_logs._BRIDGE_STATE, {'hooks': False}), mock.patch.object(sys, 'stderr', None):
            game_logs.start_bridge_log()

            def fail():
                raise KeyError('uncaught here')
            thread = threading.Thread(target=fail, name='probe')
            thread.start()
            thread.join()
        self.assertIn('[thread probe] KeyError', self.path.read_text(encoding='utf-8'))

    def test_the_helper_never_raises(self):
        with mock.patch.object(game_logs, 'bridge_log_path', side_effect=RuntimeError('no folder')):
            game_logs.swallowed('x', ValueError('y'))
            self.assertFalse(game_logs.record_exception('nothing being handled'))


if __name__ == '__main__':
    unittest.main()
