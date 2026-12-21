"""a model of the V60 instruction set written from the processor's documentation

Interface
---------
INSTRUCTIONS[mnemonic] = {'operands': [(role, bits), ...]}, role 'r', 'w' or 'rw'.

run(mnemonic, values, flags) -> {'values': [...], 'flags': {...}, 'undefined': set()}
    values    one unsigned integer per operand, before the instruction; bits above
              the operand width are dropped. Operands are independent locations.
    flags     {'Z', 'S', 'OV', 'CY'}, each 0 or 1.
    undefined flag names, 'valueN' (N = index in values, from 0) or 'exception'
              that the documentation does not determine for these inputs. The
              entry returned for such a name carries no meaning.
    Two more keys appear only when they apply:
    'exception'  'zero_divide', 'illegal_data_field' or 'decimal_format'.
    'uncertain'  names for which the documentation supports two readings that
                 give different answers for these inputs; the value returned is
                 the reading this model chose.

condition(cc, flags) -> bool, cc being an encoding 0..15 or a condition name.
"""

FLAG_NAMES = ('Z', 'S', 'OV', 'CY')
SIZES = (('B', 8), ('H', 16), ('W', 32))


# ---------------------------------------------------------------- conditions

# Index = encoding. Each entry: (names, predicate on the flags).
CONDITIONS = (
    (('V', 'BV'), lambda f: f['OV'] == 1),
    (('NV', 'BNV'), lambda f: f['OV'] == 0),
    (('C', 'L', 'BC', 'BL'), lambda f: f['CY'] == 1),
    (('NC', 'NL', 'BNC', 'BNL'), lambda f: f['CY'] == 0),
    (('Z', 'E', 'BZ', 'BE'), lambda f: f['Z'] == 1),
    (('NZ', 'NE', 'BNZ', 'BNE'), lambda f: f['Z'] == 0),
    (('NH', 'BNH'), lambda f: (f['CY'] | f['Z']) == 1),
    (('H', 'BH'), lambda f: (f['CY'] | f['Z']) == 0),
    (('S', 'N', 'BN'), lambda f: f['S'] == 1),
    (('NS', 'P', 'BP'), lambda f: f['S'] == 0),
    (('T', 'BR'), lambda f: True),
    (('F',), lambda f: False),
    (('LT', 'BLT'), lambda f: (f['S'] ^ f['OV']) == 1),
    (('GE', 'BGE'), lambda f: (f['S'] ^ f['OV']) == 0),
    (('LE', 'BLE'), lambda f: ((f['S'] ^ f['OV']) | f['Z']) == 1),
    (('GT', 'BGT'), lambda f: ((f['S'] ^ f['OV']) | f['Z']) == 0),
)

CONDITION_NAMES = {code: names for code, (names, _) in enumerate(CONDITIONS)}
CONDITION_CODES = {name: code for code, names in CONDITION_NAMES.items() for name in names}


def condition(cc, flags):
    code = CONDITION_CODES[cc.upper()] if isinstance(cc, str) else cc
    if not 0 <= code <= 15:
        raise ValueError('condition encoding out of range: %r' % (cc,))
    return bool(CONDITIONS[code][1](flags))


# ---------------------------------------------------------------- arithmetic

def mask(bits):
    return (1 << bits) - 1


def msb(value, bits):
    return (value >> (bits - 1)) & 1


def signed(value, bits):
    return value - (msb(value, bits) << bits)


def fits_signed(number, bits):
    return -(1 << (bits - 1)) <= number < (1 << (bits - 1))


def add_with_carry(a, b, carry, bits):
    """a + b + carry: (result, carry out, signed overflow)."""
    total = a + b + carry
    exact = signed(a, bits) + signed(b, bits) + carry
    return total & mask(bits), int(total > mask(bits)), int(not fits_signed(exact, bits))


def subtract_with_borrow(a, b, borrow, bits):
    """a - b - borrow: (result, borrow out, signed overflow)."""
    total = a - b - borrow
    exact = signed(a, bits) - signed(b, bits) - borrow
    return total & mask(bits), int(total < 0), int(not fits_signed(exact, bits))


def truncating_divide(a, b):
    """Quotient rounded towards zero; the remainder takes the dividend's sign."""
    quotient = abs(a) // abs(b)
    if (a < 0) != (b < 0):
        quotient = -quotient
    return quotient, a - quotient * b


# ---------------------------------------------------------------- state

class _State:
    def __init__(self, values, flags):
        self.v = values
        self.f = flags
        self.undefined = set()
        self.uncertain = set()
        self.exception = None

    def sign_zero(self, result, bits):
        self.f['S'] = msb(result, bits)
        self.f['Z'] = int(result == 0)

    def arithmetic(self, outcome, bits):
        """Flags of an add or subtract; returns the result."""
        result, self.f['CY'], self.f['OV'] = outcome
        self.sign_zero(result, bits)
        return result

    def other_reading(self, name, chosen, other):
        if chosen != other:
            self.uncertain.add(name)


INSTRUCTIONS = {}
_SEMANTICS = {}


def _define(name, operands, semantics):
    assert name not in INSTRUCTIONS
    INSTRUCTIONS[name] = {'operands': list(operands)}
    _SEMANTICS[name] = semantics


# ---------------------------------------------------------------- data movement

def _move(st):
    st.v[1] = st.v[0]


def _move_sign_extended(source, target):
    def semantics(st):
        st.v[1] = signed(st.v[0], source) & mask(target)
    return semantics


def _move_truncated(source, target):
    def semantics(st):
        result = st.v[0] & mask(target)
        # overflow when the dropped bits are not the sign extension of the result
        st.f['OV'] = int(signed(st.v[0], source) != signed(result, target))
        st.v[1] = result
    return semantics


def _exchange(st):
    st.v[0], st.v[1] = st.v[1], st.v[0]


def _reverse_bits(st):
    st.v[1] = int(format(st.v[0], '08b')[::-1], 2)


def _reverse_bytes(st):
    st.v[1] = int.from_bytes(st.v[0].to_bytes(4, 'little'), 'big')


def _set_flag_condition(st):
    st.v[1] = int(condition(st.v[0] & 0x0F, st.f))


for _s, _b in SIZES + (('D', 64),):
    _define('MOV.' + _s, [('r', _b), ('w', _b)], _move)
for _pair, _from, _to in (('BH', 8, 16), ('BW', 8, 32), ('HW', 16, 32)):
    _define('MOVS' + _pair, [('r', _from), ('w', _to)], _move_sign_extended(_from, _to))
    # zero extension is a plain copy of the unsigned value
    _define('MOVZ' + _pair, [('r', _from), ('w', _to)], _move)
for _pair, _from, _to in (('HB', 16, 8), ('WB', 32, 8), ('WH', 32, 16)):
    _define('MOVT' + _pair, [('r', _from), ('w', _to)], _move_truncated(_from, _to))
for _s, _b in SIZES:
    _define('XCH.' + _s, [('rw', _b), ('rw', _b)], _exchange)
_define('RVBIT', [('r', 8), ('w', 8)], _reverse_bits)
_define('RVBYT', [('r', 32), ('w', 32)], _reverse_bytes)
_define('SETF', [('r', 8), ('w', 8)], _set_flag_condition)


# ---------------------------------------------------------------- add, subtract, compare

def _add(bits, use_carry):
    def semantics(st):
        carry = st.f['CY'] if use_carry else 0
        st.v[1] = st.arithmetic(add_with_carry(st.v[1], st.v[0], carry, bits), bits)
    return semantics


def _subtract(bits, use_carry):
    def semantics(st):
        borrow = st.f['CY'] if use_carry else 0
        st.v[1] = st.arithmetic(subtract_with_borrow(st.v[1], st.v[0], borrow, bits), bits)
    return semantics


def _compare(bits):
    def semantics(st):
        st.arithmetic(subtract_with_borrow(st.v[1], st.v[0], 0, bits), bits)
    return semantics


def _test(bits):
    def semantics(st):
        # operand minus zero: CY and OV come out clear
        st.arithmetic(subtract_with_borrow(st.v[0], 0, 0, bits), bits)
    return semantics


def _increment(bits):
    def semantics(st):
        st.v[0] = st.arithmetic(add_with_carry(st.v[0], 1, 0, bits), bits)
    return semantics


def _decrement(bits):
    def semantics(st):
        st.v[0] = st.arithmetic(subtract_with_borrow(st.v[0], 1, 0, bits), bits)
    return semantics


def _negate(bits):
    def semantics(st):
        # zero minus source: the borrow is set exactly when the result is not zero
        st.v[1] = st.arithmetic(subtract_with_borrow(0, st.v[0], 0, bits), bits)
    return semantics


for _s, _b in SIZES:
    _define('ADD.' + _s, [('r', _b), ('rw', _b)], _add(_b, False))
    _define('ADDC.' + _s, [('r', _b), ('rw', _b)], _add(_b, True))
    _define('SUB.' + _s, [('r', _b), ('rw', _b)], _subtract(_b, False))
    _define('SUBC.' + _s, [('r', _b), ('rw', _b)], _subtract(_b, True))
    _define('CMP.' + _s, [('r', _b), ('r', _b)], _compare(_b))
    _define('TEST.' + _s, [('r', _b)], _test(_b))
    _define('INC.' + _s, [('rw', _b)], _increment(_b))
    _define('DEC.' + _s, [('rw', _b)], _decrement(_b))
    _define('NEG.' + _s, [('r', _b), ('w', _b)], _negate(_b))


# ---------------------------------------------------------------- logical

def _logical(bits, operation):
    def semantics(st):
        result = operation(st.v[1], st.v[0]) & mask(bits)
        st.v[1] = result
        st.f['OV'] = 0
        st.sign_zero(result, bits)          # CY is left alone
    return semantics


for _s, _b in SIZES:
    _define('AND.' + _s, [('r', _b), ('rw', _b)], _logical(_b, lambda d, s: d & s))
    _define('OR.' + _s, [('r', _b), ('rw', _b)], _logical(_b, lambda d, s: d | s))
    _define('XOR.' + _s, [('r', _b), ('rw', _b)], _logical(_b, lambda d, s: d ^ s))
    _define('NOT.' + _s, [('r', _b), ('w', _b)], _logical(_b, lambda d, s: ~s))


# ---------------------------------------------------------------- shifts and rotates
# The count is a signed byte: positive goes left, negative goes right.

def _shift(bits, arithmetic):
    def semantics(st):
        count = signed(st.v[0], 8)
        value = st.v[1]
        sign = msb(value, bits)
        carry = overflow = 0
        # one bit at a time; beyond bits + 1 steps nothing changes any more
        for _ in range(min(abs(count), bits + 1)):
            if count > 0:
                carry = msb(value, bits)
                value = (value << 1) & mask(bits)
                if arithmetic and msb(value, bits) != sign:
                    overflow = 1
            else:
                carry = value & 1
                value >>= 1
                if arithmetic:
                    value |= sign << (bits - 1)
        st.v[1] = value
        st.f['CY'], st.f['OV'] = carry, overflow
        st.sign_zero(value, bits)
    return semantics


def _rotate_ring(value, count, width):
    """Rotate a ring of `width` bits; count > 0 is left, count < 0 is right."""
    left = count % width
    return ((value << left) | (value >> (width - left))) & mask(width)


def _rotate(bits):
    def semantics(st):
        count = signed(st.v[0], 8)
        value = _rotate_ring(st.v[1], count, bits)
        carry = 0
        if count:
            # the bit moved last now sits at the end it entered
            carry = value & 1 if count > 0 else msb(value, bits)
            if count % bits == 0:
                # other reading: the count reduced to zero, so CY is cleared
                st.other_reading('CY', carry, 0)
        st.v[1] = value
        st.f['CY'], st.f['OV'] = carry, 0
        st.sign_zero(value, bits)
    return semantics


def _rotate_through_carry(bits):
    def semantics(st):
        count = signed(st.v[0], 8)
        old, old_carry = st.v[1], st.f['CY']
        ring = (old_carry << bits) | old          # bits + 1 wide
        # the count is reduced modulo the operand size
        reduced = abs(count) % bits
        if reduced:
            turned = _rotate_ring(ring, reduced if count > 0 else -reduced, bits + 1)
            value, carry = turned & mask(bits), turned >> bits
        else:
            value, carry = old, 0                 # a zero count clears CY
            if count:
                # other reading: a count that only reduces to zero keeps CY
                st.other_reading('CY', carry, old_carry)
        if abs(count) >= bits:
            # other reading: every one of the |count| steps is taken on the ring
            turned = _rotate_ring(ring, count, bits + 1)
            other = turned & mask(bits)
            st.other_reading('value1', value, other)
            st.other_reading('CY', carry, turned >> bits)
            st.other_reading('S', msb(value, bits), msb(other, bits))
            st.other_reading('Z', value == 0, other == 0)
        st.v[1] = value
        st.f['CY'], st.f['OV'] = carry, 0
        st.sign_zero(value, bits)
    return semantics


for _s, _b in SIZES:
    _define('SHL.' + _s, [('r', 8), ('rw', _b)], _shift(_b, False))
    _define('SHA.' + _s, [('r', 8), ('rw', _b)], _shift(_b, True))
    _define('ROT.' + _s, [('r', 8), ('rw', _b)], _rotate(_b))
    _define('ROTC.' + _s, [('r', 8), ('rw', _b)], _rotate_through_carry(_b))


# ---------------------------------------------------------------- multiply

def _multiply(bits, is_signed):
    def semantics(st):
        if is_signed:
            product = signed(st.v[0], bits) * signed(st.v[1], bits)
            overflow = not fits_signed(product, bits)
        else:
            product = st.v[0] * st.v[1]
            overflow = product > mask(bits)
        result = product & mask(bits)             # low half is what gets stored
        st.v[1] = result
        st.f['OV'] = int(overflow)
        st.sign_zero(result, bits)
        # other reading: S and Z describe the full product
        if is_signed:
            st.other_reading('S', st.f['S'], int(product < 0))
        st.other_reading('Z', st.f['Z'], int(product == 0))
    return semantics


def _multiply_extended(is_signed):
    def semantics(st):
        a, b = st.v[0], st.v[1] & mask(32)        # low word of the destination
        if is_signed:
            a, b = signed(a, 32), signed(b, 32)
        result = (a * b) & mask(64)
        st.v[1] = result
        st.f['OV'] = 0
        st.sign_zero(result, 64)
    return semantics


# ---------------------------------------------------------------- divide and remainder

def _divide_overflow(st):
    st.f['OV'] = 1                                # destination stays as it was
    st.undefined |= {'S', 'Z'}


def _zero_divide(st):
    st.exception = 'zero_divide'
    _divide_overflow(st)                          # same effect on flags and operands


def _divide(bits, is_signed, want_remainder):
    def semantics(st):
        divisor, dividend = st.v[0], st.v[1]
        if divisor == 0:
            if want_remainder or not is_signed:
                # other reading: these instructions always leave OV clear
                st.uncertain.add('OV')
            return _zero_divide(st)
        if is_signed:
            divisor, dividend = signed(divisor, bits), signed(dividend, bits)
        quotient, remainder = truncating_divide(dividend, divisor)
        if is_signed and not want_remainder and not fits_signed(quotient, bits):
            return _divide_overflow(st)
        result = (remainder if want_remainder else quotient) & mask(bits)
        st.v[1] = result
        st.f['OV'] = 0
        st.sign_zero(result, bits)
    return semantics


def _divide_extended(is_signed):
    def semantics(st):
        divisor, dividend = st.v[0], st.v[1]
        if divisor == 0:
            return _zero_divide(st)
        if is_signed:
            divisor, dividend = signed(divisor, 32), signed(dividend, 64)
        quotient, remainder = truncating_divide(dividend, divisor)
        fits = fits_signed(quotient, 32) if is_signed else quotient <= mask(32)
        if not fits:
            return _divide_overflow(st)
        low, high = quotient & mask(32), remainder & mask(32)
        whole = (high << 32) | low
        st.v[1] = whole
        st.f['OV'] = 0
        st.sign_zero(low, 32)                     # flags of the quotient
        # other reading: flags of the whole doubleword destination
        st.other_reading('S', st.f['S'], msb(whole, 64))
        st.other_reading('Z', st.f['Z'], int(whole == 0))
    return semantics


for _s, _b in SIZES:
    _define('MUL.' + _s, [('r', _b), ('rw', _b)], _multiply(_b, True))
    _define('MULU.' + _s, [('r', _b), ('rw', _b)], _multiply(_b, False))
    _define('DIV.' + _s, [('r', _b), ('rw', _b)], _divide(_b, True, False))
    _define('DIVU.' + _s, [('r', _b), ('rw', _b)], _divide(_b, False, False))
    _define('REM.' + _s, [('r', _b), ('rw', _b)], _divide(_b, True, True))
    _define('REMU.' + _s, [('r', _b), ('rw', _b)], _divide(_b, False, True))
_define('MULX', [('r', 32), ('rw', 64)], _multiply_extended(True))
_define('MULUX', [('r', 32), ('rw', 64)], _multiply_extended(False))
_define('DIVX', [('r', 32), ('rw', 64)], _divide_extended(True))
_define('DIVUX', [('r', 32), ('rw', 64)], _divide_extended(False))


# ---------------------------------------------------------------- single bit
# Operands: bit offset, then the word that holds the bit.

def _single_bit(change):
    def semantics(st):
        offset = st.v[0]
        if offset > 31:
            st.exception = 'illegal_data_field'
            return
        bit = (st.v[1] >> offset) & 1
        st.f['CY'], st.f['Z'] = bit, 1 - bit      # state before the change
        if change is not None:
            st.v[1] = change(st.v[1], 1 << offset)
    return semantics


_define('TEST1', [('r', 32), ('r', 32)], _single_bit(None))
_define('SET1', [('r', 32), ('rw', 32)], _single_bit(lambda w, m: w | m))
_define('CLR1', [('r', 32), ('rw', 32)], _single_bit(lambda w, m: w & ~m & mask(32)))
_define('NOT1', [('r', 32), ('rw', 32)], _single_bit(lambda w, m: w ^ m))


# ---------------------------------------------------------------- decimal

def _is_packed(byte):
    return (byte >> 4) <= 9 and (byte & 0x0F) <= 9


def _from_packed(byte):
    return (byte >> 4) * 10 + (byte & 0x0F)


def _to_packed(number):
    return ((number // 10) << 4) | (number % 10)


def _decimal_arithmetic(operation):
    """operation(source, destination, carry) -> exact decimal result."""
    def semantics(st):
        source, destination, pattern = st.v
        if pattern != 0:
            # what a non-zero mask pattern selects is not documented
            st.undefined |= {'value1', 'CY', 'Z'}
        if not (_is_packed(source) and _is_packed(destination)):
            st.exception = 'decimal_format'
            if pattern != 0:
                st.undefined.add('exception')     # the bad digit may be a masked one
            # other reading: only the result of the operation is checked
            st.uncertain.add('exception')
            return
        exact = operation(_from_packed(source), _from_packed(destination), st.f['CY'])
        carry = int(exact < 0 or exact > 99)      # carry or borrow
        result = _to_packed(exact % 100)
        z_before = st.f['Z']
        if result != 0 or carry:
            st.f['Z'] = 0                         # otherwise unchanged
        # other reading: only a non-zero result clears Z
        st.other_reading('Z', st.f['Z'], 0 if result != 0 else z_before)
        st.f['CY'] = carry
        st.v[1] = result
    return semantics


def _packed_to_zoned(st):
    source, pattern = st.v[0], st.v[2]
    if not _is_packed(source):
        st.exception = 'decimal_format'
        return
    # high digit to the low byte, low digit to the high byte, pattern ORed in both
    unpacked = ((source & 0x0F) << 8) | (source >> 4)
    st.v[1] = unpacked | (pattern << 8) | pattern
    if source != 0:
        st.f['Z'] = 0


def _zoned_to_packed(st):
    source, pattern = st.v[0], st.v[2]
    low, high = source & 0xFF, source >> 8
    zone = pattern >> 4
    if low >> 4 != zone or high >> 4 != zone or (low & 0x0F) > 9 or (high & 0x0F) > 9:
        st.exception = 'decimal_format'
        return
    result = ((low & 0x0F) << 4) | (high & 0x0F)
    st.v[1] = result
    if result != 0:
        st.f['Z'] = 0


_DECIMAL_OPERANDS = [('r', 8), ('rw', 8), ('r', 8)]
_define('ADDDC', _DECIMAL_OPERANDS, _decimal_arithmetic(lambda s, d, c: d + s + c))
_define('SUBDC', _DECIMAL_OPERANDS, _decimal_arithmetic(lambda s, d, c: d - s - c))
_define('SUBRDC', _DECIMAL_OPERANDS, _decimal_arithmetic(lambda s, d, c: s - d - c))
_define('CVTD.PZ', [('r', 8), ('w', 16), ('r', 8)], _packed_to_zoned)
_define('CVTD.ZP', [('r', 16), ('w', 8), ('r', 8)], _zoned_to_packed)


# ---------------------------------------------------------------- left out

LEFT_OUT = {
    'floating point': ('ABSF', 'ADDF', 'CMPF', 'CVT', 'DIVF', 'MOVF', 'MULF', 'NEGF',
                       'SCLF', 'SUBF', 'TRAPFL'),
    'character strings': ('CMPC', 'CMPCF', 'CMPCS', 'MOVC', 'MOVCF', 'MOVCS', 'SCHC', 'SKPC'),
    'bit strings': ('ANDBS', 'ANDNBS', 'MOVBS', 'NOTBS', 'ORBS', 'ORNBS', 'SCH0BS', 'SCH1BS',
                    'XORBS', 'XORNBS'),
    'bit fields': ('CMPBF', 'EXTBF', 'INSBF'),
    'control transfer and traps': ('Bcc (conditions are modelled)', 'BRK', 'BRKV', 'BSR', 'CALL',
                                   'DBcc', 'JMP', 'JSR', 'RET', 'RETIS', 'RETIU', 'RSR', 'TB',
                                   'TRAP'),
    'privileged and system': ('CHKA', 'CHLVL', 'CLRTLB', 'CLRTLBA', 'GETATE', 'GETPTE', 'GETRA',
                              'HALT', 'IN', 'LDPR', 'LDTASK', 'OUT', 'STPR', 'STTASK', 'UPDATE',
                              'UPDPTE'),
    'other': ('CAXI', 'DISPOSE', 'GETPSW', 'MOVEA', 'NOP', 'POP', 'POPM', 'PREPARE', 'PUSH',
              'PUSHM', 'TASI', 'UPDPSW'),
}


# ---------------------------------------------------------------- entry point

# dotted spelling of the two-size moves
ALIASES = {kind + '.' + pair: kind + pair
           for kind in ('MOVS', 'MOVZ', 'MOVT')
           for pair in ('BH', 'BW', 'HW', 'HB', 'WB', 'WH')
           if kind + pair in INSTRUCTIONS}


def run(mnemonic, values, flags):
    name = mnemonic.upper()
    name = ALIASES.get(name, name)
    operands = INSTRUCTIONS[name]['operands']
    if len(values) != len(operands):
        raise ValueError('%s takes %d operands' % (name, len(operands)))
    state = _State([value & mask(bits) for value, (_, bits) in zip(values, operands)],
                   {flag: int(bool(flags[flag])) for flag in FLAG_NAMES})
    _SEMANTICS[name](state)
    outcome = {'values': state.v, 'flags': state.f, 'undefined': state.undefined}
    if state.exception:
        outcome['exception'] = state.exception
    if state.uncertain:
        outcome['uncertain'] = state.uncertain
    return outcome
