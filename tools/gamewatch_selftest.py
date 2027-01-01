"""The Game & Watch player on a small authored game (needs a C compiler, the pinned engine and SDL2; no player's file).

    python -B tools/gamewatch_selftest.py [work folder]

The game is written here: one body of 40 x 30 pixels with two clear corners, one sprite, a button at the left, a sound. Built by the converter's own
build (retrorecomp/gamewatch_build.py), then run without a window. It checks what a .mgw may not do (open a file, load a module or compiled Lua,
run for ever, hand over a broken picture) and what the player relies on: the clear pixels, the button's place, its press by mouse and by key, and the clock.
"""
from __future__ import annotations

import bz2
import json
import struct
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import gamewatch_build as build                            # noqa: E402
from retrorecomp.conversion_common import write_if_changed                  # noqa: E402
from retrorecomp.hidden_runs import REAL_PADS_OFF                           # noqa: E402
from retrorecomp.resources import embed_resources                           # noqa: E402

WIDTH, HEIGHT = 40, 30


def picture(width: int, height: int, colour: int, clear=(), paper: int | None = None) -> bytes:
    """A .rle picture of one colour (RGB565), its `clear` pixels (x, y) left out, or painted in the colour `paper`."""
    rows, body = [], b''
    for y in range(height):
        rows.append(len(body))
        runs, x = [], 0
        while x < width:
            other, start = (x, y) in clear, x
            while x < width and ((x, y) in clear) == other:
                x += 1
            gone = other and paper is None
            shade = struct.pack('>H', paper if other and not gone else colour)
            runs.append(struct.pack('>H', (0 if gone else 4) << 13 | (x - start)) + (b'' if gone else shade * (x - start)))
        body += struct.pack('>HH', 1, len(runs)) + b''.join(runs)
    return struct.pack('>HHI', width, height, 0) + b''.join(struct.pack('>I', row) for row in rows) + body


def archive(files: dict[str, bytes], *, checksum: bytes = b'0000000\0') -> bytes:
    """A .mgw of these files. The checksums are wrong, as in most files in circulation."""
    out = b''
    for name, data in files.items():
        header = bytearray(512)
        header[0:len(name)] = name.encode('ascii')
        header[124:136] = b'%011o\0' % len(data)
        header[148:156] = checksum
        out += bytes(header) + data + bytes(-len(data) % 512)
    return bz2.compress(out + bytes(1024))


START = r'''
local seen = {}
local function gone( name, value ) seen[ #seen + 1 ] = name .. '=' .. tostring( value ~= nil ) end
gone( 'io', io ); gone( 'os', os ); gone( 'package', package ); gone( 'debug', debug ); gone( 'dofile', dofile ); gone( 'loadfile', loadfile )
gone( 'dump', string.dump )
gone( 'module', select( 1, pcall( require, 'socket' ) ) or nil )
gone( 'binary', load( '\27Lua', 'x', 'b' ) )
gone( 'text', load( 'return 1' ) )
gone( 'picture', select( 1, pcall( function() local i = system.newimage(); i.picture.data = system.loadbin( 'broken.rle' ) end ) ) or nil )
gone( 'loop', select( 1, pcall( function() while true do end end ) ) or nil )
local body, lamp, button = system.newimage(), system.newimage(), system.newimage()
body.picture.data = system.loadbin( 'body.rle' )
lamp.picture.data = system.loadbin( 'lamp.rle' )
lamp.left, lamp.top, lamp.visible = 30, 10, false
button.picture.data = system.loadbin( 'lamp.rle' )
button.left, button.top = 2, 10
local beep = system.newsound()
beep.data = system.loadbin( 'beep.pcm' )
local clock = system.newtimer()
clock.interval, clock.enabled = 500, true
clock.ontimer = function() system.savevalue( 'ticks', ( system.loadvalue( 'ticks' ) or 0 ) + 1 ) end
system.savevalue( 'seen', table.concat( seen, ' ' ):sub( 1, 120 ) )
for i = 1, #seen do system.savevalue( seen[ i ], true ) end
return system.init{
  background = body,
  controls = { { button = button, label = 'Lamp', keys = { a = true } } },
  timers = { clock },
  onbutton = function( _, pressed ) lamp.visible = pressed; if pressed then system.playsound( beep, 99 ) end end
}
'''


CORNERS = {(0, 0), (1, 0), (0, 1), (WIDTH - 1, HEIGHT - 1)}
PAPER = CORNERS | {(WIDTH - 1, 0), (0, HEIGHT - 1), (20, 15)}       # four corners, and one pixel of their colour inside, which is no corner


def make(work: Path, emit=print, *, body: bytes | None = None) -> Path:
    body = body or picture(WIDTH, HEIGHT, 0xF800, CORNERS)
    game = archive({'main.bs': b'\0', 'unit1.bs': b'\0', 'body.rle': body, 'lamp.rle': picture(4, 4, 0x07E0),
                    'broken.rle': picture(WIDTH, HEIGHT, 0xFFFF)[:60], 'beep.pcm': struct.pack('>h', 9000) * 3000})
    engine = build.prepare_tools(emit)
    work.mkdir(parents=True, exist_ok=True)
    build.stage_engine(work, engine)
    build.stage_player(work)
    for name, data in (('game.mgw', game), ('start.lua', START.encode('ascii')), ('content.rc', b'103 RCDATA "game.mgw"\n104 RCDATA "start.lua"\n'),
                       ('gw_game.h', build.game_header('Self-test', '0' * 64).encode('ascii'))):
        write_if_changed(work / name, data)
    embed_resources(work, {103: work / 'game.mgw', 104: work / 'start.lua'})
    return build.build(work, emit)


def run(game: Path, work: Path, script: str, frames: int) -> dict:
    import os
    (work / 'script.txt').write_text(script, encoding='ascii', newline='\n')
    (work / 'report.json').unlink(missing_ok=True)
    subprocess.run([str(game), '--headless', '--frames', str(frames), '--script', 'script.txt', '--report', 'report.json'], cwd=work, timeout=120,
                   env={**os.environ, **REAL_PADS_OFF, 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy'},
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    return json.loads((work / 'report.json').read_text(encoding='utf-8'))


def problems(work: Path, emit=print) -> list[str]:
    game, found = make(work, emit), []

    def expect(what: str, got, wanted) -> None:
        if got != wanted:
            found.append(f'{what}: {got!r}, expected {wanted!r}')
    quiet = run(game, work, '', 120)
    expect('the game runs', (quiet['ok'], quiet['frames'], quiet['error']), (True, 120, ''))
    expect('the body', (quiet['width'], quiet['height'], quiet['clear_pixels']), (WIDTH, HEIGHT, 4))
    expect('the button', quiet['controls'], [{'label': 'Lamp', 'place': [2, 10, 4, 4], 'keys': [4, -1]}])
    expect('no sound, no change', (quiet['audible_frames'], quiet['picture_changes']), (0, 0))
    expect('the clock', 'ticks' in quiet['stored'], True)
    for name, allowed in (('io', False), ('os', False), ('package', False), ('debug', False), ('dofile', False), ('loadfile', False), ('dump', False),
                          ('module', False), ('binary', False), ('text', True), ('picture', False), ('loop', False)):
        expect(name, f'{name}={str(allowed).lower()}' in quiet['stored'], True)
    for what, press in (('mouse', 'mouse 3 11'), ('key', 'key 0 a'), ('keyboard', 'board 27'), ('controller', 'pad 1')):       # SDL's X key, its B button
        played = run(game, work, f'20 {press} 1\n30 {press} 0\n', 120)
        expect(f'{what}: the lamp on, then off', played['picture_changes'], 2)
        expect(f'{what}: the sound', 4 <= played['audible_frames'] <= 6, True)
    beside = run(game, work, '20 mouse 20 20 1\n30 mouse 20 20 0\n', 60)
    expect('a press on the body', (beside['picture_changes'], beside['picture_fnv'] == run(game, work, '', 60)['picture_fnv']), (0, True))
    paper = make(work, emit, body=picture(WIDTH, HEIGHT, 0xF800, PAPER, paper=0xFFFF))
    expect('white corners', run(paper, work, '', 30)['clear_pixels'], len(PAPER) - 1)
    framed = {(x, y) for x in range(WIDTH) for y in range(HEIGHT) if x < 3 or y < 3}  | PAPER
    expect('a white frame is no corner', run(make(work, emit, body=picture(WIDTH, HEIGHT, 0xF800, framed, paper=0xFFFF)), work, '', 30)['clear_pixels'], 0)
    return found


def main() -> int:
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / '.build' / 'gamewatch-selftest'
    found = problems(work)
    for line in found:
        print('FAIL', line)
    print('Game & Watch player: ' + ('FAIL' if found else 'PASS'))
    return 1 if found else 0


if __name__ == '__main__':
    raise SystemExit(main())
