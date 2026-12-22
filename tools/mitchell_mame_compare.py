"""Compare a converted game of Mitchell's Kabuki board with MAME 0.289, frame by frame (development check, nothing here is shipped).

    python -B tools/mitchell_mame_compare.py SET --game Game.exe --mame MAME.exe --roms ROMS_FOLDER [--frames 3600] [--step 10] [--route attract|play] [--work DIR]

The converted game and MAME run the same set with the same inputs, from a blank memory. A frame runs from one start of the vertical blank to the next on both
sides: MAME's machine time is a whole number of frames there. The game plays the route as its script; a Lua script replaces what the Z80 reads of the players'
three ports in MAME by the values of the frame the read falls in (the blanking and the EEPROM's line stay MAME's). MAME gives its picture at its native size
every `step` frames, compared pixel for pixel, and its sound at the rate of the YM2413: levels and spectra of every second, then the difference of the samples.

What it measures: agreement with MAME 0.289, whose source this model was written from. It is not a measure of the boards themselves.
MAME must be a local copy you obtained yourself; nothing of it, and no ROM, enters this repository. The romset folder is read in place.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import konami_routes, mitchell_board, mitchell_catalogue

WIDTH, HEIGHT, RATE = 384, 240, 55556                       # 4 MHz / 72 is 55,555.6
WORDS = {'button1': 0x001, 'button2': 0x002, 'button3': 0x004, 'button4': 0x008, 'start': 0x040, 'coin': 0x080, 'joystick_up': 0x100, 'joystick_down': 0x200,
         'joystick_left': 0x400, 'joystick_right': 0x800}
PORTS = {0: 'IN0', 1: 'IN1', 2: 'IN2'}                      # by the Z80's port
LUA = r'''
local out, last, step = "%(out)s", %(last)d, %(step)d
local events = %(events)s
local space = manager.machine.devices[":maincpu"].spaces["io"]
local screen = manager.machine.screens[":screen"]
local period = screen.frame_period
local function value(port)
  -- the frame whose vertical blank started last; a hair is added because the start itself belongs to the new frame
  local frame, best = math.floor(manager.machine.time:as_double() / period + 1e-6), nil
  for _, e in ipairs(events[port]) do if e[1] <= frame then best = e[2] else break end end
  return best
end
odd, taps = {}, {}                                          -- global on purpose: a tap lives only as long as its handle
for port = 0, 2 do
  taps[port] = space:install_read_tap(port, port, "rr_" .. port, function(offset, data, mask)
    if (data & 0xff) ~= events[port][1][2] and not odd[port] then      -- nothing is pressed in MAME: what it reads there is its own resting value
      odd[port] = true
      local file = io.open(out .. "/ports.txt", "a")
      file:write(string.format("%%d MAME %%02x ours %%02x\n", port, data & 0xff, events[port][1][2]))
      file:close()
    end
    return value(port)
  end)
end
subscription = emu.add_machine_frame_notifier(function()
  local f = screen:frame_number()
  if f %% step == 0 then
    -- not screen:pixels(): after the flip it holds the picture before, under the palette of now
    local px = manager.machine.video:snapshot_pixels()
    local file = io.open(out .. string.format("/%%06d.raw", f), "wb")
    file:write(px)
    file:close()
  end
  if f >= last then manager.machine:exit() end
end)
'''


def port_events(game: dict, script: str) -> dict[int, list[tuple[int, int]]]:
    """The script's words as the values of the players' ports: {Z80 port: [(frame, value)]}, the resting value first."""
    fields = []
    for number, port in PORTS.items():
        for mask, kind, player in game['inputs'][port]['inputs']:
            action = kind.rstrip('0123456789') if kind.startswith(('coin', 'start')) else kind
            seat = int(kind[-1]) - 1 if kind.startswith(('coin', 'start')) else player - 1
            if action in WORDS:
                fields.append((number, mask, seat, WORDS[action]))
    events = {number: [(-1, game['inputs'][port]['default'])] for number, port in PORTS.items()}
    for line in script.splitlines():
        frame, *words = line.split()
        words = [int(word, 16) for word in words if '=' not in word]
        for number, port in PORTS.items():
            value = game['inputs'][port]['default']
            for where, mask, seat, bit in fields:
                if where == number and seat < len(words) and words[seat] & bit:
                    value ^= mask
            if value != events[number][-1][1]:
                events[number].append((int(frame), value))              # both count the vertical blanks since the reset
    return events


def samples(path: Path):
    import numpy
    import wave
    if path.suffix == '.wav':
        with wave.open(str(path), 'rb') as file:
            if file.getframerate() != RATE:
                raise SystemExit(f'MAME wrote the sound at {file.getframerate()} Hz, {RATE} expected.')
            return numpy.frombuffer(file.readframes(file.getnframes()), dtype='<i2').astype(float).reshape(-1, file.getnchannels()).mean(axis=1)
    return numpy.frombuffer(path.read_bytes(), dtype='<i2').astype(float)


def compare_sound(mame_wav: Path, pcm: Path) -> dict:
    """Levels and averaged spectra of the windows of a second that sound on both sides, and what is left of a second once the two are laid on each other."""
    import numpy
    theirs, ours = samples(mame_wav), samples(pcm)
    levels, left, lags, spectra, silent = [], [], [], [0.0, 0.0], 0
    window = numpy.hanning(RATE)
    for start in range(RATE, min(len(theirs), len(ours)) - 2 * RATE, RATE):
        a, b = theirs[start:start + RATE], ours[start:start + RATE]
        a, b = a - a.mean(), b - b.mean()
        if a.std() < 20 or b.std() < 20:
            silent += int((a.std() < 20) != (b.std() < 20))
            continue
        levels.append(20 * numpy.log10(b.std() / a.std()))
        spectra[0] = spectra[0] + abs(numpy.fft.rfft(a * window))
        spectra[1] = spectra[1] + abs(numpy.fft.rfft(b * window))
        shifts = numpy.fft.irfft(numpy.fft.rfft(a, 2 * RATE) * numpy.conj(numpy.fft.rfft(b, 2 * RATE)))
        lag = int(numpy.argmax(shifts))
        lag -= 2 * RATE if lag > RATE else 0
        moved = theirs[start + lag:start + lag + RATE] if start + lag >= 0 else a
        moved = moved - moved.mean()
        lags.append(lag)
        left.append(20 * numpy.log10(max((moved - b).std(), 1e-9) / a.std()))
    if not levels:
        return {'compared': False, 'reason': 'no window sounds on both sides', 'one_side_silent': silent}
    cosine = float((spectra[0] * spectra[1]).sum() / numpy.sqrt((spectra[0] ** 2).sum() * (spectra[1] ** 2).sum()))
    return {'compared': True, 'windows': len(levels), 'one_side_silent': silent, 'level_median_db': round(float(numpy.median(levels)), 3),
            'level_worst_db': round(float(max(levels, key=abs)), 3), 'spectrum_cosine': round(cosine, 5),
            'difference_median_db': round(float(numpy.median(left)), 1), 'difference_worst_db': round(float(max(left)), 1), 'lag_samples': [min(lags), max(lags)]}


def bitmap(path: Path) -> bytes:
    """The 24-bit BMP the player writes, as rows of blue, green, red from the top."""
    data = path.read_bytes()
    first, width, height, bits = int.from_bytes(data[10:14], 'little'), int.from_bytes(data[18:22], 'little'), int.from_bytes(data[22:26], 'little', signed=True), data[28]
    if (width, abs(height)) != (WIDTH, HEIGHT) or bits not in (24, 32):
        raise SystemExit(f'{path}: a picture of {width} x {abs(height)} at {bits} bits')
    size, pitch = bits // 8, (width * bits // 8 + 3) & ~3
    rows = [data[first + pitch * y:first + pitch * y + width * size] for y in range(abs(height))]
    joined = b''.join(reversed(rows) if height > 0 else rows)
    if size == 3:
        return joined
    out = bytearray(WIDTH * HEIGHT * 3)
    for channel in range(3):
        out[channel::3] = joined[channel::4]
    return bytes(out)


def compare(name: str, exe: Path, mame: Path, roms: str, frames: int, step: int, route: str, work: Path, offset: int) -> dict:
    game = mitchell_catalogue.by_set()[name]
    if game['analogue'] and route != 'attract':
        raise SystemExit('The play route of a game with dials is not compared: the board counts them, and a tap on its ports does not reach the counters.')
    work = work / name / route
    shutil.rmtree(work, ignore_errors=True)
    for folder in ('mame', 'ours'):
        (work / folder).mkdir(parents=True)
    script = konami_routes.route(game, f'mame:{name}', frames, mitchell_board.COIN_FRAME) if route == 'play' else '0 000 000\n'
    if name in mitchell_board.MENU_FIRST:
        script = mitchell_board.past_menu(script)
    (work / 'route.txt').write_text(script, encoding='ascii', newline='\n')
    events = port_events(game, script)
    lua = work / 'capture.lua'
    lua.write_text(LUA % {'out': (work / 'mame').as_posix(), 'last': frames, 'step': step,
                          'events': '{' + ','.join('[%d]={%s}' % (port, ','.join('{%d,%d}' % row for row in rows)) for port, rows in events.items()) + '}'}, encoding='utf-8')
    hidden = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    quiet = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    subprocess.run([str(exe), '--headless', '--frames', str(frames), '--script', str(work / 'route.txt'), '--capture', str(work / 'ours'), '--capture-every', '1' if step < 5 else str(step),
                    '--pcm', str(work / 'ours.pcm'), '--report', str(work / 'ours.json')], check=True, capture_output=True, timeout=1800, creationflags=hidden, env=quiet)
    run = subprocess.run([str(mame), name, '-rompath', roms, '-video', 'none', '-sound', 'none', '-nothrottle', '-skip_gameinfo', '-nomouse',
                          '-snapview', 'native', '-snapsize', f'{WIDTH}x{HEIGHT}', '-nosnapbilinear', '-norotate',
                          '-autoboot_script', str(lua), '-autoboot_delay', '0', '-cfg_directory', str(work / 'cfg'), '-nvram_directory', str(work / 'nvram'),
                          '-wavwrite', str(work / 'mame.wav'), '-samplerate', str(RATE)],
                         capture_output=True, text=True, timeout=1800, cwd=mame.parent, creationflags=hidden, env=quiet)
    captures = sorted((work / 'mame').glob('*.raw'))
    if run.returncode or not captures:
        return {'set': name, 'route': route, 'comparable': False, 'reason': (run.stdout + run.stderr).strip()[-400:]}
    ours = {int(''.join(filter(str.isdigit, path.stem))): path for path in (work / 'ours').glob('*.bmp')}
    results = []
    for capture in captures:
        mine = ours.get(int(capture.stem) + offset)
        if mine is None or int(capture.stem) < 1:
            continue
        raw = capture.read_bytes()
        if len(raw) != WIDTH * HEIGHT * 4:
            return {'set': name, 'comparable': False, 'reason': f'MAME saved {len(raw)} bytes a picture'}
        theirs, mine = bytearray(WIDTH * HEIGHT * 3), bitmap(mine)
        theirs[0::3], theirs[1::3], theirs[2::3] = raw[0::4], raw[1::4], raw[2::4]
        different = 0 if theirs == mine else sum(theirs[at:at + 3] != mine[at:at + 3] for at in range(0, len(mine), 3))
        results.append({'frame': int(capture.stem), 'different_pixels': different})
    summary = {'set': name, 'route': route, 'comparable': True, 'compared': len(results), 'identical': sum(not row['different_pixels'] for row in results),
               'first_difference': next((row['frame'] for row in results if row['different_pixels']), None),
               'worst_pixels': max((row['different_pixels'] for row in results), default=0), 'sound': compare_sound(work / 'mame.wav', work / 'ours.pcm')}
    if (odd := work / 'mame' / 'ports.txt').is_file():
        summary['resting_ports_that_differ'] = odd.read_text(encoding='ascii').splitlines()
    (work / 'report.json').write_text(json.dumps({**summary, 'frames': results}, indent=1), encoding='utf-8')
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('set')
    parser.add_argument('--game', type=Path, required=True)
    parser.add_argument('--mame', type=Path, default=os.environ.get('RETRO_RECOMP_MAME'))
    parser.add_argument('--roms', default=os.environ.get('RETRO_RECOMP_MAME_ROMS'))
    parser.add_argument('--frames', type=int, default=3600)
    parser.add_argument('--step', type=int, default=10)
    parser.add_argument('--route', choices=('attract', 'play'), default='attract')
    parser.add_argument('--offset', type=int, default=1, help='our picture = MAME picture + offset')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'mitchell-mame-compare')
    options = parser.parse_args()
    if not options.mame or not options.roms:
        parser.error('--mame and --roms (or RETRO_RECOMP_MAME and RETRO_RECOMP_MAME_ROMS) are required')
    print(json.dumps(compare(options.set, options.game, Path(options.mame), options.roms, options.frames, options.step, options.route, options.work, options.offset), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
