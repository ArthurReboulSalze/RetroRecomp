"""The Sega Saturn conversion's learning and report (private branch), on authored discs and authored run outputs: no byte of a game, a BIOS
or the private engine."""
from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from retrorecomp import saturn, saturn_build, saturn_conversion, saturn_title
from retrorecomp.report_schema import read_report, with_schema_v2
from tests.test_saturn_disc import header, write_disc

RUN = """reset pc=06002e40 sp=06002000 sr=00000000
result=ok pc=06004400 native=900 interpreted=100 clocks=5 interrupts=1
native_share processor=master-sh2 native=900 interpreted=100 percent=90.000000 active=1
native_share processor=slave-sh2 native=10 interpreted=990 percent=1.000000 active=1
native_share processor=sound-m68000 native=0 interpreted=500 percent=0.000000 active=1
native_share processor=scu-dsp native=0 interpreted=0 percent=0.000000 active=0
native_share processor=scsp-dsp native=0 interpreted=700 percent=0.000000 active=1
native_miss processor=slave-sh2 target=0600a620 source=0600a620 reason=no-entry first_field=78 hits=1121
native_miss processor=slave-sh2 target=20000200 source=20000200 reason=no-entry first_field=4 hits=2
native_miss processor=master-sh2 target=06060000 source=06004546 reason=module-mismatch first_field=77 hits=1
native_miss processor=master-sh2 target=06002f1c source=06002f1c reason=no-entry first_field=1 hits=4
native_miss processor=slave-sh2 target=0600f250 source=0600f250 reason=code-write first_field=627 hits=1
"""


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='saturn-conversion-'))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.identity = saturn.read_input(write_disc(self.root, 'disc', header())).identity

    def test_restarts_without_an_entry_become_declared_entries_of_their_module(self):
        first = self.identity.header.first_read_address
        roots = saturn_title.discovered_roots(self.identity, [first + 0x10, first + 0x10, 0x20000200, 0x06001200, 0x06002f1c, first + 1,
                                                             0x00200400, 0x07000000])
        self.assertEqual(roots['game_first_read'], [first + 0x10])          # once, and an odd address is never an entry
        self.assertEqual(roots['saturn_bios'], [0x200])                     # the cache-through mirror is the same code
        self.assertEqual(roots['saturn_services_late'], [0x06001200])       # the services before the work RAM they sit in
        self.assertEqual(roots['game_low'], [0x00200400])
        self.assertNotIn('game_ip', roots)                                  # the IP runs once: never a module that must compile
        self.assertEqual(sum(map(len, roots.values())), 4)                  # outside every module: nothing

    def test_declared_entries_and_the_sound_program_reach_the_title(self):
        manifest = saturn_title.manifest(self.identity, roots={'game_first_read': [0x06004100, 0x06004000]},
                                         sound_ranges=[{'address': 0x1000, 'size': 0x9000}])
        modules = {module['symbol']: module for module in manifest['prepare']['function_modules']}
        self.assertEqual(modules['game_first_read']['roots'], [0x06004000, 0x06004100])
        self.assertNotIn('roots', modules['game_low'])
        self.assertEqual(manifest['prepare']['sound_ranges'], [{'address': 0x1000, 'size': 0x9000}])

    def test_the_sound_program_is_read_from_the_drivers_reset_vectors(self):
        ram = bytearray(saturn_title.SOUND_RAM_BYTES)
        ram[0:8] = (0xA000).to_bytes(4, 'big') + (0x1000).to_bytes(4, 'big')
        self.assertEqual(saturn_title.sound_program(bytes(ram)), [{'address': 0x1000, 'size': 0x9000}])
        for stack, start in ((0xA000, 0x1001), (0x1000, 0x1000), (0x90000, 0x1000), (0xA000, 0x100)):
            ram[0:8] = stack.to_bytes(4, 'big') + start.to_bytes(4, 'big')
            self.assertEqual(saturn_title.sound_program(bytes(ram)), [], (hex(stack), hex(start)))
        self.assertEqual(saturn_title.sound_program(b''), [])


class ReportTests(unittest.TestCase):
    def test_a_run_is_read_per_processor_and_its_restarts(self):
        found = self._probe()
        self.assertEqual(found['shares']['slave-sh2'], {'native': 10, 'interpreted': 990, 'active': True})
        self.assertFalse(found['shares']['scu-dsp']['active'])
        self.assertEqual(found['misses'], [0x06002f1c, 0x0600a620, 0x0600f250, 0x20000200])   # no overlay mismatch; each once

    def test_the_report_keeps_every_processor_apart(self):
        row = saturn_conversion.check_row('final', 1800, self._probe())
        self.assertEqual((row['native_entries'], row['interpreted_opcodes']), (900, 100))
        self.assertEqual((row['sub_native_entries'], row['sub_interpreted_opcodes']), (10, 990))
        self.assertEqual((row['audio_native_opcodes'], row['audio_interpreted_opcodes']), (0, 500))
        self.assertEqual(row['processors'], [{'role': 'device', 'name': 'SCSP DSP', 'emulated': 700}])   # an idle DSP is not listed
        document = with_schema_v2({'tool': 'Retro-Recomp', 'version': 'test', 'created_utc': '2026-12-07T00:00:00+00:00',
                                   'system': {'id': 'saturn', 'name': 'Sega Saturn', 'status': 'experimental'}, 'target': 'windows-x64',
                                   'rom': {'sha256': 'ab' * 32}, 'saturn_checks': {}, 'final_checks': [row],
                                   'native_validation': {'passed': None}, 'audio_cpu': 'm68000'})
        cpus = {cpu['id']: cpu for cpu in read_report(document)['cpus']}
        self.assertEqual(cpus['main']['scenarios'][0]['interpreted'], 100)
        self.assertEqual(cpus['sub']['scenarios'][0]['interpreted'], 990)
        self.assertEqual(cpus['audio']['scenarios'][0]['interpreted'], 500)
        self.assertTrue(all(cpu['fallback_present'] for cpu in cpus.values()))
        # No reference run is compared: the CPU-fidelity measure says so, never "agreement".
        self.assertEqual(read_report(document)['validation']['cpu_fidelity']['claim'], 'not reported')

    def test_a_game_that_never_leaves_its_boot_is_refused(self):
        # PowerSlave on this engine: the master SH-2 runs native code for 1,800 frames but serves no interrupt (black screen, silence).
        stalled = RUN.replace('interrupts=1', 'interrupts=0')
        with self.assertRaisesRegex(saturn_build.ConversionError, 'never left its boot'):
            saturn_build.read_run(stalled, 0, Path('check.log'))
        with self.assertRaisesRegex(saturn_build.ConversionError, 'stopped in its check run'):
            saturn_build.read_run(RUN, 3, Path('check.log'))

    def _probe(self):
        return saturn_build.read_run(RUN, 0, Path('check.log'))

if __name__ == '__main__':
    unittest.main()
