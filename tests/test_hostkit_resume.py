"""« Resume last session » (docs/HOST_KIT.md D38): the kit's loop on fake machines (tools/hostkit_resume_selftest.py, when a C
compiler and the pinned SDL2 build are available), and, with no compiler, which machines offer the row and how the special cases
are wired. No ROM, no visible window, no sound device."""
import importlib.util
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[1]
ADAPTERS = ROOT / 'native/hostkit/adapters'
spec = importlib.util.spec_from_file_location('hostkit_resume_selftest', ROOT / 'tools' / 'hostkit_resume_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)

# Arthur's scope (29 Nov 2026): every machine on the kit but the Nintendo 64 and the PlayStation; Adventure (ScummVM) is not on
# the kit. The PC Engine CD takes the PC Engine's adapter (rrhk_pcecd.c copies it), the Game Gear the Master System's, the
# Game Boy Color the Game Boy's, the MSX2 and MSX2+ the MSX's, the Amiga 1200 the Amiga's, the CPS-2 the CPS-1's.
OFFERING = {'rrhk_md.c', 'rrhk_snes.c', 'rrhk_ng.c', 'rrhk_cps1.c', 'rrhk_pce.c', 'rrhk_nes.c', 'rrhk_gba.c', 'rrhk_sms.c', 'rrhk_arcade.c',
            'rrhk_cdi.c', 'rrhk_megacd.c', 'rrhk_amiga_cd.inc',      # the last: the Amiga CD32 and CDTV
            'rrhk_gb.inc', 'rrhk_x68k.inc', 'rrhk_amiga.inc', 'rrhk_atarist.inc', 'rrhk_coleco.inc', 'rrhk_cpc.inc', 'rrhk_c64.inc',
            'rrhk_msx.inc', 'rrhk_sg1000.inc', 'rrhk_zxs.inc'}


class ResumeLoop(unittest.TestCase):
    def test_save_on_stop_load_at_start_and_every_run_that_never_resumes(self):
        reason = selftest.ready()
        if reason:
            self.skipTest(reason)
        code, output, seconds = selftest.run_checks(ROOT / '.build/hostkit-resume-selftest')
        self.assertEqual(code, 0, output)
        self.assertRegex(output, r'\d+ checks, 0 failures')
        self.assertGreaterEqual(int(re.search(r'(\d+) checks', output).group(1)), 40, output)
        self.assertLess(seconds, selftest.HANG_SECONDS, output)
        # The state written at the stop is the state loaded at the next start: the same guest frame and digest.
        saved = re.findall(r'last session saving: guest frame (\d+) digest (\w+)', output)
        resumed = re.findall(r'last session resumed: guest frame (\d+) digest (\w+)', output)
        self.assertTrue(resumed and set(resumed) <= set(saved), output)


class SaveNotWritten(unittest.TestCase):
    def test_a_game_waits_longer_than_the_machines_take_to_try_again(self):
        kit = (ROOT / 'native/hostkit/shell/rrhk_resume.inc').read_text(encoding='utf-8')
        told = int(re.search(r'#ifndef RRHK_SAVE_FAILED_MS[^\n]*\n#define RRHK_SAVE_FAILED_MS (\d+)\n#endif', kit).group(1))
        again = int(re.search(r'RETRY_MS = (\d+)', (ROOT / 'native/cart_save.c').read_text(encoding='utf-8')).group(1))
        self.assertGreaterEqual(told, again + 1000)       # the longest of them


class WhoOffersIt(unittest.TestCase):
    def test_the_machines_that_offer_the_row(self):
        declaring = {path.name for path in ADAPTERS.iterdir()
                     if re.search(r'\.resume = true|resume = true;|machine\.resume = resume_possible\(\);', path.read_text(encoding='utf-8'))}
        self.assertEqual(declaring, OFFERING)
        for name in ('rrhk_n64.inc', 'rrhk_psx.c'):      # too complicated for now (Arthur): the row is absent, not greyed
            self.assertNotIn('resume', (ADAPTERS / name).read_text(encoding='utf-8'))
        self.assertIn('*rrhk_pce_adapter()', (ADAPTERS / 'rrhk_pcecd.c').read_text(encoding='utf-8'))

    def test_the_row_is_built_only_where_it_is_offered_and_translated(self):
        options = (ROOT / 'native/hostkit/shell/rrhk_options.c').read_text(encoding='utf-8')
        self.assertIn('if (rrhk_resume_offered()) rrhk_option_row_icon(&d, RRHK_KEY_RESUME', options)
        catalogue = (ROOT / 'native/runtime_catalog.inc').read_text(encoding='ascii')
        for text in ('Resume last session: %s', 'Last session resumed', 'Last session is from another version: new start',
                     'Disks changed since the last session: new start', 'Saving the session...'):
            row = next(line for line in catalogue.splitlines() if line.lstrip().startswith('{"' + text + '"'))
            self.assertEqual(row.count('","'), 4, text)          # five game languages

    def test_the_special_cases_are_wired(self):
        x68 = (ADAPTERS / 'rrhk_x68k.inc').read_text(encoding='utf-8')
        self.assertIn('.resume_allowed = resume_disks_unchanged', x68)      # the disk guard
        self.assertNotIn('(void)path', x68)                                  # the path the kit gives is used
        host = (ROOT / 'native/x68000_reference/reference_host.c').read_text(encoding='utf-8')
        self.assertLess(host.index('if(loaded) core.unload_game();'), host.index('resume_disks_record();'))   # after the flush
        gb = (ADAPTERS / 'rrhk_gb.inc').read_text(encoding='utf-8')
        self.assertIn('rr_gb_machine.state_path = rr_gb_state_path', gb)
        self.assertIn('gb_context_save_state_file(ctx, name)', gb)
        sms = (ADAPTERS / 'rrhk_sms.c').read_text(encoding='utf-8')
        self.assertIn('smsrecomp_state_file_now(path, load) == RR_STATE_OK', sms)      # the last session by its own path: the F8 file is never touched
        self.assertIn('rrhk_hold_recover(quick_file, held);', sms)                  # one a 1.12.1 game left aside is given back
        for gone in ('rrhk_hold_begin', 'rrhk_hold_finish', 'state_deferred', 'rrhk_state_done'):   # every machine serves a state at once (1.20.0)
            for path in (ROOT / 'native/hostkit').rglob('*.*'):
                self.assertNotIn(gone, path.read_text(encoding='utf-8'), path.name)
        self.assertIn('machine.resume = resume_possible();', sms)      # not on the « functions » engine, nor linked
        # the runtime knows paths, not the kit's last session
        for name in ('native/gamestate.inc', 'native/gamestate.h', 'native/paths.c', 'native/paths.h'):
            self.assertNotIn('.last', (ROOT / name).read_text(encoding='utf-8'), name)
            self.assertNotIn('RR_LAST', (ROOT / name).read_text(encoding='utf-8'), name)
        # a restart starts fresh (Fable's review B2): the Neo Geo's mode restart, the Amiga's and the Atari ST's
        native = ROOT / 'native'
        self.assertIn('rrhk_resume_fresh_child();', (native / 'hostkit/shell/rrhk_restart.inc').read_text(encoding='utf-8'))
        for path in (native / 'neogeo_main.c', ADAPTERS / 'rrhk_amiga.inc', ADAPTERS / 'rrhk_atarist.inc'):
            self.assertIn('rrhk_start_again(', path.read_text(encoding='utf-8'), path.name)
        for name, hook in (('rrhk_amiga.inc', 'a_unattended'), ('rrhk_atarist.inc', 's_unattended'), ('rrhk_gb.inc', 'rr_gb_unattended'),
                           ('rrhk_x68k.inc', 'x_unattended')):
            self.assertIn(hook, (ADAPTERS / name).read_text(encoding='utf-8'), name)


if __name__ == '__main__':
    unittest.main()
