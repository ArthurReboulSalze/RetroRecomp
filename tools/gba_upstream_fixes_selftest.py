"""The three upstream fixes carried as our patches (retrorecomp/gba_patches.py, docs/UPSTREAMS.md), checked without a ROM or a BIOS.

    python -B tools/gba_upstream_fixes_selftest.py [--pinned]

A copy of the pinned engine is staged with our patches (`--pinned`: without any, the control run that must fail), the engine's hardware library is built
with the portable toolchain, and an authored program checks: the "SRAM_F_V" save signature names an SRAM cartridge (synthetic bytes); a semi-transparent
sprite is blended even where a window turns colour effects off, while the window still hides the layer (authored tiles and registers); a masked interrupt
whose bits overlap ends a HALT (the predicate the runtime asks). Needs the pinned engine in .deps (a conversion fetches it) and a C++ compiler.
Exit 0 = every check passed.
"""
from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

PROGRAM = r'''#include "gba_io.h"
#include "gba_ppu.h"
#include "gba_rom_header.h"

#include <array>
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <string>
#include <vector>

// The engine's hardware library refers to the CPU core, and that to the runtime of a converted game: nothing here calls any of it, so the names are enough.
extern "C" {
unsigned long long g_runtime_vblank_starts, g_runtime_cycles;
int g_force_interp;
char g_runtime_waits[4096], kDispatchTable[64], kBiosDispatchTable[64];
unsigned kDispatchTableLen, kBiosDispatchTableLen;
void bus_read_u16() {}
void bus_read_u32() {}
void overlay_try_dispatch() {}
void runtime_bridge_interpret() {}
void runtime_dispatch_miss() {}
void runtime_force_interp_step() {}
void runtime_irq_after_return() {}
void runtime_tick() {}
void runtime_unimplemented_op() {}
}

static int failures = 0;
static void check(bool ok, const char* what) {
    std::printf("%s %s\n", ok ? "ok  " : "FAIL", what);
    if (!ok) ++failures;
}

static void save_signatures() {
    struct Case { const char* text; gba::SaveType type; };
    const Case cases[] = {{"SRAM_F_V103", gba::SaveType::SRAM}, {"SRAM_V112", gba::SaveType::SRAM}, {"EEPROM_V124", gba::SaveType::EEPROM},
                          {"FLASH_V123", gba::SaveType::Flash512}, {"FLASH512_V130", gba::SaveType::Flash512}, {"FLASH1M_V103", gba::SaveType::Flash1M}};
    for (const auto& c : cases) {
        std::vector<uint8_t> rom(64 * 1024, 0);
        std::memcpy(&rom[0x1000], c.text, std::strlen(c.text));
        uint32_t offset = 0;
        std::string matched;
        const auto type = gba::detect_save_type(rom.data(), rom.size(), &offset, &matched);
        check(type == c.type && offset == 0x1000u, (std::string("save signature ") + c.text).c_str());
    }
}

static void store16(uint8_t* dst, uint16_t value) { dst[0] = static_cast<uint8_t>(value); dst[1] = static_cast<uint8_t>(value >> 8); }

static void semi_transparent_sprite_in_a_window() {
    std::array<uint8_t, 0x400> io{}, oam{}, pal{};
    std::vector<uint8_t> vram(0x18000, 0), image(gba::GbaPpu::kMaxFramebufferBytes, 0);
    gba::GbaPpu ppu;
    for (unsigned i = 0; i < 128; ++i) store16(&oam[i * 8], 0x0200);       // every sprite hidden
    store16(&io[0x08], 0x0181);                                             // an opaque blue BG0 behind a red sprite 0
    for (unsigned i = 0; i < 64; ++i) vram[i] = 1;
    for (unsigned i = 0; i < 32; ++i) vram[0x10000 + i] = 0x11;
    store16(&pal[0], 0x03e0);
    store16(&pal[2], 0x7c00);
    store16(&pal[0x202], 0x001f);
    store16(&oam[0], 0x0400);                                               // semi-transparent 8x8 sprite
    store16(&io[0x40], 0x00ff);                                             // window 0 over the whole screen
    store16(&io[0x44], 0x00ff);
    store16(&io[0x4a], 0x001f);
    store16(&io[0x50], 0x0100);                                             // BG0 second target, effect mode off
    store16(&io[0x52], 0x0808);                                             // half and half
    auto pixel = [&](uint16_t winin) {
        store16(&io[0x48], winin);
        ppu.render(image.data(), 0x3140, io.data(), vram.data(), oam.data(), pal.data());
        return &image[(4 * 240 + 4) * 3];
    };
    const uint8_t* p = pixel(0x001f);                                       // the sprite visible, colour effects off in the window
    check(p[0] == 132 && p[1] == 0 && p[2] == 132, "semi-transparent sprite blended where the window turns effects off");
    p = pixel(0x000f);                                                      // the window hides the sprite layer
    check(p[0] == 0 && p[1] == 0 && p[2] == 255, "the window still hides the sprite layer");
    store16(&oam[0], 0);                                                    // an ordinary sprite
    p = pixel(0x001f);
    check(p[0] == 255 && p[1] == 0 && p[2] == 0, "an ordinary sprite is not blended");
}

#ifdef HAVE_HALT_WAKE
static void halt_wake() {
    gba::GbaIo io;
    io.write16(0x200, 0x0001);                                              // IE: VBlank; IME stays 0
    io.write8(0x301, 0x00);                                                 // HALT
    check(io.halted() && !io.halt_wake_pending(), "HALT with nothing pending keeps halting");
    io.request_irq(0x0001);
    check(!io.irq_pending() && io.halt_wake_pending(), "a masked interrupt (IME 0) whose bits overlap ends the HALT");
    gba::GbaIo stop;
    stop.write16(0x200, 0x0001);
    stop.write8(0x301, 0x80);                                               // STOP is not woken this way
    stop.request_irq(0x0001);
    check(!stop.halt_wake_pending(), "STOP is left alone");
}
#endif

int main() {
    save_signatures();
    semi_transparent_sprite_in_a_window();
#ifdef HAVE_HALT_WAKE
    halt_wake();
#else
    check(false, "the engine has no HALT wake predicate");
#endif
    return failures ? 1 : 0;
}
'''

CMAKE = '''cmake_minimum_required(VERSION 3.20)
project(gba_upfix C CXX)
set(CMAKE_CXX_STANDARD 20)
set(GBARECOMP_COMPILER_CACHE OFF CACHE STRING "")
add_subdirectory("@ENGINE@" engine EXCLUDE_FROM_ALL)
add_executable(gba_upfix main.cpp)
@DEFINE@
target_link_libraries(gba_upfix PRIVATE gbarecomp_gba gbarecomp_armv4t)
'''


def build_and_run(work: Path, patched: bool) -> tuple[int, str]:
    from retrorecomp import gba_engine, gba_patches
    from retrorecomp.conversion_common import spawn
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs
    import subprocess
    checkout = gba_engine.checkout_path()
    if not (checkout / 'CMakeLists.txt').is_file():
        raise SystemExit('the pinned engine is not in .deps (convert one Game Boy Advance game first)')
    folder = work / ('patched' if patched else 'pinned')
    stage = folder / 'stage'
    gba_engine.stage(stage, checkout, gba_patches.PATCHES if patched else (), gba_patches.ADDED_FILES if patched else ())
    engine = stage / 'engine'
    has_predicate = 'halt_wake_pending' in (engine / 'src' / 'gba' / 'gba_io.h').read_text(encoding='utf-8')
    project = folder / 'project'
    project.mkdir(parents=True, exist_ok=True)
    (project / 'main.cpp').write_text(PROGRAM, encoding='utf-8', newline='')
    define = 'target_compile_definitions(gba_upfix PRIVATE HAVE_HALT_WAKE=1)' if has_predicate else ''
    (project / 'CMakeLists.txt').write_text(CMAKE.replace('@ENGINE@', engine.as_posix()).replace('@DEFINE@', define), encoding='utf-8', newline='')
    cmake, generator = toolchain()
    build = folder / 'build'
    run([cmake, '-S', project, '-B', build, '-G', generator, '-DCMAKE_BUILD_TYPE=Release'], log=folder / 'configure.log', timeout=600)
    run([cmake, '--build', build, '--target', 'gba_upfix', '--parallel', build_jobs()], log=folder / 'build.log', timeout=1800)
    program = build_executable(build, 'gba_upfix')
    result = spawn([program], cwd=folder, phase='native_runs', stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, timeout=120)
    return result.returncode, result.stdout


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n', 1)[0])
    parser.add_argument('--pinned', action='store_true', help='the engine without our patches: the control run, which must fail')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'gba-upfix-selftest')
    parser.add_argument('--keep', action='store_true', help='keep the build folder')
    args = parser.parse_args(argv)
    work = args.work.resolve()
    code, output = build_and_run(work, not args.pinned)
    print(output.rstrip())
    if not args.keep and code == 0:
        shutil.rmtree(work, ignore_errors=True)
    return code


if __name__ == '__main__':
    raise SystemExit(main())
