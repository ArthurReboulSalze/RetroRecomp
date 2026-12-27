"""The enhanced-mode sound rule (retrorecomp/neogeo_enhanced_sound.py): it is staged from the Neo Geo conversion only, and its C text, built
beside a small model of the sound CPU, keeps the commands' spacing across a frame."""
import inspect
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import neogeo_build, neogeo_enhanced_sound
from retrorecomp.paths import ROOT


@unittest.skipUnless((ROOT / '.deps' / 'geolith-libretro' / 'src' / 'geo.c').is_file(), 'needs the pinned Geolith sources')
class EnhancedSoundStagingTests(unittest.TestCase):
    def stage(self, folder: Path, plain: bool = False) -> Path:
        stage = neogeo_build.prepare_project
        if plain:        # a Neo Geo conversion earlier in the process may have installed the wrappers: the function under them
            stage = inspect.unwrap(stage)
        stage(folder)
        return folder / 'engine'

    def test_staging_alone_leaves_the_engine_without_the_rule(self):
        with tempfile.TemporaryDirectory() as folder:
            engine = self.stage(Path(folder), plain=True)
            self.assertNotIn(neogeo_enhanced_sound.MARK, (engine / 'geo.c').read_text(encoding='utf-8'))
            self.assertNotIn(neogeo_enhanced_sound.MARK, (engine / 'geo_m68k.c').read_text(encoding='utf-8'))

    def test_installed_staging_adds_the_hook_once_and_twice_is_the_same(self):
        with mock.patch.object(neogeo_build, 'prepare_project', neogeo_build.prepare_project):
            neogeo_enhanced_sound.install(neogeo_build)
            first = neogeo_build.prepare_project
            neogeo_enhanced_sound.install(neogeo_build)
            self.assertIs(first, neogeo_build.prepare_project)        # wrapped once
            with tempfile.TemporaryDirectory() as folder:
                project = Path(folder)
                engine = self.stage(project)
                geo, m68k = (engine / 'geo.c').read_text(encoding='utf-8'), (engine / 'geo_m68k.c').read_text(encoding='utf-8')
                self.assertEqual(geo.count('void rr_ng_sound_write_hook(void) {'), 1)
                self.assertEqual(geo.count('rr_ng_sound_frame();\n    while (mcycs < MCYC_PER_FRAME) {'), 1)
                self.assertEqual(geo.count('void geo_reset(int hard) {\n    rr_ng_sound_since = rr_ng_sound_lead = rr_ng_sound_reply_wait = 0;'), 1)
                self.assertEqual((m68k.count('rr_ng_sound_read_hook();\n                return ngsys.sound_reply;'),
                                  (engine / 'geo_z80.c').read_text(encoding='utf-8').count('rr_ng_sound_reply_wait |= 2;')), (1, 1))
                self.assertEqual(m68k.count('rr_ng_sound_write_hook();'), 2)
                self.stage(project)                                    # staged again: the same text
                self.assertEqual((engine / 'geo.c').read_text(encoding='utf-8'), geo)
                self.assertEqual((engine / 'geo_m68k.c').read_text(encoding='utf-8'), m68k)
                neogeo_enhanced_sound.patch_engine(engine)             # already there: nothing more
                self.assertEqual((engine / 'geo.c').read_text(encoding='utf-8'), geo)

    def test_the_furthest_the_sound_may_run_ahead_fits_its_buffers(self):
        """Blazing Star closed by itself: a burst of commands ran the Z80 past what Geolith's one-frame buffer holds."""
        import re
        with mock.patch.object(neogeo_build, 'prepare_project', neogeo_build.prepare_project), tempfile.TemporaryDirectory() as folder:
            neogeo_enhanced_sound.install(neogeo_build)
            engine = self.stage(Path(folder))
            geo, ymfm = (engine / 'geo.c').read_text(encoding='utf-8'), (engine / 'geo_ymfm.c').read_text(encoding='utf-8')
        define = lambda name: int(re.search(rf'#define {name} (\d+)', geo)[1])
        frame = define('MCYC_PER_LINE') * 264
        self.assertIn('#define MCYC_PER_FRAME (MCYC_PER_LINE * 264)', geo)
        self.assertIn('#define RR_NG_SOUND_BOUND (2u * MCYC_PER_FRAME - 1024u)', geo)
        self.assertEqual(geo.count('while (zcycs < target && zcycs < limit) rr_ng_sound_step();'), 1)
        self.assertEqual(geo.count('zcycs < RR_NG_SOUND_BOUND) rr_ng_sound_step();'), 1)
        self.assertGreater(1024, 23 * define('DIV_Z80'))               # the longest Z80 instruction stays inside the margin
        words = 2 * (2 * frame // (define('DIV_Z80') * define('DIV_YM2610')) + 1)
        self.assertGreater(int(re.search(r'#define SIZE_YMBUF (\d+)', ymfm)[1]), words)
        self.assertGreater(int(re.search(r'static int16_t audio\[(\d+)\];', (ROOT / 'native/neogeo_main.c').read_text(encoding='utf-8'))[1]), words)
        self.assertIn('ymbuf[SIZE_YMBUF]', ymfm)

    def test_a_changed_pinned_source_is_refused(self):
        with self.assertRaises(ValueError):
            neogeo_enhanced_sound._replace('nothing of the engine', 'void geo_exec(void) {', 'x')


MODEL = r"""#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#define DIV_Z80 6
#define DIV_YM2610 72
#define MCYC_PER_FRAME 405504
#define WORK 4800
static uint32_t mcycs, zcycs, ymcycs, ymsamps;
uint32_t rr_ng_sound_since, rr_ng_sound_lead;
uint8_t rr_ng_sound_reply_wait;
static unsigned oc, pending, code, waited, frame, start, reply, busy;
/* A sound CPU of 4-clock steps that reads a command 100 clocks after it came and replies 200 clocks later. */
static size_t geo_z80_run(int n) {
    (void)n;
    if (busy && !(busy -= 4)) { reply = code; if (rr_ng_sound_since) rr_ng_sound_reply_wait |= 2; }
    if (pending && (waited += 4) >= 100) {
        printf("read %u %lu\n", code, (unsigned long)frame * MCYC_PER_FRAME + zcycs); pending = 0; busy = 200;
    }
    return 4;
}
static size_t geo_ymfm_exec(void) { return 1; }
unsigned rr_ng_sound_latch(void) { return pending; }
"""
DRIVER = r"""
/* A command at 0 is sent WORK 68000 clocks (at 12 MHz) after the 68000, which polls every 40 clocks, saw the reply to the one before.
 * MODE FIRST LAST STATE: the frames FIRST to LAST, the commands (68000 clocks from frame 0, value) on stdin, from the state in STATE if FIRST > 0 */
int main(int argc, char **argv) {
    unsigned last, at[4096], value[4096], count = 0, next = 0, furthest = 0, longest = 0, ready = 0; FILE *f;
    if (argc != 5) return 2;
    sscanf(argv[1], "%u", &oc); sscanf(argv[2], "%u", &start); sscanf(argv[3], "%u", &last);
    while (count < 4096 && scanf("%u %u", &at[count], &value[count]) == 2) ++count;
    uint32_t *const saved[] = {&mcycs, &zcycs, &ymcycs, &rr_ng_sound_since, &rr_ng_sound_lead, &pending, &code, &waited, &next, &reply, &busy, &ready};
    unsigned wait;
    if (start) {
        if (!(f = fopen(argv[4], "r"))) return 2;
        for (unsigned n = 0; n < sizeof saved / sizeof *saved; ++n) if (fscanf(f, "%u", saved[n]) != 1) return 2;
        if (fscanf(f, "%u", &wait) != 1) return 2;
        rr_ng_sound_reply_wait = (uint8_t)wait; fclose(f);
    }
    for (frame = start; frame < last; ++frame) {
        rr_ng_sound_frame();
        while (mcycs < MCYC_PER_FRAME) {
            if (next && next < count && !at[next] && !ready && !(mcycs % 80)) {
                rr_ng_sound_read_hook();
                if (reply == code) ready = frame * MCYC_PER_FRAME + mcycs + (WORK * 2 >> oc);
            }
            if (next < count && (at[next] || !next ? frame * MCYC_PER_FRAME + mcycs >= at[next] : ready && frame * MCYC_PER_FRAME + mcycs >= ready)) {
                rr_ng_sound_write_hook();
                if (pending) printf("lost %u\n", code);
                pending = 1; waited = 0; code = value[next++]; ready = 0;
            }
            mcycs += 8; if (rr_ng_sound_since) rr_ng_sound_since += oc ? 8 : 4;
            if (zcycs > furthest) furthest = zcycs;
            while (zcycs < mcycs) rr_ng_sound_step();
        }
        mcycs %= MCYC_PER_FRAME; zcycs %= MCYC_PER_FRAME;
        if (ymsamps > longest) longest = ymsamps;
        ymsamps = 0;
    }
    if (!(f = fopen(argv[4], "w"))) return 2;
    for (unsigned n = 0; n < sizeof saved / sizeof *saved; ++n) fprintf(f, "%u ", *saved[n]);
    fprintf(f, "%u", rr_ng_sound_reply_wait); fclose(f);
    printf("furthest %u\nlongest %u\nsince %u\nlead %u\n", furthest, longest, rr_ng_sound_since, rr_ng_sound_lead);
    return 0;
}
"""
FRAME = 405504


def compiler():
    from retrorecomp import toolchain
    if os.environ.get('CC') and shutil.which(os.environ['CC']):
        return shutil.which(os.environ['CC'])
    kit = toolchain.tools_directory() / 'llvm-mingw' / 'bin' / ('clang.exe' if os.name == 'nt' else 'clang')
    return str(kit) if kit.is_file() else next(filter(None, map(shutil.which, ('clang', 'gcc', 'cc'))), None)


@unittest.skipUnless(compiler(), 'needs a C compiler')
class SpacingAcrossFramesTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        source, cls.program = cls.root / 'rule.c', cls.root / 'rule.exe'
        source.write_text(MODEL + neogeo_enhanced_sound.HOOK + DRIVER, encoding='utf-8', newline='\n')
        done = subprocess.run([compiler(), '-std=c11', '-O1', '-Wall', '-Werror', str(source), '-o', str(cls.program)], capture_output=True, text=True)
        if done.returncode:
            raise AssertionError(done.stderr)

    def play(self, commands, frames=6, enhanced=1, first=0, state='state'):
        done = subprocess.run([str(self.program), str(enhanced), str(first), str(frames), str(self.root / state)],
                              input=''.join(f'{at} {value}\n' for at, value in commands), capture_output=True, text=True, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr)
        rows = [line.split() for line in done.stdout.splitlines()]
        facts = {name: int(value) for name, value, *more in rows if name not in ('read', 'lost')}
        return [(int(v[1]), int(v[2])) for v in rows if v[0] == 'read'], [int(v[1]) for v in rows if v[0] == 'lost'], facts

    def spacing(self, gap, at, **options):
        read, lost, _ = self.play([(at, 7), (at + gap, 47)], **options)
        self.assertEqual(([value for value, _ in read], lost), ([7, 47], []))
        return read[1][1] - read[0][1]

    def test_a_pair_keeps_its_spacing_wherever_the_frame_ends(self):
        gap = 41136                                                     # Blazing Star's 7 and 47: 1.7 ms in enhanced mode, 3.4 at 12 MHz
        for at in (100000, FRAME - 5000, FRAME - 41128, FRAME - 8, 3 * FRAME - 20000):
            self.assertAlmostEqual(self.spacing(gap, at), 2 * gap, delta=64, msg=str(at))
            self.assertAlmostEqual(self.spacing(gap, at, enhanced=0), gap, delta=64, msg=str(at))
        self.assertAlmostEqual(self.spacing(200000, FRAME - 1000), 288000, delta=64)     # 12 ms at most
        self.assertAlmostEqual(self.spacing(400000, FRAME - 1000), 400000, delta=64)     # a wait for the frame is left as it is

    def test_a_command_never_replaces_one_the_sound_cpu_had_no_time_to_read(self):
        """The lost command: a burst puts the sound CPU far ahead, then the next frame's command came before it had run at all."""
        burst = [(100000 + 60000 * n, n + 1) for n in range(6)]
        read, lost, facts = self.play([*burst, (FRAME + 40000, 90), (2 * FRAME + 40000, 91), (4 * FRAME, 92)])
        self.assertEqual(([value for value, _ in read], lost), ([1, 2, 3, 4, 5, 6, 90, 91, 92], []))
        times = [time for _, time in read]
        for before, after in zip(times[:5], times[1:6]):
            self.assertAlmostEqual(after - before, 120000, delta=64)
        self.assertAlmostEqual(times[6] - times[5], 2 * (FRAME + 40000 - 400000), delta=64)
        self.assertAlmostEqual(times[7] - times[6], 288000, delta=64)
        self.assertAlmostEqual(times[-1], 4 * FRAME + 600, delta=64)      # the lead is given back
        self.assertEqual((facts['since'] > 0, facts['lead']), (True, 0))

    def test_a_burst_that_reaches_the_bound_loses_its_spacing_not_its_commands(self):
        read, lost, facts = self.play([(1000 + 30000 * n, n) for n in range(45)], frames=8)       # more than three frames without a wait
        self.assertEqual(([value for value, _ in read], lost), (list(range(45)), []))
        self.assertGreater(facts['furthest'], 2 * FRAME - 40000)
        self.assertLess(facts['furthest'], 2 * FRAME - 1024 + 64)
        self.assertLess(2 * facts['longest'], neogeo_enhanced_sound.SOUND_BUFFER)

    def test_a_game_that_waits_for_each_reply_is_as_quick_as_at_the_original_clock(self):
        """The wait holds the Z80's own time and its lead: doubled, these commands took 1,145 ms instead of 47."""
        commands = [(1000, 1), *((0, n) for n in range(2, 101))]
        spans = []
        for enhanced in (0, 1):
            read, lost, _ = self.play(commands, frames=20, enhanced=enhanced)
            self.assertEqual(([value for value, _ in read], lost), (list(range(1, 101)), []))
            spans.append(read[-1][1] - read[0][1])
        self.assertAlmostEqual(spans[1] / spans[0], 1, delta=.03)
        whole = self.play(commands, frames=6)[0]                         # and a state taken in the middle of the waits changes nothing
        for cut in range(1, 5):
            before = self.play(commands, frames=cut, state=f'wait{cut}')[0]
            self.assertEqual(before + self.play(commands, first=cut, state=f'wait{cut}')[0], whole, cut)

    def test_a_state_taken_between_the_two_commands_changes_nothing(self):
        commands = [(300000, 1), (FRAME - 9000, 7), (FRAME + 32136, 47), (2 * FRAME + 1000, 3), (5 * FRAME, 4)]
        whole = self.play(commands)[0]
        for cut in range(1, 6):
            before = self.play(commands, frames=cut, state=f'cut{cut}')[0]
            self.assertEqual(before + self.play(commands, first=cut, state=f'cut{cut}')[0], whole, cut)

    def test_the_history_is_forgotten_and_the_original_clock_has_none(self):
        self.assertEqual([self.play([(1000, 1)], frames=n)[2]['since'] > 0 for n in (1, 2, 3, 4, 5)], [True, True, True, False, False])
        facts = self.play([(1000, 1), (42000, 2)], frames=1, enhanced=0)[2]
        self.assertEqual((facts['since'], facts['lead']), (0, 0))

    def test_the_state_holds_what_the_rule_can_leave(self):
        text = (ROOT / 'native/neogeo_code_view.inc').read_text(encoding='utf-8')
        self.assertIn(f'SOUND_SINCE_END={neogeo_enhanced_sound.SPACING}+4*{FRAME},SOUND_LEAD_END=2*{FRAME}', text)
        self.assertLess(neogeo_enhanced_sound.SPACING + 4 * FRAME, 1 << 24)


class OtherMachinesNeverReceiveTheRuleTests(unittest.TestCase):
    """`install` wraps `neogeo_build.prepare_project` for the whole process (a batch may convert a Neo Geo game and then a game of
    another machine). The rule cannot reach the second one: it stages Geolith's CPU cores read-only from the pinned checkout and
    never calls the three Neo Geo entry points that stage `geo.c` / `geo_m68k.c`; the pinned checkout itself is never patched."""
    ENTRY_POINTS = ('prepare_project', 'convert_reference', 'compile_native', 'convert_native', 'preparation_tool')
    OWNERS = {'neogeo_build.py', 'neogeo_conversion.py', 'neogeo_enhanced_sound.py'}

    def test_only_the_neo_geo_modules_name_the_staging_entry_points(self):
        import re
        pattern = re.compile(r'\b(%s)\b' % '|'.join(self.ENTRY_POINTS))
        found = {}
        for source in sorted((ROOT / 'retrorecomp').rglob('*.py')):
            if source.name in self.OWNERS:
                continue
            hits = sorted({m.group(1) for m in pattern.finditer(source.read_text(encoding='utf-8'))})
            if hits:
                found[source.relative_to(ROOT).as_posix()] = hits
        self.assertEqual(found, {}, 'a module outside the Neo Geo names a staging entry point: it could receive the sound rule '
                                   '(and the stamps would not say so): declare it on the Neo Geo or stage another way')

    @unittest.skipUnless((ROOT / '.deps' / 'geolith-libretro' / 'src' / 'geo.c').is_file(), 'needs the pinned Geolith sources')
    def test_the_pinned_checkout_is_never_patched(self):
        pinned = ROOT / '.deps' / 'geolith-libretro' / 'src'
        with mock.patch.object(neogeo_build, 'prepare_project', neogeo_build.prepare_project):
            neogeo_enhanced_sound.install(neogeo_build)
            with tempfile.TemporaryDirectory() as folder:
                neogeo_build.prepare_project(Path(folder))
                self.assertIn(neogeo_enhanced_sound.MARK, (Path(folder) / 'engine' / 'geo.c').read_text(encoding='utf-8'))
        for name in ('geo.c', 'geo_m68k.c'):
            self.assertNotIn(neogeo_enhanced_sound.MARK, (pinned / name).read_text(encoding='utf-8'), name)


if __name__ == '__main__':
    unittest.main()
