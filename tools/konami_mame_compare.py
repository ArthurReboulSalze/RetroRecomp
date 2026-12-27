"""Compare a Konami 68000 board or a GX400 one with MAME 0.289, frame by frame (development check, nothing here is shipped).

    python -B tools/konami_mame_compare.py SET --probe konami_probe --board BOARD_DIR --mame MAME.exe --roms ROMS_FOLDER
                                           [--frames 3600] [--step 10] [--route attract|play] [--sound] [--work DIR]

The probe (native/konami_machine/konami_probe.c) and MAME run the same set with the same inputs. A frame runs from one start of the vertical
blank to the next on both sides: MAME's machine time is a whole number of frames there. The values of the input ports are the route's: the
probe takes them from a file, and a Lua script replaces what the 68000 reads in MAME by the values of the frame the read falls in. MAME saves
its screen at its native size every `step` frames; the pictures are then compared pixel for pixel, and with `--sound` the levels and spectra of the sound.

What it measures: agreement with MAME 0.289, whose source this model was written from. It is not a measure of the boards themselves.
MAME must be a local copy you obtained yourself; nothing of it, and no ROM, enters this repository. The romset folder is read in place.
"""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import gx400_board, gx400_catalogue, konami_catalogue
from retrorecomp.konami_machine import unit
from retrorecomp.stamp_units import units

BOARDS = {name: board for family in units('konami') for name, board in unit(family).boards.items()}
COIN_FRAMES = {**{name: board.coin_frame for name, board in BOARDS.items()}, **gx400_board.COIN_FRAME}
AUDIO_RATES = {'xmen': 62500, 'rng': 48000}                           # the others: 3,579,545 / 64
GAINS = {'rng': 4}                                                   # ours is that many times louder on purpose (konami_board4.c, pcm_gain): taken off before comparing
WIDTHS = {**{name: board.width for name, board in BOARDS.items()}, **dict.fromkeys(('salamand', 'blkpnthr', 'nemesis', 'gx400', 'gradius', 'konamigt', 'rf2_gx400', 'hcrash', 'citybomb', 'nyanpani'), 256)}
HEIGHT = 224
# The columns of MAME's picture left of ours: the tmnt board's first 8 fall in the monitor's overscan, MAME shows them (konami_board1.c).
MAME_LEFT = {'tmnt': 8}
# Where the 68000 reads each port (the low byte of a word).
PORT_ADDRESSES = {
    'mia': {0x0a0000: 'COINS', 0x0a0002: 'P1', 0x0a0004: 'P2', 0x0a0010: 'DSW1', 0x0a0012: 'DSW2', 0x0a0018: 'DSW3'},
    'tmnt': {0x0a0000: 'COINS', 0x0a0002: 'P1', 0x0a0004: 'P2', 0x0a0006: 'P3', 0x0a0010: 'DSW1', 0x0a0012: 'DSW2', 0x0a0014: 'P4', 0x0a0018: 'DSW3'},
    # whole words
    'punkshot': {0x0a0000: 'DSW1_DSW2', 0x0a0002: 'COINS_DSW3', 0x0a0004: 'P3_P4', 0x0a0006: 'P1_P2'},
    'lgtnfght': {0x0a0000: 'COINS', 0x0a0002: 'P1', 0x0a0004: 'P2', 0x0a0006: 'DSW1', 0x0a0008: 'DSW2', 0x0a0010: 'DSW3'},
    # the ports that carry the EEPROM's lines are left to MAME: none of the route's inputs is there
    'blswhstl': {0x700000: 'P1', 0x700002: 'P2', 0x700004: 'COINS'},
    'ssriders': {0x1c0000: 'P1', 0x1c0002: 'P2', 0x1c0004: 'P3', 0x1c0006: 'P4', 0x1c0100: 'COINS'},
    'tmnt2': {0x1c0000: 'P1', 0x1c0002: 'P2', 0x1c0004: 'P3', 0x1c0006: 'P4', 0x1c0100: 'COINS'},
    'xmen': {0x10a000: 'P2_P4', 0x10a002: 'P1_P3', 0x10a004: 'EEPROM'},
    'thndrx2': {0x500200: 'P1_COINS', 0x500202: 'P2_EEPROM'},
    'salamand': {0x0c0002: 'DSW0', 0x0c2000: 'IN0', 0x0c2002: 'IN1', 0x0c2004: 'IN2', 0x0c2006: 'DSW1'},
    # WHEEL_WORD: the wheel and two pedals in one word; ADC: the converter of the wheel and the pedal. Both are put together from the ports they show.
    'konamigt': {0x070000: 'WHEEL_WORD', 0x05c400: 'DSW0', 0x05c402: 'DSW1', 0x05cc00: 'IN0', 0x05cc02: 'IN1', 0x05cc04: 'IN2', 0x05cc06: 'TEST'},
    'rf2_gx400': {0x070000: 'WHEEL_WORD', 0x05c402: 'DSW0', 0x05c404: 'DSW1', 0x05c406: 'TEST', 0x05cc00: 'IN0', 0x05cc02: 'IN1', 0x05cc04: 'IN2'},
    'hcrash': {0x0c4002: 'ADC', 0x0c0002: 'DSW0', 0x0c0004: 'DSW1', 0x0c0006: 'TEST', 0x0c000a: 'IN0', 0x0c4000: 'IN1'},
    'citybomb': {0x0f0020: 'ADC', 0x0f0000: 'DSW1', 0x0f0002: 'IN2', 0x0f0004: 'IN1', 0x0f0006: 'IN0', 0x0f0008: 'DSW0'},
    'nyanpani': {0x070000: 'DSW1', 0x070002: 'IN2', 0x070004: 'IN1', 0x070006: 'IN0', 0x070008: 'DSW0'},
    'nemesis': {0x05c400: 'DSW0', 0x05c402: 'DSW1', 0x05cc00: 'IN0', 0x05cc02: 'IN1', 0x05cc04: 'IN2', 0x05cc06: 'TEST'},
    'gx400': {0x05c402: 'DSW0', 0x05c404: 'DSW1', 0x05c406: 'TEST', 0x05cc00: 'IN0', 0x05cc02: 'IN1', 0x05cc04: 'IN2'},
    'gradius': {0x05c402: 'DSW0', 0x05c404: 'DSW1', 0x05c406: 'TEST', 0x05cc00: 'IN0', 0x05cc02: 'IN1', 0x05cc04: 'IN2'},
    'blkpnthr': {0x0c0002: 'DSW0', 0x0c2000: 'IN0', 0x0c2002: 'IN1', 0x0c2004: 'IN2', 0x0c2006: 'DSW1'},
    # two players' ports in one word (low byte the first); the field bit of SYSTEM, the EEPROM's line and the high byte of DSW stay MAME's
    'rng': {0x480000: 'P1_P3', 0x480002: 'P2_P4', 0x480004: 'SYSTEM', 0x480006: 'DSW'},
}
# ports read as one word made of two of the catalogue's (low byte, high byte)
JOINED = {'rng': {'P1_P3': ('P1', 'P3'), 'P2_P4': ('P2', 'P4')}}
LUA = r'''
local out, last, step = "%(out)s", %(last)d, %(step)d
local events = %(events)s
local addresses = %(addresses)s
local space = manager.machine.devices[":maincpu"].spaces["program"]
local screen = manager.machine.screens[":screen"]
local period = screen.frame_period
local function value(name, at)
  -- the frame whose vertical blank started last; a hair is added because the start itself belongs to the new frame
  local frame = math.floor((at or manager.machine.time:as_double()) / period + 1e-6) + 1
  local best = nil
  for _, e in ipairs(events[name]) do
    if e[1] <= frame then best = e[2] else break end
  end
  return best
end
odd = {}
local adc_bits = %(adc)s
local selected = %(wheel_first)d                         -- the converter's input: 1 the wheel, 0 the pedal
local select_address, select_mask = %(select)s
if select_address then
  select_tap = space:install_write_tap(select_address, select_address + 1, "rr_select", function(offset, data, mask)
    if mask & select_mask ~= 0 then
      if select_mask == 0x00ff then selected = ({[0] = 0, [12] = 0, [1] = 1, [13] = 1})[data & 15] or selected
      else selected = (data & 0x1000) == 0 and 1 or 0 end
    end
  end)
end
converted, converted_at = 0, nil
for address, name in pairs(addresses) do
  if name == "ADC" then
    start_tap = space:install_write_tap(address, address + 1, "rr_start", function(offset, data, mask)
      converted, converted_at = selected, manager.machine.time:as_double() + %(adc_time)s
    end)
  end
end
taps = {}   -- global on purpose: a tap lives only as long as its handle
for address, name in pairs(addresses) do
  taps[#taps + 1] = space:install_read_tap(address, address + 1, "rr_" .. name, function(offset, data, mask)
    if name == "WHEEL_WORD" then
      local pedals = value("IN3")
      return ((pedals & 0x20) ~= 0 and 0x0300 or 0) | ((pedals & 0x40) ~= 0 and 0xf000 or 0) | (value("WHEEL") & 0x7f)
    end
    if name == "ADC" then return converted == 1 and value("WHEEL", converted_at) or value("ACCEL", converted_at) end      -- as it was at the end of the conversion
    -- the EEPROM's two lines stay MAME's
    if name == "P2_EEPROM" then return (data & 0x0300) | (value(name) & 0xfcff) end
    if name == "EEPROM" then return (data & 0x00c0) | (value(name) & 0xff3f) end
    local adc = adc_bits[name]                        -- the converter's line (or the field bit, an EEPROM line) stays MAME's
    if adc then return (data & adc) | (value(name) & (0xffff ~ adc)) end
    -- nothing is pressed in MAME: what it reads there is its own resting value, which the catalogue's must equal
    if (data & mask) ~= (events[name][1][2] & mask) and not odd[name] then
      odd[name] = true
      local file = io.open(out .. "/ports.txt", "a")
      file:write(string.format("%%s MAME %%04x ours %%04x\n", name, data & mask, events[name][1][2] & mask))
      file:close()
    end
    return value(name)
  end)
end
subscription = emu.add_machine_frame_notifier(function()
  local f = screen:frame_number()
  if (f + %(offset)d) %% step == 0 then
    -- not screen:pixels(): after the flip it holds the picture before, under the palette of now
    local px = manager.machine.video:snapshot_pixels()
    local file = io.open(out .. string.format("/%%06d.raw", f), "wb")
    file:write(px)
    file:close()
  end
  if f >= last then manager.machine:exit() end
end)
'''


def play_events(game: dict, frames: int, seed: int = 68000) -> list[tuple[int, str, int]]:
    """(frame, port, raw value): nothing for a while, a coin and a start for each player, then directions and buttons drawn from a seed."""
    default = {port: game['inputs'][port]['default'] for port in game['inputs'] if port != 'EEPROMOUT'}
    fields = {}
    for port, entry in game['inputs'].items():
        for mask, kind, player in entry['inputs']:
            fields.setdefault((kind, player), (port, mask))
    rng, held, rows = random.Random(seed), {}, []

    def change(frame: int, pressed: set) -> None:
        values = dict(default)
        for key in pressed:
            if key in fields:
                port, mask = fields[key]
                values[port] ^= mask                    # pressed: the other level, whichever rests
        for port, value in values.items():
            if held.get(port, default[port]) != value:
                rows.append((frame, port, value))
                held[port] = value

    for control in game.get('analogue', ()):                    # the wheel's and the pedal's ports, half a second to two each time
        port, frame = gx400_board.CHANNELS[control['channel']], COIN_FRAMES.get(game['board'], 600) + 200
        while frame < frames:
            high = rng.random() < 0.8
            rows.append((frame, port, rng.randint(control['min'], control['max']) if control['kind'] != 'pedal' else control['max'] if high else control['min']))
            frame += rng.randint(30, 120)
    start = COIN_FRAMES.get(game['board'], 600)
    for player in range(1, game['players'] + 1):
        change(start, {(f'coin{player}', 1)})
        change(start + 8, set())
        change(start + 40, {(f'start{player}', 1), ('button1', player)})
        change(start + 48, set())
        start += 60
    for frame in range(start, frames, 24):
        pressed = set()
        for player in range(1, game['players'] + 1):
            pressed |= {(rng.choice(('joystick_right', 'joystick_right', 'joystick_left', 'joystick_up', 'joystick_down')), player)}
            pressed |= {(button, player) for button in ('button1', 'button2', 'button3') if rng.random() < 0.4}
        change(frame, pressed)
        change(frame + 12, {key for key in pressed if key[0].startswith('joystick')})
    return sorted(rows, key=lambda row: row[0])


def compare_sound(mame_wav: Path, pcm: Path, wanted: int, gain: int = 1) -> dict:
    """Levels and averaged spectra of one-second windows that sound on both sides."""
    import numpy
    import wave
    with wave.open(str(mame_wav), 'rb') as file:
        data = numpy.frombuffer(file.readframes(file.getnframes()), dtype='<i2').astype(float).reshape(-1, file.getnchannels()).mean(axis=1)
        rate = file.getframerate()
    ours = numpy.frombuffer(pcm.read_bytes(), dtype='<i2').astype(float).reshape(-1, 2).mean(axis=1) / gain
    if rate != wanted:
        raise SystemExit(f'MAME wrote the sound at {rate} Hz, {wanted} expected.')
    levels, mame_spectrum, our_spectrum, silent = [], 0.0, 0.0, 0
    for start in range(0, min(len(data), len(ours)) - rate, rate):
        a, b = data[start:start + rate], ours[start:start + rate]
        a, b = a - a.mean(), b - b.mean()
        if a.std() < 20 or b.std() < 20:
            silent += int((a.std() < 20) != (b.std() < 20))
            continue
        levels.append(20 * numpy.log10(b.std() / a.std()))
        mame_spectrum = mame_spectrum + abs(numpy.fft.rfft(a * numpy.hanning(rate)))
        our_spectrum = our_spectrum + abs(numpy.fft.rfft(b * numpy.hanning(rate)))
    if not levels:
        return {'compared': False, 'reason': 'no window sounds on both sides', 'one_side_silent': silent}
    cosine = float((mame_spectrum * our_spectrum).sum() / numpy.sqrt((mame_spectrum ** 2).sum() * (our_spectrum ** 2).sum()))
    return {'compared': True, 'windows': len(levels), 'one_side_silent': silent, 'level_median_db': round(float(numpy.median(levels)), 3),
            'level_worst_db': round(float(max(levels, key=abs)), 3), 'spectrum_cosine': round(cosine, 5)}


def compare(name: str, probe: Path, board: Path, mame: Path, roms: str, frames: int, step: int, route: str, work: Path, offset: int, sound: bool) -> dict:
    game = (konami_catalogue.by_set().get(name) or gx400_catalogue.by_set()[name])
    width, audio_rate = WIDTHS[game['board']], AUDIO_RATES.get(game['board'], 55930)
    skip = MAME_LEFT.get(game['board'], 0)
    mame_width = width + skip
    work = work / name / route
    shutil.rmtree(work, ignore_errors=True)
    for folder in ('mame', 'ours'):
        (work / folder).mkdir(parents=True)
    rows = play_events(game, frames) if route == 'play' else []
    (work / 'route.txt').write_text(''.join(f'{frame} {port} {value}\n' for frame, port, value in rows), encoding='ascii', newline='\n')
    resting = {**{port: entry['default'] for port, entry in game['inputs'].items()}, **{gx400_board.CHANNELS[c['channel']]: c['default'] for c in game.get('analogue', ())}}
    events = {port: [(0, default)] for port, default in resting.items()}
    for frame, port, value in rows:
        events[port].append((frame, value))
    for joined, (low, high) in JOINED.get(game['board'], {}).items():
        def at(port, frame):
            return [value for when, value in events[port] if when <= frame][-1]
        events[joined] = [(frame, at(low, frame) | at(high, frame) << 8) for frame in sorted({when for port in (low, high) for when, _ in events[port]})]
    lua = work / 'capture.lua'
    lua.write_text(LUA % {'out': (work / 'mame').as_posix(), 'last': frames + 2, 'step': step, 'offset': offset, 'wheel_first': 0, 'adc_time': {'hcrash': '73 / 640000'}.get(game['board'], '73 * 1e4 * 150e-12 / 1.1'), 'select': {'hcrash': '0x0c4000, 0x00ff', 'citybomb': '0x0f8000, 0xff00'}.get(game['board'], 'nil, 0'), 'adc': {'hcrash': '{IN1=0x40}', 'citybomb': '{IN2=0x80}', 'rng': '{SYSTEM=0x0200,DSW=0xff03}'}.get(game['board'], '{}'),
                          'events': '{' + ','.join('%s={%s}' % (port, ','.join('{%d,%d}' % e for e in items)) for port, items in events.items()) + '}',
                          'addresses': '{' + ','.join('[%d]="%s"' % item for item in PORT_ADDRESSES[game['board']].items()) + '}'}, encoding='utf-8')
    hidden = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
    subprocess.run([str(probe), str(board), '--frames', str(frames + 2), '--images', str(work / 'ours'), '--every', str(step),
                    '--input', str(work / 'route.txt'), '--trace', str(work / 'trace.txt'), *(['--pcm', str(work / 'ours.pcm')] if sound else [])],
                   check=True, capture_output=True, timeout=1800, creationflags=hidden)
    run = subprocess.run([str(mame), name, '-rompath', roms, '-video', 'none', '-sound', 'none', '-nothrottle', '-skip_gameinfo', '-nomouse',
                          '-snapview', 'native', '-snapsize', f'{mame_width}x{HEIGHT}', '-nosnapbilinear', '-norotate',
                          '-autoboot_script', str(lua), '-autoboot_delay', '0', '-cfg_directory', str(work / 'cfg'), '-nvram_directory', str(work / 'nvram'),
                          *(['-wavwrite', str(work / 'mame.wav'), '-samplerate', str(audio_rate)] if sound else [])],
                         capture_output=True, text=True, timeout=1800, cwd=mame.parent, creationflags=hidden,
                         env=dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy'))
    captures = sorted((work / 'mame').glob('*.raw'))
    if run.returncode or not captures:
        return {'set': name, 'route': route, 'comparable': False, 'reason': (run.stdout + run.stderr).strip()[-400:]}
    identical, results = 0, []
    for capture in captures:
        ours = work / 'ours' / f'{int(capture.stem) + offset:06d}.rgb'
        raw = capture.read_bytes()
        if not ours.is_file() or int(capture.stem) < 1:
            continue
        if len(raw) != mame_width * HEIGHT * 4:
            return {'set': name, 'comparable': False, 'reason': f'MAME saved {len(raw)} bytes a picture'}
        mine = ours.read_bytes()
        raw = b''.join(raw[(y * mame_width + skip) * 4:(y + 1) * mame_width * 4] for y in range(HEIGHT))     # MAME's own columns left of ours taken off
        theirs = bytearray(width * HEIGHT * 3)
        theirs[0::3], theirs[1::3], theirs[2::3] = raw[2::4], raw[1::4], raw[0::4]
        different = 0 if theirs == mine else sum(theirs[i:i + 3] != mine[i:i + 3] for i in range(0, len(mine), 3))
        identical += different == 0
        results.append({'frame': int(capture.stem), 'different_pixels': different})
    summary = {'set': name, 'route': route, 'comparable': True, 'compared': len(results), 'identical': identical,
               'first_difference': next((r['frame'] for r in results if r['different_pixels']), None)}
    if (odd := work / 'mame' / 'ports.txt').is_file():
        summary['resting_ports_that_differ'] = odd.read_text(encoding='ascii').splitlines()
    if sound:
        summary['sound'] = compare_sound(work / 'mame.wav', work / 'ours.pcm', audio_rate, GAINS.get(game['board'], 1)) if (work / 'mame.wav').is_file() else {'compared': False}
    (work / 'report.json').write_text(json.dumps({**summary, 'frames': results}, indent=1), encoding='utf-8')
    return summary


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('set')
    parser.add_argument('--probe', type=Path, required=True)
    parser.add_argument('--board', type=Path, required=True)
    parser.add_argument('--mame', type=Path, default=os.environ.get('RETRO_RECOMP_MAME'))
    parser.add_argument('--roms', default=os.environ.get('RETRO_RECOMP_MAME_ROMS'))
    parser.add_argument('--frames', type=int, default=3600)
    parser.add_argument('--step', type=int, default=10)
    parser.add_argument('--route', choices=('attract', 'play'), default='attract')
    parser.add_argument('--offset', type=int, default=1, help='our picture = MAME picture + offset; 1: ours are numbered by the frame they open, from 1')
    parser.add_argument('--sound', action='store_true')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'konami-mame-compare')
    options = parser.parse_args()
    if not options.mame or not options.roms:
        parser.error('--mame and --roms (or RETRO_RECOMP_MAME and RETRO_RECOMP_MAME_ROMS) are required')
    print(json.dumps(compare(options.set, options.probe, options.board, Path(options.mame), options.roms, options.frames, options.step,
                             options.route, options.work, options.offset, options.sound), indent=1))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
