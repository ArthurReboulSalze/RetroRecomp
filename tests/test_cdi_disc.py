"""The Philips CD-i's disc and player ROM readers on discs and ROMs the test builds itself (no commercial disc, no player ROM, no
engine, no compiler).

The same authored disc is built as a CUE sheet with its BIN file and as a CHD (version 5, uncompressed): both must give the same label,
the same files and the same identity. The player ROMs are authored blobs whose hashes are put in the table for the test.
"""
from __future__ import annotations

import hashlib
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from retrorecomp import batch, cdi, cdi_conversion, cdi_disc, cdi_rom, cdi_static, core, disc_pack, firmware_search, queue_import, rom_sources  # noqa: E402
from retrorecomp.systems import UnsupportedConsoleError, get_profile, profile_for_path, registry  # noqa: E402

FRAME, SECTOR, SYNC = 2448, 2352, b'\x00' + b'\xff' * 10 + b'\x00'
LABEL, PATH_TABLE, ROOT, FOLDER, GAME = 16, 18, 19, 21, 22
SECTORS = 24


def be32(value: int) -> bytes:
    return value.to_bytes(4, 'big')


def label(standard: bytes = b'CD-I ', system: bytes = b'CD-RTOS') -> bytes:
    data = bytearray(2048)
    data[0], data[1:6], data[6] = 1, standard, 1
    data[8:40] = system.ljust(32)
    data[40:72] = b'Authored disc'.ljust(32)
    data[148:152] = be32(PATH_TABLE)
    data[318:446] = b'Retro-Recomp tests'.ljust(128)
    data[574:702] = b'CMDS/cdi_game'.ljust(128)
    data[813:829] = b'2026120212000000'
    return bytes(data)


def record(name: bytes, start: int, size: int, folder: bool = False) -> bytes:
    """A directory record: the ISO 9660 fields with their big-endian halves, then the CD-i's own (owner, attributes, file number)."""
    body = bytearray(33)
    body[6:10], body[14:18], body[32] = be32(start), be32(size), len(name)
    body += name + (b'' if len(name) % 2 else b'\0')
    body += bytes(4) + (b'\x80\x00' if folder else b'\x05\x55') + bytes(4)
    body[0] = len(body)
    return bytes(body)


def directory(start: int, size: int, *records: bytes) -> list[bytes]:
    """The sectors of a directory; a record never crosses a sector."""
    sectors, current = [], record(b'\0', start, size, True) + record(b'\1', start, size, True)
    for item in records:
        if len(current) + len(item) > 2048:
            sectors.append(current.ljust(2048, b'\0'))
            current = b''
        current += item
    return sectors + [current.ljust(2048, b'\0')]


def user_sectors(sector16: bytes) -> list[bytes]:
    data = [bytes(2048) for _ in range(SECTORS)]
    data[LABEL] = sector16
    data[PATH_TABLE] = (b'\x01\x00' + be32(ROOT) + b'\x00\x01\x00\x00').ljust(2048, b'\0')
    # Enough files for the root to need two sectors.
    files = [record(b'file%02d.rtf' % n, GAME, 2048) for n in range(40)]
    root = directory(ROOT, 4096, record(b'CMDS', FOLDER, 2048, True), *files)
    assert len(root) == 2
    data[ROOT:ROOT + 2] = root
    data[FOLDER] = directory(FOLDER, 2048, record(b'cdi_game', GAME, 3000))[0]
    data[GAME] = b'\x4a\xfc'.ljust(2048, b'\x11')
    return data


def raw_sector(user: bytes, lba: int, submode: int = 0x08, coding: int = 0) -> bytes:
    subheader = bytes([0, 0, submode, coding]) * 2
    bcd = lambda value: value // 10 << 4 | value % 10  # noqa: E731
    at = lba + 150
    return (SYNC + bytes([bcd(at // 4500), bcd(at // 75 % 60), bcd(at % 75), 2]) + subheader + user).ljust(SECTOR, b'\0')


def raw_sectors(sector16: bytes) -> list[bytes]:
    return [raw_sector(user, lba) for lba, user in enumerate(user_sectors(sector16))]


def write_cue(folder: Path, sector16: bytes, mode: str = 'MODE2/2352', name: str = 'disc') -> Path:
    (folder / f'{name}.bin').write_bytes(b''.join(raw_sectors(sector16)))
    sheet = folder / f'{name}.cue'
    sheet.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 {mode}\n    INDEX 01 00:00:00\n', encoding='utf-8')
    return sheet


def write_audio_cue(folder: Path, name: str) -> Path:
    """A music CD: one audio track."""
    (folder / f'{name}.bin').write_bytes(bytes(range(256)) * (SECTOR * 8 // 256))
    sheet = folder / f'{name}.cue'
    sheet.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 AUDIO\n    INDEX 01 00:00:00\n', encoding='utf-8')
    return sheet


def write_chd(folder: Path, sector16: bytes, name: str = 'disc', kind: str = 'MODE2_RAW') -> Path:
    """A version 5 CHD without compression: the header, the metadata, the map of hunk positions, the hunks."""
    frames = [sector + bytes(FRAME - SECTOR) for sector in raw_sectors(sector16)]
    per_hunk = 8
    frames += [bytes(FRAME)] * (-len(frames) % per_hunk)
    hunk_bytes = FRAME * per_hunk
    hunks = len(frames) // per_hunk
    meta = f'TRACK:1 TYPE:{kind} SUBTYPE:NONE FRAMES:{SECTORS} PREGAP:0 PGTYPE:MODE1 PGSUB:NONE POSTGAP:0'.encode() + b'\0'
    meta_at = 124
    map_at = meta_at + 16 + len(meta)
    first = -(-(map_at + 4 * hunks) // hunk_bytes)           # an uncompressed map gives positions in whole hunks
    header = (b'MComprHD' + be32(124) + be32(5) + bytes(16) + (len(frames) * FRAME).to_bytes(8, 'big') + map_at.to_bytes(8, 'big')
              + meta_at.to_bytes(8, 'big') + be32(hunk_bytes) + be32(FRAME) + bytes(60))
    assert len(header) == 124
    metadata = b'CHT2' + b'\x01' + len(meta).to_bytes(3, 'big') + bytes(8) + meta
    body = header + metadata + b''.join(be32(first + n) for n in range(hunks))
    path = folder / f'{name}.chd'
    path.write_bytes(body.ljust(first * hunk_bytes, b'\0') + b''.join(frames))
    return path


class Scratch(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)


class DiscReaderTests(Scratch):
    def test_a_cue_set_and_a_chd_of_one_disc_give_the_same_label_and_files(self):
        for path in (write_cue(self.folder, label()), write_chd(self.folder, label())):
            with self.subTest(path.suffix):
                identity = cdi_disc.describe(path)
                self.assertEqual((identity.label.system_id, identity.label.volume_id, identity.label.application, identity.label.created),
                                 ('CD-RTOS', 'Authored disc', 'CMDS/cdi_game', '20261202120000'))
                self.assertEqual(identity.metadata()['tracks'], 1)
                disc = cdi_disc.open_disc(path)
                self.addCleanup(disc.close)
                names = [item.name for item in cdi_disc.listdir(disc, cdi_disc.root(disc))]
                self.assertEqual((len(names), names[0], names[-1]), (41, 'CMDS', 'file39.rtf'))
                game = cdi_disc.find(disc, identity.label.application)
                self.assertEqual((game.start, game.size, game.folder), (GAME, 3000, False))
                self.assertTrue(cdi_disc.find(disc, 'cmds').folder)
                self.assertIsNone(cdi_disc.find(disc, 'CMDS/absent'))
                self.assertIsNone(cdi_disc.find(disc, 'file00.rtf/inside'))

    def test_the_input_is_the_disc_and_its_identity_covers_every_sector(self):
        item = cdi.read_input(write_cue(self.folder, label()))
        self.assertEqual((item.title, item.metadata()['system'], item.region), ('Authored disc', 'cdi', None))
        self.assertEqual(item.size, sum(p.stat().st_size for p in (self.folder / 'disc.cue', self.folder / 'disc.bin')))
        image = self.folder / 'disc.bin'
        data = bytearray(image.read_bytes())
        data[-1] ^= 1
        before = item.sha256
        image.write_bytes(data)
        self.assertNotEqual(before, cdi.read_input(self.folder / 'disc.cue').sha256)

    def test_a_dump_without_sub_headers_is_refused_with_its_reason(self):
        path = self.folder / 'disc.iso'
        path.write_bytes(b''.join(user_sectors(label())))
        self.assertIn('sub-headers', cdi.recognise(path))
        with self.assertRaisesRegex(core.ConversionError, 'sub-headers'):
            cdi.read_input(path)

    def test_a_bridge_disc_is_refused_with_its_reason(self):
        self.assertIn('Bridge', cdi.recognise(write_cue(self.folder, label(b'CD001', b'CD-RTOS CD-BRIDGE'))))

    def test_another_machines_disc_is_left_alone(self):
        for number, sector in enumerate((label(b'CD001', b'PLAYSTATION'), bytes(2048))):
            with self.subTest(number):
                self.assertIsNone(cdi.recognise(write_cue(self.folder, sector, name=f'other{number}')))
        short = self.folder / 'short.iso'
        short.write_bytes(bytes(2048))
        self.assertIsNone(cdi.recognise(short))
        self.assertIsNone(cdi.recognise(self.folder / 'absent.chd'))

    def test_a_sheet_naming_its_track_cdi_is_the_same_disc(self):
        """Redump's CD-i sheets say CDI/2352: the same sectors, so the same disc and the same identity."""
        plain = cdi.read_input(write_cue(self.folder, label(), name='plain'))
        named = write_cue(self.folder, label(), mode='CDI/2352', name='named')
        self.assertIs(cdi.recognise(named), True)
        self.assertEqual(cdi.read_input(named).sha256, plain.sha256)

    def test_a_cd_i_disc_never_ends_as_an_unknown_system(self):
        """Every disc the CD-i cannot take names the machine and says why, in the window's row."""
        ready = self.ready_disc('ready')
        swapped = self.ready_disc('swapped', swap=True)                # as a CHD gives the pregap of an audio track
        iso = self.folder / 'plain.iso'
        iso.write_bytes(b''.join(user_sectors(label())))
        for path, key, words in ((ready, 'cdi_ready', 'CD-i Ready'), (swapped, 'cdi_ready', 'CD-i Ready'),
                                 (write_cue(self.folder, label(b'CD001', b'CD-RTOS CD-BRIDGE'), name='bridge'), 'cdi_bridge', 'Bridge'),
                                 (write_cue(self.folder, label(system=b'OTHER'), name='label'), 'cdi_label', 'OTHER'),
                                 (iso, 'cdi_iso', 'sub-headers')):
            with self.subTest(path.name):
                row = batch.identify(path)
                self.assertEqual((row.system, row.refusal, row.unknown, row.skipped), ('cdi', key, False, False))
                self.assertIn(words, row.error)

    def ready_disc(self, name: str, swap: bool = False) -> Path:
        """An audio first track whose pregap holds the label, as a CD-i Ready disc does."""
        sectors = raw_sectors(label())
        if swap:
            sectors = [bytes(b for pair in zip(sector[1::2], sector[0::2]) for b in pair) for sector in sectors]
        (self.folder / f'{name}.bin').write_bytes(b''.join(sectors) + bytes(SECTOR * 4))
        sheet = self.folder / f'{name}.cue'
        sheet.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 AUDIO\n    INDEX 00 00:00:00\n    INDEX 01 00:00:{SECTORS:02d}\n', encoding='utf-8')
        return sheet

    def test_a_damaged_directory_is_an_error_never_a_list(self):
        sheet = write_cue(self.folder, label())
        image = self.folder / 'disc.bin'
        data = bytearray(image.read_bytes())
        data[ROOT * SECTOR + 24] = 20                        # a record shorter than its fixed part
        image.write_bytes(data)
        disc = cdi_disc.open_disc(sheet)
        self.addCleanup(disc.close)
        with self.assertRaisesRegex(cdi_disc.DiscError, 'damaged directory'):
            cdi_disc.listdir(disc, ROOT)


class DiscSetTests(Scratch):
    """The discs of one game (« (Disc 1) », « (Disc 2) ») are one row; the converted game holds the first one."""

    def disc(self, number: int, sector: bytes | None = None, mode: str = 'MODE2/2352', game: str = 'Two Discs (Europe)') -> Path:
        name = f'{game} (Disc {number})'
        data = bytearray(label() if sector is None else sector)
        data[2000] = number                                  # the discs of a game differ
        return write_cue(self.folder, bytes(data), mode=mode, name=name)

    def queue(self, paths) -> list:
        files, logs = queue_import.expand_paths(paths, lambda key, **values: (key, values))
        return [files, logs]

    def test_two_discs_are_one_row_and_one_game_holding_both(self):
        first, second = self.disc(1), self.disc(2, mode='CDI/2352')
        files, logs = self.queue([second, first])
        self.assertEqual(len(files), 1)
        self.assertEqual(files[0].suffix, '.m3u')
        self.assertIn(('cdi_set_queued', {'title': 'Two Discs (Europe)', 'count': 2}), logs)
        row = batch.identify(files[0])
        self.assertEqual((row.system, row.title, row.error), ('cdi', 'Two Discs', ''))
        item = cdi.read_input(files[0])
        self.assertEqual((item.discs, tuple(m.resolve() for m in item.members)), (2, (first.resolve(), second.resolve())))   # 8.3 temp names
        self.assertEqual(row.sha256, item.sha256)                      # both discs make the game's identity; one disc keeps its own
        self.assertNotIn(item.sha256, (cdi.read_input(first).sha256, cdi.read_input(second).sha256))
        self.assertEqual(item.disc_sha256, cdi.read_input(first).sha256)
        discs = [cdi_disc.open_disc(member) for member in item.members]
        for disc in discs:
            self.addCleanup(disc.close)
        held = disc_pack.write(discs, self.folder / 'game.pack')
        self.assertEqual(len(held.discs), 2)
        self.assertEqual(self.queue([self.folder])[0], files)          # the folder gives the same one row

    def test_an_unreadable_first_disc_refuses_the_set_as_a_cd_i_row(self):
        discs = [self.disc(1, game='Broken'), self.disc(2, game='Broken')]
        (self.folder / 'Broken (Disc 1).bin').unlink()
        files, _ = self.queue(discs)
        self.assertEqual(len(files), 1)
        row = batch.identify(files[0])
        self.assertEqual((row.system, row.refusal, row.unknown), ('cdi', 'cdi_set', False))
        self.assertIn('Disc 1 of 2', row.error)
        self.assertIn('missing', row.error)

    def test_a_later_disc_that_cannot_be_read_is_left_out_and_named(self):
        """The good discs make the game; the line in the log names the other one and why, on a first drop and on the next."""
        for kind in ('missing', 'cooked'):
            with self.subTest(kind):
                game = f'Partial {kind}'
                first, second = self.disc(1, game=game), self.disc(2, game=game)
                if kind == 'missing':
                    (self.folder / f'{game} (Disc 2).bin').unlink()
                else:                                               # a dump of 2,048-byte sectors: the sub-headers are lost
                    (self.folder / f'{game} (Disc 2).bin').write_bytes(b''.join(user_sectors(label())))
                    second.write_text(f'FILE "{game} (Disc 2).bin" BINARY\n  TRACK 01 MODE1/2048\n    INDEX 01 00:00:00\n', encoding='utf-8')
                for attempt in ('first', 'again'):
                    files, logs = self.queue([first, second])
                    self.assertEqual(len(files), 1)
                    self.assertEqual([key for key, _ in logs], ['cdi_set_left_out'], attempt)     # one line for the set
                    values = logs[0][1]
                    self.assertEqual((values['number'], values['count'], values['name']), (2, 2, second.name))
                    self.assertIn('missing' if kind == 'missing' else 'sub-headers', values['why'])
                    row = batch.identify_all(files[0])[0]
                    self.assertEqual((row.system, row.error), ('cdi', ''))
                item = cdi.read_input(files[0])
                self.assertEqual((item.discs, [disc[:2] for disc in item.left_out]), (1, [(2, second.name)]))
                self.assertEqual(item.sha256, cdi.read_input(first).sha256)        # one disc in the game: that disc's identity

    def openings(self, action):
        with mock.patch.object(cdi_disc, 'open_disc', wraps=cdi_disc.open_disc) as opened:
            result = action()
        return result, [Path(call.args[0]).name.casefold() for call in opened.call_args_list]

    def test_recognising_a_set_opens_no_more_than_it_needs(self):
        """A drop must not read other machines' discs again (the scan memory is asked first, and a disc is opened once)."""
        other = [self.other('Far (Disc 1)'), self.other('Far (Disc 2)')]
        files, opened = self.openings(lambda: rom_sources.disk_sets(other).paths)
        self.assertEqual((files, opened), (other, [other[0].name.casefold()]))
        playlist = self.folder / 'Far.m3u'
        playlist.write_text(''.join(f'{disc.name}\n' for disc in other), encoding='utf-8')
        files, opened = self.openings(lambda: rom_sources.disk_sets([*other, playlist]).paths)
        self.assertEqual((files, opened), ([*other, playlist], [other[0].name.casefold()]))
        from retrorecomp import disc_digests
        # a machine that groups no discs (the PlayStation groups its own since 1.15.7: its remembered playlist keeps them)
        with mock.patch.object(disc_digests, 'known_identity', return_value={'system': 'saturn'}):
            files, opened = self.openings(lambda: rom_sources.disk_sets([*other, playlist]).paths)
        self.assertEqual((files, opened), ([*other, playlist], []))

    def test_a_cd_i_set_already_scanned_is_grouped_without_opening_a_disc(self):
        discs = [self.disc(1, game='Again'), self.disc(2, game='Again')]
        files, _ = self.queue(discs)
        self.assertEqual(batch.identify_all(files[0])[0].system, 'cdi')
        again, opened = self.openings(lambda: self.queue(discs)[0])
        self.assertEqual((again, opened), (files, []))

    def test_a_set_of_another_machine_is_left_as_its_files(self):
        discs = [self.disc(number, sector=label(b'CD001', b'PLAYSTATION'), game='Other') for number in (1, 2)]
        files, logs = self.queue(discs)
        self.assertEqual(files, discs)
        self.assertEqual(logs, [])
        playlist = self.folder / 'Own.m3u'
        playlist.write_text(''.join(f'{disc.name}\n' for disc in discs), encoding='utf-8')
        self.assertIsNone(rom_sources.playlist_owner(playlist))        # a shared suffix names no machine

    def other(self, name: str, system: bytes = b'PLAYSTATION') -> Path:
        """Another machine's disc."""
        return write_cue(self.folder, label(b'CD001', system), name=name)

    def test_the_queue_of_another_machine_is_what_it_was(self):
        """A CUE sheet is every disc machine's: a player's own M3U takes its discs out of the queue only when they are CD-i's (a machine
        that reads no playlist would be left with none), and a set that is not the CD-i's keeps the order of the drop."""
        second, alone, first = self.other('Night (Disc 2)'), self.other('Beta'), self.other('Night (Disc 1)')
        self.assertEqual(self.queue([second, alone, first]), [[second, alone, first], []])
        playlist = self.folder / 'Night.m3u'
        playlist.write_text(f'{first.name}\n{second.name}\n', encoding='utf-8')
        single = self.folder / 'Beta.m3u'
        single.write_text(f'{alone.name}\n', encoding='utf-8')
        dropped = [first, second, alone, playlist, single]
        self.assertEqual(rom_sources.disk_sets(dropped).paths, dropped)

    def test_a_players_own_cd_i_playlist_stands_for_its_discs(self):
        discs = [self.disc(1), self.disc(2)]
        playlist = self.folder / 'Mine.m3u'
        playlist.write_text(''.join(f'{disc.name}\n' for disc in discs), encoding='utf-8')
        self.assertEqual(rom_sources.disk_sets([*discs, playlist]).paths, [playlist])

    def test_two_editions_are_never_one_set(self):
        for names in (('Game (Disc 1) (USA)', 'Game (Disc 2) (Japan)'), ('Rev (Europe) (Disc 1) (Rev A)', 'Rev (Europe) (Disc 2)')):
            with self.subTest(names):
                discs = [write_cue(self.folder, label(), name=name) for name in names]
                sets = rom_sources.disk_sets(discs)
                self.assertEqual((sets.paths, sets.grouped), (discs, 0))
        same = [write_cue(self.folder, label(), name=f'One (Disc {number}) (Rev A)') for number in (1, 2)]
        self.assertEqual(rom_sources.disk_sets(same).grouped, 1)
        # Floppies keep their rule: what follows the number says what is on the disk, not which game it is.
        self.assertEqual(rom_sources.disk_tag('Game (Disk 1 of 2)(System).dim')[:2], ('Game', ''))

    def test_a_lone_roman_numeral_is_not_a_ninth_disc(self):
        disc = write_cue(self.folder, label(), name='Saga (Disc I)')
        sets = rom_sources.disk_sets([disc])
        self.assertEqual((sets.paths, sets.incomplete), ([disc], []))

    def test_the_first_disc_decides_the_set(self):
        """The game starts from disc 1: a later disc the player could not start never takes it away, it goes in with it."""
        video = label(b'CD001', b'CD-RTOS CD-BRIDGE')
        # disc 2 is a film disc: one row, both discs
        first, second = self.disc(1, game='Extra'), self.disc(2, sector=video, game='Extra')
        files, _ = self.queue([first, second])
        row = batch.identify(files[0])
        self.assertEqual((len(files), row.system, row.error, cdi.read_input(files[0]).discs), (1, 'cdi', '', 2))
        # disc 2 is another machine's: not one game, each disc its own row
        first, second = self.disc(1, game='Mixed'), self.other('Mixed (Disc 2)')
        self.assertEqual(self.queue([first, second]), [[first, second], []])
        self.assertEqual(batch.identify(first).error, '')
        # disc 1 cannot be converted while disc 2 can: each on its own, as before
        first, second = self.disc(1, sector=video, game='Bonus'), self.disc(2, game='Bonus')
        self.assertEqual(self.queue([first, second]), [[first, second], []])
        self.assertEqual(batch.identify(second).error, '')
        # no disc can be converted: one row with the reason of disc 1
        discs = [self.disc(number, sector=video, game='Film') for number in (1, 2)]
        files, _ = self.queue(discs)
        row = batch.identify(files[0])
        self.assertEqual((len(files), row.system, row.refusal), (1, 'cdi', 'cdi_bridge'))
        self.assertIn('Disc 1 of 2', row.error)

    def test_a_players_own_playlist_of_cd_i_discs_is_read(self):
        discs = [self.disc(1), self.disc(2)]
        playlist = self.folder / 'Mine.m3u'
        playlist.write_text(''.join(f'{disc.name}\n' for disc in discs), encoding='utf-8')
        row = batch.identify(playlist)
        self.assertEqual((row.system, row.error, row.sha256), ('cdi', '', cdi.read_input(playlist).sha256))
        self.assertEqual(cdi.read_input(playlist).discs, 2)

    def test_an_audio_cd_is_named_and_never_an_unknown_system(self):
        for path in (write_audio_cue(self.folder, 'Songs'), write_chd(self.folder, label(), name='Music', kind='AUDIO')):
            with self.subTest(path.suffix):
                row = batch.identify(path)
                self.assertEqual((row.system, row.refusal, row.unknown, row.skipped), ('', 'audio_cd', False, True))
                self.assertIn('audio CD', row.error)

    def test_tosec_names_of_a_game_and_its_soundtrack_are_one_row(self):
        """The names of a player's set (16 December 2026): the groups after « (Disc n of m) » describe each disc, not an edition."""
        start = '7th Proof (1994)(Tests)(EU)'
        game = write_cue(self.folder, label(), name=f'{start}(Disc 1 of 2)[!][The Game][DVC][8110033V113 50404169 02]')
        music = write_audio_cue(self.folder, f'{start}(Disc 2 of 2)[!][The Music, Die Musik][CD-Audio]')
        files, _ = self.queue([music, game])
        self.assertEqual(len(files), 1)
        row = batch.identify(files[0])
        self.assertEqual((row.system, row.error), ('cdi', ''))
        self.assertEqual(tuple(m.resolve() for m in cdi.read_input(files[0]).members), (game.resolve(), music.resolve()))

    def test_tosec_names_of_a_game_on_two_discs_are_one_row(self):
        discs = [self.disc(number, game='Unused') for number in (1, 2)]
        names = [f'Creature Proof (1996)(Tests)(EU)(Disc {number} of 2)[DVC]' for number in (1, 2)]
        named = []
        for number, (disc, name) in enumerate(zip(discs, names), 1):
            data = bytearray(label())
            data[2000] = number
            named.append(write_cue(self.folder, bytes(data), name=name))
            disc.unlink()
        files, _ = self.queue(named)
        self.assertEqual((len(files), cdi.read_input(files[0]).discs), (1, 2))
        self.assertEqual(rom_sources.disk_tag('Game (EU)(Disc 1 of 2)[a].cue', disc=True)[1].strip(), '[a]')     # an alternate dump stays apart
        self.assertEqual(rom_sources.disk_tag('Game (EU)(Disc 1 of 2)[The Game][DVC].cue', disc=True)[1], '')
        self.assertEqual(rom_sources.disk_tag('Game (EU)(Disc 2 of 2)(Music Disc).cue', disc=True)[1], '')       # a media label
        self.assertEqual(rom_sources.disk_tag('Game (Disc 1) (USA) (Rev 1).cue', disc=True)[1], ' (USA) (Rev 1)')

    def test_a_disc_with_mpeg_video_is_told_from_its_sectors(self):
        sectors = raw_sectors(label())
        for name, extra, expected in (('plain', raw_sector(bytes(2048), SECTORS), []),
                                      ('film', raw_sector(bytes(2048), SECTORS, submode=0x62, coding=0x0F), [1]),
                                      ('sound', raw_sector(bytes(2048), SECTORS, submode=0x64, coding=0x7F), [1])):
            with self.subTest(name):
                (self.folder / f'{name}.bin').write_bytes(b''.join(sectors) + extra)
                sheet = self.folder / f'{name}.cue'
                sheet.write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='utf-8')
                disc = cdi_disc.open_disc(sheet)
                self.addCleanup(disc.close)
                disc_pack.write([disc], self.folder / f'{name}.pack')
                self.assertEqual(cdi_static.video_discs(self.folder / f'{name}.pack'), expected)


class PlayerRomTests(Scratch):
    """Authored ROMs: the table of the test holds their hashes, under the models of the real one."""

    def setUp(self):
        super().setUp()
        self.mono1 = b'\x00\x01' * (cdi_rom.ROM_BYTES // 2)
        self.second = bytes(range(256)) * (cdi_rom.ROM_BYTES // 256)
        self.dead = b'\xff' * cdi_rom.ROM_BYTES
        sha1 = lambda data: hashlib.sha1(data).hexdigest()  # noqa: E731
        known = (cdi_rom.KnownRom(sha1(self.mono1), 'First', 'panel'),
                 cdi_rom.KnownRom(sha1(self.second), 'Second', 'untried'),
                 cdi_rom.KnownRom(sha1(self.dead), 'Dead', 'untried', refused='it does not start'))
        for name, value in (('KNOWN', known), ('BY_SHA1', {rom.sha1: rom for rom in known})):
            patch = mock.patch.object(cdi_rom, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def write(self, name: str, data: bytes) -> Path:
        path = self.folder / name
        path.write_bytes(data)
        return path

    def test_a_rom_is_known_by_its_hash_whatever_its_name(self):
        plain = cdi_rom.scan(self.write('any name.bin', self.mono1))[0]
        self.assertEqual((plain.known.model, plain.data()), ('First', self.mono1))
        self.write('any name.bin', self.second)
        with self.assertRaisesRegex(cdi_rom.RomError, 'changed'):
            plain.data()

    def test_unknown_dead_and_wrong_size_files_are_refused_with_their_reason(self):
        for data, reason in ((b'\x55' * cdi_rom.ROM_BYTES, 'not a known'), (self.dead, 'does not start'), (b'short', '5 bytes')):
            with self.subTest(reason), self.assertRaisesRegex(cdi_rom.RomError, reason):
                cdi_rom.scan(self.write('x.rom', data))

    def test_a_zip_is_searched_by_the_hash_of_its_members(self):
        archive = self.folder / 'set.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            for name, data in (('mcu.bin', b'\0' * 8192), ('dead.rom', self.dead), ('renamed.rom', self.mono1)):
                out.writestr(name, data)
        found = cdi_rom.scan(archive)
        self.assertEqual([(rom.member, rom.known.model, rom.data()) for rom in found], [('renamed.rom', 'First', self.mono1)])
        with self.assertRaises(cdi_rom.RomError):
            cdi_rom.scan(self.write('broken.zip', b'not a zip'))
        self.assertEqual([hit[0] for hit in firmware_search.RECOGNISERS['cdi_player_rom'].check.identify(archive)], ['cdi_player_rom'])

    def test_the_table_order_decides(self):
        self.write('a.rom', self.second)
        self.write('z.rom', self.mono1)
        self.write('dead.rom', self.dead)
        self.assertEqual(cdi_rom.choose([self.folder]).known.model, 'First')
        self.assertIsNone(cdi.player_rom(None))
        self.assertIsNone(cdi.player_rom(self.folder / 'absent'))

    def test_the_rom_is_part_of_what_an_export_depends_on_wherever_it_is_kept(self):
        first, other = self.write('one.rom', self.mono1), self.write('two.rom', self.second)
        moved = self.write('copy.rom', self.mono1)
        self.assertEqual(cdi.machine_identity(first), cdi.machine_identity(moved))
        self.assertEqual(len({cdi.machine_identity(first), cdi.machine_identity(other), cdi.machine_identity(None)}), 3)


class ProfileTests(Scratch):
    def test_the_profile_is_supported_and_offered(self):
        profile = get_profile('cdi')
        self.assertEqual((profile.name, profile.status, profile.developer_only, profile.linux, profile.available()),
                         ('Philips CD-i', 'supported', False, 'witnessed', True))
        self.assertIn('cdi', [p.id for p in registry.convertible_profiles()])
        with self.assertRaisesRegex(core.ConversionError, 'your own player ROM'):
            cdi_conversion.convert(write_cue(self.folder, label()))

    def test_a_disc_is_claimed_by_what_it_holds_and_refused_with_its_reason(self):
        disc = write_cue(self.folder, label())
        self.assertIs(get_profile('cdi').identify_path(disc, '.cue', None), get_profile('cdi'))    # claimed by its label
        self.assertIs(get_profile('cdi').identify_path(disc, '.cue', 'cdi'), get_profile('cdi'))
        with self.assertRaisesRegex(UnsupportedConsoleError, 'Bridge'):
            get_profile('cdi').identify_path(write_cue(self.folder, label(b'CD001', b'CD-RTOS CD-BRIDGE'), name='bridge'), '.cue', 'cdi')

    def test_the_known_rom_table_accepts_the_mono_i_players_and_has_no_duplicate(self):
        self.assertEqual([rom.model for rom in cdi_rom.KNOWN if not rom.refused], ['Philips CD-i 220 F2', 'Magnavox CD-i 200'])
        self.assertEqual({rom.refused for rom in cdi_rom.KNOWN if rom.model == 'Philips CD-i 490'}, {cdi_rom.OTHER_BOARD})
        self.assertEqual(len(cdi_rom.BY_SHA1), len(cdi_rom.KNOWN))
        for rom in cdi_rom.KNOWN:
            self.assertRegex(rom.sha1, '^[0-9a-f]{40}$')


if __name__ == '__main__':
    unittest.main()
