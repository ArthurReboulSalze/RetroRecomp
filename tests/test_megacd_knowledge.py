"""Mega-CD shared paths (retrorecomp/megacd_knowledge.py): records, their rules, the bounded search and the round trip on an authored disc
and an authored BIOS. No player's disc, no BIOS: every byte is written here."""
import copy
import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

from retrorecomp import knowledge, megacd_knowledge as k, path_profiles as pp, psx_disc
from tests.test_megacd import boot_sector, raw_sector

SECTORS = 24
# Two authored programs: the main 68000's at sector 4 (loaded at $FF0000) and the CD unit's at sector 9 (loaded at $6000). Distinct words,
# none zero, each instruction one to five words.
MAIN = bytes((n * 37 + 11) % 251 + 1 for n in range(600))
SUB = bytes((n * 53 + 7) % 241 + 3 for n in range(600))
SIZES = (2, 4, 6, 2, 8, 10, 2, 4)


def instructions(data: bytes, address: int, count: int) -> list[tuple[int, bytes]]:
    out, at = [], 0
    for n in range(count):
        size = SIZES[n % len(SIZES)]
        out.append((address + at, data[at:at + size]))
        at += size
    return out


def user_sectors() -> list[bytes]:
    sectors = [boot_sector()] + [bytes([n]) * 2048 for n in range(1, SECTORS)]
    sectors[4] = MAIN.ljust(2048, b'\x11')
    sectors[9] = SUB.ljust(2048, b'\x22')
    return sectors


class MegaCdKnowledgeTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.bin = self.root / 'game.bin'
        self.bin.write_bytes(b''.join(raw_sector(user, n) for n, user in enumerate(user_sectors())))
        self.cue = self.root / 'game.cue'
        self.cue.write_text('FILE "game.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\n', encoding='ascii')
        disc = psx_disc.open_disc(self.cue)
        self.identity = disc.digest()
        disc.close()
        self.bios = hashlib.sha256(b'authored bios').digest() * (k.BIOS_BYTES // 32)
        self.main = instructions(MAIN, 0xFF0000, 40)
        self.sub = instructions(SUB, 0x6000, 40)
        self.rom = [(0x400 + 2 * n, self.bios[0x400 + 2 * n:0x402 + 2 * n]) for n in range(4)]
        self.private = [(0xFF8000 + 4 * n, bytes([0xAB, n + 1, 0xCD, n + 1])) for n in range(3)]

    def observed(self) -> list[bytes]:
        rows = [k.seen_row(0, a, raw) for a, raw in self.main + self.rom + self.private]
        rows += [k.seen_row(1, a, raw) for a, raw in self.sub]
        return rows + [b'\0' * 27, k.seen_row(0, 0x100000, b'\x4e\x71')]     # malformed, and outside every window of the main 68000

    def test_the_data_track_is_read_as_user_data_in_both_containers(self):
        data, total = k.data_track(self.cue)
        self.assertEqual((data, total), (b''.join(user_sectors()), SECTORS * 2048))
        iso = self.root / 'game.iso'
        iso.write_bytes(b''.join(user_sectors()))
        self.assertEqual(k.data_track(iso, 5000), (b''.join(user_sectors())[:5000], SECTORS * 2048))

    def test_observed_code_becomes_rows_of_the_disc_and_the_bios_and_back(self):
        data, total = k.data_track(self.cue)
        hints, counts = k.translate(data, self.bios, self.observed())
        self.assertEqual((counts['observed'], counts['malformed'], counts['private'], counts['in_bios']), (87, 2, 3, 4))
        self.assertEqual(counts['in_disc'], 80)
        self.assertIn(('megacd_main', ('disc', 0xFF0000, 4 * 2048, 2)), hints)
        self.assertIn(('megacd_sub', ('disc', 0x6000, 9 * 2048, 2)), hints)
        self.assertIn(('megacd_main', ('bios', 0x400, 0x400, 2)), hints)
        record, promoted = k.promote(self.identity, data, total, self.bios, self.observed())
        self.assertEqual(promoted['paths'], {'megacd_main': 44, 'megacd_sub': 40})
        self.assertEqual(record['game'], 'megacd:' + self.identity)
        self.assertEqual(set(record['cpus']), {'m68k', 'm68k-sub'})
        self.assertEqual(record['cpus']['m68k']['paths']['ram_code'][0]['srcs'], ['disc', 'bios'])
        self.assertEqual(record['cpus']['m68k-sub']['paths']['ram_code'][0]['src'], 'disc')
        # Numbers only: no word of the disc or of the BIOS is in the record's text.
        text = json.dumps(record)
        for _, raw in self.main[:8] + self.rom:
            self.assertNotIn(raw.hex(), text)
        rows, left = k.expanded_rows(record, self.cue, self.bios)
        expected = {k.seen_row(0, a, raw) for a, raw in self.main + self.rom} | {k.seen_row(1, a, raw) for a, raw in self.sub}
        self.assertEqual((set(rows), left), (expected, {}))
        # Another BIOS: its rows are left out with their reason, the disc's are read.
        rows, left = k.expanded_rows(record, self.cue, bytes(k.BIOS_BYTES))
        self.assertEqual((len(rows), set(left)), (80, {'bios_rows'}))
        # Another disc: refused.
        with self.assertRaises(ValueError):
            k.expanded_rows(record, self.cue, self.bios, disc_reader=lambda path, end: (data, total + 2048))

    def test_the_two_processors_are_told_apart_and_checked_against_their_own_windows(self):
        data, total = k.data_track(self.cue)
        record, _ = k.promote(self.identity, data, total, self.bios, [k.seen_row(1, a, raw) for a, raw in self.sub])
        self.assertEqual(record['cpus']['m68k']['paths'], {})
        # The sub program's rows moved into the main 68000's section: $6000 is in its BIOS window, so the rows are valid there, but the
        # record no longer holds the same paths (the processor is the section, never a guess).
        moved = copy.deepcopy(record)
        moved['cpus']['m68k']['paths'], moved['cpus']['m68k-sub']['paths'] = record['cpus']['m68k-sub']['paths'], {}
        self.assertNotEqual(k.entry_set(moved), k.entry_set(record))
        # A main-RAM address in the CD unit's section is outside its windows: refused.
        bad = k.make_record(self.identity, total, self.bios, {('megacd_main', ('disc', 0xFF0000, 4 * 2048, 2))})
        bad['cpus']['m68k-sub']['paths'], bad['cpus']['m68k']['paths'] = bad['cpus']['m68k']['paths'], {}
        with self.assertRaises(ValueError):
            k.validate_record(bad)

    def test_the_rules_refuse_what_is_not_a_mega_cd_record(self):
        data, total = k.data_track(self.cue)
        record, _ = k.promote(self.identity, data, total, self.bios, self.observed())
        k.validate_record(record, self.identity)
        for change in (lambda r: r['identity']['sources'].pop('bios'),                       # the BIOS is always named
                       lambda r: r['identity']['sources']['bios'].pop('sha256'),
                       lambda r: r['identity']['sources']['bios'].update(bytes=4096),
                       lambda r: r['identity']['sources']['disc'].update(sha256='0' * 64),     # not keyed by its disc
                       lambda r: r['identity'].update(layout={'format': 1}),
                       lambda r: r['cpus'].pop('m68k-sub'),
                       lambda r: r['cpus']['m68k-sub'].update(core='1' * 40),                # two engines
                       lambda r: r['cpus'].update(z80={'map': 'megacd-sound', 'core': r['cpus']['m68k']['core'], 'paths': {}}),
                       lambda r: r['identity']['sources'].pop('disc')):
            broken = copy.deepcopy(record)
            change(broken)
            with self.subTest(change=change), self.assertRaises(ValueError):
                k.validate_record(broken, self.identity)
        with self.assertRaises(ValueError):
            k.validate_record(record, 'f' * 64)

    def test_records_of_one_disc_and_engine_unite_and_another_engine_is_never_mixed(self):
        data, total = k.data_track(self.cue)
        first, _ = k.promote(self.identity, data, total, self.bios, [k.seen_row(0, a, raw) for a, raw in self.main[:10]])
        second, counts = k.promote(self.identity, data, total, self.bios, [k.seen_row(1, a, raw) for a, raw in self.sub[:5]], previous=first)
        self.assertEqual(counts['paths'], {'megacd_main': 10, 'megacd_sub': 5})
        old = k.make_record(self.identity, total, self.bios, {('megacd_sub', ('disc', 0x6000, 9 * 2048, 2))}, core='2' * 40)
        self.assertEqual(k.merged(self.identity, old, first), first)
        # Another BIOS: not the same images, so its rows never join the first's.
        other = k.make_record(self.identity, total, bytes(k.BIOS_BYTES), {('megacd_main', ('bios', 0, 0, 2))})
        self.assertFalse(k.same_images(first, other))
        self.assertEqual(k.merged(self.identity, first, other), first)
        self.assertEqual(k.rebuild(second, k.entry_set(first)), first)

    def test_play_rows_are_counted_apart(self):
        data, total = k.data_track(self.cue)
        played = {k.seen_row(0, a, raw) for a, raw in self.main[30:] + self.private[:1]}
        fresh = {k.seen_row(0, a, raw) for a, raw in self.main[:30]}
        _, counts = k.promote(self.identity, data, total, self.bios, fresh | played, played=played)
        self.assertEqual(counts['play'], {'new': 11, 'tied': 10, 'private': 1})

    def test_the_search_is_bounded(self):
        # Runs found nowhere end the search after FIND_MISSES searches; the budget bounds the searches whatever they find.
        rows = [k.seen_row(0, 0xFF0000 + 64 * r + 4 * i, bytes([0x80 | r % 64, i + 1, 0x40 | r // 64, 7])) for r in range(100) for i in range(4)]
        _, counts = k.translate(bytes(4096), None, rows)
        self.assertEqual((counts['searches'], counts['private']), (k.FIND_MISSES, 400))
        with mock.patch.object(k, 'FIND_BUDGET', 5):
            _, counts = k.translate(bytes(4096), None, rows)
        self.assertEqual(counts['searches'], 5)
        self.assertTrue(k.SEARCH_BYTES <= 256 << 20 and k.FIND_BUDGET <= 128)

    def test_received_paths_are_build_input_from_the_three_banks(self):
        data, total = k.data_track(self.cue)
        record, _ = k.promote(self.identity, data, total, self.bios, self.observed())
        rows, info = k.shared_rows(self.identity, self.cue, self.bios, imported=record)
        self.assertEqual((len(rows), info['imported'], info['qualified']), (84, 84, 0))
        other = copy.deepcopy(record)
        for section in other['cpus'].values():
            section['core'] = '3' * 40
        rows, info = k.shared_rows(self.identity, self.cue, self.bios, qualified=other)
        self.assertEqual((rows, info['ignored']), (set(), {'qualified': 'another engine revision'}))


class EngineTests(unittest.TestCase):
    def setUp(self):
        k.engine_core.cache_clear()
        self.addCleanup(k.engine_core.cache_clear)

    def test_each_input_of_the_engine_moves_the_core(self):
        base = k.engine()
        self.assertRegex(base, '^[0-9a-f]{40}$')
        with mock.patch.object(k, 'GENERATOR_REVISION', 99):
            k.engine_core.cache_clear()
            self.assertNotEqual(k.engine(), base)
        k.engine_core.cache_clear()
        with mock.patch('retrorecomp.megacd_engine.SEGACD_REV', '5' * 40):
            k.engine_core.cache_clear()
            self.assertNotEqual(k.engine(), base)
        k.engine_core.cache_clear()
        real = k.text_digest
        with mock.patch.object(k, 'text_digest', side_effect=lambda name, root=None: 'f' * 64 if name.endswith('megacd_steps.c') else real(name, root)):
            k.engine_core.cache_clear()
            self.assertNotEqual(k.engine(), base)
        k.engine_core.cache_clear()
        self.assertEqual(k.engine(), base)
        for name in k.NATIVE_INPUTS + k.GENERATOR_SOURCES:
            self.assertTrue((Path(__file__).resolve().parents[1] / name).is_file(), name)

    # Editing a generator source without raising megacd_knowledge.GENERATOR_REVISION would let a path validated by the old code count as
    # qualified for the new one: raise the revision, then update the digests of tests/megacd_generator_pins.json.
    def test_the_generator_sources_are_pinned_to_their_revision(self):
        root = Path(__file__).resolve().parents[1]
        found = {name: k.text_digest(name, root) for name in k.GENERATOR_SOURCES}
        pins = json.loads(Path(__file__).with_name('megacd_generator_pins.json').read_text(encoding='utf-8'))
        self.assertEqual(pins['revision'], k.GENERATOR_REVISION, 'GENERATOR_REVISION changed: update tests/megacd_generator_pins.json')
        self.assertEqual(pins['sources'], found, 'A Mega-CD generator source changed: raise megacd_knowledge.GENERATOR_REVISION (the Mega-CD paths '
                                                 'qualified by the old code must be validated again), then update tests/megacd_generator_pins.json')


class SharingTests(unittest.TestCase):
    def test_the_mega_cd_is_the_experimental_tier_of_the_base_and_one_line_withdraws_it(self):
        self.assertIn('megacd', pp.EXPERIMENTAL_SHARED)
        self.assertIn('megacd', pp.SCHEMA3_ONLY)
        self.assertIs(knowledge.schema3_module('megacd'), k)
        with mock.patch.object(pp, 'SHARED_SYSTEMS', tuple(system for system in pp.SHARED_SYSTEMS if system != 'megacd')):
            self.assertIsNone(knowledge.schema3_module('megacd'))
            self.assertEqual(k.receive('0' * 64, 'missing.cue', None), (set(), {'shared': False}))

    def test_the_ceilings_are_the_profile_s(self):
        self.assertEqual(k.PATH_CAPS, {'megacd_main': 65536, 'megacd_sub': 65536})


if __name__ == '__main__':
    unittest.main()
