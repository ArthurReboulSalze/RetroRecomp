"""Compare a converted game of Mitchell's Kabuki board with MAME 0.289, frame by frame (development check, nothing here is shipped).

    python -B tools/mitchell_mame_compare.py SET --game Game.exe --mame MAME.exe --roms ROMS_FOLDER [--frames 3600] [--step 10] [--route attract|play] [--voices ymfm|own] [--operator-menu] [--work DIR]

The converted game and MAME run the same set with the same inputs, from a blank memory. A frame runs from one start of the vertical blank to the next on both
sides: MAME's machine time is a whole number of frames there. The game plays the route as its script; a Lua script replaces what the Z80 reads of the players'
three ports in MAME by the values of the frame the read falls in (the blanking and the EEPROM's line stay MAME's). MAME gives its picture at its native size
every `step` frames, compared pixel for pixel, and its sound at the rate of the YM2413: levels and spectra of every second, then the difference of the samples.

The dials (Block Block's sets that have them): the script's places are given to MAME's own inputs at the start of each frame, and MAME's code counts them. The report says how many
counts the game read that were not 0, and how many times MAME's input did not hold the script's place (0 expected).

The YM2413's voices. The chip holds a table of 144 bytes. MAME reads it from the device romset `ym2413.zip`; our games have ymfm's free table, which differs from it in
24 bytes. `--voices ymfm` (the default, and what docs/MITCHELL.md gives) writes a `ym2413.zip` from the table in the pinned ymfm's source (BSD-3-Clause, in .deps after a first
conversion) in the work folder and puts that folder first in MAME's path, so that both sides play the same voices: MAME says that its checksum is wrong and goes on.
Nothing else is needed to make the figures again but MAME, the romset and the converted game. `--voices own` leaves MAME the `ym2413.zip` of your own `--roms` folder, a
dump of a real chip that this project neither holds nor points to: the figures then include the difference of the two tables. The report names the choice.

The two games that open on the operator's menu (mitchell_board.MENU_FIRST) leave it by themselves here. The game runs first and its report gives the frames its button went
down and up; MAME then gets the second player's Start at the same frames, and `from_the_game_on` counts the pictures after it. `--operator-menu` compares the plain start-up
instead: the game leaves the menu alone (RETRO_RECOMP_OPERATOR_MENU=1) and the route presses that Start on both sides.

What it measures: agreement with MAME 0.289, whose source this model was written from. It is not a measure of the boards themselves.
MAME must be a local copy you obtained yourself; nothing of it, and no ROM, enters this repository. The romset folder is read in place.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import konami_routes, mitchell_board, mitchell_catalogue

WIDTH, HEIGHT, RATE = 384, 240, 55556                       # 4 MHz / 72 is 55,555.6
WORDS = {'button1': 0x001, 'button2': 0x002, 'button3': 0x004, 'button4': 0x008, 'start': 0x040, 'coin': 0x080, 'joystick_up': 0x100, 'joystick_down': 0x200,
         'joystick_left': 0x400, 'joystick_right': 0x800}
PORTS = {0: 'IN0', 1: 'IN1', 2: 'IN2'}                      # by the Z80's port
LUA = r'''
local out, last, step = "%(out)s", %(last)d, %(step)d
local events, dials, counted = %(events)s, %(dials)s, %(counted)s   -- of the ports, of the two dials, and whether the players' ports go through their counters
local space = manager.machine.devices[":maincpu"].spaces["io"]
local screen = manager.machine.screens[":screen"]
local period = screen.frame_period
local function value(rows)
  -- the frame whose vertical blank started last; a hair is added because the start itself belongs to the new frame
  local frame, best = math.floor(manager.machine.time:as_double() / period + 1e-6), nil
  for _, e in ipairs(rows) do if e[1] <= frame then best = e[2] else break end end
  return best
end
odd, taps = {}, {}                                          -- global on purpose: a tap lives only as long as its handle
-- MAME's own code counts the dials: it is given their place at the start of each frame, through the emulated input, and the counts it answers are left alone.
local places, selected = {}, false
if counted then
  for number = 1, #dials do
    local input = manager.machine.ioport.ports[":DIAL" .. number]
    for _, field in pairs(input.fields) do places[number] = {input = input, field = field} end
  end
  taps.control = space:install_write_tap(1, 1, "rr_control", function(offset, data, mask) if data ~= 0x08 then selected = data ~= 0x80 end end)
end
local function turn() for number, place in ipairs(places) do place.field:set_value(value(dials[number])) end end
turn()
for port = 0, 2 do
  taps[port] = space:install_read_tap(port, port, "rr_" .. port, function(offset, data, mask)
    local direction = 0                                      -- the bit that is not a button: the way the dial last went
    if counted and port > 0 then
      turns = turns or {0, 0, 0}
      if places[port] and places[port].input:read() ~= value(dials[port]) then turns[3] = turns[3] + 1 end
      if selected then turns[port] = turns[port] + (data ~= 0 and 1 or 0) return data end
      direction = 8
    end
    if (data | direction) & 0xff ~= events[port][1][2] | direction and not odd[port] then      -- nothing is pressed in MAME: what it reads there is its own resting value
      odd[port] = true
      local file = io.open(out .. "/ports.txt", "a")
      file:write(string.format("%%d MAME %%02x ours %%02x\n", port, data & 0xff, events[port][1][2]))
      file:close()
    end
    return value(events[port]) & ~direction | data & direction
  end)
end
subscription = emu.add_machine_frame_notifier(function()
  local f = screen:frame_number()
  turn()
  if f %% step == 0 then
    -- not screen:pixels(): after the flip it holds the picture before, under the palette of now
    local px = manager.machine.video:snapshot_pixels()
    local file = io.open(out .. string.format("/%%06d.raw", f), "wb")
    file:write(px)
    file:close()
  end
  if f >= last then
    if turns then
      local file = io.open(out .. "/dials.txt", "w")
      file:write(string.format("%%d %%d %%d", turns[1], turns[2], turns[3]))
      file:close()
    end
    manager.machine:exit()
  end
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


def dial_events(script: str) -> list[list[tuple[int, int]]]:
    """The places the script gives the two dials: per dial, [(frame, 0 to 255)], 0 first."""
    events = [[(-1, 0)], [(-1, 0)]]
    for line in script.splitlines():
        frame, *words = line.split()
        for word in words:
            if word.startswith(('a0=', 'a1=')) and (place := int(word[3:]) & 0xff) != events[int(word[1])][-1][1]:
                events[int(word[1])].append((int(frame), place))
    return events


def lua_rows(rows: list[tuple[int, int]]) -> str:
    return '{%s}' % ','.join('{%d,%d}' % row for row in rows)


MENU_FRAME = 300                                             # the plain start-up: the menu has long been up


def past_menu(script: str, down: int, up: int) -> str:
    """The same route with the second player's Start held from frame `down` to frame `up`, before the route's first row but the one at 0 (mitchell_board.coin_frame)."""
    first, rest = script.split('\n', 1)
    if rest and int(rest.split()[0]) < up:
        raise SystemExit('The route starts before the menu is left.')
    return f'{first}\n{down} 000 {konami_routes.START:03x}\n{up} 000 000\n{rest}'


def voices_romset(folder: Path, source: str) -> Path:
    """MAME's `ym2413.zip` with the voices of ymfm's own YM2413 (`source`: the text of ymfm_opl.cpp) in place of the chip's."""
    table = re.search(r'uint8_t const ym2413::s_default_instruments\[\] =\s*\{(.*?)\};', source, re.S)
    values = bytes(int(value, 16) for value in re.findall(r'0x([0-9A-Fa-f]{2})\b', re.sub(r'//.*', '', table[1]))) if table else b''
    if len(values) != 144:
        raise SystemExit("The YM2413's table was not found in ymfm's source.")
    folder.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(folder / 'ym2413.zip', 'w') as file:
        file.writestr('ym2413_instruments.bin', values)
    return folder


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
    levels, left, lags, spectra, high, silent = [], [], [], [0.0, 0.0], [], 0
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
        power = abs(numpy.fft.rfft((moved - b) * window)) ** 2              # a second: one value a hertz
        high.append(100 * float(power[4000:].sum() / max(power.sum(), 1e-9)))
    if not levels:
        return {'compared': False, 'reason': 'no window sounds on both sides', 'one_side_silent': silent}
    cosine = float((spectra[0] * spectra[1]).sum() / numpy.sqrt((spectra[0] ** 2).sum() * (spectra[1] ** 2).sum()))
    return {'compared': True, 'windows': len(levels), 'one_side_silent': silent, 'level_median_db': round(float(numpy.median(levels)), 3),
            'level_worst_db': round(float(max(levels, key=abs)), 3), 'spectrum_cosine': round(cosine, 5),
            'difference_median_db': round(float(numpy.median(left)), 1), 'difference_worst_db': round(float(max(left)), 1),
            'difference_above_4khz_percent': round(float(numpy.median(high))), 'lag_samples': [min(lags), max(lags)]}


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


def compare(name: str, exe: Path, mame: Path, roms: str, frames: int, step: int, route: str, work: Path, offset: int, voices: str = 'ymfm', operator_menu: bool = False) -> dict:
    game = mitchell_catalogue.by_set()[name]
    work = work / name / route
    shutil.rmtree(work, ignore_errors=True)
    for folder in ('mame', 'ours'):
        (work / folder).mkdir(parents=True)
    if voices == 'ymfm':
        ymfm = ROOT / '.deps/ymfm/src/ymfm_opl.cpp'
        if not ymfm.is_file():
            raise SystemExit(f'{ymfm} is not here: a conversion fetches the pinned ymfm. Or give --voices own.')
        roms = f'{voices_romset(work / "voices", ymfm.read_text(encoding="utf-8"))};{roms}'
    script = konami_routes.route(game, f'mame:{name}', frames, mitchell_board.coin_frame(game)) if route == 'play' else '0 000 000\n'
    if game['analogue']:
        script = mitchell_board.turned(script)
    if name in mitchell_board.MENU_FIRST and operator_menu:
        script = past_menu(script, MENU_FRAME, MENU_FRAME + 8)
    (work / 'route.txt').write_text(script, encoding='ascii', newline='\n')
    hidden = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    quiet = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', RETRO_RECOMP_OPERATOR_MENU=str(int(operator_menu)))
    subprocess.run([str(exe), '--headless', '--frames', str(frames), '--script', str(work / 'route.txt'), '--capture', str(work / 'ours'), '--capture-every', '1' if step < 5 else str(step),
                    '--pcm', str(work / 'ours.pcm'), '--report', str(work / 'ours.json')], check=True, capture_output=True, timeout=1800, creationflags=hidden, env=quiet)
    menu = json.loads((work / 'ours.json').read_text(encoding='utf-8')).get('operator_menu')
    if menu:
        script = past_menu(script, menu['button_down'], menu['button_up'])
    events = port_events(game, script)
    lua = work / 'capture.lua'
    lua.write_text(LUA % {'out': (work / 'mame').as_posix(), 'last': frames, 'step': step,
                          'events': '{' + ','.join(f'[{port}]={lua_rows(rows)}' for port, rows in events.items()) + '}',
                          'dials': '{' + ','.join(map(lua_rows, dial_events(script) if game['analogue'] else [])) + '}', 'counted': str(game['dials']).lower()}, encoding='utf-8')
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
    summary = {'set': name, 'route': route, 'voices': voices, 'comparable': True, 'compared': len(results), 'identical': sum(not row['different_pixels'] for row in results),
               'first_difference': next((row['frame'] for row in results if row['different_pixels']), None),
               'worst_pixels': max((row['different_pixels'] for row in results), default=0), 'sound': compare_sound(work / 'mame.wav', work / 'ours.pcm')}
    if menu:
        after = [row for row in results if row['frame'] >= menu['button_up']]
        summary |= {'operator_menu': menu, 'from_the_game_on': {'compared': len(after), 'identical': sum(not row['different_pixels'] for row in after)}}
    if (turned := work / 'mame' / 'dials.txt').is_file():
        first, second, wrong = map(int, turned.read_text(encoding='ascii').split())
        summary['dials'] = {'counts_read_that_moved': [first, second], 'reads_where_mame_held_another_place': wrong}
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
    parser.add_argument('--voices', choices=('ymfm', 'own'), default='ymfm', help="the YM2413's table in MAME (above)")
    parser.add_argument('--operator-menu', action='store_true', help='the plain start-up of the two quizzes of 1991 (above)')
    parser.add_argument('--offset', type=int, default=1, help='our picture = MAME picture + offset')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'mitchell-mame-compare')
    options = parser.parse_args()
    if not options.mame or not options.roms:
        parser.error('--mame and --roms (or RETRO_RECOMP_MAME and RETRO_RECOMP_MAME_ROMS) are required')
    print(json.dumps(compare(options.set, options.game, Path(options.mame), options.roms, options.frames, options.step, options.route, options.work, options.offset, options.voices, options.operator_menu), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
