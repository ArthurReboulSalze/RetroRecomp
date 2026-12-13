"""The ZX Spectrum's tape loading on the reference machine (retrorecomp/zxs_tape.py, native/zxs_machine/zxs_tape.inc), on tapes
this tool writes itself: a BASIC loader and an authored machine-code program, on the 48K and the 128K (the ROM's loader, read
block by block), a program with its own loader outside the ROM (the tape played as signals), and a tape with a block missing. The same
as `.tzx`: standard blocks only (the same image as the `.tap`), a block of custom timing read by the ROM's routine, a pure tone,
pulses and pure data read by the program's own loader, and the loads that must be refused (too fast for the loader, a block that
nothing reads while the program polls the keyboard).

It needs a C compiler, the pinned engines and the Spectrum ROMs (.deps, fetched by the converter), so it is not part of the unit
tests. The own loader is the ROM routine copied at run time into the temporary tape; no ROM byte is kept.

Usage: python -B tools/zxs_tape_selftest.py [--work DIR]
"""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

LOAD_AT, MAIN_AT, LOADER_AT, DATA_AT = 0x8000, 0x8000, 0x9000, 0xA000
LD_BYTES, LD_END = 0x0556, 0x0605        # the ROM's loading routine with its two edge routines
DATA = bytes((index * 7 + 3) & 0xFF for index in range(256))


def block(flag: int, body: bytes) -> bytes:
    data = bytes((flag,)) + body
    parity = 0
    for byte in data:
        parity ^= byte
    return len(data + bytes((parity,))).to_bytes(2, 'little') + data + bytes((parity,))


def header(kind: int, name: str, length: int, first: int, second: int) -> bytes:
    return block(0, bytes((kind,)) + name.ljust(10).encode('ascii') + b''.join(
        value.to_bytes(2, 'little') for value in (length, first, second)))


def basic_loader() -> bytes:
    """10 LOAD ""CODE : RANDOMIZE USR 32768"""
    line = b'\xEF""\xAF:\xF9\xC032768\x0E\x00\x00' + LOAD_AT.to_bytes(2, 'little') + b'\x00\x0D'
    program = (10).to_bytes(2, 'big') + len(line).to_bytes(2, 'little') + line
    return header(0, 'loader', len(program), 10, len(program)) + block(0xFF, program)


def spin() -> bytes:
    """The program's end: every frame, a counter on the border and on the first byte of the screen."""
    # EI; loop: HALT; LD HL,5B00h; INC (HL); LD A,(HL); AND 7; OUT (FEh),A; LD (4000h),A; JR loop
    return bytes((0xFB, 0x76, 0x21, 0x00, 0x5B, 0x34, 0x7E, 0xE6, 0x07, 0xD3, 0xFE, 0x32, 0x00, 0x40, 0x18, 0xF2))


def plain_tape() -> tuple[bytes, bytes]:
    code = spin()
    return basic_loader() + header(3, 'game', len(code), LOAD_AT, 0x8000) + block(0xFF, code), code


def own_loader_tape(rom48: bytes) -> tuple[bytes, bytes]:
    """The BASIC loader, then a program that reads a headerless block of 256 bytes with its own copy of the loading routine."""
    routine = bytearray(rom48[LD_BYTES:LD_END])
    for target in (0x05E3, 0x05E7):
        old = bytes((0xCD, target & 0xFF, target >> 8))
        moved = LOADER_AT + target - LD_BYTES
        at = routine.find(old)
        while at >= 0:
            routine[at:at + 3] = bytes((0xCD, moved & 0xFF, moved >> 8))
            at = routine.find(old, at + 3)
    # LD IX,A000h; LD DE,256; LD A,FFh; SCF; CALL 9000h; JR NC,$ (a failed load stays here, interrupts on)
    main = (bytes((0xDD, 0x21)) + DATA_AT.to_bytes(2, 'little') + bytes((0x11, 0x00, 0x01, 0x3E, 0xFF, 0x37, 0xCD))
            + LOADER_AT.to_bytes(2, 'little') + bytes((0x30, 0xFE)) + spin())
    code = main.ljust(LOADER_AT - MAIN_AT, b'\0') + bytes(routine)
    return (basic_loader() + header(3, 'game', len(code), LOAD_AT, 0x8000) + block(0xFF, code) + block(0xFF, DATA)), code


def tzx(*blocks: bytes) -> bytes:
    return b'ZXTape!\x1a\x01\x14' + b''.join(blocks)


def standard(tap: bytes) -> bytes:
    """A standard speed block (10h) for each block of a `.tap`."""
    out, at = b'', 0
    while at < len(tap):
        length = tap[at] | tap[at + 1] << 8
        out += b'\x10' + (1000).to_bytes(2, 'little') + tap[at:at + 2 + length]
        at += 2 + length
    return out


def body_of(tap_block: bytes) -> bytes:
    return tap_block[2:]


def turbo(data: bytes, zero: int, one: int, pilots: int = 3223) -> bytes:
    """A turbo speed block (11h) with the ROM's pilot and syncs and its own bit pulses."""
    words = b''.join(value.to_bytes(2, 'little') for value in (2168, 667, 735, zero, one, pilots))
    return b'\x11' + words + b'\x08' + (1000).to_bytes(2, 'little') + len(data).to_bytes(3, 'little') + data


def tone_pulses_pure(data: bytes) -> bytes:
    """The standard signal of a data block as a looped tone (24h, 12h, 25h), its syncs (13h) and pure data (14h)."""
    tone = b'\x24' + (31).to_bytes(2, 'little') + b'\x12' + (2168).to_bytes(2, 'little') + (104).to_bytes(2, 'little') + b'\x25'
    syncs = b'\x13\x02' + (667).to_bytes(2, 'little') + (735).to_bytes(2, 'little')
    pure = (b'\x14' + (855).to_bytes(2, 'little') + (1710).to_bytes(2, 'little') + b'\x08' + (1000).to_bytes(2, 'little')
            + len(data).to_bytes(3, 'little') + data)
    return tone + syncs + pure


def split_tap(tap: bytes) -> list:
    out, at = [], 0
    while at < len(tap):
        length = tap[at] | tap[at + 1] << 8
        out.append(tap[at:at + 2 + length])
        at += 2 + length
    return out


def polling_tape() -> bytes:
    """A program that only polls the keyboard (IN A,(FEh) once a frame, in RAM), then a block nothing reads."""
    # EI; loop: HALT; XOR A; IN A,(FEh); JR loop
    code = bytes((0xFB, 0x76, 0xAF, 0xDB, 0xFE, 0x18, 0xFA))
    tap = basic_loader() + header(3, 'game', len(code), LOAD_AT, 0x8000) + block(0xFF, code)
    return tzx(standard(tap), turbo(body_of(block(0xFF, DATA)), 780, 1560))


def ram(image: bytes, address: int, length: int) -> bytes:
    bank = {0x4000: 5, 0x8000: 2, 0xC000: 0}[address & 0xC000]
    at = 64 + bank * 0x4000 + (address & 0x3FFF)
    return image[at:at + length]


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--work', type=Path, help='the build folder (a temporary one by default)')
    args = parser.parse_args()
    from retrorecomp import zxs_build, zxs_roms, zxs_tape
    temporary = None if args.work else tempfile.TemporaryDirectory()
    work = (args.work or Path(temporary.name)).resolve()
    work.mkdir(parents=True, exist_ok=True)
    roms = {model: zxs_roms.rom_for(model, {}, print) for model in ('48k', '128k')}
    reference = zxs_build.build_reference(work, lambda _line: None)
    failures = 0

    def check(name: str, passed: bool, detail: str = '') -> None:
        nonlocal failures
        failures += not passed
        print(f'{"ok  " if passed else "FAIL"} {name}{"  " + detail if detail else ""}')

    def said(result) -> str:
        return str(result)[:200] if isinstance(result, Exception) else str(result[1])

    def run(name: str, data: bytes, model: str, suffix: str = '.tap'):
        path = work / (f'{name} 128K{suffix}' if model == '128k' else f'{name}{suffix}')
        path.write_bytes(data)
        rom_path = work / f'{model}.rom'
        rom_path.write_bytes(roms[model].data)
        tape = zxs_tape.read_tape(path)
        assert tape.model == model, (tape.model, model)
        try:
            return tape, zxs_tape.load(tape, reference, rom_path, work / name, lambda _line: None)
        except (ValueError, zxs_build.ZxsBuildError) as error:
            return tape, error

    data, code = plain_tape()
    for model in ('48k', '128k'):
        tape, result = run(f'plain-{model}', data, model)
        if isinstance(result, Exception):
            check(f'{model}: the ROM loader\'s tape loads', False, str(result))
            continue
        image, record = result
        snapshot = zxs_tape.snapshot_of(tape, image)
        check(f'{model}: the four blocks are read from the ROM\'s loader', record['flash_loaded'] == 4 and record['played'] == 0,
              str(record))
        check(f'{model}: the program is in RAM', ram(image, LOAD_AT, len(code)) == code)
        check(f'{model}: the CPU is in the program', LOAD_AT <= snapshot.registers['pc'] < LOAD_AT + len(code)
              or snapshot.registers['pc'] == 0x38, f'PC {snapshot.registers["pc"]:04X}')
        check(f'{model}: the image written back from the snapshot is the loaded one', zxs_build.zxs_image(snapshot)[:64] == image[:64]
              and ram(zxs_build.zxs_image(snapshot), LOAD_AT, 0x4000) == ram(image, LOAD_AT, 0x4000))
    data, code = own_loader_tape(roms['48k'].data)
    _tape, result = run('own-loader', data, '48k')
    if isinstance(result, Exception):
        check('48k: a loader outside the ROM hears the tape', False, str(result))
    else:
        image, record = result
        check('48k: a loader outside the ROM hears the tape', record['played'] == 1 and record['flash_loaded'] == 4, str(record))
        check('48k: its block is in RAM', ram(image, DATA_AT, len(DATA)) == DATA)
    data, _code = plain_tape()
    short = data[:len(data) - len(block(0xFF, spin()))]
    _tape, result = run('missing', short, '48k')
    check('48k: a tape that ends too early is refused', isinstance(result, ValueError), str(result)[:200])

    # The same tapes as .tzx.
    data, code = plain_tape()
    _tape, tap_result = run('same-tap', data, '48k')
    tape, result = run('same-tzx', tzx(standard(data)), '48k', '.tzx')
    check('48k: a .tzx of standard blocks gives the .tap\'s image', not isinstance(result, Exception)
          and not isinstance(tap_result, Exception) and result[0] == tap_result[0] and tape.segments is None
          and result[1]['timing'] == 'standard' and result[1]['format'] == 'tzx', said(result))
    parts = split_tap(data)
    slower = tzx(standard(parts[0] + parts[1] + parts[2]), turbo(body_of(parts[3]), 780, 1560))
    tape, result = run('rom-turbo', slower, '48k', '.tzx')
    check('48k: a block of custom timing is heard by the ROM\'s own routine', not isinstance(result, Exception)
          and result[1]['played'] == 1 and result[1]['flash_loaded'] == 3 and ram(result[0], LOAD_AT, len(code)) == code,
          said(result))
    own, _code = own_loader_tape(roms['48k'].data)
    own_parts = split_tap(own)
    tape, result = run('own-turbo', tzx(standard(b''.join(own_parts[:4])), tone_pulses_pure(body_of(own_parts[4]))), '48k',
                       '.tzx')
    check('48k: a tone, its syncs and pure data are heard by a loader of the program', not isinstance(result, Exception)
          and result[1]['played'] == 1 and ram(result[0], DATA_AT, len(DATA)) == DATA, said(result))
    fast = tzx(standard(parts[0] + parts[1] + parts[2]), turbo(body_of(parts[3]), 300, 600))
    _tape, result = run('too-fast', fast, '48k', '.tzx')
    check('48k: a block the loader cannot follow is refused', isinstance(result, ValueError), said(result))
    _tape, result = run('polling', polling_tape(), '48k', '.tzx')
    check('48k: a block nothing listens to is refused while the program polls the keyboard', isinstance(result, ValueError),
          said(result))
    if temporary:
        temporary.cleanup()
    print(f'{failures} failure(s)')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
