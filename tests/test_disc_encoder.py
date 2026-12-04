"""The FLAC encoder of a disc pack's CD audio (retrorecomp/disc_encoder.py), without a compiler. What it encodes is decoded by a game's own reader in
tools/disc_pack_selftest.py."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp import disc_encoder, disc_pack, scummvm_build  # noqa: E402
from retrorecomp.core import ConversionError  # noqa: E402

# What stands for the encoder: it answers each block with its first half, and ends when a block starts with FF.
FAKE = """import struct, sys
out = sys.stdout.buffer
out.write(b'RRFLAC 1 test\\n'); out.flush()
while len(word := sys.stdin.buffer.read(4)) == 4:
    size = struct.unpack('<I', word)[0]
    if size >> 31: sys.stdin.buffer.read(4)
    data = sys.stdin.buffer.read(size & 0x7fffffff)
    if data[:1] == b'\\xff': break
    out.write(struct.pack('<I', len(data) // 2) + data[:len(data) // 2]); out.flush()
"""


class DiscEncoderTests(unittest.TestCase):
    def test_the_scummvm_runtime_and_the_encoder_are_the_same_revision(self):
        self.assertEqual((disc_encoder.FLAC_URL, disc_encoder.FLAC_REV), (scummvm_build.FLAC_URL, scummvm_build.FLAC_REV))

    def test_the_files_a_game_is_built_from_are_in_the_shared_group(self):
        from retrorecomp.compilation_inputs import manifest_names
        for system in ('cdi', 'megacd'):
            for name in (*(f'native/{file}' for file in disc_pack.FILES), disc_encoder.SOURCE.as_posix()):
                self.assertIn(name, manifest_names(system))

    def test_blocks_go_through_any_number_of_processes_and_a_stopped_one_is_an_error(self):
        import subprocess
        real = subprocess.Popen

        def start(command, **options):
            return real([sys.executable, '-c', FAKE], **options)
        blocks = [bytes([n]) * 200 for n in range(1, 40)]
        with mock.patch.object(disc_encoder, 'ensure_tool', return_value=Path('encoder')), mock.patch.object(disc_encoder.subprocess, 'Popen', start), \
                disc_encoder.Encoder(3) as encoder:
            from concurrent.futures import ThreadPoolExecutor
            with ThreadPoolExecutor(5) as pool:
                self.assertEqual(list(pool.map(encoder.sound, blocks)), [block[:100] for block in blocks])
            self.assertEqual(encoder.data(blocks[0], -150), blocks[0][:100])
            with self.assertRaises(ConversionError):
                for _ in range(4):
                    encoder.sound(b'\xff' * 200)

    def test_the_pack_keeps_a_frame_only_when_it_is_smaller(self):
        block = bytes(range(256)) * 73 + bytes(128)
        for frame, expected in ((block[:99], (disc_pack.FLAC, block[:99])), (block + b'x', (disc_pack.STORED, block))):
            self.assertEqual(disc_pack._block(block, 0, 0, SimpleNamespace(sound=lambda data: frame))[:2], expected)


if __name__ == '__main__':
    unittest.main()
