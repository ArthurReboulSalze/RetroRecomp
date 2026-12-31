"""Sega Saturn: a game takes the light gun when its disc says so, and then its runs play with one (saturn_guns.py)."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import saturn, saturn_build, saturn_conversion, saturn_guns, saturn_title
from retrorecomp.netplay import gun_modes, session_pipe as pipe
from tests.test_saturn_disc import header, write_disc


class Built(Exception):
    pass


def disc_header(peripherals: str, product: str = 'T-00000') -> bytes:
    data = bytearray(header(product=product))
    data[0x50:0x60] = peripherals.encode('ascii').ljust(16)
    return bytes(data)


class SaturnGunTests(unittest.TestCase):
    def test_the_disc_says_it(self):
        for peripherals, gun in (('J', False), ('JMGE', True), ('JEG', True), ('JAM', False), ('', False)):
            with self.subTest(peripherals), tempfile.TemporaryDirectory() as folder:
                read = saturn.read_input(write_disc(Path(folder), 'disc', disc_header(peripherals))).identity.header.peripherals
                self.assertEqual(saturn_guns.takes_gun(read), gun)
                self.assertEqual(bool(saturn_guns.describe(read, 'T-00000')), gun)
                self.assertEqual(saturn_guns.config(read, 'T-00000'), '#define RR_SATURN_GUN 2\n' if gun else '')
                self.assertFalse(saturn_guns.gun_first(read, 'T-00000'))
        self.assertEqual(saturn_guns.config('JMGE', 'MK-81043'), '#define RR_SATURN_GUN 1\n#define RR_SATURN_GUN_LATE 45, 7\n')
        self.assertEqual(saturn_guns.config('JMGE', 'MK-81802'), '#define RR_SATURN_GUN 1\n#define RR_SATURN_GUN_ONLY 1\n')
        self.assertEqual(saturn_guns.describe('JG', 'MK-81802')['gun_choice']['options'], ['Virtua Gun'])
        self.assertLessEqual(saturn_guns.PADS_SEEN, set(saturn_guns.GUN_FIRST))
        self.assertEqual(saturn_guns.config('J', 'MK-81043'), '')
        self.assertEqual([saturn_guns.describe('JG', product)['gun_choice']['default'] for product in ('MK-81043', 'T-00000')], ['Virtua Gun', 'Pad'])
        self.assertLessEqual(set(saturn_guns.LATE), set(saturn_guns.GUN_FIRST))

    def test_the_route_is_what_the_runner_takes(self):
        options = saturn_title.inputs(saturn_guns.route())
        by = {name: [value for option, value in zip(options[::2], options[1::2]) if option == name] for name in ('--pad', '--pad2', '--gun')}
        self.assertEqual(by['--pad'], [])
        self.assertEqual(sum(map(len, by.values())), len(saturn_guns.route()))
        self.assertLessEqual(len(by['--gun']), 96)
        self.assertLessEqual(len(by['--pad2']), saturn_title.PADS_MAX)
        beside = 0
        for name, first in (('--gun', 1), ('--pad2', 0)):
            ends = 0
            for pulse in by[name]:
                parts = pulse.split(':')
                start, fields = int(parts[first]), int(parts[first + 1])
                self.assertGreaterEqual(start, ends)
                ends = start + fields
                self.assertGreater(fields, 0)
                buttons = int(parts[-1], 16)
                if name == '--gun':
                    self.assertIn(buttons, (saturn_guns.TRIGGER, saturn_guns.GUN_START))
                    beside += parts[3:5] == ['-', '-']
                    self.assertTrue(parts[3:5] == ['-', '-'] or all(0 <= int(place) <= 1000 for place in parts[3:5]))
                else:
                    self.assertTrue(buttons and not buttons & ~0xFFF8)
            self.assertLessEqual(ends, saturn_title.PREPARE_FRAMES)
        self.assertGreater(beside, 5)

    def test_a_pad_route_is_unchanged(self):
        route = saturn_title.play_route()
        self.assertEqual(saturn_title.inputs(route), [part for pulse in route for part in ('--pad', pulse)])

    def test_a_conversion_plays_a_gun_game_with_the_gun(self):
        common = saturn_title.play_route()
        for peripherals, product, route in (('J', 'MK-81043', common), ('JG', 'MK-81043', saturn_guns.route()), ('JG', 'T-00000', common)):
            with self.subTest(peripherals + product), tempfile.TemporaryDirectory() as folder:
                root, seen, said = Path(folder), {}, []

                def build(*_args, **asked):
                    seen.update(asked)
                    raise Built

                with mock.patch.object(saturn_build, 'build', build), \
                        mock.patch.object(saturn_conversion.bios_check, 'find', return_value=(root / 'bios.bin', 'a BIOS', '0' * 64)), self.assertRaises(Built):
                    saturn_conversion.convert(write_disc(root, 'disc', disc_header(peripherals, product)), saturn_bios=root, output=root / 'out', work=root / 'work', emit=said.append)
                self.assertEqual(seen['pads'], route)
                self.assertEqual(any('light gun' in line for line in said), 'G' in peripherals)

    def test_a_match_knows_its_two_guns(self):
        self.assertEqual(gun_modes.guns_of_report({'light_guns': saturn_guns.describe('JG', 'MK-81043')}), 2)
        self.assertEqual(gun_modes.guns_of_report({'light_guns': saturn_guns.describe('J', 'MK-81043')}), 0)
        self.assertEqual(gun_modes.of_report({'light_guns': saturn_guns.describe('JG', 'MK-81043')}, 'saturn'), gun_modes.TWO_GUNS)

    def test_a_game_that_starts_with_the_pads_is_offered_as_a_pad_game(self):
        """The host's own way of sharing stands, the turns too; it stays on the « Shoot » shelf."""
        report = {'light_guns': saturn_guns.describe('JG', 'T-00000')}
        mode = gun_modes.of_report(report, 'saturn')
        self.assertEqual((mode, gun_modes.has_gun(report), gun_modes.choices(mode, 'saturn')), (gun_modes.NONE, True, ()))
        self.assertEqual([gun_modes.sharing(mode, chosen) for chosen in range(3)], [0, 1, 2])
        self.assertFalse(gun_modes.pads_first({'light_guns': {'port1': 'GunCon', 'port2': 'GunCon', 'gun_choice': {'default': 'DualShock'}}}))
        hello = lambda own: pipe.Hello(pipe.ABI, 2, pipe.CAP_DIGEST | pipe.CAP_POINTER, 0, 59826, 'Sega Saturn', own, 0, 2)
        for shared in ({'shared': True}, {'shared': True, 'turns': True}):
            pipe.check_hello(hello('ports=pads\n'), 2, **shared)
            pipe.check_hello(hello('ports=guns\n'), 2, options='ports=pads', **shared)          # a guest that kept its guns: the host's word is the match's
            for own, match in (('ports=guns\n', ''), ('ports=pads\n', 'ports=guns'), ('', '')):
                with self.assertRaisesRegex(pipe.Refused, 'one controller per player'):
                    pipe.check_hello(hello(own), 2, options=match, **shared)
        pipe.check_hello(hello('ports=guns\n'), 2)


if __name__ == '__main__':
    unittest.main()
