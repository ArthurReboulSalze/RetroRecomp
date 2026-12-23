"""Fast loading by itself (native/disk_loading.h): what counts as a loading that shows nothing, the same for every disk computer that uses it.
Runs the header's functions when a C compiler is available. No ROM, no window, no machine."""
from pathlib import Path
import re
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
/* The frames run fast in 3,000 of a drive that reads all along, behind a picture that changes every `period` frames. */
static unsigned hurried(unsigned period, int sounds) {
    RrDiskLoading zero = {0};
    unsigned n, fast = 0;
    loading = zero;
    for (n = 1; n <= 3000; n++) fast += (unsigned)frame(n, 1, 100 + n / period, sounds);
    return fast;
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
    for (n = 0; n < 500; n++) CHECK(!frame(++f, 1, 7, 1));                      /* never while a sound plays */
    for (n = 0; n < RR_LOADING_STILL - 1; n++) CHECK(!frame(++f, 1, 7, 0));     /* the silence must last too */
    CHECK(frame(++f, 1, 7, 0));
    CHECK(!frame(++f, 1, 7, 1));                                                /* a sound: at once */
    for (n = 0; n < RR_LOADING_STILL - 1; n++) CHECK(!frame(++f, 1, 7, 0));
    CHECK(frame(++f, 1, 7, 0));
    /* the slow silent animations and the cursors of a loading page, from ten pictures a second to one; music behind a page */
    CHECK(!hurried(5, 0) && !hurried(8, 0) && !hurried(10, 0) && !hurried(25, 0) && !hurried(50, 0) && !hurried(5000, 1));
    CHECK(hurried(100, 0) && hurried(250, 0));                                  /* the limit: a silent page of some seconds is shortened */
    for (n = 0; n < RR_LOADING_STILL + 1; n++) frame(++f, 1, 9, 0);
    CHECK(loading.now);
    for (n = 0; n < RR_LOADING_LATELY; n++) CHECK(frame(++f, 0, 9, 0));         /* between two readings */
    counted = loading.count;
    CHECK(!frame(++f, 0, 9, 0) && loading.count == counted);                    /* the drive long quiet */
    for (n = 0; n < 2 * RR_LOADING_LONGEST; n++) frame(++f, 1, 7, 0);           /* a drive asked again and again behind « Insert disk 2 » */
    CHECK(!loading.now && loading.count - counted == RR_LOADING_LONGEST - RR_LOADING_STILL);
    for (n = 0; n < RR_LOADING_STILL + 1; n++) frame(++f, 1, 8, 0);
    CHECK(loading.now);
    rr_loading_moved(&loading);                                                 /* a quick state */
    CHECK(!loading.now && !frame(200000, 0, 7, 0));
    {   /* the start of the machine, before its first reading, is part of it; a machine that never reads leaves it */
        RrDiskLoading zero = {0};
        loading = zero;
        for (n = 1; n < 100; n++) frame(n, 0, 3, 0);
        CHECK(loading.now && !frame(RR_LOADING_START, 0, 3, 0));
        loading = zero;                                                         /* a quick state of the first seconds is no start */
        rr_loading_moved(&loading);
        for (n = 1; n < 200; n++) CHECK(!frame(n, 0, 3, 0));
    }
    CHECK(!rr_loading_sounds(quiet, 4) && rr_loading_sounds(loud, 4) && !rr_loading_sounds(loud, 3) && !rr_loading_sounds(loud, 0));
    printf("%s\n", failures ? "FAILED" : "PASSED");
    return failures != 0;
}
'''


ATARI = r'''#include <stdio.h>
#include <string.h>
#include "disk_loading.h"
static int failures;
#define CHECK(x) do { if (!(x)) { printf("FAIL line %d: %s\n", __LINE__, #x); failures++; } } while (0)
typedef struct RrStSession { RrDiskLoading loading; char drive_text[32]; int drive_seen; } RrStSession;
static const char *line;                                    /* Hatari's, for a status bar */
static int FDC_Get_Statusbar_Text(char *text, size_t size) { return snprintf(text, size, "%s", line); }
@FUNCTIONS@
static int frame(RrStSession *s, uint64_t f) {              /* rr_st_frame's, behind a still silent picture */
    if (rr_loading_busy(&s->loading, f, drive_worked(s))) rr_loading_note(&s->loading, 5, 0);
    return s->loading.now;
}
int main(void) {
    static RrStSession s;
    unsigned n;
    line = "FD:00:0";
    for (n = 1; n < 100; n++) frame(&s, n);
    CHECK(s.loading.now);                                   /* the start, up to the first reading: the first line is none */
    for (; n < 300; n++) frame(&s, n);
    CHECK(s.loading.now);
    line = "RD:01:1";
    CHECK(frame(&s, n) && s.loading.read_at == n);
    for (n = 1000; n < 1200; n++) frame(&s, n);
    CHECK(!s.loading.now);
    rr_st_moved(&s);                                        /* a quick state: Hatari puts it back inside the next frame, with its own line */
    line = "ST:40:0";
    for (n = 2000; n < 2200; n++) CHECK(!frame(&s, n));
    CHECK(!s.loading.read_at);
    line = "ST:40:1";                                       /* the side alone: no reading */
    CHECK(!frame(&s, n) && !s.loading.read_at);
    line = "RD:41:0";
    frame(&s, ++n);
    CHECK(s.loading.read_at == n);
    printf("%s\n", failures ? "FAILED" : "PASSED");
    return failures != 0;
}
'''


class DiskLoadingTests(unittest.TestCase):
    def test_what_is_a_loading_behind_a_still_picture(self):
        self.passes(CHECKS)

    def test_the_first_line_of_the_atari_sts_drive_is_no_reading(self):
        text = (ROOT / 'native/atarist_machine/atarist_session.c').read_text(encoding='utf-8')
        worked = re.search(r'^static int drive_worked\(.*?^\}$', text, re.M | re.S)[0]
        moved = re.search(r'^void rr_st_moved\(.*\}$', text, re.M)[0]
        self.passes(ATARI.replace('@FUNCTIONS@', worked + '\n' + moved))

    def passes(self, checks):
        try:
            from retrorecomp.core import toolchain
            cmake, generator = toolchain()
        except Exception as error:      # no compiler in this installation
            self.skipTest(f'no C toolchain: {error}')
        from retrorecomp.platforms import build_executable, cmake_target_args
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'checks.c').write_text(checks, encoding='utf-8', newline='\n')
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
