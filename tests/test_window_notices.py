"""The notices of the window's Rust crates (licenses/Rust-window.md, tools/build_window_notices.py): every crate it names is in
gui/Cargo.lock at that version, the window's own three crates are there, and with Cargo installed the page is what the tool
writes from Cargo.lock as it is now (a dependency bumped without the page fails here)."""
import re
import shutil
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


def locked() -> set[tuple[str, str]]:
    text = (ROOT / 'gui/Cargo.lock').read_text(encoding='utf-8')
    return set(re.findall(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"', text))


def listed() -> set[tuple[str, str]]:
    text = (ROOT / 'licenses/Rust-window.md').read_text(encoding='utf-8')
    return set(re.findall(r'^\| ([\w-]+) \| (\d[^ |]*) \|', text, re.M))


class WindowNotices(unittest.TestCase):
    def test_every_named_crate_is_locked_at_that_version(self):
        self.assertLessEqual(listed(), locked())
        names = {name for name, _ in listed()}
        self.assertLessEqual({'winit', 'softbuffer', 'fontdue'}, names)

    def test_every_crate_has_its_notice_text(self):
        text = (ROOT / 'licenses/Rust-window.md').read_text(encoding='utf-8')
        for anchor in set(re.findall(r'\(#(text-[0-9a-f]{12})\)', text)):
            self.assertIn(f'<a id="{anchor}"></a>', text)

    def test_the_page_is_up_to_date(self):
        if shutil.which('cargo') is None:
            self.skipTest('no Cargo')
        from tools import build_window_notices
        try:
            page = build_window_notices.build()
        except Exception as error:          # an offline PC without the crates in Cargo's cache
            self.skipTest(f'the crates are not available: {error}')
        self.assertEqual(page, (ROOT / 'licenses/Rust-window.md').read_text(encoding='utf-8'),
                         'run tools/build_window_notices.py')


if __name__ == '__main__':
    unittest.main()
