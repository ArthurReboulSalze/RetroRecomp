"""arm64/ (the ARM64 bench and the phone's tools) is a development folder: in no stamp, read by no converter module, and nothing of one computer, one phone
or one game comes in."""
import ast
import contextlib
import io
import json
import re
import runpy
import subprocess
import tempfile
import unittest
from pathlib import Path

from retrorecomp import stamp_inputs

REPO = Path(__file__).resolve().parents[1]
FOLDER = REPO / 'arm64'
TEXT = {'.sh', '.py', '.c', '.h', '.inc', '.java', '.xml', '.txt', '.md', '.cmake', '.map', ''}                     # '' : .gitignore, .gitattributes
# What must stay in the untracked arm64/local.sh: an address, an account's folder, a drive of one PC, a key, a hardware address.
PERSONAL = {
    'an address': re.compile(r'\b(?:10|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2,3}\b'),
    'an account at an address': re.compile(r'\b[\w.-]+@(?:\d{1,3}\.){3}\d{1,3}\b'),
    "an account's folder": re.compile(r'(?<!/files)/home/(?!joueur\b)\w+'),                             # joueur: the phone's own root; files/home: Termux
    'a folder of one PC': re.compile(r'(?:/mnt/[a-z]/|\b[A-Z]:[/\\]|(?<![\w$}/"])/[ck]/)(?!vs/)\w'),
    'a hardware address': re.compile(r'\b(?:[0-9A-Fa-f]{2}:){5}[0-9A-Fa-f]{2}\b'),
    'a private key': re.compile(r'BEGIN [A-Z ]*PRIVATE KEY'),
}


def tracked() -> list[str]:
    try:
        done = subprocess.run(['git', 'ls-files', '-z', '--', 'arm64'], cwd=REPO, capture_output=True, check=True)
    except (OSError, subprocess.CalledProcessError):
        raise unittest.SkipTest('not a git checkout') from None
    return [name for name in done.stdout.decode('utf-8').split('\0') if name]


class Arm64ToolsTests(unittest.TestCase):
    def setUp(self):
        self.names = tracked()
        if not self.names:
            self.skipTest('no tracked file in arm64/')

    def test_no_stamp_and_no_converter_module_names_them(self):
        listed = {name for names in stamp_inputs.INPUTS.values() for name in names} | set(stamp_inputs.SLICED_FILES)
        self.assertEqual([name for name in listed if name.startswith('arm64')], [])
        readers = [path.name for path in (REPO / 'retrorecomp').rglob('*.py') if re.search(r'''arm64/(?:bench|phone|android)|['"]arm64['"]\s*/''', path.read_text(encoding='utf-8'))]
        self.assertEqual(readers, [], 'a development folder: what a conversion needs goes in the common code')

    def test_only_readable_sources(self):
        for name in self.names:
            with self.subTest(name):
                data = (REPO / name).read_bytes()
                self.assertIn(Path(name).suffix, TEXT, 'no built program, archive, picture, key or ROM belongs here')
                self.assertNotIn(b'\0', data)
                self.assertNotIn(b'\r\n', data)
                data.decode('utf-8')

    def test_nothing_of_one_computer_or_phone(self):
        for name in self.names:
            text = (REPO / name).read_text(encoding='utf-8')
            for what, pattern in PERSONAL.items():
                with self.subTest(name, what=what):
                    self.assertIsNone(pattern.search(text), f'{what} belongs in arm64/local.sh')

    def test_the_patterns_see_what_they_look_for(self):
        for what, sample in (('an address', 'ssh 192.168.0.7'), ('an account at an address', 'me@203.0.113.9'), ("an account's folder", 'cd /home/someone/x'),
                             ('a folder of one PC', 'cp /mnt/c/Projects/x'), ('a folder of one PC', 'cp K:/Android/x'), ('a folder of one PC', 'A=/c/Projects/x'),
                             ('a hardware address', '00:11:22:aa:bb:cc'), ('a private key', '-----BEGIN ' + 'PRIVATE KEY-----')):
            with self.subTest(sample):
                self.assertIsNotNone(PERSONAL[what].search(sample))

    def test_the_page_names_every_file(self):
        page = (FOLDER / 'README.md').read_text(encoding='utf-8')
        for name in self.names:
            inside = name.removeprefix('arm64/')
            if inside in ('README.md', '.gitignore', '.gitattributes', 'settings.sh') or inside.startswith(('phone/device/', 'phone/app/')):
                continue
            with self.subTest(name):
                self.assertIn('`' + Path(name).name + '`', page, 'its role is written in arm64/README.md')

    def test_python_files_parse(self):
        for name in self.names:
            if name.endswith('.py'):
                with self.subTest(name):
                    ast.parse((REPO / name).read_text(encoding='utf-8'))


class AndroidSharedTests(unittest.TestCase):
    """The Android app takes its machines, words and themes from the converter: a word renamed there must not leave a hole in the app."""

    @classmethod
    def setUpClass(cls):
        cls.source = '\n'.join(path.read_text(encoding='utf-8') for path in sorted((FOLDER / 'android/app/src').glob('*.java')))
        with tempfile.TemporaryDirectory() as folder, contextlib.redirect_stdout(io.StringIO()):
            shared = runpy.run_path(str(FOLDER / 'android/app/shared.py'))
            shared['main'](Path(folder), None)
            cls.words, cls.machines, cls.themes = (json.loads((Path(folder) / f'assets/{name}.json').read_text(encoding='utf-8')) for name in ('words', 'machines', 'themes'))
            cls.icons = {path.stem for path in (Path(folder) / 'res/drawable').glob('*.xml')}

    def test_every_word_in_every_language_with_the_same_places(self):
        places = lambda text: sorted(re.findall(r'\{\w+\}', text))
        self.assertEqual(len(self.words['languages']), 8)
        for code, words in self.words['words'].items():
            for name, english in self.words['words']['en'].items():
                with self.subTest(code, word=name):
                    self.assertTrue(words[name].strip())
                    self.assertEqual(places(words[name]), places(english))

    def test_the_app_asks_for_words_and_icons_that_exist(self):
        asked = set(re.findall(r'\bsay\("(\w+)"', self.source)) - {'theme_', 'family_'} | {'family_' + one['family'] for one in self.machines}
        self.assertGreater(len(asked), 25)
        self.assertEqual(asked - set(self.words['words']['en']), set())
        self.assertEqual(set(re.findall(r'R\.drawable\.(\w+)', self.source)) - self.icons, set())

    def test_the_machines_have_a_folder_of_their_own(self):
        folders = [one['folder'] for one in self.machines]
        self.assertGreaterEqual(len(folders), 34)
        self.assertEqual(len(folders), len(set(folders)))
        self.assertIn('retro', [one['name'] for one in self.themes])


if __name__ == '__main__':
    unittest.main()
