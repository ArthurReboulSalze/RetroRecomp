"""EmulationStation gamelist.xml: written and merged beside the games, read for the card (retrorecomp/gamelist_xml.py)."""
from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest import mock
import xml.etree.ElementTree as ET

from PIL import Image

from retrorecomp import gamelist_xml
from retrorecomp.compiled_games import Game
from retrorecomp.game_details import Cards


def png(colour=(200, 30, 30)):
    buffer = BytesIO()
    Image.new('RGB', (16, 24), colour).save(buffer, 'PNG')
    return buffer.getvalue()


class GamelistTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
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
        self.assertEqual(alpha.findtext('image'), './images/Alpha.png')
        self.assertTrue((self.folder / 'images' / 'Alpha.png').is_file())
        self.assertEqual(found['./Beta.exe'].findtext('name'), 'Beta Run')
        self.assertIsNone(found['./Beta.exe'].find('image'))
        self.assertEqual(self.write(), [])      # nothing changed: not rewritten

    def test_merge_keeps_foreign_player_and_unknown(self):
        mine = self.folder / 'images'
        mine.mkdir()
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
        self.assertEqual(alpha.findtext('image'), './images/Alpha.png')
        self.write()
        self.assertEqual(len(ET.parse(self.path).getroot().findall('game')), 3)

    def test_public_cover_link_written_without_local_cover(self):
        beta = self.games[1]
        with mock.patch('retrorecomp.gamelist_xml.cover_url',
                        side_effect=lambda g: 'https://example.org/cover.png' if g is beta else ''):
            self.write()
        found = self.games_by_path()
        self.assertEqual(found['./Beta.exe'].findtext('rr_cover_url'), 'https://example.org/cover.png')
        self.assertIsNone(found['./Beta.exe'].find('image'))
        self.assertEqual(found['./Beta.exe'].findtext('path'), './Beta.exe')
        self.assertIsNone(found['./Alpha.exe'].find('rr_cover_url'))

    def test_cover_url_from_report(self):
        report = Path(self.temp.name) / 'r.json'
        report.write_text('{"artwork": {"url": "https://raw.githubusercontent.com/x/y.png", "source_page": "https://github.com/x"}}')
        game = Game(str(self.folder / 'Beta.exe'), 'nes', 'b' * 64, 'Beta', report=str(report))
        self.assertEqual(gamelist_xml.cover_url(game), 'https://raw.githubusercontent.com/x/y.png')
        self.assertEqual(gamelist_xml.cover_url(self.games[0]), '')

    def test_existing_scraper_fields_never_overwritten(self):
        self.path.write_text('<gameList><game><path>./Alpha.exe</path><name>Scraped</name><desc>Mine</desc>'
                             '<image>./media/a.png</image><developer>Them</developer></game></gameList>', encoding='utf-8')
        self.write()
        alpha = self.games_by_path()['./Alpha.exe']
        self.assertEqual([alpha.findtext(t) for t in ('name', 'desc', 'image', 'developer')],
                         ['Scraped', 'Mine', './media/a.png', 'Them'])
        self.assertEqual(alpha.findtext('publisher'), 'Pub')
        self.assertFalse((self.folder / 'images' / 'Alpha.png').exists())

    def test_our_cover_updates_when_card_changes(self):
        self.write()
        self.cards.set_cover(self.games[0], png((9, 9, 9)), override=True)
        self.path.write_text(self.path.read_text(encoding='utf-8').replace('<image>', '<image>', 1), encoding='utf-8')
        # the image field is already filled, so the picture is left alone; empty it and ours is refreshed
        text = self.path.read_text(encoding='utf-8').replace('<image>./images/Alpha.png</image>', '<image />')
        self.path.write_text(text, encoding='utf-8')
        self.write()
        held = Image.open(self.folder / 'images' / 'Alpha.png').convert('RGB').getpixel((0, 0))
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
        record = self.cards.metadata(game, 'en')
        self.assertEqual((record['title'], record['description'], record['release'], record['developer'], record['publisher'],
                          record['genre'], record['players']),
                         ('Sonic the Hedgehog', 'Fast.', '1991-06-23', 'Sonic Team', 'Sega', 'Platform', '1'))
        self.assertIsNotNone(self.cards.cached_cover(game))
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


if __name__ == '__main__':
    unittest.main()
