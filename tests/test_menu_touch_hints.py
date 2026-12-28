"""The buttons a menu's key hints become under a finger (native/retro_menu.c): a hint that is a button in English is the same one in
the other languages of the games. A translated key name the table does not hold would be drawn without its button."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MENU = (ROOT / 'native/retro_menu.c').read_text(encoding='utf-8')
CATALOG = (ROOT / 'native/runtime_catalog.inc').read_text(encoding='utf-8')


def key_names():
    table = MENU[MENU.index('static int hint_key('):]
    table = table[table.index('names[] = {'):table.index('}};')]
    names = {}
    for name, key in re.findall(r'\{"([^"]+)", ([A-Z_a-z]+(?:\([A-Z_]+\))?)', table):
        names[name] = key
    return names


def key_limit():
    return int(re.search(r'if \(!n \|\| n > (\d+)\) return false;', MENU)[1])


def buttons(text, names, limit):
    """What each part of a hint line sends, None for a part that is no key: hint_parts and hint_key, read again here."""
    found = []
    for part in text.split(' | '):
        key = part.split(':', 1)[0].rstrip() if ':' in part else ''
        spaces = [i for i, c in enumerate(key) if c == ' ']
        like = 0 < len(key) <= limit and all(key[i - 1] in '/+' or key[i + 1:i + 2] in ('/', '+') for i in spaces)
        found.append((names.get(key) or names.get(re.split('[/ ]', key)[0])) if like else None)
    return found


# The page of a wheel on a desk, where this French line has no room for the word: Left and Right stay keys there
NO_BUTTON = {('Up/Down: row | Left/Right: change', 'Haut/Bas : ligne | Gauche/Droite')}


class MenuTouchHints(unittest.TestCase):
    def test_every_language_keeps_the_buttons(self):
        names, limit = key_names(), key_limit()
        self.assertIn('Enter', names)
        rows = [re.findall(r'"((?:[^"\\]|\\.)*)"', line) for line in CATALOG.splitlines() if line.startswith('    {"')]
        lines, lost = 0, []
        for row in rows:
            if len(row) != 5 or '%' in row[0]:
                continue
            english = buttons(row[0], names, limit)
            if not any(english):
                continue
            lines += 1
            for text in row[1:]:
                if [b for b in buttons(text, names, limit) if b] != [b for b in english if b] and (row[0], text) not in NO_BUTTON:
                    lost.append((row[0], text))
        self.assertGreater(lines, 20)
        self.assertEqual(lost, [])


if __name__ == '__main__':
    unittest.main()
