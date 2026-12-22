"""The generator of the 1541 drive's 6502: what it writes, what it leaves to Peddle, and that a run can stop before any cycle. No compiler, no ROM.

That the code is right is proved by tools/c64_cpu_selftest.py (its whole state against Peddle's at random stops, with IRQ, NMI and the SO pin at random)."""
import re
import unittest

from retrorecomp import c64_conversion, c64_core, c64_cpu_forms as cpu, c64_drive_forms as drive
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
    RESULT = {'drive_rom_native': 900, 'drive_rom_unlisted': 10, 'drive_observed': 50, 'drive_swept': 20, 'drive_reused': 5, 'drive_ram_unlisted': 10,
              'drive_entries': 7, 'drive_interpreted': 5}

    def test_what_the_table_does_not_know_is_never_native(self):
        row = c64_conversion.drive_counts(self.RESULT)
        self.assertEqual((row['sub_native_entries'], row['sub_interpreted_opcodes']), (970, 5))
        self.assertEqual((row['drive_ram_native'], row['drive_unlisted'], row['drive_native_reused']), (70, 20, 5))
        self.assertEqual(row['drive_native_percent'], 97.0)
        self.assertEqual(c64_conversion.drive_counts(dict.fromkeys(self.RESULT, 0))['drive_native_percent'], 0.0)

    def test_the_drive_is_a_processor_of_the_machine_and_the_reference_is_peddles(self):
        self.assertEqual([(unit.arch, unit.role) for unit in get_profile('c64').cpus], [('6502', 'main'), ('6502', 'sub')])
        self.assertEqual(c64_conversion.PEDDLE, ('--peddle-cpu', '--peddle-drive'))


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
