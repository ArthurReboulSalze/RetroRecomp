"""The Amiga CD32's machine: its two ROMs told by what they are, vAmiga's port for Akiko applied to a copy of its own, and
Akiko itself with its drive and its disc (native/amiga_cd32, built here). No ROM, no game: the images and the discs are authored, and
the ROMs declared known for the test. The start of the real console is checked by tools/amiga_cd32_reference.py, with the player's ROMs."""
import hashlib
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from retrorecomp import amiga_cd32_rom, amiga_cd32_vamiga, amiga_kickstart, amiga_vamiga_session, cd_chd, disc_pack
from tests import test_disc_pack
from tests.test_amiga_vamiga_display import PINNED, at_pin

ROOT = Path(__file__).resolve().parents[1]
HEAD = bytes.fromhex('11144ef900f80002')
KICK = HEAD + bytes(range(251)) * 2088 + b'k' * (0x80000 - 8 - 251 * 2088)
EXT = HEAD + bytes(range(241)) * 2175 + b'e' * (0x80000 - 8 - 241 * 2175)
KNOWN = {hashlib.sha1(KICK).hexdigest(): amiga_cd32_rom.KICKSTART, hashlib.sha1(EXT).hexdigest(): amiga_cd32_rom.EXTENDED}


@mock.patch.dict(amiga_cd32_rom.KNOWN, KNOWN, clear=True)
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

    def test_a_choice_that_converts_is_the_one_an_export_records(self):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder).resolve()
            (place / 'k.rom').write_bytes(KICK)
            (place / 'e.rom').write_bytes(EXT)
            # The folder, either file with the other beside it, and a path kept relative to the export folder: one search, one identity.
            with mock.patch('retrorecomp.paths.export_directory', return_value=place.parent):
                choices = (str(place), str(place / 'k.rom'), str(place / 'e.rom'), place.name)
                for choice in choices:
                    self.assertEqual(amiga_cd32_rom.chosen(choice), amiga_cd32_rom.Roms(KICK, EXT))
                found = {amiga_cd32_rom.machine_identity(choice, 'cd32') for choice in choices}
                self.assertEqual(len(found), 1)
                self.assertNotIn(amiga_cd32_rom.machine_identity('', 'cd32'), found)
                (place / 'e.rom').unlink()
                self.assertEqual(amiga_cd32_rom.machine_identity(str(place), 'cd32'), amiga_cd32_rom.machine_identity(None, 'cd32'))

    def test_the_options_page_says_what_the_choice_holds(self):
        from retrorecomp.firmware_held import held
        from retrorecomp.options_service import firmware_row
        said = lambda key, **values: key + ' ' + values.get('name', '')
        self.assertTrue(firmware_row('cd32_roms')['folder'])
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'k.rom').write_bytes(KICK)
            self.assertEqual(held('cd32_roms', folder, said), 'firmware_held Kickstart 3.1 (40.60)')
            (Path(folder) / 'e.rom').write_bytes(EXT)
            for choice in (folder, Path(folder) / 'k.rom'):
                self.assertEqual(held('cd32_roms', str(choice), said), 'firmware_held Amiga CD32: Kickstart 3.1 (40.60), extended ROM (40.60)')
            self.assertEqual(held('cd32_roms', str(Path(folder) / 'none'), said).strip(), 'firmware_held_gone')

    def test_what_is_missing_is_named(self):
        with self.assertRaises(amiga_cd32_rom.RomsMissing) as one:
            self.found(a=KICK, b=KICK[:-1] + b'x', c=b'too short')
        self.assertEqual(one.exception.missing, (amiga_cd32_rom.EXTENDED,))
        with self.assertRaises(amiga_cd32_rom.RomsMissing) as both:
            amiga_cd32_rom.find(['/no/such/folder'])
        self.assertEqual(len(both.exception.missing), 2)

    def test_a_cdtv_has_its_own_two(self):
        kick, ext = KICK[:0x40000], EXT[:0x40000]
        known = {hashlib.sha1(kick).hexdigest(): amiga_cd32_rom.KICKSTART, hashlib.sha1(ext).hexdigest(): amiga_cd32_rom.EXTENDED}
        with mock.patch.dict(amiga_cd32_rom.CDTV_KNOWN, known, clear=True), tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'kick').write_bytes(kick)
            with self.assertRaisesRegex(amiga_cd32_rom.RomsMissing, 'CDTV needs the extended ROM 1.0'):
                amiga_cd32_rom.find([folder], 'cdtv')
            (Path(folder) / 'ext').write_bytes(ext)
            self.assertEqual(amiga_cd32_rom.find([folder], 'cdtv'), amiga_cd32_rom.Roms(kick, ext))
            self.assertEqual(amiga_cd32_rom.machine_identity(Path(folder) / 'kick', 'cdtv'), amiga_cd32_rom.machine_identity(folder, 'cdtv'))
            from retrorecomp.firmware_held import held
            from retrorecomp.options_service import firmware_row
            self.assertTrue(firmware_row('cdtv_roms')['folder'])
            self.assertEqual(held('cdtv_roms', folder, lambda key, **values: values.get('name', '')), 'Commodore CDTV: Kickstart 1.3 (34.5), extended ROM 1.0')


class CoreLayerTests(unittest.TestCase):
    def test_the_port_does_nothing_until_a_machine_is_plugged_in(self):
        for rel, old, new in amiga_cd32_vamiga.REPLACEMENTS:
            if rel == 'Peripherals/Drive/FloppyDrive.cpp':      # a refusal taken away: the drive stays unless the host asks
                self.assertNotIn('if (', new)
                continue
            if 'Mouse' in rel or rel.endswith(('Sticky.h', 'ControlPort.h')):      # the mouse in a state: more bytes of a snapshot, nothing of a run
                self.assertNotIn('if (', new.replace(old, ''))
                continue
            added = new.replace(old, '') if old in new else None
            if added is None:                        # text put inside the pinned one: every pinned line is still there, in order
                rest = iter(new.splitlines())
                self.assertTrue(all(line in rest for line in old.splitlines()), rel)
                added = '\n'.join(line for line in new.splitlines() if line not in old.splitlines())
            if rel != 'Components/Memory/Memory.h' and not old.startswith('#include'):
                self.assertRegex(added, r'if \(rr_akiko_bus\.(read|line|irq|reset|cd32)\b', rel)

    def test_every_build_of_vamiga_takes_its_build_stamp_with_the_linux_kit(self):
        root = Path(__file__).resolve().parents[1] / 'native'       # Retro-Anvil's clang refuses __DATE__ under vAmiga's -Werror: no disc converted with it
        for build in ('amiga_machine', 'amiga_cd32'):
            self.assertIn('PRIVATE -Wno-error=date-time', (root / build / 'CMakeLists.txt').read_text(encoding='utf-8'), build)

    @unittest.skipUnless(at_pin(), 'the pinned vAmiga is not in this tree')
    def test_every_replacement_applies_once_above_the_amiga_layers(self):
        with tempfile.TemporaryDirectory() as folder:
            core = amiga_cd32_vamiga.adapt(PINNED.parent, Path(folder))
            self.assertTrue((core / amiga_vamiga_session.MARKER).is_file())
            text = (core / 'Components/Memory/Memory.cpp').read_text(encoding='utf-8')
            self.assertEqual(text.count('rr_akiko_bus.banks[addr >> 15]'), 7)
            # the second playfield's colours: nothing reads the register at the moment the line is drawn, which is in the next one (Dangerous Streets)
            denise = (core / 'Components/Denise/Denise.cpp').read_text(encoding='utf-8')
            self.assertNotIn('pf2of()', denise)
            self.assertEqual(denise.count('pf2of(initialBplcon3)'), 2)
            self.assertEqual(denise.count('pf2of(change.value)'), 1)


# What the reader of a disc pack asks of the pinned decoders, for a pack of version 1, which compresses nothing.
NO_DECODER = {
    'zstd.h': """#include <stddef.h>
typedef struct ZSTD_DCtx_s ZSTD_DCtx;
ZSTD_DCtx *ZSTD_createDCtx(void);
size_t ZSTD_freeDCtx(ZSTD_DCtx *context);
size_t ZSTD_decompressDCtx(ZSTD_DCtx *context, void *out, size_t most, const void *in, size_t size);
""",
    'none.c': """#include "zstd.h"
#include <stdint.h>
ZSTD_DCtx *ZSTD_createDCtx(void) { return 0; }
size_t ZSTD_freeDCtx(ZSTD_DCtx *c) { (void)c; return 0; }
size_t ZSTD_decompressDCtx(ZSTD_DCtx *c, void *o, size_t m, const void *i, size_t s) { (void)c; (void)o; (void)m; (void)i; (void)s; return 0; }
int rr_disc_pack_flac(uint8_t *i, size_t f, uint8_t *o, uint32_t b, uint8_t *m, size_t n) { (void)i; (void)f; (void)o; (void)b; (void)m; (void)n; return 0; }
""",
}
# The tracks, a line each, then every sector the drive would read, written to a file.
DISC_MAIN = """#include "cd32_disc.h"
#include <cstdio>
#include <exception>
int main(int argc, char **argv) {
    if (argc != 3) return 2;
    try {
        rr_cd32::PackDisc disc(argv[1]);
        for (const auto &t : disc.tracks()) std::printf("%d %d %d %d\\n", t.number, (int)t.index0, (int)t.start, (int)t.audio);
        std::FILE *out = std::fopen(argv[2], "wb");
        uint8_t raw[rr_cd32::Disc::RAW];
        for (int32_t s = 0; s < disc.sectors(); s++) if (!disc.read(s, raw) || std::fwrite(raw, 1, sizeof raw, out) != sizeof raw) return 1;
        return std::fclose(out);
    } catch (const std::exception &e) { std::puts(e.what()); return 3; }
}
"""

# A minute of frames of so many lines each, then the frames a second the window is given.
BEAT_MAIN = """#include "cd32_beat.h"
#include <cstdio>
#include <initializer_list>
int main(void) {
    for (const bool ntsc : {false, true}) for (int kind = 0; kind < 4; kind++) {
        rr_cd32::Beat beat(ntsc, 48000);
        const double most = ntsc ? 263 : 313, line = ntsc ? 227.5 * 8 / 28636360.0 : 227.0 * 8 / 28375160.0;
        double owed = 0, made = 0, played = 0;
        for (int n = 0; n < 3000; n++) {
            const double lines = kind == 0 ? most : kind == 1 ? most - 1 : kind == 2 ? most - n % 2 : 0;       /* 3: a machine that is still */
            owed += lines * line * 48000;
            const auto samples = (size_t)owed;
            owed -= (double)samples;
            beat.frame(samples);
            if (n >= 100) made += lines * line, played += beat.seconds();
        }
        std::printf("%.3f %d\\n", 1 / beat.seconds(), kind == 3 || (made / played > 0.99999 && made / played < 1.00001));
    }
    // a program that changes the rate, and changes it back (Defender of the Crown II, a click on its first picture): followed from the next frame
    rr_cd32::Beat beat(false, 48000);
    for (int n = 0; n < 130; n++) beat.frame(n % 2 ? 961 : 962);
    std::printf("%.3f", 1 / beat.seconds());
    beat.frame(900);                                                // the frame it changes in: neither
    for (int n = 0; n < 3; n++) beat.frame(799);
    std::printf(" %.1f", 1 / beat.seconds());
    for (int n = 0; n < 60; n++) beat.frame(n % 4 ? 799 : 800);
    std::printf(" %.3f", 1 / beat.seconds());
    for (int n = 0; n < 2; n++) beat.frame(958);
    std::printf(" %.1f\\n", 1 / beat.seconds());
}
"""


class NativeTests(unittest.TestCase):
    """Parts of native/amiga_cd32 built alone: no Core, no ROM."""

    def build(self, project: Path, name: str, sources: list[str], includes: str = '') -> Path:
        from retrorecomp.core import toolchain
        from retrorecomp.platforms import build_executable, cmake_target_args
        (project / 'CMakeLists.txt').write_text(
            'cmake_minimum_required(VERSION 3.20)\nproject(CD32Checks LANGUAGES C CXX)\nset(CMAKE_CXX_STANDARD 20)\n'
            f'add_executable({name} {" ".join(f'"{source}"' for source in sources)})\n{includes}', encoding='utf-8')
        cmake, generator = toolchain()
        for command in ([str(cmake), '-S', str(project), '-B', str(project / 'build'), '-G', generator, *cmake_target_args()],
                        [str(cmake), '--build', str(project / 'build'), '--config', 'Release']):
            built = subprocess.run(command, capture_output=True, text=True)
            self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
        return build_executable(project / 'build', name)

    def test_akiko_and_its_drive(self):
        native = (ROOT / 'native' / 'amiga_cd32').as_posix()
        with tempfile.TemporaryDirectory() as folder:
            program = self.build(Path(folder), 'akiko_checks', [f'{native}/akiko_checks.cpp', f'{native}/akiko.cpp', f'{native}/cd32_sound.cpp'])
            result = subprocess.run([str(program)], capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'passed'))

    def test_the_window_keeps_the_time_of_the_games_own_frames(self):
        native = (ROOT / 'native' / 'amiga_cd32').as_posix()
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / 'main.cpp').write_text(BEAT_MAIN, encoding='utf-8')
            program = self.build(Path(folder), 'beat', ['main.cpp'], f'target_include_directories(beat PRIVATE "{native}")\n')
            result = subprocess.run([str(program)], capture_output=True, text=True)
        self.assertEqual(result.stdout.split('\n')[:-1], ['49.920 1', '50.080 1', '50.000 1', '49.920 1', '59.826 1', '60.054 1', '59.940 1', '59.940 1', '49.920 59.9 60.054 50.0'])

    def test_the_board_of_a_cdtv_and_its_drive(self):
        native = (ROOT / 'native').as_posix()
        with tempfile.TemporaryDirectory() as folder:
            program = self.build(Path(folder), 'cdtv_checks', [f'{native}/amiga_cdtv/cdtv_checks.cpp', f'{native}/amiga_cdtv/cdtv_board.cpp', f'{native}/amiga_cdtv/cr511.cpp',
                                                               f'{native}/amiga_cd32/cd32_sound.cpp'])
            result = subprocess.run([str(program)], capture_output=True, text=True)
        self.assertEqual((result.returncode, result.stdout.strip()), (0, 'passed'))

    def test_the_drive_reads_whole_sectors_from_any_dump(self):
        native = (ROOT / 'native').as_posix()
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            for name, text in {**NO_DECODER, 'main.cpp': DISC_MAIN}.items():
                (project / name).write_text(text, encoding='utf-8')
            program = self.build(project, 'disc', ['main.cpp', 'none.c', f'{native}/amiga_cd32/cd32_disc.cpp', f'{native}/amiga_cd32/akiko.cpp', f'{native}/amiga_cd32/cd32_sound.cpp',
                                                   f'{native}/disc_pack.c', f'{native}/disc_pack_sector.c'],
                                 f'target_include_directories(disc PRIVATE "{project.as_posix()}" "{native}/amiga_cd32")\n')

            def read(make):
                disc = make(project)
                try:
                    disc_pack.write([disc], project / 'pack')
                finally:
                    disc.close()
                result = subprocess.run([str(program), str(project / 'pack'), str(project / 'sectors')], capture_output=True, text=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                data = (project / 'sectors').read_bytes()
                return result.stdout.split('\n')[:-1], [data[at:at + 2352] for at in range(0, len(data), 2352)]

            tracks, sectors = read(test_disc_pack.mixed)        # data and sound, whole: as they are; the pregap left out: silence
            self.assertEqual(tracks, ['1 0 0 0', '2 20 24 1', '3 32 182 1'])
            self.assertEqual(sectors[:32], [test_disc_pack.sector(n) for n in range(20)] + [test_disc_pack.sector(40 + n, mode=0) for n in range(12)])
            self.assertEqual(sectors[32:182], [bytes(2352)] * 150)
            self.assertEqual(sectors[182:], [test_disc_pack.sector(90 + n, mode=0) for n in range(5)])
            tracks, sectors = read(test_disc_pack.cooked)       # 2,048 bytes: the sync, the address, the mode and the codes made again
            self.assertEqual((tracks, len(sectors)), (['1 0 0 0'], 9))
            for number, raw in enumerate(sectors):
                self.assertEqual(raw[:16], test_disc_pack.SYNC + bytes([0, 2, number, 1]))
                self.assertEqual(raw[16:2064], test_disc_pack.sector(number, 2048, 0))
                again = bytearray(raw)
                cd_chd._ecc_generate(again)
                self.assertEqual(bytes(again), raw)


if __name__ == '__main__':
    unittest.main()
