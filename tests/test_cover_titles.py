"""Real title variations plus adversarial sequel and ambiguity cases."""
import hashlib
from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.parse

from PIL import Image

from retrorecomp import artwork
from retrorecomp.artwork import choose_cover, normalized, resolve_cover
from retrorecomp import cover_sources as api
from retrorecomp.cover_titles import matching_indices, search_queries


def png():
    stream = BytesIO()
    Image.new('RGB', (300, 420), 'white').save(stream, format='PNG')
    return stream.getvalue()


class CoverTitleTests(unittest.TestCase):
    def setUp(self):
        from retrorecomp import cover_sources as _hosts
        _hosts.reset_hosts()      # the hosts' health is shared by the process: each test starts clean

    def test_neogeo_catalogue_aliases_preserve_sequels_and_prototype_editions(self):
        names=['3 Count Bout _ Fire Suplex (NGM-043)(NGH-043).png',
               'Alpha Mission II _ ASO II - Last Guardian (prototype).png',
               'Alpha Mission II _ ASO II - Last Guardian (NGM-007)(NGH-007).png',
               'Art of Fighting _ Ryuuko no Ken (NGM-044)(NGH-044).png',
               'Art of Fighting 2 _ Ryuuko no Ken 2 (NGM-056).png',
               "Blue's Journey _ Raguy (ALM-001)(ALH-001).png"]
        for query,index in [('3 Count Bout',0),('Alpha Mission II',2),('Art of Fighting',3),
                            ('Art of Fighting 2',4),("Blue's Journey",5)]:
            with self.subTest(query=query):
                self.assertEqual(choose_cover(names,query,query,system_id='ng',regional_fallback=True),names[index])
        # A No-Intro machine reads a file's first name (Columns _ Shapes and Columns: the box of Columns), never a later
        # one; the Neo Geo keeps its reviewed aliases only (the last assertion).
        self.assertEqual(choose_cover(names[:1],'3 Count Bout','3 Count Bout',system_id='sms'),names[0])
        self.assertIsNone(choose_cover(names[:1],'Fire Suplex','Fire Suplex',system_id='sms'))
        self.assertIsNone(choose_cover(names[3:4],'Art of Fighting 2','Art of Fighting 2',system_id='ng'))
        self.assertIsNone(choose_cover(names[1:2],'Alpha Mission II','Alpha Mission II',system_id='ng'))
        self.assertIsNone(choose_cover(['Game A _ Game B (NGM-123).png'],'Game A','Game A',system_id='ng'))

    def test_neogeo_archive_codes_do_not_add_spurious_sequel_numbers(self):
        names=['Fatal Fury - King of Fighters _ Garou Densetsu - shukumei no tatakai (NGM-033)(NGH-033).png',
               'Goal! Goal! Goal!.png','Battle Flip Shot.png','Fatal Fury 2 (USA).png']
        for archive,title,index in [('fatfury1','Fatal Fury - King of Fighters',0),
                                    ('goalx3','Goal! Goal! Goal!',1),('flipshot','Flip Shot',2)]:
            self.assertEqual(choose_cover(names,archive,title,system_id='ng'),names[index])
        self.assertIsNone(choose_cover(names[:1],'fatfury2','Fatal Fury 2',system_id='ng'))
        self.assertIsNone(choose_cover(names[:1],'fatfury2','Fatal Fury',system_id='ng'))

    def test_spelling_articles_abbreviations_and_numerals(self):
        cases = (
            ('Super Metriod', 'Super Metroid'),
            ('Super Mario Brothers III', 'Super Mario Bros. 3'),
            ("Bill & Ted's Excellent Adventure", "Bill and Ted's Excellent Adventure"),
            ('The Legend of Zelda', 'Legend of Zelda, The'),
            ('Pokemon', 'Pok\u00e9mon'),
            ('Disney\u2019s Aladdin', 'Aladdin'),
            ('Mortal Kombat II', 'Mortal Kombat 2'),
        )
        for query, candidate in cases:
            with self.subTest(query=query):
                self.assertEqual(choose_cover([candidate + ' (USA).png'], query, query),
                                 candidate + ' (USA).png')

    def test_short_titles_and_verified_alias_work_in_complete_catalogue(self):
        names = ['Advanced Daisenryaku - Deutsch Dengeki Sakusen (Japan).png',
                 'A Ressha de Ikou MD (Japan).png', 'Air Diver (USA).png']
        self.assertEqual(choose_cover(names, 'Advanced Daisenryaku (Japan)',
                                     'Advanced Daisenryaku'), names[0])
        self.assertEqual(choose_cover(names, 'A Ressha de Gyoukou MD (Japan)',
                                     'A Ressha de Gyoukou MD'), names[1])

    def test_an_edition_word_of_a_subtitle_names_the_game(self):
        # "Speedball 2" is the box of "Speedball 2 - Brutal Deluxe": its Deluxe is part of the subtitle, not an edition.
        names = ['Speedball (Europe) (v1.10).png', 'Speedball 2 - Brutal Deluxe (Europe).png', 'Speedball 2 - Brutal Deluxe (USA).png']
        self.assertEqual(choose_cover(names, 'Speedball 2', 'Speedball 2', regional_fallback=True),
                         'Speedball 2 - Brutal Deluxe (Europe).png')
        # A deluxe edition named in the title itself, or in brackets, is still another edition.
        self.assertEqual(choose_cover(['Super Mario Bros. Deluxe (USA).png', 'Super Mario Bros. (USA).png'],
                                      'Super Mario Bros.', 'Super Mario Bros.', regional_fallback=True), 'Super Mario Bros. (USA).png')
        self.assertIsNone(choose_cover(['Speedball 2 - Brutal (Europe) (Beta).png'], 'Speedball 2', 'Speedball 2'))
        self.assertIsNone(choose_cover(['Tetris DX (World).png'], 'Tetris', 'Tetris'))

    def test_extra_titles_are_tried_only_when_the_name_and_the_title_find_nothing(self):
        names = ['Lotus Turbo Challenge 2.png', 'Lotus - The Ultimate Challenge.png', 'Rick Dangerous (Europe).png']
        self.assertIsNone(choose_cover(names, 'Lotus 2', 'Lotus 2', regional_fallback=True))
        self.assertEqual(choose_cover(names, 'Lotus 2', 'Lotus 2', regional_fallback=True,
                                      extra_titles=('Lotus Turbo Challenge II',)), 'Lotus Turbo Challenge 2.png')
        # The file's own name wins over an extra name that would point elsewhere.
        self.assertEqual(choose_cover(names, 'Rick Dangerous', 'Rick Dangerous', regional_fallback=True,
                                      extra_titles=('Lotus Turbo Challenge II',)), 'Rick Dangerous (Europe).png')

    def test_edition_preference_after_tolerant_title_match(self):
        names = ['Double Dragon III - The Arcade Game (Japan).png',
                 'Double Dragon III - The Arcade Game (USA).png']
        self.assertEqual(choose_cover(names, 'Double Dragon 3 (USA)', 'Double Dragon 3'), names[1])
        with self.assertRaises(ValueError):
            choose_cover(names, 'Double Dragon 3', 'Double Dragon 3')

    def test_spinball_header_alias_preserves_other_sonic_games_and_regions(self):
        names = ['Sonic the Hedgehog (USA).png', 'Sonic the Hedgehog 2 (USA).png',
                 'Sonic Spinball (Europe).png', 'Sonic Spinball (USA).png']
        self.assertEqual(choose_cover(names, 'Sonic The Hedgehog Spinball (USA)',
                                     'Sonic The Hedgehog Spinball'), names[3])
        self.assertIsNone(choose_cover(names[:2], 'Sonic The Hedgehog Spinball (USA)',
                                       'Sonic The Hedgehog Spinball'))

    def test_sequels_years_and_x_series_are_never_substituted(self):
        cases = (('Strider II', 'Strider'), ('Strider II', 'Strider III'),
                 ('Sonic 3', 'Sonic 2'), ('Mega Man X', 'Mega Man 10'),
                 ('Mega Man X2', 'Mega Man X'),
                 ("World Cup Italia '90", "World Cup Italia '94"),
                 ('Fighting Simulator 2 in 1', 'Fighting Simulator'))
        for query, candidate in cases:
            with self.subTest(query=query, candidate=candidate):
                for regional in (False, True):
                    self.assertIsNone(choose_cover([candidate + ' (USA).png'], query, query,
                                                  regional_fallback=regional))
        # Even an erroneous truncated display title cannot choose the first game.
        self.assertIsNone(choose_cover(['Strider (USA).png'], 'Strider II (USA)', 'Strider'))

    def test_ambiguous_subtitles_typos_and_short_titles_do_not_guess(self):
        self.assertEqual(matching_indices(['Super Mario - Land', 'Super Mario - World'],
                                          'Super Mario', 'Super Mario'), [])
        self.assertEqual(matching_indices(['Brain Lord', 'Brain Land'], 'Brain Lard', 'Brain Lard'), [])
        self.assertEqual(matching_indices(['Sonic'], 'Soniq', 'Soniq'), [])
        self.assertEqual(matching_indices(['Super Mario World'], 'Super Mario Land', 'Super Mario Land'), [])

    def test_exact_cover_keeps_priority_over_spelling_tolerance(self):
        names = ['Super Metriod (USA).png', 'Super Metroid (USA).png']
        self.assertEqual(choose_cover(names, 'Super Metriod (USA)', 'Super Metriod'), names[0])

    def test_original_title_beats_modified_subtitle_when_spelling_is_wrong(self):
        names = ['Super Metroid - Redux (USA).png', 'Super Metroid (World).png',
                 'Super Metroid - Redesign (USA).png']
        self.assertEqual(choose_cover(names, 'Super Metriod', 'Super Metriod',
                                     regional_fallback=True), names[1])
        self.assertIsNone(choose_cover([names[0]], 'Super Metroid', 'Super Metroid',
                                       regional_fallback=True))
        self.assertEqual(choose_cover([names[0]], 'Super Metroid - Redux (USA)',
                                     'Super Metroid - Redux'), names[0])

    def test_full_title_spelling_match_beats_near_shortened_title(self):
        names = ['Super Metroid - Other Adventure (USA).png', 'Super Metroid (USA).png']
        self.assertEqual(choose_cover(names, 'Super Metriod', 'Super Metriod'), names[1])
        self.assertIsNone(choose_cover(['Game (USA) (Hack).png'], 'Game (USA)', 'Game'))

    def test_local_matching_shared_by_every_supported_console_preserves_sources(self):
        cases = {'sms': ('Mortal Kombat 2', 'Mortal Kombat II'),
                 'gg': ('Disney\u2019s Aladdin', 'Aladdin'),
                 'gb': ('Double Dragon 3', 'Double Dragon III - The Arcade Game'),
                 'nes': ('Super Mario Brothers 3', 'Super Mario Bros. 3'),
                 'md': ('Advanced Daisenryaku', 'Advanced Daisenryaku - Deutsch Dengeki Sakusen'),
                 'snes': ('Super Metriod', 'Super Metroid')}
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            for system, (query, candidate) in cases.items():
                with self.subTest(system=system):
                    directory = root / system
                    directory.mkdir()
                    source = directory / (candidate + ' (USA).png')
                    data = png()
                    source.write_bytes(data)
                    with patch('retrorecomp.artwork._get', side_effect=AssertionError('offline')):
                        cover = resolve_cover(root / (query + ' (USA).rom'), query, directory,
                                              online=False, system_id=system, emit=lambda _: None)
                    self.assertEqual(cover['path'], source)
                    self.assertEqual(source.read_bytes(), data)
                    self.assertEqual(list(directory.iterdir()), [source])

    def test_api_query_variants_are_bounded_and_keep_sequel_numbers(self):
        self.assertEqual(search_queries('Game (USA)', 'Game'), ['Game'])
        self.assertEqual(search_queries('A Ressha de Gyoukou MD (Japan)', 'A Ressha de Gyoukou MD'),
                         ['A Ressha de Gyoukou MD', 'A Ressha de Ikou MD'])
        queries = search_queries('Mortal Kombat II (USA)', 'Mortal Kombat II')
        self.assertIn('Mortal Kombat 2', queries)
        self.assertNotIn('Mortal Kombat', queries)
        self.assertLessEqual(len(queries), 3)


class CoverTitleProviderTests(unittest.TestCase):
    def setUp(self):
        from retrorecomp import cover_sources as _hosts
        _hosts.reset_hosts()      # the hosts' health is shared by the process: each test starts clean
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.rom = self.root / 'A Ressha de Gyoukou MD (Japan).md'
        self.rom.write_bytes(b'authored provider fixture')
        api._tokens.clear(); api._platforms.clear(); api._cooldown.clear()
        timer = patch.object(api.time, 'sleep')
        timer.start(); self.addCleanup(timer.stop)

    def test_thegamesdb_retries_verified_alias_without_losing_console_filter(self):
        replies = [json.dumps({'data': {'games': []}}).encode(),
                   json.dumps({'data': {'games': [
                       {'id': 7, 'platform': 18, 'game_title': 'A Ressha de Ikou MD'},
                       {'id': 8, 'platform': 7, 'game_title': 'A Ressha de Gyoukou MD'}]},
                       'include': {'boxart': {'base_url': {'original': 'https://cdn.thegamesdb.net/original/'},
                           'data': {'7': [{'type': 'boxart', 'side': 'front', 'filename': '7.png'}]}}}}).encode(), png()]
        with patch.object(api, 'request', side_effect=replies) as request:
            cover = api.fetch('thegamesdb', {'apikey': 'test'}, self.rom,
                              'A Ressha de Gyoukou MD', 'md', normalize=normalized)
        self.assertEqual(cover.url, 'https://cdn.thegamesdb.net/original/7.png')
        for call in request.call_args_list[:2]:
            self.assertIn('filter%5Bplatform%5D=18', call.args[0])
        params = urllib.parse.parse_qs(urllib.parse.urlsplit(request.call_args_list[1].args[0]).query)
        self.assertEqual(params['name'], ['A Ressha de Ikou MD'])

    def test_igdb_retries_alias_and_filters_another_console(self):
        replies = [json.dumps({'access_token': 'synthetic', 'expires_in': 3600}).encode(),
                   json.dumps([{'id': 29, 'slug': 'genesis-slash-megadrive'}]).encode(), b'[]',
                   json.dumps([{'id': 7, 'name': 'A Ressha de Ikou MD', 'platforms': [29],
                                'cover': {'image_id': 'co_good'}},
                               {'id': 8, 'name': 'A Ressha de Gyoukou MD', 'platforms': [99],
                                'cover': {'image_id': 'co_wrong'}}]).encode(), png()]
        with patch.object(api, 'request', side_effect=replies) as request:
            cover = api.fetch('igdb', {'client_id': 'test', 'client_secret': 'test'}, self.rom,
                              'A Ressha de Gyoukou MD', 'md', normalize=normalized)
        self.assertIn('co_good', cover.url)
        self.assertIn(b'A Ressha de Ikou MD', request.call_args_list[3].kwargs['body'])
        self.assertIn(b'platforms = (29)', request.call_args_list[3].kwargs['body'])

    def test_screenscraper_uses_tolerant_names_without_relaxing_system(self):
        rom = self.root / 'Super Metriod (USA).sfc'
        rom.write_bytes(b'authored SNES provider fixture')
        game = {'id': 7, 'systeme': {'id': 4}, 'noms': [{'text': 'Super Metroid'}],
                'medias': [{'type': 'box-2D', 'region': 'us',
                            'url': 'https://api.screenscraper.fr/front'}]}
        response = json.dumps({'response': {'jeu': game}}).encode()
        with patch.object(api, 'request', side_effect=[response, png()]):
            cover = api.fetch('screenscraper', {'devid': 'test', 'devpassword': 'test'},
                              rom, 'Super Metriod', 'snes', normalize=normalized)
        self.assertEqual(cover.style, 'front')
        game['systeme']['id'] = 1
        with patch.object(api, 'request', return_value=json.dumps({'response': {'jeu': game}}).encode()) as request:
            self.assertIsNone(api.fetch('screenscraper', {'devid': 'test', 'devpassword': 'test'},
                                      rom, 'Super Metriod', 'snes', normalize=normalized))
        self.assertEqual(request.call_count, 1)


class AlternativeNameTests(unittest.TestCase):
    def setUp(self):
        from retrorecomp import cover_sources as _hosts
        _hosts.reset_hosts()      # the hosts' health is shared by the process: each test starts clean

    def test_a_no_intro_file_answers_to_its_first_name_and_never_to_a_later_one(self):
        names = ['Columns _ Shapes and Columns (USA, Europe, Brazil) (En).png',
                 'Putt _ Putter _ Minigolf (Europe, Brazil) (En).png',
                 'Tennis Ace _ Super Tennis (Europe, Brazil) (En).png']
        self.assertEqual(choose_cover(names, 'Columns (USA, Europe)', 'Columns', system_id='sms'), names[0])
        self.assertEqual(choose_cover(names, 'Putt & Putter (Europe)', 'Putt & Putter', system_id='sms'), names[1])
        self.assertEqual(choose_cover(names, 'Tennis Ace (Europe)', 'Tennis Ace', system_id='sms'), names[2])
        # A later name is not the game's: Super Tennis is another cartridge.
        self.assertIsNone(choose_cover(names, 'Super Tennis (USA, Europe)', 'Super Tennis', system_id='sms'))
        self.assertIsNone(choose_cover(names, 'Shapes and Columns', 'Shapes and Columns', system_id='sms'))
        # A file that bears the name itself wins over a first name.
        both = names + ['Tennis Ace (Europe).png']
        self.assertEqual(choose_cover(both, 'Tennis Ace (Europe)', 'Tennis Ace', system_id='sms'), both[-1])
        # Only exact first names: no near spelling through an alternative.
        self.assertIsNone(choose_cover(names, 'Colums (USA, Europe)', 'Colums', system_id='sms'))
        # Without the option (API rows, ScreenScraper names), nothing changes.
        self.assertEqual(matching_indices([Path(names[0]).stem], 'Columns', 'Columns'), [])

    def test_a_parent_set_without_a_box_takes_an_official_edition_of_its_own_by_exact_name(self):
        # megaman2 (USA) has no box; its Japanese edition rockman2j has. Bootlegs and hacks of the maker's sets never stand in.
        from retrorecomp.artwork import _exact_fallback, profile_cover_fallback_titles
        titles = profile_cover_fallback_titles('cps2', Path('megaman2.zip'))
        self.assertIn('Rockman 2 - The Power Fighters (Japan 960708)', titles)
        names = ['Rockman 2_ The Power Fighters (Japan 960708).png', 'Mega Man (USA).png']
        self.assertEqual(_exact_fallback(names, titles), names[0])
        self.assertFalse(any('Magic KO' in title for title in profile_cover_fallback_titles('cps1', Path('sf2ce.zip'))))
        self.assertEqual(profile_cover_fallback_titles('md', Path('megaman2.zip')), ())

    def test_an_exact_mame_description_names_the_edition_before_the_title(self):
        names = ['Street Fighter II - The World Warrior (Japan 911210).png',
                 'Street Fighter II - The World Warrior (World 910522).png',
                 'Street Fighter II - The World Warrior (US 910206).png']
        self.assertEqual(choose_cover(names, 'sf2', 'Street Fighter II - The World Warrior', regional_fallback=True,
                                      system_id='cps1',
                                      extra_titles=('Street Fighter II - The World Warrior (World 910522)',)), names[1])


class ArcadeTitlePairTests(unittest.TestCase):
    """An arcade set is named by its catalogue: a game's title and « title: subtitle » are two games (tmnt took the box of
    Turtles in Time out of the saved downloads, 16 December 2026)."""
    TURTLES = 'Teenage Mutant Ninja Turtles (World 4 Players, version X)'
    IN_TIME = 'Teenage Mutant Ninja Turtles - Turtles in Time (4 Players ver UAA)'

    def find(self, system, rom_set, title, box):
        return choose_cover([box + '.png'], rom_set, title, system_id=system, extra_titles=(title,))

    def test_a_title_and_its_subtitled_sequel_never_borrow_each_others_box(self):
        for system, plain, subtitled in (
                ('konami', ('tmnt', self.TURTLES), ('tmnt2', self.IN_TIME)),
                ('sys16', ('goldnaxe', 'Golden Axe (set 6, US) (8751 317-123A)'),
                 ('ga2', 'Golden Axe: The Revenge of Death Adder (World, Rev B)'))):
            for (rom_set, title), (_, other) in ((plain, subtitled), (subtitled, plain)):
                with self.subTest(system=system, set=rom_set):
                    self.assertIsNone(self.find(system, rom_set, title, other))
                    self.assertEqual(self.find(system, rom_set, title, title), title + '.png')

    def test_a_one_letter_spelling_difference_still_finds_the_arcade_box(self):
        for system, rom_set, title, box in (
                ('cps2', 'armwar', 'Armored Warriors (Euro 941024)', 'Armoured Warriors (Euro 941024)'),
                ('konami', 'tmnt2', self.IN_TIME, 'Teenage Mutant Ninja Turtles - Turtle in Time (4 Players ver UAA)')):
            with self.subTest(set=rom_set):
                self.assertEqual(self.find(system, rom_set, title, box), box + '.png')

    def test_another_region_of_the_same_arcade_title_still_answers(self):
        self.assertEqual(self.find('konami', 'tmnt', self.TURTLES, 'Teenage Mutant Ninja Turtles (Japan 4 Players)'),
                         'Teenage Mutant Ninja Turtles (Japan 4 Players).png')

    def test_a_console_dump_without_its_subtitle_still_finds_the_full_name(self):
        self.assertEqual(choose_cover(['Speedball 2 - Brutal Deluxe (USA).png'], 'Speedball 2', 'Speedball 2',
                                      system_id='md'), 'Speedball 2 - Brutal Deluxe (USA).png')

    def test_reviewed_aliases_keep_the_boxes_filed_under_another_form_of_the_name(self):
        for system, rom_set, title, box in (
                ('sys16', 'eswat', 'Cyber Police ESWAT (set 4, World) (FD1094 317-0130)',
                 'E-Swat - Cyber Police (set 4, World) (FD1094 317-0130)'),
                ('yboard', 'pdriftl', 'Power Drift - Link Version (Japan, Rev A)', 'Power Drift (World)')):
            with self.subTest(set=rom_set):
                self.assertEqual(self.find(system, rom_set, title, box), box + '.png')

    def test_only_a_box_proven_another_games_is_dropped_from_the_saved_choices(self):
        rom = Path('tmnt.zip')
        for name, dropped in ((self.IN_TIME, True), (self.TURTLES, False),
                              ('Teenage Mutant Ninja Turtles (Japan 4 Players)', False),
                              ('A box chosen under a name no game of the catalogue bears', False)):
            with self.subTest(box=name):
                cover = {'source': 'libretro_cache', 'path': Path(name + '.png')}
                self.assertIs(artwork._borrowed(cover, rom, self.TURTLES, 'konami', (self.TURTLES,)), dropped)

    def test_the_arcade_aliases_touch_no_console(self):
        self.assertIsNone(choose_cover(['E-Swat - Cyber Police (World).png'], 'Cyber Police ESWAT', 'Cyber Police ESWAT',
                                       system_id='sms'))
        self.assertIsNotNone(choose_cover(['E-Swat - Cyber Police (World).png'], 'eswat', 'Cyber Police ESWAT',
                                          system_id='sys16', extra_titles=('Cyber Police ESWAT',)))

    def test_a_keyed_service_never_takes_the_sequel_for_an_arcade_title(self):
        rows = [{'id': 1, 'name': 'Teenage Mutant Ninja Turtles: Turtles in Time'}]
        self.assertIsNone(api._exact(rows, 'name', 'tmnt', self.TURTLES, normalized, 'konami'))
        rows.append({'id': 2, 'name': 'Teenage Mutant Ninja Turtles'})
        self.assertEqual(api._exact(rows, 'name', 'tmnt', self.TURTLES, normalized, 'konami')['id'], 2)

    def test_the_saved_download_of_the_sequel_is_not_reused_for_the_first_game(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary) / 'covers'
            saved = folder / 'Downloaded' / 'front' / 'x' / (self.IN_TIME + '.png')
            saved.parent.mkdir(parents=True)
            saved.write_bytes(png())
            record = json.dumps({'provider': 'libretro', 'style': 'front', 'sha256': hashlib.sha256(png()).hexdigest()})
            saved.with_suffix('.png.json').write_text(record)
            rom = Path(temporary) / 'tmnt.zip'
            rom.write_bytes(b'synthetic')
            with self.assertRaises(ValueError):
                resolve_cover(rom, self.TURTLES, folder, online=False, system_id='konami', settings={})
            # Saved under tmnt's own ROM by an earlier version: not believed either.
            remembered = folder / 'Saved' / (hashlib.sha256(b'synthetic').hexdigest() + '-front.json')
            remembered.parent.mkdir()
            remembered.write_text(json.dumps({
                'format': 1, 'system_id': 'konami', 'rom_sha256': hashlib.sha256(b'synthetic').hexdigest(),
                'image': saved.relative_to(folder).as_posix(), 'provider': 'libretro', 'style': 'front',
                'sha256': hashlib.sha256(png()).hexdigest()}))
            with self.assertRaises(ValueError):
                resolve_cover(rom, self.TURTLES, folder, online=False, system_id='konami', settings={})
            own = saved.parent / (self.TURTLES + '.png')
            own.write_bytes(png())
            own.with_suffix('.png.json').write_text(record)
            self.assertEqual(resolve_cover(rom, self.TURTLES, folder, online=False, system_id='konami',
                                           settings={})['path'], own)


if __name__ == '__main__':
    unittest.main()
