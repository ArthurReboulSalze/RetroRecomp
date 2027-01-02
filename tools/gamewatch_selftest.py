"""The Game & Watch player on a small authored game (needs a C compiler, the pinned engine and SDL2; no player's file).

    python -B tools/gamewatch_selftest.py [work folder]

The game is written here: one body of 40 x 30 pixels with two clear corners, one sprite, a button at the left, a sound. Built by the converter's own
build (retrorecomp/gamewatch_build.py), then run without a window. It checks what a .mgw may not do (open a file, load a module or compiled Lua,
run for ever, hand over a broken picture) and what the player relies on: the clear pixels, the button's place, its press by mouse and by key, and the clock.

Then the scripts of `hostile`: what a stranger's .mgw could try against the player's memory, its time and its PC (each fault of the review of 1 January
2027, and the same pattern on every object the engine lends to a script). They run in a build of their own, with the toolchain's AddressSanitizer where it
has one, and with the engine's metatables left open: what is tried is the second wall, the check each function makes of what it is given.
"""
from __future__ import annotations

import bz2
import json
import os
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
for name, object in pairs{ image = system.newimage(), picture = system.newimage().picture, sound = system.newsound(), timer = system.newtimer() } do
  if getmetatable( object ) then gone( 'metatable', object ) end
end
gone( 'finalizer', select( 1, pcall( setmetatable, {}, { __gc = print } ) ) or nil )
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
                          ('module', False), ('binary', False), ('text', True), ('picture', False), ('finalizer', False)):
        expect(name, f'{name}={str(allowed).lower()}' in quiet['stored'], True)
    expect('a metatable is kept from the script', 'metatable=true' in quiet['stored'], False)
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


# --- what a stranger's script may try --------------------------------------------------------------------------------------------------------------

# A body and a lamp, so that the game is one; each script below comes after, and its `timers` are the game's.
BEFORE = r'''
local body, lamp, timers = system.newimage(), system.newimage(), {}
body.picture.data = system.loadbin( 'body.rle' )
lamp.picture.data = system.loadbin( 'lamp.rle' )
lamp.left, lamp.top = 30, 10
local function every( ms, what ) local t = system.newtimer(); t.interval, t.enabled, t.ontimer = ms, true, what; timers[ #timers + 1 ] = t; return t end
'''
AFTER = "\nreturn system.init{ background = body, controls = {}, timers = timers, onbutton = function() end }\n"
ENDLESS = "the game's script does not end"

# The endless ones but the last are ended by the count of instructions, whose report has its frames; the last by the watch, whose report has none.
# name: (the script, frames, what the report must say: a field, or `error` for a part of the failure's text, or `least_changes`; then what the player does)
HOSTILE = {
    # Every function of every object, given every other object and everything else, each name it knows and each kind of value.
    'an object in the place of another': (r'''
local picture = system.newimage()
picture.picture.data = system.loadbin( 'lamp.rle' )
local given = { system.newimage(), picture, picture.picture, system.newimage().picture, system.newsound(), system.newtimer(), 'x', 7, {}, print, coroutine.create( print ), io }
local names = { 'data', 'width', 'height', 'left', 'top', 'layer', 'visible', 'haspicture', 'picture', 'onmousedown', 'onmouseup', 'onclick', 'loop', 'interval',
                'enabled', 'ontimer', 'tick', 'nothing', 3, false }
local values = { ( 'A' ):rep( 64 ), system.loadbin( 'lamp.rle' ), '', 1, -1, 1 << 40, true, false, print, {}, given[ 2 ], given[ 3 ], given[ 4 ] }
for _, object in ipairs{ given[ 1 ], given[ 3 ], given[ 5 ], given[ 6 ] } do
  for _, call in pairs( getmetatable( object ) ) do
    if type( call ) == 'function' then
      for i = 1, 12 do for _, name in ipairs( names ) do
        pcall( call, given[ i ], name )
        pcall( call )
        for _, value in ipairs( values ) do pcall( call, given[ i ], name, value ) end
      end end
    end
  end
end
for i = 1, 6 do for _, name in ipairs( names ) do pcall( function() return given[ i ][ name ] end ) end pcall( tostring, given[ i ] ) end
given = nil; collectgarbage(); collectgarbage()
''', 60, {'ok': True}),
    'every function of the library': (r'''
local sound = system.newsound(); sound.data = system.loadbin( 'beep.pcm' )
local values = { nil, 0, -1, 7, 8, 99, 1 << 40, -( 1 << 62 ), 1e300, 0 / 0, '', 'unit1.bs', 'body.rle', ( 'k' ):rep( 5000 ), true, {}, { 1, 2, 3, 4 }, { {}, {} }, print, sound, lamp, lamp.picture,
                 setmetatable( {}, { __newindex = error, __index = error, __len = error } ) }
for name, call in pairs( system ) do
  if type( call ) == 'function' and name ~= 'init' then
    pcall( call )
    for i = 1, 23 do pcall( call, values[ i ] ) for k = 1, 23 do pcall( call, values[ i ], values[ k ] ) end end
  end
end
system.setzoom( nil ); system.stopsounds( -1 )
''', 60, {'ok': True}),
    'a sound finished twice': (r'''
local sound = system.newsound(); sound.data = system.loadbin( 'beep.pcm' ); system.playsound( sound, 0 )
local finish = getmetatable( sound ).__gc
finish( sound ); finish( sound )
pcall( system.playsound, sound, 0 )
''', 60, {'ok': True, 'audible_frames': 0}),
    'a script read past its end': (r'''
local more = system.loadbs( 'unit1.bs' )
repeat until more() == nil
collectgarbage()
for i = 1, 200 do assert( more() == nil ) end
''', 60, {'ok': True, 'error': ''}),
    'readers without number': ("every( 16, function() for i = 1, 20000 do system.loadbs( 'unit1.bs' ) end end )", 60, {'ok': True, 'most_memory': 64}),
    'a background with no picture': ("assert( not pcall( system.setbackground, system.newimage().picture ) )", 60, {'ok': True, 'error': ''}),
    'an error in the collector': ("getmetatable( system.newsound() ).__gc = function() error( 'boom' ) end\nevery( 16, function() system.newsound() end )", 300, {'error': 'boom'}),
    'a finalizer through the class library': (r'''
local class = system.loadunit( 'class' ).new()
getmetatable( class() ).__gc = function() while true do end end
assert( not pcall( class ) )
''', 60, {'ok': True, 'error': ''}),
    'a loop of Lua\'s that wrote outside its memory': (
        "for i = 1, 200 do load( 'for _ in _,_,_,_,_,_,_,_,_,_ do local function _() end' ) load( 'for _ in ' .. ( '_,' ):rep( 60 ) .. '_ do local function _() end end' ) end", 60,
        {'ok': True, 'error': ''}),
    'nothing, played again and again': ("local s = system.newsound(); s.data = ''; s.loop = true; system.playsound( s, 0 )", 60, {'ok': True, 'error': ''}),
    'a timer that fails once': (
        "local n = 0\nevery( 100, function() n = n + 1; if n == 3 then error( 'boom' ) end; lamp.visible = n % 2 == 0 end )", 600, {'ok': True, 'error': 'boom', 'least_changes': 80}),
    'a step that always fails': ("every( 1, function() error( 'boom' ) end )", 300, {'ok': False, 'error': 'boom', 'frames': 30}),
    'a new sound in the place of the old': (
        "local s = system.newsound()\nevery( 16, function() s.data = ( 'x' ):rep( 2000000 ); system.playsound( s, 0 ) end )", 200, {'ok': True, 'error': '', 'most_memory': 40}),
    'sounds without number': ("local kept = {}\nevery( 16, function() local s = system.newsound(); s.data = ( 'x' ):rep( 8000000 ); kept[ #kept + 1 ] = s end )", 300,
                              {'ok': False, 'error': 'memory', 'most_memory': 256}),
    'pictures without number': ("every( 16, function() local i = system.newimage(); i.picture.data = system.loadbin( 'large.rle' ) end )", 300,
                                {'ok': False, 'error': 'memory', 'most_memory': 256}),
    'a background too large for what is left': (r'''
local large = {}
for i = 1, 4 do large[ i ] = system.newimage(); pcall( function() large[ i ].picture.data = system.loadbin( 'large.rle' ) end ) end
every( 100, function() assert( not pcall( system.setbackground, large[ 1 ].picture ) ); lamp.visible = not lamp.visible end )
''', 120, {'ok': True, 'error': '', 'width': WIDTH, 'least_changes': 10}),
    'an endless step that catches its errors': ("every( 16, function() while true do pcall( function() while true do end end ) end end )", 60, {'ok': False, 'error': ENDLESS, 'frames': 1}),
    'an endless step in coroutines': (
        "every( 16, function() while true do coroutine.wrap( function() pcall( function() while true do end end ) end )() end end )", 60, {'ok': False, 'error': ENDLESS, 'frames': 1}),
    'an endless start': ("while true do pcall( function() while true do end end ) end", 60, {'ok': False, 'error': ENDLESS, 'frames': 0}),
    # An older start (system.init with the body first) answers a press with the game's own script; the picture is then drawn in the same turn.
    'a press that takes the picture away': (r'''
local other = system.newimage()
other.picture.data = system.loadbin( 'body.rle' )
local kept = other.picture
system.loadunit( 'extctrls' ).images = setmetatable( {}, { __len = function() return 1 end, __index = function() system.setbackground( kept ); return body end } )
return system.init( body, { up = { 1, 'Up' } }, function() end, function() end, {} )
''', 60, {'ok': True}, '20 mouse 10 10 1\n20 shot press.bmp\n30 mouse 10 10 0\n40 restart\n'),
    'calls nested two hundred deep': (
        "local function deep( n ) return n == 0 and 'x' or ( ( 'a' ):gsub( 'a', function() return deep( n - 1 ) end ) ) end\n"
        "for n = 10, 250, 10 do pcall( deep, n ) end", 60, {'ok': True, 'error': ''}),
    'an endless pattern': ("every( 16, function() ( 'a' ):rep( 4000 ):find( ( '.-' ):rep( 9 ) .. 'b' ) end )", 60, {'ok': False, 'error': ENDLESS}),
}
# Not hostile: the press of a second thumb while the first is still down. Each button is two keys of the original program, and the game sees one button at a time.
HOSTILE['two thumbs'] = (r'''
local down, count = {}, 0
local function onkey( key, pressed )
  if down[ key ] == pressed then return end
  down[ key ] = pressed; count = count + ( pressed and 1 or -1 )
  if count > 2 then system.savevalue( 'more', true ) end
  if count == 2 then system.savevalue( ( down.up and 'up' or 'down' ) .. ( down.left and 'left' or 'right' ), true ) end
  if count == 0 then system.savevalue( 'none', ( system.loadvalue( 'none' ) or 0 ) + 1 ) end
end
return system.init( { background = body, timers = timers, onbutton = function() end, onkey = onkey, controls = {
  { button = lamp, label = 'a', keys = { up = true }, xkeys = { 'up', 'left' } }, { button = lamp, label = 'b', keys = { b = true }, xkeys = { 'down', 'right' } } } } )
''', 60, {'ok': True, 'error': '', 'stored': {'upleft': 1, 'none': 2, 'downright': 1}},
    '10 key 0 up 1\n', '20 key 0 b 1\n', '30 key 0 up 0\n', '40 key 0 b 0\n')
LABELS = "controls = { { button = lamp, label = 'caf\\xE9' }, { button = lamp, label = ( '\u00e9' ):rep( 20 ) } }"


def hostile_player(work: Path, emit=print) -> tuple[Path, bool]:
    """The player that reads game.mgw and start.lua beside it, the metatables open, its clock the PC's; and whether AddressSanitizer is in it."""
    from retrorecomp import core
    from retrorecomp.platforms import build_executable, sdl_install
    work.mkdir(parents=True, exist_ok=True)
    build.stage_engine(work, build.prepare_tools(emit))
    build.stage_player(work)
    for name in ('image', 'picture', 'sound', 'timer'):
        path = work / 'engine/gwlua' / f'{"image" if name == "picture" else name}.c'
        path.write_text(path.read_text(encoding='utf-8').replace(build.NO_METATABLE[1], build.NO_METATABLE[0]), encoding='utf-8', newline='\n')
    engine = work / 'gw_engine.c'
    engine.write_text(engine.read_text(encoding='utf-8').replace('    if (fixed_clock) {\n', '    if (0) {\n'), encoding='utf-8', newline='\n')
    (work / 'embedded_resources.h').write_text('''#pragma once
#include <SDL.h>
#include <stdio.h>
#include <stdlib.h>
static inline const void *rr_resource(unsigned id, size_t *size) {
    FILE *in = id == 103 || id == 104 ? fopen(id == 103 ? "game.mgw" : "start.lua", "rb") : NULL;
    char *all = NULL;
    *size = 0;
    if (!in) return NULL;
    fseek(in, 0, SEEK_END);
    const long length = ftell(in);
    rewind(in);
    if ((all = malloc((size_t)length + 1)) != NULL) *size = fread(all, 1, (size_t)length, in);
    fclose(in);
    return all;
}
static inline void rr_set_window_icon(SDL_Window *window) { (void)window; }
''', encoding='ascii', newline='\n')
    (work / 'content.rc').write_text('// none\n', encoding='ascii')
    for name in ('embedded_resources.c', 'embedded_resources.S'):
        (work / name).write_text('', encoding='ascii')
    (work / 'gw_game.h').write_text(build.game_header('Self-test', '0' * 64), encoding='ascii', newline='\n')
    (work / 'CMakeLists.txt').write_text(build.project_cmake('0'), encoding='utf-8', newline='\n')
    cmake, generator = core.toolchain()
    for folder, flags in (('build-asan', ['-DCMAKE_C_FLAGS=-fsanitize=address -gline-tables-only']), ('build-plain', [])):
        try:
            core.run([cmake, '-S', work, '-B', work / folder, '-G', generator, *core.cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release',
                      f'-DCMAKE_PREFIX_PATH={Path(sdl_install()).as_posix()}', *flags], log=work / 'build.log', emit=emit)
            core.run([cmake, '--build', work / folder, '--target', 'game', '--parallel', core.build_jobs()], log=work / 'build.log', emit=emit)
            return build_executable(work / folder, 'game'), bool(flags)
        except core.ConversionError:
            if not flags:
                raise
    raise AssertionError


def hostile(work: Path, emit=print) -> tuple[list[str], bool]:
    game, sanitized = hostile_player(work, emit)
    found = []
    clear = struct.pack('>HHI', 3500, 3500, 0) + b''.join(struct.pack('>I', y * 6) for y in range(3500)) + struct.pack('>HHH', 1, 1, 3500) * 3500
    files = archive({'main.bs': b'\0', 'unit1.bs': b'\0' * 40, 'body.rle': picture(WIDTH, HEIGHT, 0xF800, CORNERS), 'lamp.rle': picture(4, 4, 0x07E0),
                     'beep.pcm': struct.pack('>h', 9000) * 30000, 'large.rle': clear})
    environment = {**os.environ, **REAL_PADS_OFF, 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy',
                   'ASAN_OPTIONS': 'detect_leaks=0:allocator_may_return_null=1'}
    environment.update(runtime_path(sanitized))

    def one(item) -> list[str]:
        number, (name, (script, frames, wanted, *presses)) = item
        folder = work / 'scripts' / f'{number:02d}'
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'game.mgw').write_bytes(files)
        (folder / 'start.lua').write_text(BEFORE + script + ('' if 'system.init(' in script else AFTER), encoding='utf-8', newline='\n')
        (folder / 'script.txt').write_text(''.join(presses), encoding='ascii', newline='\n')
        report = folder / 'report.json'
        report.unlink(missing_ok=True)
        try:
            done = subprocess.run([str(game), '--headless', '--frames', str(frames), '--script', 'script.txt', '--report', report.name], cwd=folder,
                                  timeout=240, capture_output=True, env=environment, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        except subprocess.TimeoutExpired:
            return [f'{name}: still there after 240 seconds']
        said = done.stderr.decode('utf-8', 'replace')
        (folder / 'said.txt').write_text(said, encoding='utf-8')
        if 'AddressSanitizer' in said or done.returncode not in (0, 3) or not report.is_file():
            return [f'{name}: exit {done.returncode}, {next((line for line in said.splitlines() if "AddressSanitizer" in line), "no word")}']
        got, wrong = json.loads(report.read_text(encoding='utf-8', errors='replace')), []
        for field, value in wanted.items():
            right = (value in got['error'] and bool(got['error']) == bool(value) if field == 'error' else got.get('picture_changes', 0) >= value if field == 'least_changes'
                     else got.get('memory_kb', 0) <= value * 1024 if field == 'most_memory' else got.get(field) == value)
            if not right:
                wrong.append(f'{name}: {field} {value!r} expected, got {({k: v for k, v in got.items() if k not in ("controls", "stored")})!r}')
        return wrong
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as pool:
        for lines in pool.map(one, enumerate(HOSTILE.items())):
            found += lines
    folder = work / 'scripts' / 'labels'
    folder.mkdir(parents=True, exist_ok=True)
    (folder / 'game.mgw').write_bytes(files)
    (folder / 'start.lua').write_text(BEFORE + AFTER.replace('controls = {}', LABELS), encoding='utf-8', newline='\n')
    subprocess.run([str(game), '--headless', '--frames', '5', '--report', 'report.json'], cwd=folder, timeout=240, capture_output=True, env=environment,
                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
    from retrorecomp.gamewatch_conversion import read_report
    labels = [control['label'] for control in read_report(folder / 'report.json')['controls']]
    if labels != ['caf\ufffd', '\u00e9' * 11]:
        found.append(f'labels: {labels!r}')
    return found, sanitized


def runtime_path(sanitized: bool) -> dict[str, str]:
    """The sanitizer's runtime is a DLL beside the compiler on Windows."""
    if not sanitized or sys.platform != 'win32':
        return {}
    from retrorecomp.toolchain import tools_directory
    return {'PATH': str(tools_directory() / 'llvm-mingw' / 'bin') + os.pathsep + os.environ['PATH']}


def unseen(game: Path, work: Path, sanitized: bool) -> list[str]:
    """`play --headless` (HEADLESS_ENVIRONMENT of cli_commands): no window, no box, and the game goes on until it is closed. One of these games never starts:
    it must end at once with its reason in its output, for a box would wait for a click that never comes."""
    from retrorecomp.cli_commands import HEADLESS_ENVIRONMENT
    found = []
    for name, script, wanted in (('a game', BEFORE + AFTER, None), ('a game that does not start', "error( 'no start' )", 3)):
        folder = work / name
        folder.mkdir(parents=True, exist_ok=True)
        (folder / 'game.mgw').write_bytes(archive({'main.bs': b'\0', 'unit1.bs': b'\0', 'body.rle': picture(WIDTH, HEIGHT, 0xF800, CORNERS), 'lamp.rle': picture(4, 4, 0x07E0)}))
        (folder / 'start.lua').write_text(script, encoding='utf-8', newline='\n')
        environment = {name_: value for name_, value in os.environ.items() if name_ != 'RETRORECOMP_HOST_TEST_FRAMES'}
        process = subprocess.Popen([str(game)], cwd=folder, env={**environment, **runtime_path(sanitized), **HEADLESS_ENVIRONMENT, 'RETRO_RECOMP_HOME': str(folder.resolve())}, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                   creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        try:
            said, _ = process.communicate(timeout=8)            # longer than the five seconds given to a window that takes no picture
            code = process.returncode
        except subprocess.TimeoutExpired:
            process.kill()
            said, code = process.communicate()[0], None
        if code != wanted or (wanted is None and said.strip()) or (wanted and b'no start' not in said):
            found.append(f'unseen, {name}: exit {code} ({wanted} expected), {said[:300]!r}')
    return found


def main() -> int:
    work = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / '.build' / 'gamewatch-selftest'
    found = problems(work)
    more, sanitized = hostile(work / 'hostile')
    found += more
    plain = work / 'hostile' / ('build-asan' if sanitized else 'build-plain')
    from retrorecomp.platforms import build_executable
    found += unseen(build_executable(plain, 'game'), work / 'unseen', sanitized)
    print(f'{len(HOSTILE)} hostile scripts, ' + ('with AddressSanitizer' if sanitized else 'AddressSanitizer not checked: this toolchain has none'))
    for line in found:
        print('FAIL', line)
    print('Game & Watch player: ' + ('FAIL' if found else 'PASS'))
    return 1 if found else 0


if __name__ == '__main__':
    raise SystemExit(main())
