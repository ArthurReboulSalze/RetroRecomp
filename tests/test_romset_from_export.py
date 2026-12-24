"""Arcade romsets, Neo Geo cartridges and Spectrum snapshots taken back from their own exported games, and what a game keeps of its original
(romset_from_export, neogeo_unprepare, zxs_from_export, kept_original). Authored contents only: the layouts are the catalogues', the bytes are
made up here, and the game is packed by the converter's own loaders and pack functions."""
import contextlib
import hashlib
from importlib import import_module
import json
import os
from pathlib import Path
import platform
import random
import struct
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import zipfile
import zlib

from retrorecomp import (arcade_game, arcade_regions, cps1_board, cps1_build, cps2_crypt, export_identity, gx400_board, kept_original,
                         konami_board, konami_machine, neogeo, neogeo_homebrew, neogeo_unprepare, publishing, recovered, rom_from_export as reader,
                         romset_from_export as undone, sega_decrypt, sys16_project, taken_keys, sys24_board, sys32_board, xboard_board, yboard_board, zxs_build,
                         zxs_from_export, zxs_snapshot)
from retrorecomp.capcom_catalogue import files as catalogue_files
from retrorecomp.systems import get_profile
from test_rom_from_export import elf_with_resources, pe_with_resources

# One set at least for each way a board treats its files (its machine, the set). The sets with a key are asked of their machine below.
SETS = (('cps1', 'ffight'), ('cps1', 'pang3'), ('cps1', 'dino'), ('cps1', 'forgottn'), ('konami', 'tmnt'), ('konami', 'mia'), ('konami', 'tmnt2'),
        ('konami', 'rungun'), ('gx400', 'gradius'), ('gx400', 'salamand'), ('sys16', 'shinobi'), ('sys16', 'altbeast'), ('sys18', 'shdancer'),
        ('sys24', 'bnzabros'), ('sys32', 'ga2'), ('sys32', 'jpark'), ('sys32', 'f1lap'), ('xboard', 'aburner2'), ('yboard', 'pdrift'))
# Encrypted boards, one set each way: the CPS-2, the FD1094 of three machines, the two FD1089 and an MC-8123 sound processor.
KEYED = (('cps2', 'ssf2'), ('sys16', 'bayroute'), ('sys16', 'aurail1'), ('sys16', 'wb35'), ('sys16', 'shinobi3'), ('sys18', 'astorm'), ('sys24', 'gground'),
         ('xboard', 'smgp'))
# What the game of a set never holds: PROMs, the program of the link between two cabinets. A game from 1.15.7 on keeps them beside it.
# The unused end of Pang! 3's sound ROM is empty in the real one, which the game then gives back whole; here it is noise.
KEPT = {'tmnt': {'proms'}, 'mia': {'proms'}, 'f1lap': {'user2'}, 'jpark': {'cpu2'}, 'pang3': {'audiocpu'}}


def authored_row(system: str, name: str) -> tuple[dict, dict]:
    """(the catalogue's row of a set with the checksums of made-up files, those files)."""
    row = json.loads(json.dumps(undone.catalogue(system).by_set()[name]))
    numbers, files = random.Random(name), {}
    for item in catalogue_files(row, system):
        files[item['name']] = numbers.randbytes(item['bytes'])
    for region in row['regions']:
        for load in region['loads']:
            if load.get('name') in files:
                load.update(crc32=zlib.crc32(files[load['name']]), sha1=hashlib.sha1(files[load['name']]).hexdigest())
    return row, files


FLIP = tuple(bytes((value ^ mask) & 0xff for value in range(256)) for mask in (0x5a, 0xa5, 0x3c))
LOADED = random.Random('loaded').randbytes(0x40000)


def made_up_decryption(kind, rom, key, label, address=0):
    """A stand-in for sega_decrypt's tool, in its own forms: what a key would give, made up from the program and the key."""
    if taken_keys.answer(key, kind, address, len(rom)) is not None:
        return taken_keys.answer(key, kind, address, len(rom))
    salt = key[:1] * len(rom)
    if kind == 'fd1094':
        images = [bytes(a ^ b for a, b in zip(rom.translate(flip), salt)) for flip in FLIP]
        return bytes([3]) + b'\0\0\0\1\1\x17' + b''.join(images)
    return rom.translate(FLIP[0]) + bytes(a ^ b for a, b in zip(rom.translate(FLIP[1]), salt))


def made_up_cps2(program, key):
    found = taken_keys.answer(key, 'cps2', 0, len(program))
    return found if found is not None else bytes(a ^ key[0] for a in program.translate(FLIP[2]))


@contextlib.contextmanager
def decryption(real=False):
    """The decryptions with made-up keys (`real`: as they are, a stand-in key answered by taken_keys and nothing else asked)."""
    if real:
        with patch.object(sega_decrypt, 'run_process', side_effect=AssertionError('the tool is asked')), patch.object(sys24_board, 'loaded_program', return_value=LOADED):
            yield
        return
    with patch.object(sega_decrypt, '_run', side_effect=made_up_decryption), patch.object(cps2_crypt, 'decrypt', side_effect=made_up_cps2), \
            patch.object(sys24_board, 'loaded_program', return_value=LOADED):
        yield


def packed(system: str, row: dict, files: dict, found, real=False) -> bytes:
    """Resource 201 of the game of a set, by the machine's own modules (the parts of `prepare` that make what the game carries)."""
    module = undone.catalogue(system)
    with patch.object(module, 'by_set', return_value={row['set']: row}), decryption(real):
        if system in ('cps1', 'cps2'):
            with tempfile.TemporaryDirectory() as folder:
                cps1_board.write_board(Path(folder), found, row, b'DSP' if row['machine'] in ('qsound', 'cps2') else None)
                return cps1_build.pack(Path(folder))
        if system == 'konami':
            unit = konami_machine.unit_of(row['board'])
            images = konami_board.chip_regions(row, konami_board.assemble(row, files), unit)
            images['maincpu'] = images['maincpu'][:unit.boards[row['board']].program]
            images['board'] = konami_board.descriptor(row).encode('ascii')
            for region in row['regions']:
                if region['tag'] == 'eeprom':
                    images['eeprom'] = files[region['loads'][0]['name']]
        elif system == 'gx400':
            images = gx400_board.images(found, row)
        elif system in ('sys16', 'sys18'):
            board = import_module(f'retrorecomp.{system}_board').board(row)
            images = sys16_project.regions(board, row, found)
            images = {**{name: data for name, data in images.items() if name != 'states'}, 'board': sys16_project.board_bytes(board, row) + images.get('states', b'')}
        elif system == 'sys32':
            images = sys32_board.regions(found, ('maincpu', 'soundcpu', 'tiles', 'sprites') + (('mcu',) if row['board'].startswith('v25') else ()))
            if 'mcu' in images:
                images['v25_program'] = images.pop('mcu')
        elif system == 'sys24':
            images = sys24_board.decrypted(None, found, row, sys24_board.regions(found))
            images = {**{name: data for name, data in images.items() if name not in ('states', 'settings')}, 'board': sys24_board.board_region(row) + images.get('states', b'')}
        elif system == 'xboard':
            images = xboard_board.regions(found)
            images = {**{name: data for name, data in images.items() if name != 'states'}, 'board': xboard_board.board_region(row) + images.get('states', b'')}
        else:
            images = yboard_board.regions(found)
    return arcade_game.pack(images)


def as_built(executable, scratch) -> bytes:
    """The games of these tests are not packed by UPX."""
    return Path(executable).read_bytes()


@contextlib.contextmanager
def authored_game(system: str, name: str, *, keep=True, container=pe_with_resources, receipt=True):
    """The catalogue's row, the files, the ZIP and the game of a made-up romset, in a scratch folder, with the catalogue answering for it."""
    row, files = authored_row(system, name)
    module = undone.catalogue(system)
    with tempfile.TemporaryDirectory() as folder, patch.object(module, 'by_set', return_value={name: row}), \
            patch.object(module, 'games', return_value=[row]), patch.object(reader, '_unpack', side_effect=as_built):
        folder = Path(folder)
        source = folder / 'player' / f'{name}.zip'
        source.parent.mkdir()
        with zipfile.ZipFile(source, 'w') as archive:
            for member, data in files.items():
                archive.writestr('other-' + member, data)               # a dialect that names its members another way
        found = get_profile(system).read_rom(source)
        program = folder / 'built.exe'
        program.write_bytes(container({201: packed(system, row, files, found)}))
        exe = folder / 'Game.exe'
        whole = program.read_bytes() + export_identity.trailer(export_identity.record_of({'rom': {'sha256': found.sha256}}))
        kept = kept_original.missing(system, source, program) if keep else {}
        exe.write_bytes(kept_original.insert(whole, kept) if kept else whole)
        report = folder / 'conversion-report.json'
        receipt = {'export_receipt': {'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}} if receipt else {}
        report.write_text(json.dumps({'tool': 'Retro-Recomp', 'system': {'id': system}, 'rom': found.metadata(), **receipt}), encoding='utf-8')
        game = SimpleNamespace(executable=str(exe), system=system, identity=found.sha256, title='Game', report=str(report), source='')
        out = folder / 'taken'
        out.mkdir()
        yield SimpleNamespace(row=row, files=files, game=game, out=out, kept=kept, report=report, exe=exe, found=found)


class Romsets(unittest.TestCase):
    def test_every_way_a_board_lays_its_files_out_is_undone(self):
        for system, name in SETS:
            with self.subTest(name), authored_game(system, name) as made:
                self.assertEqual({item['region'] for item in catalogue_files(made.row, system) if item['name'] in made.kept}, KEPT.get(name, set()))
                before = made.exe.read_bytes()
                self.assertTrue(reader.available(made.game))
                taken = reader.write(made.game, made.out)
                self.assertEqual(taken.name, name + '.zip')
                with zipfile.ZipFile(taken) as archive:
                    given = {member: archive.read(member) for member in archive.namelist()}
                # The starting contents of a System 32's EEPROM are never asked for: a game without them is the same game.
                wanted = {item['name'] for item in undone.catalogue(system).files(made.row)}
                self.assertTrue(all(given.get(member) == made.files[member] for member in wanted))
                self.assertEqual(get_profile(system).read_rom(taken).sha256, made.game.identity)
                self.assertEqual(made.exe.read_bytes(), before)

    def test_an_older_game_without_what_is_kept_says_which_files_it_lacks(self):
        for system, name in (('sys32', 'f1lap'), ('konami', 'tmnt')):
            with self.subTest(name), authored_game(system, name, keep=False) as made:
                with self.assertRaises(reader.CannotGiveBack) as said:
                    reader.write(made.game, made.out)
                self.assertEqual(said.exception.key, 'rom_export_part')
                self.assertTrue(said.exception.lasting)
                for item in catalogue_files(made.row, system):
                    if item['region'] in KEPT[name]:
                        self.assertIn(item['name'], said.exception.values['files'])
                self.assertEqual(list(made.out.iterdir()), [])

    def test_a_set_without_its_key_file_is_read_with_what_its_game_holds(self):
        for system, name in KEYED:
            with self.subTest(name), authored_game(system, name) as made:
                before = zlib.decompress(reader._pe_resources(made.exe.read_bytes())[201][8:])
                taken = reader.write(made.game, made.out)
                with zipfile.ZipFile(taken) as archive:
                    given = {member: archive.read(member) for member in archive.namelist()}
                keys = {item['name'] for item in undone.key_files(made.row)}
                self.assertTrue(keys and keys <= set(given))
                for key in keys:                        # no byte of the key file in the romset, nor in what is registered
                    self.assertNotIn(made.files[key][:16], given[key])
                    self.assertNotEqual(given[key], made.files[key])
                read_through = undone.decrypted(system, made.row, undone.unpack(reader._pe_resources(made.exe.read_bytes())[201]))[1]
                stood = {item['name'] for item in catalogue_files(made.row, system) if item['region'] in read_through}
                self.assertEqual(bool(stood), name in ('aurail1', 'wb35', 'shinobi3'))
                self.assertEqual({member: data for member, data in given.items() if member not in keys | stood},
                                 {member: made.files[member] for member in given if member not in keys | stood})
                found = get_profile(system).read_rom(taken)
                self.assertEqual(found.sha256, made.game.identity)
                # The game made again from the rebuilt set, the decryptions as they are: the same pack, byte for byte, and the tool never asked.
                again = packed(system, made.row, {member: given[member] for member in given}, found, real=True)
                self.assertEqual(zlib.decompress(again[8:]), before)
                recovered.forget(made.out)
                self.assertIsNone(taken_keys.answer(given[sorted(keys)[0]], *next(iter(undone.decrypted(system, made.row, undone.unpack(again))[0]))))

    def test_a_stand_in_key_never_decrypts(self):
        stand_in = taken_keys.stand_in_key('d' * 64, 8192)
        with tempfile.TemporaryDirectory() as folder:
            taken_keys.register(Path(folder) / 'x.zip', taken_keys.Taken('d' * 64, {'k.key': stand_in}, {('fd1094', 0, 4): b'answer'}, ('k.key',)))
            self.assertEqual(taken_keys.answer(stand_in, 'fd1094', 0, 4), b'answer')
            with self.assertRaises(ValueError):                 # no image of that size: refused, never decrypted with the stand-in
                taken_keys.answer(stand_in, 'fd1094', 0, 8)
            taken_keys.forget(folder)
        self.assertIsNone(taken_keys.answer(stand_in, 'fd1094', 0, 4))

    def test_without_the_record_of_its_export_a_set_still_asks_for_its_key(self):
        with authored_game('sys16', 'bayroute', receipt=False) as made:
            why = []
            self.assertFalse(reader.available(made.game, why.append))
            self.assertEqual(why[0].key, 'rom_export_part')
            made.report.write_text(json.dumps({**json.loads(made.report.read_text(encoding='utf-8')), 'export_receipt': {'sha256': 'f' * 64}}), encoding='utf-8')
            self.assertFalse(reader.available(made.game))
            with self.assertRaises(reader.CannotGiveBack):
                reader.write(made.game, made.out)
            self.assertEqual(list(made.out.iterdir()), [])
        self.assertIsNone(taken_keys.answer(b'\0' * 8192, 'fd1094', 0, 0x80000))

    def test_a_key_file_is_neither_kept_nor_given_back(self):
        for system, name in (('cps2', 'ssf2'), ('sys16', 'bayroute'), ('sys16', 'aurail1'), ('sys18', 'astorm'), ('sys24', 'gground'), ('xboard', 'smgp')):
            with self.subTest(name):
                row, files = authored_row(system, name)
                keys = undone.key_files(row)
                self.assertTrue(keys and undone.keyed(system))
                found = SimpleNamespace(set_name=name, sha256='a' * 64, members=[], path=Path('x.zip'))
                with patch.object(arcade_regions, 'members', return_value=files), patch.object(cps1_board, 'member_bytes', return_value=files):
                    blob = packed(system, row, files, found)
                key = files[keys[0]['name']]
                given, missing = undone.files_of(system, row, undone.unpack(blob), {keys[0]['name']: key})
                self.assertNotIn(keys[0]['name'], given)
                self.assertIn(keys[0]['name'], [item['name'] for item in missing])
                self.assertNotIn(key, zlib.decompress(blob[8:]))
                # Said from the report alone, before anything is unpacked.
                with tempfile.TemporaryDirectory() as folder:
                    exe, report = Path(folder) / 'Game.exe', Path(folder) / 'report.json'
                    exe.write_bytes(b'MZ')
                    report.write_text(json.dumps({'rom': {'set': name, 'sha256': 'a' * 64}}), encoding='utf-8')
                    why = []
                    game = SimpleNamespace(executable=str(exe), system=system, identity='a' * 64, title='Game', report=str(report), source='')
                    self.assertFalse(reader.available(game, why.append))
                    self.assertEqual((why[0].key, why[0].values), ('rom_export_part', {'files': ', '.join(item['name'] for item in keys)}))

    def test_a_game_whose_bytes_are_not_the_set_gives_nothing(self):
        with authored_game('gx400', 'salamand') as made:
            made.game.identity = 'b' * 64
            self.assertIsNone(reader.write(made.game, made.out))
        with authored_game('gx400', 'salamand') as made:
            pack = undone.unpack(reader._pe_resources(made.exe.read_bytes())[201])
            pack['maincpu'] = pack['maincpu'][:1000] + bytes([pack['maincpu'][1000] ^ 1]) + pack['maincpu'][1001:]
            found, missing = undone.files_of('gx400', made.row, pack)
            self.assertEqual(len(missing), 1)
            self.assertNotIn(missing[0]['name'], found)

    def test_a_lost_report_and_a_linux_game(self):
        for system, name in (('sys16', 'shinobi'), ('gx400', 'gradius'), ('yboard', 'pdrift')):
            with self.subTest(name), authored_game(system, name, container=elf_with_resources) as made:
                made.report.write_text(json.dumps({'rom': {'sha256': made.game.identity}, 'rebuilt': {'schema': 1}}), encoding='utf-8')
                self.assertEqual(get_profile(system).read_rom(reader.write(made.game, made.out)).sha256, made.game.identity)

    def test_a_clone_gives_back_its_parents_files_too(self):
        with authored_game('cps1', 'ffightu') as made:
            self.assertTrue(made.row['parent'])
            with zipfile.ZipFile(reader.write(made.game, made.out)) as archive:
                self.assertEqual({name: archive.read(name) for name in archive.namelist()}, made.files)

    def test_up_to_four_lost_bytes_are_solved_and_proved(self):
        data = random.Random(4).randbytes(5000)
        wanted = {'bytes': 5000, 'crc32': zlib.crc32(data), 'sha1': hashlib.sha1(data).hexdigest()}
        for at, count, solved in ((0, 1, True), (4996, 4, True), (2500, 3, True), (2500, 5, False)):
            with self.subTest(at=at, count=count):
                region = undone.whole(data)
                region.data[at:at + count], region.known[at:at + count] = bytes(count), bytes(count)
                self.assertEqual(undone.proved(region, wanted), data if solved else None)

    def test_the_two_loaders_say_the_same_of_every_load(self):
        for operation, layout in cps1_board.LAYOUTS.items():
            other = arcade_regions.LAYOUTS[operation]
            self.assertTrue(layout == other or (layout[1:], other[1:]) == ((0, False), (0, False)), operation)


class Kept(unittest.TestCase):
    def test_the_block_sits_before_the_identity_trailer_and_is_replaced_not_repeated(self):
        trailer = export_identity.trailer(export_identity.record_of({'rom': {'sha256': 'c' * 64}}))
        whole = b'MZ program' * 50
        for tail in (trailer, b''):
            once = kept_original.insert(whole + tail, {'a.bin': b'first', 'é.tap': b'second'})
            twice = kept_original.insert(once, {'b.bin': b'third'})
            self.assertTrue(twice.startswith(whole) and twice.endswith(tail or kept_original.MAGIC))
            with tempfile.TemporaryDirectory() as folder:
                path = Path(folder) / 'game.exe'
                path.write_bytes(once)
                self.assertEqual(kept_original.read(path), {'a.bin': b'first', 'é.tap': b'second'})
                path.write_bytes(twice)
                self.assertEqual(kept_original.read(path), {'b.bin': b'third'})
                self.assertEqual(export_identity.read(path), {'rom': {'sha256': 'c' * 64}} if tail else None)
                path.write_bytes(whole + tail)
                self.assertEqual(kept_original.read(path), {})
            self.assertEqual(kept_original.split(export_identity.split(twice)[0])[0], whole)

    def test_publishing_puts_it_in_the_game_and_in_one_that_waits_to_be_installed(self):
        with tempfile.TemporaryDirectory() as folder:
            target, built = Path(folder) / 'Game.exe', Path(folder) / 'built.tmp'
            built.write_bytes(b'MZ new' * 100 + export_identity.trailer(export_identity.record_of({'rom': {'sha256': 'd' * 64}})))
            report = {'identity_trailer': {'sha256': 'old', 'program_sha256': 'p'}}
            self.assertFalse(publishing.publish_executable(built, target))
            self.assertFalse(kept_original.publish(target, {'x.tap': b'tape'}, report, False))
            self.assertEqual(kept_original.read(target), {'x.tap': b'tape'})
            self.assertEqual(report['identity_trailer'], {'sha256': hashlib.sha256(target.read_bytes()).hexdigest(), 'program_sha256': 'p'})
            self.assertEqual(sorted(path.name for path in Path(folder).iterdir()), ['Game.exe', 'built.tmp', 'datas'])
            self.assertEqual([path.name for path in (Path(folder) / 'datas/pending').iterdir() if path.suffix == '.exe' or path.name.startswith('kept-')], [])
            # The game runs: the new one waits, staged, with a job that names its bytes.
            staged = Path(folder) / 'datas/pending/waiting.exe'
            staged.write_bytes(built.read_bytes())
            job = publishing.job_path(target)
            job.write_text(json.dumps({'token': 't', 'target': str(target), 'staged': str(staged), 'sha256': ''}), encoding='utf-8')
            with patch.object(publishing.os, 'replace', side_effect=PermissionError()), patch.object(publishing, '_in_use', return_value=True), \
                    patch.object(publishing, '_start_installer') as started, \
                    patch.object(publishing, 'atomic_json', side_effect=lambda path, data: Path(path).write_text(json.dumps(data), encoding='utf-8')):
                self.assertTrue(kept_original.publish(target, {'y.tap': b'other'}, report, True))
            started.assert_called_once()
            waiting = json.loads(job.read_text(encoding='utf-8'))
            self.assertEqual(kept_original.read(waiting['staged']), {'y.tap': b'other'})
            self.assertEqual(waiting['sha256'], report['identity_trailer']['sha256'])
            self.assertFalse(staged.exists())

    def test_a_damaged_block_gives_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'game.exe'
            whole = bytearray(kept_original.insert(b'MZ' * 100, {'a': b'data' * 100}))
            whole[210] ^= 0xff
            path.write_bytes(whole)
            with patch('sys.stderr'):
                self.assertEqual(kept_original.read(path), {})

    def test_a_failure_after_the_publication_leaves_the_published_game(self):
        with tempfile.TemporaryDirectory() as folder, patch('sys.stderr'):
            target, report = Path(folder) / 'Game.exe', {'identity_trailer': {'sha256': 'old'}}
            target.write_bytes(b'MZ new')
            with patch.object(publishing, 'publish_executable', side_effect=OSError('full')):
                self.assertFalse(kept_original.publish(target, {'x': b'y'}, report, False))
            self.assertEqual((target.read_bytes(), report), (b'MZ new', {'identity_trailer': {'sha256': 'old'}}))
            # It was to wait for the game to close, and the game has closed: the new one is in its place.
            self.assertFalse(kept_original.publish(target, {'x': b'y'}, report, True))
            self.assertEqual(kept_original.read(target), {'x': b'y'})

    @unittest.skipUnless(os.name == 'nt' or platform.machine() == 'x86_64', 'needs the bundled UPX to run: an x86-64 program')
    def test_a_packed_linux_program_is_unpacked_without_what_follows_it(self):
        from retrorecomp.packing import UPX_LINUX
        from retrorecomp.paths import ASSETS
        packed_program = (ASSETS / UPX_LINUX).read_bytes()              # UPX's own program, an ELF packed by itself
        trailer = export_identity.trailer(export_identity.record_of({'rom': {'sha256': 'c' * 64}}))
        with tempfile.TemporaryDirectory() as folder:
            game, scratch = Path(folder) / 'Game', Path(folder) / 'scratch'
            scratch.mkdir()
            game.write_bytes(kept_original.insert(packed_program + trailer, {'x.tap': b'a tape'}))
            unpacked = reader._unpack(game, scratch)
        self.assertEqual(unpacked[:4], b'\x7fELF')
        self.assertGreater(len(unpacked), 2 * len(packed_program))

    def test_a_failure_never_stops_a_publication(self):
        with patch.dict(reader.KEEPERS, {'zxs': lambda source, program, options: 1 / 0}), patch('sys.stderr'):
            self.assertEqual(kept_original.missing('zxs', Path('a'), Path('b')), {})
        self.assertEqual(kept_original.missing('nes', Path('a'), Path('b')), {})


def spectrum_memory(seed: int) -> list[bytes]:
    """Eight pages like a program's: runs, bytes ED alone and together, and noise."""
    numbers, pages = random.Random(seed), []
    for _ in range(8):
        page = bytearray()
        while len(page) < zxs_snapshot.PAGE:
            page += numbers.choice((bytes([numbers.randrange(256)]) * numbers.randrange(1, 400), b'\xED' * numbers.randrange(1, 5), numbers.randbytes(9)))
        pages.append(bytes(page[:zxs_snapshot.PAGE]))
    return pages


def snapshots():
    """(suffix, bytes) of authored snapshots, from the formats' descriptions: `.z80` of the three versions, `.sna` of the two sizes."""
    pages = spectrum_memory(7)

    def first(pc: int, flags: int) -> bytes:                # the thirty bytes every `.z80` starts with
        return (b'\x12\x34' + struct.pack('<4H', 0x5678, 0x9ABC, pc, 0xFF00) + bytes((0x3F, 0x55, flags)) + struct.pack('<4H', 1, 2, 3, 4) + b'\x05\x06'
                + struct.pack('<2H', 0x5C3A, 0x1234) + b'\xFF\xFF\x21')
    memory = pages[5] + pages[2] + pages[0]
    yield '.z80', first(0x8001, 0x25) + zxs_from_export.packed(memory) + b'\0\xED\xED\0'
    yield '.z80', first(0x8001, 0x15) + memory
    blocks = b''.join(struct.pack('<HB', len(block), number + 3) + block for number, block in enumerate(map(zxs_from_export.packed, pages)))
    for mode, more in ((3, b''), (4, struct.pack('<HB', 1234, 2) + zxs_from_export.KEYS[0])):
        second = struct.pack('<HBBBBB', 0x8123, mode, 0x10, 0, 3, 7) + bytes(range(16)) + more
        yield '.z80', first(0, 0x04) + struct.pack('<H', len(second)) + second + blocks
    registers = b'\x3F' + bytes(range(2, 20)) + b'\x04\x7F' + struct.pack('<HH', 0x4455, 0x8000) + b'\x01\x02'
    yield '.sna', registers[:27] + pages[5] + pages[2] + pages[0]
    yield '.sna', registers[:27] + pages[5] + pages[2] + pages[7] + b'\x21\x43\x17\x00' + b''.join(pages[number] for number in (0, 1, 3, 4, 6))


class Spectrum(unittest.TestCase):
    def game(self, folder, data, suffix, *, member, kept=None, **rom):
        if suffix == '.tap':
            image, known = b'ZXS1' + bytes(zxs_build.IMAGE_BYTES - 4), {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data), 'format': 'tap'}
        else:
            snapshot = zxs_snapshot.Snapshot(path=Path('a'), data=data, sha256=hashlib.sha256(data).hexdigest(), format=suffix[1:],
                                             **zxs_snapshot.parse(data, suffix))
            image, known = zxs_build.zxs_image(snapshot), snapshot.metadata()
        whole = pe_with_resources({zxs_build.ROM_RESOURCE: b'the machine ROM', zxs_build.IMAGE_RESOURCE: image})
        exe, report = Path(folder) / 'Game.exe', Path(folder) / 'report.json'
        exe.write_bytes(kept_original.insert(whole, kept) if kept else whole)
        report.write_text(json.dumps({'rom': {**known, 'member': member, **rom}}), encoding='utf-8')
        return SimpleNamespace(executable=str(exe), system='zxs', identity=known['sha256'], title='Game', report=str(report), source='')

    def setUp(self):
        built = patch.object(reader, '_unpack', side_effect=as_built)
        built.start()
        self.addCleanup(built.stop)

    def test_a_snapshot_is_written_again_from_its_game(self):
        for suffix, data in snapshots():
            with self.subTest(suffix=suffix, size=len(data)), tempfile.TemporaryDirectory() as folder:
                game = self.game(folder, data, suffix, member='Some Game [128K]' + suffix)
                self.assertTrue(reader.available(game))
                taken = reader.write(game, folder)
                self.assertEqual((taken.name, taken.read_bytes()), ('Some Game [128K]' + suffix, data))

    def test_a_tape_comes_back_only_from_a_game_that_keeps_it(self):
        tape = b'\x13\0' + bytes(19)
        with tempfile.TemporaryDirectory() as folder:
            why = []
            self.assertFalse(reader.available(self.game(folder, tape, '.tap', member='T.tap'), why.append))
            self.assertEqual(why[0].key, 'rom_export_old')
            source = Path(folder) / 'player.zip'
            with zipfile.ZipFile(source, 'w') as archive:
                archive.writestr('folder/T (128K).tap', tape)
            kept = kept_original.missing('zxs', source, Path(folder) / 'none')
            self.assertEqual(kept, {'T (128K).tap': tape})
            game = self.game(folder, tape, '.tap', member='T.tap', kept=kept)
            self.assertTrue(reader.available(game))
            taken = reader.write(game, folder)
            self.assertEqual((taken.name, taken.read_bytes()), ('T (128K).tap', tape))

    def test_a_game_that_is_another_snapshot_gives_nothing(self):
        suffix, data = next(snapshots())
        with tempfile.TemporaryDirectory() as folder:
            game = self.game(folder, data, suffix, member='a.z80', sha256='e' * 64)
            game.identity = 'e' * 64
            with self.assertRaises(reader.CannotGiveBack):
                reader.write(game, folder)


def authored_cartridge() -> bytes:
    header = bytearray(4096)
    header[:4] = b'NEO\x01'
    struct.pack_into('<6I', header, 4, 0x200, 0x20000, 0x10000, 0, 0, 128)
    return bytes(header) + random.Random(1).randbytes(0x200 + 0x20000 + 0x10000 + 128)


class NeoGeo(unittest.TestCase):
    """The cut itself is the C helper's (tools/neogeo_unprepare_selftest.py, which needs a compiler); here, what the converter does of it."""

    FILES = {name: name.encode() * 64 for name in ('1-p1.p1', '1-c1.c1', '1-m1.m1')}
    ROW = {'set': 'mine', 'parent': 'theirs', 'title': 'Mine', 'board': 'rom',
           'files': [{'name': name, 'crc32': zlib.crc32(data), 'region': 'p m   c'.index(name[2]), 'optional': 0} for name, data in FILES.items()]}
    PARENT = {'set': 'theirs', 'parent': '', 'title': 'Theirs', 'board': 'rom', 'files': ROW['files'][1:]}

    def setUp(self):
        built = patch.object(reader, '_unpack', side_effect=as_built)
        built.start()
        self.addCleanup(built.stop)

    def take(self, members, given=None, identity=None, prepared=True):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        image = authored_cartridge()
        cartridge = Path(folder.name) / 'prepared.neo'
        cartridge.write_bytes(image)
        record = neogeo.parse_neo(cartridge).metadata() if prepared else {'members': [{'sha256': 'another cartridge'}]}
        records = [{'name': name, 'bytes': len(data), 'crc32': zlib.crc32(data), 'sha256': hashlib.sha256(data).hexdigest()} for name, data in members.items()]
        identity = identity or hashlib.sha256(json.dumps(sorted((r['bytes'], r['sha256']) for r in records)).encode()).hexdigest()
        exe, report = Path(folder.name) / 'Game.exe', Path(folder.name) / 'report.json'
        exe.write_bytes(pe_with_resources({201: b'NGZ1' + struct.pack('<I', len(image)) + zlib.compress(image), 202: b"the player's BIOS"}))
        report.write_text(json.dumps({'rom': {'set': 'mine', 'sha256': identity, 'members': records}, 'prepared_cartridge': record}), encoding='utf-8')
        game = SimpleNamespace(executable=str(exe), system='ng', identity=identity, title='Mine', report=str(report), source='')
        out = Path(folder.name) / 'taken'
        out.mkdir()
        self.addCleanup(recovered.forget, out)
        with patch('retrorecomp.neogeo_catalogue.catalogue', return_value=[self.ROW, self.PARENT]), \
                patch.object(neogeo_unprepare, 'files_of', return_value=(dict(self.FILES if given is None else given), [])):
            return game, reader.write(game, out), out

    @staticmethod
    def names(path):
        with zipfile.ZipFile(path) as archive:
            return sorted(archive.namelist())

    def test_a_whole_set_comes_back_under_the_names_the_player_had(self):
        renamed = {'x-' + name: data for name, data in self.FILES.items()}
        game, taken, out = self.take(renamed)
        self.assertEqual((taken.name, self.names(taken)), ('mine.zip', sorted(renamed)))
        self.assertFalse(recovered.has(taken))
        records = neogeo.archive_members(taken, hash_contents=True)
        self.assertEqual(hashlib.sha256(json.dumps(sorted((r['bytes'], r['sha256']) for r in records)).encode()).hexdigest(), game.identity)

    def test_a_clone_gives_back_its_parents_archive_too(self):
        game, taken, out = self.take({'1-p1.p1': self.FILES['1-p1.p1']})
        self.assertEqual(self.names(taken), ['1-p1.p1'])
        self.assertEqual(self.names(out / 'theirs.zip'), ['1-c1.c1', '1-m1.m1'])
        self.assertEqual(len(list(out.iterdir())), 2)
        with self.assertRaises(reader.CannotGiveBack):              # files no list names, out of an image the report does not record
            self.take({'1-p1.p1': self.FILES['1-p1.p1']}, prepared=False)

    def test_a_set_among_other_versions_is_claimed_under_the_archives_identity(self):
        game, taken, out = self.take({**self.FILES, 'other-p1.p1': b'another version'})
        self.assertEqual(self.names(taken), sorted(self.FILES))
        self.assertEqual(recovered.claimed(taken, hashlib.sha256(taken.read_bytes()).hexdigest()).identity, game.identity)
        natural = neogeo.NeoGeoSet(taken, 'Mine', 'mine', (), 'f' * 64)
        with patch.object(neogeo_homebrew, 'read_set', return_value=natural):
            read = neogeo_homebrew.unlisted_set(taken)
            self.assertEqual((read.sha256, read.set_name, read.origin), (game.identity, 'mine', 'taken-back'))
            with neogeo_homebrew.staged_cartridge(taken, read, emit=self.fail) as staged:
                self.assertEqual(staged, taken)
        recovered.forget(out)
        self.assertFalse(recovered.has(taken))

    def test_what_is_not_proved_is_refused(self):
        with self.assertRaises(reader.CannotGiveBack) as said:
            self.take(self.FILES, given={name: data for name, data in self.FILES.items() if name != '1-c1.c1'})
        self.assertEqual(said.exception.values, {'files': '1-c1.c1'})
        with self.assertRaises(reader.CannotGiveBack):                      # the CRC-32 the report lists, other bytes
            self.take(self.FILES, given={**self.FILES, '1-c1.c1': b'other'})
        self.assertIsNone(self.take(self.FILES, identity='a' * 64)[1])      # a list of files that is not the game's

    def test_a_new_game_keeps_the_files_its_cartridge_does_not_hold_whole(self):
        with tempfile.TemporaryDirectory() as folder, patch('retrorecomp.neogeo_catalogue.catalogue', return_value=[self.ROW, self.PARENT]), \
                patch.object(neogeo_unprepare, 'files_of', return_value=({}, ['1-p1.p1', '1-m1.m1'])):
            source, parent, program = Path(folder) / 'mine.zip', Path(folder) / 'theirs.zip', Path(folder) / 'built'
            for path, names in ((source, ('1-p1.p1',)), (parent, ('1-c1.c1', '1-m1.m1'))):
                with zipfile.ZipFile(path, 'w') as archive:
                    for name in names:
                        archive.writestr('renamed-' + name, self.FILES[name])
            program.write_bytes(pe_with_resources({201: b'NGZ1' + struct.pack('<I', 4096) + zlib.compress(bytes(4096))}))
            self.assertEqual(kept_original.missing('ng', source, program), {name: self.FILES[name] for name in ('1-p1.p1', '1-m1.m1')})
            self.assertEqual(kept_original.missing('ng', source.with_suffix('.neo'), program), {})

    def test_a_cartridge_file_comes_back_as_it_was(self):
        image = authored_cartridge()
        with tempfile.TemporaryDirectory() as folder:
            cartridge = Path(folder) / 'mine.neo'
            cartridge.write_bytes(image)
            read = neogeo.parse_neo(cartridge)
            exe, report, out = Path(folder) / 'Game.exe', Path(folder) / 'report.json', Path(folder) / 'taken'
            exe.write_bytes(pe_with_resources({201: b'NGZ1' + struct.pack('<I', len(image)) + zlib.compress(image)}))
            out.mkdir()
            for identity, claimed in ((read.sha256, False), ('9' * 64, True)):          # itself; assembled from a homebrew's loose files
                with self.subTest(claimed=claimed):
                    report.write_text(json.dumps({'rom': {**read.metadata(), 'sha256': identity}}), encoding='utf-8')
                    game = SimpleNamespace(executable=str(exe), system='ng', identity=identity, title='Mine', report=str(report), source='')
                    taken = reader.write(game, out)
                    self.assertEqual((taken.name, taken.read_bytes(), recovered.has(taken)), ('mine.neo', image, claimed))
                    if claimed:
                        self.assertEqual(neogeo_homebrew.unlisted_set(taken).sha256, identity)
                    recovered.forget(out)


if __name__ == '__main__':
    unittest.main()
