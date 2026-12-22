"""PSXRecomp, the PlayStation's second core (in development): what our side of it does. No ROM, no engine, no build."""
from __future__ import annotations

import os
import struct
import tempfile
import tomllib
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from retrorecomp import machine_cores, psxr_conversion, psxr_engine, stamp_inputs
from retrorecomp.core import ConversionError


def program(words, load=0x80010000, entry=0x80010008) -> bytes:
    text = b''.join(struct.pack('<I', word) for word in words).ljust(0x800, b'\0')
    head = bytearray(0x800)
    head[:8] = b'PS-X EXE'
    struct.pack_into('<I', head, 0x10, entry)
    struct.pack_into('<2I', head, 0x18, load, len(text))
    struct.pack_into('<I', head, 0x30, 0x801FFFF0)
    return bytes(head) + text


class CoreDeclaration(unittest.TestCase):
    def core(self):
        return next(core for core in machine_cores.CORES['psx'] if core.id == 'psxrecomp')

    def test_beetle_stays_the_primary_core_and_the_only_one_offered(self):
        with patch.dict(os.environ, {psxr_engine.CHECKOUT: ''}):
            self.assertEqual([core.id for core in machine_cores.offered('psx')], ['beetle'])
            self.assertEqual(machine_cores.chosen('psx', {}).id, 'beetle')
            self.assertRaises(ValueError, machine_cores.chosen, 'psx', {'psx_core': 'psxrecomp'})
            settings = {'psx_core': 'beetle', 'psx_bios': 'x'}
            machine_cores.resolve('psx', settings)
            self.assertEqual(settings, {'psx_bios': 'x'})        # a game of the primary core keeps the request it had

    def test_a_developer_s_checkout_offers_it(self):
        with tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, {psxr_engine.CHECKOUT: folder}):
            self.assertFalse(psxr_engine.offered())
            runtime = Path(folder) / 'runtime'
            runtime.mkdir()
            (runtime / 'runtime.cmake').write_text('', encoding='ascii')
            self.assertTrue(psxr_engine.offered())
            self.assertEqual([core.id for core in machine_cores.offered('psx')], ['beetle', 'psxrecomp'])

    def test_it_has_a_converter_of_its_own_and_the_primary_keeps_the_machine_s(self):
        profile = SimpleNamespace(convert='the machine')
        self.assertEqual(machine_cores.converter(machine_cores.primary('psx'), profile), 'the machine')
        self.assertEqual(machine_cores.converter(None, profile), 'the machine')
        self.assertIs(machine_cores.converter(self.core(), profile), psxr_conversion.convert)

    def test_its_files_are_in_its_own_stamps_only(self):
        owner = stamp_inputs.unit_owner('psx', 'psxrecomp')
        self.assertEqual(set(stamp_inputs.INPUTS[(owner,)]), {'retrorecomp.psxr_engine', 'retrorecomp.psxr_conversion'})
        self.assertFalse(any('psxr' in name for name in stamp_inputs.INPUTS[('psx',)]))

    def test_it_publishes_nothing(self):
        with patch.object(psxr_conversion, 'trial', return_value={'report': 'here'}):
            with self.assertRaises(ConversionError) as stopped:
                psxr_conversion.convert('disc.cue', title='Game', cover=None)
        self.assertIn('nothing was published', str(stopped.exception))
        self.assertIn('here', str(stopped.exception))


class Licences(unittest.TestCase):
    def ninja(self, *objects) -> Path:
        path = Path(self.folder.name) / 'build.ninja'
        path.write_text('build game.exe: LINK ' + ' '.join(objects) + '\n', encoding='utf-8')
        return path

    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)

    def test_a_comparison_emulator_never_reaches_a_game(self):
        for name in ('beetle_libretro.cpp.obj', 'src/beetle_main.cpp.o', 'x/mednafen_psx.c.obj', 'duckstation_oracle.cpp.obj'):
            with self.subTest(name):
                self.assertRaises(ConversionError, psxr_engine.check_link_inputs, self.ninja('gpu.c.obj', name))

    def test_the_engine_s_own_reader_of_a_texture_pack_format_is_its_own_code(self):
        psxr_engine.check_link_inputs(self.ninja('gpu.c.obj', 'src/duckstation_texture_pack.cpp.obj', 'spu.c.obj'))


class Bioses(unittest.TestCase):
    def test_the_preferred_bios_of_each_region_has_a_profile(self):
        from retrorecomp import psx_bios
        self.assertEqual(len(psxr_engine.BIOS_PROFILES), len(psx_bios.PREFERRED))

    def test_no_bios_is_the_free_one_and_an_unknown_one_is_refused_by_name(self):
        self.assertEqual(psxr_engine.bios_profile(None), 'OpenBIOS')
        known = SimpleNamespace(free=False, sha256=next(iter(psxr_engine.BIOS_PROFILES)), model='', version='')
        self.assertEqual(psxr_engine.bios_profile(known), 'SCPH5500')
        with self.assertRaises(ConversionError) as refused:
            psxr_engine.bios_profile(SimpleNamespace(free=False, sha256='0' * 64, model='SCPH-7001', version='4.1'))
        self.assertIn('SCPH-7001', str(refused.exception))


class Routes(unittest.TestCase):
    def test_the_console_s_word_is_active_low(self):
        self.assertEqual(psxr_conversion.console_word(0), 0xFFFF)
        self.assertEqual(psxr_conversion.console_word(1 << 3), 0xFFF7)       # Start
        self.assertEqual(psxr_conversion.console_word(1 << 0), 0xBFFF)       # Cross
        self.assertEqual(psxr_conversion.console_word(1 << 7), 0xFFDF)       # right
        self.assertEqual(psxr_conversion.console_word(0xFFFF), 0)            # sixteen buttons, sixteen different bits

    def test_a_route_is_moved_by_the_introduction_this_core_skips(self):
        first, rows = psxr_conversion.route_segments('0 0000 0000\n1500 0008 0000\n1508 0000 0000\n1620 0001 0000\n', 1000, 840)
        self.assertEqual(first, 1)
        self.assertEqual(rows, [(659, 0xFFFF), (8, 0xFFF7), (112, 0xFFFF), (220, 0xBFFF)])
        self.assertEqual(first + sum(held for held, _ in rows), 1000)

    def test_a_route_without_input_gives_nothing_to_hold(self):
        self.assertEqual(psxr_conversion.route_segments('0 0000 0000\n', 1000, 840), (0, []))


class Programs(unittest.TestCase):
    def test_the_starting_points_come_from_the_program(self):
        exe = program([0x0C004010, 0, 0x0C004000 | 0x1FF, 0x0C000000, 0x03E00008])
        # the entry, and the JAL targets inside the text (0x80010040 and 0x800107FC); 0x80000000 is outside
        self.assertEqual([hex(seed) for seed in psxr_conversion.jal_seeds(exe)], ['0x80010008', '0x80010040', '0x800107fc'])

    def test_the_build_names_the_player_s_bios_and_says_what_it_linked(self):
        # Without its image the engine's build leaves a profile out with a warning, and the game runs on the free BIOS unseen.
        text = psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'SLUS_000.01', Path('C:/sdl'), Path('C:/b'), {'SCPH5501': Path('C:/my/bios.bin')})
        self.assertIn('set(PSXRECOMP_BIOS_SCPH5501_IMAGE "C:/my/bios.bin" CACHE FILEPATH "" FORCE)', text)
        self.assertIn('"OpenBIOS;SCPH5501"', text)
        free = psxr_conversion.project_cmake(Path('C:/e'), Path('C:/p'), 'SLUS_000.01', Path('C:/sdl'), Path('C:/b'), {})
        self.assertIn('set(PSXRECOMP_BIOS_STEMS "OpenBIOS" ', free)
        self.assertEqual(psxr_conversion.linked_bioses('x\n-- BIOS backends linked: OpenBIOS;SCPH5501\n'), {'OpenBIOS', 'SCPH5501'})
        self.assertEqual(psxr_conversion.linked_bioses('nothing'), set())

    def test_what_the_translator_could_not_translate_is_counted(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder) / 'x_full_00.c'
            source.write_text('void func_1(CPUState* cpu)\n{\n    psx_unknown_dispatch(cpu, 0x80010000u, 0x00010000u);\n}\n'
                              'void func_2(CPUState* cpu)\n{\n    cpu->pc = 0;\n}\n', encoding='utf-8')
            said = '✓ Generated 5 functions:\n...\n✓ Generated 7473 functions\n'
            self.assertEqual(psxr_conversion.translated(said, [source]), {'functions': 7473, 'functions_left_as_a_stop': 1})

    def test_the_configuration_is_whole_paths_and_says_nothing_of_one_title(self):
        project = Path('C:/work/p')
        text = psxr_conversion.game_config(project, SimpleNamespace(serial='SLUS-00001'), 'Jeu « à » 2: "x"', 'SLUS_000.01', program([0]),
                                           project / 'disc' / 'disc1.cue', Path('C:/engine/bios/OpenBIOS.toml'))
        read = tomllib.loads(text)
        self.assertEqual(read['game']['entry_pc'], '0x80010008')
        self.assertEqual(read['game']['id'], 'SLUS-00001')
        for value in (read['game']['exe'], read['game']['disc'], read['recompiler']['out_dir'], read['recompiler']['seeds'], read['runtime']['memcard_dir']):
            self.assertTrue(value.startswith('C:/work/p/'), value)       # the translator looks for a git root above a relative path

    def test_a_disc_is_written_as_the_engine_reads_it(self):
        from tests.test_psx_disc import DiscReaders, SECTOR
        case = DiscReaders('test_pbp_single_and_multi_disc')
        case.setUp()
        self.addCleanup(case.doCleanups)
        (case.dir / 'game.pbp').write_bytes(case.pbp_image(1))
        sheet = psxr_conversion.write_disc(case.dir / 'game.pbp', case.dir / 'out')
        image = (case.dir / 'out' / 'disc1-1.bin').read_bytes()
        self.assertEqual(image[:len(case.raw + case.audio)], case.raw + case.audio)      # an EBOOT gives back the disc's own sectors
        self.assertEqual(len(image) % SECTOR, 0)
        self.assertIn('TRACK 02 AUDIO', sheet.read_text(encoding='ascii'))
        self.assertEqual(psxr_conversion.boot_program(case.dir / 'game.pbp')[1], case.exe)
        (case.dir / 'two.pbp').write_bytes(case.pbp_image(2))
        self.assertRaises(ConversionError, psxr_conversion.write_disc, case.dir / 'two.pbp', case.dir / 'out2')


if __name__ == '__main__':
    unittest.main()
