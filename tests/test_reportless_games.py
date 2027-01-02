"""Games copied without their report (29 November 2026: six exes copied to a second PC without `datas/reports` were listed
nowhere, and the multiplayer lobby told the guest to convert them). In scratch folders only:

* an exe that embeds its ROM identity gets its report rebuilt beside it by the scan (Arthur: « il faut les recréer à la
  volée »), with only what the file says, marked `rebuilt`; every measure stays unknown, never zero;
* where that folder cannot be written the row is listed « Report missing » (Game.reportless);
* an exe that cannot be identified is named on the status line;
* Delete game proves such a row from its marker, and an older unmarked export from its own conversion's receipt;
* the lobby never takes a rebuilt report without an identity record for the same game.
"""
import hashlib
import json
import os
import shutil
import sys
import tempfile
import time
import types
import unittest
from dataclasses import asdict
from pathlib import Path
from threading import Event
from unittest.mock import patch

from retrorecomp import compiled_games, game_removal
from retrorecomp.compiled_games import Inventory, folder_system, game_from_report, rebuild_report, scan
from retrorecomp.feedback import encode

NOTICE = b'\r\n## RetroRecomp\r\n\r\nMIT License\r\n'


def marked(path: Path, identity: str, extra=b'') -> Path:
    """An exe as every machine but SMS/GG/GB/GBC writes it: the explicit marker with the ROM identity."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'MZ' + b'\0' * 64 + b'[Retro-Recomp]\0' + identity.encode() + b'\0' + NOTICE + extra)
    return path


def unmarked(path: Path, notice=True) -> Path:
    """An exe without a ROM identity (the SMS/GG/GB/GBC exports before 1.11.0): only the licence notice, or nothing."""
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b'MZ' + b'\0' * 64 + (NOTICE if notice else b'some other program'))
    return path


def report_for(exe: Path, identity: str, system='md', receipt=None, name=None) -> Path:
    """The report a conversion writes (its receipt: the exe's SHA-256 when it was built)."""
    report = exe.parent / f'datas/reports/{name or exe.stem}-{identity[:12]}/conversion-report.json'
    report.parent.mkdir(parents=True, exist_ok=True)
    report.write_text(json.dumps({'tool': 'Retro-Recomp', 'version': '1.11.0', 'system': {'id': system},
        'title': 'Sonic The Hedgehog', 'scan_level': 'thorough', 'rom': {'sha256': identity, 'name': 'sonic.md'},
        'executable': exe.name, 'runtime_feedback': {'identity': identity,
            'fingerprint': hashlib.sha256(encode([], system, identity)).hexdigest()},
        'export_receipt': {'sha256': receipt or hashlib.sha256(exe.read_bytes()).hexdigest()},
        'final_checks': [{'interpreter_percent': 2}]}), encoding='utf-8')
    return report


class Scratch(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()
        self.games = self.root / 'Games'
        self.inventory = Inventory(self.root / 'converter/compiled-games.json')
        env = patch.dict(os.environ, {'RETRO_RECOMP_LIBRARY_DIR': str(self.root / 'knowledge')})
        env.start()
        self.addCleanup(env.stop)

    def listed(self):
        return {Path(game.executable).relative_to(self.root).as_posix(): game for game in self.inventory.snapshot()}


class Rebuild(Scratch):
    def test_a_bare_exe_gets_its_report_back_with_what_the_file_says(self):
        exe = marked(self.games / 'mega drive/Sonic.exe', 'c' * 64)        # any case: Windows folders are not case-sensitive
        rebuilt = []
        self.assertEqual(scan(self.inventory, [self.games], {}, rebuilt=rebuilt), 1)
        self.assertEqual(rebuilt, [exe])
        game = self.listed()['Games/mega drive/Sonic.exe']
        self.assertTrue(game.rebuilt)
        self.assertFalse(game.reportless)
        self.assertEqual((game.system, game.identity, game.title, game.target), ('md', 'c' * 64, 'Sonic', 'windows-x86_64'))
        # Nothing measured: unknown, never « standard » or 0 %.
        self.assertEqual((game.level, game.version, game.compatible, game.tested_fallback), ('', '', '', False))
        report = json.loads(Path(game.report).read_text(encoding='utf-8'))
        self.assertEqual(Path(game.report).parent, exe.parent / 'datas/reports' / ('c' * 64))     # its identity, never its title
        self.assertEqual(report['rebuilt']['from'], 'executable')
        self.assertEqual(report['rebuilt']['schema'], compiled_games.REBUILT_SCHEMA)
        self.assertEqual(report['export_receipt'], {'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()})
        self.assertEqual({key: report[key] for key in ('tool', 'system', 'title', 'executable', 'target', 'rom')},
                         {'tool': 'Retro-Recomp', 'system': {'id': 'md'}, 'title': 'Sonic', 'executable': 'Sonic.exe',
                          'target': 'windows-x86_64', 'rom': {'sha256': 'c' * 64}})
        for unknown in ('version', 'scan_level', 'final_checks', 'simulation_identity', 'scan', 'validation'):
            self.assertNotIn(unknown, report)
        # The next scan reads it like any report: no marker read, the same row.
        from retrorecomp import batch
        with patch.object(batch, '_embedded_export_identity', side_effect=AssertionError('claimed by its report')):
            scan(self.inventory, [self.games], {})
        self.assertTrue(self.listed()['Games/mega drive/Sonic.exe'].rebuilt)

    def test_the_version_comes_only_from_a_plain_build_label(self):
        one = marked(self.games / 'Mega Drive/One.exe', 'c' * 64, b'Retro-Recomp v1.10.2\0')
        two = marked(self.games / 'Mega Drive/Two.exe', 'd' * 64, b'Retro-Recomp v1.9.0\0Retro-Recomp v1.10.0\0')
        scan(self.inventory, [self.games], {})
        rows = self.listed()
        self.assertEqual(rows['Games/Mega Drive/One.exe'].version, '1.10.2')      # an older converter's exe, copied here
        self.assertEqual(rows['Games/Mega Drive/Two.exe'].version, '')            # two labels: unknown
        self.assertNotIn('version', json.loads(Path(rows['Games/Mega Drive/Two.exe'].report).read_text(encoding='utf-8')))

    def reader(self, record):
        """The multiplayer specialist's reader (retrorecomp/export_identity.py, its branch), standing in: `read(path)`."""
        module = types.ModuleType('retrorecomp.export_identity')
        module.read = lambda path: None if record is None else dict(record)
        return patch.dict(sys.modules, {'retrorecomp.export_identity': module})

    def test_an_identity_record_in_the_exe_fills_the_lobby_fields(self):
        exe = marked(self.games / 'Nintendo NES/Contra.exe', 'e' * 64)
        record = {'system': {'id': 'nes'}, 'rom': {'sha256': 'e' * 64}, 'version': '1.11.0',
                  'simulation_identity': {'schema': 2, 'rom': 'e' * 64}, 'zapper': False,
                  'tool': 'x', 'export_receipt': {'sha256': '0' * 64}, 'title': 'Not read'}
        with self.reader(record):
            report = json.loads(rebuild_report(exe, 'nes', 'e' * 64, 'Contra').read_text(encoding='utf-8'))
        self.assertEqual(report['rebuilt']['from'], 'executable+trailer')
        self.assertEqual((report['version'], report['simulation_identity'], report['zapper']),
                         ('1.11.0', record['simulation_identity'], False))
        # What the scan proves itself is never taken from the record.
        self.assertEqual((report['system'], report['tool'], report['title'], report['export_receipt']['sha256']),
                         ({'id': 'nes'}, 'Retro-Recomp', 'Contra', hashlib.sha256(exe.read_bytes()).hexdigest()))
        # A record naming another dump or another machine is dropped whole.
        for wrong in ({'rom': {'sha256': 'f' * 64}}, {'system': {'id': 'snes'}}):
            other = marked(self.games / f'Nintendo NES/Other {len(wrong)}{list(wrong)[0]}.exe', 'e' * 64)
            with self.reader({**record, **wrong}):
                report = json.loads(rebuild_report(other, 'nes', 'e' * 64, other.stem).read_text(encoding='utf-8'))
            self.assertEqual(report['rebuilt']['from'], 'executable')
            self.assertNotIn('simulation_identity', report)

    def test_an_exe_with_only_an_identity_record_is_identified_by_it(self):
        exe = unmarked(self.games / 'Master System/Operation Wolf.exe')
        record = {'system': {'id': 'sms'}, 'rom': {'sha256': 'a' * 64}, 'version': '1.11.0'}
        found = []
        with self.reader(record):
            scan(self.inventory, [self.games], {}, unidentified=found)
            game = self.inventory.snapshot()[0]
            self.assertEqual(game_removal.plan(game, [self.games]).files, [exe, Path(game.report).parent])
        self.assertEqual(found, [])
        self.assertEqual((game.system, game.identity, game.version, game.rebuilt), ('sms', 'a' * 64, '1.11.0', True))
        # Without the reader (a release before it) the same exe is only named.
        self.inventory = Inventory(self.root / 'converter/other.json')
        shutil.rmtree(exe.parent / 'datas')
        found = []
        with self.reader(None):
            scan(self.inventory, [self.games], {}, unidentified=found)
        self.assertEqual(found, [exe])

    def test_a_copy_never_borrows_the_report_of_the_original(self):
        original = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        report_for(original, 'c' * 64)
        copy = marked(self.root / 'Other PC/Games/Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        scan(self.inventory, [self.games, copy.parent.parent], {})
        rows = self.listed()
        self.assertEqual(rows['Games/Mega Drive/Sonic.exe'].level, 'thorough')
        self.assertFalse(rows['Games/Mega Drive/Sonic.exe'].rebuilt)
        copied = rows['Other PC/Games/Mega Drive/Sonic.exe']
        self.assertTrue(copied.rebuilt)
        self.assertEqual(copied.title, 'Sonic The Hedgehog')          # the name the player knows it by stays
        self.assertEqual((copied.level, copied.version, copied.tested_fallback), ('', '', False))
        self.assertTrue(Path(copied.report).is_relative_to(copy.parent))

    def test_the_conversion_s_own_report_wins_once_copied_too(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        rebuilt = self.listed()['Games/Mega Drive/Sonic.exe'].report
        real = report_for(exe, 'c' * 64)
        os.utime(rebuilt, (time.time() + 60, time.time() + 60))               # even when the rebuilt one is newer
        scan(self.inventory, [self.games], {})
        game = self.listed()['Games/Mega Drive/Sonic.exe']
        self.assertFalse(game.rebuilt)
        self.assertEqual((Path(game.report), game.level), (real.resolve(), 'thorough'))

    def test_a_folder_that_cannot_be_written_falls_back_to_report_missing(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        (exe.parent / 'datas').write_text('not a folder')                     # its datas cannot hold a report
        scan(self.inventory, [self.games], {})
        game = self.listed()['Games/Mega Drive/Sonic.exe']
        self.assertTrue(game.reportless)
        self.assertEqual((game.system, game.identity, game.report, game.level), ('md', 'c' * 64, '', ''))
        other = marked(self.games / 'Super Nintendo/Mario.exe', 'd' * 64)
        real = compiled_games.atomic_json
        def refusing(target, value):
            if Path(target).name == 'conversion-report.json':
                raise PermissionError('read-only')
            return real(target, value)
        with patch.object(compiled_games, 'atomic_json', side_effect=refusing):
            scan(self.inventory, [self.games], {})
        self.assertTrue(self.listed()['Games/Super Nintendo/Mario.exe'].reportless)
        self.assertFalse(other.with_name('datas').joinpath('reports', 'd' * 64, 'conversion-report.json').exists())

    def test_an_existing_report_is_never_overwritten(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        taken = exe.parent / 'datas/reports' / f'Sonic-{"c" * 12}' / 'conversion-report.json'
        taken.parent.mkdir(parents=True)
        taken.write_text('{"tool": "Retro-Recomp", "executable": "Sonic (renamed).exe"}', encoding='utf-8')
        before = taken.read_bytes()
        scan(self.inventory, [self.games], {})
        self.assertEqual(taken.read_bytes(), before)
        # the rebuilt report goes to the game's own folder (its identity, 1.15.4), never over the one there
        self.assertEqual(Path(self.listed()['Games/Mega Drive/Sonic.exe'].report).parent.name, 'c' * 64)
        held = exe.parent / 'datas/reports' / ('c' * 64) / 'conversion-report.json'
        held.write_text('{"tool": "Retro-Recomp", "executable": "Other.exe"}', encoding='utf-8')
        before = held.read_bytes()
        self.assertEqual(rebuild_report(exe, 'md', 'c' * 64, 'Sonic').parent.name, f'{"c" * 64}-2')
        self.assertEqual(held.read_bytes(), before)

    def test_never_outside_the_scanned_folder(self):
        exe = marked(self.root / 'elsewhere/Mega Drive/Sonic.exe', 'c' * 64)
        self.assertIsNone(rebuild_report(exe, 'md', 'c' * 64, 'Sonic', root=self.games))
        self.assertFalse((exe.parent / 'datas').exists())

    def test_rebuild_off_writes_nothing(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {}, rebuild=False)
        self.assertTrue(self.listed()['Games/Mega Drive/Sonic.exe'].reportless)
        self.assertFalse((exe.parent / 'datas/reports').exists())


class Scan(Scratch):
    def test_what_cannot_be_identified_is_only_named(self):
        unmarked(self.games / 'Master System/Operation Wolf.exe')         # ours, no ROM identity
        unmarked(self.games / 'Master System/Tool.exe', notice=False)      # someone else's program
        unmarked(self.games / 'Light guns/Shooting Gallery.exe')           # no console folder: never read for the notice
        lost = marked(self.root / 'Games/Light guns/Rambo.exe', 'd' * 64)  # ours, but which machine?
        found = []
        self.assertEqual(scan(self.inventory, [self.games], {}, unidentified=found), 0)
        self.assertEqual(self.inventory.snapshot(), [])
        self.assertEqual(sorted(path.name for path in found), ['Operation Wolf.exe', 'Rambo.exe'])
        self.assertIn(lost, found)
        self.assertFalse((self.games / 'Master System/datas/reports').exists())     # nothing is written for them

    def test_markers_are_read_only_for_exes_no_report_claims(self):
        claimed = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        report_for(claimed, 'c' * 64)
        bare = marked(self.games / 'Mega Drive/Streets of Rage 2.exe', 'e' * 64)
        from retrorecomp import batch
        read = []
        real = batch._embedded_export_identity
        with patch.object(batch, '_embedded_export_identity', side_effect=lambda path, seen=None: read.append(Path(path)) or real(path, seen)), \
                patch.object(compiled_games, 'branded', side_effect=AssertionError('marked exes need no notice read')):
            scan(self.inventory, [self.games], {})
        self.assertEqual(read, [bare])
        self.assertEqual(len(self.inventory.snapshot()), 2)

    def test_a_cancelled_scan_reads_and_writes_nothing(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        cancel = Event()
        cancel.set()
        with patch.object(compiled_games, 'branded', side_effect=AssertionError('cancelled')):
            scan(self.inventory, [self.games], {}, cancel=cancel)
        self.assertEqual(self.inventory.snapshot(), [])
        self.assertFalse((exe.parent / 'datas').exists())

    def test_the_flags_read_in_the_release_before(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        marked(self.games / 'Super Nintendo/Mario.exe', 'd' * 64)
        (self.games / 'Super Nintendo/datas').write_text('not a folder')
        scan(self.inventory, [self.games], {})
        saved = {Path(row['executable']).name: row for row in
                 json.loads(self.inventory.path.read_text(encoding='utf-8'))['games']}
        self.assertNotIn('reportless', saved['Mario.exe'])
        self.assertNotIn('rebuilt', saved['Mario.exe'])                    # saved only when True, like custom_settings
        self.assertIs(saved['Sonic.exe']['rebuilt'], True)
        again = {Path(g.executable).name: g for g in Inventory(self.inventory.path).snapshot()}
        self.assertTrue(again['Mario.exe'].reportless)
        self.assertTrue(again['Sonic.exe'].rebuilt)

    def test_the_quiet_refresh_keeps_a_rebuilt_level_unknown(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        compiled_games.refresh_changed(self.inventory)
        game = self.inventory.snapshot()[0]
        self.assertEqual(compiled_games.refresh(game).level, '')

    def test_one_console_folder_name_per_machine(self):
        self.assertEqual(folder_system(Path('X/Master System')), 'sms')
        self.assertEqual(folder_system(Path('X/game boy advance')), 'gba')
        self.assertIsNone(folder_system(Path('X/Light guns')))
        self.assertTrue(compiled_games.branded(unmarked(self.root / 'a.exe')))
        self.assertFalse(compiled_games.branded(unmarked(self.root / 'b.exe', notice=False)))
        split = self.root / 'c.exe'                                          # a notice cut by the read chunk is still found
        split.write_bytes(b'MZ' + b'\0' * 9 + b'RetroRecomp')
        self.assertTrue(compiled_games.branded(split, chunk=16))


class Removal(Scratch):
    def test_delete_game_proves_a_rebuilt_row_from_its_marker(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {})
        game = self.inventory.snapshot()[0]
        self.assertEqual(game_removal.plan(game, [self.games]).files, [exe, Path(game.report).parent])
        exe.write_bytes(b'MZ another game')                                  # replaced since the scan: not this game
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(game, [self.games])

    def test_an_unmarked_export_is_proved_by_its_own_receipt(self):
        exe = unmarked(self.games / 'Master System/Operation Wolf.exe')
        report = report_for(exe, 'a' * 64, system='sms')
        scan(self.inventory, [self.games], {})
        game = self.inventory.snapshot()[0]
        self.assertEqual(game_removal.plan(game, [self.games]).files, [exe, report.parent])
        exe.write_bytes(exe.read_bytes() + b'changed')                        # the receipt no longer matches
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(game, [self.games])

    def test_a_wrong_receipt_or_a_rebuilt_report_proves_nothing(self):
        exe = unmarked(self.games / 'Master System/Operation Wolf.exe')
        report = report_for(exe, 'a' * 64, system='sms', receipt='0' * 64)
        game = game_from_report(report)
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(game, [self.games])
        data = json.loads(report.read_text(encoding='utf-8'))
        data['export_receipt'] = {'sha256': hashlib.sha256(exe.read_bytes()).hexdigest()}
        data['rebuilt'] = {'schema': 1, 'from': 'executable'}
        report.write_text(json.dumps(data), encoding='utf-8')
        with self.assertRaises(game_removal.Refused):
            game_removal.plan(game_from_report(report), [self.games])


class Lobby(Scratch):
    def test_a_rebuilt_report_without_an_identity_record_is_never_the_same_game(self):
        from retrorecomp import simulation_identity
        from retrorecomp.netplay import control
        from retrorecomp.netplay.lobby_check import LocalLibrary
        marked(self.games / 'Nintendo NES/Contra.exe', 'e' * 64, b'Retro-Recomp v1.11.0\0')
        scan(self.inventory, [self.games], {})
        self.assertTrue(self.inventory.snapshot()[0].rebuilt)
        host = control.Game(mode=control.MODE_PORTABLE, schema=simulation_identity.SCHEMA, seats_max=2, machine='nes',
                            converter=(1, 11, 0), rom=bytes.fromhex('e' * 64), engine=bytes(32), options=bytes(32),
                            sources=bytes(32), firmware=bytes(32), title='Contra', game_options='')
        answer = LocalLibrary(self.inventory).check(host)
        self.assertNotEqual(answer.status, control.CHECK_SAME)
        self.assertNotEqual(answer.status, control.CHECK_MISSING)          # found: the lobby says what is missing instead


class Labels(unittest.TestCase):
    def game(self, **fields):
        return compiled_games.Game('C:/G/Sonic.exe', 'md', 'c' * 64, 'Sonic', **fields)

    def test_a_reconversion_retires_the_rebuilt_report(self):
        from retrorecomp.reconvert_run import retire_rebuilt
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            exe = marked(root / 'Mega Drive/Sonic.exe', 'c' * 64)
            old = rebuild_report(exe, 'md', 'c' * 64, 'Sonic')
            game = game_from_report(old)
            written = report_for(exe, 'c' * 64, name='Sonic_The_Hedgehog')      # the ROM's title names the folder
            self.assertFalse(retire_rebuilt(game, old))                        # the same folder: kept
            self.assertTrue(retire_rebuilt(game, written))
            self.assertFalse(old.parent.exists())
            self.assertTrue(written.exists())
            self.assertFalse(retire_rebuilt(game_from_report(written), written))

class ExeAlone(Scratch):
    """An exe whose report is lost is still listed (Arthur, 17 December 2026: a player who moves the exes, deletes the Retro-Recomp
    folder and rebuilds the list must find every one), and the scan reads each file once."""

    def reads(self):
        return patch('retrorecomp.batch._embedded_export_identity', wraps=__import__('retrorecomp.batch', fromlist=['x'])._embedded_export_identity)

    def test_an_exe_without_its_report_is_listed_with_what_it_carries(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {}, rebuild=False)
        game = self.listed()['Games/Mega Drive/Sonic.exe']
        self.assertTrue(game.reportless)
        self.assertEqual((game.system, game.identity, game.title, game.target), ('md', 'c' * 64, 'Sonic', 'windows-x86_64'))
        self.assertFalse((exe.parent / 'datas/reports').exists())

    def bare(self, inventory, **kw):
        """A scan that may write but cannot write a report: the rows stay report-less and the index is the only memory."""
        with patch.object(compiled_games, 'rebuild_report', return_value=None):
            return scan(inventory, [self.games] if 'roots' not in kw else kw.pop('roots'), {}, **kw)

    def test_the_batch_file_never_names_a_machine(self):
        marked(self.games / 'Anywhere/Rambo.exe', 'd' * 64)
        batch = self.games / 'datas/Retro-Recomp-batch.json'
        batch.parent.mkdir(parents=True)
        batch.write_text(json.dumps({'games': [{'system': 'msx2', 'sha256': 'd' * 64, 'rom': 'rambo.rom'}]}))
        found = []
        self.assertEqual(scan(self.inventory, [self.games], {}, unidentified=found), 0)
        self.assertEqual(self.inventory.snapshot(), [])

    def test_a_report_found_in_this_scan_names_a_copy_without_one(self):
        # `Copies` is walked before `Mega Drive`: every report is known before the first exe is looked at
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        report_for(exe, 'c' * 64)
        marked(self.games / 'Copies/Sonic copy.exe', 'c' * 64)
        found = []
        self.assertEqual(scan(self.inventory, [self.games], {}, unidentified=found), 2)
        copy = self.listed()['Games/Copies/Sonic copy.exe']
        self.assertEqual((copy.system, copy.title), ('md', 'Sonic The Hedgehog'))
        self.assertEqual(found, [])

    def test_a_replacement_with_the_same_size_and_date_is_read_again(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        self.bare(self.inventory)
        stat = exe.stat()
        other = exe.with_name('new.tmp')
        other.write_bytes(exe.read_bytes().replace(b'c' * 64, b'e' * 64))
        os.utime(other, ns=(stat.st_atime_ns, stat.st_mtime_ns))
        exe.unlink()
        other.rename(exe)
        self.bare(self.inventory)
        self.assertEqual(self.listed()['Games/Mega Drive/Sonic.exe'].identity, 'e' * 64)

    def test_a_scan_that_cannot_write_reports_writes_no_index(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        scan(self.inventory, [self.games], {}, rebuild=False)
        self.assertFalse((self.games / 'Mega Drive/datas').exists())

    def test_an_exe_with_its_report_is_unchanged(self):
        exe = marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        report_for(exe, 'c' * 64)
        scan(self.inventory, [self.games], {})
        game = self.listed()['Games/Mega Drive/Sonic.exe']
        self.assertFalse(game.reportless)
        self.assertEqual((game.title, game.rebuilt, game.version), ('Sonic The Hedgehog', False, '1.11.0'))

    def test_an_exe_that_carries_nothing_is_skipped(self):
        unmarked(self.games / 'Mega Drive/Other.exe', notice=False)
        (self.games / 'Mega Drive/notes.bin').write_bytes(b'not an executable')
        self.assertEqual(scan(self.inventory, [self.games], {}), 0)
        self.assertEqual(self.inventory.snapshot(), [])

    def test_a_second_scan_reads_no_file_again(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        unmarked(self.games / 'Master System/Operation Wolf.exe')
        with self.reads() as first:
            self.bare(self.inventory, unidentified=[])
        self.assertEqual(first.call_count, 2)
        self.assertTrue((self.games / 'Mega Drive/datas/games-index.json').is_file())
        with self.reads() as second, patch.object(compiled_games, 'branded', side_effect=AssertionError('read again')), \
                patch.object(compiled_games, 'trailer_record', side_effect=AssertionError('read again')):
            found = []
            self.assertEqual(self.bare(Inventory(self.inventory.path), unidentified=found), 1)
        self.assertEqual(second.call_count, 0)
        self.assertEqual([path.name for path in found], ['Operation Wolf.exe'])
        # a file that changed is read again
        marked(self.games / 'Mega Drive/Sonic.exe', 'e' * 64, extra=b'more')
        with self.reads() as third:
            self.bare(self.inventory)
        self.assertEqual(third.call_count, 1)
        self.assertEqual(self.listed()['Games/Mega Drive/Sonic.exe'].identity, 'e' * 64)

    def test_a_moved_machine_folder_comes_back_from_its_index_without_opening_an_exe(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        marked(self.games / 'Mega Drive/Rambo.exe', 'd' * 64)
        self.bare(self.inventory)
        moved = self.root / 'Elsewhere/Mega Drive'
        moved.parent.mkdir()
        shutil.move(str(self.games / 'Mega Drive'), str(moved))      # the games with their datas folder
        fresh = Inventory(self.root / 'converter2/compiled-games.json')
        with self.reads() as reads, patch.object(compiled_games, 'trailer_record', side_effect=AssertionError('read')):
            self.assertEqual(self.bare(fresh, roots=[moved.parent]), 2)
        self.assertEqual(reads.call_count, 0)
        self.assertEqual(sorted(game.identity for game in fresh.snapshot()), ['c' * 64, 'd' * 64])
        self.assertTrue(all(game.system == 'md' and game.reportless for game in fresh.snapshot()))

    def test_a_folder_that_cannot_be_written_still_scans(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        real = compiled_games.atomic_json
        def refusing(target, value):
            if Path(target).name == compiled_games.INDEX_NAME:
                raise PermissionError('read-only')
            return real(target, value)
        with patch.object(compiled_games, 'atomic_json', side_effect=refusing):
            self.assertEqual(self.bare(self.inventory), 1)

    def test_a_damaged_memory_is_only_a_read(self):
        marked(self.games / 'Mega Drive/Sonic.exe', 'c' * 64)
        index = self.games / 'Mega Drive/datas' / compiled_games.INDEX_NAME
        index.parent.mkdir()
        index.write_text('{broken')
        self.assertEqual(self.bare(self.inventory), 1)


if __name__ == '__main__':
    unittest.main()
