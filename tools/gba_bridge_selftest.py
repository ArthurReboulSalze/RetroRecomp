"""The interpreter bridge against the interpreter, cycle for cycle, without a ROM or a BIOS (docs/GAME_BOY_ADVANCE.md; our patches of gba_patches.py).

    python -B tools/gba_bridge_selftest.py [--without-fix]

A bridged routine (the code a game runs that no generated function covers) must run exactly as the reference interpreter runs it. An authored Thumb routine
in work RAM starts DMA3 (256 words) while a sound FIFO is fed by DMA1 on timer 0, writes the FIFO register, and reads timer 0 in a loop. It is run once
through the engine's self-heal bridge (`runtime_bridge_interpret`) and once through the force-interpreter (`runtime_force_interp_step`), from the same
fresh machine; every instruction's fingerprint (guest cycle, PC, status and registers), the work RAM and the mixed sound must be equal.
`--without-fix` stages the engine with every patch except the bridge's (the control: it must fail). Needs the pinned engine in .deps and a compiler.
"""
from __future__ import annotations

import argparse
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

FIX_MARK = 'bridge data accesses'

PROGRAM = r'''#include "gba_bus.h"
#include "gba_ppu.h"
#include "runtime_arm.h"
#include "runtime_bus_bridge.h"
#include "runtime_context.h"

#include <cstdint>
#include <cstdio>
#include <cstring>
#include <memory>
#include <vector>


namespace {

constexpr uint32_t kCode = 0x03000100u, kStop = 0x03000000u;

// A small Thumb assembler of the few instructions used, with a literal pool after the code.
struct Asm {
    std::vector<uint16_t> code;
    std::vector<uint32_t> pool;
    std::vector<std::pair<size_t, size_t>> uses;      // instruction index, pool index
    void ldr_lit(int rd, uint32_t value) { uses.push_back({code.size(), pool.size()}); pool.push_back(value); code.push_back(uint16_t(0x4800 | (rd << 8))); }
    void str(int rd, int rn, int word) { code.push_back(uint16_t(0x6000 | (word << 6) | (rn << 3) | rd)); }
    void ldrh(int rd, int rn) { code.push_back(uint16_t(0x8800 | (rn << 3) | rd)); }
    void movs(int rd, int imm) { code.push_back(uint16_t(0x2000 | (rd << 8) | imm)); }
    void adds(int rd, int rn, int rm) { code.push_back(uint16_t(0x1800 | (rm << 6) | (rn << 3) | rd)); }
    void subs(int rd, int imm) { code.push_back(uint16_t(0x3800 | (rd << 8) | imm)); }
    void bne(size_t target) { int off = int(target) - int(code.size()) - 2; code.push_back(uint16_t(0xD100 | (off & 0xFF))); }
    void bx_lr() { code.push_back(0x4770); }
    std::vector<uint16_t> finish() {
        if (code.size() & 1) code.push_back(0x46C0);        // nop: the pool is word aligned
        const size_t base = code.size();
        for (auto [at, p] : uses) {
            const uint32_t pc = kCode + uint32_t(at) * 2u;
            const uint32_t lit = kCode + uint32_t(base) * 2u + uint32_t(p) * 4u;
            code[at] |= uint16_t((lit - ((pc + 4u) & ~3u)) / 4u);
        }
        for (uint32_t v : pool) { code.push_back(uint16_t(v & 0xFFFF)); code.push_back(uint16_t(v >> 16)); }
        return code;
    }
};

std::vector<uint16_t> routine() {
    Asm a;
    a.ldr_lit(0, 0x040000D4u);                  // DMA3SAD
    a.ldr_lit(1, 0x02001000u); a.str(1, 0, 0);
    a.ldr_lit(1, 0x02002000u); a.str(1, 0, 1);
    a.ldr_lit(5, 0x04000100u);                  // TM0 counter
    a.ldr_lit(2, 0x040000A0u);                  // FIFO A
    a.ldr_lit(7, 0x02003000u);
    a.movs(3, 0);
    a.movs(6, 240);
    const size_t loop = a.code.size();
    a.ldr_lit(1, 0x84000100u); a.str(1, 0, 2);  // DMA3: 256 words, immediate: it steals the bus here
    a.ldrh(4, 5); a.adds(3, 3, 4);              // the timer right after: a late steal moves what is read
    a.str(1, 2, 0);                             // a write of the sound FIFO
    a.ldrh(4, 5); a.adds(3, 3, 4);
    a.str(3, 7, 0);
    a.subs(6, 1);
    a.bne(loop);
    a.bx_lr();
    return a.finish();
}

struct Result {
    std::vector<uint8_t> trace;
    uint64_t cycles = 0, audio = 0;
    uint64_t memory = 0;
};

uint64_t fnv(const uint8_t* p, size_t n, uint64_t h = 1469598103934665603ull) {
    for (size_t i = 0; i < n; ++i) h = (h ^ p[i]) * 1099511628211ull;
    return h;
}

Result run(bool bridge, const char* trace_path) {
    auto bus = std::make_unique<gba::GbaBus>();
    auto ppu = std::make_unique<gba::GbaPpu>();
    bus->io().set_bus(bus.get());
    bus->io().set_ppu(ppu.get());
    const auto code = routine();
    for (size_t i = 0; i < code.size(); ++i) bus->write16(kCode + uint32_t(i) * 2u, code[i]);
    for (uint32_t i = 0; i < 512; ++i) bus->write32(0x02000000u + i * 4u, i * 0x01030507u);     // sound samples
    for (uint32_t i = 0; i < 256; ++i) bus->write32(0x02001000u + i * 4u, ~i * 0x00010001u);    // the DMA3 source
    gbarecomp::set_active_bus(bus.get());
    gbarecomp::set_active_ppu(ppu.get());
    runtime_init(bus.get());
    g_cpu = {};
    // Sound on: FIFO A by DMA1 on timer 0, timer 0 running fast.
    bus->write16(0x04000084u, 0x0080u);
    bus->write16(0x04000082u, 0x0B04u);
    bus->write32(0x040000BCu, 0x02000000u);
    bus->write32(0x040000C0u, 0x040000A0u);
    bus->write16(0x040000C6u, 0xB640u);
    bus->write16(0x04000100u, 0xFF40u);
    bus->write16(0x04000102u, 0x0080u);
    g_cpu.cpsr = 0x1Fu | 0x20u;                 // system mode, Thumb
    g_cpu.R[13] = 0x03007F00u;
    g_cpu.R[14] = kStop | 1u;
    g_cpu.R[15] = kCode;
    g_runtime_insn_trace = 1;
    runtime_fp_reset();
    if (bridge) {
        runtime_bridge_interpret(kCode, true, kStop, 100000u);
    } else {
        for (unsigned guard = 0; guard < 100000u && (g_cpu.R[15] & ~1u) != kStop; ++guard) runtime_force_interp_step();
    }
    g_runtime_insn_trace = 0;
    Result r;
    r.cycles = g_runtime_cycles;
    r.audio = bus->audio().audio_hash();
    r.memory = fnv(bus->ewram_ptr(), 256 * 1024);
    r.memory = fnv(bus->iwram_ptr(), 32 * 1024, r.memory);
    runtime_fp_save_file(trace_path);
    if (FILE* f = std::fopen(trace_path, "rb")) {
        uint8_t chunk[65536];
        for (size_t got; (got = std::fread(chunk, 1, sizeof chunk, f)) > 0;) r.trace.insert(r.trace.end(), chunk, chunk + got);
        std::fclose(f);
    }
    gbarecomp::set_active_bus(nullptr);
    gbarecomp::set_active_ppu(nullptr);
    runtime_shutdown();
    return r;
}

}  // namespace

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const bool bridge = std::strcmp(argv[1], "bridge") == 0;      // each mode in a process of its own: the runtime's counters are global
    const Result r = run(bridge, bridge ? "bridge.fp" : "interp.fp");
    std::printf("cycles %llu memory %016llx audio %016llx\n", static_cast<unsigned long long>(r.cycles),
                static_cast<unsigned long long>(r.memory), static_cast<unsigned long long>(r.audio));
    return 0;
}
'''

# The project of one self-test program linked to the staged engine's runtime (tools/gba_irq_return_selftest.py builds its own with it).
CMAKE = '''cmake_minimum_required(VERSION 3.20)
project(@TARGET@ C CXX)
set(CMAKE_CXX_STANDARD 20)
set(GBARECOMP_COMPILER_CACHE OFF CACHE STRING "")
add_subdirectory("@ENGINE@" engine EXCLUDE_FROM_ALL)
add_executable(@TARGET@ main.cpp "@ENGINE@/tools/bios_smoke/dispatch_stub.cpp")
target_include_directories(@TARGET@ PRIVATE "@ENGINE@/src/debug")
target_link_gbarecomp_runtime_stack(@TARGET@)
'''


HEADER, ENTRY = 16, 80          # the fingerprint file: 16 bytes, then one entry an instruction (cycle, pc, status, 16 registers)


def compare(bridged, stepped) -> tuple[int, str]:
    (cycles_a, memory_a, audio_a), trace_a = bridged
    (cycles_b, memory_b, audio_b), trace_b = stepped
    a, b = ((len(trace) - HEADER) // ENTRY for trace in (trace_a, trace_b))
    first = next((i for i in range(min(a, b)) if trace_a[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY] != trace_b[HEADER + i * ENTRY:HEADER + (i + 1) * ENTRY]), None)
    lines = [f'instructions: bridge {a}, interpreter {b}; cycles {cycles_a} and {cycles_b}']
    if first is not None:
        x, y = (int.from_bytes(trace[HEADER + first * ENTRY:HEADER + first * ENTRY + 8], 'little') for trace in (trace_a, trace_b))
        lines.append(f'first differing instruction {first}: cycle {x} bridged, {y} interpreted')
    checks = [(a > 2000 and a == b, 'both runs execute the whole routine'), (first is None, 'every instruction at the same cycle with the same registers'),
              (cycles_a == cycles_b, 'the same total of guest cycles'), (memory_a == memory_b, 'the same work RAM'), (audio_a == audio_b, 'the same mixed sound')]
    lines += [('ok   ' if ok else 'FAIL ') + what for ok, what in checks]
    return (0 if all(ok for ok, _ in checks) else 1), '\n'.join(lines)


def build(work: Path, with_fix: bool, *, program: str = PROGRAM, mark: str = FIX_MARK, target: str = 'gba_bridge') -> tuple[Path, Path]:
    """Stage the engine (without the patches whose note starts with `mark` when `with_fix` is false) and build `program` against its runtime.
    Returns the folder the runs work in and the program."""
    from retrorecomp import gba_engine, gba_patches
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs
    checkout = gba_engine.checkout_path()
    if not (checkout / 'CMakeLists.txt').is_file():
        raise SystemExit('the pinned engine is not in .deps (convert one Game Boy Advance game first)')
    folder = work / ('fixed' if with_fix else 'without')
    patches = gba_patches.PATCHES if with_fix else tuple(p for p in gba_patches.PATCHES if not p[3].startswith(mark))
    stage = folder / 'stage'
    gba_engine.stage(stage, checkout, patches, gba_patches.ADDED_FILES)
    engine = stage / 'engine'
    stub = engine / 'tools' / 'bios_smoke' / 'dispatch_stub.cpp'
    if not stub.is_file():                         # the staged copy leaves out what a game build never reads
        stub.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(checkout / 'tools' / 'bios_smoke' / 'dispatch_stub.cpp', stub)
    project = folder / 'project'
    project.mkdir(parents=True, exist_ok=True)
    (project / 'main.cpp').write_text(program, encoding='utf-8', newline='')
    (project / 'CMakeLists.txt').write_text(CMAKE.replace('@ENGINE@', engine.as_posix()).replace('@TARGET@', target), encoding='utf-8', newline='')
    cmake, generator = toolchain()
    out = folder / 'build'
    run([cmake, '-S', project, '-B', out, '-G', generator, '-DCMAKE_BUILD_TYPE=Release'], log=folder / 'configure.log', timeout=900)
    run([cmake, '--build', out, '--target', target, '--parallel', build_jobs()], log=folder / 'build.log', timeout=2400)
    return folder, build_executable(out, target)


def run_modes(folder: Path, program: Path, modes) -> dict | str:
    """Run the program once per mode, each in a process of its own (the runtime's counters are global): `{mode: ((cycles, memory, audio), fingerprint
    file)}`, or the reason a run failed."""
    import subprocess

    from retrorecomp.conversion_common import spawn
    runs = {}
    for mode in modes:
        result = spawn([program, mode], cwd=folder, phase='native_runs', stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=300)
        found = re.search(r'cycles (\d+) memory ([0-9a-f]+) audio ([0-9a-f]+)', result.stdout)
        if result.returncode or not found:
            return f'FAIL the {mode} run ended with code {result.returncode}: {result.stdout[-2000:]}'
        runs[mode] = (found.groups(), (folder / f'{mode}.fp').read_bytes())
    return runs


def build_and_run(work: Path, with_fix: bool) -> tuple[int, str]:
    folder, program = build(work, with_fix)
    runs = run_modes(folder, program, ('bridge', 'interp'))
    if isinstance(runs, str):
        return 1, runs
    return compare(runs['bridge'], runs['interp'])


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('--without-fix', action='store_true', help='the engine without the bridge patches: the control run, which must fail')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'gba-bridge-selftest')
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
