"""The native V60 steps of a System 32 game: one compiled body a form of instruction, one table entry a byte position of the program ROM.

A body is the handler of MAME's core itself (its staged text, retrorecomp/sys32_mame.py), compiled for one form: the handler, the addressing
modes of its operands and the format bits are fixed when the game is built, so nothing is decoded while the game runs; the registers, the
displacements and the immediates are read from the player's own program where the instruction sits, as the operands of the other machines'
structural bodies are. Every byte position is translated (the « sweep »): the V60's instructions start anywhere and no discovery is needed.

What has no body runs on the core, counted as interpreted: an encoding the core stops on, what it leaves undefined, the instructions of
the V60's I/O space (no System 32 program uses it), the last bytes of the ROM, and code in RAM (none was seen on the eight sets of the census).

Generated code is a build product of the player's own ROM and is never distributed. MAME's text keeps its BSD-3-Clause terms
(licenses/sys32-mame.md).
"""
from __future__ import annotations

from pathlib import Path
import re

from . import sys32_v60
from .conversion_common import write_if_changed

REVISION = 1
# The longest instruction is 22 bytes; the decoder reads no more than this after an address.
WINDOW = 24
# One file of bodies: the number of forms a compiler gets at once.
FORMS_A_FILE = 400
PAGE = 0x10000
# The core's own loop, its exceptions and what its handlers need of the board's second space are not in a body.
NOT_NATIVE = frozenset(('INB', 'INH', 'INW', 'OUTB', 'OUTH', 'OUTW'))
# Which of the core's addressing functions an operand calls, by its access letter.
FAMILIES = {'r': 'am1', 'a': 'am2', 'w': 'am3', 'R': 'bam1', 'A': 'bam2'}
_FUNCTIONS = {
    'disp8': 'Displacement8', 'disp16': 'Displacement16', 'disp32': 'Displacement32', 'ind': 'RegisterIndirect',
    'disp8_ind': 'DisplacementIndirect8', 'disp16_ind': 'DisplacementIndirect16', 'disp32_ind': 'DisplacementIndirect32',
    'dbl8': 'DoubleDisplacement8', 'dbl16': 'DoubleDisplacement16', 'dbl32': 'DoubleDisplacement32', 'reg': 'Register',
    'inc': 'Autoincrement', 'dec': 'Autodecrement', 'immq': 'ImmediateQuick', 'imm': 'Immediate',
    'pc8': 'PCDisplacement8', 'pc16': 'PCDisplacement16', 'pc32': 'PCDisplacement32', 'direct': 'DirectAddress',
    'pc8_ind': 'PCDisplacementIndirect8', 'pc16_ind': 'PCDisplacementIndirect16', 'pc32_ind': 'PCDisplacementIndirect32',
    'direct_ind': 'DirectAddressDeferred', 'pc_dbl8': 'PCDoubleDisplacement8', 'pc_dbl16': 'PCDoubleDisplacement16',
    'pc_dbl32': 'PCDoubleDisplacement32', 'disp8_idx': 'DisplacementIndexed8', 'disp16_idx': 'DisplacementIndexed16',
    'disp32_idx': 'DisplacementIndexed32', 'ind_idx': 'RegisterIndirectIndexed', 'disp8_ind_idx': 'DisplacementIndirectIndexed8',
    'disp16_ind_idx': 'DisplacementIndirectIndexed16', 'disp32_ind_idx': 'DisplacementIndirectIndexed32',
    'pc8_idx': 'PCDisplacementIndexed8', 'pc16_idx': 'PCDisplacementIndexed16', 'pc32_idx': 'PCDisplacementIndexed32',
    'direct_idx': 'DirectAddressIndexed', 'pc8_ind_idx': 'PCDisplacementIndirectIndexed8', 'pc16_ind_idx': 'PCDisplacementIndirectIndexed16',
    'pc32_ind_idx': 'PCDisplacementIndirectIndexed32', 'direct_ind_idx': 'DirectAddressDeferredIndexed'}


def _once(text: str, pattern: str, replacement: str, what: str, count: int = 1) -> str:
    text, found = re.subn(pattern, replacement, text, flags=re.S | re.M)
    if found != count:
        raise ValueError(f'The staged V60 core changed: {what} ({found} places, not {count}).')
    return text


def bodies_header(staged: Path) -> str:
    """The handlers and the addressing functions of the staged core as the members of a class template: one instance a form."""
    core = (staged / 'v60.cpp').read_text(encoding='utf-8')
    start, end = core.index('// macros stolen from MAME for flags calc'), core.index('// Addressing mode decoding functions')
    text = core[start:end]
    text = _once(text, r'^#define PC      m_reg\[32\]$', '#define PC      m_pc', 'the PC')
    for name in ('am1.hxx', 'am2.hxx', 'am3.hxx', 'op12.hxx', 'op2.hxx', 'op3.hxx', 'op4.hxx', 'op5.hxx', 'op6.hxx', 'op7a.hxx'):
        text += (staged / name).read_text(encoding='utf-8')
    # The tables of functions, and the functions that look one up: the form knows its own.
    text = re.sub(r'^const v60_device::\w+ v60_device::s_\w+(?:\[\d+\])+ =.*?^};$', '', text, flags=re.S | re.M)
    text = re.sub(r'^uint32_t v60_device::\w+\(\)[^\n]*\n\{(?:(?!^\}).)*?this->\*s_(?:(?!^\}).)*?^\}$', '', text, flags=re.S | re.M)
    # The decoding functions take what they call as a pointer to a member: as a type, its call is inlined for sure.
    text, functions = re.subn(r'^void v60_device::(\w+)\(am_func DecodeOp1, uint8_t dim1, am_func DecodeOp2, uint8_t dim2\)$',
                              r'template <class D1, class D2> RR_INLINE void \1(D1 DecodeOp1, uint8_t dim1, D2 DecodeOp2, uint8_t dim2)', text, flags=re.M)
    text, singles = re.subn(r'^void v60_device::(\w+)\(am_func DecodeOp([12]), uint8_t dim[12]\)$',
                            r'template <class D> RR_INLINE void \1(D DecodeOp\2, uint8_t dim\2)', text, flags=re.M)
    if (functions, singles) != (4, 4):
        raise ValueError(f'The staged V60 core changed: its operand decoding ({functions}, {singles}).')
    text = re.sub(r'\(this->\*DecodeOp([12])\)\(\)', r'DecodeOp\1.call(*this)', text)
    text = re.sub(r'DecodeOp([12]) == &v60_device::(ReadAM(?:Address)?)\b', lambda m: f'DecodeOp{m[1]}.{"address" if m[2] == "ReadAMAddress" else "read"}', text)
    text = re.sub(r'&v60_device::((?:Bit)?ReadAM(?:Address)?)\b', r'\1Call()', text)
    text = re.sub(r'^(uint32_t|void) v60_device::', r'RR_INLINE \1 ', text, flags=re.M)
    if 'v60_device' in text or 'this->*' in text:
        raise ValueError('The staged V60 core changed: a part of it is not understood by the generator.')
    return '''/* Generated from the staged V60 core of MAME (license:BSD-3-Clause, copyright-holders:Farfetch'd, R. Belmont; licenses/sys32-mame.md).
 * Each instance of Step is one form of instruction. */
#pragma once
#include "sys32_native.h"

template <class Form> struct Step : Sys32Step<Form> {
    using Base = Sys32Step<Form>;
    using Base::OpRead8; using Base::OpRead16; using Base::OpRead32;
    using Base::m_pc; using Base::m_op1; using Base::m_op2; using Base::m_flag1; using Base::m_flag2; using Base::m_instflags; using Base::m_lenop1;
    using Base::m_lenop2; using Base::m_subop; using Base::m_bamoffset1; using Base::m_bamoffset2; using Base::m_amflag; using Base::m_amout;
    using Base::m_bamoffset; using Base::m_amlength1; using Base::m_amlength2; using Base::m_modadd; using Base::m_modm; using Base::m_modval;
    using Base::m_modval2; using Base::m_modwritevalb; using Base::m_modwritevalh; using Base::m_modwritevalw; using Base::m_moddim; using Base::m_stall_io;
    template <typename... Args> RR_INLINE void logerror(const char *, Args...) {}

    /* The operands that have an addressing mode of their own, in the order the handler decodes them. */
    int operands = 0;
    RR_INLINE uint32_t next_operand() {
        m_modval = OpRead8(m_modadd);
        return operands++ ? Form::second(*this) : Form::first(*this);
    }
    RR_INLINE uint32_t indexed() { m_modval2 = OpRead8(m_modadd + 1); return 0; }
    RR_INLINE uint32_t ReadAM() { return next_operand(); }
    RR_INLINE uint32_t ReadAMAddress() { return next_operand(); }
    RR_INLINE uint32_t WriteAM() { return next_operand(); }
    RR_INLINE uint32_t BitReadAM() { return next_operand(); }
    RR_INLINE uint32_t BitReadAMAddress() { return next_operand(); }
    struct Call { static RR_INLINE uint32_t call(Step &s) { return s.next_operand(); } };
    struct ReadAMCall : Call { enum { read = 1, address = 0 }; };
    struct ReadAMAddressCall : Call { enum { read = 0, address = 1 }; };
    struct BitReadAMCall : Call { enum { read = 0, address = 0 }; };
    struct BitReadAMAddressCall : Call { enum { read = 0, address = 0 }; };

''' + text + '''
};
'''


def form(data: bytes, at: int):
    """What a position compiles to: (handler, the modes of its operands with their access, which bits of the second byte are known and their
    value), or None when it is left to the core."""
    try:
        instruction = sys32_v60.decode(data, at)
    except sys32_v60.Invalid:
        return None
    if instruction.name in NOT_NATIVE:
        return None
    for operand in instruction.operands:
        # A pair of registers that starts at SP has the PC as its second half.
        if operand.dimension == 3 and operand.mode in ('reg', 'freg') and operand.registers == (31,):
            return None
    modes = tuple((operand.access, operand.mode) for operand in instruction.operands if operand.mode != 'freg')
    second, known = data[at + 1], 0
    if instruction.kind == 'f12':               # bit 7: two operands with a mode; else bit 5: which of them is the register of this byte
        known = 0x80 if second & 0x80 else 0xa0
    return instruction.name, modes, (known, second & known)


def _operand(access: str, mode: str) -> str:
    function = f's.{FAMILIES[access]}{_FUNCTIONS[mode]}()'
    return f'(s.indexed(), {function})' if mode.endswith('_idx') else function


def form_text(index: int, key) -> str:
    name, modes, (known, value) = key
    calls = [_operand(*mode) for mode in modes] + ['0', '0']
    argument = 's.OpRead8(s.m_pc + 1) & 0x1f' if name in DECREMENTS else ''
    return (f'struct F{index} {{ enum {{ known = {known}, value = {value} }};\n'
            f'    template <class S> static RR_INLINE uint32_t first(S &s) {{ (void)s; return {calls[0]}; }}\n'
            f'    template <class S> static RR_INLINE uint32_t second(S &s) {{ (void)s; return {calls[1]}; }}\n'
            f'    template <class S> static RR_INLINE uint32_t run(S &s) {{ return s.op{name}({argument}); }} }};\n'
            f'void sys32_step_{index}(const uint8_t *code) {{ Step<F{index}>::execute(code); }}\n')


DECREMENTS = frozenset(name for names in sys32_v60.DECREMENT_BRANCHES.values() for name in names)


def sweep(rom: bytes) -> tuple[list, list[list[int] | None]]:
    """The forms in the order of their numbers (from 1), and for each 64 KiB page its table of form numbers (None: no step). Equal pages
    share their table's content; the last bytes of the ROM have no step."""
    numbers: dict = {}
    pages, known = [], {}
    for first in range(0, len(rom), PAGE):
        window = rom[first:first + PAGE + WINDOW]
        if window in known:
            pages.append(known[window])
            continue
        table = []
        for at in range(min(PAGE, len(rom) - first)):
            key = form(window, at) if at + WINDOW <= len(window) else None
            table.append(numbers.setdefault(key, len(numbers) + 1) if key else 0)
        known[window] = table if any(table) else None
        pages.append(known[window])
    return list(numbers), pages


def generate(project: Path, rom: bytes, staged: Path) -> dict:
    """Writes `steps/` in the project for a program ROM and returns the figures of the report."""
    forms, pages = sweep(rom)
    return write_steps(project / 'steps', forms, pages, len(rom), staged)


def write_steps(folder: Path, forms: list, pages: list, rom_bytes: int, staged: Path) -> dict:
    """The header of the bodies, the files of bodies, and the table."""
    folder.mkdir(parents=True, exist_ok=True)
    if len(forms) > 0xffff:
        raise ValueError('Too many forms of V60 instructions in this program.')
    written = {}

    def write(name: str, text: str) -> None:
        write_if_changed(folder / name, text.encode('utf-8'))
        written[name] = len(text)
    write('v60_bodies.h', bodies_header(staged))
    files = []
    for part, first in enumerate(range(0, len(forms), FORMS_A_FILE)):
        name = f'steps_{part:03}.cpp'
        write(name, '#include "v60_bodies.h"\n' + ''.join(form_text(first + n + 1, key) for n, key in enumerate(forms[first:first + FORMS_A_FILE])))
        files.append(name)
    tables, seen = [], {}
    for page in pages:
        if page is None:
            continue
        key = tuple(page)
        if key not in seen:
            seen[key] = len(seen)
            tables.append(page)
    for number, table in enumerate(tables):
        rows = '\n'.join(','.join(map(str, table[n:n + 32])) + ',' for n in range(0, len(table), 32))
        write(f'table_{number:03}.cpp', f'#include <stdint.h>\nextern const uint16_t sys32_table_{number}[{len(table)}];\nconst uint16_t sys32_table_{number}[{len(table)}] = {{\n{rows}\n}};\n')
        files.append(f'table_{number:03}.cpp')
    index = ['#include "sys32_v60.h"\n', *(f'void sys32_step_{n + 1}(const uint8_t *);\n' for n in range(len(forms))),
             *(f'extern const uint16_t sys32_table_{n}[{len(table)}];\n' for n, table in enumerate(tables)),
             'static const Sys32V60Step steps[] = {nullptr,\n', *(f'sys32_step_{n + 1},\n' for n in range(len(forms))), '};\n',
             'static const uint16_t *const pages[] = {',
             ','.join('nullptr' if page is None else f'sys32_table_{seen[tuple(page)]}' for page in pages), '};\n',
             f'extern "C" const Sys32V60Native sys32_v60_game = {{steps, pages, {rom_bytes}u}};\n']
    write('index.cpp', ''.join(index))
    files.append('index.cpp')
    for stale in folder.iterdir():
        if stale.name not in written:
            stale.unlink()
    positions = sum(sum(map(bool, page)) for page in pages if page is not None)
    return {'revision': REVISION, 'forms': len(forms), 'rom_bytes': rom_bytes, 'pages': len(pages), 'distinct_pages': len(tables),
            'translated_positions': positions, 'source_bytes': sum(written.values()), 'files': files}
