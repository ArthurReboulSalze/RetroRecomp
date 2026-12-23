from io import BytesIO
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zipfile import ZipFile

from PIL import Image

from retrorecomp.artwork import prepare_icon
from retrorecomp.batch import identify
from retrorecomp.core import ROOT, patched_generator_source, read_game_gear_rom, read_rom
from retrorecomp.sega8_conversion import prepare_runtime
from retrorecomp.systems import profile_for_path


def cartridge(region=7):
    data = bytearray(32768)
    data[0x7ff0:0x7ff8] = b'TMR SEGA'
    data[0x7fff] = region << 4
    return bytes(data)


class GameGearTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)

    def test_single_rom_zip_is_identified_without_extraction(self):
        source = self.root / 'Sample (Europe).zip'
        with ZipFile(source, 'w') as archive:
            archive.writestr('inside/Sample.gg', cartridge())
        before = source.read_bytes()
        self.assertEqual(profile_for_path(source).id, 'gg')
        rom = read_game_gear_rom(source)
        self.assertEqual((rom.system_id, rom.region), ('gg', 7))
        self.assertEqual(identify(source).system, 'gg')
        self.assertEqual(source.read_bytes(), before)
        self.assertEqual(list(self.root.iterdir()), [source])

    def test_a_gg_file_is_a_game_gear_game_on_every_road_unless_its_header_says_master_system(self):
        from retrorecomp import batch, queue_state
        with tempfile.TemporaryDirectory() as temporary:
            # A folder that names the other machine has no say.
            # Resolved: the queue keeps full paths, and a temporary folder can have a short name (RUNNER~1 on GitHub).
            folder = Path(temporary).resolve() / 'mastersystem'
            folder.mkdir()
            expected = {}
            for nibble in (None, *range(16)):
                data = bytearray(0x8000)
                data[0] = 0 if nibble is None else nibble + 1          # one identity each
                if nibble is not None:
                    data[0x7FF0:0x7FF8] = b'TMR SEGA'
                    data[0x7FFF] = nibble << 4 | 0xC
                path = folder / f'Game {nibble}.gg'
                path.write_bytes(data)
                expected[path] = 'sms' if nibble in (3, 4) else 'gg'
            scanned = {}
            for path in expected:
                stat = path.stat()
                [scanned[path]] = batch.identify_all(path)
                scanned[path].file_stat = (stat.st_size, stat.st_mtime_ns)
            saved = Path(temporary) / 'queue.json'
            self.assertTrue(queue_state.save_queue(saved, [queue_state.queue_row(item) for item in scanned.values()]))
            kept = {Path(row['path']): row for row in queue_state.read_queue(saved).rows}
            for path, system in expected.items():
                with self.subTest(path.name):
                    self.assertEqual(batch.identify(path).system, system)                 # one file dropped
                    self.assertEqual((scanned[path].system, scanned[path].error), (system, ''))      # a folder scanned
                    self.assertEqual(kept[path]['ident']['system'], system)               # the saved queue

    def test_ambiguous_zip_does_not_guess_a_console(self):
        source = self.root / 'Mixed.zip'
        with ZipFile(source, 'w') as archive:
            archive.writestr('a.gg', cartridge())
            archive.writestr('b.sms', cartridge(region=4))
        with self.assertRaisesRegex(ValueError, 'exactly one'):
            profile_for_path(source)

    def test_game_gear_cover_uses_game_gear_repository(self):
        source = self.root / 'Sample.gg'
        build = self.root / 'build'
        build.mkdir()
        image = Image.new('RGB', (32, 32), 'red')
        buffer = BytesIO()
        image.save(buffer, format='PNG')
        with patch('retrorecomp.artwork._get', return_value=buffer.getvalue()) as get:
            result = prepare_icon(build, source, 'Sample', self.root / 'BoxArt', system_id='gg')
        self.assertTrue(result['embedded'])
        self.assertIn('Sega_-_Game_Gear', get.call_args.args[0])


class Z80GeneratorPatchTests(unittest.TestCase):
    """The patched Z80 generator never emits a direct C call to a paged address."""

    pinned = ROOT / '.deps/smsggrecomp/recompiler/src/code_generator.c'

    @unittest.skipUnless(pinned.is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_direct_calls_are_limited_to_the_fixed_first_kib(self):
        text = patched_generator_source(self.pinned.read_text(encoding='utf-8'))
        guard = 'if (T >= 0x0400) return NULL;'
        self.assertEqual(text.count(guard), 1)
        function = text.index('static const char *name_for_target(uint16_t T){')
        self.assertLess(function, text.index(guard))
        self.assertLess(text.index(guard) - function, 400)
        # The two call sites are the only users of name_for_target.
        self.assertEqual(text.count('name_for_target(T)'), 2)

    @unittest.skipUnless(pinned.is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_halt_pushes_the_next_address_and_ends_the_function_when_the_handler_drops_it(self):
        text = patched_generator_source(self.pinned.read_text(encoding='utf-8'))
        # Only the function emitter's HALT changes; the banked emitter never reaches emit_op for a HALT.
        self.assertNotIn('fprintf(o,"        sms_halt();\\n");', text)
        halt = text.index('static void emit_op(FILE *o, const Z80Insn *in){')
        body = text[halt:text.index('switch (in->prefix){', halt)]
        for needed in ('uint16_t _hsp = s->sp;', 'g_dbg_pc = (uint16_t)(g_dbg_pc + %u);', 'sms_halt();',
                       # DD 76 and FD 76 are a HALT too (1.6.9): the same emission, for the length of the instruction
                       '(in->prefix == Z80_PFX_DD || in->prefix == Z80_PFX_FD) && in->opcode == 0x76',
                       'if ((int16_t)(s->sp - _hsp) > 0) return;'):
            self.assertEqual(body.count(needed), 1, needed)
        self.assertLess(body.index('_hsp = s->sp'), body.index('sms_halt();'))
        self.assertLess(body.index('sms_halt();'), body.index('(int16_t)(s->sp - _hsp)'))

    @unittest.skipUnless(pinned.is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_a_repeating_block_instruction_leaves_the_repeat_cycle_flags_before_the_interrupt_check(self):
        text = patched_generator_source(self.pinned.read_text(encoding='utf-8'))
        block = text.index('static void emit_block(FILE *o, uint8_t op){')
        body = text[block:text.index('/* ---- ED group ---- */', block)]
        # The loop starts with the sync every instruction has at its start (no cycles): the interrupt asserted at its start is
        # accepted after the first iteration.
        self.assertEqual(body.count('fprintf(o,"        sms_tick(0);\\n");'), 1)
        self.assertLess(body.index('sms_tick(0);'), body.index('int sms_block_first = 1;'))
        # The address is recorded before the loop (the handler of an accepted interrupt changes g_dbg_pc).
        self.assertEqual(body.count('uint16_t sms_block_pc = g_dbg_pc;'), 1)
        self.assertEqual(body.count('((sms_block_pc >> 8) & 0x28)'), 1)
        # INIR/INDR/OTIR/OTDR also adjust H and P; the load and compare groups do not.
        self.assertEqual(body.count('z80f_set(s, Z80_FLAG_H, (b & 15) == (neg ? 0 : 15))'), 1)
        self.assertIn('if (grp >= 2) fprintf', body)
        # Only while the loop goes on, and before the tick that may accept the interrupt.
        self.assertLess(body.index('sms_block_pc >> 8'), body.index('sms_tick_post'))
        self.assertLess(body.index('emit_block_body(o, op, "            ");'), body.index('sms_block_pc >> 8'))

    @unittest.skipUnless(pinned.is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_a_ret_below_the_entry_stack_slot_continues_at_the_popped_address(self):
        text = patched_generator_source(self.pinned.read_text(encoding='utf-8'))
        # Every function keeps its entry SP once, right after the entry record.
        self.assertEqual(text.count('uint16_t _esp = s->sp; (void)_esp;'), 1)
        self.assertEqual(text.count('static uint16_t rr_ret_nest;'), 1)
        # RET and RET cc: a pop below the entry slot dispatches the popped address (RR_LOCAL: bounded nesting, then the counted
        # interpreter, never the plain return).
        cf = text.index('static void emit_cf(FILE *o, const Z80Insn *in, uint16_t addr){')
        body = text[cf:text.index('case Z80_CF_JUMP:', cf)]
        # The popped word is read once: RET and RET cc keep it in _p (also WZ) and use it for the local transfer.
        self.assertEqual(body.count('uint16_t _p = sms_read16(s->sp);'), 2)
        self.assertEqual(body.count('sms_read16(s->sp)'), 2)
        self.assertEqual(body.count('if ((int16_t)(s->sp - _esp) < 0) { s->sp = (uint16_t)(s->sp + 2); RR_LOCAL(_p); return; }'), 2)
        self.assertEqual(body.count('RR_LOCAL(_p); return;'), 2)
        self.assertEqual(text.count('#define RR_LOCAL(p)'), 1)
        self.assertIn('else { rr_ret_deep++; sms_dispatch_miss(p); }', text)
        self.assertIn('if (rr_ret_nest < 256) { rr_ret_nest++; call_by_address(p); rr_ret_nest--; }', text)
        self.assertEqual(body.count('s->sp = (uint16_t)(s->sp + 2); return;'), 2)
        # Tail jumps go through RR_TAIL (a callee that returned below this function's own return slot consumed a pushed continuation).
        self.assertEqual(text.count('#define RR_TAIL(call)'), 1)
        self.assertIn('if ((int16_t)(g_z80.sp - _esp) < 2) { ', text)
        self.assertIn('uint16_t _p = sms_read16((uint16_t)(g_z80.sp - 2)); RR_LOCAL(_p); } return; } while (0)', text)
        self.assertNotIn('call_by_address(0x%04X); return;', text)
        self.assertEqual(text.count('RR_TAIL(call_by_address(0x%04X))'), 2)
        self.assertEqual(text.count('RR_TAIL(call_by_address(%s))'), 1)

    @unittest.skipUnless(pinned.is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_bit_hl_reads_wz_and_wz_is_kept_like_the_banked_emitter(self):
        text = patched_generator_source(self.pinned.read_text(encoding='utf-8'))
        # BIT n,(HL): X and Y from the high byte of WZ, not H.
        self.assertIn('z80_bit(s, %d, sms_read8(ea), (uint8_t)(s->wz >> 8));', text)
        self.assertNotIn('z80_bit(s, %d, sms_read8(ea), (uint8_t)(z80_hl(s) >> 8));', text)
        # The banked emitter's WZ rules run for every instruction but the repeating block operations (per iteration).
        self.assertEqual(text.count('static void banked_wz(FILE *o, const Z80Insn *in);'), 1)
        self.assertIn('if (!(in->prefix == Z80_PFX_ED && (in->opcode & 0xF4) == 0xB0)) banked_wz(o, in);', text)
        self.assertEqual(text.count('rr_block_wz(o, op);'), 1)   # the repeating loop only: the banked emitter shares emit_block
        # Jumps, calls and returns: JP/CALL and JP cc/CALL cc always, JR cc / DJNZ / RET cc only when taken, RET pops it.
        self.assertEqual(text.count('rr_wz_taken = 1; emit_jump_target('), 2)
        self.assertEqual(text.count('fprintf(o,"        s->wz = 0x%04X;\\n", in->target);'), 4)
        self.assertEqual(text.count('s->wz = _p;'), 2)
        # A repeating block instruction sets WZ to its address + 1 while it goes on.
        self.assertIn('s->wz = (uint16_t)(sms_block_pc + 1);', text)

    @unittest.skipUnless(pinned.is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_a_jump_across_a_slot_is_dispatched_not_a_goto(self):
        text = patched_generator_source(self.pinned.read_text(encoding='utf-8'))
        function = text.index('static void emit_jump_target(FILE *o, uint16_t T, const char *condexpr, int extra){')
        body = text[function:text.index('/* ---- call target', function)]
        # The address of the jump is recorded by emit_cf; only a target in the same 16 KiB slot stays a goto.
        self.assertEqual(text.count('rr_cf_addr = addr;'), 1)
        self.assertEqual(body.count('if (tr_has(T) && (T < 0x0400 || ((rr_cf_addr ^ T) & 0xC000) == 0)){'), 1)
        # A label is emitted only for the targets that stay direct (a label nothing jumps to is a compiler warning).
        self.assertEqual(text.count('have=(lt < 0x0400 || ((tr.insns[k].addr ^ lt) & 0xC000) == 0);'), 1)
        self.assertLess(text.index('static uint16_t rr_cf_addr;'), function)


class WordReadOrderTests(unittest.TestCase):
    """A word bus read is two statements, low byte first (C leaves two reads in one expression unordered)."""

    engine = ROOT / '.deps/smsggrecomp'

    @unittest.skipUnless((engine / 'external/z80-recomp-core/include/sms_runtime.h').is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_the_staged_header_reads_the_low_byte_first(self):
        from retrorecomp.cpu import prepare_cpu_headers
        with tempfile.TemporaryDirectory() as temp:
            game = Path(temp)
            prepare_cpu_headers(game, self.engine)
            text = (game / 'sms_runtime.h').read_text(encoding='utf-8')
        function = text[text.index('static inline uint16_t sms_read16(uint16_t a){'):]
        function = function[:function.index('\n}')]
        self.assertLess(function.index('uint8_t lo = sms_read8(a);'), function.index('uint8_t hi = sms_read8((uint16_t)(a + 1u));'))
        self.assertEqual(function.count('sms_read8('), 2)
        self.assertNotIn('sms_read8(a) |', function)


class FunctionsInterruptContractTests(unittest.TestCase):
    """Only the "functions" runner samples /INT at one boundary and accepts it at the next."""

    engine = ROOT / '.deps/smsggrecomp'

    @unittest.skipUnless((engine / 'runner/glue.c').is_file(), 'pinned smsggrecomp sources are not downloaded')
    def test_the_contract_is_applied_to_the_functions_runner_only(self):
        with tempfile.TemporaryDirectory() as temp:
            glue = {}
            for name, functions in (('banked', False), ('functions', True)):
                game = Path(temp) / name
                game.mkdir()
                path = Path(temp) / f'{name}.sms'
                path.write_bytes(bytes(8192))
                prepare_runtime(game, read_rom(path), 'Authored fixture', self.engine, functions=functions)
                glue[name] = (game / 'runtime_glue.c').read_text(encoding='utf-8')
        self.assertNotIn('g_irq_armed', glue['banked'])
        text = glue['functions']
        self.assertEqual(text.count('static bool g_irq_armed;'), 1)
        self.assertIn('while (g_irq_armed && g_z80.iff1 && !g_z80.ei_block) {', text)
        self.assertEqual(text.count('g_dbg_pc = interrupted;'), 2)
        self.assertIn('g_irq_armed = vdp_irq_asserted() && g_z80.iff1;', text)
        self.assertIn('(vdp_irq_asserted() || g_irq_armed) ? g_z80.cyc + 1', text)
        # The interpreter fallback samples from its own first instruction and the reset clears the flag.
        self.assertEqual(text.count('g_irq_armed = false;'), 3)
        # The count of RET continuations beyond the nesting bound is printed with the other [exec] counters (functions only).
        self.assertEqual(text.count('[exec] ret_nest_overflow: %u'), 1)
        self.assertNotIn('ret_nest_overflow', glue['banked'])
        # Learning from the counted interpreter: taken CALL/RST and JP (HL)/(IX)/(IY) targets are recorded (ROM only, once per address
        # and slot bank, 4096 at most); the execution path is unchanged and the banked runtime does not have it.
        self.assertEqual(text.count('static void hyb_record_target(uint16_t target){'), 1)
        self.assertIn('#define HYB_RECORD_MAX 4096u', text)
        self.assertIn('if (target >= 0xC000u || g_hyb_recorded >= HYB_RECORD_MAX) return;', text)
        self.assertIn('if (cls == 2) hyb_record_target(g_hz.pc);', text)
        self.assertIn('else if (cls == 1 && dsp == -2){ depth++; hyb_record_target(g_hz.pc); }', text)
        self.assertIn('if (b == 0xE9)          return +2;', text)
        self.assertNotIn('hyb_record_target', glue['banked'])
        # A RET that unwinds every generated frame continues at the address it popped, with a guard.
        self.assertIn('next = sms_read16((uint16_t)(g_z80.sp - 2));', text)
        self.assertIn('else if (++idle > 100000) break;', text)
        self.assertNotIn('next = sms_read16', glue['banked'])
        # A VDP port access brings the next sync to the next instruction; the banked runner keeps its own port code.
        self.assertEqual(text.count('if (p >= 0x80 && p < 0xC0) sms_io_deadline();'), 2)
        self.assertIn('static uint8_t sms_io_in_body(uint8_t p){', text)
        self.assertIn('static void sms_io_out_body(uint8_t p, uint8_t v){', text)
        self.assertNotIn('_body', glue['banked'])


@unittest.skipUnless((ROOT / '.deps/smsggrecomp/runner/glue.c').is_file(), 'pinned smsggrecomp sources are not downloaded')
class StartStateTests(unittest.TestCase):
    """Two things that stopped games before their first picture (player reports of December 2026)."""

    engine = ROOT / '.deps/smsggrecomp'

    def runtime(self, suffix, reader, functions):
        with tempfile.TemporaryDirectory() as temp:
            game = Path(temp) / 'game'
            game.mkdir()
            path = Path(temp) / f'fixture.{suffix}'
            path.write_bytes(bytes(8192))
            prepare_runtime(game, reader(path), 'Authored fixture', self.engine, functions=functions)
            return (game / 'runtime_glue.c').read_text(encoding='utf-8')

    def test_every_processor_starts_on_the_stack_the_boot_rom_leaves(self):
        # A call made before the game sets SP must land in RAM: with $FFFF it wrote the mapper registers $FFFD/$FFFE.
        for suffix, reader in (('sms', read_rom), ('gg', read_game_gear_rom)):
            for functions in (False, True):
                with self.subTest(suffix=suffix, functions=functions):
                    glue = self.runtime(suffix, reader, functions)
                    self.assertNotIn('sp = 0xFFFF', glue)
                    self.assertIn('g_hz.sp = g_z80.sp;', glue)
                    self.assertIn('g_z80.a = g_z80.f = 0xFF; g_z80.sp = 0xDFF0;', glue)

    def test_the_ext_ports_answer_without_a_cable(self):
        # A game waits for the serial transmitter of $05 to be free: the ports read the console's registers, linked or not.
        glue = self.runtime('gg', read_game_gear_rom, False)
        self.assertIn('if (g_is_gg && p <= 0x05) return rrl_port_in(p);', glue)
        self.assertIn('if (g_is_gg && p >= 0x01 && p <= 0x05) { rrl_port_out(p, v); return; }', glue)
        self.assertIn('rrl_power_on();', glue)
        self.assertNotIn('rrl_port_in', self.runtime('sms', read_rom, False))

if __name__ == '__main__':
    unittest.main()
