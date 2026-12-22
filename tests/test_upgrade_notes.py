"""The change notes of docs/upgrades/ and the page they are joined into (tools/upgrade_notes.py). No ROM is needed."""
import datetime
import json
from pathlib import Path
import tempfile
import unittest

from tools import upgrade_notes as notes
from tools.check_doc_links import ROOT, anchors, check_links

PAGE = '# Upgrading\n\nIntro.\n\n```\n## not a title\n```\n\n<!-- kept with its title -->\n## Rules\n\nText.\n'


class UpgradeNotesTests(unittest.TestCase):
    def test_every_note_has_its_form_and_its_title_is_new_to_the_page(self):
        page = (ROOT / notes.PAGE).read_text(encoding='utf-8')
        titles = {line for line in page.splitlines() if line.startswith('## ')}
        for name in notes.fragments():
            text = notes.read_note(ROOT, name)
            self.assertNotIn(text.splitlines()[0], titles, name)
            self.assertIn(text, notes.joined())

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
            text = PAGE.replace('<!--', second.read_text() + '\n' + first.read_text() + '\n<!--')
            self.assertEqual(notes.joined(root), text)          # the newest first, before the first section and its comment
            report = check_links(root)                          # read on the joined page, the notes not apart
            self.assertEqual((report.files, report.broken), (2, [('docs/UPGRADES.md', '#gone')]))
            self.assertEqual(notes.write(root), [f'{notes.FOLDER}/{second.name}', f'{notes.FOLDER}/{first.name}'])
            self.assertEqual((root / notes.PAGE).read_bytes(), text.encode())
            self.assertEqual(notes.fragments(root), [])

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


if __name__ == '__main__':
    unittest.main()
