"""The Sega System 32's side of the shared arcade loop (retrorecomp/sys32_machine.py): what it declares of a set. No ROM; the one check of native
code (the repair of a saved EEPROM) needs a compiler and is skipped without one."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from unittest import mock

from retrorecomp import arcade_game, arcade_hints, compilation_inputs, feedback, sys32_board, sys32_catalogue, sys32_machine as machine
from retrorecomp.paths import ASSETS


class MachineTests(unittest.TestCase):
    def setUp(self):
        self.games = {name: game for name, game in sys32_catalogue.by_set().items() if game['support'] == 'phase1'}

    def test_every_set_in_scope_has_its_controls(self):
        for name, game in self.games.items():
            with self.subTest(name):
                described = machine.controls(game)
                self.assertEqual(len(machine.config(game)), 10)
                if described['guns']:
                    self.assertEqual(described['analogs'], [])
                for row in described['analogs']:
                    self.assertEqual(len(row), 10)
                    self.assertLess(row[2], 10)
                self.assertEqual(machine.refusal(game), '')
        self.assertEqual([name for name, game in self.games.items() if machine.config(game)[-1]], ['holo'])     # a mirror in the cabinet: drawn upside down
        self.assertEqual({name for name, game in self.games.items() if machine.guns(game)},
                         {'jpark', 'jparkj', 'jparkja', 'jparkjc', 'alien3', 'alien3u', 'alien3j'})
        self.assertEqual([row[0] for row in machine.controls(self.games['slipstrm'])['analogs']], ['ARCADE_WHEEL', 'ARCADE_PEDAL', 'ARCADE_PEDAL'])
        self.assertEqual([row[2] for row in machine.controls(self.games['sonic'])['analogs']], [4, 5, 6, 7, 8, 9])

    def test_the_processors(self):
        self.assertEqual([(cpu.role, cpu.name, cpu.native) for cpu in machine.cpus(self.games['ga2'])],
                         [('main', 'V60', True), ('sound', 'Z80', True), ('device', 'V25', False)])
        self.assertEqual(len(machine.cpus(self.games['holo'])), 2)

    def test_one_pass_is_enough_unless_the_sound_ran_somewhere_new(self):
        known = {}
        self.assertFalse(machine.merge(known, {'v60': [0x100000], 'v60_more': 0, 'z80': {'rom': [], 'ram': []}}))
        # A reference run interprets everything: what is translated anyway asks for nothing.
        self.assertFalse(machine.merge(known, {'z80': {'rom': [0, 0x9fff], 'ram': []}}))
        row = {'address': 0xe100, 'bytes': '3e01c900'}
        self.assertTrue(machine.merge(known, {'z80': {'rom': [0x12000], 'ram': [row]}}))
        self.assertFalse(machine.merge(known, {'z80': {'rom': [0x12000], 'ram': [row]}}))
        self.assertEqual(known['z80'], {'rom': [0x12000], 'ram': [row]})

    def test_what_a_game_is_built_from_is_in_its_stamp(self):
        files = {'native/' + name for name in machine.native_files()}
        self.assertEqual(files - set(compilation_inputs.manifest_names('sys32')), set())
        self.assertLessEqual({'native/sys32_machine/' + name for name in machine.NATIVE} | {'native/' + name for name in machine.SHARED}, files)

    def test_a_play_teaches_the_sound_processor_only(self):
        identity = 'cd' * 32
        with tempfile.TemporaryDirectory() as folder, mock.patch.dict(os.environ, RETRO_RECOMP_LIBRARY_DIR=str(Path(folder) / 'library')):
            rows = [feedback.Observation(arcade_hints.ROM, 0x12345, 1 << 24, bytes(1)), feedback.Observation(arcade_hints.SOUND_RAM, 0xe100, 1 << 24, bytes((1, 2, 3, 4))),
                    feedback.Observation(arcade_hints.ROM, 0x100, 1 << 24, bytes(1)),         # in the fixed ROM: it has its step already
                    feedback.Observation(arcade_hints.PLACE, 0x1234, 2, bytes(4)),        # the V60 and the V25 have no rows, whatever a file says
                    feedback.Observation(arcade_hints.PLACE, 0x1234, 2 << 24 | 2, bytes(4))]
            target = Path(folder) / 'game/datas/fallbacks' / f'sys32-{identity}.rrfb'
            target.parent.mkdir(parents=True)
            target.write_bytes(feedback.encode(rows, 'sys32', identity))
            feedback.ingest('sys32', identity, Path(folder) / 'game/datas/reports/x')
            hints = machine.MACHINE.hints(identity)
            self.assertEqual(sorted(hints), ['z80'])
            known = {}
            self.assertTrue(machine.merge(known, hints))
            self.assertEqual(known, {'z80': {'rom': [0x12345], 'ram': [{'address': 0xe100, 'bytes': '01020304'}]}})
            self.assertFalse(machine.merge(known, hints))

    def test_the_gear_lever_of_a_driving_game_keeps_its_place(self):
        games = self.games
        for name, levers in (('slipstrm', 1), ('slipstrmh', 1), ('radrj', 1), ('radm', 0), ('spidman', 0)):
            extra = machine.controls(games[name])
            mapped = arcade_game.controls(machine.MACHINE, games[name])
            self.assertEqual(len(arcade_game.toggle_numbers(machine.MACHINE, mapped, extra)), levers, name)
            self.assertEqual(arcade_game.toggle_notices(extra), [(1, 1, 'Gear Shift')] * levers, name)     # the window says « Gear: High/Low »

    def test_a_gun_game_has_its_aim(self):
        for name, game in self.games.items():
            if machine.guns(game):
                with self.subTest(name):
                    table = sys32_board.aim(game)
                    self.assertEqual(len(table), 2 * (320 + 224))
                    for first, last in ((0, 320), (320, 544), (544, 864), (864, 1088)):
                        self.assertEqual(list(table[first:last]), sorted(table[first:last]))
        park = sys32_board.aim(self.games['jpark'])
        self.assertEqual((park[0], park[118], park[319], park[320], park[543]), (0x40, 0x90, 0xc0, 0x40, 0xc0))

    def test_a_stick_is_a_gun_only_on_the_gun_games(self):
        sticks = {game['input']: game for game in sys32_catalogue.games() if any(
            name.startswith('ad_stick') for described in game['inputs'].values() for _, name, _ in described.get('inputs', ()))}
        self.assertEqual(set(sticks) - set(machine.GUN_INPUTS), {'arescue'})       # a new set with a stick is looked at before it counts
        self.assertEqual((machine.guns(sticks['arescue']), machine.refusal(sticks['arescue']) != ''), (0, True))
        self.assertEqual({name: machine.guns(game) for name, game in sticks.items() if name != 'arescue'}, {'alien3': 2, 'jpark': 2})

    def test_only_alien3_runs_its_gun_adjustment_and_leaves_the_test_menu(self):
        for name, game in self.games.items():
            if machine.guns(game) and game['init'] != 'init_alien3':
                self.assertEqual(machine.gun_setting(game), [], name)
        rows = [line.split() for line in machine.gun_setting(self.games['alien3'])]
        frames = [int(row[0]) for row in rows]
        self.assertEqual(frames, sorted(set(frames)))
        self.assertTrue(all(row[3].startswith('g0=') and row[4].startswith('g1=') for row in rows))     # a row without a gun puts it at (0, 0)
        test, service = 1 << arcade_game.ACTIONS['service'], 1 << arcade_game.ACTIONS['service1']
        presses = [int(row[1], 16) for row in rows if int(row[1], 16)]
        self.assertEqual((presses.count(test), presses.count(service), presses[-1]), (5, 13, test))
        self.assertEqual({row[3] for row in rows[15:20]}, {'g0=0,0', 'g0=319,0', 'g0=0,223', 'g0=319,223', 'g0=160,112'})

    def test_the_ports_are_in_the_order_of_the_board(self):
        text = (ASSETS / 'native/sys32_machine/sys32_arcade.cpp').read_text(encoding='utf-8')
        names = re.search(r'enum \{ (P1, .*?) \};', text).group(1).split(', ')
        self.assertEqual([name.removesuffix('_A') for name in machine.PORTS], names)

    def test_the_address_lines_of_the_v25_lose_no_byte(self):
        self.assertEqual(sorted(sys32_board.V25_LINES), list(range(16)))
        chip = bytes(address >> 8 for address in range(0x10000))
        self.assertEqual(sorted(sys32_board.v25_program(chip)), sorted(chip))

    def test_what_is_simulated_or_emulated_is_said(self):
        self.assertIn('simulated after MAME', ' '.join(machine.notes(self.games['sonic'])))
        self.assertIn('emulated', ' '.join(machine.notes(self.games['ga2'])))
        self.assertIn('replaced', ' '.join(machine.notes(self.games['jpark'])))
        self.assertEqual(machine.notes(self.games['holo']), [])

    def test_every_set_has_the_two_buttons_of_the_test_menu(self):
        for name, game in self.games.items():
            found = {control for port in machine.PORTS for _, control, _ in game['inputs'].get(port, {}).get('inputs', ())}
            self.assertLessEqual({'service', 'service1'}, found, name)


def _check_word(words):
    """The game's check word over a block's other words, low byte first (a second reading of sys32_gun_save.c)."""
    value = 0xdebdeb00
    for byte in [*b''.join(word.to_bytes(2, 'little') for word in words), None]:
        if byte is not None:
            value = value & 0xffffff00 | byte
        for _ in range(8):
            carry, value = value >> 31, value << 1 & 0xffffffff
            if carry:
                value ^= 0x10210000
    return value >> 16


def _eeprom(*blocks):
    """64 words, high byte first: four of a header, then two blocks of a check word and 29 words. Authored values, the limits at words 7 to 10 of a block."""
    words = [0x1111, 0x2222, 0x3333, 0]
    for limits, damaged in blocks:
        body = [3, 0, 0x0100, 0x0101, 0x0300, 0x0108, *limits, *range(19)]
        words += [_check_word(body) ^ damaged, *body]
    return b''.join(word.to_bytes(2, 'big') for word in words)


class GunSaveTests(unittest.TestCase):
    """A save that keeps Alien3's empty gun limits (a game closed during the first start's adjustment, or an older save) gets them set on loading."""
    EMPTY, SET, OWN = (0x817f,) * 4, (0xff00, 0xff01, 0xff00, 0xff01), (0xf010, 0xe808, 0xf212, 0xea0a)

    def test_only_empty_limits_in_a_sound_copy_are_set(self):
        try:
            from retrorecomp.core import run, toolchain
            from retrorecomp.platforms import build_executable, cmake_target_args
            cmake, generator = toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        native = ASSETS / 'native'
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / 'main.c').write_text('#include <stdio.h>\n#include "sys32_board.h"\n'
                'int main(int n, char **a) { unsigned char e[128]; FILE *f = fopen(a[1], "rb"); if (!f || fread(e, 1, 128, f) != 128) return 1; fclose(f);\n'
                'sys32_eeprom_set_empty_guns(e); f = fopen(a[2], "wb"); return !f || fwrite(e, 1, 128, f) != 128 || fclose(f); }\n', encoding='utf-8')
            includes = ' '.join(f'"{(native / name).as_posix()}"' for name in ('sys32_machine', 'sega_arcade', 'v60', '.'))
            (project / 'CMakeLists.txt').write_text('cmake_minimum_required(VERSION 3.20)\nproject(gun C)\n'
                f'add_executable(gun main.c "{(native / "sys32_machine/sys32_gun_save.c").as_posix()}")\ntarget_include_directories(gun PRIVATE {includes})\n', encoding='utf-8')
            run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
            run([cmake, '--build', project / 'build', '--config', 'Release'], log=project / 'build.log', timeout=600)
            program = build_executable(project / 'build', 'gun')

            def loaded(image):
                (project / 'in').write_bytes(image)
                subprocess.run([str(program), str(project / 'in'), str(project / 'out')], check=True, timeout=60)
                return (project / 'out').read_bytes()

            self.assertEqual(loaded(_eeprom((self.EMPTY, 0), (self.EMPTY, 0))), _eeprom((self.SET, 0), (self.SET, 0)))
            self.assertEqual(loaded(_eeprom((self.EMPTY, 1), (self.EMPTY, 0))), _eeprom((self.EMPTY, 1), (self.SET, 0)))          # a damaged copy is left
            for kept in (_eeprom((self.OWN, 0), (self.OWN, 0)), _eeprom((self.SET, 0), (self.SET, 0)), b'\xff' * 128,
                         _eeprom(((0x817f, 0x817f, 0xf212, 0xea0a), 0), (self.OWN, 0))):                                          # one gun set: the player's
                self.assertEqual(loaded(kept), kept)


if __name__ == '__main__':
    unittest.main()
