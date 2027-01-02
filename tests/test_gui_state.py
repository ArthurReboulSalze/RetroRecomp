"""The window's state between its tasks: "Go further" and the new-paths
recompile keep their settings to themselves, a send made by hand replaces the
waiting one (closing never sends twice), the account readings follow one
another, the sign-in sends a pseudonym only once edited, and every text button
has its hint in every language. No window is created: the Tk parts are mocks."""
from pathlib import Path
from queue import Queue
import ast
import threading
import time
import unittest
from unittest.mock import Mock, patch

from retrorecomp import online
from retrorecomp.batch import BatchItem
from retrorecomp.compiled_games import Game
from retrorecomp.i18n import STRINGS, tr
from retrorecomp.languages import LANGUAGES

SHA = 'cd' * 32
SIGNED = {'email': 'p@example.test', 'service': 'https://example.test', 'token': 'rr1_' + 'a' * 43}


class Threads:
    """threading.Thread stand-in: the targets are kept, run when the test says."""

    def __init__(self):
        self.started = []

    def __call__(self, target=None, daemon=None, name=None, args=()):
        thread = Mock()
        thread.start = lambda: self.started.append(target)
        return thread


def logs(app):
    found = []
    while not app.messages.empty():
        event = app.messages.get_nowait()
        if event[0] == 'log':
            found.append(event[1])
    return found


class ButtonHints(unittest.TestCase):
    """Point 10: the hint key is given with each text button, so it follows
    every interface language."""

    BUTTONS = ('tip_add_roms', 'tip_credits', 'tip_check_updates', 'tip_options', 'tip_knowledge')


    def test_the_hints_exist_in_the_eight_languages(self):
        self.assertEqual(len(LANGUAGES), 8)
        for key in self.BUTTONS:
            self.assertIn(key, STRINGS)
            english = tr(key, 'en')
            for code in LANGUAGES:
                text = tr(key, code)
                self.assertTrue(text.strip(), (code, key))
                if code != 'en':
                    self.assertNotEqual(text, english, (code, key))


class RomPickerTests(unittest.TestCase):
    def test_every_profile_extension_and_the_generic_shapes_are_offered(self):
        from retrorecomp.gui_common import PROFILES
        from retrorecomp.queue_import import GENERIC_ROM_EXTENSIONS, rom_patterns
        offered = rom_patterns().split()
        for profile in PROFILES:
            for extension in getattr(profile, 'extensions', ()) or ():
                self.assertIn('*' + extension, offered, profile.id)
        for extension in GENERIC_ROM_EXTENSIONS:
            self.assertIn('*' + extension, offered)
        self.assertIn('*.lha', offered)
        self.assertEqual(len(offered), len(set(offered)))

if __name__ == '__main__':
    unittest.main()


class OptionsFromProfiles(unittest.TestCase):
    """The firmware paths, the options pages, the command line and the catalogue tables are read from the
    profiles (1.6.3, package P4): the values below are the literals of 1.6.2 and must not move silently."""

    def test_the_catalogue_tables_equal_the_ones_1_6_2_listed(self):
        from retrorecomp import artwork, cover_references, cover_sources, game_metadata
        nine = ('sms', 'gg', 'gb', 'nes', 'md', 'snes', 'ng', 'x68')
        self.assertEqual({k: v for k, v in artwork.REPOSITORIES.items() if k in nine}, {
            'sms': 'libretro-thumbnails/Sega_-_Master_System_-_Mark_III',
            'gg': 'libretro-thumbnails/Sega_-_Game_Gear',
            'gb': 'libretro-thumbnails/Nintendo_-_Game_Boy',
            'nes': 'libretro-thumbnails/Nintendo_-_Nintendo_Entertainment_System',
            'md': 'libretro-thumbnails/Sega_-_Mega_Drive_-_Genesis',
            'snes': 'libretro-thumbnails/Nintendo_-_Super_Nintendo_Entertainment_System',
            'ng': 'libretro-thumbnails/SNK_-_Neo_Geo', 'x68': 'libretro-thumbnails/Sharp_-_X68000'})
        self.assertEqual([k for k in artwork.REPOSITORIES if k in nine], ['sms', 'gg', 'gb', 'nes', 'md', 'snes', 'ng', 'x68'])
        # Every machine's platform on each service (checked 20 Nov 2026 against the services' own platform lists; the MSX2+ is
        # ScreenScraper's 117, not the MSX2's 116)
        self.assertEqual(cover_sources.SS_SYSTEMS, {'sms': 2, 'gg': 21, 'gb': 9, 'nes': 3, 'md': 1, 'snes': 4, 'ng': 142, 'x68': 79,
                                                    'cps1': 6, 'cps2': 7, 'pce': 31, 'gba': 12, 'amiga': 64, 'a1200': 111,
                                                    'atarist': 42, 'n64': 14,
                                                    'scummvm': 123,      # 123: ScreenScraper's ScummVM platform
                                                    'psx': 57, 'msx': 113, 'msx2': 116, 'msx2plus': 117,
                                                    'pcecd': 114,        # 114: ScreenScraper's PC Engine CD-Rom platform (read 21 Nov 2026)
                                                    'zxs': 76, 'sg1000': 109, 'gbc': 10, 'coleco': 48, 'cpc': 65,
                                                    'konami': 75, 'gx400': 75, 'mitchell': 75, 'sys16': 75, 'sys18': 75, 'sys32': 75,        # 75: ScreenScraper's Mame platform (read 2 Dec 2026)
                                                    'xboard': 75, 'yboard': 75, 'sys24': 75, 'megacd': 20,        # 20: ScreenScraper's Mega-CD (read 2 Dec 2026)
                                                    'cdi': 133,           # 133: ScreenScraper's CD-i platform (read 2 Dec 2026)
                                                    'saturn': 22, 'c64': 66, 'cd32': 130, 'cdtv': 129,       # read on their own pages, 31 Dec 2026
                                                    'gnw': 52,      # 52: ScreenScraper's Game & Watch (read 1 Jan 2027)
                                                    's32x': 19})         # 19: ScreenScraper's Megadrive 32X (read 2 Dec 2026)
        self.assertEqual(cover_sources.TGDB_SYSTEMS, {'sms': 35, 'gg': 20, 'gb': 4, 'nes': 7, 'md': 18, 'snes': 6, 'ng': 24, 'x68': 4931,
                                                      'cps1': 23, 'cps2': 23, 'pce': 34, 'gba': 5, 'amiga': 4911, 'a1200': 4911,
                                                      'atarist': 4937, 'n64': 3, 'psx': 10,
                                                      'msx': 4929, 'msx2': 4929, 'msx2plus': 4929,   # TheGamesDB has one MSX platform for all three
                                                      'pcecd': 4955,       # 4955: TheGamesDB's TurboGrafx CD (read 21 Nov 2026)
                                                      'zxs': 4913, 'sg1000': 4949, 'gbc': 41, 'coleco': 31, 'cpc': 4914,
                                                      'konami': 23, 'gx400': 23, 'mitchell': 23, 'sys16': 23, 'sys18': 23, 'sys32': 23,   # 23: TheGamesDB's Arcade, as the CPS boards'
                                                      'xboard': 23, 'yboard': 23, 'sys24': 23, 'megacd': 21,        # 21: TheGamesDB's Sega CD (read 2 Dec 2026)
                                                      'cdi': 4917,          # 4917: TheGamesDB's Philips CD-i (read 2 Dec 2026)
                                                      'saturn': 17, 'c64': 40, 'cd32': 4947,       # read on its platform list, 31 Dec 2026: no CDTV there
                                                      'gnw': 4950,    # 4950: TheGamesDB's Game & Watch (read 1 Jan 2027)
                                                      's32x': 33})         # 33: TheGamesDB's Sega 32X (read 2 Dec 2026)
        self.assertEqual(cover_sources.IGDB_SLUGS, {
            'sms': 'sms', 'gg': 'gamegear', 'gb': 'gb', 'nes': 'nes', 'md': 'genesis-slash-megadrive', 'snes': 'snes',
            'ng': 'neogeomvs', 'x68': 'sharp-x68000', 'cps1': 'arcade', 'cps2': 'arcade', 'pce': 'turbografx16--1', 'gba': 'gba',
            'amiga': 'amiga', 'a1200': 'amiga', 'atarist': 'atari-st', 'n64': 'n64', 'psx': 'ps',
            'msx': 'msx', 'msx2': 'msx2', 'msx2plus': 'msx2', 'zxs': 'zxs', 'sg1000': 'sg1000', 'gbc': 'gbc', 'coleco': 'colecovision', 'cpc': 'acpc',
            'konami': 'arcade', 'gx400': 'arcade', 'mitchell': 'arcade', 'sys16': 'arcade', 'sys18': 'arcade', 'sys32': 'arcade', 'xboard': 'arcade', 'yboard': 'arcade', 'sys24': 'arcade',
            'gnw': 'g-and-w',       # its page's address, in the Web Archive on 6 December 2026, and its title in a search answer (1 Jan 2027)
            'pcecd': 'turbografx-16-slash-pc-engine-cd'})   # IGDB's own page, archived 6 Nov 2026 (read 28 Nov 2026)
        self.assertEqual(cover_sources.ARCADEITALIA, frozenset(('cps1', 'cps2', 'ng', 'konami', 'gx400', 'mitchell', 'sys16', 'sys18', 'sys32', 'xboard', 'yboard', 'sys24')))
        self.assertEqual(game_metadata.PLATFORMS, {
            'sms': {'Q209868'}, 'gg': {'Q751719'}, 'gb': {'Q186437'}, 'nes': {'Q172742'}, 'md': {'Q10676'},
            'snes': {'Q183259'}, 'ng': {'Q1054350', 'Q64428080', 'Q3338058'}, 'gbc': {'Q203992'}})
        self.assertEqual(cover_references.SYSTEMS & frozenset(nine), frozenset(nine))

    def test_the_machines_options_come_from_their_profiles(self):
        from retrorecomp.paths import console_options, path_option_names
        firmware = ('ng_bios', 'x68_ipl', 'x68_cgrom')  # the nine consoles' own; a machine registered later follows them
        self.assertEqual(tuple(name for name in path_option_names() if name in firmware), firmware)
        self.assertEqual([key.name for _, key in console_options('path', 'choice')
                          if key.name in firmware + ('x68_ram',)], ['ng_bios', 'x68_ipl', 'x68_cgrom', 'x68_ram'])
        # Two machines declare the advanced scan; it is one option.
        self.assertEqual(sorted(key.name for _, key in console_options('flag')),
                         ['gb_deep_validation', 'gbc_deep_validation', 'md_advanced_scan', 'nes_advanced_scan',
                          'psx_static_discovery'])

    def test_a_new_machines_options_reach_the_command_line_and_the_preferences(self):
        import argparse
        import RetroRecomp
        from retrorecomp import gba_emibios, neogeo_neofree
        from retrorecomp.paths import path_option_names
        from retrorecomp.systems import OptionKey, SystemProfile, registry
        from retrorecomp.systems.specs import Identify

        class Tenth(SystemProfile):
            id, name, extensions, export_folder, video_modes = 'zz', 'Tenth', ('.zzd',), 'Tenth', ('pal',)
            option_keys = (OptionKey('zz_rom', kind='path', label='zz_rom'),
                           OptionKey('zz_turbo', kind='flag', default=True),
                           OptionKey('zz_mode', kind='choice', label='Mode', choices=('a', 'b'), default='a'))
            identify = Identify(path_order=41)

            def read_rom(self, path):
                raise NotImplementedError

            def default_video_mode(self, path):
                raise NotImplementedError

            def convert(self, path, **options):
                raise NotImplementedError

        registry.register(Tenth())
        try:
            parser = argparse.ArgumentParser()
            RetroRecomp.add_machine_options(parser)
            RetroRecomp.add_machine_switches(parser, 'batch')
            args = parser.parse_args(['--zz-rom', 'f.bin', '--no-zz-turbo', '--zz-mode', 'b', '--x68-ram', '4'])
            with patch('RetroRecomp.load_preferences', return_value={'x68_ipl': 'saved.dat'}):
                machine = RetroRecomp.machine_keywords(args)
            self.assertEqual(machine['zz_rom'], Path('f.bin').resolve())
            self.assertEqual((machine['zz_mode'], machine['x68_ram'], machine['x68_ipl'], machine['coleco_bios']),
                             ('b', 4, 'saved.dat', None))
            self.assertEqual((machine['ng_bios'], machine['gba_bios']), (str(neogeo_neofree.archive()), str(gba_emibios.archive())))     # none set: the free ones
            self.assertIs(RetroRecomp.switch_keywords(args)['zz_turbo'], False)
            self.assertIs(RetroRecomp.switch_keywords(parser.parse_args([]))['zz_turbo'], True)
            self.assertIn('zz_rom', path_option_names())
        finally:
            registry.unregister('zz')
        self.assertNotIn('zz_rom', path_option_names())


