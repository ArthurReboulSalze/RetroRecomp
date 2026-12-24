"""A cover applied to an export's executable without a reconversion (cover_apply.py, cover_start.py), on authored files."""
from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch

from PIL import Image

from retrorecomp.freshness import published_was_replayed
from retrorecomp import cover_apply as ap
from retrorecomp.compiled_games import Game


def png(colour, size=(300, 420)):
    buffer = BytesIO()
    Image.new('RGBA', size, colour).save(buffer, format='PNG')
    return buffer.getvalue()


def square(colour):
    buffer = BytesIO()
    Image.new('RGBA', (256, 256), colour).save(buffer, format='PNG')
    return buffer.getvalue()


class WindowBitmapTests(unittest.TestCase):
    def test_the_window_icon_is_overwritten_only_where_found_exactly_once_with_the_previous_bytes(self):
        old, new = ap.window_bitmap(square((200, 0, 0, 255))), ap.window_bitmap(square((0, 0, 200, 255)))
        self.assertEqual(len(old), ap.BMP_BYTES)
        program = bytearray(b'\x7fELF' + b'\0' * 1000 + old + b'tail')
        self.assertEqual(ap.replace_window_bitmap(program, old, new), 'replaced')
        self.assertEqual(bytes(program[1004:1004 + ap.BMP_BYTES]), new)
        self.assertTrue(program.endswith(b'tail'))
        # Two candidates, or one that is not the previous icon: refused, nothing written.
        for data, previous in ((bytearray(old + old), old), (bytearray(b'x' + old), new)):
            before = bytes(data)
            with self.assertRaises(ap.ApplyRefused) as refused:
                ap.replace_window_bitmap(data, previous, new)
            self.assertEqual(refused.exception.reason, 'cover_apply_icon_ambiguous')
            self.assertEqual(bytes(data), before)
        # No BMP of that shape (the Windows host kit draws its window icon from the icon resource): nothing to overwrite.
        self.assertEqual(ap.replace_window_bitmap(bytearray(b'MZ' + b'\0' * 100), None, new), 'none')
        # One there, but the previous icon unknown: never a guess.
        with self.assertRaises(ap.ApplyRefused) as refused:
            ap.replace_window_bitmap(bytearray(old), None, new)
        self.assertEqual(refused.exception.reason, 'cover_apply_previous_unknown')


class PackedIconTests(unittest.TestCase):
    """The icon as a conversion links it now (resources.window_icon): what the converter writes, the cover must know."""

    @staticmethod
    def linked(icon):
        from retrorecomp.resources import window_icon
        with Image.open(BytesIO(icon)) as image:
            return window_icon(image)

    def test_the_file_a_conversion_links_takes_another_cover(self):
        from retrorecomp.resources import write_embedding
        old, new = square((200, 0, 0, 255)), square((0, 0, 200, 128))
        with tempfile.TemporaryDirectory() as folder:
            project = Path(folder)
            (project / 'game-icon.png').write_bytes(old)
            write_embedding(project, {})
            linked = (project / 'embedded-window-icon.bin').read_bytes()
        program = bytearray(b'\x7fELF' + b'\0' * 1000 + linked + b'tail')
        self.assertEqual(ap.replace_window_icon(program, old, new), 'replaced')
        self.assertEqual(bytes(program), b'\x7fELF' + b'\0' * 1000 + self.linked(new) + b'tail')
        self.assertEqual(ap.replace_window_icon(program, new, old), 'replaced')       # and another after it
        self.assertEqual(bytes(program[1004:-4]), linked)

    def test_any_picture_fits_the_room(self):
        import random
        from retrorecomp.resources import ICON_ROOM, packed_icon
        noise = Image.frombytes('RGBA', (256, 256), random.Random(1).randbytes(256 * 256 * 4))
        self.assertLess(len(packed_icon(noise)), ICON_ROOM)

    def test_the_same_picture_packed_otherwise_is_recognised(self):
        import lzma
        from retrorecomp.resources import ICON_FILTER, ICON_ROOM, icon_header, icon_planes
        old, new = square((9, 80, 200, 255)), square((0, 0, 200, 255))
        with Image.open(BytesIO(old)) as image:
            other = icon_header(256, 256) + lzma.compress(icon_planes(image), lzma.FORMAT_RAW, filters=[{**ICON_FILTER, 'preset': 0}])
        self.assertNotEqual(other, self.linked(old).rstrip(b'\0'))
        program = bytearray(other.ljust(ICON_ROOM, b'\0'))
        self.assertEqual(ap.replace_window_icon(program, old, new), 'replaced')
        self.assertEqual(bytes(program), self.linked(new))

    def test_a_guess_is_refused_and_writes_nothing(self):
        old, new = square((200, 0, 0, 255)), square((0, 0, 200, 255))
        linked = self.linked(old)
        for data, previous, reason in (
                (linked + linked, old, 'cover_apply_icon_ambiguous'), (linked, new, 'cover_apply_icon_ambiguous'),
                (linked + ap.window_bitmap(old), old, 'cover_apply_icon_ambiguous'),
                (linked[:-1], old, 'cover_apply_icon_ambiguous'),                    # no whole room: the bytes after are the game's
                (linked[:-9] + b'something', old, 'cover_apply_icon_ambiguous'),
                (linked[:20] + bytes(20) + linked[40:], old, 'cover_apply_icon_ambiguous'),
                (linked, None, 'cover_apply_previous_unknown')):
            program = bytearray(data)
            with self.assertRaises(ap.ApplyRefused) as refused:
                ap.replace_window_icon(program, previous, new)
            self.assertEqual(refused.exception.reason, reason)
            self.assertEqual(bytes(program), data)


class AdventurePackTests(unittest.TestCase):
    def test_the_appended_pack_keeps_every_member_when_the_program_changes_length(self):
        from retrorecomp.scummvm_export import PACK_MAGIC
        program = b'MZ' + b'p' * 500
        members = [('GAME.000', b'data-one' * 40), ('.rr/manifest', b'gameid=x')]
        out, entries = bytearray(program), []
        for name, payload in members:
            entries.append((name, len(out), len(payload)))
            out += payload
        index = len(out)
        for name, start, size in entries:
            out += struct.pack('<H', len(name)) + name.encode() + struct.pack('<QQ', start, size)
        out += PACK_MAGIC + struct.pack('<QQ', index, len(out) - index)
        data = bytes(out)
        found_program, found = ap.split_pack(data)
        self.assertEqual((found_program, found), (program, entries))
        longer = ap.join_pack(program + b'grown' * 33, data, found)
        self.assertEqual(ap.members_digest(longer, ap.split_pack(longer)[1]), ap.members_digest(data, entries))
        self.assertEqual(ap.split_pack(longer)[0], program + b'grown' * 33)
        self.assertEqual(ap.split_pack(b'MZ plain program'), (b'MZ plain program', None))


class ImageEndTests(unittest.TestCase):
    def test_a_pe_programs_own_bytes_end_with_its_last_section(self):
        pe = 0x80
        data = bytearray(0x400)
        data[:2] = b'MZ'
        struct.pack_into('<I', data, 0x3c, pe)
        data[pe:pe + 4] = b'PE\0\0'
        struct.pack_into('<H', data, pe + 6, 1)            # one section
        struct.pack_into('<H', data, pe + 20, 0xf0)        # the optional header's size
        table = pe + 24 + 0xf0
        struct.pack_into('<II', data, table + 16, 0x100, 0x300)     # 0x100 bytes at 0x300: the program ends at 0x400
        self.assertEqual(ap.image_end(bytes(data)), 0x400)
        self.assertEqual(ap.image_end(bytes(data) + b'disc data'), 0x400)    # what follows is not the program's
        self.assertIsNone(ap.image_end(b'neither a PE nor an ELF'))


class ApplyTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.games = self.root / 'Games'
        self.games.mkdir()
        self.old_icon = square((200, 0, 0, 255))
        # An authored « Linux » export: no PE, not packed, the window icon linked in, its launcher icon beside it.
        self.exe = self.games / 'Game'
        self.exe.write_bytes(b'\x7fELF\x02\x01' + b'\0' * 2000 + ap.window_bitmap(self.old_icon) + b'end of program')
        launchers = self.games / 'datas' / 'launchers'
        launchers.mkdir(parents=True)
        (launchers / ('a' * 64 + '.png')).write_bytes(self.old_icon)
        self.report = self.root / 'report' / 'conversion-report.json'
        self.report.parent.mkdir()
        digest = hashlib.sha256(self.exe.read_bytes()).hexdigest()
        self.report.write_text(json.dumps({
            'rom': {'sha256': 'a' * 64}, 'executable': 'Game', 'packed_candidate_sha256': digest,
            'export_receipt': {'schema': 3, 'sha256': digest, 'request': 'r', 'game': 'g', 'host': 'h', 'build': 'b'},
            'artwork': {'tags': []}}), encoding='utf-8')
        self.game = Game(executable=str(self.exe), system='gb', identity='a' * 64, title='Game', report=str(self.report))
        self.work = self.root / 'work'
        self.work.mkdir()
        # The authored program is no real ELF: its own bytes are all of it (image_end is checked on its own below).
        patcher = patch.object(ap, 'image_end', side_effect=len)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.passed = lambda system, exe, folder: {'passed': True, 'frames': 300, 'exit_code': 0, 'evidence': 'ok',
                                                   'command': [exe.name]}

    def apply(self, **options):
        return ap.apply_cover(self.game, png((0, 0, 200, 255)), work=self.work,
                              **{'start': self.passed, **options})

    def test_the_icon_changes_the_receipt_follows_and_the_replay_is_not_claimed(self):
        before = self.exe.read_bytes()
        outcome = self.apply()
        self.assertTrue(outcome.applied, outcome)
        after = self.exe.read_bytes()
        self.assertEqual(len(after), len(before))
        self.assertNotEqual(after, before)
        self.assertEqual(Path(str(self.exe) + ap.BACKUP).read_bytes(), before)       # one level kept for the undo
        report = json.loads(self.report.read_text(encoding='utf-8'))
        record = report['cover_applied']
        self.assertEqual(record['previous_sha256'], hashlib.sha256(before).hexdigest())
        self.assertEqual(record['new_sha256'], hashlib.sha256(after).hexdigest())
        self.assertEqual(report['export_receipt']['sha256'], record['new_sha256'])      # the next conversion finds it its own
        self.assertEqual(report['packed_candidate_sha256'], record['previous_sha256'])  # the replayed bytes keep their name
        self.assertFalse(record['replayed'])
        self.assertTrue(record['start_check']['passed'])
        self.assertEqual(record['window_icon'], 'replaced')
        self.assertFalse(list(self.work.iterdir()))                                     # nothing left in the work folder
        # The undo brings the previous file and receipt back, and consumes the backup.
        undone = ap.undo_cover(self.game)
        self.assertTrue(undone.applied, undone)
        self.assertEqual(self.exe.read_bytes(), before)
        self.assertFalse(Path(str(self.exe) + ap.BACKUP).exists())
        report = json.loads(self.report.read_text(encoding='utf-8'))
        self.assertNotIn('cover_applied', report)
        self.assertEqual(report['export_receipt']['sha256'], hashlib.sha256(before).hexdigest())
        self.assertEqual(ap.undo_cover(self.game).reason, 'cover_undo_nothing')

    def test_an_export_with_a_packed_icon_shows_the_new_cover(self):
        self.exe.write_bytes(b'\x7fELF\x02\x01' + b'\0' * 2000 + PackedIconTests.linked(self.old_icon) + b'end of program')
        report = json.loads(self.report.read_text(encoding='utf-8'))
        report['export_receipt']['sha256'] = report['packed_candidate_sha256'] = hashlib.sha256(self.exe.read_bytes()).hexdigest()
        self.report.write_text(json.dumps(report), encoding='utf-8')
        outcome = self.apply()
        self.assertTrue(outcome.applied, outcome)
        self.assertEqual(outcome.record['window_icon'], 'replaced')
        square_now = ap.icon_files(png((0, 0, 200, 255)), report, 'gb', self.work / 'icon')[1]
        self.assertIn(PackedIconTests.linked(square_now), self.exe.read_bytes())
        if os.name != 'nt':                                                # only Linux has launchers: theirs follows
            launcher = self.games / 'datas' / 'launchers' / ('a' * 64 + '.png')
            self.assertEqual(launcher.read_bytes(), square_now)

    def replayed(self):
        """What the next conversion concludes about the published file (freshness.published_was_replayed)."""
        report = json.loads(self.report.read_text(encoding='utf-8'))
        digest = hashlib.sha256(self.exe.read_bytes()).hexdigest()
        return published_was_replayed(report, digest) and report['export_receipt']['sha256'] == digest

    def test_what_a_game_keeps_of_its_original_stays_with_the_trailer(self):
        self.test_the_identity_trailer_is_set_apart_and_put_back_byte_for_byte({'Game.tap': b'a tape the program never reads'})

    def test_the_identity_trailer_is_set_apart_and_put_back_byte_for_byte(self, original=None):
        # Since 1.11.0 the published file is the replayed program with its identity trailer (export_identity) after it: a
        # cover changes the program only, and what the lobby and a rebuilt report read stays exactly as it was.
        from retrorecomp import export_identity, kept_original
        program = self.exe.read_bytes()
        export_identity.append(self.exe, {'version': '1.11.0', 'system': {'id': 'gb'}, 'rom': {'sha256': 'a' * 64}})
        if original:
            self.exe.write_bytes(kept_original.insert(self.exe.read_bytes(), original))
        published = self.exe.read_bytes()
        kept = published[len(program):]
        report = json.loads(self.report.read_text(encoding='utf-8'))
        report['packed_candidate_sha256'] = hashlib.sha256(program).hexdigest()
        report['identity_trailer'] = {'schema': 1, 'bytes': len(kept), 'program_sha256': report['packed_candidate_sha256'],
                                      'sha256': hashlib.sha256(published).hexdigest()}
        report['export_receipt']['sha256'] = report['identity_trailer']['sha256']
        self.report.write_text(json.dumps(report), encoding='utf-8')
        self.assertTrue(self.replayed())
        seen = []
        outcome = self.apply(start=lambda system, exe, folder: seen.append(exe.read_bytes()) or self.passed(system, exe, folder))
        self.assertTrue(outcome.applied, outcome)
        after = self.exe.read_bytes()
        self.assertTrue(after.endswith(kept))
        self.assertNotEqual(after[:-len(kept)], program)                     # the icon did change
        self.assertEqual(kept_original.read(self.exe), original or {})
        self.assertEqual(export_identity.split(after)[1], export_identity.split(published)[1])
        self.assertEqual(seen, [after])                                      # the start check ran the file as published
        self.assertTrue(self.replayed())
        self.assertTrue(ap.undo_cover(self.game).applied)
        self.assertEqual(self.exe.read_bytes(), published)
        self.assertTrue(self.replayed())

    def test_covers_over_covers_keep_the_chain_back_to_the_replayed_file_and_undo_gives_it_back(self):
        replayed_file = self.exe.read_bytes()
        candidate = hashlib.sha256(replayed_file).hexdigest()
        self.assertTrue(self.replayed())                                   # the replayed file itself
        self.assertTrue(self.apply().applied)
        first_cover = self.exe.read_bytes()
        self.assertTrue(self.replayed())
        # The next apply finds the icon the file now carries: on Linux the launcher's (written by the apply), on Windows
        # the icon resource, which this authored ELF has not, so the test writes the launcher's.
        report = json.loads(self.report.read_text(encoding='utf-8'))
        square_now = ap.icon_files(png((0, 0, 200, 255)), report, 'gb', self.work / 'icon')[1]
        (self.games / 'datas' / 'launchers' / ('a' * 64 + '.png')).write_bytes(square_now)
        outcome = ap.apply_cover(self.game, png((0, 200, 0, 255)), work=self.work, start=self.passed)
        self.assertTrue(outcome.applied, outcome)
        self.assertTrue(self.replayed())                                   # two covers, still the replayed program
        record = json.loads(self.report.read_text(encoding='utf-8'))['cover_applied']
        self.assertEqual(record['previous_sha256'], hashlib.sha256(first_cover).hexdigest())
        self.assertEqual(record['first_previous_sha256'], candidate)
        self.assertTrue(ap.undo_cover(self.game).applied)                  # back to the first cover, record and all
        self.assertEqual(self.exe.read_bytes(), first_cover)
        self.assertTrue(self.replayed())
        # Anything else is refused: other bytes, even with a receipt that names them, or a chain from another file.
        report = json.loads(self.report.read_text(encoding='utf-8'))
        other = hashlib.sha256(b'other bytes').hexdigest()
        self.assertFalse(published_was_replayed(report, other))
        report['cover_applied']['previous_sha256'] = report['cover_applied']['first_previous_sha256'] = other
        self.assertFalse(published_was_replayed(report, report['cover_applied']['new_sha256']))
        self.assertFalse(published_was_replayed({'packed_candidate_sha256': candidate}, other))
        self.assertTrue(published_was_replayed({}, other))                  # a report that names no replayed file

    def test_a_game_is_left_as_it_is_when_it_changed_runs_or_fails_its_start(self):
        before = self.exe.read_bytes()
        failing = lambda system, exe, folder: {'passed': False, 'detail': 'exit 3'}    # noqa: E731
        for options, reason in (({'busy': lambda game: True}, 'cover_apply_busy'),
                                ({'start': failing}, 'cover_apply_start_failed')):
            outcome = self.apply(**options)
            self.assertEqual((outcome.applied, outcome.reason), (False, reason))
            self.assertEqual(self.exe.read_bytes(), before)
            self.assertFalse(Path(str(self.exe) + ap.BACKUP).exists())
        self.exe.write_bytes(before + b'changed by someone')
        self.assertEqual(self.apply().reason, 'cover_apply_not_ours')
        # Data after the program other than an adventure's pack (a PlayStation or PC Engine CD disc): never rewritten.
        self.exe.write_bytes(before)
        with patch.object(ap, 'image_end', side_effect=lambda data: len(data) - 10):
            self.assertEqual(self.apply().reason, 'cover_apply_overlay')
        self.assertEqual(self.exe.read_bytes(), before)

    # --- a disc held after the program -----------------------------------------------------------------------------------

    def hold_psx_disc(self):
        """The authored program followed by a PlayStation pack as psx_pack.write_embedded lays it out: a sheet, a raw track
        and an EBOOT disc (its header, block table and two blocks), then the manifest and its trailer."""
        from retrorecomp import psx_pack
        out = bytearray(self.exe.read_bytes())
        lines = []
        cue = b'FILE "disc1-1.bin" BINARY\r\n  TRACK 01 MODE2/2352\r\n    INDEX 01 00:00:00\r\n'
        lines.append(f'file disc1.cue raw 0 {len(out)} {len(cue)}')
        out += cue
        track = bytes(range(256)) * 40
        lines.append(f'file disc1-1.bin raw 0 {len(out)} {len(track)}')
        out += track
        base = len(out)
        image = base + 0x28                                        # the EBOOT's own header comes first
        out += b'\0PBP' + b'h' * 0x24 + b'\0' * 0x4000
        out += struct.pack('<IH26x', 0, 100) + struct.pack('<IH26x', 100, 50)
        data = len(out)
        out += b'b' * 100 + b'c' * 50 + b'tail of the EBOOT'
        lines.append(f'file disc2-1.bin pbp 0 {image} {data} 2 {2 * 16 * 2352}')
        lines += ['disc disc1.cue', 'disc disc2-1.bin']
        manifest = psx_pack._manifest(lines)
        offset = len(out)
        out += manifest + psx_pack._trailer(offset, len(manifest))
        self.exe.write_bytes(bytes(out))
        self.receipt_names_the_file()

    def hold_pcecd_disc(self):
        out = bytearray(self.exe.read_bytes())
        offset, disc = len(out), b'CHD disc bytes' * 500
        out += disc + b'd' * 64 + struct.pack('<QQ', offset, len(disc)) + b'RRPCECD1'
        self.exe.write_bytes(bytes(out))
        self.receipt_names_the_file()

    def hold_disc_pack(self, compress=False):
        from retrorecomp import disc_pack
        from tests.test_disc_pack import cooked
        disc = cooked(self.work)
        self.addCleanup(disc.close)
        program = self.work / 'program'
        program.write_bytes(self.exe.read_bytes())
        disc_pack.write([disc], self.exe, program, compress=compress)
        self.receipt_names_the_file()

    def hold_small_pack(self):
        self.hold_disc_pack(compress=True)

    def receipt_names_the_file(self):
        report = json.loads(self.report.read_text(encoding='utf-8'))
        digest = hashlib.sha256(self.exe.read_bytes()).hexdigest()
        report['packed_candidate_sha256'] = report['export_receipt']['sha256'] = digest
        self.report.write_text(json.dumps(report), encoding='utf-8')

    def members(self, path):
        """Each disc file's name and the bytes the runtime reads for it, read as the runtime finds them."""
        disc = ap.held_disc(path)
        with open(path, 'rb') as stream:
            return [(name, ap._read_at(stream, start, end - start)) for name, start, end in ap._member_ranges(stream, disc)]

    def test_a_held_disc_keeps_every_file_when_the_program_changes_length(self):
        for hold, kind, count in ((self.hold_psx_disc, 'psx', 3), (self.hold_pcecd_disc, 'pcecd', 1), (self.hold_disc_pack, 'pack', 1), (self.hold_small_pack, 'pack', 1)):
            with self.subTest(kind):
                self.setUp()
                hold()
                disc = ap.held_disc(self.exe)
                self.assertEqual((disc.kind, len(disc.files)), (kind, count))
                program = self.exe.read_bytes()[:disc.program_end]
                self.assertTrue(program.endswith(b'end of program'))
                grown = self.work / 'grown'
                grown.write_bytes(program + b'grown' * 33)
                record = ap.append_disc(grown, self.exe, disc)
                self.assertEqual(record['index_offsets_moved_by'], 165)
                self.assertEqual(record['members_sha256'], record['members_sha256_after'])
                self.assertEqual(record['payload_sha256_before'], record['payload_sha256_after'])
                self.assertEqual(self.members(grown), self.members(self.exe))      # the same bytes where the runtime reads
                moved = ap.held_disc(grown)
                self.assertEqual(moved.program, program + b'grown' * 33)
                self.assertEqual([f[2][0] for f in moved.files], [f[2][0] + 165 for f in disc.files])
                if kind == 'pack':
                    from retrorecomp import disc_pack
                    self.assertEqual(disc_pack.find(grown).discs, disc_pack.find(self.exe).discs)
                if kind == 'pcecd':
                    self.assertEqual(grown.read_bytes()[-88:-24], b'd' * 64)        # the disc's digest travels as it was

    def test_a_playstation_game_gets_its_cover_and_keeps_its_disc_and_undo_gives_the_file_back(self):
        self.game = Game(executable=str(self.exe), system='psx', identity='a' * 64, title='Game', report=str(self.report))
        self.hold_psx_disc()
        before = self.exe.read_bytes()
        seen = []
        outcome = self.apply(start=lambda system, exe, folder: seen.append(exe.read_bytes()) or self.passed(system, exe, folder))
        self.assertTrue(outcome.applied, outcome)
        after = self.exe.read_bytes()
        self.assertEqual(seen, [after])                                    # the start check ran the file as published
        self.assertNotEqual(after, before)
        self.assertEqual(self.members(self.exe), self.members(Path(str(self.exe) + ap.BACKUP)))
        record = outcome.record['appended_pack']
        self.assertEqual((record['kind'], record['members'], record['index_offsets_moved_by']), ('psx', 3, 0))
        self.assertEqual(after[-24:-16], b'RRPSXPK1')                       # the runtime's last 24 bytes: its pack
        self.assertTrue(ap.undo_cover(self.game).applied)
        self.assertEqual(self.exe.read_bytes(), before)

    def test_a_disc_game_with_a_trailer_after_its_disc_or_a_pack_we_do_not_write_is_left_as_it_is(self):
        from retrorecomp import export_identity
        self.game = Game(executable=str(self.exe), system='psx', identity='a' * 64, title='Game', report=str(self.report))
        self.hold_psx_disc()
        export_identity.append(self.exe, {'version': '1.11.0', 'system': {'id': 'psx'}, 'rom': {'sha256': 'a' * 64}})
        self.receipt_names_the_file()
        before = self.exe.read_bytes()
        self.assertEqual(self.apply().reason, 'cover_apply_disc_trailer')    # 1.11.0's export: it does not start anyway
        self.assertEqual(self.exe.read_bytes(), before)
        self.assertFalse(Path(str(self.exe) + ap.BACKUP).exists())
        # A pack that names the player's files (a reference run's) is not an export's: never rewritten.
        from retrorecomp import psx_pack
        program = before[:ap.held_disc(self.exe, len(export_identity.split(before)[0])).program_end]
        manifest = psx_pack._manifest(['source 1 C:/disc.bin', 'file disc1-1.bin raw 1 0 2352', 'disc disc1-1.bin'])
        self.exe.write_bytes(program + manifest + psx_pack._trailer(len(program), len(manifest)))
        self.receipt_names_the_file()
        self.assertEqual(self.apply().reason, 'cover_apply_overlay')

    def test_the_report_names_the_published_file_after_the_apply_and_after_the_undo(self):
        report = json.loads(self.report.read_text(encoding='utf-8'))
        size = self.exe.stat().st_size
        report['packing'] = {'packed': False, 'unpacked': {'bytes': size * 2, 'sha256': 'b' * 64},
                             'published': {'bytes': size, 'sha256': report['packed_candidate_sha256']}, 'size_ratio': 0.5}
        self.report.write_text(json.dumps(report), encoding='utf-8')
        self.assertTrue(self.apply().applied)
        saved = json.loads(self.report.read_text(encoding='utf-8'))
        self.assertEqual(saved['packing']['published'],
                         {'bytes': self.exe.stat().st_size, 'sha256': hashlib.sha256(self.exe.read_bytes()).hexdigest()})
        self.assertTrue(ap.undo_cover(self.game).applied)
        saved = json.loads(self.report.read_text(encoding='utf-8'))
        self.assertEqual(saved['packing']['published']['sha256'], report['packed_candidate_sha256'])

    def test_every_machine_has_a_start_check(self):
        from retrorecomp.cover_start import command
        from retrorecomp.systems import ALL_PROFILES
        for profile in ALL_PROFILES:
            with self.subTest(profile.id):
                planned = command(profile.id, Path('game'), self.root, 300)
                self.assertIsNotNone(planned, 'a new machine joins cover_start.command with its own start')


if __name__ == '__main__':
    unittest.main()
