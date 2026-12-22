"""The generator of the 6510's instructions (stage 1d): what it writes and what it leaves to Peddle. No compiler, no ROM.

That the code is right is proved by tools/c64_cpu_selftest.py (against Peddle, with RDY, IRQ and NMI at random) and, outside the repository, against the published
SingleStepTests vectors and an independent core; this page pins what the generator promises, so that a change of it is a decision.
"""
import re
import unittest
from pathlib import Path

from retrorecomp import c64_core, c64_cpu_forms as forms, c64_shapes as shapes

# What stays Peddle's: the twelve JAMs, and the unstable opcodes (ANE, LXA, SHA, SHX, SHY, TAS).
LEFT_TO_PEDDLE = {0x02, 0x12, 0x22, 0x32, 0x42, 0x52, 0x62, 0x72, 0x92, 0xB2, 0xD2, 0xF2, 0x8B, 0xAB, 0x93, 0x9F, 0x9B, 0x9C, 0x9E}


class Generated(unittest.TestCase):
    def test_which_opcodes_it_writes(self):
        self.assertEqual(set(forms.NOT_GENERATED), LEFT_TO_PEDDLE)
        self.assertEqual(len(forms.OPCODES), 256 - len(LEFT_TO_PEDDLE))
        text = forms.generate(True)
        written = {int(code, 16) for code in re.findall(r'case 0x([0-9A-F]{2}): \{', text)}
        self.assertEqual(written, set(forms.OPCODES))

    def test_it_is_the_same_text_every_time(self):
        self.assertEqual(forms.generate(True), forms.generate(True))
        self.assertEqual(forms.source(), forms.source())

    def test_peddles_own_cycles_differ_from_the_hardwares_only_where_declared(self):
        peddle, hardware = forms.generate(True).splitlines(), forms.generate(False).splitlines()
        self.assertEqual(len(forms.PEDDLE_DIFFERENCES), 1)
        changed = {line.strip() for line in peddle if line not in hardware} | {line.strip() for line in hardware if line not in peddle}
        self.assertTrue(all('r.sp' in line or 'idle' in line for line in changed), changed)       # PLA's third cycle, nothing else
        self.assertIn('PLA', forms.PEDDLE_DIFFERENCES[0])

    def test_every_instruction_polls_where_peddle_polls(self):
        text = forms.generate(True)
        sections = re.split(r'\n    case 0x', text)[1:]
        for section in sections:
            code = section[:2]
            name = section.split('//', 1)[1].split('\n', 1)[0].strip()
            if name.startswith('SEI'):
                self.assertIn('poll_irq', section)
                self.assertIn('poll_nmi', section)
            elif name.startswith('CLI') or name.startswith('PLP'):
                self.assertTrue('b.poll();' in section or 'read_poll' in section, name)
            else:
                self.assertIn('b.poll', section, f'{code} {name} never polls the interrupt lines')

    def test_the_machine_side_keeps_to_peddles_rules(self):
        machine = forms.MACHINE
        self.assertIn('cpu.doNmi || cpu.doIrq || cpu.flags || flags', machine)     # a pending interrupt, a breakpoint, a flag of the run loop: Peddle's
        self.assertIn('Peddle::actionFunc[op]', machine)                            # what it does not write goes on to Peddle, counted apart
        self.assertIn('held', machine)                                              # no StateChangeException leaves in the middle of an instruction

    def test_no_game_byte_and_no_other_machine_in_the_source(self):
        text = forms.source().lower()
        for word in ('amiga', 'atari', 'sid ', 'rom bytes'):
            self.assertNotIn(word, text)
        self.assertLess(len(forms.source()), 200_000)

    def test_the_staged_core_gets_it_and_its_digest_follows_it(self):
        self.assertIn("files['rr_native/RRNative.inc']", Path(c64_core.__file__).read_text(encoding='utf-8'))
        digest = c64_core.adaptation_digest()
        original = forms.generate
        try:
            forms.generate = lambda peddle=True: original(peddle) + '// changed\n'
            self.assertNotEqual(c64_core.adaptation_digest(), digest)
        finally:
            forms.generate = original
        self.assertEqual(c64_core.adaptation_digest(), digest)


class Shapes(unittest.TestCase):
    def test_lengths_and_flows_follow_the_generator(self):
        for op, (name, mode) in forms.OPCODES.items():
            length, flow = shapes.length_and_flow(op)
            self.assertIn(length, (1, 2, 3), hex(op))
            if mode == 'rel':
                self.assertEqual((length, flow), (2, 1))
        self.assertEqual(shapes.length_and_flow(0x4C), (3, 2))        # JMP absolute
        self.assertEqual(shapes.length_and_flow(0x20), (3, 3))        # JSR
        self.assertEqual(shapes.length_and_flow(0x60)[1], 4)          # RTS ends a walk
        self.assertEqual(shapes.length_and_flow(0x00), (2, 4))        # BRK is generated and ends a walk through memory (the walk never marks one: zeroed memory is full of it)

    def test_the_header_is_the_same_text_every_time_and_carries_the_tables(self):
        text = shapes.header_text()
        self.assertEqual(text, shapes.header_text())
        self.assertIn('GENERATED[256]', text)
        self.assertNotIn('@', text)

    def test_a_table_file_is_read_back_and_a_bad_one_refused(self):
        records = [(0xC0, 0, 0x00, 0xA9, 0), (0xC0, 0, 0x02, 0x8D, 1), (0xC1, 1, 0x00, 0x60, 0)]
        data = shapes.HEADER.pack(shapes.MAGIC, len(records), 3) + b''.join(shapes.RECORD.pack(*record) for record in records)
        self.assertEqual(shapes.summary(data), {'entries': 3, 'observed': 2, 'swept': 1, 'pages': 2, 'generations': 2, 'dropped': 3})
        for bad in (data[:-1], b'XXXXXXXX' + data[8:], b''):
            with self.assertRaises(ValueError):
                shapes.summary(bad)

    def test_the_file_holds_the_two_tables_one_after_the_other(self):
        first = shapes.HEADER.pack(shapes.MAGIC, 1, 0) + shapes.RECORD.pack(0xC0, 0, 0, 0xA9, 0)
        second = shapes.HEADER.pack(shapes.MAGIC, 0, 0)
        self.assertEqual(shapes.split(first + second), (first, second))
        for bad in (first[:-1], b''):
            with self.assertRaises(ValueError):
                shapes.split(bad)
        with self.assertRaises(ValueError):
            shapes.summary(shapes.split(first)[1])            # the drive's table is missing

    def test_what_the_report_may_not_claim_is_written_in_it(self):
        text = ' '.join(shapes.MEANS)
        for word in ('native_observed', 'native_swept', 'native_reused', 'KERNAL', 'taught nothing', 'Peddle', 'drive_unlisted', 'not for each address'):
            self.assertIn(word, text)


if __name__ == '__main__':
    unittest.main()
