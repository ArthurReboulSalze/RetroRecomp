"""A Mega-CD export gets its receipt from the real batch and reads as current with the same request. The disc, the BIOS and the program are made up: no game, no
console BIOS, no engine, no compiler."""
from __future__ import annotations

import json
import shutil
from pathlib import Path
from unittest import mock

from retrorecomp import megacd_conversion
from retrorecomp.batch import convert_batch, identify
from retrorecomp.delivery_evidence import DeliveredFile
from retrorecomp.library import file_sha256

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
                            ('retrorecomp.disc_pack.write', None), ('retrorecomp.megacd_player.prepare', {'artwork': {}, 'windows_metadata': {}}),
                            ('retrorecomp.megacd_player.build', None), ('retrorecomp.packing.refuse_compression', None),
                            ('retrorecomp.megacd_conversion.state_check', {'supported': True}), ('retrorecomp.megacd_conversion.backup_check', {'supported': True})):
            mocked = mock.patch(name, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)
        real = megacd_conversion.convert

        def convert(profile, path, **options):
            self.conversions += 1
            return real(path, **options)
        for name, value in (('retrorecomp.megacd_conversion._run', self.run_machine), ('retrorecomp.megacd_player.with_disc', self.with_disc), ('retrorecomp.disc_pack.write', self.pack),
                            ('retrorecomp.delivery_evidence.deliver_packed', self.deliver), ('retrorecomp.systems.mega_cd.MegaCdProfile.convert', convert)):
            mocked = mock.patch(name, value)
            mocked.start()
            self.addCleanup(mocked.stop)
        mocked = mock.patch('retrorecomp.paths.ROOT', self.root)
        mocked.start()
        self.addCleanup(mocked.stop)

    def pack(self, discs, output):
        Path(output).write_bytes(b'a made-up pack')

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


del Discs
