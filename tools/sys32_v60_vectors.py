"""The System 32's V60 against a second opinion: the reference core AND the native step, instruction by instruction (needs a C++ compiler; no ROM).

    python -B tools/sys32_v60_vectors.py [--report PATH] [--random N] [--limit N] [--project FOLDER]

The second opinion is tools/sys32_v60_model.py, an independent model of the V60 instruction set written from the processor's documentation.
Every mnemonic of the model is encoded as a real V60 instruction (operands in registers, the source also as an immediate), run with edge
values and seeded random ones and random incoming flags through tools/sys32_v60_selftest.py's build (the staged core and the generated
native step), and compared with the model. The conditional branches are compared with the model's condition().

What is compared:
* every register. A destination narrower than 32 bits is expected to keep its upper bits (« upperN »: the model itself says nothing about
  them); a source operand and every register that is no operand are expected unchanged (« valueN », « upperN », « other registers »);
* the flags Z, S, OV, CY and the rest of the PSW; names the model gives as « undefined » are not compared, names it gives as « uncertain »
  (two readings of the documentation) are counted apart and never fail;
* an exception of the model: the core shows one when it stops, or does not go on to the next instruction. « exception » is a difference when
  it just goes on.

A native step that differs from the core is our bug. A difference of the model from the core is a finding: KNOWN lists those seen and why,
by mnemonic, situation of the inputs and field. Exit code 1 when the native step differs from the core, or for a finding that KNOWN does
not list. Deterministic: the same cases on every run; --limit takes a subset of them.

It is independent evidence about what the instructions should do, not a measure of a real V60.
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import random
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))
import sys32_v60_model as model  # noqa: E402
import sys32_v60_selftest as checks  # noqa: E402
from retrorecomp import sys32_codegen, sys32_v60  # noqa: E402

SEED = 1987
# Random cases a mnemonic, beside its edge values.
RANDOM = 120
FLAGS = ('Z', 'S', 'OV', 'CY')              # bits 0 to 3 of the PSW
PSW_BASE = 0x10000000
DISPLACEMENT = 0x10                         # of the conditional branches


def sized(*names: str) -> str:
    return ' '.join(f'{name}.{size}' for name in names for size in ('B', 'H', 'W'))


BAD_DIGIT = ('bad digit', 'bad digit, mask', 'bad digit, mask register with upper bits')
BAD_ZONE = ('bad zone', 'bad zone, mask register with upper bits')
LEFT_WIDTH = ('left within the width', 'left by the width')
LEFT_PAST = ('left beyond the width', 'left by 32 or more')
RIGHT_PAST = ('right beyond the width', 'right by 32 or more')
BY_32 = ('left by 32 or more', 'right by 32 or more')

# Differences of the model from the core that have been seen: (mnemonics, situations or '*', fields, why). Anything else is a failure.
KNOWN: tuple = (
    (sized('SHL'), BY_32, 'value1 S Z CY', 'a count of 32 or more is taken modulo 32 (undefined in C; the staged edit keeps what an x86 does)'),
    (sized('SHL'), ('count -128',), 'value1 S Z', 'count -128 negated in 8 bits stays -128: the core shifts by 128 modulo 32, which is 0'),
    (sized('SHA'), ('count -128',), 'value1 Z CY', 'count -128 negated in 8 bits stays -128: the core shifts by 128 modulo 32, which is 0'),
    (sized('SHA'), LEFT_WIDTH, 'OV', 'the core compares the top `count` bits with the old sign and misses the bit that becomes the new sign'),
    (sized('SHA'), LEFT_PAST, 'OV', 'the core builds its OV mask for a count the width does not hold: OV does not follow the sign changes'),
    (sized('SHA'), ('left by 32 or more',), 'CY', 'CY of a left shift by 32 or more is read at a bit number taken modulo 32'),
    (sized('SHA'), RIGHT_PAST, 'CY', 'CY is bit count-1 of the zero-extended operand, not the sign an arithmetic shift keeps pushing out'),
    (sized('MUL'), ('does not fit', 'fits, negative'), 'OV', 'signed MUL sets OV when the upper half of the product is not 0, the test of an unsigned one'),
    ('MULX MULUX', '*', 'OV', 'the core leaves OV as it was; the model clears it'),
    ('DIVX DIVUX', ('ordinary',), 'OV', 'the core leaves OV as it was after a division that worked; the model clears it'),
    (sized('DIV'), ('zero divisor',), 'OV', 'the core sets OV for the most negative number by -1 only, not for a zero divisor'),
    (sized('DIV', 'DIVU', 'REM', 'REMU') + ' DIVX DIVUX', ('zero divisor',), 'exception', 'the core raises no zero-divide exception'),
    ('TEST1 SET1 CLR1 NOT1', ('bit number above 31',), 'exception CY Z', 'the core takes the bit number modulo 32 and raises no exception'),
    ('SET1 CLR1 NOT1', ('bit number above 31',), 'value1', 'the core takes the bit number modulo 32 and raises no exception'),
    ('ADDDC SUBDC SUBRDC', BAD_DIGIT, 'value1 CY Z', 'the core does not check the digits: it computes where the model stops on an exception'),
    ('CVTD.PZ CVTD.ZP', BAD_DIGIT + BAD_ZONE, 'exception value1 Z', 'the core raises no decimal-format exception: it converts'),
    ('CVTD.PZ', ('digits, mask register with upper bits',), 'value1',
     'the core ORs the whole mask register into the two bytes; the mask of the model has 8 bits'),
)


def known(mnemonic: str, situation: str, field: str) -> str | None:
    for mnemonics, situations, fields, why in KNOWN:
        if mnemonic in mnemonics.split() and (situations == '*' or situation in situations) and field in fields.split():
            return why
    return None


# ---------------------------------------------------------------- encodings

def opcode_of(mnemonic: str) -> tuple:
    """(opcode, sub-opcode or None, format) of the model's mnemonic in the decoder's tables."""
    name = mnemonic.replace('.', '')
    for opcode, (found, kind, _) in sorted(sys32_v60.OPCODES.items()):
        if found == name:
            return opcode, None, kind
    for (opcode, sub), (found, kind, _) in sorted(sys32_v60.SUB_OPCODES.items()):
        if found == name:
            return opcode, sub, kind
    raise ValueError(f'No encoding for {mnemonic}')


def variants(mnemonic: str, values: tuple) -> list[str]:
    """The operand forms this case can take: rr both in registers with an addressing mode each, fr/rf one of them in the format byte,
    ir/qr the source as an immediate or a quick immediate, rg the decimal mask from a register."""
    operands = model.INSTRUCTIONS[mnemonic]['operands']
    role, bits = operands[0]
    kind = opcode_of(mnemonic)[2]
    immediate = role == 'r' and bits <= 32
    quick = immediate and values[0] < 16
    if kind == 'f3':
        return ['rr'] + (['ir'] if immediate else []) + (['qr'] if quick else [])
    if kind == 'f7c':
        return ['rr', 'rg'] + (['ir'] if immediate else [])
    return ['rr', 'fr', 'rf'] + (['ir'] if immediate else []) + (['qr'] if quick else [])


def encode(mnemonic: str, variant: str, registers: list, values: tuple) -> bytes:
    """The instruction. registers[i] is the first register of operand i (of the mask for a third one)."""
    opcode, sub, kind = opcode_of(mnemonic)
    bits = model.INSTRUCTIONS[mnemonic]['operands'][0][1]
    mode = [0x60 | register for register in registers[:2]]
    if variant in ('ir', 'qr'):
        immediate = bytes((0xf4,)) + values[0].to_bytes(bits // 8, 'little') if variant == 'ir' else bytes((0xe0 | values[0],))
    if kind == 'f3':
        return bytes((opcode | 1, mode[0])) if variant == 'rr' else bytes((opcode,)) + immediate
    if kind == 'f7c':
        mask = 0x80 | registers[2] if variant == 'rg' else values[2] & 0x7f
        if variant == 'ir':
            return bytes((opcode, 0x20 | sub)) + immediate + bytes((mode[1], mask))
        return bytes((opcode, 0x60 | sub, mode[0], mode[1], mask))
    if variant == 'rr':
        return bytes((opcode, 0xe0, mode[0], mode[1]))
    if variant == 'fr':
        return bytes((opcode, 0x40 | registers[0], mode[1]))
    if variant == 'rf':
        return bytes((opcode, 0x60 | registers[1], mode[0]))
    return bytes((opcode, 0x20 | registers[1])) + immediate


# ---------------------------------------------------------------- values

def edges(bits: int) -> list[int]:
    top, most = 1 << (bits - 1), (1 << bits) - 1
    found = [0, 1, 2, 0x7f, 0x80, 0x81, 0xff, 0x100, 0x7fff, 0x8000, 0x8001, 0xffff, 0x10000, top - 1, top, top + 1, most - 1, most]
    if bits == 64:
        found += [0x7fffffff, 0x80000000, 0xffffffff, 0x100000000, 0x100000007, 0xffffffff00000000, 0xffffffff80000000, 0x7fffffff00000000]
    return sorted({value for value in found if value <= most})


COUNTS = sorted({count & 0xff for n in (0, 1, 2, 7, 8, 9, 15, 16, 17, 31, 32, 33, 63, 64, 127) for count in (n, -n)} | {0x80})
BIT_NUMBERS = (0, 1, 7, 8, 15, 16, 30, 31, 32, 33, 63, 64, 0x100, 0x80000000, 0xffffffff)
BCD = (0x00, 0x01, 0x09, 0x10, 0x45, 0x50, 0x99, 0x0a, 0xa0, 0xff)
SINGLE_BIT = ('TEST1', 'SET1', 'CLR1', 'NOT1')
DECIMAL = ('ADDDC', 'SUBDC', 'SUBRDC')
SHIFTS = ('SHL', 'SHA', 'ROT', 'ROTC')


def extended_divisions(is_signed: bool) -> list[tuple]:
    """DIVX and DIVUX: dividends made of a quotient at its bounds, so that both sides of « does not fit » are run."""
    found = []
    quotients = (1, 0x7fffffff, 0x80000000, -0x80000000, -0x80000001) if is_signed else (1, 0x7fffffff, 0x80000000, 0xffffffff, 0x100000000)
    divisors = (1, 2, 3, 0x7fffffff, -1, -2, -0x80000000) if is_signed else (1, 2, 3, 0x80000000, 0xffffffff)
    for quotient in quotients:
        for divisor in divisors:
            for rest in (0, 1):
                sign = -1 if is_signed and quotient * divisor < 0 else 1
                dividend = quotient * divisor + sign * (rest if abs(divisor) > rest else 0)
                if (-(1 << 63) if is_signed else 0) <= dividend < (1 << (63 if is_signed else 64)):
                    found.append((divisor & 0xffffffff, dividend & 0xffffffffffffffff))
    return found


def edge_cases(mnemonic: str) -> list[tuple]:
    """(values, incoming flags or None for random ones)."""
    operands = model.INSTRUCTIONS[mnemonic]['operands']
    base = mnemonic.split('.')[0]
    if base in DECIMAL:
        flags = [(z, cy) for z in (0, 1) for cy in (0, 1)]
        found = [((s, d, 0), {'Z': z, 'CY': cy}) for s in BCD for d in BCD for z, cy in flags]
        return found + [((s, d, pattern), {'Z': z, 'CY': cy}) for pattern in (0x0f, 0x30, 0x7f) for s in (0, 0x45, 0x99) for d in (0, 0x45)
                        for z, cy in flags]
    if mnemonic == 'CVTD.PZ':
        return [((s, d, pattern), {'Z': z}) for s in BCD + (0x12,) for d in (0, 0xffff) for pattern in (0, 0x0f, 0x30, 0x70, 0x7f) for z in (0, 1)]
    if mnemonic == 'CVTD.ZP':
        digits = (0, 1, 5, 9, 0x0a)
        return [((((zone << 4 | low) | (other << 4 | high) << 8), 0x5a, zone << 4 | fill), {'Z': z})
                for zone in (0, 3, 7) for other in (zone, zone ^ 1) for low in digits for high in digits for fill in (0, 5) for z in (0, 1)]
    if mnemonic == 'SETF':
        return [((cc, 0xa5), {name: state >> bit & 1 for bit, name in enumerate(FLAGS)}) for cc in [*range(16), 0x10, 0x7a, 0xff] for state in range(16)]
    if len(operands) == 1:
        return [((value,), None) for value in edges(operands[0][1])]
    (_, first), (role, second) = operands
    left = COUNTS if base in SHIFTS else BIT_NUMBERS if base in SINGLE_BIT else edges(first)
    right = edges(second)
    if role == 'w':
        right = [0, (1 << second) - 1, 0x5a5a5a5a5a5a5a5a & ((1 << second) - 1)]
    found = [((a, b), None) for a in left for b in right]
    if base in ('DIVX', 'DIVUX'):
        found += [(case, None) for case in extended_divisions(base == 'DIVX')]
    if base in ('ADDC', 'SUBC', 'ROTC'):                       # both carries
        found = [(values, {'CY': carry}) for values, _ in found for carry in (0, 1)]
    return found


def random_value(rng: random.Random, bits: int) -> int:
    most = (1 << bits) - 1
    choice = rng.randrange(4)
    if choice == 0:
        return (rng.choice(edges(bits)) + rng.randrange(-3, 4)) & most
    if choice == 1:
        return rng.randrange(0, 40) if rng.randrange(2) else -rng.randrange(1, 40) & most
    return rng.getrandbits(bits)


def random_case(rng: random.Random, mnemonic: str) -> tuple:
    operands = model.INSTRUCTIONS[mnemonic]['operands']
    base = mnemonic.split('.')[0]
    packed = lambda: rng.randrange(10) << 4 | rng.randrange(10) if rng.randrange(8) else rng.getrandbits(8)  # noqa: E731
    if base in DECIMAL:
        return (packed(), packed(), 0 if rng.randrange(5) else rng.getrandbits(7)), None
    if mnemonic == 'CVTD.PZ':
        return (packed(), rng.getrandbits(16), rng.getrandbits(7)), None
    if mnemonic == 'CVTD.ZP':
        zone = rng.randrange(8)
        byte = lambda: (zone if rng.randrange(8) else rng.randrange(16)) << 4 | (rng.randrange(10) if rng.randrange(8) else rng.randrange(16))  # noqa: E731
        return (byte() | byte() << 8, rng.getrandbits(8), zone << 4 | rng.randrange(10)), None
    values = [random_value(rng, bits) for _, bits in operands]
    if base in SHIFTS:
        values[0] = rng.getrandbits(8) if rng.randrange(2) else rng.randrange(-40, 41) & 0xff
    if base in SINGLE_BIT:
        values[0] = rng.randrange(32) if rng.randrange(5) else random_value(rng, 32)
    if base in ('DIVX', 'DIVUX') and rng.randrange(2):         # a quotient that mostly fits
        divisor = rng.getrandbits(rng.randrange(1, 32)) or 1
        quotient, rest = rng.getrandbits(rng.randrange(1, 32)), rng.randrange(divisor)
        dividend = quotient * divisor + rest
        if base == 'DIVX' and rng.randrange(2):
            dividend = -dividend
        values = [divisor, dividend & 0xffffffffffffffff]
    return tuple(values), None


def cases_of(mnemonic: str, randoms: int) -> list[dict]:
    """The cases of one mnemonic, in a fixed order; each carries its own registers and flags."""
    rng = random.Random(f'{SEED}:{mnemonic}')
    listed = edge_cases(mnemonic) + [random_case(rng, mnemonic) for _ in range(randoms)]
    return [one_case(mnemonic, values, given, random.Random(f'{SEED}:{mnemonic}:{number}')) for number, (values, given) in enumerate(listed)]


def one_case(mnemonic: str, values: tuple, given: dict | None, rng: random.Random) -> dict:
    operands = model.INSTRUCTIONS[mnemonic]['operands']
    variant = rng.choice(variants(mnemonic, values))
    flags = {name: rng.randrange(2) for name in FLAGS}
    flags.update(given or {})
    # Operands are independent registers (two for a doubleword), never the SP.
    widths = [2 if bits == 64 else 1 for _, bits in operands]
    while True:
        registers = [rng.randrange(29) for _ in operands]
        used = [register + n for register, width in zip(registers, widths) for n in range(width)]
        if len(used) == len(set(used)) and max(used) < 31:
            break
    data = encode(mnemonic, variant, registers, values)
    instruction = sys32_v60.decode(data + bytes(24))
    assert instruction.name == mnemonic.replace('.', '') and instruction.length == len(data), (mnemonic, variant, data.hex(), instruction)
    before, places = {}, []
    for index, ((_, bits), register, value) in enumerate(zip(operands, registers, values)):
        if (index == 0 and variant in ('ir', 'qr')) or (index == 2 and variant != 'rg'):
            places.append(())                                  # in the instruction itself
            continue
        if bits == 64:
            before[register], before[register + 1] = value & 0xffffffff, value >> 32
            places.append((register, register + 1))
            continue
        upper = 0 if not rng.randrange(4) or (index == 2 and rng.randrange(2)) else rng.getrandbits(32) >> bits << bits & 0xffffffff
        before[register] = value | upper
        places.append((register,))
    values = list(values)
    if len(values) == 3 and variant != 'rg':
        values[2] &= 0x7f                                      # the immediate mask of the instruction has 7 bits
    return {'mnemonic': mnemonic, 'variant': variant, 'data': data, 'values': values, 'flags': flags, 'registers': before, 'places': places}


def branch_cases() -> list[dict]:
    """Each conditional branch the core has, on each state of the flags."""
    found = []
    for name, first in (('BCC8', 0x60), ('BCC16', 0x70)):
        for cc in range(16):
            if first + cc not in sys32_v60.OPCODES:
                continue
            data = bytes((first + cc,)) + DISPLACEMENT.to_bytes(1 if first == 0x60 else 2, 'little')
            for state in range(16):
                found.append({'mnemonic': name, 'variant': f'condition {cc}', 'data': data, 'values': [], 'places': [], 'registers': {},
                              'flags': {flag: state >> bit & 1 for bit, flag in enumerate(FLAGS)}, 'condition': cc})
    return found


# ---------------------------------------------------------------- situations

def signed(value: int, bits: int) -> int:
    return value - ((value >> (bits - 1) & 1) << bits)


def situation(case: dict) -> str:
    """Which part of the input space a case is in: a finding is known for a mnemonic in a situation, not everywhere."""
    mnemonic, values = case['mnemonic'], case['values']
    base, _, size = mnemonic.partition('.')
    bits = {'B': 8, 'H': 16, 'W': 32}.get(size)
    packed = lambda byte: byte >> 4 <= 9 and byte & 15 <= 9  # noqa: E731
    if base in SHIFTS:
        count = signed(values[0] & 0xff, 8)
        if not count:
            return 'count 0'
        if count == -128:
            return 'count -128'
        side, steps = 'left' if count > 0 else 'right', abs(count)
        if steps >= 32:
            return f'{side} by 32 or more'
        return f'{side} within the width' if steps < bits else f'{side} by the width' if steps == bits else f'{side} beyond the width'
    if base in ('MUL', 'MULU'):
        if base == 'MULU':
            return 'does not fit' if values[0] * values[1] >> bits else 'fits'
        product = signed(values[0], bits) * signed(values[1], bits)
        if not -(1 << bits - 1) <= product < 1 << bits - 1:
            return 'does not fit'
        return 'fits, negative' if product < 0 else 'fits, not negative'
    if base in ('DIV', 'DIVU', 'REM', 'REMU'):
        if not values[0]:
            return 'zero divisor'
        if base in ('DIV', 'REM') and values[1] == 1 << bits - 1 and values[0] == (1 << bits) - 1:
            return 'most negative by -1'
        return 'ordinary'
    if base in ('DIVX', 'DIVUX'):
        if not values[0]:
            return 'zero divisor'
        divisor, dividend = values
        if base == 'DIVX':
            divisor, dividend = signed(divisor, 32), signed(dividend, 64)
        quotient = abs(dividend) // abs(divisor) * (-1 if (dividend < 0) != (divisor < 0) else 1)
        fits = -(1 << 31) <= quotient < 1 << 31 if base == 'DIVX' else quotient < 1 << 32
        return 'ordinary' if fits else 'quotient does not fit'
    if base in SINGLE_BIT:
        return 'bit number above 31' if values[0] > 31 else 'bit number 0 to 31'
    if base in DECIMAL or base == 'CVTD':
        if mnemonic == 'CVTD.ZP':
            low, high, zone = values[0] & 0xff, values[0] >> 8, values[2] >> 4 & 15
            found = 'bad zone' if low >> 4 != zone or high >> 4 != zone else 'bad digit' if low & 15 > 9 or high & 15 > 9 else 'zoned'
        else:
            found = 'digits' if packed(values[0]) and (mnemonic == 'CVTD.PZ' or packed(values[1])) else 'bad digit'
        if case['variant'] == 'rg' and case['registers'][case['places'][2][0]] > 0xff:
            return found + ', mask register with upper bits'
        return found + (', mask' if mnemonic != 'CVTD.ZP' and values[2] else '')
    if base in ('MOVTHB', 'MOVTWB', 'MOVTWH'):
        source, target = model.INSTRUCTIONS[base]['operands'][0][1], model.INSTRUCTIONS[base]['operands'][1][1]
        value = signed(values[0], source)
        return 'fits' if -(1 << target - 1) <= value < 1 << target - 1 else 'does not fit'
    return 'any'


# ---------------------------------------------------------------- comparison

def expected_of(case: dict) -> dict:
    """The model's answer, as the registers and flags the processor should be left with."""
    if 'condition' in case:
        taken = model.condition(case['condition'], case['flags'])
        return {'values': [], 'flags': dict(case['flags']), 'undefined': set(), 'uncertain': set(), 'exception': None,
                'pc': DISPLACEMENT if taken else len(case['data'])}
    found = model.run(case['mnemonic'], case['values'], case['flags'])
    return {'values': found['values'], 'flags': found['flags'], 'undefined': found['undefined'], 'uncertain': found.get('uncertain', set()),
            'exception': found.get('exception'), 'pc': len(case['data'])}


def compare(case: dict, expected: dict, run: dict) -> dict:
    """field -> True when the run differs from the model there, for every field that is compared."""
    found = {}
    start = [0x200000 + 0x100 * n for n in range(32)]
    for register, value in case['registers'].items():
        start[register] = value
    operands = model.INSTRUCTIONS[case['mnemonic']]['operands'] if 'condition' not in case else []
    held = set()
    for index, ((role, bits), places) in enumerate(zip(operands, case['places'])):
        held.update(places)
        name = f'value{index}'
        if not places or name in expected['undefined']:
            continue
        mask = (1 << bits) - 1
        actual = sum(run['registers'][register] << 32 * n for n, register in enumerate(places))
        before = sum(start[register] << 32 * n for n, register in enumerate(places))
        wanted = expected['values'][index] if role != 'r' else before & mask
        found[name] = actual & mask != wanted
        if bits < 32:
            found[f'upper{index}'] = actual >> bits != before >> bits
    found['other registers'] = any(run['registers'][n] != start[n] for n in range(32) if n not in held)
    for bit, flag in enumerate(FLAGS):
        if flag not in expected['undefined']:
            found[flag] = run['psw'] >> bit & 1 != expected['flags'][flag]
    found['psw'] = run['psw'] & ~15 != PSW_BASE
    went_on = not run['stop'] and run['pc'] == expected['pc']
    if expected['exception']:
        if 'exception' not in expected['undefined']:
            found['exception'] = went_on
    else:
        found['stop' if run['stop'] else 'pc'] = not went_on
    return found


def parse_run(stop: str, pc: str, psw: str, registers: str) -> dict:
    return {'stop': stop, 'pc': int(pc), 'psw': int(psw, 16), 'registers': [int(word, 16) for word in registers.split()]}


def shown(case: dict, run: dict) -> dict:
    """A run, as the report writes it: the operands' registers and the flags."""
    return {'registers': {f'r{n}': f'{run["registers"][n]:08x}' for places in case['places'] for n in places},
            'flags': {flag: run['psw'] >> bit & 1 for bit, flag in enumerate(FLAGS)}, 'pc advance': run['pc'], **({'stop': run['stop']} if run['stop'] else {})}


def example(case: dict, expected: dict, core: dict, native: dict) -> dict:
    return {'bytes': case['data'].hex(), 'form': case['variant'],
            'inputs': {'operands': [f'{value:x}' for value in case['values']], 'registers': {f'r{n}': f'{value:08x}' for n, value in case['registers'].items()},
                       'flags': case['flags']},
            'model': {'operands': [f'{value:x}' for value in expected['values']], 'flags': expected['flags'], 'undefined': sorted(expected['undefined']),
                      'uncertain': sorted(expected['uncertain']), 'exception': expected['exception'], 'pc advance': expected['pc']},
            'core': shown(case, core), 'native': shown(case, native)}


def run_checks(project: Path | None = None, randoms: int = RANDOM, limit: int | None = None) -> dict:
    """Builds and runs. `limit` takes that many cases of each mnemonic out of the same list (a fixed choice)."""
    cases = []
    for mnemonic in model.INSTRUCTIONS:
        found = cases_of(mnemonic, randoms)
        if limit is not None and limit < len(found):
            found = [found[n] for n in sorted(random.Random(f'{SEED}:limit:{mnemonic}').sample(range(len(found)), limit))]
        cases += found
    cases += branch_cases()
    forms = {}
    for case in cases:
        case['step'] = forms.setdefault(sys32_codegen.form(case['data'] + bytes(24), 0), len(forms) + 1)
    assert None not in forms, 'an encoding has no native step'
    program = checks.build(project or ROOT / '.build' / 'sys32-v60-vectors', list(forms))
    lines = [' '.join([case['data'].hex(), *(f'r{n}={value:x}' for n, value in case['registers'].items()),
                       f'psw={PSW_BASE | sum(case["flags"][flag] << bit for bit, flag in enumerate(FLAGS)):x}', f'step={case["step"]:x}', 'show'])
             for case in cases]
    classes, uncertain, summary, native_differences = {}, {}, {}, []
    for case, answer in zip(cases, checks.answers(program, lines)):
        parts = answer.split('|')
        if len(parts) != 9:
            raise SystemExit(f'{case["mnemonic"]} {case["data"].hex()}: {answer}')
        core, native = parse_run(*parts[1:5]), parse_run(*parts[5:9])
        mnemonic, where, expected = case['mnemonic'], situation(case), expected_of(case)
        line = summary.setdefault(mnemonic, {'cases': 0, 'differ': 0, 'uncertain agree': 0, 'uncertain differ': 0, 'native differ': 0})
        line['cases'] += 1
        if not parts[0].startswith('same'):
            line['native differ'] += 1
            native_differences.append({'mnemonic': mnemonic, 'verdict': parts[0], **example(case, expected, core, native)})
        differs = False
        for field, different in compare(case, expected, core).items():
            if field in expected['uncertain']:
                entry = uncertain.setdefault((mnemonic, where, field), {'agree': 0, 'differ': 0, 'example': None})
                entry['differ' if different else 'agree'] += 1
                line['uncertain differ' if different else 'uncertain agree'] += 1
                if different and not entry['example']:
                    entry['example'] = example(case, expected, core, native)
                continue
            if different:
                differs = True
                entry = classes.setdefault((mnemonic, where, field), {'count': 0, 'example': example(case, expected, core, native)})
                entry['count'] += 1
        line['differ'] += differs
    listed = [{'mnemonic': mnemonic, 'situation': where, 'field': field, 'count': entry['count'], 'known': known(mnemonic, where, field),
               'example': entry['example']} for (mnemonic, where, field), entry in sorted(classes.items())]
    return {'seed': SEED, 'cases': len(cases), 'forms': len(forms), 'mnemonics': summary, 'classes': listed,
            'new': [entry for entry in listed if not entry['known']],
            'uncertain': [{'mnemonic': mnemonic, 'situation': where, 'name': name, **entry} for (mnemonic, where, name), entry in sorted(uncertain.items())],
            'native': native_differences}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--report', type=Path, help='write every class of difference with an example, as JSON')
    parser.add_argument('--random', type=int, default=RANDOM, help=f'random cases a mnemonic (default {RANDOM})')
    parser.add_argument('--limit', type=int, help='run only this many of the cases of each mnemonic')
    parser.add_argument('--project', type=Path, help='build folder (default .build/sys32-v60-vectors)')
    args = parser.parse_args()
    result = run_checks(args.project, args.random, args.limit)
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(json.dumps(result, indent=1) + '\n', encoding='utf-8', newline='\n')
    print(f'{"mnemonic":<8} {"cases":>6} {"differ":>6} {"uncertain (agree/differ)":>25}  fields that differ')
    for mnemonic, line in result['mnemonics'].items():
        fields = sorted({entry['field'] for entry in result['classes'] if entry['mnemonic'] == mnemonic})
        both = f'{line["uncertain agree"]}/{line["uncertain differ"]}'
        print(f'{mnemonic:<8} {line["cases"]:>6} {line["differ"]:>6} {both:>25}  {", ".join(fields)}')
    print(f'{result["cases"]} cases, {result["forms"]} forms: {len(result["classes"])} classes of difference from the model '
          f'({len(result["new"])} not in the known table), {len(result["native"])} native steps differ from the core')
    reasons = {}
    for entry in result['classes']:
        if entry['known']:
            reasons.setdefault(entry['known'], set()).add(entry['mnemonic'])
    for why, mnemonics in reasons.items():
        print(f'  known, {why}: {" ".join(sorted(mnemonics))}')
    for entry in result['new'][:40]:
        print(f'  NEW {entry["mnemonic"]} [{entry["situation"]}] {entry["field"]} ({entry["count"]}): {entry["example"]["bytes"]}')
    for entry in result['native'][:20]:
        print(f'  NATIVE {entry["mnemonic"]} {entry["bytes"]}: {entry["verdict"]}')
    return 1 if result['native'] or result['new'] else 0


if __name__ == '__main__':
    raise SystemExit(main())
