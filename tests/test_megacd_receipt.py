"""A Mega-CD export gets its receipt from the real batch and reads as current with the same request. The disc, the BIOS and the program are made up: no game, no
console BIOS, no engine, no compiler."""
from __future__ import annotations

import json
import shutil
import struct
import threading
import time
from pathlib import Path
from unittest import mock

from retrorecomp import megacd_conversion
from retrorecomp.batch import convert_batch, identify
from retrorecomp.delivery_evidence import DeliveredFile
from retrorecomp.disc_pack import Pack
from retrorecomp.feedback import Observation, encode, stage
from retrorecomp.library import file_sha256
from retrorecomp.systems import get_profile

try:
    from test_megacd import Discs
except ImportError:                     # run as tests.test_megacd_receipt
    from tests.test_megacd import Discs

FRAMES = 7200


class ReceiptTests(Discs):
    def setUp(self):
        super().setUp()
        self.root = self.root.resolve()
        self.conversions = 0
        self.output = self.root / 'Games'
        self.disc_path = self.disc()
        self.bios_path, known = self.bios('us')
        found = self.known(known)
        found.start()
        self.addCleanup(found.stop)
        for name, value in (('retrorecomp.publishing.compact_executable', None), ('retrorecomp.paths.load_preferences', {}), ('retrorecomp.cover_settings.load_settings', {}),
                            ('retrorecomp.systems.mega_cd.MegaCdProfile.available', True), ('retrorecomp.batch._prepare_shared', None),
                            ('retrorecomp.library.library_root', self.root / 'bank'), ('retrorecomp.megacd_engine.checkout', self.root / 'engine'),
                            ('retrorecomp.megacd_build.reference', (self.root / 'reference', self.root / 'generator')),
                            ('retrorecomp.megacd_build.native', (self.root / 'native', {'observed': 1, 'native': 1, 'interpreter': 0, 'z80_steps': 1})),
                            ('retrorecomp.disc_pack.write_for_game', None), ('retrorecomp.megacd_player.prepare', {'artwork': {}, 'windows_metadata': {}}),
                            ('retrorecomp.megacd_player.build', None), ('retrorecomp.packing.refuse_compression', None),
                            ('retrorecomp.megacd_conversion.state_check', {'supported': True}), ('retrorecomp.megacd_conversion.backup_check', {'supported': True})):
            mocked = mock.patch(name, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)
        real = megacd_conversion.convert

        def convert(profile, path, **options):
            self.conversions += 1
            return real(path, **options)
        for name, value in (('retrorecomp.megacd_conversion._run', self.run_machine), ('retrorecomp.megacd_player.with_disc', self.with_disc), ('retrorecomp.disc_pack.write_for_game', self.pack),
                            ('retrorecomp.delivery_evidence.deliver_packed', self.deliver), ('retrorecomp.systems.mega_cd.MegaCdProfile.convert', convert)):
            mocked = mock.patch(name, value)
            mocked.start()
            self.addCleanup(mocked.stop)
        mocked = mock.patch('retrorecomp.paths.ROOT', self.root)
        mocked.start()
        self.addCleanup(mocked.stop)

    def pack(self, discs, output, emit):
        Path(output).write_bytes(b'a made-up pack')
        return Pack(0, 14, '', ())

    def with_disc(self, program, pack, output):
        output.parent.mkdir(parents=True, exist_ok=True)
        output.write_bytes(b'a made-up program and its disc')
        return output

    def deliver(self, executable, packed, label, emit):
        shutil.copy2(executable, packed)
        return DeliveredFile(packed, None, file_sha256(packed), label=label, emit=emit)

    def run_machine(self, command, report, label):
        """What a probe or a game answers: files where the command says, and a run whose every frame moves."""
        options = dict(zip(map(str, command[1:]), command[2:]))
        if '--observe' in options:
            Path(options['--observe']).write_bytes(bytes(28))
            Path(options['--observe-z80']).write_text(json.dumps({'rom': [], 'ram': [], 'truncated': 0}), encoding='ascii')
        if '--trace' in options:
            game = '(game)' in label
            lines = ['frame,machine,image,sound,samples,swing'] if game else []
            lines += [f'{n},{n:016x},{n:016x},{n:016x},1470,900' if game else f'{n} {n:016x}' for n in range(1, int(options['--frames']) + 1)]
            Path(options['--trace']).write_text('\n'.join(lines) + '\n', encoding='ascii')
        return {'frames': int(options['--frames']), 'native': [9, 9, 9], 'interpreted': [0, 0, 0], 'moving_pictures': 9, 'nonzero_samples': 9, 'open_bus': [0, 0], 'address_errors': [0, 0],
                'cdda_faults': 0, 'unknown_command': 0, 'pcm_hash': '1', 'backup_written': False, 'backup_hash': '2', 'backup_start_hash': '2', 'fault': ''}

    def batch(self, **options):
        log = []
        item = identify(self.disc_path, 'megacd')
        self.assertEqual((item.system, item.error), ('megacd', ''))
        result = convert_batch([item], self.output, emit=log.append, use_cover=False, megacd_bios=str(self.root), **options)['games'][0]
        self.assertNotEqual(result['status'], 'error', '\n'.join(map(str, log[-6:])) + str(result.get('error')))
        return result

    def test_the_same_request_is_current_and_another_one_converts_again(self):
        first = self.batch()
        self.assertEqual(first['status'], 'success')
        report = json.loads(Path(first['report']).read_text(encoding='utf-8'))
        self.assertEqual(report['export_receipt']['schema'], 3)
        self.assertEqual(len(report['runtime_feedback']['fingerprint']), 64)
        self.assertEqual(report['runtime_feedback']['identity'], report['rom']['sha256'])
        self.assertEqual(self.batch()['status'], 'current')
        self.assertEqual(self.conversions, 1)
        self.assertEqual(self.batch(frames=1200)['status'], 'success')
        self.assertEqual(self.batch(frames=1200)['status'], 'current')
        self.assertEqual(self.conversions, 2)

    def test_a_new_hint_converts_again_and_reaches_the_native_build(self):
        first = self.batch()
        identity = json.loads(Path(first['report']).read_text(encoding='utf-8'))['rom']['sha256']
        kept = Path(first['executable']).parent / 'datas/fallbacks' / f'megacd-{identity}.rrfb'
        kept.parent.mkdir(parents=True)
        kept.write_bytes(encode([Observation(6, 0xFF1000, 1 << 24, bytes.fromhex('4e71')), Observation(7, 0x100, 2 << 24, bytes(4))], 'megacd', identity))
        second = self.batch()
        self.assertEqual(second['status'], 'success')
        self.assertTrue(json.loads(Path(second['report']).read_text(encoding='utf-8'))['runtime_feedback']['used'])
        self.assertEqual(self.batch()['status'], 'current')

    def test_the_routes_run_side_by_side_and_give_the_serial_report(self):
        """Two routes wait for each other in each of the three series (a serial loop would break the barrier), and the first route is the last to end: the observations and the
        report are those of the serial conversion."""
        serial, built = None, []
        for workers in (1, 2):
            barrier, ended, real = threading.Barrier(2), [], self.run_machine

            def run(command, report, label, barrier=barrier, ended=ended, real=real, workers=workers):
                options = dict(zip(map(str, command[1:]), command[2:]))
                result = real(command, report, label)
                series = label.partition('(')[2]
                if workers == 2 and '--trace' in options:
                    barrier.wait(30)
                    if label.startswith('attract'):
                        while series not in ended:
                            time.sleep(0.01)
                    ended.append(series)
                if '--observe' in options:
                    Path(options['--observe']).write_bytes(struct.pack('<BBHI10H', 0, 1, 0, 0x1000 if label.startswith('attract') else 0x2000, *range(10)))
                return result

            def native(source, project, video, generator, observed, z80_seen, emit, gun=None):
                built.append(Path(observed).read_bytes())
                return self.root / 'native', {'observed': 2, 'native': 2, 'interpreter': 0, 'z80_steps': 0}
            with mock.patch('retrorecomp.core_budget.workers', return_value=workers), mock.patch('retrorecomp.megacd_conversion._run', run),                     mock.patch('retrorecomp.megacd_build.native', native):
                report = json.loads(Path(self.batch(frames=1200 * workers)['report']).read_text(encoding='utf-8'))
            found = [(row['name'], row['reference_match']) for row in report['final_checks']]
            self.assertEqual(found, serial or found)
            serial = found
            self.assertEqual(len(ended), 6 if workers == 2 else 0)
        self.assertEqual([name for name, _match in serial], ['attract', 'play'])
        self.assertEqual(len(built[0]), 56)
        self.assertEqual(built[0], built[1])

    def test_a_hint_says_where_and_one_that_is_not_ours_is_left_out(self):
        bios = bytes(range(256)) * 512
        good = [Observation(5, 0x200, 0, bytes([2])), Observation(6, 0xFF1000, 0, bytes.fromhex('4e71')), Observation(6, 0x6000, 1 << 24, bytes.fromhex('4eb900010000')),
                Observation(7, 0x38, 2 << 24, bytes.fromhex('c9000000'))]
        seen, z80 = megacd_conversion.hints(good, bios)
        rows = {struct.unpack('<BBHI10H', row)[:4]: struct.unpack('<BBHI10H', row)[4:] for row in seen}
        self.assertEqual(set(rows), {(0, 2, 0, 0x200), (0, 1, 0, 0xFF1000), (1, 3, 0, 0x6000)})
        self.assertEqual(rows[0, 2, 0, 0x200][:3], (0x0001, 0x0203, 0))             # read back from the player's BIOS: the record holds no byte of it
        self.assertEqual(z80['ram'], [{'address': 0x38, 'bytes': 'c9000000'}])
        bad = [Observation(5, 0x200, 1 << 24, bytes([2])), Observation(5, 0x1FFFE, 0, bytes([5])), Observation(5, 0x200, 0, bytes([9])), Observation(6, 0x1001, 0, bytes(2)),
               Observation(6, 0x1000, 3 << 24, bytes(2)), Observation(6, 0x1000, 0, bytes(3)), Observation(6, 0x1000, 5, bytes(2)), Observation(6, 1 << 24, 0, bytes(2)),
               Observation(7, 0x2000, 2 << 24, bytes(4)), Observation(7, 0x100, 0, bytes(4)), Observation(7, 0x100, 2 << 24, bytes(3))]
        self.assertEqual(megacd_conversion.hints(bad, bios), (set(), {'rom': [], 'ram': [], 'truncated': 0}))

    def test_the_games_recorder_takes_the_profiles_bound(self):
        """One session of Final Fight CD kept 12,295 places: the C default of 4,096 would lose two thirds of them."""
        stage(self.root, 'megacd', 'a' * 64, cmake=False)
        self.assertIn('#define RR_FEEDBACK_LIMIT 65536u', (self.root / 'runtime_feedback_config.h').read_text(encoding='ascii'))

    def test_without_the_feedback_record_the_export_has_no_receipt(self):
        """The positive control: what the report lacked until 3 December 2026."""
        real = megacd_conversion.write_report

        def without(path, report):
            return real(path, {key: value for key, value in report.items() if key != 'runtime_feedback'})
        with mock.patch('retrorecomp.megacd_conversion.write_report', without):
            report = json.loads(Path(self.batch()['report']).read_text(encoding='utf-8'))
        self.assertNotIn('export_receipt', report)
        self.assertEqual(self.batch()['status'], 'success')
        self.assertEqual(self.conversions, 2)

    def test_a_machine_whose_games_record_nothing_is_up_to_date_without_the_record(self):
        """Until 14 December 2026 the GBA, the MSX, the 32X and five others got no receipt: every batch converted their games again."""
        real = megacd_conversion.write_report

        def without(path, report):
            return real(path, {key: value for key, value in report.items() if key != 'runtime_feedback'})
        with mock.patch('retrorecomp.megacd_conversion.write_report', without), \
                mock.patch.object(type(get_profile('megacd')), 'records_play', False):
            self.assertEqual(self.batch()['status'], 'success')
            self.assertEqual(self.batch()['status'], 'current')
        self.assertEqual(self.conversions, 1)


del Discs
