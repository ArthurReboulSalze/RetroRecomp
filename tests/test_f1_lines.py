"""Every machine's own lines of the F1 page fit the panel in the five game languages (Arthur, 7 December 2026: lines ran into the
second column). The capabilities self-test measures the kit's page as drawn on three made-up machines (rrhk_help_overflow); the
real machines' adapters are not built there, so their own lines are measured here from their sources: each text an adapter draws
with rrhk_menu_line (from x 14, 228 units of the menu's font) and each line of a computer's own page (from x 32, 210 units), in
English and French for an rrhk_tr pair, in the five languages of native/runtime_catalog.inc for an rr_tr key. The menu's font is
fixed-width, 5 units a character (retro_menu.c: GW); the catalogue's texts are ASCII."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GLYPH = 5
STRING = r'"((?:[^"\\]|\\.)*)"'
PAIR = re.compile(r'rrhk_tr\(\s*' + STRING + r'\s*,\s*' + STRING + r'\s*\)')
KEY = re.compile(r'rr_tr\(\s*' + STRING + r'\s*\)')


def catalogue():
    rows = {}
    text = (ROOT / 'native/runtime_catalog.inc').read_text(encoding='utf-8')
    for row in re.findall(r'\{' + r'\s*,\s*'.join([STRING] * 5) + r'\}', text):
        rows[row[0]] = row
    return rows


def texts(call, rows):
    """The texts a call's literals give in the languages they exist in: [(language, text)]."""
    found = []
    for english, french in PAIR.findall(call):
        found += [('en', english), ('fr', french)]
    for key in KEY.findall(call):
        row = rows.get(key)
        found += list(zip(('en', 'fr', 'it', 'es', 'de'), row)) if row else [('en', key)]
    return found


def calls(source, name):
    """The text of each `name(...)` call (to its closing parenthesis) in `source`."""
    found = []
    for match in re.finditer(re.escape(name) + r'\(', source):
        depth, i = 1, match.end()
        while depth and i < len(source):
            depth += {'(': 1, ')': -1}.get(source[i], 0)
            i += 1
        found.append(source[match.start():i])
    return found


class MachineHelpLines(unittest.TestCase):
    def test_every_machine_line_fits_the_panel_in_every_language(self):
        rows = catalogue()
        too_wide = []
        files = sorted((ROOT / 'native/hostkit/adapters').glob('*')) + sorted((ROOT / 'native/hostkit/shell').glob('*'))
        for path in files:
            source = path.read_text(encoding='utf-8', errors='replace')
            for call in calls(source, 'rrhk_menu_line'):
                for language, text in texts(call, rows):
                    if '%' not in text and len(text) * GLYPH > 228:
                        too_wide.append((path.name, language, len(text) * GLYPH, text))
        self.assertGreater(len(files), 20)
        self.assertEqual(too_wide, [])

    def test_a_computer_s_own_page_fits_beside_its_icons(self):
        rows = catalogue()
        source = (ROOT / 'native/hostkit/adapters/rrhk_computer.inc').read_text(encoding='utf-8')
        body = source[source.index('static bool x_help_page('):]
        body = body[:body.index('\n}\n')]
        listed = body[body.index('lines[] = {'):body.index('};')]
        too_wide = []
        for literal in re.findall(STRING, listed):
            row = rows.get(literal)
            for language, text in (zip(('en', 'fr', 'it', 'es', 'de'), row) if row else [('en', literal)]):
                if len(text) * GLYPH > 210:
                    too_wide.append((language, len(text) * GLYPH, text))
        self.assertEqual(too_wide, [])

    def test_the_gun_and_wheel_pages_plain_lines_fit_in_every_language(self):
        # their hint lines are plain text across the panel (228 units); a line with « | » is a row of key caps, measured as drawn
        rows = catalogue()
        too_wide = []
        for name in ('rrhk_pointer.c', 'rrhk_wheel.inc'):
            source = (ROOT / 'native/hostkit/shell' / name).read_text(encoding='utf-8')
            for key in set(KEY.findall(source)):
                row = rows.get(key)
                if not row or '|' in key or '%' in key:
                    continue
                too_wide += [(name, language, text) for language, text in zip(('en', 'fr', 'it', 'es', 'de'), row)
                             if len(text) * GLYPH > 228]
        self.assertEqual(too_wide, [])

    def test_the_measure_sees_a_line_too_wide(self):
        rows = {'Long line': ('Long line', 'x' * 50, 'x', 'x', 'x')}
        found = texts('rrhk_menu_line(ctx, y, rr_tr("Long line"));', rows)
        self.assertIn(('fr', 'x' * 50), found)
        self.assertEqual(texts('rrhk_menu_line(ctx, y, rrhk_tr("A", "B"));', rows), [('en', 'A'), ('fr', 'B')])


if __name__ == '__main__':
    unittest.main()
