"""The Sega Saturn conversion's learning and report, on authored discs and authored run outputs: no byte of a game, a BIOS
or the engine."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import saturn, saturn_build, saturn_conversion, saturn_title
from retrorecomp.core import ConversionError
from retrorecomp.report_schema import read_report, with_schema_v2
from tests.test_saturn_disc import header, write_disc

RUN = """reset pc=06002e40 sp=06002000 sr=00000000
result=ok pc=06004400 native=900 interpreted=100 clocks=5 interrupts=1
native_check processor=master-sh2 stretches=40 instructions=9000 different=0 left_out=1 places=700
native_check processor=slave-sh2 stretches=0 instructions=0 different=0 left_out=0 places=700
native_time processor=master-sh2 stretches=30 native_clocks=8000 interpreter_clocks=8000
native_check processor=sound-m68000 stretches=70 instructions=70 different=0 left_out=2 places=50
sound_cycles instructions=70 different=3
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


class HeldDiscTests(unittest.TestCase):
    """The game to deliver holds the player's disc, and is refused when it does not run the same from it."""

    def test_the_disc_follows_the_program_and_is_never_compressed_again(self):
        from retrorecomp import disc_pack, packing
        from retrorecomp.library import file_sha256
        folder = Path(tempfile.mkdtemp(prefix='saturn-held-'))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        program = folder / 'game.exe'
        program.write_bytes(b'the program' * 100)
        said = []
        with mock.patch.object(disc_pack, 'write_for_game', lambda discs, output, emit: disc_pack.write(discs, output)):
            game, held = saturn_conversion.hold_disc(program, write_disc(folder, 'disc', header(), 'split'), folder, said.append)
        self.assertTrue(game.read_bytes().startswith(program.read_bytes()))
        self.assertEqual([track.number for track in disc_pack.find(game).discs[0][0]], [1, 2])
        self.assertEqual(held.metadata()['format'], 'RRDISCP1')
        self.assertFalse((folder / 'disc.pack').exists())
        self.assertIn(file_sha256(game), packing._REPLAY_REFUSED)

    def test_another_count_from_the_held_disc_is_refused(self):
        run = {'shares': {'master-sh2': {'native': 5, 'interpreted': 0, 'active': True}}, 'misses': [1], 'seen': 'a', 'heard': 'b'}
        saturn_conversion.same_from_its_disc(run, json.loads(json.dumps(run)))
        for other in ({**run, 'misses': []}, {**run, 'seen': 'c'}, {**run, 'heard': 'c'}, {**run, 'heard': None}, {**run, 'shares': {'master-sh2': {'native': 4, 'interpreted': 1, 'active': True}}}):
            with self.assertRaises(ConversionError):
                saturn_conversion.same_from_its_disc(run, other)


class WindowCheckTests(unittest.TestCase):
    """The delivered file's own run, then a second process that takes up the quick state the first one left."""

    def check(self, second: dict, code: int = 0):
        folder = Path(tempfile.mkdtemp(prefix='saturn-window-'))
        self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
        exe = folder / 'game.exe'
        exe.write_bytes(b'authored')
        first = {'saturn_check': 1, 'picture': '320x224', 'saved': 1, 'loaded': 1, 'same_after_load': 1, 'after': 'aa'}
        said = lambda found: (json.dumps(found, separators=(',', ':')) + '\n{"host_frames":900}\n').encode()
        runs = [subprocess.CompletedProcess([], 0, b'', said(first)), subprocess.CompletedProcess([], code, b'', said({**first, **second}))]
        with mock.patch.object(saturn_conversion.subprocess, 'run', side_effect=runs) as run:
            found = saturn_conversion.window_check(exe, folder / 'window')
        self.assertNotIn('RR_SATURN_TEST_RESUME', run.call_args_list[0].kwargs['env'])
        self.assertEqual(run.call_args_list[1].kwargs['env']['RR_SATURN_TEST_RESUME'], '1')
        return found

    def test_a_state_taken_up_by_a_second_process_gives_the_same_picture(self):
        self.assertTrue(self.check({})['state_in_a_second_process'])

    def test_a_game_that_cannot_start_shows_no_box_and_its_reason_is_given(self):
        said = b'native_fallback pc=1\nThe disc of this game is damaged.\n{"other":1}\n'
        with tempfile.TemporaryDirectory(prefix='saturn-window-') as name:
            exe = Path(name) / 'game.exe'
            exe.write_bytes(b'authored')
            with mock.patch.object(saturn_conversion.subprocess, 'run', return_value=subprocess.CompletedProcess([], 1, b'', said)):
                with self.assertRaisesRegex(ConversionError, r'\(exit 1\)\. It said: The disc of this game is damaged\.$'):
                    saturn_conversion.window_check(exe, Path(name) / 'window')
        source = (Path(__file__).resolve().parents[1] / 'native/saturn_machine/saturn_game.c').read_text(encoding='utf-8')
        self.assertRegex(source, r'if \(!getenv\("RETRORECOMP_HOST_TEST_FRAMES"\)\)[^\n]*\n\s*SDL_ShowSimpleMessageBox')
        self.assertEqual(source.count('SDL_ShowSimpleMessageBox'), 1)

    def test_another_picture_a_refused_state_or_a_stop_there_refuses_the_game(self):
        for second, code in (({'after': 'bb'}, 0), ({'loaded': 0}, 0), ({}, 1)):
            with self.subTest(second, code=code), self.assertRaisesRegex(ConversionError, 'second process'):
                self.check(second, code)


class RouteTests(unittest.TestCase):
    def test_a_check_plays_at_least_the_whole_route_of_the_preparation(self):
        self.assertEqual([saturn_conversion.route_frames(asked) for asked in (None, 600, 3600, 6400, 9000, 90000)], [6400, 6400, 6400, 6400, 9000, 20000])

    def test_a_game_known_not_to_be_playable_is_refused_by_name_before_anything_is_built(self):
        with tempfile.TemporaryDirectory() as folder:
            for product, said in (('T-11111', 'This game cannot be converted yet'), ('MK-81079', 'needs your own BIOS'), ('MK-81067', 'needs your own BIOS')):
                with (self.subTest(product), mock.patch.dict(saturn_conversion.NOT_PLAYABLE, {'T-11111': 'This game cannot be converted yet.'}),
                      self.assertRaisesRegex(ConversionError, said)):
                    saturn_conversion.convert(write_disc(Path(folder), product, header(product=product)))

    def test_a_file_the_build_left_out_is_named(self):
        """The engine's build says « Unentered native image » and goes on: the player's log must say which file it is, for this pass only."""
        from retrorecomp import saturn_files
        pieces = [saturn_files.Placement(name, 0x00200000, bytes([n]) * 16, 'linked', 9) for n, name in enumerate(('STAGE1.BIN;1', 'STAGE2.BIN;1', 'STAGE3.BIN;1'))]
        said = [f'Unentered native image: {saturn_title.file_symbol(item)}\n'.encode() for item in pieces]
        with tempfile.TemporaryDirectory() as folder:
            log = Path(folder) / 'build.log'
            self.assertEqual(saturn_build.files_not_compiled(log, 0, pieces), [])
            log.write_bytes(said[0] + b'Unentered native image: span_06010000\n')
            before = log.stat().st_size
            self.assertEqual(saturn_build.files_not_compiled(log, 0, pieces), ['STAGE1.BIN;1'])
            log.write_bytes(log.read_bytes() + said[2])
            self.assertEqual(saturn_build.files_not_compiled(log, before, pieces), ['STAGE3.BIN;1'])
            log.write_bytes(said[1])                                                                # the log started again
            self.assertEqual(saturn_build.files_not_compiled(log, before, pieces), ['STAGE2.BIN;1'])

    def test_a_processor_the_route_never_starts_is_not_shown_as_interpreted(self):
        self.assertEqual((saturn_conversion._percent(3, 1), saturn_conversion._percent(0, 0)), ('75.00 %', 'not used (0 instructions)'))


class PassesTests(unittest.TestCase):
    @staticmethod
    def _row(native, interpreted, sub_native=0, sub_interpreted=0):
        return {'native_entries': native, 'interpreted_opcodes': interpreted, 'sub_native_entries': sub_native, 'sub_interpreted_opcodes': sub_interpreted}

    def test_a_game_still_found_layer_by_layer_gets_more_passes_and_no_other(self):
        more, good, poor = saturn_conversion.another_pass, self._row(995, 5), self._row(80, 20)
        self.assertTrue(more([poor], 3))
        self.assertTrue(more([good], 3))                                    # the usual passes are always made
        self.assertFalse(more([poor, poor, good], 3))
        self.assertTrue(more([poor, poor, self._row(85, 15)], 3))
        self.assertTrue(more([good, self._row(995, 5, 20, 80), self._row(995, 5, 30, 70)], 3))      # the slave SH-2 counts as well
        self.assertFalse(more([poor] * saturn_conversion.MORE_PASSES, 3))
        self.assertFalse(more([poor], 1))                                   # a caller that asks for one pass gets one

    def test_a_pass_that_brings_nothing_is_the_last_but_never_before_the_usual_ones(self):
        def passes(*shares):                                                # how many are made of a game whose passes give these shares
            rows = [self._row(round(100 * master), round(10000 - 100 * master), round(100 * slave), round(10000 - 100 * slave)) for master, slave in shares]
            return next(count for count in range(1, len(rows) + 1) if count == len(rows) or not saturn_conversion.another_pass(rows[:count], 3))
        flat = (85.54, 100)
        self.assertEqual(passes((72.76, 11.12), (85.48, 98.77), flat, flat, flat, flat, flat), 4)       # Radiant Silvergun: seven before
        self.assertEqual(passes((59.06, 100), (72.39, 29.70), (79.73, 99.99), (99.94, 100), (99.94, 100)), 4)       # Sonic R needs its fourth
        # The first SH-2 gained nothing in passes 2 and 3 but the second one did, and pass 4 gave the first one its share.
        self.assertEqual(passes((88.52, 1.86), (88.22, 2.90), (88.06, 100), (93.45, 100), (93.45, 100)), 5)
        self.assertEqual(passes((80, 100), (80, 100), (80, 100), (99, 100)), 3)
        # Whoever asks for more passes (`--passes 7`, the Options) gets them all, whatever they bring.
        self.assertTrue(all(saturn_conversion.another_pass([self._row(80, 20)] * made, 7) for made in range(1, 7)))
        self.assertFalse(saturn_conversion.another_pass([self._row(80, 20)] * 7, 7))


class LearningTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='saturn-conversion-'))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.identity = saturn.read_input(write_disc(self.root, 'disc', header())).identity

    def test_restarts_without_an_entry_become_declared_entries_of_their_module(self):
        first = self.identity.header.first_read_address
        roots = saturn_title.discovered_roots(self.identity, [first + 0x10, first + 0x10, 0x20000200, 0x06001200, 0x06002f1c, first + 1,
                                                             0x00200400, 0x07000000])
        # Once each; an odd address is never an entry; the cache-through mirror is the same code; the IP runs once (never a module
        # that must compile); outside every module: nothing.
        self.assertEqual(roots, [0x200, 0x00200400, 0x06001200, first + 0x10])
        modules = {module['symbol']: module for module in saturn_title.modules(self.identity, roots)}
        self.assertEqual(modules['game_first_read']['roots'], [first + 0x10])
        self.assertEqual(modules['saturn_bios']['roots'], [0x200])
        self.assertEqual(modules['saturn_rom_services_late']['roots'], [0x06001200])
        self.assertEqual(modules['game_low']['roots'], [0x00200400])

    def test_declared_entries_and_the_sound_program_reach_the_title(self):
        manifest = saturn_title.manifest(self.identity, roots=[0x06004100, 0x06004000], sound_ranges=[{'address': 0x1000, 'size': 0x9000}])
        modules = {module['symbol']: module for module in manifest['prepare']['function_modules']}
        self.assertEqual(modules['game_first_read']['roots'], [0x06004000, 0x06004100])
        self.assertNotIn('roots', modules['game_low'])
        self.assertEqual(manifest['prepare']['sound_ranges'], [{'address': 0x1000, 'size': 0x9000}])

    def _row(self, target, reason='module-mismatch', field=77, hits=1, processor='master-sh2'):
        return {'processor': processor, 'target': target, 'reason': reason, 'first_field': field, 'hits': hits}

    def test_code_met_other_than_the_modules_becomes_a_span_with_a_later_capture(self):
        high = next(r for r in saturn_title.regions(self.identity) if r['symbol'] == 'game_high')
        page = high['base'] + 0x40000
        rows = [self._row(page + 0x4e0, hits=1723, field=77), self._row(page + 0x20, field=78), self._row(page + 0x2000 + 0x4d4, field=81),
                self._row(page + 0x1000 + 0x10, reason='no-entry'), self._row(0x06000400), self._row(page + 0x80001, field=5)]
        spans = saturn_title.learn_overlays(self.identity, rows)
        # Pages one apart are joined (the empty page between them included); a no-entry restart, the services and an odd place are not
        # spans; the capture is the earliest place, a few fields after the release run first met it.
        self.assertEqual(spans, [{'base': page, 'size': 0x3000, 'captures': [{'entry': page + 0x4e0, 'after_field': 77 + saturn_title.CAPTURE_LAG}]}])
        # A span that still misses next pass gains one more capture; one that does not keeps what it has.
        again = saturn_title.learn_overlays(self.identity, [self._row(page + 0x2000 + 0x4d4, field=300)], spans)
        self.assertEqual(again[0]['captures'][1], {'entry': page + 0x24d4, 'after_field': 300 + saturn_title.CAPTURE_LAG})
        self.assertEqual(saturn_title.learn_overlays(self.identity, [], again), again)

    def test_a_span_is_cut_out_of_its_module_and_given_its_own_and_its_captures(self):
        high = next(r for r in saturn_title.regions(self.identity) if r['symbol'] == 'game_high')
        page = high['base'] + 0x40000
        spans = [{'base': page, 'size': 0x4000, 'captures': [{'entry': page + 0x4e0, 'after_field': 85}]}]
        modules = saturn_title.modules(self.identity, [page + 0x20, high['base'] + 0x10], spans)
        cut = [m for m in modules if m['symbol'].startswith(('game_high', 'span_'))]
        self.assertEqual([(m['symbol'], m['source'], m['base'], m['size']) for m in cut], [
            (f'game_high_{high["base"]:08x}', 'high_ram', high['base'], 0x40000),
            (f'span_{page:08x}', 'high_ram', page, 0x4000),
            (f'span_{page:08x}_at_{page + 0x4e0:08x}_f85', 'capture', page, 0x4000),
            (f'game_high_{page + 0x4000:08x}', 'high_ram', page + 0x4000, high['base'] + high['size'] - page - 0x4000)])
        self.assertEqual([m['offset'] for m in cut if m['source'] == 'high_ram'],
                         [high['offset'], high['offset'] + 0x40000, high['offset'] + 0x44000])
        self.assertEqual(cut[0]['roots'], [high['base'] + 0x10])
        self.assertEqual(cut[1]['roots'], [page + 0x20])                    # an entry goes to every module over its place
        self.assertEqual(cut[2]['roots'], [page + 0x20, page + 0x4e0])      # and a capture's own entry is one
        self.assertEqual((cut[2]['entry'], cut[2]['after_field']), (page + 0x4e0, 85))
        self.assertNotIn('roots', cut[3])
        # Every module a span made may be left out when the run never called into it; the regions it did not touch stay whole and may not.
        self.assertTrue(all(m['cut'] for m in cut))
        self.assertNotIn('cut', next(m for m in modules if m['symbol'] == 'game_low'))

    def test_a_span_grows_out_of_the_code_the_preparation_ran_across_its_edges(self):
        high = next(r for r in saturn_title.regions(self.identity) if r['symbol'] == 'game_high')
        page = high['base'] + 0x40000
        # One executed run crosses the page's start, two joined runs its end, one stops right on it; the last one leaves the region.
        executed = [(page - 0x4c, page + 0xac), (page + 0xf00, page + 0x1010), (page + 0x1010, page + 0x1040), (page + 0x800, page + 0x900)]
        spans = saturn_title.learn_overlays(self.identity, [self._row(page + 0x20)], (), executed)
        self.assertEqual((spans[0]['base'], spans[0]['size']), (page - 0x4c, 0x1040 + 0x4c))
        end = high['base'] + high['size']
        spans = saturn_title.learn_overlays(self.identity, [self._row(end - 0x20)], (), [(end - 0x1010, end + 0x40)])
        self.assertEqual((spans[0]['base'], spans[0]['size']), (end - 0x1010, 0x1010))   # never past its region

    def test_a_span_in_the_first_file_cuts_it_from_the_file_itself(self):
        first = next(r for r in saturn_title.regions(self.identity) if r['symbol'] == 'game_first_read')
        spans = saturn_title.learn_overlays(self.identity, [self._row(first['base'] + 0x250, reason='code-write', field=627,
                                                                      processor='slave-sh2')])
        self.assertEqual(spans[0]['base'], first['base'])
        self.assertEqual(spans[0]['size'], min(0x1000, first['size']))   # never past the file
        modules = [m for m in saturn_title.modules(self.identity, (), spans) if m['source'] in ('first_read', 'capture')]
        self.assertEqual(modules[0], {'symbol': f'span_{first["base"]:08x}', 'source': 'first_read', 'offset': 0,
                                      'size': spans[0]['size'], 'base': first['base'], 'cut': True})

    def test_a_program_loaded_over_the_first_file_becomes_a_module_of_its_own(self):
        base, first = 0x06004000, bytes(0x4000)
        ram = bytearray(0x100000)
        for at in range(0, 0x1000, 2):                                  # 4 KiB of other code over the file's
            ram[0x4000 + at:0x4002 + at] = (0xE000 | at >> 1).to_bytes(2, 'big')
        evidence = {'ram_words': [[f'{base + at:08x}', f'{0xE000 | at >> 1:04x}'] for at in range(0, 0x1000, 2)] + [['06004000', '0009']]}
        with tempfile.TemporaryDirectory() as folder:
            inputs = Path(folder) / 'build' / 'native-inputs'
            inputs.mkdir(parents=True)
            (inputs / 'execution.json').write_text(json.dumps(evidence), encoding='utf-8')
            (inputs / 'high.ram').write_bytes(ram)
            found = saturn_build.replaced_first_file(Path(folder), base, first, [0x06004010, 0x06006000])
            self.assertEqual(found, [0x06004010])                       # only where the run executed the end image's word
            self.assertIsNone(saturn_build.replaced_first_file(Path(folder), base, bytes(ram[0x4000:0x8000]), [0x06004010]))
        modules = saturn_title.modules(self.identity, [0x06004010], replaced=found)
        self.assertEqual([m for m in modules if m['symbol'] == 'game_first_read_end'],
                         [{'symbol': 'game_first_read_end', 'source': 'high_ram', 'base': self.identity.header.first_read_address,
                           'offset': self.identity.header.first_read_address - 0x06000000,
                           'size': self.identity.header.first_read_bytes or self.identity.first_file.size, 'cut': True, 'roots': [0x06004010]}])
        self.assertNotIn('game_first_read_end', [m['symbol'] for m in saturn_title.modules(self.identity)])

    def test_a_processor_that_is_native_but_for_a_few_places_asks_for_no_capture(self):
        rows = [{'processor': name, 'target': 0x06044CEA, 'reason': 'module-mismatch', 'first_field': 8, 'hits': 2}
                for name in (saturn_conversion.MASTER, saturn_conversion.SLAVE)]
        shares = {saturn_conversion.MASTER: {'native': 999_900, 'interpreted': 100}, saturn_conversion.SLAVE: {'native': 900, 'interpreted': 100}}
        self.assertEqual(saturn_conversion.worth_a_capture({'shares': shares, 'rows': rows}), rows[1:])

    def test_the_play_route_is_one_the_runner_takes_and_ends_inside_the_run(self):
        pulses = [(int(a), int(b), int(c, 16)) for a, b, c in (pulse.split(':') for pulse in saturn_title.play_route())]
        self.assertLessEqual(len(pulses), 32)                           # the runner's own limit, in order, never two at once
        self.assertTrue(all(first + fields <= after for (first, fields, _), (after, _, _) in zip(pulses, pulses[1:])))
        self.assertLessEqual(pulses[-1][0] + pulses[-1][1], saturn_title.PREPARE_FRAMES)
        self.assertEqual(saturn_conversion.CHECK_FRAMES, saturn_title.PREPARE_FRAMES)
        starts = [first for first, _, mask in pulses if mask & saturn_title.START]
        self.assertLess(max(starts), min(first for first, _, mask in pulses if not mask & saturn_title.START))
        self.assertTrue(all(not mask & 7 for _, _, mask in pulses))     # the runner refuses the three bits no button has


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

    def test_the_release_check_reads_the_report(self):
        """Its level, the native code against the interpreter along the route, the delivered file, the quick state in a second process."""
        from tools.release_check import check_report

        def problems(match=True, **more):
            row = {**saturn_conversion.check_row('final', 1800, self._probe()), 'reference_match': match}
            report = {'tool': 'Retro-Recomp', 'version': 'test', 'created_utc': '2026-12-29T00:00:00+00:00', 'scan_level': 'standard',
                      'system': {'id': 'saturn', 'name': 'Sega Saturn', 'status': 'experimental'}, 'target': 'windows-x64', 'rom': {'sha256': 'ab' * 32},
                      'saturn_checks': {}, 'final_checks': [row], 'audio_cpu': 'm68000', 'native_validation': {'passed': True, 'packed_reference_match': True},
                      'game_states': {'supported': True, 'validation': {'fresh_process_match': True}}, **more}
            return check_report(with_schema_v2(report), 'saturn', 'standard', 1000, require_packed=True, require_states=True)['problems']
        self.assertEqual(problems(), [])
        self.assertTrue(problems(match=False))
        self.assertTrue(problems(scan_level=None))
        self.assertTrue(problems(game_states={'supported': True, 'validation': {'fresh_process_match': False}}))
        self.assertTrue(saturn_conversion.check_row('final', 1800, self._probe())['reference_match'])
        self.assertFalse(saturn_conversion.check_row('final', 1800, {**self._probe(), 'checked': {}})['reference_match'])

    def test_a_match_says_how_much_was_compared(self):
        """« match » never stands alone: the common report gives each processor's share, and whose digests those are."""
        held = {'master-sh2': {'stretches': 4, 'instructions': 45, 'different': 0, 'left_out': 1, 'places': 7}}
        row = saturn_conversion.check_row('final', 1800, {**self._probe(), 'checked': held})
        checks = row['checks']
        self.assertFalse(checks['whole_route'])
        self.assertEqual(checks['processors']['master-sh2'],
                         {'native_instructions': 900, 'compared_instructions': 45, 'compared_percent': 5.0, 'different': 0, 'left_out': 1})
        self.assertEqual(checks['processors']['slave-sh2']['compared_instructions'], 0)      # nothing compared is said, not left out
        self.assertIsNone(checks['processors']['sound-m68000']['compared_percent'])          # no native code there
        words = saturn_conversion.compared_in_words(checks)
        self.assertIn('not the whole route', words)
        self.assertIn('main SH-2 5 %, second SH-2 0 %', words)
        document = read_report(with_schema_v2({
            'tool': 'Retro-Recomp', 'version': 'test', 'created_utc': '2026-12-29T00:00:00+00:00', 'target': 'windows-x64', 'rom': {'sha256': 'ab' * 32},
            'system': {'id': 'saturn', 'name': 'Sega Saturn', 'status': 'experimental'}, 'saturn_checks': {}, 'final_checks': [row], 'audio_cpu': 'm68000',
            'native_validation': {'passed': True, 'claim': words}}))
        fidelity = document['validation']['cpu_fidelity']
        self.assertEqual((fidelity['scenarios'][0]['match'], fidelity['scenarios'][0]['checks']), (True, checks))
        self.assertIn('not compared with the interpreter', fidelity['scenarios'][0]['hashes_from'])
        self.assertEqual(fidelity['claim'], words)

    def test_a_game_that_never_leaves_its_boot_is_refused(self):
        # PowerSlave on this engine: the master SH-2 runs native code for 1,800 frames but serves no interrupt (black screen, silence).
        stalled = RUN.replace('interrupts=1', 'interrupts=0')
        with self.assertRaisesRegex(saturn_build.ConversionError, 'never left its boot'):
            saturn_build.read_run(stalled, 0, Path('check.log'))
        with self.assertRaisesRegex(saturn_build.ConversionError, 'stopped in its check run'):
            saturn_build.read_run(RUN, 3, Path('check.log'))

    def test_native_code_that_differs_from_the_interpreter_refuses_the_conversion(self):
        self.assertEqual(saturn_build.read_run(RUN, 0, Path('check.log'))['checked']['master-sh2'],
                         {'stretches': 40, 'instructions': 9000, 'different': 0, 'left_out': 1, 'places': 700, 'timed_stretches': 30, 'clocks': 8000})
        self.assertEqual(saturn_build.read_run(RUN, 0, Path('check.log'))['checked']['sound-m68000'],
                         {'stretches': 70, 'instructions': 70, 'different': 0, 'left_out': 2, 'places': 50, 'other_cycles': 3})
        with self.assertRaisesRegex(saturn_build.ConversionError, 'does not do what the interpreter does'):
            saturn_build.read_run(RUN.replace('instructions=70 different=0', 'instructions=70 different=1'), 0, Path('check.log'))
        with self.assertRaisesRegex(saturn_build.ConversionError, 'was not compared'):      # the sound processor's alone is no comparison of the game
            saturn_build.read_run(RUN.replace('stretches=40 instructions=9000', 'stretches=0 instructions=0'), 0, Path('check.log'))
        wrong = RUN.replace('instructions=9000 different=0', 'instructions=9000 different=2') + 'native_check_difference processor=master-sh2 field=19 what="MACL"\n'
        with self.assertRaisesRegex(saturn_build.ConversionError, 'what="MACL"'):
            saturn_build.read_run(wrong, 0, Path('check.log'))
        with self.assertRaisesRegex(saturn_build.ConversionError, 'not compared'):
            saturn_build.read_run(RUN.replace('stretches=40', 'stretches=0'), 0, Path('check.log'))

    def test_a_capture_the_preparation_never_reached_is_named(self):
        project = Path(tempfile.mkdtemp(prefix='saturn-capture-'))
        self.addCleanup(shutil.rmtree, project, ignore_errors=True)
        inputs = project / 'build' / 'native-inputs'
        inputs.mkdir(parents=True)
        self.assertEqual(saturn_build.captures_not_reached(project), set())
        (inputs / 'prepare-images.log').write_text('frames=3600\nDeclared code entry 060604e0 was not reached\n', encoding='utf-8')
        (inputs / 'prepare.log').write_text('Declared code entry 0600f250 was not reached\n', encoding='utf-8')
        self.assertEqual(saturn_build.captures_not_reached(project), {0x060604e0, 0x0600f250})
        self.assertEqual(saturn_build.CaptureNotReached({0x0600f250}).entries, [0x0600f250])

    def test_a_game_that_stays_black_or_still_is_said(self):
        """As Radiant Silvergun on 25 December 2026: the firmware's logo moves, then nothing is ever drawn, and the conversion called it ready."""
        from PIL import Image
        from retrorecomp import route_verdict
        logo, frames = saturn_title.FIRMWARE_FIELDS, saturn_title.FIRMWARE_FIELDS + 4000
        black, moving, title = (lambda field: 0), (lambda field: 1 + field // 16 % 200), (lambda field: 7)
        cases = {'black': (black, logo, 'black'), 'the last pictures stay': (lambda field: moving(field) if field < logo + 200 else 7, logo, 'still'),
                 'a title that never moves': (title, logo, 'still'), 'a game that moves': (moving, logo, None),
                 'a game that starts directly': (moving, 0, None), 'nothing the engine can draw at first': (None, logo, None)}
        for name, (game, first, kind) in cases.items():
            with self.subTest(name):
                folder = Path(tempfile.mkdtemp(prefix='saturn-pictures-'))
                self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
                for field in range(16, frames + 1, 16):
                    if game is None and field < logo + 1000:
                        continue                    # refused by the engine: the runner writes no picture
                    level = moving(field) if field < logo else (game or moving)(field)
                    Image.new('RGB', (8, 4), (level, 0, 0)).save(folder / f'frame-{field:06}.png')
                row = saturn_conversion.check_row('final', frames, {**self._probe(), 'liveness': saturn_build.liveness(folder, first, frames)})
                self.assertEqual((route_verdict.verdict({'final_checks': [row]}) or {}).get('kind'), kind)

    def test_a_game_black_from_end_to_end_is_refused(self):
        """The rule of the Amiga, the Atari ST, the Nintendo 64 and the X68000; one lit picture is enough to be only warned about."""
        from PIL import Image
        from retrorecomp import route_verdict
        logo = saturn_title.FIRMWARE_FIELDS
        cases = {'black after the firmware logo': (lambda field: field < logo, logo, 0, 'refused'), 'black from the start': (lambda field: False, 0, 0, 'refused'),
                 'one lit picture': (lambda field: field == logo + 12, logo, 0, 'black'), 'still, never black': (lambda field: True, logo, 0, 'still'),
                 'a direct start, its first picture alone is lit': (lambda field: field == 16, 0, 0, 'black'),
                 'black, but some pictures the engine could not draw': (lambda field: field < logo, logo, 40, 'black')}
        for name, (lit, first, not_drawn, said) in cases.items():
            with self.subTest(name):
                folder = Path(tempfile.mkdtemp(prefix='saturn-pictures-'))
                self.addCleanup(shutil.rmtree, folder, ignore_errors=True)
                for field in range(16, logo + 1000 - 16 * not_drawn, 16):       # a picture not drawn has no file
                    Image.new('RGB', (8, 4), (9 if lit(field) else 0, 0, 0)).save(folder / f'frame-{field:06}.png')
                seen = saturn_build.liveness(folder, first, logo + 1000)
                if said == 'refused':
                    with self.assertRaisesRegex(saturn_build.ConversionError, 'Sega Saturn validation did not produce a usable picture'):
                        saturn_conversion.require_a_picture(seen, not_drawn)
                else:
                    saturn_conversion.require_a_picture(seen, not_drawn)
                    row = saturn_conversion.check_row('final', logo + 1000, {**self._probe(), 'liveness': seen})
                    self.assertEqual(route_verdict.verdict({'final_checks': [row]})['kind'], said)
        saturn_conversion.require_a_picture(saturn_build.liveness(folder, logo, 300), 0)       # a run that never left the firmware

    def _probe(self):
        return {**saturn_build.read_run(RUN, 0, Path('check.log')), 'liveness': {}, 'seen': 'ab' * 32, 'heard': 'cd' * 32}

if __name__ == '__main__':
    unittest.main()
