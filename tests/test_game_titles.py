from pathlib import Path
import hashlib
import tempfile
import unittest
from unittest.mock import patch
import zlib

from tools.gui_patching import keep_windows_invisible
keep_windows_invisible()      # EntryTests maps a real window: transparent, the owner works at this PC

from retrorecomp import cover_sources as api
from retrorecomp import game_titles as gt


def authored(size=2048, seed=7):
    """Bytes of a made-up cartridge: no ROM data."""
    return bytes((index * seed + 13) & 0xff for index in range(size))


def entry(name, data):
    return (f'game (\n\tname "{name}"\n\tdescription "{name}"\n'
            f'\trom ( name "{name}.bin" size {len(data)} crc {zlib.crc32(data) & 0xffffffff:08X} '
            f'md5 {hashlib.md5(data).hexdigest().upper()} sha1 {hashlib.sha1(data).hexdigest().upper()} )\n)\n')


class DatTests(unittest.TestCase):
    def setUp(self):
        api.reset_hosts()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patcher = patch.object(gt, '_cache_file', lambda system: self.root / system / 'Downloaded' / 'dat-index.json')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.game = authored()
        self.other = authored(4096, 11)
        self.text = ('clrmamepro (\n\tname "Test - Machine"\n\tversion 20261201\n)\n\n'
                     + entry('Legend of Zelda, The - A Link to the Past (USA)', self.game)
                     + entry('Another Game (Europe) (Rev 1)', self.other))

    def test_the_names_are_read_by_checksum_and_by_size_and_crc(self):
        index = gt.parse_dat(self.text)
        self.assertEqual(gt.lookup(index, self.game), 'Legend of Zelda, The - A Link to the Past (USA)')
        self.assertEqual(gt.lookup(index, self.other), 'Another Game (Europe) (Rev 1)')
        self.assertIsNone(gt.lookup(index, authored(2048, 3)))
        # The DAT's own header block is not a game.
        self.assertNotIn('Test - Machine', index['sha1'].values())

    def test_a_dump_with_a_header_is_found_by_the_bytes_the_dat_hashed(self):
        index = gt.parse_dat(self.text)
        self.assertEqual(gt.lookup(index, b'NES\x1a' + bytes(12) + self.game), gt.lookup(index, self.game))
        self.assertEqual(gt.lookup(index, bytes(512) + self.game), gt.lookup(index, self.game))      # a 512-byte copier header
        padded = bytes(512) + authored(1024, 5)
        index = gt.parse_dat(entry('Copier Game (USA)', padded[512:]))
        self.assertEqual(gt.lookup(index, padded), 'Copier Game (USA)')

    def test_a_nintendo_64_dump_is_put_back_in_the_dats_byte_order(self):
        big = b'\x80\x37\x12\x40' + authored(1020, 9)
        swapped = bytes(b for pair in zip(big[1::2], big[0::2]) for b in pair)
        little = b''.join(big[i:i + 4][::-1] for i in range(0, len(big), 4))
        index = gt.parse_dat(entry('Bytes (USA)', big))
        self.assertEqual(swapped[:4], b'\x37\x80\x40\x12')
        for data in (big, swapped, little):
            self.assertEqual(gt.lookup(index, data), 'Bytes (USA)')

    def test_a_rom_sold_under_two_names_gets_the_one_named_like_the_file(self):
        text = entry('Super Baseball 2020 (Japan)', self.game) + entry('2020 Super Baseball (USA)', self.game)
        index = gt.parse_dat(text)
        self.assertEqual(gt.lookup(index, self.game), 'Super Baseball 2020 (Japan)')               # no hint: the first listed
        self.assertEqual(gt.lookup(index, self.game, '2020 Super Baseball (USA)'), '2020 Super Baseball (USA)')
        self.assertEqual(gt.lookup(index, self.game, 'whatever (Japan)'), 'Super Baseball 2020 (Japan)')
        self.assertEqual(gt.lookup(index, self.game, 'no tags'), 'Super Baseball 2020 (Japan)')

    def test_a_title_is_the_name_without_its_tags_and_with_its_article_in_front(self):
        self.assertEqual(gt.title_of('Legend of Zelda, The - A Link to the Past (USA)'), 'The Legend of Zelda - A Link to the Past')
        self.assertEqual(gt.title_of('Another Game (Europe) (Rev 1)'), 'Another Game')

    def test_the_dat_of_a_machine_is_named_after_its_thumbnails_folder(self):
        self.assertEqual(gt.dat_name('snes'), 'Nintendo - Super Nintendo Entertainment System.dat')
        self.assertEqual(gt.dat_name('md'), 'Sega - Mega Drive - Genesis.dat')
        self.assertEqual(gt.dat_name('pce'), 'NEC - PC Engine - TurboGrafx 16.dat')
        self.assertIsNone(gt.dat_name('nowhere'))

    def test_nothing_is_asked_unless_the_caller_allows_it_and_the_cache_lasts_a_week(self):
        with patch.object(api, 'request', side_effect=AssertionError('asked')):
            self.assertIsNone(gt.dat_index('snes'))
        calls = []

        def answer(url, maximum, **options):
            calls.append(url)
            return self.text.encode()
        with patch.object(api, 'request', answer):
            index = gt.dat_index('snes', download=True)
            self.assertEqual(gt.lookup(index, self.game), 'Legend of Zelda, The - A Link to the Past (USA)')
            gt.dat_index('snes', download=True)                      # fresh: not asked again
        self.assertEqual(len(calls), 1)
        # Pinned to a commit of libretro-database, from raw.githubusercontent.com only, with nothing about the player in it.
        self.assertEqual(calls[0].split('/metadat/')[0],
                         'https://raw.githubusercontent.com/libretro/libretro-database/' + gt.DAT_COMMIT)
        self.assertRegex(gt.DAT_COMMIT, r'^[0-9a-f]{40}$')
        self.assertNotIn('?', calls[0])
        self.assertIn('Nintendo%20-%20Super%20Nintendo%20Entertainment%20System.dat', calls[0])
        self.assertIsNotNone(gt.dat_index('snes'))                   # offline, from the cache
        cache = gt._cache_file('snes')
        record = __import__('json').loads(cache.read_text(encoding='utf-8'))
        record['downloaded_at'] -= 8 * 86400
        cache.write_text(__import__('json').dumps(record), encoding='utf-8')
        with patch.object(api, 'request', side_effect=api.CoverServiceError('down', down=True)):
            self.assertIsNotNone(gt.dat_index('snes', download=True))        # stale but kept when the host is down
            self.assertIsNotNone(gt.dat_index('snes'))

    def test_a_cache_read_at_another_commit_is_used_offline_and_fetched_again_when_allowed(self):
        import json
        with patch.object(api, 'request', return_value=self.text.encode()):
            gt.dat_index('snes', download=True)
        cache = gt._cache_file('snes')
        record = json.loads(cache.read_text(encoding='utf-8'))
        self.assertEqual(record['commit'], gt.DAT_COMMIT)
        record['commit'] = '0' * 40
        cache.write_text(json.dumps(record), encoding='utf-8')
        with patch.object(api, 'request', side_effect=AssertionError('asked')):
            self.assertIsNotNone(gt.dat_index('snes'))                 # offline: the older revision's names still serve
        with patch.object(api, 'request', return_value=self.text.encode()) as asked:
            gt.dat_index('snes', download=True)
        self.assertEqual(asked.call_count, 1)
        self.assertEqual(json.loads(cache.read_text(encoding='utf-8'))['commit'], gt.DAT_COMMIT)

    def test_the_licence_credit_is_in_the_notices_and_the_credits_window(self):
        from retrorecomp.i18n import STRINGS as TEXTS
        root = Path(__file__).resolve().parent.parent
        notices = (root / 'THIRD_PARTY_NOTICES.md').read_text(encoding='utf-8')
        self.assertIn('libretro-database', notices)
        self.assertIn('CC BY-SA 4.0', notices)
        self.assertIn(gt.DAT_COMMIT[:12], notices)
        self.assertIn('redistributes none', notices)
        self.assertIn('credits_game_names', TEXTS)
        self.assertIn('CC BY-SA 4.0', TEXTS['credits_game_names'][0])
        self.assertIn('self.tr(\'credits_game_names\')', (root / 'retrorecomp' / 'credits_demo.py').read_text(encoding='utf-8'))

    def test_a_dat_the_server_does_not_have_is_remembered_as_absent_but_a_host_that_is_down_is_not(self):
        with patch.object(api, 'request', side_effect=api.CoverServiceError('none', down=False)) as asked:
            self.assertIsNone(gt.dat_index('gb', download=True))
            self.assertIsNone(gt.dat_index('gb', download=True))
            self.assertEqual(asked.call_count, 1)
        with patch.object(api, 'request', side_effect=api.CoverServiceError('down', down=True)) as asked:
            self.assertIsNone(gt.dat_index('gba', download=True))
            self.assertIsNone(gt.dat_index('gba', download=True))
            self.assertEqual(asked.call_count, 2)

    def test_a_disc_machine_and_an_arcade_board_are_not_asked(self):
        with patch.object(api, 'request', side_effect=AssertionError('asked')):
            for system in ('psx', 'cps1', 'amiga', 'neogeo', 'sys16'):
                self.assertIsNone(gt.dat_index(system, download=True))


class EntryTests(unittest.TestCase):
    def test_the_typed_title_entry_is_a_widget_for_the_cover_picker(self):
        import tkinter as tk
        from retrorecomp.gui_cover_search import cover_title_entry, clean_typed
        try:
            root = tk.Tk()
        except tk.TclError:
            self.skipTest('no display')
        self.addCleanup(root.destroy)
        frame = tk.Frame(root)
        frame.pack()
        value = cover_title_entry(frame, lambda key, **values: key, '  Kick  Off 2 ')
        self.assertEqual(clean_typed(value.get()), 'Kick Off 2')
        self.assertEqual(len(frame.winfo_children()), 2)


class TitleTests(unittest.TestCase):
    def setUp(self):
        api.reset_hosts()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        patcher = patch.object(gt, '_cache_file', lambda system: self.root / 'cache' / system / 'Downloaded' / 'dat-index.json')
        patcher.start()
        self.addCleanup(patcher.stop)
        self.data = authored()
        self.rom = self.root / 'SMW_final2.sfc'
        self.rom.write_bytes(self.data)
        self.text = entry('Super Mario World (USA)', self.data)

    def index(self):
        with patch.object(api, 'request', return_value=self.text.encode()):
            gt.dat_index('snes', download=True)

    def test_an_ugly_file_name_gets_the_title_of_its_fingerprint(self):
        self.assertIsNone(gt.readable_title('snes', self.rom, 'a' * 64))          # nothing cached, nothing asked
        self.index()
        found = gt.readable_title('snes', self.rom, 'a' * 64)
        self.assertEqual((found.text, found.source, found.full), ('Super Mario World', 'dat', 'Super Mario World (USA)'))

    def test_a_zip_of_one_dump_is_known_by_the_dump(self):
        import zipfile
        archive = self.root / 'whatever.zip'
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('dump.sfc', self.data)
        self.index()
        self.assertEqual(gt.readable_title('snes', archive).text, 'Super Mario World')

    def test_a_title_the_player_typed_is_kept_over_everything(self):
        self.index()
        identity = 'b' * 64
        self.assertTrue(gt.remember('snes', identity, 'Mario Allstars', typed=True))
        self.assertFalse(gt.remember('snes', identity, 'Something Learned'))        # never replaced by a learned one
        found = gt.readable_title('snes', self.rom, identity)
        self.assertEqual((found.text, found.source), ('Mario Allstars', 'typed'))
        gt.forget('snes', identity)
        self.assertEqual(gt.readable_title('snes', self.rom, identity).source, 'dat')

    def test_what_a_search_learned_comes_before_the_dat(self):
        self.index()
        gt.remember('snes', 'c' * 64, 'Super Mario Bros. World')
        found = gt.readable_title('snes', self.rom, 'c' * 64)
        self.assertEqual((found.text, found.source), ('Super Mario Bros. World', 'learned'))

    def test_the_name_a_cover_search_received_is_read_from_the_saved_cover_record(self):
        import json
        from unittest.mock import patch as patched
        saved = self.root / 'BoxArt' / 'snes' / 'Saved'
        saved.mkdir(parents=True)
        identity = 'f' * 64
        (saved / f'{identity}-front.json').write_text(json.dumps({'format': 1, 'title': 'Super Mario World'}), encoding='utf-8')
        with patched('retrorecomp.paths.boxart_cache_directory', lambda system: self.root / 'BoxArt' / system):
            found = gt.readable_title('snes', self.rom, identity)
            self.assertEqual((found.text, found.source), ('Super Mario World', 'learned'))
            self.assertIsNone(gt.saved('snes', 'not-a-sha'))
            (saved / f'{identity}-front.json').write_text(json.dumps({'format': 1, 'title': 'bad\x01'}), encoding='utf-8')
            self.assertIsNone(gt.saved('snes', identity))

    def test_the_media_names_an_amiga_game(self):
        with patch('retrorecomp.artwork.profile_cover_titles', return_value=('Kick Off 2', 'Kickoff2')):
            found = gt.readable_title('amiga', self.root / 'Kickoff2_v1.3_0034.lha', 'd' * 64)
        self.assertEqual((found.text, found.source), ('Kick Off 2', 'media'))
        with patch('retrorecomp.artwork.profile_cover_titles', return_value=('Never Used',)):
            self.assertEqual(gt.media_title('snes', self.rom), '')

    def test_a_bad_title_is_not_kept(self):
        for bad in ('', '   ', 'x' * 200, 'a\x00b'):
            self.assertFalse(gt.remember('snes', 'e' * 64, bad, typed=True))
        self.assertFalse(gt.remember('snes', '', 'Title', typed=True))


class TypedSearchTests(unittest.TestCase):
    """The typed-title field: the search is for the typed title alone, and a title that found a box is kept for the game."""

    def setUp(self):
        api.reset_hosts()
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        for name, value in (('_cache_file', lambda system: self.root / system / 'Downloaded' / 'dat-index.json'),):
            patcher = patch.object(gt, name, value)
            patcher.start()
            self.addCleanup(patcher.stop)

    def game(self):
        from retrorecomp.compiled_games import Game
        return Game(executable=str(self.root / 'K.exe'), system='amiga', identity='9' * 64, title='Kickoff2_v1.3_0034',
                    report='', source=str(self.root / 'Kickoff2_v1.3_0034.lha'))

    def test_a_typed_title_is_searched_alone_and_kept_when_it_finds_a_box(self):
        from retrorecomp import game_details
        from retrorecomp.gui_cover_search import clean_typed
        seen = {}

        def fake(rom, title, cache, **options):
            seen.update(rom=rom, title=title, boxes_only=options.get('boxes_only'))
            return {'data': b'png', 'style': 'front', 'source_page': ''}
        cards = game_details.Cards.__new__(game_details.Cards)
        cards.set_cover = lambda *a, **k: None
        with patch('retrorecomp.artwork.resolve_cover', fake), \
                patch('retrorecomp.game_details.boxart_cache_directory', lambda system: self.root / 'BoxArt' / system), \
                patch('retrorecomp.cover_settings.load_settings', lambda: {'box_3d': False}):
            self.assertEqual(cards.online_cover(self.game(), '  Kick   Off 2\x00 '), b'png')
        self.assertEqual(seen['title'], 'Kick Off 2')
        self.assertEqual(seen['rom'].name, 'Kick Off 2.rom')          # not the file's name, not its bytes
        self.assertFalse(seen['rom'].parent.exists())
        self.assertTrue(seen['boxes_only'])
        found = gt.saved('amiga', '9' * 64)
        self.assertEqual((found.text, found.source), ('Kick Off 2', 'typed'))
        self.assertEqual(clean_typed('a\tb\n c'), 'a b c')
        self.assertEqual(clean_typed('x' * 300), 'x' * 120)
        self.assertEqual(clean_typed(None), '')

    def test_a_search_that_finds_nothing_keeps_no_title(self):
        from retrorecomp import game_details
        cards = game_details.Cards.__new__(game_details.Cards)
        cards.set_cover = lambda *a, **k: None
        with patch('retrorecomp.artwork.resolve_cover', return_value={'data': b'x', 'style': 'title', 'source_page': ''}), \
                patch('retrorecomp.game_details.boxart_cache_directory', lambda system: self.root / 'BoxArt' / system), \
                patch('retrorecomp.cover_settings.load_settings', lambda: {}):
            with self.assertRaises(ValueError):
                cards.online_cover(self.game(), 'Nothing')
        self.assertIsNone(gt.saved('amiga', '9' * 64))

    def test_the_library_shows_the_title_the_player_typed(self):
        import json
        from retrorecomp import compiled_games
        identity = 'a' * 64
        report = self.root / 'conversion-report.json'
        report.write_text(json.dumps({'tool': 'Retro-Recomp', 'system': {'id': 'amiga'}, 'rom': {'sha256': identity},
                                      'executable': 'Kickoff2_v1.3_0034.exe', 'title': 'Kickoff2_v1.3_0034'}), encoding='utf-8')
        (self.root / 'Kickoff2_v1.3_0034.exe').write_bytes(b'MZ')
        self.assertEqual(compiled_games.game_from_report(report, self.root).title, 'Kickoff2_v1.3_0034')
        gt.remember('amiga', identity, 'Kick Off 2', typed=True)
        self.assertEqual(compiled_games.game_from_report(report, self.root).title, 'Kick Off 2')


if __name__ == '__main__':
    unittest.main()
