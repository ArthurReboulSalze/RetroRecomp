"""A game that handles the processor's BREAK itself, on PSXRecomp: small programs of ours, no ROM, no window.

    python -B tools/psxr_break_selftest.py [--output DIR]

What it is for: in translated code a BREAK is given to the game's own handler (native/psxr_machine/psxr_break.h), the way F1 2000 needs it. Each program has a BREAK and a handler, translated by the
engine's translator and marked as a conversion marks it. **Answered** is the case the function goes on from: the handler comes back just after the BREAK. Every other case must be told apart, never
taken for an answer: the conversion refuses it. Where the handler has gone elsewhere, the processor is left there and the program goes on as on the engine's interpreter: the same registers, the same
memory at the end. The interpreter is the engine's own; nothing here says that it is the console's."""
from __future__ import annotations

import argparse
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
for folder in (str(ROOT), str(ROOT / 'tools')):
    if folder not in sys.path:
        sys.path.insert(0, folder)
WORDS = 64                      # a program's room: itself in the first half, its handler in the other
HANDLER = WORDS // 2
V0, T0, T1, T2, T3, K0, K1, SP, RA = 2, 8, 9, 10, 11, 26, 27, 29, 31
STATUS, EPC = 12, 14
RETURN = (RA << 21 | 8, 0)
RFE = 0x42000010


def i(op, rs, rt, value): return op << 26 | rs << 21 | rt << 16 | value & 0xFFFF
def r(fn, rd, rs, rt, shift=0): return rs << 21 | rt << 16 | rd << 11 | shift << 6 | fn
def brk(code): return code << 6 | 13
def jump(op, address): return op << 26 | address >> 2 & 0x3FFFFFF


def asked() -> dict[str, tuple[tuple[int, ...], tuple[int, ...], str]]:
    """Each program: (its words, its handler's, how its BREAK must be answered: 'answered', 'none', or 'left at', which byte of the program or which address). Two ways: the
    first with the interrupts open, the other with them closed."""
    epc, back = (0x40000000 | K0 << 16 | EPC << 11, 0), (i(9, K0, K0, 4), K0 << 21 | 8, RFE)
    number = (i(35, K0, K1, 0), 0, r(0, K1, 0, K1, 6), r(2, K1, 0, K1, 12), i(14, K1, T0, 0x2531), r(2, T0, 0, T0, 1))       # t0 from the code of the BREAK, as F1 2000 has it
    ask = (i(13, 0, T1, 0x6F39), brk(0xFB42), i(5, T0, T1, 3), 0, i(9, 0, V0, 1), *RETURN, *RETURN)             # v0 1 when the answer is right
    status = 0x40000000 | K1 << 16 | STATUS << 11
    return {
        'the answer of F1 2000': (ask, (*epc, *number, *epc, *back), 'answered'),
        'twelve times in a loop': ((i(9, 0, T2, 12), i(9, 0, V0, 0), brk(0x1234), r(0x21, V0, V0, T0), i(9, T2, T2, -1), i(5, T2, 0, -4), 0, *RETURN), (*epc, *number, *epc, *back), 'answered'),
        'the stack used and given back, a call': (ask, (i(9, SP, SP, -16), i(43, SP, RA, 8), *epc, jump(3, 0), 0, i(35, SP, RA, 8), 0, i(9, SP, SP, 16), *epc, *back, *number, *RETURN), 'answered'),
        'a register loaded just before': ((i(43, SP, SP, 0), i(35, SP, T2, 0), brk(5), r(0x21, V0, T2, T0), *RETURN), (*epc, r(0x21, T0, T2, 0), *back), 'answered'),
        'back two instructions further': ((i(9, 0, V0, 1), brk(5), i(9, 0, V0, 2), i(9, V0, V0, 4), *RETURN), (*epc, i(9, K0, K0, 8), K0 << 21 | 8, RFE), 'left at 0x0C'),
        'back to the BREAK itself, now a NOP': ((brk(5), i(9, 0, V0, 1), *RETURN), (*epc, i(43, K0, 0, 0), K0 << 21 | 8, RFE), 'left at 0x00'),
        'never back': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(4, 0, 0, -1), 0), 'left at 0x80'),
        'a call of the system in the handler': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(9, 0, V0, 7), 12, *epc, *back), 'left at 0x84'),
        'a BREAK in the handler': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(9, 0, V0, 7), brk(6), *epc, *back), 'left at 0x84'),
        'another stack': ((brk(5), i(9, 0, V0, 1), *RETURN), (*epc, i(9, SP, SP, -64), *back), 'left at 0x04'),
        'no RFE': ((brk(5), i(9, 0, V0, 1), *RETURN), (*epc, i(9, K0, K0, 4), K0 << 21 | 8, 0), 'left at 0x04'),
        'the interrupts opened': ((brk(5), i(9, 0, V0, 1), *RETURN), (status, 0, i(13, K1, K1, 1), 0x40800000 | K1 << 16 | STATUS << 11, 0, 0, *epc, *back), 'left at 0x90'),
        'an address that is not aligned in the handler': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(9, 0, V0, 7), i(35, SP, T0, 2), 0, *epc, *back), 'left at 0x80000080'),
        'an instruction that does not exist in the handler': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(9, 0, V0, 7), 0x7C000000, *epc, *back), 'left at 0x84'),
        'a call of the system in the slot of the handler': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(4, 0, 0, 1), 12, *epc, *back), 'left at 0x80'),
        'a BREAK in the slot of the handler': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(4, 0, 0, 1), brk(6), *epc, *back), 'left at 0x80'),
        'RFE before the return': ((brk(5), i(9, 0, V0, 1), *RETURN), (*epc, i(9, K0, K0, 4), RFE, K0 << 21 | 8, 0), 'left at 0x90', 'answered'),
        'a load that lands after the BREAK': ((brk(5), 0, i(9, 0, V0, 1), *RETURN), (*epc, i(9, K0, K0, 4), RFE, K0 << 21 | 8, i(35, SP, T0, 0)), 'left at 0x90', 'left at 0x04'),
        'a load in the slot of the branch just before': ((i(43, SP, SP, 0), i(4, 0, 0, 1), i(35, SP, T2, 0), brk(5), r(0x21, V0, T2, T0), *RETURN), (*epc, r(0x21, T0, T2, 0), *back), 'answered'),
        'into the kernel': ((brk(5), i(9, 0, V0, 1), *RETURN), (i(13, 0, K0, 0x5000), K0 << 21 | 8, 0), 'left at 0x5000'),
        'in the slot of a branch on the coprocessor': ((0x49000002, brk(5), 0, i(9, 0, V0, 1), *RETURN), (*epc, *back), 'none'),
        'in the slot of a branch': ((i(4, 0, 0, 2), brk(5), 0, i(9, 0, V0, 1), *RETURN), (*epc, *back), 'none'),
        'no handler: the vector of the BIOS': ((brk(5), i(9, 0, V0, 1), *RETURN), (), 'none'),
        'a vector of another shape': ((brk(5), i(9, 0, V0, 1), *RETURN), (*epc, *back), 'none')}


def programs(base: int) -> list[tuple[str, list[int], tuple[int, ...], tuple[str, str]]]:
    """(its name, its words, the four words of the exception vector, how its BREAK must be answered)."""
    out = []
    for number, (name, (words, handler, how, *closed)) in enumerate(asked().items()):
        there = base + 4 * (WORDS * number + HANDLER)
        handler = [jump(3, there + 4 * 14) if word == jump(3, 0) else word for word in handler]             # the call is to what follows the handler's own end
        vector = (0x3C1A0000, 0x275A0C80, 0x03400008, 0) if name.startswith('no handler') else (jump(2, there), 0, 0, 0) if name.startswith('a vector') else (
            i(15, 0, K0, there >> 16), i(13, K0, K0, there), K0 << 21 | 8, 0)
        out.append((name, [*words, *[0] * (HANDLER - len(words)), *handler, *[0] * (HANDLER - len(handler))], vector, (how, *(closed or (how,)))))
    return out


def check(folder: Path) -> dict[str, str]:
    """Each program's name and what is wrong with it, '' when nothing is."""
    import psxr_translator_selftest as translator
    import psxr_vector_selftest as vectors
    from retrorecomp import psxr_conversion, psxr_engine
    engine, tools = psxr_engine.tools(print)
    rows = programs(vectors.LOAD)
    starts = [vectors.LOAD + 4 * WORDS * n for n in range(len(rows))]
    sources = vectors.translated(folder, [word for _, words, _, _ in rows for word in words], starts, psxr_engine.tool(tools, 'psxrecomp-game'), engine)
    if psxr_conversion.keep_own_breaks(sources) < len(rows):
        raise RuntimeError('a BREAK of the programs is not marked in the translated code')

    def words_of(row):
        return '{' + ', '.join(f'0x{word:08X}u' for word in row) + '}'
    (folder / 'breaks.h').write_text(
        f'enum {{ COUNT = {len(rows)}, WORDS = {WORDS} }};\n#define BASE 0x{vectors.LOAD:08X}u\nstatic const uint32_t programs[COUNT][WORDS] = {{\n' + ',\n'.join(words_of(words) for _, words, _, _ in rows)
        + '};\nstatic const uint32_t vectors[COUNT][4] = {' + ', '.join(words_of(vector) for _, _, vector, _ in rows) + '};\n' + ''.join(f'void func_{start:08X}(CPUState *);\n' for start in starts)
        + 'static void (*const code[COUNT])(CPUState *) = {' + ', '.join(f'func_{start:08X}' for start in starts) + '};\n', encoding='ascii')
    done = translator.built_and_run(folder, 'breaks', engine, sources, f'-include;{(ROOT / "native/psxr_machine/psxr_translated.h").as_posix()}')
    said = [line.split() for line in done.stdout.splitlines()]
    if done.returncode or len(said) != 3 * len(rows) + 1:
        raise RuntimeError(f'the programs did not end (exit {done.returncode}): {done.stdout[-400:]}{done.stderr[-400:]}')
    wrong = {}
    for (name, _, _, ways), (_, status, none, answered, left, place, ended, interpreted, same, value, counted, handled, behind) in zip((row for row in rows for _ in range(3)), said):
        how = ways[not int(status, 16) & 1]
        seen = f'left at 0x{int(place, 16):02X}' if int(left) else 'answered' if int(answered) and not int(none) else 'none'
        faults = [f'its BREAK was {seen}, not {how}'] if seen != how else []
        if how == 'answered' and (same != 'same' or interpreted != '1'):
            faults.append('it does not end as on the interpreter')
        if int(left) and ended == interpreted == '1' and same != 'same':
            faults.append('from where its handler left it, it does not go on as on the interpreter')
        if int(left) and ended != interpreted:
            faults.append('it ends on one way only')
        if name.startswith('the answer') and int(value, 16) != 1:
            faults.append('the number of the handler is not the one the program waits for')
        if how == 'answered' and counted != handled:
            faults.append(f'{counted} instructions of the handler counted, {handled} run')
        if int(behind) & 1:
            faults.append('an answer leaves something behind for the engine')
        if int(behind) & 2:
            faults.append('a call of the handler was handed to translated code')
        wrong[name] = '; '.join(filter(None, (wrong.get(name, ''), *(f'{fault} (Status {status})' for fault in faults))))
    return wrong


def main() -> int:
    import psxr_translator_selftest as translator
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', type=Path, help='keep the build here')
    given = parser.parse_args()
    if why := translator.ready():
        print(why)
        return 0
    with tempfile.TemporaryDirectory(prefix='psxr-break-', ignore_cleanup_errors=True) as folder:
        out = Path(given.output or folder).resolve()
        out.mkdir(parents=True, exist_ok=True)
        found = check(out)
    for name, fault in found.items():
        print(f'{"WRONG" if fault else "ok   "} {name}' + (f': {fault}' if fault else ''))
    return any(found.values())


if __name__ == '__main__':
    raise SystemExit(main())
