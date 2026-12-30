"""Nintendo 64 native blocks and the core's adaptation, without a ROM: authored MIPS words, the generator's choices and output."""
import json
import re
import shutil
import tempfile
import unittest
from pathlib import Path

from retrorecomp import n64_conversion, n64_core, n64_native
from retrorecomp.core import ConversionError

# Authored VR4300 words (no game byte): ADDIU, SW, LW, JR RA, BEQ, JAL, NOP, ERET, SYSCALL.
ADDIU = 0x24420001      # addiu v0, v0, 1
SW = 0xAFA20010         # sw v0, 16(sp)
LW = 0x8FA20010         # lw v0, 16(sp)
JR_RA = 0x03E00008      # jr ra
BEQ = 0x10400003        # beq v0, zero, +3
JAL = 0x0C000100        # jal 0x400
NOP = 0x00000000
ERET = 0x42000018
SYSCALL = 0x0000000C
BLTZAL = 0x04500002     # bltzal v0, +2


class ContinuationTests(unittest.TestCase):
    """A quick state loaded by a fresh process: only the sound may differ, as the core's state leaves out the audio resampler."""
    HEADER = ('frame', 'cpu', 'rdram', 'video', 'pcm', 'samples')

    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.timeline = self.write('timeline.tsv', [(frame, 'c', 'r', 'v', 'p', '800') for frame in range(100, 110)])

    def write(self, name, rows):
        path = self.root / name
        path.write_text('\n'.join('\t'.join(str(cell) for cell in row) for row in [self.HEADER, *rows]) + '\n', encoding='ascii')
        return path

    def resumed(self, **changed):
        return self.write('resumed.tsv', [(frame, changed.get('cpu', 'c'), changed.get('rdram', 'r'), changed.get('video', 'v'),
                                           changed.get('pcm', 'p'), changed.get('samples', '800')) for frame in range(105, 110)])

    def test_an_equal_continuation_passes(self):
        result = n64_conversion.continuation(self.timeline, self.resumed())
        self.assertEqual((result['frames'], result['equal_frames'], result['matches'], result['differing_columns']), (5, 5, True, []))
        n64_conversion.require_continuation(result)

    def test_cpu_rdram_picture_or_sound_differences_refuse_the_conversion(self):
        for column in ('cpu', 'rdram', 'video', 'pcm', 'samples'):
            with self.subTest(column=column):
                result = n64_conversion.continuation(self.timeline, self.resumed(**{column: 'other'}))
                self.assertFalse(result['matches'])
                with self.assertRaisesRegex(ConversionError, column):
                    n64_conversion.require_continuation(result)

    def test_one_differing_frame_is_enough(self):
        rows = [(frame, 'c', 'r', 'other' if frame == 105 else 'v', 'p', '800') for frame in range(105, 110)]
        with self.assertRaises(ConversionError):
            n64_conversion.require_continuation(n64_conversion.continuation(self.timeline, self.write('resumed.tsv', rows)))

    def test_a_resumed_run_that_wrote_nothing_refuses(self):
        # A game stopped before its trace was flushed (it never answered after the load) leaves a file without even a header.
        empty = self.root / 'resumed.tsv'
        empty.write_text('', encoding='ascii')
        with self.assertRaisesRegex(ConversionError, 'F9 continuation'):
            n64_conversion.require_continuation(n64_conversion.continuation(self.timeline, empty))

    def test_frames_outside_the_timeline_or_no_frame_refuse(self):
        beyond = self.write('resumed.tsv', [(frame, 'c', 'r', 'v', 'p', '800') for frame in range(108, 112)])
        with self.assertRaises(ConversionError):
            n64_conversion.require_continuation(n64_conversion.continuation(self.timeline, beyond))
        with self.assertRaises(ConversionError):
            n64_conversion.require_continuation(n64_conversion.continuation(self.timeline, self.write('resumed.tsv', [])))


class BlackPictureTests(unittest.TestCase):
    def test_a_graphics_card_that_the_renderer_refused_is_named_not_the_game(self):
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'stderr.log'
            glue = (Path(n64_conversion.ASSETS) / 'native/n64_machine/glue/parallel_glue.cpp').read_text(encoding='utf-8')
            refusals = re.findall(r'"(n64 glue: the Vulkan device [^"]+)\\n"', glue)
            self.assertEqual(len(refusals), 2)
            for line in refusals:
                log.write_text('[INFO]: Using Vulkan GPU: llvmpipe\n' + line + '\n', encoding='utf-8')
                text = n64_conversion.no_picture('llvmpipe', log, 1200)
                self.assertIn('llvmpipe cannot draw Nintendo 64 games: the Vulkan device', text)
                self.assertNotIn('not supported yet', text)
            log.write_text('[INFO]: Using Vulkan GPU: a card\n', encoding='utf-8')
            self.assertIn('the graphics card is not the cause', n64_conversion.no_picture('a card', log, 1200))
            self.assertIn('no Vulkan 1.1 device', n64_conversion.no_picture(None, log, 1200))


class ClassificationTests(unittest.TestCase):
    def test_flow_and_delay_slots(self):
        for op in (JR_RA, BEQ, JAL, BLTZAL):
            self.assertTrue(n64_native.is_flow(op) and n64_native.has_delay(op), hex(op))
        for op in (ERET, SYSCALL):
            self.assertTrue(n64_native.is_flow(op), hex(op))
            self.assertFalse(n64_native.has_delay(op), hex(op))
        for op in (ADDIU, SW, LW, NOP):
            self.assertFalse(n64_native.is_flow(op), hex(op))
        self.assertTrue(n64_native.is_store(SW))
        self.assertFalse(n64_native.is_store(LW))

    def test_executed_stops_at_the_first_flow_instruction(self):
        self.assertEqual(n64_native.executed((ADDIU, SW, JR_RA, NOP)), 3)
        self.assertEqual(n64_native.executed((ADDIU, LW)), 2)


class DamagedStateTests(unittest.TestCase):
    """G6: every damaged copy differs from the state, every header field is flipped once, and the cut and longer copies are there."""

    def test_the_list(self):
        state = bytes(range(256)) * 200
        damaged = n64_conversion.damaged_states(state)
        self.assertTrue(all(data != state for data in damaged.values()))
        for field in n64_conversion.STATE_OFFSETS:
            self.assertIn(field, damaged)
        self.assertEqual(len(damaged['one-byte-short']), len(state) - 1)
        self.assertEqual(len(damaged['one-byte-longer']), len(state) + 1)
        self.assertEqual(damaged['empty'], b'')
        self.assertEqual(n64_conversion.STATE_OFFSETS['checksum'] + 8, n64_conversion.STATE_HEADER)


class MappedCodeTests(unittest.TestCase):
    """TLB-mapped code becomes blocks too: a run stays in its 4 KiB page; the uncached KSEG1 code stays on the interpreter."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='n64-mapped-'))

    def tearDown(self):
        shutil.rmtree(self.folder, ignore_errors=True)

    def observe(self, *lines):
        path = self.folder / 'observations.txt'
        path.write_text(''.join(line + '\n' for line in lines), encoding='ascii')
        return n64_native.read_observations([path])

    def test_mapped_runs_are_kept_and_kseg1_is_not(self):
        words = f'{ADDIU:08x} {JR_RA:08x} {NOP:08x}'
        variants = self.observe(f'7f000100 5 3 {words}', f'a4000040 9 3 {words}', f'80001000 2 3 {words}')
        self.assertEqual(sorted(pc for pc, _ in variants), [0x7F000100, 0x80001000])
        self.assertTrue(n64_native.mapped(0x7F000100) and n64_native.mapped(0xC0000000))
        self.assertFalse(n64_native.mapped(0x80001000) or n64_native.mapped(0xA4000040))

    def test_a_mapped_run_across_a_page_is_refused(self):
        with self.assertRaisesRegex(ConversionError, 'page'):
            self.observe(f'7f000ffc 1 2 {ADDIU:08x} {NOP:08x}')


class LivenessTests(unittest.TestCase):
    def test_a_still_picture_under_the_dither_noise_is_seen(self):
        from retrorecomp.delivery_evidence import FrameRow, liveness_summary
        noisy = liveness_summary(FrameRow(n, f'{n:x}', sound='s', ram='r', pc='p') for n in range(1, 2401))
        black = liveness_summary(FrameRow(n, '0', sound='s', ram='r', pc='p') for n in range(1, 2401))
        result = {'nonblack_frames': 2285, 'audible_frames': 0, 'last_picture_change_frame': 113}
        self.assertEqual(noisy['last_picture_change_frame'], 2400)                        # what the trace alone would say
        self.assertEqual(n64_conversion.route_liveness('main', noisy, result)['last_picture_change_frame'], 113)
        moving = dict(result, last_picture_change_frame=2399)
        self.assertEqual(n64_conversion.route_liveness('main', noisy, moving)['last_picture_change_frame'], 2399)
        self.assertEqual(n64_conversion.route_liveness('main', black, moving)['last_picture_change_frame'], 0)


class SiteTests(unittest.TestCase):
    """Gate G3: every interpreted instruction of a run gets a class; the counts are kept as the player gave them."""

    def test_classes(self):
        variants = {(0x80001000, (ADDIU, SW, JR_RA, NOP)): 5}
        rows = [[0xA4000040, ADDIU, 'outside_kseg0', 0xA4000040, 7], [0xA0001000, LW, 'outside_kseg0', 0xA0001000, 1],
                [0x00400000, SW, 'outside_kseg0', 0x00400000, 2], [0x80001000, ADDIU, 'guard_miss', 0x80001000, 3],
                [0x80001008, JR_RA, 'no_block', 0x80001008, 4], [0x80001000, ADDIU, 'no_block', 0x80001000, 6],
                [0x80002000, NOP, 'no_block', 0x80002000, 9], [0x7F000100, 0, 'tlb_unmapped', 0x7F000100, 5],
                # the rest of a stretch keeps the class of its first instruction: here a leader without a block
                [0x80001004, SW, 'no_block', 0x80001000, 6]]
        sites = n64_native.classify_sites(rows, variants)
        kinds = {(int(s['pc'], 16), s['class']): s['count'] for s in sites}
        self.assertEqual(kinds, {(0xA4000040, 'boot_rsp_memory'): 7, (0xA0001000, 'kseg1'): 1, (0x00400000, 'tlb_mapped'): 2,
                                 (0x80001000, 'guard_miss'): 3, (0x80001008, 'mid_run'): 4, (0x80001000, 'leader_without_block'): 6,
                                 (0x80002000, 'unseen'): 9, (0x7F000100, 'tlb_unmapped'): 5, (0x80001004, 'leader_without_block'): 6})
        self.assertEqual([s['count'] for s in sites], sorted((s['count'] for s in sites), reverse=True))
        self.assertTrue(all(s['class'] in n64_native.SITE_CLASSES for s in sites))
        self.assertEqual(sites[0]['word'], f'0x{NOP:08x}')


class ObservationTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='n64-native-'))
        self.addCleanup(shutil.rmtree, self.folder, True)

    def write(self, name, lines):
        path = self.folder / name
        path.write_text(''.join(line + '\n' for line in lines), encoding='ascii')
        return path

    def test_reading_sums_counts_and_keeps_variants(self):
        a = self.write('a.txt', [f'80001000 5 4 {ADDIU:08x} {SW:08x} {JR_RA:08x} {NOP:08x}',
                                 f'80001000 2 3 {LW:08x} {BEQ:08x} {NOP:08x}'])
        b = self.write('b.txt', [f'80001000 1 4 {ADDIU:08x} {SW:08x} {JR_RA:08x} {NOP:08x}',
                                 # outside KSEG0 RDRAM: the boot code in the RSP's memory is left to the interpreter
                                 f'a4000040 9 2 {JR_RA:08x} {NOP:08x}'])
        variants = n64_native.read_observations([a, b])
        self.assertEqual(variants[(0x80001000, (ADDIU, SW, JR_RA, NOP))], 6)
        self.assertEqual(variants[(0x80001000, (LW, BEQ, NOP))], 2)
        self.assertEqual(len(variants), 2)

    def test_malformed_lines_are_refused(self):
        for line in ('80001000 1 3 00000000', 'zz 1 1 00000000', '80001001 1 1 00000000', '80001000 0 1 00000000'):
            with self.assertRaises(ConversionError, msg=line):
                n64_native.read_observations([self.write('bad.txt', [line])])

    def test_the_observation_format_round_trips(self):
        variants = {(0x80001000, (ADDIU, JR_RA, NOP)): 3, (0x80002000, (LW, SYSCALL)): 1}
        path = self.folder / 'out.txt'
        n64_native.write_observations(path, variants)
        self.assertEqual(dict(n64_native.read_observations([path])), variants)


class GeneratorTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='n64-gen-'))
        self.addCleanup(shutil.rmtree, self.folder, True)

    def test_choice_keeps_the_most_run_and_groups_the_variants(self):
        variants = {(0x80001000, (ADDIU, JR_RA, NOP)): 10, (0x80001000, (LW, JR_RA, NOP)): 30,
                    (0x80003000, (ADDIU, ADDIU, ADDIU, JR_RA, NOP)): 1, (0x80002000, (SW, JR_RA, NOP)): 1}
        chosen = n64_native.choose(variants, coverage=1.0)
        self.assertEqual([(pc, words) for pc, words, _ in chosen],
                         [(0x80001000, (LW, JR_RA, NOP)), (0x80001000, (ADDIU, JR_RA, NOP)), (0x80002000, (SW, JR_RA, NOP)),
                          (0x80003000, (ADDIU, ADDIU, ADDIU, JR_RA, NOP))])
        # 93 % of the weight is in the two variants at 0x80001000 (80 of the 86 instructions run).
        self.assertEqual({pc for pc, _, _ in n64_native.choose(variants, coverage=0.9)}, {0x80001000})

    def test_generated_blocks(self):
        variants = {(0x80001000, (ADDIU, SW, JR_RA, NOP)): 4, (0x80002000, (LW, ADDIU)): 2, (0x80001000, (LW, JR_RA, NOP)): 1}
        result = n64_native.generate(variants, self.folder, coverage=1.0)
        self.assertEqual((result['blocks'], result['addresses'], result['variant_addresses'], result['shards']), (3, 2, 1, 1))
        shard = (self.folder / 'blocks/shard_000.c').read_text(encoding='ascii')
        table = (self.folder / 'blocks/table.c').read_text(encoding='ascii')
        self.assertIn('#include "n64_exec.h"', shard)
        # A store re-checks the block's own words; the jump runs its delay slot and counts as one, as the interpreter does.
        self.assertIn(f' S(0x{SW:x}u, 0x80001008u, 2)', shard)
        self.assertIn(f' execute_op(r4300, 0x{JR_RA:x}u); return 3;', shard)
        # A run with no control flow (the observation's bound) ends after its last word.
        self.assertIn(' return 2;', shard)
        self.assertIn('const uint32_t rr_n64_block_count = 3u;', table)
        rows = [line for line in table.splitlines() if line.startswith(' {0x')]
        self.assertEqual([row.split(',')[0] for row in rows], [' {0x80001000u', ' {0x80001000u', ' {0x80002000u'])
        self.assertIn('rr_n64_b_80001000_0', rows[0])

    def test_no_block_writes_no_file(self):
        result = n64_native.generate({}, self.folder)
        self.assertEqual(result['blocks'], 0)
        self.assertEqual(list((self.folder / 'blocks').glob('*.c')), [])


class RouteTests(unittest.TestCase):
    def test_routes_are_bounded_and_well_formed(self):
        from retrorecomp import n64_conversion as conversion
        routes = [(3600, conversion.main_route(3600)), (3600, conversion.explore_route(3600))]
        routes += [conversion.play_route(code) for code in conversion.PLAY_ROUTES]
        self.assertIsNone(conversion.play_route('NXXE'))
        for frames, events in routes:
            self.assertEqual(events, sorted(events))
            for begin, end, kind, code, value in events:
                self.assertTrue(0 <= begin < end <= frames)
                if kind == 'pad':
                    self.assertTrue(0 <= code < 14 and value == 0)
                else:
                    self.assertEqual(kind, 'stick')
                    self.assertTrue(0 <= code < 16 and -32768 <= value <= 32767)


class PadTableTests(unittest.TestCase):
    """The pad word reaches the game as the N64's own buttons (a player's report of 4 December 2026: only C-Left registered)."""
    LIBRETRO = {'B': 0, 'Y': 1, 'SELECT': 2, 'START': 3, 'UP': 4, 'DOWN': 5, 'LEFT': 6, 'RIGHT': 7, 'A': 8, 'X': 9, 'L': 10, 'R': 11,
                'L2': 12, 'R2': 13}
    # The core's « Independent C-button Controls » table, its Keys field for each libretro button.
    TABLE = {'A_BUTTON': 'B', 'B_BUTTON': 'Y', 'R_CBUTTON': 'R', 'L_CBUTTON': 'L', 'D_CBUTTON': 'A', 'U_CBUTTON': 'X', 'R_TRIG': 'R2',
             'L_TRIG': 'SELECT'}
    # The session's pad bits (n64_session.h) for the same N64 buttons.
    BITS = {'A_BUTTON': 'A', 'B_BUTTON': 'B', 'R_CBUTTON': 'C_RIGHT', 'L_CBUTTON': 'C_LEFT', 'D_CBUTTON': 'C_DOWN', 'U_CBUTTON': 'C_UP',
            'R_TRIG': 'R', 'L_TRIG': 'L'}

    def test_the_session_turns_the_cores_independent_c_buttons_on(self):
        import re
        session = (n64_conversion.ASSETS / 'native/n64_machine/n64_session.cpp').read_text(encoding='utf-8')
        self.assertIn('o["mupen64plus-alt-map"] = "True";', session)
        header = (n64_conversion.ASSETS / 'native/n64_machine/n64_session.h').read_text(encoding='utf-8')
        bits = {name: int(shift) for name, shift in re.findall(r'RR_N64_PAD_(\w+) = 1 << (\d+)', header)}
        for field, libretro in self.TABLE.items():
            self.assertEqual(bits[self.BITS[field]], self.LIBRETRO[libretro], field)

    def test_the_pinned_cores_table_is_the_one_the_session_writes(self):
        import re
        checkout = n64_core.ROOT / '.deps' / 'mupen64plus-libretro-nx'
        source = checkout / 'custom/mupen64plus-core/plugin/emulate_game_controller_via_libretro.c'
        if not source.is_file():
            self.skipTest('the pinned Mupen64Plus-Next checkout is not in this workspace')
        text = source.read_text(encoding='utf-8', errors='replace')
        start = text.index('if (alternate_mapping)', text.index('Keys->Z_TRIG'))      # the reading of the keys, not the descriptors
        branch = text[start:text.index('else', start)]
        read = dict(re.findall(r'Keys->(\w+)\s*=\s*!!\(\(ret & \(1 <<\s*RETRO_DEVICE_ID_JOYPAD_(\w+)\)\)\)', branch))
        self.assertEqual(read, self.TABLE)
        options = (checkout / 'libretro/libretro.c').read_text(encoding='utf-8', errors='replace')
        self.assertIn('CORE_NAME "-alt-map"', options)


class AdaptationTests(unittest.TestCase):
    def test_the_digest_follows_the_replacements(self):
        digest = n64_core.adaptation_digest()
        saved = list(n64_core.REPLACEMENTS)
        try:
            n64_core.REPLACEMENTS.append(('x', 'a', 'b'))
            self.assertNotEqual(n64_core.adaptation_digest(), digest)
        finally:
            n64_core.REPLACEMENTS[:] = saved
        self.assertEqual(n64_core.adaptation_digest(), digest)

    def test_a_field_lasts_the_consoles_count(self):
        """The VI's field in Count ticks: 46,875,000 a second over the refresh rate in every region (PAL, NTSC, MPAL), not the VI's
        clock over it; the figures are the core's own unsigned division, for the VI_V_SYNC the games write (625 PAL, 525 NTSC)."""
        self.assertEqual(n64_core.COUNT_RATE, 93_750_000 // 2)
        self.assertIn('(%du / vi->expected_refresh_rate) / (vi->regs[VI_V_SYNC_REG] + 1);' % n64_core.COUNT_RATE, n64_core.VI_COUNT_KEPT)
        self.assertNotIn('vi->clock', n64_core.VI_COUNT_KEPT.split('*/')[-1])
        self.assertEqual(sum(old == n64_core.VI_COUNT_LINE for _, old, _ in n64_core.REPLACEMENTS), 1)
        for clock, refresh, v_sync, before, after in ((49_656_530, 50, 625, 992_836, 937_122),      # PAL, as measured on 3 December 2026
                                                      (48_681_812, 60, 525, 811_092, 781_110),      # NTSC
                                                      (48_628_316, 60, 525, 810_040, 781_110)):     # MPAL
            self.assertEqual(n64_core.field_count(clock, refresh, v_sync), before)
            self.assertEqual(n64_core.field_count(n64_core.COUNT_RATE, refresh, v_sync), after)
            console = n64_core.COUNT_RATE / refresh
            self.assertLess(abs(after / console - 1), 0.001)
            self.assertGreater(before / console - 1, 0.03)

    def test_nothing_of_angrylion_or_the_gliden64_renderer_is_copied(self):
        for part in n64_core.COPIED:
            self.assertNotIn('angrylion', part.casefold())
            self.assertFalse(part.startswith('GLideN64/') and not (part.startswith('GLideN64/src/osal/') or part == 'GLideN64/LICENSE'), part)
        self.assertIn('custom/GLideN64', n64_core.EXCLUDED)

    def test_the_pinned_checkout_adapts(self):
        checkout = n64_core.ROOT / '.deps' / 'mupen64plus-libretro-nx'
        if not (checkout / 'mupen64plus-core').is_dir():
            self.skipTest('the pinned Mupen64Plus-Next checkout is not in this workspace')
        target = Path(tempfile.mkdtemp(prefix='n64-adapt-'))
        self.addCleanup(shutil.rmtree, target, True)
        tree = n64_core.adapt(checkout, target)
        exec_header = (tree / 'mupen64plus-core/src/device/r4300/n64_exec.h').read_text(encoding='utf-8')
        self.assertIn('always_inline)) void execute_op(struct r4300_core* r4300, uint32_t op)', exec_header)
        interp = (tree / n64_core.INTERP).read_text(encoding='utf-8')
        self.assertIn('rr_n64_run_blocks(r4300)', interp)
        self.assertFalse((tree / 'custom/GLideN64').exists())
        self.assertFalse(any('angrylion' in path.name.casefold() for path in tree.rglob('*')))
        rom = (tree / 'mupen64plus-core/src/main/rom.c').read_text(encoding='utf-8')
        self.assertIn('rr_n64_ini_gets(buffer, 255, &rr_cursor)', rom)
        self.assertNotIn('ConfigGetSharedDataFilepath("mupen64plus.ini")', rom)
        libretro = (tree / 'libretro/libretro.c').read_text(encoding='utf-8')
        self.assertNotIn('copy_file(inifile, "mupen64plus.ini");', libretro)
        vi = (tree / n64_core.VI_COUNT).read_text(encoding='utf-8')
        self.assertIn('(46875000u / vi->expected_refresh_rate) / (vi->regs[VI_V_SYNC_REG] + 1);', vi)
        self.assertNotIn('(vi->clock / vi->expected_refresh_rate)', vi)
        states = (tree / n64_core.VI_COUNT_STATE).read_text(encoding='utf-8')
        self.assertIn('((46875000u / dev->vi.expected_refresh_rate) / (dev->vi.regs[VI_V_SYNC_REG] + 1));', states)
        self.assertNotIn('dev->vi.clock / dev->vi.expected_refresh_rate', states)
        # A cleaner that empties the folder and leaves ready.json no longer breaks the next conversion (30 November 2026).
        (tree / 'mupen64plus-core/src/device/r4300/n64_exec.h').unlink()
        self.assertTrue((target / 'ready.json').is_file())
        n64_core.adapt(checkout, target)
        self.assertTrue((tree / 'mupen64plus-core/src/device/r4300/n64_exec.h').is_file())
        self.assertTrue(n64_core.tree_whole(target))

    def test_a_half_emptied_tree_is_made_again(self):
        with tempfile.TemporaryDirectory() as folder:
            target = Path(folder)
            tree = target / 'core'
            (tree / 'a').mkdir(parents=True)
            (tree / 'a/one.h').write_bytes(b'one')
            (tree / 'two.c').write_bytes(b'two')
            self.assertFalse(n64_core.tree_whole(target))            # no list: a tree of an earlier converter
            (target / n64_core.TREE_FILES).write_text(json.dumps(n64_core.tree_files(tree)), encoding='utf-8')
            self.assertTrue(n64_core.tree_whole(target))
            (tree / 'two.c').write_bytes(b'tw')                      # cut short
            self.assertFalse(n64_core.tree_whole(target))
            (tree / 'two.c').write_bytes(b'two')
            (tree / 'a/one.h').unlink()                              # removed by a cleaner
            self.assertFalse(n64_core.tree_whole(target))
            for text in ('', '{}', '[]', 'not json'):
                (target / n64_core.TREE_FILES).write_text(text, encoding='utf-8')
                self.assertFalse(n64_core.tree_whole(target), text)


def hint_records(pc, words):
    """The records n64_player.c hint_note writes of one run, built here on their own from its description."""
    from retrorecomp.feedback import Observation
    value = 1469598103934665603
    for word in words:
        value = (value ^ word) * 1099511628211 & 0xFFFFFFFFFFFFFFFF
    value ^= value >> 32
    value ^= value >> 16
    data = b''.join(word.to_bytes(4, 'little') for word in words)
    return [Observation(n64_native.HINT_KIND, pc, k | len(words) << 8 | (value & 0xFFFF) << 16, data[16 * k:16 * k + 16])
            for k in range((len(words) + 3) // 4)]


class RuntimeHintTests(unittest.TestCase):
    """The player's own record (F12): the runs his games interpreted become blocks of the next conversion."""
    RUN = (ADDIU, LW, ADDIU, SW, JR_RA, NOP)            # two records
    PC = 0x80001000

    def test_a_whole_run_is_read_back(self):
        rows = hint_records(self.PC, self.RUN) + hint_records(0x7F001000, (ADDIU, BEQ, NOP)) + hint_records(0x80002000, (ERET,))
        self.assertEqual(n64_native.read_hints(reversed(rows)), {(self.PC, self.RUN), (0x7F001000, (ADDIU, BEQ, NOP)), (0x80002000, (ERET,))})

    def test_two_versions_of_one_address_stay_apart(self):
        other = (ADDIU, LW, LW, SW, JR_RA, NOP)
        self.assertEqual(n64_native.read_hints(hint_records(self.PC, self.RUN) + hint_records(self.PC, other)),
                         {(self.PC, self.RUN), (self.PC, other)})

    def test_a_cut_or_damaged_run_is_left_out(self):
        from dataclasses import replace
        first, last = hint_records(self.PC, self.RUN)
        for rows in ([first], [last], [replace(first, data=bytes(16)), last], [replace(first, kind=23), last], [first, replace(last, data=last.data[:4])],
                     [replace(first, address=self.PC + 2), replace(last, address=self.PC + 2)],       # not a code address
                     hint_records(0xA0001000, self.RUN), hint_records(0x807FFFF8, self.RUN),             # KSEG1; past the RDRAM
                     hint_records(0x7F000FF8, self.RUN),                                                # over a TLB page
                     hint_records(self.PC, (JR_RA, NOP, ADDIU)), hint_records(self.PC, (ADDIU, JR_RA)),  # not the shape of a run
                     hint_records(self.PC, (ADDIU,) * 131)):
            self.assertEqual(n64_native.read_hints(rows), set())

    def test_a_hint_is_always_a_block_and_brings_the_other_versions_of_its_address(self):
        often, rare = (ADDIU, JR_RA, NOP), (LW, JR_RA, NOP)
        variants = {(0x80000400, often): 10 ** 6, (self.PC, rare): 1}
        self.assertEqual([pc for pc, _, _ in n64_native.choose(variants)], [0x80000400])
        chosen = n64_native.choose(variants, hints={(self.PC, self.RUN), (0x80000400, often)})
        self.assertEqual(chosen, [(0x80000400, often, 10 ** 6), (self.PC, rare, 1), (self.PC, self.RUN, 0)])
        with tempfile.TemporaryDirectory() as folder:
            done = n64_native.generate({}, Path(folder), hints={(self.PC, self.RUN)})
            self.assertEqual((done['blocks'], done['hinted_runs']), (1, 1))

    def test_the_games_bound_is_the_profiles(self):
        from retrorecomp import feedback
        from retrorecomp.systems import get_profile
        self.assertIn(n64_native.HINT_KIND, get_profile('n64').feedback_kinds)
        rows = hint_records(self.PC, self.RUN)
        self.assertEqual(feedback.decode(feedback.encode(rows, 'n64', 'a' * 64), 'n64', 'a' * 64)[0], rows)
        self.assertEqual(feedback.limit('n64'), 65536)
        player = (n64_conversion.ASSETS / 'native/n64_machine/n64_player.c').read_text(encoding='utf-8')
        self.assertIn('rr_feedback_start(!headless);', player)
        self.assertIn('hints_follow(saves_allowed);', player)             # a guest of a match records nothing


if __name__ == '__main__':
    unittest.main()
