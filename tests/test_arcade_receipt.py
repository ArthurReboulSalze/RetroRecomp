"""An arcade export written by arcade_conversion gets its receipt and reads as current with the same request. The program is made up: no ROM, no compiler."""
from pathlib import Path
import shutil
import sys
import tempfile
from types import SimpleNamespace
import unittest
import zipfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
from retrorecomp import arcade_conversion
from retrorecomp.batch import BatchItem, convert_batch
from retrorecomp.delivery_evidence import DeliveredFile
from retrorecomp.feedback import Observation, encode
from retrorecomp.library import file_sha256

import arcade_player_selftest as selftest

TRACE = 'frame,cpu,ram,image,pcm,samples\n' + ''.join(f'{n},{n:016x},{n:016x},{n:016x},{n:016x},1050\n' for n in range(1, 601))


class ArcadeReceiptTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name).resolve()
        self.rom = self.root / 'made_up.zip'
        with zipfile.ZipFile(self.rom, 'w') as archive:
            archive.writestr('made_up.bin', b'not a ROM')
        self.item = BatchItem(self.rom, 'Made up', 'sys16', file_sha256(self.rom), selected_system='sys16')
        self.output, self.conversions = self.root / 'Games', 0
        found = SimpleNamespace(set_name='made_up', title='Made up', sha256=self.item.sha256, board='none', metadata=lambda: {'name': 'made_up.zip', 'sha256': self.item.sha256, 'set': 'made_up'})
        self.machine = selftest.machine(read_set=lambda path: found, game=lambda found: selftest.GAME, refusal=lambda game: '', merge=lambda known, new: False,
                                        audio_model=lambda game: {}, video_model=lambda game: {})
        for name, value in (('retrorecomp.publishing.compact_executable', None), ('retrorecomp.paths.load_preferences', {}), ('retrorecomp.cover_settings.load_settings', {}),
                            ('retrorecomp.systems.sega_system16.SegaBoardProfile.available', True), ('retrorecomp.systems.sega_system16.SegaBoardProfile.read_rom', found),
                            ('retrorecomp.batch._prepare_shared', None), ('retrorecomp.library.library_root', self.root / 'bank'),
                            ('retrorecomp.arcade_conversion.library_root', self.root / 'bank'), ('retrorecomp.arcade_conversion.ROOT', None),
                            ('retrorecomp.arcade_conversion.write_game', {'analysis': {}, 'artwork': {}, 'windows_metadata': {}}),
                            ('retrorecomp.arcade_conversion.check_states', {}), ('retrorecomp.arcade_conversion.check_snapshots', {})):
            mocked = patch(name, self.root) if value is None and name.endswith('.ROOT') else patch(name, return_value=value)
            mocked.start()
            self.addCleanup(mocked.stop)
        for name, function in (('retrorecomp.arcade_conversion.build_game', self.build), ('retrorecomp.arcade_conversion.run_game', self.run_game),
                               ('retrorecomp.arcade_conversion.deliver_packed', self.deliver),
                               ('retrorecomp.systems.sega_system16.SegaSystem16Profile.convert', self.convert)):
            mocked = patch(name, side_effect=function)
            mocked.start()
            self.addCleanup(mocked.stop)

    def convert(self, path, **options):
        self.conversions += 1
        return arcade_conversion.convert(self.machine, path, **options)

    def build(self, project):
        executable = Path(project) / 'build/game.exe'
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_bytes(b'a made-up program')
        return executable

    def deliver(self, executable, packed, label, emit):
        shutil.copy2(executable, packed)
        return DeliveredFile(packed, None, file_sha256(packed), label=label, emit=emit)

    def run_game(self, executable, folder, name, frames, script, *extra, label, ends_at=None):
        folder.mkdir(parents=True, exist_ok=True)
        trace = folder / f'{name}.csv'
        trace.write_text(TRACE, encoding='ascii', newline='\n')
        native = 0 if '--reference' in extra else 9
        return {'trace': trace, 'processors': [{'role': 'main', 'name': 'none', 'native': native, 'interpreted': 9 - native}], 'nonuniform_frames': 600, 'nonzero_samples': 9, 'observed': {},
                'cpu_hash': '1', 'ram_hash': '2', 'image_hash': '3', 'pcm_hash': '4'}

    def run_batch(self, **options):
        log = []
        result = convert_batch([self.item], self.output, emit=log.append, use_cover=False, **options)['games'][0]
        self.assertNotEqual(result['status'], 'error', '\n'.join(map(str, log[-5:])))
        return result

    def test_the_same_request_is_current_and_a_new_hint_converts_again(self):
        first = self.run_batch()
        self.assertEqual(first['status'], 'success')
        self.assertEqual(self.run_batch()['status'], 'current')
        self.assertEqual(self.conversions, 1)
        self.assertEqual(self.run_batch(frames=7200)['status'], 'success')
        self.assertEqual(self.run_batch()['status'], 'success')             # back to the first request: it is another one again
        self.assertEqual(self.run_batch()['status'], 'current')
        kept = Path(first['executable']).parent / 'datas/fallbacks' / f'sys16-{self.item.sha256}.rrfb'
        kept.parent.mkdir(parents=True)
        kept.write_bytes(encode([Observation(15, 0x1234, 2, b'\x4e\x71')], 'sys16', self.item.sha256))
        self.assertEqual(self.run_batch()['status'], 'success')
        self.assertEqual(self.run_batch()['status'], 'current')


if __name__ == '__main__':
    unittest.main()
