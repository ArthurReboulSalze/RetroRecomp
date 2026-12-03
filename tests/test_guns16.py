"""Peripheral catalogue, identity guard and checked hardware-hook tests."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from retrorecomp.core import ConversionError
from retrorecomp.guns16 import MEGACD, MEGACD_HELD, MEGACD_READ, SNES_JUSTIFIER, SNES_SCOPE, disc_gun, disc_gun_notice, gun_game, header_text, write_header
from retrorecomp.gun16_runtime import replace
from retrorecomp.metadata import game_metadata
from retrorecomp.supernintendo import profile_for, write_profile
from retrorecomp.console16 import reference_differences, MD_AUDIO_FIELDS


class Gun16Tests(unittest.TestCase):
    def test_catalogue_is_console_scoped_and_identity_has_priority(self):
        self.assertEqual(gun_game('md', 0x936B85F7, 'Wrong.zip').device, 'menacer')
        self.assertEqual(gun_game('md', 0, 'Lethal Enforcers II - Gun Fighters (Europe).zip').x_offset, 24)
        self.assertEqual(gun_game('snes', 0, "Yoshi's Safari (USA).sfc").device, 'super_scope')
        self.assertIsNone(gun_game('snes', 0, 'Lethal Enforcers (USA).sfc'))   # the Justifier is per dump, not by name
        self.assertIsNone(gun_game('md', 0xB141EA99, 'Super Scope 6.zip'))
        self.assertIsNone(gun_game('snes', 0, 'Super Mario World.sfc'))

    def test_the_mega_drive_regional_dumps_keep_their_gun_under_any_name(self):
        for crc, title, device, guns in ((0xCA2BF99D, 'Lethal Enforcers', 'justifier', 2), (0x51D9A84A, 'Lethal Enforcers', 'justifier', 2), (0xF25F1E49, 'Lethal Enforcers', 'justifier', 2),
                                         (0xE5FDD28B, 'Lethal Enforcers II - Gun Fighters', 'justifier', 2), (0x5E6FE52C, 'T2 - The Arcade Game', 'menacer', 1),
                                         (0x3575A030, 'Body Count', 'menacer', 1), (0x649607D1, 'Body Count', 'menacer', 1)):
            found = gun_game('md', crc, 'renamed.md')
            self.assertEqual((found.title, found.device, found.guns), (title, device, guns))
            self.assertIsNone(gun_game('snes', crc, 'renamed.sfc'))
        self.assertIsNone(gun_game('md', 0x12345678, 'renamed.md'))

    def test_the_mega_cd_guns_are_reviewed_data_keyed_by_the_header_number(self):
        for number, game in MEGACD.items():
            self.assertRegex(number, r'^T-[0-9]+$')
            self.assertEqual(game.system, 'megacd')
            self.assertIn(game.device, ('menacer', 'justifier'))
            self.assertTrue(game.optional)                              # every one of these discs also plays on the pad
            self.assertEqual(game.guns, 2 if game.title.startswith('Lethal Enforcers') else 1)
            # Only a disc that was measured has numbers (docs/MEGACD.md); the others have the sensor's plain answer.
            self.assertEqual(bool(game.x_offset or game.y_offset or game.x_scale), number in ('T-11105', 'T-111015', 'T-111065', 'T-111045'), number)
        self.assertIn('#define RR16_GUN_X_SCALE 301\n', header_text(disc_gun('GM T-111065 -00')))
        self.assertNotIn('X_SCALE', header_text(disc_gun('GM T-95035 -00')) + header_text(gun_game('md', 0x936B85F7, 'x.md')))
        self.assertLessEqual(MEGACD_READ, set(MEGACD))
        self.assertLessEqual(set(MEGACD_HELD), set(MEGACD))
        # The headers as the discs have them (the maintainer's library, 3 December 2026).
        self.assertEqual(disc_gun('GM T-95035 -00').device, 'justifier')       # Snatcher, whose header names no gun
        self.assertEqual(disc_gun('GM T-11105 -00').title, 'Mad Dog McCree')
        self.assertEqual(disc_gun('GM T-111065 -00').device, 'menacer')
        for serial in ('GM T-93145 -00', 'GM MK-4419 -00', ''):                # Ground Zero Texas, Double Switch: no gun in their header nor in MAME's list
            self.assertIsNone(disc_gun(serial))
            self.assertEqual(disc_gun_notice(serial, False), '')
        self.assertIsNone(disc_gun('GM T-162055-00'))                          # Corpse Killer: known, left out, and said
        self.assertIn('left out', disc_gun_notice('GM T-162055-00', True))
        self.assertIn('not in the reviewed list', disc_gun_notice('GM T-99999 -00', True))
        self.assertIn('#define RR16_GUN 2\n', header_text(disc_gun('GM T-95035 -00')))
        self.assertIn('#define RR16_GUN 0\n', header_text(None))

    def test_the_super_nintendo_justifier_is_reviewed_data_keyed_by_the_dump(self):
        self.assertTrue(SNES_JUSTIFIER)
        for sha, game in SNES_JUSTIFIER.items():
            self.assertRegex(sha, '^[0-9a-f]{64}$')
            self.assertEqual((game.system, game.device), ('snes', 'justifier'))
            self.assertIn(game.guns, (1, 2))
            self.assertIs(gun_game('snes', 0, 'any name.sfc', sha), game)
            self.assertIsNone(gun_game('md', 0, 'any name.md', sha))
        sha = next(iter(SNES_JUSTIFIER))
        with TemporaryDirectory() as temp:
            root = Path(temp)
            rom = SimpleNamespace(system_id='snes', crc32=0, path=Path('x.sfc'), sha256=sha)
            write_header(root, rom)
            header = (root / 'retro_gun_game.h').read_text()
            self.assertIn('#define RR16_GUN 2\n', header)
            self.assertIn('#define RR16_GUNS 2\n', header)
            rom.sha256 = '0' * 64
            write_header(root, rom)
            header = (root / 'retro_gun_game.h').read_text()
            self.assertIn('#define RR16_GUN 0\n', header)
            self.assertIn('#define RR16_GUNS 1\n', header)

    def test_super_scope_offsets_are_reviewed_data_keyed_by_the_dump(self):
        t2 = '365f10f9d9f68cc59e769eeb451c417e1ff7415022a625de9976a3b924c0bd61'
        self.assertEqual((SNES_SCOPE[t2].x_offset, SNES_SCOPE[t2].y_offset), (-3, -8))
        for sha, game in SNES_SCOPE.items():
            self.assertRegex(sha, '^[0-9a-f]{64}$')
            self.assertEqual((game.system, game.device), ('snes', 'super_scope'))
            self.assertIs(gun_game('snes', 0, 'any name.sfc', sha), game)
            self.assertNotIn(sha, SNES_JUSTIFIER)
        with TemporaryDirectory() as temp:
            root = Path(temp)
            rom = SimpleNamespace(system_id='snes', crc32=0, path=Path('x.sfc'), sha256=t2)
            write_header(root, rom)
            header = (root / 'retro_gun_game.h').read_text()
            for line in ('RR16_GUN 3', 'RR16_GUN_OPTIONAL 1', 'RR16_GUN_X_OFFSET -3', 'RR16_GUN_Y_OFFSET -8'):
                self.assertIn(f'#define {line}\n', header)
            # Another dump of the same title keeps the gun's usual latch.
            rom.sha256, rom.path = '0' * 64, Path('T2 - The Arcade Game (Europe).sfc')
            write_header(root, rom)
            header = (root / 'retro_gun_game.h').read_text()
            for line in ('RR16_GUN 3', 'RR16_GUN_X_OFFSET 0', 'RR16_GUN_Y_OFFSET 0'):
                self.assertIn(f'#define {line}\n', header)

    def test_gun_title_does_not_authorize_a_foreign_cpu_profile(self):
        rom = SimpleNamespace(sha256='0' * 64, path=Path('Super Scope 6.sfc'),
                              title='Another cartridge', mapping='lorom', standard='ntsc')
        profile = profile_for(rom)
        self.assertEqual(profile['source'], 'cartridge')
        self.assertEqual(profile['title'], 'Another cartridge')
        self.assertEqual(profile['id'], 'rom-' + rom.sha256)
        self.assertFalse(profile['legacy_functions'])

    def test_scope_uses_own_identity_and_no_smw_function_code(self):
        sha = '7a8ffaf8bb549b400ec2f0bda9f3c0dbf5852c38618cdb21cd783c368383e2c7'
        rom = SimpleNamespace(sha256=sha, path=Path('Unknown.sfc'), system_id='snes',
            crc32=0xB141EA99, data=bytes(1048576), mapping='lorom', standard='ntsc')
        with TemporaryDirectory() as temp:
            root = Path(temp)
            write_header(root, rom); write_profile(root, rom, 'Super Scope 6')
            self.assertIn('#define RR16_GUN 3', (root / 'retro_gun_game.h').read_text())
            header = (root / 'retro_snes_game.h').read_text()
            self.assertIn('#define RR_SN_SMW 0', header)
            self.assertIn('1048576', header)
            self.assertEqual([p.name for p in (root / 'generated').iterdir()], ['instruction_program.c'])
            self.assertIn(sha, (root / 'generated/instruction_program.c').read_text())
        rom.standard = 'pal'
        with self.assertRaises(ConversionError):
            profile_for(rom)

    def test_cpu_driven_bus_hook_is_not_guessed_after_dependency_drift(self):
        self.assertEqual(replace('abc', 'b', 'd'), 'adc')
        for text in ('ac', 'abbc'):
            with self.assertRaises(ConversionError):
                replace(text, 'b', 'd')

    def test_explorer_metadata_names_the_actual_gun(self):
        for system, device, label in (('md','menacer','Menacer'), ('md','justifier','Justifier'),
                                      ('snes','super_scope','Super Scope'), ('snes','justifier','Justifier')):
            self.assertIn(label, game_metadata('Game', False, 'ntsc', system, gun_device=device)['Controls'])
        with self.assertRaises(ValueError):
            game_metadata('Game', False, 'ntsc', 'snes', gun_device='menacer')

    def test_reference_gate_detects_missing_or_changed_gun_state(self):
        from retrorecomp.console16 import MD_SRAM_FIELDS
        fields = MD_AUDIO_FIELDS + MD_SRAM_FIELDS + ('console_version','cpu_sr','cpu_usp','cpu_ssp','cpu_stopped','cpu_prefetch_hash','frame_hash','sequence_hash','cpu_hash','ram_hash','vram_hash','cram_hash',
            'cpu_pc','vsram_hash','vdp_register_hash','gun_kind','gun_light_hits',
            'gun_interrupts','gun_button_reads','gun_latched_hv','gun_buttons_latched',
            'gun_button_packets','gun_trigger_packets','gun_port_control','gun_external_irq_enabled')
        native = dict.fromkeys(fields, 1) | {'native_entries':100, 'interpreted_opcodes':0,
            'audio_native_opcodes':100, 'audio_interpreted_opcodes':0,
            'audio_native_cycles':1000, 'audio_interpreted_cycles':0}
        reference = native | {'native_entries':0, 'interpreted_opcodes':100,
            'audio_native_opcodes':0, 'audio_interpreted_opcodes':100,
            'audio_native_cycles':0, 'audio_interpreted_cycles':1000}
        self.assertEqual(reference_differences('md',native,reference), [])
        self.assertIn('gun_latched_hv', reference_differences('md',native, reference | {'gun_latched_hv':2}))
        reference.pop('gun_light_hits')
        self.assertIn('gun_light_hits',reference_differences('md',native,reference))


if __name__ == '__main__':
    unittest.main()
