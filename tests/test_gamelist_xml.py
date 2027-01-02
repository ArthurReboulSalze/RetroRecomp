"""EmulationStation gamelist.xml: written and merged beside the games, read for the card (retrorecomp/gamelist_xml.py)."""
import errno
import hashlib
from io import BytesIO
import json
import os
import re
import shutil
from pathlib import Path
import tempfile
import time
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


class SharedPictures(unittest.TestCase):
    """One picture, several games: the review's findings M1 to M3 and S1 to S6."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        program = installation(self, self.root)
        self.artwork = program / 'Artwork'
        self.cards = Cards(self.root / 'data')
        self.one, self.two = self.root / 'One' / 'nes', self.root / 'Two' / 'nes'

    def game(self, folder, name, ident, colour=None):
        folder.mkdir(parents=True, exist_ok=True)
        (folder / name).write_bytes(b'MZ')
        game = Game(str(folder / name), 'nes', ident * 64, name.removesuffix('.exe'))
        if colour:
            self.cards.set_cover(game, png(colour))
        return game

    def write(self, *games):
        return gamelist_xml.write_games(games, self.cards, names={})

    def link(self, game):
        """(what the entry names, whether that leads to a file)."""
        folder, name = Path(game.executable).parent, Path(game.executable).name
        for entry in ET.parse(folder / 'gamelist.xml').getroot().findall('game'):
            if entry.findtext('path') == f'./{name}':
                image = entry.findtext('image')
                return image, bool(image) and Path(os.path.normpath(folder / image)).is_file()
        return None, False

    def covers(self, machine='nes'):
        folder = self.artwork / machine / 'covers'
        return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []

    def delete(self, game):
        Path(game.executable).unlink()
        gamelist_xml.take_back([game.executable])

    def both(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        b = self.game(self.two, 'Alpha.exe', 'a')
        self.write(a)
        self.write(b)
        return a, b

    # M1
    def test_a_game_deleted_in_one_folder_leaves_the_other_its_cover(self):
        a, b = self.both()
        self.delete(a)
        self.assertTrue(self.link(b)[1])
        self.delete(b)
        self.assertEqual(self.covers(), [])             # the last one takes it

    def test_a_rename_or_a_removal_in_one_folder_leaves_the_other_its_cover(self):
        a, b = self.both()
        Path(a.executable).rename(self.one / 'Renamed.exe')
        renamed = Game(str(self.one / 'Renamed.exe'), 'nes', a.identity, 'Renamed')
        self.write(renamed)
        self.assertTrue(self.link(b)[1])
        self.assertTrue(self.link(renamed)[1])
        self.cards.remove_cover(b)
        gamelist_xml.take_back([renamed.executable])    # only this folder was asked
        self.assertTrue(self.link(b)[1])
        self.write(b)
        self.assertEqual((self.link(b)[0], self.covers()), (None, []))

    def test_a_game_deleted_by_hand_no_longer_holds_the_picture(self):
        a, b = self.both()
        Path(a.executable).unlink()                     # in the file manager: nothing was told
        self.delete(b)
        self.assertEqual(self.covers(), [])

    def test_a_changed_cover_reaches_the_shared_picture_and_both_stay_ours(self):
        a, b = self.both()
        self.cards.set_cover(a, png((99, 0, 0)))
        self.write(a)
        self.assertEqual((self.artwork / 'nes' / 'covers' / 'Alpha.png').read_bytes(), (self.cards.folder(a) / 'cover.png').read_bytes())
        self.cards.set_cover(b, png((0, 99, 0)))
        self.write(b)                                   # the other folder still knows it as ours
        self.assertEqual((self.artwork / 'nes' / 'covers' / 'Alpha.png').read_bytes(), (self.cards.folder(b) / 'cover.png').read_bytes())

    # M2
    def test_a_name_with_a_dot_keeps_it(self):
        two = self.game(self.one, 'Super Mario Bros. 2', '2', (0, 255, 0))       # a Linux game has no suffix
        three = self.game(self.one, 'Super Mario Bros. 3', '3', (0, 0, 255))
        self.write(two, three)
        self.assertEqual(self.covers(), ['Super Mario Bros. 2.png', 'Super Mario Bros. 3.png'])
        self.delete(two)
        self.assertEqual(self.covers(), ['Super Mario Bros. 3.png'])
        self.assertTrue(self.link(three)[1])
        self.assertEqual(gamelist_xml._cover_path(self.one, 'Dr. Mario.EXE').name, 'Dr. Mario.png')

    def test_the_wrong_name_1_20_0_gave_on_linux_goes_at_the_next_write(self):
        three = self.game(self.one, 'Super Mario Bros. 3', '3', (0, 0, 255))
        (self.one / 'datas').mkdir()
        old = self.one.parent / 'media' / 'nes' / 'covers'
        old.mkdir(parents=True)
        (old / 'Super Mario Bros.png').write_bytes(b'wrongly named')
        (self.one / 'datas' / 'gamelist-images.json').write_text(
            json.dumps({'Super Mario Bros.png': hashlib.sha256(b'wrongly named').hexdigest()}), encoding='utf-8')
        self.write(three)
        self.assertEqual(self.covers(), ['Super Mario Bros. 3.png'])

    # M3
    def test_artwork_that_cannot_be_written_never_stops_the_gamelist(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.artwork.parent.mkdir(parents=True, exist_ok=True)
        self.artwork.write_bytes(b'a file where the folder goes')
        self.assertEqual(self.write(a), [str(self.one)])
        self.assertEqual(self.link(a), (None, False))

    def test_a_picture_held_by_another_program_never_stops_the_gamelist(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        self.cards.set_cover(a, png((9, 9, 9)))
        b = self.game(self.one, 'Beta.exe', 'b', (4, 5, 6))
        real = gamelist_xml._atomic

        def held(path, data):
            if path.name == 'Alpha.png':
                raise PermissionError('held')
            real(path, data)
        with mock.patch.object(gamelist_xml, '_atomic', held):
            self.write(a, b)
        self.assertTrue(self.link(a)[1])                # the picture written earlier still stands
        self.assertTrue(self.link(b)[1])

    # S1
    def test_a_held_gamelist_keeps_picture_and_link(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        self.cards.remove_cover(a)
        with mock.patch.object(gamelist_xml, '_save', side_effect=PermissionError('held')):
            gamelist_xml.take_back([a.executable])
        self.assertTrue(self.link(a)[1])                # nothing leads nowhere
        with mock.patch.object(gamelist_xml, '_save', side_effect=PermissionError('held')):
            self.write(a)
        self.assertTrue(self.link(a)[1])                # nor after a write that could not save
        self.write(a)
        self.assertEqual((self.link(a)[0], self.covers()), (None, []))

    def test_a_link_of_ours_whose_picture_is_gone_goes(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        b = self.game(self.one, 'Beta.exe', 'b', (4, 5, 6))
        self.write(a, b)
        (self.artwork / 'nes' / 'covers' / 'Alpha.png').unlink()
        (self.cards.folder(a) / 'cover.png').unlink()
        self.write(b)
        self.assertEqual(self.link(a), (None, False))

    # S2
    def test_pictures_without_a_link_are_cleaned_too(self):
        with mock.patch('retrorecomp.gamelist_xml.os.path.relpath', side_effect=ValueError('another drive')):
            old = self.game(self.one, 'Old.exe', 'c', (9, 9, 9))
            self.write(old)
            Path(old.executable).rename(self.one / 'New.exe')
            new = Game(str(self.one / 'New.exe'), 'nes', old.identity, 'New')
            self.write(new)
        self.assertEqual(self.covers(), ['New.png'])

    # S3
    def test_records_are_written_only_when_they_change(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        written = []
        real = gamelist_xml._atomic
        with mock.patch.object(gamelist_xml, '_atomic', lambda path, data: (written.append(path.name), real(path, data))):
            self.write(a)
            first = sorted(written)
            written.clear()
            self.write(a)
        self.assertEqual(first, ['Alpha.png', 'gamelist-links.json', 'gamelist.xml', 'nes.json'])    # one write a record
        self.assertEqual(written, [])

    # S5
    def test_a_game_without_a_cover_is_not_given_anothers(self):
        main = self.game(self.one, 'Sonic.exe', 'e', (7, 7, 7))
        hack = self.game(self.one.parent / 'Hacks' / 'nes', 'Sonic.exe', 'f')
        self.write(main)
        self.write(hack)
        self.assertEqual(self.link(hack), (None, False))
        self.assertIsNone(gamelist_xml.cover_bytes(hack.executable))
        self.cards.set_cover(hack, png((8, 8, 8)))      # its own cover: the name is taken, the first one keeps it
        self.write(hack)
        self.assertEqual(self.link(hack), (None, False))
        self.assertTrue(self.link(main)[1])

    def test_the_players_own_picture_is_still_named(self):
        hack = self.game(self.one, 'Sonic.exe', 'f')
        (self.artwork / 'nes' / 'covers').mkdir(parents=True)
        (self.artwork / 'nes' / 'covers' / 'Sonic.png').write_bytes(png((3, 2, 1)))
        self.write(hack)
        self.assertTrue(self.link(hack)[1])

    # S4, S6
    def test_the_window_takes_back_in_a_worker_and_tells_which_games_went(self):
        import threading
        from retrorecomp import game_removal, ui_bridge_games
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)

        class Window(ui_bridge_games.GamesServices):
            compiled_inventory = mock.Mock()
            channel = mock.Mock()
            log = mock.Mock()
        window = Window.__new__(Window)
        window.delete_plans = [mock.Mock(game=a)]
        Path(a.executable).unlink()
        held, release = threading.Event(), threading.Event()

        def long_write():
            with gamelist_xml._write_lock:
                held.set()
                release.wait(10)
        writer = threading.Thread(target=long_write)
        writer.start()
        held.wait(5)
        with mock.patch.object(game_removal, 'delete'):
            started = time.monotonic()
            self.assertEqual(window.op_delete(), {'done': 1, 'errors': []})
            waited = time.monotonic() - started
        release.set()
        writer.join()
        self.assertLess(waited, 5)          # it answered without waiting for the write
        for thread in threading.enumerate():
            if thread.name == 'retro-recomp-take-back':
                thread.join(10)
        self.assertEqual((self.link(a), self.covers()), ((None, False), []))

    # S6
    def test_the_link_is_recorded_before_the_gamelist_is_written(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        seen = []

        def stop(*_):
            seen.append(json.loads((self.one / 'datas' / 'gamelist-links.json').read_text(encoding='utf-8')))
            seen.append(json.loads((gamelist_xml.data_directory() / 'artwork-users' / 'nes.json').read_text(encoding='utf-8')))
            raise OSError('stopped')
        with mock.patch.object(gamelist_xml, '_save', stop):
            self.write(a)
        self.assertIn('Alpha.exe', seen[0])
        self.assertIn(gamelist_xml._fold('Alpha.png'), seen[1]['pictures'])

    # small 1
    @unittest.skipUnless(os.name == 'nt', 'one file under two spellings')
    def test_a_rename_in_case_only_then_delete(self):
        k = self.game(self.one, 'Zelda.exe', 'd', (5, 5, 5))
        self.write(k)
        Path(k.executable).rename(self.one / 'ZELDA.exe')
        upper = Game(str(self.one / 'ZELDA.exe'), 'nes', k.identity, 'ZELDA')
        self.write(upper)
        self.delete(upper)
        self.assertEqual(self.covers(), [])
        self.assertNotIn('<image>', (self.one / 'gamelist.xml').read_text(encoding='utf-8'))


class RecordsAndMoves(unittest.TestCase):
    """The review's second pass: the users record (P1), a link that cannot be recorded (P2), moved pictures (P3)."""

    setUp, game, write, link, covers, delete = (SharedPictures.setUp, SharedPictures.game, SharedPictures.write,
                                                SharedPictures.link, SharedPictures.covers, SharedPictures.delete)

    def users(self):
        return self.root / 'install' / 'Export' / 'datas' / 'artwork-users' / 'nes.json'

    # P1
    def test_the_users_record_is_versioned(self):
        self.write(self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3)))
        self.assertEqual(json.loads(self.users().read_text(encoding='utf-8'))['schema'], 1)

    def test_a_damaged_record_never_stops_a_write_nor_deletes(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        damaged = ['not json', '[1, 2]', '[' * 100000, '{"schema": 1}', '{"schema": "1", "folders": [], "pictures": {}}',
                   '{"schema": 1, "folders": {}, "pictures": {}}', '{"schema": 1, "folders": [], "pictures": []}',
                   '{"schema": 1, "folders": [], "pictures": {"alpha.png": ["x", {"0": "g"}]}}',
                   '{"schema": 1, "folders": ["f"], "pictures": {"alpha.png": {"sha": "x"}}}',
                   '{"schema": 1, "folders": [7], "pictures": {}}', '{"schema": 1, "folders": ["f"], "pictures": {"../x.png": ["y", {}]}}',
                   '{"schema": 1, "folders": ["f"], "pictures": {"alpha.png": ["x", {"one": "g"}]}}']
        for text in damaged:
            self.users().write_text(text, encoding='utf-8')
            b = self.game(self.one, 'Beta.exe', 'b', (4, 5, 6))
            self.write(a, b)
            self.assertTrue(self.link(b)[1], text[:60])
            self.assertEqual(json.loads(self.users().read_text(encoding='utf-8'))['schema'], 1, text[:60])
            self.delete(b)
            self.assertTrue((self.artwork / 'nes' / 'covers' / 'Alpha.png').is_file(), text[:60])

    def test_a_later_version_is_left_as_it_is_and_no_picture_is_touched(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        later = '{"schema": 2, "anything": 1}'
        self.users().write_text(later, encoding='utf-8')
        picture = self.artwork / 'nes' / 'covers' / 'Alpha.png'
        before = picture.read_bytes()
        (self.one / 'datas' / 'gamelist-images.json').write_text(        # even one 1.20.0 recorded as ours
            json.dumps({'Alpha.png': hashlib.sha256(before).hexdigest()}), encoding='utf-8')
        self.cards.set_cover(a, png((9, 9, 9)))
        b = self.game(self.one, 'Beta.exe', 'b', (4, 5, 6))
        self.assertEqual(self.write(a, b), [str(self.one)])         # the gamelist is written all the same
        self.assertEqual((picture.read_bytes(), self.covers()), (before, ['Alpha.png']))
        self.delete(a)
        self.assertTrue(picture.is_file())
        self.assertEqual(self.users().read_text(encoding='utf-8'), later)

    def test_a_record_held_for_a_moment_is_not_written_over(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        good = self.users().read_bytes()
        real = Path.read_text

        def held(path, *args, **kwargs):
            if path == self.users():
                raise PermissionError('held')
            return real(path, *args, **kwargs)
        with mock.patch.object(Path, 'read_text', held):
            self.delete(a)
        self.assertEqual((self.covers(), self.users().read_bytes()), (['Alpha.png'], good))

    # P2
    def test_a_link_that_cannot_be_recorded_is_not_written(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        real = gamelist_xml._atomic

        def held(path, data):
            if path.name == 'gamelist-links.json':
                raise PermissionError('held')
            real(path, data)
        with mock.patch.object(gamelist_xml, '_atomic', held):
            self.assertEqual(self.write(a), [str(self.one)])        # the rest of the entry is written
        self.assertEqual(self.link(a), (None, False))
        self.write(a)
        self.assertTrue(self.link(a)[1])
        self.delete(a)
        self.assertEqual(self.link(a), (None, False))

    def test_links_that_cannot_be_read_are_neither_lost_nor_left_broken(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        record = self.one / 'datas' / 'gamelist-links.json'
        good, real = record.read_bytes(), Path.read_text

        def held(path, *args, **kwargs):
            if path == record:
                raise PermissionError('held')
            return real(path, *args, **kwargs)
        with mock.patch.object(Path, 'read_text', held):
            b = self.game(self.one, 'Beta.exe', 'b', (4, 5, 6))
            self.write(a, b)
            self.assertEqual(self.link(b), (None, False))       # no new link
            self.delete(a)
            self.write(b)                                       # it sees the game gone, and waits too
        self.assertEqual(record.read_bytes(), good)
        self.assertTrue(self.link(a)[1])                        # picture and link both stay, for the next write
        self.write(b)
        self.assertEqual((self.link(a)[0], self.covers()), (None, ['Beta.png']))

    # P3
    def moved(self, games, colour=(1, 2, 3), name='Sonic'):
        """A machine folder as 1.20.0 left it, with its game and cover, moved by the start of 1.21."""
        game = self.game(games / 'nes', f'{name}.exe', 'e', colour)
        old = games / 'media' / 'nes' / 'covers'
        old.mkdir(parents=True)
        data = (self.cards.folder(game) / 'cover.png').read_bytes()
        (old / f'{name}.png').write_bytes(data)
        (games / 'nes' / 'datas').mkdir()
        (games / 'nes' / 'datas' / 'gamelist-images.json').write_text(
            json.dumps({f'{name}.png': hashlib.sha256(data).hexdigest()}), encoding='utf-8')
        gamelist_xml.move_old_media([games])
        return game

    def test_a_hack_written_first_does_not_take_a_moved_cover(self):
        games = self.root / 'One'
        main = self.moved(games)
        hack = self.game(games / 'Hacks' / 'nes', 'Sonic.exe', 'f')
        self.write(hack)
        self.assertEqual(self.link(hack), (None, False))
        self.cards.set_cover(hack, png((8, 8, 8)))
        self.write(hack)
        self.assertEqual(self.link(hack), (None, False))
        self.write(main)
        self.assertTrue(self.link(main)[1])
        self.cards.set_cover(main, png((200, 2, 2)))                # known now: it can change its cover
        self.write(main)
        self.assertEqual((self.artwork / 'nes' / 'covers' / 'Sonic.png').read_bytes(),
                         (self.cards.folder(main) / 'cover.png').read_bytes())

    def test_one_of_two_folders_deleted_before_either_is_written(self):
        first = self.moved(self.root / 'One')
        second = self.moved(self.root / 'Two')
        self.delete(first)
        self.assertEqual(self.covers(), ['Sonic.png'])
        self.write(second)
        self.assertTrue(self.link(second)[1])

    # one listing a folder in place of a check a game
    def test_a_covers_folder_that_cannot_be_listed_keeps_the_links(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        real = os.scandir

        def held(path):
            if Path(path) == self.artwork / 'nes' / 'covers':
                raise PermissionError('held')
            return real(path)
        with mock.patch.object(gamelist_xml.os, 'scandir', held):
            b = self.game(self.one, 'Beta.exe', 'b', (4, 5, 6))
            self.write(a, b)
        self.assertTrue(self.link(a)[1] and self.link(b)[1])

    def test_artwork_that_is_a_file_after_a_link_still_writes_the_gamelist(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        self.write(a)
        shutil.rmtree(self.artwork)
        self.artwork.write_bytes(b'not a folder')
        self.assertEqual(self.write(a), [str(self.one)])
        self.assertEqual(self.link(a), (None, False))

    # the first pass's unseen guard
    def test_a_folder_that_is_away_still_uses_the_picture(self):
        a = self.game(self.one, 'Alpha.exe', 'a', (1, 2, 3))
        b = self.game(self.two, 'Alpha.exe', 'a')
        self.write(a)
        self.write(b)
        self.two.parent.rename(self.root / 'unplugged')
        self.delete(a)
        self.assertEqual(self.covers(), ['Alpha.png'])


class OldMediaMove(unittest.TestCase):
    """The covers 1.20.0 put in <games folder>/media move to the program's Artwork folder (1.21), ours only."""

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name).resolve()       # a CI runner's temp folder may come under its short name (RUNNER~1)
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
        real = gamelist_xml._atomic

        def no_picture(path, data):
            self.assertNotEqual(path.suffix, '.png', 'written again')
            real(path, data)
        with mock.patch.object(gamelist_xml, '_atomic', no_picture):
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
        (self.folder / 'Alpha.exe').write_bytes(b'MZ')
        other, other_old = self.machine(other_games, {'Alpha.png': b'another alpha'})
        self.move()
        gamelist_xml.move_old_media([other_games])
        self.assertEqual((self.new / 'Alpha.png').read_bytes(), b'alpha')
        self.assertEqual((other_old / 'Alpha.png').read_bytes(), b'another alpha')      # not lost, not overwriting
        card = self.root / 'card.png'
        card.write_bytes(b'a newer alpha of the other folder')
        gamelist_xml._copy_cover(other, 'Alpha.exe', 'nes/b', card, gamelist_xml._our_covers(other), gamelist_xml._Users(other))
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
        (self.folder / 'Beta.exe').write_bytes(b'MZ')
        game = Game(str(self.folder / 'Alpha.exe'), 'nes', 'a' * 64, 'Alpha')
        cards = Cards(self.root / 'data')
        cards.set_cover(game, png())
        gamelist_xml.write_games([game], cards, names={})
        self.assertEqual((self.new / 'Alpha.png').read_bytes(), (cards.folder(game) / 'cover.png').read_bytes())
        self.assertEqual((self.new / 'Beta.png').read_bytes(), b'beta')
        self.assertFalse((self.games / 'media').exists())

    def test_moved_pictures_of_games_gone_since_leave_at_the_next_write(self):
        (self.folder / 'Alpha.exe').write_bytes(b'MZ')                   # Beta was deleted under 1.20.0
        game = Game(str(self.folder / 'Alpha.exe'), 'nes', 'a' * 64, 'Alpha')
        cards = Cards(self.root / 'data')
        cards.set_cover(game, png())
        self.move()
        gamelist_xml.write_games([game], cards, names={})
        self.assertEqual([path.name for path in self.new.iterdir()], ['Alpha.png'])

    def test_the_window_asks_once_in_a_worker(self):
        import ast
        from retrorecomp.ui_bridge import Bridge
        source = ast.parse((Path(__file__).resolve().parents[1] / 'retrorecomp' / 'ui_bridge.py').read_text(encoding='utf-8'))
        start = next(node for node in ast.walk(source) if isinstance(node, ast.FunctionDef) and node.name == 'op_start_roms')
        self.assertEqual(sum(getattr(node, 'attr', '') == 'move_media_at_start' for node in ast.walk(start)), 1)
        seen, done = [], threading.Event()

        def move(roots, folders=(), say=None):
            seen.append((roots, folders, threading.current_thread().daemon))
            say('said')
            done.set()
        games = {name: Game(str(self.folder / name), 'nes', name[0] * 64, name) for name in ('a.exe', 'b.exe')}
        inventory = types.SimpleNamespace(games=games, lock=threading.Lock())
        lines = []
        window = types.SimpleNamespace(saved={'output': str(self.games), 'custom_output': True}, compiled_inventory=inventory,
                                       log=lines.append)
        lowered = []

        def background():
            lowered.append((threading.current_thread().name, len(seen)))
        with mock.patch.object(gamelist_xml, 'move_old_media', move), \
                mock.patch('retrorecomp.run_priority.background_thread', background):
            Bridge.move_media_at_start(window)
            Bridge.move_media_at_start(window)
            self.assertTrue(done.wait(10))
        window.media_move.join(10)
        self.assertEqual(lowered, [('retro-recomp-media', 0)])              # at background priority, before it reads
        self.assertEqual((len(seen), lines), (1, ['said']))
        roots, folders, daemon = seen[0]
        self.assertEqual(roots, [self.games, self.program / 'Games'])
        self.assertEqual(folders, [self.folder])
        self.assertTrue(daemon)

class MoveSpeaks(unittest.TestCase):
    """The first start says what it does with the covers, in the log (the owner's rule), and nothing when it does nothing."""

    setUp, machine = OldMediaMove.setUp, OldMediaMove.machine
    START = 'Moving the covers for front-ends to the Artwork folder: '

    def said(self, roots=None, folders=()):
        lines = []
        gamelist_xml.move_old_media(roots or [self.games], folders, say=lines.append)
        return [re.sub(r'done in (under 1|\d[\d,]*) s', 'done in N s', line) for line in lines]

    def test_a_start_and_an_end_with_the_numbers_then_silence(self):
        self.assertEqual(self.said(), [self.START + '2 pictures…', 'Covers: done in N s, 2 moved.'])
        self.assertEqual(self.said(), [])                                   # nothing left: no line at the next start

    def test_what_stays_is_counted(self):
        (self.old / 'Beta.png').write_bytes(b'changed by the player')
        (self.old / 'Mine.png').write_bytes(b'mine')
        (self.old / 'desktop.ini').write_bytes(b'x')                        # not a picture
        _, other = self.machine(self.games / 'Hacks', {'Alpha.png': b'another alpha'})
        self.assertEqual(self.said(folders=[self.games / 'Hacks' / 'nes']), [
            self.START + '3 pictures…',
            f'Covers: done in N s, 1 moved, 2 of yours stay in {self.games / "media"}, '
            '1 stays there: another games folder has a picture of that name.'])
        self.assertEqual(self.said(folders=[self.games / 'Hacks' / 'nes']), [])     # what stays is not a thing to do

    def test_one_of_yours_in_the_one_media_folder(self):
        (self.old / 'Mine.png').write_bytes(b'mine')
        self.assertEqual(self.said()[1], f'Covers: done in N s, 2 moved, 1 of yours stays in {self.games / "media"}.')

    def test_yours_in_two_media_folders(self):
        (self.old / 'Mine.png').write_bytes(b'mine')
        _, other = self.machine(self.games / 'Hacks', {'Gamma.png': b'gamma'})
        (other / 'Mine too.jpg').write_bytes(b'mine')
        self.assertEqual(self.said(folders=[self.games / 'Hacks' / 'nes'])[1],
                         'Covers: done in N s, 3 moved, 2 of yours stay in their media folders.')

    def test_nothing_to_move_says_nothing(self):
        (self.folder / 'datas' / 'gamelist-images.json').unlink()           # every picture is then the player's
        self.assertEqual(self.said(), [])
        self.assertEqual(self.said([self.root / 'nowhere']), [])

    def test_a_disk_that_refuses_the_move_is_said(self):
        replace = os.replace                                       # every record is written with it too

        def held(source, target):
            if Path(target).suffix == '.png':
                raise OSError('the disk does not answer')
            replace(source, target)
        with mock.patch('retrorecomp.gamelist_xml.os.replace', held):
            lines = self.said()
        self.assertEqual(lines[1], 'Covers: done in N s, 0 moved.')
        self.assertEqual(lines[2], 'Covers: 2 pictures could not be moved, tried again at the next start '
                                   '(OSError: the disk does not answer).')

    def test_pictures_that_cannot_be_read_are_said(self):
        real = Path.read_bytes

        def held(path):
            if path.parent == self.old:
                raise OSError('the disk does not answer')
            return real(path)
        with mock.patch.object(Path, 'read_bytes', held):
            self.assertEqual(self.said(), ['Covers: 2 pictures could not be moved, tried again at the next start '
                                           '(OSError: the disk does not answer).'])

    def test_a_games_folder_that_does_not_answer_is_said(self):
        real = os.stat

        def held(path, *args, **kwargs):
            if Path(path) == self.games / 'media':
                raise PermissionError('no answer')
            return real(path, *args, **kwargs)
        with mock.patch.object(gamelist_xml.os, 'stat', held):
            self.assertEqual(self.said(), [f'Covers not moved from {self.games / "media"}: it does not answer '
                                           '(PermissionError: no answer). Tried again at the next start.'])

    def test_nothing_moves_when_who_uses_the_pictures_cannot_be_recorded(self):
        with mock.patch.object(gamelist_xml, '_atomic', side_effect=OSError('disk full')):
            lines = self.said()
        self.assertEqual(len(list(self.old.iterdir())), 2)
        self.assertEqual(lines[2], 'Covers: 2 pictures could not be moved, tried again at the next start '
                                   '(OSError: their record cannot be written).')


if __name__ == '__main__':
    unittest.main()
