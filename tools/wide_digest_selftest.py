"""The digest the Amiga's runs are compared with (native/wide_digest.h): checks on bytes of its own (needs a C compiler).

    python -B tools/wide_digest_selftest.py

Builds a small C program and runs it, on bytes it makes itself (no ROM, no machine): every single changed bit of a 4,099-byte block changes
the value, blocks of 0 to 100 bytes of the same bytes all differ, the start value and the length count, the value does not depend on the
alignment of the block, and one value is the one written here (the same on Windows and Linux, so that a seat's digest is).
"""
from __future__ import annotations
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args

PINNED = 'efcc27dba9991b73'
PROGRAM = r'''#include <inttypes.h>
#include <stdio.h>
#include "wide_digest.h"
static uint8_t block[4200], moved[4200];
int main(void) {
    unsigned passed = 0, failed = 0, n, m;
    uint32_t r = 1;
    uint64_t base, sizes[101];
#define CHECK(x) do { if (x) passed++; else { failed++; fprintf(stderr, "%s\n", #x); } } while (0)
    for (n = 0; n < sizeof block; n++) { r = r * 1103515245u + 12345u; block[n] = (uint8_t)(r >> 16); }
    base = rr_wide_digest(7, block, 4099);
    for (n = m = 0; n < 4099 * 8; n++) {
        block[n / 8] ^= (uint8_t)(1u << (n & 7));
        m += rr_wide_digest(7, block, 4099) == base;
        block[n / 8] ^= (uint8_t)(1u << (n & 7));
    }
    CHECK(m == 0);
    for (n = 0; n <= 100; n++) sizes[n] = rr_wide_digest(7, block, n);
    for (n = 0, r = 0; n <= 100; n++) for (m = n + 1; m <= 100; m++) r += sizes[n] == sizes[m];
    CHECK(r == 0);
    CHECK(rr_wide_digest(8, block, 4099) != base);
    for (n = m = 0; n < 8; n++) { memcpy(moved + n, block, 4099); m += rr_wide_digest(7, moved + n, 4099) != base; }
    CHECK(m == 0);
    printf("{\"passed\": %u, \"failed\": %u, \"value\": \"%016" PRIx64 "\"}\n", passed, failed, base);
    return failed != 0;
}
'''


def run_checks(project: Path | None = None) -> dict:
    project = project or ROOT / '.build' / 'wide-digest-selftest'
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'checks.c').write_text(PROGRAM, encoding='utf-8', newline='\n')
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(RetroWideDigest C)
set(CMAKE_C_STANDARD 11)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(checks checks.c)
target_include_directories(checks PRIVATE "{native}")
''', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log', timeout=600)
    output = run([build_executable(project / 'build', 'checks')], timeout=60)
    return json.loads(next(line for line in output.splitlines() if line.startswith('{')))


def main() -> int:
    result = run_checks()
    good = not result['failed'] and result['value'] == PINNED
    print(f'{result["passed"]} checks passed, {result["failed"]} failed, value {result["value"]} ({"the" if good else "NOT the"} one written here)')
    return 0 if good else 1


if __name__ == '__main__':
    raise SystemExit(main())
