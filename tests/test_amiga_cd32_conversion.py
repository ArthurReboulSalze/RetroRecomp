"""The conversion of the Amiga CD32 and the CDTV: its routes, what it reads from a run, and the damaged states its games must refuse. No ROM, no compiler: the whole
conversion of an authored program is tools/amiga_cd32_selftest.py."""
from pathlib import Path
import tempfile
import unittest

from retrorecomp import amiga_cd32_build, amiga_cd32_conversion as conversion, amiga_cd32_rom, console16_states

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
        self.assertEqual(names, {'quick': ['play'], 'standard': ['play', 'attract', 'mouse'], 'extended': ['play', 'attract', 'mouse', 'long-1'],
                                 'thorough': ['play', 'attract', 'mouse', 'long-1', 'long-2']})
        self.assertEqual(conversion.routes(IDENTITY, frames=3000, level='standard')[1], ('attract', 3000, ''))

    def test_a_script_names_both_pads(self):
        self.assertEqual(conversion.script_text([(5, 16), (9, 0)]), '5 16 0\n9 0 0\n')

    def test_a_cdtvs_script_holds_the_joystick_the_mouse_and_the_remote_controls_keys(self):
        rows = [(5, conversion.RED | conversion.LEFT | conversion.DOWN), (9, conversion.PLAY), (12, conversion.BLUE), (20, 0)]
        self.assertEqual(conversion.script_text(rows, True), '5 22 0 -3 3 1 -1\n9 0 0 0 0 0 67\n12 32 0 0 0 2 -1\n20 0 0 0 0 0 -1\n')
        self.assertEqual(conversion.script_text(rows, True, mouse=False), '5 22 0 0 0 0 -1\n9 0 0 0 0 0 67\n12 32 0 0 0 0 -1\n20 0 0 0 0 0 -1\n')
        self.assertEqual([name for name, _, _ in conversion.routes(IDENTITY, frames=3000, level='standard', remote=True)], ['play', 'attract', 'joystick'])

    def test_the_mouse_alone_holds_no_pad_and_no_key(self):
        rows = [(5, conversion.RED | conversion.LEFT), (9, conversion.PLAY), (20, 0)]
        self.assertEqual(conversion.script_text(rows, pad_too=False), '5 0 0 -3 0 1 -1\n9 0 0 0 0 0 -1\n20 0 0 0 0 0 -1\n')


class DeviceTests(unittest.TestCase):
    def test_the_common_report_names_every_chip_of_each_console(self):
        from retrorecomp import report_schema
        for console, own in ((CD32, ['akiko', 'cd_drive']), (CDTV, ['cd_drive'])):
            entries = conversion.hardware_devices(console, 12)
            kept = report_schema._hardware_devices({'hardware_devices': entries})       # an entry of a kind it does not know is dropped
            self.assertEqual([device['id'] for device in kept], ['blitter', 'agnus_copper', 'denise', 'paula', *own])
            self.assertEqual({device['fallback_present'] for device in kept}, {None})
            self.assertEqual(kept[0]['details']['shapes_with_a_routine'], 12)


class ActsAsTests(unittest.TestCase):
    """What player 1's pad is at first, so that no game is without control (Defender of the Crown II, Arthur, 30 December 2026)."""

    def said(self, console, **new):
        """The choice for a disc whose routes show so many pictures that nothing touched never shows."""
        with tempfile.TemporaryDirectory() as folder:
            traces = {}
            for name, count in {'attract': 0, **new}.items():
                traces[name] = Path(folder) / f'{name}.csv'
                traces[name].write_text('frame,cpu,ram,image,sound,audible\n' + ''.join(f'{n},0,0,{name if n < count else "still"}{n if n < count else ""},0,0\n' for n in range(3000))
                                        + (''.join(f'{n},0,0,later{n},0,0\n' for n in range(3000, 4500)) if name != 'attract' else ''), encoding='ascii')
            choice = conversion.acts_as(console, traces)
            self.assertEqual(choice['answers'], new)            # what comes after the end of « nothing touched » is no answer
            return choice['acts_as'], choice['sure']

    def test_a_cdtvs_pad_is_both_as_its_remote_control_is_either(self):
        self.assertEqual(self.said(CDTV, play=2331, joystick=2286), ('both', True))         # Battlestorm: the joystick's
        self.assertEqual(self.said(CDTV, play=377, joystick=384), ('both', True))           # Defender of the Crown II: a button passes its titles, the pointer chooses
        self.assertEqual(self.said(CDTV, play=1042, joystick=0), ('mouse', True))           # Psycho Killer hears the mouse only
        self.assertEqual(self.said(CDTV, play=3, joystick=900), ('joystick', True))         # Tie Break: black while the mouse clicks
        self.assertEqual(self.said(CDTV, play=0, joystick=0), ('both', False))

    def test_a_cd32s_pad_stays_the_pad_unless_the_disc_is_the_mouses(self):
        self.assertEqual(self.said(CD32, play=115, mouse=30), ('joystick', True))           # Dangerous Streets: the mouse's port is its second player
        self.assertEqual(self.said(CD32, play=115, mouse=2000), ('joystick', True))
        self.assertEqual(self.said(CD32, play=2, mouse=400), ('mouse', True))
        self.assertEqual(self.said(CD32, play=0, mouse=0), ('joystick', False))             # a long introduction: the game says where the choice is

    def test_a_quick_conversion_takes_the_usual(self):
        self.assertEqual([conversion.acts_as(console, {'play': Path('unread')})['acts_as'] for console in (CD32, CDTV)], ['joystick', 'both'])

    def test_the_game_is_told(self):
        with tempfile.TemporaryDirectory() as folder:
            for controls, mode in (({'acts_as': 'both', 'sure': True}, 2), ({'acts_as': 'joystick', 'sure': False}, 4)):
                amiga_cd32_build.pad_config(Path(folder), controls)
                self.assertIn(f'#define RR_CD_PAD_MODE {mode}\n', (Path(folder) / 'cd32_pad_config.h').read_text())
        header = (Path(__file__).resolve().parents[1] / 'native/amiga_cd32/cd32_host.h').read_text(encoding='utf-8')
        self.assertIn('enum { RR_CD_PAD_JOYSTICK, RR_CD_PAD_MOUSE, RR_CD_PAD_BOTH, RR_CD_PAD_UNSURE = 4 };', header)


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
        copies = console16_states.damaged_states(state)
        self.assertEqual(len(copies), 15)
        self.assertNotIn(state, copies.values())
        self.assertEqual(len(set(copies.values())), len(copies))


if __name__ == '__main__':
    unittest.main()
