"""The command line for people and agents (docs/COMMAND_LINE.md): `games`, `play`, `bundle`, `covers`, `sync`, `profile` and `doctor`, the
versioned `--json` envelope, the exit codes and the redaction of the diagnostic bundle. No ROM, no conversion, no network, no
window: a fake collection in a scratch folder, `Popen`, the box-art search, the cover apply and the base sync replaced."""
import contextlib
import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import zipfile
from unittest.mock import Mock, patch

from retrorecomp import base_sync, cli_commands, cli_doctor, cli_support as cli, game_profiles
from retrorecomp.compiled_games import Game, Inventory
from retrorecomp.platforms import target_id

BASE = '[Interface]\nlanguage=fr\n\n[MasterSystem.Video]\nfilter=2\n'


ENSURE_BUILD_TOOLS = cli_commands.ensure_build_tools


def run(*argv, inventory=None):
    """RetroRecomp.main() with this command line; (exit code, stdout text, stderr text).

    Linux: `convert`, `batch`, `recipe apply` and `setup` never install Retro-Anvil from a test (a real download into the
    real datas/tools, then on PATH for every later test): a test that checks that step patches ensure_build_tools itself."""
    import RetroRecomp
    out, err = io.StringIO(), io.StringIO()
    patches = [patch('sys.argv', ['RetroRecomp.py', *map(str, argv)]), contextlib.redirect_stdout(out),
               contextlib.redirect_stderr(err)]
    if cli_commands.ensure_build_tools is ENSURE_BUILD_TOOLS:
        patches.append(patch.object(cli_commands, 'ensure_build_tools'))
    if inventory is not None:
        patches.append(patch('retrorecomp.cli_commands.load_inventory', return_value=(inventory, {})))
    with contextlib.ExitStack() as stack:
        for item in patches:
            stack.enter_context(item)
        try:
            code = RetroRecomp.main()
        except SystemExit as stop:
            code = stop.code
    return code, out.getvalue(), err.getvalue()


class Fixture(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.inventory = Inventory(self.root / 'datas' / 'compiled-games.json')
        self.games = {}
        for system, folder, title, name in (('sms', 'Master System', 'Alex Kidd', 'a'), ('gb', 'Game Boy', 'Tetris', 'b'),
                                            ('sms', 'Master System', 'Alex Kidd in Shinobi World', 'c')):
            exe = self.root / 'Games' / folder / f'{title}.exe'
            (exe.parent / 'datas').mkdir(parents=True, exist_ok=True)
            exe.write_bytes(b'MZ')
            (exe.parent / 'datas' / 'Retro-Recomp.ini').write_text(BASE, encoding='utf-8', newline='')
            game = Game(str(exe), system, name * 64, title, version='1.10.1', target=target_id(), status='covered',
                        level='standard', report=str(exe.parent / 'datas' / 'reports' / title / 'conversion-report.json'))
            self.inventory.remember(game)
            self.games[title] = game
        self.inventory.save()


class Envelope(unittest.TestCase):
    def test_the_envelope_keys_and_the_exit_codes_are_stable(self):
        self.assertEqual(list(cli.envelope('games', 0, {'a': 1})),
                         ['schema', 'command', 'ok', 'exit_code', 'status', 'result', 'error'])
        refused = cli.envelope('play', cli.REFUSED, None, 'no such game')
        self.assertEqual((refused['schema'], refused['ok'], refused['exit_code'], refused['status']), (3, False, 5, 'refused'))
        self.assertEqual(refused['error'], {'message': 'no such game'})
        self.assertEqual({0: 'ok', 1: 'failed', 2: 'usage', 3: 'missing_dependency', 4: 'conversion_failed', 5: 'refused',
                          6: 'network_unavailable'}, cli.EXIT_CODES)

    def test_an_error_gets_its_code(self):
        from retrorecomp.core import ConversionError
        import urllib.error
        self.assertEqual(cli.exit_code_for(ConversionError('Missing Linux build tools: cmake')), cli.MISSING_DEPENDENCY)
        self.assertEqual(cli.exit_code_for(ConversionError('the compiler stopped')), cli.CONVERSION_FAILED)
        self.assertEqual(cli.exit_code_for(ValueError('not a ROM')), cli.REFUSED)
        self.assertEqual(cli.exit_code_for(FileNotFoundError('x')), cli.REFUSED)
        self.assertEqual(cli.exit_code_for(urllib.error.URLError('down')), cli.NETWORK_UNAVAILABLE)
        self.assertEqual(cli.exit_code_for(PermissionError('x')), cli.FAILED)

    def test_a_wrong_option_is_a_usage_error_and_json_goes_before_or_after_the_command(self):
        self.assertEqual(run('games', '--status', 'bogus')[0], cli.USAGE)
        self.assertEqual(run('nothing')[0], cli.USAGE)
        fixture = Fixture('setUp')
        fixture.setUp()
        self.addCleanup(fixture.temp.cleanup)
        for argv in (('--json', 'games'), ('games', '--json')):
            code, out, _ = run(*argv, inventory=fixture.inventory)
            self.assertEqual((code, json.loads(out)['command']), (0, 'games'))

    def test_an_empty_path_is_a_usage_error_never_the_current_folder(self):
        # A quoting mistake once left an empty word, which Path('') turns into the current folder (6 Dec 2026).
        with patch('RetroRecomp.discover_games', side_effect=AssertionError('scanned a folder')),                 patch('RetroRecomp.identify_all', side_effect=AssertionError('identified a path')):
            for argv in (('batch', ''), ('batch', '--rom-dir', ' '), ('inspect', ''), ('convert', '')):
                code, _, err = run(*argv)
                self.assertEqual(code, cli.USAGE, argv)
                self.assertIn('empty path', err)

    def test_a_refused_input_prints_the_envelope_under_json_and_one_line_otherwise(self):
        code, out, err = run('inspect', Path(tempfile.gettempdir()) / 'no-such-rom.sms', '--json')
        self.assertEqual(code, cli.REFUSED)
        answer = json.loads(out)
        self.assertEqual((answer['ok'], answer['status']), (False, 'refused'))
        self.assertEqual(err, '')
        code, out, err = run('inspect', Path(tempfile.gettempdir()) / 'no-such-rom.sms')
        self.assertEqual((code, out), (cli.REFUSED, ''))
        self.assertTrue(err.startswith('Retro-Recomp: '))

    def test_a_console_is_attached_only_by_a_packaged_windows_program(self):
        self.assertEqual(cli.attach_console(['games']), '')
        with patch.object(sys, 'frozen', True, create=True), patch('os.name', 'posix'):
            self.assertEqual(cli.attach_console(['games']), '')


class AnswerAlone(unittest.TestCase):
    def test_what_a_module_prints_never_reaches_the_answer(self):
        """A module's own `print` (« Downloading pinned … », a first conversion's) goes to stderr under --json, on an answer and on a failure."""
        def says(answer):
            def command(args):
                print('Downloading pinned someone/engine sources…')
                return answer(args)
            return command
        for answer, code in ((lambda args: cli.emit(args, 'folder-icons', {'folder_icons': 'on'}), cli.OK),
                             (lambda args: cli.fail(args, 'folder-icons', cli.FAILED, 'no room'), cli.FAILED)):
            with patch.object(cli_commands, 'cmd_folder_icons', says(answer)):
                got, out, error = run('folder-icons', '--json')
                self.assertEqual((got, json.loads(out)['exit_code']), (code, code))
                self.assertIn('Downloading pinned', error)
                self.assertIn('Downloading pinned', run('folder-icons')[1])          # without --json, where it always was


class Games(Fixture):
    def test_the_list_has_stable_keys_and_filters(self):
        code, out, _ = run('games', '--json', inventory=self.inventory)
        answer = json.loads(out)
        self.assertEqual((code, answer['schema'], answer['result']['count']), (0, 3, 3))
        row = answer['result']['games'][0]
        for key in ('title', 'system', 'machine', 'version', 'status', 'level', 'executable', 'report', 'custom_settings',
                    'custom_settings_ticked', 'custom_settings_profile', 'custom_settings_supported', 'exists', 'favorite'):
            self.assertIn(key, row)
        code, out, _ = run('games', '--json', '--system', 'gb', inventory=self.inventory)
        self.assertEqual([g['title'] for g in json.loads(out)['result']['games']], ['Tetris'])
        code, out, _ = run('games', '--json', '--status', 'missing', inventory=self.inventory)
        self.assertEqual(json.loads(out)['result']['count'], 0)

    def test_each_game_says_its_core(self):
        """From its report: `core` from 1.15.2, `backend` before; the name alone for a machine with one core."""
        for title, report in (('Alex Kidd', {'core': 'functions', 'backend': 'functions'}),
                              ('Alex Kidd in Shinobi World', {'backend': 'banked'})):
            path = Path(self.games[title].report)
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps(report), encoding='utf-8')
        code, out, _ = run('games', '--json', inventory=self.inventory)
        found = {row['title']: (row['core'], row['core_name']) for row in json.loads(out)['result']['games']}
        self.assertEqual(found, {'Alex Kidd': ('functions', 'Functions (smsggrecomp, mstan)'),
                                 'Alex Kidd in Shinobi World': ('banked', 'RR-Banked'), 'Tetris': (None, 'gb-recompiled (arcanite24)')})
        Path(self.games['Alex Kidd'].report).write_text(json.dumps({'core': 'gone'}), encoding='utf-8')
        _, out, _ = run('games', '--json', inventory=self.inventory)
        gone = next(row for row in json.loads(out)['result']['games'] if row['title'] == 'Alex Kidd')
        self.assertEqual((gone['core'], gone['core_name']), (None, None), 'a core this version does not declare')
        _, out, _ = run('games', inventory=self.inventory)
        self.assertIn('CORE', out)
        self.assertIn('RR-Banked', out)
        _, out, _ = run('games', '--system', 'gb', inventory=self.inventory)
        self.assertIn('gb-recompiled (arcanite24)', out)

    def test_a_core_has_its_value_only_where_there_is_a_choice(self):
        report = self.root / 'conversion-report.json'
        report.write_text(json.dumps({'core': 'beetle'}), encoding='utf-8')
        game = Game(str(self.root / 'Game.exe'), 'psx', 'd' * 64, 'Game', report=str(report))
        with patch('retrorecomp.psxr_engine.offered', return_value=False):
            self.assertEqual(cli_commands.game_core(game), (None, 'Beetle PSX (libretro)'))
        with patch('retrorecomp.psxr_engine.offered', return_value=True):
            self.assertEqual(cli_commands.game_core(game)[0], 'beetle')

    def test_the_text_list_names_each_game(self):
        code, out, _ = run('games', inventory=self.inventory)
        self.assertEqual(code, 0)
        self.assertIn('Tetris', out)
        self.assertIn('TITLE', out)

    def test_scan_runs_the_lists_own_scan(self):
        with patch('retrorecomp.compiled_games.scan') as scan, patch('retrorecomp.compiled_games.Inventory',
                                                                      return_value=self.inventory):
            cli_commands.load_inventory(scan=True)
        scan.assert_called_once()


class MeasuredGames(unittest.TestCase):
    """A core in development measured the game and published none: one meaning for `convert` and `batch`, exit code 0."""

    def ran(self, command, status, *more, prepare=None):
        row = {'title': 'Game', 'system': 'gb', 'sha256': 'a' * 64, 'status': status, 'message': 'Nothing was published.'}
        with tempfile.TemporaryDirectory() as folder:
            rom = Path(folder) / 'game.gb'
            rom.write_bytes(b'authored')
            item = Mock(path=rom, title='Game', system='gb', sha256='a' * 64, error='', skipped=False, unknown=False)
            record = {'games': [row], 'requested': 1, 'succeeded': 0, 'failed': int(status == 'error'), 'current': 0, 'existing': 0,
                      'pending': 0, 'measured': int(status == 'measured')}
            with patch('RetroRecomp.identify_all', return_value=[item]), patch('RetroRecomp.convert_batch', return_value=record), \
                    patch.object(cli_commands, 'ensure_build_tools'), patch('retrorecomp.conversion_counts.after_run'), \
                    patch('retrorecomp.shared_batch.prepare', side_effect=prepare, return_value={'paths': {}, 'summary': None, 'error': None, 'base': None}), \
                    patch('retrorecomp.shared_batch.start_source'), patch('retrorecomp.shared_batch.rom_keys', return_value=[]):
                code, out, err = run(command, rom, '--output', folder, '--json', *more)
        return code, json.loads(out), err

    def test_it_is_a_command_that_ended_well_and_says_so(self):
        code, answer, _ = self.ran('convert', 'measured')
        self.assertEqual((code, answer['ok'], answer['status'], answer['result']['status']), (0, True, 'ok', 'measured'))
        code, answer, err = self.ran('batch', 'measured')
        self.assertEqual((code, answer['ok'], answer['result']['games'][0]['status']), (0, True, 'measured'))
        self.assertIn('1 measured without a game', err)

    def test_a_first_batch_says_the_base_it_downloads_and_how_far_it_is(self):
        """434 MB came without a word (29 December 2026): the size before the first byte, then the steps, on stderr."""
        seen = []

        def prepare(keys, enabled, progress=None):
            progress('base_ask', 0, 0)
            progress('base_plan', None, {'version': 31, 'bytes': 434_000_000})
            seen.append(len(sys.stderr.getvalue().splitlines()))
            for done in (0, 217, 434):
                progress('base_full', done * 1_000_000, 434_000_000)
            progress('base', 1, 1)
            return {'paths': {}, 'summary': None, 'error': None, 'base': None}
        for language, unit, first in (('en', 'MB', 'Shared base: installing no. 31 (434.0 MB to download).'),
                                      ('fr', 'Mo', 'Base commune : installation de la version 31 (434.0 Mo à télécharger).')):
            code, answer, err = self.ran('batch', 'measured', '--language', language, prepare=prepare)
            lines = err.splitlines()
            self.assertEqual((code, answer['ok']), (0, True))
            self.assertEqual(lines[1], first)
            self.assertEqual(seen.pop(), 2, 'said before the download')
            self.assertIn(f'434.0 {unit} / 434.0 {unit}', lines[3])

    def test_a_failure_stays_one(self):
        for command in ('convert', 'batch'):
            self.assertEqual(self.ran(command, 'error')[0], cli.CONVERSION_FAILED, command)


class Bundle(Fixture):
    """`bundle`: the games of the collection by title, the assembly (bundle.assemble, replaced here) and what is said."""
    def made(self, *titles, assemble):
        args = Mock(json=True, command='bundle', games=list(titles), system_one=None)
        args.name = 'Box'
        with patch('retrorecomp.cli_commands.load_inventory', return_value=(self.inventory, {})), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli_commands.cmd_bundle(args, assemble=assemble)
        return code, json.loads(out.getvalue())

    def test_the_games_go_by_title_and_the_left_out_are_said_in_words(self):
        from retrorecomp import bundle
        seen = {}

        def assemble(name, executables, *, reports, titles, emit):
            seen.update(name=name, executables=executables, titles=titles)
            return bundle.Assembly(Path(executables[0]).parent / 'Box.exe', Path('folder'), {'system': 'sms'}, titles[:1],
                                   [(titles[1], 'c.exe', 'bundle_refused_old')], ['icon: kept'])
        code, answer = self.made('Alex Kidd', 'Alex Kidd in Shinobi World', assemble=assemble)
        self.assertEqual(code, cli.OK)
        self.assertEqual(seen['name'], 'Box')
        self.assertEqual(seen['executables'], [Path(self.games[t].executable) for t in ('Alex Kidd', 'Alex Kidd in Shinobi World')])
        result = answer['result']
        self.assertEqual(result['games'], ['Alex Kidd'])
        self.assertEqual(result['refused'][0]['reason'], 'bundle_refused_old')
        self.assertEqual(result['refused'][0]['words'], 'converted before bundles, convert it again')
        self.assertEqual(result['warnings'], ['icon: kept'])

    def test_a_refused_bundle_has_the_refused_code_and_its_reason(self):
        from retrorecomp import bundle

        def assemble(*args, **kwargs):
            raise bundle.BundleRefused('bundle_too_few', 'x')
        code, answer = self.made('Alex Kidd', 'Tetris', assemble=assemble)
        self.assertEqual(code, cli.REFUSED)
        self.assertEqual(answer['result']['reason'], 'bundle_too_few')


class Play(Fixture):
    def started(self, *argv, wait=0, inventory=None):
        process = Mock()
        process.wait.return_value = wait
        popen = Mock(return_value=process)
        args = Mock(json=True, command='play', game=argv[0], system_one=None, profile=None, headless=False, timeout=None)
        for index, flag in enumerate(argv[1:]):
            setattr(args, flag[0], flag[1])
        with patch('retrorecomp.cli_commands.load_inventory', return_value=(inventory or self.inventory, {})), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli_commands.cmd_play(args, popen=popen)
        return code, popen, out.getvalue()

    def test_a_game_is_started_by_title_and_returns_its_exit_code_and_log(self):
        code, popen, out = self.started('Tetris', wait=7)
        self.assertEqual(code, 7)
        answer = json.loads(out)
        self.assertEqual((answer['command'], answer['exit_code'], answer['status']), ('play', 7, 'game_exit'))
        self.assertTrue(answer['result']['log'].endswith('.log'))
        self.assertEqual(popen.call_args.args[0], [self.games['Tetris'].executable])
        self.assertEqual(popen.call_args.kwargs['cwd'], Path(self.games['Tetris'].executable).parent)

    def test_the_profile_follows_the_tick_and_can_be_forced_either_way(self):
        game = self.games['Alex Kidd']
        game_profiles.create_profile(game)
        self.inventory.set_custom_settings(game, True)
        _, popen, _ = self.started('Alex Kidd')
        self.assertEqual(popen.call_args.kwargs['env'][game_profiles.ENV], 'Alex Kidd.ini')
        _, popen, _ = self.started('Alex Kidd', ('profile', False))
        self.assertNotIn(game_profiles.ENV, popen.call_args.kwargs['env'])
        self.assertEqual(popen.call_args.kwargs['env'][game_profiles.SHARED_ENV], '1')     # not the game's own switch either
        self.inventory.set_custom_settings(game, False)
        _, popen, _ = self.started('Alex Kidd', ('profile', True))
        self.assertEqual(popen.call_args.kwargs['env'][game_profiles.ENV], 'Alex Kidd.ini')

    def test_asking_for_a_profile_a_game_does_not_have_is_refused(self):
        code, popen, out = self.started('Tetris', ('profile', True))
        self.assertEqual(code, cli.REFUSED)
        popen.assert_not_called()

    def test_headless_sets_the_sdl_drivers(self):
        _, popen, _ = self.started('Tetris', ('headless', True))
        env = popen.call_args.kwargs['env']
        self.assertEqual((env['SDL_VIDEODRIVER'], env['SDL_AUDIODRIVER']), ('offscreen', 'dummy'))
        self.assertEqual(env['RETRORECOMP_NO_RESUME'], '1')    # never the game's last session (HOST_KIT D38)

    def test_a_timeout_stops_the_game_and_says_so(self):
        process = Mock()
        process.wait.side_effect = [subprocess.TimeoutExpired('game', 1), 0]
        args = Mock(json=True, command='play', game='Tetris', system_one=None, profile=None, headless=True, timeout=1)
        with patch('retrorecomp.cli_commands.load_inventory', return_value=(self.inventory, {})), \
                contextlib.redirect_stdout(io.StringIO()) as out:
            code = cli_commands.cmd_play(args, popen=Mock(return_value=process))
        self.assertEqual(code, cli_commands.PLAY_TIMEOUT_CODE)
        process.terminate.assert_called_once()
        self.assertTrue(json.loads(out.getvalue())['result']['timed_out'])

    def test_unknown_ambiguous_and_foreign_games_are_refused_without_starting_anything(self):
        for name in ('Nothing', 'Alex Kidd in', 'Alex'):
            code, popen, _ = self.started(name) if name != 'Alex' else self.started(name)
            popen.assert_not_called() if code == cli.REFUSED else None
        code, popen, _ = self.started('Alex')
        self.assertEqual(code, cli.REFUSED)                      # two games have « Alex » in their title
        code, popen, _ = self.started('Nothing')
        self.assertEqual(code, cli.REFUSED)
        self.games['Tetris'].target = 'other-platform'
        code, popen, _ = self.started('Tetris')
        self.assertEqual(code, cli.REFUSED)
        popen.assert_not_called()


class Profile(Fixture):
    def call(self, game, action):
        code, out, _ = run('profile', game, action, '--json', inventory=self.inventory)
        return code, json.loads(out)

    def test_enable_disable_reset_and_show(self):
        game = self.games['Tetris']
        code, answer = self.call('Tetris', 'show')
        self.assertEqual((code, answer['result']['active'], answer['result']['profile_exists']), (0, False, False))
        code, answer = self.call('Tetris', 'enable')
        self.assertEqual((code, answer['result']['active'], answer['result']['profile_exists']), (0, True, True))
        self.assertTrue(game_profiles.has_profile(game.executable))
        self.assertTrue(self.inventory.games[game.key].custom_settings)
        profile = game_profiles.profile_path(game.executable)
        profile.write_text(profile.read_text(encoding='utf-8') + '[Mine]\nx=1\n', encoding='utf-8')
        code, answer = self.call('Tetris', 'disable')
        self.assertEqual((code, answer['result']['active'], answer['result']['profile_exists']), (0, False, True))
        self.assertIn('[Mine]', profile.read_text(encoding='utf-8'))                  # untick keeps the profile
        self.call('Tetris', 'reset')
        self.assertNotIn('[Mine]', profile.read_text(encoding='utf-8'))               # reset copies the settings again

    def test_reset_without_a_profile_and_an_old_export_are_refused(self):
        self.assertEqual(self.call('Tetris', 'reset')[0], cli.REFUSED)
        self.games['Tetris'].version = '1.10.0'
        self.inventory.remember(self.games['Tetris'])
        self.assertEqual(self.call('Tetris', 'enable')[0], cli.REFUSED)


class Covers(Fixture):
    def test_search_runs_the_front_ends_search_for_games_without_a_saved_cover(self):
        found = []
        def online(cards, game):
            found.append(game.title)
            if game.title == 'Tetris':
                raise ValueError('No front cover found')
            return b'png'
        with patch('retrorecomp.game_details.Cards.online_cover', online), \
                patch('retrorecomp.cover_sources.quota_returns', return_value=None):
            code, out, _ = run('covers', '--json', inventory=self.inventory)
        result = json.loads(out)['result']
        self.assertEqual((code, result['candidates'], result['found'], result['not_found']), (0, 3, 2, 1))
        self.assertEqual(sorted(found), sorted(self.games))
        self.assertEqual({row['result'] for row in result['games']}, {'found', 'not_found'})

    def test_dry_run_searches_nothing_and_the_github_limit_defers_the_rest(self):
        with patch('retrorecomp.game_details.Cards.online_cover') as online:
            code, out, _ = run('covers', '--dry-run', '--json', inventory=self.inventory)
            self.assertEqual(json.loads(out)['result']['games'][0]['result'], 'would_search')
            with patch('retrorecomp.cover_sources.quota_returns', return_value=4102444800.0):
                code, out, _ = run('covers', '--json', inventory=self.inventory)
        online.assert_not_called()
        result = json.loads(out)['result']
        self.assertEqual((result['deferred'], result['found']), (3, 0))
        self.assertTrue(result['github_limit_returns_at'])

    def test_when_every_host_is_unreachable_the_code_says_so(self):
        from retrorecomp.cover_sources import CoverServiceError
        with patch('retrorecomp.game_details.Cards.online_cover', side_effect=CoverServiceError('down', down=True)), \
                patch('retrorecomp.cover_sources.quota_returns', return_value=None):
            code, out, _ = run('covers', '--json', inventory=self.inventory)
        self.assertEqual(code, cli.NETWORK_UNAVAILABLE)
        self.assertEqual(json.loads(out)['result']['unavailable'], 3)

    def test_one_named_game_only(self):
        with patch('retrorecomp.game_details.Cards.online_cover', return_value=b'png') as online, \
                patch('retrorecomp.cover_sources.quota_returns', return_value=None):
            run('covers', 'Tetris', '--json', inventory=self.inventory)
        self.assertEqual(online.call_count, 1)

    def test_apply_dry_run_lists_and_writes_nothing_and_apply_uses_the_windows_function(self):
        ready = (self.games['Tetris'], b'png')
        plan = {'ready': [ready], 'without': [self.games['Alex Kidd']], 'busy': [], 'same': []}
        with patch('retrorecomp.cover_apply.plan', return_value=plan), \
                patch('retrorecomp.cover_apply.apply_cover') as apply:
            code, out, _ = run('covers', 'apply', '--dry-run', '--json', inventory=self.inventory)
            result = json.loads(out)['result']
            self.assertEqual([g['title'] for g in result['would_change']], ['Tetris'])
            self.assertEqual(len(result['without_cover']), 1)
            apply.assert_not_called()
            apply.return_value = Mock(applied=True)
            code, out, _ = run('covers', 'apply', '--json', inventory=self.inventory)
        self.assertEqual(code, 0)
        apply.assert_called_once()
        self.assertEqual(apply.call_args.args[:2], ready)
        self.assertEqual(len(json.loads(out)['result']['applied']), 1)

    def test_apply_leaving_a_game_as_it_was_is_a_refusal(self):
        plan = {'ready': [(self.games['Tetris'], b'png')], 'without': [], 'busy': [], 'same': []}
        with patch('retrorecomp.cover_apply.plan', return_value=plan), \
                patch('retrorecomp.cover_apply.apply_cover', return_value=Mock(applied=False, reason='cover_apply_busy', detail='')):
            code, out, _ = run('covers', 'apply', '--json', inventory=self.inventory)
        self.assertEqual(code, cli.REFUSED)
        self.assertEqual(json.loads(out)['result']['refused'][0]['reason'], 'cover_apply_busy')


class Sync(Fixture):
    def record(self, **fields):
        return {'base': {'version': 12, 'previous': 11, 'downloaded_bytes': 99, 'error': None}, 'signed_in': True,
                'sign_in_needed': False, 'sent': None, 'pending_games': 0, 'error': None, **fields}

    def test_the_command_calls_the_menus_sync_and_reports_without_prompting(self):
        with patch('retrorecomp.base_sync.sync', return_value=self.record(sent={'games': 2}, pending_games=2)) as sync:
            code, out, _ = run('sync', '--json', inventory=self.inventory)
        self.assertEqual(code, 0)
        self.assertEqual(sync.call_args.kwargs['send'], True)
        result = json.loads(out)['result']
        self.assertEqual((result['base_version'], result['sent']), (12, {'games': 2}))
        with patch('retrorecomp.base_sync.sync', return_value=self.record()) as sync:
            run('sync', '--no-send', inventory=self.inventory)
        self.assertEqual(sync.call_args.kwargs['send'], False)

    def test_a_player_who_is_not_signed_in_is_told_and_offline_has_its_own_code(self):
        signed_out = self.record(signed_in=False, sign_in_needed=True, pending_games=None)
        with patch('retrorecomp.base_sync.sync', return_value=signed_out):
            code, out, _ = run('sync', inventory=self.inventory)
        self.assertEqual(code, 0)
        self.assertIn('sign-in', out)
        offline = self.record(base={'version': None, 'error': 'offline'}, error='offline', signed_in=False)
        with patch('retrorecomp.base_sync.sync', return_value=offline):
            self.assertEqual(run('sync', inventory=self.inventory)[0], cli.NETWORK_UNAVAILABLE)

    def test_the_base_steps_are_said_and_the_json_envelope_does_not_change(self):
        """As in the window (2 December 2026): a line when a step begins and ends, few between; stderr under --json."""
        from retrorecomp import online

        def update(progress=None):
            progress('base_ask', 0, 0)
            progress('base_plan', 30, {'version': 31, 'bytes': 3_000_000})
            for done in range(0, 4):
                progress('base_full', done * 1_000_000, 3_000_000)
            for done in range(0, 101):
                progress('base_install', done, 100)
            progress('base_done', 31, 3 << 20)
            return {'version': 31, 'previous': 30, 'downloaded_bytes': 3 << 20, 'source': 'full', 'error': None}
        steps = ['Updating the shared base...', 'Shared base: asking the service for its version...',
                 'Shared base: updating from no. 30 to no. 31 (3.0 MB to download).',
                 'Shared base: downloading the complete base 0 / 3.0 MB',
                 'Shared base: downloading the complete base 3.0 MB / 3.0 MB',
                 'Shared base: installing 0 / 100 games', 'Shared base: installing 100 / 100 games']
        with patch.object(online, 'update_base', side_effect=update), patch.object(online, 'account', return_value=None):
            code, out, err = run('sync', inventory=self.inventory)
            self.assertEqual((code, out.splitlines()[:len(steps)], err), (0, steps, ''))
            self.assertTrue(out.isascii(), 'a console without the character must not stop the sync')
            code, out, err = run('sync', '--json', inventory=self.inventory)
        self.assertEqual((code, err.splitlines()), (0, steps))
        self.assertEqual(set(json.loads(out)['result']), {
            'base_version', 'base_previous', 'base_downloaded_bytes', 'base_error', 'base_needed_bytes',
            'base_free_bytes', 'base_host', 'base_received_bytes', 'base_file_bytes', 'base_store', 'signed_in', 'sign_in_needed',
            'pending_games', 'sent', 'error'})

    def test_the_sync_steps(self):
        from retrorecomp import online
        steps = []
        with patch.object(online, 'update_base', return_value={'version': 3, 'error': None}), \
                patch.object(online, 'account', return_value=None):
            record = base_sync.sync(self.inventory, {}, None, say=steps.append)
        self.assertEqual((record['sign_in_needed'], record['sent'], steps), (True, None, ['base']))
        with patch.object(online, 'update_base', return_value={'version': 3, 'error': 'offline'}):
            self.assertEqual(base_sync.sync(self.inventory, {}, None)['error'], 'offline')
        collected = {'games': 1}
        with patch.object(online, 'update_base', return_value={'version': 3, 'error': None}), \
                patch.object(online, 'account', return_value={'token': 'rr1_x'}), \
                patch('retrorecomp.base_sync.discoveries_collector', return_value=lambda: collected), \
                patch.object(online, 'pending', return_value={'games': 1}), \
                patch.object(online, 'send', return_value={'games': 1}) as send:
            record = base_sync.sync(self.inventory, {}, None)
        send.assert_called_once()
        self.assertEqual(record['sent'], {'games': 1})
        with patch.object(online, 'update_base', return_value={'version': 3, 'error': None}), \
                patch.object(online, 'account', return_value={'token': 'rr1_x'}), \
                patch('retrorecomp.base_sync.discoveries_collector', return_value=lambda: collected), \
                patch.object(online, 'pending', return_value={'games': 1}), \
                patch.object(online, 'send', side_effect=online.ServiceConnectionError()):
            self.assertEqual(base_sync.sync(self.inventory, {}, None)['error'], 'offline')


class Doctor(unittest.TestCase):
    def test_the_bundle_holds_no_personal_data_and_says_what_it_redacted(self):
        import getpass
        user = getpass.getuser()
        if len(user) < 3:
            self.skipTest('a user name too short to be redacted')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            games = root / 'datas' / 'logs' / 'games'
            games.mkdir(parents=True)
            (games / 'Tetris-20261128-100000.log').write_text(
                f'[host] opened C:\\Users\\{user}\\Documents\\roms\\Tetris.gb\n[host] mail {user}@example.org\n'
                '[session] token rr1_AbCdEf123456789 peer 203.0.113.7 and 2001:db8:85a3:0:0:8a2e:370:7334 local 192.168.1.5\n'
                '[host] ok 12:34:56 version 1.10.0\n', encoding='utf-8')
            conversions = root / 'datas' / 'logs' / 'conversions'
            conversions.mkdir(parents=True)
            (conversions / 'Tetris-20261204-100000.log').write_text(
                f'ROM: C:\\Users\\{user}\\roms\\Tetris.gb\nResult: error: no room left\n', encoding='utf-8')
            output = root / 'bundle.zip'
            with patch('retrorecomp.game_logs.logs_folder', return_value=root / 'datas' / 'logs'), \
                    patch('retrorecomp.cli_doctor.dependencies', return_value={
                        'ready': True, 'unready': [], 'toolchain': {'cmake': 'cmake', 'generator': 'Ninja', 'active': 'llvm'},
                        'toolchain_error': None, 'pins': []}), \
                    patch('retrorecomp.cli_doctor.last_batch', return_value=None), \
                    contextlib.redirect_stdout(io.StringIO()) as out:
                code, _, _ = run('doctor', '--output', output, '--json')
            self.assertEqual(code, 0)
            names = zipfile.ZipFile(output).namelist()
            self.assertIn('doctor.json', names)
            self.assertIn('logs/games/Tetris-20261128-100000.log', names)
            self.assertIn('logs/conversions/Tetris-20261204-100000.log', names)      # what a conversion said, too
            everything = ''.join(zipfile.ZipFile(output).read(name).decode('utf-8') for name in names)
            for secret in (user, 'rr1_AbCdEf123456789', '203.0.113.7', '192.168.1.5', '2001:db8', '@example.org'):
                self.assertNotIn(secret, everything, secret)
            self.assertIn('<token>', everything)
            self.assertIn('<ip>', everything)
            self.assertIn('12:34:56', everything)                         # a time is not an address
            report = json.loads(zipfile.ZipFile(output).read('doctor.json'))
            self.assertTrue(any('e-mail' in line for line in report['redacted']))
            self.assertEqual(report['schema'], 2)
            self.assertEqual(sorted(report['shared_base']), ['bytes', 'copy_version', 'files', 'missing', 'store', 'version'])
            self.assertIn('Shared base: ', zipfile.ZipFile(output).read('doctor.txt').decode('utf-8'))
            budget = report['resources']['budget']       # what "Automatic" meant on this PC (docs/COMMAND_LINE.md)
            self.assertGreaterEqual(budget['max_conversions'], budget['automatic_conversions'])
            self.assertGreaterEqual(budget['automatic_conversions'], 1)
            self.assertIn('total_memory_mb', report['resources'])
            self.assertIn('conversions at once: automatic', zipfile.ZipFile(output).read('doctor.txt').decode('utf-8'))

    def test_a_folder_bundle_and_the_not_ready_code(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch('retrorecomp.cli_doctor.last_batch', return_value=None):
                code, out, _ = run('doctor', '--output', Path(temp) / 'bundle', '--json')
            answer = json.loads(out)
            self.assertEqual(code, answer['exit_code'])
            self.assertIn(code, (cli.OK, cli.MISSING_DEPENDENCY))
            self.assertTrue((Path(temp) / 'bundle' / 'doctor.json').is_file())
            self.assertTrue((Path(temp) / 'bundle' / 'doctor.txt').is_file())



class BuildKit(unittest.TestCase):
    """Linux: `setup`, `convert`, `batch` and `recipe apply` install Retro-Anvil when it is missing, as the window does
    (cli_commands.ensure_build_tools, with the window's fallback rule updater.install_kit_or_system), and say its steps: plain
    lines, or JSON events alone on stderr under --json. No download here."""

    def setUp(self):
        from types import SimpleNamespace
        from retrorecomp import updater
        self.updater = updater
        self.system_missing = {'packages': ['cmake']}
        for patcher in (patch.object(cli_commands, 'os', SimpleNamespace(name='posix')),
                        patch.object(updater, 'missing_build_tools', return_value={'anvil': True}),
                        patch.object(updater, 'system_build_tools_missing', side_effect=lambda: self.system_missing),
                        patch.object(updater, 'use_installed_tools')):
            patcher.start()
            self.addCleanup(patcher.stop)

    @staticmethod
    def fake_install(progress, step):
        progress('Retro-Anvil', 1048576, 67255884)
        progress('Retro-Anvil', 67255884, 67255884)
        step('tools_step_unpack', name='Retro-Anvil', done=0, total=417004096)
        step('tools_step_check', name='Retro-Anvil')

    def ensure(self, json_mode=False, explicit=True, tty=False, answer=None, install=None, items=None, stdin=True, language=None):
        from types import SimpleNamespace

        class Stream(io.StringIO):
            def isatty(self):
                return tty
        out, err = Stream(), Stream()
        asked = answer if callable(getattr(answer, '__call__', None)) and not isinstance(answer, str) else Mock(return_value=answer or '')
        with patch('sys.stdout', out), patch('sys.stderr', err), patch('sys.stdin', Stream() if stdin else None), \
                patch.object(self.updater, 'install_anvil', side_effect=install or self.fake_install) as installed:
            try:
                cli_commands.ensure_build_tools(SimpleNamespace(json=json_mode, language=language), explicit=explicit,
                                                items=items, answer=asked)
            finally:
                self.out, self.err = out.getvalue(), err.getvalue()
        return self.out, self.err, installed, asked

    def test_setup_installs_the_kit_and_says_each_step_in_plain_lines(self):
        out, err, installed, asked = self.ensure()
        installed.assert_called_once()
        asked.assert_not_called()
        lines = out.splitlines()
        self.assertEqual(lines[0], 'Preparing the build tools...')
        self.assertIn('Downloading Retro-Anvil... 1.0 / 64.1 MB', lines)
        self.assertIn('Downloading Retro-Anvil... 64.1 / 64.1 MB', lines)
        self.assertIn('Unpacking Retro-Anvil... 0.0 / 397.7 MB', lines)
        self.assertIn('Checking Retro-Anvil...', lines)
        self.assertEqual(err, '')

    def test_steps_in_the_language_asked_and_bytes_without_a_size(self):
        def install(progress, step):
            progress('Retro-Anvil', 2097152, 0)                       # no Content-Length
            step('tools_step_check', name='Retro-Anvil')
        out, _, _, _ = self.ensure(install=install, language='fr')
        self.assertEqual(out.splitlines(), ['Préparation des outils de compilation...', 'Téléchargement de Retro-Anvil... 2.0 MB',
                                            'Vérification de Retro-Anvil...'])

    def test_under_json_only_events_go_to_stderr_and_stdout_stays_empty(self):
        out, err, installed, _ = self.ensure(json_mode=True)
        self.assertEqual(out, '')
        events = [json.loads(line) for line in err.splitlines()]          # every line is an event
        self.assertEqual(events[0], {'event': 'tools_progress', 'key': 'tools_step_preparing', 'step': 'Preparing the build tools...'})
        self.assertIn({'event': 'tools_progress', 'label': 'Retro-Anvil', 'done': 1048576, 'total': 67255884}, events)
        self.assertIn({'event': 'tools_progress', 'key': 'tools_step_unpack', 'step': 'Unpacking Retro-Anvil...', 'done': 0,
                       'total': 417004096}, events)
        self.system_missing = {}
        _, err, _, _ = self.ensure(json_mode=True, install=Mock(side_effect=self.updater.ToolInstallError('offline.')))
        events = [json.loads(line) for line in err.splitlines()]
        self.assertEqual(events[-1], {'event': 'tools_progress', 'key': 'tools_step_fallback',
                                      'step': "Using the system's build tools...", 'error': 'offline.'})

    def test_no_terminal_installs_without_a_question_even_with_stdin_closed(self):
        _, _, installed, asked = self.ensure(explicit=False, tty=False)
        asked.assert_not_called()
        installed.assert_called_once()
        _, _, installed, _ = self.ensure(explicit=False, tty=True, stdin=False)      # sys.stdin is None: no crash
        installed.assert_called_once()

    def test_at_a_terminal_the_question_goes_to_stderr_and_only_when_the_kit_is_needed(self):
        _, err, installed, asked = self.ensure(explicit=False, tty=True, answer='')    # Enter: yes
        asked.assert_called_once_with('')
        self.assertIn('Download it now? [Y/n]', err)
        installed.assert_called_once()
        self.system_missing = {}                                           # the system's tools are all there: no question
        out, _, installed, asked = self.ensure(explicit=False, tty=True)
        asked.assert_not_called()
        installed.assert_not_called()
        self.assertIn("Converting with the system's build tools (setup installs Retro-Anvil).", out.splitlines())

    def test_a_no_takes_the_system_s_tools_or_names_what_is_missing(self):
        from retrorecomp.core import ConversionError
        with self.assertRaises(ConversionError) as refused:
            self.ensure(explicit=False, tty=True, answer='n')
        self.assertEqual(cli.exit_code_for(refused.exception), cli.MISSING_DEPENDENCY)
        self.assertEqual(str(refused.exception),
                         'Missing Linux build tools: cmake (Retro-Anvil was not installed: run `setup` to install it)')
        ctrl_d = Mock(side_effect=EOFError)                               # Ctrl-D: no
        with self.assertRaises(ConversionError):
            self.ensure(explicit=False, tty=True, answer=ctrl_d)
        ctrl_c = Mock(side_effect=KeyboardInterrupt)
        with self.assertRaises(SystemExit) as stopped:
            self.ensure(explicit=False, tty=True, answer=ctrl_c)
        self.assertEqual(stopped.exception.code, 130)

    def test_when_the_kit_cannot_come_the_system_s_tools_are_used_or_named_on_any_distribution(self):
        from retrorecomp.core import ConversionError
        for failure in (self.updater.ToolInstallError('Retro-Anvil: download failed (offline).'), PermissionError(13, 'denied')):
            self.system_missing = {}
            out, _, _, _ = self.ensure(install=Mock(side_effect=failure))
            self.assertTrue(out.splitlines()[-1].startswith('Retro-Anvil could not be downloaded'), out)
            self.system_missing = {'commands': ['cmake', 'ninja']}           # a distribution that is neither apt nor dnf
            with self.assertRaises(ConversionError) as missing:
                self.ensure(install=Mock(side_effect=failure))
            self.assertEqual(cli.exit_code_for(missing.exception), cli.MISSING_DEPENDENCY)
            self.assertTrue(str(missing.exception).startswith('Missing Linux build tools: cmake, ninja (Retro-Anvil could not'))
            self.assertFalse(str(missing.exception).endswith('.'))           # main adds the install hint after it

    def test_nothing_happens_when_the_kit_is_there_not_offered_or_no_game_will_be_compiled(self):
        from types import SimpleNamespace
        for answer in ({}, {'packages': ['cmake']}):
            with patch.object(self.updater, 'missing_build_tools', return_value=answer):
                _, _, installed, _ = self.ensure()
            installed.assert_not_called()
        refused = [SimpleNamespace(system=None, error='not a game', skipped=False, unknown=True)]
        _, _, installed, _ = self.ensure(explicit=False, items=refused)
        installed.assert_not_called()
        game = [SimpleNamespace(system='sms', error=None, skipped=False, unknown=False)]
        _, _, installed, _ = self.ensure(explicit=False, items=game)
        installed.assert_called_once()

    def test_a_wait_for_another_install_the_question_s_language_and_the_system_s_tools_are_said(self):
        def install(progress, step):
            step('tools_step_waiting', name='Retro-Anvil')
        out, _, _, _ = self.ensure(install=install)
        self.assertIn('Waiting for another install of Retro-Anvil...', out.splitlines())
        from retrorecomp.core import ConversionError
        with self.assertRaises(ConversionError):                              # « nein » is a no, and cmake is missing
            self.ensure(explicit=False, tty=True, answer='nein', language='de')
        self.assertIn('Retro-Recomp braucht Retro-Anvil', self.err)
        self.system_missing = {}
        out, _, _, _ = self.ensure(explicit=False, tty=True)                       # nothing failed: no « fallback »
        self.assertEqual(out.splitlines(), ["Converting with the system's build tools (setup installs Retro-Anvil)."])

    def test_under_json_with_stderr_closed_nothing_reaches_stdout(self):
        from types import SimpleNamespace

        class Stream(io.StringIO):
            def isatty(self):
                return False
        out = Stream()
        with patch('sys.stdout', out), patch('sys.stderr', None), patch('sys.stdin', Stream()), \
                patch.object(self.updater, 'install_anvil', side_effect=self.fake_install):
            cli_commands.ensure_build_tools(SimpleNamespace(json=True, language=None), explicit=True)
        self.assertEqual(out.getvalue(), '')

    def test_recipe_apply_checks_the_recipe_before_the_kit(self):
        import os as real_os
        import types
        import RetroRecomp
        from retrorecomp import netplay_recipe
        linux = types.ModuleType('os')
        linux.__dict__.update(real_os.__dict__)
        linux.name = 'posix'
        order = []
        scratch = tempfile.TemporaryDirectory()                     # never an « out » folder in the checkout
        self.addCleanup(scratch.cleanup)
        output = Path(scratch.name) / 'out'
        with patch.object(RetroRecomp, 'os', linux), \
                patch.object(netplay_recipe, 'read_recipe', return_value={}), \
                patch.object(netplay_recipe, 'check_recipe', side_effect=lambda *a: order.append('check') or ({}, None)), \
                patch.object(netplay_recipe, 'apply_recipe', return_value={'same': True}), \
                patch.object(cli_commands, 'ensure_build_tools', side_effect=lambda *a, **k: order.append(('ensure', k))):
            run('recipe', 'apply', 'game.recipe', 'game.sms', '--output', output)
        self.assertEqual(order, ['check', ('ensure', {})])
        with patch.object(RetroRecomp, 'os', linux), patch.object(netplay_recipe, 'read_recipe', return_value={}), \
                patch.object(netplay_recipe, 'check_recipe', side_effect=ValueError('another dump')), \
                patch.object(cli_commands, 'ensure_build_tools') as ensured:
            code, _, _ = run('recipe', 'apply', 'game.recipe', 'game.sms', '--output', output)
        self.assertEqual(code, cli.REFUSED)
        ensured.assert_not_called()

    def test_setup_convert_batch_and_recipe_go_through_it_after_reading_their_games(self):
        with patch.object(cli_commands, 'ensure_build_tools') as ensured, patch('RetroRecomp.dependencies'), \
                patch('retrorecomp.gameboy._dependencies'), patch('retrorecomp.nes._dependencies'):
            code, _, _ = run('setup')
        self.assertEqual(code, 0)
        self.assertTrue(ensured.call_args.kwargs['explicit'])
        with patch.object(cli_commands, 'ensure_build_tools') as ensured, tempfile.TemporaryDirectory() as output:
            run('convert', 'no-such-game.sms', '--output', output)   # read first: a file that is no game compiles nothing
        self.assertFalse(cli_commands.needs_compiler(ensured.call_args.kwargs['items']))
        text = (Path(__file__).resolve().parents[1] / 'RetroRecomp.py').read_text(encoding='utf-8')
        self.assertEqual(text.count('cli_commands.ensure_build_tools(args, items='), 2)   # convert, batch (recipe apply: below)

if __name__ == '__main__':
    unittest.main()
