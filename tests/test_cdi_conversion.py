"""The CD-i conversion without a disc, a ROM or a compiler: its routes, the search of the OS-9 modules, the project of a game."""
from __future__ import annotations

import re
import struct
import sys
import tempfile
import threading
import unittest
import zipfile
import zlib
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp import bios_tree, cdi, firmware_search, paths, cdi_build, cdi_conversion, cdi_dvc, cdi_engine, cdi_rom, cdi_static, compilation_inputs, disc_pack, hostkit, psx_disc  # noqa: E402
from retrorecomp.systems import get_profile  # noqa: E402
from tests.test_cdi_codegen import names  # noqa: E402

LISTED = names(op_link=0x4E55, op_moveq=0x7001, op_rts=0x4E75, op_bcc=0x6100, op_trap=0x4E40, op_lea=0x41FA, op_unlk=0x4E5D)


def module(code: bytes, kind: int = cdi_static.PROGRAM, entry: int = 0x48) -> bytes:
    """An OS-9 module of our own around `code`, its parity right."""
    size = 0x48 + len(code)
    header = bytearray(0x48)
    struct.pack_into('>HHI', header, 0, 0x4AFC, 1, size)
    header[0x12] = kind
    struct.pack_into('>II', header, 0x30, entry, entry)
    parity = 0xFFFF
    for word in struct.unpack('>23H', header[:46]):
        parity ^= word
    struct.pack_into('>H', header, 0x2E, parity)
    return bytes(header) + code


def words(text: str) -> bytes:
    return bytes.fromhex(text)


# moveq, bsr.w to the function, trap and its service number (never an instruction), rts; a table; a function behind it; one that nothing calls
CODE = words('7001 6100 000a 4e40 0029 4e75 ffff 4e55 0000 4e5d 4e75 4e55 0004 4e75')


class RouteTests(unittest.TestCase):
    def test_every_route_starts_with_the_press_on_play_and_stays_on_the_picture(self):
        for level, count in (('quick', 1), ('standard', 2), ('extended', 3), ('thorough', 4)):
            plan = cdi_conversion.routes('12345678' * 8, frames=3600, level=level)
            self.assertEqual(len(plan), count)
            self.assertEqual(plan, cdi_conversion.routes('12345678' * 8, frames=3600, level=level))
            for name, frames, text in plan:
                rows = [tuple(int(field) for field in line.split()) for line in text.splitlines()]
                self.assertEqual(rows[:3], list(cdi_conversion.PLAY), name)
                self.assertEqual([row[0] for row in rows], sorted(row[0] for row in rows), name)
                self.assertTrue(all(0 <= x < 768 and 0 <= y < 560 and 0 <= buttons <= 3 and frame < frames for frame, x, y, buttons in rows), name)
                self.assertLess(len(rows), 16384, name)                  # native/cdi_machine/cdi_game.c keeps that many
        self.assertNotEqual(cdi_conversion.routes('1' * 64, frames=3600, level='quick'), cdi_conversion.routes('2' * 64, frames=3600, level='quick'))

    def test_the_walk_holds_a_button_and_a_disc_of_the_table_gets_its_opening_first(self):
        rows = cdi_conversion.play_rows(9000, 424242)
        self.assertTrue(any(after[0] - row[0] >= 70 for row, after in zip(rows, rows[1:]) if row[3]))
        self.assertEqual(rows, sorted(rows, key=lambda row: row[0]))
        for identity, opening in cdi_conversion.OPENINGS.items():
            self.assertRegex(identity, '^[0-9a-f]{64}$')
            name, frames, text = cdi_conversion.routes(identity, frames=3600, level='standard')[1]
            fields = [int(line.split()[0]) for line in text.splitlines()]
            self.assertEqual((name, fields), ('play', sorted(fields)))
            self.assertIn(f'{opening[0][0] + 12} {opening[0][1]} {opening[0][2]} 1\n', text)
            self.assertGreater(frames, opening[-1][0] + 2000)
            self.assertFalse([field for field in fields if opening[-1][0] + 22 < field < opening[-1][0] + 300])

    def test_every_damaged_state_differs_from_the_state(self):
        state = bytes(range(256)) * 8
        damaged = cdi_conversion.damaged_states(state)
        self.assertEqual(len(damaged), 13)
        self.assertNotIn(state, damaged.values())

    def test_a_machine_whose_memory_no_longer_changes_has_stopped(self):
        """CD-RTOS counts its ticks in memory: both the game and its reference stop at the same place, so only the trace of one can tell."""
        def trace(memory) -> Path:
            lines = [f'{frame},0,{ram:016x},1,2,1764' for frame, ram in enumerate(memory, 1)]
            path = Path(self.folder.name) / 'trace.csv'
            path.write_text('frame,cpu,ram,image,pcm,samples\n' + '\n'.join(lines) + '\n', encoding='ascii')
            return path
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        alive = list(range(300))
        self.assertIsNone(cdi_conversion.stopped_at(trace(alive)))
        self.assertIsNone(cdi_conversion.stopped_at(trace(alive + [299] * 50)))            # a second is not for good
        self.assertIsNone(cdi_conversion.stopped_at(trace([7] * 200 + alive)))             # it came back
        self.assertEqual(cdi_conversion.stopped_at(trace(alive + [299] * 200)), 300)
        self.assertEqual(cdi_conversion.stopped_at(trace([7] * 200)), 1)


class SideBySideTests(unittest.TestCase):
    def test_the_results_come_in_the_order_of_the_routes_whichever_ends_first(self):
        from unittest import mock
        later, asked = threading.Event(), []

        def replay(name: str) -> str:
            if name == 'attract':
                self.assertTrue(later.wait(30), 'the second route did not start while the first ran')
            else:
                later.set()
            return name.upper()
        with mock.patch.object(cdi_conversion.core_budget, 'workers', lambda units, per_worker_mb=0: asked.append((units, per_worker_mb)) or units):
            self.assertEqual(cdi_conversion.side_by_side(iter(('attract', 'play')), replay), ['ATTRACT', 'PLAY'])
        self.assertEqual(asked, [(2, cdi_conversion.ROUTE_PEAK_MB)])


class QuietRouteTests(unittest.TestCase):
    def test_a_route_that_ends_in_silence_is_named(self):
        def row(picture, sound):
            return {'name': 'play', 'frames': 3600, 'liveness': {'last_picture_change_frame': picture, 'last_audible_frame': sound}}
        self.assertEqual(cdi_conversion.quiet_routes([row(3302, 2102), row(1848, 3600), row(3589, None)]), [])          # one of the two is enough
        self.assertEqual(len(cdi_conversion.quiet_routes([row(1664, 1671)])), 1)
        self.assertIn('field 1671 of 3600', cdi_conversion.quiet_routes([row(1664, 1671)])[0])


class PlayedTests(unittest.TestCase):
    def test_only_whole_instructions_of_this_machine_become_steps(self):
        from unittest import mock
        from retrorecomp.feedback import Observation
        rows = [Observation(22, 0, 0, words('7001')), Observation(22, 0, 0, words('6100 000a')),
                Observation(22, 0, 0, words('6100')), Observation(22, 0, 0, words('7001 4e75')),            # too short, too long
                Observation(22, 4, 0, words('4e75')), Observation(22, 0, 0, words('4e75') + b'\x01'),       # an address, an odd length
                Observation(22, 0, 0, words('ffff'))]                                                        # an opcode without a handler
        with mock.patch('retrorecomp.feedback.records', return_value=rows) as asked:
            self.assertEqual(cdi_conversion.played('a' * 64, LISTED), {(0x7001,), (0x6100, 0x000A)})
        asked.assert_called_once_with('cdi', 'a' * 64, 22)


class StaticTests(unittest.TestCase):
    def test_a_module_is_known_by_its_parity_and_its_code_is_followed(self):
        good = module(CODE)
        self.assertEqual(cdi_static.is_module(good), len(good))
        broken = bytearray(good)
        broken[0x2E] ^= 1
        self.assertEqual(cdi_static.is_module(bytes(broken)), 0)
        self.assertEqual(list(cdi_static.modules_of(b'\0' * 6 + good + b'\x4a\xfc' + b'\0' * 100)), [good])
        self.assertEqual(cdi_static.instructions(good, LISTED),
                         {(0x7001,), (0x6100, 0x000A), (0x4E40,), (0x4E75,), (0x4E55, 0), (0x4E5D,), (0x4E55, 4)})
        self.assertEqual(cdi_static.instructions(module(CODE, kind=4), LISTED), set())           # a data module holds no code

    def test_a_module_is_read_across_the_sectors_of_a_disc(self):
        body = module(CODE + b'\x4e\x75' * 1500)
        stream, sectors = b'\0' * 1000 + body + b'\0' * 2048, []
        for number in range(len(stream) // 2048):
            for submode in ((0x64, 0x08) if number == 2 else (0x08,))[-1:]:
                sectors.append(b'\x00' + b'\xff' * 10 + b'\x00\0\2\0\2' + bytes((0, 0, submode, 0)) * 2 + stream[2048 * number:2048 * number + 2048] + b'\0' * 280)
        with tempfile.TemporaryDirectory() as folder:
            path, image = Path(folder) / 'disc', Path(folder) / 'disc.bin'
            image.write_bytes(b''.join(sectors))
            image.with_suffix('.cue').write_text('FILE "disc.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
            for compress, run in ((False, 4096), (True, 4096), (True, 2)):              # 2: a module larger than what is looked at together
                disc = psx_disc.read_cue(image.with_suffix('.cue'))
                disc_pack.write([disc], path, compress=compress)
                disc.close()
                with mock.patch.object(cdi_static, 'RUN', run):
                    self.assertEqual(list(cdi_static.modules_of_disc(path)), [body])
            modules, counts = cdi_static.read_modules(body, path)
            self.assertEqual((modules, counts), ([body], {'rom_modules': 1, 'disc_modules': 0}))                              # the same module is read once
            found, counts = cdi_static.candidates(modules, LISTED)
            self.assertEqual(counts, {'modules_left_out': 0, 'instructions': len(found)})


class ProjectTests(unittest.TestCase):
    def test_every_file_of_a_game_is_one_of_the_machines_inputs(self):
        inputs = compilation_inputs.manifest_names('cdi')
        cmake = cdi_build.game_cmake()
        for name in (*cdi_engine.SOURCES, *cdi_engine.OWN_SOURCES):
            self.assertIn(f'machine/{name}', cmake)
        for name in hostkit.sources('cdi'):
            self.assertIn(name, cmake)
        for name in cdi_build.GAME_FILES:
            self.assertTrue((ROOT / 'native' / name).is_file(), name)
            self.assertIn('native/' + name, inputs)

    def test_the_cartridge_is_built_only_with_it_and_its_files_are_the_machines(self):
        inputs = compilation_inputs.manifest_names('cdi')
        plain, with_cartridge = cdi_build.game_cmake(), cdi_build.game_cmake(True)
        for name in cdi_dvc.SOURCES:
            self.assertNotIn(name, plain)
            self.assertIn(f'machine/{name}', with_cartridge)
        self.assertIn('machine/cdi_dvc_absent.c', plain)
        self.assertNotIn('cdi_dvc_absent.c', with_cartridge)
        self.assertNotIn('RR_CDI_CARTRIDGE', plain)
        self.assertIn('RR_CDI_CARTRIDGE', with_cartridge)
        for name in cdi_dvc.OWN_HEADERS:
            self.assertIn('native/cdi_machine/' + name, inputs)
        self.assertNotEqual(cdi_build.state_config('a' * 64, 'Game', 'b' * 64, True), cdi_build.state_config('a' * 64, 'Game', 'b' * 64, True, 'd' * 64))

    def test_a_play_after_a_stop_drops_the_pictures_never_shown(self):
        # Without it the queue stays full, the decoder takes nothing more and the film stops after a second (Playboy's Complete Massage).
        self.assertIn(('dvc.c', '\t\td->vplay = 1;\n\t\td->vpause = 0;\n',
                       '\t\td->vplay = 1;\n\t\tif (d->vpause)\n\t\t\td->queued = 0;\n\t\td->vpause = 0;\n', 1), cdi_dvc.EDITS)

    def test_the_cartridge_rom_is_found_beside_the_player_rom(self):
        image = bytes(range(256)) * 512                                                        # authored: 128 KiB
        even, odd = image[0::2], image[1::2]
        known = {'CARTRIDGE_CRC': zlib.crc32(image), 'CARTRIDGE_TWICE_CRC': zlib.crc32(image * 2),
                 'CARTRIDGE_EVEN_CRC': zlib.crc32(even), 'CARTRIDGE_ODD_CRC': zlib.crc32(odd)}
        with mock.patch.multiple(cdi_rom, **known), tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            player = folder / 'cdi220b.rom'
            player.write_bytes(bytes(cdi_rom.ROM_BYTES))
            self.assertIsNone(cdi_rom.cartridge(player))
            self.assertIsNone(cdi_rom.cartridge(None))
            (folder / 'vmpega.rom').write_bytes(image * 2)                                     # beside the file given, or in the folder
            for option in (player, folder):
                self.assertEqual(cdi_rom.cartridge(option).data, image)
            (folder / 'vmpega.rom').unlink()
            with zipfile.ZipFile(folder / 'cdi490a.zip', 'w') as archive:                      # MAME's two halves
                archive.writestr('fmv odd.bin', odd)
                archive.writestr('fmv even.bin', even)
            self.assertEqual(cdi_rom.cartridge(player).data, image)
            (folder / 'cdi490a.zip').write_bytes(b'not a zip')
            self.assertIsNone(cdi_rom.cartridge(player))

    def test_adding_the_cartridge_rom_changes_only_the_games_that_hold_mpeg(self):
        item = SimpleNamespace(path=Path('game.cue'), sha256='e' * 64)
        fake = cdi_rom.CartridgeRom(Path('vmpega.rom'), bytes(cdi_rom.CARTRIDGE_BYTES))
        with mock.patch.object(cdi, 'player_rom', return_value=None):
            with mock.patch.object(cdi_rom, 'cartridge', return_value=None), mock.patch.object(cdi, 'holds_video') as read:
                plain = cdi.machine_identity('player.rom', '', item)
                read.assert_not_called()                                    # without a cartridge ROM no disc is read for it
            with mock.patch.object(cdi_rom, 'cartridge', return_value=fake):
                with mock.patch.object(cdi, 'holds_video', return_value=False):
                    self.assertEqual(cdi.machine_identity('player.rom', 'vmpega.rom', item), plain)
                with mock.patch.object(cdi, 'holds_video', return_value=True):
                    self.assertNotEqual(cdi.machine_identity('player.rom', 'vmpega.rom', item), plain)

    def test_a_disc_is_read_once_to_know_whether_it_holds_mpeg(self):
        def sector(mode=0x08, coding=0):
            return b'\0' * 15 + b'\x02' + bytes((1, 0, mode, coding)) * 2 + bytes(2352 - 24)
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            answers = []
            for name, third in (('plain', sector(0x24, 0x05)), ('video', sector(0x62, 0x0F)), ('sound', sector(0x64, 0x7F))):
                (folder / f'{name}.bin').write_bytes(sector() + sector() + third)
                (folder / f'{name}.cue').write_text(f'FILE "{name}.bin" BINARY\n  TRACK 01 MODE2/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
                answers.append(cdi_static.disc_holds_video(folder / f'{name}.cue'))
            self.assertEqual(answers, [False, True, True])
            found = SimpleNamespace(members=(folder / 'video.cue',))
            with mock.patch.object(paths, 'data_directory', return_value=folder / 'datas'), \
                    mock.patch.object(cdi, 'read_input', return_value=found) as read:
                self.assertTrue(cdi.holds_video(folder / 'video.cue', 'f' * 64))
                self.assertTrue(cdi.holds_video(folder / 'video.cue', 'f' * 64))
                read.assert_called_once()

    def test_the_folder_search_finds_the_cartridge_rom_by_its_checksum(self):
        image = bytes(range(256)) * 512                                                        # authored: 128 KiB
        with mock.patch.multiple(cdi_rom, CARTRIDGE_CRC=zlib.crc32(image), CARTRIDGE_TWICE_CRC=zlib.crc32(image * 2)), \
                tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            (root / 'deep' / 'down').mkdir(parents=True)
            (root / 'deep' / 'down' / 'any name.bin').write_bytes(image * 2)
            (root / 'other.rom').write_bytes(bytes(len(image)))
            hits = firmware_search.search(root).hits['cdi_cartridge_rom']
            self.assertEqual([hit.path for hit in hits], [root / 'deep' / 'down' / 'any name.bin'])
            self.assertEqual(cdi_rom.cartridge(str(hits[0].path), None).data, image)
        self.assertIn('cdi_cartridge_rom', get_profile('cdi').option_key_names)
        self.assertTrue(bios_tree.optional('cdi_cartridge_rom'))

    def test_the_routes_of_a_cartridge_game_press_the_same_things_later(self):
        plain = cdi_conversion.routes('12345678' * 8, frames=3600, level='standard')
        late = cdi_conversion.routes('12345678' * 8, frames=3600, level='standard', late=cdi_conversion.CARTRIDGE_LATE)
        self.assertEqual(plain, cdi_conversion.routes('12345678' * 8, frames=3600, level='standard', late=0))
        for (name, frames, text), (other, longer, moved) in zip(plain, late):
            self.assertEqual((other, longer), (name, frames + cdi_conversion.CARTRIDGE_LATE))
            rows = [tuple(map(int, line.split())) for line in text.splitlines()]
            self.assertEqual([tuple(map(int, line.split())) for line in moved.splitlines()], cdi_conversion.delayed(rows, cdi_conversion.CARTRIDGE_LATE))

    def test_a_state_belongs_to_the_disc_the_rom_and_the_machine(self):
        first = cdi_build.state_config('a' * 64, 'Game', 'b' * 64, True)
        self.assertIn('#define RR16_STATE_SYSTEM 13\n', first)
        self.assertNotEqual(first, cdi_build.state_config('a' * 64, 'Game', 'c' * 64, True))
        self.assertNotEqual(first, cdi_build.state_config('c' * 64, 'Game', 'b' * 64, True))

    def test_the_help_of_a_disc_fits_the_page_and_reaches_it(self):
        adapter = (ROOT / 'native/hostkit/adapters/rrhk_cdi.c').read_text(encoding='utf-8')
        for digest, name in cdi_build.HELP.items():
            self.assertRegex(digest, r'^[0-9a-f]{64}$')
            block = re.search(rf'#ifdef RR_CDI_HELP_{name}\n(.*?)#endif', adapter, re.S)
            self.assertIsNotNone(block, name)
            self.assertEqual(block.group(1).count('rrhk_help_note(help, RRHK_HELP_GAME, '), 2)
        # Every menu line, in each of the five languages of a game, fits the page.
        table = (ROOT / 'native/hostkit/words/cdi.inc').read_text(encoding='ascii')
        notices = ('Mouse captured', 'Mouse released')
        rows = [re.findall(r'"([^"]*)"', row) for row in table.splitlines() if row.startswith('    {"')]
        self.assertEqual(len(rows), 4)
        for row in rows:
            self.assertEqual(len(row), 5)
            if not row[0].startswith(notices):
                for text in row:
                    self.assertLessEqual(len(text), cdi_build.HELP_WIDTH, text)

    def test_the_press_that_answered_the_kit_reaches_no_button_of_the_game(self):
        """D54: a mouse click that answered the screen-mode question (or closed a menu) is hidden until let go
        (rrhk_mouse_shown); the pad's buttons and directions reach the game only through the kit's word, which hides
        theirs (rrhk_options_hidden). Only the input log reads the pad itself."""
        adapter = (ROOT / 'native/hostkit/adapters/rrhk_cdi.c').read_text(encoding='utf-8')
        calls = re.findall(r'^(.*?)SDL_Get(?:Relative)?MouseState\(', adapter, re.M)
        self.assertTrue(calls)
        for before in calls:
            if before.strip():                                  # its buttons are used, not only a movement dropped
                self.assertTrue(before.endswith('rrhk_mouse_shown('), before)
        log = re.search(r'\nstatic void input_log_field\(.*?\n}\n', adapter, re.S)
        self.assertIsNotNone(log)
        play = adapter.replace(log.group(0), '\n')
        for reader in ('SDL_GameControllerGetButton', 'SDL_JoystickGetButton', 'SDL_JoystickGetHat', 'SDL_GetMouseState'):
            self.assertNotIn(reader + '(', play.replace('rrhk_mouse_shown(SDL_GetMouseState(', ''), reader)

    def test_the_state_lists_no_member_twice(self):
        listed = re.findall(r'S\((\w+(?:\.\w+)?)\)', (ROOT / 'native/cdi_machine/cdi_access.inc').read_text(encoding='utf-8'))
        self.assertGreater(len(listed), 140)
        self.assertEqual(len(listed), len(set(listed)))

    def test_the_saves_of_the_converter_and_of_the_game_agree(self):
        text = (ROOT / 'native/cdi_machine/cdi_game.c').read_text(encoding='utf-8')
        self.assertIn("{'R', 'R', 'C', 'D', 'I', 'N', 'V', '1'}", text)
        self.assertEqual(cdi_conversion.NVRAM_MAGIC, b'RRCDINV1')
        self.assertIn('#define RR_CDI_NVRAM_BYTES 0x1ff8', (ROOT / 'native/cdi_machine/cdi_machine.h').read_text(encoding='utf-8'))
        self.assertEqual(cdi_conversion.NVRAM_BYTES, 0x1FF8)


if __name__ == '__main__':
    unittest.main()
