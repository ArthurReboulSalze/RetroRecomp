"""The machine's icon for a game with no cover (retrorecomp/machine_icons.py, artwork.prepare_icon): no network."""
import hashlib
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from retrorecomp import machine_icons
from retrorecomp.artwork import ArtworkError, prepare_icon
from retrorecomp.cover_requests import box_art_missing
from retrorecomp.paths import ASSETS, save_preferences
from retrorecomp.systems import ALL_PROFILES, registry

# The machines Arthur's set has no icon for: they take Retro-Recomp's. Remove a name when its icon is pinned.
WITHOUT_ICON: set[str] = {'c64', 'cd32', 'cdtv'}      # the set's Commodore 64 icon is not pinned yet (no download from an agent)
# And the ones that may wait for theirs only while no installation offers them: pinning it is part of opening the machine.
WITHOUT_ICON_IN_DEVELOPMENT: set[str] = {'gnw'}      # the set has none yet (looked at on 1 January 2027): Arthur's to draw
NO_ACCOUNTS = {'box_3d': False, 'accounts': {}}


def png(colour):
    buffer = BytesIO()
    Image.new('RGBA', (512, 384), colour).save(buffer, format='PNG')
    return buffer.getvalue()


RED, BLUE = (220, 20, 20, 255), (20, 20, 220, 255)


class Mapping(unittest.TestCase):
    def test_every_profile_has_its_icon_or_is_named_here(self):
        ids = {profile.id for profile in ALL_PROFILES}
        waiting = {profile.id for profile in ALL_PROFILES if profile.id in WITHOUT_ICON_IN_DEVELOPMENT and registry.in_development(profile)}
        self.assertEqual(waiting, WITHOUT_ICON_IN_DEVELOPMENT, 'a machine that opens has its icon')
        self.assertEqual(ids - set(machine_icons.ICONS), WITHOUT_ICON | waiting)
        self.assertEqual(set(machine_icons.ICONS) - ids, set())

    def test_pins_are_a_commit_and_distinct_checksums(self):
        self.assertRegex(machine_icons.COMMIT, '^[0-9a-f]{40}$')
        self.assertIn(machine_icons.COMMIT, machine_icons.BASE_URL)
        digests = [digest for _, digest in machine_icons.ICONS.values()]
        self.assertTrue(all(len(d) == 64 and int(d, 16) >= 0 for d in digests))
        self.assertEqual(len(set(digests)), len(digests))


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.game, self.art = self.root / 'game', self.root / 'art'
        self.game.mkdir()
        self.art.mkdir()
        self.rom = self.root / 'Sample.nes'
        self.rom.write_bytes(b'authored sample')
        self.icon = png(RED)
        self.asked = []
        machine_icons._refused.clear()
        self.patch(patch.dict(machine_icons.ICONS, {'nes': ('NES.png', hashlib.sha256(self.icon).hexdigest())}))
        self.patch(patch.object(machine_icons, 'data_directory', lambda: self.root / 'datas'))
        self.patch(patch.object(machine_icons, '_network_allowed', lambda: True))
        self.patch(patch.object(machine_icons, '_download', self.download))
        self.addCleanup(save_preferences, {})

    def patch(self, patcher):
        patcher.start()
        self.addCleanup(patcher.stop)

    def download(self, url):
        self.asked.append(url)
        return self.icon

    def prepare(self, **options):
        options.setdefault('settings', NO_ACCOUNTS)
        options.setdefault('emit', lambda text: None)
        return prepare_icon(self.game, self.rom, 'Sample', self.art, system_id='nes', **options)

    def centre(self):
        with Image.open(self.game / 'game-icon.png') as image:
            return image.convert('RGBA').getpixel((128, 128))


class Fetch(Case):
    def test_fetched_once_checked_and_cached(self):
        self.assertEqual(machine_icons.icon('nes'), self.icon)
        self.assertEqual(machine_icons.icon('nes'), self.icon)
        self.assertEqual(self.asked, [machine_icons.BASE_URL + 'NES.png'])
        self.assertEqual(machine_icons.cache_file('nes').read_bytes(), self.icon)

    def test_another_content_is_never_used_nor_asked_again(self):
        self.icon = png(BLUE)
        self.assertIsNone(machine_icons.icon('nes'))
        self.assertIsNone(machine_icons.icon('nes'))
        self.assertEqual(len(self.asked), 1)
        self.assertFalse(machine_icons.cache_file('nes').exists())

    def test_a_damaged_cache_is_fetched_again(self):
        machine_icons.icon('nes')
        machine_icons.cache_file('nes').write_bytes(b'cut')
        self.assertIsNone(machine_icons.icon('nes', online=False))
        self.assertEqual(machine_icons.icon('nes'), self.icon)

    def test_offline_and_a_failing_server(self):
        self.assertIsNone(machine_icons.icon('nes', online=False))
        self.assertEqual(self.asked, [])
        with patch.object(machine_icons, '_download', side_effect=OSError('no network')):
            self.assertIsNone(machine_icons.icon('nes'))

    def test_a_slow_server_is_not_waited_for(self):
        import threading
        release = threading.Event()
        self.addCleanup(release.set)

        def slow(url):
            release.wait(20)
            raise OSError('too late')
        with patch.object(machine_icons, 'WAIT_SECONDS', 0.05), patch.object(machine_icons, '_download', slow):
            self.assertIsNone(machine_icons.icon('nes'))

    def test_a_test_run_reaches_no_network_by_itself(self):
        self.doCleanups()
        self.assertFalse(machine_icons._network_allowed())


class Conversion(Case):
    def test_no_cover_takes_the_machine_icon(self):
        report = self.prepare()
        self.assertEqual((report['embedded'], report['stand_in'], report['source']), (True, 'machine', 'missing'))
        self.assertIsNone(report['image'])
        self.assertEqual(report['machine_icon']['commit'], machine_icons.COMMIT)
        self.assertIn('101 ICON "game.ico"', (self.game / 'game_resources.rc').read_text(encoding='utf-8'))
        self.assertEqual(self.centre(), RED)
        self.assertTrue(box_art_missing({'artwork': report}))

    def test_covers_switched_off_take_it_too(self):
        report = self.prepare(enabled=False)
        self.assertEqual((report['stand_in'], report['source']), ('machine', 'disabled'))
        self.assertFalse(box_art_missing({'artwork': report}))

    def test_a_cover_comes_first_unless_the_player_asks_for_the_machine(self):
        cover = self.root / 'cover.png'
        cover.write_bytes(png(BLUE))
        report = self.prepare(explicit=cover, online=False)
        self.assertNotIn('stand_in', report)
        self.assertEqual(self.centre(), BLUE)
        machine_icons.icon('nes')
        save_preferences({machine_icons.PREFERENCE: True})
        report = self.prepare(explicit=cover, online=False)
        self.assertEqual((report['stand_in'], report['source']), ('machine', 'forced'))
        self.assertEqual(self.centre(), RED)
        self.assertFalse(box_art_missing({'artwork': report}))

    def test_offline_and_nothing_cached_is_the_cartridge(self):
        report = self.prepare(online=False)
        self.assertEqual((report['embedded'], report['stand_in']), (True, 'cartridge'))
        self.assertEqual((self.game / 'game.ico').read_bytes(), (ASSETS / 'assets/Retro-Recomp-cartridge.ico').read_bytes())
        self.assertTrue((self.game / 'game-icon.png').is_file())
        self.assertEqual(self.asked, [])

    def test_our_own_pictures_handed_over_as_a_cover_are_no_cover(self):
        # ScummVM's folder_cover gives one of them when it found nothing: the logo must not stand for the game
        machine_icons.icon('nes')
        for name in ('assets/Retro-Recomp-icon-256.png', 'assets/Retro-Recomp-cartridge-256.png'):
            report = self.prepare(explicit=ASSETS / name, online=False)
            self.assertEqual(report['stand_in'], 'machine', name)
            self.assertEqual(self.centre(), RED, name)

    def test_forced_without_a_machine_icon_keeps_the_cover(self):
        cover = self.root / 'cover.png'
        cover.write_bytes(png(BLUE))
        report = self.prepare(explicit=cover, online=False, machine_icon=True)
        self.assertNotIn('stand_in', report)
        self.assertEqual(self.centre(), BLUE)

    def test_a_chosen_cover_that_cannot_be_read_still_fails(self):
        with self.assertRaises(ArtworkError):
            self.prepare(explicit=self.root / 'absent.png', online=False)


class ExistingGames(Case):
    def test_apply_gives_the_machine_icon_once(self):
        from types import SimpleNamespace
        from retrorecomp import cover_apply
        from retrorecomp.game_details import Cards
        report = self.root / 'conversion-report.json'
        report.write_text(json.dumps({'artwork': {'embedded': True}}), encoding='utf-8')
        game = SimpleNamespace(system='nes', identity='0' * 64, title='Sample', report=str(report))
        self.patch(patch.object(Cards, 'override', lambda cards, g: None))
        self.patch(patch.object(cover_apply, 'read_report', lambda g: (report, json.loads(report.read_text('utf-8')))))
        self.assertEqual(cover_apply.plan([game])['without'], [game])      # without the preference, as before
        save_preferences({machine_icons.PREFERENCE: True})
        self.assertEqual(cover_apply.plan([game])['ready'], [(game, self.icon)])
        report.write_text(json.dumps({'artwork': {'embedded': True, 'stand_in': 'machine'}}), encoding='utf-8')
        self.assertEqual(cover_apply.plan([game])['same'], [game])


if __name__ == '__main__':
    unittest.main()
