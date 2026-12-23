"""Fast loading by itself (native/disk_loading.h): what counts as a loading that shows nothing, the same for every disk computer that uses it.
Runs the header's functions when a C compiler is available. No ROM, no window, no machine."""
from pathlib import Path
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
USERS = {'native/amiga_machine/amiga_session.cpp': 'rrhk_amiga.inc', 'native/atarist_machine/atarist_session.c': 'rrhk_atarist.inc',
         'native/c64_machine/c64_session.cpp': 'rrhk_c64.inc'}
CHECKS = r'''#include <stdio.h>
#include "disk_loading.h"
static int failures;
#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); failures++; } } while (0)
static RrDiskLoading loading;
static int frame(uint64_t f, int reads, uint64_t picture, int sounds) {
    if (rr_loading_busy(&loading, f, reads)) rr_loading_note(&loading, picture, sounds);
    return loading.now;
}
int main(void) {
    uint64_t f = 1000, counted;
    unsigned n;
    const int16_t quiet[4] = {0, 200, -200, 7}, loud[4] = {0, 0, 0, -201};
    CHECK(!frame(f, 0, 1, 0));                                                  /* no reading yet, long after the start */
    for (n = 0; n < RR_LOADING_STILL + 1; n++) { CHECK(!loading.now); frame(++f, 1, 7, 0); }
    CHECK(loading.now && loading.count == 1);
    CHECK(!frame(++f, 1, 8, 0));                                                /* the picture moved: the game's own speed at once */
    for (n = 0; n < 200; n++) { f++; CHECK(!frame(f, 1, f, 0)); }               /* a game that plays on while it reads */
    for (n = 0; n < RR_LOADING_SOUNDING; n++) CHECK(!frame(++f, 1, 7, 1));      /* with a sound: later */
    CHECK(frame(++f, 1, 7, 1));
    CHECK(!frame(++f, 1, 9, 1));
    for (n = 0; n < RR_LOADING_SOUNDING - 1; n++) CHECK(!frame(++f, 1, 9, 0));  /* a sound just heard counts as one */
    CHECK(frame(++f, 1, 9, 0));
    for (n = 0; n < RR_LOADING_LATELY; n++) CHECK(frame(++f, 0, 9, 0));         /* between two readings */
    counted = loading.count;
    CHECK(!frame(++f, 0, 9, 0) && loading.count == counted);                    /* the drive long quiet */
    for (n = 0; n < 20; n++) frame(++f, 1, 7, 0);
    CHECK(loading.now);
    rr_loading_moved(&loading);                                                 /* a quick state */
    CHECK(!loading.now && !frame(200000, 0, 7, 0));
    {   /* the start of the machine, before its first reading, is part of it; a machine that never reads leaves it */
        RrDiskLoading zero = {0};
        loading = zero;
        for (n = 1; n < 20; n++) frame(n, 0, 3, 0);
        CHECK(loading.now && !frame(RR_LOADING_START, 0, 3, 0));
    }
    CHECK(!rr_loading_sounds(quiet, 4) && rr_loading_sounds(loud, 4) && !rr_loading_sounds(loud, 3) && !rr_loading_sounds(loud, 0));
    printf("%s\n", failures ? "FAILED" : "PASSED");
    return failures != 0;
}
'''


class DiskLoadingTests(unittest.TestCase):
    def test_what_is_a_loading_behind_a_still_picture(self):
        try:
            from retrorecomp.core import toolchain
            cmake, generator = toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        from retrorecomp.platforms import build_executable, cmake_target_args
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'checks.c').write_text(CHECKS, encoding='utf-8', newline='\n')
            (root / 'CMakeLists.txt').write_text(
                'cmake_minimum_required(VERSION 3.20)\nproject(DiskLoading C)\nset(CMAKE_C_STANDARD 11)\nadd_executable(checks checks.c)\n'
                f'target_include_directories(checks PRIVATE "{(ROOT / "native").as_posix()}")\n', encoding='utf-8')
            for command in ([cmake, '-S', root, '-B', root / 'build', '-G', generator, *cmake_target_args()],
                            [cmake, '--build', root / 'build', '--config', 'Release']):
                built = subprocess.run([str(part) for part in command], capture_output=True, text=True, errors='replace')
                self.assertEqual(built.returncode, 0, built.stdout + built.stderr)
            run = subprocess.run([str(build_executable(root / 'build', 'checks'))], capture_output=True, text=True, timeout=60)
        self.assertEqual((run.returncode, run.stdout.strip()), (0, 'PASSED'), run.stdout)

    def test_every_user_forgets_it_with_a_quick_state_and_keeps_it_out_of_a_match(self):
        for session, adapter in USERS.items():
            with self.subTest(session=session):
                text = (ROOT / session).read_text(encoding='utf-8')
                self.assertIn('#include "../disk_loading.h"', text)
                self.assertIn('rr_loading_moved(', text)
                kit = (ROOT / 'native/hostkit/adapters' / adapter).read_text(encoding='utf-8')
                line = next(line for line in kit.splitlines() if '_loading(session)' in line and 'return x_fast_forward()' in line)
                self.assertIn('!rrc_session() && !player_blocked()', line)


if __name__ == '__main__':
    unittest.main()
