"""Bundles (« Coffret », docs/BUNDLES.md): the file format (retrorecomp/bundle_format.py), the assembly from published games
(retrorecomp/bundle.py) and, when a C compiler is available, the launcher with three authored programs as its games
(tools/bundle_selftest.py). No ROM: the « games » are small files with a marker, or authored programs."""
from __future__ import annotations

import hashlib
import importlib.util
from io import BytesIO
import json
import os
from pathlib import Path
import struct
import tempfile
import unittest

from retrorecomp import bundle, bundle_format, export_identity
from retrorecomp.bundle_format import BundleError
from retrorecomp.platforms import target_id

ROOT = Path(__file__).resolve().parents[1]


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def fake_exe(name: str) -> bytes:
    """A file the batch's marker scan reads as the export of the dump named `name` (a program of this system)."""
    head = b'MZ' if os.name == 'nt' else b'\x7fELF\x02\x01' + bytes(12) + (183 if target_id().endswith('arm64') else 62).to_bytes(2, 'little')
    return head + bytes(300) + b'[Retro-Recomp]\x00' + sha(name.encode()).encode() + b'\x00' + name.encode() * 50


def fake_report(name: str, data: bytes, system='sg1000', **changes) -> dict:
    report = {'version': '1.15.0', 'system': {'id': system, 'name': 'x', 'status': 'supported'},
              'rom': {'sha256': sha(name.encode()), 'bytes': 1024, 'file': f'{name}.sg'}, 'executable': f'{name}.exe',
              'export_receipt': {'schema': 3, 'request': 'r' * 64, 'game': 'g' * 64, 'host': 'h' * 64, 'sha256': sha(data)},
              'packed_candidate_sha256': sha(data), 'native_validation': {'passed': True, 'reference_kind': 'x'},
              'simulation_identity': {'schema': 2, 'identity': 'i' * 64}, 'scan_level': 'standard', 'bundle_home': 1}
    report.update(changes)
    return report


def publish(folder: Path, name: str, **changes) -> tuple[Path, Path]:
    """A published « game » with its report in datas/reports/<name>/, as the batch leaves them."""
    data = fake_exe(name)
    exe = folder / f'{name}.exe'
    exe.write_bytes(data)
    reports = folder / 'datas' / 'reports' / name
    reports.mkdir(parents=True, exist_ok=True)
    report = reports / 'conversion-report.json'
    report.write_text(json.dumps(fake_report(name, data, **changes)), encoding='utf-8')
    return exe, report


HEADER = {'name': 'Box', 'folder': 'Box-12345678', 'system': 'sg1000', 'target': 'windows-x86_64', 'converter': 'test',
          'created_utc': '2026-12-06T00:00:00Z', 'launcher_stamp': 'test'}


class FormatTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.launcher = self.folder / 'launcher.bin'
        self.launcher.write_bytes(b'MZ launcher ' * 100)
        self.games = []
        for name in ('A', 'B', 'C'):
            path = self.folder / f'{name}.exe'
            path.write_bytes(fake_exe(name))
            self.games.append({'path': path, 'id': sha(name.encode()), 'title': f'Game {name} é', 'executable': f'{name}.exe',
                               'report': fake_report(name, path.read_bytes())})

    def tearDown(self):
        import shutil
        shutil.rmtree(self.folder, ignore_errors=True)

    def write(self, games=None):
        target = self.folder / 'bundle.exe'
        return target, bundle_format.write(target, self.launcher, self.games if games is None else games, HEADER)

    def test_a_bundle_reads_back_with_every_game_at_its_place(self):
        target, made = self.write()
        read = bundle_format.read(target)
        self.assertIsNotNone(read)
        self.assertEqual(read.manifest, made.manifest)
        data = target.read_bytes()
        position = len(self.launcher.read_bytes())
        self.assertEqual(data[:position], self.launcher.read_bytes())
        for game, source in zip(read.games, self.games):
            self.assertEqual(game.offset, position)
            self.assertEqual(data[game.offset:game.offset + game.bytes], source['path'].read_bytes())
            self.assertEqual(game.sha256, sha(source['path'].read_bytes()))
            position += game.bytes
        self.assertEqual(read.manifest_offset, position)
        digest, offset, size, count, version, magic = struct.unpack('<32sQQII8s', data[-64:])
        self.assertEqual((magic, version, count, offset), (b'RRBUNDL1', 1, 3, position))
        self.assertEqual(digest, hashlib.sha256(data[offset:offset + size]).digest())
        self.assertEqual(bundle_format.verify(target).name, 'Box')
        self.assertTrue(bundle_format.is_bundle(target))

    def test_the_manifest_keeps_only_the_listed_report_fields(self):
        game = dict(self.games[0])
        game['report'] = {**game['report'], 'build_directory': 'C:/private/path', 'artwork': {'source': 'x'}, 'rom': {
            'sha256': sha(b'A'), 'bytes': 1024, 'file': 'private name.sg'}}
        _, made = self.write([game, *self.games[1:]])
        kept = made.manifest['games'][0]['report']
        self.assertNotIn('build_directory', kept)
        self.assertNotIn('artwork', kept)
        self.assertEqual(kept['rom'], {'sha256': sha(b'A'), 'bytes': 1024})
        self.assertEqual(kept['export_receipt']['sha256'], sha(self.games[0]['path'].read_bytes()))
        self.assertEqual(set(kept) - set(bundle_format.GAME_REPORT_KEYS), set())

    def test_damage_makes_it_unreadable_or_unverified(self):
        target, made = self.write()
        clean = target.read_bytes()
        cases = {'a byte after the footer': clean + b'\0', 'a truncated file': clean[:-1],
                 'another magic': clean[:-8] + b'RRBUNDL2', 'a manifest byte': None}
        for label, data in cases.items():
            if data is None:
                data = bytearray(clean)
                data[made.manifest_offset + 5] ^= 1
                data = bytes(data)
            target.write_bytes(data)
            with self.subTest(label):
                self.assertIsNone(bundle_format.read(target))
                with self.assertRaises(BundleError):
                    bundle_format.verify(target)
        data = bytearray(clean)
        data[made.games[1].offset + 3] ^= 1
        target.write_bytes(bytes(data))
        self.assertIsNotNone(bundle_format.read(target))         # the footer and manifest only
        with self.assertRaisesRegex(BundleError, 'Game B'):
            bundle_format.verify(target)

    def test_the_manifest_refuses_what_a_bundle_never_holds(self):
        def refused(games, **header):
            with self.assertRaises(BundleError):
                bundle_format.write(self.folder / 'refused.exe', self.launcher, games, {**HEADER, **header})
        refused(self.games[:1])                                        # one game
        refused([self.games[0], {**self.games[1], 'id': self.games[0]['id']}])       # the same dump twice
        refused([self.games[0], {**self.games[1], 'executable': 'a.EXE'}])          # two files of one name
        refused([self.games[0], {**self.games[1], 'report': fake_report('B', b'', system='nes')}])   # another machine
        refused([self.games[0], {**self.games[1], 'executable': 'sub/B.exe'}])
        refused([self.games[0], {**self.games[1], 'executable': 'NUL.exe'}])
        refused([self.games[0], {**self.games[1], 'title': 'two\tcolumns'}])
        refused(self.games, folder='../escape')
        refused(self.games, folder='')

    def test_no_release_takes_a_bundle_for_one_game(self):
        from retrorecomp.batch import _embedded_export_identity
        target, _ = self.write()
        self.assertIsNone(export_identity.read(target))
        self.assertIsNone(_embedded_export_identity(target))      # several dumps: unknown, never one of them
        self.assertEqual(_embedded_export_identity(self.games[0]['path']), sha(b'A'))

    def test_the_menu_text(self):
        target, made = self.write()
        text = bundle_format.menu_text(made)
        lines = text.split('\n')
        self.assertEqual(lines[:2], ['RRBUNDLE-MENU 1', 'Box'])
        self.assertEqual(lines[2], f'{sha(b"A")}\tGame A é')
        self.assertTrue(text.endswith('\n'))

    def test_extract_gives_the_stored_bytes_back(self):
        target, made = self.write()
        out = self.folder / 'out.exe'
        bundle_format.extract(target, made.games[2], out)
        self.assertEqual(out.read_bytes(), self.games[2]['path'].read_bytes())

    def test_covers_follow_the_games_in_their_order(self):
        covers = {0: b'BM first cover' * 20, 2: b'BM third cover' * 30}           # the second game has none
        games = [{**game, **({'cover': covers[i]} if i in covers else {})} for i, game in enumerate(self.games)]
        target, made = self.write(games)
        read = bundle_format.verify(target)
        end_of_games = read.games[-1].offset + read.games[-1].bytes
        self.assertEqual(read.games[0].cover['offset'], end_of_games)
        self.assertIsNone(read.games[1].cover)
        self.assertEqual(read.games[2].cover['offset'], end_of_games + len(covers[0]))
        self.assertEqual(read.manifest_offset, read.games[2].cover['offset'] + len(covers[2]))
        self.assertEqual(read.manifest['schema'], 2)
        self.assertEqual(bundle_format.cover_bytes(target, read.games[0]), covers[0])
        self.assertIsNone(bundle_format.cover_bytes(target, read.games[1]))
        data = bytearray(target.read_bytes())                            # a changed cover: the bundle is damaged
        data[read.games[2].cover['offset'] + 4] ^= 1
        target.write_bytes(bytes(data))
        self.assertIsNotNone(bundle_format.read(target))
        self.assertIsNone(bundle_format.cover_bytes(target, read.games[2]))
        with self.assertRaisesRegex(BundleError, 'cover'):
            bundle_format.verify(target)

    def test_the_manifest_refuses_a_cover_out_of_its_place(self):
        target, made = self.write([{**self.games[0], 'cover': b'BM' * 50}, *self.games[1:]])
        manifest, prefix = made.manifest, len(self.launcher.read_bytes())
        end = made.manifest_offset
        bundle_format.check_manifest(manifest, prefix=prefix, end=end)
        cases = {'before the games end': {'offset': made.games[2].offset}, 'too large': {'bytes': bundle_format.MAX_COVER + 1},
                 'empty': {'bytes': 0}, 'no digest': {'sha256': 'x'}}
        for label, change in cases.items():
            broken = json.loads(json.dumps(manifest))
            broken['games'][0]['cover'].update(change)
            with self.subTest(label), self.assertRaises(BundleError):
                bundle_format.check_manifest(broken, prefix=prefix, end=end)
        older = {**json.loads(json.dumps(manifest)), 'schema': 1}           # schema 1 (no covers) was never released
        with self.assertRaises(BundleError):
            bundle_format.check_manifest(older, prefix=prefix, end=end)


class AssemblyTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp())
        self.games = self.root / 'SG-1000'
        self.games.mkdir()
        self.launcher = self.root / 'launcher.exe'
        self.launcher.write_bytes(b'MZ not a real launcher' * 40)

    def tearDown(self):
        import shutil
        shutil.rmtree(self.root, ignore_errors=True)

    def assemble(self, name, executables, **kwargs):
        return bundle.assemble(name, executables, launcher=self.launcher, emit=lambda text: None, **kwargs)

    def test_three_proved_games_make_a_bundle_beside_them(self):
        exes = [publish(self.games, name)[0] for name in ('Alpha', 'Beta', 'Gamma')]
        made = self.assemble('Mes jeux', exes, titles=['Alpha!', '', 'Gamma'])
        self.assertEqual(made.bundle, self.games / ('Mes jeux' + ('.exe' if os.name == 'nt' else '')))
        self.assertEqual(made.refused, [])
        read = bundle_format.verify(made.bundle)
        self.assertEqual([game.title for game in read.games], ['Alpha!', 'Beta', 'Gamma'])
        self.assertEqual([game.sha256 for game in read.games], [sha(exe.read_bytes()) for exe in exes])
        self.assertEqual(read.system, 'sg1000')
        for exe in exes:                                           # copied: each single executable stays
            self.assertTrue(exe.is_file())
        record = json.loads((made.folder / 'bundle.json').read_text(encoding='utf-8'))
        self.assertEqual(record['manifest'], read.manifest)
        self.assertTrue((made.folder / 'reports' / 'Beta' / 'conversion-report.json').is_file())
        self.assertEqual(made.folder.parent, self.games / 'datas' / 'bundles')
        self.assertEqual([p.name for p in made.folder.parent.iterdir()], [made.folder.name])    # no staging left
        again = self.assemble('Mes jeux', exes[:2])                # a bundle is replaced by a bundle of the same name
        self.assertEqual(len(bundle_format.read(again.bundle).games), 2)

    def test_a_game_that_cannot_go_in_is_left_out_and_said(self):
        good = [publish(self.games, name)[0] for name in ('Alpha', 'Beta')]
        changed, _ = publish(self.games, 'Changed')
        changed.write_bytes(changed.read_bytes() + b'!')           # not the file its conversion checked
        old, _ = publish(self.games, 'Old', bundle_home=None)       # converted before bundles
        other, _ = publish(self.games, 'Nes', system='nes')        # a machine whose games are not ready (and another one)
        twice = self.games / 'Copy.exe'
        twice.write_bytes(good[0].read_bytes())
        made = self.assemble('Box', [*good, changed, old, other, twice])
        self.assertEqual(made.included, ['Alpha', 'Beta'])
        reasons = {executable: reason for _, executable, reason in made.refused}
        self.assertEqual(reasons['Changed.exe'], 'bundle_refused_unproved')
        self.assertEqual(reasons['Old.exe'], 'bundle_refused_old')
        self.assertEqual(reasons['Nes.exe'], 'bundle_refused_other_machine')
        self.assertEqual(reasons['Copy.exe'], 'bundle_refused_report')     # no report names it
        self.assertTrue(set(reasons.values()) <= set(bundle.REFUSALS))
        record = json.loads((made.folder / 'bundle.json').read_text(encoding='utf-8'))
        self.assertEqual(len(record['refused']), 4)

    def test_without_a_receipt_the_replay_chain_proves_the_file(self):
        # The batch writes a receipt only when the run recorded feedback (the SG-1000 and the ColecoVision record none): the replayed
        # program and its identity trailer then name the published bytes.
        alpha, _ = publish(self.games, 'Alpha', export_receipt=None)
        beta, _ = publish(self.games, 'Beta', export_receipt=None)
        bare, _ = publish(self.games, 'Bare', export_receipt=None, packed_candidate_sha256=None)
        failed, _ = publish(self.games, 'Failed', native_validation={'passed': False})
        made = self.assemble('Box', [alpha, beta, bare, failed])
        self.assertEqual(made.included, ['Alpha', 'Beta'])
        self.assertEqual({e: r for _, e, r in made.refused}, {'Bare.exe': 'bundle_refused_unproved',
                                                             'Failed.exe': 'bundle_refused_unproved'})
        report = fake_report('X', b'program', export_receipt=None, packed_candidate_sha256=sha(b'program'),
                             identity_trailer={'schema': 1, 'program_sha256': sha(b'program'), 'sha256': sha(b'program+trailer')})
        self.assertTrue(bundle.proved(report, sha(b'program+trailer')))
        self.assertFalse(bundle.proved(report, sha(b'other')))

    def test_a_game_that_keeps_its_original_goes_in_whole(self):
        # A ZX Spectrum game converted from 1.15.7 keeps its snapshot or tape after its program, before its identity trailer
        # (retrorecomp/kept_original.py), and its report's trailer record names those bytes: the replay chain proves it, and the stored
        # copy is the whole file, so the original comes back from the game the bundle writes out.
        from retrorecomp import kept_original
        program = fake_exe('Snap')
        report = fake_report('Snap', program, system='zxs', export_receipt=None)
        whole = kept_original.insert(program + export_identity.trailer(export_identity.record_of(report)), {'Snap.z80': b'snapshot' * 99})
        report['identity_trailer'] = {'schema': 1, 'program_sha256': sha(program), 'sha256': sha(whole)}
        report['kept_original'] = {'files': 1, 'bytes': len(whole) - len(program)}
        self.games.rename(self.root / 'ZX Spectrum')
        self.games = self.root / 'ZX Spectrum'
        snap = self.games / 'Snap.exe'
        snap.write_bytes(whole)
        reports = self.games / 'datas' / 'reports' / 'Snap'
        reports.mkdir(parents=True)
        (reports / 'conversion-report.json').write_text(json.dumps(report), encoding='utf-8')
        other, _ = publish(self.games, 'Plain', system='zxs')
        made = self.assemble('Spectrum', [snap, other])
        self.assertEqual((made.included, made.refused), (['Snap', 'Plain'], []))
        read = bundle_format.verify(made.bundle)
        self.assertEqual(read.system, 'zxs')
        out = self.root / 'out.exe'
        bundle_format.extract(made.bundle, read.games[0], out)
        self.assertEqual(out.read_bytes(), whole)
        self.assertEqual(kept_original.read(out), {'Snap.z80': b'snapshot' * 99})
        snap.write_bytes(program + export_identity.trailer(export_identity.record_of(report)))    # the original taken off: not the file checked
        self.assertEqual([m.refused for m in bundle.plan([snap, other])[1]], ['bundle_refused_unproved', ''])

    def test_refusals_of_the_whole_bundle(self):
        alpha, _ = publish(self.games, 'Alpha')
        with self.assertRaises(bundle.BundleRefused) as caught:
            self.assemble('Box', [alpha])
        self.assertEqual(caught.exception.reason, 'bundle_too_few')
        beta, _ = publish(self.games, 'Beta')
        with self.assertRaises(bundle.BundleRefused) as caught:
            self.assemble('Alpha' if os.name == 'nt' else 'Alpha.exe', [alpha, beta])     # never over a game's file
        self.assertEqual(caught.exception.reason, 'bundle_name_taken')
        with self.assertRaises(bundle.BundleRefused) as caught:
            self.assemble('  ', [alpha, beta])
        self.assertEqual(caught.exception.reason, 'bundle_name_bad')
        elsewhere = self.root / 'Other'
        elsewhere.mkdir()
        gamma, _ = publish(elsewhere, 'Gamma')
        with self.assertRaises(bundle.BundleRefused):
            self.assemble('Box', [alpha, gamma])                   # saves are shared only in the games' own folder
        nes = [publish(self.games, name, system='nes')[0] for name in ('N1', 'N2')]
        with self.assertRaises(bundle.BundleRefused) as caught:
            self.assemble('Box', nes)
        self.assertIn('bundle_refused_machine', caught.exception.detail)

    def test_a_bundle_is_never_put_in_a_bundle(self):
        exes = [publish(self.games, name)[0] for name in ('Alpha', 'Beta')]
        made = self.assemble('Box', exes)
        # A report that names the bundle's file (a stale report of a game once called so) reaches the bundle check itself.
        report = self.games / 'datas' / 'reports' / 'Stale' / 'conversion-report.json'
        report.parent.mkdir(parents=True)
        report.write_text(json.dumps(fake_report('Stale', b'', executable=made.bundle.name)), encoding='utf-8')
        member = bundle.check_member(bundle.Member(made.bundle, report), None)
        self.assertEqual(member.refused, 'bundle_refused_bundle')

    def test_the_same_dump_twice_and_another_folder_are_left_out_by_their_reasons(self):
        alpha, beta = (publish(self.games, name)[0] for name in ('Alpha', 'Beta'))
        again, _ = publish(self.games, 'Alpha2', rom={'sha256': sha(b'Alpha'), 'bytes': 1024})
        elsewhere = self.root / 'Other'
        elsewhere.mkdir()
        gamma, _ = publish(elsewhere, 'Gamma')
        made = self.assemble('Box', [alpha, beta, again, gamma])
        self.assertEqual({e: r for _, e, r in made.refused}, {'Alpha2.exe': 'bundle_refused_twice',
                                                             'Gamma.exe': 'bundle_refused_folder'})

    def test_errors_of_the_writer_become_refusals_and_the_icon_only_a_warning(self):
        from unittest import mock
        exes = [publish(self.games, name)[0] for name in ('Alpha', 'Beta')]
        with mock.patch.object(bundle_format, 'write', side_effect=BundleError('two files of one name')):
            with self.assertRaises(bundle.BundleRefused) as caught:
                self.assemble('Box', exes)
        self.assertEqual(caught.exception.reason, 'bundle_format_refused')
        if os.name == 'nt':                       # the icon is made on Windows only
            with mock.patch.object(bundle, 'game_icon', return_value=b'\x89PNG not a picture'):
                made = self.assemble('Box', exes)
            self.assertTrue(bundle_format.verify(made.bundle))
            self.assertTrue(any(w.startswith('icon:') for w in made.warnings))

    def test_a_bundle_its_launcher_does_not_accept_is_never_put_in_place(self):
        exes = [publish(self.games, name)[0] for name in ('Alpha', 'Beta')]
        with self.assertRaises(bundle.BundleRefused) as caught:
            self.assemble('Box', exes, check=True)    # the stand-in launcher is no program: its check fails
        self.assertEqual(caught.exception.reason, 'bundle_check_failed')
        self.assertFalse((self.games / ('Box' + ('.exe' if os.name == 'nt' else ''))).exists())
        self.assertEqual(list((self.games / 'datas' / 'bundles').iterdir()), [])      # no staging left either

    def test_no_report_ever_makes_a_bundle_one_game(self):
        from retrorecomp.batch import _export_records
        from retrorecomp.compiled_games import Inventory, scan
        exes = [publish(self.games, name)[0] for name in ('Alpha', 'Beta')]
        made = self.assemble('Sega', exes)
        stale = self.games / 'datas' / 'reports' / 'Sega' / 'conversion-report.json'
        stale.parent.mkdir(parents=True)
        stale.write_text(json.dumps(fake_report('Sega', b'', executable=made.bundle.name)), encoding='utf-8')     # now the bundle's file
        owners = {name for name, _ in _export_records(self.games)}
        self.assertNotIn(made.bundle.name, owners)
        self.assertIn('Alpha.exe', owners)
        unidentified = []
        inventory = Inventory(self.root / 'inventory.json', base=self.root)
        scan(inventory, [self.root], {}, unidentified=unidentified)
        self.assertNotIn(made.bundle, [Path(p) for p in unidentified])
        self.assertNotIn(os.path.normcase(str(made.bundle)), {g.key for g in inventory.snapshot()})

    def test_names(self):
        suffix = '.exe' if os.name == 'nt' else ''
        self.assertEqual(bundle.file_name('  Les  jeux: Sega?  '), 'Les jeux- Sega' + suffix)
        folder = bundle.folder_name('Les jeux é.exe')
        self.assertTrue(bundle_format.FOLDER.fullmatch(folder), folder)
        self.assertTrue(folder.startswith('Les_jeux_e-'))
        self.assertNotEqual(bundle.folder_name('Box.exe'), bundle.folder_name('Box2.exe'))
        self.assertTrue(bundle_format.executable_name_ok('あ' * 65 + '.exe'))           # 199 bytes of UTF-8
        self.assertFalse(bundle_format.executable_name_ok('あ' * 66 + '.exe'))          # 202: the launcher's limit is bytes
        for reserved in ('menu.txt', 'Bundle.JSON', 'reports', 'last.txt', 'game.part', 'launcher.lock', 'Covers'):
            self.assertFalse(bundle_format.executable_name_ok(reserved), reserved)

    def test_the_cover_is_the_box_art_else_the_icon_else_a_label(self):
        from unittest import mock
        from PIL import Image

        def png(colour, size):
            out = BytesIO()
            Image.new('RGBA', size, colour).save(out, format='PNG')
            return out.getvalue()
        art = self.root / 'box art.png'
        art.write_bytes(png((200, 30, 30, 255), (300, 420)))
        exe, report_path = publish(self.games, 'Alpha', artwork={'embedded': True, 'source': 'local', 'image': str(art)})
        member = bundle.Member(exe, report_path, report=json.loads(report_path.read_text(encoding='utf-8')))
        icon = png((30, 30, 200, 255), (256, 256))
        with mock.patch.object(bundle, 'game_icon', return_value=icon):
            with Image.open(BytesIO(bundle.cover_picture(member))) as cover:              # the box art, made small
                self.assertEqual((cover.format, cover.mode, cover.size), ('BMP', 'RGB', (240, 336)))
                self.assertEqual(cover.getpixel((120, 168)), (200, 30, 30))
            member.report['cover_applied'] = {'sha256': 'x'}                             # a cover applied since: the icon has it
            with Image.open(BytesIO(bundle.cover_picture(member))) as cover:
                self.assertEqual(cover.size, (240, 240))
                self.assertEqual(cover.getpixel((120, 120)), (30, 30, 200))
            del member.report['cover_applied']
            art.write_bytes(b'not a picture')                                            # a damaged file: the label
            self.assertIsNone(bundle.cover_picture(member))
        with mock.patch.object(bundle, 'game_icon', return_value=None):
            member.report['artwork'] = {'embedded': False, 'source': 'missing', 'image': None}
            self.assertIsNone(bundle.cover_picture(member))                              # nothing: the label

    def test_a_bundle_stores_the_covers_it_has_and_says_which_it_lacks(self):
        from unittest import mock
        from PIL import Image
        art = self.root / 'alpha.png'
        Image.new('RGB', (480, 672), (10, 200, 10)).save(art, format='PNG')
        alpha, _ = publish(self.games, 'Alpha', artwork={'embedded': True, 'source': 'local', 'image': str(art)})
        beta, _ = publish(self.games, 'Beta')
        with mock.patch.object(bundle, 'game_icon', return_value=None):
            made = self.assemble('Box', [alpha, beta])
        read = bundle_format.verify(made.bundle)
        with Image.open(BytesIO(bundle_format.cover_bytes(made.bundle, read.games[0]))) as cover:
            self.assertEqual(cover.getpixel((60, 84)), (10, 200, 10))
        self.assertIsNone(read.games[1].cover)
        self.assertTrue(any(w.startswith('no cover: ') and 'Beta' in w for w in made.warnings), made.warnings)
        self.assertNotIn('artwork', read.manifest['games'][0]['report'])      # the picture's path on the player's PC stays out

    def test_the_icon_stacks_up_to_three_pictures(self):
        from PIL import Image

        def picture(colour):
            out = BytesIO()
            Image.new('RGBA', (256, 256), colour).save(out, format='PNG')
            return out.getvalue()
        png = bundle.stacked_icon([picture((255, 0, 0, 255)), None, picture((0, 255, 0, 255)), picture((0, 0, 255, 255)),
                                   picture((9, 9, 9, 255))])
        with Image.open(BytesIO(png)) as icon:
            self.assertEqual(icon.size, (256, 256))
            self.assertEqual(icon.getpixel((250, 250))[:3], (255, 0, 0))     # the first game at the front
            self.assertEqual(icon.getpixel((5, 5))[:3], (0, 0, 255))         # the third at the back
            self.assertEqual(icon.getpixel((250, 5))[3], 0)


class ProfileTests(unittest.TestCase):
    def test_only_the_checked_machines_go_into_bundles(self):
        from retrorecomp.systems import ALL_PROFILES
        self.assertEqual(sorted(profile.id for profile in ALL_PROFILES if profile.bundle_home), ['c64', 'coleco', 'sg1000', 'zxs'])

    def test_the_launcher_stamp_follows_its_source(self):
        self.assertRegex(bundle.launcher_stamp(), '^[0-9a-f]{64}$')


class EnvironmentTests(unittest.TestCase):
    def test_the_converter_never_carries_a_bundles_variables_on(self):
        import subprocess
        import sys
        env = {**os.environ, 'RETRO_RECOMP_HOME': str(ROOT), 'RETRO_RECOMP_BUNDLE': 'menu.txt', 'RETRO_RECOMP_BUNDLE_GAME': 'x',
               'RETRO_RECOMP_BUNDLE_START': '1', 'RETRO_RECOMP_BUNDLE_RAISE': '1', 'RETRO_RECOMP_BUNDLE_LAUNCHER': '1234'}
        said = subprocess.run([sys.executable, '-B', '-c', 'import os, retrorecomp; print([n for n in os.environ if '
                               '"BUNDLE" in n or n == "RETRO_RECOMP_HOME"])'], cwd=ROOT, env=env, capture_output=True, text=True)
        self.assertEqual(said.stdout.strip(), '[]', said.stderr)


class LauncherTests(unittest.TestCase):
    def test_the_launcher_starts_switches_and_refuses_as_written(self):
        try:
            from retrorecomp.core import toolchain
            toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        spec = importlib.util.spec_from_file_location('bundle_selftest', ROOT / 'tools' / 'bundle_selftest.py')
        selftest = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(selftest)
        with tempfile.TemporaryDirectory() as folder:
            result = selftest.run_checks(Path(folder))
        self.assertEqual(result['messages'], [])
        self.assertGreaterEqual(result['passed'], 27)


if __name__ == '__main__':
    unittest.main()
