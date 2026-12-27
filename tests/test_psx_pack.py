"""The PlayStation disc pack and conversion routes on synthetic discs (no game, no BIOS)."""
import os
import stat
import struct
import tempfile
import unittest
from pathlib import Path

from retrorecomp import psx_beetle, psx_conversion, psx_pack
from tests.test_psx_disc import SECTOR, audio_track, raw_sector, user_sectors


def manifest(path: Path) -> tuple[list[str], bytes]:
    data = path.read_bytes()
    assert data[-24:-16] == psx_pack.MAGIC
    offset, size = struct.unpack('<QQ', data[-16:])
    return data[offset:offset + size].decode('utf-8').splitlines(), data


class PackTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self.tmp.name)
        user, _ = user_sectors()
        self.raw = b''.join(raw_sector(i, u) for i, u in enumerate(user))
        self.frames = len(user)
        (self.dir / 'g.bin').write_bytes(self.raw + audio_track(20))
        (self.dir / 'g.cue').write_text(
            'FILE "g.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
            f'  TRACK 02 AUDIO\n    INDEX 01 00:00:{self.frames:02d}\n', encoding='ascii')

    def tearDown(self):
        self.tmp.cleanup()

    def test_in_place_pack_names_the_players_files_and_stores_only_the_sheet(self):
        pack = psx_pack.write_in_place(self.dir / 'g.cue', self.dir / 'out' / 'pack.bin')
        lines, data = manifest(pack)
        self.assertEqual(lines[0], psx_pack.FORMAT_LINE)
        self.assertTrue(any(line.startswith('source 1 ') and line.endswith('g.bin') for line in lines))
        self.assertIn('disc disc1.cue', lines)
        self.assertLess(len(data), 4096)           # the disc itself is not copied
        sheet = next(line for line in lines if line.startswith('file disc1.cue raw 0 '))
        offset, size = map(int, sheet.split()[-2:])
        text = data[offset:offset + size].decode('ascii')
        self.assertIn('FILE "disc1-1.bin" BINARY', text)
        self.assertIn('TRACK 02 AUDIO', text)
        self.assertIn(f'INDEX 01 00:00:{self.frames:02d}', text)

    def test_a_game_of_several_discs_holds_a_playlist_of_them(self):
        # 20 December 2026: the core changes only to a disc it was given when the game loads; one sheet meant an empty drive.
        (self.dir / 'two.m3u').write_text('g.cue\ng.cue\n', encoding='ascii')
        for pack in (psx_pack.write_in_place(self.dir / 'two.m3u', self.dir / 'two.bin'),
                     psx_pack.write_embedded(self.dir / 'two.m3u', self.dir / 'g.cue', self.dir / 'two.exe')):
            lines, data = manifest(pack)
            self.assertEqual([line for line in lines if line.startswith('disc ')], ['disc disc1.cue', 'disc disc2.cue'])
            offset, size = map(int, next(line for line in lines if line.startswith(f'file {psx_pack.PLAYLIST} raw 0 ')).split()[-2:])
            self.assertEqual(data[offset:offset + size], b'disc1.cue\r\ndisc2.cue\r\n')
        one, _ = manifest(psx_pack.write_in_place(self.dir / 'g.cue', self.dir / 'one.bin'))
        self.assertFalse(any(psx_pack.PLAYLIST in line for line in one))       # a game of one disc: the same pack as before
        session = (psx_beetle.OWN / 'psx_session.c').read_text(encoding='utf-8')
        self.assertIn(f'#define PLAYLIST "{psx_pack.PLAYLIST}"', session)
        self.assertIn('playlist ? PLAYLIST : s->discs[s->disc]', session)

    def test_a_libcrypt_record_beside_the_sheet_goes_into_the_game(self):
        # 21 December 2026: the core reads <sheet>.sbi beside the sheet it loads; the pack named the sheet disc1.cue and left the record out.
        one, _ = manifest(psx_pack.write_in_place(self.dir / 'g.cue', self.dir / 'none.bin'))
        self.assertFalse(any('.sbi' in line for line in one))
        (self.dir / 'g.sbi').write_bytes(b'SBI\0' + bytes(14) * 4)
        for pack in (psx_pack.write_in_place(self.dir / 'g.cue', self.dir / 'with.bin'),
                     psx_pack.write_embedded(self.dir / 'g.cue', self.dir / 'g.cue', self.dir / 'with.exe')):
            lines, data = manifest(pack)
            self.assertTrue(any(line.startswith('file disc1.sbi ') for line in lines), lines)

    def test_a_disc_whose_region_cannot_be_read_gets_the_machines_region_bios(self):
        from types import SimpleNamespace
        from unittest import mock
        from retrorecomp import psx, psx_bios
        with mock.patch.object(psx_bios, 'choose', return_value=None) as chose:
            psx.bios_for(SimpleNamespace(region=None, path=self.dir / 'unreadable.cue'), str(self.dir))
        self.assertEqual(chose.call_args.args[1], 'ntsc-u')

    def test_an_iso_is_a_mode_2_disc_for_the_core(self):
        (self.dir / 'i.iso').write_bytes(bytes(2048 * 20))
        lines, data = manifest(psx_pack.write_in_place(self.dir / 'i.iso', self.dir / 'iso.bin'))
        offset, size = map(int, next(line for line in lines if line.startswith('file disc1.cue raw 0 ')).split()[-2:])
        self.assertIn(b'TRACK 01 MODE2/2048', data[offset:offset + size])
        lec = [new for name, _, new in psx_beetle.REPLACEMENTS if name == 'mednafen/cdrom/lec.c']
        self.assertEqual(len(lec), 1)
        self.assertIn('const bool out = (r & 0x80000000) != 0;', lec[0])       # the core's own checksum table, else no sector is accepted

    def test_embedded_pack_carries_every_byte_after_the_program(self):
        program = self.dir / 'program.exe'
        program.write_bytes(b'MZ' + bytes(1000))
        game = psx_pack.write_embedded(self.dir / 'g.cue', program, self.dir / 'game.exe')
        lines, data = manifest(game)
        self.assertTrue(data.startswith(program.read_bytes()))
        self.assertFalse(any(line.startswith('source ') for line in lines))   # an exported game names only itself
        image = next(line for line in lines if line.startswith('file disc1-1.bin raw 0 '))
        offset, size = map(int, image.split()[-2:])
        self.assertEqual(data[offset:offset + size], (self.dir / 'g.bin').read_bytes())


    def _sheet_of(self, silence: int, *, index00: bool = False, second_silent: bool = True) -> str:
        """The sheet the pack holds for data + audio + `silence` silent sectors + audio, in one file with a sheet of INDEX 01 only."""
        first = audio_track(100) if not second_silent else audio_track(100 - silence) + bytes(silence * SECTOR)
        (self.dir / 'g.bin').write_bytes(self.raw + first + audio_track(40))
        start = self.frames + 100
        gap = f'    INDEX 00 {psx_pack._msf(start - 5)}\n' if index00 else ''
        (self.dir / 'g.cue').write_text(
            'FILE "g.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
            f'  TRACK 02 AUDIO\n    PREGAP 00:02:00\n    INDEX 01 {psx_pack._msf(self.frames)}\n'
            f'  TRACK 03 AUDIO\n{gap}    INDEX 01 {psx_pack._msf(start)}\n', encoding='ascii')
        lines, data = manifest(psx_pack.write_in_place(self.dir / 'g.cue', self.dir / 'out' / 'pack.bin'))
        sheet = next(line for line in lines if line.startswith('file disc1.cue raw 0 '))
        offset, size = map(int, sheet.split()[-2:])
        return data[offset:offset + size].decode('ascii')

    def test_the_silent_gap_of_an_audio_track_goes_back_to_that_track(self):
        # Tobal No. 1's sheet: two seconds of digital silence before the track, and only its INDEX 01.
        text = self._sheet_of(90)
        start = self.frames + 100
        self.assertIn(f'TRACK 03 AUDIO\r\n    INDEX 00 {psx_pack._msf(start - 90)}\r\n    INDEX 01 {psx_pack._msf(start)}', text)
        self.assertEqual(text.count('INDEX 00'), 1)    # not the data track, not track 2 (its gap is not stored: PREGAP)
        self.assertIn('PREGAP 00:02:00', text)

    def test_a_gap_is_read_only_where_silence_shows_one(self):
        self.assertNotIn('INDEX 00', self._sheet_of(0, second_silent=False))     # the sound runs up to the track
        self.assertNotIn('INDEX 00', self._sheet_of(74))                         # shorter than a seek can land early

    def test_the_gap_stops_at_two_seconds_and_keeps_a_sector_of_the_track_before(self):
        start = self.frames + 100
        self.assertIn(f'INDEX 00 {psx_pack._msf(start - 99)}', self._sheet_of(100))
        (self.dir / 'g.bin').write_bytes(self.raw + audio_track(100) + bytes(200 * SECTOR) + audio_track(40))
        (self.dir / 'g.cue').write_text(
            'FILE "g.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n'
            f'  TRACK 02 AUDIO\n    PREGAP 00:02:00\n    INDEX 01 {psx_pack._msf(self.frames)}\n'
            f'  TRACK 03 AUDIO\n    INDEX 01 {psx_pack._msf(self.frames + 300)}\n', encoding='ascii')
        lines, data = manifest(psx_pack.write_in_place(self.dir / 'g.cue', self.dir / 'out' / 'pack.bin'))
        sheet = next(line for line in lines if line.startswith('file disc1.cue raw 0 '))
        offset, size = map(int, sheet.split()[-2:])
        self.assertIn(f'INDEX 00 {psx_pack._msf(self.frames + 150)}', data[offset:offset + size].decode('ascii'))

    def test_a_sheet_that_states_its_gap_is_kept_as_it_is(self):
        start = self.frames + 100
        text = self._sheet_of(90, index00=True)
        self.assertIn(f'INDEX 00 {psx_pack._msf(start - 5)}\r\n    INDEX 01 {psx_pack._msf(start)}', text)

    @unittest.skipIf(os.name == 'nt', 'Windows has no execute bit')
    def test_the_embedded_game_stays_executable(self):
        program = self.dir / 'program'
        program.write_bytes(bytes(100))
        program.chmod(0o755)
        game = psx_pack.write_embedded(self.dir / 'g.cue', program, self.dir / 'game')
        self.assertEqual(stat.S_IMODE(game.stat().st_mode), 0o755)


class RouteTests(unittest.TestCase):
    """The play and long routes: the same script for the same disc, Start only on the first screens and in the walk's menu
    pushes (two Starts, then two Crosses), every MENU_PERIOD frames."""

    def test_the_walk_pushes_through_menus_at_a_fixed_period(self):
        c = psx_conversion
        rows = c.play_rows(c.LONG_FRAMES, 0x1234ABCD)
        self.assertEqual(rows, c.play_rows(c.LONG_FRAMES, 0x1234ABCD))
        self.assertNotEqual(rows, c.play_rows(c.LONG_FRAMES, 0x1234ABCE))
        self.assertTrue(all(a[0] <= b[0] for a, b in zip(rows, rows[1:])))
        walk = c.BOOT_FRAMES + 1200
        starts = [frame for frame, pads, _ in rows if pads & c.START]
        self.assertEqual([f for f in starts if f < walk], list(range(c.BOOT_FRAMES, walk, 240)))
        pushes = [f for f in starts if f >= walk][::2]
        self.assertTrue(pushes and all(b - a == c.MENU_PERIOD for a, b in zip(pushes, pushes[1:])))
        self.assertTrue(all((f + 40, c.START, 0) in rows and (f + 80, c.CROSS, 0) in rows and (f + 120, c.CROSS, 0) in rows
                            for f in pushes))
        # half of the walk's spans hold Cross with the direction (to accelerate, to run)
        self.assertTrue(any(pads & c.CROSS and pads & (c.LEFT | c.RIGHT | c.UP | c.DOWN) and (f + 4, pads & ~c.CROSS, 0)
                            not in rows for f, pads, _ in rows))


class UndrawnRowsTests(unittest.TestCase):
    def test_the_rows_a_wrapping_display_reads_stay_at_their_place_and_are_only_those_the_game_cannot_draw(self):
        gpu = next(new for rel, old, new in psx_beetle.REPLACEMENTS if 'GPU_BlankUndrawnRows' in new and rel.endswith('gpu.c'))
        self.assertIn('return y < GPU.ClipY0 || y > GPU.ClipY1;', gpu)                       # outside the drawing area
        self.assertIn('(((int32_t)GPU.VertEnd - (int32_t)GPU.VertStart) << full) <= 512', gpu)  # only a display that wraps
        self.assertIn('row < rows && y < 512', gpu)                                          # only before the wrap
        self.assertIn('(GPU.DisplayMode & DISP_RGB24)', gpu)                                 # a film is left alone
        self.assertIn('memset(', gpu)                                                        # black, never a crop
        self.assertNotIn('height =', gpu)


class SetupTests(unittest.TestCase):
    WORKER = r'''
import os, sys, time
from pathlib import Path
from retrorecomp import conversion_common, core, psx_beetle
root = Path(sys.argv[1])
core.ROOT = psx_beetle.ROOT = root
def checkout(target, revision, git, **_):
    busy = root / 'busy'
    try:
        busy.mkdir()                        # fails while another conversion is in the checkout
    except FileExistsError:
        (root / ('overlap-%d' % os.getpid())).touch()
        return
    time.sleep(.05)
    busy.rmdir()
conversion_common.pinned_checkout = checkout
setup = psx_beetle.source if sys.argv[2] == 'gated' else psx_beetle.source.__wrapped__
(root / ('ready-%d' % os.getpid())).touch()
deadline = time.monotonic() + 60
while len(list(root.glob('ready-*'))) < 4 and time.monotonic() < deadline:
    time.sleep(.02)                         # all four start together, after their imports
for _ in range(3):
    setup(emit=lambda text: None)
'''

    def _overlaps(self, mode: str) -> int:
        import subprocess
        import sys
        with tempfile.TemporaryDirectory(prefix='rr-psx-setup-') as temp:
            processes = [subprocess.Popen([sys.executable, '-c', self.WORKER, temp, mode], cwd=Path(__file__).resolve().parents[1],
                                          stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True) for _ in range(4)]
            for process in processes:
                stdout, stderr = process.communicate(timeout=120)
                self.assertEqual(process.returncode, 0, stdout + stderr)
            return len(list(Path(temp).glob('overlap-*')))

    def test_two_conversions_never_clone_beetle_at_once(self):
        # The checkout is shared by every disc; the per-game work lock does not cover it (two discs at once, a fresh .deps).
        self.assertEqual(self._overlaps('gated'), 0)
        self.assertGreater(self._overlaps('bare'), 0)          # the probe sees a race when the gate is taken away


class RouteTests(unittest.TestCase):
    def test_routes_are_deterministic_and_ordered(self):
        a = psx_conversion.routes('0123456789abcdef', frames=3600, level='standard')
        b = psx_conversion.routes('0123456789abcdef', frames=3600, level='standard')
        self.assertEqual(a, b)
        self.assertEqual([name for name, _, _ in a], ['attract', 'play'])
        frames = [int(line.split()[0]) for line in a[1][2].splitlines()]
        self.assertEqual(frames, sorted(frames))
        self.assertGreaterEqual(frames[0], psx_conversion.BOOT_FRAMES)   # nothing is pressed while the BIOS boots
        self.assertEqual([name for name, _, _ in psx_conversion.routes('ff', frames=3600, level='thorough')],
                         ['attract', 'play', 'long-1', 'long-2'])


class DiscChangeTests(unittest.TestCase):
    """20 December 2026: « Change disc » had never worked and every conversion passed, since none of them changed a disc."""

    def discs(self, *programs):
        from types import SimpleNamespace
        return [SimpleNamespace(exe_sha256=p) for p in programs]

    def test_every_disc_after_the_first_has_a_route_of_its_own(self):
        c = psx_conversion
        for level in ('quick', 'standard', 'thorough'):
            plan = c.routes('0123456789abcdef', frames=3600, level=level)
            play = next(row for row in plan if row[0] == 'play')
            self.assertEqual(c.disc_routes(self.discs('a'), plan), [])                       # one disc: the same plan as before
            self.assertEqual(c.disc_routes(self.discs('a', 'a', 'b'), plan),
                             [('disc-2', c.DISC_BOOT_FRAMES, play[2]), ('disc-3', play[1], play[2])])    # its own program: played as long
        self.assertEqual(c.route_options('disc-3'), ('--disc-at', f'{c.DISC_SWAP_AT}:3', '--reset-at', str(c.DISC_RESET_AT)))
        self.assertEqual(c.route_options('play'), ())
        self.assertGreater(c.DISC_RESET_AT, c.DISC_SWAP_AT + 60)        # the lid is closed again before the restart

    def test_an_iso_says_what_it_lacks(self):
        from types import SimpleNamespace
        c = psx_conversion
        self.assertEqual(c.container_notes([SimpleNamespace(container='cue'), SimpleNamespace(container='pbp')]), [])
        self.assertEqual(c.container_notes([SimpleNamespace(container='iso')]), [c.ISO_NOTE])

    def test_a_conversion_is_refused_when_the_disc_is_not_in_the_drive(self):
        from unittest import mock
        route = ('disc-2', 2400, '')
        for drive, read in ((0, 0), (1, 9000)):                          # an empty drive (the bug), the first disc still there
            with mock.patch.object(psx_conversion, 'run', return_value={'disc_in_drive': drive, 'disc_read': read}):
                with self.assertRaisesRegex(psx_conversion.ConversionError, 'disc 2 is not in the drive after a disc change'):
                    psx_conversion.run_route(Path('game'), Path('.'), route, Path('s'))
        with mock.patch.object(psx_conversion, 'run', return_value={'disc_in_drive': 2, 'disc_read': 0}):
            psx_conversion.run_route(Path('game'), Path('.'), route, Path('s'))     # nothing read yet: the game's, not a refusal
        with mock.patch.object(psx_conversion, 'run', return_value={'disc_in_drive': 2, 'disc_read': 9000}) as ran:
            psx_conversion.run_route(Path('game'), Path('.'), route, Path('s'))
        self.assertEqual(ran.call_args.args[3], 2400 + psx_conversion.DISC_RESET_AT)
        self.assertEqual(ran.call_args.kwargs['ends_at'], 2400)

    def test_the_report_takes_the_cores_own_answer(self):
        # The session believed its disc 2 was in while the core had none: the check must never ask the session's own note.
        session = (psx_beetle.OWN / 'psx_session.c').read_text(encoding='utf-8')
        body = session[session.index('int rr_psx_disc_in_drive('):]
        body = body[:body.index('\n}\n')]
        self.assertIn('s->disk.get_image_index()', body)
        self.assertNotIn('s->disc', body.replace('s->disk', ''))
        main = (psx_beetle.OWN / 'psx_main.c').read_text(encoding='utf-8')
        self.assertIn('const int in_drive = session ? rr_psx_disc_in_drive(session) : -1;', main)


class SideBySideTests(unittest.TestCase):
    """The routes of a phase share the PC through core_budget, with the memory of one run declared."""

    def test_the_routes_take_their_share_of_the_pc_within_the_free_memory(self):
        from unittest import mock
        from retrorecomp import core_budget
        with mock.patch.object(core_budget, 'share', return_value=12), mock.patch.object(core_budget, 'running', return_value=1):
            with mock.patch.object(core_budget, 'free_memory_mb', return_value=64000):
                self.assertEqual([psx_conversion.route_workers(n) for n in (1, 2, 4)], [1, 2, 4])
            with mock.patch.object(core_budget, 'free_memory_mb', return_value=2 * psx_conversion.ROUTE_PEAK_MB + 1):
                self.assertEqual(psx_conversion.route_workers(4), 2)
            with mock.patch.object(core_budget, 'free_memory_mb', return_value=1):
                self.assertEqual(psx_conversion.route_workers(4), 1)

    def test_the_log_line_names_the_routes_and_how_many_run_at_once(self):
        plan = [('attract', 3600, ''), ('play', 3900, '')]
        self.assertEqual(psx_conversion.side_by_side(plan, 2), 'routes attract (3600 frames), play (3900 frames), 2 side by side')
        self.assertEqual(psx_conversion.side_by_side(plan, 1), 'routes attract (3600 frames), play (3900 frames)')
        self.assertEqual(psx_conversion.side_by_side(plan[1:], 1), 'route play (3900 frames)')


if __name__ == '__main__':
    unittest.main()
