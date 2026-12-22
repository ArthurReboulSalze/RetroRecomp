"""The joined 32X without a ROM: a cartridge written here, its 68000 program at the cartridge's start and then in the adapter's window, its two SH-2 programs, built
like a game and run without a window (needs the pinned Mega Drive engine, its compiler, SDL and a C compiler).

    python -B tools/s32x_join_selftest.py --engine <segagenesisrecomp> --compiler <GenesisRecomp> --sdl <install folder> [--defects]

What it shows: our boot starts the three programs, the 68000 runs from the cartridge and from the window, the three processors talk through the ports, the
SH-2 clock is 3/7 of the master's, each point of the picture is the one the program drew; and a machine that interprets everything and one that runs native
code give the same frames, sound and memories; a quick state goes on in a fresh process as the run it was taken from. `--defects` puts mistakes back on the staged files and must see each. It does not show what a real 32X does.
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import s32x_board, s32x_build, s32x_sh2  # noqa: E402
from retrorecomp.cartridge16 import Cartridge16  # noqa: E402

FRAMES, SAVED = 110, 95                # the frames of a run, and where its quick state is taken: the talk is over, the 68000 reads the four-player adapter
IMAGE, LENGTH = 0x10000, 0x1000         # where the cartridge holds its SH-2 program, and how long it is
PROGRAMS = (0x0600_0400, 0x0600_0800)
WINDOW = 0x420                          # the 68000's second program: run at $880420
ROUNDS = 0x1800
# MOVE #$2700,SR ; here: MOVE.W #1,6(A5) ; NOP ; MOVE.W #0,6(A5) ; DBRA D5,here ; MOVE #$2300,SR ; RTS: the cartridge's bus taken and given back, with no interrupt while its vectors are away
PAUSES = (0x46FC, 0x2700, 0x3B7C, 0x0001, 0x0006, 0x4E71, 0x3B7C, 0x0000, 0x0006, 0x51CD, 0xFFF0, 0x46FC, 0x2300, 0x4E75)
HANDLER, SOUND = 0x800, 0x880           # where the cartridge holds the 68000's vertical interrupt and the Z80's program

# What the 68000 leaves in the ports $A15120 to $A15126, once the talk is over: (what, the port, the value, its instructions). TAS reads and writes in one unbroken cycle, which the Mega Drive's
# bus does not complete: the write is lost whatever the address, on the adapter too (docs/CPU_68000.md). Both paths share the instruction's body, so only a written value shows a mistake; in brackets, what the mistake leaves.
CASES = (
    ('TAS on two communication ports loses its write [$81C1]', 0x20, 0x0141,
     (0x3B7C, 0x0141, 0x0020, 0x4AED, 0x0020, 0x4AED, 0x0021)),                                    # MOVE.W #$0141,$20(A5) ; TAS $20(A5) ; TAS $21(A5)
    ("TAS on the adapter's DREQ length loses its write [$8104]", 0x22, 0x0104,
     (0x3B7C, 0x0104, 0x0010, 0x4AED, 0x0010, 0x3B6D, 0x0010, 0x0022)),                            # MOVE.W #$0104,$10(A5) ; TAS $10(A5) ; MOVE.W $10(A5),$22(A5)
    ('TAS on work RAM and TAS (A0)+ lose their write [$82C1]', 0x24, 0x0241,
     (0x33FC, 0x0241, 0x00FF, 0x0200, 0x4AF9, 0x00FF, 0x0200,                                      # MOVE.W #$0241,$FF0200 ; TAS $FF0200
      0x41F9, 0x00FF, 0x0201, 0x4AD8, 0x3B79, 0x00FF, 0x0200, 0x0024)),                            # LEA $FF0201,A0 ; TAS (A0)+ ; MOVE.W $FF0200,$24(A5)
    ('NEGX of zero with X set borrows: C, X and N [$2708 without the borrow]', 0x26, 0x2719,
     (0x7C00, 0x44FC, 0x0014, 0x4086, 0x40ED, 0x0026)),                                            # MOVEQ #0,D6 ; MOVE #$14,CCR ; NEGX.L D6 ; MOVE SR,$26(A5)
)
# CLR.B $FFFF10 ; here: TAS $FFFF10 ; BEQ here: a wait on TAS, over when the Z80 has counted and not by the TAS's own write
TAS_WAIT = (0x4239, 0x00FF, 0xFF10, 0x4AF9, 0x00FF, 0xFF10, 0x67F8)


def _words(*values: int) -> bytes:
    return b''.join(value.to_bytes(2, 'big') for value in values)


def main_programs() -> tuple[bytes, bytes]:
    """The 68000's: the adapter on and the jump to its window; then the two answers of the boot, and a talk with both SH-2 through the ports."""
    first = _words(0x46FC, 0x2700,                                      # MOVE #$2700,SR
                   0x4BF9, 0x00A1, 0x5100,                              # LEA $A15100,A5
                   0x0CB9, 0x4D41, 0x5253, 0x00A1, 0x30EC, 0x66FE,      # CMPI.L #'MARS',$A130EC ; BNE here
                   0x1B7C, 0x0001, 0x0001,                              # MOVE.B #1,1(A5)
                   0x4EF9, 0x0088, WINDOW)                              # JMP $880420
    second = _words(0x1B7C, 0x0003, 0x0001,                             # MOVE.B #3,1(A5): the SH-2 leave their reset
                    0x0CAD, 0x4D5F, 0x4F4B, 0x0020, 0x66F6,             # CMPI.L #'M_OK',$20(A5) ; BNE
                    0x0CAD, 0x535F, 0x4F4B, 0x0024, 0x66F6,             # CMPI.L #'S_OK',$24(A5) ; BNE
                    0x4EB9, 0x0000, 0x00C0,                             # JSR $C0: the adapter's own code
                    0x426D, 0x002C, 0x42AD, 0x0020,                     # CLR.W $2C(A5) ; CLR.L $20(A5): go
                    0x7000, 0x7200,                                     # MOVEQ #0,D0 ; MOVEQ #0,D1
                    0x5240, 0x3B40, 0x0028,                             # ADDQ.W #1,D0 ; MOVE.W D0,$28(A5)
                    0xD26D, 0x002A, 0x342D, 0x002E, 0xB541, 0xE359,     # ADD.W $2A(A5),D1 ; MOVE.W $2E(A5),D2 ; EOR.W D2,D1 ; ROL.W #1,D1
                    0x0C40, ROUNDS, 0x66E8,                             # CMPI.W #ROUNDS,D0 ; BNE
                    0x3B41, 0x002C,                                     # MOVE.W D1,$2C(A5)
                    *(word for case in CASES for word in case[3]),         # here, before the interrupts: later, the waits below shift and the edge of the vertical interrupt is no longer met asleep
                    # the Z80's program, then interrupts at the bottom of the picture:
                    0x4279, 0x00FF, 0x0000, 0x4239, 0x00FF, 0xFF10,     # CLR.W $FF0000 ; CLR.B $FFFF10
                    0x33FC, 0x0100, 0x00A1, 0x1100, 0x33FC, 0x0100, 0x00A1, 0x1200, 0x0839, 0x0000, 0x00A1, 0x1100, 0x66F6,
                    0x41F9, 0x0088, SOUND, 0x43F9, 0x00A0, 0x0000, 0x7400 | len(sound_program()) - 1, 0x12D8, 0x51CA, 0xFFFC,
                    0x33FC, 0x0000, 0x00A1, 0x1200, 0x7420, 0x51CA, 0xFFFE, 0x33FC, 0x0100, 0x00A1, 0x1200, 0x33FC, 0x0000, 0x00A1, 0x1100,
                    0x33FC, 0x8124, 0x00C0, 0x0004, 0x46FC, 0x2300,     # MOVE.W #$8124,$C00004 ; MOVE #$2300,SR
                    # the program of PAUSES in RAM: the window is gone while the 68000 has the cartridge's bus
                    *(word for index in range(0, len(PAUSES), 2) for word in (0x33FC, PAUSES[index], 0x00FF, 0x0100 + 2 * index, 0x33FC, PAUSES[index + 1], 0x00FF, 0x0102 + 2 * index)),
                    *TAS_WAIT,
                    # then the four-player adapter for ever, its twelve steps spread over several frames, after two waits:
                    0x13FC, 0x0060, 0x00A1, 0x0009,                     # MOVE.B #$60,$A10009: TH and TR are ours
                    0x3C39, 0x00FF, 0x0000, 0x7800,                     # again: MOVE.W $FF0000,D6 ; MOVEQ #0,D4
                    0xE14C, 0xBC79, 0x00FF, 0x0000, 0x67F6,             # here: LSL.W #8,D4 ; CMP.W $FF0000,D6 ; BEQ here: until the interrupt has counted
                    0xD279, 0x00FF, 0x0000, 0x1C39, 0x00FF, 0xFF10,     # ADD.W $FF0000,D1 ; MOVE.B $FFFF10,D6
                    0xBC39, 0x00FF, 0xFF10, 0x67F8, 0xD206,             # here: CMP.B $FFFF10,D6 ; BEQ here: until the Z80 has ; ADD.B D6,D1
                    0x13FC, 0x0060, 0x00A1, 0x0003,                     # MOVE.B #$60,$A10003: idle
                    0x13FC, 0x0020, 0x00A1, 0x0003, 0x760B,             # MOVE.B #$20,$A10003 ; MOVEQ #11,D3
                    0x0A39, 0x0020, 0x00A1, 0x0003,                     # step: EORI.B #$20,$A10003
                    0x7A3F, 0x4EB9, 0x00FF, 0x0100,                     # MOVEQ #63,D5 ; JSR $FF0100: sixty-four short pauses of the two SH-2
                    0x3A3C, 0x0B6D, 0x4E71, 0x51CD, 0xFFFC,             # MOVE.W #$B6D,D5 ; here: NOP ; DBRA D5,here: it counts, it does not wait
                    0x1839, 0x00A1, 0x0003, 0xD204,                     # MOVE.B $A10003,D4 ; ADD.B D4,D1
                    0x3B41, 0x002C, 0x51CB, 0xFFD8, 0x609A, 0x4E75)     # MOVE.W D1,$2C(A5) ; DBRA D3,step ; BRA again
    return first, second


def sound_program() -> bytes:
    """The Z80's: its window on the top of the 68000's RAM, then a byte there counted up at a pace of its own."""
    return bytes.fromhex('210060 0609 3601 10fc 2110ff 015503 0b 78 b1 20fb 34 18f5')


def sub_program(cpu: int) -> list:
    """Waits for the 68000's go. The master first gives the picture: the packed mode, every line at word $100, its points $01 to $FF in turn, a palette; then each
    mixes the 68000's port and the picture's status and writes its own port, waits a time that depends on it, writes its turn in SDRAM and reads the other's there until it is as far."""
    lines = [('lit', 8, s32x_board.PORTS), 'wait', 0x6082, 0x2008, ('bf', 'wait')]                      # MOV.L @R8,R0 ; TST R0,R0
    if cpu == 0:
        lines += [('lit', 1, 0x20004000), 0xE080, 0x2100,                                             # MOV.B R0,@R1: the video side is the SH-2's
                  ('lit', 2, 0x24000000), ('lit', 0, 0x0100), 0xE370, 0x4308, 0x4300,                 # R3 = $70 << 2 << 1 = 896: the table and more
                  'lines', 0x2201, 0x4310, 0x7202, ('bf', 'lines'),                                   # MOV.W R0,@R2 ; DT R3 ; ADD #2,R2
                  ('lit', 2, 0x24000200), ('lit', 3, 320), 0xE001,
                  'points', 0x2200, 0x4310, 0x7201, 0x7001, ('bf', 'points'),                         # MOV.B R0,@R2 ; DT R3 ; ADD #1,R2 ; ADD #1,R0
                  ('lit', 2, 0x20004200), ('lit', 3, 256), 0xE000,
                  'colours', 0x2201, 0x4310, 0x7202, 0x7055, ('bf', 'colours'),                       # MOV.W R0,@R2 ; DT R3 ; ADD #2,R2 ; ADD #$55,R0
                  ('lit', 1, 0x20004100), 0xE001, 0x8110,                                             # MOV.W R0,@(0,R1): the packed mode
                  0xE001, 0x801B]                                                                     # MOV.B R0,@($B,R1): the other buffer
    port = 5 if cpu == 0 else 7
    return lines + [('lit', 9, 0x2000410A), 0xE301 + 0x24 * cpu, 0xEA00, ('lit', 11, 0x26030000 + 4 * cpu), ('lit', 12, 0x26030004 - 4 * cpu), ('lit', 13, 0xFFFFFE92),
                    'talk', 0x8584, 0x230A, 0x4304, 0x6191, 0x331C, 0x6033, 0x8180 | port,            # MOV.W @(8,R8),R0 ; XOR R0,R3 ; ROTL R3 ; MOV.W @R9,R1 ; ADD R1,R3 ; MOV R3,R0 ; MOV.W R0,@(port,R8)
                    0xC91F, 0x7003 + 4 * cpu, 0x6203, 'rest', 0x4210, ('bf', 'rest'),                 # AND #31,R0 ; ADD #x,R0 ; MOV R0,R2 ; DT R2
                    *(0xA000, 0x60C2) * 4,                                                            # BRA next ; MOV.L @R12,R0 in its slot: an access that begins after its instruction
                    0x7A01, 0x2BA2, 0xE011, 0x2D00, ('bra', 'read'), 0x0009,                          # ADD #1,R10 ; MOV.L R10,@R11 ; MOV #$11,R0 ; MOV.B R0,@R13: the cache forgets all
                    *[0x0009] * 8, 'hand', *[0x0009] * 8, 'read', 0x60C2, 0x30A2, ('bf', 'hand'),                    # MOV.L @R12,R0 ; CMP/HS R10,R0: entered in its middle, its first line is fetched in its second turn
                    ('bra', 'talk'), 0x0009]


def cartridge() -> bytes:
    rom = bytearray(0x80000)
    first, second = main_programs()
    for index in range(64):
        rom[4 * index:4 * index + 4] = (0x3F0).to_bytes(4, 'big')
    rom[0:4] = (0x01000000).to_bytes(4, 'big')
    rom[0x100:0x110] = b'SEGA 32X        '
    rom[0x150:0x180] = b'RETRO-RECOMP 32X SELF-TEST'.ljust(48)
    rom[0x18E:0x190] = b'\x12\x34'
    rom[0x190:0x1A0] = b'J4'.ljust(16)                                  # a game for the four-player adapters
    rom[0x1A4:0x1A8] = (0x7FFFF).to_bytes(4, 'big')
    rom[0x1B0:0x1BC] = b' ' * 12
    rom[0x1F0:0x200] = b'U'.ljust(16)
    for index in range(47):                                             # the adapter's jump table: every vector stops here
        rom[0x200 + 6 * index:0x206 + 6 * index] = _words(0x4EF9, 0x0088, 0x0200 + 6 * index)
    rom[0x2AE:0x2B4] = _words(0x4EF9, 0x0088, HANDLER)                  # the one of the vertical interrupt
    rom[HANDLER:HANDLER + 8] = _words(0x5279, 0x00FF, 0x0000, 0x4E73)   # ADDQ.W #1,$FF0000 ; RTE
    rom[SOUND:SOUND + len(sound_program())] = sound_program()
    rom[0x3C0:0x3D0] = b'MARS CHECK MODE '
    for index, value in enumerate((0, IMAGE, 0, LENGTH, *PROGRAMS, 0x06000000, 0x06000200)):
        rom[0x3D0 + 4 * index:0x3D4 + 4 * index] = value.to_bytes(4, 'big')
    rom[0x3F0:0x3F0 + len(first)] = first
    rom[WINDOW:WINDOW + len(second)] = second
    for cpu in range(2):
        for index in range(128):
            at = IMAGE + 0x200 * cpu + 4 * index
            rom[at:at + 4] = (0x0603F000 - 0x1000 * cpu if index == 1 else PROGRAMS[cpu]).to_bytes(4, 'big')
        code = s32x_board._assemble(PROGRAMS[cpu], sub_program(cpu))
        at = IMAGE + (PROGRAMS[cpu] & 0xFFFF)
        rom[at:at + len(code)] = code
    return bytes(rom)


def picture() -> bytes:
    """The line the program drew, as RGB: point x holds index (x + 1) & 255, whose colour is $55 times the index."""
    line = bytearray()
    for x in range(320):
        colour = 0x55 * (x + 1 & 255)
        line += bytes((part << 3 | part >> 2) for part in (colour & 31, colour >> 5 & 31, colour >> 10 & 31))
    return bytes(line)


class ProbeStopped(Exception):
    pass


def probe(executable: Path, folder: Path, name: str, *options: str, frames: int = FRAMES, **more: str) -> tuple[dict, list[dict]]:
    environment = {**os.environ, 'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy', **more}
    result = subprocess.run([str(executable), '--frames', str(frames), '--report', str(folder / f'{name}.json'), '--trace', str(folder / f'{name}.csv'),
                             '--frame-image', str(folder / f'{name}.ppm'), *options],
                            cwd=folder, env=environment, capture_output=True, text=True, timeout=600)
    if result.returncode:
        raise ProbeStopped(f'{name}: the probe stopped with code {result.returncode} {result.stderr[-300:].strip()}')
    with open(folder / f'{name}.csv', encoding='utf-8', newline='') as file:
        return json.loads((folder / f'{name}.json').read_text(encoding='utf-8')), list(csv.DictReader(file))


def differences(one: tuple[dict, list[dict]], other: tuple[dict, list[dict]]) -> list[str]:
    """What two runs do not have in common, the counts of native and interpreted instructions left out."""
    (a, rows), (b, more) = one, other
    found = [f'frame {i + 1} {key}' for i, (x, y) in enumerate(zip(rows, more, strict=True)) for key in x if key not in ('native', 'interpreted') and x[key] != y[key]]
    counts = ('native', 'interpreted', 'jumped', 'main_jumped', 'observed')
    for key, value in a['s32x'].items():
        if isinstance(value, dict):
            found += [f'{key} {name}' for name in value if name not in counts and value[name] != b['s32x'][key][name]]
        elif key not in counts and value != b['s32x'][key]:
            found.append(key)
    return found + [key for key in ('ram_hash', 'vram_hash', 'cpu_hash', 'fm_hash', 'psg_hash') if a[key] != b[key]]


def state_differences(game: Path, folder: Path, whole: tuple[dict, list[dict]]) -> list[str]:
    """A quick state at frame SAVED, then the rest in a fresh process: the frames, the memories and the processors of one run."""
    state = str(folder / 'one.rrstate')
    for saved in range(SAVED, FRAMES - 5):
        try:
            probe(game, folder, 'saved', '--save-state', state, frames=saved)
            break
        except ProbeStopped as stop:                                    # code 8: a processor is inside a bus access, the player's shell waits for the next frame
            if ' 8 ' not in str(stop) or saved == FRAMES - 6:
                return [str(stop)]
    run, rows = probe(game, folder, 'loaded', '--load-state', state, '--frame-offset', str(saved), frames=FRAMES - saved)
    found = [f'frame {row["frame"]} {key}' for row, other in zip(rows, whole[1][saved:], strict=True) for key in row if key not in ('native', 'interpreted') and row[key] != other[key]]
    return found + [key for key in ('ram_hash', 'vram_hash', 'cpu_hash') if run[key] != whole[0][key]] + [key for key in ('ports',) if run['s32x'][key] != whole[0]['s32x'][key]]


def check(engine: Path, compiler: Path, sdl: Path, folder: Path, defect=None) -> list[str]:
    path = folder / 'selftest.32x'
    path.write_bytes(cartridge())
    rom = Cartridge16(path, cartridge(), 's32x', 'RETRO-RECOMP 32X SELF-TEST', 'ntsc', 'linear')
    project = folder / 'project'
    project.mkdir(parents=True, exist_ok=True)
    s32x_build.stage(project, rom, engine, compiler)
    seen = folder / 'seen.txt'
    learned = probe(s32x_build.build(project, sdl), folder, 'learned', RR_S32X_OBSERVE=str(seen))
    s32x_build.stage(project, rom, engine, compiler, entries=learned[0]['rom_entries'], ram_variants=learned[0]['ram_variants'], sh2_rows=s32x_sh2.read_rows(seen))
    if defect:
        _, pattern, good, bad = defect
        changed = 0
        for path in sorted(project.glob(pattern)):
            text = path.read_text(encoding='utf-8')
            if good in text:
                path.write_text(text.replace(good, bad), encoding='utf-8', newline='\n')
                changed += 1
        if not changed:
            raise SystemExit(f'the text of the defect is in no file of {pattern}')
    game = s32x_build.build(project, sdl)
    reference, native = probe(game, folder, 'reference', GENESIS_FORCE_INTERP='1'), probe(game, folder, 'native')
    wrong = [f'the reference and the native run differ: {item}' for item in differences(reference, native)[:8]]
    plain = probe(game, folder, 'plain', RR_S32X_PLAIN='1')
    wrong += [f'the reference and a native run that jumps no wait differ: {item}' for item in differences(reference, plain)[:8]]
    if not native[0]['s32x']['main_jumped'] or plain[0]['s32x']['main_jumped'] or not native[0]['s32x']['slave']['jumped'] or plain[0]['s32x']['slave']['jumped']:
        wrong.append('not true: the native run jumps the waits and the plain one does not')
    wrong += [f'a game without native code and the reference differ: {item}' for item in differences(learned, reference)[:8]]
    try:
        back = probe(game, folder, 'rollback', '--rollback-check')
        wrong += [f'a run that is taken back and replayed: {item}' for item in differences(back, reference) if item.startswith('frame ')][:8]
    except ProbeStopped as stop:
        wrong.append(str(stop))
    wrong += [f'a quick state loaded in a fresh process: {item}' for item in state_differences(game, folder, native)[:8]]
    report = native[0]
    board = report['s32x']
    # The engine counts its master clocks in 32 bits: the same program, begun shortly before they turn over, must not see it (a game meets that after 80 seconds).
    backend = project / 'md_backend.c'
    text = backend.read_text(encoding='utf-8')
    begun = text.replace('machine_init(); rr16_md_ym_reset();', 'machine_init(); g_machine.master_cycle = 4294000000u; rr16_md_ym_reset();')
    if begun == text:
        raise SystemExit('the place where the engine begins moved')
    backend.write_text(begun, encoding='utf-8', newline='\n')
    turned = probe(s32x_build.build(project, sdl), folder, 'turned')
    wrong += [f"the engine's clock turned over: {item}" for item in [f'frame {i + 1}' for i, (x, y) in enumerate(zip(turned[1], native[1], strict=True)) if (x['frame_hash'], x['pc']) != (y['frame_hash'], y['pc'])][:3]
              + [key for key, value in board.items() if turned[0]['s32x'][key] != value]]
    result = int(board['ports'][24:28], 16)
    print(f"the 68000's result {result:04x}; 68000 native {report['native_entries']}, interpreted {report['interpreted_opcodes']}; "
          f"master {board['master']['native']} native, {board['master']['interpreted']} interpreted; slave {board['slave']['native']}, {board['slave']['interpreted']}")
    image = (folder / 'native.ppm').read_bytes()
    for what, port, value, _ in CASES:
        found = int(board['ports'][2 * (port - 0x20):2 * (port - 0x20) + 4], 16)
        if found != value:
            wrong.append(f'not true: {what}: ${value:04X} expected, ${found:04X} found')
    for what, good in (('each point of the picture is the one drawn', image == b'P6\n320 224\n255\n' + picture() * 224),
                       ('no access of the 68000 far behind the SH-2', board['late_most'] < 600), ('the SH-2 clock', board['time'] == FRAMES * 262 * 3420 * 3 // 7), ('the adapter is on and the SH-2 run', board['adapter'] and board['running']), ('the 68000 finished its talk', board['ports'][16:20] == f'{ROUNDS:04x}'),
                       ('no 68000 instruction was interpreted', report['interpreted_opcodes'] == 0), ('no fault', not report['execution_fault']),
                       ('no exception', not board['master']['exceptions'] + board['slave']['exceptions']), ('the picture is 320 wide and the packed mode', board['mode'] & 3 == 1 and report['visible_width'] == 320),
                       ('most of the SH-2 work is native', all(board[name]['native'] > 20 * board[name]['interpreted'] for name in ('master', 'slave')))):
        if not good:
            wrong.append('not true: ' + what)
    return wrong


# (what, the staged files, the text, the text with the mistake)
DEFECTS = (
    ('the snapshot of a match forgets the caches of the SH-2', 's32x_board.c', 'X(core.bus)', 'X(cache) X(core.bus)'),
    ('the digest of a match does not see the master SH-2', 's32x_md.c', 'digest_cpu(digest_cpu(rr16_md_digest(), &board.cpu[0]), &board.cpu[1])', 'digest_cpu(rr16_md_digest(), &board.cpu[1])'),
    ('a native SH-2 instruction loads the wrong constant', 'sh2/runs*.c', 'immediate = 1, displacement = 0, OP_SLOT = 0, OP_WORD = 0xe301,', 'immediate = 2, displacement = 0, OP_SLOT = 0, OP_WORD = 0xe301,'),
    ('a native 68000 instruction adds one too many', 'steps/md_step_part*.c', 'uint32_t q = (1) ? (1) : 8u;', 'uint32_t q = (1) ? (2) : 8u;'),
    ("the Mega Drive's backdrop stays over the 32X picture", 's32x_md.c', 's32x_over(&board, over[x], backdrop[m])', 's32x_over(&board, over[x], false)'),
    ('the snapshot of a match forgets the adapter', 's32x_md.c', '    rr_s32x_state_load(buffer);\n    rr_s32x_stacks_clean();\n', '    rr_s32x_stacks_clean();\n'),
    ('a word is written while the other SH-2 waits for it, unseen', 'sh2_runtime.h', 'return !c->peer->idle.parked && sh2c_passed(c) && !sh2c_late(c);', 'return sh2c_passed(c) && !sh2c_late(c);'),
    ('an access is made past the end of its run, before the 68000 takes the bus', 'sh2_runtime.h', 'return c->shared && c->core.state.cycles >= c->until;', 'return false;'),
    ('a wait is jumped after a pause in which the word may have been written', 'sh2_runtime.c', '|| w->read_in != w->slice', ''),
    ('a turn that fetches its code gives its length to the next ones', 'sh2_runtime.c', '            ++c->idle.other;                            /* a turn that', '            /* a turn that'),
    ('a quick state forgets the four-player adapter', 's32x_md.c', '    rr_md_tap_live_load((const uint8_t *)in + sizeof(S32xBoard) + sizeof rest);\n', ''),
    ('the Z80 writes the word a sleeping 68000 waits for, unseen', 'native/genesis_bus.c', 'if (a68 >= 0xE00000u) rr_s32x_main_wake();', ''),
    ('a 68000 sleeps through the edge of the vertical interrupt', 's32x_wait68.inc', 'return !v->rr_irq.vint_stage && ', 'return '),
    ('the clocks of the turn a woken 68000 runs again are counted twice', 's32x_wait68.inc', 'g_audio_cycle_counter -= done; ', ''),
    ('a 68000 loop that counts is taken for a wait', 's32x_wait68.inc', '!memcmp(&g_cpu, &w68.cpu, sizeof g_cpu) && ', ''),
    ("the Z80's bus cycles do not overlap the internal clocks of a sleeping 68000", 's32x_wait68.inc', '    w68.left -= over;\n', ''),
    ('the write of a 68000 TAS arrives', '**/*.c', 'rr_md_cpu_lost_write();\n', 'write_ea_ex(ins, ins->src_ea, M68K_SIZE_B, &er, v | 0x80u, 1);\n'),
    ('NEGX of zero with X set does not borrow', '**/*.c', 'if (x) g_cpu.SR |= SR_C | SR_X;\n', '\n'),
    ("the 68000's time comes from the engine's 32-bit clock", 's32x_md.c', '    const uint64_t t = clock32(line_start + machine_vdp_phase());', '    extern uint64_t machine_cart_stamp(void); const uint64_t t = clock32(machine_cart_stamp());'),
    ('the SH-2 run at 2/7 of the master clock', 's32x_md.c', 'return master * 3 / 7;', 'return master * 2 / 7;'),
)


def main() -> int:
    parser = argparse.ArgumentParser()
    for name in ('engine', 'compiler', 'sdl'):
        parser.add_argument('--' + name, type=Path, required=True)
    parser.add_argument('--defects', action='store_true')
    parser.add_argument('--keep', type=Path, help='a folder for what is built, instead of a temporary one')
    arguments = parser.parse_args()
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        folder = arguments.keep or Path(temporary)
        folder.mkdir(parents=True, exist_ok=True)
        if arguments.defects:
            missed = []
            for index, defect in enumerate(DEFECTS):
                place = folder / f'defect{index}'
                place.mkdir(exist_ok=True)
                try:
                    wrong = check(arguments.engine, arguments.compiler, arguments.sdl, place, defect)
                except ProbeStopped as stop:                            # a run that stops is seen as well
                    wrong = [str(stop)]
                print(f'  {defect[0]}: {len(wrong)} wrong; first: {wrong[0] if wrong else None}', flush=True)
                missed += [] if wrong else [defect[0]]
            print(f'{len(DEFECTS) - len(missed)} of {len(DEFECTS)} defects seen' + (f'; NOT SEEN: {missed}' if missed else ''))
            return 1 if missed else 0
        wrong = check(arguments.engine, arguments.compiler, arguments.sdl, folder)
    for line in wrong:
        print(' ', line)
    print('joined 32X: ' + (f'{len(wrong)} wrong' if wrong else 'OK'))
    return 1 if wrong else 0


if __name__ == '__main__':
    raise SystemExit(main())
