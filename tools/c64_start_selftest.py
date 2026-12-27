"""Where a Commodore 64 disk's first program starts: the rule on its own, then authored disks on the machine.

    python -B tools/c64_start_selftest.py [--roms FOLDER]

The rule (native/c64_machine/c64_start.h) is compiled alone and asked about made-up moments: no ROM. With --roms, a folder that holds the player's own KERNAL, BASIC,
character and 1541 ROMs, the authored disks below are loaded headless by the reference player, and the frame each one starts at is checked. They hold nothing of a
game or of a ROM. It needs the converter's build tools. Below normal priority; no window, no sound.
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import c64_disk                                 # noqa: E402
from tools.c64_core.fast_loader import assemble                  # noqa: E402

LOW = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)
STUB, VECTOR, BASIC = 0x02A7, 0x0302, 0x0801
# The page of vectors as the machine has it at power-on, written over itself by a program that covers it: the KERNAL's and BASIC's published entry points.
BASIC_VECTORS = (0xE38B, STUB, 0xA57C, 0xA71A, 0xA7E4, 0xAE86)
KERNAL_VECTORS = (0xEA31, 0xFE66, 0xFE47, 0xF34A, 0xF291, 0xF20E, 0xF250, 0xF333, 0xF157, 0xF1CA, 0xF6ED, 0xF13E, 0xF32F, 0xFE66, 0xF4A5, 0xF5ED)
RESTORE = [('LDA', 'imm', 0x83), ('STA', 'abs', VECTOR), ('LDA', 'imm', 0xA4), ('STA', 'abs', VECTOR + 1)]
SETNAM, SETLFS, LOAD = 0xFFBD, 0xFFBA, 0xFFD5
PRINT, INPUT, GET, POKE, GOTO, THEN, IF = 0x99, 0x85, 0xA1, 0x97, 0x89, 0xA7, 0x8B


def basic(*lines) -> bytes:
    """A BASIC program at $0801: (number, bytes of the line, its keywords as tokens)."""
    out, at = b'', BASIC
    for number, text in lines:
        at += len(text) + 5
        out += at.to_bytes(2, 'little') + number.to_bytes(2, 'little') + text + b'\0'
    return out + b'\0\0'


def self_starting(stub: list, rest: bytes = b'') -> tuple[int, bytes]:
    """(load address, bytes) of a program that starts itself: it takes BASIC's main-loop vector as it loads, and BASIC goes through it at the next READY.
    `rest` is a BASIC program, in the same file."""
    code = assemble(STUB, [*RESTORE, *stub])
    assert len(code) <= 0x300 - STUB, len(code)
    vectors = b''.join(v.to_bytes(2, 'little') for v in BASIC_VECTORS)
    if not rest:
        return STUB, code.ljust(0x300 - STUB, b'\0') + vectors[:4]
    page = code.ljust(0x300 - STUB, b'\0') + vectors + bytes(4) + b'\x4c\x48\xb2\x00' + b''.join(v.to_bytes(2, 'little') for v in KERNAL_VECTORS)
    return STUB, page.ljust(BASIC - STUB, b'\0') + rest


RUN_BASIC = [('JSR', 'abs', 0xA659), ('JMPA', 'abs', 0xA7AE)]
FOREVER = ['here', ('INC', 'abs', 0xD020), ('JMPA', 'abs', 'here')]


def disk(title: bytes, *programs) -> bytes:
    made = c64_disk._Disk(title)
    for name, (address, data) in programs:
        made.add(name, address, data)
    return made.finish()


def chain(parts: int, blocks: int) -> bytes:
    """A small program that starts itself and loads `parts` files of `blocks` blocks through the KERNAL, all to $1000, before it runs anything of its own."""
    def load(n: int) -> list:
        return [('LDA', 'imm', 1), ('LDX', 'imm', name_at + n & 255), ('LDY', 'imm', name_at + n >> 8), ('JSR', 'abs', SETNAM), ('LDA', 'imm', 1), ('LDX', 'imm', 8),
                ('LDY', 'imm', 1), ('JSR', 'abs', SETLFS), ('LDA', 'imm', 0), ('JSR', 'abs', LOAD)]
    name_at = 0
    # The loop over the parts: the stub has room for one LOAD only, and changes the name it loads.
    body = lambda: [*load(0), ('INC', 'abs', name_at), ('LDA', 'abs', name_at), ('CMP', 'imm', 0x41 + parts), ('BNE', 'rel', 'again')]          # noqa: E731
    for _ in range(2):                                   # the name's address is known once the code's length is
        code = [*RESTORE, 'again', *body(), *FOREVER]
        name_at = STUB + len(assemble(STUB, code))
    data = bytes(254 * blocks - 2)
    return disk(b'CHAIN', (b'BOOT', self_starting(['again', *body(), *FOREVER, b'A'])), *((bytes([0x41 + n]), (0x1000, data)) for n in range(parts)))


def disks() -> dict[str, bytes]:
    menu = basic((10, bytes([PRINT]) + b'"PRESS A KEY"'), (20, bytes([GET]) + b' A$:' + bytes([IF]) + b' A$\xb2""' + bytes([THEN]) + b' 20'),
                 (30, bytes([POKE]) + b' 53280,2:' + bytes([GOTO]) + b' 30'))
    # The border turns red when an answer comes: the script must not answer for the player.
    asks = basic((10, bytes([INPUT]) + b' "CHOICE";A$'), (20, bytes([POKE]) + b' 53280,2'), (30, bytes([GOTO]) + b' 30'))
    counts = basic((10, bytes([PRINT]) + b'"HELLO"'), (20, bytes([GOTO]) + b' 20'))
    hidden = [('SEI', 'imp'), ('LDX', 'imm', 5), 'copy', ('LDA', 'abx', 'code'), ('STA', 'abx', 0xE000), ('DEX', 'imp'), ('BPL', 'rel', 'copy'), ('LDA', 'imm', 0x35),
              ('STA', 'zp', 1), ('JMPA', 'abs', 0xE000), 'code', assemble(0xE000, FOREVER)]
    return {'menu': disk(b'MENU', (b'MENU', self_starting(RUN_BASIC, menu))),
            'input': disk(b'INPUT', (b'MENU', self_starting(RUN_BASIC, asks))),
            'basic': disk(b'BASIC', (b'HELLO', (BASIC, counts))),
            'hidden': disk(b'HIDDEN', (b'HIDDEN', self_starting(hidden))),
            'chain': chain(3, 110)}


RULE = r"""
#include <stdio.h>
#include <string.h>
#include "c64_start.h"
static uint8_t ram[65536];
static int bad;
static void ask(const char *what, enum RrC64Doing wanted, uint16_t pc, uint8_t port, int line, bool turning, uint16_t caller) {
   RrC64Moment m = { pc, 0xF0, port, turning, ram };
   memset(ram, 0, sizeof ram);
   ram[0x39] = (uint8_t)line; ram[0x3A] = (uint8_t)(line >> 8);
   ram[0x1F7] = (uint8_t)caller; ram[0x1F8] = (uint8_t)(caller >> 8);
   if (rr_c64_doing(&m) != wanted) { printf("FAILED %s: %d\n", what, (int)rr_c64_doing(&m)); bad = 1; }
}
int main(void) {
   ask("READY", RR_C64_AT_READY, 0xE5CD, 7, 0xFFFF, false, 0xA485);
   ask("READY after a program that ended", RR_C64_AT_READY, 0xE5CD, 7, 40, false, 0xA485);
   ask("READY behind a wedge of the main loop", RR_C64_AT_READY, 0xE5CD, 7, 0xFFFF, false, 0xC012);
   ask("INPUT of a program", RR_C64_IN_BASIC, 0xE5CD, 7, 40, false, 0xAC05);
   ask("INPUT while the drive turns", RR_C64_ELSEWHERE, 0xE5CD, 7, 40, true, 0xAC05);
   ask("a typed LOAD", RR_C64_ELSEWHERE, 0xEE5D, 7, 0xFFFF, true, 0);
   ask("a typed LOAD, the motor not on yet", RR_C64_ELSEWHERE, 0xED5A, 7, 0xFFFF, false, 0);
   ask("a LOAD of a BASIC program", RR_C64_ELSEWHERE, 0xEE5D, 7, 10, true, 0);
   ask("BASIC at work", RR_C64_IN_BASIC, 0xA7AE, 7, 10, false, 0);
   ask("CHRGET", RR_C64_IN_BASIC, 0x0079, 7, 10, false, 0);
   ask("BASIC in direct mode", RR_C64_ELSEWHERE, 0xA7AE, 7, 0xFFFF, false, 0);
   ask("a loader in the stack page", RR_C64_ELSEWHERE, 0x0110, 7, 0xFFFF, true, 0);
   ask("RAM", RR_C64_IN_RAM, 0x0810, 7, 0xFFFF, true, 0);
   ask("RAM at $C000", RR_C64_IN_RAM, 0xC000, 7, 10, true, 0);
   ask("RAM under BASIC", RR_C64_IN_RAM, 0xA7AE, 6, 10, false, 0);
   ask("the KERNAL with BASIC out", RR_C64_ELSEWHERE, 0xEE5D, 6, 10, false, 0);
   ask("RAM under the KERNAL", RR_C64_IN_RAM, 0xE5CD, 5, 0xFFFF, false, 0xA485);
   ask("RAM under the I/O", RR_C64_IN_RAM, 0xD100, 4, 0xFFFF, false, 0);
   ask("the I/O", RR_C64_ELSEWHERE, 0xD100, 7, 0xFFFF, false, 0);
   if (!bad) puts("ok");
   return bad;
}
"""


def rule_check(work: Path) -> list[str]:
    from retrorecomp import toolchain
    toolchain.select()
    compiler = shutil.which('clang')
    if not compiler:
        raise SystemExit('No clang: the converter offers to install its build tools when a conversion starts.')
    (work / 'rule.c').write_text(RULE, encoding='utf-8', newline='\n')
    exe = work / ('rule.exe' if os.name == 'nt' else 'rule')
    built = subprocess.run([compiler, '-std=c11', '-Wall', '-Werror', '-I', str(ROOT / 'native/c64_machine'), str(work / 'rule.c'), '-o', str(exe)],
                           capture_output=True, text=True, creationflags=LOW)
    if built.returncode:
        return [f'the rule does not build:\n{built.stderr[-3000:]}']
    ran = subprocess.run([str(exe)], capture_output=True, text=True, creationflags=LOW)
    print(f'the rule alone: {ran.stdout.strip()}')
    return [] if ran.returncode == 0 else ran.stdout.splitlines()


def firmware(folder: Path) -> dict:
    from retrorecomp import c64_firmware
    found = {}
    for path in sorted(folder.iterdir()):
        for part in c64_firmware.identify_all(path) if path.is_file() else ():
            found.setdefault(part.option, str(path))
    return c64_firmware.firmware_set(found)


def border(capture: Path) -> bytes:
    """The colour of the first pixel of a capture (a binary PPM)."""
    return capture.read_bytes().split(b'255\n', 1)[1][:3]


def disk_check(work: Path, roms: dict, player: Path) -> list[str]:
    """Every authored disk on both kinds of processor: they must start at the same frame."""
    from retrorecomp.c64_build import extract_game, game_arguments
    from retrorecomp.c64_conversion import LOAD_FRAMES, PEDDLE, nothing_started, replay
    failed = []
    none = work / 'none.txt'
    none.write_text('', encoding='ascii')

    def load(name: str, frames: int, *, until=True, extra=PEDDLE) -> tuple[dict, Path]:
        image = work / f'{name}.d64'
        source = c64_disk.read_input(image)
        media, rom_files = extract_game(source, roms, work / 'media' / name)
        folder = work / 'runs' / f'{name}-{frames}-{len(extra)}'
        return replay(player, folder, frames, none, game=game_arguments(source, media, rom_files, 'pal'), extra=[*extra, *(['--until-started'] if until else [])],
                      whole=not until), folder

    def expect(what: str, good: bool, seen) -> None:
        print(f'{what}: {"ok" if good else "FAILED"} ({seen})')
        if not good:
            failed.append(what)
    began = {}
    for name, image in disks().items():
        (work / f'{name}.d64').write_bytes(image)
        result, _ = load(name, LOAD_FRAMES)
        native, _ = load(name, LOAD_FRAMES, extra=())
        began[name] = result['started_frame']
        expect(f'{name} starts, at one frame on both processors', 0 < began[name] == native['started_frame'], f"{began[name]}, {native['started_frame']}")
    expect('a menu in BASIC starts when it is there, not when the wait ends', began['menu'] < 1500, began['menu'])
    expect('a chain of KERNAL loads is waited for', 9000 < began['chain'] < LOAD_FRAMES, began['chain'])
    _, folder = load('input', began['input'] + 300, until=False)
    red, plain = border(folder / 'frame.ppm'), border(load('basic', began['basic'] + 300, until=False)[1] / 'frame.ppm')
    expect("the INPUT of a program is left to the player", red == plain, f'{red.hex()}, {plain.hex()}')
    result, folder = load('chain', 3000)
    text = nothing_started('load"boot",8,1', result, folder / 'trace.tsv', 'chain.start.txt') if not result['started_frame'] else ''
    expect('a refusal says where the machine is', 'in the KERNAL' in text and "motor was on" in text and 'BASIC program' not in text, text)
    return failed


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--roms', type=Path, help="a folder with the player's own ROMs: the authored disks are run too")
    parser.add_argument('--player', type=Path, help='a reference player already built (default: built as a conversion does)')
    parser.add_argument('--work', type=Path, help='a folder for the runs (default: a temporary one, removed afterwards)')
    args = parser.parse_args()
    for name in ('SDL_AUDIODRIVER', 'SDL_VIDEODRIVER'):
        os.environ[name] = 'dummy'
    if os.name == 'nt':
        import ctypes
        ctypes.windll.kernel32.SetPriorityClass(ctypes.windll.kernel32.GetCurrentProcess(), 0x4000)
    work = args.work or Path(tempfile.mkdtemp(prefix='rr-c64-start-'))
    work.mkdir(parents=True, exist_ok=True)
    try:
        failed = rule_check(work)
        if args.roms:
            player = args.player
            if not player:
                from retrorecomp import c64_build
                stamp = c64_build.sdk_stamp()
                base = ROOT / '.build/c64/selftest' / stamp[:12]
                base.mkdir(parents=True, exist_ok=True)
                tree, library = c64_build.machine_core(base.parent, print)
                player = c64_build.reference_build(base, tree, library, stamp, print)
            failed += disk_check(work, firmware(args.roms), Path(player).resolve())
        else:
            print('the authored disks were not run: they need --roms')
    finally:
        if not args.work:
            shutil.rmtree(work, ignore_errors=True)
    print('Commodore 64 start: ' + (f'{len(failed)} FAILED: ' + '; '.join(failed) if failed else 'every check passed'))
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
