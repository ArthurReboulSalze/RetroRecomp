"""The Amiga CD32's machine in development: its two ROMs told by what they are, vAmiga's port for Akiko applied to a copy of its own, and
Akiko itself (native/amiga_cd32/akiko_checks.cpp, built here). No ROM: the images are authored and declared known for the test. The
start of the real console is checked by tools/amiga_cd32_reference.py, with the player's ROMs."""
import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import amiga_cd32_rom, amiga_cd32_vamiga, amiga_kickstart, amiga_vamiga_session
from tests.test_amiga_vamiga_display import PINNED, at_pin

ROOT = Path(__file__).resolve().parents[1]
HEAD = bytes.fromhex('11144ef900f80002')
KICK = HEAD + bytes(range(251)) * 2088 + b'k' * (0x80000 - 8 - 251 * 2088)
EXT = HEAD + bytes(range(241)) * 2175 + b'e' * (0x80000 - 8 - 241 * 2175)
KNOWN = {hashlib.sha1(KICK).hexdigest(): amiga_cd32_rom.KICKSTART, hashlib.sha1(EXT).hexdigest(): amiga_cd32_rom.EXTENDED}


@mock.patch.object(amiga_cd32_rom, 'KNOWN', KNOWN)
class RomTests(unittest.TestCase):
    def found(self, **files):
        with tempfile.TemporaryDirectory() as folder:
            for name, data in files.items():
                (Path(folder) / name.replace('_', '.')).write_bytes(data)
            return amiga_cd32_rom.find([folder])

    def test_two_files_whatever_their_names(self):
        self.assertEqual(self.found(a=EXT, b=KICK), amiga_cd32_rom.Roms(KICK, EXT))

    def test_one_file_of_both_in_either_order(self):
        for data in (KICK + EXT, EXT + KICK):
            self.assertEqual(self.found(both=data), amiga_cd32_rom.Roms(KICK, EXT))

    def test_swapped_and_amiga_forever_files(self):
        key = b'an authored key'
        locked = lambda image: amiga_kickstart.CLOANTO_TAG + amiga_kickstart._xor_key(image, key)
        self.assertEqual(self.found(a=amiga_kickstart._swap_pairs(KICK), b=EXT).kickstart, KICK)
        self.assertEqual(self.found(a=locked(KICK), b=locked(EXT), rom_key=key), amiga_cd32_rom.Roms(KICK, EXT))
        self.assertEqual(self.found(a=locked(KICK + EXT), rom_key=key), amiga_cd32_rom.Roms(KICK, EXT))

    def test_what_is_missing_is_named(self):
        with self.assertRaises(amiga_cd32_rom.RomsMissing) as one:
            self.found(a=KICK, b=KICK[:-1] + b'x', c=b'too short')
        self.assertEqual(one.exception.missing, (amiga_cd32_rom.EXTENDED,))
        with self.assertRaises(amiga_cd32_rom.RomsMissing) as both:
            amiga_cd32_rom.find(['/no/such/folder'])
        self.assertEqual(len(both.exception.missing), 2)


class CoreLayerTests(unittest.TestCase):
    def test_the_port_does_nothing_until_a_machine_is_plugged_in(self):
        for rel, old, new in amiga_cd32_vamiga.REPLACEMENTS:
            added = new.replace(old, '') if old in new else None
            if added is None:                        # text put inside the pinned one: every pinned line is still there, in order
                rest = iter(new.splitlines())
                self.assertTrue(all(line in rest for line in old.splitlines()), rel)
                added = '\n'.join(line for line in new.splitlines() if line not in old.splitlines())
            if rel != 'Components/Memory/Memory.h':
                self.assertRegex(added, r'if \(rr_akiko_bus\.(read|line|irq|reset)\b', rel)

    @unittest.skipUnless(at_pin(), 'the pinned vAmiga is not in this tree')
    def test_every_replacement_applies_once_above_the_amiga_layers(self):
        with tempfile.TemporaryDirectory() as folder:
            core = amiga_cd32_vamiga.adapt(PINNED.parent, Path(folder))
            self.assertTrue((core / amiga_vamiga_session.MARKER).is_file())
            text = (core / 'Components/Memory/Memory.cpp').read_text(encoding='utf-8')
            self.assertEqual(text.count('(addr >> 16) == 0xB8'), 7)


class AkikoTests(unittest.TestCase):
    def test_the_chip(self):
        from retrorecomp.core import toolchain
        from retrorecomp.platforms import build_executable, cmake_target_args
        native = (ROOT / 'native' / 'amiga_cd32').as_posix()
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / 'CMakeLists.txt').write_text(
                'cmake_minimum_required(VERSION 3.20)\nproject(AkikoChecks LANGUAGES CXX)\nset(CMAKE_CXX_STANDARD 20)\n'
                f'add_executable(akiko_checks "{native}/akiko_checks.cpp" "{native}/akiko.cpp")\n', encoding='utf-8')
            cmake, generator = toolchain()
            for command in ([str(cmake), '-S', str(project), '-B', str(project / 'build'), '-G', generator, *cmake_target_args()],
                            [str(cmake), '--build', str(project / 'build'), '--config', 'Release']):
                built = subprocess.run(command, capture_output=True, text=True)
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            result = subprocess.run([str(build_executable(project / 'build', 'akiko_checks'))], capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'passed'))


if __name__ == '__main__':
    unittest.main()
