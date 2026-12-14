"""The Sega 32X joined to the Mega Drive's staged runtime: the edits stop when an anchor moved, and what the SH-2 were seen to run becomes a selection of
words. The joined machine itself is checked by tools/s32x_join_selftest.py (it needs the pinned engine). No ROM, no compiler."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from retrorecomp import route_verdict, s32x, s32x_build, s32x_conversion, s32x_patch, s32x_sh2
from retrorecomp.core import ConversionError
from retrorecomp.megadrive_video import table_bases

ROOT = Path(__file__).resolve().parents[1]
BUS = '/* ---- 68K bus */\n' + ''.join(f'{kind} {name}(GenesisBus *b, uint32_t a)\n{{\n    a &= 0xFFFFFFu;\n    body();\n}}\n' for name, _, kind in s32x_patch.BUS) + '        gbus_write8(b, a68, val);\n'


def tool():
    spec = importlib.util.spec_from_file_location('s32x_join_selftest', ROOT / 'tools' / 's32x_join_selftest.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PatchTests(unittest.TestCase):
    def test_the_adapter_answers_before_the_rest_of_each_bus_function(self):
        text = s32x_patch.bus(BUS)
        self.assertEqual(text.count('rr_s32x_access(true'), 2)
        self.assertEqual(text.count('rr_s32x_access(false'), 2)
        self.assertEqual(text.count('rr_s32x_peek('), 2)
        for part in text.split('a &= 0xFFFFFFu;\n')[1:]:
            self.assertTrue(part.startswith('    { unsigned s32x = '), part[:60])

    def test_a_function_that_moved_stops_the_conversion(self):
        with self.assertRaises((ConversionError, ValueError)):
            s32x_patch.bus(BUS.replace('    a &= 0xFFFFFFu;\n', '', 1))
        for edit in (s32x_patch.glue, s32x_patch.interpreter, s32x_patch.cartridge, s32x_patch.step_index, s32x_patch.machine, s32x_patch.video, s32x_patch.backend):
            with self.assertRaises(ConversionError, msg=edit.__name__):
                edit('int nothing_here;\n')

    def test_the_picture_chips_tables_are_the_ones_expected(self):
        """The text is the Mega Drive's own: what its modules make of the pinned lines is what the 32X waits for, and the pinned lines alone stop the conversion."""
        pinned = ('(uint16_t)((REG_WINDOW_NT(v) & 0x3E) << 10);(uint16_t)((REG_WINDOW_NT(v) & 0x3F) << 10);(uint16_t)((REG_SPRITE_NT(v) & 0x7F) << 9)')
        s32x_patch.check_tables(table_bases(pinned))
        with self.assertRaises(ConversionError):
            s32x_patch.check_tables(pinned)

    def test_a_game_never_starts_the_recorder_whose_rows_are_taken_out(self):
        """Else F1 and F2 offer a record of fallback hints, and switch one, that holds nothing."""
        native = ROOT / 'native'
        program = s32x_patch.probe((native / 'console16_main.c').read_text(encoding='utf-8'))
        self.assertNotIn('rr_feedback_', program)
        sound = s32x_patch.sound_processor((native / 'md_z80_runtime.c').read_text(encoding='utf-8'))
        self.assertNotIn('rr_feedback_note(', sound)
        self.assertNotIn('rr_feedback_enabled()', s32x_patch.backend((native / 'md_backend.c').read_text(encoding='utf-8')))

    def test_the_mega_drive_files_of_the_repository_hold_no_call_of_the_adapter(self):
        """Their stamps may not move: only the copies staged for a 32X game are edited."""
        for path in [*(ROOT / 'native').glob('md_*'), *(ROOT / 'retrorecomp').glob('megadrive*.py'), ROOT / 'retrorecomp/console16.py']:
            self.assertNotIn('s32x', path.read_text(encoding='utf-8').lower(), path.name)


class SelectionTests(unittest.TestCase):
    def test_the_word_seen_most_is_kept_and_a_pure_delay_slot_is_not_entered(self):
        rows = [(0x26000400, 0x0009, 5, False, 0), (0x26000400, 0x7001, 9, False, 0), (0x26000402, 0xAFFC, 14, False, 0), (0x26000404, 0x0009, 14, True, 0)]
        for view in (0, 0x20000000):                                    # contents no longer told apart, then code seen around the cache
            wanted = ({0x26000400 - view: 0x7001, 0x26000402 - view: 0xAFFC, 0x26000404 - view: 0x0009}, {0x26000400 - view, 0x26000402 - view})
            seen = [(row[0] - view, *row[1:]) for row in rows]
            self.assertEqual(s32x_sh2.images(seen)[0] if view else s32x_sh2.selection(seen), wanted)

    def test_both_processors_rows_are_added(self):
        words, plain = s32x_sh2.selection([(0x22000800, 0x0009, 3, False, 0), (0x22000800, 0x7001, 4, False, 0), (0x22000800, 0x0009, 3, False, 0)])
        self.assertEqual((words, plain), ({0x22000800: 0x0009}, {0x22000800}))

    def test_an_address_no_run_can_start_at_and_a_word_that_is_no_instruction_are_left_to_the_interpreter(self):
        found = s32x_sh2.images([(0x80000000, 0x0009, 1, False, 0), (0x06000001, 0x0009, 1, False, 0), (0x06000500, 0xFFFF, 1, False, 0)])
        self.assertEqual(found, [({0x06000500: 0xFFFF}, set())])

    def test_a_line_of_sdram_that_holds_code_and_changing_data_is_one_code(self):
        rows = [(0x06000400, 0x7001, 9, False, 1), (0x06000400, 0x7001, 9, False, 2), (0x06000402, 0x7002, 9, False, 2), (0x06000402, 0x7003, 4, False, 3)]
        self.assertEqual([words for words, _ in s32x_sh2.images(rows)], [{0x06000400: 0x7001, 0x06000402: 0x7002}, {0x06000402: 0x7003}])

    def test_the_contents_of_a_data_array_line_stay_whole(self):
        """Two routines at one address: never a set with words of both. A line whose code that ran is the same twice is one content."""
        first = [(0xC0000000, 0x7001, 9, False, 11), (0xC0000002, 0x7002, 1, False, 11)]
        second = [(0xC0000000, 0x7003, 5, False, 22), (0xC0000002, 0x7004, 6, False, 22)]
        again = [(0xC0000000, 0x7001, 1, False, 33), (0xC0000002, 0x7002, 1, False, 33)]
        found = s32x_sh2.images(first + second + again)
        self.assertEqual([words for words, _ in found], [{0xC0000000: 0x7001, 0xC0000002: 0x7002}, {0xC0000000: 0x7003, 0xC0000002: 0x7004}])
        self.assertEqual(s32x_sh2.selection(first), ({}, set()))

    def test_a_delay_slot_in_the_next_line_finds_its_branch(self):
        """RTS is the last word of a line that had two contents; its slot is the first of the next, which had two as well."""
        rows = [(0xC000000C, 0x7001, 9, False, 1), (0xC000000E, 0x000B, 9, False, 1), (0xC0000010, 0x7002, 9, True, 2), (0xC0000010, 0x7003, 4, True, 3)]
        found = s32x_sh2.images(rows)
        for word in (0x7002, 0x7003):
            self.assertTrue(any(words.get(0xC0000010) == word and words.get(0xC000000E) == 0x000B and 0xC000000E in entered for words, entered in found), hex(word))

    def test_the_code_seen_leads_to_the_rest_of_it(self):
        """Seen: a branch not taken and a call whose address is loaded just before. Found: the other side, and what is called in the copy the boot makes in SDRAM."""
        data = bytearray(b'\xff' * 0x4000)
        for at, words in ((0x1000, (0x8902, 0xD103, 0x410B, 0x0009, 0x7001, 0x000B, 0x0009, 0x0009, 0x0600, 0x0410)), (0x2010, (0x7002, 0x000B, 0x7003))):
            data[at:at + 2 * len(words)] = b''.join(word.to_bytes(2, 'big') for word in words)
        header = (b'TEST            ', 0, 0x2000, 0x400, 0x100, 0x02001000, 0x02001000, 0x02000800, 0x02000800)
        data[0x3C0:0x3F0] = header[0] + b''.join(value.to_bytes(4, 'big') for value in header[1:])
        seen = [(0x02001000, 0x8902, 5, False, 1), (0x02001002, 0xD103, 5, False, 1), (0x02001004, 0x410B, 5, False, 1)]
        found = s32x_sh2.followed(seen, bytes(data))
        self.assertEqual([row[:4] for row in found], [(0x02001006, 0x0009, 0, True), (0x02001008, 0x7001, 0, False), (0x0200100A, 0x000B, 0, False), (0x0200100C, 0x0009, 0, True),
                                                     (0x06000410, 0x7002, 0, False), (0x06000412, 0x000B, 0, False), (0x06000414, 0x7003, 0, True)])
        self.assertEqual(s32x_sh2.images(seen + found)[0][0][0x06000410], 0x7002)
        self.assertEqual(s32x_sh2.followed([(0x02001000, 0x0009, 5, False, 1)], bytes(data)), [], 'a word that is not the cartridge\'s leads nowhere')

    def test_nothing_observed_is_an_error_and_not_an_empty_game(self):
        with tempfile.TemporaryDirectory() as folder, self.assertRaises(ConversionError):
            s32x_sh2.generate(Path(folder), [])


class CartridgeTests(unittest.TestCase):
    def test_the_board_sees_a_power_of_two(self):
        self.assertEqual([len(s32x_build._padded(bytes(size))) for size in (0x100, 0x40000, 0x280000, 0x400000)], [0x40000, 0x40000, 0x400000, 0x400000])
        self.assertEqual(s32x_build._padded(b'\1\2')[:4], b'\1\2\xff\xff')

    def test_an_rts_is_looked_for_at_even_places_behind_the_header(self):
        data = bytes(0x1FE) + b'\x4E\x75' + bytes(1) + b'\x4E\x75' + bytes(1) + b'\x4E\x75'
        self.assertEqual(s32x_build._rts(data), 0x204)
        self.assertIsNone(s32x_build._rts(data[:0x204]))

    def test_the_authored_cartridge_is_one_a_converter_accepts(self):
        data = tool().cartridge()
        self.assertTrue(s32x.is_32x(data))
        self.assertEqual(s32x.module_header(data).entries(), tool().PROGRAMS)


class PlanTests(unittest.TestCase):
    def test_the_routes_of_each_level_are_all_different_and_the_random_one_is_this_dumps(self):
        rom = SimpleNamespace(sha256='ab' * 32, data=tool().cartridge())
        with tempfile.TemporaryDirectory() as folder:
            def plan(level, of=rom):
                return [(name, frames, script and script.read_text(encoding='ascii')) for name, frames, script in s32x_conversion.plan_of(of, level, 3600, Path(folder))]
            quick, standard, extended = plan('quick'), plan('standard'), plan('extended')
            self.assertEqual([row[:2] for row in standard], [('demo', 3600), ('play', 3600), ('random', 3600)])
            self.assertEqual((quick, standard[0][2]), (standard[:2], None))
            self.assertEqual([row[:2] for row in extended], [('demo', 12000), ('play', 3600), ('random', 3600), ('long-1', 18000)])
            self.assertEqual((standard, len({row[2] for row in extended})), (plan('standard'), 4))
            self.assertNotEqual(standard[2], plan('standard', SimpleNamespace(sha256='cd' * 32, data=rom.data))[2])

    def test_the_way_through_the_menus_is_a_script_the_game_reads(self):
        for frames in (600, 1200, 3600):
            rows = [tuple(map(int, line.split())) for line in s32x_conversion.menu_route(frames).splitlines()]
            self.assertEqual(rows, sorted(set(rows)))                       # one line a frame, in order, inside the route
            self.assertEqual(len({row[0] for row in rows}), len(rows))
            self.assertTrue(rows[0] == (300, 128, 0) and rows[-1][0] < frames and all(0 <= row[1] < 0x800 for row in rows))


class LivenessTests(unittest.TestCase):
    BLACK = 'e6ad01959b235a77'                  # 320 x 224 all black, as a game of 3 December 2026 wrote it (the picture itself was looked at: no lit point)

    def record(self, pictures):
        with tempfile.TemporaryDirectory() as folder:
            trace = Path(folder) / 'demo.csv'
            trace.write_text('frame,frame_hash,native,interpreted,audio_hash\n' + ''.join(f'{number},{picture},1,0,aa\n' for number, picture in enumerate(pictures, 1)), encoding='ascii')
            return s32x_conversion.liveness(trace)

    def test_black_pictures_are_counted_from_the_trace(self):
        self.assertIn(self.BLACK, s32x_conversion.black_pictures())
        self.assertEqual(len(s32x_conversion.black_pictures()), 8)
        self.assertEqual(self.record([self.BLACK] * 5 + ['1' * 16, '2' * 16, '2' * 16]), {
            'frames': 8, 'distinct_pictures': 3, 'picture_changes': 2, 'last_picture_change_frame': 7, 'distinct_sound_blocks': 1, 'nonblack_frames': 3})

    def test_a_stopped_route_is_said_once(self):
        def rows(*last):
            return [{'scenario': name, 'liveness': {'frames': 3600, 'last_picture_change_frame': at, 'nonblack_frames': 3000}} for name, at in zip(('demo', 'play'), last)]
        early, late = 'the picture stopped changing at frame 100 of 3600', 'the picture stopped changing at frame 2000 of 3600: a still screen, or a game that hangs'
        for last, report, log, verdict in (((3500, 2400), [], [], None), ((100, 3500), [f'demo: {early}'], [f'demo: {early}'], None),
                                           ((3500, 2000), [f'play: {late}'], [f'play: {late}'], None), ((100, 2000), [f'demo: {early}', f'play: {late}'], [f'demo: {early}', f'play: {late}'], None),
                                           ((100, 100), [f'demo: {early}', f'play: {early}'], [], 'still')):
            self.assertEqual(s32x_conversion.stopped_routes(rows(*last)), (report, log), last)
            self.assertEqual((route_verdict.verdict({'final_checks': rows(*last)}) or {}).get('kind'), verdict, last)    # the whole game's sentence, when the log has none of ours

    def test_a_black_game_is_named(self):
        self.assertEqual(route_verdict.verdict({'final_checks': [{'liveness': self.record([self.BLACK] * 599 + ['1' * 16])}]})['kind'], 'black')


if __name__ == '__main__':
    unittest.main()
