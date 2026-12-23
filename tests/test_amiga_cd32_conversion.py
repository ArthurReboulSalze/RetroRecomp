"""The conversion of the Amiga CD32 and the CDTV: its routes, what it reads from a run, and the damaged states its games must refuse. No ROM, no compiler: the whole
conversion of an authored program is tools/amiga_cd32_selftest.py."""
from pathlib import Path
import tempfile
import unittest

from retrorecomp import amiga_cd32_build, amiga_cd32_conversion as conversion, amiga_cd32_rom, quick_state_damage

IDENTITY = '9f' * 32
CD32, CDTV = (amiga_cd32_build.CONSOLES[system] for system in ('cd32', 'cdtv'))


class RouteTests(unittest.TestCase):
    def test_the_play_route_is_the_discs_own_and_leaves_the_pad_alone_at_its_end(self):
        rows = conversion.play_rows(4500, 7)
        self.assertEqual(rows, conversion.play_rows(4500, 7))
        self.assertNotEqual(rows, conversion.play_rows(4500, 8))
        frames = [frame for frame, _ in rows]
        self.assertEqual(frames, sorted(frames))
        self.assertGreaterEqual(frames[0], conversion.WALK_START)
        self.assertLess(frames[-1], 4500)
        self.assertEqual(rows[-1][1], 0)
        pressed = 0
        for _, pad in rows:
            self.assertFalse(pad & conversion.UP and pad & conversion.DOWN or pad & conversion.LEFT and pad & conversion.RIGHT)
            self.assertLess(pad, 2048)
            pressed |= pad
        self.assertFalse((conversion.RED | conversion.PLAY | conversion.LEFT | conversion.RIGHT | conversion.UP | conversion.DOWN) & ~pressed)

    def test_the_levels(self):
        names = {level: [name for name, _, _ in conversion.routes(IDENTITY, frames=3000, level=level)] for level in conversion.LONG_ROUTES}
        self.assertEqual(names, {'quick': ['play'], 'standard': ['play', 'attract'], 'extended': ['play', 'attract', 'long-1'],
                                 'thorough': ['play', 'attract', 'long-1', 'long-2']})
        self.assertEqual(conversion.routes(IDENTITY, frames=3000, level='standard')[1], ('attract', 3000, ''))

    def test_a_script_names_both_pads(self):
        self.assertEqual(conversion.script_text([(5, 16), (9, 0)]), '5 16 0\n9 0 0\n')

    def test_a_cdtvs_script_holds_the_joystick_the_mouse_and_the_remote_controls_keys(self):
        rows = [(5, conversion.RED | conversion.LEFT | conversion.DOWN), (9, conversion.PLAY), (12, conversion.BLUE), (20, 0)]
        self.assertEqual(conversion.script_text(rows, 'cdtv'), '5 22 0 -3 3 1 -1\n9 0 0 0 0 0 67\n12 32 0 0 0 2 -1\n20 0 0 0 0 0 -1\n')
        self.assertEqual(conversion.script_text(rows, 'cdtv', mouse=False), '5 22 0 0 0 0 -1\n9 0 0 0 0 0 67\n12 32 0 0 0 0 -1\n20 0 0 0 0 0 -1\n')
        self.assertEqual([name for name, _, _ in conversion.routes(IDENTITY, frames=3000, level='standard', system='cdtv')], ['play', 'attract', 'joystick'])


class RunTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)

    def test_an_instruction_seen_with_two_followers_is_one(self):
        # nop, then what follows it: data that changed.
        first, second = self.folder / 'a', self.folder / 'b'
        first.write_text('001000 4e71' + 'aa' * 14 + '\n', encoding='ascii')
        second.write_text('001000 4e71' + '55' * 14 + '\n001002 4e75' + '00' * 14 + '\n', encoding='ascii')
        self.assertEqual(conversion.read_observations(CD32, [first, second]), [(0x1000, '4e71' + '55' * 14), (0x1002, '4e75' + '00' * 14)])

    def test_an_address_outside_the_machine_is_refused(self):
        path = self.folder / 'a'
        path.write_text('a00000 4e71' + '00' * 14 + '\n', encoding='ascii')
        with self.assertRaises(Exception):
            conversion.read_observations(CD32, [path])

    def test_a_cdtvs_instruction_is_cut_at_the_68000s_length(self):
        path = self.folder / 'a'
        path.write_text('fc0100 7001' + 'aa' * 14 + '\nfc0100 7001' + '55' * 14 + '\n', encoding='ascii')
        self.assertEqual(conversion.read_observations(CDTV, [path]), [(0xFC0100, '7001' + '55' * 14)])
        path.write_text('f80000 4e71' + '00' * 14 + '\n', encoding='ascii')       # no ROM there
        with self.assertRaises(Exception):
            conversion.read_observations(CDTV, [path])

    def test_the_memory_of_a_run(self):
        path = self.folder / 'memory'
        path.write_bytes((0).to_bytes(4, 'big') + (6).to_bytes(4, 'big') + b'abcdef')
        self.assertEqual(conversion.read_memory(path), [(0, b'abcdef')])

    def test_the_rows_of_a_trace(self):
        path = self.folder / 'trace'
        path.write_text('frame,cpu,ram,image,sound,audible\n1,a,b,c,d,0\n2,a,b,e,f,1\n', encoding='ascii')
        self.assertEqual([(row.frame, row.picture, row.audible) for row in conversion.trace_rows(path)], [(1, 'c', False), (2, 'e', True)])
        self.assertEqual(conversion.route_liveness(path)['last_audible_frame'], 2)


class StateTests(unittest.TestCase):
    def test_a_state_belongs_to_one_disc_one_console_and_one_standard(self):
        def config(console=CD32, identity=IDENTITY, kickstart=b'k', extended=b'e', ntsc=False):
            return amiga_cd32_build.state_config(console, identity, 'A Game', amiga_cd32_rom.Roms(kickstart, extended), ntsc)
        self.assertEqual(config(), config())
        self.assertEqual(len({config(), config(CDTV), config(identity='8e' * 32), config(kickstart=b'x'), config(extended=b'x'), config(ntsc=True)}), 6)
        self.assertIn(f'#define RR16_STATE_SYSTEM {CD32.state_system}\n', config())
        self.assertNotEqual(CD32.state_system, CDTV.state_system)

    def test_every_damaged_copy_differs(self):
        state = bytes(range(256)) * 8
        copies = quick_state_damage.damaged_states(state)
        self.assertEqual(len(copies), 13)
        self.assertNotIn(state, copies.values())
        self.assertEqual(len(set(copies.values())), len(copies))


if __name__ == '__main__':
    unittest.main()
