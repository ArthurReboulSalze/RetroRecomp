"""The MSX mapper guess (retrorecomp/msx_rom.py) on synthetic images: no ROM."""
import importlib.util
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


def module():
    from retrorecomp import msx_rom
    return msx_rom


def header(init=0x4010, statement=0, device=0, text=0) -> bytes:
    return b'AB' + b''.join(p.to_bytes(2, 'little') for p in (init, statement, device, text)) + bytes(6)


def writes(*addresses, through_hl=False) -> bytes:
    code = b''
    for address in addresses:
        if through_hl:
            code += bytes([0x21, address & 0xFF, address >> 8, 0x77])          # LD HL,nn; LD (HL),A
        else:
            code += bytes([0x3E, 1, 0x32, address & 0xFF, address >> 8])      # LD A,1; LD (nn),A
    return code


def image(size: int, code: bytes = b'', init=0x4010, text=0) -> bytes:
    data = bytearray(b'\xFF' * size)
    data[0:16] = header(init, text=text)
    data[16:16 + len(code)] = code
    return bytes(data)


class PlainTests(unittest.TestCase):
    def setUp(self):
        self.rom = module()

    def test_a_16k_image_with_init_in_page_1_sits_at_4000h(self):
        g = self.rom.guess(image(0x4000))
        self.assertEqual((g.mapper, g.base, g.mirrored), ('plain', 0x4000, True))
        self.assertEqual(g.arguments(), ['--mapper', 'plain', '--cart-base', '4000', '--mirrored'])

    def test_a_basic_text_pointer_in_page_2_sits_at_8000h(self):
        g = self.rom.guess(image(0x4000, init=0, text=0x8010))
        self.assertEqual((g.mapper, g.base), ('plain', 0x8000))

    def test_a_32k_image_is_plain_whatever_it_writes(self):
        self.assertEqual(self.rom.guess(image(0x8000, writes(0x9000, 0xB000))).mapper, 'plain')

    def test_a_64k_image_with_an_init_in_page_0_sits_at_0000h(self):
        self.assertEqual(self.rom.guess(image(0x10000, init=0x0010)).base, 0x0000)

    def test_a_64k_image_that_writes_mapper_registers_is_a_mapper(self):
        g = self.rom.guess(image(0x10000, writes(0x6000, 0x6800, 0x7000, 0x7800)))
        self.assertEqual(g.mapper, 'ascii8')


class MapperTests(unittest.TestCase):
    def setUp(self):
        self.rom = module()

    def guess(self, *addresses, through_hl=False):
        return self.rom.guess(image(0x20000, writes(*addresses, through_hl=through_hl))).mapper

    def test_each_mapper_by_its_registers(self):
        self.assertEqual(self.guess(0x6000, 0x8000, 0xA000), 'konami')
        scc = image(0x20000, writes(0x5000, 0x7000, 0x9000, 0xB000) + bytes([0x21, 0x00, 0x98]))   # LD HL,9800h
        self.assertEqual(self.rom.guess(scc).mapper, 'konami-scc')
        self.assertEqual(self.guess(0x5000, 0x7000, 0x9000, 0xB000), 'ascii16')   # without the SCC: 7000h only counts
        self.assertEqual(self.guess(0x6000, 0x6800, 0x7000, 0x7800), 'ascii8')
        self.assertEqual(self.guess(0x6000, 0x77FF), 'ascii16')

    def test_shared_addresses_alone_are_ascii_16(self):
        self.assertEqual(self.guess(0x7000), 'ascii16')                    # page 2 switching only
        self.assertEqual(self.guess(0x6000, 0x7000), 'ascii16')

    def test_writes_through_hl_count(self):
        self.assertEqual(self.guess(0x6000, 0x8000, 0xA000, through_hl=True), 'konami')

    def test_no_register_write_gives_no_guess(self):
        g = self.rom.guess(image(0x20000))
        self.assertIsNone(g.mapper)
        with self.assertRaises(ValueError):
            g.arguments()


class ConfirmationTests(unittest.TestCase):
    """The choice played longer (msx_build.confirm_choice, started) and the conversion's gate; no ROM, no compiler."""

    @staticmethod
    def runs(**mappers):
        return {name.replace('_', '-'): dict(zip(('unmapped', 'started', 'audible', 'pictures'), values)) for name, values in mappers.items()}

    def test_a_working_choice_stays_and_a_lost_or_stuck_one_gives_way(self):
        from retrorecomp.msx_build import confirm_choice
        self.assertEqual(confirm_choice(self.runs(ascii8=(198, True, 0, 40), ascii16=(158, True, 900, 90)), 'ascii8'), 'ascii8')
        self.assertEqual(confirm_choice(self.runs(konami=(50644, True, 0, 186), ascii16=(206, True, 874, 188)), 'konami'), 'ascii16')
        self.assertEqual(confirm_choice(self.runs(konami_scc=(158, False, 0, 12), ascii16=(158, True, 0, 17), ascii8=(158, False, 0, 23)),
                                        'konami-scc'), 'ascii16')
        self.assertEqual(confirm_choice(self.runs(ascii8=(204, False, 0, 39), ascii16=(204, False, 0, 39)), 'ascii8'), 'ascii8')

    def test_started_means_sound_or_a_picture_of_its_own(self):
        from retrorecomp.delivery_evidence import FrameRow
        from retrorecomp.msx_build import started
        rows = lambda pictures, sound=False: [FrameRow(frame, picture, audible=sound) for frame, picture in pictures]
        self.assertFalse(started(rows([(1, 'black'), (200, 'bios'), (1800, 'bios')])))
        self.assertFalse(started(rows([(1, 'black'), (200, 'bios'), (1800, 'black')])))
        self.assertTrue(started(rows([(1, 'black'), (200, 'bios'), (1800, 'menu')])))
        self.assertTrue(started(rows([(1, 'black'), (1800, 'black')], sound=True)))

    def test_the_own_bios_hint_names_the_folder_search_in_every_language(self):
        from retrorecomp.i18n import STRINGS, log_text, tr
        from retrorecomp.msx_conversion import OWN_BIOS_HINT
        self.assertEqual(OWN_BIOS_HINT, STRINGS['msx_own_bios_hint'][0])
        raised = f'MSX: Eidolon: no route gets past the start-up. {OWN_BIOS_HINT}'
        for language in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            shown = log_text(raised, language)
            self.assertIn(tr('firmware_search', language), shown, language)
            self.assertIn(tr('msx_own_bios_hint', language), shown, language)
            self.assertTrue(shown.startswith('MSX: Eidolon: '), language)

    def test_a_disk_game_with_c_bios_chosen_as_the_players_own_is_refused_with_the_folder_search_named(self):
        import tempfile
        from pathlib import Path
        from retrorecomp.i18n import STRINGS, log_text, tr
        from retrorecomp.msx_conversion import OWN_DISK_HINT, ConversionError, convert
        self.assertEqual(OWN_DISK_HINT, STRINGS['msx_own_disk_hint'][0])
        main = bytearray(0x8000)
        main[0], main[1], main[0x2D] = 0xF3, 0xC3, 2
        main[0x1000:0x1006] = b'C-BIOS'
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)
            for name, data in (('game.dsk', bytes(737280)), ('main.rom', bytes(main)), ('sub.rom', b'CD' + bytes(0x3FFE)),
                               ('disk.rom', b'AB' + bytes(0x3FFE))):
                (folder / name).write_bytes(data)
            with self.assertRaises(ConversionError) as raised:
                convert(folder / 'game.dsk', model='msx2plus', output=folder / 'out', msx2_bios=folder / 'main.rom',
                        msx2_subrom=folder / 'sub.rom', msx2_diskrom=folder / 'disk.rom', emit=lambda line: None)
        self.assertIn(OWN_DISK_HINT, str(raised.exception))
        for language in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            shown = log_text(str(raised.exception), language)
            self.assertIn(tr('msx_own_disk_hint', language), shown, language)
            self.assertIn(tr('firmware_search', language), tr('msx_own_disk_hint', language), language)

    def test_every_msx_firmware_field_names_its_expected_file_and_size_in_every_language(self):
        from retrorecomp.i18n import tr
        names = {'msx_bios': ('MSX.ROM',), 'msx2_bios': ('MSX2.ROM',), 'msx2_subrom': ('MSX2EXT.ROM',),
                 'msx2plus_bios': ('fs-a1wsx_basic-bios2p.rom', 'MSX2P.ROM'),
                 'msx2plus_subrom': ('fs-a1wsx_msx2psub.rom', 'MSX2PEXT.ROM'),
                 'msx2plus_diskrom': ('fs-a1wsx_disk.rom', 'PANASONICDISK.rom'),
                 'msx2plus_fmbios': ('fs-a1wsx_fmbasic.rom', 'MSX2PMUS.rom'),
                 'msx2plus_kanji': ('fs-a1wsx_kanjifont.rom', 'KANJI.rom')}
        for language in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
            for option, files in names.items():
                shown = tr(f'{option}_label', language)
                for name in files:
                    self.assertIn(name, shown, (language, option))
                self.assertRegex(shown, '(32|16|256) (KiB|Kio|КиБ)', (language, option))

    def test_the_conversion_refuses_a_run_into_empty_memory_or_a_game_that_never_starts(self):
        from retrorecomp.delivery_evidence import FrameRow
        from retrorecomp.msx_conversion import ConversionError, check_game_runs
        stuck = [FrameRow(1, 'black', audible=False), FrameRow(3600, 'black', audible=False)]
        alive = [FrameRow(1, 'black', audible=False), FrameRow(3600, 'title', audible=False)]
        check_game_runs({'attract': ({'unmapped_reads': 314}, stuck), 'play': ({'unmapped_reads': 206}, alive)}, 'MSX: x', 'ascii8')
        with self.assertRaisesRegex(ConversionError, 'empty memory'):
            check_game_runs({'play': ({'unmapped_reads': 101000}, alive)}, 'MSX: x', 'konami')
        with self.assertRaisesRegex(ConversionError, 'start-up'):
            check_game_runs({'attract': ({'unmapped_reads': 158}, stuck), 'play': ({'unmapped_reads': 158}, stuck)}, 'MSX: x', 'konami')

    def test_a_refusal_on_the_msx1_board_names_the_msx2_first(self):
        # 94 players' reports of 27 December 2026: MSX2 cartridges given as plain .rom files, and a refusal that only advised an MSX BIOS.
        from retrorecomp.delivery_evidence import FrameRow
        from retrorecomp.msx_conversion import OWN_BIOS_HINT, TRY_MSX2_CBIOS_HINT, TRY_MSX2_HINT, ConversionError, check_game_runs
        stuck = [FrameRow(1, 'black', audible=False), FrameRow(3600, 'black', audible=False)]
        silent, lost = {'play': ({'unmapped_reads': 158}, stuck)}, {'play': ({'unmapped_reads': 101000}, stuck)}

        def said(runs, **options):
            with self.assertRaises(ConversionError) as raised:
                check_game_runs(runs, 'MSX: x', 'konami', **options)
            return str(raised.exception)
        self.assertTrue(said(silent, msx2=False, cbios=True).endswith(f'Nothing was built. {TRY_MSX2_CBIOS_HINT}'))
        for text in (said(silent, msx2=False), said(lost, msx2=False), said(lost, msx2=False, cbios=True)):
            self.assertTrue(text.endswith(f'Nothing was built. {TRY_MSX2_HINT}'), text)
        # A cartridge already converted as an MSX2 or MSX2+ game keeps the advice it had.
        self.assertTrue(said(silent, msx2=True, cbios=True).endswith(f'Nothing was built. {OWN_BIOS_HINT}'))
        self.assertTrue(said(lost, msx2=True, cbios=True).endswith('Nothing was built.'))

    def test_a_basic_cartridge_names_the_msx2_first_too(self):
        import tempfile
        from pathlib import Path
        from retrorecomp.msx_conversion import TRY_MSX2_CBIOS_HINT, ConversionError, convert
        cartridge = bytearray(0x4000)
        cartridge[:2], cartridge[8:10] = b'AB', bytes((0x10, 0x40))        # no INIT, a TEXT pointer
        with tempfile.TemporaryDirectory() as temp:
            game = Path(temp) / 'game.rom'
            game.write_bytes(bytes(cartridge))
            for model, expected in (('msx1', TRY_MSX2_CBIOS_HINT), ('msx2', 'Choose your own MSX2 BIOS in Options to convert it.')):
                with self.assertRaises(ConversionError) as raised:
                    convert(game, model=model, output=Path(temp) / 'out', emit=lambda line: None)
                self.assertTrue(str(raised.exception).endswith(f'C-BIOS has no BASIC. {expected}'), str(raised.exception))

    def test_the_msx2_hints_are_shown_in_every_language(self):
        from retrorecomp.i18n import STRINGS, log_text, tr
        from retrorecomp.msx_conversion import TRY_MSX2_CBIOS_HINT, TRY_MSX2_HINT
        for key, hint in (('msx_try_msx2_hint', TRY_MSX2_HINT), ('msx_try_msx2_cbios_hint', TRY_MSX2_CBIOS_HINT)):
            self.assertEqual(hint, STRINGS[key][0])
            for language in ('en', 'fr', 'de', 'es', 'it', 'ja', 'ru', 'zh'):
                shown = log_text(f'MSX: Metal Gear: nothing was built. {hint}', language)
                self.assertEqual(shown, f'MSX: Metal Gear: nothing was built. {tr(key, language)}', language)
                self.assertIn('MSX2', shown)
                self.assertLess(shown.index('MSX2'), (shown + 'BIOS').index('BIOS'), language)
                if key == 'msx_try_msx2_cbios_hint':
                    self.assertIn(tr('firmware_search', language), shown, language)


if __name__ == '__main__':
    unittest.main()


class FirstReadTests(unittest.TestCase):
    def setUp(self):
        sys.path.insert(0, str(ROOT / 'tools'))
        spec = importlib.util.spec_from_file_location('msx_first_read', ROOT / 'tools' / 'msx_first_read.py')
        self.tool = importlib.util.module_from_spec(spec)
        sys.modules['msx_first_read'] = self.tool
        spec.loader.exec_module(self.tool)

    def test_a_zip_member_is_read_into_memory(self):
        import tempfile
        import zipfile
        with tempfile.TemporaryDirectory() as folder:
            archive = Path(folder) / 'game.zip'
            with zipfile.ZipFile(archive, 'w') as bundle:
                bundle.writestr('game.rom', image(0x4000))
                bundle.writestr('readme.txt', 'not a cartridge')
            self.assertEqual(self.tool.read_rom(archive), image(0x4000))

    def test_output_folders_are_named_from_the_file_names(self):
        self.assertEqual(self.tool.slug('msx1/Road Fighter (Japan).zip'), 'road-fighter-japan')


class Msx2IdentificationTests(unittest.TestCase):
    """The MSX2 profile claims a cartridge from its path (.mx2, the player's choice, an msx2 folder); a damaged ZIP is
    refused with a sentence; a .mx1 stays the MSX1's whatever its folder; Hydlide 3's header (text over the pointer
    fields) is read."""

    def setUp(self):
        import tempfile
        self.folder = Path(tempfile.mkdtemp()) / 'msx2'
        self.folder.mkdir()
        self.addCleanup(__import__('shutil').rmtree, self.folder.parent, True)

    def zip_with(self, name, data):
        import zipfile
        archive = self.folder / (Path(name).stem + '.zip')
        with zipfile.ZipFile(archive, 'w') as bundle:
            bundle.writestr(name, data)
        return archive

    def test_the_msx2_folder_claims_a_rom_and_a_zip_of_a_rom(self):
        from retrorecomp.systems import profile_for_path
        rom = self.folder / 'game.rom'
        rom.write_bytes(image(0x4000))
        self.assertEqual(profile_for_path(rom).id, 'msx2')
        self.assertEqual(profile_for_path(self.zip_with('game.rom', image(0x4000))).id, 'msx2')

    def test_a_zip_holding_a_mx1_stays_the_msx1s(self):
        from retrorecomp.systems import profile_for_path
        self.assertEqual(profile_for_path(self.zip_with('game.mx1', image(0x4000))).id, 'msx')

    def test_a_damaged_zip_is_a_sentence(self):
        from retrorecomp.msx_rom import read_cartridge
        broken = self.folder / 'broken.zip'
        broken.write_bytes(b'PK not a zip')
        with self.assertRaisesRegex(ValueError, 'not a readable ZIP'):
            read_cartridge(broken)

    def test_an_unreadable_member_is_a_sentence_and_no_profile_claims_it(self):
        """An encrypted member (RuntimeError), a compression Python does not read (NotImplementedError) and a bad CRC
        (BadZipFile on read) are refused as a damaged ZIP is: a ValueError, never an exception out of identification."""
        import zipfile
        from retrorecomp.msx_rom import read_cartridge
        from retrorecomp.systems import get_profile
        payload = image(0x4000)
        plain = self.folder / 'plain.zip'
        with zipfile.ZipFile(plain, 'w', zipfile.ZIP_STORED) as bundle:
            bundle.writestr('game.rom', payload)
        data = plain.read_bytes()
        central = data.rfind(b'PK\x01\x02')

        def variant(name, change):
            raw = bytearray(data)
            change(raw)
            path = self.folder / name
            path.write_bytes(bytes(raw))
            return path
        encrypted = variant('encrypted.zip', lambda raw: raw.__setitem__(central + 8, raw[central + 8] | 1))
        unsupported = variant('unsupported.zip', lambda raw: raw.__setitem__(slice(central + 10, central + 12), b'\x63\x00'))
        start = data.find(payload[:16])
        bad_crc = variant('badcrc.zip', lambda raw: raw.__setitem__(start + 100, raw[start + 100] ^ 0xFF))
        for path in (encrypted, unsupported, bad_crc):
            with self.subTest(path.name):
                with self.assertRaisesRegex(ValueError, 'not a readable ZIP'):
                    read_cartridge(path)
                self.assertIsNone(get_profile('msx2').identify_path(path, '.zip', None))

    def test_system_roms_of_a_bios_folder_are_not_games(self):
        """Authored headers in the three shapes of system_rom, and the game shapes it must leave alone."""
        from retrorecomp.msx_rom import looks_like_cartridge, system_rom

        def header(init, statement, at10=b'', at18=b''):
            data = bytearray(0x4000)
            data[0:10] = b'AB' + init.to_bytes(2, 'little') + statement.to_bytes(2, 'little') + bytes(4)
            data[0x10:0x10 + len(at10)] = at10
            data[0x18:0x18 + len(at18)] = at18
            return bytes(data)
        music = header(0, 0x5000, at18=b'APRLOPLL')
        fmpac = header(0, 0x4082, at18=b'PAC2OPLL')
        disk = header(0x576F, 0x6576, at10=b'\xC3\x95\x74' * 7)
        basic = header(0, 0x41AB)
        for image in (music, fmpac, disk, basic):
            self.assertIsNotNone(system_rom(image))
            self.assertFalse(looks_like_cartridge(image))
        games = (header(0x4010, 0),                                                 # INIT only
                 header(0x404F, 0x57C3, at10=b'\xC3\x00\x40' * 21),                   # header bytes that are code (JP)
                 header(0x402E, 0x434F, at10=b'\xC3\x00\x40' * 10))                   # a longer jump table
        for image in games:
            self.assertIsNone(system_rom(image))
            self.assertTrue(looks_like_cartridge(image))
        # A STATEMENT-only header is a BASIC extension: no firmware rule names this one, and no cartridge starts from it.
        extension = header(0, 0x8010, at10=b'\xFD\x1A\xBE\x20')
        self.assertIsNone(system_rom(extension))
        self.assertFalse(looks_like_cartridge(extension))

    def test_text_over_the_header_fields_is_still_a_cartridge(self):
        from retrorecomp.msx_rom import has_header, looks_like_cartridge
        data = bytearray(image(0x8000))
        data[4:16] = b'HYDLIDE3MSX2'                   # what Hydlide 3 writes over STATEMENT, DEVICE, TEXT and the reserved bytes
        self.assertTrue(has_header(bytes(data)))
        # The sniff of a loose .rom asks what the BIOS asks (has_header): such a game is found, from any folder (audit of
        # 27 November 2026: 76 of the 77 MSX1 games of a player's msx1 folder were refused by a stricter sniff).
        self.assertTrue(looks_like_cartridge(bytes(data)))

    def test_the_sniff_of_a_loose_rom_is_the_bios_rule_and_nothing_looser(self):
        from retrorecomp.msx_rom import has_header, looks_like_cartridge

        def rom(size=0x8000, offset=0, init=0x4010, text=0):
            data = bytearray(size)
            data[offset:offset + 2] = b'AB'
            data[offset + 2:offset + 4] = init.to_bytes(2, 'little')
            data[offset + 8:offset + 10] = text.to_bytes(2, 'little')
            return bytes(data)
        self.assertTrue(looks_like_cartridge(rom()))
        self.assertTrue(looks_like_cartridge(rom(offset=0x4000, init=0x4010)))     # the header of a 32 KiB image's second half
        self.assertTrue(looks_like_cartridge(rom(init=0, text=0x8000)))            # TEXT only: a BASIC program cartridge
        self.assertTrue(looks_like_cartridge(rom(init=0x0010)))                    # a port with a small INIT (Beam Rider, River Raid)
        for refused in (rom(init=0xC010),                                          # INIT outside the cartridge window
                        rom(offset=0x4000, init=0x2F43),                           # ASCII "ABC/X16" at 4000h (the Commander X16's ROM)
                        rom(init=0),                                               # no INIT, no TEXT
                        rom(size=0x8000 + 3),                                      # not whole kilobytes
                        rom(size=0x1000),                                          # under 8 KiB
                        b'XY' + rom()[2:]):                                        # no "AB"
            self.assertFalse(looks_like_cartridge(refused))
        self.assertEqual(looks_like_cartridge(rom()), has_header(rom()))


class MapperProbeChoiceTests(unittest.TestCase):
    """msx_build.choose_mapper: the probe's choice from the counted writes of a run under each mapper (no ROM)."""

    def choose(self, static, **runs):
        from retrorecomp.msx_build import choose_mapper
        details = {m.replace('_', '-'): dict(zip(('register_writes', 'other_writes', 'unmapped_reads'), v)) for m, v in runs.items()}
        return choose_mapper(details, static)

    def test_a_run_lost_in_empty_memory_is_not_credible(self):
        # Aleste: guessed Konami SCC, whose run falls into an empty slot; ASCII 16's writes all land on its registers.
        self.assertEqual(self.choose('konami-scc', konami_scc=(70, 0, 469343), ascii16=(157, 0, 206), ascii8=(175, 28, 222),
                                     konami=(1431, 24915, 206)), 'ascii16')

    def test_an_equal_share_keeps_the_static_guess_then_the_narrowest_set(self):
        # ASCII 16's registers lie inside ASCII 8's: the same writes give both a full share.
        self.assertEqual(self.choose('ascii8', ascii16=(50, 0, 10), ascii8=(900, 0, 10)), 'ascii8')
        self.assertEqual(self.choose('konami', ascii16=(50, 0, 10), ascii8=(900, 0, 10)), 'ascii16')

    def test_the_raw_count_never_decides(self):
        self.assertEqual(self.choose(None, ascii16=(10, 0, 10), ascii8=(5000, 0, 10)), 'ascii16')

    def test_one_register_write_is_no_evidence_when_another_run_made_more(self):
        # Super Daisenryaku (ASCII 16, 2 KiB SRAM): under ASCII 8 it stops after one bank switch; under ASCII 16 it goes on and looks for an
        # FM-PAC in the other slots (writes at 4000h and 5FFEh/5FFFh, counted as other writes).
        self.assertEqual(self.choose('ascii16', ascii16=(5, 10, 222), ascii8=(1, 0, 198), konami_scc=(1, 3, 396), konami=(1, 167, 396)),
                         'ascii16')
        self.assertEqual(self.choose('konami', konami=(1, 0, 10), ascii8=(1, 3, 10)), 'konami')     # one write each: still a choice

    def test_the_scc_sound_registers_are_the_konami_scc_mappers_own(self):
        # The Goonies R Good Enough (Konami SCC): under Konami SCC 37 bank writes and 145 to the SCC's sound at 9800h (window 19), under
        # ASCII 8 a run that stops early (6 register writes of 24). Counted as the mapper's own, the sound writes keep Konami SCC.
        from retrorecomp.msx_build import PROBE_WINDOWS
        self.assertIn(0x9800 >> 11, PROBE_WINDOWS['konami-scc'])
        self.assertEqual(self.choose('konami-scc', konami_scc=(37 + 145, 0, 198), ascii8=(6, 18, 198), ascii16=(1, 189, 198),
                                     konami=(0, 182, 198)), 'konami-scc')

    def test_no_credible_run_gives_no_choice(self):
        self.assertIsNone(self.choose('konami', konami=(0, 30, 10), ascii8=(5, 0, 900000)))


class SoundCartridgeTests(unittest.TestCase):
    """Konami's Sound Cartridge in a disk game: the reviewed table, the player's choice and what the build writes (no disk)."""
    JAPAN = '67813a6136950794ca6ef6554f2457d0af5b1b5fb443158e9fd943e8ad190cbf'

    def test_auto_reads_the_reviewed_table_by_the_first_disk_and_nothing_else_gets_a_cartridge(self):
        rom = module()
        self.assertEqual(rom.sound_cartridge('auto', self.JAPAN), 'sd-snatcher')
        self.assertEqual(rom.sound_cartridge(None, self.JAPAN), 'sd-snatcher')
        self.assertIsNone(rom.sound_cartridge('auto', '00' * 32))
        self.assertIsNone(rom.sound_cartridge('auto', None))

    def test_the_melancholia_translation_reported_in_issue_14_gets_the_cartridge(self):
        rom = module()
        self.assertEqual(rom.sound_cartridge('auto', '45b78ba6753c0b9c41ff0601f392700190d2b4cb94d8a278d7320a81b84ae8ed'), 'sd-snatcher')

    def test_the_players_choice_overrides_the_table_either_way(self):
        rom = module()
        self.assertIsNone(rom.sound_cartridge('none', self.JAPAN))
        self.assertEqual(rom.sound_cartridge('snatcher', '00' * 32), 'snatcher')
        self.assertEqual(rom.sound_cartridge('sd-snatcher', None), 'sd-snatcher')

    def test_every_table_entry_names_a_layout_the_runtime_knows(self):
        rom = module()
        from retrorecomp import msx_conversion
        for sha, layout in rom.SOUND_CARTRIDGE.items():
            self.assertRegex(sha, r'^[0-9a-f]{64}$')
            self.assertIn(layout, rom.SOUND_CARTRIDGE_LAYOUTS)
        self.assertEqual(set(msx_conversion.SOUND_CARTRIDGE_ARGUMENT), set(rom.SOUND_CARTRIDGE_LAYOUTS))
        self.assertEqual(set(msx_conversion.SOUND_CARTRIDGE_DEFINE), set(rom.SOUND_CARTRIDGE_LAYOUTS))

    def test_the_cartridge_is_a_counted_device_of_the_report_and_moves_the_quick_state_binding(self):
        from retrorecomp import msx_conversion as conversion
        from retrorecomp.msx_rom import Guess
        guess = Guess('plain', base=0x4000, mirrored=False, reason='test')
        self.assertEqual(conversion.sound_cartridge_devices(None), [])
        unit = conversion.sound_cartridge_devices('sd-snatcher')[0]
        self.assertEqual((unit['id'], unit['kind'], unit['mode']), ('scc-plus-cartridge', 'audio_unit', 'c_model'))
        self.assertFalse(unit['details']['hardware_fidelity_validated'])
        none = conversion.hardware_devices(guess, True, True, 3, music=True)
        both = conversion.hardware_devices(guess, True, True, 3, music=True, soundcart='sd-snatcher')
        self.assertEqual(both[:len(none)], none)
        self.assertEqual(both[len(none):], [unit])
        bios = bytes(16)
        bindings = {conversion.state_binding(bios, guess, 'ntsc', 'msx2plus', 256, layout) for layout in (None, 'snatcher', 'sd-snatcher')}
        self.assertEqual(len(bindings), 3)
