"""The CD32 pad (retrorecomp/amiga_vamiga_ports.py): the layer stays outside the generator pins, touches the control ports only, does
nothing while the pad is off, moves the build stamp; the self-test's slave reads as a WHDLoad slave and its program reads the pad as
lowlevel does. The pad itself is checked on the machine by tools/amiga_cd32_pad_selftest.py (it builds vAmiga)."""
import difflib
import re
import sys
import tempfile
import unittest
from pathlib import Path

from retrorecomp import amiga_conversion, amiga_knowledge, amiga_vamiga_display, amiga_vamiga_ports, amiga_vamiga_session
from retrorecomp import amiga_whdload
from tests.test_amiga_vamiga_display import PINNED, at_pin

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import amiga_cd32_pad_selftest as selftest  # noqa: E402


class AmigaKeyTableTests(unittest.TestCase):
    def test_the_consoles_keyboard_is_the_amigas(self):
        """rrhk_amiga_keys.h (the CD32's and the CDTV's) and rrhk_amiga.inc hold the same two tables, row for row."""
        adapters = ROOT / 'native/hostkit/adapters'
        texts = [(adapters / name).read_text('utf-8') for name in ('rrhk_amiga_keys.h', 'rrhk_amiga.inc')]
        for opening in (r'\braw; \} map\[\] = \{', r'static const RrhkGuestKey \w+\[\] = \{'):
            tables = [re.search(opening + r'(.*?)\};', text, re.S) for text in texts]
            self.assertTrue(all(tables), opening)
            ours, amigas = (re.sub(r'\s+', ' ', table.group(1)).strip() for table in tables)
            self.assertGreater(ours.count('SDL_SCANCODE_'), 80)
            self.assertEqual(ours, amigas)
        columns = [re.search(r'KEY_COLUMNS (\d+)', text).group(1) for text in texts]
        self.assertEqual(columns[0], columns[1])


class PortLayerTests(unittest.TestCase):
    def test_the_layer_is_outside_the_generator_pins_and_touches_the_ports_only(self):
        self.assertNotIn('retrorecomp/amiga_vamiga_ports.py', amiga_knowledge.GENERATOR_SOURCES)
        self.assertEqual({rel for rel, _, _ in amiga_vamiga_ports.REPLACEMENTS}, set(amiga_vamiga_ports.PORT_FILES))
        for rel, old, new in amiga_vamiga_ports.REPLACEMENTS:
            self.assertNotEqual(old, new)
            if rel.startswith(('Components/CIA/', 'Components/Paula/')):
                # Outside the joystick: every pinned line kept, and nothing added but comments and calls to the joystick's pad.
                before, after = old.splitlines(), new.splitlines()
                matcher = difflib.SequenceMatcher(a=before, b=after, autojunk=False)
                self.assertEqual(sum(size for _, _, size in matcher.get_matching_blocks()), len(before), rel)
                added = [after[j] for tag, _, _, j1, j2 in matcher.get_opcodes() if tag == 'insert' for j in range(j1, j2)]
                self.assertTrue(all(tag in ('equal', 'insert') for tag, *_ in matcher.get_opcodes()), rel)
                for line in filter(None, (line.strip() for line in added)):
                    self.assertTrue(line.startswith('//') or re.fullmatch(r'controlPort[12]\.joystick\.rrCd32\w+\([\w, ]*\);', line), line)

    def test_nothing_changes_while_the_pad_is_off(self):
        # Every new branch of the joystick tests the host's choice first; the two hooks return at once without it.
        joined = ''.join(new for rel, _, new in amiga_vamiga_ports.REPLACEMENTS if rel.endswith('Joystick.cpp'))
        for function in ('Joystick::rrCd32Potgo()\n{\n', 'Joystick::rrCd32Clock(u8 pra, u8 ddra)\n{\n'):
            body = joined[joined.index(function) + len(function):]
            self.assertTrue(body.startswith('    if (!rrCd32) return;\n'), function)
        self.assertIn('if (rrCd32 && rrSerial()) {', joined)
        self.assertIn('if (button && !(rrCd32 && rrSerial())) pra &= ~mask;', joined)
        header = ''.join(new for rel, _, new in amiga_vamiga_ports.REPLACEMENTS if rel.endswith('Joystick.h'))
        self.assertIn('bool rrCd32 = false;', header)

    def test_the_layers_chain_and_the_build_stamp_moves_with_a_port_change(self):
        base = amiga_vamiga_ports.adaptation_digest()
        self.assertNotEqual(base, amiga_vamiga_display.adaptation_digest())
        session = amiga_vamiga_session.adaptation_digest()
        stamp = amiga_conversion.sdk_stamp()
        kept = list(amiga_vamiga_ports.REPLACEMENTS)
        try:
            amiga_vamiga_ports.REPLACEMENTS.append(('Peripherals/Joystick/Joystick.cpp', 'a', 'b'))
            self.assertNotEqual(amiga_vamiga_ports.adaptation_digest(), base)
            self.assertNotEqual(amiga_vamiga_session.adaptation_digest(), session)
            self.assertNotEqual(amiga_conversion.sdk_stamp(), stamp)
        finally:
            amiga_vamiga_ports.REPLACEMENTS[:] = kept
        self.assertEqual(amiga_conversion.sdk_stamp(), stamp)

    @unittest.skipUnless(at_pin(), 'the pinned vAmiga is not in this tree')
    def test_every_replacement_applies_once_and_the_session_layer_sits_above(self):
        with tempfile.TemporaryDirectory() as folder:
            core = amiga_vamiga_session.adapt(PINNED.parent, Path(folder))
            self.assertTrue((core / amiga_vamiga_ports.MARKER).is_file())
            self.assertIn('rrCd32Clock(pra, ddra)', (core / 'Components/CIA/CIA.cpp').read_text(encoding='utf-8'))
            self.assertIn('rrCd32Potgo();', (core / 'Components/Paula/PaulaRegs.cpp').read_text(encoding='utf-8'))


class WhichInstallsTests(unittest.TestCase):
    def test_a_cd32_install_gets_the_pad_and_a_floppy_game_keeps_the_joystick(self):
        from types import SimpleNamespace
        from retrorecomp.amiga_conversion import cd32_pad

        def source(folder):
            return SimpleNamespace(path=Path('roms') / folder / 'Game.lha')
        plain = b'\x00\x00\x03\xf3WHDLOADS some game\x00'
        self.assertFalse(cd32_pad(source('amiga'), plain))
        self.assertFalse(cd32_pad(source('amiga1200'), plain))
        for folder in ('amigacd32', 'CD32', 'Amiga CD32'):
            self.assertTrue(cd32_pad(source(folder), plain), folder)
        self.assertTrue(cd32_pad(source('amiga'), plain + b'lowlevel.library\x00'))      # the game reads the pad through ReadJoyPort
        self.assertTrue(cd32_pad(source('amiga1200'), plain + b'CD32 pad support\x00'))   # a slave that adds CD32 controls

    def test_the_player_and_the_reference_runs_hold_the_same_pads(self):
        text = (ROOT / 'retrorecomp' / 'amiga_conversion.py').read_text(encoding='utf-8')
        self.assertIn("'#define RR_AMIGA_CD32_PAD 1'", text)
        self.assertIn("*(['--cd32-pad'] if pad else [])", text)
        player = (ROOT / 'native' / 'amiga_machine' / 'amiga_player.c').read_text(encoding='utf-8')
        self.assertIn('rr_amiga_cd32_pad(session, cd32_pad ? 1 : 0);', player)
        adapter = (ROOT / 'native' / 'hostkit' / 'adapters' / 'rrhk_amiga.inc').read_text(encoding='utf-8')
        self.assertIn('machine.actions = cd32_pad ? a_cd32_actions : a_actions;', adapter)


class SelfTestProgramTests(unittest.TestCase):
    def test_the_slave_reads_as_a_whdload_slave(self):
        header = amiga_whdload.slave_header(amiga_whdload.hunks(selftest.slave(selftest.program())))
        self.assertEqual(header.version, 10)

    def test_the_program_reads_both_ports_as_lowlevel_does(self):
        words = selftest.program()
        for port, (clock, pin5, pin9) in selftest.PORTS.items():
            # Pin 6 an output held low, pin 5 an output driven low, nine reads of pin 9 with a clock (high then low) after each.
            serial = bytes.fromhex(f'08e8{clock:04x}0200' f'0890{clock:04x}' f'337c{pin5:04x}0034' '720076007408'
                                   f'30290016' f'0800{pin9:04x}' '670207c1' f'08d0{clock:04x}0890{clock:04x}' '5243')
            self.assertIn(serial, words, port)
        self.assertEqual(selftest.PORTS[2][0], 7)                # CIA-A's /FIR1: the game port
        self.assertEqual(selftest.PORTS[1][0], 6)                # /FIR0: the mouse port


if __name__ == '__main__':
    unittest.main()
