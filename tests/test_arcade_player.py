"""The shared arcade player and its loop, without a ROM: the generated tables, the pack, the state's key, the processors' table and the core's native checks."""
import contextlib
import io
from pathlib import Path
import sys
import tempfile
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from retrorecomp import arcade_conversion, arcade_game, arcade_regions
from retrorecomp.arcade_machine import Build, CpuRow
from retrorecomp.core import ConversionError
from retrorecomp.netplay import session_pipe

import arcade_player_selftest as selftest
import arcade_start_selftest


class TableTests(unittest.TestCase):
    def test_a_gun_set_carries_its_own_adjustment_and_no_other_set_does(self):
        """D49: a machine's rows for a gun set go into arcade_game.c as one C string, played unseen on a first start; a set without
        guns has NULL. Inputs only: no ROM byte."""
        from dataclasses import replace
        from retrorecomp import sys18_board, sys18_catalogue
        sets, rows = sys18_catalogue.by_set(), ['0 000 000 000', '5 001 000 000']
        machine = replace(sys18_board.MACHINE, gun_setting=lambda game: rows if game['init'] in sys18_board.SYSTEM_18.guns else None)
        source = arcade_game.game_source(machine, sets['lghost'], 'Laser Ghost')
        self.assertIn('"' + '\\n'.join(rows) + '\\n"', source)
        other = next(game for name, game in sets.items() if game['init'] not in sys18_board.SYSTEM_18.guns)
        self.assertTrue(arcade_game.game_source(machine, other, 'Other').rstrip().endswith('NULL, toggles, 0};'))

    def test_the_players_and_buttons_come_from_the_controls(self):
        self.assertEqual(arcade_game.controls(selftest.machine(), selftest.GAME), [(0, 0, 8, 0x10), (0, 0, 0, 0x20), (1, 1, 6, 0x80), (1, 0, 14, 0x40), (1, 0, 15, 0x10), (1, 1, 2, 1)])

    def test_a_control_that_keeps_its_place_is_a_control_of_the_set(self):
        machine = selftest.machine()
        mapped = arcade_game.controls(machine, selftest.GAME)
        self.assertEqual(arcade_game.toggle_numbers(machine, mapped, {'toggles': [('SYSTEM', 1), ('P1', 0x20)]}), {(1, 1, 2, 1): 1, (0, 0, 0, 0x20): 2})
        self.assertEqual(arcade_game.toggle_numbers(machine, mapped, {}), {})
        with self.assertRaises(ValueError):
            arcade_game.toggle_numbers(machine, mapped, {'toggles': [('SYSTEM', 2)]})

    def test_a_named_toggle_says_its_place_and_a_gear_lever_says_its_gear(self):
        """The window's notice of a control that keeps its place: a name the catalogue gives (MAME's PORT_NAME) reaches arcade_game.c, a gear lever by
        its name (GEAR_NAMES, any case) and every other as a switch; an unnamed toggle has no row and changes without a word."""
        extra = {'toggles': [('SYSTEM', 1, 'Gear Shift'), ('P1', 0x20), ('P1', 0x10, 'Turbo')]}
        self.assertEqual(arcade_game.toggle_notices(extra), [(1, 1, 'Gear Shift'), (3, 0, 'Turbo')])
        self.assertEqual(arcade_game.toggle_notices({'toggles': [('SYSTEM', 1)]}), [])
        with self.assertRaises(ValueError):
            arcade_game.toggle_notices({'toggles': [('SYSTEM', 1, 'Vitesse \xe9')]})
        source = arcade_game.game_source(selftest.machine(controls=lambda game: {'toggles': [('SYSTEM', 1, 'GEAR')]}), selftest.GAME, 'Title')
        self.assertIn('    {1, 1, "GEAR"},', source)
        self.assertTrue(source.rstrip().endswith('toggles, 1};'))
        plain = arcade_game.game_source(selftest.machine(), selftest.GAME, 'Title')
        self.assertIn('static const ArcadeToggle toggles[] = {\n    {0, 0, ""},\n};', plain)
        self.assertTrue(plain.rstrip().endswith('toggles, 0};'))

    def test_a_control_can_depend_on_a_switch(self):
        machine = selftest.machine()
        mapped = arcade_game.controls(machine, selftest.GAME)
        known = len(mapped)
        self.assertEqual(arcade_game.conditions(machine, mapped, {'when': [('P1', 0, 'button1', 0x20, 'DSW', 1, 0), ('P1', 2, 'coin', 0x40, 'DSW', 1, 1)]}),
                         {(0, 0, 0, 0x20): (2, 1, 0), (0, 2, 7, 0x40): (2, 1, 1)})
        self.assertEqual(mapped[known:], [(0, 2, 7, 0x40)])
        with self.assertRaises(ValueError):
            arcade_game.conditions(machine, mapped, {'when': [('P1', 0, 'coin', 1, 'DSW', 1, 2)]})
        with self.assertRaises(ValueError):                                                  # no switch holds bit 1 of that port
            arcade_game.game_source(selftest.machine(controls=lambda game: {'when': [('P1', 0, 'coin', 1, 'DSW', 2, 0)]}), selftest.GAME, 'Title')

    def test_a_pedal_takes_a_button_the_game_does_not_read(self):
        pedal = lambda player=0: ('ARCADE_PEDAL', player, 0, 0, 1, 0, 255, 0, 50, 10)
        reads = lambda *actions: [(0, 0, action, 1) for action in actions]
        buttons = lambda mapped, *rows: [row[-2:] for row in arcade_game.analog_rows(mapped, {'analogs': list(rows)})]
        self.assertEqual(buttons(reads(0, 1), pedal(), pedal()), [(2, -1), (3, -1)])
        self.assertEqual(buttons(reads(0), ('ARCADE_WHEEL', 0, 0, 0, 0, 0, 255, 128, 50, 10), ('ARCADE_THROTTLE', 0, 1, 0, 0, 0, 255, 0, 50, 10)), [(-1, -1), (1, 2)])
        self.assertEqual(buttons(reads(0, 1, 2, 3, 4), pedal(), pedal()), [(5, -1), (-1, -1)])
        self.assertEqual(buttons(reads(0, 1), pedal(1)), [(0, -1)])          # the other player's buttons are free

    def test_a_spring_takes_a_button_for_each_way_it_moves(self):
        spring = lambda turned, low, high, centre: ('ARCADE_SPRING', 0, 0, turned, 1, low, high, centre, 50, 1)
        buttons = lambda *rows: [row[-2:] for row in arcade_game.analog_rows([(0, 0, action, 1) for action in (0, 1, 2)], {'analogs': list(rows)})]
        self.assertEqual(buttons(spring(0, 0, 3, 0), spring(1, 1, 5, 3), spring(1, 0, 5, 0)), [(3, -1), (4, 5), (-1, -1)])
        self.assertEqual(buttons(spring(1, 0, 5, 0)), [(-1, 3)])             # reversed and one-sided: the other way of the stick
        with self.assertRaises(ValueError):
            buttons(spring(0, 0, 3, 0), ('ARCADE_PEDAL', 0, 1, 0, 1, 0, 255, 0, 50, 10))

    def test_what_the_tables_cannot_hold_is_an_error(self):
        for wrong in ([{**selftest.DIPS[0], 'port': 'NONE'}], [{**selftest.DIPS[0], 'settings': [[0, 'One']]}], [{**selftest.DIPS[0], 'condition': ['NONE', 1, True, 1]}],
                      [{**selftest.DIPS[0], 'name': 'Dur\xe9e'}]):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                arcade_game.game_source(selftest.machine(dips=lambda game: wrong), selftest.GAME, 'Title')
        with self.assertRaises(ValueError):
            arcade_game.controls(selftest.machine(), {'set': 'none', 'inputs': {}})

    def test_a_title_is_ascii_c_whatever_its_letters(self):
        source = arcade_game.game_source(selftest.machine(), selftest.GAME, 'A "b" \\ \xe9')
        self.assertIn(r'"A \042b\042 \134 \303\251"', source)
        source.encode('ascii')

    def test_the_pack_is_what_the_program_reads(self):
        data = arcade_game.pack({'tiles': b'123', 'board': b'\0\1'})
        self.assertEqual(data[:4], b'RRAP')
        raw = zlib.decompress(data[8:])
        self.assertEqual(int.from_bytes(data[4:8], 'little'), len(raw))
        self.assertEqual(raw, (2).to_bytes(4, 'little') + b'board'.ljust(24, b'\0') + (2).to_bytes(4, 'little') + b'tiles'.ljust(24, b'\0') + (3).to_bytes(4, 'little') + bytes((0, 1)) + b'123')

    def test_a_quick_state_is_tied_to_the_set_and_to_the_sources(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'board.c'
            source.write_bytes(b'one')
            build = Build({}, '', {}, (source,))
            text = lambda identity='a' * 64, number=99: arcade_game.state_config(selftest.machine(state_number=number), identity, 'Title', build)
            first = text()
            self.assertNotEqual(first, text('b' * 64))
            self.assertNotEqual(first, text(number=98))
            source.write_bytes(b'two')
            self.assertNotEqual(first, text())


class RegionTests(unittest.TestCase):
    """Small regions written by hand, and the CPS-1's loader as the second opinion on every layout it has."""
    def game(self, size, *loads, erase=None):
        return {'set': 'made_up', 'regions': [{'tag': 'cpu', 'bytes': size, 'erase': erase, 'loads': list(loads)}]}

    def test_the_loads_of_the_mame_loader(self):
        data = {'a': bytes(range(1, 9)), 'b': bytes(range(0x11, 0x19))}
        load = lambda op, name, offset, size: {'op': op, 'name': name, 'offset': offset, 'bytes': size}
        more = lambda op, offset, size: {'op': op, 'offset': offset, 'bytes': size}
        rows = {'bytes': (self.game(16, load('load16_byte', 'a', 1, 8), load('load16_byte', 'b', 0, 8)), '1101120213031404150516061707' + '1808'),
                'swap': (self.game(8, load('load16_word_swap', 'a', 0, 8)), '0201040306050807'),
                'continue': (self.game(12, load('load', 'a', 8, 4), more('continue', 0, 4), erase=0xff), '05060708ffffffff01020304'),
                'reload': (self.game(8, load('load', 'a', 0, 4), more('reload', 4, 4)), '0102030401020304'),
                'ignore': (self.game(4, load('load', 'a', 0, 2), more('ignore', 0, 4), more('continue', 2, 2)), '01020708'),
                'fill and copy': (self.game(8, load('load', 'a', 0, 2), {'op': 'fill', 'offset': 2, 'bytes': 2, 'value': 0xee},
                                            {'op': 'copy', 'offset': 4, 'bytes': 4, 'source': 'cpu', 'source_offset': 0}), '0102eeee0102eeee')}
        from retrorecomp import cps1_board
        for name, (game, expected) in rows.items():
            with self.subTest(name=name):
                self.assertEqual(arcade_regions.assemble(game, data, 'Made up')['cpu'].hex(), expected)
                self.assertEqual(bytes(cps1_board.assemble(game, data)['cpu']).hex(), expected)

    def test_what_does_not_fit_or_is_unknown_is_refused(self):
        data = {'a': bytes(8)}
        for loads in ([{'op': 'load', 'name': 'a', 'offset': 1, 'bytes': 8}], [{'op': 'load', 'name': 'a', 'offset': 0, 'bytes': 9}], [{'op': 'other', 'offset': 0, 'bytes': 1}]):
            with self.subTest(loads=loads), self.assertRaises(ValueError):
                arcade_regions.assemble(self.game(8, *loads), data, 'Made up')


class LoopTests(unittest.TestCase):
    def test_every_declared_processor_must_be_counted(self):
        machine = selftest.machine(cpus=lambda game: (CpuRow('main', '68000'), CpuRow('sound', 'Z80')))
        rows = [{'role': 'main', 'name': '68000', 'native': 3, 'interpreted': 0}, {'role': 'sound', 'name': 'Z80', 'native': 2, 'interpreted': 1}]
        self.assertEqual(arcade_conversion.processors(machine, {}, {'processors': rows}), rows)
        for wrong in (rows[:1], rows[::-1], [rows[0], {**rows[1], 'name': 'Z180'}]):
            with self.subTest(wrong=wrong), self.assertRaises(ConversionError):
                arcade_conversion.processors(machine, {}, {'processors': wrong})

    def test_a_native_processor_must_have_run_native_steps_after_the_last_pass(self):
        class Machine:
            label = 'Test'
            cpus = staticmethod(lambda game: (CpuRow('main', '68000', True), CpuRow('sub', '68000', True), CpuRow('sound', 'Z80', False)))

        def check(native, reference):
            run = lambda sub, main: {'play': {'processors': [{'role': 'main', 'name': '68000', **main}, {'role': 'sub', 'name': '68000', **sub},
                                                             {'role': 'sound', 'name': 'Z80', 'native': 0, 'interpreted': 5}]}}
            arcade_conversion.require_native_steps(Machine, {}, ['play'], run(native, {'native': 9, 'interpreted': 0}), run(reference, {'native': 0, 'interpreted': 9}), 'Test')
        with self.assertRaisesRegex(ConversionError, r'play: the 68000 \(sub\) ran no native step'):
            check({'native': 0, 'interpreted': 7}, {'native': 0, 'interpreted': 7})            # a last pass that had learned nothing for it
        check({'native': 7, 'interpreted': 0}, {'native': 0, 'interpreted': 7})                 # native in the end, whatever the first pass gave
        check({'native': 0, 'interpreted': 0}, {'native': 0, 'interpreted': 0})                 # held in reset on this route, in the reference too

    def test_a_route_the_game_does_not_answer_is_said(self):
        with tempfile.TemporaryDirectory() as folder:
            traces = {}
            # play: all equal; long-1: RAM holds the buttons and the picture is the same for the two common frames; long-2: the picture moves away
            for name, frames in (('attract', '1,a,b,p\n2,c,d,q\n'), ('play', '1,a,b,p\n2,c,d,q\n'), ('long-1', '1,a,b,p\n2,c,e,q\n3,f,g,z\n'), ('long-2', '1,a,b,p\n2,c,e,r\n')):
                traces[name] = Path(folder) / f'{name}.csv'
                traces[name].write_text('frame,cpu,ram,image\n' + frames, encoding='ascii')
            words = arcade_conversion.unanswered(traces)
            self.assertEqual([line.partition(':')[0] for line in words], ['play', 'long-1'])
            self.assertIn('did not answer', words[0])
            self.assertIn("the picture never left attract's in the 2 frames", words[1])
            del traces['attract']                                                             # a level without it: nothing to compare with
            self.assertEqual(arcade_conversion.unanswered(traces), [])
        self.assertIn('was not compared', arcade_conversion.routes_scope(['play']))
        self.assertEqual([arcade_conversion.players_driven([script]) for script in ('0 000\n', '# note\n0 000 001\n', '0 000 000 001 g0=8,8 a1=4\n')], ['player 1', 'players 1 and 2', 'players 1 to 3'])
        self.assertEqual(arcade_conversion.routes_scope(['attract', 'play']), 'attract, play; each play is compared with attract (route_warnings)')

    def test_the_pad_routes_have_a_play_route_and_the_level_adds_to_them(self):
        names = lambda level: [name for name, _, _ in arcade_conversion.pad_routes(selftest.machine(), selftest.GAME, 'a' * 64, level, 1800)]
        self.assertEqual(names('quick'), ['play'])
        self.assertEqual(names('standard')[:2], ['attract', 'play'])
        self.assertGreater(len(names('extended')), 2)


class FirstStartInAMatchTests(unittest.TestCase):
    """30 December 2026, two PCs: a match of Line of Fire closed at its first frame when a PC had never started the game. The adapter is compiled by a
    conversion only; what its source must keep saying is read here."""
    TEXT = (ROOT / 'native/hostkit/adapters/rrhk_arcade.c').read_text(encoding='utf-8')

    def body(self, name):
        start = self.TEXT.index(name)
        return self.TEXT[start:self.TEXT.index('\n}\n', start)]

    def test_the_adjustment_is_never_played_inside_a_match_and_never_ends_the_game(self):
        self.assertNotIn('return false', self.body('static bool setting_frame(void)'))       # the kit reads it as « the machine stopped »
        self.assertIn('if (match_asked()) match_guns(); else setting_begin();', self.body('int arcade_window(void)'))

    def test_the_host_alone_plays_it_before_the_match(self):
        self.assertIn(f'getenv("{session_pipe.HOST_ENV}")', self.body('static void match_guns(void)'))

    def test_a_memory_whose_guns_are_not_set_is_never_written(self):
        line = next(line for line in self.TEXT.splitlines() if line.startswith('static bool saves_commit(void)'))
        self.assertIn('{ return !half_set && arcade_saves_commit(); }', line)


class NativeTests(unittest.TestCase):
    def test_the_core(self):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            code = selftest.main()
        self.assertEqual(code, 0, output.getvalue())

    def test_start_on_a_cabinet_without_one_starts_a_game_and_never_plays_it(self):
        """Start stands for Button 1 from a coin to the first move, and does nothing to a player already in the game (Discord, 2 January 2027)."""
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        with tempfile.TemporaryDirectory() as folder:
            said = arcade_start_selftest.run_checks(Path(folder))
        self.assertEqual(set(said.values()), {'PASS'}, said)
        if missing := arcade_start_selftest.no_sdl():
            self.skipTest(f'the rule passes; the whole adapter was not compiled: {missing}')
        self.assertEqual(list(said), ['checks', 'wiring', 'with_start'])


if __name__ == '__main__':
    unittest.main()
