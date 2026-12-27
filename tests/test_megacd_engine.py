"""The Mega-CD's engine: our patches are anchored and reasoned, a moved engine is refused, the projects written for the compiler (no compiler here; the machine
itself is checked by tools/megacd_machine_selftest.py)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import megacd_build, megacd_engine, megacd_patches, megacd_player  # noqa: E402
from retrorecomp.core import ConversionError  # noqa: E402
from retrorecomp.paths import ASSETS  # noqa: E402

FLOOR = '''#include "m68k_floor.h"
typedef struct {M68kStepContext *cpu;uint32_t address;uint16_t word;int have;} Fetch;
static uint8_t fetch_byte(void){}
static void divide(void)
{
}
static void execute(M68kStepContext *ctx)
{
    M68KInstr ins;
    decode();
    uint32_t next=(ins.addr+ins.byte_length)&0xFFFFFFu;g_cpu.PC=next;
    ctx->charge=m68k_68000_nominal_cycles(&ins);
    control(ctx,&ins);
}
M68kStepResult segacd_m68k_floor_step(M68kStepContext *ctx)
{return m68k_step_execute_live(ctx,execute);}
'''


class PatchTests(unittest.TestCase):
    def test_every_patch_names_a_file_a_count_and_what_showed_it(self):
        for file, old, new, count, reason in megacd_patches.PATCHES:
            with self.subTest(old[:60]):
                self.assertRegex(file, r'^(runner/cd/\w+\.([ch]|inc)|external/segagenesisrecomp/(runner/video/genesis_(vdp\.[ch]|bus\.c)|external/m68k-recomp-core/(common/m68k_decoder\.c|runtime/m68k_step\.[ch])))$')
                self.assertNotEqual(old, new)
                self.assertGreater(count, 0)
                self.assertGreater(len(reason), 20)
                self.assertNotIn('\r', old + new)

    def test_the_50_hz_machine_is_the_60_hz_one_with_other_constants(self):
        pal = [patch for patch in megacd_patches.PATCHES if patch[4] == megacd_patches.PAL]
        self.assertEqual(sum(patch[3] for patch in pal), 17)
        for text in (megacd_patches._both(megacd_patches.MAIN_NTSC), megacd_patches._both(megacd_patches.Z80_NTSC)):
            self.assertIn('53203424', text)
            self.assertIn('53693175', text)

    def test_a_moved_engine_is_refused_with_the_file_and_the_text(self):
        patches = (('runner/cd/cdd.c', 'old text', 'new text', 2, 'a game'),)
        self.assertEqual(megacd_engine.patched('runner/cd/cdd.c', 'old text, old text', patches), 'new text, new text')
        self.assertEqual(megacd_engine.patched('runner/cd/cdc.c', 'old text', patches), 'old text')
        with self.assertRaisesRegex(ConversionError, "moved: runner/cd/cdd.c no longer holds 'old text'"):
            megacd_engine.patched('runner/cd/cdd.c', 'old text', patches)

    def test_the_instruction_set_is_the_shared_header_s_text(self):
        text = megacd_engine.instruction_words()
        self.assertIn('static inline int rr_md_mc68000_word(unsigned w) {', text)
        self.assertIn('static inline int rr_md_control_ea(unsigned ea)', text)
        self.assertNotIn('#include', text)
        self.assertNotIn('rr_md_not_mc68000', text)

    def test_a_staged_copy_needs_every_file_it_compiles(self):
        with tempfile.TemporaryDirectory() as folder:
            with self.assertRaisesRegex(ConversionError, 'lacks runner/cd/machine.c'):
                megacd_engine.stage(Path(folder), Path(folder) / 'copy')

    @unittest.skipUnless(megacd_engine.checkout_path().is_dir(), 'the pinned engine is not fetched')
    def test_the_patches_apply_to_the_pinned_engine(self):
        with tempfile.TemporaryDirectory() as folder:
            copy = megacd_engine.stage(megacd_engine.checkout_path(), Path(folder))
            self.assertIn('rr_address_error', (copy / 'runner/cd/segacd_coordinator.c').read_text(encoding='utf-8'))
            megacd_build.step_body((copy / 'runner/cd/m68k_floor.c').read_text(encoding='utf-8'))


class BuildTests(unittest.TestCase):
    def test_a_step_is_the_interpreters_text_without_its_decoder(self):
        body = megacd_build.step_body(FLOOR)
        self.assertIn('run_decoded(M68kStepContext *ctx,const M68KInstr *decoded,unsigned nominal)', body)
        self.assertIn('static void divide', body)
        for gone in ('fetch_byte', 'decode()', 'segacd_m68k_floor_step', 'm68k_68000_nominal_cycles'):
            self.assertNotIn(gone, body)
        with self.assertRaisesRegex(ConversionError, 'm68k_floor.c'):
            megacd_build.step_body(FLOOR.replace('static void divide(', 'static void other('))

    def test_the_projects_compile_one_video_standard_and_either_the_steps_or_none(self):
        ntsc, pal = megacd_build.cmake(False, []), megacd_build.cmake(True, ['steps/steps_000.c', 'steps/steps_index.c'])
        self.assertIn('RR_MEGACD_PAL=0', ntsc)
        self.assertIn('megacd_no_steps.c', ntsc)
        self.assertIn('add_executable(megacd_steps', ntsc)
        self.assertIn('RR_MEGACD_PAL=1', pal)
        self.assertIn('steps/steps_index.c', pal)
        self.assertNotIn('megacd_no_steps.c', pal)
        # Nothing of the engine's own player, of its disc archive nor of its BIOS services.
        for name in ('standalone', 'disc_image', 'bios_services', 'audio_native'):
            self.assertNotIn(name, ntsc)

    def test_the_game_links_the_machine_the_sound_the_kit_and_no_decoder_of_another_machine(self):
        text = megacd_player.cmake(False, ['steps/steps_000.c'])
        for name in ('megacd_main.c', 'megacd_sound.cpp', 'ymfm_opn.cpp', 'adapters/rrhk_megacd.c', 'disc_pack.c', 'zstddeclib.c', 'cart_save.c', 'steps/steps_000.c'):
            self.assertIn(name, text)
        for name in ('megacd_probe', 'megacd_steps.c', 'megacd_no_steps.c', 'standalone', 'chdr'):
            self.assertNotIn(name, text)

    def test_our_files_are_all_there(self):
        for name in (*megacd_build.MACHINE, *megacd_build.MACHINE_HEADERS, *megacd_build.PROBE, *megacd_player.PLAYER):
            self.assertTrue((ASSETS / 'native/megacd_machine' / name).is_file(), name)
        for name in megacd_build.PACK:
            self.assertTrue((ASSETS / 'native' / name).is_file(), name)


if __name__ == '__main__':
    unittest.main()
