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
        report['video_model'] = {'standard': options.get('standard_override') or 'ntsc'}
        (output / 'conversion-report.json').write_text(json.dumps(report), encoding='utf-8')
        return exe

    def make(self, item, core, **options):
        record = self.convert([item], **machine_cores.apply_default({'sms_core': core, **options}))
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

    def test_when_nothing_says_the_pads_both_are_kept(self):
        self.rename('Lotus for Tom')
        for report in self.reports():
            report.unlink()
        game, = self.convert(self.rom)
        self.assertEqual((game['status'], self.games()), ('duplicate', {'Lotus for Tom': 'vamiga'}))
        self.said('stays (nothing says whether it differs by its core alone)')

    def test_a_copy_is_judged_by_the_report_of_its_own_conversion(self):
        self.copy('Lotus for Tom')
        self.pads()
        rom = self.machine.write('pads/Game.lha', self.rom.read_bytes())               # CD32 pads, under the game's own title
        self.convert(rom)
        self.assertEqual(self.games(), {'Game': 'chips', 'Lotus for Tom': 'vamiga'})
        self.said('Lotus for Tom' + EXT)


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

    def test_a_version_in_another_standard_is_not_retired(self):
        one = self.item(1, 'Sonic')
        self.make(one, 'banked', standard_override='pal')
        self.rename('Sonic', 'Sonic PAL')
        report, = self.console.glob('datas/reports/*/conversion-report.json')
        data = json.loads(report.read_text(encoding='utf-8'))
        report.write_text(json.dumps({**data, 'executable': 'Sonic PAL' + EXT}), encoding='utf-8')
        for core in ('functions', 'banked'):
            self.make(one, core, force=True)
            self.assertTrue((self.console / ('Sonic PAL' + EXT)).is_file(), self.log)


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
    def test_the_saves_follow_the_new_title(self):
        one = self.item(1, 'Sonic')
        self.make(one, 'banked')
        saves = self.console / 'datas/saves'
        saves.mkdir(parents=True)
        tail = one.sha256[:12]
        (saves / f'Sonic-{tail}.rrsram').write_bytes(b'mine')
        other = self.root / 'named'
        other.mkdir()
        renamed = identify(shutil.copyfile(one.path, other / 'Sonic the Hedgehog.sms'))
        self.assertEqual(renamed.sha256, one.sha256)
        game = self.make(renamed, 'functions')
        self.assertEqual((game['status'], self.core('Sonic')), ('success', 'functions'))
        self.assertEqual((saves / f'Sonic_the_Hedgehog-{tail}.rrsram').read_bytes(), b'mine')
        self.assertEqual((saves / f'Sonic-{tail}.rrsram').read_bytes(), b'mine', 'the first stays')
        self.assertTrue([line for line in self.log if 'Sonic_the_Hedgehog-' in line], self.log)
        # never over a save
        (saves / f'Sonic_the_Hedgehog-{tail}.rrsram').write_bytes(b'newer')
        self.make(renamed, 'banked')
        self.assertEqual((saves / f'Sonic_the_Hedgehog-{tail}.rrsram').read_bytes(), b'newer')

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

    def test_the_playstations_card_follows_the_title_then_the_core(self):
        from retrorecomp import psx_cards, psxr_cards, title_saves
        from tests.test_psx_cards import card_with, save
        folder, sha = self.root / 'psx', 'c' * 64
        card = folder / 'datas/saves' / f'Wip-{sha[:12]}.mcr'
        card.parent.mkdir(parents=True)
        card.write_bytes(card_with(save('GAME', 1, 1)))
        lines = title_saves.follow('psx', folder, 'WipEout', sha)
        self.assertEqual(len(lines), 1)
        self.assertEqual(psx_cards.card_file(folder, 'WipEout', sha).read_bytes(), card.read_bytes())
        self.assertIn('copied', psxr_cards.carry(folder, 'WipEout', sha, 'psxrecomp'))
        self.assertEqual(title_saves.follow('psx', folder, 'WipEout', sha), [], 'once')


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
