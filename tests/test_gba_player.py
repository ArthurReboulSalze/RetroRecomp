"""The Game Boy Advance player, stage 4: what is staged for its build and what the seam of the engine looks like (no ROM, no BIOS,
no compiler: authored bytes stand in for both images)."""
import re
import tempfile
import unittest
from pathlib import Path

from retrorecomp import gba_engine, gba_patches, gba_player, hostkit
from retrorecomp.paths import ASSETS, ROOT
from retrorecomp.systems import get_profile


OWN = {'sha256': 'ef' * 32, 'kind': 'original'}


class PlayerProjectTests(unittest.TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.root = Path(self.folder.name)

    def prepare(self, title='An Authored Game', rom=b'\x01' * 64):
        (self.root / 'stage/engine').mkdir(parents=True, exist_ok=True)
        (self.root / 'stage/external/arm-recomp-core').mkdir(parents=True, exist_ok=True)
        (self.root / 'stage/external/arm-recomp-core/LICENSE').write_text('MIT authored', encoding='utf-8')
        (self.root / 'rom.gba').write_bytes(rom)
        (self.root / 'bios.bin').write_bytes(b'\x02' * 64)
        player = self.root / 'player'
        gba_player.prepare(player, self.root / 'stage', self.root / 'generated', self.root / 'bios_code', self.root / 'rom.gba',
                           (self.root / 'bios.bin', '12' * 20, OWN), title=title, name='An Authored Game', sha1='ab' * 20, sha256='cd' * 32,
                           version='1.7.0')
        return player

    def test_the_header_names_the_size_of_the_chip_the_engine_gives_the_game(self):
        for text, limit in ((b'no chip', 0), (b'SRAM_V113', 32768), (b'FLASH512_V131', 65536), (b'FLASH1M_V103', 131072), (b'EEPROM_V124', 8192),
                            (b'EEPROM_V124.FLASH_V126', 8192), (b'SRAM_F_V102.', 32768), (b'?SRAM_V113', 0)):      # two chips named: the first; off a word: none
            with self.subTest(chip=text):
                header = (self.prepare(rom=b'\x01' * 64 + text + b'\x01' * 64) / 'gba_game.h').read_text(encoding='utf-8')
                self.assertIn(f'#define RR_GBA_SAVE_LIMIT {limit}', header)

    def test_neither_the_game_nor_its_probe_takes_an_sdl2_of_the_system(self):
        """The engine looks for an SDL2 by itself (find_path, find_library) and links it. On a Linux with SDL2's development files that was the system's
        shared library: the link of Retro-Anvil failed on it (a player's report on 1.15.6, dlopen@GLIBC_2.34)."""
        from retrorecomp import gba_build
        project = gba_build.host_project(self.root / 'probe', self.root / 'stage', self.root / 'generated', self.root / 'bios_code')
        for folder in (project, self.prepare()):
            text = (folder / 'CMakeLists.txt').read_text(encoding='utf-8')
            self.assertNotIn('@NO_SYSTEM_SDL@', text)
            engine = text.index('add_subdirectory(')
            for name in ('SDL2_INCLUDE_DIR', 'SDL2_LIBRARY'):
                self.assertRegex(text[:engine], rf'(?m)^set\({name} "" CACHE \w+ "" FORCE\)$')

    def test_the_header_says_how_many_consoles_the_cable_may_have(self):
        from retrorecomp import gba_link
        self.assertIn('#define RR_GBA_LINK_SEATS 0', (self.prepare() / 'gba_game.h').read_text(encoding='utf-8'))
        player = self.root / 'ready'
        sha256 = next(iter(gba_link.SEEDS))
        (self.root / 'stage/engine').mkdir(parents=True, exist_ok=True)
        (self.root / 'rom.gba').write_bytes(b'\x01' * 64)
        (self.root / 'bios.bin').write_bytes(b'\x02' * 64)
        gba_player.prepare(player, self.root / 'stage', self.root / 'generated', self.root / 'bios_code', self.root / 'rom.gba', (self.root / 'bios.bin', '12' * 20, OWN),
                           title='An Authored Game', name='An Authored Game', sha1='ab' * 20, sha256=sha256, version='1.7.0')
        self.assertIn(f'#define RR_GBA_LINK_SEATS {gba_link.seats(sha256)}', (player / 'gba_game.h').read_text(encoding='utf-8'))

    def test_the_player_sets_aside_a_save_of_another_size(self):
        source = (ROOT / 'native' / 'gba_machine.cpp').read_text(encoding='utf-8')
        # tests/test_gba_held_save.py runs it: not of the chip's size, kept aside; held by another program, left alone.
        self.assertIn('rr_save_take(&g_save_hold, g_save_path, RR_GBA_SAVE_LIMIT, keep_link_image)', source)

    def test_the_project_holds_the_kit_the_machine_and_the_resources(self):
        player = self.prepare()
        for name in ('hostkit/shell/rrhk_main.c', 'hostkit/adapters/rrhk_gba.c', 'hostkit/adapters/rrhk_save_held.inc',
                     'save_read.h', 'save_set_aside.h', 'save_set_aside.c', 'gba_machine.cpp', 'gba_machine.h',
                     'retro_menu.c', 'platform_io.c', 'runtime_feedback.c', 'gba_game.h', 'content.rc', 'CMakeLists.txt',
                     'notices.txt', 'export-identity.bin', 'game_resources.rc'):
            self.assertTrue((player / name).is_file(), name)
        header = (player / 'gba_game.h').read_text(encoding='utf-8')
        self.assertIn('#define RR_GBA_TITLE "An Authored Game"', header)
        self.assertIn('#define RR_GBA_ROM_SHA1 "' + 'ab' * 20 + '"', header)
        rc = (player / 'content.rc').read_text(encoding='utf-8')
        for number in (gba_player.ROM_RESOURCE, gba_player.BIOS_RESOURCE, gba_player.NOTICES_RESOURCE, gba_player.IDENTITY_RESOURCE):
            self.assertRegex(rc, rf'(?m)^{number} RCDATA ')
        self.assertIn('MIT authored', (player / 'notices.txt').read_text(encoding='utf-8'))
        self.assertIn('PolyForm', (player / 'notices.txt').read_text(encoding='utf-8'))

    def test_the_cmake_file_links_the_engine_to_the_kit_without_leftover_markers(self):
        cmake = (self.prepare() / 'CMakeLists.txt').read_text(encoding='utf-8')
        self.assertNotRegex(cmake, r'@[A-Z]+@')
        for source in hostkit.sources('gba'):
            self.assertIn(source, cmake)
        self.assertIn('gbarecomp_add_runtime_target(game', cmake)
        self.assertIn('SDL_MAIN_HANDLED', cmake)

    def test_the_icon_of_a_first_preparation_has_its_folder(self):
        # The player folder does not exist yet at the first conversion of a game: the icon step must not need it.
        (self.root / 'stage/engine').mkdir(parents=True, exist_ok=True)
        (self.root / 'rom.gba').write_bytes(b'' * 64)
        (self.root / 'bios.bin').write_bytes(b'' * 64)
        player = self.root / 'fresh' / 'player'
        art = gba_player.prepare(player, self.root / 'stage', self.root / 'generated', self.root / 'bios_code', self.root / 'rom.gba',
                                 (self.root / 'bios.bin', '12' * 20, OWN), title='A Game', name='A Game', sha1='ab' * 20, sha256='cd' * 32,
                                 version='1.7.0', presentation={'rom_path': self.root / 'rom.gba', 'online_cover': False,
                                                                'cover': ASSETS / 'assets/Retro-Recomp-icon-256.png',
                                                                'emit': lambda text: None})
        self.assertTrue(art['embedded'])
        self.assertTrue((player / 'game.ico').is_file())

    def test_a_second_preparation_touches_nothing(self):
        player = self.prepare()
        before = {path: path.stat().st_mtime_ns for path in player.rglob('*') if path.is_file()}
        self.prepare()
        self.assertEqual(before, {path: path.stat().st_mtime_ns for path in player.rglob('*') if path.is_file()})

    def test_the_profile_names_its_adapter_and_the_adapter_is_the_one_the_kit_stages(self):
        self.assertEqual(get_profile('gba').host_adapter, 'adapters/rrhk_gba.c')
        self.assertIn('hostkit/adapters/rrhk_gba.c', hostkit.sources('gba'))
        text = (ASSETS / 'native/hostkit/adapters/rrhk_gba.c').read_text(encoding='utf-8')
        self.assertIn('rrhk_adapter', text)
        self.assertEqual(len(re.findall(r'\{"[A-Za-z]+", L"[A-Za-z]+", 0x[0-9A-Fa-f]+,', text)), 10)   # ten buttons

    def test_the_buttons_are_the_ten_bits_of_keyinput_once_each(self):
        text = (ASSETS / 'native/hostkit/adapters/rrhk_gba.c').read_text(encoding='utf-8')
        bits = [int(value, 16) for value in re.findall(r'\{"[A-Za-z]+", L"[A-Za-z]+", (0x[0-9A-Fa-f]+),', text)]
        self.assertEqual(sorted(bits), [1 << index for index in range(10)])


class EngineSeamTests(unittest.TestCase):
    def test_the_driver_header_is_the_file_the_engine_gains(self):
        self.assertEqual(gba_patches.ADDED_FILES, (('src/runtime/rr_driver.h', 'gba_driver.h'),))
        self.assertIn(b'g_rr_driver', gba_engine.added_text('gba_driver.h'))
        self.assertNotIn(b'\r', gba_engine.added_text('gba_driver.h'))

    def test_the_digest_follows_the_added_files(self):
        base = gba_engine.patch_digest(gba_patches.PATCHES)
        self.assertNotEqual(base, gba_engine.patch_digest(gba_patches.PATCHES, gba_patches.ADDED_FILES))

    def test_the_seam_patches_name_the_two_engine_files_they_touch(self):
        files = {file for file, _old, new, _note in gba_patches.PATCHES if 'g_rr_' in new or 'rr_driver' in new}
        self.assertEqual(files, {'src/runtime/runtime.cpp', 'src/runtime/asset_picker.cpp'})


class QuickStateEnvelopeTests(unittest.TestCase):
    """The player wraps the engine's state in an envelope of its own (a length and a checksum), so that a file damaged anywhere is refused."""

    def test_the_state_file_is_written_and_read_through_the_envelope(self):
        from retrorecomp.paths import ROOT
        source = (ROOT / 'native' / 'gba_machine.cpp').read_text(encoding='utf-8')
        self.assertIn('#include "state_envelope.h"', source)
        self.assertIn('rr_state_envelope_write(&envelope, file.data(), file.size(), &size)', source)
        self.assertIn('rr_state_envelope_read(&envelope, bytes.data(), bytes.size())', source)
        for reason in ('another game or of another version', 'cut, grown or damaged'):
            self.assertIn(reason, source)
        self.assertNotIn('put_le', source)                                  # no envelope of its own: the shared one


if __name__ == '__main__':
    unittest.main()
