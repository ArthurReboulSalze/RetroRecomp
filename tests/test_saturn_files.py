"""Where a Saturn disc's program files run, on authored files: no game byte is in this repository."""
from __future__ import annotations

import random
import shutil
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from retrorecomp import saturn, saturn_conversion, saturn_disc, saturn_files, saturn_title
from tests.test_saturn_disc import header, write_disc

FUNCTIONS = 16


def program(base: int, seed: int, functions: int = FUNCTIONS) -> bytes:
    """An authored SH-2 file linked at `base`: each function saves pr, calls the next one by absolute address and returns; filler
    instructions (add #imm,rn) make each file's code its own."""
    rng = random.Random(seed)
    sizes = [rng.randrange(4, 24) * 2 for _ in range(functions)]
    starts, at = [], 0
    for size in sizes:
        starts.append(at)
        at += (2 + size // 2 * 2 // 2 + 8 + 4) * 2
        at = (at + 3) & ~3
    out = bytearray(at)
    for index, start in enumerate(starts):
        words = [0x4F22] + [0x7000 | rng.randrange(16) << 8 | rng.randrange(256) for _ in range(sizes[index] // 2)]
        load = start + len(words) * 2
        tail = load + 14                                                    # load, jsr, nop, lds.l, rts, nop, then the aligned literal
        literal = (tail + 3) & ~3
        words += [0xD100 | (literal - ((load + 4) & ~3)) // 4, 0x410B, 0x0009, 0x4F26, 0x000B, 0x0009]
        code = b''.join(word.to_bytes(2, 'big') for word in words)
        out[start:start + len(code)] = code
        out[literal:literal + 4] = (base + starts[(index + 1) % functions]).to_bytes(4, 'big')
    return bytes(out)


def executed(base: int, data: bytes) -> list[list[str]]:
    return [[f'{base + at:08x}', f'{int.from_bytes(data[at:at + 2], "big"):04x}'] for at in range(0, len(data) & ~1, 2)]


def hand_starts(seed: int, functions: int) -> list[int]:
    rng, at, starts = random.Random(seed), 0, []
    for _ in range(functions):
        starts.append(at)
        at += rng.randrange(3, 30) * 4 + 16
    return starts


def by_hand(base: int, seed: int, functions: int = 24, beside: list[int] = ()) -> bytes:
    """An authored file without prologues: filler, one call of the file's next function (and one of `beside`), a return, then the two constants."""
    starts, rng = hand_starts(seed, functions), random.Random(seed + 1)
    out = bytearray(starts[-1] + 120 + 16)
    for index, start in enumerate(starts):
        end = starts[index + 1] if index + 1 < functions else len(out)
        words = [0x7000 | rng.randrange(1, 16) << 8 | rng.randrange(1, 256) for _ in range((end - start) // 2)]
        pool, last = end - 8, (end - start) // 2 - 4
        for slot in range(2):                                               # mov.l @(d,pc),r1 ; jsr @r1
            at = start + (last - 6 + 2 * slot) * 2
            words[last - 6 + 2 * slot:last - 4 + 2 * slot] = [0xD100 | (pool + 4 * slot - (at + 4 & ~3)) // 4, 0x410B]
        words[last - 2:last] = [0x000B, 0x0009]
        out[start:end - 8] = b''.join(word.to_bytes(2, 'big') for word in words[:last])
        out[pool:pool + 4] = (base + starts[(index + 1) % functions]).to_bytes(4, 'big')
        out[pool + 4:pool + 8] = (rng.choice(beside) if beside else base + starts[(index + 5) % functions]).to_bytes(4, 'big')
    return bytes(out)


class PlacementTests(unittest.TestCase):
    def test_a_file_never_loaded_is_placed_where_its_own_calls_lead(self):
        data = program(0x06060000, 1)
        self.assertEqual(saturn_files.link_base(data)[0], 0x06060000)
        self.assertIsNone(saturn_files.link_base(random.Random(5).randbytes(0x8000)))      # no program: no address
        self.assertIsNone(saturn_files.link_base(bytes(0x8000)))

    def test_a_program_written_by_hand_is_placed_by_the_ends_of_its_functions(self):
        """No register saved at a start, and the constants of each function kept after it: what follows them is the next start (Sonic Jam)."""
        data = by_hand(0x06038000, 7)
        self.assertEqual(saturn_files._prologues(data), set())
        self.assertEqual(saturn_files.link_base(data)[0], 0x06038000)

    def test_a_piece_that_mostly_calls_the_program_beside_it_goes_by_its_own_calls(self):
        """A zone's code calls the game's main program more than itself: the address where the greatest part of the calls inside agree wins."""
        main, piece = by_hand(0x06038000, 8, 60), by_hand(0x060BB000, 9, 12, beside=[0x06038000 + at for at in hand_starts(8, 60)])
        found = saturn_files.find(None, {'MAIN': main, 'ZONE': piece})
        self.assertEqual([(item.name, item.base) for item in found], [('MAIN', 0x06038000), ('ZONE', 0x060BB000)])

    def test_a_small_piece_needs_a_place_another_file_proved(self):
        small = program(0x06060000, 2, functions=5)
        self.assertIsNone(saturn_files.link_base(small))
        found = saturn_files.find(None, {'BIG': program(0x06060000, 3), 'SMALL': small, 'NOISE': random.Random(6).randbytes(0x4000)})
        self.assertEqual([(item.name, item.base, item.kind) for item in found], [('BIG', 0x06060000, 'linked'), ('SMALL', 0x06060000, 'linked')])

    def test_a_file_the_run_executed_is_placed_where_it_ran(self):
        data, other = program(0x06080000, 4), program(0x06080000, 5)
        evidence = {'ram_words': executed(0x06070000, data)}                # loaded elsewhere than it was linked: what ran decides
        found = saturn_files.find(evidence, {'A': data, 'B': other})
        self.assertEqual([(item.name, item.base, item.kind) for item in found], [('A', 0x06070000, 'seen'), ('B', 0x06080000, 'linked')])

    def test_two_pieces_at_one_place_are_both_kept_and_a_partial_copy_is_not(self):
        one, two = program(0x06060000, 7), program(0x06060000, 8)
        rows = executed(0x06060000, one) + executed(0x06060000, two)
        self.assertEqual({item.name for item in saturn_files.place(saturn_files.executed_words({'ram_words': rows}), {'ONE': one, 'TWO': two})},
                         {'ONE', 'TWO'})
        half = len(one) // 4 & ~1
        mixed = one[:half] + random.Random(9).randbytes(len(one) - half)
        self.assertEqual(saturn_files.place(saturn_files.executed_words({'ram_words': executed(0x06060000, mixed)}), {'ONE': one}), [])

    def test_the_entries_are_the_places_the_program_calls_or_points_to(self):
        data = program(0x06060000, 10)
        starts = sorted(address for address in saturn_files.absolute_calls(data))
        self.assertEqual(saturn_files.entries([(0x06060000, data)])[0], starts)
        caller = b'\x06\x06\x00\x00' + bytes(12)                              # a table in another file points to its first function
        only = program(0x06060000, 10)[:0x10] + bytes(0x100)                  # the function alone, its calls cut off
        self.assertEqual(saturn_files.entries([(0x06004000, caller), (0x06060000, only)])[1], [0x06060000])

    def test_files_that_take_turns_at_one_place_name_only_usual_prologues_in_each_other(self):
        """They are never in memory together: what a word of one says about the other is a guess (Clockwork Knight 2 has a hundred at one place)."""
        one, two, beside = by_hand(0x06060000, 11), by_hand(0x06060000, 12), by_hand(0x06080000, 13)
        inside = 0x06060000 + hand_starts(12, 24)[7]
        pointer = inside.to_bytes(4, 'big')
        alone = saturn_files.entries([(0x06060000, two[:16] + two[16:]), (0x06080000, beside + bytes(-len(beside) % 4))])[0]
        over = saturn_files.entries([(0x06060000, two), (0x06060000, one + bytes(-len(one) % 4) + pointer)])[0]
        near = saturn_files.entries([(0x06060000, two), (0x06080000, beside + bytes(-len(beside) % 4) + pointer)])[0]
        self.assertEqual(over, alone)
        self.assertEqual(set(near), set(alone) | {inside})

    def test_a_file_with_too_many_places_keeps_the_sure_ones_and_says_so(self):
        code, starts = by_hand(0x06060000, 14, 40), hand_starts(14, 40)
        table = b''.join((0x06060000 + at).to_bytes(4, 'big') for at in starts)
        every = saturn_files.entries([(0x06060000, code), (0x06090000, table)])[0]
        left_out = {}
        with mock.patch.object(saturn_files, 'MOST_ENTRIES', 5):
            kept = saturn_files.entries([(0x06060000, code), (0x06090000, table)], left_out)[0]
        self.assertEqual((len(kept), left_out), (5, {0: len(every) - 5}))
        self.assertTrue(set(kept) <= set(every))

    def test_a_file_made_of_calls_lets_a_part_of_them_vote(self):
        """One megabyte of calls took hours: every call was tried with every function start."""
        data = by_hand(0x06038000, 15, 60)
        every = saturn_files._voters(data)
        self.assertEqual(len(every), 60)
        with mock.patch.object(saturn_files, 'MOST_CALLS', 25):
            some = saturn_files._voters(data)
            self.assertEqual(saturn_files.link_base(data)[0], 0x06038000)
        self.assertTrue(20 <= len(some) <= 25 and set(some) < set(every) and max(some) > every[50])

    def test_what_was_said_of_a_file_is_kept_by_its_name_for_the_next_pass(self):
        files, answers = {'A': program(0x06060000, 1), 'B': program(0x06080000, 5)}, {}
        first = saturn_files.find(None, files, answers)
        with mock.patch.object(saturn_files, 'link_base', side_effect=AssertionError('asked again')):
            self.assertEqual(saturn_files.find(None, files, answers), first)
        self.assertFalse(any(isinstance(part, bytes) for key in answers for part in key))

    def test_a_table_leads_to_functions_without_a_prologue_and_is_none_itself(self):
        code = by_hand(0x06060000, 10)
        starts = hand_starts(10, 24)
        table = b''.join((0x06060000 + at).to_bytes(4, 'big') for at in (starts[3], starts[9], starts[3] + 2, len(code)))
        found = saturn_files.entries([(0x06060000, code + table)])[0]
        self.assertIn(0x06060000 + starts[9], found)
        self.assertNotIn(0x06060000 + starts[3] + 2, found)
        self.assertNotIn(0x06060000 + len(code), found)                     # the table's own place, right after the last function

    def test_a_variable_of_the_first_file_is_not_taken_for_a_function(self):
        """A variable right after a function, whose address the code loads: the game's first write there dropped the file's native code (Sonic R,
        Virtua Fighter Remix). The same file met elsewhere on a disc keeps the wide search (Sonic Jam)."""
        base = 0x06004000
        first = bytes.fromhex('d1016011' '000b0009' '0600400c' '00010000')     # mov.l =variable,r1 ; mov.w @r1,r0 ; rts ; nop ; its address ; the variable
        header = SimpleNamespace(first_read_address=base)
        item = SimpleNamespace(identity=SimpleNamespace(header=header, first_file=None))
        with tempfile.TemporaryDirectory() as folder:
            _, named = saturn_conversion.program_files(item, Path(folder), {'files': {}, 'first': first})
        self.assertEqual(named, [[]])
        self.assertEqual(saturn_files.entries([(base, first)])[0], [base + 12])

    def test_a_function_that_saves_r8_first_is_one_the_program_points_to(self):
        # Power Slave's compiler saves r8 first where another saves r14: a pot's explosion was called through a pointer to such a function.
        code = bytes.fromhex('000b0009' '2f862f962fa62fb62fc62fd64f22' '6a53000b0009')
        table = b'\x06\x06\x00\x04' + b'\x06\x06\x00\x08' + b'\x06\x06\x00\x10'      # the function, then two places inside its saves
        self.assertEqual(saturn_files.entries([(0x06004000, table), (0x06060000, code)])[1], [0x06060004])


class TitleTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix='saturn-files-'))
        self.addCleanup(shutil.rmtree, self.root, ignore_errors=True)
        self.path = write_disc(self.root, 'disc', header())

    def test_the_tree_is_walked(self):
        disc = saturn_disc.open_disc(self.path)
        self.addCleanup(disc.close)
        files = saturn_files.walk(disc)
        self.assertIn(saturn_disc.first_file(disc), files)
        self.assertEqual(len(saturn_files.read(disc, files[0])), files[0].size)

    def test_a_placed_file_is_a_module_before_the_ram_images_with_its_own_entries(self):
        identity = saturn.read_input(self.path).identity
        data = program(0x06060000, 11)
        placement = saturn_files.Placement('DATA/STAGE 1.BIN;1', 0x06060000, data, 'linked', 16)
        modules = saturn_title.modules(identity, [0x06060010], files=[placement], entries=[[identity.header.first_read_address], [0x06060000]])
        symbols = [module['symbol'] for module in modules]
        symbol = saturn_title.file_symbol(placement)
        self.assertRegex(symbol, r'^file_06060000_data_stage_1_bin_[0-9a-f]{8}$')
        self.assertLess(symbols.index(symbol), symbols.index('game_high'))
        by_name = {module['symbol']: module for module in modules}
        self.assertEqual(by_name[symbol], {'symbol': symbol, 'source': 'file', 'base': 0x06060000, 'size': len(data), 'cut': True,
                                           'roots': [0x06060000]})
        self.assertEqual(by_name['game_high']['roots'], [0x06060010])
        self.assertEqual(by_name['game_first_read']['roots'], [identity.header.first_read_address])


if __name__ == '__main__':
    unittest.main()
