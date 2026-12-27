"""The short headless start of an executable whose cover was applied (cover_apply.py): the bytes changed, so before they are
published the game starts once, hidden and silent, for START_FRAMES frames, and must end with exit code 0 and its own
output saying it ran those frames. It is a start check, not a replay: it says nothing about the native share, CPU or
hardware fidelity, gameplay or latency, and the report never calls these bytes replayed.

Each machine's command is the one its conversion uses for a finished game (the probe or the replay of the delivered file,
cited per row), reduced to what a published game needs: no route script, no trace. Everything runs in a folder of its own
(a game writes its settings and saves beside itself), with SDL's dummy video and audio drivers and, on Windows, no window
(CREATE_NO_WINDOW). An adventure (ScummVM) has no frame-limited run: RR_TEST_LAUNCH_ONLY reads its appended pack and
computes its launch arguments, then exits; the engine does not run (said in the record).

An interface module (stamp_inputs.INTERFACE_MODULES): no stamp moves with it.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import re
import shutil
import subprocess

START_FRAMES = 300
TIMEOUT = 180


def _frames_in(report: Path, frames: int) -> tuple[bool, str]:
    try:
        value = json.loads(report.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return False, f'no report {report.name}'
    got = value.get('frames') if isinstance(value, dict) else None
    return got == frames, f'report frames={got}'


def _line(text: str, pattern: str) -> tuple[bool, str]:
    found = re.search(pattern, text)
    return bool(found), (found[0] if found else f'no line matching {pattern!r}')


def command(system: str, exe: Path, folder: Path, frames: int) -> tuple[list[str], dict, object] | None:
    """(argv, extra environment, judge(result, stdout, folder) -> (passed, evidence)) of `system`, or None when no start
    check is known for it."""
    report = folder / 'start-report.json'
    reported = lambda result, out, place: _frames_in(report, frames)          # noqa: E731
    if system in ('sms', 'gg'):            # core.py:1383 (the probe), launcher.c: --headless, --log
        log = folder / 'runtime.log'
        return ([str(exe), '--headless', '--frames', str(frames), '--log', str(log)], {},
                lambda result, out, place: _line(log.read_text(encoding='utf-8', errors='replace') if log.is_file() else '',
                                                 rf'stopped after {frames} frames'))
    if system == 'nes':                    # nes.py:267 (the probe): --frames bounds the run; its stdout line
        return [str(exe), '--frames', str(frames)], {}, lambda result, out, place: _line(out, rf'mode=native frames={frames}\b')
    if system in ('md', 'snes'):           # console16.py:645
        return [str(exe), '--frames', str(frames), '--report', str(report)], {}, reported
    if system in ('ng', 'cps1', 'cps2', 'pce', 'pcecd', 'psx', 'amiga', 'a1200', 'atarist', 'n64',
                  'konami', 'gx400',      # the Konami boards: the same line as the CPS-1, kept for their player
                  'mitchell',             # Mitchell's Kabuki board: the shared arcade player's line
                  'sys16', 'sys18',      # the Sega System 16 and 18 (in development): the same
                  'cdi',         # the Philips CD-i (in development): the same line, kept for its player
                  'saturn',      # the Sega Saturn (in development): the same line, kept for its player
                  'cd32',        # the Amiga CD32: the Amiga's line, kept for its player
                  'cdtv',        # the Commodore CDTV: the same
                  'c64',         # the Commodore 64: the same line (c64_player.c: --headless --frames --report)
                  'sys32',       # the Sega System 32 (in development): the shared arcade player's line
                  'megacd',     # the Mega-CD: the same line, kept for its player
                  's32x',       # the Sega 32X: the same
                  'sys24', 'xboard', 'yboard'):     # the Sega System 24, X and Y Board: the shared arcade player's line
        # neogeo_conversion.py:107, cps1_conversion.py:78, pce_conversion.py:276, pcecd_conversion.py:237, psx_conversion.py:167,
        # amiga_conversion.py:564, atarist_conversion.py:441, n64_conversion.py:306
        return [str(exe), '--headless', '--frames', str(frames), '--report', str(report)], {}, reported
    if system == 'x68':                    # x68000_conversion.py:392; the host needs two frames at least
        count = max(frames, 2)
        return ([str(exe), '--headless', '--frames', str(count), '--report', str(report)], {},
                lambda result, out, place: _frames_in(report, count))
    if system in ('msx', 'msx2', 'msx2plus', 'sg1000', 'coleco', 'zxs', 'cpc'):
        # z80_chain_build.py:148: --headless first, --report last
        return [str(exe), '--headless', '--frames', str(frames), '--report', str(report)], {}, reported
    if system in ('gb', 'gbc'):            # gameboy.py:153: its limit line
        return ([str(exe), '--headless', '--limit-frames', str(frames)], {},
                lambda result, out, place: _line(out, rf'Reached frame limit {frames}\b'))
    if system == 'gba':                    # gba_build.py:232: no argv, the host's test frames
        return ([str(exe)], {'RETRORECOMP_HOST_TEST_FRAMES': str(frames), 'RETRORECOMP_HOST_TEST_NO_AUDIO': '1'},
                lambda result, out, place: _line(out, rf'\[host\] frames={frames}\b'))
    if system == 'scummvm':                # patches 0002 (RR_TEST_LAUNCH_ONLY): the pack read, no engine
        return [str(exe)], {'RR_TEST_LAUNCH_ONLY': '1', 'RR_NO_DIALOGS': '1', 'RR_TEST_HIDDEN_WINDOW': '1'}, \
            lambda result, out, place: (True, 'launch-only: pack read and launch arguments computed; the engine did not run')
    return None


def start_check(system: str, exe: Path, folder: Path, frames: int = START_FRAMES) -> dict:
    """Start a copy of `exe` in `folder` (made empty) headless for `frames` frames: {'passed', 'frames', 'exit_code',
    'evidence', 'command', 'detail'}."""
    folder = Path(folder)
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    copy = folder / Path(exe).name
    shutil.copy2(exe, copy)
    planned = command(system, copy, folder, frames)
    if planned is None:
        return {'passed': False, 'frames': frames, 'detail': 'no start check is known for this machine',
                'reason': 'cover_apply_no_start'}
    argv, extra, judge = planned
    environment = {**os.environ, 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy', **extra}
    for name in ('RETRO_RECOMP_SETTINGS',):          # never a player's custom settings profile
        environment.pop(name, None)
    flags = subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
    shown = [Path(argv[0]).name, *[Path(a).name if os.sep in a or '/' in a else a for a in argv[1:]]]
    try:
        result = subprocess.run(argv, cwd=folder, env=environment, capture_output=True, text=True, encoding='utf-8', errors='replace',
                                timeout=TIMEOUT, creationflags=flags)
    except subprocess.TimeoutExpired:
        return {'passed': False, 'frames': frames, 'command': shown, 'detail': f'no exit after {TIMEOUT} s'}
    except OSError as exc:
        return {'passed': False, 'frames': frames, 'command': shown, 'detail': str(exc)}
    output = (result.stdout or '') + (result.stderr or '')
    ok, evidence = judge(result, output, folder) if result.returncode == 0 else (False, '')
    record = {'passed': result.returncode == 0 and ok, 'frames': None if system == 'scummvm' else frames,
              'exit_code': result.returncode,
              'evidence': evidence, 'command': shown}
    if not record['passed']:
        record['detail'] = f'exit {result.returncode}; {evidence or output.strip()[-200:]}'
    return record
