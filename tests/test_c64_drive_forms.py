"""The generator of the 1541 drive's 6502: what it writes, what it leaves to Peddle, and that a run can stop before any cycle. No compiler, no ROM.

That the code is right is proved by tools/c64_cpu_selftest.py (its whole state against Peddle's at random stops, with IRQ, NMI and the SO pin at random)."""
import re
import unittest

from retrorecomp import c64_conversion, c64_core, c64_cpu_forms as cpu, c64_drive_forms as drive, compiled_games, report_schema
from retrorecomp.core import ConversionError
from retrorecomp.paths import ROOT
from retrorecomp.systems import get_profile


class Generated(unittest.TestCase):
    def test_it_writes_the_same_opcodes_as_the_6510s(self):
        table = re.search(r'GENERATED\[256\] = \{(.*?)\}', drive.generate(), re.S).group(1)
        flags = [int(value) for value in re.findall(r'\d+', table)]
        self.assertEqual([op for op, flag in enumerate(flags) if flag], sorted(cpu.OPCODES))
        self.assertEqual(len(flags) - sum(flags), len(cpu.NOT_GENERATED))

    def test_it_is_the_same_text_every_time_and_the_digest_of_the_core_follows_it(self):
        self.assertEqual(drive.source(), drive.source())
        digest, original = c64_core.adaptation_digest(), drive.generate
        try:
            drive.generate = lambda: original() + '// changed\n'
            self.assertNotEqual(c64_core.adaptation_digest(), digest)
        finally:
            drive.generate = original
        self.assertEqual(c64_core.adaptation_digest(), digest)

    def test_every_cycle_can_stop_and_say_where(self):
        """A stop always names the step to go on from; the one that names none is Peddle's own loop, which keeps it."""
        text = drive.generate()
        self.assertGreater(text.count('m.open()'), 500)
        self.assertEqual(text.count('m.open()') - 1, len(re.findall(r'if \(!m\.open\(\)\) \{ next = \w+; return; \}', text)))

    def test_no_other_machine_in_the_source(self):
        text = drive.source().lower()
        for word in ('amiga', 'atari', 'sid '):
            self.assertNotIn(word, text)


class Counted(unittest.TestCase):
    DRIVE = {'drive_rom_native': 900, 'drive_rom_unlisted': 10, 'drive_observed': 50, 'drive_swept': 20, 'drive_reused': 5, 'drive_ram_unlisted': 10,
             'drive_entries': 7, 'drive_interpreted': 5}
    MAIN = {'native_observed': 1000, 'native_swept': 24, 'native_reused': 3, 'fast_interpreted': 4, 'interpreted': 2, 'rom_native': 600, 'rom_interpreted': 8,
            'native_entries': 30, 'peddle_entries': 0, 'peddle_flagged': 0, 'peddle_opcodes': '02:2'}
    WHOLE = {**MAIN, **DRIVE, 'jams': 2, 'drive_jams': 0}

    def common(self, result):
        """The two processors of the common report, as every reader of a report gets them."""
        shape = report_schema._shape_of(get_profile('c64'))
        row = {'route': 'explore', 'frames': 100, **c64_conversion.route_counts({**self.WHOLE, **result}, False)}
        return {cpu['id']: cpu for cpu in report_schema._cpus(shape, {}, [row])}, row

    def test_the_drives_share_is_the_games_code_and_its_dos_rom_is_apart(self):
        row = c64_conversion.drive_counts(self.DRIVE)
        self.assertEqual((row['sub_native_entries'], row['drive_game_instructions'], row['drive_native_percent']), (70, 90, 77.78))
        self.assertEqual((row['drive_rom_native'], row['drive_rom_unlisted']), (900, 10))
        # The ROM moves no figure of the game's own code.
        self.assertEqual({**row, 'drive_rom_native': 0, 'drive_rom_unlisted': 0}, c64_conversion.drive_counts({**self.DRIVE, 'drive_rom_native': 0, 'drive_rom_unlisted': 0}))
        self.assertIn('77.78 % of the 90 instructions of the code the game sends it', c64_conversion.drive_text(row))

    def test_a_game_that_sends_no_code_to_the_drive_has_no_share(self):
        row = c64_conversion.drive_counts({**dict.fromkeys(self.DRIVE, 0), 'drive_rom_native': 900})
        self.assertEqual((row['sub_native_entries'], row['sub_interpreted_opcodes'], row['drive_native_percent']), (0, 0, None))
        text = c64_conversion.drive_text(row)
        self.assertIn('no code of its own', text)
        self.assertNotIn('%', text)

    def test_what_the_table_does_not_know_is_fallback_in_the_common_report(self):
        cpus, row = self.common({})
        self.assertEqual([(s['native'], s['interpreted']) for s in cpus['sub']['scenarios']], [(70, 20)])
        self.assertEqual([(s['native'], s['interpreted']) for s in cpus['main']['scenarios']], [(1024, 9)])
        self.assertTrue(cpus['main']['fallback_present'] and cpus['sub']['fallback_present'])
        clean = dict.fromkeys(('native_reused', 'fast_interpreted', 'interpreted', 'drive_reused', 'drive_ram_unlisted', 'drive_interpreted'), 0)
        cpus, row = self.common(clean)
        self.assertFalse(cpus['main']['fallback_present'] or cpus['sub']['fallback_present'])
        self.assertEqual(compiled_games.report_fallbacks({'final_checks': [row]}), (False, False))
        for name in clean:                                   # one instruction of any of them, on either processor, is enough
            cpus, row = self.common({**clean, name: 1})
            self.assertTrue(cpus['sub' if name.startswith('drive') else 'main']['fallback_present'], name)
            self.assertEqual(compiled_games.report_fallbacks({'final_checks': [row]}), (True, False), name)

    def test_no_share_is_rounded_up_to_all(self):
        """Hudson Hawk, 22 December 2026: 304 instructions out of 25 million read « 100.0 % » and « 0.0 % »."""
        row = c64_conversion.route_counts({**self.WHOLE, 'native_observed': 25334505, 'native_swept': 0, 'native_reused': 0, 'fast_interpreted': 304, 'interpreted': 0}, False)
        self.assertEqual((row['native_percent'], row['interpreter_percent'], row['main_interpreted_opcodes']), (99.99, 0.0012, 304))
        self.assertEqual(c64_conversion.native_share(5, 5), 100.0)

    def test_the_counters_must_add_up_to_what_the_reference_ran(self):
        reference = {'interpreted': 1671, 'drive_interpreted': 1007, 'jams': 2, 'drive_jams': 0}
        c64_conversion.require_whole_counts('main', self.WHOLE, reference)
        for name in (*c64_conversion.MAIN_COUNTERS, *c64_conversion.DRIVE_COUNTERS, 'jams', 'drive_jams'):
            with self.assertRaisesRegex(ConversionError, 'the reference ran', msg=name):
                c64_conversion.require_whole_counts('main', {**self.WHOLE, name: self.WHOLE[name] + 1}, reference)

    def test_the_drive_is_a_processor_of_the_machine_and_the_reference_is_peddles(self):
        self.assertEqual([(unit.arch, unit.role) for unit in get_profile('c64').cpus], [('6502', 'main'), ('6502', 'sub')])
        self.assertEqual(c64_conversion.PEDDLE, ('--peddle-cpu', '--peddle-drive'))


class TwoProcessors(unittest.TestCase):
    """The authored programs and the wrong versions of tools/c64_core/bus_test.py; tools/c64_cpu_selftest.py runs them."""

    def test_the_programs_fill_their_places_and_are_the_same_twice(self):
        from tools.c64_core import bus_test
        self.assertEqual((len(bus_test.kernal()), len(bus_test.dos(0)), len(bus_test.dos(1))), (0x2000, 0x4000, 0x4000))
        self.assertEqual((bus_test.kernal(), bus_test.dos(1)), (bus_test.kernal(), bus_test.dos(1)))
        self.assertNotEqual(bus_test.dos(0), bus_test.dos(1))

    def test_every_wrong_version_still_finds_what_it_changes(self):
        from tools.c64_core import bus_test
        texts = {bus_test.DRIVE_INC: drive.source(), bus_test.SESSION: (ROOT / 'native/c64_machine/c64_session.cpp').read_text(encoding='utf-8')}
        for name, where, old, new in bus_test.WRONG:
            if where in texts:
                self.assertEqual(texts[where].count(old), 1, name)
                self.assertNotEqual(old, new)
            else:                                                   # in a file of the core: an edit of ours brings a part of it
                self.assertTrue(any(edit[0] == where and ('rrDriveSync' in edit[2] if 'rrDriveSync' in old else old in edit[2]) for edit in c64_core.EDITS), name)


class AuthoredLoader(unittest.TestCase):
    def test_the_program_is_made_the_same_twice(self):
        from tools.c64_core import fast_loader
        data = fast_loader.program()
        self.assertEqual(data, fast_loader.program())
        self.assertEqual(data[:2], b'\x01\x08')
        self.assertLess(len(data), 2048)
        self.assertLessEqual(len(fast_loader.drive_code()), 224)


if __name__ == '__main__':
    unittest.main()
