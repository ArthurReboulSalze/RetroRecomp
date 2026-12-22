"""The change notes of docs/upgrades/ and the page they are joined into (tools/upgrade_notes.py). No ROM is needed."""
import contextlib
import datetime
import io
import json
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from tools import upgrade_notes as notes
from tools.check_doc_links import ROOT, anchors, check_links

AFTER = '## Exports of 1.0 in 1.1\n\nText.\n'
PAGE = ('# Upgrading\n\nIntro.\n\n```\n## not a title\n```\n\n<!-- kept with its title -->\n## Rules\n\nText.\n\n'
        + notes.MARKER + '\n\n' + AFTER)
# The sections of the page above the marker. A new rule is added here; a change of the coming release is a note (docs/upgrades/README.md).
RULES = ['When an export is upgraded', 'The rule: the previous release only', 'Exports a newer release leaves as they are: « compatible »',
         'Exports of a later release are left as they are', 'What an upgrade does', 'Roles']


def titles(text):
    return [re.search('^## (.*)', text[start:], re.M)[1] for start in notes.sections(text)]


def version(title):
    """The last version a title names: « Exports of 1.15.5 in 1.15.6 » is 1.15.6's."""
    found = re.findall(r'\d+(?:\.\d+)+', title)
    return tuple(map(int, found[-1].split('.'))) if found else ()


def by_hand(page, since):
    """The sections written in the page that should be notes: above the marker and no rule, first below it with no version of a release,
    or anywhere with the version of a release after `since`."""
    above, _, below = page.partition(notes.MARKER)
    return ([title for title in titles(above) if title not in RULES] + [title for title in titles(below)[:1] if not version(title)]
            + [title for title in titles(below) if version(title) > since])


class UpgradeNotesTests(unittest.TestCase):
    def test_every_note_has_its_form_and_its_title_is_new_to_the_page(self):
        page = (ROOT / notes.PAGE).read_text(encoding='utf-8')
        titles = {line for line in page.splitlines() if line.startswith('## ')}
        for name in notes.fragments():
            text = notes.read_note(ROOT, name)
            self.assertNotIn(text.splitlines()[0], titles, name)
            self.assertIn(text, notes.joined())

    def test_no_change_of_the_coming_release_is_written_in_the_page(self):
        since = json.loads((ROOT / 'tests/stamp_moves.json').read_text(encoding='utf-8'))['since']
        since = tuple(map(int, since.split('.')))
        page = (ROOT / notes.PAGE).read_text(encoding='utf-8')
        self.assertEqual(page.count(notes.MARKER), 1)
        if notes.fragments():       # none waits: they were just joined, and release_stamps.py --write has not recorded the release yet
            self.assertEqual(by_hand(page, since), [], 'write it as a note: python -B tools/upgrade_notes.py --new "Title (version)"')
        coming = '%d.%d.%d' % (*since[:2], since[2] + 1)
        first = f'## {RULES[0]}\n'
        for title, where in ((f'NES: a change ({coming})', first), ('NES: a change', first), ('NES: a change', notes.MARKER + '\n\n'),
                             (f'The queue in {coming} (no stamp moves)', '## Exports of 1.15.1 in 1.15.2\n')):
            text = f'## {title}\n\nText.\n\n'
            at = page.index(where) + (len(where) if where.startswith('<!--') else 0)
            self.assertIn(title, by_hand(page[:at] + text + page[at:], since))

    def test_every_declared_stamp_move_names_a_section_that_exists(self):
        moves = json.loads((ROOT / 'tests/stamp_moves.json').read_text(encoding='utf-8'))['moves']
        found = anchors(notes.joined())
        for change in (entry['change'] for entry in moves):
            if change.startswith(notes.PAGE + '#'):
                self.assertIn(change.partition('#')[2], found)

    def test_the_join(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            (root / notes.FOLDER).mkdir(parents=True)
            (root / notes.PAGE).write_bytes(PAGE.encode())
            (root / notes.FOLDER / 'README.md').write_text('# Notes\n', encoding='utf-8')
            self.assertEqual((notes.fragments(root), notes.joined(root), notes.write(root)), ([], PAGE, []))
            first = notes.new("Mega Drive: the pad's sixth button (1.15.7)", root, datetime.date(2026, 12, 22))
            self.assertEqual(first.name, '2026-12-22-mega-drive-the-pads-sixth-button-1157.md')
            with self.assertRaises(ValueError):
                notes.new("Mega Drive: the pad's sixth button (1.15.7)", root, datetime.date(2026, 12, 22))
            second = notes.new('NES: later (1.15.7)', root, datetime.date(2026, 12, 23))
            first.write_bytes(b'## Mega Drive: one\n\n[a rule](#rules)\n')
            second.write_bytes(b'## NES: later\n\n[the other](UPGRADES.md#mega-drive-one) [gone](#gone)\n')
            text = PAGE.replace(AFTER, second.read_text() + '\n' + first.read_text() + '\n' + AFTER)
            self.assertEqual(notes.joined(root), text)          # the newest first, at the marker
            report = check_links(root)                          # read on the joined page, the notes not apart
            self.assertEqual((report.files, report.broken), (2, [('docs/UPGRADES.md', '#gone')]))
            self.assertEqual(report.waiting, [])                # from note to note
            (root / 'README.md').write_text('[a note](docs/UPGRADES.md#nes-later) [a rule](docs/UPGRADES.md#rules)\n', encoding='utf-8')
            self.assertEqual(check_links(root).waiting, [('README.md', 'docs/UPGRADES.md#nes-later')])
            (root / 'README.md').unlink()
            self.assertEqual(notes.write(root), [f'{notes.FOLDER}/{second.name}', f'{notes.FOLDER}/{first.name}'])
            self.assertEqual((root / notes.PAGE).read_bytes(), text.encode())
            self.assertEqual(notes.fragments(root), [])
            notes.new('SNES: next (1.15.8)', root, datetime.date(2027, 1, 2))
            self.assertLess(notes.joined(root).index('SNES: next'), notes.joined(root).index('NES: later'))      # the marker stays
            for page in (PAGE.replace(notes.MARKER, ''), PAGE + '\n' + notes.MARKER + '\n'):
                (root / notes.PAGE).write_bytes(page.encode())
                with self.assertRaises(ValueError):
                    notes.joined(root)

    def test_a_release_is_neither_recorded_nor_checked_while_a_note_waits(self):
        from tools import release_stamps
        record = (ROOT / release_stamps.RESOURCE).read_bytes()
        for action in ('--write', '--check'):
            said = io.StringIO()
            with self.subTest(action), patch.object(release_stamps.sys, 'platform', 'win32'), contextlib.redirect_stdout(said), \
                    patch.object(notes, 'fragments', lambda: ['docs/upgrades/2026-12-22-a.md']), \
                    patch.object(release_stamps, 'tree_stamps', side_effect=AssertionError('refused before any stamp')):
                self.assertEqual(release_stamps.main([action]), 1)
            self.assertIn('upgrade_notes.py --write', said.getvalue())
        self.assertEqual((ROOT / release_stamps.RESOURCE).read_bytes(), record)

    def test_a_file_that_is_not_a_note_is_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root / notes.FOLDER).mkdir(parents=True)
            (root / notes.PAGE).write_bytes(PAGE.encode())
            path = root / notes.FOLDER / '2026-12-22-a.md'
            for text in ('No title.\n', '## One\n\n## Two\n', '# Page\n\n## One\n', '## No end of line'):
                path.write_bytes(text.encode())
                with self.subTest(text), self.assertRaises(ValueError):
                    notes.joined(root)
            path.rename(path.with_name('my note.md'))
            with self.assertRaises(ValueError):
                notes.fragments(root)

    def test_only_a_note_is_public_without_being_listed(self):
        from tools.prepare_publication import is_public
        self.assertTrue(is_public('docs/upgrades/2026-12-22-a-title.md'))
        for name in ('docs/upgrades/PLAN.md', 'docs/upgrades/2026-12-22-a/b.md', 'docs/upgrades/2026-12-22-a.zip', 'docs/2026-12-22-a.md'):
            self.assertFalse(is_public(name), name)

    def test_git_ignores_any_other_file_of_the_folder(self):
        names = {'docs/upgrades/2026-12-22-a-title.md': False, 'docs/upgrades/README.md': False, 'docs/upgrades/PLAN.md': True,
                 'docs/upgrades/2026-12-22-a-title.txt': True, 'docs/upgrades/drafts/2026-12-22-a.md': True}
        try:
            if subprocess.run(['git', 'rev-parse', '--git-dir'], cwd=ROOT, capture_output=True).returncode:
                self.skipTest('not a git checkout')
        except OSError:
            self.skipTest('git is not available')
        done = subprocess.run(['git', 'check-ignore', '--no-index', *names], cwd=ROOT, capture_output=True, text=True)
        self.assertEqual(set(done.stdout.split()), {name for name, ignored in names.items() if ignored})


if __name__ == '__main__':
    unittest.main()
