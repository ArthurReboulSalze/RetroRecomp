"""Which machines let the player move the hotkeys' keyboard keys (Arthur, 16 December 2026: the consoles and the handhelds only; a
computer and an arcade board keep them fixed, docs/HOST_KIT.md D69). The kit decides from the machine's description, never from a list
of names: a computer's adapter gives `keyboard_pad` (its keyboard is the guest's), an arcade board's sets `arcade`. Here each machine of
the registry is checked to fall on the side its profile says: a keyboard machine (capabilities.keyboard) is a computer, a machine whose
games are romsets only (the boards) or are named from their romset (the Neo Geo) is an arcade board, the others consoles."""
import re
import unittest
from pathlib import Path

from retrorecomp.systems.registry import ALL_PROFILES

ROOT = Path(__file__).resolve().parent.parent
ADAPTERS = ROOT / 'native' / 'hostkit' / 'adapters'
# the machines whose adapter a converter module names, not the profile (host_adapter None)
MODULE_ADAPTERS = {'amiga': 'rrhk_amiga.inc', 'a1200': 'rrhk_amiga.inc', 'atarist': 'rrhk_atarist.inc', 'x68': 'rrhk_x68k.inc',
                   'n64': 'rrhk_n64.inc'}

# Consoles whose games can read a keyboard that neither was sold with: the hotkeys are a console's, the keyboard is the game's under Ctrl+Alt+K
# (Arthur, 30 December 2026)
KEYBOARD_AT_WILL = {'cd32', 'cdtv'}

# the machines with no adapter of the kit
NO_ADAPTER = {'scummvm': "the Adventure runtime: not the kit's shell", 'gnw': "the LCD handhelds' own player: not the kit's shell"}


def adapter_text(profile):
    name = profile.host_adapter.split('/')[-1] if profile.host_adapter else MODULE_ADAPTERS.get(profile.id)
    if not name:
        return None
    text = (ADAPTERS / name).read_text(encoding='utf-8')
    if 'rrhk_amiga_cd.inc' in text:              # the two disc consoles' common part
        text += (ADAPTERS / 'rrhk_amiga_cd.inc').read_text(encoding='utf-8')
    if 'rrhk_computer.inc' in text:              # a computer's adapter brings the common part with it
        text += (ADAPTERS / 'rrhk_computer.inc').read_text(encoding='utf-8')
    return text


def expected_side(profile):
    if profile.capabilities.keyboard and profile.id not in KEYBOARD_AT_WILL:
        return 'computer'
    if profile.id != 'scummvm' and (profile.media_kinds == ('romset',) or profile.title_from_romset):
        return 'arcade'
    return 'console'


def adapter_side(text):
    if re.search(r'keyboard_pad\s*=\s*x_keyboard_pad', text):
        return 'computer'
    if re.search(r'\.arcade\s*=\s*true', text):
        return 'arcade'
    return 'console'


class HotkeySides(unittest.TestCase):
    def test_each_machine_falls_on_its_side(self):
        checked = 0
        for profile in ALL_PROFILES:
            text = adapter_text(profile)
            if text is None:
                self.assertIn(profile.id, NO_ADAPTER)
                continue
            with self.subTest(machine=profile.id):
                self.assertEqual(adapter_side(text), expected_side(profile))
            checked += 1
        self.assertGreaterEqual(checked, 35)

    def test_the_shell_names_no_machine_for_it(self):
        shell = (ROOT / 'native' / 'hostkit' / 'shell' / 'rrhk_options.c').read_text(encoding='utf-8')
        body = shell[shell.index('static bool keys_fixed_here(void) {'):]
        body = body[:body.index('}') + 1]
        self.assertEqual(body.strip(), 'static bool keys_fixed_here(void) { const RrhkMachine *m = rrhk.machine; '
                                       'return m && (m->keyboard_pad || m->arcade); }')


if __name__ == '__main__':
    unittest.main()
