"""The shared 68000 piece of the arcade boards: what can be checked without a compiler and without the pinned engines.

The generator's equality with the CPS-1's, the vectors, the symbols and the order of several CPUs build C: `python -B tools/m68000_boards_selftest.py`."""
import importlib.util
from pathlib import Path
import re
import unittest

from retrorecomp import m68000_boards as boards

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('m68000_boards_selftest', ROOT / 'tools' / 'm68000_boards_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)

ROM = boards.CodeRegion('rom', 1, 0x1000, swept=True)
RAM = boards.CodeRegion('work', 2, 0x100, base=0x38000)


class DeclarationTests(unittest.TestCase):
    def test_a_right_declaration_is_accepted(self):
        self.assertEqual(len(boards.check((boards.BoardCpu(0, (ROM, RAM)), boards.BoardCpu(1, (ROM,))))), 2)

    def test_each_wrong_declaration_is_refused(self):
        cpu = boards.BoardCpu
        region = boards.CodeRegion
        for wrong in ((), (cpu(1, (ROM,)),), (cpu(0, (ROM,)), cpu(0, (ROM,))), tuple(cpu(i, (ROM,)) for i in range(5)), (cpu(0, ()),),
                      (cpu(0, (ROM, region('rom', 2, 2))),), (cpu(0, (ROM, region('other', 1, 2))),), (cpu(0, (region('rom', 0, 2),)),),
                      (cpu(0, (region('Rom', 1, 2),)),), (cpu(0, (region('rom', 1, 3),)),), (cpu(0, (region('rom', 1, 2, base=0x1000000),)),)):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                boards.check(wrong)


class ObservationTests(unittest.TestCase):
    def test_a_record_of_another_shape_is_dropped_and_the_rest_is_sorted_once(self):
        good = [{'offset': 8, 'words': '4e71'}, {'offset': 0, 'words': '4E714e75'}, {'offset': 8, 'words': '4e71'}]
        bad = [{}, {'offset': 1, 'words': '4e71'}, {'offset': '0', 'words': '4e71'}, {'offset': True, 'words': '4e71'}, {'offset': 0, 'words': '4e7'},
               {'offset': 0, 'words': 'zzzz'}, {'offset': 0x100, 'words': '4e71'}, {'offset': 0xfe, 'words': '4e714e71'}, {'offset': 0, 'words': '00' * 18}]
        self.assertEqual(boards.observed_windows(RAM, good + bad, 10), [(0, bytes.fromhex('4e714e75')), (8, bytes.fromhex('4e71'))])
        self.assertEqual(boards.observed_windows(RAM, None, 10), [])

    def test_the_bound_is_enforced(self):
        records = [{'offset': offset, 'words': '4e71'} for offset in range(0, 8, 2)]
        self.assertEqual(len(boards.observed_windows(RAM, records, 4)), 4)
        with self.assertRaises(ValueError):
            boards.observed_windows(RAM, records, 3)

    def test_what_the_decoder_gives_in_a_slot_is_moved_to_its_own_address(self):
        def decoded(words, target, has_target=1):
            return {'addr': 64, 'words': words, 'byte_length': 2, 'has_target': has_target, 'target_addr': target}
        for words, target, expected in (([0x6010], 64 + 0x12, 0x38010 + 0x12), ([0x51cf], 64 - 4, 0x38010 - 4), ([0x4eba], 64 + 8, 0x38010 + 8),
                                        ([0x4eb9], 0x1234, 0x1234)):        # an absolute call keeps its target
            placed = boards.placed(decoded(words, target), RAM, 0x10, b'\0\0')
            self.assertEqual((placed['addr'], placed['target_addr']), (0x38010, expected), hex(words[0]))
        self.assertIsNone(boards.placed(dict(decoded([0x4eb9], 0), byte_length=6), RAM, 0x10, b'\0\0\0\0'))      # cut by the observation
        self.assertIsNone(boards.placed(None, RAM, 0, b'\0\0'))

    def test_every_window_has_a_slot_of_its_own(self):
        image = boards.slot_image([(0, b'\x4e\x71'), (2, b'\x4e\x75' * 8)])
        self.assertEqual(len(image), 2 * boards.SLOT)
        self.assertEqual(image[:4], b'\x4e\x71\xff\xff')
        self.assertEqual(image[boards.SLOT:boards.SLOT + 2], b'\x4e\x75')


class TextTests(unittest.TestCase):
    def test_a_moved_musashi_is_refused(self):
        with self.assertRaises(ValueError):
            boards.adapt_musashi('m68kcpu.h', 'static inline void m68ki_stack_frame_3word(void)\n')
        with self.assertRaises(ValueError):
            boards.adapt_musashi('m68kops.c', 'static void m68k_op_stop(void)\n{\n}\n')
        self.assertEqual(boards.adapt_musashi('m68k.h', 'text'), 'text')

    def test_the_legal_words_come_from_the_entries_with_68000_clocks(self):
        def entry(name, mask, match, clocks):
            return f'{{{name}  , 0x{mask:04x}, 0x{match:04x}, {{ {clocks},   4,   2}}}},' + chr(10)
        table = ''.join(entry(f'm68k_op_x{n}', 0xfff8, 0x7000 + 8 * n, 4 if n else 0) for n in range(1600))
        special = ''.join(entry(name, 0xffff, 0x10 + n, 0) for n, name in enumerate(sorted(boards.DATA_CLOCKS)))
        words = boards.legal_words(table + special)
        self.assertNotIn(0x7000, words)
        self.assertTrue({0x7008, 0x700f} <= words)
        self.assertTrue({0x10, 0x11, 0x12} <= words)          # RESET, DIVU and DIVS of a register: their handlers charge every clock
        for moved in ('', table):
            with self.assertRaises(ValueError):
                boards.legal_words(moved)

    def test_the_cmake_text_compiles_every_instance_under_its_own_names(self):
        text = boards.cmake((boards.BoardCpu(0, (ROM,)), boards.BoardCpu(1, (ROM,), encrypted=True)))
        for index, encrypted in ((0, 0), (1, 1)):
            self.assertIn(f'add_library(m68000_cpu{index} STATIC', text)
            self.assertIn(f'RR_BD_INDEX={index} RR_BD_ENCRYPTED={encrypted}', text)
        self.assertEqual(text.count('-fno-common -include'), 2)
        self.assertEqual([text.count(f'target_link_libraries(m68000_cpu{index} PUBLIC m)') for index in (0, 1)], [1, 1])       # a Linux link failed without it

    def test_the_renamed_symbols_are_each_renamed_once(self):
        header = (ROOT / 'native/m68000_board_names.h').read_text(encoding='utf-8')
        names = re.findall(r'^#define (\w+) RR_BD\((\w+)\)$', header, re.M)
        self.assertTrue(all(a == b for a, b in names))
        self.assertEqual(len(names), len({a for a, _ in names}))
        self.assertTrue({'m68ki_cpu', 'm68ki_remaining_cycles', 'g_cpu', 'm68k_read_memory_16', 'm68k_read16'} <= {a for a, _ in names})

    def test_the_interpreted_instance_alone_compiles_no_step(self):
        text = boards.cmake((boards.BoardCpu(0, native=False),))
        self.assertIn('RR_BD_NATIVE=0', text)
        self.assertNotIn('cpu0/', text)
        self.assertIn('RR_BD_NEXT_PC=0', text)
        self.assertIn('RR_BD_NEXT_PC=1', boards.cmake((boards.BoardCpu(0, native=False, next_pc=True),)))

    def test_what_a_run_gathered_becomes_the_records_of_its_ram_regions(self):
        cpu = boards.BoardCpu(0, (ROM, RAM))
        document = {'rows': [{'region': 2, 'offset': 4, 'words': '4e71', 'times': 9}, {'region': 1, 'offset': 0, 'words': '4e71', 'times': 1},
                             {'region': 7, 'offset': 0, 'words': '4e71', 'times': 1}], 'not_kept': 0, 'nowhere': 0}
        self.assertEqual(boards.observed_rows(cpu, document), {'work': [{'offset': 4, 'words': '4e71'}]})
        self.assertEqual(boards.observed_rows(cpu, {}), {'work': []})

    def test_the_symbol_audit_sees_a_shared_name(self):
        good = [('T', 'rr_bd1_run'), ('B', 'rr_bd1_g_cpu'), ('U', 'memcpy'), ('U', 'rr_bd1_bus_read8'), ('t', 'anything_local'), ('R', '.refptr.rr_bd1_m68ki_cpu')]
        self.assertEqual(selftest.audit(good, 1), [])
        for symbol in (('T', 'm68k_execute'), ('B', 'g_cpu'), ('U', 'm68k_read_memory_16'), ('U', 'rr_bd0_bus_read8'), ('C', 'shared'), ('R', '.refptr.m68ki_cpu')):
            self.assertEqual(len(selftest.audit(good + [symbol], 1)), 1, symbol)


class OrderProgramTests(unittest.TestCase):
    """The authored programs of the order check are reproducible and what they are meant to be."""
    @classmethod
    def setUpClass(cls):
        cls.roms, cls.starts = selftest.order_programs()

    def test_they_are_reproducible(self):
        self.assertEqual(selftest.order_programs(), (self.roms, self.starts))
        self.assertEqual(len(self.roms), selftest.CPUS)
        self.assertEqual(len(self.starts), selftest.CASES + 3)

    def test_the_encrypted_cpu_stores_its_words_under_the_key_of_their_state(self):
        base = selftest.CASE_BASE
        state0 = selftest.decrypted(self.roms[2], 0)
        self.assertEqual(state0[base:base + 2], b'\x41\xf9')
        handler = selftest.HANDLERS
        self.assertEqual(selftest.decrypted(self.roms[2], 2)[handler:handler + 2], b'\x52\x79')
        self.assertNotEqual(self.roms[2][handler:handler + 2], b'\x52\x79')


if __name__ == '__main__':
    unittest.main()
