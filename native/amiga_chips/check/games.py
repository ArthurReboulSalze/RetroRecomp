"""What a frame costs on two players or more, in scenes made like games: no ROM, no Kickstart, no game (MIT).

    python -B check/games.py --rr <Retro-Recomp source folder> vAmiga=<player> chips=<player> [--a1200] [--frames 500] [--repeats 9] [--limit 120] [--work DIR]

Each scene is an authored WHDLoad install: bitplanes full of a random picture, sprites used three times, a Copper list with colours at every few lines, bobs
through the Blitter's cookie-cut or lines, four channels of sound, and a 68000 that works, waits for the Blitter and waits for the frame, in chip RAM. The
players are builds that take `--install`: vAmiga's is the reference one a conversion makes (.build/amiga/<system>/<key>/reference/build), ours is `session` built without
RR_AMIGA_GENERATED. All the instructions run on the interpreter, Moira in both. The players run at the same time, a core each, so that a busy
machine slows all of them alike; the start of the program is not counted. Build all of them with the same compiler. The last picture of each has to be the same
(RR_ECS=1 in the environment gives ours the ECS Denise). With `--a1200` the installs are an Amiga 1200's: the same scenes on Lisa, but for the 60 Hz one,
and six with what only she has. The players run at a low priority, without a console window on Windows, and one that takes longer than `--limit` seconds is
stopped, and the check with it.
"""
import argparse
import os
import random
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path

CUSTOM = 0xDFF000
# Where a scene keeps its frame counter, Copper list, sprites, sound, bobs and bitplanes, and what its 68000 works on.
COUNTER, COPPER, SPRITES, SOUND, BOBS, PLANES, WORK = 0x7000, 0x20000, 0x24000, 0x28000, 0x2A000, 0x30000, 0x60000
NO_SPRITE = SPRITES + 0x1F00
START = 100     # frames that are not counted


@dataclass(frozen=True)
class Scene:
    planes: int = 5
    mode: int = 0           # BPLCON0's: high resolution, hold and modify, dual playfield
    sprites: int = 8
    colours_every: int = 4  # lines between the Copper's colours; 0: none
    bobs: int = 12
    lines: int = 0          # drawn by the Blitter
    channels: int = 4
    wait: str = 'memory'    # for the frame: reading a counter in memory, the beam's register, or with STOP
    work: int = 40
    scroll: bool = True
    ntsc: bool = False
    fetch: int = 0          # FMODE's bitplane bits: 0 one word, 1 two, 3 four
    wide: int = 0           # sprites of 16 << wide pixels (0, 1 or 2)
    a1200: bool | None = None       # for one machine only


HIGH, HAM, DUAL = 0x8000, 0x0800, 0x0400
SCENES = {
    'action, 5 planes': Scene(),
    'sport, 4 planes, 20 bobs': Scene(planes=4, sprites=2, colours_every=0, bobs=20, wait='stop'),
    'two playfields': Scene(planes=6, mode=DUAL, sprites=6, colours_every=8, bobs=8),
    'high resolution, 4 planes': Scene(planes=4, mode=HIGH, sprites=1, colours_every=0, bobs=4, wait='beam', scroll=False),
    'lines, 3 planes': Scene(planes=3, sprites=0, colours_every=0, bobs=0, lines=120, work=120),
    'hold and modify, still': Scene(planes=6, mode=HAM, sprites=0, colours_every=0, bobs=0, channels=0, wait='stop', work=0, scroll=False),
    'still picture with music': Scene(sprites=0, colours_every=0, bobs=0, wait='stop', work=0, scroll=False),
    '64 colours, 8 sprites': Scene(planes=6, colours_every=2, bobs=6),
    'action at 60 Hz': Scene(ntsc=True, a1200=False),
    'AGA: 256 colours, 8 sprites': Scene(planes=8, fetch=3, a1200=True),
    'AGA: 256 colours, 20 bobs': Scene(planes=8, fetch=3, sprites=2, colours_every=0, bobs=20, wait='stop', a1200=True),
    'AGA: two playfields of 16 colours': Scene(planes=8, mode=DUAL, fetch=3, sprites=6, colours_every=8, bobs=8, a1200=True),
    'AGA: HAM8, still': Scene(planes=8, mode=HAM, fetch=3, sprites=0, colours_every=0, bobs=0, channels=0, wait='stop', work=0, scroll=False, a1200=True),
    'AGA: high resolution, 256 colours': Scene(planes=8, mode=HIGH, fetch=3, sprites=1, colours_every=0, bobs=4, wait='beam', scroll=False, a1200=True),
    'AGA: sprites 64 pixels wide': Scene(planes=5, fetch=3, wide=2, a1200=True),
}


def program(scene: Scene, a1200: bool, authored) -> bytes:
    code = authored.Program(authored.PROGRAM)

    def word(register: int, value: int) -> None:
        code.move_w_imm_abs(value & 0xFFFF, CUSTOM + register)

    def pointer(register: int, value: int) -> None:
        code.move_l_imm_abs(value & 0xFFFFFFFF, CUSTOM + register)

    def fill(at: int, longs: int, seed: int) -> None:
        code.lea_abs(at, 0)
        code.w(0x323C, longs - 1, 0x203C)                       # move.w #longs-1,d1 ; move.l #seed,d0
        code.l(seed)
        code.w(0xE398, 0x0680)                                  # rol.l #1,d0 ; add.l #...,d0
        code.l(0x1357ABCD)
        code.w(0x20C0, 0x51C9, 0xFFF4)                          # move.l d0,(a0)+ ; dbra d1,*-12

    code.w(0x6000, 0)                                           # bra.w main (patched below)
    interrupt = code.here
    code.w(0x2F00)                                              # move.l d0,-(sp)
    code.move_w_abs_d(CUSTOM + 0x01E, 0)
    code.w(0x0240, 0x0070, 0x0800, 0x0005, 0x6706)              # and.w #$70,d0 ; btst #5,d0 ; beq.s +6
    code.addq_l_abs(COUNTER)
    code.move_w_d_abs(0, CUSTOM + 0x09C)
    code.w(0x201F, 0x4E73)                                      # move.l (sp)+,d0 ; rte
    code.words[1] = (code.here - (authored.PROGRAM + 2)) & 0xFFFF
    for register in (0x09A, 0x096, 0x09C):
        word(register, 0x7FFF)
    if a1200:
        code.w(0x7001, 0x4E7B, 0x0002)                          # moveq #1,d0 ; movec d0,cacr: the instruction cache, as most of its games have it
    code.move_l_imm_abs(interrupt, 0x6C)
    code.move_l_imm_abs(0, COUNTER)
    width = 80 if scene.mode & HIGH else 40
    fill(PLANES, width * 256 * scene.planes // 4, 0x12345678)
    fill(BOBS, 1024, 0xCAFEBABE)
    fill(SOUND, 512, 0x7F812233)

    copper = []
    for n in range(scene.planes):
        copper += [0x0E0 + 4 * n, PLANES + n * width >> 16, 0x0E2 + 4 * n, PLANES + n * width & 0xFFFF]
    for n in range(8):
        at = SPRITES + n * 0x200 if n < scene.sprites else NO_SPRITE
        copper += [0x120 + 4 * n, at >> 16, 0x122 + 4 * n, at & 0xFFFF]
    for n in range(32):
        copper += [0x180 + 2 * n, n * 0x1B7 + 0x123 & 0xFFF]
    if scene.colours_every:
        for line in range(0x2C, 0xF8, scene.colours_every):
            copper += [line << 8 | 7, 0xFFFE, 0x180, line * 0x35 & 0xFFF, 0x182, line * 0x57 & 0xFFF]
    copper += [0xFFFF, 0xFFFE]
    for n in range(0, len(copper), 2):
        code.move_l_imm_abs(copper[n] << 16 | copper[n + 1], COPPER + 2 * n)
    step = 4 << scene.wide
    for n in range(scene.sprites):
        at = SPRITES + n * 0x200
        for use in range(3 if scene.wide == 0 else 1):
            top = 0x30 + use * 0x40 + n * 3
            control = (top << 8 | 0x50 + n * 0x10) << 16 | top + 24 << 8
            if scene.wide == 2:                                  # a control word at the start of each group of four
                code.move_l_imm_abs(control & 0xFFFF0000, at), code.move_l_imm_abs(0, at + 4)
                code.move_l_imm_abs(control << 16 & 0xFFFFFFFF, at + 8), code.move_l_imm_abs(0, at + 12)
            else:
                code.move_l_imm_abs(control, at)
            for line in range(24):
                for part in range(1 << scene.wide):
                    code.move_l_imm_abs(random.Random(n * 99 + line + part * 7).getrandbits(32), at + step + step * line + 4 * part)
            at += step * 25
        code.move_l_imm_abs(0, at)
    for n in range(4 if a1200 else 1):
        code.move_l_imm_abs(0, NO_SPRITE + 4 * n)
    if scene.planes == 8:
        for n in range(256):
            if not n & 31:
                word(0x106, n >> 5 << 13)
            word(0x180 + 2 * (n & 31), n * 0x1B7 + 0x123 & 0xFFF)
        word(0x106, 0)

    pointer(0x080, COPPER)
    word(0x088, 0)
    first, last = (0x38, 0xD0) if scene.fetch else (0x3C, 0xD4) if scene.mode & HIGH else (0x38, 0xD0)
    skip = width * (scene.planes - 1)
    for register, value in ((0x08E, 0x2C81), (0x090, 0x2CC1), (0x092, first), (0x094, last),
                            *([(0x1FC, scene.fetch | (3 if scene.wide == 2 else scene.wide) << 2)] if a1200 else []),
                            (0x100, (scene.planes & 7) << 12 | (scene.planes & 8) << 1 | 0x200 | scene.mode), (0x102, 0),
                            (0x104, 0x24), (0x108, skip), (0x10A, skip)):
        word(register, value)
    for n, period in enumerate((214, 339, 428, 570)[:scene.channels]):
        pointer(0x0A0 + 16 * n, SOUND + n * 256)
        word(0x0A4 + 16 * n, 128), word(0x0A6 + 16 * n, period), word(0x0A8 + 16 * n, 48)
    word(0x09A, 0xC020)
    word(0x096, 0x83C0 | (0x20 if scene.sprites else 0) | (1 << scene.channels) - 1)
    code.w(0x46FC, 0x2000)                                      # move.w #$2000,sr

    loop = code.here
    if scene.wait == 'memory':
        code.w(0x2039)                                          # move.l COUNTER,d0
        code.l(COUNTER)
        code.w(0xB0B9)                                          # cmp.l COUNTER,d0 ; beq.s *-8
        code.l(COUNTER)
        code.w(0x67F8)
    elif scene.wait == 'stop':
        code.w(0x4E72, 0x2000)
    else:                                                       # line 256, and then past the frame's end
        for branch in (0x67F4, 0x66F4):
            code.move_w_abs_d(CUSTOM + 0x004, 0)
            code.w(0x0240, 0x0001, branch)
    if scene.scroll:                                            # BPLCON1 from the counter
        code.move_w_abs_d(COUNTER + 2, 0)
        code.w(0x0240, 0x000F, 0x3200, 0xE949, 0x8240)          # and.w #15,d0 ; move.w d0,d1 ; lsl.w #4,d1 ; or.w d0,d1
        code.move_w_d_abs(1, CUSTOM + 0x102)
    dice = random.Random(5)
    for _ in range(scene.bobs):                                 # 32 pixels and 16 for the shift, 32 lines
        at = PLANES + dice.randrange(0, 200) * width * scene.planes + (dice.randrange(0, width - 8) & ~1)
        shift = dice.randrange(16)
        code.wait_blitter()
        word(0x040, 0x0FCA | shift << 12), word(0x042, shift << 12), pointer(0x044, 0xFFFF0000)
        pointer(0x060, width - 6 << 16), pointer(0x064, width - 6)
        pointer(0x048, at), pointer(0x04C, BOBS), pointer(0x050, BOBS + 0x400), pointer(0x054, at)
        word(0x058, 32 * scene.planes << 6 | 3)
    for n in range(scene.lines):
        at = PLANES + (100 + n % 60) * width * scene.planes + (n * 2 % width & ~1)
        code.wait_blitter()
        word(0x040, 0x0BCA | (n & 15) << 12), word(0x042, 0x0001 | (n & 7) << 2), pointer(0x044, 0xFFFFFFFF), word(0x074, 0x8000), word(0x072, 0xFFFF)
        word(0x060, width * scene.planes), word(0x066, width * scene.planes), word(0x062, 60), word(0x064, -100), pointer(0x050, -20 & 0xFFFF)
        pointer(0x048, at), pointer(0x054, at)
        word(0x058, 60 << 6 | 2)
    if scene.work:                                              # d2 times: 32 long words read, multiplied, added and written
        code.w(0x343C, scene.work - 1)
        again = code.here
        code.lea_abs(WORK, 0)
        code.lea_abs(WORK + 0x2000, 1)
        code.w(0x323C, 31, 0x2018, 0xC1C2, 0xD091, 0x22C0, 0x51C9, 0xFFF6)
        code.w(0x51CA, again - code.here - 2 & 0xFFFF)
    code.bra_w(loop)
    return code.data()


def install(scene: Scene, a1200: bool, folder: Path, authored) -> Path:
    (folder / 'files').mkdir(parents=True)
    (folder / 'game.slave').write_bytes(authored.slave(program(scene, a1200, authored)))
    (folder / 'files' / '00000.bin').write_bytes(bytes(64))
    (folder / 'install.txt').write_text(f'slave game.slave\n{"model 1200" + chr(10) if a1200 else ""}ntsc {scene.ntsc:d}\nfile score\tfiles/00000.bin\n', encoding='utf-8', newline='\n')
    return folder


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('players', nargs='+', metavar='NAME=PLAYER')
    parser.add_argument('--rr', type=Path, required=True)
    parser.add_argument('--frames', type=int, default=500)
    parser.add_argument('--repeats', type=int, default=9)
    parser.add_argument('--limit', type=float, default=120, help='seconds a player may take for one run')
    parser.add_argument('--work', type=Path)
    parser.add_argument('--a1200', action='store_true')
    parser.add_argument('--only', default='', metavar='TEXT', help='the scenes with this in their name')
    parser.add_argument('--shots', type=Path, metavar='DIR', help='keep the last pictures there')
    arguments = parser.parse_args()
    for folder in (arguments.rr.resolve(), arguments.rr.resolve() / 'tools'):
        sys.path.insert(0, str(folder))
    import amiga_rollback_selftest as authored
    players = {name: Path(path).resolve() for name, path in (one.split('=', 1) for one in arguments.players)}
    different = 0
    # A low priority: a class of its own on Windows; on Linux the players take it from this process.
    hidden = subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS if os.name == 'nt' else 0
    if os.name != 'nt':
        os.nice(10)
    with tempfile.TemporaryDirectory(dir=arguments.work) as work, ThreadPoolExecutor(len(players)) as pool:
        def seconds(name: str, game: Path, frames: int, *more: str) -> float:
            start = time.perf_counter()
            subprocess.run([players[name], '--headless', '--reference-cpu', '--install', game, '--saves', Path(work) / f'saves-{name}', '--frames', str(frames), *more],
                           cwd=work, check=True, capture_output=True, timeout=arguments.limit, creationflags=hidden, env={**os.environ, 'SDL_AUDIODRIVER': 'dummy'})
            return time.perf_counter() - start

        def all_at_once(game: Path, frames: int) -> list[float]:
            return list(pool.map(lambda name: seconds(name, game, frames), players))

        first = next(iter(players))
        print(f'{"ms a frame (and of " + first + "), median of " + str(arguments.repeats):42}' + ''.join(f'{name:>16}' for name in players))
        for number, (title, scene) in enumerate(SCENES.items()):
            if scene.a1200 not in (None, arguments.a1200) or arguments.only not in title:
                continue
            game = install(scene, arguments.a1200, Path(work) / str(number), authored)
            turns = []
            for _ in range(arguments.repeats):
                before = all_at_once(game, START)
                turns.append([(after - start) / arguments.frames * 1000 for after, start in zip(all_at_once(game, START + arguments.frames), before)])
            pictures = set()
            for name in players:
                shot = Path(work) / 'last.ppm'
                seconds(name, game, START, '--capture', str(shot))
                pictures.add(shot.read_bytes())
                if arguments.shots:
                    (arguments.shots / f'{number}-{name}.ppm').write_bytes(shot.read_bytes())
            different += len(pictures) > 1
            cells = [(statistics.median(turn[n] for turn in turns), statistics.median(turn[n] / turn[0] for turn in turns)) for n in range(len(players))]
            print(f'{title:42}' + ''.join(f'{took:9.2f} {part:5.0%}' + ' ' for took, part in cells) + ('' if len(pictures) == 1 else '   the pictures differ'), flush=True)
    return 1 if different else 0


if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except subprocess.TimeoutExpired as slow:
        raise SystemExit(f'{slow.cmd[0]} took longer than {slow.timeout:g} seconds (--limit): stopped.') from None
