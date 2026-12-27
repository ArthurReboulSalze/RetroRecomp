"""CPS-1 region assembly and board description. Synthetic data only."""
import math
from pathlib import Path
import re
import unittest

from retrorecomp import cps1_board, cps1_catalogue

ROOT = Path(__file__).resolve().parents[1]


def region(tag, size, loads, erase=None):
    return {'tag': tag, 'bytes': size, 'erase': erase, 'loads': loads}


def load(op, name, offset, size):
    return {'op': op, 'name': name, 'offset': offset, 'bytes': size, 'crc32': 0, 'sha1': '0' * 40}


class AssemblyTests(unittest.TestCase):
    def test_mame_load_layouts(self):
        files = {'even': b'\x01\x02', 'odd': b'\x03\x04', 'swap': b'\x10\x11\x12\x13',
                 'w0': b'\xa0\xa1\xa2\xa3', 'w1': b'\xb0\xb1\xb2\xb3', 'byte': b'\xc0\xc1'}
        game = {'regions': [
            region('maincpu', 8, [load('load16_byte', 'even', 0, 2), load('load16_byte', 'odd', 1, 2),
                                  load('load16_word_swap', 'swap', 4, 4)]),
            region('gfx', 16, [load('load64_word', 'w0', 0, 4), load('load64_word', 'w1', 2, 4),
                               load('load64_byte', 'byte', 5, 2)], erase=0xff)]}
        regions = cps1_board.assemble(game, files)
        self.assertEqual(bytes(regions['maincpu']), bytes([1, 3, 2, 4, 0x11, 0x10, 0x13, 0x12]))
        self.assertEqual(bytes(regions['gfx']), bytes([0xa0, 0xa1, 0xb0, 0xb1, 0xff, 0xc0, 0xff, 0xff,
                                                       0xa2, 0xa3, 0xb2, 0xb3, 0xff, 0xc1, 0xff, 0xff]))

    def test_continue_reload_ignore_fill_and_copy(self):
        files = {'sound': bytes(range(8))}
        game = {'regions': [
            region('audiocpu', 16, [load('load', 'sound', 0, 2), {'op': 'ignore', 'bytes': 2},
                                    {'op': 'continue', 'offset': 8, 'bytes': 2},
                                    {'op': 'reload', 'offset': 12, 'bytes': 2},
                                    {'op': 'fill', 'offset': 4, 'bytes': 2, 'value': 0x7f}]),
            region('stars', 4, [{'op': 'copy', 'source': 'audiocpu', 'source_offset': 8, 'offset': 0, 'bytes': 4}])]}
        regions = cps1_board.assemble(game, files)
        self.assertEqual(bytes(regions['audiocpu']),
                         bytes([0, 1, 0, 0, 0x7f, 0x7f, 0, 0, 4, 5, 0, 0, 0, 1, 0, 0]))
        self.assertEqual(bytes(regions['stars']), bytes([4, 5, 0, 0]))

    def test_layout_outside_its_region_is_refused(self):
        game = {'regions': [region('oki', 2, [load('load16_byte', 'big', 0, 2)])]}
        with self.assertRaisesRegex(ValueError, 'does not fit'):
            cps1_board.assemble(game, {'big': b'\x01\x02'})


class DescriptionTests(unittest.TestCase):
    def test_final_fight_board_text(self):
        text = cps1_board.descriptor(cps1_catalogue.by_set()['ffight']).splitlines()
        for line in ('cps1-board 1', 'set ffight', 'cpu_clock 10000000', 'id 32 4', 'layer_control 46',
                     'priority 38 48 40 50', 'bank_sizes 32768 0 0 0', 'input DSWC 159', 'rotation 0'):
            self.assertIn(line, text)
        self.assertEqual(sum(line.startswith('range ') for line in text), 4)

    def test_twelve_megahertz_and_extra_ports(self):
        text = cps1_board.descriptor(cps1_catalogue.by_set()['sf2ce']).splitlines()
        self.assertIn('cpu_clock 12000000', text)
        self.assertIn('ports 54 0 0', text)
        self.assertIn('input IN2 255', text)


class SpecialBoardTests(unittest.TestCase):
    def test_pang3_program_is_descrambled_from_0x80000_on_the_low_bytes_only(self):
        program = bytearray(0x100000)
        for value in range(256):                          # every low byte once, from 0x80000, with a high byte that must stay
            program[0x80000 + 2 * value:0x80002 + 2 * value] = bytes((0xa5, value))
        program[0x7fffe:0x80000] = bytes((0x12, 0x34))    # the word before the scrambled range stays as it is
        out = cps1_board.pang3_decrypt(bytes(program))
        self.assertEqual(out[0x7fffe:0x80000], bytes((0x12, 0x34)))
        self.assertEqual(out[0x80000:0x80002], bytes((0xa5, 0x50 ^ 0x88)))     # low byte 0: the two inverted bits (3 and 7)
        self.assertEqual(out[0x80002:0x80004], bytes((0xa5, 0x04 ^ 0x50 ^ 0x88)))
        self.assertEqual(out[0x80000::2][:256], b'\xa5' * 256)
        self.assertEqual(len(set(out[0x80001:0x80200:2])), 256)                  # a byte substitution: still 256 values
        with self.assertRaisesRegex(ValueError, 'shorter'):
            cps1_board.pang3_decrypt(bytes(0x80000))

    def test_forgotten_worlds_and_pang3_board_text(self):
        forgottn = cps1_board.descriptor(cps1_catalogue.by_set()['forgottn']).splitlines()
        self.assertIn('dial upd4701', forgottn)
        self.assertIn('cpu_clock 10000000', forgottn)
        pang3 = cps1_board.descriptor(cps1_catalogue.by_set()['pang3']).splitlines()
        self.assertIn('eeprom 93c46', pang3)
        self.assertIn('cpu_clock 12000000', pang3)
        for name in ('ffight', 'sfzch'):
            text = cps1_board.descriptor(cps1_catalogue.by_set()[name])
            self.assertNotIn('dial', text)
            self.assertNotIn('eeprom', text)

    def test_sf2ee_board_text_moves_the_cps_b_window_only(self):
        sf2 = cps1_catalogue.by_set()['sf2']
        moved = cps1_board.descriptor(dict(sf2, init='init_sf2ee')).splitlines()
        self.assertIn('cps_b_base 8389056', moved)              # 0x8001c0, decimal like every number of board.txt
        plain = cps1_board.descriptor(dict(sf2, init='empty_init')).splitlines()
        self.assertEqual([line for line in moved if line != 'cps_b_base 8389056'], plain)
        for name in ('sf2', 'ffight', 'pang3', 'wof', 'sfzch'):
            self.assertNotIn('cps_b_base', cps1_board.descriptor(cps1_catalogue.by_set()[name]))
        self.assertIn('cps_b_base 8389056', cps1_board.descriptor(cps1_catalogue.by_set()['sf2ue']))

    def test_cps_changer_select_is_the_coin_button(self):
        from retrorecomp import cps1_build
        rows = cps1_build.input_table(cps1_catalogue.by_set()['sfzch'])
        coin = cps1_build.ACTIONS['coin']
        self.assertEqual(sorted((mask, player) for _, mask, action, player in rows if action == coin), [(4, 1), (8, 2)])
        self.assertEqual({action for *_, action, player in rows if player == 1 and action < 6}, set(range(6)))


class OkiTableTests(unittest.TestCase):
    def test_step_sizes_match_mame_formula(self):
        source = (ROOT / 'native/cps1_oki.c').read_text(encoding='utf-8')
        table = re.search(r'step_size\[49\] = \{([^}]*)\}', source).group(1)
        values = [int(value) for value in table.replace('\n', ' ').split(',') if value.strip()]
        self.assertEqual(values, [math.floor(16.0 * math.pow(11.0 / 10.0, step)) for step in range(49)])


if __name__ == '__main__':
    unittest.main()
