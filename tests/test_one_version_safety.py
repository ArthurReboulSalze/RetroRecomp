"""One game, one version (one_version): what the independent review of 2 January 2027 found. When it is not certain that a file is this very
game made with another core, it stays; nothing made in a batch is removed by it; the saves follow. On files the test writes."""
import json
import os
from pathlib import Path
import shutil
import threading
import time
import unittest
from unittest.mock import patch

from retrorecomp import amiga, batch, export_identity, game_removal, machine_cores, player_copies, report_folders
from retrorecomp.batch import identify
from tests.test_amiga_same_game import DATA, SLAVE, archive
from tests.test_amiga_whdload import hunk_file, slave_code
from tests.test_one_version import Case, Window
from tests.test_player_copies import EXT, MAGIC, Scratch, program


class Cut(BaseException):
    """The power goes: no handler of the program runs."""


def cut_at(name, after):
    """publish_build stops the program there, before or after the exe is in place; what would put things back does not run."""
    real = batch.publish_build

    def publish(*args, **named):
        if after:
            real(*args, **named)
        raise Cut(name)
    return publish


class Sega(Scratch):
    """The Master System's two cores: a machine whose saves are named after the title."""

    def setUp(self):
        super().setUp()
        for patcher in (patch('retrorecomp.game_removal.trash_available', return_value=False), patch('retrorecomp.anvil.check_glibc_ceiling')):
            patcher.start()
            self.addCleanup(patcher.stop)

    def compiler(self, path, *, output, title, **options):
        exe = super().compiler(path, output=output, title=title, **options)
        report = json.loads((output / 'conversion-report.json').read_text(encoding='utf-8'))
        report['video_model'] = {'standard': options.get('standard_override') or ('pal' if 'Europe' in path.name else 'ntsc')}
        (output / 'conversion-report.json').write_text(json.dumps(report), encoding='utf-8')
        return exe

    def make(self, item, core, **options):
        record = self.convert([item], **machine_cores.apply_default({**({'sms_core': core} if core else {}), **options}))
        return record['games'][0]

    def core(self, name):
        return machine_cores.core_of_report('sms', export_identity.read(self.console / (name + EXT)) or {}).id

    def rename(self, old, new):
        (self.console / (old + EXT)).replace(self.console / (new + EXT))

    def rebuilt(self):
        """The reports as the scan rebuilds them from the exes alone."""
        from retrorecomp.compiled_games import Inventory, scan
        shutil.rmtree(self.console / 'datas/reports')
        scan(Inventory(self.root / 'list.json'), [self.games], {})


class AnotherGameUnderTheName(Sega):
    def test_a_game_given_the_name_of_a_deleted_one_is_never_written_over(self):
        one, two = self.item(1, 'Sonic'), self.item(2, 'Columns')
        for real in (False, True):
            for name in ('Lotus for Tom', 'Sonic'):
                with self.subTest(real=real, name=name):
                    for path in self.console.glob('*' + EXT):
                        path.unlink() if path.is_file() else None
                    shutil.rmtree(self.console / 'datas', ignore_errors=True)
                    self.make(one, 'banked')
                    if name != 'Sonic':
                        self.rename('Sonic', name)
                        if not real:
                            self.rebuilt()
                        else:                       # its real report follows the name, as a scan does
                            report, = self.console.glob('datas/reports/*/conversion-report.json')
                            data = json.loads(report.read_text(encoding='utf-8'))
                            report.write_text(json.dumps({**data, 'executable': name + EXT}), encoding='utf-8')
                    (self.console / (name + EXT)).unlink()
                    self.make(two, 'banked')
                    self.rename('Columns', name)
                    kept = (self.console / (name + EXT)).read_bytes()
                    game = self.make(one, 'functions')
                    self.assertEqual((self.console / (name + EXT)).read_bytes(), kept, self.log)
                    self.assertEqual(game['status'], 'success')
                    self.assertNotEqual(Path(game['executable']).name, name + EXT)
                    self.assertTrue(Path(game['executable']).is_file())
                    self.assertFalse([line for line in self.log if 'was replaced' in line])

    def test_a_file_that_proves_no_game_stays(self):
        one = self.item(1, 'Sonic')
        self.make(one, 'banked')
        exe = self.console / ('Sonic' + EXT)
        record = export_identity.read(exe)
        exe.write_bytes(MAGIC + b'an export whose bytes changed')         # its report still names it
        kept = exe.read_bytes()
        self.assertIsNotNone(record)
        game = self.make(one, 'functions')
        self.assertEqual((exe.read_bytes(), game['status']), (kept, 'success'))
        self.assertNotEqual(Path(game['executable']), exe)
        self.assertTrue([line for line in self.log if 'Sonic' + EXT in line and 'stays' in line], self.log)


class MoreThanTheCore(Case):
    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')

    def compiler(self, core):
        convert = super().compiler(core)

        def standard(path, **named):
            self.standard = 'NTSC' if 'ntsc' in Path(path).stem.casefold() else 'PAL'
            return convert(path, **named)
        return standard

    def pads(self):
        """The folder says the pads (a CD32 folder's installs are the Amiga 1200's: here, one of this machine)."""
        patcher = patch('retrorecomp.amiga_conversion.cd32_pad', side_effect=lambda source, slave: source.path.parent.name == 'pads')
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_the_same_archive_named_ntsc_or_in_a_cd32_folder_is_another_game(self):
        self.pads()
        before = self.exe().read_bytes()
        for name in ('other/Game NTSC.lha', 'pads/Game CD.lha'):
            with self.subTest(name):
                rom = self.machine.write(name, self.rom.read_bytes())
                game, = self.convert(rom)
                self.assertEqual((game['status'], self.exe().read_bytes()), ('duplicate', before))
                self.said('stays (it differs by more than its core)')
        rom = self.machine.write('other/Game again.lha', self.rom.read_bytes())       # by its name alone: the same game
        self.convert(rom)
        self.assertEqual(self.games(), {'Game': 'chips'})

    def test_an_amiga_500_game_whose_reports_are_lost_has_the_pads_of_its_slave(self):
        for name in ('Game', 'Lotus for Tom'):
            with self.subTest(name):
                if name != 'Game':
                    self.convert(self.rom, core='vamiga')
                    self.rename(name)
                self.copy('Pasted copy', name)
                for report in self.reports():
                    report.unlink()
                game, = self.convert(self.rom)
                self.assertEqual((game['status'], self.games()), ('success', {name: 'chips'}), self.log)
                self.assertFalse([line for line in self.log if ' stays (' in line])

    def test_a_copy_is_judged_by_the_report_of_its_own_conversion(self):
        self.copy('Lotus for Tom')
        self.pads()
        rom = self.machine.write('pads/Game.lha', self.rom.read_bytes())               # CD32 pads, under the game's own title
        self.convert(rom)
        self.assertEqual(self.games(), {'Game': 'vamiga', 'Game (2)': 'chips', 'Lotus for Tom': 'vamiga'})       # another file: another game
        for name in ('Game', 'Lotus for Tom'):
            self.said(f'{name}{EXT}, its vAmiga version, stays (it differs by more than its core)')


class OtherStandard(Sega):
    def test_a_missing_report_is_no_doubt_where_the_exe_says_all(self):
        one = self.item(1, 'Sonic')
        self.make(one, 'banked')
        self.rename('Sonic', 'Sonic for Tom')
        shutil.copyfile(self.console / ('Sonic for Tom' + EXT), self.console / ('Sonic - Copy' + EXT))
        shutil.rmtree(self.console / 'datas/reports')
        self.make(one, 'functions')
        self.assertEqual(len(self.names()), 1, self.log)
        self.assertEqual(self.core(self.names().pop()), 'functions')

    def replaced(self, old, new):
        said = [line for line in self.log if f'the {old} version was replaced by the {new} one.' in line]
        self.assertEqual((len(said), [line for line in self.log if ' stays (' in line]), (1, []), self.log)

    def test_the_same_file_in_another_standard_the_player_chose_is_one_game(self):
        one = self.item(1, 'Sonic')
        self.make(one, 'banked')
        for core, standard, old, new in (('functions', 'pal', 'NTSC', 'PAL'), ('functions', 'ntsc', 'PAL', 'NTSC'), ('banked', 'pal', 'NTSC', 'PAL'),
                                         (None, None, 'PAL', 'NTSC')):
            with self.subTest(core=core, standard=standard):
                self.make(one, core, **({'standard_override': standard} if standard else {}))
                self.assertEqual(self.names(), {'Sonic'})
                self.replaced(old, new)

    def test_renamed_it_is_still_one_game(self):
        one = self.item(1, 'Sonic')
        for core in ('functions', 'banked', None):
            with self.subTest(core=core):
                self.make(one, 'banked', standard_override='pal', force=True)
                name, = self.names()
                self.rename(name, 'Sonic mine')
                report, = self.console.glob('datas/reports/*/conversion-report.json')
                data = json.loads(report.read_text(encoding='utf-8'))
                report.write_text(json.dumps({**data, 'executable': 'Sonic mine' + EXT}), encoding='utf-8')
                self.make(one, core, standard_override='ntsc')
                self.assertEqual(len(self.names()), 1, self.log)
                self.replaced('PAL', 'NTSC')

    def test_two_files_of_the_same_bytes_and_title_stay_two_games(self):
        self.make(self.item(1, 'Sonic (Europe)'), 'banked')
        report, = self.console.glob('datas/reports/*/conversion-report.json')
        kept = (self.console / ('Sonic' + EXT)).read_bytes()
        folder = self.root / 'usa'
        folder.mkdir()
        other = identify(shutil.copyfile(self.root / 'roms1/Sonic (Europe).sms', folder / 'Sonic (USA).sms'))
        self.make(other, 'functions')
        self.assertEqual((self.console / ('Sonic' + EXT)).read_bytes(), kept)
        self.assertEqual(len([line for line in self.log if 'stays (it differs by more than its core)' in line]), 1, self.log)


class NoRecord(Sega):
    """A machine whose exes carry no record (the PlayStation, the CD32, the CDTV): a conversion's own report that names the exe says its core."""

    def setUp(self):
        super().setUp()
        patcher = patch('retrorecomp.systems.master_system.MasterSystemProfile.identity_trailer', False)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_what_a_report_names_is_replaced_and_the_rest_stays(self):
        one = self.item(1, 'Sonic')
        self.make(one, 'banked')
        shutil.copyfile(self.console / ('Sonic' + EXT), self.console / ('Sonic - Copy' + EXT))
        before = (self.console / ('Sonic' + EXT)).read_bytes()
        (self.console / ('Sonic' + EXT)).write_bytes(before + b'\0')               # as a cover applied since: its marker proves it still
        self.make(one, 'functions')
        self.assertEqual((self.names(), (self.console / ('Sonic' + EXT)).read_bytes()), ({'Sonic', 'Sonic - Copy'}, before))
        self.assertTrue([line for line in self.log if 'the RR-Banked version was replaced' in line], self.log)
        self.rename('Sonic', 'Sonic for Tom')
        (self.console / ('Sonic - Copy' + EXT)).unlink()
        shutil.rmtree(self.console / 'datas/reports')
        game = self.make(one, 'banked')
        self.assertEqual((game['status'], self.names()), ('duplicate', {'Sonic for Tom'}))
        self.assertTrue([line for line in self.log if 'which core' in line], self.log)


class OneLine(Case):
    """Files of one Amiga game in one batch, several conversions at once."""

    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')
        self.again = self.machine.write('amigavision/Game AV.lha', archive('Game AV'))
        other = hunk_file(slave_code(kick='kick34005.A500'))
        self.assertNotEqual(other, SLAVE)
        self.third = self.machine.write('other/Xenon.lha', archive('Xenon', slave=other))

    def test_the_second_file_waits_for_the_first_and_is_left_out(self):
        receipt = batch._Conversion.record_receipt

        def slow(run):
            if run.item.path == self.again:
                time.sleep(0.6)                 # published, and still at work
            return receipt(run)
        with patch.object(batch._Conversion, 'record_receipt', slow):
            records = self.convert(self.again, self.third, self.rom, jobs=2)
        for game in records:
            self.assertTrue(game['status'] != 'success' or Path(game['executable']).is_file(), self.log)
        self.assertEqual([game['status'] for game in records], ['success', 'success', 'duplicate'])
        self.assertEqual(self.games(), {'Game': 'chips', 'Xenon': 'chips'})

    def test_in_either_order_one_at_a_time_too(self):
        for jobs in (1, 2):
            for order in ((self.again, self.rom), (self.rom, self.again)):
                with self.subTest(jobs=jobs, first=order[0].name):
                    for path in (self.folder).glob('*' + EXT):
                        path.unlink() if path.is_file() else None
                    shutil.rmtree(self.folder / 'datas/reports', ignore_errors=True)
                    self.convert(self.rom, core='vamiga')
                    records = self.convert(*order, jobs=jobs)
                    self.assertEqual(([game['status'] for game in records], list(self.games().values())), (['success', 'duplicate'], ['chips']))

    def test_what_the_batch_made_is_never_removed_by_it(self):
        # whatever a list still says: the exe published under that name meanwhile is another game's
        retire = batch._Conversion.publish_build

        def published(run):
            run.previous_executables = [*run.previous_executables, self.exe()]
            return retire(run)
        self.convert(self.again)
        made = self.exe().read_bytes()
        with patch.object(batch._Conversion, 'publish_build', published):
            self.convert(self.third)
        self.assertEqual(self.exe().read_bytes(), made)


class SavesNamedAfterTheTitle(Sega):
    def setUp(self):
        super().setUp()
        self.one = self.item(1, 'Sonic')
        folder = self.root / 'named'
        folder.mkdir()
        self.other = identify(shutil.copyfile(self.one.path, folder / 'Sonic the Hedgehog.sms'))
        self.assertEqual(self.other.sha256, self.one.sha256)
        self.saves = self.console / 'datas/saves'
        self.first, self.second = (self.saves / f'{name}-{self.one.sha256[:12]}.rrsram' for name in ('Sonic', 'Sonic_the_Hedgehog'))

    def write(self, path, level, when, whole=True):
        from retrorecomp.conversion_gates import fnv64
        memory = bytes([level]) * 4 + bytes(32764)
        header = bytearray(112)
        header[:8], header[8:12], header[12:16] = b'RRSMSC1\0', (1).to_bytes(4, 'little'), len(memory).to_bytes(4, 'little')
        header[32:40], header[40:104] = fnv64(memory).to_bytes(8, 'little'), self.one.sha256.encode()
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((bytes(header) + memory)[:None if whole else -1])
        os.utime(path, (when, when))

    def level(self, path):
        return path.read_bytes()[112] if path.is_file() else None

    def old(self):
        return sorted(path.name for path in self.saves.iterdir() if path.name.endswith('.old'))

    def test_the_newest_save_follows_the_title_there_and_back(self):
        self.make(self.one, 'banked')
        self.write(self.first, 1, 1_000_000)
        self.make(self.other, 'functions')
        self.assertEqual((self.level(self.first), self.level(self.second), self.old()), (1, 1, []))
        self.assertEqual(len([line for line in self.log if self.first.name in line and self.second.name in line]), 1, self.log)
        self.write(self.second, 9, 2_000_000)                       # played on
        self.make(self.one, 'banked')
        self.assertEqual((self.level(self.first), self.level(self.second)), (9, 9))
        aside, = self.old()
        self.assertTrue(aside.startswith(self.first.name + '.'))
        self.assertEqual(self.level(self.saves / aside), 1, 'never lost')
        self.assertEqual(len([line for line in self.log if aside in line and self.second.name in line]), 1, self.log)
        self.write(self.first, 3, 3_000_000)
        self.make(self.one, 'banked', force=True)                   # neither the core nor the title changed: nothing is looked at
        self.assertEqual((self.level(self.first), len(self.old()), [line for line in self.log if 'rrsram' in line]), (3, 1, []))

    def test_when_the_date_says_nothing_or_the_save_is_not_whole_nothing_moves(self):
        for what in ('same date', 'no date', 'cut short', 'blank'):
            with self.subTest(what):
                shutil.rmtree(self.console / 'datas', ignore_errors=True)
                self.make(self.one, 'banked', force=True)
                self.write(self.second, 1, 1_000_000)
                self.write(self.first, 0 if what == 'blank' else 9, {'same date': 1_000_000, 'no date': 0}.get(what, 2_000_000), what != 'cut short')
                before = {path: path.read_bytes() for path in (self.first, self.second)}
                self.make(self.other, 'functions')
                self.assertEqual(({path: path.read_bytes() for path in before}, self.old()), (before, []))
                self.assertEqual(len([line for line in self.log if 'rrsram' in line]), 1 if 'date' in what else 0, self.log)

    def test_a_game_that_is_open_is_looked_at_the_next_time(self):
        self.make(self.one, 'banked')
        self.write(self.first, 1, 1_000_000)
        with patch.object(player_copies, 'game_running', return_value=True):
            self.make(self.other, 'functions')
        self.assertIsNone(self.level(self.second))
        self.make(self.other, None)
        self.assertEqual(self.level(self.second), 1)

    def both(self):
        """The game made under its first title, then under the second, each with a save of its own: level 1, then level 9."""
        self.make(self.one, 'banked')
        self.write(self.first, 1, 1_000_000)
        self.make(self.other, 'functions')
        self.write(self.second, 9, 2_000_000)

    def test_a_save_held_for_a_moment_is_looked_at_again(self):
        from retrorecomp import title_saves
        self.both()
        real = Path.read_bytes

        def held(path):
            if path == self.second:
                raise PermissionError(13, 'held')
            return real(path)
        with patch.object(Path, 'read_bytes', held):
            self.make(self.one, 'banked')
        self.assertEqual((self.level(self.first), self.level(self.second), self.old()), (1, 9, []))
        self.assertEqual(len([line for line in self.log if 'next conversion' in line and self.second.name in line]), 1, self.log)
        report, = self.console.glob('datas/reports/*/conversion-report.json')
        self.assertNotIn(title_saves.SAVED_AS, json.loads(report.read_text(encoding='utf-8')))
        self.make(self.one, None)
        self.assertEqual((self.level(self.first), len(self.old())), (9, 1))

    def test_a_core_changed_while_the_game_was_open_then_changed_back(self):
        self.make(self.one, 'banked')
        self.write(self.first, 1, 1_000_000)
        with patch.object(player_copies, 'game_running', return_value=True):
            self.make(self.other, 'functions')
        self.write(self.second, 9, 2_000_000)
        self.make(self.one, 'banked')
        self.assertEqual(self.level(self.first), 9, self.log)

    def test_a_last_session_older_than_the_save_is_set_aside_by_the_kit(self):
        slug, tail = 'Sonic', self.one.sha256[:12]
        last = self.console / 'datas/games' / f'{slug}-{tail}' / f'{slug}-quicksave.state.last'
        mark = last.with_name(last.name + '.save')
        last.parent.mkdir(parents=True)
        self.both()
        last.write_bytes(b'a session at level 1')
        os.utime(last, (1_500_000, 1_500_000))
        self.make(self.one, 'banked')
        self.assertEqual((mark.read_bytes(), last.read_bytes(), self.level(self.first)), (b'', b'a session at level 1', 9))
        # one title, one save for both cores: the other core played on since that session
        mark.unlink()
        self.make(self.one, 'functions')
        self.write(self.first, 12, 3_000_000)
        mark.unlink(missing_ok=True)
        self.make(self.one, 'banked')
        self.assertEqual(mark.read_bytes(), b'')
        # a session left after the save goes with it
        mark.unlink()
        os.utime(last, (4_000_000, 4_000_000))
        self.make(self.one, 'functions')
        self.assertFalse(mark.exists())

    def test_the_kit_reads_that_mark_so(self):
        """An empty « <last>.save » matches no save: the session is set aside with its date. Only these games need it written for them."""
        root = Path(__file__).resolve().parents[1] / 'native'
        text = lambda path: (root / path).read_text(encoding='utf-8')
        kit = text('hostkit/shell/rrhk_resume.inc')
        self.assertIn('if (!then[0]) return RESUME_UNSURE;', kit)
        self.assertIn('if (save == RESUME_MOVED || save == RESUME_UNSURE) resume_past(save == RESUME_MOVED);', kit)
        self.assertIn('L"%ls" RR_SLASH_W L"%ls-quicksave.state"', text('hostkit/adapters/rrhk_sms.c'))
        self.assertIn('rr_wide_append(to, 32768, L".save")', text('hostkit/shell/rrhk_last_session.inc'))
        # no last session on either core of the PlayStation; the others always leave a mark of the saves they knew
        for path in ('hostkit/adapters/rrhk_psx.c', 'psxr_machine/psxr_main.c'):
            self.assertNotIn('.resume = true', text(path))
        self.assertIn('.resume_save = rr_cd32_resume_save', text('hostkit/adapters/rrhk_amiga_cd.inc'))
        self.assertIn('machine.resume_save =', text('hostkit/adapters/rrhk_amiga.inc'))

    def test_a_full_disk_leaves_the_game_its_save(self):
        from retrorecomp import title_saves
        self.both()
        full = OSError(28, 'No space left on device')
        real = title_saves._name
        naming = lambda part, wanted: (_ for _ in ()).throw(full) if wanted == self.first else real(part, wanted)
        for what in (patch.object(title_saves, '_copy', side_effect=full), patch.object(title_saves, '_name', naming)):
            with what:
                self.make(self.one, 'banked', force=True)
            self.assertEqual((self.level(self.first), self.level(self.second), sorted(path.name for path in self.saves.iterdir())),
                             (1, 9, sorted([self.first.name, self.second.name])), self.log)
            self.assertEqual(len([line for line in self.log if 'could not be copied' in line and 'stay where they are' in line]), 1, self.log)
        self.make(self.one, None)
        self.assertEqual((self.level(self.first), len(self.old())), (9, 1))

    def test_a_date_to_come_is_no_date(self):
        for first, second in ((4_000_000_000, 2_000_000), (1_000_000, 4_000_000_000)):
            with self.subTest(first=first):
                shutil.rmtree(self.console / 'datas', ignore_errors=True)
                self.make(self.one, 'functions', force=True)
                self.write(self.first, 1, first)
                self.write(self.second, 9, second)
                self.make(self.one, 'banked', force=True)
                self.assertEqual((self.level(self.first), self.level(self.second), self.old()), (1, 9, []))
                self.assertEqual(len([line for line in self.log if self.first.name in line and self.second.name in line]), 1, self.log)
        # alone, its date is not asked
        self.first.unlink()
        self.make(self.one, 'functions', force=True)
        self.assertEqual(self.level(self.first), 9)

    def test_every_machine_with_several_cores_says_how_its_saves_are_named(self):
        from retrorecomp import title_saves
        self.assertEqual(set(title_saves.NAMED), set(machine_cores.CORES))

    def test_the_names_are_those_the_games_are_built_with(self):
        import re
        from retrorecomp import amiga_cd32_build, psx_build, psx_cards, title_saves
        from retrorecomp.core import slug
        for title in ('Sonic', 'Alien: Breed', 'Bros. 3', 'Été à la plage!'):
            with self.subTest(title):
                name = lambda text: re.search(r'RR16_STATE_NAME "(.*)"', text)[1].encode().decode('unicode_escape')
                with patch('retrorecomp.amiga_cd32_vamiga.adaptation_digest', return_value=''):
                    console = amiga_cd32_build.Console.__new__(amiga_cd32_build.Console)
                    with patch.object(amiga_cd32_build.Console, 'sources', lambda *_: (), create=True):
                        for key, value in (('system', 'cd32'), ('state_system', 1)):
                            object.__setattr__(console, key, value)
                        roms = type('Roms', (), {'kickstart': b'', 'extended': b''})
                        built = name(amiga_cd32_build.state_config(console, 'a' * 64, title, roms, False))
                self.assertEqual(title_saves.stem('cd32', title), built)
                self.assertEqual(title_saves.stem('cdtv', title), built)
                self.assertEqual(title_saves.stem('psx', title), psx_cards.card_file(Path(), title, 'a' * 64).name.removesuffix('-' + 'a' * 12 + '.mcr'))
                self.assertEqual(title_saves.stem('sms', title), slug(title))

    def test_the_playstations_newest_card_follows_the_title_and_the_core(self):
        from retrorecomp import psx_cards, psxr_cards
        from tests.test_psx_cards import card_with, save
        folder, sha = self.root / 'psx', 'c' * 64

        def card(core, title, content, when):
            path = folder / psxr_cards.PLACES[core] / f'{title}-{sha[:12]}.mcr'
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(content)
            os.utime(path, (when, when))
            return path
        one, two, blank = card_with(save('GAME', 1, 1)), card_with(save('GAME', 1, 2)), psx_cards.blank()
        first = card('beetle', 'Wip', one, 1000)
        here = card('psxrecomp', 'WipEout', blank, 2000)                # the empty card of a first start is no save
        said = psxr_cards.carry(folder, 'WipEout', sha, 'psxrecomp')
        self.assertEqual((here.read_bytes(), first.read_bytes()), (one, one), said)
        aside, = [path for path in here.parent.iterdir() if path != here]
        self.assertEqual(aside.read_bytes(), blank)
        self.assertEqual(psx_cards.cards_of(folder, sha), [first])
        for name in (first.name, aside.name):
            self.assertIn(name, said)
        self.assertEqual(said.count('\n'), 0)
        here = card('psxrecomp', 'WipEout', two, 3000)
        psxr_cards.carry(folder, 'Wip', sha, 'beetle')
        self.assertEqual(first.read_bytes(), two)
        self.assertEqual(len([path for path in first.parent.iterdir() if path.read_bytes() == one]), 1)
        self.assertEqual(psxr_cards.carry(folder, 'Wip', sha, 'beetle'), '', 'the same card in both: nothing to say')

    def test_the_amigas_newest_saves_follow_another_archive(self):
        from retrorecomp import amiga_same_game
        folder = self.root / 'amiga'
        former, now = ({'rom': {'sha256': letter * 64}} for letter in 'ab')
        places = [folder / 'datas/games' / f'amiga-{letter * 64}' / 'saves' for letter in 'ab']
        for place, text, when in zip(places, ('level 9', 'level 1'), (2000, 1000)):
            place.mkdir(parents=True)
            (place / 'highs').write_text(text, encoding='utf-8')
            os.utime(place / 'highs', (when, when))
        said = amiga_same_game.carry_saves(folder, former, now)
        self.assertEqual([(place / 'highs').read_text(encoding='utf-8') for place in places], ['level 9', 'level 9'])
        aside, = [path for path in places[1].parent.iterdir() if path != places[1]]
        self.assertEqual((aside / 'highs').read_text(encoding='utf-8'), 'level 1')
        self.assertIn(aside.name, said)
        self.assertEqual(amiga_same_game.carry_saves(folder, now, former), '')

    def test_a_folder_several_amiga_games_share_is_only_added_to(self):
        from retrorecomp import amiga_same_game
        one = {'rom': {'sha256': 'a' * 64}}
        shared = {'rom': {'sha256': 'b' * 64, 'archive_sha256': 'c' * 64}}
        for former, now in ((one, shared), (shared, one)):
            with self.subTest(shared='new' if now is shared else 'former'):
                folder = self.root / ('new' if now is shared else 'former')
                places = {letter: folder / 'datas/games' / f'amiga-{letter * 64}' / 'saves' for letter in 'ac'}
                source, wanted = (places['a'], places['c']) if now is shared else (places['c'], places['a'])
                for place, files in ((source, {'x': ('x of the former', 3000), 'more/deep': ('deep', 3000)}),
                                     (wanted, {'x': ('x of the new', 1000), 'y': ('y', 2000)})):
                    for name, (text, when) in files.items():
                        (place / name).parent.mkdir(parents=True, exist_ok=True)
                        (place / name).write_text(text, encoding='utf-8')
                        os.utime(place / name, (when, when))
                said = amiga_same_game.carry_saves(folder, former, now)
                found = {path.relative_to(wanted).as_posix(): path.read_text(encoding='utf-8') for path in wanted.rglob('*') if path.is_file()}
                self.assertEqual(found, {'x': 'x of the new', 'y': 'y', 'more/deep': 'deep'})
                self.assertEqual((source / 'x').read_text(encoding='utf-8'), 'x of the former')
                self.assertEqual([path.name for path in wanted.parent.iterdir()], ['saves'])
                for place in (source, wanted):
                    self.assertIn(place.relative_to(folder).as_posix(), said)
                self.assertEqual(said.count('\n'), 0)


class Interrupted(Case):
    """Something stops between the publication and the end."""

    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')
        self.again = self.machine.write('amigavision/Game AV.lha', archive('Game AV'))
        self.old, self.new = (amiga.read_input(path).sha256 for path in (self.rom, self.again))
        saves = self.folder / 'datas/games' / f'amiga-{self.old}' / 'saves'
        saves.mkdir(parents=True)
        (saves / 'highs').write_text('mine', encoding='utf-8')

    def saved(self):
        path = self.folder / 'datas/games' / f'amiga-{self.new}' / 'saves/highs'
        return path.read_text(encoding='utf-8') if path.is_file() else None

    def exes(self):
        return sorted(path.name for path in self.folder.glob('*' + EXT) if path.is_file() and path.suffix != '.desktop')

    def finished(self, core='chips'):
        self.convert(self.again, core=core)
        self.assertEqual((self.games(), self.saved()), ({'Game': 'chips'}, 'mine'), self.log)
        self.assertEqual(len(self.reports()), 1)
        self.assertNotIn('replaces', json.loads(self.reports()[0].read_text(encoding='utf-8')))

    def test_an_error_after_the_publication(self):
        with patch.object(batch._Conversion, 'record_receipt', side_effect=OSError('refused')):
            game, = self.convert(self.again)
        self.assertEqual((game['status'], self.games(), self.saved()), ('error', {'Game': 'chips'}, 'mine'))
        self.said('the vAmiga version was replaced by the RR-Chips one.')

    def test_saves_that_cannot_be_copied_keep_the_former_version_and_the_next_conversion_ends_the_work(self):
        for core in ('chips', None):                # « Automatic » ends it too
            with self.subTest(core=core):
                with patch('retrorecomp.amiga_same_game.carry_saves', side_effect=OSError('full')):
                    self.convert(self.again)
                self.assertEqual((len(self.exes()), self.saved()), (2, None), self.log)
                self.assertFalse([line for line in self.log if 'was replaced' in line])
                self.finished(core)
                for path in self.folder.glob('*' + EXT):
                    path.unlink() if path.is_file() else None
                shutil.rmtree(self.folder / 'datas/reports')
                shutil.rmtree(self.folder / 'datas/games' / f'amiga-{self.new}')
                self.convert(self.rom, core='vamiga')

    def test_saves_held_for_a_moment_keep_the_former_version(self):
        real = Path.read_bytes

        def held(path):
            if path.name == 'highs':
                raise PermissionError(13, 'held')
            return real(path)
        with patch.object(Path, 'read_bytes', held):
            self.convert(self.again)
        self.assertEqual((len(self.exes()), self.saved()), (2, None), self.log)
        self.assertFalse([line for line in self.log if 'was replaced' in line])
        self.finished()

    def test_a_cut_after_the_publication(self):
        with patch.object(batch, 'publish_build', side_effect=cut_at('after', True)), \
                patch('retrorecomp.earlier_exports.restore', return_value=True), self.assertRaises(Cut):
            self.convert(self.again)
        self.assertEqual(len(self.exes()), 2)
        self.finished()

    def test_a_scan_between_the_cut_and_the_next_conversion(self):
        for after in (True, False):
            with self.subTest(after=after):
                with patch.object(batch, 'publish_build', side_effect=cut_at('scan', after)), \
                        patch('retrorecomp.earlier_exports.restore', return_value=True), self.assertRaises(Cut):
                    self.convert(self.again)
                self.scanned()
                self.finished()
                self.exe().unlink()
                shutil.rmtree(self.folder / 'datas/reports')
                shutil.rmtree(self.folder / 'datas/games' / f'amiga-{self.new}')
                self.convert(self.rom, core='vamiga')

    def test_a_cut_before_the_publication(self):
        with patch.object(batch, 'publish_build', side_effect=cut_at('before', False)), \
                patch('retrorecomp.earlier_exports.restore', return_value=True), self.assertRaises(Cut):
            self.convert(self.again)
        self.assertEqual(len(self.exes()), 1)
        self.finished()

    def test_a_recycle_bin_that_refuses_says_one_thing_and_is_asked_again(self):
        with patch('retrorecomp.game_removal.trash_available', return_value=True), \
                patch('retrorecomp.game_removal.to_trash', side_effect=OSError('refused')):
            self.convert(self.again)
        self.assertEqual((len(self.exes()), self.saved()), (2, 'mine'))
        self.assertFalse([line for line in self.log if 'was replaced' in line], self.log)
        self.said('the next conversion')
        self.finished()
        self.said('the vAmiga version was replaced by the RR-Chips one.')


class Lists(Window):
    def test_one_reconvert_reads_the_reports_of_the_games_of_another_core_only(self):
        template = json.loads(self.reports()[0].read_text(encoding='utf-8'))
        for number in range(30):                    # the folder's other games, made with the named core
            sha = f'{number:064x}'
            folder = self.folder / 'datas/reports' / sha
            folder.mkdir()
            (folder / 'conversion-report.json').write_text(json.dumps({**template, 'core': 'chips', 'executable': f'Other {number}{EXT}',
                                                                       'rom': {**template['rom'], 'sha256': sha}}), encoding='utf-8')
            self.exe(f'Other {number}').write_bytes(program(sha))
        self.inventory = self.scanned()
        read, real = [], report_folders.read_report
        with patch.object(report_folders, 'read_report', side_effect=lambda path: read.append(Path(path).parent.name) or real(path)):
            self.reconvert('Game')
        self.assertEqual([name for name in read if name.startswith('0000')], [])

    def test_the_question_for_reconvert_knows_a_core_that_refuses_the_game(self):
        self.copy('Lotus for Tom')
        rows = self.scanned().snapshot()
        game = next(row for row in rows if Path(row.executable) == self.exe())
        self.refusal = 'needs a Kickstart'
        options = machine_cores.apply_default({'amiga_core': 'chips'})
        found, _ = player_copies.beside([game], rows, options=options)
        self.assertEqual([Path(copy['path']).name for copies in found.values() for copy in copies], ['Lotus for Tom' + EXT])


class ReconvertEndsTheWork(Window):
    def test_a_reconversion_ends_what_a_cut_left(self):
        again = self.machine.write('amigavision/Game AV.lha', archive('Game AV'))
        with patch.object(batch, 'publish_build', side_effect=cut_at('after', True)), \
                patch('retrorecomp.earlier_exports.restore', return_value=True), self.assertRaises(Cut):
            self.convert(again)
        self.inventory = self.scanned()
        self.rom = again
        side = self.reconvert('Game', core=None)
        self.assertEqual((side.errors, self.games()), ([], {'Game': 'chips'}), self.log)
        self.said('the vAmiga version was replaced by the RR-Chips one.')
        self.assertEqual([Path(row.executable).name for row in self.inventory.snapshot() if Path(row.executable).is_file()], ['Game' + EXT])


class RenamedAndNotScanned(Case):
    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')
        self.rename('Lotus for Tom')
        self.again = self.machine.write('amigavision/Game AV.lha', archive('Game AV'))

    def test_another_archive_replaces_it(self):
        self.exe('Unrelated').write_bytes(program('e' * 64))
        game, = self.convert(self.again)
        self.assertEqual((game['status'], self.exe('Unrelated').is_file()), ('success', True))
        self.exe('Unrelated').unlink()
        self.assertEqual((self.games(), len(self.reports())), ({'Lotus for Tom': 'chips'}, 1), self.log)
        self.said('the vAmiga version was replaced by the RR-Chips one.')

    def test_on_automatic_it_is_the_same_game(self):
        game, = self.convert(self.again, core=None)
        self.assertEqual((game['status'], game['same_game_as'], self.games()), ('duplicate', 'Lotus for Tom' + EXT, {'Lotus for Tom': 'vamiga'}))

    def test_a_conversion_that_fails_leaves_it(self):
        from retrorecomp.core import ConversionError
        self.failure = ConversionError('no')
        self.convert(self.again)
        self.assertEqual(self.games(), {'Lotus for Tom': 'vamiga'})


class LeftInAReport(Case):
    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='chips')
        self.report, = self.reports()
        self.sha = json.loads(self.report.read_text(encoding='utf-8'))['rom']['sha256']

    def leave(self, **left):
        data = json.loads(self.report.read_text(encoding='utf-8'))
        self.report.write_text(json.dumps({**data, 'replaces': {'identity': 'd' * 64, 'executable': 'Game' + EXT, 'core': 'vamiga',
                                                                'rom': {'sha256': 'd' * 64}, **left}}), encoding='utf-8')

    def test_a_game_is_never_its_own_former_version(self):
        self.leave(identity=self.sha, rom={'sha256': self.sha})
        self.convert(self.rom)
        self.assertTrue(self.report.is_file() and self.exe().is_file())
        self.assertNotIn('replaces', json.loads(self.report.read_text(encoding='utf-8')))

    def test_a_third_game_under_the_name_is_said(self):
        self.leave()
        self.exe().write_bytes(program('e' * 64))
        self.exe('Game (replaced)').write_bytes(program('d' * 64))
        self.convert(self.rom)
        self.assertEqual((self.exe().read_bytes(), self.exe('Game (replaced)').is_file()), (program('e' * 64), True))
        self.said('Game (replaced)' + EXT)


class NotAPlainFile(Case):
    def setUp(self):
        super().setUp()
        self.convert(self.rom, core='vamiga')
        self.again = self.machine.write('amigavision/Game AV.lha', archive('Game AV'))

    def test_a_link_and_a_bundle_are_left_alone(self):
        real = Path.is_symlink
        for what, patcher in (('link', patch.object(Path, 'is_symlink', lambda path: path.name == 'Game' + EXT or real(path))),
                              ('bundle', patch('retrorecomp.bundle_format.is_bundle', side_effect=lambda path: Path(path).name == 'Game' + EXT))):
            with self.subTest(what), patcher:
                kept = self.exe().read_bytes()
                self.convert(self.again)
                self.assertEqual(self.exe().read_bytes(), kept)
                self.assertFalse([line for line in self.log if 'was replaced' in line])
                for path in self.folder.glob('Game AV*' + EXT):
                    path.unlink()


if __name__ == '__main__':
    unittest.main()
