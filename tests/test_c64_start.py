"""Where a Commodore 64 disk's first program starts, without a ROM: the authored disks of tools/c64_start_selftest.py read back with the command they are started
by, and what a conversion says when nothing starts or when the player ends without a result. That the machine starts them is checked by that tool, with the player's
own ROMs."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest import mock

from retrorecomp import c64_conversion, c64_disk
from retrorecomp.core import ConversionError
from tools import c64_start_selftest as authored

HEADER = 'frame\tvideo\tpcm\tram\tdrive\tPC\tA\tX\tY\tSP\tP\n'


def trace(pictures) -> str:
    return HEADER + ''.join(f'{n + 1}\t{picture}\t0\t0\t0\tee5d\t0\t0\t0\t0\t0\n' for n, picture in enumerate(pictures))


class Folder(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='rr-c64-start-'))
        self.addCleanup(shutil.rmtree, self.folder, True)


class AuthoredDiskTest(Folder):
    def test_each_disk_is_read_with_its_first_program(self):
        for name, command in (('menu', 'load"menu",8,1'), ('input', 'load"menu",8,1'), ('basic', 'load"hello",8,1'), ('hidden', 'load"hidden",8,1'),
                              ('chain', 'load"boot",8,1')):
            with self.subTest(disk=name):
                path = self.folder / f'{name}.d64'
                path.write_bytes(authored.disks()[name])
                self.assertEqual(c64_disk.read_input(path).start.command, command)

    def test_a_program_that_starts_itself_takes_the_main_loops_vector(self):
        for stub, rest in ((authored.RUN_BASIC, authored.basic((10, b'\x80'))), (authored.FOREVER, b'')):
            address, data = authored.self_starting(stub, rest)
            at = authored.VECTOR - address
            self.assertEqual(int.from_bytes(data[at:at + 2], 'little'), address)

    def test_the_chain_is_longer_than_the_wait_was(self):
        blocks = sum(entry.blocks for entry in c64_disk.directory(authored.disks()['chain'], '.d64').entries)
        self.assertGreater(blocks * 31, 9000)                            # about 31 frames a block through the KERNAL (measured on real disks)

    def test_the_wait_ends_before_the_session_gives_up(self):
        source = (c64_conversion.ROOT / 'native/c64_machine/c64_session.cpp').read_text(encoding='utf-8')
        gives_up = int(source.split('START_GIVES_UP = ')[1].split(';')[0])
        self.assertLess(c64_conversion.LOAD_FRAMES, gives_up)


class RefusalTest(Folder):
    def said(self, pictures, **result):
        path = self.folder / 'trace.tsv'
        path.write_text(trace(pictures), encoding='ascii')
        result = {'frames': len(pictures), 'pc': 0xEE5D, 'basic_line': -1, 'drive_turning': True, 'drive_track': 18.0, **result}
        return c64_conversion.nothing_started('load"boot",8,1', result, path, 'Game.start.txt')

    def test_a_load_that_goes_on(self):
        text = self.said('aabbbb')
        for part in ('load"boot",8,1 started nothing in 6 frames', '$EE5D, in the KERNAL', 'motor was on', 'track 18;', 'last changed at frame 3', 'Game.start.txt'):
            self.assertIn(part, text)
        self.assertNotIn('BASIC program', text)

    def test_a_basic_program(self):
        text = self.said('aaaa', pc=0x0079, basic_line=65, drive_turning=False, drive_track=17.5)
        for part in ("$0079, in BASIC's page zero", 'line 65 of a BASIC program', 'motor was off', 'track 17.5;', 'last changed at frame 0'):
            self.assertIn(part, text)

    def test_a_loader_in_the_stack_page(self):
        self.assertIn('$0168, in its RAM', self.said('aa', pc=0x0168))


class ReplayTest(Folder):
    def ends(self, code, message='', frames=0):
        def run(args, **streams):
            streams['stderr'].write(message.encode())
            (self.folder / 'trace.tsv').write_text(trace('a' * frames), encoding='ascii')
            return subprocess.CompletedProcess(args, code)
        with mock.patch.object(c64_conversion, 'spawn', run), self.assertRaises(ConversionError) as caught:
            c64_conversion.replay(self.folder / 'player', self.folder, 100, self.folder / 'none.txt')
        return str(caught.exception)

    def test_a_player_that_dies_says_its_exit_code_and_its_last_frame(self):
        text = self.ends(3221225477, frames=42)
        for part in ('exit code 3221225477 (0xC0000005)', '42 frames', 'no message'):
            self.assertIn(part, text)
        self.assertIn('exit code -11 (0xFFFFFFF5)', self.ends(-11))

    def test_its_own_message_is_kept(self):
        self.assertIn('(exit code 1, 0 frames in its trace): A ROM is missing', self.ends(1, 'A ROM is missing\n'))

    def test_a_shorter_run_is_refused_unless_it_was_asked_for(self):
        def run(args, **streams):
            (self.folder / 'result.json').write_text('{"stopped": false, "frames": 40}', encoding='ascii')
            return subprocess.CompletedProcess(args, 0)
        with mock.patch.object(c64_conversion, 'spawn', run):
            with self.assertRaises(ConversionError):
                c64_conversion.replay(self.folder / 'player', self.folder, 100, self.folder / 'none.txt')
            self.assertEqual(c64_conversion.replay(self.folder / 'player', self.folder, 100, self.folder / 'none.txt', whole=False)['frames'], 40)


if __name__ == '__main__':
    unittest.main()
