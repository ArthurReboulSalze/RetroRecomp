from io import BytesIO
import os
import json
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import subprocess

from PIL import Image

from retrorecomp.artwork import ArtworkError, ICON_SIZES, REPOSITORIES, _get, choose_cover, prepare_icon, resolve_cover
from retrorecomp.cover_settings import defaults
from retrorecomp.paths import boxart_cache_directory


def png():
    image = Image.new("RGBA", (100, 200), (0, 0, 0, 0))
    image.paste((240, 80, 20, 255), (20, 10, 80, 190))
    out = BytesIO(); image.save(out, format="PNG")
    return out.getvalue()


class ArtworkTests(unittest.TestCase):
    def setUp(self):
        from retrorecomp import cover_sources as _hosts
        _hosts.reset_hosts()      # the hosts' health is shared by the process: each test starts clean
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.art = self.root / "BoxArt"
        self.game = self.root / "build"
        self.game.mkdir()
        self.rom = self.root / "Game (Europe).sms"

    def test_offline_local_cover_and_multisize_transparent_icon(self):
        self.art.mkdir()
        source = self.art / "Game (Europe).png"
        source.write_bytes(png())
        before = source.read_bytes()
        with patch("retrorecomp.artwork._get", side_effect=AssertionError("local art must not use the network")):
            report = prepare_icon(self.game, self.rom, "Game", self.art, online=False)
        self.assertTrue(report["embedded"])
        self.assertEqual(report["source"], "local")
        self.assertEqual(source.read_bytes(), before)
        with Image.open(self.game / "game.ico") as icon:
            self.assertEqual(icon.ico.sizes(), {(n, n) for n in ICON_SIZES})
            image = icon.ico.getimage((256, 256)).copy()
        self.assertEqual(image.getpixel((0, 0))[3], 0)
        bbox = image.getchannel("A").getbbox()
        self.assertEqual(bbox[3] - bbox[1], 256)
        self.assertLess(abs((bbox[2]-bbox[0]) / 256 - 1/3), .015)

    def test_a_machine_without_libretro_catalogue_converts_without_a_cover(self):
        # A machine that names no libretro-thumbnails repository (the CPS-1 did until 1.7.0): an online lookup must leave the icon
        # missing, never stop the conversion on a missing key (1.6.4 pre-release: every CPS-1 reconversion with online covers failed).
        # ArcadeItalia (no key, asked for the arcade sets) is out of this case: no network in the suite.
        from retrorecomp import cover_sources
        without = {name: repository for name, repository in REPOSITORIES.items() if name != 'cps1'}
        with patch.dict(REPOSITORIES, without, clear=True), \
                patch.dict(cover_sources.SERVICE_SYSTEMS, {'arcadeitalia': frozenset()}), \
                patch('retrorecomp.cover_sources.request', side_effect=AssertionError('no service request in the suite')), \
                patch("retrorecomp.artwork._get", side_effect=AssertionError("no libretro request for this machine")):
            report = prepare_icon(self.game, self.root / "1941.zip", "1941: Counter Attack", self.art,
                                  system_id='cps1', settings=defaults())
        self.assertEqual(report["stand_in"], "cartridge")
        self.assertEqual(report["source"], "missing")

    def test_arcadeitalia_comes_after_the_libretro_boxes_and_before_any_title_screen(self):
        # A home box from libretro (the Neo Geo's AES boxes) is never replaced by a flyer; a flyer beats a title screen.
        from retrorecomp.cover_sources import RemoteCover
        flyer = RemoteCover('arcadeitalia', png(), 'https://adb.arcadeitalia.net/?mame=ffight', 'front',
                            'https://adb.arcadeitalia.net/?mame=ffight&type=flyer&resize=0')
        asked = []

        def libretro(rom_name, title, directory, emit, system_id, category, *rest):
            asked.append(category)
            if category == 'Named_Boxarts' and system_id == 'ng':
                path = directory / 'Downloaded' / 'front' / 'box.png'
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(png())
                return path, 'https://raw.githubusercontent.com/libretro-thumbnails/SNK_-_Neo_Geo/master/Named_Boxarts/box.png'
            raise ArtworkError('no box in this test')

        def service(provider, account, rom, title, system, **options):
            asked.append(provider)
            return flyer if provider == 'arcadeitalia' else None

        with patch('retrorecomp.artwork._download', side_effect=libretro), patch('retrorecomp.artwork.fetch', side_effect=service):
            report = prepare_icon(self.game, self.root / 'ffight.zip', 'Final Fight', self.art, system_id='cps1',
                                  settings=defaults(), emit=lambda text: None)
            self.assertEqual((report['source'], asked), ('arcadeitalia', ['Named_Boxarts', 'arcadeitalia']))
            asked.clear()
            report = prepare_icon(self.game, self.root / 'mslug.zip', 'Metal Slug', self.root / 'ng-art', system_id='ng',
                                  settings=defaults(), emit=lambda text: None)
            self.assertEqual((report['source'], asked), ('libretro', ['Named_Boxarts']))

    def test_a_collection_is_read_on_its_own_default_branch(self):
        """The CD-i's, the CD32's and the CDTV's repositories have « main » and no « master »: their covers were never found (31 December 2026)."""
        out = BytesIO(); Image.new('RGB', (96, 120), (10, 60, 90)).save(out, format='PNG')
        asked = []

        def answer(url, maximum):
            asked.append(url)
            if '/master' in url:
                raise ArtworkError('not found')
            if url.endswith('/git/trees/HEAD'):
                return json.dumps({'tree': [{'path': 'Named_Boxarts', 'type': 'tree', 'sha': 'a' * 40}]}).encode()
            if url.endswith('a' * 40):
                return json.dumps({'tree': [{'path': 'Pinball Illusions (Europe).png', 'type': 'blob'}]}).encode()
            if url.endswith('/Pinball%20Illusions%20%28Europe%29.png'):
                return out.getvalue()
            raise ArtworkError('not found')
        with patch('retrorecomp.artwork._public_get', side_effect=lambda url, maximum, unavailable: answer(url, maximum)):
            report = prepare_icon(self.game, self.root / 'Pinball Illusions.cue', 'Pinball Illusions', self.root / 'cd32-art', system_id='cd32',
                                  settings=defaults(), emit=lambda text: None)
        self.assertEqual((report['source'], report['media_style']), ('libretro', 'front'))
        self.assertTrue(any('api.github.com' in url for url in asked) and any('raw.githubusercontent.com' in url for url in asked))

    def test_two_games_with_the_same_list_of_disks_keep_their_own_boxes(self):
        """Turrican II took the box of Maniac Mansion: both lists said « disk1.d64, disk2.d64 » (31 December 2026)."""
        cache = self.root / 'cache'
        asked = []

        def picture(url, maximum, unavailable):
            asked.append(url)
            out = BytesIO(); Image.new('RGB', (96, 120), (len(url) % 256, 60, 90)).save(out, format='PNG')
            return out.getvalue()
        for title in ('Maniac Mansion', 'Turrican II', 'Maniac Mansion'):
            folder = self.root / title; folder.mkdir(exist_ok=True)
            sheet = folder / (title + '.m3u'); sheet.write_text('disk1.d64\ndisk2.d64\n')
            with patch('retrorecomp.artwork._public_get', side_effect=picture):
                cover = resolve_cover(sheet, title, cache, online=True, system_id='c64', settings=defaults(), emit=lambda text: None)
            self.assertIn(title, cover['path'].name)
        self.assertEqual(len(asked), 2, 'the third answer is the saved one')

    def picture(self, shade=10):
        out = BytesIO(); Image.new('RGB', (96, 120), (shade, 60, 90)).save(out, format='PNG')
        return out.getvalue()

    def search(self, rom, title, cache, answers, online=True, system_id='saturn'):
        """A cover search whose public files are `answers`: {the end of an address: its bytes}; what was asked, and the cover or None."""
        asked = []

        def answer(url, maximum, unavailable):
            import urllib.parse
            asked.append(urllib.parse.unquote(url).rsplit('/', 1)[-1])
            if asked[-1] in answers:
                return answers[asked[-1]]
            raise ArtworkError('not found')
        with patch('retrorecomp.artwork._public_get', side_effect=answer):
            try:
                cover = resolve_cover(rom, title, cache, online=online, system_id=system_id, settings=defaults(), emit=lambda text: None)
            except ArtworkError:
                cover = None
        return asked, cover

    def catalogue(self, *names):
        return {'HEAD': json.dumps({'tree': [{'path': 'Named_Boxarts', 'type': 'tree', 'sha': 'a' * 40}]}).encode(),
                'a' * 40: json.dumps({'tree': [{'path': name, 'type': 'blob'} for name in names]}).encode()}

    def test_two_lists_of_one_name_in_two_folders_are_two_games(self):
        cache, answers = self.root / 'cache', {'Maniac Mansion.png': self.picture(), 'Turrican II.png': self.picture(90),
                                               **self.catalogue('Maniac Mansion.png', 'Turrican II.png')}
        for title in ('Maniac Mansion', 'Turrican II'):
            sheet = self.root / title / 'disks.m3u'; sheet.parent.mkdir(); sheet.write_text('disk1.d64\ndisk2.d64\n')
            self.assertEqual(self.search(sheet, title, cache, answers, system_id='c64')[1]['path'].name, title + '.png')

    def test_a_cover_filed_under_a_sheet_s_words_stays_its_game_s_and_no_other_s(self):
        """The record of an earlier version, offline: the right one is kept (and filed again), another game's is not taken."""
        from retrorecomp.artwork import _remember_cover, _rom_key
        cache = self.root / 'cache'
        for edition in ('Europe', 'USA'):
            folder = cache / 'Downloaded/front' / edition; folder.mkdir(parents=True)
            (folder / f'Gex ({edition}).png').write_bytes(self.picture(len(edition) * 20))
        sheet = self.root / 'Gex.cue'; sheet.write_text('FILE "track01.bin" BINARY\n')
        plain = hashlib.sha256(sheet.read_bytes()).hexdigest()
        self.assertIsNone(self.search(sheet, 'Gex', cache, {}, online=False)[1], 'two editions and no record')
        mine = cache / 'Downloaded/front/USA/Gex (USA).png'
        _remember_cover({'path': mine, 'data': mine.read_bytes(), 'source': 'libretro', 'style': 'front'}, cache, plain, 'saturn', False)
        self.assertEqual(self.search(sheet, 'Gex', cache, {}, online=False)[1]['path'].name, 'Gex (USA).png')
        self.assertTrue((cache / 'Saved' / f'{_rom_key(sheet)}-front.json').is_file())
        other = self.root / 'Quake.cue'; other.write_bytes(sheet.read_bytes())
        self.assertIsNone(self.search(other, 'Quake', cache, {}, online=False)[1])

    def test_a_link_of_the_collection_is_followed_once(self):
        """GitHub answers a symbolic link with the name it stands for: 217 of the Saturn's boxes, 681 of the Super Nintendo's."""
        answers = {'BlackFire (USA).png': b'Black Fire (USA).png', 'Black Fire (USA).png': self.picture(), **self.catalogue('BlackFire (USA).png')}
        asked, cover = self.search(self.root / 'BlackFire (USA).cue', 'BlackFire', self.root / 'cache', answers)
        self.assertEqual((cover['data'][:4], asked), (b'\x89PNG', ['BlackFire (USA).png', 'Black Fire (USA).png']))
        for text in (b'../escape.png', b'C:\\x.png', b'<html>404</html>', b'loop.png'):
            answers = {'BlackFire (USA).png': text, 'loop.png': b'loop.png'}
            self.assertIsNone(self.search(self.root / 'BlackFire (USA).cue', 'BlackFire', self.root / 'other', answers)[1], text)

    def test_the_box_of_the_file_s_own_region_is_asked_for_though_another_one_is_there(self):
        cache = self.root / 'cache'
        answers = {'Gex (Europe).png': self.picture(), 'Gex (USA).png': self.picture(90), **self.catalogue('Gex (Europe).png', 'Gex (USA).png')}
        self.assertEqual(self.search(self.root / 'Gex (Europe).cue', 'Gex', cache, answers)[1]['path'].name, 'Gex (Europe).png')
        # no box of its own region anywhere, or no network: the one that is there
        self.assertEqual(self.search(self.root / 'Gex (Japan).cue', 'Gex', cache, {})[1]['source'], 'libretro_cache')
        self.assertEqual(self.search(self.root / 'Gex (US).cue', 'Gex', cache, answers)[1]['path'].name, 'Gex (USA).png')

    def test_a_short_region_tag_chooses_the_box_of_that_region(self):
        names = ['Gex (Europe).png', 'Gex (Japan).png', 'Gex (USA).png']
        for tag, expected in (('US', 2), ('USA', 2), ('EU', 0), ('JP', 1)):
            self.assertEqual(choose_cover(names, f'Gex ({tag}).img', 'Gex', regional_fallback=True, system_id='saturn'), names[expected])
        self.assertEqual(choose_cover(names, 'Virus.img', 'Gex', regional_fallback=True, system_id='saturn'), names[0])      # « us » inside a word says nothing

    def test_the_capcom_boards_find_their_covers_in_the_mame_thumbnails(self):
        # The libretro-thumbnails MAME repository names its images like MAME's descriptions (":" becomes "_", some regions are
        # spelled "Euro" or "US"); the catalogue title of a romset, as the converter passes it, names its image without a list.
        from retrorecomp.cover_sources import SS_SYSTEMS
        from retrorecomp.cps1 import display_title
        self.assertEqual((REPOSITORIES['cps1'], REPOSITORIES['cps2']), ('libretro-thumbnails/MAME',) * 2)
        self.assertEqual((SS_SYSTEMS['cps1'], SS_SYSTEMS['cps2']), (6, 7))
        names = ['Super Street Fighter II_ The New Challengers (World 931005).png', 'Super Street Fighter II Turbo (USA 940223).png',
                 'Dungeons _ Dragons_ Tower of Doom (Euro 940412).png', 'Dungeons _ Dragons_ Tower of Doom (US 940113).png',
                 '1944_ The Loop Master (Japan 000620).png', '19XX_ The War Against Destiny (USA 951207).png',
                 '1941_ Counter Attack (World 900227).png']
        for set_name, title, expected in (('ssf2', 'Super Street Fighter II: The New Challengers (World 931005)', names[0]),
                                          ('ddtod', 'Dungeons & Dragons: Tower of Doom (Europe 940412)', names[2]),
                                          ('1944j', '1944: The Loop Master (Japan 000620)', names[4]),
                                          ('19xxu', '19XX: The War Against Destiny (USA 951207)', names[5]),
                                          ('1941', '1941: Counter Attack (World 900227)', names[6])):
            self.assertEqual(choose_cover(names, set_name, display_title(title), regional_fallback=True, system_id='cps2'), expected, set_name)

    def test_a_capcom_clone_falls_back_to_its_parent_and_a_double_spelling_is_not_ambiguous(self):
        from retrorecomp.artwork import _one_per_name, profile_cover_titles
        # the catalogue offers the set's title, then its parent's, under the optional `cover_titles` capability of the profile
        self.assertEqual(profile_cover_titles('cps2', Path('1944j.zip')),
                         ('1944 - The Loop Master (Japan 000620)', '1944 - The Loop Master (Europe 000620)'))
        self.assertEqual(profile_cover_titles('cps2', Path('not-a-set.zip')), ())
        self.assertEqual(profile_cover_titles('md', Path('Sonic.zip')), ())           # a machine that offers none
        # the MAME repository files some boxes twice: ": " as " - " and as "_ ": one stands for both
        names = ['Street Fighter II - The World Warrior (World 910522).png', 'Street Fighter II_ The World Warrior (World 910522).png',
                 'Street Fighter II - The World Warrior (US 910206).png']
        self.assertEqual(len(_one_per_name(names)), 2)
        title = 'Street Fighter II - The World Warrior (World 910522)'
        with self.assertRaises(ArtworkError):                                   # still refused for local images, which never go through _one_per_name
            choose_cover(names, title, title)
        self.assertEqual(choose_cover(_one_per_name(names), 'sf2', title, system_id='cps1', extra_titles=(title,)),
                         'Street Fighter II - The World Warrior (World 910522).png')
        # an ambiguous first try does not stop the extra names
        self.assertEqual(choose_cover(names, title, title, extra_titles=('Street Fighter II - The World Warrior (US 910206)',)),
                         'Street Fighter II - The World Warrior (US 910206).png')
        with self.assertRaises(ArtworkError):
            choose_cover(names, title, title, extra_titles=('Nothing Like It',))         # none of the extra names finds one: the refusal stands

    def test_no_fuzzy_matching_between_sequels_and_ambiguous_editions(self):
        names = ["Sonic (USA).png", "Sonic 2 (Europe).png"]
        self.assertEqual(choose_cover(names, "Sonic 2 (Europe)", "Sonic 2"), names[1])
        self.assertIsNone(choose_cover(names, "Sonic 3", "Sonic 3"))
        with self.assertRaises(ArtworkError):
            choose_cover(["Game (USA).png", "Game (Japan).png"], "Game", "Game")
        self.assertEqual(choose_cover(["Game (USA).png", "Game (Japan).png"], "Game (USA, Europe)", "Game"), "Game (USA).png")
        self.assertEqual(choose_cover(["Factory Panic (Europe, Brazil) (En).png",
                                       "Factory Panic (Europe, Brazil).png"],
                                      "Factory Panic (Europe)", "Factory Panic"),
                         "Factory Panic (Europe, Brazil).png")

    def test_online_download_is_cached_and_then_works_offline(self):
        with patch("retrorecomp.artwork._get", return_value=png()) as request:
            report = prepare_icon(self.game, self.rom, "Game", self.art)
        self.assertTrue(report["embedded"])
        self.assertEqual(report["source"], "libretro")
        self.assertIn("Game%20%28Europe%29.png", request.call_args.args[0])
        with patch("retrorecomp.artwork._get", side_effect=AssertionError("cached art must work offline")):
            cached = prepare_icon(self.game, self.rom, "Game", self.art, online=False)
        self.assertEqual(cached["source"], "libretro_cache")
        self.assertEqual(cached["icon_sha256"], report["icon_sha256"])

    def test_online_regional_front_fallback_never_confuses_sequels(self):
        names = ['Mortal Kombat (World).png', 'Mortal Kombat II (Europe).png',
                 'Mortal Kombat II (Japan).png', 'Mortal Kombat II (World).png']
        self.assertEqual(choose_cover(names, 'Mortal Kombat II (USA)', 'Mortal Kombat II',
                                     regional_fallback=True), 'Mortal Kombat II (World).png')
        self.assertIsNone(choose_cover(names, 'Mortal Kombat 3 (USA)', 'Mortal Kombat 3',
                                      regional_fallback=True))
        road = ['Road Rash II (USA) (Genesis Mini).png',
                'Road Rash II (USA, Europe) (RR206).png',
                'Road Rash II (USA, Europe) (RR205).png']
        self.assertEqual(choose_cover(road, 'Road Rash II (USA)', 'Road Rash II',
                                     regional_fallback=True), road[2])
        with self.assertRaises(ArtworkError):
            choose_cover(names, 'Mortal Kombat II (USA)', 'Mortal Kombat II')
        self.assertEqual(choose_cover(['Castle of Illusion Starring Mickey Mouse (World).png'],
                                      'Castle of Illusion', 'Castle of Illusion'),
                         'Castle of Illusion Starring Mickey Mouse (World).png')
        self.assertEqual(choose_cover(['Legend of Zelda, The - A Link to the Past (USA).png'],
                                      'The Legend of Zelda - A Link to the Past (USA)',
                                      'The Legend of Zelda - A Link to the Past'),
                         'Legend of Zelda, The - A Link to the Past (USA).png')

    def test_automatic_online_cover_beats_local_composition_and_is_reused(self):
        self.art.mkdir()
        source = self.art / 'Game (Europe).png'
        # A valid local mixed-media image also cannot outrank a downloaded box.
        out = BytesIO(); Image.new('RGB', (800, 300), 'blue').save(out, format='PNG')
        source.write_bytes(out.getvalue())
        before = source.read_bytes()
        with patch('retrorecomp.artwork._get', return_value=png()) as client:
            cover = resolve_cover(self.rom, 'Game', self.art, settings=defaults(), emit=lambda _: None)
        self.assertEqual(cover['source'], 'libretro')
        self.assertEqual(cover['style'], 'front')
        self.assertEqual(client.call_count, 1)
        self.assertEqual(source.read_bytes(), before)
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('validated download should be reused')):
            cached = resolve_cover(self.rom, 'Game', self.art, settings=defaults(), emit=lambda _: None)
        self.assertEqual(cached['source'], 'libretro_cache')
        self.assertEqual(cached['data'], cover['data'])

    def test_explicit_selection_wins_even_when_online_is_enabled(self):
        self.art.mkdir()
        selected = self.art / 'Chosen.png'
        selected.write_bytes(png())
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('honor the manual choice')):
            cover = resolve_cover(self.rom, 'Game', self.art, explicit=selected, settings=defaults())
        self.assertEqual(cover['source'], 'explicit')
        self.assertEqual(cover['data'], selected.read_bytes())

    def test_local_fallback_precedes_screenshots_when_online_boxes_fail(self):
        self.art.mkdir()
        selected = self.art / 'Game (Europe).png'
        selected.write_bytes(png())
        requests = []
        def unavailable(url, maximum):
            requests.append(url)
            raise urllib.error.URLError('offline')
        with patch('retrorecomp.artwork._get', side_effect=unavailable):
            cover = resolve_cover(self.rom, 'Game', self.art, settings=defaults(), emit=lambda _: None)
        self.assertEqual(cover['source'], 'local')
        self.assertTrue(requests)
        self.assertTrue(all('Named_Titles' not in url and 'Named_Snaps' not in url for url in requests))

    def test_ambiguous_local_editions_do_not_block_an_exact_online_cover(self):
        self.art.mkdir()
        for name in ('Game (USA).png', 'Game (Japan).png'):
            (self.art / name).write_bytes(png())
        with patch('retrorecomp.artwork._get', return_value=png()):
            cover = resolve_cover(self.rom, 'Game', self.art, settings=defaults(), emit=lambda _: None)
        self.assertEqual(cover['source'], 'libretro')

    def test_separate_data_cache_does_not_write_to_user_boxart(self):
        cache = self.root / "datas/BoxArt"
        with patch("retrorecomp.artwork._get", return_value=png()):
            report = prepare_icon(self.game, self.rom, "Game", self.art, cache_directory=cache)
        self.assertTrue(report["embedded"])
        self.assertFalse(self.art.exists())
        self.assertTrue(Path(report["image"]).is_relative_to(cache))
        with patch("retrorecomp.artwork._get", side_effect=AssertionError("offline cache must not connect")):
            cached = prepare_icon(self.game, self.rom, "Game", self.art, online=False, cache_directory=cache)
        self.assertEqual(cached["source"], "libretro_cache")

    def test_regeneration_reuses_downloads_for_every_console_after_rom_rename(self):
        for system in REPOSITORIES:
            with self.subTest(console=system):
                folder = self.root / system
                folder.mkdir()
                rom = folder / ('Game (Europe).' + system)
                rom.write_bytes(b'authored fixture ' + system.encode())
                build = folder / 'build'; build.mkdir()
                with patch('retrorecomp.paths.data_directory', return_value=self.root / 'datas'):
                    cache = boxart_cache_directory(system)
                self.assertEqual(cache, self.root / 'datas/BoxArt' / system)
                out = BytesIO(); Image.new('RGB', (96, 120), (len(system) * 40, 60, 90)).save(out, format='PNG')
                with patch('retrorecomp.artwork._get', return_value=out.getvalue()) as client:
                    first = prepare_icon(build, rom, 'Game', self.art, cache_directory=cache,
                                         system_id=system, settings=defaults(), emit=lambda _: None)
                self.assertTrue(first['embedded'])
                self.assertEqual(client.call_count, 1)
                saved = next((cache / 'Saved').glob('*.json'))
                record = json.loads(saved.read_text())
                self.assertEqual(record['rom_sha256'], hashlib.sha256(rom.read_bytes()).hexdigest())
                self.assertEqual(record['system_id'], system)
                self.assertFalse(Path(record['image']).is_absolute())
                moved = folder / 'Completely renamed ROM.rom'
                rom.rename(moved)
                regenerated = folder / 'new-build'; regenerated.mkdir()
                settings = defaults()
                settings['accounts']['thegamesdb']['apikey'] = 'fixture-key'
                settings['revision'] = 'changed-fixture-settings'
                with patch('retrorecomp.artwork._get', side_effect=AssertionError('no network on regeneration')), \
                        patch('retrorecomp.artwork.fetch', side_effect=AssertionError('no API on regeneration')), \
                        patch.object(Path, 'rglob', side_effect=AssertionError('saved identity avoids directory scans')):
                    reused = prepare_icon(regenerated, moved, 'New display title', self.art,
                                          cache_directory=cache, system_id=system, settings=settings,
                                          emit=lambda _: None)
                self.assertEqual(reused['source'], 'libretro_cache')
                self.assertEqual(reused['icon_sha256'], first['icon_sha256'])
                self.assertFalse(self.art.exists())

    def test_saved_download_survives_a_move_of_the_converter_cache(self):
        self.rom.write_bytes(b'authored ROM for portable cover cache')
        cache = self.root / 'datas/BoxArt/sms'
        with patch('retrorecomp.artwork._get', return_value=png()):
            original = resolve_cover(self.rom, 'Game', self.art, cache_directory=cache,
                                     settings=defaults(), emit=lambda _: None)
        moved = self.root / 'moved-cache'
        cache.rename(moved)
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('cache paths are relative')):
            reused = resolve_cover(self.rom, 'Game', self.art, cache_directory=moved,
                                   settings=defaults(), emit=lambda _: None)
        self.assertEqual(reused['data'], original['data'])
        self.assertTrue(reused['path'].is_relative_to(moved.resolve()))

    def test_damaged_saved_images_are_recovered_by_a_new_download(self):
        self.rom.write_bytes(b'authored ROM for cover integrity')
        for corrupt in (b'not an image', png() + b'changed valid image bytes'):
            with self.subTest(corrupt=corrupt[:12]), tempfile.TemporaryDirectory() as temp:
                cache = Path(temp)
                with patch('retrorecomp.artwork._get', return_value=png()):
                    original = resolve_cover(self.rom, 'Game', self.art, cache_directory=cache,
                                             settings=defaults(), emit=lambda _: None)
                original['path'].write_bytes(corrupt)
                with patch('retrorecomp.artwork._get', return_value=png()) as client:
                    repaired = resolve_cover(self.rom, 'Game', self.art, cache_directory=cache,
                                             settings=defaults(), emit=lambda _: None)
                self.assertEqual(client.call_count, 1)
                self.assertEqual(repaired['data'], original['data'])
                self.assertEqual(repaired['path'].read_bytes(), original['data'])

    def test_empty_offline_cache_creates_no_files(self):
        self.rom.write_bytes(b'authored ROM without artwork')
        cache = self.root / 'absent-cache'
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('offline')):
            with self.assertRaises(ArtworkError):
                resolve_cover(self.rom, 'Game', self.art, cache_directory=cache,
                              online=False, settings=defaults(), emit=lambda _: None)
        self.assertFalse(cache.exists())
        self.assertFalse(self.art.exists())

    def test_catalog_fallback_keeps_exact_title(self):
        missing = urllib.error.HTTPError("url", 404, "Not Found", {}, None)
        catalog = json.dumps({'truncated': False, 'tree': [
            {"type": "blob", "path": "Game (World).png"},
            {"type": "blob", "path": "Game II (World).png"},
            {"type": "blob", "path": "../escape.png"}]}).encode()
        root = json.dumps({'tree': [{'type': 'tree', 'path': 'Named_Boxarts', 'sha': 'a' * 40},
                                    {'type': 'tree', 'path': 'Named_Snaps', 'sha': 'b' * 40}]}).encode()
        with patch("retrorecomp.artwork._get", side_effect=[missing, root, catalog, png()]) as request:
            report = prepare_icon(self.game, self.rom, "Game", self.art)
        self.assertTrue(report["embedded"])
        self.assertEqual(Path(report["image"]).name, "Game (World).png")
        self.assertEqual(request.call_count, 4)
        # the category's own folder, from the root's listing: no recursive tree (a large repository refuses it)
        self.assertTrue(request.call_args_list[1].args[0].endswith('/git/trees/HEAD'))
        self.assertTrue(request.call_args_list[2].args[0].endswith('/git/trees/' + 'a' * 40))
        self.assertFalse(any('thumbnails.libretro.com' in call.args[0] for call in request.call_args_list))

    def test_a_host_that_stops_answering_is_skipped_for_the_rest_of_the_queue(self):
        # libretro's own thumbnail server answers « not found » to everything (20 Nov 2026): never asked. GitHub not answering
        # twice in a row is skipped by every later search of the process, so a queue pays two timeouts, not one per game.
        from retrorecomp import cover_sources
        with patch('retrorecomp.artwork._get', side_effect=urllib.error.URLError('blocked')) as client:
            for _ in range(4):
                report = prepare_icon(self.game, self.rom, 'Game', self.art, emit=lambda text: None)
                self.assertEqual(report["stand_in"], "cartridge")
        self.assertFalse(any('thumbnails.libretro.com' in call.args[0] for call in client.call_args_list))
        # two hosts (the raw files and the API), each asked HOST_FAILURES times, then neither again
        self.assertEqual(client.call_count, 2 * cover_sources.HOST_FAILURES)
        self.assertFalse(cover_sources.host_open('raw.githubusercontent.com'))
        self.assertFalse(cover_sources.host_open('api.github.com'))
        cover_sources.reset_hosts()
        self.assertTrue(cover_sources.host_open('raw.githubusercontent.com'))

    def test_trailing_article_matches_the_exact_regional_cover(self):
        names = ['Revenge of Shinobi, The (USA).png',
                 'Revenge of Shinobi, The (USA, Europe).png',
                 'Revenge of Shinobi, The (USA, Europe) (Rev A).png']
        self.assertEqual(choose_cover(names, 'The Revenge of Shinobi (USA)', 'The Revenge of Shinobi'), names[0])

    def test_githubs_hourly_limit_is_remembered_and_said(self):
        # A 403 from GitHub's API with its reset time: the catalogues are not asked again until then (the exact file name
        # still is, from raw files), the log says when, and a boxes-only search says it in its error.
        from retrorecomp import artwork, cover_sources
        import time as clock
        returns = clock.time() + 1800
        asked, said = [], []

        def request(url, maximum):
            asked.append(url)
            if 'api.github.com' in url:
                raise urllib.error.HTTPError(url, 403, 'rate limited', {'X-RateLimit-Reset': str(int(returns))}, None)
            raise urllib.error.HTTPError(url, 404, 'missing', {}, None)
        with patch('retrorecomp.artwork._get', side_effect=request):
            with self.assertRaises(artwork.QuotaError):
                resolve_cover(self.rom, 'Game', self.art, settings=defaults(), emit=said.append, boxes_only=True)
            first = len(asked)
            with self.assertRaises(artwork.QuotaError):
                resolve_cover(self.root / 'Other (Europe).sms', 'Other', self.art, settings=defaults(),
                              emit=said.append, boxes_only=True)
        self.assertAlmostEqual(cover_sources.quota_returns('api.github.com'), int(returns), delta=1)
        self.assertEqual(sum('api.github.com' in url for url in asked), 1)        # asked once, then remembered
        self.assertEqual(len(asked) - first, 1)                                   # only the raw file the second time
        self.assertTrue(any("GitHub's hourly limit" in line for line in said))
        self.assertFalse(any('Named_Titles' in url or 'Named_Snaps' in url for url in asked))   # boxes only

    def test_a_boxes_only_search_never_asks_for_title_screens(self):
        asked = []

        def request(url, maximum):
            asked.append(url)
            raise urllib.error.HTTPError(url, 404, 'missing', {}, None)
        root = json.dumps({'tree': [{'type': 'tree', 'path': name, 'sha': c * 40}
                                    for name, c in (('Named_Boxarts', 'a'), ('Named_Titles', 'b'), ('Named_Snaps', 'c'))]})
        def answer(url, maximum):
            if url.endswith('/git/trees/HEAD'):
                asked.append(url)
                return root.encode()
            if '/git/trees/' in url:
                asked.append(url)
                return json.dumps({'truncated': False, 'tree': [{'type': 'blob', 'path': 'Unrelated (Japan).png'}]}).encode()
            return request(url, maximum)
        with patch('retrorecomp.artwork._get', side_effect=answer):
            with self.assertRaises(ArtworkError):
                resolve_cover(self.rom, 'Game', self.art, settings=defaults(), emit=lambda _: None, boxes_only=True)
        self.assertTrue(asked)
        self.assertFalse(any('Named_Titles' in url or 'Named_Snaps' in url or 'b' * 40 in url or 'c' * 40 in url
                             for url in asked))

    def test_title_screen_fallback_is_reused_online_and_offline(self):
        def request(url, maximum):
            if '/Named_Titles/Game%20%28Europe%29.png' in url:
                return png()
            if 'git/trees/' in url:
                return b'{"truncated":false,"tree":[]}'
            raise urllib.error.HTTPError(url, 404, 'missing', {}, None)
        with patch('retrorecomp.artwork._get', side_effect=request) as client:
            report = prepare_icon(self.game, self.rom, 'Game', self.art, emit=lambda text: None)
        self.assertTrue(report['embedded'])
        self.assertEqual(report['media_style'], 'title')
        self.assertFalse(any('/Named_Snaps/' in call.args[0] for call in client.call_args_list))
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('offline')):
            cached = prepare_icon(self.game, self.rom, 'Game', self.art, online=False, emit=lambda text: None)
        self.assertEqual(cached['media_style'], 'title')
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('regeneration reuses saved artwork')):
            reused = prepare_icon(self.game, self.rom, 'Game', self.art, emit=lambda text: None)
        self.assertEqual(reused['media_style'], 'title')
        self.assertEqual(reused['icon_sha256'], report['icon_sha256'])
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('offline')):
            offline = prepare_icon(self.game, self.rom, 'Game', self.art, online=False, emit=lambda text: None)
        self.assertEqual(offline['media_style'], 'title')

    def test_snapshot_is_last_resort_and_never_matches_a_sequel(self):
        for correct_title in (True, False):
            with self.subTest(correct_title=correct_title), tempfile.TemporaryDirectory() as temp:
                directory = Path(temp)
                def request(url, maximum):
                    if correct_title and '/Named_Snaps/Game%20%28Europe%29.png' in url:
                        return png()
                    if 'git/trees/' in url:
                        return json.dumps({'truncated': False, 'tree': [
                            {'type': 'blob', 'path': category + '/Game II (Europe).png'}
                            for category in ('Named_Boxarts', 'Named_Titles', 'Named_Snaps')]}).encode()
                    raise urllib.error.HTTPError(url, 404, 'missing', {}, None)
                with patch('retrorecomp.artwork._get', side_effect=request):
                    report = prepare_icon(self.game, self.rom, 'Game', directory, emit=lambda text: None)
                self.assertEqual('stand_in' not in report, correct_title)
                if correct_title:
                    self.assertEqual(report['media_style'], 'snapshot')

    def test_invalid_remote_image_and_network_failure_do_not_block_conversion(self):
        for failure in (b"<html>not a cover</html>", urllib.error.URLError("offline")):
            with patch("retrorecomp.artwork._get", **({"side_effect": failure} if isinstance(failure, Exception) else {"return_value": failure})):
                report = prepare_icon(self.game, self.rom, "Game", self.art)
            self.assertEqual(report["stand_in"], "cartridge")
            self.assertIn("warning", report)
            self.assertFalse((self.art / "Downloaded/Game (Europe).png").exists())

    def test_explicit_image_errors_and_no_cover_remove_resource_selection(self):
        with self.assertRaises(ArtworkError):
            prepare_icon(self.game, self.rom, "Game", self.art, explicit=self.root / "missing.png")
        self.art.mkdir()
        (self.art / "Game (Europe).png").write_bytes(png())
        self.assertTrue(prepare_icon(self.game, self.rom, "Game", self.art, online=False)["embedded"])
        with patch("retrorecomp.artwork._get", side_effect=AssertionError("disabled art must not use the network")):
            report = prepare_icon(self.game, self.rom, "Game", self.art, enabled=False)
        self.assertEqual(report["stand_in"], "cartridge")
        self.assertIn("101 ICON", (self.game / "game_resources.rc").read_text())

    def test_shooting_tag_preserves_source_and_composes_bottom_left_at_each_size(self):
        self.art.mkdir()
        cover = self.art / "Game (Europe).png"
        with Image.open(BytesIO(png())) as blue:
            blue.paste((20,80,240,255), (20,10,80,190))
            buffer = BytesIO(); blue.save(buffer, format="PNG")
        cover.write_bytes(buffer.getvalue())
        before = cover.read_bytes()
        prepare_icon(self.game, self.rom, "Game", self.art, online=False)
        old_icon = (self.game / "game.ico").read_bytes()
        with Image.open(BytesIO(old_icon)) as source:
            originals = {n: source.ico.getimage((n,n)).copy() for n in ICON_SIZES}
        report = prepare_icon(self.game, self.rom, "Game", self.art, online=False, tags=("shooting",))
        self.assertEqual(report["tags"], ["shooting"])
        self.assertNotEqual(old_icon, (self.game / "game.ico").read_bytes())
        self.assertEqual(cover.read_bytes(), before)
        with Image.open(self.game / "game.ico") as source:
            self.assertEqual(source.ico.sizes(), {(n,n) for n in ICON_SIZES})
            for n in ICON_SIZES:
                result = source.ico.getimage((n,n)).convert("RGBA")
                changed = [(x,y) for y in range(n) for x in range(n)
                           if result.getpixel((x,y)) != originals[n].getpixel((x,y))]
                self.assertTrue(changed, n)
                self.assertGreater(min(y for x,y in changed), n//2-1)
                self.assertLess(min(x for x,y in changed), n//2)
                self.assertEqual(result.crop((0,0,n,n//2)).tobytes(), originals[n].crop((0,0,n,n//2)).tobytes())
                if n >= 32:
                    # The outward portion is translucent, without an opaque backing.
                    self.assertTrue(any(0 < result.getpixel((x,y))[3] <= 204 and originals[n].getpixel((x,y))[3] == 0
                                        for y in range(n//2,n) for x in range(n//2)), n)
        # Switching tags off regenerates a clean cover, with no accumulated tag.
        clean = prepare_icon(self.game, self.rom, "Game", self.art, online=False)
        self.assertEqual(clean["tags"], [])
        self.assertEqual((self.game / "game.ico").read_bytes(), old_icon)

    def test_missing_or_invalid_tag_preserves_cover_and_disabled_icons_skip_tags(self):
        self.art.mkdir()
        (self.art / "Game (Europe).png").write_bytes(png())
        for tags in (("shooting",), ("../unknown",)):
            report = prepare_icon(self.game, self.rom, "Game", self.art, online=False,
                                  tags=tags, tag_directory=self.root / "missing-tags")
            self.assertTrue(report["embedded"])
            self.assertEqual(report["tags"], [])
            self.assertIn("tag_warnings", report)
        disabled = prepare_icon(self.game, self.rom, "Game", self.art, enabled=False, tags=("shooting",))
        self.assertEqual((disabled["source"], disabled["stand_in"]), ("disabled", "cartridge"))
        self.assertEqual(disabled["tags"], [])
        self.assertIn("101 ICON", (self.game / "game_resources.rc").read_text())

    @unittest.skipUnless(os.name == "nt", "Windows curl transport")
    def test_frozen_windows_https_transport_checks_status_and_size(self):
        body = png()
        success = subprocess.CompletedProcess([], 0, body + b"200", b"")
        with patch("retrorecomp.artwork.sys.frozen", True, create=True), patch("retrorecomp.artwork.subprocess.run", return_value=success) as client:
            self.assertEqual(_get("https://example.test/cover.png", len(body)), body)
            self.assertFalse(client.call_args.kwargs.get("shell", False))
            self.assertIn("--proto-redir", client.call_args.args[0])
            self.assertIn("--max-filesize", client.call_args.args[0])
        missing = subprocess.CompletedProcess([], 22, b"404", b"")
        with patch("retrorecomp.artwork.sys.frozen", True, create=True), patch("retrorecomp.artwork.subprocess.run", return_value=missing):
            with self.assertRaises(urllib.error.HTTPError) as error:
                _get("https://example.test/missing.png", 100)
            self.assertEqual(error.exception.code, 404)
            error.exception.close()
        too_large = subprocess.CompletedProcess([], 63, b"200", b"")
        with patch("retrorecomp.artwork.sys.frozen", True, create=True), patch("retrorecomp.artwork.subprocess.run", return_value=too_large):
            with self.assertRaises(ArtworkError):
                _get("https://example.test/large.png", 100)


if __name__ == "__main__":
    unittest.main()
