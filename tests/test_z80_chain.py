"""The banked Z80 chain reads its machine from data (retrorecomp/z80_chain.py); the Sega mapper's text stays what it was."""
import unittest
from pathlib import Path

from retrorecomp import stamp_inputs, z80_chain
from retrorecomp.systems import find_profile
from retrorecomp.z80_chain import SEGA_MAPPER, Z80Machine, Z80RegionMap, Z80Regions
from tests.pinned_sources import needs_smsgg_engine

ROOT = Path(__file__).resolve().parents[1]
RUNTIME = (ROOT / 'native/banked_runtime.inc').read_bytes().decode('utf-8')
EMITTER = (ROOT / 'native/banked_emitter.inc').read_bytes().decode('utf-8')
STATE = (ROOT / 'native/banked_reference_state.inc').read_bytes().decode('utf-8')
ENGINE = ROOT / '.deps/smsggrecomp'
# Not real machines. Six 8 KiB slots keyed by registers, without a fixed start, one wait state per M1.
OTHER = Z80Machine('other', Z80Regions(slot_bits=13, slots=6, fixed_bytes=0, ram_from=0xC000, bank_values=256, scope='other'), m1_wait=1)
# Eight 8 KiB regions keyed by a map over two sources, one wait state per M1, /INT read at the end of the instruction.
MAPPED = Z80Machine('mapped', Z80RegionMap(region_bits=13, sources=('rom', 'firmware'), bank_values=256, scope='mapped'),
                    m1_wait=1, irq_sample='instruction_end')
# The same without the Sega runner around the loop: a call at the start of every step and the chain's own state copies.
STANDALONE = Z80Machine('standalone', MAPPED.regions, m1_wait=1, irq_sample='instruction_end', step_begin=True, reference_state=True)
# A machine with a /NMI pin (the ColecoVision's VDP, the SG-1000's pause button): no wait state, /INT read at the end of the instruction.
WITH_NMI = Z80Machine('with-nmi', MAPPED.regions, irq_sample='instruction_end', step_begin=True, reference_state=True, nmi=True)


def statements(function: str, text: str) -> set[str]:
    """The statements of one C function of `text`, without blanks or comments."""
    import re
    body = re.search(r'static (?:inline )?[\w ]+\b' + function + r'\([^)]*\)\s*\{(.*?)\n\}', text, re.S).group(1)
    return {part for part in re.sub(r'\s+', '', re.sub(r'/\*.*?\*/', '', body, flags=re.S)).split(';') if part}


class Z80ChainTests(unittest.TestCase):
    def test_the_step_loop_of_the_sega_mapper_is_the_file_itself(self):
        self.assertEqual(z80_chain.runtime_source(SEGA_MAPPER, RUNTIME), RUNTIME)
        self.assertEqual(z80_chain.banked_runtime(SEGA_MAPPER, ROOT), RUNTIME)

    def test_the_master_system_and_the_game_gear_name_the_sega_mapper(self):
        for system in ('sms', 'gg'):
            self.assertIs(find_profile(system).z80_machine, SEGA_MAPPER)
        self.assertEqual(stamp_inputs.sharing('z80_main'), ('sms', 'gg', 'msx', 'msx2', 'msx2plus', 'zxs', 'sg1000', 'coleco', 'cpc'))
        regions = SEGA_MAPPER.regions
        self.assertEqual((regions.slot_bits, regions.slots, regions.fixed_bytes, regions.ram_from, regions.bank_values,
                          SEGA_MAPPER.m1_wait, SEGA_MAPPER.irq_sample, SEGA_MAPPER.mapped),
                         (14, 3, 0x400, 0xC000, 256, 0, 'step_start', False))

    def test_the_emitter_gets_the_machine_as_one_initialiser_and_names_no_mapper_itself(self):
        text = z80_chain.emitter_source(SEGA_MAPPER, EMITTER)
        self.assertTrue(text.endswith(EMITTER))
        self.assertEqual(text.count('#define BANKED_MACHINE { .mapped = 0, .slot_bits = 14, .slots = 3, .fixed_bytes = 0x400, '
                                    '.ram_from = 0xC000, .sources = 1, .bank_values = 256, .m1_wait = 0, '
                                    '.scope = "master-system-sega-mapper" }\n'), 1)
        self.assertEqual(EMITTER.count('static const BankedMachine banked_machine = BANKED_MACHINE;'), 1)
        for constant in ('0xC000', '0x4000', '0x3FFD', '0x3FD', '0x400', 'uint8_t b0', 'sega', 'Sega'):
            self.assertNotIn(constant, EMITTER)
        self.assertIn('.m1_wait = 1', z80_chain.emitter_source(OTHER, EMITTER))
        self.assertIn('{ .mapped = 1, .slot_bits = 13, .slots = 8, .fixed_bytes = 0x0, .ram_from = 0x10000, .sources = 2, '
                      '.bank_values = 256, .m1_wait = 1, .scope = "mapped" }', z80_chain.emitter_source(MAPPED, EMITTER))

    def test_another_machine_renders_its_own_bank_key_and_halt_cost(self):
        text = z80_chain.runtime_source(OTHER, RUNTIME)
        key = ', '.join(f'(uint8_t)g_bank[{slot}]' for slot in range(6))
        for line in ('static uint8_t banked_seen[6][256];\n', '    uint64_t seen_banks = UINT64_MAX;\n',
                     f'            int step = game_banked_step({key});\n',
                     '            g_z80.cyc += 5; banked_halt_steps++;\n',
                     '(uint64_t)(uint8_t)g_bank[5] << 40;\n', 'banks_seen=%u/%u/%u/%u/%u/%u\\n",\n',
                     # /INT stays where the Sega runner samples it
                     '        if (!prefix_pending) pending_irq = vdp_irq_asserted();\n'):
            self.assertEqual(text.count(line), 1, line)
        self.assertNotIn('g_bank[2]);', text)
        # The counted fallback adds the wait states from the reference CPU's count of M1 cycles.
        self.assertEqual(text.count('    extern unsigned long z80_m1_fetches;\n    unsigned long m1_before = z80_m1_fetches;\n'
                                    '    z80_step(&g_hz);\n    g_hz.cyc += 1 * (z80_m1_fetches - m1_before);'), 1)
        # Everything else is the shared text: the same lines but for one the wider bank word adds and three of the fallback.
        self.assertEqual(len(text.splitlines()), len(RUNTIME.splitlines()) + 4)

    def test_the_generator_of_another_machine_lives_in_its_own_folders_and_only_a_waiting_machine_counts_m1(self):
        self.assertEqual((SEGA_MAPPER.generator_source, SEGA_MAPPER.generator_build, SEGA_MAPPER.counts_m1),
                         ('recompiler-src', 'recompiler-build', False))
        tagged = Z80Machine('other', OTHER.regions, m1_wait=1, generator_tag='-other')
        self.assertEqual((tagged.generator_source, tagged.generator_build, tagged.counts_m1),
                         ('recompiler-src-other', 'recompiler-build-other', True))
        self.assertNotIn('z80_m1_fetches', RUNTIME)
        with self.assertRaises(ValueError):
            Z80Machine('other', OTHER.regions, generator_tag='../elsewhere')

    @needs_smsgg_engine
    def test_the_reference_cpu_counts_m1_cycles_only_when_asked(self):
        import tempfile
        from retrorecomp.cpu import prepare_reference
        with tempfile.TemporaryDirectory() as plain, tempfile.TemporaryDirectory() as counted:
            prepare_reference(Path(plain), ROOT / '.deps/smsggrecomp')
            prepare_reference(Path(counted), ROOT / '.deps/smsggrecomp', m1_counter=True)
            off = (Path(plain) / 'runtime_reference.c').read_text(encoding='utf-8')
            on = (Path(counted) / 'runtime_reference.c').read_text(encoding='utf-8')
            self.assertEqual((Path(plain) / 'runtime_reference.h').read_bytes(), (Path(counted) / 'runtime_reference.h').read_bytes())
        self.assertNotIn('z80_m1_fetches', off)
        # The count is the only difference: no cycle addition of the CPU is edited.
        # The count is taken back with R where the CPU calls inc_r twice for one M1 cycle (DD/FD before a plain opcode, the
        # interrupt acknowledge).
        self.assertEqual(on.replace('unsigned long z80_m1_fetches;\n', '').replace('\n  ++z80_m1_fetches;', '')
                         .replace(' --z80_m1_fetches;', ''), off)
        self.assertEqual(on.count('z80_m1_fetches'), 4)
        self.assertEqual(on.count('z->r = (z->r & 0x80) | ((z->r - 1) & 0x7f); --z80_m1_fetches;'), 2)

    def test_a_mapped_machine_reads_its_region_map_and_samples_the_interrupt_where_it_says(self):
        text = z80_chain.runtime_source(MAPPED, RUNTIME)
        for line in ('static uint8_t banked_seen[8][256];\n', '    uint32_t seen_generation = UINT32_MAX;\n',
                     '        const BankedRegion *map = smsrecomp_region_map();\n',
                     '        if (smsrecomp_region_generation != seen_generation) {\n',
                     '            int step = game_banked_step(map);\n',
                     '            g_z80.cyc += 5; banked_halt_steps++;\n'):
            self.assertEqual(text.count(line), 1, line)
        self.assertNotIn('g_bank', text)
        self.assertNotIn('if (!prefix_pending) pending_irq', text)
        end = text.index('        prefix_pending = 0; g_frame_ic++;\n')
        self.assertTrue(text[end:].startswith(
            '        prefix_pending = 0; g_frame_ic++;\n        banked_advance_vdp(g_z80.cyc);   /* the hardware catches up, '
            'then /INT is read at the end of the instruction */\n        pending_irq = vdp_irq_asserted();\n'
            '        banked_after_step(pending_irq);\n'))
        # The acceptance of an interrupt keeps the Z80's own count on every machine.
        self.assertEqual(text.count('g_z80.cyc += g_z80.im == 2 ? 19 : 13;'), 1)

    def test_a_mapped_source_never_goes_through_the_sega_cartridge_parser(self):
        # The entry point of the pinned generator, reduced to the two places the front end of a mapped machine edits.
        main = ('int main(void){\n    bool banked_step = false;\n    printf("[SmsRecomp] SMS/GG Z80 static recompiler\\n");\n'
                '    SmsRom rom;\n    if (!rom_parse(rompath, &rom)) return 1;\n    if (banked_step) {}\n}\n')
        self.assertEqual(z80_chain.generator_main(SEGA_MAPPER, main), main)
        self.assertEqual(z80_chain.generator_main(OTHER, main), main)
        mapped = z80_chain.generator_main(MAPPED, main)
        self.assertNotIn('SMS/GG', mapped)
        self.assertLess(mapped.index('return cg_emit_banked_mapped(rompath, &cfg, gendir);'), mapped.index('rom_parse(rompath, &rom)'))
        with self.assertRaises(ValueError):
            z80_chain.generator_main(MAPPED, main.replace('rom_parse(rompath, &rom)', 'rom_parse(rompath, &rom, 0)'))
        # The emitter reads the sources itself: whole, padded with FFh to whole regions, no size test of another machine.
        start = EMITTER.index('static void banked_read_source(')
        front = EMITTER[start:EMITTER.index('    size_t positions = 0, pairs = 0', start)]
        self.assertIn('memset(source->data + size, 0xFF, source->size - (size_t)size);', front)
        self.assertIn('banked_read_source(&sources[0], 0, rom_path, slot_size);', front)
        for sega in ('512', 'TMR', 'rom->', 'rom_parse', 'copier'):
            self.assertNotIn(sega, front)
        self.assertEqual(EMITTER.count('int cg_emit_banked_mapped(const char *rom_path, const GameConfig *cfg, const char *dir) {'), 1)
        self.assertIn('[banked] a machine keyed by a region map is translated by cg_emit_banked_mapped', EMITTER)
        # The same padding for the machine's own tools; a mapper with banks of two regions pads to its bank.
        regions = MAPPED.regions
        self.assertEqual(regions.image(bytes(0x3000)), bytes(0x3000) + b'\xFF' * 0x1000)
        self.assertEqual(regions.image(bytes(0x4200)), bytes(0x4200) + b'\xFF' * 0x1E00)       # 16 KiB + 512: nothing stripped
        self.assertEqual(len(regions.image(bytes(0x6000), 2)), 0x8000)
        self.assertEqual(regions.image(bytes(0x2000)), bytes(0x2000))
        with self.assertRaises(ValueError):
            regions.image(b'')

    def test_a_machine_may_be_called_at_the_start_of_every_step_and_the_sega_loop_has_no_such_call(self):
        self.assertNotIn('smsrecomp_step_begin', RUNTIME)
        self.assertFalse(SEGA_MAPPER.step_begin)
        self.assertNotIn('smsrecomp_step_begin', z80_chain.runtime_source(MAPPED, RUNTIME))
        text = z80_chain.runtime_source(STANDALONE, RUNTIME, STATE)
        self.assertEqual(text.count('        SMS_PC(g_z80.pc);\n        smsrecomp_step_begin(prefix_pending);\n'), 1)
        self.assertEqual(text.count('smsrecomp_step_begin'), 1)
        # Before the step is chosen (halted or not), so a HALT cycle is a step too.
        self.assertLess(text.index('smsrecomp_step_begin(prefix_pending);'), text.index('if (g_z80.halted) {'))

    def test_the_hardware_advances_inside_a_prefix_chain_only_where_the_interrupt_is_latched_at_the_start(self):
        advance = '                prefix_pending = 1;\n                banked_advance_vdp(g_z80.cyc); g_sync_deadline = g_next_line_cyc;\n'
        self.assertTrue(SEGA_MAPPER.advances_in_prefixes and OTHER.advances_in_prefixes)
        self.assertFalse(MAPPED.advances_in_prefixes)
        self.assertEqual(RUNTIME.count(advance), 1)
        self.assertEqual(z80_chain.runtime_source(OTHER, RUNTIME).count(advance), 1)
        text = z80_chain.runtime_source(MAPPED, RUNTIME)
        self.assertNotIn(advance, text)
        self.assertEqual(text.count('                prefix_pending = 1;\n                continue;\n'), 1)
        # Once per completed instruction: the catch-up before /INT is read, and the one every machine has after acceptance
        # (the third occurrence is the helper's own name in its definition).
        loop = text[text.index('static void smsrecomp_banked_run(void)'):]
        self.assertEqual(loop.count('banked_advance_vdp(g_z80.cyc);'), 2)

    def test_the_state_copies_come_with_the_loop_for_a_machine_without_the_sega_runner(self):
        self.assertFalse(SEGA_MAPPER.reference_state)
        for name in ('static void state_to_hz(void)', 'static void state_from_hz(void)'):
            self.assertNotIn(name, RUNTIME)                                   # the Sega glue has the pinned runner's
            self.assertEqual(STATE.count(name), 1)
        text = z80_chain.runtime_source(STANDALONE, RUNTIME, STATE)
        self.assertEqual(text, z80_chain.banked_runtime(STANDALONE, ROOT))
        self.assertEqual(text.count(STATE), 1)
        self.assertLess(text.index('#ifdef SMSRECOMP_BANKED_AOT'), text.index(STATE))
        self.assertLess(text.index(STATE), text.index('static void smsrecomp_banked_fallback('))
        with self.assertRaises(ValueError):
            z80_chain.runtime_source(STANDALONE, RUNTIME)                      # asked for, not given
        self.assertEqual(z80_chain.runtime_source(MAPPED, RUNTIME, STATE), z80_chain.runtime_source(MAPPED, RUNTIME))
        # The machines that ask for the copies own the file (stamp algorithm v3: it was declared out of the stamps while five
        # machines of the chain pasted it into their step loop).
        from retrorecomp import compilation_inputs
        from retrorecomp.systems import ALL_PROFILES
        asking = {profile.id for profile in ALL_PROFILES
                  if getattr(getattr(profile, 'z80_machine', None), 'reference_state', False)}
        self.assertTrue(asking)
        self.assertEqual({system for system in compilation_inputs.SYSTEMS
                          if 'native/banked_reference_state.inc' in compilation_inputs.manifest_names(system)}, asking)
        self.assertNotIn('native/banked_reference_state.inc', stamp_inputs.NOT_INPUTS)

    @needs_smsgg_engine
    def test_the_state_copies_are_the_pinned_runners_statement_by_statement(self):
        glue = (ENGINE / 'runner/glue.c').read_text(encoding='utf-8')
        rename = lambda found: {part.replace('banked_pack_f', 'pack_f').replace('banked_unpack_f', 'unpack_f') for part in found}
        # The converter adds the Q and P latches to the runner's pair (core.py) and, for its own I/O timing, a cycle base.
        self.assertEqual(rename(statements('state_to_hz', STATE)),
                         statements('state_to_hz', glue) | {'g_hz.q=g_z80.q', 'g_hz.p=g_z80.p'})
        self.assertEqual(rename(statements('state_from_hz', STATE)),
                         statements('state_from_hz', glue) | {'g_z80.q=g_hz.q', 'g_z80.p=g_hz.p'})
        for ours, theirs in (('banked_pack_f', 'pack_f'), ('banked_unpack_f', 'unpack_f')):
            self.assertEqual(statements(ours, STATE), statements(theirs, glue))
        # The Master System / Game Gear runner patches moved from core.py to sega8_conversion.py with the stamp isolation.
        from retrorecomp import sega8_conversion
        source = Path(sega8_conversion.__file__).read_text(encoding='utf-8')
        self.assertEqual(source.count('    g_hz.q = g_z80.q; g_hz.p = g_z80.p;'), 1)
        self.assertEqual(source.count('    g_z80.q = g_hz.q; g_z80.p = g_hz.p;'), 1)

    def test_a_region_may_guard_one_window_and_keep_the_rest_keyed(self):
        self.assertEqual(EMITTER.count('typedef struct { uint8_t source, bank, ram; uint16_t guard_from, guard_to; } BankedRegion;'), 1)
        # An instruction is at most four bytes: one that starts up to three bytes before the window reads it.
        self.assertEqual(EMITTER.count('if (region->ram || off >= 0x%zX || (off < region->guard_to && off + 3 >= region->guard_from)) '
                                       'return game_banked_guarded_step();'), 1)
        guarded = lambda off, start, end: off < end and off + 3 >= start
        self.assertFalse(any(guarded(off, 0, 0) for off in range(0x2000)))                      # no window: both 0
        hit = [off for off in range(0x2000) if guarded(off, 0x1800, 0x2000)]                    # 9800h-9FFFh of 8000h-9FFFh
        self.assertEqual((hit[0], hit[-1], len(hit)), (0x17FD, 0x1FFF, 0x803))

    def test_a_machine_without_the_nmi_pin_keeps_the_text_it_always_had(self):
        # The Sega mapper (the Master System, the Game Gear) and the MSX family render no byte of the NMI.
        for machine, state in ((SEGA_MAPPER, ''), (MAPPED, ''), (STANDALONE, STATE)):
            text = z80_chain.runtime_source(machine, RUNTIME, state)
            self.assertNotIn('banked_accept_nmi', text)
            self.assertNotIn('banked_nmi_edge', text)
        self.assertEqual(z80_chain.runtime_source(SEGA_MAPPER, RUNTIME), RUNTIME)

    def test_a_machine_with_the_nmi_pin_accepts_the_edge_before_the_level(self):
        text = z80_chain.runtime_source(WITH_NMI, RUNTIME, STATE)
        self.assertEqual(text.count('static void banked_accept_nmi(void) {'), 1)
        # defined once, before the function that ends a step, and called in place of it when an edge waits
        self.assertLess(text.index('static void banked_accept_nmi(void) {'), text.index('static inline void banked_after_step(int pending_irq) {'))
        self.assertEqual(text.count('        if (banked_nmi_edge()) banked_accept_nmi(); else banked_after_step(pending_irq);\n'), 1)
        self.assertEqual(text.count('banked_after_step(pending_irq);'), 1)
        # the edge is read after the hardware caught up, and EI's delay does not hold it back
        self.assertLess(text.index('pending_irq = vdp_irq_asserted();'), text.index('if (banked_nmi_edge())'))
        body = statements('banked_accept_nmi', text)
        for statement in ('g_z80.p=g_z80.q=0', 'g_z80.ei_block=0', 'g_z80.iff1=false', 'g_z80.halted=false', 'g_z80.cyc+=11',
                          'g_z80.pc=0x0066', 'g_z80.wz=g_z80.pc'):
            self.assertIn(statement, body)
        self.assertNotIn('g_z80.iff2=false', body)      # IFF2 keeps its value, so that RETN restores it

    def test_the_nmi_is_read_at_the_end_of_an_instruction(self):
        with self.assertRaises(ValueError):
            Z80Machine('x', MAPPED.regions, nmi=True)       # the default samples /INT at the start of a step

    @needs_smsgg_engine
    def test_the_reference_cpu_takes_the_nmi_as_the_chain_does_only_when_asked(self):
        import tempfile
        from retrorecomp.cpu import prepare_reference
        with tempfile.TemporaryDirectory() as plain, tempfile.TemporaryDirectory() as nmi:
            prepare_reference(Path(plain), ROOT / '.deps/smsggrecomp')
            prepare_reference(Path(nmi), ROOT / '.deps/smsggrecomp', nmi=True)
            off = (Path(plain) / 'runtime_reference.c').read_text(encoding='utf-8')
            on = (Path(nmi) / 'runtime_reference.c').read_text(encoding='utf-8')
            self.assertEqual((Path(plain) / 'runtime_reference.h').read_bytes(), (Path(nmi) / 'runtime_reference.h').read_bytes())
        # off: EI's delay holds the NMI back as it holds /INT back (the pinned engine's code); on: the NMI comes first
        self.assertLess(off.index('  if (z->iff_delay) return;'), off.index('  if (z->nmi_pending) {'))
        self.assertLess(on.index('  if (z->nmi_pending) {'), on.index('  if (z->iff_delay) return;'))
        self.assertIn('    z->nmi_pending = 0;\n    z->q = z->p = 0;\n', on)
        self.assertNotIn('    z->nmi_pending = 0;\n    z->q = z->p = 0;\n', off)

    @needs_smsgg_engine
    def test_the_nmi_acceptance_agrees_with_the_reference_cpu_state_by_state(self):
        # tools/z80_nmi_selftest.py builds native/z80_nmi_checks.c twice (28,800 cases each); skipped without a C compiler.
        import importlib.util
        spec = importlib.util.spec_from_file_location('z80_nmi_selftest', ROOT / 'tools/z80_nmi_selftest.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        try:
            module.compiler()
        except SystemExit:
            self.skipTest('no C compiler')
        self.assertEqual(module.main(), 0)

    def test_a_line_of_the_step_loop_that_moved_is_refused(self):
        with self.assertRaises(ValueError):
            z80_chain.runtime_source(SEGA_MAPPER, RUNTIME.replace('g_z80.cyc += 4; banked_halt_steps++;', 'g_z80.cyc += 4;'))

    def test_impossible_machines_are_refused(self):
        good = dict(slot_bits=14, slots=3, fixed_bytes=0x400, ram_from=0xC000, bank_values=256, scope='x')
        for change in (dict(slots=5), dict(slots=0), dict(ram_from=0xC001), dict(ram_from=0x8000), dict(fixed_bytes=2),
                       dict(fixed_bytes=0x4000), dict(bank_values=257), dict(slot_bits=16)):
            with self.assertRaises(ValueError, msg=change):
                Z80Regions(**{**good, **change})
        for change in (dict(region_bits=9), dict(sources=()), dict(sources=('rom', 'rom')), dict(bank_values=0)):
            with self.assertRaises(ValueError, msg=change):
                Z80RegionMap(**{**dict(region_bits=13, sources=('rom',), bank_values=256, scope='x'), **change})
        for change in (dict(m1_wait=4), dict(irq_sample='never')):
            with self.assertRaises(ValueError, msg=change):
                Z80Machine('x', Z80Regions(**good), **change)

    # --- a machine's instruction costs (Z80Costs) ---------------------------------------------------------------------------

    def test_without_costs_or_with_the_z80s_own_the_text_is_what_it_always_was(self):
        from retrorecomp.z80_chain import Z80_COSTS
        for machine in (SEGA_MAPPER, OTHER, MAPPED, STANDALONE, WITH_NMI):
            same = Z80Machine(machine.key, machine.regions, m1_wait=machine.m1_wait, irq_sample=machine.irq_sample,
                              step_begin=machine.step_begin, reference_state=machine.reference_state, nmi=machine.nmi,
                              costs=Z80_COSTS)
            state = STATE if machine.reference_state else ''
            self.assertEqual(z80_chain.emitter_source(same, EMITTER), z80_chain.emitter_source(machine, EMITTER))
            self.assertEqual(z80_chain.runtime_source(same, RUNTIME, state), z80_chain.runtime_source(machine, RUNTIME, state))
        self.assertEqual(z80_chain._emitter_costs(SEGA_MAPPER, EMITTER), EMITTER)
        self.assertEqual(z80_chain._nmi_accept(Z80_COSTS), z80_chain._NMI_ACCEPT)

    def test_a_machine_with_costs_writes_its_own_counts(self):
        from retrorecomp.z80_chain import Z80Costs
        costs = Z80Costs(base=(('', 0x00, 8), ('ed', 0xB0, 20), ('ddcb', 0x06, 28)), jr_taken=3, djnz_taken=6, ret_taken=9,
                         call_taken=2, repeat=8, irq=15, irq_im2=22, nmi=12, halt=6, fragment=5)
        machine = Z80Machine('costs', MAPPED.regions, m1_wait=1, irq_sample='instruction_end', step_begin=True,
                             reference_state=True, nmi=True, costs=costs)
        emitter = z80_chain.emitter_source(machine, EMITTER)
        for text in ('{ s->cyc += 9; s->pc = sms_read16(s->sp)', 'if (s->b) { s->cyc += 6;', '"    if (%s) { s->cyc += 3; s->pc = %s;',
                     '{ s->cyc += 2; s->sp = (uint16_t)(s->sp - 2)', '{ s->cyc += 8; s->pc = (uint16_t)(s->pc - 2);',
                     's->cyc += %d;\\n}\\n", 5 + banked_machine.m1_wait', 'banked_cost(in, 16) + m1', 'banked_cost(in, cyc_base(in)) + m1',
                     'static const unsigned char banked_cost_table[7][256] = {'):
            self.assertEqual(emitter.count(text), 1, text)
        rows = costs.table
        self.assertEqual((rows[0][0x00], rows[4][0xB0], rows[5][0x06], sum(map(sum, rows))), (8, 20, 28, 56))
        loop = z80_chain.runtime_source(machine, RUNTIME, STATE)
        for text in ('g_z80.cyc += g_z80.im == 2 ? 22 : 15;', 'g_z80.cyc += 12;', 'g_z80.cyc += 7; banked_halt_steps++;'):
            self.assertEqual(loop.count(text), 1, text)       # HALT: the machine's 6 and its one M1 wait state

    def test_costs_are_checked(self):
        from retrorecomp.z80_chain import Z80Costs
        for bad in (dict(base=(('xx', 0, 4),)), dict(base=(('', 256, 4),)), dict(base=(('', 0, 0),)),
                    dict(base=(('cb', 1, 8), ('cb', 1, 9))), dict(base=(('', 0),)), dict(irq=10), dict(halt=-1), dict(nmi=256)):
            with self.subTest(bad), self.assertRaises(ValueError):
                Z80Costs(**bad)
        with self.assertRaises(ValueError):
            Z80Machine('x', MAPPED.regions, costs={'halt': 4})

    @needs_smsgg_engine
    def test_the_reference_cpu_counts_as_the_table_says_only_when_given_one(self):
        import tempfile
        from retrorecomp.cpu import prepare_reference
        from retrorecomp.z80_chain import Z80_COSTS, Z80Costs
        texts = {}
        for name, costs in (('none', None), ('own', Z80_COSTS), ('table', Z80Costs(base=(('', 0x00, 8),), irq=15, irq_im2=22,
                                                                                         nmi=12, fragment=5))):
            with tempfile.TemporaryDirectory() as folder:
                prepare_reference(Path(folder), ENGINE, m1_counter=True, costs=costs)
                texts[name] = (Path(folder) / 'runtime_reference.c').read_text(encoding='utf-8')
        self.assertEqual(texts['none'], texts['own'])
        table = texts['table']
        self.assertNotIn('rr_apply_costs', texts['none'])
        self.assertEqual(table.count('  rr_apply_costs(z, rr_start, rr_halted, rr_group, decoded);\n'), 1)
        for text in ('    z->cyc += 12;\n    call(z, 0x66);', '      z->cyc += 4;\n      exec_opcode(z, z->int_data);',
                     '      z->cyc += 15;\n      call(z, 0x38);', '      z->cyc += 22;\n      call(z, rw(',
                     'z->pc++; z->cyc += 5; inc_r(z); op = next;'):
            self.assertEqual(table.count(text), 1, text)
        # the instruction's cost is applied before the interrupts are looked at
        self.assertLess(table.index('  rr_apply_costs(z, rr_start'), table.index('  process_interrupts(z);\n}'))

    @needs_smsgg_engine
    def test_the_costs_agree_with_the_reference_cpu_encoding_by_encoding(self):
        # tools/z80_costs_selftest.py builds the emitter for an authored table and for the Z80's own counts and runs every
        # encoding on both sides; skipped without a C compiler.
        import importlib.util
        spec = importlib.util.spec_from_file_location('z80_costs_selftest', ROOT / 'tools/z80_costs_selftest.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        try:
            module.compiler()
        except SystemExit:
            self.skipTest('no C compiler')
        self.assertEqual(module.main(), 0)

    @needs_smsgg_engine
    def test_a_repeating_cpir_can_cost_its_own_count(self):
        import tempfile
        from retrorecomp.cpu import prepare_reference
        from retrorecomp.z80_chain import Z80Costs
        same = Z80Costs(repeat=4, repeat_compare=4)
        plain = Z80Costs(repeat=4)
        apart = Z80Costs(repeat=4, repeat_compare=8)
        machine = lambda costs: Z80Machine('c', MAPPED.regions, irq_sample='instruction_end', costs=costs)
        # The same count given twice is the text of one: every existing table keeps its bytes.
        self.assertEqual(z80_chain.emitter_source(machine(same), EMITTER), z80_chain.emitter_source(machine(plain), EMITTER))
        self.assertEqual(z80_chain.emitter_source(machine(apart), EMITTER).count('more, (in->opcode & 3) == 1 ? 8 : 4);'), 1)
        texts = {}
        for name, costs in (('same', same), ('plain', plain), ('apart', apart)):
            with tempfile.TemporaryDirectory() as folder:
                prepare_reference(Path(folder), ENGINE, costs=costs)
                texts[name] = (Path(folder) / 'runtime_reference.c').read_text(encoding='utf-8')
        self.assertEqual(texts['same'], texts['plain'])
        self.assertIn('plain = 16; extra = (op & 3) == 1 ? 8 : 4; }', texts['apart'])
        self.assertIn('plain = 16; extra = 4; }', texts['plain'])
        with self.assertRaises(ValueError):
            Z80Costs(repeat_compare=256)

    # --- 16-bit ports (Z80Machine.port_bits) -------------------------------------------------------------------------------

    def test_an_8_bit_machine_keeps_its_text_and_a_16_bit_one_re_spells_its_io(self):
        for machine in (SEGA_MAPPER, OTHER, MAPPED, STANDALONE, WITH_NMI):
            self.assertEqual(machine.port_bits, 8)
            self.assertEqual(z80_chain._emitter_ports(machine, EMITTER), EMITTER)
        wide = Z80Machine('wide', MAPPED.regions, irq_sample='instruction_end', port_bits=16)
        text = z80_chain.emitter_source(wide, EMITTER)
        self.assertEqual(text.count('static void banked_io16_file(const char *path) {'), 1)
        self.assertEqual(text.count('        banked_io16_file(path);\n'), 1)
        self.assertEqual(text.count('#define SMSRECOMP_PORT16 1'), 1)
        for spelling in ('sms_io_in16((uint16_t)(s->a << 8 | 0x%02X))', 'sms_io_in16(z80_bc(s))',
                         'sms_io_out16((uint16_t)(s->a << 8 | 0x%02X), ', 'sms_io_out16(z80_bc(s), '):
            self.assertIn(spelling, text)
        with self.assertRaises(ValueError):
            Z80Machine('x', MAPPED.regions, port_bits=12)

    @needs_smsgg_engine
    def test_the_reference_cpu_passes_the_whole_port_only_when_asked(self):
        import tempfile
        from retrorecomp.cpu import prepare_reference
        texts = {}
        for name, wide in (('plain', False), ('wide', True)):
            with tempfile.TemporaryDirectory() as folder:
                prepare_reference(Path(folder), ENGINE, m1_counter=True, port16=wide)
                texts[name] = ((Path(folder) / 'runtime_reference.c').read_text(encoding='utf-8'),
                               (Path(folder) / 'runtime_reference.h').read_text(encoding='utf-8'))
        source, header = texts['wide']
        self.assertIn('uint8_t (*port_in)(z80*, uint16_t);', header)
        self.assertIn('uint8_t (*port_in)(z80*, uint8_t);', texts['plain'][1])
        for text in ('z->a = z->port_in(z, (uint16_t)(a << 8 | port));', 'z->port_out(z, (uint16_t)(z->a << 8 | port), z->a);',
                     '*r = z->port_in(z, get_bc(z));', 'z->port_out(z, (uint16_t)((uint8_t)(z->b - 1) << 8 | z->c), val);'):
            self.assertIn(text, source)
        self.assertNotIn('port_in(z, z->c)', source)
        self.assertIn('port_in(z, z->c)', texts['plain'][0])

    def test_the_glue_poisons_the_other_pair_of_port_functions(self):
        glue = (ROOT / 'native/z80_chain_glue.inc').read_text(encoding='utf-8')
        wide, narrow = glue.split('#ifdef SMSRECOMP_PORT16\n', 1)[1].split('#else\n', 1)
        narrow = narrow.split('#endif\n', 1)[0]
        self.assertIn('return sms_io_in16(port);', wide)
        self.assertIn('#define sms_io_in RR_', wide)
        self.assertIn('#define sms_io_out RR_', wide)
        self.assertIn('return sms_io_in(port);', narrow)
        self.assertIn('#define sms_io_in16 RR_', narrow)
        self.assertIn('#define sms_io_out16 RR_', narrow)

    @needs_smsgg_engine
    def test_the_ports_agree_with_the_reference_cpu_and_the_z80(self):
        # tools/z80_ports_selftest.py builds the emitter for a 16-bit machine and runs every I/O encoding on both sides; skipped
        # without a C compiler.
        import importlib.util
        spec = importlib.util.spec_from_file_location('z80_ports_selftest', ROOT / 'tools/z80_ports_selftest.py')
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        try:
            module.compiler()
        except SystemExit:
            self.skipTest('no C compiler')
        self.assertEqual(module.main(), 0)

    def test_a_machine_that_starts_from_a_saved_state_keeps_its_registers(self):
        for machine in (SEGA_MAPPER, OTHER, MAPPED, STANDALONE, WITH_NMI):
            self.assertTrue(machine.reset_registers)
            self.assertEqual(z80_chain.runtime_source(machine, RUNTIME, STATE if machine.reference_state else '').count(
                z80_chain._RESET_REGISTERS), 1)
        given = Z80Machine('given', MAPPED.regions, irq_sample='instruction_end', step_begin=True, reference_state=True,
                           reset_registers=False)
        text = z80_chain.runtime_source(given, RUNTIME, STATE)
        self.assertNotIn('g_z80.sp = 0xFFFF', text)
        self.assertIn('kept as they are', text)


if __name__ == '__main__':
    unittest.main()
