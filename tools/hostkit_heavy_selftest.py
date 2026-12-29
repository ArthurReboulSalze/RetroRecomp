"""« This resolution is too heavy for this PC » (HOST_KIT D72), through the host kit's real loop, ROM-free (tools/hostkit_heavy/checks.c).

    python -B tools/hostkit_heavy_selftest.py [--output DIR]

Twenty seconds of a machine on a made-up clock (tools/hostkit_made_up_pc.h), so the answer is the same on any PC: a PC that is a third too slow is told once,
alone or in a match; one that follows is told nothing, whatever halts the game: a match that waits for another player, for a whole turn or within it, short restarts and pauses, a game that
changes its rate, a window that is not seen. SDL's dummy drivers: a hidden window, no sound. Needs the C toolchain and the pinned static SDL2 of `.deps`;
nothing is written outside DIR (default .build/hostkit-heavy-selftest).
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import hostkit_fast_selftest as shared  # noqa: E402

ready = shared.ready_made_up_pc
# (what happens, the scale it draws at): how many notices
CASES = {('slow', 2): 1, ('slow', 1): 0, ('on time', 2): 0, ('slow match', 2): 1, ('match', 2): 0, ('late match', 2): 0, ('restarts', 2): 0, ('menus', 2): 0, ('rate', 2): 0, ('unseen', 2): 0}

MAIN = 'shell/rrhk_main.c'
# What the kit's loop asks a match, and how often it does in that file. The linker's --wrap cannot give the check's own instead: the functions are in the same file
# (rrhk_session.inc), and GNU ld wraps only what an object leaves undefined (LLVM's wraps these too).
MATCH = {'rrhk_session_frame(': 1, 'rrhk_session_frame_done(': 1, 'rrhk_session_paused(': 2}
DECLARED = '#include "hostkit/hostkit_session.h"\n'
OURS = ('int made_up_session_frame(RrhkRun *run, uint64_t input_frame);\nvoid made_up_session_frame_done(RrhkRun *run, Uint64 ticks);\n'
        'bool made_up_session_paused(void);\n')


def main_with_our_match(text: str) -> str:
    """rrhk_main.c with its match played by the check (tools/hostkit_heavy/checks.c). Raises when the file does not call it as expected."""
    for call, times in {DECLARED: 1, **MATCH}.items():
        if text.count(call) != times:
            raise RuntimeError(f'{MAIN}: « {call.strip()} » is there {text.count(call)} times, {times} expected; look at MATCH in tools/hostkit_heavy_selftest.py')
    for call in MATCH:
        text = text.replace(call, call.replace('rrhk_', 'made_up_'))
    return text.replace(DECLARED, DECLARED + OURS)


def run_checks(out: Path) -> tuple[int, str]:
    """Build in `out`, run every case, return (how many are wrong, a line a case)."""
    shell = ROOT / 'native/hostkit' / MAIN
    out.mkdir(parents=True, exist_ok=True)
    (out / shell.name).write_text(main_with_our_match(shell.read_text(encoding='utf-8')), encoding='utf-8', newline='\n')
    executable = shared.build(out, 'heavy', shared.wrapped('heavy', 'GetWindowFlags') + f'\ntarget_include_directories(heavy PRIVATE "{shell.parent.as_posix()}")',
                              {MAIN: out / shell.name})
    said, wrong = [], 0
    for (what, scale), notices in CASES.items():
        result = shared.launch(executable, what, str(scale), **({} if what == 'unseen' else {'RETRORECOMP_HOST_TEST_FRAMES': '1000000'}))
        told = next((json.loads(line) for line in result.stdout.splitlines() if line.startswith('{')), None)
        found = result.stderr.count(f'[host] internal resolution {scale}x: ')
        good = told is not None and not told['code'] and told['seconds'] > 20 and found == notices and (told['halts'] > 5) == (what in ('restarts', 'menus'))
        wrong += not good
        said.append(f'{what} at {scale}x: {found} notices, {notices} expected; {told}' + ('' if good else '\n  FAIL ' + result.stderr[-600:]))
    return wrong, '\n'.join((*said, f'{len(said)} cases, {wrong} wrong'))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-heavy-selftest')
    out = parser.parse_args().output.resolve()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    wrong, output = run_checks(out)
    print(output)
    return 1 if wrong else 0


if __name__ == '__main__':
    sys.exit(main())
