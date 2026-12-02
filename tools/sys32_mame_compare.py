"""Compare a System 32 set on our board with MAME 0.289, frame by frame (development check, nothing here is shipped).

    python -B tools/sys32_mame_compare.py ROMSET.zip --mame MAME.exe [--frames 3600] [--route FILE] [--set NAME] [--work FOLDER]
                                          [--reference] [--no-sound]

The board runs headless (tools/sys32_probe.py: its native V60 and Z80 steps, or with --reference MAME's V60 core) and MAME runs the same
set from the same folder, without a window, a sound device or an input device. Compared at the start of every blanking:

* the V60's PC and a checksum of the work RAM, of the video RAM and of the sprite RAM;
* a checksum of every pixel of the picture. MAME's script sees the picture before the one it has just drawn: its frame n + 1 is our
  frame n. In a frame where the board changes its width MAME hands out the old picture cut to the new width: named, not compared;
* the sound: the two recordings' level and, second by second, the correlation of their waves (two resamplers, two mixers: never equal).

A route has lines « frame p1 p2 service12 extra1 extra2 extra3 » (hexadecimal port values but the frame), then « a1 a2 a3 a4 » for a board with
the converter and, after them, « x1 y1 x2 y2 x3 y3 » for the trackballs; MAME's program reads the same values at the same addresses through
taps (which answer for the converter's shift register and for the counters too). A board with the V25 runs it emulated on both sides.

What it says: our board and MAME agree on that run. It is no comparison with an original board, and the V60 is MAME's core: not an
independent witness of the processor. MAME must be a local copy you obtained yourself; nothing of it and no ROM enters this repository.
"""
from __future__ import annotations

import argparse
import array
import math
import os
from pathlib import Path
import shutil
import subprocess
import sys
import wave

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
from retrorecomp import sys32  # noqa: E402

LUA = r'''
local out, pictures, last = io.open("%(out)s", "w"), io.open("%(pictures)s", "w"), %(frames)d
local cpu = manager.machine.devices[":mainpcb:maincpu"]
local space, screen = cpu.spaces["program"], manager.machine.screens[":mainpcb:screen"]
local function sum(first, bytes)
  local h, data = 0, space:read_range(first, first + bytes - 1, 8)
  for i = 1, #data, 4 do h = (h * 31 + string.unpack("<I4", data, i)) & 0xffffffff end
  return h
end
local route, now, at, n, shift, start = {%(route)s}, {0, 255, 255, 255, 255, 255, 255}, 1, 0, 0, {0, 0, 0, 0, 0, 0}
local kind = "%(kind)s"
G_frame = emu.add_machine_frame_notifier(function()
  n = n + 1
  out:write(string.format("%%d %%08x %%08x %%08x %%08x\n", n, cpu.state["CURPC"].value & 0xffffffff, sum(0x200000, 0x10000), sum(0x300000, 0x20000), sum(0x400000, 0x20000)))
  local data, w = screen:pixels()
  local h = 0
  for i = 1, #data, 4 do h = (h * 31 + (string.unpack("<I4", data, i) & 0xffffff)) & 0xffffffff end
  pictures:write(string.format("%%d %%d %%08x\n", n, w, h))
  while route[at] and route[at][1] <= n do now = route[at] at = at + 1 end
  if n > last then out:close() pictures:close() manager.machine:exit() end
end)
local map = {[0xc00000] = 2, [0xc00002] = 3, [0xc00008] = 4, [0xc00060] = 5, [0xc00062] = 6, [0xc00064] = 7}
if #route > 0 then
  G_put = space:install_write_tap(0xc00040, 0xc00057, "selects", function(offset, data, mask)
    if mask & 0xff == 0 then return end
    if kind == "analog" and offset >= 0xc00050 and now[8] then shift = now[8 + ((offset >> 1) & 3)] end
    if kind == "trackball" and now[12] then
      local axis = ((offset - 0xc00040) // 8) * 2
      start[axis + 1], start[axis + 2] = now[12 + axis], now[13 + axis]
    end
  end)
  G_tap = space:install_read_tap(0xc00000, 0xc0007f, "ports", function(offset, data, mask)
    if mask & 0xff ~= 0 and kind == "analog" and offset >= 0xc00050 and offset < 0xc00058 and now[8] then
      local bit = shift & 0x80
      shift = (shift << 1) & 0xff
      return (data & 0xff00) | bit | 0x7f
    end
    if mask & 0xff ~= 0 and kind == "trackball" and offset >= 0xc00040 and offset < 0xc00058 and now[12] then
      local axis = ((offset - 0xc00040) // 8) * 2 + ((offset >> 2) & 1)
      local value = (now[12 + axis] - start[axis + 1]) & 0xfff
      return (data & 0xff00) | (offset & 2 ~= 0 and value >> 8 or value & 0xff)
    end
    local i = map[offset & 0xc0007e]
    if i and mask & 0xff ~= 0 then return (data & 0xff00) | now[i] end
  end)
end
'''
# MAME's `-keyboardprovider none` and the like: no device of the PC is opened. The cabinet link board is joined to itself, on
# this PC only.
SILENT = ['-video', 'none', '-sound', 'none', '-nothrottle', '-frameskip', '0', '-noautoframeskip', '-skip_gameinfo', '-keyboardprovider', 'none',
          '-mouseprovider', 'none', '-lightgunprovider', 'none', '-joystickprovider', 'none', '-samplerate', '48000', '-comm_localhost', '127.0.0.1', '-comm_remotehost', '127.0.0.1']


def mame(program: Path, romset: Path, name: str, kind: str, frames: int, route: list[list[int]], work: Path) -> None:
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    script = LUA % {'out': (work / 'memory.txt').as_posix(), 'pictures': (work / 'pictures.txt').as_posix(), 'frames': frames, 'kind': kind,
                    'route': ', '.join('{' + ', '.join(map(str, row)) + '}' for row in route)}
    (work / 'compare.lua').write_text(script, encoding='utf-8', newline='\n')
    subprocess.run([str(program), name, '-rompath', str(romset.parent), '-nvram_directory', 'nv', '-cfg_directory', 'cfg', '-autoboot_delay', '0',
                    '-autoboot_script', str(work / 'compare.lua'), '-wavwrite', str(work / 'sound.wav'), *SILENT], cwd=work, timeout=3600,
                   stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, check=False, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))


def rows(path: Path) -> list[list[str]]:
    return [line.split() for line in path.read_text(encoding='utf-8').splitlines()]


def compare_memory(ours: list, theirs: list) -> tuple[int, dict]:
    names, first = ('frame', 'pc', 'work RAM', 'video RAM', 'sprite RAM'), {}
    count = min(len(ours), len(theirs))
    for a, b in zip(ours, theirs):
        for name, x, y in zip(names, a, b):
            if x != y:
                first.setdefault(name, int(a[0]))
    return count, first


def compare_pictures(ours: list, theirs: list) -> tuple[int, int, list[int]]:
    """(frames compared, frames left out because the width changes there, the frames that differ)."""
    compared, changes, differ = 0, 0, []
    for index in range(min(len(ours), len(theirs) - 1)):
        mine, same = ours[index], theirs[index + 1]
        if mine[1] != same[1]:
            changes += 1
            continue
        compared += 1
        if mine[2] != same[2]:
            differ.append(int(mine[0]))
    return compared, changes, differ


def left_channel(path: Path, rate: float | None) -> tuple[array.array, float]:
    samples = array.array('h')
    if rate is None:
        with wave.open(str(path)) as source:
            rate = source.getframerate()
            samples.frombytes(source.readframes(source.getnframes()))
    else:
        samples.frombytes(path.read_bytes())
    return samples[::2], rate


def compare_sound(ours: Path, theirs: Path) -> list[str]:
    """Level and correlation of the waves at 12 kHz, the best lag within 2 ms, for each second that has sound."""
    (a, ra), (b, rb) = left_channel(ours, 8053975 / 144), left_channel(theirs, None)
    step = 12000

    def at(samples, rate, time):
        place = time * rate
        index = int(place)
        return samples[index] + (samples[index + 1] - samples[index]) * (place - index) if index + 1 < len(samples) else 0.0

    lines = []
    for second in range(1, int(min(len(a) / ra, len(b) / rb)) - 1):
        theirs_now = [at(b, rb, second + n / step) for n in range(step)]
        level = math.sqrt(sum(v * v for v in theirs_now) / step)
        if level < 30:
            continue
        best = (-2.0, 0, 0.0)
        for lag in range(-8, 9):
            mine = [at(a, ra, second + (n + lag / 4) / step) for n in range(step)]
            own = math.sqrt(sum(v * v for v in mine) / step)
            if own:
                best = max(best, (sum(x * y for x, y in zip(mine, theirs_now)) / step / own / level, lag, own / level))
        lines.append(f'second {second}: level {best[2]:.3f} of MAME\'s, correlation {best[0]:.3f}, lag {best[1] / 48:.2f} ms')
    return lines


def main() -> int:
    import sys32_probe
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('romset', type=Path)
    parser.add_argument('--mame', type=Path, required=True)
    parser.add_argument('--frames', type=int, default=3600)
    parser.add_argument('--route', type=Path)
    parser.add_argument('--set', dest='set_name')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'sys32-compare')
    parser.add_argument('--reference', action='store_true', help="our V60 on MAME's core, no native step")
    parser.add_argument('--no-sound', action='store_true', help='leave the recordings out (their comparison is slow)')
    args = parser.parse_args()
    found = sys32.read_set(args.romset, set_name=args.set_name)
    work = (args.work / found.set_name).resolve()
    work.mkdir(parents=True, exist_ok=True)
    route = []
    if args.route:
        for line in args.route.read_text(encoding='utf-8').split('\n'):
            if line.strip():
                frame, *ports = line.split()
                route.append([int(frame), *(int(value, 16) for value in ports)])
    options = ['--hash', work / 'memory.txt', '--pictures', work / 'pictures.txt', '--sound', work / 'sound.raw']
    options += (['--inputs', args.route.resolve()] if args.route else []) + (['--reference'] if args.reference else [])
    sys.stdout.flush()
    if sys32_probe.run_set(found, args.work.resolve(), args.frames, options):
        return 1
    mame(args.mame.resolve(), args.romset.resolve(), found.set_name, found.board, args.frames, route, work / 'mame')
    if not (work / 'mame' / 'memory.txt').is_file():
        print('MAME did not run the set (a file its version asks for is missing?): not comparable.')
        return 2
    frames, first = compare_memory(rows(work / 'memory.txt'), rows(work / 'mame' / 'memory.txt'))
    print(f'{found.set_name}: {frames} frames, memory ' + ('all equal' if not first else 'parts: ' + ', '.join(f'{name} at frame {at}' for name, at in first.items())))
    compared, changes, differ = compare_pictures(rows(work / 'pictures.txt'), rows(work / 'mame' / 'pictures.txt'))
    print(f'pictures: {compared} compared, {len(differ)} differ{" (first: " + ", ".join(map(str, differ[:8])) + ")" if differ else ""}; {changes} at a change of width left out')
    if not args.no_sound:
        lines = compare_sound(work / 'sound.raw', work / 'mame' / 'sound.wav')
        print('\n'.join(lines) if lines else 'sound: MAME is silent on this run')
    return 1 if first or differ else 0


if __name__ == '__main__':
    raise SystemExit(main())
