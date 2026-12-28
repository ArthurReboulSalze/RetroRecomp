"""Four rules of the generated code against the interpreter, without a ROM or the player's BIOS (docs/GAME_BOY_ADVANCE.md; gba_patches.py).

    python -B tools/gba_dispatch_selftest.py [--without alignment|stack|switch|mode]

A small cartridge is authored here (ARM and Thumb words, no game's bytes), the engine's own recompiler turns it into C++, and each case runs once in
that generated code and once in the engine's interpreter. Every instruction's fingerprint (guest cycle, PC, status, registers) must be equal, and:
- `alignment`: a jump into ARM state whose address has bit 1 set runs the word below it, as the ARM7TDMI fetches it (BX from Thumb and from ARM, LDR PC,
  LDM of R15 alone and with another register, MOV PC, the return of an exception);
- `stack`: a loop closed by a Thumb `bl` its code never returns through runs to its end, in the main code and in an interrupt handler, although each turn
  leaves an entry on the 1,024-entry call-return stack;
- `switch`: an interrupt handler that returns to other code with other registers (a thread switch) leaves the interrupted loop for good, whichever of its
  instructions was interrupted, and the new code finds the registers the handler left;
- `mode`: a write that clears the mode field of the CPSR leaves user mode (bit 4 is always 1).
`--without` stages the engine without the patches of one rule (the control: it must fail). Needs the pinned engine in .deps and a compiler.
"""
from __future__ import annotations

import argparse
import importlib.util
import re
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
_SPEC = importlib.util.spec_from_file_location('gba_bridge_selftest', ROOT / 'tools' / 'gba_bridge_selftest.py')
bridge = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(bridge)

MARKS = {'alignment': 'ARM fetch alignment', 'stack': 'Call-return stack full', 'switch': 'Thread switch in an interrupt',
         'mode': 'Mode bit 4 of the CPSR'}
LEANS_ON = {'stack': ('switch',)}                # the unwinding of a full stack is what a thread switch uses

# The authored cartridge, read by both programs. Each case: where it starts, the word it must land on, and the `b .` that ends it.
CARTRIDGE = r'''#pragma once
#include <cstdint>
#include <cstring>
#include <vector>

struct Case { const char* name; uint32_t start; bool thumb; uint32_t landing, stop; bool stop_thumb; };
constexpr uint32_t kBase = 0x08000000u, kLoop = 0x08001000u, kHandler = 0x08001100u, kSwitch = 0x08001180u, kThread = 0x080011B0u;
constexpr Case kCases[] = {
    {"thumb_bx_pc",  0x08000202u, true,  0x08000204u, 0x08000208u, false},
    {"thumb_bx_reg", 0x08000240u, true,  0x08000250u, 0x08000254u, false},
    {"arm_bx",       0x08000280u, false, 0x08000290u, 0x08000294u, false},
    {"arm_ldr",      0x080002C0u, false, 0x080002D0u, 0x080002D4u, false},
    {"arm_ldm_pc",   0x08000300u, false, 0x08000310u, 0x08000314u, false},
    {"arm_ldm_more", 0x08000340u, false, 0x08000350u, 0x08000354u, false},
    {"arm_mov",      0x08000380u, false, 0x08000390u, 0x08000394u, false},
    {"arm_return",   0x080003C0u, false, 0x080003D0u, 0x080003D4u, false},
    {"arm_msr",      0x08000400u, false, 0x08000404u, 0x08000408u, false},
    {"loop",         kLoop,       true,  0u,          0x0800101Eu, true},
    {"handler",      kLoop,       true,  0u,          0x0800101Eu, true},
    {"switch0",      kLoop,       true,  0u,          0x080011BCu, false},
    {"switch1",      kLoop,       true,  0u,          0x080011BCu, false},
    {"switch2",      kLoop,       true,  0u,          0x080011BCu, false},
    {"switch3",      kLoop,       true,  0u,          0x080011BCu, false},
    {"switch4",      kLoop,       true,  0u,          0x080011BCu, false},
    {"switch5",      kLoop,       true,  0u,          0x080011BCu, false},
    {"switch6",      kLoop,       true,  0u,          0x080011BCu, false},
    {"switch7",      kLoop,       true,  0u,          0x080011BCu, false},
};

inline std::vector<uint8_t> cartridge() {
    std::vector<uint8_t> image(0x2000, 0);
    auto h = [&](uint32_t at, uint16_t v) { image[at - kBase] = uint8_t(v); image[at - kBase + 1] = uint8_t(v >> 8); };
    auto w = [&](uint32_t at, uint32_t v) { h(at, uint16_t(v)); h(at + 2, uint16_t(v >> 16)); };
    auto bl = [&](uint32_t at, uint32_t to) {
        const int32_t off = int32_t(to - (at + 4u));
        h(at, uint16_t(0xF000u | ((off >> 12) & 0x7FF)));
        h(at + 2, uint16_t(0xF800u | ((off >> 1) & 0x7FF)));
    };
    for (const Case& c : kCases) if (c.landing) { w(c.landing, 0xE2800001u); w(c.stop, 0xEAFFFFFEu); }     // add r0, r0, #1; b .
    h(0x08000202u, 0x4778u);        // bx  pc            PC reads 0x08000206: bit 1 set
    h(0x08000240u, 0x4708u);        // bx  r1
    w(0x08000280u, 0xE12FFF11u);    // bx  r1
    w(0x080002C0u, 0xE592F000u);    // ldr pc, [r2]
    w(0x08000300u, 0xE8BD8000u);    // ldmia sp!, {pc}
    w(0x08000340u, 0xE8BD8010u);    // ldmia sp!, {r4, pc}
    w(0x08000380u, 0xE1A0F001u);    // mov pc, r1
    w(0x080003C0u, 0xE1B0F00Eu);    // movs pc, lr       (supervisor mode)
    w(0x08000400u, 0xE129F000u);    // msr cpsr_cf, r0   r0 = 0x40000000: Z set, the mode field cleared
    // r6 turns of a loop closed by `bl`: its head jumps through a register, so the recompiler cannot prove the link value dead.
    h(0x08001000u, 0x4801u);        // ldr  r0, [pc, #4]
    h(0x08001002u, 0x4687u);        // mov  pc, r0
    w(0x08001008u, 0x08001010u);
    h(0x08001010u, 0x3501u);        // adds r5, #1
    h(0x08001012u, 0x3E01u);        // subs r6, #1
    h(0x08001014u, 0xD001u);        // beq  0x0800101A
    bl(0x08001016u, kLoop);
    h(0x0800101Au, 0x4638u);        // mov  r0, r7       where to go at the end
    h(0x0800101Cu, 0x4700u);        // bx   r0
    h(0x0800101Eu, 0xE7FEu);        // b    .            the main code's end
    // The interrupt handler: the timer is acknowledged and stopped, then the same loop runs for 1,500 turns.
    w(0x08001100u, 0xE92D50FFu);    // stmdb sp!, {r0-r7, r12, lr}
    w(0x08001104u, 0xE3A00301u);    // mov  r0, #0x04000000
    w(0x08001108u, 0xE2800C02u);    // add  r0, r0, #0x200
    w(0x0800110Cu, 0xE3A01008u);    // mov  r1, #8
    w(0x08001110u, 0xE1C010B2u);    // strh r1, [r0, #2]  IF
    w(0x08001114u, 0xE3A01000u);    // mov  r1, #0
    w(0x08001118u, 0xE1C010B0u);    // strh r1, [r0]      IE
    w(0x0800111Cu, 0xE3A05000u);    // mov  r5, #0
    w(0x08001120u, 0xE3A06E5Du);    // mov  r6, #1488
    w(0x08001124u, 0xE28F7004u);    // add  r7, pc, #4    0x08001130
    w(0x08001128u, 0xE59F1010u);    // ldr  r1, [pc, #16] 0x08001140
    w(0x0800112Cu, 0xE12FFF11u);    // bx   r1
    w(0x08001130u, 0xE3A02403u);    // mov  r2, #0x03000000
    w(0x08001134u, 0xE5825000u);    // str  r5, [r2]      the turns run in the handler
    w(0x08001138u, 0xE8BD50FFu);    // ldmia sp!, {r0-r7, r12, lr}
    w(0x0800113Cu, 0xE25EF004u);    // subs pc, lr, #4
    w(0x08001140u, kLoop | 1u);
    // The handler of the thread switch: acknowledged, then the return goes to ARM code with other registers, never back to the loop.
    w(0x08001180u, 0xE3A00301u);    // mov  r0, #0x04000000
    w(0x08001184u, 0xE2800C02u);    // add  r0, r0, #0x200
    w(0x08001188u, 0xE3A01008u);    // mov  r1, #8
    w(0x0800118Cu, 0xE1C010B2u);    // strh r1, [r0, #2]  IF
    w(0x08001190u, 0xE3A01000u);    // mov  r1, #0
    w(0x08001194u, 0xE1C010B0u);    // strh r1, [r0]      IE
    w(0x08001198u, 0xE3A0101Fu);    // mov  r1, #0x1F     system mode, ARM
    w(0x0800119Cu, 0xE169F001u);    // msr  spsr_cf, r1
    w(0x080011A0u, 0xE3A0105Au);    // mov  r1, #0x5A
    w(0x080011A4u, 0xE3A0C033u);    // mov  r12, #0x33
    w(0x080011A8u, 0xE28FE004u);    // add  lr, pc, #4    kThread + 4
    w(0x080011ACu, 0xE25EF004u);    // subs pc, lr, #4
    w(0x080011B0u, 0xE2811001u);    // add  r1, r1, #1    kThread
    w(0x080011B4u, 0xE3A02403u);    // mov  r2, #0x03000000
    w(0x080011B8u, 0xE5821000u);    // str  r1, [r2]
    w(0x080011BCu, 0xEAFFFFFEu);    // b    .
    return image;
}
'''

GENERATOR = r'''#include "cartridge.h"
#include "emit_function.h"
#include "function_finder.h"

#include <algorithm>
#include <cstdio>
#include <map>
#include <string>
#include <unordered_map>

// The recompiler's own finder and emitter over the authored cartridge: one C++ file with the functions and the dispatch table.
int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const auto image = cartridge();
    using namespace gbarecomp;
    FunctionFinder finder(image.data(), image.size(), kBase);
    finder.set_static_resume_all(true);
    for (const Case& c : kCases) {
        finder.add_seed(FunctionSeed{c.start, c.thumb ? CpuMode::Thumb : CpuMode::Arm, {}});
        // Only `bx pc` has a target the finder can know by itself.
        if (c.landing && std::string(c.name) != "thumb_bx_pc") finder.add_seed(FunctionSeed{c.landing, CpuMode::Arm, {}});
    }
    finder.add_seed(FunctionSeed{0x08001010u, CpuMode::Thumb, {}});
    finder.add_seed(FunctionSeed{0x0800101Eu, CpuMode::Thumb, {}});
    for (uint32_t at : {kHandler, kSwitch, kThread}) finder.add_seed(FunctionSeed{at, CpuMode::Arm, {}});
    finder.run();
    std::unordered_map<uint64_t, std::string> names;
    std::map<uint64_t, std::pair<std::string, bool>> table;
    auto key = [](uint32_t at, bool thumb) { return (uint64_t(at) << 1) | (thumb ? 1u : 0u); };
    for (const auto& fn : finder.functions()) {
        char name[32];
        const bool thumb = fn.mode == CpuMode::Thumb;
        std::snprintf(name, sizeof name, "gf_%c_%08X", thumb ? 't' : 'a', fn.addr);
        names[key(fn.addr, thumb)] = name;
        table[key(fn.addr, thumb)] = {name, false};
    }
    for (const auto& fn : finder.functions())
        for (uint32_t at : fn.alias_entries) table.insert({key(at, fn.mode == CpuMode::Thumb), {names[key(fn.addr, fn.mode == CpuMode::Thumb)], true}});
    FILE* out = std::fopen(argv[1], "wb");
    if (!out) return 3;
    std::fputs("#include \"runtime_arm.h\"\n#include <cstdint>\n", out);
    for (const auto& [_, name] : names) std::fprintf(out, "void %s(void);\n", name.c_str());
    for (const auto& fn : finder.functions()) {
        std::fprintf(out, "void %s(void) {\n", names[key(fn.addr, fn.mode == CpuMode::Thumb)].c_str());
        emit_function_body(out, fn, image.data(), image.size(), kBase, names);
        std::fputs("}\n", out);
    }
    std::fputs("struct DispatchEntry { uint32_t addr; uint8_t thumb; uint8_t resume; void (*fn)(void); };\n"
               "extern \"C\" const DispatchEntry kDispatchTable[] = {\n", out);
    for (const auto& [at, entry] : table)
        std::fprintf(out, "    {0x%08Xu, %uu, %uu, %s},\n", unsigned(at >> 1), unsigned(at & 1), entry.second ? 1u : 0u, entry.first.c_str());
    std::fprintf(out, "};\nextern \"C\" const unsigned kDispatchTableLen = %uu;\n", unsigned(table.size()));
    return std::fclose(out) ? 4 : 0;
}
'''

PROGRAM = r'''#include "cartridge.h"
#include "gba_bios.h"
#include "gba_bus.h"
#include "gba_ppu.h"
#include "runtime_arm.h"
#include "runtime_bus_bridge.h"
#include "runtime_context.h"

#include <cstdio>
#include <memory>
#include <string>

#ifdef RR_WITHOUT_STACK
static void runtime_call_return_unwound() {}
#endif

int main(int argc, char** argv) {
    if (argc < 2) return 2;
    const std::string mode = argv[1];                       // generated-loop, interp-arm_bx, ...
    const auto dash = mode.find('-');
    const bool generated = mode.substr(0, dash) == "generated";
    const std::string name = mode.substr(dash + 1);
    const Case* found = nullptr;
    for (const Case& c : kCases) if (name == c.name) found = &c;
    if (!found) return 2;

    // The authored BIOS: its interrupt vector goes to one of the cartridge's handlers.
    std::vector<uint8_t> bios_image(16 * 1024, 0);
    auto put = [&](uint32_t at, uint32_t word) { for (int i = 0; i < 4; ++i) bios_image[at + i] = uint8_t(word >> (8 * i)); };
    put(0x18, 0xE51FF004u);                                 // ldr pc, [pc, #-4]
    const bool switches = name.rfind("switch", 0) == 0;
    put(0x1C, switches ? kSwitch : kHandler);
    static gba::GbaBios bios;
    std::string error;
    if (!bios.load_from_bytes(bios_image.data(), bios_image.size(), "", &error)) { std::printf("bios: %s\n", error.c_str()); return 3; }
    const auto image = cartridge();
    auto bus = std::make_unique<gba::GbaBus>();
    auto ppu = std::make_unique<gba::GbaPpu>();
    bus->set_bios(&bios);
    bus->set_rom(image.data(), image.size());
    bus->io().set_bus(bus.get());
    bus->io().set_ppu(ppu.get());
    gbarecomp::set_active_bus(bus.get());
    gbarecomp::set_active_ppu(ppu.get());
    runtime_init(bus.get());
    g_force_interp = generated ? 0 : 1;
    g_cpu = {};
    g_cpu.cpsr = 0x1Fu | (found->thumb ? 0x20u : 0u);
    g_cpu.banked_sp[ARM_BANK_IRQ] = 0x03007FA0u;
    g_cpu.R[13] = 0x03007F00u;
    g_cpu.R[15] = found->start;
    if (found->landing) {
        const uint32_t target = found->landing | 2u;        // bit 1 set, bit 0 clear: ARM state, a word address after the fetch
        g_cpu.R[0] = 0x40000000u;
        g_cpu.R[1] = target;
        g_cpu.R[2] = 0x02000000u;
        g_cpu.R[13] = name == "arm_ldm_more" ? 0x02000010u : 0x02000020u;
        bus->write32(0x02000000u, target);
        bus->write32(0x02000010u, 0x1234u);
        bus->write32(0x02000014u, target);
        bus->write32(0x02000020u, target);
        if (name == "arm_return") {
            g_cpu.cpsr = 0x13u | 0x80u;
            g_cpu.banked_spsr[ARM_BANK_SUPERVISOR] = 0x1Fu;
            g_cpu.R[14] = target;
        }
    } else {
        g_cpu.R[6] = 3000u;                                 // turns: about three times what the call-return stack holds
        g_cpu.R[7] = 0x0800101Fu;
        if (name != "loop") {                               // timer 0 overflows once, deep in the loop: at another instruction of it for each switch
            bus->write16(0x04000200u, 0x0008u);
            bus->write16(0x04000208u, 0x0001u);
            bus->write16(0x04000100u, uint16_t(0x4000u + (switches ? 5 * (name.back() - '0') : 0)));
            bus->write16(0x04000102u, 0x00C0u);
        }
    }
    g_runtime_insn_trace = 1;
    runtime_fp_reset();
    unsigned dispatches = 0;
    for (int at_stop = 0; at_stop < 2 && dispatches < 2000000u; ++dispatches) {      // twice there: the `b .` itself has run in both modes
        if (generated) runtime_dispatch(g_cpu.R[15]);
        else runtime_force_interp_step();
        runtime_call_return_unwound();
        at_stop = (g_cpu.R[15] & ~1u) == found->stop ? at_stop + 1 : 0;
    }
    g_runtime_insn_trace = 0;
    runtime_fp_save_file((mode + ".fp").c_str());
    std::printf("cycles %llu memory %016llx audio %016llx\n", static_cast<unsigned long long>(g_runtime_cycles),
                static_cast<unsigned long long>((uint64_t(g_cpu.R[5]) << 32) | bus->read32(0x03000000u)), static_cast<unsigned long long>(g_cpu.R[0]));
    return 0;
}
'''

CMAKE = '''cmake_minimum_required(VERSION 3.20)
project(gba_dispatch C CXX)
set(CMAKE_CXX_STANDARD 20)
set(GBARECOMP_COMPILER_CACHE OFF CACHE STRING "")
add_subdirectory("@ENGINE@" engine EXCLUDE_FROM_ALL)
add_executable(gba_dispatch_gen gen.cpp)
target_link_libraries(gba_dispatch_gen PRIVATE gbarecomp_recompile_core)
if(WIN32 AND NOT MSVC)
    target_link_options(gba_dispatch_gen PRIVATE -static)
endif()
add_custom_command(OUTPUT "${CMAKE_CURRENT_BINARY_DIR}/funcs.cpp" COMMAND gba_dispatch_gen "${CMAKE_CURRENT_BINARY_DIR}/funcs.cpp" DEPENDS gba_dispatch_gen)
add_executable(gba_dispatch main.cpp "${CMAKE_CURRENT_BINARY_DIR}/funcs.cpp")
target_include_directories(gba_dispatch PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}" "@ENGINE@/src/debug")
@DEFINE@
target_link_gbarecomp_runtime_stack(gba_dispatch)
'''

HEADER, ENTRY = bridge.HEADER, bridge.ENTRY
ALIGNMENT = {'thumb_bx_pc': 0x204, 'thumb_bx_reg': 0x250, 'arm_bx': 0x290, 'arm_ldr': 0x2D0, 'arm_ldm_pc': 0x310, 'arm_ldm_more': 0x350, 'arm_mov': 0x390,
             'arm_return': 0x3D0, 'arm_msr': 0x404}
LOOPS = {'loop': 0, 'handler': 1488}             # the turns run inside the interrupt handler
SWITCHES = tuple(f'switch{n}' for n in range(8))
THREAD = 0x080011B0
STOP = 0x0800101E


def entries(trace: bytes) -> list[bytes]:
    return [trace[at:at + ENTRY] for at in range(HEADER, len(trace) - ENTRY + 1, ENTRY)]


def pc(entry: bytes) -> int:
    return int.from_bytes(entry[8:12], 'little')


def judge(case: str, generated, interpreted) -> tuple[bool, list[str]]:
    a, b = entries(generated[1]), entries(interpreted[1])
    stop = 0x08000000 + ALIGNMENT[case] + 4 if case in ALIGNMENT else THREAD + 12 if case in SWITCHES else STOP
    ends = [next((i for i, entry in enumerate(side) if pc(entry) == stop), None) for side in (a, b)]
    lines = [f'{case}: {len(a)} instructions generated, {len(b)} interpreted']
    checks = [(None not in ends, 'both runs reach the end')]
    if None not in ends:
        a, b = a[:ends[0] + 1], b[:ends[1] + 1]              # each run repeats the final `b .` as often as its loop asks
        first = next((i for i, (x, y) in enumerate(zip(a, b)) if x != y), None)
        checks.append((first is None and len(a) == len(b), 'every instruction at the same cycle with the same registers'
                       + ('' if first is None else f' (first difference: {pc(a[first]):#x} generated, {pc(b[first]):#x} interpreted)')))
        if case in ALIGNMENT:
            checks.append((len(b) == 3 and pc(b[1]) == 0x08000000 + ALIGNMENT[case], 'the word below the address runs'))
            if case == 'arm_msr':
                checks.append(({int.from_bytes(side[-1][12:16], 'little') for side in (a, b)} == {0x40000010}, 'user mode with Z set, in both'))
        elif case in SWITCHES:
            for side, run, trace in (('generated', generated, a), ('interpreted', interpreted, b)):
                turns, stored = int(run[0][1], 16) >> 32, int(run[0][1], 16) & 0xFFFFFFFF
                left = next((pc(trace[i - 1]) for i, entry in enumerate(trace) if pc(entry) == 0x18), 0)
                checks.append((0 < turns < 3000 and stored == 0x5B and len(trace) > 4 and pc(trace[-4]) == THREAD,
                               f'{side}: the loop is left after {left:#x}, turn {turns}; the thread stores {stored:#x}'))
        else:
            for side, run in (('generated', generated), ('interpreted', interpreted)):
                turns, inside = int(run[0][1], 16) >> 32, int(run[0][1], 16) & 0xFFFFFFFF
                checks.append(((turns, inside) == (3000, LOOPS[case]), f'{side}: {turns} turns, {inside} in the handler'))
    return all(ok for ok, _ in checks), lines + [('  ok   ' if ok else '  FAIL ') + what for ok, what in checks]


def build(work: Path, without: str | None) -> tuple[Path, Path]:
    from retrorecomp import gba_engine, gba_patches
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs
    checkout = gba_engine.checkout_path()
    if not (checkout / 'CMakeLists.txt').is_file():
        raise SystemExit('the pinned engine is not in .deps (convert one Game Boy Advance game first)')
    folder = work / (without or 'fixed')
    left_out = tuple(MARKS[rule] for rule in ((without, *LEANS_ON.get(without, ())) if without else ()))
    patches = tuple(p for p in gba_patches.PATCHES if not p[3].startswith(left_out))
    engine = gba_engine.stage(folder / 'stage', checkout, patches, gba_patches.ADDED_FILES)[0]
    project = folder / 'project'
    project.mkdir(parents=True, exist_ok=True)
    define = 'target_compile_definitions(gba_dispatch PRIVATE RR_WITHOUT_STACK)' if without == 'stack' else ''
    for name, text in {'cartridge.h': CARTRIDGE, 'gen.cpp': GENERATOR, 'main.cpp': PROGRAM,
                       'CMakeLists.txt': CMAKE.replace('@ENGINE@', engine.as_posix()).replace('@DEFINE@', define)}.items():
        (project / name).write_text(text, encoding='utf-8', newline='')
    cmake, generator = toolchain()
    out = folder / 'build'
    run([cmake, '-S', project, '-B', out, '-G', generator, '-DCMAKE_BUILD_TYPE=Release'], log=folder / 'configure.log', timeout=900)
    run([cmake, '--build', out, '--target', 'gba_dispatch', '--parallel', build_jobs()], log=folder / 'build.log', timeout=2400)
    return folder, build_executable(out, 'gba_dispatch')


def build_and_run(work: Path, without: str | None = None) -> tuple[int, str]:
    folder, program = build(work, without)
    lines, good = [], True
    functions = (folder / 'build' / 'funcs.cpp').read_text(encoding='utf-8')
    known = re.search(r'^void gf_a_08000204\(void\) \{', functions, re.MULTILINE) is not None
    lines.append(('ok   ' if known else 'FAIL ') + 'the recompiler finds the ARM code after `bx pc` by itself')
    pushes = 'runtime_call_push_return(0x0800101Au)' in functions
    lines.append(('ok   ' if pushes else 'FAIL ') + 'the loop is closed by a call the recompiler keeps as a call')
    good = known and pushes
    for case in (*ALIGNMENT, *LOOPS, *SWITCHES):
        runs = bridge.run_modes(folder, program, (f'generated-{case}', f'interp-{case}'))
        if isinstance(runs, str):
            good = False
            lines.append(f'{case}: {runs}')
            continue
        passed, text = judge(case, runs[f'generated-{case}'], runs[f'interp-{case}'])
        good = good and passed
        lines += text
    return (0 if good else 1), '\n'.join(lines)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('--without', choices=tuple(MARKS), help='the engine without the patches of one rule: the control run, which must fail')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'gba-dispatch-selftest')
    parser.add_argument('--keep', action='store_true')
    args = parser.parse_args(argv)
    work = args.work.resolve()
    code, output = build_and_run(work, args.without)
    print(output.rstrip())
    if not args.keep and code == 0:
        shutil.rmtree(work, ignore_errors=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
