"""The BIOS of a Game Boy Advance game (gba_bios.py, gba_emibios.py): the free one that comes with Retro-Recomp, a player's changed one, the original, and
what a game that holds emibios carries. No BIOS of a player and no ROM: other files are authored."""
import hashlib
import io
import json
import lzma
from pathlib import Path
import struct
import tarfile
import tempfile
from types import SimpleNamespace
import unittest
from unittest import mock

from retrorecomp import batch, bios_choice, gba_bios, gba_build, gba_emibios, gba_player
from retrorecomp.export_identity import record_of
from retrorecomp.gui_common import run_options
from retrorecomp.netplay import lobby_check
from retrorecomp.notices import notice_text

ROOT = Path(__file__).resolve().parents[1]
EMIBIOS = (ROOT / gba_emibios.ARCHIVE).read_bytes()
# A version the player built: the same layout, one instruction of its Div changed.
CHANGED = EMIBIOS[:0xF90] + bytes([EMIBIOS[0xF90] ^ 1]) + EMIBIOS[0xF91:]
ORIGINAL = b'authored, taken for the original'.ljust(gba_bios.BIOS_BYTES, b'\0')


class BiosCase(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patcher = mock.patch.object(gba_bios, 'KNOWN_BIOS_SHA1', hashlib.sha1(ORIGINAL).hexdigest())
        patcher.start()
        self.addCleanup(patcher.stop)

    def file(self, name, data):
        path = self.root / name
        path.write_bytes(data)
        return path


class KindTests(BiosCase):
    def test_the_four_answers(self):
        self.assertEqual([gba_bios.kind(data) for data in (ORIGINAL, EMIBIOS, CHANGED, bytes(gba_bios.BIOS_BYTES), EMIBIOS[:-4], b'')],
                         [gba_bios.ORIGINAL, gba_bios.FREE, gba_bios.CHANGED] + [gba_bios.UNKNOWN] * 3)
        self.assertEqual(gba_bios.status(str(self.root / 'none.bin')), gba_bios.MISSING)
        with mock.patch.object(gba_emibios, 'OFFERED', False):
            self.assertEqual(gba_bios.kind(EMIBIOS), gba_bios.UNKNOWN)
            self.assertIsNone(gba_emibios.archive())

    def test_what_is_not_laid_out_as_emibios_is_refused(self):
        table = 0x1B8
        self.assertEqual(struct.unpack_from('<43H', EMIBIOS, table)[0x0B] & 1, 1)                     # CpuSet is Thumb code
        broken = {'a vector that is no branch': (0x18, b'\0\0\0\0'), 'a call outside': (table + 4, b'\xff\x7f'), 'an ARM call between two words': (table, b'\x26\x02')}
        for why, (at, data) in broken.items():
            self.assertIsNone(gba_bios.layout(EMIBIOS[:at] + data + EMIBIOS[at + len(data):]), why)
        with self.assertRaisesRegex(ValueError, 'neither the original'):
            gba_bios.record(bytes(gba_bios.BIOS_BYTES))

    def test_the_report_says_which(self):
        own, free, changed = (gba_bios.record(data) for data in (ORIGINAL, EMIBIOS, CHANGED))
        self.assertEqual((own['kind'], 'family' in own, 'name' in own), ('original', False, False))
        self.assertEqual((free['family'], free['name'], free['sha256']), ('emibios', 'emibios 0.2.2', gba_emibios.SHA256))
        self.assertIn('neither the original nor the one that comes with Retro-Recomp', changed['name'])
        self.assertEqual((changed['sha256'], 'family' in changed), (hashlib.sha256(CHANGED).hexdigest(), False))

    def test_the_recompiler_is_told_where_its_code_starts(self):
        text = gba_bios.config_text(EMIBIOS)
        self.assertIn(hashlib.sha1(EMIBIOS).hexdigest(), text)
        entry = lambda at, mode: f'addr = 0x{at:08X}\nmode = "{mode}"\n'
        for at, mode in ((0, 'arm'), (8, 'arm'), (0x18, 'arm'), (0x138, 'arm'), (0x140, 'arm'), (0x300, 'thumb'), (0xF88, 'arm'), (0x3EE4, 'arm')):
            self.assertIn(entry(at, mode), text, hex(at))
        other = gba_bios.config_text(CHANGED)
        self.assertIn(entry(0xF88, 'arm'), other)
        self.assertNotIn(entry(0x3EE4, 'arm'), other, 'an address of 0.2.2 says nothing of another version')

    def test_the_original_keeps_the_engines_own_configuration(self):
        seen = []
        def recompile(command, log=None, timeout=None):
            seen.append(Path(command[4]))
            (Path(command[6]) / 'bios_recompiled.cpp').write_text('authored', encoding='utf-8')
            return ''
        theirs = self.root / 'stage/engine/bios/gba_bios.toml'
        theirs.parent.mkdir(parents=True)
        theirs.write_text('authored', encoding='utf-8')
        (self.root / 'recompile').write_bytes(b'authored')
        with mock.patch.object(gba_build, 'run', recompile):
            for data in (ORIGINAL, ORIGINAL, EMIBIOS, CHANGED):                       # one project, another BIOS each time: made again only then
                gba_build.generate_bios(self.root / 'recompile', self.root / 'stage', self.file('bios.bin', data), self.root / 'bios', lambda text: None)
        self.assertEqual(seen, [theirs, self.root / 'bios.toml', self.root / 'bios.toml'])


class ChoiceTests(BiosCase):
    """The Neo Geo's rule, with this machine's files (tests/test_bios_choice.py has the rule itself)."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch('retrorecomp.bios_tree.lookup', lambda wanted, root=None: {})
        patcher.start()
        self.addCleanup(patcher.stop)
        self.free = str(gba_emibios.archive())

    def test_new_games_take_the_free_one_and_a_game_made_with_the_own_bios_keeps_it(self):
        own = str(self.file('gba_bios.bin', ORIGINAL))
        options = run_options({'gba_bios': own})
        self.assertEqual((options['gba_bios'], options[bios_choice.UNASKED]['gba']), (self.free, own))
        self.assertEqual(run_options({'gba_bios': own, 'gba_firmware': 'own'})['gba_bios'], own)
        marks = options.pop(bios_choice.UNASKED)
        for data, kept in ((ORIGINAL, own), (CHANGED, own), (EMIBIOS, self.free)):
            report = {'bios': gba_bios.record(data)}
            self.assertEqual(bios_choice.kept('gba', options, marks, report)['gba_bios'], kept, report)
        self.assertEqual(bios_choice.kept('gba', options, marks, None)['gba_bios'], self.free)

    def test_a_game_of_an_earlier_version_says_its_bios_by_the_file_it_holds(self):
        """No report and no identity record: the exe is read, and one that cannot be told counts as the player's."""
        game = self.file('Game.exe', b'authored')
        held = {'original': ORIGINAL, 'free': EMIBIOS}
        for name, data in held.items():
            outcome = SimpleNamespace(options={'gba_bios': str(self.file(name + '.bin', data))})
            with mock.patch('retrorecomp.firmware_back.complete', return_value=outcome):
                self.assertEqual(bios_choice.made_with_own('gba', {}, [game]), name == 'original')
        with mock.patch('retrorecomp.firmware_back.complete', return_value=SimpleNamespace(options={'gba_bios': ''})):
            self.assertTrue(bios_choice.made_with_own('gba', {}, [game]))

    def test_a_report_from_before_the_free_one_is_a_game_made_with_the_own_bios_and_no_exe_is_unpacked(self):
        """1.15.6 wrote a version and no `bios`, in the report and in the exe's identity record. Unpacking an exe takes seconds, for each game of a library."""
        from retrorecomp.ui_bridge_bios import BiosServices
        old, exe = {'version': '1.15.6', 'system': {'id': 'gba'}}, self.file('Renamed.exe', b'authored')
        report = self.file('old.json', json.dumps(old).encode())
        bridge = BiosServices()
        bridge.saved, bridge.line, bridge.tr = {}, None, lambda key: key
        bridge.chosen_games = lambda keys: [SimpleNamespace(system='gba', identity=str(n), report=str(report), executable=str(exe)) for n in range(20)]
        with mock.patch('retrorecomp.firmware_back.complete', side_effect=AssertionError('an exe was unpacked')):
            asked = bridge.op_firmware_question(['all'], 'games')
            self.assertEqual((asked['ask'], asked['machine'], asked['games']), (True, 'gba', 20))
            self.assertEqual(bridge.firmware_of(bridge.chosen_games([])[0])['firmware']['id'], 'own')
            with mock.patch('retrorecomp.compiled_games.trailer_record', return_value=old):        # the exe was renamed: its report is not found
                self.assertTrue(bios_choice.made_with_own('gba', None, [exe]))

    def test_such_a_game_whose_exe_was_deleted_is_not_made_again_with_the_free_one_unasked(self):
        own = str(self.file('gba_bios.bin', ORIGINAL))
        options = run_options({'gba_bios': own})
        marks, gone = options.pop(bios_choice.UNASKED), [self.root / 'gone.exe']
        for old in ({'version': '1.15.6'}, {'rebuilt': {'schema': 1, 'from': 'executable'}}):                      # the second: from an exe older than 1.11.0
            self.assertEqual(bios_choice.kept('gba', options, marks, old, gone)['gba_bios'], own)
        self.assertEqual(bios_choice.kept('gba', options, marks, {}, gone)['gba_bios'], self.free)              # never made
        self.assertIsNone(bios_choice.of_report('ng', {'version': '1.15.6'}))                                  # the Neo Geo's always named theirs

    def test_a_folder_named_after_the_free_one_does_not_hide_it(self):
        """Whoever cloned emibios to build their own has one."""
        (self.root / 'emibios').mkdir()
        self.assertEqual(bios_choice.apply({'gba_bios': self.root / 'emibios'}, {}, {'gba_bios'})['gba_bios'], self.free)

    def test_the_folder_search_proposes_no_free_one(self):
        from retrorecomp import firmware_search
        for name, data in (('a.bin', EMIBIOS), ('b.bin', CHANGED), ('c.bin', ORIGINAL)):
            self.file(name, data)
        found = firmware_search.search(self.root).hits.get('gba_bios', [])
        self.assertEqual([hit.path.name for hit in found], ['c.bin', 'b.bin'])

    def test_the_line_before_a_run(self):
        from retrorecomp.conversion_run import check_firmware
        items = [batch.BatchItem(path=self.root / 'game.gba', title='Game', system='gba', sha256='a' * 64)]
        said = lambda path: check_firmware(items, {'gba_bios': str(path)}, "en", lambda key, **values: key + str(values))
        for data in (ORIGINAL, EMIBIOS, CHANGED):
            said(self.file('bios.bin', data))
        for path, key in ((self.root / 'none.bin', 'gba_bios_required'), (self.file('other.bin', b'other'), 'gba_bios_invalid')):
            with self.assertRaisesRegex(ValueError, key):
                said(path)


class GameTests(BiosCase):
    """What a game carries, by its BIOS."""

    def header(self, data):
        for folder in ('stage/engine', 'stage/external/arm-recomp-core'):
            (self.root / folder).mkdir(parents=True, exist_ok=True)
        player = self.root / 'player'
        bios = (self.file('bios.bin', data), hashlib.sha1(data).hexdigest(), gba_bios.record(data))
        gba_player.prepare(player, self.root / 'stage', self.root / 'generated', self.root / 'bios_code', self.file('rom.gba', b'\x01' * 64), bios, title='A Game',
                           name='A Game', sha1='ab' * 20, sha256='cd' * 32, version='1.20.0')
        return tuple((player / name).read_text(encoding='utf-8') for name in ('gba_game.h', 'content.rc', 'notices.txt'))

    def test_a_game_with_emibios_carries_its_notice_its_licences_and_its_source(self):
        for data in (EMIBIOS, CHANGED):
            header, resources, notices = self.header(data)
            self.assertIn(f'#define RR_GBA_SOURCES_NAME "{Path(gba_emibios.SOURCE).name}"', header)
            self.assertIn(f'{gba_player.SOURCES_RESOURCE} RCDATA', resources)
            self.assertIn(f'#define RR_GBA_NOTICES_RESOURCE {gba_player.NOTICES_RESOURCE}\n', header)       # --write-sources writes both
            self.assertIn(f'{gba_player.NOTICES_RESOURCE} RCDATA', resources)
            for text in ('GNU LESSER GENERAL PUBLIC LICENSE', 'GNU GENERAL PUBLIC LICENSE', 'DenSinH and fleroviux', '--write-sources', 'Your own version of emibios', 'https://github.com/ArthurReboulSalze/RetroRecomp'):
                self.assertIn(text, notices)
        header, resources, notices = self.header(ORIGINAL)
        self.assertIn('#define RR_GBA_SOURCES_RESOURCE 0\n', header)
        self.assertFalse('emibios' in notices or 'LESSER' in notices or f'{gba_player.SOURCES_RESOURCE} RCDATA' in resources)

    def test_a_quick_state_names_its_bios_and_the_originals_are_as_before(self):
        numbers = [gba_bios.state_number(gba_bios.record(data)) for data in (ORIGINAL, EMIBIOS, CHANGED)]
        self.assertEqual((numbers[0], len(set(numbers))), (0, 3))
        self.assertIn(f'#define RR_GBA_BIOS_STATE {numbers[1]}u\n', self.header(EMIBIOS)[0])
        machine = (ROOT / 'native/gba_machine.cpp').read_text(encoding='utf-8')
        self.assertIn('RetroStateEnvelope{"RRGBAST" "\\0", 1, RR_GBA_BIOS_STATE, RR_GBA_ROM_SHA256, gba_state_body}', machine)

    def test_two_seats_with_another_bios_are_not_the_same_game(self):
        digests = {lobby_check.firmware_digest(record_of({'bios': gba_bios.record(data)})['report']) for data in (ORIGINAL, EMIBIOS, CHANGED)}
        self.assertEqual(len(digests | {lobby_check.ZERO}), 4)
        self.assertIn('RR_GBA_BIOS_SHA1', (ROOT / 'native/gba_machine.cpp').read_text(encoding='utf-8'))


class ReleaseTests(unittest.TestCase):
    """The files that come with Retro-Recomp."""

    def test_the_bios_and_its_source_are_the_named_ones(self):
        self.assertEqual((hashlib.sha256(EMIBIOS).hexdigest(), gba_emibios.archive()), (gba_emibios.SHA256, ROOT / gba_emibios.ARCHIVE))
        data = (ROOT / gba_emibios.SOURCE).read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(), gba_emibios.SOURCE_SHA256)
        with tarfile.open(fileobj=io.BytesIO(lzma.decompress(data))) as archive:
            names = {name.split('/', 1)[1] for name in archive.getnames()}
            note = archive.extractfile(f'emibios-{gba_emibios.VERSION}/RETRO-RECOMP.txt').read().decode()
            licence = archive.extractfile(f'emibios-{gba_emibios.VERSION}/LICENSE').read().decode()
        self.assertTrue({'build.zig', 'src/entrypoint.s', 'src/swi/swi_table.s', 'LICENSE', 'bios.sha256'} <= names)
        self.assertNotIn('assets/gba_logo.bin', names)
        self.assertIn('assets/gba_logo.bin', note)
        self.assertIn(gba_emibios.SHA256, note)
        page = (ROOT / 'licenses/emibios.md').read_text(encoding='utf-8')
        self.assertIn(licence.strip(), page, 'the licence texts, whole')

    def test_the_pages_name_this_release(self):
        notices = (ROOT / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
        page = (ROOT / 'licenses/emibios.md').read_text(encoding='utf-8')
        for text in (gba_emibios.VERSION, gba_emibios.SHA256, gba_emibios.ARCHIVE, gba_emibios.SOURCE):
            self.assertIn(text, notices)
            self.assertIn(text, page)
        self.assertIn(gba_emibios.SOURCE_SHA256, notices)

    def test_no_page_says_more_of_its_origin_than_its_author(self):
        for name in ('licenses/emibios.md', 'docs/GAME_BOY_ADVANCE.md', 'THIRD_PARTY_NOTICES.md', 'retrorecomp/gba_emibios.py', 'retrorecomp/gba_bios.py'):
            text = (ROOT / name).read_text(encoding='utf-8').casefold()
            for at in [at for at in range(len(text)) if text.startswith('emibios', at)]:
                self.assertNotIn('clean-room', text[max(0, at - 200):at + 200], name)

    def test_the_repository_refuses_another_content_under_these_names(self):
        from tools import prepare_publication as publication
        for name in (gba_emibios.ARCHIVE, gba_emibios.SOURCE):
            self.assertIn(name, publication.BUNDLED_FILES)
            publication.check_public_file(name, (ROOT / name).read_bytes())
            with self.assertRaisesRegex(ValueError, 'Not the'):
                publication.check_public_file(name, CHANGED)
        with mock.patch.object(publication, 'is_public', return_value=True), self.assertRaisesRegex(ValueError, 'Game or system data'):
            publication.check_public_file('assets/emibios/other.bin', EMIBIOS)

    def test_the_notice_is_the_machines_optional_one(self):
        self.assertNotIn('emibios', notice_text('gba'))
        self.assertIn('emibios', notice_text('gba', optional=gba_player.EMIBIOS_NOTICE))


if __name__ == '__main__':
    unittest.main()
