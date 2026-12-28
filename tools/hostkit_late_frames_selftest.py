"""The sound of a game whose frames are sometimes late, through the host kit's real loop, ROM-free (tools/hostkit_late_frames/checks.c).

    python -B tools/hostkit_late_frames_selftest.py [--output DIR] [--seconds N]

Half a minute of a machine locked to the screen, at 60 and 50 Hz, on five kinds of screen, with the two sound outputs of the kit and the one of
the machines that open their own device, and with known late frames: the silences and the sound's delay are counted on a made-up clock (tools/hostkit_made_up_pc.h), so the figures are the same on any
PC. The delay is what the kit keeps in reserve, never a measured latency. SDL's dummy drivers: a hidden window, no sound. Needs the C
toolchain and the pinned static SDL2 of `.deps`; nothing is written outside DIR (default .build/hostkit-late-frames-selftest).
"""
from __future__ import annotations

import argparse
from concurrent.futures import ThreadPoolExecutor
from itertools import product
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import hostkit_fast_selftest as shared  # noqa: E402

ready = shared.ready_made_up_pc
RATES = (('60', '59.8261'), ('50', '49.92'))
# The most silences by pattern (checks.c, takes). « burst » and « long » lose more than the first reserve holds, so it has to grow.
MOST = {'never': 0, 'single': 1, 'alternate': 0, 'loaded': 2, 'burst': 6, 'long': 5}
# What happens once, in a machine that is on time: it stays on time.
ONCE = {'hiccup': 2, 'restart': 1}
SECONDS = 30              # of the machine, a case


def cases() -> list[tuple]:
    """(sound output, screen, its Hz, the machine's Hz, pattern, variables)"""
    found = [(sound, screen, *rate, pattern, {}) for rate, sound, screen, pattern in
             product(RATES, ('queue', 'ring'), ('direct', 'queued'), (*MOST, 'slow'))]
    # screens that keep more than one picture, or give one back at once: a late frame costs nothing there, and must win nothing
    found += [(sound, screen, *RATES[0], pattern, {}) for sound, screen, pattern in
              product(('queue', 'ring'), ('two', 'flushed', 'wayland'), ('never', 'single', 'rare', 'alternate', 'thirty'))]
    found += [(sound, 'direct', *RATES[0], pattern, {}) for sound, pattern in product(('queue', 'ring'), ONCE)]
    # the machines with their own device: its reserve is a third of the kit's, so a late frame may still cut once
    found += [('own', screen, *RATES[0], pattern, {}) for screen, pattern in product(('direct', 'queued'), ('never', 'single', 'long', 'once', 'hiccup'))]
    # the control: the plain wait, as before 28 December 2026
    return found + [(sound, 'direct', *RATES[0], pattern, {'RETRORECOMP_LATE_FRAMES': 'wait'}) for sound, pattern in
                    product(('queue', 'ring'), ('never', 'single', 'alternate'))]


def faults(case: tuple, told: dict) -> list[str]:
    sound, _, hz, _, pattern, variables = case
    speed, found = told['fps'] / float(hz), []
    if told['code'] or not told['locked']:
        found.append('the run ended badly or lost its lock')
    if pattern == 'never' and (told['late'] or told['switches'] or told['gaps'] or abs(speed - 1) > 0.0002):
        found.append('a machine that is never late does not play as before')
    if speed > 1.003 or told['trimmed_ms']:
        found.append('a game faster than its screen, or sound thrown away: time was won back that was not lost')
    if pattern in ONCE and (told['late'] or told['gaps'] > ONCE[pattern] or told['restarts'] != (pattern == 'restart')):
        found.append('a machine on time was taken for a late one')
    if variables:
        if pattern != 'never' and (told['gaps'] < SECONDS / 4 or told['late']):
            found.append('the control no longer shows the fault')
    elif pattern == 'slow':
        if speed < 0.9:
            found.append('a machine slower than its screen loses whole refreshes')
    elif told['gaps'] > (most := MOST.get(pattern, 2) + (sound == 'own' and pattern != 'never')) or speed < 0.995:
        found.append(f'more than {most} silences, or a slower game')
    return found


def run_checks(out: Path, seconds: int = SECONDS) -> tuple[int, str]:
    """Build in `out`, run every case, return (how many faults, a line a case)."""
    executable = shared.build(out, 'late_frames', shared.wrapped('late_frames'))

    def one(case):
        *arguments, variables = case
        result = shared.launch(executable, *arguments, str(seconds), RETRORECOMP_HOST_TEST_FRAMES='1000000', **variables)
        lines = [line for line in result.stdout.splitlines() if line.startswith('{')]
        return case, json.loads(lines[-1]) if lines else None, result.stdout + result.stderr
    said, wrong = [], 0
    with ThreadPoolExecutor(4) as pool:
        for case, told, output in pool.map(one, cases()):
            found = faults(case, told) if told else ['no answer: ' + output[-400:]]
            wrong += len(found)
            sound, screen, hz, _, pattern, variables = case
            figures = ('{fps:6.2f} fps, {gaps:3d} silences ({silence_ms:7.1f} ms), delay {delay_ms:4.1f} ms, {late} late, {trimmed_ms:.0f} ms trimmed'.format(**told) if told else '')
            said.append(f'{sound:5} {screen:7} {hz} Hz {pattern:9} {"plain wait" if variables else "":10} {figures}'
                        + ''.join(f'\n  FAIL {fault}' for fault in found))
    return wrong, '\n'.join((*said, f'{len(said)} cases, {wrong} faults'))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-late-frames-selftest')
    parser.add_argument('--seconds', type=int, default=SECONDS, help='of the machine, a case (default %(default)s)')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    wrong, output = run_checks(args.output.resolve(), args.seconds)
    print(output)
    return 1 if wrong else 0


if __name__ == '__main__':
    sys.exit(main())
