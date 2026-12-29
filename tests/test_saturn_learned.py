"""The sound and DSP programs of a Saturn preparation run (`retrorecomp.saturn_learned`), with authored memory images."""
import shutil
import tempfile
import unittest
from pathlib import Path

from retrorecomp import saturn_engine
from retrorecomp.saturn_learned import learned_programs

SOUND_RAM_BYTES = 0x80000


def image(stack: int, start: int, head: bytes = b'', tail: bytes = b'') -> bytes:
    ram = bytearray(SOUND_RAM_BYTES)
    ram[0:8] = stack.to_bytes(4, 'big') + start.to_bytes(4, 'big')
    ram[0x1000:0x1000 + len(head)] = head
    ram[0x2000:0x2000 + len(tail)] = tail
    return bytes(ram)


class LearnedTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp(prefix='saturn-learned-'))
        self.addCleanup(shutil.rmtree, self.folder, ignore_errors=True)

    def test_each_driver_gives_its_span_and_the_end_replaces_the_one_it_holds(self):
        demo, race, late = image(0xA000, 0x1000, b'demo'), image(0xA000, 0x1000, b'race'), image(0xA000, 0x1000, b'race', b'more')
        (self.folder / 'learned-sound-00.ram').write_bytes(demo)
        (self.folder / 'learned-sound-01.ram').write_bytes(race)
        spans, scsp, scu = learned_programs(self.folder, late)
        self.assertEqual(spans, [(0x1000, demo[0x1000:0xA000]), (0x1000, late[0x1000:0xA000])])
        self.assertEqual((scsp, scu), ([], []))

    def test_a_driver_may_start_inside_the_vector_table(self):
        ram = bytearray(image(0x4000, 0x120))
        ram[0x120:0x124] = b'code'
        self.assertEqual(learned_programs(self.folder, bytes(ram))[0], [(0x120, bytes(ram[0x120:0x4000]))])

    def test_vectors_that_are_no_driver_give_no_span(self):
        for stack, start in ((0xA000, 0x1001), (0x1000, 0x1000), (0x90000, 0x1000), (0xA000, 0x40)):
            self.assertEqual(learned_programs(self.folder, image(stack, start, b'code'))[0], [], (hex(stack), hex(start)))
        self.assertEqual(learned_programs(self.folder, image(0xA000, 0x1000))[0], [])      # an empty memory
        self.assertEqual(learned_programs(self.folder, b'')[0], [])

    def test_a_driver_with_its_stack_at_the_end_of_the_memory_keeps_its_first_64_kib(self):
        idle = image(0x7FFFC, 0x1000, bytes.fromhex('4e7160fc'))       # NOP, then a jump to itself: a game that plays its sounds from the SH-2
        self.assertEqual(learned_programs(self.folder, idle)[0], [(0x1000, idle[0x1000:0x11000])])
        whole = image(0x41000, 0x1000, b'code')
        self.assertEqual(learned_programs(self.folder, whole)[0], [(0x1000, whole[0x1000:0x41000])])

    def test_the_dsp_programs_are_listed_in_the_order_they_were_met(self):
        for name in ('learned-scsp-01.dsp', 'learned-scsp-00.dsp', 'learned-scu-00.dsp'):
            (self.folder / name).write_bytes(b'x')
        _, scsp, scu = learned_programs(self.folder, b'')
        self.assertEqual([path.name for path in scsp], ['learned-scsp-00.dsp', 'learned-scsp-01.dsp'])
        self.assertEqual([path.name for path in scu], ['learned-scu-00.dsp'])

    def test_the_title_build_carries_the_function_and_the_option(self):
        texts = [new for name, pairs in saturn_engine.ADAPTATIONS if name == 'tools/build_title.py' for _, new in pairs]
        self.assertEqual(sum('from retrorecomp.saturn_learned import learned_programs' in text for text in texts), 1)
        self.assertEqual(sum("'--learn-programs'" in text for text in texts), 1)


if __name__ == '__main__':
    unittest.main()
