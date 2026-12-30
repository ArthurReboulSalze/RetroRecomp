"""What the Saturn engine cannot do, put into words from its runner's output (authored lines, no byte of a game)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from retrorecomp import saturn_build, saturn_limits
from tests.test_saturn_conversion import RUN

STOPPED = 'frames=48 failed_captures=0\nresult=unhandled bus access pc=06029eb8 native=0 native_work_ram=0 interpreted=9 clocks=5 interrupts=31\n'


def lost(field: int, settings: str) -> str:
    return f'Cannot render the current VDP2 configuration {settings}\nFrame {field} render failed\n'


class StopTests(unittest.TestCase):
    def test_the_access_nothing_answered_becomes_what_the_game_asks_for(self):
        for line, words in (('write address=25d00002 size=2 value=0000000c', 'double-interlaced picture'),
                            ('write address=25f80000 size=2 value=000080d1', 'double-interlaced picture'),
                            ('write address=25f80000 size=4 value=80500000', 'an interlaced picture'),
                            ('write address=25f80000 size=2 value=00008004', 'high-resolution monitor'),
                            ('write address=25d00000 size=2 value=00000002', 'a rotated or HDTV VDP1 frame buffer'),
                            ('read address=22400000 size=2', 'a read of the cartridge slot (22400000)'),
                            ('write address=25d00006 size=2 value=00000003', 'a write of the VDP1 registers (25d00006, value 3)')):
            with self.subTest(line):
                self.assertIn(words, saturn_limits.stop_reason(STOPPED + line + '\n'))

    def test_a_run_that_went_well_has_no_reason_and_another_stop_keeps_its_own_words(self):
        self.assertIsNone(saturn_limits.stop_reason(RUN))
        self.assertIsNone(saturn_limits.stop_reason('CMake Error: no compiler\n'))
        self.assertEqual(saturn_limits.stop_reason('result=unsupported instruction pc=06004000 native=0\n'), 'unsupported instruction at 06004000')
        self.assertIn('cannot start this disc (no IP)', saturn_limits.stop_reason('Saturn direct boot: no IP\n'))

    def test_the_preparation_and_the_check_run_say_it(self):
        line = 'write address=25d00002 size=2 value=0000000c\n'
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            self.assertIsNone(saturn_build.preparation_stop(project))           # never started: the build's own message counts
            inputs = project / 'build' / 'native-inputs'
            inputs.mkdir(parents=True)
            (inputs / 'prepare.log').write_text(STOPPED + line, encoding='utf-8')
            self.assertIn('double-interlaced', saturn_build.preparation_stop(project))
        with self.assertRaisesRegex(saturn_build.ConversionError, 'stopped in its check run .the game asks for a double-interlaced'):
            saturn_build.read_run(STOPPED + line, 1, Path('check.log'), 400)


class PictureTests(unittest.TestCase):
    def test_the_settings_of_a_lost_picture_are_named_for_the_layers_shown_only(self):
        found = saturn_limits.pictures(lost(1680, '000=8010 020=0011 0ea=0202 0d0=0020') + lost(1696, '000=8012 020=0021 0ea=0008'), 400)
        self.assertEqual((found['checked'], found['not_drawn'], found['first_not_drawn']), (400, 2, 1680))
        self.assertEqual(found['asked_for'], ['a priority that changes with the dot', 'a window made of sprites', 'a second rotating layer'])
        # A 640-dot screen and two rotations in one layer are drawn: neither is the reason.
        self.assertEqual(saturn_limits.pictures(lost(16, '000=8002 020=0011 0b0=0002'), 4)['asked_for'], [])
        unknown = saturn_limits.pictures(lost(16, '000=8010 00e=930b'), 4)
        self.assertEqual(unknown['asked_for'], [])
        self.assertIn('VDP2 settings 000=8010 00e=930b', saturn_limits.pictures_in_words(unknown))

    def test_a_few_lost_pictures_are_reported_and_half_of_them_refuse_the_game(self):
        few = RUN + ''.join(lost(16 * i, '000=8010 020=0001 0ea=0002') for i in range(1, 5))
        found = saturn_build.read_run(few, 1, Path('check.log'), 8)             # the runner ends with an error when it misses one
        self.assertEqual(found['pictures']['not_drawn'], 4)
        self.assertEqual(saturn_build.read_run(RUN, 0, Path('check.log'), 8)['pictures']['not_drawn'], 0)
        with self.assertRaisesRegex(saturn_build.ConversionError, '5 of 8 pictures, from field 16: a priority that changes with the dot'):
            saturn_build.read_run(few + lost(80, '000=8010 020=0001 0ea=0002'), 1, Path('check.log'), 8)


    def test_reads_of_the_reserved_area_are_an_assumption_of_the_report(self):
        line = 'reserved_reads count={} first={} field={} answer=0\n'
        self.assertEqual(saturn_build.read_run(RUN, 0, Path('check.log'))['assumptions'], [])
        self.assertEqual(saturn_build.read_run(RUN + line.format(0, '00000000', 0), 0, Path('check.log'))['assumptions'], [])
        found, = saturn_build.read_run(RUN + line.format(15, '8606a3a2', 2819), 0, Path('check.log'))['assumptions']
        self.assertEqual((found['count'], found['first_address'], found['first_field'], found['answer']), (15, '8606a3a2', 2819, 0))
        self.assertIn('not a fact', found['status'])
        self.assertIn('read 15 times at reserved addresses (first 8606a3a2)', saturn_limits.assumption_in_words(found))

    def test_the_light_a_gun_sees_in_the_dark_is_a_difference_of_the_report(self):
        found, = saturn_build.read_run(RUN + 'light_gun ports=1\n', 0, Path('check.log'))['assumptions']
        self.assertEqual((found['id'], found['ports'], found['status']), ('light_gun_light', 1, 'a known difference'))
        self.assertIn('dark places', saturn_limits.assumption_in_words(found))

    def test_drawings_held_until_the_change_are_an_assumption_of_the_report(self):
        read = lambda text: saturn_build.read_run(RUN + text, 0, Path('check.log'))['assumptions']
        self.assertEqual(read('held_draws count=0 field=0\n'), [])
        found, = read('held_draws count=443 field=739\n')
        self.assertEqual((found['id'], found['count'], found['first_field']), ('vdp1_held_draws', 443, 739))
        self.assertIn('not a fact', found['status'])
        self.assertIn('443 drawings', saturn_limits.assumption_in_words(found))
        both = read('held_draws count=1 field=9\nreserved_reads count=2 first=8606a3a2 field=7 answer=0\n')
        self.assertEqual([one['id'] for one in both], ['sh2_reserved_reads', 'vdp1_held_draws'])

    def test_a_lost_sound_processor_code_in_the_picture_memory_and_single_bytes_are_said(self):
        read = lambda text: saturn_build.read_run(RUN + text, 0, Path('check.log'))['assumptions']
        self.assertEqual(read('sound_lost count=0 first=00000000 field=0 still=0 reason=no-answer\nsound_missed what=voice count=0 first=00000000 value=0000 field=0\nvdp2_byte_writes count=0 first=00000000 field=0\nvdp2_byte_reads count=0 first=00000000 field=0\n'), [])
        found = read('sound_lost count=2 first=00100000 field=7 still=0 reason=no-answer\n'
                     'vdp2_code processor=master-sh2 instructions=900 first=05e3c7e0 field=12\n'
                     'vdp2_code processor=slave-sh2 instructions=3 first=25e00000 field=15\n'
                     'vdp2_byte_writes count=5 first=05f8010a field=11\nvdp2_byte_reads count=1 first=05f80005 field=9\n')
        self.assertEqual([(one['id'], one['count'], one['first_address'], one['first_field']) for one in found],
                         [('sound_68000_lost', 2, '00100000', 7), ('vdp2_byte_writes', 5, '05f8010a', 11), ('vdp2_byte_reads', 1, '05f80005', 9),
                          ('vdp2_code', 900, '05e3c7e0', 12), ('vdp2_code', 3, '25e00000', 15)])
        self.assertEqual([one.get('processor') for one in found[3:]], ['master-sh2', 'slave-sh2'])
        words = [saturn_limits.assumption_in_words(one) for one in found]
        for text, part in zip(words, ('lost 2 times', 'wrote 5 single bytes', 'read 1 single bytes', '900 instructions of master-sh2', '3 instructions of slave-sh2')):
            self.assertIn(part, text)

    def test_a_sound_processor_that_never_starts_again_does_not_read_as_one_that_does(self):
        read = lambda still: saturn_build.read_run(RUN + f'sound_lost count=1 first=00100000 field=33 still={still} reason=no-answer\n', 0, Path('check.log'))['assumptions']
        (back,), (silent,) = read(0), read(1)
        self.assertEqual((back['started_again'], silent['started_again']), (True, False))
        self.assertIn('started it again', saturn_limits.assumption_in_words(back))
        self.assertIn('may stay silent', saturn_limits.assumption_in_words(silent))
        self.assertNotIn('silent', saturn_limits.assumption_in_words(back))
        self.assertNotEqual(back['note'], silent['note'])

    def test_what_the_sound_went_without_is_in_the_report_and_the_log(self):
        """70-silent-voices.patch: none of these stops a game any more, so a conversion must say each."""
        read = lambda text: saturn_build.read_run(RUN + text, 0, Path('check.log'))['assumptions']
        line = 'sound_missed what={} count={} first={} value={} field={}\n'
        found = read(line.format('voice', 3, '0000001b', '19a0', 2431) + line.format('transfer', 1, '00100416', '3010', 90) + line.format('register', 6, '00100430', '0000', 12))
        self.assertEqual([(one['id'], one['count'], one['first_field']) for one in found],
                         [('sound_silent_voices', 3, 2431), ('sound_dma_not_made', 1, 90), ('sound_unknown_registers', 6, 12)])
        for one, part in zip(found, ('3 voices stayed silent', '1 copies by the sound chip', '6 accesses to the sound chip')):
            self.assertIn(part, saturn_limits.assumption_in_words(one))
        odd, = read('sound_lost count=1 first=00001001 field=3 still=1 reason=odd-address\n')
        self.assertIn('odd address', odd['note'])

    def test_a_transparency_by_dot_is_named_only_where_it_is_not_drawn(self):
        """63-special-colour-calculation.patch draws it (0ee: mode 2 of the first layer); what it keeps refusing has its own words."""
        asked = lambda registers: saturn_limits.pictures(lost(16, '000=8010 020=0001 0ec=0001 0ee=0002 ' + registers), 4)['asked_for']
        self.assertEqual(asked('028=0010'), [])
        self.assertEqual(asked('028=0030'), ['a transparency chosen by colour codes in a layer that has none'])
        self.assertEqual(asked('028=0010 0e8=0001'), [])
        self.assertEqual(saturn_limits.pictures(lost(16, '000=8010 020=0001 0e8=0001 0ec=0421 0ee=0001'), 4)['asked_for'], ['four images mixed in one dot'])
        self.assertEqual(asked('0d6=2000 0e0=0010'), ['a window made of sprites'])
        self.assertEqual(asked('0d6=2000'), [])
        self.assertEqual(asked('0d6=0800 0dc=8000 0d0=0002 0d8=8000 0d4=0300'), [])                     # drawn since 71 and 72
        self.assertEqual(asked('0d4=2000 0e0=0010'), ['a window made of sprites'])

    def test_a_hidden_layer_can_be_the_cause_of_a_refusal(self):
        """NBG2 by character, hidden by the colours of NBG0 (74): the engine still mixes the picture by the manual, and refuses what it does not mix."""
        asked = lambda registers: saturn_limits.pictures(lost(16, '000=8010 020=0005 028=0020 0ee=0010 ' + registers), 4)['asked_for']
        self.assertEqual(asked('0ec=0004 0d6=2000 0e0=0010'), ['a window made of sprites'])
        self.assertEqual(asked('0ec=0425 0e8=0001'), ['four images mixed in one dot'])
        self.assertEqual(asked('0ec=0001 0d6=2000 0e0=0010'), [])                          # it does not calculate
        self.assertEqual(asked('0ec=0004 0ee=0020 02a=0002'), [])                          # its own settings refuse nothing

    def test_what_the_engine_draws_since_1_20_is_not_named(self):
        """The registers of the three games it left out (71 to 73), then what 73 keeps refusing, and a screen without room (74)."""
        asked = lambda registers: saturn_limits.pictures(lost(16, registers), 4)['asked_for']
        self.assertEqual(asked('000=8101 020=010f 028=1111 02a=1110 0d2=8f00 0d8=8002 0dc=8002 0e0=1423 0ec=0540'), [])
        self.assertEqual(asked('000=8001 020=0101 028=0111 02a=0001 0d0=0303 0d2=0303 0d4=0303 0d8=92f0 0e0=0020'), [])
        world = '000=8000 00e=134b 020=1016 028=0011 02a=1100 03a=3700 0b0=0003 0b4=7171 0d6=0008 0dc=92f2 0e0=1520 0e8=0010 0ec=0110 0ee=0030'
        self.assertEqual(asked(world), [])
        self.assertEqual(asked(world + ' 022=0310'), ['blocks of dots in a rotating layer with its own line colour'])
        self.assertEqual(asked(world + ' 022=0010'), [])                                                                    # blocks of one dot
        self.assertEqual(asked((world + ' 022=0310').replace('0b0=0003 0b4=7171', '0b4=7100')), [])                          # B's table, which mode 0 does not read
        self.assertEqual(asked(world.replace('0e8=0010 0ec=0110', '0e8=0012 0ec=0112')), ['two layers that both add the line colour'])
        self.assertEqual(asked('000=8010 020=000f 028=0042 0ea=0020 0d2=2000'), [])
        self.assertEqual(asked('000=8010 020=000f 028=0010 0ea=0020'), ['a priority that changes with the dot'])
        for registers, hidden in (('028=0010 098=0001', True), ('028=0000 098=0001', False), ('028=0000 098=0002', True), ('028=0010 098=0100', False),
                                  ('028=0011 020=000e 098=0001', False)):
            with self.subTest(registers):                               # the reduction of NBG0 hides NBG2, whose dots change their priority
                self.assertEqual(asked('000=8010 020=000f 0ea=0020 ' + registers), [] if hidden else ['a priority that changes with the dot'])

if __name__ == '__main__':
    unittest.main()
