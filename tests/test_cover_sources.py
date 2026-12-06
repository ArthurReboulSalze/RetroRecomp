from io import BytesIO
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import urllib.error
import urllib.parse
import zlib

from PIL import Image

from retrorecomp import cover_sources as api
from retrorecomp.artwork import ArtworkError, _atomic, _catalog, _public_url, normalized, prepare_icon, resolve_cover
from retrorecomp.cover_settings import CONFIG_NAME, defaults, load_settings, save_settings


def png(transparent=False, size=(120, 180)):
    image = Image.new('RGBA', size, (20, 80, 200, 255))
    if transparent:
        image.putpixel((0, 0), (0, 0, 0, 0))
    buffer = BytesIO(); image.save(buffer, format='PNG')
    return buffer.getvalue()


class CoverSourceTests(unittest.TestCase):
    def setUp(self):
        from retrorecomp import cover_sources as _hosts
        _hosts.reset_hosts()      # the hosts' health is shared by the process: each test starts clean
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.rom = self.root / 'Game (Europe).gb'
        self.rom.write_bytes(b'authored test ROM data')
        self.game = self.root / 'build'; self.game.mkdir()
        self.art = self.root / 'BoxArt'
        self.settings = defaults()
        api._tokens.clear(); api._platforms.clear(); api._cooldown.clear()
        # Timing itself is exercised by the provider lock; don't delay fixtures.
        self.patch_clock = patch.object(api.time, 'sleep')
        self.patch_clock.start(); self.addCleanup(self.patch_clock.stop)

    def fetch(self, provider, account, responses, **options):
        with patch.object(api, 'request', side_effect=responses) as client:
            result = api.fetch(provider, account, self.rom, 'Game', 'gb', normalize=normalized, **options)
        return result, client

    def ss_game(self, **overrides):
        game = {'id': 1, 'systeme': {'id': '9'}, 'noms': [{'text': 'Game'}], 'medias': [
            {'type': 'ss', 'url': 'https://api.screenscraper.fr/screenshot'},
            {'type': 'box-2D', 'region': 'eu', 'url': 'https://api.screenscraper.fr/front'},
            {'type': 'box-3D', 'region': 'eu', 'url': 'https://api.screenscraper.fr/box?devpassword=secret&sspassword=private'}]}
        game.update(overrides)
        return json.dumps({'response': {'jeu': game}}).encode()

    def test_default_settings_create_no_files_and_skip_unconfigured_services(self):
        self.assertEqual(load_settings(self.root), defaults())
        self.assertFalse(load_settings(self.root)['box_3d'])
        self.assertFalse((self.root / CONFIG_NAME).exists())
        with patch.object(api, 'request', side_effect=AssertionError('no API credentials')):
            for provider in api.PROVIDERS:
                self.assertIsNone(api.fetch(provider, {}, self.rom, 'Game', 'gb', normalize=normalized))

    @unittest.skipUnless(os.name == 'nt', 'Windows DPAPI')
    def test_saved_accounts_are_encrypted_and_round_trip_without_public_preferences(self):
        self.settings['accounts']['igdb'] = {'client_id': 'synthetic-id', 'client_secret': 'synthetic-secret'}
        self.settings['accounts']['screenscraper']['sspassword'] = 'synthetic-user-password'
        save_settings(self.settings, self.root)
        stored = (self.root / CONFIG_NAME).read_text()
        for text in ('synthetic-id', 'synthetic-secret', 'synthetic-user-password'):
            self.assertNotIn(text, stored)
        restored = load_settings(self.root)
        self.assertEqual(restored['accounts'], self.settings['accounts'])
        self.assertEqual(restored['box_3d'], self.settings['box_3d'])
        self.assertTrue(restored['revision'])
        self.assertFalse((self.root / 'Retro-Recomp.json').exists())

    def test_corrupt_protected_accounts_use_safe_defaults(self):
        (self.root / CONFIG_NAME).write_text(json.dumps({'box_3d': False, 'protected_accounts': '!secret!'}))
        settings = load_settings(self.root)
        self.assertFalse(settings['box_3d'])
        self.assertTrue(settings['credential_error'])
        self.assertEqual(settings['accounts'], defaults()['accounts'])

    def test_screen_scraper_prefers_real_3d_and_never_returns_authenticated_url(self):
        account = {'devid': 'id', 'devpassword': 'secret'}
        result, client = self.fetch('screenscraper', account, [self.ss_game(), png(transparent=True)], prefer3d=True)
        self.assertEqual(result.style, 'box3d')
        self.assertIsNone(result.url)
        self.assertNotIn('secret', result.source_page)
        self.assertIn('systemeid=9', client.call_args_list[0].args[0])
        self.assertIn('sha1=', client.call_args_list[0].args[0])
        self.assertNotIn('authored test ROM data', client.call_args_list[0].args[0])
        self.assertIn('/box?', client.call_args_list[1].args[0])

    def test_screen_scraper_rejects_wrong_platform_and_sequel(self):
        for game in (self.ss_game(systeme={'id': 21}), self.ss_game(noms=[{'text': 'Game II'}])):
            result, client = self.fetch('screenscraper', {'devid': 'id', 'devpassword': 'test'}, [game])
            self.assertIsNone(result)
            self.assertEqual(client.call_count, 1)

    def test_screen_scraper_accepts_documented_nested_box_groups(self):
        response = self.ss_game(medias={'media_boitiers': {'media_boitiers_3d': {
            'media_boitier_3d_eu': 'https://api.screenscraper.fr/box'}}})
        result, _ = self.fetch('screenscraper', {'devid': 'id', 'devpassword': 'test'}, [response, png()], prefer3d=True)
        self.assertEqual(result.style, 'box3d')

    def test_screenscraper_prefers_larger_real_box_and_drops_thumbnail_limits(self):
        response = self.ss_game(medias=[
            {'type': 'box-3D', 'region': 'eu', 'width': '120', 'height': '180',
             'format': 'png', 'url': 'https://api.screenscraper.fr/small'},
            {'type': 'box-3D', 'region': 'eu', 'width': '800', 'height': '1200',
             'format': 'png', 'url': 'https://api.screenscraper.fr/large?maxwidth=128&maxheight=128&devpassword=private'},
            {'type': 'box-2D', 'region': 'eu', 'width': '1600', 'height': '2400',
             'url': 'https://api.screenscraper.fr/front'}])
        result, client = self.fetch('screenscraper', {'devid': 'id', 'devpassword': 'test'},
                                    [response, png(size=(800, 1200))], prefer3d=True)
        self.assertEqual(result.style, 'box3d')
        url = client.call_args.args[0]
        self.assertIn('/large?', url)
        self.assertNotIn('maxwidth', url)
        self.assertNotIn('maxheight', url)
        self.assertIn('devpassword=private', url)

    def test_screenscraper_uses_front_when_no_real_box_exists(self):
        response = self.ss_game(medias=[{'type': 'box-2D', 'region': 'eu',
                               'url': 'https://api.screenscraper.fr/front'}])
        result, client = self.fetch('screenscraper', {'devid': 'id', 'devpassword': 'test'}, [response, png()], prefer3d=True)
        self.assertEqual(result.style, 'front')
        self.assertTrue(client.call_args.args[0].endswith('/front'))

    def test_screenscraper_defaults_to_front_and_skips_3d_only_media(self):
        account = {'devid': 'id', 'devpassword': 'test'}
        cover, client = self.fetch('screenscraper', account, [self.ss_game(), png()])
        self.assertEqual(cover.style, 'front')
        self.assertTrue(client.call_args.args[0].endswith('/front'))
        only_box = self.ss_game(medias=[{'type': 'box-3D', 'region': 'eu',
                                       'url': 'https://api.screenscraper.fr/box'}])
        cover, client = self.fetch('screenscraper', account, [only_box])
        self.assertIsNone(cover)
        self.assertEqual(client.call_count, 1)

    def tgdb(self, images=None, platform=4, title='Game'):
        return json.dumps({'data': {'games': [{'id': 7, 'platform': platform, 'game_title': title}]},
            'include': {'boxart': {'base_url': {'large': 'https://cdn.thegamesdb.net/images/large/'},
                'data': {'7': images if images is not None else [
                    {'type': 'screenshot', 'filename': 'screenshot.jpg'},
                    {'type': 'boxart', 'side': 'back', 'filename': 'back.jpg'},
                    {'type': 'boxart', 'side': 'front', 'filename': 'boxart/front/7-1.jpg'}]}}}}).encode()

    def test_thegamesdb_front_only_for_correct_console(self):
        cover, client = self.fetch('thegamesdb', {'apikey': 'test'}, [self.tgdb(), png()])
        self.assertEqual(cover.style, 'front')
        self.assertIn('front/7-1.jpg', client.call_args.args[0])
        self.assertIn('filter%5Bplatform%5D=4', client.call_args_list[0].args[0])
        for response in (self.tgdb(platform=35), self.tgdb(title='Game 2'), self.tgdb(images=[
            {'type': 'boxart', 'side': 'front', 'filename': 'a.jpg'},
            {'type': 'boxart', 'side': 'front', 'filename': 'b.jpg'}])):
            result, client = self.fetch('thegamesdb', {'apikey': 'test'}, [response])
            self.assertIsNone(result)
            self.assertEqual(client.call_count, 1)

    def test_thegamesdb_requests_original_instead_of_large_thumbnail(self):
        response = json.loads(self.tgdb())
        response['include']['boxart']['base_url']['original'] = 'https://cdn.thegamesdb.net/images/original/'
        cover, _ = self.fetch('thegamesdb', {'apikey': 'test'}, [json.dumps(response).encode(), png()])
        self.assertIn('/images/original/', cover.url)

    def test_igdb_twitch_auth_and_platform_filtered_search(self):
        replies = [json.dumps({'access_token': 'synthetic-token', 'expires_in': 3600}).encode(),
            json.dumps([{'id': 33, 'slug': 'gb'}]).encode(),
            json.dumps([{'id': 4, 'name': 'Game', 'platforms': [33], 'cover': {'image_id': 'co_test'}},
                        {'id': 5, 'name': 'Game II', 'platforms': [33], 'cover': {'image_id': 'co_wrong'}},
                        {'id': 6, 'name': 'Game', 'platforms': [64], 'cover': {'image_id': 'co_sms'}}]).encode(), png()]
        result, client = self.fetch('igdb', {'client_id': 'test', 'client_secret': 'test-secret'}, replies)
        self.assertEqual(result.style, 'front')
        self.assertIn('co_test.jpg', result.url)
        self.assertIn('/t_1080p/', result.url)
        self.assertNotIn('test-secret', client.call_args_list[0].args[0])
        self.assertIn(b'grant_type=client_credentials', client.call_args_list[0].kwargs['body'])
        self.assertIn(b'where platforms = (33)', client.call_args_list[2].kwargs['body'])

    def test_http_credentials_never_appear_in_errors_and_refusal_backs_off(self):
        url = 'https://api.thegamesdb.net/?apikey=synthetic-secret'
        error = urllib.error.HTTPError(url, 403, 'synthetic-secret', {}, None)
        with patch.object(api.urllib.request, 'build_opener') as opener:
            opener.return_value.open.side_effect = error
            with self.assertRaises(api.CoverServiceError) as caught:
                api.request(url, 100, private=True)
        self.assertNotIn('synthetic-secret', str(caught.exception))
        self.assertTrue(caught.exception.temporary)
        with patch.object(api, 'request', side_effect=api.CoverServiceError('quota', temporary=True)) as client:
            with self.assertRaises(api.CoverServiceError):
                api.fetch('thegamesdb', {'apikey': 'test'}, self.rom, 'Game', 'gb', normalize=normalized)
            self.assertIsNone(api.fetch('thegamesdb', {'apikey': 'test'}, self.rom, 'Game', 'gb', normalize=normalized))
            self.assertEqual(client.call_count, 1)

    @unittest.skipUnless(os.name == 'nt', 'Windows HTTPS client')
    def test_frozen_https_secrets_are_on_stdin_only(self):
        with patch.object(api.sys, 'frozen', True, create=True), patch.object(api.subprocess, 'run',
            return_value=subprocess.CompletedProcess([], 0, b'{}200', b'')) as client:
            api.request('https://api.thegamesdb.net/?apikey=synthetic-secret', 100, private=True)
        self.assertNotIn('synthetic-secret', str(client.call_args.args))
        self.assertIn(b'synthetic-secret', client.call_args.kwargs['input'])
        self.assertNotIn('--location', client.call_args.args[0])

    def test_provider_failure_falls_back_and_validated_download_works_offline(self):
        self.settings['accounts']['screenscraper'] = {'devid': 'test', 'devpassword': 'test'}
        with patch('retrorecomp.artwork.fetch', side_effect=api.CoverServiceError('unavailable')), \
                patch('retrorecomp.artwork._get', return_value=png()):
            report = prepare_icon(self.game, self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(report['source'], 'libretro')
        self.assertEqual(report['box_style'], 'original')
        with patch('retrorecomp.artwork.fetch', side_effect=AssertionError('offline')), \
                patch('retrorecomp.artwork._get', side_effect=AssertionError('offline')):
            cached = prepare_icon(self.game, self.rom, 'Game', self.art, online=False, settings=self.settings)
        self.assertEqual(report['icon_sha256'], cached['icon_sha256'])

    def test_real_3d_cache_retains_shape_and_sanitized_provenance(self):
        self.settings['box_3d'] = True
        self.settings['accounts']['screenscraper'] = {'devid': 'test', 'devpassword': 'synthetic-secret'}
        remote = api.RemoteCover('screenscraper', png(transparent=True),
            'https://www.screenscraper.fr/gameinfos.php?gameid=1', 'box3d')
        with patch('retrorecomp.artwork.fetch', return_value=remote), \
                patch('retrorecomp.artwork._get', side_effect=AssertionError('API has a cover')):
            report = prepare_icon(self.game, self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(report['box_style'], 'source_3d')
        self.assertIsNone(report['url'])
        for file in self.art.rglob('*.json'):
            self.assertNotIn('synthetic-secret', file.read_text())
        with patch('retrorecomp.artwork.fetch', side_effect=AssertionError('cached')):
            cached = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(cached['source'], 'screenscraper_cache')

    def test_configuring_a_service_keeps_the_saved_download_without_network_requests(self):
        self.settings['box_3d'] = True
        with patch('retrorecomp.artwork._get', return_value=png()):
            initial = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(initial['source'], 'libretro')
        self.settings['accounts']['screenscraper'] = {'devid': 'test', 'devpassword': 'test'}
        remote = api.RemoteCover('screenscraper', png(transparent=True),
            'https://www.screenscraper.fr/gameinfos.php?gameid=1', 'box3d')
        with patch('retrorecomp.artwork.fetch', return_value=remote) as fetch, \
                patch('retrorecomp.artwork._get', side_effect=AssertionError('public cache already exists')):
            upgraded = resolve_cover(self.rom, 'Game', self.root / 'empty', cache_directory=self.art,
                                     settings=self.settings)
        self.assertEqual(fetch.call_count, 0)
        self.assertEqual(upgraded['source'], 'libretro_cache')
        self.assertEqual(upgraded['data'], initial['data'])

    def test_api_upgrade_failure_keeps_the_valid_existing_cover(self):
        with patch('retrorecomp.artwork._get', return_value=png()):
            initial = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        self.settings['accounts']['thegamesdb']['apikey'] = 'test'
        with patch('retrorecomp.artwork.fetch', side_effect=api.CoverServiceError('offline')), \
                patch('retrorecomp.artwork._get', side_effect=AssertionError('keep valid cover')):
            cached = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(initial['data'], cached['data'])
        with patch('retrorecomp.artwork.fetch', side_effect=AssertionError('configuration already checked')):
            resolve_cover(self.rom, 'Game', self.art, settings=self.settings)

    def test_previous_thumbnail_cache_remains_usable_without_a_new_download(self):
        self.settings['box_3d'] = True
        self.settings['accounts']['screenscraper'] = {'devid': 'test', 'devpassword': 'test'}
        small = api.RemoteCover('screenscraper', png(transparent=True),
                    'https://www.screenscraper.fr/gameinfos.php?gameid=1', 'box3d')
        with patch('retrorecomp.artwork.fetch', return_value=small):
            initial = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        metadata = initial['path'].with_suffix('.png.json')
        record = json.loads(metadata.read_text())
        record.pop('checked_image_policy')
        metadata.write_text(json.dumps(record))
        large = api.RemoteCover('screenscraper', png(transparent=True, size=(800, 1200)),
                    small.source_page, 'box3d')
        with patch('retrorecomp.artwork.fetch', return_value=large) as client:
            upgraded = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(client.call_count, 0)
        with Image.open(BytesIO(upgraded['data'])) as image:
            self.assertEqual(image.size, (120, 180))
        with patch('retrorecomp.artwork.fetch', side_effect=AssertionError('HD source already checked')):
            cached = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(upgraded['data'], cached['data'])

    def cached_box(self):
        self.settings['box_3d'] = True
        self.settings['accounts']['screenscraper'] = {'devid': 'test', 'devpassword': 'test'}
        remote = api.RemoteCover('screenscraper', png(transparent=True),
                                 'https://www.screenscraper.fr/gameinfos.php?gameid=1', 'box3d')
        with patch('retrorecomp.artwork.fetch', return_value=remote):
            return resolve_cover(self.rom, 'Game', self.art, settings=self.settings)

    def test_style_change_downloads_missing_front_and_reuses_the_original_box(self):
        box = self.cached_box()
        for requested, style in ((False, 'front'), (True, 'box3d')):
            self.settings['box_3d'] = requested
            remote = api.RemoteCover('screenscraper', png(transparent=requested), box['source_page'], style)
            with patch('retrorecomp.artwork.fetch', return_value=remote) as client:
                cover = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
            self.assertEqual(cover['style'], style)
            self.assertEqual(client.call_count, 0 if requested else 1)
            if not requested:
                self.assertIs(client.call_args.kwargs['prefer3d'], requested)
            else:
                self.assertEqual(cover['data'], box['data'])
            with patch('retrorecomp.artwork.fetch', side_effect=AssertionError('choice already checked')):
                cached = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
            self.assertEqual(cached['data'], cover['data'])

    def test_cached_box_can_be_replaced_with_public_front_without_accounts(self):
        self.cached_box()
        with patch('retrorecomp.artwork.fetch', side_effect=AssertionError('no accounts')), \
                patch('retrorecomp.artwork._get', return_value=png(size=(800, 1200))) as client:
            cover = resolve_cover(self.rom, 'Game', self.root / 'empty',
                                  cache_directory=self.art, settings=defaults())
        self.assertEqual(cover['source'], 'libretro')
        self.assertEqual(cover['style'], 'front')
        self.assertEqual(client.call_count, 1)
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('already downloaded')):
            cached = resolve_cover(self.rom, 'Game', self.art, settings=defaults())
        self.assertEqual(cached['style'], 'front')

    def test_front_refresh_failure_keeps_box_on_disk_but_does_not_reuse_it(self):
        initial = self.cached_box()
        with patch('retrorecomp.artwork._get', side_effect=urllib.error.URLError('offline')):
            with self.assertRaises(ArtworkError):
                resolve_cover(self.rom, 'Game', self.art, settings=defaults())
        self.assertEqual(initial['path'].read_bytes(), initial['data'])
        record = json.loads(initial['path'].with_suffix('.png.json').read_text())
        self.assertEqual(record['style'], 'box3d')
        self.assertTrue(record['checked_box_3d'])
        with patch('retrorecomp.artwork._get', side_effect=AssertionError('offline use')):
            offline = resolve_cover(self.rom, 'Game', self.art, online=False, settings=defaults())
        self.assertEqual(offline['data'], initial['data'])
        with patch('retrorecomp.artwork._get', return_value=png(size=(800, 1200))):
            front = resolve_cover(self.rom, 'Game', self.art, settings=defaults())
        self.assertEqual(front['style'], 'front')

    def test_previous_failed_style_check_cannot_make_a_3d_cache_fresh(self):
        initial = self.cached_box()
        sidecar = initial['path'].with_suffix('.png.json')
        record = json.loads(sidecar.read_text())
        record.update(checked_box_3d=False, checked_sources=[], settings_revision='')
        sidecar.write_text(json.dumps(record))
        with patch('retrorecomp.artwork._get', return_value=png(size=(800, 1200))):
            front = resolve_cover(self.rom, 'Game', self.art, settings=defaults())
        self.assertEqual(front['style'], 'front')
        self.assertNotEqual(front['data'], initial['data'])

    def test_front_request_ignores_a_provider_returning_a_3d_box(self):
        self.settings['box_3d'] = False
        self.settings['accounts']['screenscraper'] = {'devid': 'test', 'devpassword': 'test'}
        remote = api.RemoteCover('screenscraper', png(transparent=True),
            'https://www.screenscraper.fr/gameinfos.php?gameid=1', 'box3d')
        with patch('retrorecomp.artwork.fetch', return_value=remote), \
                patch('retrorecomp.artwork._get', return_value=png(size=(800, 1200))):
            front = resolve_cover(self.rom, 'Game', self.art, settings=self.settings)
        self.assertEqual(front['source'], 'libretro')
        self.assertEqual(front['style'], 'front')

    def test_front_fallback_keeps_shape_and_pixels_without_a_fabricated_spine(self):
        self.art.mkdir(); (self.art / 'Game (Europe).png').write_bytes(png())
        first = prepare_icon(self.game, self.rom, 'Game', self.art, online=False, settings=self.settings)
        self.assertEqual(first['box_style'], 'original')
        with Image.open(self.game / 'game-icon.png') as image:
            self.assertEqual(image.getpixel((0, 0))[3], 0)
            self.assertEqual(image.size, (256, 256))
            visible = image.crop(image.getchannel('A').getbbox())
            self.assertEqual(visible.height, 256)
            self.assertAlmostEqual(visible.width / visible.height, 2/3, places=2)
            self.assertEqual(visible.getextrema(), ((20, 20), (80, 80), (200, 200), (255, 255)))
        self.settings['box_3d'] = False
        flat = prepare_icon(self.game, self.rom, 'Game', self.art, online=False, settings=self.settings)
        self.assertEqual(flat['box_style'], 'original')
        self.assertEqual(first['icon_sha256'], flat['icon_sha256'])

    def test_high_resolution_source_is_preserved_and_largest_icon_fills_256_pixels(self):
        self.art.mkdir()
        source = png(size=(1200, 1800))
        path = self.art / 'Game (Europe).png'
        path.write_bytes(source)
        report = prepare_icon(self.game, self.rom, 'Game', self.art, online=False, settings=self.settings)
        self.assertEqual(path.read_bytes(), source)
        self.assertEqual(report['image_size'], [1200, 1800])
        self.assertTrue(report['source_resolution_sufficient'])
        self.assertEqual(report['largest_icon_size'], 256)
        with Image.open(self.game / 'game.ico') as icon:
            image = icon.ico.getimage((256, 256))
            bounds = image.getchannel('A').getbbox()
            self.assertEqual(bounds[3] - bounds[1], 256)

    def test_complete_libretro_catalog_keeps_entries_after_1000_and_rejects_truncated_tree(self):
        rows = [{'type': 'blob', 'path': f'Game {n}.png'} for n in range(1100)]
        root = {'tree': [{'type': 'tree', 'path': 'Named_Boxarts', 'sha': 'a' * 40},
                         {'type': 'tree', 'path': 'Named_Snaps', 'sha': 'b' * 40}]}

        def answer(truncated):
            def get(url, maximum):
                if url.endswith('/git/trees/master'):
                    return json.dumps(root).encode()
                if '/git/trees/' in url:
                    return json.dumps({'truncated': truncated, 'tree': rows}).encode()
                raise OSError('no public index in this test')
            return get
        with patch('retrorecomp.artwork._get', side_effect=answer(False)):
            catalog = _catalog(self.art, 'gb')
        self.assertEqual(len(catalog), 1100)
        self.assertIn('Game 1099.png', catalog)
        # a truncated folder listing is refused, and no other server is asked
        (self.art / 'Downloaded' / 'libretro-catalog.json').unlink()
        with patch('retrorecomp.artwork._get', side_effect=answer(True)) as client:
            with self.assertRaises(ArtworkError):
                _catalog(self.art, 'gb')
        self.assertFalse(any('thumbnails.libretro.com' in call.args[0] for call in client.call_args_list))

    def test_public_metadata_drops_authenticated_links(self):
        for query in ('apikey=test', 'devpassword=test', 'sspassword=test', 'access_token=test'):
            self.assertIsNone(_public_url('https://api.example.test/?' + query))
        self.assertEqual(_public_url('https://thegamesdb.net/game.php?id=1'), 'https://thegamesdb.net/game.php?id=1')

    @unittest.skipUnless(os.name == 'nt', 'Windows UNC sources')
    def test_network_artwork_sources_cannot_receive_cache_writes(self):
        network = Path('\\\\example.test\\artwork\\cover.png')
        with patch.object(Path, 'mkdir', side_effect=AssertionError('source collection is read-only')):
            with self.assertRaises(ArtworkError):
                _atomic(network, png())



class ArcadeAndAmigaNames(unittest.TestCase):
    """ArcadeItalia for the arcade sets, never for consoles; WHDLoad archive names as titles (Arthur, 20 Nov 2026)."""

    def setUp(self):
        from retrorecomp import cover_sources as _hosts
        _hosts.reset_hosts()      # the hosts' health is shared by the process: each test starts clean

    def test_an_arcade_set_gets_its_flyer_from_arcadeitalia_by_its_own_name(self):
        answer = {'result': [{'game_name': 'mslug', 'url': 'https://adb.arcadeitalia.net/?mame=mslug',
                              'url_image_flyer': 'https://adb.arcadeitalia.net/?mame=mslug&type=flyer&resize=0'}]}
        with patch('retrorecomp.cover_sources._json', return_value=answer) as query,                 patch('retrorecomp.cover_sources.request', return_value=png(size=(600, 900))) as image:
            cover = api.fetch('arcadeitalia', {}, Path('mslug.zip'), 'Metal Slug', 'ng', normalize=normalized)
        self.assertEqual((cover.provider, cover.style), ('arcadeitalia', 'front'))
        self.assertIn('game_name=mslug', query.call_args.args[1])
        self.assertEqual(image.call_args.args[0], 'https://adb.arcadeitalia.net/?mame=mslug&type=flyer&resize=0')

    def test_arcadeitalia_is_never_asked_for_a_console_or_a_name_that_is_no_mame_set(self):
        with patch('retrorecomp.cover_sources._json', side_effect=AssertionError('not asked')):
            self.assertIsNone(api.fetch('arcadeitalia', {}, Path('Sonic.md'), 'Sonic', 'md', normalize=normalized))
            self.assertIsNone(api.fetch('arcadeitalia', {}, Path('Metal Slug (Japan).zip'), 'Metal Slug', 'ng', normalize=normalized))
        self.assertFalse(api.available('arcadeitalia', 'md'))
        self.assertTrue(all(api.available('arcadeitalia', system) for system in ('cps1', 'cps2', 'ng')))

    @staticmethod
    def arcade_answer(name, flyer=True):
        game = {'game_name': name, 'url': f'https://adb.arcadeitalia.net/?mame={name}'}
        if flyer:
            game['url_image_flyer'] = f'https://adb.arcadeitalia.net/?mame={name}&type=flyer&resize=0'
        return {'result': [game]}

    def test_arcadeitalia_placeholder_and_thumbnails_are_no_cover_and_a_clone_shows_its_parent(self):
        # ArcadeItalia answers every image request: a set without a flyer gets MAME's logo (140 x 105). It is never a cover;
        # the parent's flyer is asked next (the profile's `cover_sets`: the set, then its parent).
        self.assertEqual(api.cover_sets('cps1', Path('ffightu.zip')), ('ffightu', 'ffight'))
        self.assertEqual(api.cover_sets('cps1', Path('Final Fight.zip')), ())     # a file named otherwise offers none
        self.assertEqual(api.cover_sets('md', Path('ffight.zip')), ())            # a console has no sets
        answers = [self.arcade_answer('ffightu'), self.arcade_answer('ffight')]
        with patch('retrorecomp.cover_sources._json', side_effect=answers) as query, \
                patch('retrorecomp.cover_sources.request', side_effect=[png(size=(140, 105)), png(size=(700, 1000))]) as image:
            cover = api.fetch('arcadeitalia', {}, Path('ffightu.zip'), 'Final Fight', 'cps1', normalize=normalized)
        self.assertEqual(cover.url, 'https://adb.arcadeitalia.net/?mame=ffight&type=flyer&resize=0')
        self.assertEqual((query.call_count, image.call_count), (2, 2))
        self.assertFalse(api._flyer(png(size=(150, 190))))
        with patch.object(api.hashlib, 'sha256') as digest:
            digest.return_value.hexdigest.return_value = api.ARCADEITALIA_PLACEHOLDER
            self.assertFalse(api._flyer(png(size=(700, 1000))))
        with patch('retrorecomp.cover_sources._json', side_effect=[self.arcade_answer('ffightu', False),
                                                                   self.arcade_answer('ffight', False)]), \
                patch('retrorecomp.cover_sources.request', side_effect=AssertionError('no image without a flyer')):
            self.assertIsNone(api.fetch('arcadeitalia', {}, Path('ffightu.zip'), 'Final Fight', 'cps1', normalize=normalized))

    def test_screenscraper_looks_a_disc_up_by_name_and_size_without_reading_it(self):
        with tempfile.TemporaryDirectory() as folder:
            disc = Path(folder) / 'Game (USA).bin'
            disc.write_bytes(b'authored')
            game = {'id': 1, 'systeme': {'id': '57'}, 'noms': [{'text': 'Game'}],
                    'medias': [{'type': 'box-2D', 'region': 'us', 'url': 'https://api.screenscraper.fr/front'}]}
            with patch.object(api, 'SS_HASHED_BYTES', 4), \
                    patch.object(Path, 'read_bytes', side_effect=AssertionError('a disc is never read whole')), \
                    patch.object(api, 'request', side_effect=[json.dumps({'response': {'jeu': game}}).encode(), png()]) as client:
                cover = api.fetch('screenscraper', {'devid': 'test', 'devpassword': 'test'}, disc, 'Game', 'psx',
                                  normalize=normalized)
        query = client.call_args_list[0].args[0]
        self.assertNotIn('crc=', query)
        self.assertNotIn('sha1=', query)
        self.assertIn('romtaille=8', query)
        self.assertEqual(cover.style, 'front')

    def test_the_service_name_is_the_world_name_then_europes_and_only_a_hash_vouches_for_it(self):
        names = [{'region': 'jp', 'text': 'Nihon'}, {'region': 'us', 'text': 'Game US'}, {'region': 'eu', 'text': 'Game EU'}]
        self.assertEqual(api.game_name(names), 'Game EU')
        self.assertEqual(api.game_name([{'region': 'wor', 'text': 'Game World'}, *names]), 'Game World')
        self.assertEqual(api.game_name([{'region': 'jp', 'text': 'Nihon'}]), 'Nihon')
        self.assertEqual(api.game_name({'nom_us': 'Game US'}), 'Game US')
        self.assertEqual(api.game_name([{'text': ''}, 'x', None]), '')
        # By name only (nothing hashed), the title is not vouched for: the file's own name matched, it adds nothing.
        with tempfile.TemporaryDirectory() as folder:
            rom = Path(folder) / 'Game.gb'
            rom.write_bytes(b'authored cartridge bytes')
            game = {'id': 1, 'systeme': {'id': '9'}, 'noms': [{'region': 'eu', 'text': 'Game'}],
                    'medias': [{'type': 'box-2D', 'region': 'eu', 'url': 'https://api.screenscraper.fr/front'}]}
            for rom_record, wanted in (({}, ''), ({'romsha1': hashlib.sha1(rom.read_bytes()).hexdigest()}, 'Game')):
                game['rom'] = rom_record
                with patch.object(api, 'request', side_effect=[json.dumps({'response': {'jeu': game}}).encode(), png()]):
                    cover = api.fetch('screenscraper', {'devid': 'test', 'devpassword': 'test'}, rom, 'Game', 'gb',
                                      normalize=normalized)
                self.assertEqual(cover.title, wanted)

    def test_screenscraper_knows_a_file_by_its_identity(self):
        # jeuInfos.php is asked with the dump's name, size, CRC, MD5 and SHA-1: the dump inside a ZIP of one file, the first
        # disk of a playlist; an arcade set's ZIP or a ZIP of several files by name and size only.
        import hashlib as digests
        import zipfile
        dump = b'authored cartridge bytes'
        game = {'id': 1, 'systeme': {'id': '9'}, 'noms': [{'text': 'Other Name'}],
                'rom': {'romsha1': digests.sha1(dump).hexdigest()},
                'medias': [{'type': 'box-2D', 'region': 'eu', 'url': 'https://api.screenscraper.fr/front'}]}
        answer = json.dumps({'response': {'jeu': game}}).encode()

        def ask(rom, system='gb', systeme=None):
            if systeme:
                game['systeme'] = {'id': systeme}
            with patch.object(api, 'request', side_effect=[json.dumps({'response': {'jeu': game}}).encode(), png()]) as client:
                cover = api.fetch('screenscraper', {'devid': 'test', 'devpassword': 'test'}, rom, 'Game', system,
                                  normalize=normalized)
            return cover, urllib.parse.parse_qs(urllib.parse.urlsplit(client.call_args_list[0].args[0]).query)

        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            packed = folder / 'Game.zip'
            with zipfile.ZipFile(packed, 'w') as archive:
                archive.writestr('Game (Europe).gb', dump)
            cover, query = ask(packed)
            self.assertIsNotNone(cover)            # the hash confirms the game although its name differs
            self.assertEqual(cover.title, 'Other Name')          # ... and the service's name of it comes with the picture
            self.assertEqual(query['romnom'], ['Game (Europe).gb'])
            self.assertEqual(query['md5'], [digests.md5(dump).hexdigest()])
            self.assertEqual(query['crc'], [f'{zlib.crc32(dump) & 0xffffffff:08X}'])
            self.assertEqual(query['romtaille'], [str(len(dump))])
            disk = folder / 'Game (Disk 1 of 2).dim'
            disk.write_bytes(dump)
            (folder / 'Game.m3u').write_text('# set\nGame (Disk 1 of 2).dim\nGame (Disk 2 of 2).dim\n', encoding='utf-8')
            _, query = ask(folder / 'Game.m3u', 'x68', '79')
            self.assertEqual((query['romnom'], query['md5']), (['Game (Disk 1 of 2).dim'], [digests.md5(dump).hexdigest()]))
            arcade = folder / 'ffight.zip'
            with zipfile.ZipFile(arcade, 'w') as archive:
                archive.writestr('ff_36.11f', dump)
            game['noms'] = [{'text': 'Final Fight'}]
            _, query = ask(arcade, 'cps1', '6')
            self.assertEqual(query['romnom'], ['ffight.zip'])
            self.assertNotIn('md5', query)
            self.assertNotIn('crc', query)

    def test_a_service_that_stops_answering_is_skipped_but_a_refusal_or_a_miss_is_not_a_failure(self):
        from retrorecomp import cover_sources as hosts
        rom = Path('ffight.zip')
        with patch('retrorecomp.cover_sources._request', side_effect=api.CoverServiceError('no answer', down=True)) as sent:
            for _ in range(4):
                with self.assertRaises(api.CoverServiceError):
                    api.request('https://adb.arcadeitalia.net/service_scraper.php?ajax=query_mame', 1024)
        self.assertEqual(sent.call_count, hosts.HOST_FAILURES)
        self.assertFalse(hosts.host_open('adb.arcadeitalia.net'))
        self.assertTrue(hosts.host_open('api.screenscraper.fr'))              # one host's trouble is not another's
        hosts.reset_hosts()
        with patch('retrorecomp.cover_sources._request', side_effect=api.CoverServiceError('not found')) as sent:
            for _ in range(4):
                with self.assertRaises(api.CoverServiceError):
                    api.request('https://adb.arcadeitalia.net/x', 1024)
        self.assertEqual(sent.call_count, 4)
        self.assertTrue(hosts.host_open('adb.arcadeitalia.net'))
        del rom

    def test_a_machine_without_a_screenscraper_number_still_asks_the_other_services(self):
        # until 20 Nov 2026 every service was skipped for a machine ScreenScraper had no number for (fetch's first test)
        self.assertTrue(api.available('thegamesdb', 'x68') and api.available('igdb', 'pce'))
        self.assertFalse(api.available('thegamesdb', 'scummvm') or api.available('igdb', 'scummvm'))

    def test_whdload_archive_names_become_titles(self):
        from retrorecomp.amiga import archive_title
        for stem, title in (('ChaosEngine_v1.2_AGA_1324', 'Chaos Engine'), ('Zool2_v1.0_AGA_0415', 'Zool 2'),
                            ('AlienBreed3D_v1.0_AGA_Fixed_0624', 'Alien Breed 3D'), ('Banshee_v3.2_AGA_0633', 'Banshee'),
                            ('Turrican2_v1.4', 'Turrican 2'), ('F1GrandPrix_v1.1', 'F1 Grand Prix'),
                            ('Roadkill_v2.1b_AGA', 'Roadkill'), ('1869 (AGA)', ''), ('Lotus2', '')):
            self.assertEqual(archive_title(stem), title, stem)

if __name__ == '__main__':
    unittest.main()
