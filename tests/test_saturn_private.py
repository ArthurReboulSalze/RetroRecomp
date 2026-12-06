"""The Sega Saturn stays private (branch `spec/saturn`): nothing of it is published, packaged or named in a public file.

Its engine is a private project shared with us; nothing that names or contains it is public until its author opens it. The branch is never
merged or pushed. These checks hold the line on the branch itself: the publication list, the frozen modules, the bundled files and the
text of every public file.
"""
from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))

import prepare_publication  # noqa: E402

# Words that name the private engine or where it lives; no public file may hold them.
PRIVATE_WORDS = ('saturnllr', 'sonicrrecomp', 'upstream-private')


def _tracked() -> list[str]:
    names = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT)
    return [name.decode('utf-8') for name in names.split(b'\0') if name]


class PublicationTests(unittest.TestCase):
    def test_no_public_path_names_the_saturn(self):
        public = [name for name in prepare_publication.PUBLIC_FILES if 'saturn' in name.lower()]
        self.assertEqual(public, [], 'a Saturn file is on the public allowlist')

    def test_nothing_saturn_is_frozen_or_bundled(self):
        self.assertEqual([m for m in prepare_publication.PUBLIC_MODULES if 'saturn' in m.lower()], [])
        self.assertEqual([f for f in prepare_publication.BUNDLED_FILES if 'saturn' in f.lower()], [])

    def test_every_tracked_saturn_file_is_private(self):
        tracked = [name for name in _tracked() if 'saturn' in name.lower()]
        self.assertTrue(tracked, 'the branch tracks no Saturn file')
        self.assertEqual([name for name in tracked if name not in prepare_publication.PRIVATE_SET], [])

    def test_the_private_list_holds_only_tracked_saturn_files(self):
        tracked = set(_tracked())
        for name in prepare_publication.PRIVATE_FILES:
            self.assertIn('saturn', name.lower(), name)
            self.assertIn(name, tracked, name)

    def test_no_public_file_names_the_private_engine(self):
        found = []
        for name in prepare_publication.PUBLIC_FILES:
            path = ROOT / name
            if not path.is_file() or path.suffix.lower() not in prepare_publication.TEXT_EXTENSIONS:
                continue
            text = path.read_text(encoding='utf-8-sig', errors='replace').lower()
            found += [f'{name}: {word}' for word in PRIVATE_WORDS if word in text]
        self.assertEqual(found, [])

    def test_the_tracked_audit_passes_and_reports_the_private_files(self):
        report = prepare_publication.audit_tracked(ROOT)
        self.assertEqual(sorted(report['private_files']), sorted(n for n in _tracked() if n in prepare_publication.PRIVATE_SET))


if __name__ == '__main__':
    unittest.main()
