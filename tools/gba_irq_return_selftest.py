"""Interrupts at the return of an exception in generated code against the interpreter, without a ROM or the player's BIOS
(docs/GAME_BOY_ADVANCE.md; gba_patches.py).

    python -B tools/gba_irq_return_selftest.py [--without-fix]

A small Thumb loop runs in work RAM; an authored BIOS (a few ARM instructions written here, not Nintendo's) holds an IRQ handler ending with
`subs pc, lr, #4` and a BIOS call's return `movs pc, lr`. Three cases, each where the ARM7TDMI takes a pending interrupt before the loop's next
instruction:
- `irq`: two sources pending; the handler acknowledges the lowest, the second is still pending at its return;
- `stuck`: one source that stays raised for 4096 returns (the handler acknowledges it only then): the host must not nest a level per return;
- `swi`: the return of a BIOS call that enabled IME while IRQs were masked, with an interrupt pending.
Each return is run once as the generated code makes it (the codegen's sequence: the tick, then `runtime_exception_return`, through a
function-entry hook at the return's address) and once by the engine's interpreter; every instruction's fingerprint (guest cycle, PC, status and
registers) must be equal, the loop must not run while an interrupt is pending, and interrupts never nest in the host.
`--without-fix` stages the engine without the patches of this fix (the control: it must fail). Needs the pinned engine in .deps and a compiler.
"""
from __future__ import annotations

import argparse
import importlib.util
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_SPEC = importlib.util.spec_from_file_location('gba_bridge_selftest', ROOT / 'tools' / 'gba_bridge_selftest.py')
bridge = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bridge)

FIX_MARK = 'IRQ at return'

PROGRAM = r'''#include "gba_bios.h"
#include "gba_bus.h"
#include "gba_ppu.h"
#include "mod_function_hooks.h"
#include "runtime_arm.h"
#include "runtime_bus_bridge.h"
#include "runtime_context.h"

#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>
#include <string>
#include <vector>

extern "C" unsigned long long g_runtime_irq_entries, g_runtime_irq_max_depth;

namespace {

constexpr uint32_t kLoop = 0x03000100u, kIrqReturn = 0x0000013Cu, kSwiReturn = 0x00000188u;

// The authored BIOS. The IRQ vector acknowledges the lowest pending source, or, for a source that stays raised, counts its entries in work RAM
// and acknowledges only at the 4096th; both end at `subs pc, lr, #4` at 0x13C. The BIOS call's return is `movs pc, lr` at 0x188.
std::vector<uint8_t> bios_image(bool stuck) {
    std::vector<uint8_t> image(16 * 1024, 0);
    auto put = [&](uint32_t at, uint32_t word) { for (int i = 0; i < 4; ++i) image[at + i] = uint8_t(word >> (8 * i)); };
    if (!stuck) {
        put(0x18, 0xE3A00301u);     // mov  r0, #0x04000000
        put(0x1C, 0xE2800C02u);     // add  r0, r0, #0x200
        put(0x20, 0xE1D010B2u);     // ldrh r1, [r0, #2]       IF
        put(0x24, 0xE2612000u);     // rsb  r2, r1, #0
        put(0x28, 0xE0011002u);     // and  r1, r1, r2         the lowest pending source
        put(0x2C, 0xE1C010B2u);     // strh r1, [r0, #2]       acknowledged
        put(0x30, 0xEA000041u);     // b    0x13C
    } else {
        put(0x18, 0xE3A02403u);     // mov  r2, #0x03000000
        put(0x1C, 0xE5921000u);     // ldr  r1, [r2]
        put(0x20, 0xE2811001u);     // add  r1, r1, #1
        put(0x24, 0xE5821000u);     // str  r1, [r2]           entries counted
        put(0x28, 0xE3510A01u);     // cmp  r1, #4096
        put(0x2C, 0xBA000042u);     // blt  0x13C              still raised
        put(0x30, 0xE3A00301u);     // mov  r0, #0x04000000
        put(0x34, 0xE2800C02u);     // add  r0, r0, #0x200
        put(0x38, 0xE1D010B2u);     // ldrh r1, [r0, #2]
        put(0x3C, 0xE1C010B2u);     // strh r1, [r0, #2]       every source acknowledged
        put(0x40, 0xEA00003Du);     // b    0x13C
    }
    put(kIrqReturn, 0xE25EF004u);   // subs pc, lr, #4
    put(kSwiReturn, 0xE1B0F00Eu);   // movs pc, lr
    return image;
}

// An exception return as the code generator emits it (`subs pc, lr, #4`, `movs pc, lr` in bios_recompiled.cpp): the instruction's tick while
// IRQs are still masked, then the restore of the CPSR.
void generated_return(uint32_t pc, uint32_t target) {
    g_cpu.R[15] = pc;
    if (g_runtime_insn_trace) runtime_insn_fp();
    runtime_tick(3u + runtime_exception_return_refill(target));
    runtime_exception_return(target);
}
int generated_irq_return(uint32_t, int, ArmCpuState*) { generated_return(kIrqReturn, g_cpu.R[14] - 4u); return 1; }
int generated_swi_return(uint32_t, int, ArmCpuState*) { generated_return(kSwiReturn, g_cpu.R[14]); return 1; }

struct Result { uint64_t cycles = 0, loops = 0, entries = 0, depth = 0; };

Result run(bool generated, const std::string& scenario, const char* trace_path) {
    static gba::GbaBios bios;
    const auto image = bios_image(scenario == "stuck");
    std::string error;
    if (!bios.load_from_bytes(image.data(), image.size(), "", &error)) { std::printf("bios: %s\n", error.c_str()); std::exit(3); }
    auto bus = std::make_unique<gba::GbaBus>();
    auto ppu = std::make_unique<gba::GbaPpu>();
    bus->set_bios(&bios);
    bus->io().set_bus(bus.get());
    bus->io().set_ppu(ppu.get());
    bus->write16(kLoop, 0x3301u);               // adds r3, #1
    bus->write16(kLoop + 2u, 0xE7FDu);          // b    the add
    gbarecomp::set_active_bus(bus.get());
    gbarecomp::set_active_ppu(ppu.get());
    runtime_init(bus.get());
    if (generated) {
        gba_mod_register_function_entry_plugin("irq-return", kIrqReturn, 0, generated_irq_return);
        gba_mod_register_function_entry_plugin("swi-return", kSwiReturn, 0, generated_swi_return);
        gba_mod_set_function_hook_enabled("irq-return", 1);
        gba_mod_set_function_hook_enabled("swi-return", 1);
    }
    g_force_interp = 1;                         // the handler body is interpreted in both runs: only the returns differ
    g_cpu = {};
    g_cpu.cpsr = 0x1Fu | 0x20u;                 // system mode, Thumb, interrupts enabled
    g_cpu.R[13] = 0x03007F00u;
    g_cpu.R[15] = kLoop;
    bus->write16(0x04000200u, 0x0003u);         // IE: VBlank and HBlank
    bus->io().request_irq(gba::GbaIo::IrqVBlank);
    if (scenario == "irq") bus->io().request_irq(gba::GbaIo::IrqHBlank);
    if (scenario == "swi") {
        // At the return of a BIOS call that enabled IME while IRQs were masked in supervisor mode: the restored CPSR unmasks them.
        g_cpu.cpsr = 0x13u | 0x80u;             // supervisor, ARM, IRQs masked
        g_cpu.banked_spsr[ARM_BANK_SUPERVISOR] = 0x1Fu | 0x20u;
        g_cpu.banked_sp[ARM_BANK_USER] = 0x03007F00u;
        g_cpu.R[13] = 0x03007FE0u;
        g_cpu.R[14] = kLoop | 1u;               // the caller's next instruction (Thumb)
        g_cpu.R[15] = kSwiReturn;
    }
    bus->write16(0x04000208u, 0x0001u);         // IME
    g_runtime_insn_trace = 1;
    runtime_fp_reset();
    for (int step = 0; step < 64; ++step) runtime_force_interp_step();
    g_runtime_insn_trace = 0;
    Result r;
    r.cycles = g_runtime_cycles;
    r.loops = g_cpu.R[3];
    r.entries = g_runtime_irq_entries;
    r.depth = g_runtime_irq_max_depth;
    runtime_fp_save_file(trace_path);
    gbarecomp::set_active_bus(nullptr);
    gbarecomp::set_active_ppu(nullptr);
    runtime_shutdown();
    return r;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const std::string mode = argv[1];           // generated-irq, interp-stuck, ...
    const auto dash = mode.find('-');
    const Result r = run(mode.substr(0, dash) == "generated", mode.substr(dash + 1), (mode + ".fp").c_str());
    std::printf("cycles %llu memory %016llx audio %016llx\n", static_cast<unsigned long long>(r.cycles),
                static_cast<unsigned long long>(r.loops), static_cast<unsigned long long>((r.depth << 32) | r.entries));
    return 0;
}
'''

HEADER, ENTRY = bridge.HEADER, bridge.ENTRY
SCENARIOS = {'irq': 'a second source pending at the return of an IRQ handler', 'stuck': 'a source that stays raised for 4096 returns',
             'swi': 'an interrupt pending at the return of a BIOS call'}
EXPECTED_ENTRIES = {'irq': 2, 'stuck': 4096, 'swi': 1}
RETURNS = (0x13C, 0x188)


def entries(trace: bytes) -> list[tuple[int, int]]:
    """(cycle, pc) of every instruction of a fingerprint file."""
    return [(int.from_bytes(trace[o:o + 8], 'little'), int.from_bytes(trace[o + 8:o + 12], 'little'))
            for o in range(HEADER, len(trace) - ENTRY + 1, ENTRY)]


def loop_while_pending(seq) -> int:
    """Loop instructions run between the first exception return and the last entry at the IRQ vector after it: a pending interrupt leaves none.
    -1 when the trace has no such return and entry."""
    returns = [i for i, (_, pc) in enumerate(seq) if pc in RETURNS]
    later = [i for i, (_, pc) in enumerate(seq) if pc == 0x18 and returns and i > returns[0]]
    if not later:
        return -1
    return sum(1 for _, pc in seq[returns[0] + 1:later[-1]] if pc >= 0x03000000)


def judge(scenario: str, generated, interpreted) -> tuple[bool, list[str]]:
    (cycles_a, loops_a, audio_a), trace_a = generated
    (cycles_b, loops_b, audio_b), trace_b = interpreted
    count_a, count_b = int(audio_a, 16) & 0xFFFFFFFF, int(audio_b, 16) & 0xFFFFFFFF
    depth_a, depth_b = int(audio_a, 16) >> 32, int(audio_b, 16) >> 32
    a, b = entries(trace_a), entries(trace_b)
    first = next((i for i in range(min(len(a), len(b))) if trace_a[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY]
                  != trace_b[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY]), None)
    loop_a, loop_b = loop_while_pending(a), loop_while_pending(b)
    lines = [f'{scenario} ({SCENARIOS[scenario]}): instructions {len(a)} and {len(b)}; cycles {int(cycles_a)} and {int(cycles_b)}; '
             f'interrupts {count_a} and {count_b}; deepest nesting {depth_a} and {depth_b}; loop instructions while pending {loop_a} and {loop_b}']
    if first is not None:
        lines.append(f'  first differing instruction {first}: pc {a[first][1]:#x} at cycle {a[first][0]} (generated), '
                     f'pc {b[first][1]:#x} at cycle {b[first][0]} (interpreter)')
    checks = [(count_a == count_b == EXPECTED_ENTRIES[scenario], f'both runs take {EXPECTED_ENTRIES[scenario]} interrupt(s)'),
              (loop_b == 0, 'the interpreter takes the pending interrupt right at the return'),
              (loop_a == 0, 'the generated return takes it there too'),
              (depth_a == 1 and depth_b == 1, 'no interrupt nests in the host (one level, however many returns)'),
              (first is None and len(a) == len(b), 'every instruction at the same cycle with the same registers'),
              (cycles_a == cycles_b and loops_a == loops_b, 'the same guest cycles and the same loop count')]
    lines += [('  ok   ' if ok else '  FAIL ') + what for ok, what in checks]
    return all(ok for ok, _ in checks), lines


def build_and_run(work: Path, with_fix: bool) -> tuple[int, str]:
    folder, program = bridge.build(work, with_fix, program=PROGRAM, mark=FIX_MARK, target='gba_irq_return')
    runs = bridge.run_modes(folder, program, tuple(f'{side}-{scenario}' for scenario in SCENARIOS for side in ('generated', 'interp')))
    if isinstance(runs, str):
        return 1, runs
    ok, lines = True, []
    for scenario in SCENARIOS:
        passed, text = judge(scenario, runs[f'generated-{scenario}'], runs[f'interp-{scenario}'])
        ok = ok and passed
        lines += text
    return (0 if ok else 1), '\n'.join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('--without-fix', action='store_true', help='the engine without the patches of this fix: the control run, which must fail')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'gba-irq-return-selftest')
    parser.add_argument('--keep', action='store_true')
    args = parser.parse_args(argv)
    work = args.work.resolve()
    code, output = build_and_run(work, not args.without_fix)
    print(output.rstrip())
    if not args.keep and code == 0:
        shutil.rmtree(work, ignore_errors=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
