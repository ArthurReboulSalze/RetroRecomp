from pathlib import Path
import configparser
import tempfile
import unittest
from retrorecomp.i18n import tr, extended_default, game_boy_validation_default, log_text
from retrorecomp.paths import save_game_language
from retrorecomp.paths import games_directory, games_root, preferred_games_root, ROOT, save_preferences, export_directory, workspace_directory, data_directory
import json
from unittest.mock import patch


class LanguageTests(unittest.TestCase):
    def test_portable_default_groups_games_by_system(self):
        with patch('retrorecomp.paths.sys.frozen', True, create=True), \
                patch('retrorecomp.paths.sys.executable', str(ROOT / 'Export/Retro-Recomp.exe')):
            self.assertEqual(games_directory(), ROOT / 'Export/Games/Master System')
            self.assertEqual(games_root(), ROOT / 'Export/Games')
            self.assertEqual(games_directory('.'), ROOT / 'Export')
            self.assertEqual(games_directory('Jeux'), ROOT / 'Export/Jeux')
        self.assertEqual(games_directory(), ROOT / 'Export/Games/Master System')

    def test_packaged_export_keeps_the_project_workspace_and_shared_data(self):
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder).resolve()
            (project / 'retrorecomp').mkdir()
            (project / 'RetroRecomp.py').write_text('')
            (project / 'retrorecomp/core.py').write_text('')
            application = project / 'Export'
            with patch('retrorecomp.paths.sys.frozen', True, create=True), \
                    patch('retrorecomp.paths.sys.executable', str(application / 'Retro-Recomp.exe')):
                self.assertEqual(workspace_directory(), project)
                self.assertEqual(export_directory(), application)
                self.assertEqual(data_directory(), application / 'datas')
                self.assertEqual(games_directory('Games/Master System'), application / 'Games/Master System')

    def test_moved_standalone_converter_does_not_add_a_second_export_folder(self):
        with tempfile.TemporaryDirectory() as folder:
            application = Path(folder).resolve() / 'Portable'
            with patch('retrorecomp.paths.sys.frozen', True, create=True), \
                    patch('retrorecomp.paths.sys.executable', str(application / 'Retro-Recomp.exe')):
                self.assertEqual(workspace_directory(), application)
                self.assertEqual(games_directory(), application / 'Games/Master System')
                self.assertEqual(games_root(), application / 'Games')
                self.assertEqual(data_directory(), application / 'datas')

    def test_output_preference_migrates_old_default_and_preserves_custom_root(self):
        self.assertEqual(preferred_games_root({}), (games_root(), False))
        self.assertEqual(preferred_games_root({'output': 'Games/Master System'}),
                         (games_root(), False))
        custom = export_directory() / 'My games'
        self.assertEqual(preferred_games_root({'output': 'My games'}), (custom, True))
        self.assertEqual(preferred_games_root({'output': 'My games', 'custom_output': False}),
                         (games_root(), False))

    def test_saving_preferences_keeps_local_output_relative(self):
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder).resolve()
            with patch('retrorecomp.paths.ROOT', directory):
                save_preferences({'output': str(directory / 'Export'), 'language': 'fr'})
                saved = json.loads((directory / 'Export/datas/settings/Retro-Recomp.json').read_text())
                self.assertEqual(saved['output'], '.')
                self.assertEqual(games_directory(saved['output']), directory / 'Export')
    def test_old_default_is_upgraded_but_later_explicit_opt_out_is_preserved(self):
        self.assertTrue(extended_default({}))
        self.assertTrue(extended_default({'backend': 'functions'}))
        self.assertFalse(extended_default({'backend': 'functions', 'coverage_default_revision': 2}))
        self.assertTrue(extended_default({'backend': 'banked', 'coverage_default_revision': 2}))

    def test_game_boy_validation_default_migrates_saved_off_value_once(self):
        self.assertTrue(game_boy_validation_default({}))
        self.assertTrue(game_boy_validation_default({'gb_deep_validation': False}))
        self.assertTrue(game_boy_validation_default({'gb_deep_validation': True,
                                                     'gb_validation_default_revision': 1}))
        self.assertFalse(game_boy_validation_default({'gb_deep_validation': False,
                                                      'gb_validation_default_revision': 1}))

    def test_user_messages_keep_variables_and_switch_language(self):
        for lang in ('en', 'fr'):
            value = tr('fallback', lang, percent=12.5, comparison='VDP')
            self.assertIn('12.5', value)
            self.assertIn('VDP', value)
        self.assertEqual(tr('start'), 'Convert / regenerate')
        self.assertEqual(tr('start', 'fr'), 'Convertir / régénérer')

    def test_conversion_log_translates_values_without_modifying_paths(self):
        path = 'C:/Jeux français/mon-jeu.exe'
        self.assertEqual(log_text('Exécutable créé : ' + path), 'Executable created: ' + path)
        self.assertEqual(log_text('demo : 100.0 % natif, 0.0 % interprété.'), 'demo: 100.0% native, 0.0% interpreted.')
        self.assertEqual(log_text('Vérification du mode strict…', 'fr'), 'Vérification du mode strict…')

    def test_a_batch_line_and_the_reason_inside_it_are_translated(self):
        # `convert --language en --no-online-cover` (4 December 2026): the batch's « [1/1 - Title] » kept the line in French,
        # and the reason a cover is unavailable stayed French inside the translated line.
        line = ('[1/1 - Bahamut Senki [EN]] Icône de cover indisponible : Aucune cover locale correspondante ; '
                'téléchargement désactivé. La conversion continue.')
        self.assertEqual(log_text(line, 'en'), '[1/1 - Bahamut Senki [EN]] Box art icon unavailable: '
                         'No matching local box art; download turned off. Conversion continues.')
        self.assertEqual(log_text(line, 'fr'), line)
        self.assertEqual(log_text('[2/3 - A] B] Exécutable créé : C:/Jeux/a.exe'), '[2/3 - A] B] Executable created: C:/Jeux/a.exe')
        self.assertEqual(log_text('[1/1 - Sonic] Mega Drive: 1200 frames.'), '[1/1 - Sonic] Mega Drive: 1200 frames.')
        reason = 'Téléchargement HTTPS impossible (client Windows, code 7, HTTP 404)'
        self.assertEqual(log_text(f'Icône de cover indisponible : {reason}. La conversion continue.'),
                         'Box art icon unavailable: HTTPS download failed (Windows client, code 7, HTTP 404). Conversion continues.')

    def test_a_step_timeout_names_the_step_and_its_limit_in_every_language(self):
        import subprocess
        from retrorecomp.languages import LANGUAGES
        build = subprocess.TimeoutExpired([r'C:\llvm-mingw\bin\cmake.exe', '--build', r'D:\Retro\build\kirby-12ab',
                                           '--parallel', '8', '--target', 'game'], 1800)
        for code in LANGUAGES:
            with self.subTest(language=code):
                text = log_text("Kirby's Adventure : " + str(build), code)
                self.assertTrue(text.startswith("Kirby's Adventure : "))
                self.assertIn('cmake --build kirby-12ab --parallel 8 --target game', text)
                self.assertIn('30 min', text)
                self.assertNotIn('timed out after', text)
                self.assertNotIn('C:\\', text)
        self.assertIn('stopped at its time limit (60 min): make all.', log_text(str(subprocess.TimeoutExpired('make all', 3600))))
        self.assertIn('(0.2 s): python -c', log_text(str(subprocess.TimeoutExpired(['python', '-c', 'pass'], 0.2))))
        # A step let run past its limit stops at a time that is rarely whole minutes (core.run_process).
        self.assertIn('(30 min): make', log_text(str(subprocess.TimeoutExpired('make', 1805))))
        self.assertIn('(91 min): make', log_text(str(subprocess.TimeoutExpired('make', 5430))))
        self.assertIn('(90 s): make', log_text(str(subprocess.TimeoutExpired('make', 90))))
        long = subprocess.TimeoutExpired(['tool'] + [str(n) for n in range(20)], 600)
        self.assertIn('tool 0 1 2 3 4 5 6 7 …', log_text(str(long)))
        self.assertEqual(log_text('Commande interrompue (3).'), 'A conversion step stopped (code 3).')

    def test_shared_ini_language_update_preserves_keyboard_and_filter(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name) / 'jeux partagés'; data = root / 'datas'; data.mkdir(parents=True)
            ini = data / 'Retro-Recomp.ini'
            ini.write_text('[Clavier]\nbouton1=C\n[ClavierJ2]\nbouton1=V\n[Video]\nfiltre=3\n', encoding='ascii')
            for lang in ('fr', 'en'):
                save_game_language(root, lang)
                config = configparser.ConfigParser(); config.read(ini, encoding='ascii')
                self.assertEqual(config['Interface']['language'], lang)
                self.assertEqual(config['Clavier']['bouton1'], 'C')
                self.assertEqual(config['ClavierJ2']['bouton1'], 'V')
                self.assertEqual(config['Video']['filtre'], '3')
