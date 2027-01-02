"""The same Amiga game in another file (an install packed again, an .hdf of an .lha) is not converted a second time by the batch, on
synthetic installs written by the test (authored words, no game, no ROM, no Kickstart). Arthur's review of 27 December 2026: decided
at the conversion from the reports' recovery records, never during the scan, the old archives never opened."""
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from retrorecomp import amiga, amiga_conversion, amiga_same_game
from tests.test_amiga_lha import level1, level2
from tests.test_amiga_media import icon, volume
from tests.test_amiga_whdload import hunk_file, slave_code

SLAVE = hunk_file(slave_code())
DATA = (('data/Disk.1', b'\x01' * 64), ('data/Disk.2', b'\x02' * 32))


def archive(folder='Game', data=DATA, extra=(), slave=SLAVE, writer=level1):
    """An install: the slave in `folder`, its data files, then `extra` members (packaging another collection adds)."""
    members = [(f'{folder}/Game.Slave', slave)] + [(f'{folder}/{name}', content) for name, content in data] + list(extra)
    if writer is level2:
        return b''.join(level2(name.rsplit('/', 1)[-1], content, name.rsplit('/', 1)[0] + '/') for name, content in members) + b'\x00'
    return b''.join(writer(name, content) for name, content in members) + b'\x00'


class Machine:
    """A machine's folder of exports, with a report written as the conversion writes its recovery record."""

    def __init__(self, test):
        folder = TemporaryDirectory()
        test.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()          # a CI runner's temp folder may come under its short name (RUNNER~1)
        self.output = self.root / 'Games'
        self.folder = self.output / 'Amiga'

    def write(self, name, blob):
        path = self.root / 'roms' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(blob)
        return path

    def report(self, source, executable='Game.exe', core=None):
        reading = amiga.read_input(source)
        work = self.root / 'work'
        extracted = amiga_conversion.extract_install(reading, work)
        pad = amiga_conversion.cd32_pad(reading, extracted['slave'])
        report = {'executable': executable, 'rom': reading.metadata(), 'source_rom': str(source),
                  'recovery': amiga_conversion.recovery_record(reading, extracted, work),
                  'whdload': {'video': 'NTSC' if amiga_conversion.ntsc_install(reading) else 'PAL',
                              'pad': 'CD32 pad' if pad else 'joystick'}, **({'core': core} if core else {})}
        return report

    def converted(self, source, executable='Game.exe', **options):
        report = self.report(source, executable, **options)
        folder = self.folder / 'datas' / 'reports' / f'{Path(executable).stem}-{report["rom"]["sha256"][:12]}'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'conversion-report.json').write_text(json.dumps(report), encoding='utf-8')
        (self.folder / executable).write_bytes(b'MZ')
        return report

    def reports(self):
        from retrorecomp.batch import _read_reports
        return _read_reports(self.folder)

    def same(self, source, core=''):
        return amiga_same_game.same_game_export('amiga', amiga.read_input(source), self.folder, self.reports(), core)


class KeyTests(unittest.TestCase):
    def setUp(self):
        self.machine = Machine(self)
        self.first = self.machine.write('first/Game_v1.0_0001.lha', archive())
        self.machine.converted(self.first)

    def test_the_same_game_packed_again_is_found(self):
        again = self.machine.write('amigavision/Game.lha', archive(
            'Game Folder', data=tuple(reversed(DATA)), writer=level2,
            extra=(('Game Folder/ReadMe', b'another collection'), ('Game Folder/igame.iff', b'FORM'), ('Game Folder.info', b'icon'))))
        self.assertNotEqual(hashlib.sha256(self.first.read_bytes()).digest(), hashlib.sha256(again.read_bytes()).digest())
        self.assertEqual(self.machine.same(again), self.machine.folder / 'Game.exe')

    def test_the_old_archive_is_never_needed(self):
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        self.first.unlink()
        self.assertEqual(self.machine.same(again), self.machine.folder / 'Game.exe')

    def test_the_report_key_is_the_queued_file_key(self):
        report = self.machine.reports()[0][1]
        slave, found = amiga_same_game.report_key(report, 'amiga')
        self.assertEqual(slave, hashlib.sha256(SLAVE).hexdigest())
        files = [(name, hashlib.sha256(data).hexdigest()) for name, data in DATA]
        self.assertEqual(found, amiga_same_game.key(slave, [(n.removeprefix('data/'), s) for n, s in files], (), False, False, ''))

    def test_another_data_file_or_slave_is_another_game(self):
        for name, blob in (('changed.lha', archive(data=(DATA[0], ('data/Disk.2', b'\x03' * 32)))),
                           ('fewer.lha', archive(data=DATA[:1])), ('more.lha', archive(data=DATA + (('data/Save', b'x'),))),
                           ('slave.lha', archive(slave=hunk_file(slave_code(kick='kick34005.A500'))))):
            with self.subTest(name):
                self.assertIsNone(self.machine.same(self.machine.write(f'other/{name}', blob)))

    def test_ntsc_cd32_and_custom_lines_make_another_game(self):
        ntsc = self.machine.write('other/Game NTSC.lha', archive('Game AV'))
        cd32 = self.machine.write('cd32/Game.lha', archive('Game AV'))
        custom = self.machine.write('other/Game.lha', archive('Game AV', extra=(('Game AV/Game.info', icon('CUSTOM1=1')),)))
        for path in (ntsc, cd32, custom):
            with self.subTest(path.name):
                self.assertIsNone(self.machine.same(path))
        # and the same lines on both sides are the same game
        self.machine.converted(custom, 'Game Custom.exe')
        again = self.machine.write('again/Game.lha', archive('Game X', extra=(('Game X/Game.info', icon('CUSTOM1=1')),)))
        self.assertEqual(self.machine.same(again), self.machine.folder / 'Game Custom.exe')

    def test_another_core_is_another_game(self):
        from retrorecomp import machine_cores
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        declared = machine_cores.cores('amiga')
        if len(declared) > 1:
            self.assertIsNone(self.machine.same(again, core=declared[1].id))
        with patch('retrorecomp.amiga_same_game.report_core', return_value='rr-chips'):
            self.assertIsNone(self.machine.same(again))
            self.assertEqual(self.machine.same(again, core='rr-chips'), self.machine.folder / 'Game.exe')

    def test_a_hard_disk_image_of_the_same_install_is_found(self):
        image = self.machine.write('hdf/Game.hdf', volume('Game', files=(('data/Disk.2', b'\x02' * 32),)))
        self.machine.converted(image, 'Game HDF.exe')
        lha = self.machine.write('lha/Game.lha', level1('Game/game.slave', SLAVE) + level1('Game/data/Disk.1', b'\x01' * 64)
                                 + level1('Game/data/Disk.2', b'\x02' * 32) + b'\x00')
        self.assertIn(self.machine.same(lha), (self.machine.folder / 'Game.exe', self.machine.folder / 'Game HDF.exe'))
        (self.machine.folder / 'Game.exe').unlink()
        self.assertEqual(self.machine.same(lha), self.machine.folder / 'Game HDF.exe')

    def test_a_game_whose_executable_is_gone_is_not_found(self):
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        (self.machine.folder / 'Game.exe').unlink()
        self.assertIsNone(self.machine.same(again))

    def test_a_queued_file_cut_short_or_a_damaged_report_answers_none(self):
        whole = archive('Game AV')
        for cut in (len(whole) // 2, 30, 5):
            with self.subTest(cut):
                path = self.machine.write(f'cut/Game{cut}.lha', whole[:cut])
                try:
                    reading = amiga.read_input(path)
                except Exception:      # noqa: BLE001 - refused by the reader before the batch: nothing to compare
                    continue
                self.assertIsNone(amiga_same_game.same_game_export('amiga', reading, self.machine.folder, self.machine.reports()))
        damaged = [(Path('x'), {'rom': {'format': 'whdload-lha', 'sha256': 'x'}, 'recovery': {'slave': None, 'files': 3},
                                'whdload': {}, 'executable': 'Game.exe'}), (Path('y'), 'not a report')]
        again = amiga.read_input(self.machine.write('amigavision/Game.lha', whole))
        self.assertIsNone(amiga_same_game.same_game_export('amiga', again, self.machine.folder, damaged))

    def test_an_executable_that_now_holds_another_game_is_not_found(self):
        # Game.exe deleted by hand, and another game took its name since: its marker names that game
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        exe = self.machine.folder / 'Game.exe'
        exe.write_bytes(b'MZ' + b'\0' * 64 + b'[Retro-Recomp]\0' + b'e' * 64 + b'\0')
        self.assertIsNone(self.machine.same(again))
        own = hashlib.sha256(self.first.read_bytes()).hexdigest().encode()
        exe.write_bytes(b'MZ' + b'\0' * 64 + b'[Retro-Recomp]\0' + own + b'\0')
        self.assertEqual(self.machine.same(again), exe)

    def test_a_game_built_for_another_system_is_not_found(self):
        # a folder shared by Windows and Linux: the report of the other system's build names its target
        from retrorecomp.platforms import target_id
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        (path, report), = self.machine.reports()
        report['target'] = 'another-target'
        path.write_text(json.dumps(report), encoding='utf-8')
        self.assertIsNone(self.machine.same(again))
        report['target'] = target_id()
        path.write_text(json.dumps(report), encoding='utf-8')
        self.assertEqual(self.machine.same(again), self.machine.folder / 'Game.exe')

    def test_a_report_of_another_slave_is_not_keyed(self):
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        other = self.machine.write('other/Other.lha', archive(slave=hunk_file(slave_code(kick='kick34005.A500'))))
        self.machine.converted(other, 'Other.exe')
        keyed = []
        original = amiga_same_game.report_key
        with patch.object(amiga_same_game, 'report_key', lambda *args: keyed.append(args) or original(*args)):
            self.assertEqual(self.machine.same(again), self.machine.folder / 'Game.exe')
        self.assertEqual([args[0]['executable'] for args in keyed], ['Game.exe'])

    def test_the_game_own_file_is_not_answered(self):
        self.assertIsNone(self.machine.same(self.first))


class BatchTests(unittest.TestCase):
    def setUp(self):
        self.machine = Machine(self)
        self.first = self.machine.write('first/Game_v1.0_0001.lha', archive())
        self.machine.converted(self.first)
        available = patch('retrorecomp.amiga.converter_available', return_value=True)
        available.start()
        self.addCleanup(available.stop)

    def run_batch(self, path, options=None):
        from retrorecomp.batch import convert_batch, identify_all
        built = []

        def compiler(path, *, output, title, **options):
            built.append(title)
            raise AssertionError('built')
        with patch('retrorecomp.systems.amiga.AmigaProfile.convert', side_effect=compiler):
            record = convert_batch(identify_all(path), self.machine.output, emit=lambda _: None, **(options or {}))
        return built, record['games']

    def test_convert_all_leaves_the_same_game_out(self):
        again = self.machine.write('amigavision/Game.lha', archive('Game AV', extra=(('Game AV/ReadMe', b'collection'),)))
        built, (game,) = self.run_batch(again)
        self.assertEqual(built, [])
        self.assertEqual((game['status'], game['duplicate_of'], game['same_game_as']), ('duplicate', 'Game', 'Game.exe'))
        self.assertIn('Game', game['message'])
        self.assertFalse((self.machine.folder / 'Game (2).exe').exists())

    def test_the_same_game_is_not_counted_as_converted(self):
        from retrorecomp import conversion_counts
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        _, games = self.run_batch(again)
        noted = []
        with patch.object(conversion_counts, 'note', lambda keys, **_: noted.append(keys)):
            conversion_counts.converted(games)
            self.assertEqual(noted, [])
            conversion_counts.converted([dict(games[0], same_game_as=None)])        # a duplicate of the same identity counts
        self.assertEqual(len(noted), 1)

    def test_another_game_is_built_as_before(self):
        other = self.machine.write('amigavision/Other.lha', archive(data=DATA[:1]))
        built, (game,) = self.run_batch(other)
        self.assertEqual(len(built), 1)
        self.assertNotIn('same_game_as', game)

    def test_a_game_the_chosen_core_cannot_run_is_the_primary_core_s(self):
        # RR-Chips chosen: a game it refuses is vAmiga's, so vAmiga's export of it is the same game; one it takes is another
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        options = {'amiga_core': 'chips'}
        for refusal, found in (('needs a Kickstart', True), ('', False)):
            with self.subTest(refusal=refusal), patch('retrorecomp.amiga_chips_game.refusal', return_value=refusal), \
                    patch('retrorecomp.amiga_chips_game.convert', side_effect=AssertionError('built')):
                _, (game,) = self.run_batch(again, options)
                self.assertEqual(game.get('same_game_as'), 'Game.exe' if found else None)
        self.assertEqual(options, {'amiga_core': 'chips'})

    def test_a_lookup_that_fails_builds_the_game(self):
        again = self.machine.write('amigavision/Game.lha', archive('Game AV'))
        with patch('retrorecomp.amiga_same_game.same_game_export', side_effect=RuntimeError('lookup')):
            built, _ = self.run_batch(again)
        self.assertEqual(len(built), 1)


if __name__ == '__main__':
    unittest.main()
