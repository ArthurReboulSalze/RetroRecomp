"""What the F1 page says of every machine, read from the sources (docs/HOST_KIT.md, D66): the chords and the function keys a machine
answers to are those its rows name, every word of a row is in the five game languages, and the lines the adapters still draw
themselves fit the panel. The page itself is built and measured for every real adapter by tools/hostkit_f1_selftest.py, which needs a
compiler. The menu's font is fixed-width, 5 units a character (retro_menu.c: GW); the catalogue's texts are ASCII."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS, KIT = ROOT / 'native/hostkit/adapters', ROOT / 'native/hostkit/shell'
GLYPH = 5
STRING = r'"((?:[^"\\]|\\.)*)"'
PAIR = re.compile(r'rrhk_tr\(\s*' + STRING + r'\s*,\s*' + STRING + r'\s*\)')
KEY = re.compile(r'rr_tr\(\s*' + STRING + r'\s*\)')


def catalogue():
    rows = {}
    files = [ROOT / 'native/runtime_catalog.inc', *sorted((ROOT / 'native/hostkit/words').glob('*.inc'))]
    text = '\n'.join(path.read_text(encoding='utf-8') for path in files)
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

    def test_the_computers_list_each_chord_they_answer_and_no_other(self):
        # the Ctrl+Alt chords of x_event against the rows of x_help_rows: both in rrhk_computer.inc, the two a player compares
        source = (ADAPTERS / 'rrhk_computer.inc').read_text(encoding='utf-8')
        answered = source[source.index('if (key && (mod & KMOD_CTRL) && (mod & KMOD_ALT)) {\n      SDL_Keycode sym'):]
        answered = set(re.findall(r'sym == SDLK_(\w+)', answered[:answered.index('return true;')]))
        rows = source[source.index('static void x_help_rows('):]
        listed = re.findall(r'rrhk_help_key\(help, RRHK_HELP_MACHINE, (?:SDLK|SDL_SCANCODE)_(\w+), (?:chord|letter), ', rows[:rows.index('\n}\n')])
        self.assertEqual({key.lower() for key in listed}, {key.lower() for key in answered})
        self.assertGreater(len(answered), 8)

    def test_f5_and_f11_are_declared_by_the_adapters_that_answer_to_them(self):
        # the kit has neither: a machine that takes one says what it does on the page, a machine that does not leaves it dim
        taken = {}
        for path in sorted(ADAPTERS.glob('rrhk_*')):
            source = path.read_text(encoding='utf-8', errors='replace')
            answers = {int(n) for n in re.findall(r'key (?:==|!=) SDL_SCANCODE_F(5|11)\b', source)}
            declared = {int(n) for n in re.findall(r'rrhk_help_fkey\(help, (5|11),', source)}
            declared |= {5} if 'rr_sprite_option_help(help)' in source else set()
            answers |= {5} if 'rr_sprite_option_key(' in source and '#define RR_SPRITE_OPTION_KEY' not in source else set()     # the MSX's is a row of F2 only
            if answers or declared:
                taken[path.name] = (answers, declared)
        taken.pop('rrhk_computer.inc')      # F11 pauses there; its F5 is held (x_fast_loading), both declared: the chords' test reads it
        taken.pop('rrhk_sprite_option.inc')         # the part the Z80 machines include: its F5 is theirs
        for name, (answers, declared) in taken.items():
            self.assertEqual(answers, declared, name)
        self.assertGreater(len(taken), 4)

    def test_every_word_of_a_row_is_in_the_five_languages(self):
        rows = catalogue()
        same = {'Menu', 'CRT', 'LCD', 'xBR', 'Scale2x', 'Chat', 'B', 'C', 'AES -> Arcade', 'Arcade -> AES', 'R3 + Select', 'Ctrl+F1-F10'}
        missing, read = [], 0
        for path in [*sorted(ADAPTERS.glob('*')), KIT / 'rrhk_help.inc', *sorted((ROOT / 'native').glob('*.h'))]:
            for call in re.findall(r'rrhk_help_(?:fkey|key|input|note)\((?:help|h), [^;]*;|#define RRC_HELP_FKEYS .*', path.read_text(encoding='utf-8', errors='replace')):
                for text in re.findall(STRING, call):
                    read += 1
                    if text not in rows and text not in same:
                        missing.append((path.name, text))
        self.assertGreater(read, 40)
        self.assertEqual(missing, [])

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
