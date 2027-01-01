"""EmulationStation gamelist.xml: written and merged beside the games, read for the card (retrorecomp/gamelist_xml.py)."""
import errno
import hashlib
from io import BytesIO
import json
import os
from pathlib import Path
import tempfile
import threading
import types
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

from PIL import Image

from retrorecomp import gamelist_xml, paths
from retrorecomp.compiled_games import Game
from retrorecomp.game_details import Cards


def png(colour=(200, 30, 30)):
    buffer = BytesIO()
    Image.new('RGB', (16, 24), colour).save(buffer, 'PNG')
    return buffer.getvalue()


def installation(case, root) -> Path:
    """Play an installation under `root` (its program folder, datas included), never this checkout's Export."""
    for patch in (mock.patch.dict(os.environ), mock.patch.object(paths, 'ROOT', root / 'install')):
        patch.start()
        case.addCleanup(patch.stop)
    os.environ.pop(paths.DATA_DIRECTORY_VARIABLE, None)
    return root / 'install' / 'Export'


class GamelistTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        program = installation(self, root)
        self.folder = root / 'Games' / 'nes'
        self.folder.mkdir(parents=True)
        self.cards = Cards(root / 'data')
        self.games = []
        for number, (name, title) in enumerate((('Alpha.exe', 'Alpha Quest'), ('Beta.exe', 'Beta Run'))):
            (self.folder / name).write_bytes(b'MZ')
            self.games.append(Game(str(self.folder / name), 'nes', f'{number:x}' * 64, title))
        alpha = self.games[0]
        self.cards.save_metadata(alpha, 'en', dict(title='Alpha Quest', release='1993-04-12', developer='Dev & Co',
                                                  publisher='Pub', genre='Action', players='1-2', description='A <fine> game.'))
        self.cards.save_metadata(alpha, 'fr', dict(title='Quete Alpha', description='Un jeu.'))
        self.cards.set_cover(alpha, png())
        self.path = self.folder / 'gamelist.xml'
        self.media = program / 'Artwork' / 'nes' / 'covers'

    def write(self):
        return gamelist_xml.write_games(self.games, self.cards, names={})

    def games_by_path(self):
        root = ET.parse(self.path).getroot()
        return {g.findtext('path'): g for g in root.findall('game')}

    def test_new_file_is_english_with_cover(self):
        self.assertEqual(self.write(), [str(self.folder)])
        text = self.path.read_text(encoding='utf-8')
        self.assertTrue(text.startswith('<?xml version="1.0" encoding="UTF-8"?>'))
        found = self.games_by_path()
        alpha = found['./Alpha.exe']
        self.assertEqual(alpha.findtext('name'), 'Alpha Quest')
        self.assertEqual(alpha.findtext('desc'), 'A game.')
        self.assertEqual(alpha.findtext('releasedate'), '19930412T000000')
        self.assertEqual(alpha.findtext('developer'), 'Dev & Co')
        self.assertEqual(alpha.findtext('image'), './../../install/Export/Artwork/nes/covers/Alpha.png')
        self.assertIsNone(found['./Beta.exe'].find('image'))        # no cover, no link
        self.assertIsNone(alpha.find('rr_cover_url'))
        self.assertTrue((self.media / 'Alpha.png').is_file())
        self.assertFalse((self.media / 'Beta.png').exists())
        self.assertEqual(found['./Beta.exe'].findtext('name'), 'Beta Run')
        self.assertIsNone(found['./Beta.exe'].find('image'))
        self.assertEqual(self.write(), [])      # nothing changed: not rewritten

    def test_merge_keeps_foreign_player_and_unknown(self):
        mine = self.media
        mine.mkdir(parents=True)
        (mine / 'Alpha.png').write_bytes(png((1, 2, 3)))        # the player's own picture
        self.path.write_text(
            '<?xml version="1.0"?>\n<gameList>\n\t<!-- keep me -->\n\t<provider><System>nes</System></provider>\n'
            '\t<game id="7" source="x">\n\t\t<path>./Other.nes</path>\n\t\t<name>Other</name>\n\t\t<rating>0.8</rating>\n\t</game>\n'
            '\t<game>\n\t\t<path>.\\Alpha.exe</path>\n\t\t<name>My Alpha</name>\n\t\t<desc></desc>\n\t\t<rating>0.5</rating>\n\t\t<kidgame>true</kidgame>\n\t</game>\n'
            '</gameList>\n', encoding='utf-8')
        self.write()
        text = self.path.read_text(encoding='utf-8')
        self.assertIn('<!-- keep me -->', text)
        self.assertIn('<provider><System>nes</System></provider>', text)
        root = ET.parse(self.path).getroot()
        entries = root.findall('game')
        self.assertEqual(len(entries), 3)
        other = entries[0]
        self.assertEqual(other.get('id'), '7')
        self.assertEqual(other.findtext('rating'), '0.8')
        self.assertEqual(len(list(other)), 3)                    # untouched
        alpha = entries[1]
        self.assertEqual(alpha.findtext('name'), 'My Alpha')     # player's name kept
        self.assertEqual(alpha.findtext('desc'), 'A game.')      # empty field filled
        self.assertEqual(alpha.findtext('rating'), '0.5')
        self.assertEqual(alpha.findtext('kidgame'), 'true')
        self.assertEqual((mine / 'Alpha.png').read_bytes(), png((1, 2, 3)))   # player's picture not replaced
        self.assertEqual(alpha.findtext('image'), './../../install/Export/Artwork/nes/covers/Alpha.png')  # it had none
        self.write()
        self.assertEqual(len(ET.parse(self.path).getroot().findall('game')), 3)

    def test_existing_scraper_fields_never_overwritten(self):
        self.path.write_text('<gameList><game><path>./Alpha.exe</path><name>Scraped</name><desc>Mine</desc>'
                             '<image>./media/a.png</image><developer>Them</developer></game></gameList>', encoding='utf-8')
        self.write()
        alpha = self.games_by_path()['./Alpha.exe']
        self.assertEqual([alpha.findtext(t) for t in ('name', 'desc', 'image', 'developer')],
                         ['Scraped', 'Mine', './media/a.png', 'Them'])
        self.assertEqual(alpha.findtext('publisher'), 'Pub')

    def test_our_cover_updates_when_card_changes(self):
        self.write()
        self.cards.set_cover(self.games[0], png((9, 9, 9)), override=True)
        self.write()
        held = Image.open(self.media / 'Alpha.png').convert('RGB').getpixel((0, 0))
        self.assertEqual(held, (9, 9, 9))

    def test_unsafe_existing_file_untouched(self):
        for body in ('<gameList><game></gameList>', '<!DOCTYPE x [<!ENTITY a "b">]><gameList/>'):
            self.path.write_text(body, encoding='utf-8')
            self.assertEqual(self.write(), [])
            self.assertEqual(self.path.read_text(encoding='utf-8'), body)

    def test_atomic_write_leaves_old_file_on_failure(self):
        self.write()
        before = self.path.read_bytes()
        self.cards.save_metadata(self.games[1], 'en', dict(title='Beta', developer='New'))
        with mock.patch('retrorecomp.gamelist_xml.os.replace', side_effect=OSError('boom')):
            gamelist_xml.write_games(self.games, self.cards, names={})
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual([p.name for p in self.folder.glob('*.tmp')], [])

    # --- reading ---------------------------------------------------------------------------------------------------------

    def test_read_fills_empty_card_fields_only(self):
        (self.folder / 'images').mkdir()
        (self.folder / 'images' / 'b.png').write_bytes(png())
        self.path.write_text('<gameList><game><path>./Beta.exe</path><name>Beta GL</name><desc>From list</desc>'
                             '<releasedate>19910101T000000</releasedate><developer>D</developer><publisher>P</publisher>'
                             '<genre>G</genre><players>2</players><image>./images/b.png</image></game></gameList>', encoding='utf-8')
        beta = self.games[1]
        record = self.cards.metadata(beta, 'en')
        self.assertEqual((record['title'], record['description'], record['release'], record['players']),
                         ('Beta GL', 'From list', '1991', '2'))
        self.cards.save_metadata(beta, 'en', dict(title='Mine', description='Card text'))
        record = self.cards.metadata(beta, 'en')
        self.assertEqual((record['title'], record['description'], record['developer']), ('Mine', 'Card text', 'D'))
        self.assertIsNotNone(self.cards.cached_cover(beta))

    def test_read_rejects_outside_paths_and_entities(self):
        outside = Path(self.temp.name) / 'secret.png'
        outside.write_bytes(png())
        self.path.write_text('<gameList><game><path>./Beta.exe</path><image>../../secret.png</image><name>X</name></game>'
                             '<game><path>../Alpha.exe</path><name>Escaped</name></game></gameList>', encoding='utf-8')
        self.assertEqual(gamelist_xml.entry_for(self.games[1].executable)['image'], '')
        self.assertIsNone(gamelist_xml.cover_bytes(self.games[1].executable))
        self.assertEqual(gamelist_xml.entry_for(self.games[0].executable), {})
        self.path.write_text('<!DOCTYPE a [<!ENTITY e "boom">]><gameList><game><path>./Beta.exe</path><name>&e;</name></game></gameList>',
                             encoding='utf-8')
        self.assertEqual(gamelist_xml.entry_for(self.games[1].executable), {})

    def test_malformed_is_ignored_with_one_log_line(self):
        self.path.write_text('<gameList><game>', encoding='utf-8')
        with self.assertLogs('retrorecomp.gamelist', 'WARNING') as logs:
            self.assertEqual(gamelist_xml.entry_for(self.games[0].executable), {})
            self.assertEqual(gamelist_xml.entry_for(self.games[1].executable), {})
        self.assertEqual(len(logs.records), 1)

    def test_second_read_does_no_parse(self):
        self.path.write_text('<gameList><game><path>./Beta.exe</path><name>B</name></game></gameList>', encoding='utf-8')
        with mock.patch.object(gamelist_xml, '_parse', wraps=gamelist_xml._parse) as parse:
            gamelist_xml.entry_for(self.games[1].executable)
            gamelist_xml.entry_for(self.games[1].executable)
            gamelist_xml.entry_for(self.games[0].executable)
            self.assertEqual(parse.call_count, 1)
            self.path.write_text('<gameList><game><path>./Beta.exe</path><name>Changed</name></game></gameList>', encoding='utf-8')
            self.assertEqual(gamelist_xml.entry_for(self.games[1].executable)['name'], 'Changed')
            self.assertEqual(parse.call_count, 2)

    # --- a scraped gamelist beside the source ROM (Batocera layout) -----------------------------------------------------------

    def batocera(self, rom='Sonic.zip'):
        roms = Path(self.temp.name) / 'roms' / 'megadrive'
        (roms / 'images').mkdir(parents=True)
        (roms / 'images' / 'Sonic-image.png').write_bytes(png((5, 6, 7)))
        (roms / 'gamelist.xml').write_text(
            '<?xml version="1.0"?><gameList><game><path>./sonic.ZIP</path><name>Sonic the Hedgehog</name>'
            '<desc>Fast.</desc><releasedate>19910623T000000</releasedate><developer>Sonic Team</developer>'
            '<publisher>Sega</publisher><genre>Platform</genre><players>1</players><image>./images/Sonic-image.png</image></game>'
            '<game><path>./Escape.zip</path><name>Escape</name><image>../../secret.png</image></game></gameList>', encoding='utf-8')
        (roms / 'Disc.m3u').write_text('#x\nsonic.zip\n', encoding='utf-8')
        return roms

    def test_scraped_gamelist_beside_source_rom_fills_card_and_cover_once(self):
        roms = self.batocera()
        game = Game(str(self.folder / 'Beta.exe'), 'md', 'c' * 64, 'Sonic', source=str(roms / 'Sonic.zip'))
        self.cards.from_rom_gamelist(game)
        record = self.cards.metadata(game, 'en')
        self.assertEqual((record['title'], record['description'], record['release'], record['developer'], record['publisher'],
                          record['genre'], record['players']),
                         ('Sonic the Hedgehog', 'Fast.', '1991-06-23', 'Sonic Team', 'Sega', 'Platform', '1'))
        self.assertIsNotNone(self.cards.cached_cover(game))
        self.assertEqual(self.cards.load(game)['languages'].keys(), {'en'})      # stored in the English record only
        (roms / 'images' / 'Sonic-image.png').unlink()          # the NAS goes away: the card keeps both
        (roms / 'gamelist.xml').unlink()
        self.assertEqual(self.cards.metadata(game, 'en')['developer'], 'Sonic Team')
        self.assertIsNotNone(self.cards.cached_cover(game))

    def test_scraped_gamelist_m3u_and_escape(self):
        roms = self.batocera()
        game = Game(str(self.folder / 'Beta.exe'), 'md', 'd' * 64, 'x', source=str(roms / 'Disc.m3u'))
        self.assertEqual(gamelist_xml.rom_entry(game)['name'], 'Sonic the Hedgehog')
        escape = Game(str(self.folder / 'Beta.exe'), 'md', 'e' * 64, 'x', source=str(roms / 'Escape.zip'))
        self.assertEqual(gamelist_xml.rom_entry(escape)['image'], '')
        self.assertEqual(gamelist_xml.rom_entry(Game('', 'md', 'f' * 64, 'x', source=str(roms / 'Nope.zip'))), {})
        gone = Game('', 'md', 'f' * 64, 'x', source=str(Path(self.temp.name) / 'offline' / 'A.zip'))
        self.assertEqual(gamelist_xml.rom_entry(gone), {})

    # --- review fixes -----------------------------------------------------------------------------------------------------

    def test_nothing_to_add_never_rewrites_and_a_write_keeps_the_file_shape(self):
        full = ("<?xml version='1.0'?>\r\n<!-- mine -->\r\n<gameList>\r\n\t<game>\r\n\t\t<path>./Alpha.exe</path>\r\n\t\t<name>A</name>\r\n"
                "\t\t<desc>d</desc>\r\n\t\t<releasedate>1</releasedate>\r\n\t\t<developer>d</developer>\r\n\t\t<publisher>p</publisher>\r\n"
                "\t\t<genre>g</genre>\r\n\t\t<players>1</players>\r\n\t\t<image>./a.png</image>\r\n\t</game>\r\n\t<game>\r\n\t\t<path>./Beta.exe</path>\r\n"
                "\t\t<name>B</name>\r\n\t</game>\r\n</gameList>\r\n")
        self.path.write_bytes(full.encode('utf-8'))
        self.assertEqual(self.write(), [])
        self.assertEqual(self.path.read_bytes(), full.encode('utf-8'))
        self.cards.save_metadata(self.games[1], 'en', dict(developer='New Dev'))
        self.assertEqual(self.write(), [str(self.folder)])
        data = self.path.read_bytes()
        self.assertTrue(data.startswith(b"<?xml version='1.0'?>\r\n<!-- mine -->\r\n<gameList>"))
        self.assertNotIn(b'\n', data.replace(b'\r\n', b''))
        self.assertIn(b'<developer>New Dev</developer>', data)

    def test_dtd_refused_in_any_encoding_and_never_rewritten(self):
        body = '<?xml version="1.0" encoding="UTF-16"?><!DOCTYPE g [<!ENTITY e "x">]><gameList><game><path>./Beta.exe</path></game></gameList>'
        self.path.write_bytes(body.encode('utf-16'))
        before = self.path.read_bytes()
        self.assertEqual(gamelist_xml.entry_for(self.games[1].executable), {})
        self.assertEqual(self.write(), [])
        self.assertEqual(self.path.read_bytes(), before)
        plain = '<?xml version="1.0"?><!DOCTYPE g SYSTEM "http://x/y.dtd"><gameList/>'
        self.path.write_text(plain, encoding='utf-8')
        self.assertEqual(self.write(), [])
        self.assertEqual(self.path.read_text(encoding='utf-8'), plain)

    def test_wall_lookups_never_reach_the_source_rom_folder(self):
        roms = self.batocera()
        game = Game(str(self.folder / 'Beta.exe'), 'md', 'c' * 64, 'Sonic', source=str(roms / 'Sonic.zip'))
        with mock.patch.object(gamelist_xml, 'rom_entry', side_effect=AssertionError('touched the ROM folder')):
            self.assertIsNone(self.cards.cached_cover(game))
            self.cards.metadata(game, 'en')
        # an unreachable folder is asked once
        gone = Game('', 'md', 'f' * 64, 'x', source=str(Path(self.temp.name) / 'offline' / 'A.zip'))
        self.assertEqual(gamelist_xml.rom_entry(gone), {})
        (Path(self.temp.name) / 'offline').mkdir()
        (Path(self.temp.name) / 'offline' / NAME_FILE).write_text('<gameList><game><path>./A.zip</path><name>A</name></game></gameList>')
        self.assertEqual(gamelist_xml.rom_entry(gone), {})

    def test_concurrent_writes_are_serialised(self):
        import threading
        threads = [threading.Thread(target=self.write) for _ in range(8)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        self.assertEqual(len(ET.parse(self.path).getroot().findall('game')), 2)
        self.assertEqual(list(self.folder.glob('*.tmp')), [])

    def test_names_match_by_casefold(self):
        (self.folder / 'Straße.exe').write_bytes(b'MZ')
        game = Game(str(self.folder / 'Straße.exe'), 'nes', '9' * 64, 'Strasse')
        self.path.write_text('<gameList><game><path>./STRASSE.EXE</path><name>Mine</name></game></gameList>', encoding='utf-8')
        gamelist_xml.write_games([game], self.cards, names={})
        entries = ET.parse(self.path).getroot().findall('game')
        self.assertEqual([e.findtext('name') for e in entries], ['Mine'])
        self.assertEqual(gamelist_xml.entry_for(game.executable)['name'], 'Mine')


NAME_FILE = 'gamelist.xml'

class CoverLink(unittest.TestCase):
    """`<image>`: the relative path of our cover, for Batocera's and RetroBat's EmulationStation."""

    setUp, write, games_by_path = GamelistTests.setUp, GamelistTests.write, GamelistTests.games_by_path
    LINK = './../../install/Export/Artwork/nes/covers/Alpha.png'

    def image(self, name='Alpha'):
        return self.games_by_path()[f'./{name}.exe'].findtext('image')

    def gamelist(self, inside):
        self.path.write_text(f'<?xml version="1.0"?>\n<gameList>\n\t<game>\n\t\t<path>./Alpha.exe</path>\n\t\t{inside}\n\t</game>\n'
                             '</gameList>\n', encoding='utf-8')

    def test_the_link_is_what_emulationstation_resolves(self):
        self.write()
        link = self.image()
        self.assertEqual(link, self.LINK)
        self.assertTrue(link.startswith('./..'))        # FileSystemUtil.cpp, resolveRelativePath: only that form leaves a folder
        self.assertEqual(Path(os.path.normpath(self.folder / link)), self.media / 'Alpha.png')

    def test_an_existing_gamelist_gets_it_at_the_next_write(self):
        self.gamelist('<name>Mine</name>')
        self.assertTrue(self.write())
        self.assertEqual(self.image(), self.LINK)
        self.assertFalse(self.write())          # and nothing changes after

    def test_the_players_picture_link_is_never_changed(self):
        for theirs in ('<image>./images/alpha.png</image>', '<image>~/scraped/alpha.png</image>'):
            self.gamelist(theirs)
            self.write()
            self.assertEqual(self.image(), theirs[7:-8])
        gamelist_xml.take_back([self.games[0].executable])
        self.assertEqual(self.image(), '~/scraped/alpha.png')

    def test_a_link_of_ours_that_the_player_changed_is_theirs(self):
        self.write()
        self.path.write_text(self.path.read_text(encoding='utf-8').replace(self.LINK, './mine.png'), encoding='utf-8')
        self.write()
        self.assertEqual(self.image(), './mine.png')
        self.cards.remove_cover(self.games[0])
        self.write()
        self.assertEqual(self.image(), './mine.png')

    def test_a_link_changed_since_the_last_write_survives_a_removal(self):
        self.write()
        self.path.write_text(self.path.read_text(encoding='utf-8').replace(self.LINK, './mine.png'), encoding='utf-8')
        gamelist_xml.take_back([self.games[0].executable])
        self.assertEqual(self.image(), './mine.png')

    def test_games_folder_on_another_disk_has_no_link(self):
        self.write()
        with mock.patch('retrorecomp.gamelist_xml.os.path.relpath', side_effect=ValueError('another drive')):
            self.assertTrue(self.write())
        self.assertIsNone(self.image())                 # ours goes: it no longer leads there
        self.assertTrue((self.media / 'Alpha.png').is_file())

    def profile(self, folder):
        return mock.patch.object(Path, 'home', return_value=folder)

    def test_the_players_name_never_lands_in_the_gamelist(self):
        self.write()
        program = self.media.parents[3]          # <profile>/Export/Artwork/nes/covers: the program under the profile
        with self.profile(program):
            self.assertTrue(self.write())       # the games are outside it: our old link goes
        self.assertIsNone(self.image())
        self.assertTrue((self.media / 'Alpha.png').is_file())
        self.assertNotIn(program.name, self.path.read_text(encoding='utf-8'))
        with self.profile(program.parent):      # both under the profile: its name is not on the way
            self.write()
        self.assertEqual(self.image(), self.LINK)
        with self.profile(self.folder.parent):  # only the games under it: the way up names nothing
            self.write()
        self.assertEqual(self.image(), self.LINK)

    def test_the_players_name_on_each_systems_own_paths(self):
        if os.name == 'nt':
            profile, outside = Path('C:/', 'Users', 'Jo'), Path('C:/Games')
        else:
            profile, outside = Path('/home/jo'), Path('/srv/games')
        program = profile / 'Programs' / 'Retro-Recomp'
        picture = program / 'Artwork' / 'nes' / 'covers' / 'Alpha.png'
        with self.profile(profile):
            self.assertIsNone(gamelist_xml._link_to(outside / 'nes', picture))
            self.assertEqual(gamelist_xml._link_to(program / 'Games' / 'nes', picture), './../../Artwork/nes/covers/Alpha.png')
            self.assertEqual(gamelist_xml._link_to(profile / 'Games' / 'nes', picture),
                             './../../Programs/Retro-Recomp/Artwork/nes/covers/Alpha.png')
            beside = outside / 'Retro-Recomp' / 'Artwork' / 'nes' / 'covers' / 'Alpha.png'
            self.assertNotIn(profile.name, gamelist_xml._link_to(profile / 'Games' / 'nes', beside))      # the way up names nothing

    def test_box_art_removed_takes_link_and_picture_and_restore_brings_them_back(self):
        self.write()
        self.cards.remove_cover(self.games[0])
        gamelist_xml.take_back([self.games[0].executable])
        self.assertIsNone(self.image())
        self.assertFalse((self.media / 'Alpha.png').exists())
        self.assertFalse((self.media.parents[1]).exists())          # no empty folder stays
        self.cards.restore_cover(self.games[0])
        self.write()
        self.assertEqual(self.image(), self.LINK)
        self.assertTrue((self.media / 'Alpha.png').is_file())

    def test_box_art_removed_is_also_seen_by_the_next_write(self):
        self.write()
        self.cards.remove_cover(self.games[0])
        self.assertTrue(self.write())
        self.assertIsNone(self.image())
        self.assertFalse((self.media / 'Alpha.png').exists())

    def test_a_deleted_game(self):
        self.write()
        Path(self.games[0].executable).unlink()
        gamelist_xml.take_back([self.games[0].executable])
        self.assertIsNone(self.image())
        self.assertFalse((self.media / 'Alpha.png').exists())
        self.assertEqual(self.games_by_path()['./Alpha.exe'].findtext('name'), 'Alpha Quest')     # the rest of the entry stays

    def test_a_renamed_executable(self):
        self.write()
        alpha = self.games[0]
        Path(alpha.executable).rename(self.folder / 'Omega.exe')
        self.games[0] = Game(str(self.folder / 'Omega.exe'), 'nes', alpha.identity, alpha.title)
        self.write()
        self.assertIsNone(self.image('Alpha'))
        self.assertEqual(self.image('Omega'), './../../install/Export/Artwork/nes/covers/Omega.png')
        self.assertEqual([path.name for path in self.media.iterdir()], ['Omega.png'])

    def test_a_picture_the_player_put_in_artwork_stays(self):
        self.write()
        (self.media / 'Alpha.png').write_bytes(png((1, 2, 3)))
        gamelist_xml.take_back([self.games[0].executable])
        self.assertTrue((self.media / 'Alpha.png').is_file())
        self.assertIsNone(self.image())

    def test_a_gamelist_that_cannot_be_written_keeps_our_link_known(self):
        self.write()
        with mock.patch.object(gamelist_xml, '_save', side_effect=PermissionError('held')):
            gamelist_xml.take_back([self.games[0].executable])
        self.assertEqual(self.image(), self.LINK)
        self.cards.remove_cover(self.games[0])
        self.write()
        self.assertIsNone(self.image())

    def test_an_unreadable_gamelist_keeps_our_link_known(self):
        self.write()
        good = self.path.read_bytes()
        self.path.write_bytes(b'<gameList><game>')
        gamelist_xml.take_back([self.games[0].executable])
        self.path.write_bytes(good)
        self.cards.remove_cover(self.games[0])
        self.write()
        self.assertIsNone(self.image())

    def test_our_reader_takes_our_link_and_no_other_path_out(self):
        self.write()
        exe = self.games[0].executable
        self.assertEqual(Path(gamelist_xml.entry_for(exe)['image']), (self.media / 'Alpha.png').resolve())
        outside = self.folder.parent / 'outside.png'
        outside.write_bytes(png())
        for value in ('./../outside.png', '../outside.png', self.LINK.replace('covers/Alpha.png', '../../../datas/x.png')):
            self.gamelist(f'<image>{value}</image>')
            self.assertEqual(gamelist_xml.entry_for(exe)['image'], '', value)

    def test_deleting_and_removing_box_art_in_the_window_take_back(self):
        import ast
        source = ast.parse((Path(__file__).resolve().parents[1] / 'retrorecomp' / 'ui_bridge_games.py').read_text(encoding='utf-8'))
        functions = {node.name: node for node in ast.walk(source) if isinstance(node, ast.FunctionDef)}
        for name in ('op_delete', 'op_cover_remove'):
            self.assertEqual(sum(getattr(node, 'attr', '') == 'take_back_pictures' for node in ast.walk(functions[name])), 1, name)


class OldMediaMove(unittest.TestCase):
    """The covers 1.20.0 put in <games folder>/media move to the program's Artwork folder (1.21), ours only."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.program = installation(self, self.root)
        self.games = self.root / 'Games'
        self.new = self.program / 'Artwork' / 'nes' / 'covers'
        self.folder, self.old = self.machine(self.games, {'Alpha.png': b'alpha', 'Beta.png': b'beta'})

    def machine(self, games, ours):
        """A machine folder as 1.20.0 left it: the covers beside the machine folders, their hashes in its datas."""
        folder, old = games / 'nes', games / 'media' / 'nes' / 'covers'
        (folder / 'datas').mkdir(parents=True)
        old.mkdir(parents=True)
        for name, data in ours.items():
            (old / name).write_bytes(data)
        record = {name: hashlib.sha256(data).hexdigest() for name, data in ours.items()}
        (folder / 'datas' / 'gamelist-images.json').write_text(json.dumps(record), encoding='utf-8')
        return folder, old

    def move(self):
        gamelist_xml.move_old_media([self.games])

    def held(self, folder):
        return {path.name: path.read_bytes() for path in folder.iterdir()}

    def test_ours_move_and_empty_folders_go(self):
        self.move()
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})
        self.assertFalse((self.games / 'media').exists())
        self.move()                                                     # once moved, nothing more happens
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})

    def test_players_pictures_stay_where_they_are(self):
        (self.old / 'Beta.png').write_bytes(b'changed by the player')
        (self.old / 'Mine.png').write_bytes(b'mine')
        (self.games / 'media' / 'snes').mkdir()
        self.move()
        self.assertEqual(self.held(self.old), {'Beta.png': b'changed by the player', 'Mine.png': b'mine'})
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha'})
        self.assertTrue((self.games / 'media' / 'snes').is_dir())

    def test_interrupted_after_the_copy(self):
        self.new.mkdir(parents=True)
        (self.new / 'Alpha.png').write_bytes(b'alpha')
        self.move()
        self.assertFalse((self.games / 'media').exists())
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})

    def test_same_disk_renames_and_writes_nothing(self):
        with mock.patch.object(gamelist_xml, '_atomic', side_effect=AssertionError('written again')):
            self.move()
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})
        self.assertFalse((self.games / 'media').exists())

    def test_another_disk_copies_then_removes(self):
        replace = os.replace

        def across(source, target):
            if Path(source).parent == self.old:
                raise OSError(errno.EXDEV, 'another disk')
            replace(source, target)
        with mock.patch('retrorecomp.gamelist_xml.os.replace', across):
            self.move()
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})
        self.assertFalse((self.games / 'media').exists())

    def test_file_in_use_is_tried_again(self):
        replace = os.replace

        def held(source, target):
            if Path(source).parent == self.old:
                raise PermissionError('held')
            replace(source, target)
        with mock.patch('retrorecomp.gamelist_xml.os.replace', held), \
                mock.patch.object(Path, 'unlink', side_effect=PermissionError('held')):
            self.move()
        self.assertEqual(self.held(self.old), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})
        self.move()
        self.assertFalse((self.games / 'media').exists())
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})

    def test_failed_copy_loses_nothing(self):
        with mock.patch('retrorecomp.gamelist_xml.os.replace', side_effect=OSError('full')):
            self.move()
        self.assertEqual(self.held(self.old), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})
        self.assertFalse((self.program / 'Artwork').exists())        # no empty kind folder left behind

    def test_games_folder_away_then_back(self):
        away = self.root / 'away'
        self.games.rename(away)
        gamelist_xml.move_old_media([self.games], [self.folder])
        away.rename(self.games)
        self.move()
        self.assertEqual(self.held(self.new), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})

    def test_two_games_folders_keep_the_first_picture(self):
        other_games = self.root / 'Elsewhere'
        other, other_old = self.machine(other_games, {'Alpha.png': b'another alpha'})
        self.move()
        gamelist_xml.move_old_media([other_games])
        self.assertEqual((self.new / 'Alpha.png').read_bytes(), b'alpha')
        self.assertEqual((other_old / 'Alpha.png').read_bytes(), b'another alpha')      # not lost, not overwriting
        card = self.root / 'card.png'
        card.write_bytes(b'a newer alpha of the other folder')
        gamelist_xml._copy_cover(other, 'Alpha', card, gamelist_xml._our_covers(other))
        self.assertEqual((self.new / 'Alpha.png').read_bytes(), b'alpha')

    def test_other_folders_of_the_library_move_too(self):
        hacks, old = self.machine(self.games / 'Hacks', {'Gamma.png': b'gamma'})
        gamelist_xml.move_old_media([self.games], [hacks])
        self.assertEqual((self.new / 'Gamma.png').read_bytes(), b'gamma')
        self.assertFalse(old.exists())

    def test_games_folder_that_is_the_program_folder(self):
        folder, old = self.machine(self.program, {'Gamma.png': b'gamma'})
        gamelist_xml.move_old_media([self.program])
        self.assertEqual((self.new / 'Gamma.png').read_bytes(), b'gamma')
        self.assertFalse((self.program / 'media').exists())

    def link(self, target, link):
        try:
            if os.name == 'nt':
                import _winapi
                _winapi.CreateJunction(str(target), str(link))
            else:
                os.symlink(target, link, target_is_directory=True)
        except OSError as error:
            self.skipTest(f'no link here: {error}')

    def test_artwork_linked_to_the_old_media_deletes_nothing(self):
        self.program.mkdir(parents=True)
        self.link(self.games / 'media', self.program / 'Artwork')
        self.move()
        self.assertEqual(self.held(self.old), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})

    def test_redirected_data_folder_moves_nothing(self):
        os.environ[paths.DATA_DIRECTORY_VARIABLE] = str(self.root / 'scratch')
        self.assertEqual(paths.artwork_directory(), self.root / 'scratch' / 'Artwork')
        self.move()
        self.assertEqual(self.held(self.old), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})
        self.assertFalse((self.root / 'scratch').exists())

    def test_linked_media_folder_is_left_alone(self):
        target = self.root / 'theirs'
        (self.games / 'media').rename(target)
        self.link(target, self.games / 'media')
        self.move()
        self.assertEqual(self.held(target / 'nes' / 'covers'), {'Alpha.png': b'alpha', 'Beta.png': b'beta'})

    def test_record_never_reaches_outside(self):
        outside = self.games / 'media' / 'outside.png'
        outside.write_bytes(b'x')
        record = {'../../outside.png': hashlib.sha256(b'x').hexdigest()}
        (self.folder / 'datas' / 'gamelist-images.json').write_text(json.dumps(record), encoding='utf-8')
        self.move()
        self.assertTrue(outside.is_file())

    def test_a_write_moves_first_then_updates_our_picture(self):
        (self.folder / 'Alpha.exe').write_bytes(b'MZ')
        game = Game(str(self.folder / 'Alpha.exe'), 'nes', 'a' * 64, 'Alpha')
        cards = Cards(self.root / 'data')
        cards.set_cover(game, png())
        gamelist_xml.write_games([game], cards, names={})
        self.assertEqual((self.new / 'Alpha.png').read_bytes(), (cards.folder(game) / 'cover.png').read_bytes())
        self.assertEqual((self.new / 'Beta.png').read_bytes(), b'beta')
        self.assertFalse((self.games / 'media').exists())

    def test_the_window_asks_once_in_a_worker(self):
        import ast
        from retrorecomp.ui_bridge import Bridge
        source = ast.parse((Path(__file__).resolve().parents[1] / 'retrorecomp' / 'ui_bridge.py').read_text(encoding='utf-8'))
        start = next(node for node in ast.walk(source) if isinstance(node, ast.FunctionDef) and node.name == 'op_start_roms')
        self.assertEqual(sum(getattr(node, 'attr', '') == 'move_media_at_start' for node in ast.walk(start)), 1)
        seen, done = [], threading.Event()

        def move(roots, folders=()):
            seen.append((roots, folders, threading.current_thread().daemon))
            done.set()
        games = {name: Game(str(self.folder / name), 'nes', name[0] * 64, name) for name in ('a.exe', 'b.exe')}
        inventory = types.SimpleNamespace(games=games, lock=threading.Lock())
        window = types.SimpleNamespace(saved={'output': str(self.games), 'custom_output': True}, compiled_inventory=inventory)
        with mock.patch.object(gamelist_xml, 'move_old_media', move):
            Bridge.move_media_at_start(window)
            Bridge.move_media_at_start(window)
            self.assertTrue(done.wait(10))
        self.assertEqual(len(seen), 1)
        roots, folders, daemon = seen[0]
        self.assertEqual(roots, [self.games, self.program / 'Games'])
        self.assertEqual(folders, [self.folder])
        self.assertTrue(daemon)

if __name__ == '__main__':
    unittest.main()
