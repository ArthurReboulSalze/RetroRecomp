"""Synthetic cartridge checks; no commercial ROM is required."""
from pathlib import Path
from datetime import datetime, timezone
import hashlib
import json
import os
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
from zipfile import ZipFile
from retrorecomp.megadrive_rom import read_megadrive_rom
from retrorecomp.snes_rom import read_snes_rom
from retrorecomp.console16 import identity_gaps, probe_workers, reference_identity, reference_key, stop_after_failure, conversion_rom, reference_differences, convert16, MD_AUDIO_FIELDS, MD_SRAM_FIELDS, SNES_AUDIO_FIELDS, _md_scan_script, _md_early_start_script, _md_menu_confirm_script
from retrorecomp.core import SDL_REV, ConversionError, StopRequested, module_fingerprint
from retrorecomp.delivery_evidence import replay_routes
from retrorecomp.platforms import compilation_budget
from retrorecomp.snes_chips import device_summary, main_interpreted
from retrorecomp.systems import profile_for_path, discover_roms
from retrorecomp.batch import identify, system_output
from retrorecomp.metadata import game_metadata
from retrorecomp import megadrive, megadrive_rom
from retrorecomp.i18n import STRINGS, log_text, tr
from retrorecomp.languages import LANGUAGES


def md(region=b'JUE'):
    data = bytearray(32768)
    for offset, value in ((0, 0xffc000), (4, 0x200), (0x70, 0x220), (0x78, 0x240)):
        data[offset:offset + 4] = value.to_bytes(4, 'big')
    data[0x100:0x104] = b'SEGA'
    data[0x150:0x158] = b'TEST ROM'
    data[0x1f0:0x1f0 + len(region)] = region
    return bytes(data)


def write_snes_trace(directory, scenario):
    """The --trace file of the Super Nintendo host: a picture that changes on every frame."""
    lines = ['frame,frame_hash,native,interpreted,audio_hash'] + [f'{n},{n:016x},1,0,{n:016x}' for n in range(1, 4)]
    (Path(directory) / f'{scenario}.trace.csv').write_text(chr(10).join(lines) + chr(10), encoding='ascii')


def snes(region=1, mapping='lorom', fast=False):
    data = bytearray(65536)
    offset = 0x7fc0 if mapping == 'lorom' else 0xffc0
    data[offset:offset + 21] = b'TEST ROM'.ljust(21, b' ')
    data[offset + 21] = (0x20 if mapping == 'lorom' else 0x21) | (0x10 if fast else 0)
    data[offset + 23] = 6
    data[offset + 25] = region
    data[offset + 28:offset + 32] = bytes.fromhex('cbed3412')
    data[offset + 60:offset + 62] = bytes.fromhex('0080')
    return bytes(data)


# What every build of a Mega Drive project lists in its reference identity (console16.identity_gaps).
MD_BUILD_FILES = {'CMakeLists.txt': 'project(authored C)', 'cartridge.bin': 'cartridge', 'console16_main.c': 'int main;',
                  'md_backend.c': 'int backend;'}


def authored_executable(project, folder='build'):
    """Where an authored conversion's game is. build/ is the layout of a Ninja build (portable tools, Linux), where
    convert16 finds the project above it on every platform; build/Release/ is Visual Studio's, right on Windows only."""
    return project / folder / ('game.exe' if os.name == 'nt' else 'game')


class Console16Tests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)

    def source(self, name, payload):
        path = self.root / name
        path.write_bytes(payload)
        return path

    def test_md_state_config_lists_its_own_key_and_no_other(self):
        # One key, on Windows and elsewhere: no compatibility line (tests/test_legacy_compat.py pins the refusal).
        from retrorecomp.engine_checkouts import REPOSITORIES
        from retrorecomp.console16_state import write_config
        rom = read_megadrive_rom(self.source('state.md', md()))
        (self.root/'retro_md_game.h').write_text('#define RR_MD_PAL 0\n')
        import os
        class FakeOs:
            def __init__(self, name):
                self.name = name
            def __getattr__(self, attribute):
                return getattr(os, attribute)
        # Only this module sees the fake name: a global os.name would make pathlib build the other system's paths.
        for name in ('nt', 'posix'):
            with patch('retrorecomp.console16_state.os', FakeOs(name)):
                write_config(self.root, rom, 'md', 'Test', REPOSITORIES)
            text = (self.root/'retro16_state_config.h').read_text()
            self.assertRegex(text, r'#define RR16_STATE_ABI "[0-9a-f]{64}"')
            self.assertEqual(text.count('RR16_STATE_ABI'), 1, name)
            self.assertNotIn('COMPAT', text, name)

    def test_bundled_compiler_fingerprint_needs_no_source_file(self):
        import sys
        from types import SimpleNamespace
        name = 'retro_test_bundled_adapter'
        body = 'def generate():\n    return lambda: 42\n'
        loader = SimpleNamespace(get_code=lambda name: compile(body, 'bundle-one/adapter.py', 'exec'))
        module = SimpleNamespace(__file__=str(self.root / 'absent.py'), __loader__=loader)
        with patch.dict(sys.modules, {name: module}):
            original = module_fingerprint(name)
            loader.get_code = lambda name: compile(body, 'bundle-two/adapter.py', 'exec')
            self.assertEqual(module_fingerprint(name), original)
            loader.get_code = lambda name: compile(body.replace('42', '43'), 'adapter.py', 'exec')
            self.assertNotEqual(module_fingerprint(name), original)
            loader.get_code = lambda name: None
            with self.assertRaises(ConversionError):
                module_fingerprint(name)

    def test_md_header_identifies_linear_bin_and_region(self):
        for region, expected in ((b'J', 'ntsc'), (b'U', 'ntsc'), (b'E', 'pal'), (b'JUE', 'multi')):
            path = self.source('Game.bin', md(region))
            self.assertEqual(profile_for_path(path).id, 'md')
            self.assertEqual(read_megadrive_rom(path).standard, expected)

    def test_md_hexadecimal_regions_and_reserved_header_bytes(self):
        # Bit 0/2 = 60 Hz, bit 1/3 = 50 Hz. E retains the old Europe meaning.
        expected = ('unknown', 'ntsc', 'pal', 'multi', 'ntsc', 'ntsc', 'multi', 'multi',
                    'pal', 'multi', 'pal', 'multi', 'multi', 'multi', 'pal', 'multi')
        for digit, timing in zip('0123456789ABCDEF', expected):
            with self.subTest(digit=digit):
                payload = bytearray(md(digit.encode()))
                payload[0x1f3:0x200] = b'JUE RESERVED '.ljust(13, b' ')
                self.assertEqual(read_megadrive_rom(self.source('Game.md', payload)).standard, timing)
        for letters in (b' U ', b'J E', b'juE', b'   ', b'???'):
            timing = {b' U ': 'ntsc', b'J E': 'multi', b'juE': 'multi'}.get(letters, 'unknown')
            self.assertEqual(read_megadrive_rom(self.source('Game.md', md(letters))).standard, timing)

    def test_full_region_labels_override_a_misleading_filename_without_patching_rom(self):
        for label, expected in ((b'EUROPE', 'pal'), (b'Europe', 'pal'), (b'JAPAN', 'ntsc')):
            with self.subTest(label=label):
                payload = md(label)
                path = self.source('Wrong region (USA).md', payload)
                self.assertEqual(identify(path).video_hint, expected)
                self.assertEqual(conversion_rom(path, 'md').standard, expected)
                self.assertEqual(path.read_bytes(), payload)
        for label in (b'EUROPE???', b'JAPAN???'):
            # Not a region the header can say: the file's name still decides nothing, the conversion takes the unknown-region rule.
            from retrorecomp import megadrive
            path = self.source('Malformed (USA).md', md(label))
            rom = conversion_rom(path, 'md')
            self.assertEqual(rom.standard, 'unknown')
            self.assertEqual(megadrive.video_standard(rom), 'ntsc')

    def test_snes_header_identifies_pal_ntsc_and_fastrom(self):
        for mapping in ('lorom', 'hirom'):
            for region, expected in ((1, 'ntsc'), (2, 'pal')):
                path = self.source('Game.rom', snes(region, mapping, fast=True))
                self.assertEqual(profile_for_path(path).id, 'snes')
                self.assertEqual(read_snes_rom(path).standard, expected)
                self.assertEqual(read_snes_rom(path).mapping, mapping)

    def test_copier_header_removed_only_in_memory(self):
        payload = bytes(512) + snes()
        path = self.source('Game.smc', payload)
        rom = read_snes_rom(path)
        self.assertTrue(rom.copier_header)
        self.assertEqual(rom.data, snes())
        self.assertEqual(path.read_bytes(), payload)

    def test_snes_japanese_header_titles_keep_identity_timing_and_hardware_checks(self):
        for mapping in ('lorom', 'hirom'):
            for region, standard in ((0, 'ntsc'), (2, 'pal')):
                with self.subTest(mapping=mapping, region=region):
                    payload = bytearray(snes(region, mapping, fast=True))
                    offset = 0x7fc0 if mapping == 'lorom' else 0xffc0
                    title = 'SFC ｶﾀｶﾅ'.encode('shift_jis')
                    payload[offset:offset+21] = title.ljust(21, b' ')
                    path = self.source('Japanese.sfc', payload)
                    self.assertEqual(profile_for_path(path).id, 'snes')
                    rom = conversion_rom(path, 'snes')
                    self.assertEqual((rom.title, rom.mapping, rom.standard), ('SFC ｶﾀｶﾅ', mapping, standard))
                    self.assertEqual(rom.data, payload)
                    self.assertEqual(path.read_bytes(), payload)
                    payload[offset+22] = 0x34
                    with patch('retrorecomp.console16.dependencies16') as dependencies:
                        with self.assertRaisesRegex(ConversionError, 'enhancement chip'):
                            conversion_rom(self.source('Japanese SA-1.sfc', payload), 'snes')
                        dependencies.assert_not_called()

    def test_snes_header_titles_reject_non_jis_bytes_and_still_reject_bad_checksums(self):
        for invalid in (0x00, 0x1f, 0x7f, 0x80, 0xa0, 0xe0, 0xff):
            with self.subTest(byte=invalid):
                payload = bytearray(snes())
                payload[0x7fc3] = invalid
                with self.assertRaises(ConversionError):
                    read_snes_rom(self.source('Invalid title.sfc', payload))
        payload = bytearray(snes())
        payload[0x7fc0:0x7fd5] = 'ｶﾀｶﾅ'.encode('shift_jis').ljust(21, b' ')
        payload[0x7fde] ^= 1
        with self.assertRaises(ConversionError):
            read_snes_rom(self.source('Invalid checksum.sfc', payload))

    def test_corrupt_or_ambiguous_snes_header_rejected(self):
        broken = bytearray(snes())
        broken[0x7fde] ^= 1
        ambiguous = bytearray(snes())
        ambiguous[0xffc0:0x10000] = snes(mapping='hirom')[0xffc0:0x10000]
        for payload in (broken, ambiguous, bytes(65536)):
            with self.assertRaises(ConversionError):
                read_snes_rom(self.source('Invalid.sfc', payload))

    def test_a_header_whose_checksum_was_never_filled_in_is_accepted_only_when_everything_else_is_credible(self):
        """Power Drive, Fireteam Rogue and some prototypes: checksum $0000 with the complement $FFFF (or $0000)."""
        for mapping in ('lorom', 'hirom'):
            offset = 0x7fc0 if mapping == 'lorom' else 0xffc0
            with self.subTest(mapping=mapping):
                base = bytearray(snes(mapping=mapping))
                base[0 if mapping == 'lorom' else 0x8000] = 0x78            # SEI at the reset vector
                for complement in ('ffff', '0000'):
                    payload = bytearray(base)
                    payload[offset + 28:offset + 32] = bytes.fromhex(complement + '0000')
                    self.assertEqual(read_snes_rom(self.source('Unset.sfc', payload)).mapping, mapping, complement)
                payload = bytearray(base)
                payload[offset + 28:offset + 32] = bytes.fromhex('ffff0000')
                for label, change in (('a complement that is neither', (offset + 28, 0x34)),
                                      ('an opcode no reset starts with', (0 if mapping == 'lorom' else 0x8000, 0x00)),
                                      ('a declared size above the image', (offset + 23, 7)),
                                      ('a map byte that is not regular', (offset + 21, 0x2c))):
                    broken = bytearray(payload)
                    broken[change[0]] = change[1]
                    if label == 'a complement that is neither':
                        broken[offset + 29] = 0x12
                    with self.subTest(case=label):
                        with self.assertRaises(ConversionError):
                            read_snes_rom(self.source('Broken.sfc', broken))
                filled = bytearray(snes(mapping=mapping))   # a checksum that is filled in and wrong stays refused
                filled[offset + 30] ^= 1
                with self.assertRaises(ConversionError):
                    read_snes_rom(self.source('Wrong.sfc', filled))

    def test_nonstandard_map_requires_exact_image_checksum_size_and_reset(self):
        for mapping in ('lorom','hirom'):
            offset=0x7fc0 if mapping=='lorom' else 0xffc0
            original=bytearray(snes(mapping=mapping));original[offset+21]=ord('S')
            original[0]=0x18;original[0x8000]=0x78
            # Checksum/complement pairs always contribute 510 to the byte sum.
            original[offset+28:offset+32]=bytes.fromhex('ffff0000')
            checksum=sum(original)&0xffff
            original[offset+28:offset+30]=(checksum^0xffff).to_bytes(2,'little')
            original[offset+30:offset+32]=checksum.to_bytes(2,'little')
            path=self.source('Nonstandard.sfc',original)
            self.assertEqual(conversion_rom(path,'snes').mapping,mapping)
            self.assertEqual(path.read_bytes(),original)
            for address,value in ((100,1),(offset+23,7),(offset+21,0x23),
                                  (offset+22,0x13),(0 if mapping=='lorom' else 0x8000,0)):
                broken=bytearray(original);broken[address]=value
                # Even repairing the full checksum does not admit a foreign
                # mapping/circuit, wrong length or implausible reset opcode.
                broken[offset+28:offset+32]=bytes.fromhex('ffff0000')
                checksum=sum(broken)&0xffff
                broken[offset+28:offset+30]=(checksum^0xffff).to_bytes(2,'little')
                broken[offset+30:offset+32]=checksum.to_bytes(2,'little')
                if address==100:broken[101]^=1 # stale checksum must reject
                with self.assertRaises(ConversionError):conversion_rom(self.source('Invalid.sfc',broken),'snes')

    def test_archive_identifies_without_extraction_or_writes(self):
        for suffix, payload, expected in (('.md', md(), 'md'), ('.sfc', snes(), 'snes')):
            path = self.root / (expected + '.zip')
            with ZipFile(path, 'w') as archive:
                archive.writestr('folder/Game' + suffix, payload)
            before = path.read_bytes()
            self.assertEqual(identify(path).system, expected)
            self.assertEqual(profile_for_path(path).read_rom(path).data, payload)
            self.assertEqual(path.read_bytes(), before)
        self.assertEqual(len(list(self.root.iterdir())), 2)

    def test_wrong_console_override_does_not_compile_foreign_rom(self):
        path = self.source('Game.bin', md())
        with self.assertRaises(ValueError):
            profile_for_path(path, 'snes')

    def test_unknown_rom_gets_its_own_profile_without_a_catalogue_entry(self):
        from retrorecomp import megadrive, supernintendo
        for system, path in (('md', self.source('Game.md', md())),
                             ('snes', self.source('Game.sfc', snes()))):
            adapter = megadrive if system == 'md' else supernintendo
            rom = conversion_rom(path, system)
            self.assertNotIn(rom.sha256, adapter.PROFILES)
            profile = adapter.profile_for(rom)
            self.assertEqual(profile['source'], 'cartridge')
            self.assertEqual(profile['id'], 'rom-' + rom.sha256)
            self.assertEqual(profile['title'], rom.title)
            self.assertFalse(profile.get('sonic', profile.get('legacy_functions')))
            original = path.read_bytes()
            changed = bytearray(original); changed[0x300] ^= 1
            other = conversion_rom(self.source('Other' + path.suffix, changed), system)
            self.assertNotEqual(adapter.profile_for(other)['id'], profile['id'])
            self.assertEqual(path.read_bytes(), original)

    def test_z80_timing_budget_rejects_shared_native_reference_error(self):
        for native, reference in ((1, 0), (0, 1), (1, 1), (0, None)):
            self.assertIn('z80_timing_budget', reference_differences('md',
                {'z80_timing_misses': native}, {'z80_timing_misses': reference}))
        self.assertNotIn('z80_timing_budget', reference_differences('md',
            {'z80_timing_misses': 0}, {'z80_timing_misses': 0}))
        self.assertNotIn('z80_timing_budget', reference_differences('snes',
            {'z80_timing_misses': 1}, {'z80_timing_misses': 1}))

    def test_md_compares_retirement_without_hiding_an_active_fallback(self):
        native = {'native_entries': 4, 'interpreted_opcodes': 0, 'retired_interpreted_opcodes': 0}
        reference = {'native_entries': 0, 'interpreted_opcodes': 5, 'retired_interpreted_opcodes': 4}
        self.assertNotIn('retired_instruction_count', reference_differences('md', native, reference))
        self.assertEqual(reference['interpreted_opcodes'], 5)
        for retired in (3, 5, None):
            changed = dict(reference, retired_interpreted_opcodes=retired)
            self.assertIn('retired_instruction_count', reference_differences('md', native, changed))
        del reference['retired_interpreted_opcodes']
        self.assertIn('retired_instruction_count', reference_differences('md', native, reference))
        self.assertIn('retired_instruction_count', reference_differences('snes', native, reference))

    def test_unsupported_16bit_hardware_rejected_before_dependencies(self):
        payload = bytearray(snes()); payload[0x7fd6] = 0x34
        with patch('retrorecomp.console16.dependencies16') as dependencies:
            from retrorecomp.console16 import prepare16
            with self.assertRaisesRegex(ConversionError, 'enhancement chip'):
                prepare16(self.source('SA-1.sfc', payload), 'snes')
            large = md() + bytes(0x400000)
            with self.assertRaisesRegex(ConversionError, 'own mapper chip'):
                prepare16(self.source('Banked.md', large), 'md')
            payload = bytearray(md()); payload[0x100:0x110] = b'SEGA 32X'.ljust(16, b' ')
            with self.assertRaisesRegex(ConversionError, '32X'):
                prepare16(self.source('32X.md', payload), 'md')
            dependencies.assert_not_called()

    def test_eeprom_save_limitation_does_not_disable_game_conversion(self):
        from retrorecomp import megadrive
        payload = bytearray(md()); payload[0x1b0:0x1b4] = b'RA\xe8\x40'
        rom = conversion_rom(self.source('EEPROM.md', payload), 'md')
        self.assertIn('EEPROM', megadrive.profile_for(rom)['limitations'][0])

    def test_unknown_snes_lorom_hirom_and_regions_use_instruction_maps(self):
        from retrorecomp import supernintendo
        for mapping in ('lorom', 'hirom'):
            for region, standard in ((1, 'ntsc'), (2, 'pal')):
                with self.subTest(mapping=mapping, standard=standard):
                    path = self.source('Unknown.sfc', snes(region, mapping, fast=True))
                    rom = conversion_rom(path, 'snes')
                    self.assertEqual(supernintendo.video_standard(rom), standard)
                    supernintendo.write_profile(self.root, rom, 'Unknown')
                    header = (self.root / 'retro_snes_game.h').read_text()
                    self.assertIn('#define RR_SN_SMW 0', header)
                    self.assertIn(f'#define RR_SN_PAL {int(standard == "pal")}', header)
                    self.assertIn(rom.sha256, (self.root / 'generated/instruction_program.c').read_text())

    def checks_dir(self):
        """Where convert16 keeps probe files for scan_conversion's authored project: beside its build/ folder."""
        return self.root / 'project/checks'

    def reference_files(self):
        """The files convert16 said the reference of the last pass depends on."""
        return sorted(json.loads((self.checks_dir() / 'reference-inputs.json').read_text(encoding='utf-8')))

    def scan_conversion(self, *, advanced, fail_reference=False, learn_new=True, learned_scenario='advanced',
                        scan_level=None, passes=3, persistent=False, log=None, payload=None, name='Authored.md',
                        audio_cpu=None, project_files=None, workers=1, threads=None, build_files=MD_BUILD_FILES,
                        build_folder='build'):
        """Exercise real conversion scheduling/gates with authored probe results.

        `log` collects the conversion's lines, `payload` and `name` give another cartridge, `audio_cpu` maps a scenario to the
        sound CPU word the host reports (native when it is not named). Every pass writes `build_files` and what
        `project_files(pass)` adds; the executable is in `build_folder`."""
        project = self.root / 'project'
        executable = authored_executable(project, build_folder)
        executable.parent.mkdir(parents=True, exist_ok=True)
        executable.write_bytes(b'authored test executable')
        source = self.source(name, payload or md())
        rom = read_megadrive_rom(source)
        events = []
        scripts = {}
        pass_number = 0

        def prepare(*args, **options):
            nonlocal pass_number
            pass_number += 1
            events.append('build')
            # The files a real build would write beside its sources: what the reference of that pass depends on.
            for relative, text in {**build_files, **(project_files(pass_number) if project_files else {})}.items():
                (project / relative).parent.mkdir(parents=True, exist_ok=True)
                (project / relative).write_text(text, encoding='utf-8')
            return executable

        def probe(executable, directory, frames, *, play=False, reference=False,
                  gun_menu=None, scenario=None, input_script=None, save_state=None, load_state=None, trace=False):
            scenario = scenario or ('play' if play else 'demo')
            if threads is not None:
                threads.append(threading.current_thread().name)
            if not trace:   # the replay of the delivered file is not one of the conversion's own runs
                events.append(('reference:' if reference else 'native:') + scenario
                              + (f'<{Path(load_state).stem}' if load_state is not None else ''))
            if input_script is not None:
                self.assertTrue(input_script.is_file())
                if reference:
                    self.assertEqual(input_script.read_bytes(), scripts[scenario])
                elif not trace:
                    scripts[scenario] = input_script.read_bytes()
            # A chained route loads the end state the previous route saved in
            # the same run directory: the native export and the reference each
            # chain from their own state, written before the next route runs.
            engine = b'reference' if reference else b'native'
            if load_state is not None:
                self.assertEqual(Path(load_state).parent, Path(directory))
                self.assertEqual(Path(load_state).read_bytes(), engine, 'each engine chains from its own state')
            if save_state is not None:
                self.assertEqual(Path(save_state).parent, Path(directory))
                Path(save_state).write_bytes(engine)
            fields = MD_AUDIO_FIELDS + MD_SRAM_FIELDS + ('console_version', 'cpu_sr', 'cpu_usp', 'cpu_ssp', 'cpu_stopped','cpu_prefetch_hash',
                'frame_hash', 'sequence_hash', 'cpu_hash', 'ram_hash', 'vram_hash', 'cram_hash',
                'cpu_pc', 'vsram_hash', 'vdp_register_hash')
            # Later real attract scenes first reached new code after 18,000
            # frames. An authored branch at 20,366 verifies that the ordinary
            # advanced scan discovers it and validates it before learning.
            reached = scenario != 'demo' or frames >= 20366
            fallback = int(learn_new and reached and scenario == learned_scenario and (pass_number == 1 or persistent))
            data = dict.fromkeys(fields, 1)
            data.update(scenario=scenario, frames=frames, native_entries=0 if reference else 100 - fallback,
                interpreted_opcodes=100 if reference else fallback,
                audio_native_opcodes=0 if reference else 200, audio_interpreted_opcodes=200 if reference else 0,
                audio_native_cycles=0 if reference else 800, audio_interpreted_cycles=800 if reference else 0,
                rom_entries=[{'offset': 42}] if fallback else [], audio_cpu=(audio_cpu or {}).get(scenario, 'native'))
            failed_scenario = fail_reference if isinstance(fail_reference, str) else 'advanced'
            if fail_reference and reference and (not advanced or scenario == failed_scenario):
                data['cpu_hash'] = 2
            if trace:   # a picture that changes on every frame, as the host's --trace file would show
                lines = ['frame,frame_hash,native,interpreted,audio_hash,pc,sr,sp,z80_pc,busreq,reset_off,fm_nonzero,psg_nonzero']
                lines += [f'{n},{n:016x},1,0,{n:016x},{n},0,0,0,0,0,1,0' for n in range(1, 4)]
                (Path(directory) / f'{scenario}.trace.csv').write_text(chr(10).join(lines) + chr(10), encoding='ascii')
            return data

        def pack(built, target, emit):
            Path(target).write_bytes(Path(built).read_bytes())

        def learn(rom, checks):
            events.append('learn')
            return int(any(check['rom_entries'] for check in checks))

        emit = log.append if log is not None else (lambda text: None)
        with patch('retrorecomp.console16.prepare16', side_effect=prepare), \
                patch('retrorecomp.console16.probe16', side_effect=probe), \
                patch('retrorecomp.console16.PROBE_WORKERS', workers), \
                patch('retrorecomp.platforms.available_cpus', return_value=8), \
                patch('retrorecomp.core_budget.free_memory_mb', return_value=None), \
                patch('retrorecomp.delivery_evidence.pack_candidate', side_effect=pack), \
                patch('retrorecomp.megadrive.learn_entries', side_effect=learn), \
                patch('retrorecomp.megadrive_z80.learn_variants', return_value=0):
            if fail_reference:
                with self.assertRaisesRegex(ConversionError, 'reference comparison failed'):
                    convert16(source, system_id='md', output=self.root / 'reports',
                              frames=30, passes=passes, md_advanced_scan=advanced, scan_level=scan_level, emit=emit)
                self.assertNotIn('learn', events)
                self.assertFalse((self.root / 'reports/conversion-report.json').exists())
                return events, None
            convert16(source, system_id='md', output=self.root / 'reports',
                      frames=30, passes=passes, md_advanced_scan=advanced, scan_level=scan_level, emit=emit)
        report = json.loads((self.root / 'reports/conversion-report.json').read_text())
        self.assert_written_in_schema_2(report)
        return events, report

    def assert_written_in_schema_2(self, report):
        """The converter writes schema 2 beside its own keys, with the scan level at the top (stage C2)."""
        from retrorecomp.report_schema import fallback_summary, legacy_view, read_report
        self.assertEqual(report['schema'], {'name': 'retro-recomp-report', 'version': 2})
        self.assertEqual(report['scan_level'], report['advanced_scan']['level'])
        document = read_report(report)
        self.assertEqual(document['scan']['level'], report['scan_level'])
        self.assertEqual(document['system']['status'], report['status'])
        self.assertEqual(read_report(legacy_view(report))['cpus'], document['cpus'])
        self.assertEqual(fallback_summary(report)['audio_cpu'], report['audio_cpu'])

    def test_a_last_pass_that_still_ran_recorded_interpreter_code_gets_one_more_pass(self):
        """A quick check asks for one pass; the code its routes still ran on the interpreter is learned by one more (1.7.3)."""
        events, report = self.scan_conversion(advanced=False, learned_scenario='play', passes=1)
        self.assertEqual(events.count('build'), 2)
        self.assertEqual([row['pass'] for row in report['passes']], [1, 2])
        self.assertTrue(report['residual_learning_pass'])
        # The second pass ran with what the first learned: nothing interpreted is left to report.
        self.assertTrue(any(check['interpreted_opcodes'] for check in report['passes'][0]['checks']))
        self.assertFalse(any(check['interpreted_opcodes'] for check in report['passes'][1]['checks']))

    def test_the_extra_pass_is_taken_once_even_when_the_interpreter_is_still_used(self):
        events, report = self.scan_conversion(advanced=False, learned_scenario='play', passes=2, persistent=True)
        self.assertEqual(events.count('build'), 3)
        self.assertTrue(report['residual_learning_pass'])

    def test_no_extra_pass_when_the_last_pass_ran_no_interpreted_opcode(self):
        events, report = self.scan_conversion(advanced=False, learn_new=False, passes=1)
        self.assertEqual(events.count('build'), 1)
        self.assertNotIn('residual_learning_pass', report)

    def test_passes_the_settings_allow_are_not_extended_when_the_first_learned_everything(self):
        events, report = self.scan_conversion(advanced=False, learned_scenario='play', passes=3)
        self.assertEqual(events.count('build'), 2)
        self.assertNotIn('residual_learning_pass', report)

    def test_advanced_md_scan_validates_new_paths_before_learning_and_regeneration(self):
        events, report = self.scan_conversion(advanced=True)
        self.assertEqual(events[:16], ['build', 'native:demo', 'native:play', 'native:advanced', 'native:early-start',
                                      'native:menu-confirm', 'native:long-1', 'native:long-2',
                                      'reference:demo', 'reference:play', 'reference:advanced',
                                      'reference:early-start', 'reference:menu-confirm',
                                      'reference:long-1', 'reference:long-2', 'learn'])
        self.assertEqual(events.count('build'), 2)
        self.assertEqual([check['frames'] for check in report['final_checks']],
                         [24000, 30, 6000, 1800, 6000, 18000, 18000])
        self.assertEqual(report['native_percentage'], [100.0] * 7)
        self.assertEqual(report['advanced_scan']['additional_frames'], 73770)
        self.assertEqual(report['advanced_scan']['demo_frames'], 24000)
        # The pseudo-random routes are reproducible: seed and index are kept
        # in the report, and the same script drove the native and reference runs.
        routes = report['advanced_scan']['long_routes']
        self.assertEqual([route['scenario'] for route in routes], ['long-1', 'long-2'])
        self.assertTrue(all(route['seed'].startswith('md-long:') for route in routes))
        self.assertEqual([check.get('input_route', {}).get('index') for check in report['final_checks']],
                         [None, None, None, None, None, 0, 1])
        # Routes are independent by default: no saved state is written or read.
        self.assertEqual([route['continues_from'] for route in routes], [None, None])
        self.assertEqual([check.get('input_route', {}).get('continues_from') for check in report['final_checks']],
                         [None] * 7)
        self.assertFalse(any('<' in event for event in events))
        self.assertFalse((self.checks_dir() / 'long-1.state').exists())
        self.assertTrue(report['advanced_scan']['reference_before_learning'])
        self.assertTrue(report['native_validation']['passed'])

    def test_extended_level_runs_a_shorter_attract_and_one_route(self):
        events, report = self.scan_conversion(advanced=False, scan_level='extended')
        self.assertEqual(events[:7], ['build', 'native:demo', 'native:play', 'native:advanced', 'native:early-start',
                                     'native:menu-confirm', 'native:long-1'])
        self.assertNotIn('native:long-2', events)
        self.assertEqual([check['frames'] for check in report['final_checks']], [12000, 30, 6000, 1800, 6000, 18000])
        self.assertEqual(report['advanced_scan']['level'], 'extended')
        self.assertEqual(report['advanced_scan']['demo_frames'], 12000)
        self.assertEqual([route['scenario'] for route in report['advanced_scan']['long_routes']], ['long-1'])

    def test_quick_level_wins_over_the_former_switch(self):
        events, report = self.scan_conversion(advanced=True, scan_level='quick')
        self.assertEqual(events[:3], ['build', 'native:demo', 'native:play'])
        self.assertEqual(report['advanced_scan']['level'], 'quick')
        self.assertFalse(report['advanced_scan']['enabled'])

    def test_chained_routes_continue_from_the_previous_route_state_when_enabled(self):
        with patch('retrorecomp.console16.CHAIN_LONG_ROUTES', True):
            events, report = self.scan_conversion(advanced=True)
        # The second route continues from the first route's saved end state, on both native passes (the reference runs of
        # the first pass are compared again on the second), in the report and on the check itself.
        self.assertEqual(events[6:8], ['native:long-1', 'native:long-2<long-1'])
        self.assertEqual(events[13:15], ['reference:long-1', 'reference:long-2<long-1'])
        routes = report['advanced_scan']['long_routes']
        self.assertEqual([route['continues_from'] for route in routes], [None, 'long-1'])
        self.assertEqual([check.get('input_route', {}).get('continues_from') for check in report['final_checks']],
                         [None, None, None, None, None, None, 'long-1'])
        self.assertEqual(events.count('native:long-2<long-1'), 2)
        self.assertEqual(events.count('reference:long-2<long-1'), 1)
        self.assertTrue((self.checks_dir() / 'long-1.state').is_file())
        self.assertTrue((self.checks_dir() / 'reference/long-1.state').is_file())
        self.assertFalse((self.checks_dir() / 'long-2.state').exists(), 'the last route saves nothing')
        self.assertTrue(report['native_validation']['passed'])
        self.assertEqual(datetime.fromisoformat(report['created_utc']).tzinfo, timezone.utc)

    def test_a_later_pass_reuses_the_reference_only_when_its_build_files_are_identical(self):
        """The translations are not run by the reference, so a pass that changed only them compares with the reference of
        the first pass."""
        def only_translations(number):
            return {'host.c': 'int host;', 'md_z80_generated.c': f'/* pass {number} */'}

        events, report = self.scan_conversion(advanced=False, learned_scenario='play', project_files=only_translations)
        self.assertEqual((events.count('build'), events.count('reference:play'), events.count('native:play')), (2, 1, 2))
        self.assertEqual(report['native_validation']['reference_reused_from_pass'], 1)
        self.assertEqual(self.reference_files(), sorted([*MD_BUILD_FILES, 'host.c']))

    def test_a_changed_build_file_makes_the_reference_runs_again(self):
        def a_header_too(number):
            return {'host.c': 'int host;', 'learned.h': f'#define LEARNED {number}', 'md_z80_generated.c': 'x'}

        events, report = self.scan_conversion(advanced=False, learned_scenario='play', project_files=a_header_too)
        self.assertEqual((events.count('build'), events.count('reference:play'), events.count('reference:demo')), (2, 2, 2))
        self.assertNotIn('reference_reused_from_pass', report['native_validation'])
        self.assertEqual(self.reference_files(), sorted([*MD_BUILD_FILES, 'host.c', 'learned.h']))

    def test_an_identity_without_a_file_every_build_lists_never_reuses_the_reference(self):
        """Nothing listed at all, or one of the four missing: identical on both passes, and the reference runs again."""
        base = self.root
        for number, absent in enumerate([list(MD_BUILD_FILES), *([name] for name in MD_BUILD_FILES)]):
            with self.subTest(absent=absent):
                self.root = base / str(number)
                self.root.mkdir()
                log = []
                files = {name: text for name, text in MD_BUILD_FILES.items() if name not in absent}
                events, report = self.scan_conversion(advanced=False, learned_scenario='play', build_files=files, log=log)
                self.assertEqual((events.count('build'), events.count('reference:play'), events.count('reference:demo')),
                                 (2, 2, 2))
                self.assertNotIn('reference_reused_from_pass', report['native_validation'])
                self.assertEqual(self.reference_files(), sorted(files))
                lines = [line for line in log if 'the reference runs again' in line]
                self.assertEqual(len(lines), 1)
                self.assertTrue(all(name in lines[0] for name in absent), lines[0])

    def test_the_reference_is_reused_on_a_build_layout_only_where_its_build_files_are_found(self):
        base = self.root
        for folder in ('build', 'build/Release'):
            with self.subTest(folder=folder):
                self.root = base / folder.replace('/', '-')
                self.root.mkdir()
                log = []
                events, report = self.scan_conversion(advanced=False, learned_scenario='play', build_folder=folder,
                                                      log=log)
                # build/Release/ is Visual Studio's folder: elsewhere convert16 reads one level too low and finds nothing.
                found = folder == 'build' or os.name == 'nt'
                self.assertEqual(events.count('reference:play'), 1 if found else 2)
                self.assertEqual('reference_reused_from_pass' in report['native_validation'], found)
                self.assertEqual(any('the reference runs again' in line for line in log), not found)

    def test_the_files_the_reuse_guard_asks_for_are_the_ones_a_build_writes(self):
        self.assertEqual(identity_gaps(MD_BUILD_FILES, 'md'), [])
        for system, cartridge in (('md', 'cartridge.bin'), ('snes', 'cartridge.sfc')):
            names = identity_gaps({}, system)
            self.assertEqual(names, ['CMakeLists.txt', cartridge, 'console16_main.c', f'{system}_backend.c'])
            for host in names[2:]:
                self.assertTrue((Path(__file__).resolve().parents[1] / 'native' / host).is_file(), host)

    def test_the_reference_key_changes_with_a_route_its_length_or_its_input_script(self):
        script = self.root / 'route.txt'
        script.write_bytes(b'press start')
        checks = [{'scenario': 'play', 'frames': 30}]
        key = reference_key({'a.c': '0'}, checks, {'play': script})
        self.assertEqual(key, reference_key({'a.c': '0'}, checks, {'play': script}))
        others = [reference_key({'a.c': '1'}, checks, {'play': script}),
                  reference_key({'a.c': '0'}, [{'scenario': 'play', 'frames': 31}], {'play': script}),
                  reference_key({'a.c': '0'}, checks + [{'scenario': 'demo', 'frames': 30}], {'play': script}),
                  reference_key({'a.c': '0'}, checks, {})]
        script.write_bytes(b'press fire')
        others.append(reference_key({'a.c': '0'}, checks, {'play': script}))
        self.assertTrue(all(other != key for other in others))

    def test_the_reference_identity_leaves_out_only_the_translations(self):
        project = self.root / 'identity'
        names = ('CMakeLists.txt', 'host.c', 'engine/x.h', 'cartridge.bin', 'steps/a.c', 'generated/game_layout.c',
                 'generated/game_part00.c', 'generated/game_decls.h', 'md_z80_generated.c', 'generated/instruction_program.c',
                 'snes_spc_ops.inc', 'build/y.c', 'checks/z.c', 'notes.json', 'trace.log', 'engine/build/inner.c')
        for name in names:
            (project / name).parent.mkdir(parents=True, exist_ok=True)
            (project / name).write_text(name, encoding='utf-8')
        (project / 'CMakeLists.txt').write_text('file(GLOB GENERATED "steps/*.c" "generated/*_layout.c")', encoding='utf-8')
        self.assertEqual(sorted(reference_identity(project, 'md')),
                         ['CMakeLists.txt', 'cartridge.bin', 'engine/build/inner.c', 'engine/x.h',
                          'generated/game_decls.h', 'generated/game_layout.c', 'host.c', 'snes_spc_ops.inc'])
        self.assertEqual(sorted(reference_identity(project, 'snes')),
                         ['CMakeLists.txt', 'cartridge.bin', 'engine/build/inner.c', 'engine/x.h',
                          'generated/game_decls.h', 'generated/game_layout.c', 'generated/game_part00.c', 'host.c',
                          'md_z80_generated.c', 'steps/a.c'])

    def test_a_machine_cmake_file_is_part_of_the_reference_identity(self):
        project = self.root / 'machine-cmake'
        project.mkdir(parents=True)
        (project / 'CMakeLists.txt').write_text('project(authored C)', encoding='utf-8')
        self.assertNotIn('machine.cmake', reference_identity(project, 'snes'))
        (project / 'machine.cmake').write_text('# flags', encoding='utf-8')
        self.assertIn('machine.cmake', reference_identity(project, 'snes'))
        self.assertIn('machine.cmake', reference_identity(project, 'md'))

    def test_the_machine_hook_is_one_generic_optional_line_and_only_the_mega_drive_writes_its_file(self):
        """console16 writes the same include line for every 16-bit machine, outside any machine branch; a machine without
        machine.cmake builds as before. Its settings live in the generator of the machine that owns them."""
        import inspect
        from retrorecomp import console16, megadrive_codegen
        line = "    common += 'include(${CMAKE_CURRENT_LIST_DIR}/machine.cmake OPTIONAL)\\n'"
        source = inspect.getsource(console16._write_build)
        self.assertEqual(source.splitlines().count(line), 1)
        self.assertEqual(source.count('machine.cmake OPTIONAL'), 1)
        self.assertNotIn('unwind', source)
        self.assertNotIn('falign', source)
        self.assertIn("write_changed(project / 'machine.cmake', MACHINE_CMAKE)",
                      inspect.getsource(megadrive_codegen.generate_steps))
        self.assertIn('-fno-asynchronous-unwind-tables', megadrive_codegen.MACHINE_CMAKE)
        self.assertIn('if(UNIX AND NOT APPLE', megadrive_codegen.MACHINE_CMAKE)
        root = Path(__file__).resolve().parents[1] / 'retrorecomp'
        writers = sorted(path.name for path in root.rglob('*.py') if "'machine.cmake'" in path.read_text(encoding='utf-8'))
        self.assertEqual(writers, ['console16.py', 'megadrive_codegen.py'])   # console16 only reads it (reference_identity)

    def test_every_translation_left_out_of_the_reference_identity_is_off_when_the_interpreter_is_forced(self):
        """The gates the identity relies on (console16.TRANSLATIONS): removing one must fail here."""
        root = Path(__file__).resolve().parents[1]

        def text(name):
            return (root / name).read_text(encoding='utf-8')

        self.assertIn('if (!rr_spc_native_enabled()) return NULL;', text('retrorecomp/snes_spc.py'))
        self.assertIn('if (!rr_sn_active) return NULL;', text('retrorecomp/snes_codegen.py'))
        self.assertIn('rr_spc_set_mode(native, headless);', text('native/snes_backend.c'))
        self.assertIn('rr_snes_native_set_enabled(native);', text('native/snes_backend.c'))
        codegen = text('retrorecomp/megadrive_codegen.py')
        self.assertEqual(codegen.count('rr_md_native_lookup(pc)'), 2)
        self.assertIn('if (!genesis_force_interp()) {\n        const RrMdNativeStep *op = rr_md_native_lookup(pc);', codegen)
        self.assertIn('if(!genesis_force_interp() && (changed || !rr_prepared_native))', codegen)
        z80 = text('native/md_z80_runtime.c')
        self.assertIn('in_reference = rr_md_z80_force_reference();\n    if (!in_reference) {', z80)
        self.assertEqual(z80.count('rr_md_z80_bodies('), 1)

    def test_two_probes_at_once_come_out_of_the_share_of_the_batch_and_the_free_memory(self):
        for cpus, expected in ((24, ((1, 2), (8, 2))), (4, ((1, 2), (2, 2), (3, 1), (8, 1)))):
            with patch('retrorecomp.platforms.available_cpus', return_value=cpus), \
                    patch('retrorecomp.core_budget.free_memory_mb', return_value=None):
                self.assertEqual(probe_workers(False), 2)       # converted alone
                self.assertEqual(probe_workers(True), 1)        # chained routes run in order
                for jobs, workers in expected:
                    with compilation_budget(jobs):
                        self.assertEqual(probe_workers(False), workers, (cpus, jobs))
        with patch('retrorecomp.platforms.available_cpus', return_value=24), \
                patch('retrorecomp.core_budget.free_memory_mb', return_value=400):
            self.assertEqual(probe_workers(False), 1)           # 400 MB free: one 256 MB probe

    def test_a_failure_or_a_stop_in_one_of_two_routes_leaves_the_queued_ones_unstarted(self):
        for error in (ConversionError('route b failed'), StopRequested('stopped')):
            started, failing = [], threading.Event()

            def run(row):
                started.append(row)
                if row == 'b':
                    failing.set()
                    raise error
                failing.wait(5)
                time.sleep(0.2)     # still running while the other worker takes the next route
                return row

            with self.assertRaises(type(error)) as caught:
                replay_routes(['a', 'b', 'c', 'd'], stop_after_failure(run), workers=2)
            self.assertIs(caught.exception, error)
            self.assertEqual(sorted(started), ['a', 'b'])

    def test_the_runs_of_a_pass_go_two_at_a_time_through_the_whole_conversion(self):
        threads = []
        events, report = self.scan_conversion(advanced=True, learned_scenario='play', workers=2, threads=threads)
        self.assertGreater(len({name for name in threads if name.startswith('packed-replay')}), 1)
        for scenario in ('demo', 'play', 'long-1', 'long-2'):
            self.assertEqual(events.count('native:' + scenario), events.count('build'), scenario)
        self.assertTrue(report['native_validation']['passed'])
        self.assertTrue(report['native_validation']['packed_reference_match'])
        self.assertEqual(len(report['final_checks']), 7)

    def test_standard_md_scan_keeps_two_scenarios(self):
        events, report = self.scan_conversion(advanced=False)
        self.assertEqual(events.count('build'), 1)
        self.assertNotIn('native:advanced', events)
        self.assertFalse(report['advanced_scan']['enabled'])
        self.assertEqual([check['frames'] for check in report['final_checks']], [30, 30])
        self.assertEqual(events[:5], ['build', 'native:demo', 'native:play', 'reference:demo', 'reference:play'])
        # Reference runs once per conversion for unchanged routes and inputs, native runs every pass.
        self.assertEqual((events.count('reference:demo'), events.count('reference:play')), (1, 1))
        self.assertEqual(events.count('native:play'), events.count('build'))
        self.assertTrue(report['native_validation']['reference_before_learning'])
        self.assertEqual(report['status'], 'supported')
        self.assertEqual(report['cartridge_profile']['source'], 'cartridge')
        self.assertFalse(report['cartridge_profile']['catalogue_required'])
        # The delivered (compressed) file was replayed on both routes and its liveness recorded (G5, G8).
        self.assertTrue(report['native_validation']['packed_reference_match'])
        self.assertEqual(len(report['packed_candidate_sha256']), 64)
        self.assertEqual([check['liveness']['picture_changes'] for check in report['final_checks']], [2, 2])

    # ---- the honesty of the Mega Drive report (gate G15) and what the report states (gate G2, writer side)

    def test_the_md_report_states_its_flags_scope_and_agreement_and_the_reader_does_not_see_none(self):
        from retrorecomp.report_schema import read_report
        log = []
        events, report = self.scan_conversion(advanced=False, log=log)
        document = read_report(report)
        for key in ('hardware_fidelity_validated', 'full_game_validated', 'physical_latency_measured',
                    'independent_cpu_oracle', 'cpu_fidelity_validated', 'universal_zero_fallback_claim'):
            self.assertIs(document['honesty'][key], False, key)
        self.assertIs(document['validation']['cpu_fidelity']['agreement'], True)
        self.assertEqual(set(report['qualification_scope']),
                         {'routes', 'cartridge_hardware', 'controls', 'universal_zero_fallback_claim'})
        self.assertIn('not a full playthrough', report['qualification_scope']['routes'])
        # The players the game offers, as the multiplayer lobby reads them (netplay/lobby_check.players_in_report).
        from retrorecomp.netplay.lobby_check import players_in_report
        self.assertTrue(report['qualification_scope']['controls'].startswith('players 1 to 2'))
        self.assertEqual((report['input_players'], report['multitap']), (2, None))
        self.assertEqual(players_in_report({**report, 'system': {'id': 'md'}}), 2)
        self.assertIs(report['qualification_scope']['universal_zero_fallback_claim'], False)
        self.assertNotIn('exact', json.dumps(report['qualification_scope']).lower())
        # The refusal of the oracle and the agreement are in the writer's own keys too (the website and old readers read those).
        self.assertIs(report['native_validation']['independent_cpu_oracle'], False)
        self.assertIs(report['native_validation']['cpu_agreement'], True)
        self.assertIs(report['native_validation']['cpu_fidelity_validated'], False)

    def test_the_md_report_says_main_cpu_only_and_gives_a_coverage_flag_and_a_closing_line(self):
        from retrorecomp.report_schema import read_report
        log = []
        events, report = self.scan_conversion(advanced=False, log=log)
        self.assertIn('main CPU only', report['native_percentage_scope'])
        self.assertIn('audio_native_percentage', report['native_percentage_scope'])
        self.assertIs(report['native_coverage'], True)
        self.assertEqual(log[-1], 'Mega Drive: TEST ROM ready (no interpreter on the routes played).')
        self.assertEqual((report['main_cpu'], report['audio_cpu']), ('native', 'native'))
        main = read_report(report)['cpus'][0]
        self.assertEqual((main['reported_label'], main['mode']), ('native', 'native'))
        self.assertIsNone(main['scenarios'][0]['cycles'], 'a count of instructions is never turned into cycles')
        # A route that still ran recorded interpreter code: the flag, the closing line and the words say so.
        log = []
        events, report = self.scan_conversion(advanced=False, learned_scenario='play', passes=2, persistent=True, log=log)
        self.assertIs(report['native_coverage'], False)
        self.assertEqual(log[-1], 'Mega Drive: TEST ROM ready (interpreter fallback reported).')
        self.assertEqual(report['main_cpu'], 'hybrid')
        self.assertEqual(read_report(report)['cpus'][0]['reported_label'], 'hybrid')
        # The counts of the sound line carry the native side and the share of cycles (100 % here: 800 native, 0 interpreted).
        line = next(line for line in log if line.startswith('Mega Drive play: 30 frames,'))
        self.assertIn('interpreted main CPU opcodes (99 native). Sound CPU: 0 interpreted Z80 opcodes (100.00 % of its cycles native).', line)

    def test_the_sound_cpu_word_is_the_one_of_every_scenario_and_never_the_last_one_alone(self):
        for words, expected in (({'demo': 'native', 'play': 'native'}, 'native'),
                                ({'demo': 'hybrid', 'play': 'native'}, 'hybrid'),
                                ({'demo': 'native', 'play': 'hybrid'}, 'hybrid'),
                                ({'demo': 'native', 'play': 'interpreted'}, 'hybrid'),
                                ({'demo': 'not_run', 'play': 'native'}, 'native'),
                                ({'demo': 'not_run', 'play': 'not_run'}, 'not_run')):
            with self.subTest(words=words):
                events, report = self.scan_conversion(advanced=False, audio_cpu=words, learn_new=False)
                self.assertEqual(report['audio_cpu'], expected)
        from retrorecomp.console16 import cpu_mode, main_cpu_mode
        self.assertEqual(cpu_mode(()), 'interpreted')
        self.assertEqual([main_cpu_mode(*counts) for counts in ((9, 0), (9, 1), (0, 5), (0, 0))],
                         ['native', 'hybrid', 'interpreted', 'not_run'])

    def test_the_md_report_states_the_state_format_the_saves_the_pads_and_the_sdl_pin_it_knows(self):
        from retrorecomp.console16_state import MD_PORTABLE_STATE_ABI
        from retrorecomp.report_schema import read_report
        events, report = self.scan_conversion(advanced=False)
        rom = read_megadrive_rom(self.root / 'Authored.md')
        states = report['game_states']
        self.assertEqual((states['schema'], states['machine'], states['rom_identity']),
                         (f'RR16ST1-MD-{MD_PORTABLE_STATE_ABI}', 'md', rom.sha256))
        # No state was loaded in a fresh process in this conversion (the routes are not chained): nothing says so.
        self.assertNotIn('fresh_process_verified', states)
        self.assertNotIn('validation', states)
        self.assertEqual(report['input_players'], 2)
        self.assertEqual(report['peripheral'], {'pad': 'three_button', 'gun_device': None})
        self.assertEqual(report['sdl_revision'], SDL_REV)
        self.assertNotIn('compiler_signature', report, 'no 16-bit writer computes one')
        document = read_report(report)
        self.assertEqual({key: document['states'][key] for key in ('schema', 'machine', 'rom_identity')},
                         {'schema': states['schema'], 'machine': 'md', 'rom_identity': rom.sha256})
        self.assertIsNone(document['states']['fresh_process_verified'])
        self.assertIsNone(document['states']['validation'])
        self.assertEqual(document['runtime']['input_players'], 2)
        self.assertEqual(document['runtime']['peripheral'], report['peripheral'])
        self.assertEqual(document['build']['sdl_revision'], SDL_REV)
        self.assertIsNone(document['build']['compiler_signature'])
        # A cartridge with no memory: the verdict is stated, the proof of saves is not.
        saves = document['saves']
        self.assertEqual((saves['supported'], saves['scope'], saves['path']), (False, 'none', None))
        self.assertIn('no battery or extra memory', saves['reason'])
        self.assertIsNone(saves['validation'])
        self.assertEqual(saves['cartridge_memory'], {'kind': 'none', 'bytes': 0, 'battery': False})

    def test_chained_routes_are_the_only_fresh_process_state_check_a_conversion_records(self):
        from retrorecomp.report_schema import read_report
        with patch('retrorecomp.console16.CHAIN_LONG_ROUTES', True):
            events, report = self.scan_conversion(advanced=True)
        states = report['game_states']
        self.assertIs(states['fresh_process_verified'], True)
        self.assertEqual(states['validation']['chained_routes'], {'long-2': 'long-1'})
        self.assertEqual((states['validation']['process'], states['validation']['kind']), ('fresh', 'route_chain'))
        self.assertIs(states['validation']['compressed_copy'], True)
        self.assertIs(states['validation']['compared_with_reference'], True)
        self.assertIn('not a key press', states['validation']['scope'])
        document = read_report(report)['states']
        self.assertIs(document['fresh_process_verified'], True)
        self.assertEqual(document['validation']['chained_routes'], {'long-2': 'long-1'})
        # Without chaining (the default) the same scan states nothing of the kind.
        events, report = self.scan_conversion(advanced=True)
        self.assertNotIn('fresh_process_verified', report['game_states'])

    def test_md_ordinary_saves_follow_the_cartridge_memory_and_never_claim_a_test(self):
        from retrorecomp.console16 import MD_SAVE_FILE, md_ordinary_saves
        saved = {'supported': True, 'reason': None, 'path': MD_SAVE_FILE, 'validation': None}
        for memory, expected in (
                ({'kind': 'sram', 'bytes': 16384, 'battery': True, 'implemented': True},
                 {**saved, 'scope': 'battery SRAM, 16384 bytes'}),
                ({'kind': 'eeprom', 'bytes': 256, 'battery': True, 'chip': 'X24C02', 'implemented': True},
                 {**saved, 'scope': 'serial EEPROM X24C02, 256 bytes'}),
                ({'kind': 'sram', 'bytes': 8192, 'battery': False, 'implemented': True},
                 {'supported': False, 'path': None, 'validation': None, 'scope': 'sram without a battery',
                  'reason': 'the cartridge declares extra RAM without a battery: it is not kept between runs'}),
                ({'kind': 'eeprom', 'bytes': 0, 'battery': True, 'implemented': False},
                 {'supported': False, 'path': None, 'validation': None, 'scope': 'eeprom, circuit not implemented',
                  'reason': 'this EEPROM circuit is not implemented; use the F8/F9 quick states'}),
                ({'kind': 'none', 'bytes': 0, 'battery': False},
                 {'supported': False, 'path': None, 'validation': None, 'scope': 'none',
                  'reason': 'the cartridge declares no battery or extra memory (cartridge_memory: none)'})):
            with self.subTest(memory=memory):
                self.assertEqual(md_ordinary_saves(memory), expected)
        # The file is the one the game writes: native/cart_save.c names it datas/saves/<name>-<12 hex>.rrsram.
        self.assertEqual(MD_SAVE_FILE, 'datas/saves/<game-slug>-<rom-sha12>.rrsram')
        source = (Path(__file__).resolve().parents[1] / 'native' / 'cart_save.c').read_text(encoding='utf-8')
        self.assertIn('rr_game_data_file(path, capacity, "saves", RR16_STATE_NAME, RR16_STATE_ROM, ".rrsram")', source)
        # The reader derives the same verdict from the layout alone for a report that has no such key.
        from retrorecomp.report_schema import read_report
        events, report = self.scan_conversion(advanced=False)
        legacy = {key: value for key, value in report.items() if key != 'ordinary_saves'}
        legacy.pop('schema'), legacy.pop('read_from')
        derived = {key: read_report(legacy)['saves'][key] for key in ('supported', 'reason')}
        self.assertEqual(derived, {key: report['ordinary_saves'][key] for key in ('supported', 'reason')})

    def test_a_battery_cartridge_states_its_save_file_in_the_conversion_report(self):
        from retrorecomp.report_schema import read_report
        payload = bytearray(md())
        payload[0x1b0:0x1b4] = b'RA\xe0\x20'                       # battery-backed RAM, one byte per address
        payload[0x1b4:0x1bc] = (0x200000).to_bytes(4, 'big') + (0x203fff).to_bytes(4, 'big')
        events, report = self.scan_conversion(advanced=False, payload=bytes(payload))
        self.assertEqual(report['cartridge_memory']['kind'], 'sram')
        saves = read_report(report)['saves']
        self.assertEqual((saves['supported'], saves['scope'], saves['path']),
                         (True, 'battery SRAM, 16384 bytes', 'datas/saves/<game-slug>-<rom-sha12>.rrsram'))
        self.assertIsNone(saves['validation'])
        self.assertEqual(saves['cartridge_memory']['kind'], 'sram')

    def test_the_md_pad_is_three_or_six_buttons_as_the_cartridge_profile_says_and_a_gun_is_the_catalogues(self):
        payload = bytearray(md())
        payload[0x190:0x192] = b'J6'
        events, report = self.scan_conversion(advanced=False, payload=bytes(payload))
        self.assertEqual(report['peripheral'], {'pad': 'six_button', 'gun_device': None})
        events, report = self.scan_conversion(advanced=False, name='Menacer.md')
        self.assertEqual(report['peripheral'], {'pad': 'three_button', 'gun_device': 'menacer',
                                                'device': 'menacer', 'port': 2, 'host_input': 'mouse', 'guns': 1})
        self.assertEqual(report['input_players'], 2)

    def test_the_super_nintendo_report_changes_only_in_the_words_of_the_sound_cpu_the_scope_of_its_percentage_and_the_log(self):
        """G15 of the Mega Drive shares console16.py with the Super Nintendo: what reaches it is W3 (the sound CPU's word over
        every scenario, `native_percentage_scope`) and the lines of the log (W9, W10); every Mega Drive key stays out of its report."""
        from retrorecomp.report_schema import read_report
        executable = authored_executable(self.root / 'snes-words')
        executable.parent.mkdir(parents=True)
        executable.write_bytes(b'authored executable')
        source = self.source('Words.sfc', snes())
        log = []

        def probe(executable, directory, frames, *, play=False, reference=False, **options):
            from retrorecomp.snes_cart import REPORT_FIELDS
            scenario = 'play' if play else 'demo'
            fields = SNES_AUDIO_FIELDS + REPORT_FIELDS + ('frame_hash', 'sequence_hash', 'cpu_hash', 'ram_hash',
                'vram_hash', 'cram_hash', 'cpu_pc', 'oam_hash', 'high_oam_hash', 'apu_ram_hash',
                'cpu_cycles', 'master_cycles', 'apu_cycles')
            data = dict.fromkeys(fields, 1)
            data.update(scenario=scenario, frames=frames, native_entries=100, interpreted_opcodes=0,
                audio_native_opcodes=200, audio_interpreted_opcodes=0, audio_native_cycles=800, audio_interpreted_cycles=0,
                audio_cpu='hybrid' if scenario == 'demo' else 'native')
            if options.get('trace'): write_snes_trace(directory, scenario)
            return data

        with patch('retrorecomp.console16.prepare16', return_value=executable), \
                patch('retrorecomp.console16.probe16', side_effect=probe), \
                patch('retrorecomp.console16.PROBE_WORKERS', 1), \
                patch('retrorecomp.supernintendo.learn_ram_variants', return_value=0), \
                patch('retrorecomp.snes_spc.learn', return_value=0), \
                patch('retrorecomp.delivery_evidence.pack_candidate', side_effect=lambda built, target, emit: Path(target).write_bytes(Path(built).read_bytes())), \
                patch('retrorecomp.console16.reference_differences', return_value=[]):
            convert16(source, system_id='snes', output=self.root / 'reports', frames=30, passes=1, emit=log.append)
        report = json.loads((self.root / 'reports/conversion-report.json').read_text())
        self.assert_written_in_schema_2(report)
        # W3: the word over both scenarios (the last alone would have said native), and the scope beside the percentage.
        self.assertEqual(report['audio_cpu'], 'hybrid')
        self.assertIn('main CPU only', report['native_percentage_scope'])
        # Nothing of the Mega Drive's additions: no key, and the keys they extend keep their former content.
        for key in ('main_cpu', 'native_coverage', 'input_players', 'ordinary_saves', 'sdl_revision'):
            self.assertNotIn(key, report)
        self.assertEqual(set(report['game_states']), {'supported', 'save_key', 'load_key', 'slots', 'compatibility'})
        self.assertEqual(set(report['qualification_scope']), {'routes', 'coprocessors', 'controls', 'universal_zero_fallback_claim'})
        self.assertIsNone(report['peripheral'])
        self.assertNotIn('cpu_agreement', report['native_validation'])
        self.assertIs(report['native_validation']['independent_cpu_oracle'], False)
        document = read_report(report)
        self.assertIsNone(document['cpus'][0]['reported_label'])
        self.assertIsNone(document['saves']['supported'])
        self.assertIsNone(document['runtime']['input_players'])
        self.assertIsNone(document['build']['sdl_revision'])
        # The log: the line of each route keeps its SNES form (no native count), there is no closing line, the comparison line is W9's.
        self.assertIn('Super Nintendo demo: 30 frames, 0 interpreted main CPU opcodes. Sound CPU: 0 interpreted SPC700 opcodes.', log)
        self.assertFalse(any(line.endswith('ready (no interpreter on the routes played).') for line in log))
        self.assertIn('Internal reference comparison (the same build with every instruction interpreted): CPU, memory, visible '
                      'frames and audio PCM match. Not a hardware comparison.', log)
        self.assertIn('65816 and SPC700 sound CPU use guarded native code. Hardware fidelity is a separate check.', log)

    def test_the_log_lines_of_the_md_conversion_say_what_the_interpreter_and_the_reference_are(self):
        log = []
        self.scan_conversion(advanced=False, log=log)
        self.assertIn('68000 and sound Z80: guarded native code, with a counted interpreter for what is not translated. '
                      'Hardware fidelity is a separate check.', log)
        self.assertTrue(any('Internal reference comparison (the same build with every instruction interpreted)' in line
                            and line.endswith('Not a hardware comparison.') for line in log))
        # The lines the stubbed build would print are in the sources (the build is not run here).
        from retrorecomp import console16, console16_optimization
        sources = [Path(module.__file__).read_text(encoding='utf-8') for module in (console16, console16_optimization)]
        self.assertTrue(all('exact PC/stack' not in text and 'full validation' not in text for text in sources))
        self.assertIn('guest PC and stack kept in the native code.', sources[0])
        self.assertIn('the route checks follow.', sources[1])

    def test_standard_md_divergence_does_not_enter_the_memory_library(self):
        events, report = self.scan_conversion(advanced=False, fail_reference=True)
        self.assertIsNone(report)
        self.assertNotIn('learn', events)

    def test_snes_validates_sound_before_learning_and_regeneration(self):
        project = self.root / 'snes-project'
        executable = authored_executable(project)
        executable.parent.mkdir(parents=True)
        executable.write_bytes(b'authored executable')
        source = self.source('Authored.sfc', snes())
        rom = read_snes_rom(source)
        events, passes = [], [0]

        def prepare(*args, **options):
            events.append('build'); passes[0] += 1
            return executable

        def probe(executable, directory, frames, *, play=False, reference=False, **options):
            scenario = 'play' if play else 'demo'
            events.append(('reference:' if reference else 'native:') + scenario)
            from retrorecomp.snes_cart import REPORT_FIELDS
            fields = SNES_AUDIO_FIELDS + REPORT_FIELDS + ('frame_hash', 'sequence_hash', 'cpu_hash', 'ram_hash',
                'vram_hash', 'cram_hash', 'cpu_pc', 'oam_hash', 'high_oam_hash', 'apu_ram_hash',
                'cpu_cycles', 'master_cycles', 'apu_cycles')
            fallback = int(passes[0] == 1)
            data = dict.fromkeys(fields, 1)
            data.update(scenario=scenario, frames=frames, native_entries=0 if reference else 100,
                interpreted_opcodes=100 if reference else 0,
                audio_native_opcodes=0 if reference else 200 - fallback,
                audio_interpreted_opcodes=200 if reference else fallback,
                audio_native_cycles=0 if reference else 800 - 4 * fallback,
                audio_interpreted_cycles=800 if reference else 4 * fallback,
                spc_variants=[{'address': 42, 'opcode': 0xe8}] if fallback else [], audio_cpu='native')
            if options.get('trace'): write_snes_trace(directory, scenario)
            return data

        def learn(rom, checks):
            events.append('learn:spc')
            return int(passes[0] == 1)

        for fail in (True, False):
            events.clear(); passes[0] = 0
            with patch('retrorecomp.console16.prepare16', side_effect=prepare), \
                    patch('retrorecomp.console16.probe16', side_effect=probe), \
                    patch('retrorecomp.console16.PROBE_WORKERS', 1), \
                    patch('retrorecomp.supernintendo.learn_ram_variants', return_value=0), \
                    patch('retrorecomp.snes_spc.learn', side_effect=learn), \
                    patch('retrorecomp.delivery_evidence.pack_candidate', side_effect=lambda built, target, emit: Path(target).write_bytes(Path(built).read_bytes())), \
                    patch('retrorecomp.console16.reference_differences', return_value=['pcm_hash'] if fail else []):
                if fail:
                    with self.assertRaisesRegex(ConversionError, 'reference comparison failed'):
                        convert16(source, system_id='snes', output=self.root / 'reports',
                                  frames=30, passes=3, emit=lambda text: None)
                    self.assertNotIn('learn:spc', events)
                else:
                    convert16(source, system_id='snes', output=self.root / 'reports',
                              frames=30, passes=3, emit=lambda text: None)
                    self.assertEqual(events[:6], ['build', 'native:demo', 'native:play',
                                                 'reference:demo', 'reference:play', 'learn:spc'])
                    self.assertEqual(events.count('build'), 2)
                    report = json.loads((self.root / 'reports/conversion-report.json').read_text())
                    self.assertEqual(report['status'], 'supported')
                    self.assertEqual(report['audio_native_percentage'], [100.0, 100.0])
                    self.assertTrue(report['native_validation']['audio_pcm_match'])
                    self.assertTrue(report['native_validation']['reference_before_learning'])

    def test_snes_cartridge_device_has_its_own_figures_and_never_skews_the_cpu_percentage(self):
        executable = authored_executable(self.root / 'device-project')
        executable.parent.mkdir(parents=True)
        executable.write_bytes(b'authored executable')
        source = self.source('Device.sfc', snes())
        log = []

        def probe(executable, directory, frames, *, play=False, reference=False, **options):
            from retrorecomp.snes_cart import REPORT_FIELDS
            fields = SNES_AUDIO_FIELDS + REPORT_FIELDS + ('frame_hash', 'sequence_hash', 'cpu_hash', 'ram_hash',
                'vram_hash', 'cram_hash', 'cpu_pc', 'oam_hash', 'high_oam_hash', 'apu_ram_hash',
                'cpu_cycles', 'master_cycles', 'apu_cycles')
            data = dict.fromkeys(fields, 1)
            device = 60_000_000 if play else 30_000_000
            data.update(scenario='play' if play else 'demo', frames=frames,
                native_entries=900, interpreted_opcodes=100, main_interpreted_opcodes=100,
                audio_native_opcodes=200, audio_interpreted_opcodes=0,
                audio_native_cycles=800, audio_interpreted_cycles=0, audio_cpu='native',
                cartridge_chip='superfx', coprocessor_mode='interpreted',
                coprocessor_instructions=device, coprocessor_failed=0, coprocessor_commands=0,
                ram_observation_overflows=7 if play else 0)
            if options.get('trace'): write_snes_trace(directory, data['scenario'])
            return data

        with patch('retrorecomp.console16.prepare16', return_value=executable), \
                patch('retrorecomp.console16.probe16', side_effect=probe), \
                patch('retrorecomp.console16.PROBE_WORKERS', 1), \
                patch('retrorecomp.supernintendo.learn_ram_variants', return_value=0), \
                patch('retrorecomp.snes_spc.learn', return_value=0), \
                patch('retrorecomp.delivery_evidence.pack_candidate', side_effect=lambda built, target, emit: Path(target).write_bytes(Path(built).read_bytes())), \
                patch('retrorecomp.console16.reference_differences', return_value=[]):
            convert16(source, system_id='snes', output=self.root / 'reports', frames=30, passes=1,
                      emit=log.append)
        # A run past the 16,384-variant limit says so in the log, only for the scenario that did.
        overflow = [line for line in log if 'past the 16384-variant limit' in line]
        self.assertEqual(len(overflow), 1)
        self.assertIn('play: 7 RAM code observations', overflow[0])
        report = json.loads((self.root / 'reports/conversion-report.json').read_text())
        self.assert_written_in_schema_2(report)
        self.assertEqual(report['devices'][0]['id'], 'superfx')
        # Main CPU only: 900 native of 1,000, whatever the device ran.
        self.assertEqual(report['native_percentage'], [90.0, 90.0])
        device = report['cartridge_device']
        self.assertEqual((device['chip'], device['mode'], device['counter_unit']),
                         ('superfx', 'interpreted', 'device instructions'))
        self.assertEqual([row['scenario'] for row in device['scenarios']], ['demo', 'play'])
        self.assertEqual([row['interpreted_instructions'] for row in device['scenarios']],
                         [30_000_000, 60_000_000])
        self.assertEqual([row['interpreted_per_frame'] for row in device['scenarios']],
                         [round(row['interpreted_instructions'] / row['frames'], 3) for row in device['scenarios']])
        self.assertFalse(device['failed'])
        # The device stays visible in the conversion log, apart from the CPU line.
        self.assertIn('SUPERFX: 60000000 counted interpreted device instructions.', log)
        self.assertTrue(any('100 interpreted main CPU opcodes' in line for line in log))
        summary = device_summary(report)
        self.assertEqual((summary['chip'], summary['instructions']), ('superfx', 60_000_000))
        # An older report carries the figures in its checks only, with the
        # device folded into the combined counter: it still reads the same way.
        legacy = {'final_checks': [dict(check, interpreted_opcodes=100 + check['coprocessor_instructions'])
                                   for check in report['final_checks']]}
        self.assertEqual(device_summary(legacy)['instructions'], 60_000_000)
        self.assertEqual([main_interpreted(check) for check in legacy['final_checks']], [100, 100])
        self.assertIsNone(device_summary({'final_checks': [{'interpreted_opcodes': 5}]}))
        self.assertIsNone(device_summary({}))

    def test_failed_advanced_reference_never_teaches_the_library(self):
        self.scan_conversion(advanced=True, fail_reference=True)

    def test_late_attract_path_is_validated_before_learning_and_regeneration(self):
        events, report = self.scan_conversion(advanced=True, learned_scenario='demo')
        self.assertEqual(events.count('build'), 2)
        self.assertLess(events.index('reference:demo'), events.index('learn'))
        self.assertEqual(report['native_percentage'], [100.0] * 7)
        self.assertEqual(report['native_validation']['reference_frames'], 24000)

    def test_failed_long_attract_reference_never_teaches_the_library(self):
        self.scan_conversion(advanced=True, fail_reference='demo', learned_scenario='demo')

    def test_early_start_is_validated_before_learning_and_regeneration(self):
        events, report = self.scan_conversion(advanced=True, learned_scenario='early-start')
        self.assertEqual(events.count('build'), 2)
        self.assertLess(events.index('reference:early-start'), events.index('learn'))
        self.assertEqual(report['native_percentage'], [100.0] * 7)

    def test_failed_early_start_reference_never_teaches_the_library(self):
        self.scan_conversion(advanced=True, fail_reference='early-start')

    def test_menu_confirmation_paths_are_validated_before_learning(self):
        events, report = self.scan_conversion(advanced=True, learned_scenario='menu-confirm')
        self.assertEqual(events.count('build'), 2)
        self.assertLess(events.index('reference:menu-confirm'), events.index('learn'))
        self.assertEqual(report['native_percentage'], [100.0] * 7)

    def test_failed_menu_confirmation_reference_never_teaches_the_library(self):
        self.scan_conversion(advanced=True, fail_reference='menu-confirm')

    def test_menu_confirmation_releases_a_and_c_before_exploring_directions(self):
        for frames in (30, 6000):
            rows = [tuple(map(int, line.split())) for line in
                    _md_menu_confirm_script(self.root, frames).read_text().splitlines()]
            self.assertEqual(rows[0], (0, 0, 0))
            self.assertTrue(all(frame < frames and p2 == 0 for frame, _, p2 in rows))
            events = {frame: p1 for frame, p1, _ in rows}
            for frame, buttons in events.items():
                if buttons & 80 and frame + 3 < frames:
                    self.assertEqual(events[frame + 3] & 80, 0)
                    self.assertEqual(buttons & 80, 16 if (frame // 60) % 2 else 64)
            if frames == 6000:
                self.assertTrue(any(buttons & 16 for _, buttons, _ in rows))
                self.assertTrue(any(buttons & 64 for _, buttons, _ in rows))
                self.assertTrue(all(not buttons & 15 for frame, buttons, _ in rows if frame < 2000))
                self.assertTrue(any(buttons & 15 for _, buttons, _ in rows))

    def test_early_start_uses_fresh_boot_inputs_with_released_start(self):
        for frames in (30, 1800):
            script = _md_early_start_script(self.root, frames)
            rows = [tuple(map(int, line.split())) for line in script.read_text().splitlines()]
            self.assertEqual(rows[0], (0, 0, 0))
            self.assertTrue(all(0 <= frame < frames and p2 == 0 for frame, p1, p2 in rows))
            self.assertEqual([row[0] for row in rows], sorted(set(row[0] for row in rows)))
            self.assertEqual(rows[1:3], [(10, 128, 0), (12, 0, 0)])
        self.assertTrue(any(p1 & 8 and p1 & 64 for frame, p1, p2 in rows))

    def test_advanced_scan_stops_when_no_new_paths_are_found(self):
        events, report = self.scan_conversion(advanced=True, learn_new=False)
        self.assertEqual(events.count('build'), 1)
        self.assertEqual(len(report['passes']), 1)

    def test_md_scan_six_buttons_and_t2_original_menu_inputs(self):
        script = _md_scan_script(self.root, 6000, six_buttons=True)
        rows = [tuple(map(int, line.split())) for line in script.read_text().splitlines()]
        self.assertTrue(any(p1 & 1024 for frame, p1, p2 in rows))
        self.assertTrue(any(p2 & 128 for frame, p1, p2 in rows))
        self.assertEqual([frame for frame, p1, p2 in rows], sorted(set(frame for frame, p1, p2 in rows)))
        script = _md_scan_script(self.root, 6000, gun_menu='t2')
        rows = {int(line.split()[0]): tuple(map(int, line.split()[1:])) for line in script.read_text().splitlines()}
        self.assertEqual(rows[1600], (2, 0))
        self.assertEqual(rows[1640], (2, 0))
        self.assertEqual(rows[2700], (128, 0))

    def test_md_pal_header_is_not_overridden_by_a_mislabelled_filename(self):
        with patch('retrorecomp.megadrive.profile_for') as profile:
            for region in (b'E', b'8', b'A', b'2'):
                path = self.source('Game (USA).md', md(region))
                with self.assertRaisesRegex(ConversionError, 'declares PAL'):
                    conversion_rom(path, 'md', 'ntsc')
            profile.assert_not_called()

    def test_md_timing_uses_header_without_requiring_revision_qualification(self):
        from retrorecomp.megadrive import video_standard
        for header in (b'E', b'8', b'A', b'2'):
            rom = read_megadrive_rom(self.source('Game (USA).md', md(header)))
            with patch('retrorecomp.megadrive.profile_for', return_value={'standards': ('pal',)}):
                self.assertEqual(video_standard(rom), 'pal')
                self.assertEqual(video_standard(rom, 'pal'), 'pal')
                with self.assertRaisesRegex(ConversionError, 'cannot be forced'):
                    video_standard(rom, 'ntsc')
        rom = read_megadrive_rom(self.source('Game.md', md()))
        with patch('retrorecomp.megadrive.profile_for', return_value={}):
            self.assertEqual(video_standard(rom), 'ntsc')
            self.assertEqual(video_standard(rom, 'pal'), 'pal')
        with patch('retrorecomp.megadrive.profile_for', return_value={'standards': ('ntsc', 'pal')}):
            self.assertEqual(video_standard(rom, 'pal'), 'pal')

    def test_md_unknown_region_converts_as_ntsc_unless_the_player_chooses(self):
        # A console never reads the region field (a hack or a port with a blank or copied header): an unrecognised one is a note in the report,
        # not a refusal. The player's choice stands, else NTSC and an overseas console.
        from retrorecomp import megadrive
        for header in (b'???', b'', b'W', b'NTSC'):
            with self.subTest(header=header):
                path = self.source('Game (USA).md', md(header))
                rom = conversion_rom(path, 'md', None)
                self.assertEqual(conversion_rom(path, 'md', 'ntsc').path, rom.path)
                self.assertEqual(conversion_rom(path, 'md', 'pal').path, rom.path)
                self.assertEqual(megadrive.region_mask(rom), 0)
                self.assertEqual((megadrive.video_standard(rom), megadrive.video_standard(rom, 'pal'),
                                  megadrive.video_standard(rom, 'ntsc')), ('ntsc', 'pal', 'ntsc'))
                self.assertTrue(any('names no region' in text for text in megadrive.profile_for(rom)['limitations']))
                with self.assertRaisesRegex(ConversionError, 'Unknown Mega Drive video timing'):
                    megadrive.video_standard(rom, 'dendy')
        # A recognised region says nothing of the kind.
        rom = read_megadrive_rom(self.source('Game (Japan).md', md(b'J')))
        self.assertFalse(any('names no region' in text for text in megadrive.profile_for(rom)['limitations']))

    def test_md_cartridge_ram_declaration_that_cannot_be_mapped_converts_with_a_note(self):
        # A port or a hack: the header declares RAM above 64 KiB or on the wrong lanes. Nothing is mapped, nothing refused.
        from retrorecomp import megadrive
        from retrorecomp.megadrive_sram import layout
        for ram in (b'RA\xf8\x20' + (0x200001).to_bytes(4, 'big') + (0x3fffff).to_bytes(4, 'big'),
                    b'RA\xf8\x20' + (0x200000).to_bytes(4, 'big') + (0x203ffe).to_bytes(4, 'big'),
                    b'RA\x00\x20' + bytes(8)):
            data = bytearray(md())
            data[0x1b0:0x1b0 + len(ram)] = ram
            path = self.source('Port (USA).md', bytes(data))
            rom = conversion_rom(path, 'md', None)
            memory = layout(rom)
            self.assertEqual(memory['kind'], 'none')
            self.assertTrue(any('A console ignores that field' in text for text in megadrive.profile_for(rom)['limitations']))
            self.assertIn('declared_and_ignored', memory)
        # A declaration that can be mapped is still mapped, and says nothing of the kind.
        data = bytearray(md())
        data[0x1b0:0x1bc] = b'RA\xf8\x20' + (0x200001).to_bytes(4, 'big') + (0x203fff).to_bytes(4, 'big')
        rom = conversion_rom(self.source('Mapped (USA).md', bytes(data)), 'md', None)
        self.assertEqual(layout(rom)['kind'], 'sram')
        self.assertFalse(any('ignores that field' in text for text in megadrive.profile_for(rom)['limitations']))

    def test_md_unknown_region_is_an_overseas_console(self):
        from retrorecomp import megadrive
        for header, standard, overseas in ((b'???', 'ntsc', 1), (b'???', 'pal', 1), (b'J', 'ntsc', 0), (b'U', 'ntsc', 1),
                                           (b'E', 'pal', 1)):
            rom = read_megadrive_rom(self.source('Game.md', md(header)))
            project = self.root / f'spec-{header.hex()}-{standard}'
            project.mkdir()
            megadrive.write_spec(project, rom, 'Test', standard)
            text = (project / 'retro_md_game.h').read_text(encoding='utf-8')
            self.assertIn(f'#define RR_MD_OVERSEAS {overseas}', text, (header, standard))

    def test_md_legacy_region_exception_is_bound_to_the_entire_rom(self):
        from retrorecomp import megadrive
        for header, mask in ((b'   ', 1), (b'US ', 4)):
            rom = read_megadrive_rom(self.source('Legacy (Europe).md', md(header)))
            profile = {'legacy_region_mask': mask}
            with patch.dict(megadrive.PROFILES, {rom.sha256: profile}):
                self.assertEqual(megadrive.video_standard(rom), 'ntsc')
                self.assertEqual(profile_for_path(rom.path).default_video_mode(rom.path), 'ntsc')
                self.assertEqual(megadrive.region_mask(rom), mask)
                with self.assertRaisesRegex(ConversionError, 'cannot be forced'):
                    megadrive.video_standard(rom, 'pal')
                modified = bytearray(rom.data)
                modified[0x300] ^= 1
                other = read_megadrive_rom(self.source('Legacy 2 (USA).md', modified))
                self.assertEqual(megadrive.region_mask(other), 0)            # the exception does not travel with a changed image
                self.assertTrue(any('names no region' in text for text in megadrive.profile_for(other)['limitations']))

    def test_unsupported_md_formats_not_silently_deinterleaved(self):
        path = self.source('Game.smd', bytes(32768))
        with self.assertRaises(ConversionError):
            read_megadrive_rom(path)
        # The SMD header's AA BB without a SEGA header once de-interleaved is not a Mega Drive cartridge either.
        header = bytearray(512)
        header[8:10] = bytes((0xaa, 0xbb))
        with self.assertRaises(ConversionError):
            read_megadrive_rom(self.source('Other.smd', bytes(header) + bytes(0x8000)))

    @staticmethod
    def smd_file(linear):
        """The Super Magic Drive copier's interleaved file of a plain image, written one byte at a time."""
        header = bytearray(512)
        header[0], header[1], header[8], header[9], header[10] = len(linear) // 0x4000, 3, 0xaa, 0xbb, 6
        body = bytearray()
        for block in range(0, len(linear), 0x4000):
            chunk = linear[block:block + 0x4000]
            body += bytes(chunk[i] for i in range(1, 0x4000, 2)) + bytes(chunk[i] for i in range(0, 0x4000, 2))
        return bytes(header) + bytes(body)

    def test_interleaved_smd_reads_as_the_plain_dump(self):
        linear = bytearray(md()) + bytes(0x8000)
        for offset in range(0x400, len(linear)):
            linear[offset] = (offset * 7 + (offset >> 8)) & 0xff
        linear = bytes(linear)
        plain = read_megadrive_rom(self.source('Plain.md', linear))
        smd = self.smd_file(linear)
        archive = self.root / 'Packed.zip'
        with ZipFile(archive, 'w') as packed:
            packed.writestr('Game (Japan).smd', smd)
        for path in (self.source('Game (Japan).smd', smd), self.source('Copier.bin', smd), archive):
            with self.subTest(path.name):
                self.assertEqual(profile_for_path(path).id, 'md')
                rom = read_megadrive_rom(path)
                self.assertEqual(rom.data, linear)
                self.assertTrue(rom.copier_header)
                # Same identity as the plain dump: SHA, CRC, title and region.
                self.assertEqual((rom.sha256, rom.crc32, rom.title, rom.standard),
                                 (plain.sha256, plain.crc32, plain.title, plain.standard))
        self.assertFalse(plain.copier_header)
        # A plain dump named .smd stays as it is.
        self.assertEqual(read_megadrive_rom(self.source('Linear.smd', linear)).data, linear)
        # An SMD file cut inside a block is refused, not read short.
        with self.assertRaises(ConversionError):
            read_megadrive_rom(self.source('Cut.smd', smd[:-0x100]))

    def test_header_after_one_space_is_a_cartridge(self):
        data = bytearray(md())
        data[0x100:0x105] = b' SEGA'
        data = bytes(data)
        for path in (self.source('Spaced.md', data), self.source('Spaced.bin', data),
                     self.source('Spaced.smd', self.smd_file(data + bytes(0x8000)))):
            with self.subTest(path.name):
                self.assertEqual(profile_for_path(path).id, 'md')
                self.assertEqual(read_megadrive_rom(path).standard, 'multi')
        data = bytearray(md())
        data[0x100:0x106] = b'  SEGA'               # two spaces: the console's boot check does not take it either
        with self.assertRaisesRegex(ConversionError, 'SEGA header'):
            read_megadrive_rom(self.source('Other.md', bytes(data)))

    def test_listed_headerless_dump_takes_title_and_timing_from_its_entry(self):
        data = bytearray(md(b''))
        data[0x100:0x200] = bytes.fromhex('6000fffe') * 64
        data = bytes(data)
        path = self.source('Stubs.md', data)
        with self.assertRaisesRegex(ConversionError, 'SEGA header'):
            read_megadrive_rom(path)
        sha = hashlib.sha256(data).hexdigest()
        entry = {'id': 'authored', 'title': 'Authored Stubs', 'regions': 4}
        with patch.dict(megadrive_rom.HEADERLESS, {sha: entry}):
            self.assertEqual(profile_for_path(self.source('Stubs.bin', data)).id, 'md')
            rom = read_megadrive_rom(path)
        self.assertEqual((rom.title, rom.standard, rom.data), ('Authored Stubs', 'ntsc', data))
        # The shipped entries reach the cartridge profiles with their title and region.
        for sha, entry in megadrive_rom.HEADERLESS.items():
            profile = megadrive.PROFILES[sha]
            self.assertEqual((profile['title'], profile['legacy_region_mask']), (entry['title'], entry['regions']))

    def test_upstream_discovery_gets_the_letters_it_demands_and_the_cartridge_keeps_its_bytes(self):
        data = bytearray(md())
        self.assertEqual(megadrive.discovery_image(read_megadrive_rom(self.source('Plain.md', bytes(data)))), data)
        data[0x100:0x110] = b' SEGA MEGA DRIVE'
        rom = read_megadrive_rom(self.source('Spaced.md', bytes(data)))
        seen = megadrive.discovery_image(rom)
        self.assertEqual((seen[0x100:0x104], seen[:0x100], seen[0x104:]), (b'SEGA', rom.data[:0x100], rom.data[0x104:]))
        self.assertEqual(rom.data, data)
        # A banked cartridge still gives the pass its first 4 MiB only.
        banked = bytearray(0x500000)
        banked[:len(md())] = md()
        banked[0x100:0x110] = b'SEGA SSF        '
        rom = read_megadrive_rom(self.source('Banked.md', bytes(banked)))
        self.assertEqual(megadrive.discovery_image(rom), banked[:0x400000])

    def test_realtec_and_headerless_prototypes_are_refused_with_their_reason(self):
        realtec = bytearray(0x80000)
        realtec[:len(md())] = md()
        ordinary = bytes(realtec[:0x7e100]) + b'SEGA' + bytes(realtec[0x7e104:])
        self.assertEqual(read_megadrive_rom(self.source('Ordinary.md', ordinary)).data, ordinary)    # no boot block
        realtec[0x7e000:0x7e004] = (0x00ffff00).to_bytes(4, 'big')
        realtec[0x7e100:0x7e104] = b'SEGA'
        proto = bytes(range(256)) * 391             # no header, an odd size is possible too
        proto += b'x'
        sha = hashlib.sha256(proto).hexdigest()
        with patch.object(megadrive_rom, 'PROTOTYPES_WITHOUT_HEADER', frozenset((sha,))):
            for payload, key in ((bytes(realtec), 'md_realtec_mapper'), (proto, 'md_prototype_no_header')):
                sentence = STRINGS[key][0]
                for name in ('Refused.md', 'Refused.bin'):
                    with self.subTest(key=key, name=name):
                        item = identify(self.source(name, payload))
                        self.assertEqual(item.error, sentence)
                for language in LANGUAGES:
                    with self.subTest(key=key, language=language):
                        shown = log_text(item.error, language)
                        self.assertEqual(shown, tr(key, language))
                        self.assertEqual(shown != sentence, language != 'en')

    def test_mixed_folder_scans_roms_and_ignores_markdown(self):
        self.source('README.md', b'Documentation')
        first = self.source('Game.md', md())
        second = self.source('Game.sfc', snes())
        self.assertEqual(set(discover_roms(self.root)), {first, second})

    def test_export_names_and_metadata_are_console_specific(self):
        self.assertEqual(system_output(self.root, 'md').name, 'Mega Drive')
        self.assertEqual(system_output(self.root, 'snes').name, 'Super Nintendo')
        for system, console in (('md', 'Mega Drive'), ('snes', 'Super Nintendo')):
            metadata = game_metadata('Game', False, 'ntsc', system)
            self.assertEqual(metadata['Console'], console)
            self.assertIn(console + ' NTSC', metadata['FileDescription'])

    def test_empty_reports_cannot_validate_native_execution(self):
        for system in ('md', 'snes'):
            differences = reference_differences(system, {}, {})
            self.assertIn('cpu_hash', differences)
            self.assertIn('sequence_hash', differences)
            self.assertIn('retired_instruction_count', differences)

    def test_validation_rejects_memory_timing_and_retired_count_differences(self):
        from retrorecomp.console16 import MD_AUDIO_FIELDS
        fields = MD_AUDIO_FIELDS + MD_SRAM_FIELDS + SNES_AUDIO_FIELDS + ('console_version', 'cpu_sr', 'cpu_usp', 'cpu_ssp', 'cpu_stopped','cpu_prefetch_hash', 'frame_hash', 'sequence_hash', 'cpu_hash', 'ram_hash', 'vram_hash', 'cram_hash',
                  'cpu_pc', 'vsram_hash', 'vdp_register_hash', 'oam_hash', 'high_oam_hash',
                  'apu_ram_hash', 'cpu_cycles', 'master_cycles', 'apu_cycles',
                  'visible_width', 'visible_height', 'active_raster_height', 'interlace_mode',
                  'output_row_density', 'captured_rows', 'video_modes_seen', 'interlace_frames', 'field_parity')
        fields += ('sram_mapping',)
        from retrorecomp.snes_chips import REPORT_FIELDS
        fields += REPORT_FIELDS
        native = dict.fromkeys(fields, 1) | {'native_entries': 100, 'interpreted_opcodes': 0,
            'audio_native_opcodes': 90, 'audio_interpreted_opcodes': 10,
            'audio_native_cycles': 900, 'audio_interpreted_cycles': 100}
        reference = native | {'native_entries': 0, 'interpreted_opcodes': 100,
            'audio_native_opcodes': 0, 'audio_interpreted_opcodes': 100,
            'audio_native_cycles': 0, 'audio_interpreted_cycles': 1000}
        for system, key in (('md', 'vdp_register_hash'), ('md', 'fm_hash'), ('md', 'ym_timer_hash'),
                            ('md', 'z80_ram_hash'), ('md', 'console_version'), ('md', 'cpu_usp'), ('md', 'cpu_ssp'),
                            ('md', 'cpu_stopped'), ('md','cpu_prefetch_hash'), ('md', 'sram_hash'), ('md', 'sram_bytes'),
                            ('md', 'sram_control'), ('md', 'captured_rows'), ('md', 'visible_height'),
                            ('md', 'active_raster_height'), ('md', 'interlace_frames'),
                            ('snes', 'sram_hash'), ('snes', 'sram_bytes'), ('snes', 'sram_mapping'),
                            ('snes', 'master_cycles'), ('snes', 'oam_hash'),
                            ('snes', 'spc_cpu_hash'), ('snes', 'dsp_state_hash'), ('snes', 'pcm_hash')):
            self.assertEqual(reference_differences(system, native, reference), [])
            self.assertIn(key, reference_differences(system, native, reference | {key: 2}))
            self.assertIn(key, reference_differences(system, native, reference | {key: None}))
            self.assertIn('retired_instruction_count', reference_differences(system, native,
                reference | {'interpreted_opcodes': 99}))
        self.assertIn('z80_instruction_count', reference_differences('md', native,
            reference | {'audio_interpreted_opcodes': 99}))
        self.assertIn('z80_cycle_count', reference_differences('md', native,
            reference | {'audio_interpreted_cycles': 999}))
        self.assertIn('spc_instruction_count', reference_differences('snes', native,
            reference | {'audio_interpreted_opcodes': 99}))
        self.assertIn('spc_cycle_count', reference_differences('snes', native,
            reference | {'audio_interpreted_cycles': 999}))

    def test_md_bus_budget_rejects_shared_timing_errors(self):
        # The other missing fields are irrelevant to this independent guard.
        self.assertNotIn('bus_timing_budget', reference_differences('md',
            {'bus_budget_misses': 0}, {'bus_budget_misses': 0}))
        for native, reference in ((1, 1), (1, 0), (0, 1), (None, 0), (0, None)):
            self.assertIn('bus_timing_budget', reference_differences('md',
                {'bus_budget_misses': native}, {'bus_budget_misses': reference}))
        self.assertIn('bus_timing_budget', reference_differences('md',
            {'bus_budget_misses': 0}, {}))
        self.assertNotIn('bus_timing_budget', reference_differences('md', {}, {}))
        self.assertNotIn('bus_timing_budget', reference_differences('snes',
            {'bus_budget_misses': 1}, {'bus_budget_misses': 1}))


class Probe16LaunchTests(unittest.TestCase):
    """Release 1.5.1 lost probe16's subprocess import when its launch moved to
    core.run_process: every Mega Drive and Super Nintendo conversion stopped on
    Windows with "name 'subprocess' is not defined" before its first check."""

    def test_probe_starts_the_executable_without_a_console_window(self):
        import os
        import subprocess
        from types import SimpleNamespace
        from retrorecomp.console16 import probe16
        calls = []
        with tempfile.TemporaryDirectory() as folder:
            directory = Path(folder).resolve()

            def run(command, **options):
                calls.append(options)
                (directory / 'demo.json').write_text(json.dumps({'frames': 12}), encoding='utf-8')
                return SimpleNamespace(returncode=0, stdout='', stderr='')
            with patch('retrorecomp.core.run_process', side_effect=run):
                data = probe16(directory / 'game.exe', directory, 12)
        self.assertEqual(data, {'scenario': 'demo', 'frames': 12})
        self.assertEqual(calls[0]['creationflags'], subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
