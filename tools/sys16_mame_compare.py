"""Compare the System 16B board with MAME, frame by frame, without a window (development only: MAME is the maintainer's own copy).

    python -B tools/sys16_mame_compare.py <romset.zip> --mame MAME.exe --roms FOLDER [FOLDER] [--frames 1800] [--inputs script]

The same set runs with the same inputs in both. Every picture and the work RAM at every frame end are compared, with the sound. A picture is « equal » only when its
71,680 pixels are. MAME is an emulator, not the hardware: equal means equal to MAME. The captures stay under .build/sys16-mame/<set>/ and are deleted at the end.

The inputs script is the probe's: lines « frame service p1 p2 [positions] », in hexadecimal after the frame.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import subprocess
import sys
import wave

import numpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from retrorecomp import sys16, sys16_board, sys16_catalogue, sys16_project, sys18_catalogue
from retrorecomp.core import run
import sys16_probe

WIDTH, HEIGHT, WORK = 320, 224, 0x4000
RATE = 62500
# Everything in globals: what only a local holds can be collected during the run, and then counts nothing.
LUA = r'''
frames_out = io.open("%(out)s/frames.raw", "wb")
work_out = io.open("%(out)s/work.raw", "wb")
problem = nil
cpu = manager.machine.devices[":maincpu"]
space = cpu.spaces["program"]
screen = manager.machine.screens[":screen"]
script = { %(script)s }
position = 1
count = 0
masks = {}
places = {}
ports = {255, 255}
aimed = 1
digital = { %(digital)s }      -- the ports of the script's first three columns
placed = { %(placed)s }        -- {port, mask of the field} of the others
for _, tag in ipairs(digital) do masks[tag] = 255 end
function apply()
  -- MAME reads its fields at the end of a frame: a value set now is seen by the frame after the next one
  while script[position] and script[position][1] <= count + 1 do
    for n, tag in ipairs(digital) do masks[tag] = script[position][1 + n] end
    position = position + 1
  end
  for tag, value in pairs(masks) do
    for _, field in pairs(manager.machine.ioport.ports[tag].fields) do
      field:set_value((value & field.mask) == 0 and 1 or 0)
    end
  end
  -- and its positions one frame sooner
  while script[aimed] and script[aimed][1] <= count do
    for n = 1, #placed do places[n] = script[aimed][4 + n] or places[n] end
    for n = 1, 2 do ports[n] = script[aimed][4 + #placed + n] or ports[n] end
    aimed = aimed + 1
  end
  for n, value in pairs(places) do
    for _, field in pairs(manager.machine.ioport.ports[placed[n][1]].fields) do if field.mask == placed[n][2] then field:set_value(value) end end
  end
end
function frame()
  local pixels = screen:pixels()
  -- the System 18's VDP can make MAME's screen narrower for a frame: such a frame is written black, and counts as different
  if #pixels ~= 286720 then pixels = string.rep(string.char(0), 286720) end
  frames_out:write(pixels)
  work_out:write(space:read_range(%(work)d, %(work)d + %(bytes)d - 1, 8))
  count = count + 1
  if count >= %(last)d then frames_out:close() work_out:close() manager.machine:exit() end
  apply()
  -- Excite League's P1 and P2: switches with positions, whose fields MAME 0.289 does not set as the cabinet would. The program reads these bytes there instead, once its map is made.
  if %(switches)s and count == 300 then
    tap = space:install_read_tap(0xc41000, 0xc41007, "switches", function(offset, data, mask)
      if offset == 0xc41002 then return (data & 0xff00) | ports[1] elseif offset == 0xc41006 then return (data & 0xff00) | ports[2] end
    end)
  end
end
subscription = emu.add_machine_frame_notifier(function()
  if problem then return end
  local ok, why = pcall(frame)
  if not ok then problem = why print("LUA PROBLEM " .. tostring(why)) manager.machine:exit() end
end)
apply()
'''


def controls(game: dict) -> tuple[list, list]:
    """MAME's ports for the probe's script: the three columns of switches, then (port, mask) of each column after them."""
    inputs, balls = game['inputs'], [(f'ANALOG{axis}{player}', 255) for player in (1, 2) for axis in 'XY']
    if 'GUNX1' in inputs:
        return ['SERVICE', 'P1', 'P2'], [(f'GUN{axis}{player}', 255) for player in (1, 2, 3) for axis in 'XY']
    if 'ANALOGZ1' in inputs:
        return ['SERVICE', 'BUTTONS1', 'BUTTONS2'], balls + [('ANALOGZ1', 255), ('ANALOGZ2', 255)]
    if 'ANALOGX1' in inputs:
        return ['SERVICE', 'UNUSED'], balls
    return ['SERVICE', 'P1', 'P2'], []


def coded(game: dict, columns: list[str]) -> list[int]:
    """A line's columns for the Lua: the positions of Excite League's switches become the bytes of P1 and P2 (native/sys16_bat.h)."""
    values = [int(column, 16) for column in columns]
    if not positional(game) or len(values) < 13:
        return values
    code = (7, 6, 4, 5, 1, 3)
    return values[:7] + [code[bunt] | (code[power] & 3) << 3 | code[swing] << 5 for bunt, power, swing in (values[7:10], values[10:13])]


def positional(game: dict) -> bool:
    return 'ANALOGX1' in game['inputs'] and 'ANALOGZ1' not in game['inputs']


def mame_run(options, game: dict, folder: Path) -> None:
    name = game['set']
    # A logic array's file that no romset of the library holds: MAME only wants it to exist (it emulates none), so a blank one stands for it here.
    blanks = folder / 'blank' / name
    blanks.mkdir(parents=True, exist_ok=True)
    for text in options.blank:
        (blanks / text.partition(':')[0]).write_bytes(bytes(int(text.partition(':')[2], 0)))
    script = ''
    if options.inputs:
        rows = [line.split() for line in options.inputs.read_text(encoding='utf-8').splitlines() if line.strip()]
        script = ', '.join('{' + ', '.join([str(int(row[0])), *(str(value) for value in coded(game, row[1:]))]) + '}' for row in rows)
    lua = folder / 'capture.lua'
    digital, placed = controls(game)
    lua.write_text(LUA % {'switches': str(positional(game)).lower(), 'digital': ', '.join(f'":{tag}"' for tag in digital), 'placed': ', '.join(f'{{":{tag}", {mask}}}' for tag, mask in placed),
                          'out': folder.as_posix(), 'script': script, 'last': options.frames + 4, 'work': options.work, 'bytes': WORK}, encoding='utf-8', newline='\n')
    done = subprocess.run([str(options.mame), name, '-rompath', ';'.join(str(path) for path in (*options.roms, folder / 'blank')), '-video', 'none', '-sound', 'none', '-nothrottle',
                           '-skip_gameinfo', '-nomouse', '-autoboot_delay', '0', '-autoboot_script', str(lua), '-cfg_directory', str(folder / 'cfg'),
                           '-nvram_directory', str(folder / 'nvram'), '-wavwrite', str(folder / 'mame.wav'), '-samplerate', str(RATE)],
                          capture_output=True, text=True, timeout=3000, cwd=options.mame.parent, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    text = done.stdout + done.stderr
    if done.returncode or 'LUA PROBLEM' in text or not (folder / 'frames.raw').is_file():
        raise SystemExit('MAME failed:\n' + text[-3000:])


def pixels(path: Path) -> numpy.ndarray:
    return numpy.memmap(path, dtype='<u4', mode='r').reshape(-1, HEIGHT, WIDTH)


def sound_compare(theirs: Path, ours: Path, part: int = 1) -> dict:
    with wave.open(str(theirs), 'rb') as file:
        channels, rate = file.getnchannels(), file.getframerate()
        a = numpy.frombuffer(file.readframes(file.getnframes()), dtype='<i2').reshape(-1, channels)[:, 0].astype(float)
    b = numpy.fromfile(ours, dtype='<i2').astype(float)
    if part != 1:                                       # the System 18's samples are 500,000 / 9 a second: read at MAME's rate, between two
        b = numpy.interp(numpy.arange(len(b) * RATE * part // 500000) * 500000 / part / RATE, numpy.arange(len(b)), b)
    if rate != RATE:
        return {'problem': f'MAME wrote {rate} Hz'}
    seconds = []
    for second in range(min(len(a), len(b)) // RATE):
        y, x = b[second * RATE:(second + 1) * RATE], a[second * RATE:(second + 1) * RATE]
        if y.std() < 20 or x.std() < 20:
            continue
        x, y = x - x.mean(), y - y.mean()
        product = numpy.fft.irfft(numpy.fft.rfft(x, 1 << 17) * numpy.conj(numpy.fft.rfft(y, 1 << 17)))
        lags = numpy.r_[0:1200, -1200:0]
        lag = int(lags[numpy.argmax(product[lags])])
        best = (float(product[lag] / numpy.sqrt((x ** 2).sum() * (y ** 2).sum())), lag, float(y.std() / x.std()))
        if best:
            seconds.append({'second': second, 'correlation': round(best[0], 4), 'lag': best[1], 'level': round(best[2], 3)})
    return {'audible_seconds': len(seconds), 'median_correlation': round(float(numpy.median([s['correlation'] for s in seconds])), 4) if seconds else None,
            'lowest': min((s['correlation'] for s in seconds), default=None), 'median_level': round(float(numpy.median([s['level'] for s in seconds])), 3) if seconds else None,
            'seconds': [[s['second'], s['correlation'], s['lag'], s['level']] for s in seconds][:40],
            'lags': sorted({s['lag'] for s in seconds})[:12]}


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('romset', type=Path)
    parser.add_argument('--set', dest='set_name')
    parser.add_argument('--mame', type=Path, required=True)
    parser.add_argument('--roms', type=Path, nargs='+', required=True)
    parser.add_argument('--frames', type=int, default=1800)
    parser.add_argument('--inputs', type=Path)
    parser.add_argument('--work', type=lambda text: int(text, 16), help='where the game maps its work RAM (16B: ffc000)')
    parser.add_argument('--reference', action='store_true')
    parser.add_argument('--blank', action='append', default=[], metavar='NAME:BYTES', help='a file MAME asks for and does not emulate, made of zeros')
    parser.add_argument('--keep', action='store_true', help='keep the captures')
    parser.add_argument('--sheet', type=Path, help='a picture of the first frames that differ: MAME, ours, the difference')
    options = parser.parse_args(argv)
    newer = options.set_name in sys18_catalogue.by_set() or (not options.set_name and options.romset.stem in sys18_catalogue.by_set())
    found = sys16.read_set(options.romset, 'sys18' if newer else 'sys16', set_name=options.set_name)
    game = (sys18_catalogue if newer else sys16_catalogue).by_set()[found.set_name]
    options.work = options.work or (0xc70000 if sys16_probe.board(game) is sys16_board.SYSTEM_16A else 0xffc000)
    folder = ROOT / '.build/sys16-mame' / found.set_name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True, exist_ok=True)
    images = sys16_project.regions(sys16_probe.board(game), game, found)
    for name, data in images.items():
        (folder / f'{name}.bin').write_bytes(data)
    program, _ = sys16_probe.build(ROOT / '.build/sys16-probe' / found.set_name, game, images)
    switches = [f"{game['inputs'][name]['default']:02x}" for name in (('COINAGE', 'DSW') if newer else ('DSW1', 'DSW2'))]
    command = [program, folder, *sys16_probe.flags(game), *switches, options.frames, '-f', folder / 'ours.raw',
               '-m', folder / 'ours.work', '-w', folder / 'ours.pcm'] + ['-r'] * options.reference + (['-i', options.inputs] if options.inputs else [])
    counters = json.loads(run(command, timeout=3000))
    mame_run(options, game, folder)
    a, b = pixels(folder / 'frames.raw'), pixels(folder / 'ours.raw')
    work_a = numpy.fromfile(folder / 'work.raw', dtype='u1').reshape(-1, WORK)
    work_b = numpy.fromfile(folder / 'ours.work', dtype='u1').reshape(-1, WORK)
    shift = 0                                           # both start with line 224, and count the same frames
    wrong, wrong_work, worst = [], [], 0
    compared = [n for n in range(options.frames) if 0 <= n + shift < len(a)]
    for n in compared:
        count = int((((a[n + shift] ^ b[n]) & 0xffffff) != 0).sum())
        if count:
            wrong.append(n); worst = max(worst, count)
        if (work_a[n + shift] != work_b[n]).any():
            wrong_work.append((n, int((work_a[n + shift] != work_b[n]).sum())))
    changes = sum(bool((b[n] != b[n - 1]).any()) for n in compared[1:])
    result = {'set': found.set_name, 'frames': len(compared), 'pictures_equal': len(compared) - len(wrong), 'pictures_that_change': changes,
              'first_wrong': wrong[:12], 'worst_pixels': worst, 'work_ram_equal': len(compared) - len(wrong_work), 'first_wrong_work': wrong_work[:8],
              'counters': counters, 'sound': sound_compare(folder / 'mame.wav', folder / 'ours.pcm', 9 if newer else 1)}
    print(json.dumps(result, indent=1))
    if options.sheet and wrong:
        from PIL import Image
        rows = wrong[:4]
        sheet = Image.new('RGB', (3 * WIDTH, len(rows) * HEIGHT))
        for row, n in enumerate(rows):
            difference = numpy.where((a[n + shift] ^ b[n]) & 0xffffff, 0xffffff, 0).astype('<u4')
            for column, source in enumerate((a[n + shift], b[n], difference)):
                data = numpy.asarray(source, dtype='<u4').view('u1').reshape(HEIGHT, WIDTH, 4)[:, :, 2::-1]
                sheet.paste(Image.fromarray(data.copy(), 'RGB'), (column * WIDTH, row * HEIGHT))
        sheet.save(options.sheet)
    del a, b
    if not options.keep:
        shutil.rmtree(folder, ignore_errors=True)
    return 0 if not wrong and not wrong_work else 1


if __name__ == '__main__':
    sys.exit(main())
