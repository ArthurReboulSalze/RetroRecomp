"""ROM-free checks of the Super Nintendo's MSU-1 (native/snes_msu1.c), over an authored cartridge and an authored pack.

    python -B tools/snes_msu1_selftest.py [--no-big]     --no-big: without the data position past 2 GB (a sparse file)

The pack's tracks are number sequences and its data file a formula: no music, no game.
"""
from pathlib import Path
import argparse
import json
import os
import struct
import subprocess
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.console16 import prepare16
from retrorecomp.core import run, toolchain

BIG = 0xA0000000                       # 2.5 GiB: past what a signed 32-bit position holds


def program() -> bytes:
    """Reads the chip's name into WRAM $10, seeks to $100 and streams 256 bytes from $2001 to WRAM $1000 by DMA, starts track 1
    repeating, then copies the status to WRAM $20 for ever."""
    code = bytes.fromhex('78 18 fb c2 30 a2 ff 1f 9a e2 30')                       # native mode, 8-bit registers, stack
    for index in range(6):
        code += bytes((0xad, 0x02 + index, 0x20, 0x85, 0x10 + index))              # LDA $2002+i / STA $10+i
    for register, value in ((0, 0), (1, 1), (2, 0), (3, 0)):
        code += bytes((0xa9, value, 0x8d, register, 0x20))                         # LDA # / STA $2000+r
    for register, value in ((0x2181, 0x00), (0x2182, 0x10), (0x2183, 0x00), (0x4300, 0x08), (0x4301, 0x80), (0x4302, 0x01),
                            (0x4303, 0x20), (0x4304, 0x00), (0x4305, 0x00), (0x4306, 0x01), (0x420b, 0x01),
                            (0x2004, 0x01), (0x2005, 0x00), (0x2006, 0xff), (0x2007, 0x03)):
        code += bytes((0xa9, value, 0x8d, register & 255, register >> 8))
    # The display on, then for ever: the status to WRAM $20, and a backdrop colour that moves (a conversion refuses a still picture).
    code += bytes.fromhex('a9 0f 8d 00 21')
    loop = bytes.fromhex('ad 00 20 85 20 e6 30 d0 02 e6 31 9c 21 21 a5 31 8d 22 21 9c 22 21')
    return code + loop + bytes((0x80, 256 - len(loop) - 2))                        # BRA loop


def cartridge() -> bytearray:
    rom = bytearray([0xea] * 0x8000)
    code = program()
    rom[:len(code)] = code
    rom[0x100] = 0x40                                                              # RTI
    rom[0x7fc0:0x7fd5] = b'RR MSU-1 CHECKS'.ljust(21, b' ')
    rom[0x7fd5:0x7fdc] = bytes((0x20, 0, 5, 0, 1, 0, 0))
    rom[0x7fdc:0x7fe0] = bytes.fromhex('cb ed 34 12')
    rom[0x7fea:0x7fec] = rom[0x7fee:0x7ff0] = bytes.fromhex('00 81')
    rom[0x7ffc:0x7ffe] = bytes.fromhex('00 80')
    return rom


def track(number: int, frames: int, loop: int) -> bytes:
    values = ((n * 7 + number * 1000) % 20000 - 10000 for n in range(frames))
    return b'MSU1' + struct.pack('<I', loop) + b''.join(struct.pack('<hh', value, -value) for value in values)


def data(size: int) -> bytes:
    return bytes((i * 31 + (i >> 8)) & 255 for i in range(size))


def write_pack(folder: Path, big: bool) -> bool:
    """An authored pack (and a smaller one of another name, which must lose). True when its data file reaches past 2 GB."""
    folder.mkdir(parents=True, exist_ok=True)
    name = 'authored pack-v2'
    (folder / f'{name}-1.pcm').write_bytes(track(1, 20000, 3000))
    (folder / f'{name}-2.PCM').write_bytes(track(2, 9000, 0))
    (folder / f'{name}-7.pcm').write_bytes(b'RIFF' + bytes(64))
    (folder / 'another-1.pcm').write_bytes(track(5, 100, 0))
    (folder / 'notes.txt').write_text('not a pack file', encoding='ascii')
    path = folder / f'{name}.msu'
    path.unlink(missing_ok=True)
    path.write_bytes(data(8192))
    if not big:
        return False
    if os.name == 'nt' and subprocess.run(['fsutil', 'sparse', 'setflag', str(path)], capture_output=True).returncode:
        return False
    with path.open('r+b') as stream:
        stream.seek(BIG)
        stream.write(b'\x5a')
    return True


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument('--no-big', action='store_true')
    args = parser.parse_args()
    work = ROOT / '.build/snes-msu1-selftest'
    work.mkdir(parents=True, exist_ok=True)
    rom = work / 'msu1-checks.sfc'
    rom.write_bytes(cartridge())
    pack = work / 'données du jeu'
    big = write_pack(pack, not args.no_big)
    exe = prepare16(rom, 'snes', emit=lambda _: None)
    project = next(parent for parent in exe.parents if (parent / 'CMakeLists.txt').is_file())
    (project / 'console16_main.c').write_text((ROOT / 'native/snes_cpu/msu1_checks.c').read_text(encoding='utf-8'), encoding='utf-8')
    cmake, _ = toolchain()
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', '4'], log=work / 'build.log')
    result = json.loads(run([exe, pack, *((str(BIG), '0x5a') if big else ())], cwd=work).strip().splitlines()[-1])
    if big:
        (pack / 'authored pack-v2.msu').unlink()                                   # 2.5 GB in name only, but not left behind
    print(json.dumps(result | {'data_past_2_gb': big}))


if __name__ == '__main__':
    main()
