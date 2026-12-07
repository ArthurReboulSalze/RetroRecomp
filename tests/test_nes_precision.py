"""The NES host's Precision mode (native/hostkit/adapters/rrhk_nes.c), read from its source, and the logic of its selftest: no ROM, no build.

tools/nes_precision_selftest.py proves the switch on the machine (the same digests in every plan, the deferred PPU clock off after a
switch to exact); this keeps the adapter in step with what it proves."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = (ROOT / 'native/hostkit/adapters/rrhk_nes.c').read_text(encoding='utf-8')
CHECKS = (ROOT / 'tools/nes_precision_checks.c').read_text(encoding='utf-8')


def function(text: str, header: str) -> str:
    start = text.index(header)
    return text[start:text.index('\n}\n', start) + 3]


def normal(text: str) -> str:
    return re.sub(r'\s+', ' ', re.sub(r'/\*.*?\*/', '', text, flags=re.S)).strip()


def selftest_module():
    spec = importlib.util.spec_from_file_location('nes_precision_selftest', ROOT / 'tools/nes_precision_selftest.py')
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PrecisionAdapterTest(unittest.TestCase):
    def test_the_switch_is_the_one_the_selftest_runs(self):
        header = 'static bool exact_apply(bool on) {'
        self.assertEqual(normal(function(ADAPTER, header)), normal(function(CHECKS, header)))

    def test_the_switch_goes_through_the_snapshot_and_keeps_the_machine_when_refused(self):
        body = function(ADAPTER, 'static bool exact_apply(bool on) {')
        save, flag, load = body.index('rr_nes_snap_save'), body.index('rr_nes_exact = on;'), body.index('rr_nes_snap_load')
        self.assertLess(save, flag)       # the pending PPU and APU cycles run first, in the mode they were counted in
        self.assertLess(flag, load)       # the load sets the machine up again for the new mode (rr_ppu_lazy_reset)
        self.assertIn('if (!done) rr_nes_exact = !on;', body)
        self.assertIn('if ((rr_nes_exact != 0) == on) return true;', body)

    def test_the_row_is_filled_and_reads_the_machine(self):
        self.assertIn('.precision = precision', ADAPTER)
        body = function(ADAPTER, 'static bool precision(int set) {')
        self.assertTrue(body.rstrip().endswith('return rr_nes_exact;\n}'))

    def test_a_match_value_is_applied_but_never_kept(self):
        """precision(2) and precision(3) set 0 and 1 for this match only (the kit applies the host's value); 0 and 1 are the row's press, kept."""
        body = function(ADAPTER, 'static bool precision(int set) {')
        self.assertIn('if (set >= 0 && exact_apply((set & 1) != 0) && set < 2) {', body)   # 2 and 3: applied, the write below is skipped
        self.assertEqual(body.count('rr_display_save('), 1)
        self.assertLess(body.index('set < 2'), body.index('rr_display_save('))

    def test_kept_with_the_games_settings_in_one_key(self):
        reads = re.findall(r'rr_ini_int\(L"(NES\.Machine)", L"(precision_mode)"', ADAPTER)
        writes = re.findall(r'rr_display_save\([^;]*L"(NES\.Machine)", L"(precision_mode)"', ADAPTER)
        self.assertEqual(reads, [('NES.Machine', 'precision_mode')])
        self.assertEqual(writes, [('NES.Machine', 'precision_mode')])
        self.assertIn('rrhk_write_ready()', function(ADAPTER, 'static bool precision(int set) {'))

    def test_the_settings_only_turn_it_on_never_off(self):
        body = function(ADAPTER, 'static void settings_loaded(RrhkUi *ui) {')
        self.assertIn('L"precision_mode", 0, ui->ini_file) == 1 && !exact_apply(true)', body)
        self.assertNotIn('exact_apply(false)', body)

    def test_the_extra_sprites_stay_their_own_row(self):
        for header in ('static bool exact_apply(bool on) {', 'static bool precision(int set) {'):
            self.assertNotIn('extra_sprites', function(ADAPTER, header))
        self.assertIn('rr_nes_extra_sprites(extra_sprites != 0)', function(ADAPTER, 'static void settings_loaded(RrhkUi *ui) {'))


class PrecisionSelftestTest(unittest.TestCase):
    def setUp(self):
        self.module = selftest_module()

    def test_every_plan_plays_the_same_number_of_frames_and_names_its_modes(self):
        for frames in (60, 120, 600):
            for name, plan in self.module.plans(frames).items():
                parts = plan.split(',')
                self.assertEqual(sum(int(part[1:]) for part in parts), frames, name)
                self.assertTrue(all(part[0] in 'feE' and int(part[1:]) > 0 for part in parts), name)
                self.assertTrue(all(part[0] != 'E' for part in parts[1:]), name)
        self.assertEqual(set(self.module.plans(120)), {'normal', 'exact', 'switch', 'switch-first', 'from-exact'})

    def row(self, plan, lazy, exact=None, **changes):
        row = {'digests': 'a' * 32, 'audio': 'b' * 32, 'hw': 'c', 'mem': 'd', 'lazy': lazy,
               'exact': self.module.expected_modes(plan) if exact is None else exact}
        row.update(changes)
        return row

    def test_a_switch_that_took_effect_passes(self):
        plan = 'f30,e60,f30'
        base = self.row('f120', [1])
        self.assertEqual(self.module.requirements('switch', plan, self.row(plan, [1, 0, 1]), base, 1), [])

    def test_the_mutant_is_caught(self):
        """The flag flipped but the machine not set up again: the deferred PPU clock still runs after the switch to exact."""
        plan = 'f60,e60'
        problems = self.module.requirements('mutant', plan, self.row(plan, [1, 1]), self.row('f120', [1]), 1)
        self.assertTrue(any('still runs' in problem for problem in problems), problems)

    def test_a_different_frame_or_a_wrong_flag_is_caught(self):
        plan = 'f60,e60'
        base = self.row('f120', [1])
        different = self.row(plan, [1, 0], digests='a' * 16 + 'f' * 16)
        self.assertTrue(any('digests differs' in p and 'from frame 1' in p for p in self.module.requirements('x', plan, different, base, 1)))
        wrong = self.row(plan, [1, 0], exact=[0, 0])
        self.assertTrue(any('exact flag' in p for p in self.module.requirements('x', plan, wrong, base, 1)))
        back = self.row('e60,f60', [0, 0])
        self.assertTrue(any('after a switch back' in p for p in self.module.requirements('x', 'e60,f60', back, base, 1)))


if __name__ == '__main__':
    unittest.main()
