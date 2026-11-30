"""The return from an interrupt in generated code against the interpreter, without a ROM or the player's BIOS (docs/GAME_BOY_ADVANCE.md; gba_patches.py).

    python -B tools/gba_irq_return_selftest.py [--without-fix]

Two interrupt sources are pending when a small Thumb loop in work RAM starts. An authored BIOS handler (a few ARM instructions written here, not
Nintendo's) acknowledges the lowest pending source and returns with `subs pc, lr, #4`; the second source is still pending at that return, so the
ARM7TDMI takes it before the next instruction of the loop. The return is run once as the generated code makes it (the codegen's sequence: tick, then
`runtime_exception_return`, through a function-entry hook at the return's address) and once by the engine's interpreter; every instruction's
fingerprint (guest cycle, PC, status and registers) must be equal, and the loop must not run between the two interrupts.
`--without-fix` stages the engine without the IRQ return patches (the control: it must fail). Needs the pinned engine in .deps and a compiler.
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

FIX_MARK = 'IRQ return'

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

extern "C" unsigned long long g_runtime_irq_entries;

namespace {

constexpr uint32_t kLoop = 0x03000100u, kReturn = 0x0000013Cu;

// The authored BIOS: at the IRQ vector, acknowledge the lowest pending source (IF), then branch to the return at 0x13C.
std::vector<uint8_t> bios_image() {
    std::vector<uint8_t> image(16 * 1024, 0);
    auto put = [&](uint32_t at, uint32_t word) { for (int i = 0; i < 4; ++i) image[at + i] = uint8_t(word >> (8 * i)); };
    put(0x18, 0xE3A00301u);     // mov  r0, #0x04000000
    put(0x1C, 0xE2800C02u);     // add  r0, r0, #0x200
    put(0x20, 0xE1D010B2u);     // ldrh r1, [r0, #2]       IF
    put(0x24, 0xE2612000u);     // rsb  r2, r1, #0
    put(0x28, 0xE0011002u);     // and  r1, r1, r2         the lowest pending source
    put(0x2C, 0xE1C010B2u);     // strh r1, [r0, #2]       acknowledged
    put(0x30, 0xEA000041u);     // b    0x13C
    put(kReturn, 0xE25EF004u);  // subs pc, lr, #4
    return image;
}

// The return as the code generator emits it for `subs pc, lr, #4` in IRQ mode (bios_recompiled.cpp): the tick of the instruction, then the restore.
int generated_return(uint32_t, int, ArmCpuState*) {
    g_cpu.R[15] = kReturn;
    if (g_runtime_insn_trace) runtime_insn_fp();
    const uint32_t target = g_cpu.R[14] - 4u;
    runtime_tick(3u + runtime_exception_return_refill(target));
    runtime_exception_return(target);
    return 1;
}

struct Result { uint64_t cycles = 0, memory = 0, audio = 0; };

Result run(bool generated, const char* trace_path) {
    static gba::GbaBios bios;
    const auto image = bios_image();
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
        gba_mod_register_function_entry_plugin("irq-return", kReturn, 0, generated_return);
        gba_mod_set_function_hook_enabled("irq-return", 1);
    }
    g_force_interp = 1;                         // the handler body is interpreted in both runs: only the return differs
    g_cpu = {};
    g_cpu.cpsr = 0x1Fu | 0x20u;                 // system mode, Thumb, interrupts enabled
    g_cpu.R[13] = 0x03007F00u;
    g_cpu.R[15] = kLoop;
    bus->write16(0x04000200u, 0x0003u);         // IE: VBlank and HBlank
    bus->write16(0x04000208u, 0x0001u);         // IME
    bus->io().request_irq(gba::GbaIo::IrqVBlank);
    bus->io().request_irq(gba::GbaIo::IrqHBlank);
    g_runtime_insn_trace = 1;
    runtime_fp_reset();
    for (int step = 0; step < 64; ++step) runtime_force_interp_step();
    g_runtime_insn_trace = 0;
    Result r;
    r.cycles = g_runtime_cycles;
    r.memory = g_cpu.R[3];                      // how many times the loop ran
    r.audio = g_runtime_irq_entries;            // how many interrupts were taken
    runtime_fp_save_file(trace_path);
    gbarecomp::set_active_bus(nullptr);
    gbarecomp::set_active_ppu(nullptr);
    runtime_shutdown();
    return r;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const bool generated = std::strcmp(argv[1], "generated") == 0;
    const Result r = run(generated, generated ? "generated.fp" : "interp.fp");
    std::printf("cycles %llu memory %016llx audio %016llx\n", static_cast<unsigned long long>(r.cycles),
                static_cast<unsigned long long>(r.memory), static_cast<unsigned long long>(r.audio));
    return 0;
}
'''

HEADER, ENTRY = bridge.HEADER, bridge.ENTRY


def entries(trace: bytes) -> list[tuple[int, int]]:
    """(cycle, pc) of every instruction of a fingerprint file."""
    return [(int.from_bytes(trace[o:o + 8], 'little'), int.from_bytes(trace[o + 8:o + 12], 'little'))
            for o in range(HEADER, len(trace) - ENTRY + 1, ENTRY)]


def judge(generated, interpreted) -> tuple[int, str]:
    (cycles_a, loops_a, irqs_a), trace_a = generated
    (cycles_b, loops_b, irqs_b), trace_b = interpreted
    a, b = entries(trace_a), entries(trace_b)
    first = next((i for i in range(min(len(a), len(b))) if trace_a[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY]
                  != trace_b[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY]), None)
    # Between the first return (the first 0x13C) and the second entry at the vector, the loop must not run.
    def between(seq):
        returns = [i for i, (_, pc) in enumerate(seq) if pc == 0x13C]
        vectors = [i for i, (_, pc) in enumerate(seq) if pc == 0x18]
        if not returns or len(vectors) < 2:
            return None
        return sum(1 for _, pc in seq[returns[0] + 1:vectors[1]] if pc >= 0x03000000)
    loop_a, loop_b = between(a), between(b)
    lines = [f'instructions: generated return {len(a)}, interpreter {len(b)}; cycles {int(cycles_a)} and {int(cycles_b)}; '
             f'interrupts taken {int(irqs_a, 16)} and {int(irqs_b, 16)}; loop instructions between the two interrupts {loop_a} and {loop_b}']
    if first is not None:
        lines.append(f'first differing instruction {first}: pc {a[first][1]:#x} at cycle {a[first][0]} (generated), '
                     f'pc {b[first][1]:#x} at cycle {b[first][0]} (interpreter)')
    checks = [(int(irqs_a, 16) == int(irqs_b, 16) == 2, 'both runs take the two interrupts'),
              (loop_b == 0, 'the interpreter takes the second interrupt right at the return'),
              (loop_a == 0, 'the generated return takes it there too'),
              (first is None and len(a) == len(b), 'every instruction at the same cycle with the same registers'),
              (cycles_a == cycles_b and loops_a == loops_b, 'the same guest cycles and the same loop count')]
    lines += [('ok   ' if ok else 'FAIL ') + what for ok, what in checks]
    return (0 if all(ok for ok, _ in checks) else 1), '\n'.join(lines)


def build_and_run(work: Path, with_fix: bool) -> tuple[int, str]:
    return bridge.build_and_run(work, with_fix, program=PROGRAM, mark=FIX_MARK, target='gba_irq_return',
                                modes=('generated', 'interp'), judge=judge)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('--without-fix', action='store_true', help='the engine without the IRQ return patches: the control run, which must fail')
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
