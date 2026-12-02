"""The native steps of a CD-i game (Retro-Recomp's own code, MIT): one C function per distinct instruction a conversion saw run.

A step is the pinned engine's own handler of that instruction with all its words fixed: the opcode and its extension words are constants, the operand
decoding and the clock table fold away at compile time, and everything else (registers, flags, bus accesses with their wait states, faults) is
the interpreter's own code. It proves nothing about the hardware: a step does what the engine's interpreter does.

A step is found by its words and never by its address: CD-RTOS loads position-independent modules wherever it has room, and the same
instruction is the same step everywhere (PC-relative operands read the live PC). Its guard is the words in memory at the moment it runs, so code
loaded or changed later cannot run an old step: unknown words run on the interpreter, counted.

The engine's m68k.c is compiled twice from one text: once whole (the interpreter, the dispatch), once inside each file of steps, where its public
functions and its table are left out (`RR_CDI_SHARD`). `handlers` makes that text: the instruction's words become a parameter of the
handlers (`rr_insn`), by substitutions whose counts are pinned.
"""
from __future__ import annotations

from pathlib import Path
import re
from typing import Iterable

from .conversion_common import write_if_changed
from .core import ConversionError

STEPS_PER_FILE = 1500
MAX_WORDS = 5
MAX_STEPS = 1 << 18

_PRELUDE = '''
/* ---- Retro-Recomp: the words of the instruction are a parameter of the handlers (retrorecomp/cdi_codegen.py) ---- */
#include "cdi_steps.h"
#define RR_INLINE static inline __attribute__((always_inline, unused))
#ifdef RR_CDI_SHARD
#define RR_PLAIN static __attribute__((unused))
#else
#define RR_PLAIN static
#endif
'''

# (what, text, replacement, occurrences) in the engine's m68k.c, in this order; regular expressions where the name starts with a tilde.
_EDITS = (
    ('includes', '#include "m68k.h"\n', '#include "m68k.h"\n' + _PRELUDE, 1),
    ('handler type', 'typedef void (*handler)(m68k *c);\nstatic handler table[65536];\nstatic int table_built;\n',
     'typedef void (*handler)(m68k *c, rr_insn *w);\n#ifndef RR_CDI_SHARD\nstatic handler table[65536];\nstatic int table_built;\n#endif\n', 1),
    ('bus error', 'void m68k_bus_error(m68k *c, uint32_t addr, int read, int fc)\n{',
     '#ifndef RR_CDI_SHARD\nvoid m68k_bus_error(m68k *c, uint32_t addr, int read, int fc)\n{', 1),
    ('after bus error', 'static int data_fc(const m68k *c)', '#endif\n\nRR_INLINE int data_fc(const m68k *c)', 1),
    ('program space', 'static int prog_fc(const m68k *c)', 'RR_INLINE int prog_fc(const m68k *c)', 1),
    ('fetch', 'static uint16_t fetch(m68k *c)\n{\n\tif (c->pc & 1)\n\t\taddress_error(c, c->pc, 1, prog_fc(c), 1);\n'
     '\tconst uint16_t v = c->bus.read16(c->bus.ctx, c->pc, prog_fc(c));\n\tc->pc += 2;\n\tc->cycles += 4;\n\treturn v;\n}',
     'RR_INLINE uint16_t fetch(m68k *c, rr_insn *w)\n{\n\tif (c->pc & 1)\n\t\taddress_error(c, c->pc, 1, prog_fc(c), 1);\n'
     '\tconst uint16_t v = c->bus.read16(c->bus.ctx, c->pc, prog_fc(c));\n\tc->pc += 2;\n\tc->cycles += 4;\n'
     '\tconst int at = w->at++;\n\treturn w->fixed ? w->word[at] : v;\n}', 1),
    ('fetch32', 'static uint32_t fetch32(m68k *c)\n{\n\tconst uint32_t hi = fetch(c);\n\treturn (hi << 16) | fetch(c);\n}',
     'RR_INLINE uint32_t fetch32(m68k *c, rr_insn *w)\n{\n\tconst uint32_t hi = fetch(c, w);\n\treturn (hi << 16) | fetch(c, w);\n}', 1),
    ('status functions', 'void m68k_set_sr(m68k *c, uint16_t sr)\n{', '#ifndef RR_CDI_SHARD\nvoid m68k_set_sr(m68k *c, uint16_t sr)\n{', 1),
    ('after status functions', 'static void set_flag(m68k *c, uint16_t f, int on)', '#endif\n\nstatic void set_flag(m68k *c, uint16_t f, int on)', 1),
    ('decoders', 'static int ea_mode(const m68k *c) { return (c->ir >> 3) & 7; }\nstatic int ea_reg(const m68k *c) { return c->ir & 7; }\n'
     'static int reg9(const m68k *c) { return (c->ir >> 9) & 7; }\n',
     'RR_INLINE int ea_mode(const rr_insn *w) { return (w->word[0] >> 3) & 7; }\nRR_INLINE int ea_reg(const rr_insn *w) { return w->word[0] & 7; }\n'
     'RR_INLINE int reg9(const rr_insn *w) { return (w->word[0] >> 9) & 7; }\n', 1),
    ('source operand', 'static void src_ea(m68k *c, ea *e, int size) { ea_calc(c, e, ea_mode(c), ea_reg(c), size); }\n',
     'RR_INLINE void src_ea(m68k *c, rr_insn *w, ea *e, int size) { ea_calc(c, w, e, ea_mode(w), ea_reg(w), size); }\n', 1),
    ('operand address', 'static void ea_calc(m68k *c, ea *e, int mode, int reg, int size)',
     'RR_INLINE void ea_calc(m68k *c, rr_insn *w, ea *e, int mode, int reg, int size)', 1),
    ('timing', 'static int exception70(const m68k *c)', 'RR_INLINE int exception70(const m68k *c, const rr_insn *w)', 1),
    ('timing', 'static int timing70(const m68k *c)', 'RR_INLINE int timing70(const m68k *c, const rr_insn *w)', 1),
    ('timing', 'return exception70(c);', 'return exception70(c, w);', 1),
    ('table', '/* ---- the opcode table ---- */\n', '#ifndef RR_CDI_SHARD\n/* ---- the opcode table ---- */\n', 1),
    ('dispatch', '\tc->ir = fetch(c);\n\ttable[c->ir](c);\n', '''	rr_insn w = { { 0 }, 0, 0 };
	c->ir = w.word[0] = fetch(c, &w);
	const rr_cdi_step *native = rr_cdi_find(c);
	if (native)
	{
		c->rr_native++;
		native->run(c);
	}
	else
	{
		c->rr_interpreted++;
		table[c->ir](c, &w);
	}
''', 1),
    ('clocks', '\t\tc->cycles = timing70(c);\n', '\t\tc->cycles = native ? native->clocks(c) : timing70(c, &w);\n', 1),
)
# Inlined into the steps whole: their work is decoding what is constant there.
_INLINED = ('rd', 'wr', 'read_fc', 'index_ext', 'ea_read', 'ea_write', 'op_size', 'ea70', 'ctrl70', 'mask', 'msb', 'supervisor', 'flags_logic', 'cond', 'do_add', 'do_sub')


def _lost(what: str) -> ConversionError:
    return ConversionError(f'The pinned CD-i engine changed: m68k.c, {what}.')


def handlers(text: str) -> str:
    """The engine's m68k.c with the instruction's words as a parameter."""
    for what, old, new, count in _EDITS:
        if text.count(old) != count:
            raise _lost(what)
        text = text.replace(old, new)
    start = text.index('/* ---- exceptions ---- */')
    end = text.index('#ifndef RR_CDI_SHARD\n/* ---- the opcode table ---- */')
    head, body, tail = text[:start], text[start:end], text[end:]
    keep = body.index('static void op_illegal')
    exceptions, body = body[:keep], body[keep:]          # the frames read c->ir, which the dispatch keeps
    body, found = re.subn(r'static void (op_\w+)\(m68k \*c\)', r'RR_INLINE void \1(m68k *c, rr_insn *w)', body)
    if found != 45:
        raise _lost(f'{found} handlers')
    for old, new in (('c->ir', 'w->word[0]'), ('fetch32(c)', 'fetch32(c, w)'), ('fetch(c)', 'fetch(c, w)'), ('ea_mode(c)', 'ea_mode(w)'),
                     ('ea_reg(c)', 'ea_reg(w)'), ('reg9(c)', 'reg9(w)'), ('src_ea(c, ', 'src_ea(c, w, '), ('ea_calc(c, &', 'ea_calc(c, w, &')):
        body = body.replace(old, new)
    text = head + exceptions + body + tail
    for name in _INLINED:
        text, found = re.subn(rf'^static (\w+) {name}\(', rf'RR_INLINE \1 {name}(', text, flags=re.M)
        if found != 1:
            raise _lost(f'{name} ({found})')
    for left in ('src_ea(c, &', 'ea_mode(c)', 'ea_reg(c)', 'reg9(c)', 'fetch(c)', 'fetch32(c)'):
        if left in text:
            raise _lost(f'{left} is still there')
    names = sorted(set(re.findall(r'RR_INLINE void (op_\w+)\(', text)))
    rows = ''.join(f'\t{{ {name}, "{name}" }},\n' for name in names)
    return text.rstrip('\n') + f'''

/* ---- Retro-Recomp: the handler of an opcode, for the generator of the steps ---- */
const char *rr_cdi_handler(int op)
{{
	static const struct {{ handler function; const char *name; }} names[] = {{
{rows}	}};
	if (!table_built)
		build();
	for (unsigned i = 0; i < sizeof(names) / sizeof(names[0]); i++)
		if (table[op & 0xffff] == names[i].function)
			return names[i].name;
	return "";
}}
#endif
'''


def words_of(opcode: int, handler: str) -> int:
    """The words of an instruction, from its opcode (68000 encoding: the length never depends on the extension words)."""
    mode, reg, size_bits = opcode >> 3 & 7, opcode & 7, opcode >> 6 & 3
    size = (1, 2, 4, 2)[size_bits]

    def operand(mode: int, reg: int, size: int) -> int:
        if mode < 5:
            return 0
        if mode < 7:
            return 1
        return (1, 2, 1, 1, 2 if size == 4 else 1)[reg] if reg < 5 else 0

    ea = operand(mode, reg, size)
    if handler == 'op_imm':
        return 1 + (2 if size == 4 else 1) + ea
    if handler in ('op_imm_ccr_sr', 'op_movep', 'op_link', 'op_stop', 'op_dbcc'):
        return 2
    if handler == 'op_bit':
        return (1 if opcode & 0x100 else 2) + operand(mode, reg, 1)
    if handler == 'op_move':
        size = {1: 1, 3: 2, 2: 4}[opcode >> 12]
        return 1 + operand(mode, reg, size) + operand(opcode >> 6 & 7, opcode >> 9 & 7, size)
    if handler == 'op_movem':
        return 2 + ea
    if handler == 'op_bcc':
        return 1 if opcode & 0xff else 2
    if handler == 'op_addr_arith':
        return 1 + operand(mode, reg, 4 if opcode & 0x100 else 2)
    if handler in ('op_lea', 'op_pea', 'op_jsr_jmp', 'op_chk', 'op_mul', 'op_div', 'op_move_to_ccr_sr', 'op_move_from_sr', 'op_scc', 'op_tas', 'op_nbcd',
                   'op_shift_mem', 'op_negx_neg_clr_not', 'op_tst', 'op_addq_subq', 'op_logic_arith'):
        return 1 + ea
    return 1


def read_handlers(path: Path) -> list[str]:
    """The handler of each opcode, as the probe lists them (`--handlers`)."""
    names = Path(path).read_text(encoding='ascii').split('\n')[:-1]
    if len(names) != 65536 or not all(re.fullmatch(r'op_\w+', name) for name in names):
        raise ConversionError('The CD-i engine did not list the handler of every opcode.')
    return names


def read_seen(path: Path) -> set[tuple[int, ...]]:
    """The instructions a run met without a step: one line of hexadecimal words each."""
    return {tuple(int(word, 16) for word in line.split()) for line in Path(path).read_text(encoding='ascii').splitlines() if line.strip()}


def write_steps(target: Path, instructions: Iterable[tuple[int, ...]], names: list[str]) -> dict:
    """Write `target`/rr_cdi_forms*.c for these instructions (sorted, so the same set gives the same files) and the index they are found by.
    Files an earlier, larger set left are emptied, never deleted under a build that lists them."""
    target = Path(target)
    rows = sorted(set(instructions))
    if len(rows) > MAX_STEPS:
        raise ConversionError(f'{len(rows)} distinct instructions are more than the {MAX_STEPS} a CD-i game may hold.')
    for row in rows:
        if not 1 <= len(row) <= MAX_WORDS or len(row) != words_of(row[0], names[row[0]]) or not all(0 <= word < 0x10000 for word in row):
            raise ConversionError(f'A recorded CD-i instruction is damaged: {row!r}.')
    files = []
    for number, first in enumerate(range(0, len(rows), STEPS_PER_FILE)):
        part = rows[first:first + STEPS_PER_FILE]
        lines = ['/* Generated: native steps of a CD-i game (retrorecomp/cdi_codegen.py). */', '#define RR_CDI_SHARD', '#include "m68k.c"', '']
        table = []
        for i, row in enumerate(part):
            fixed = ', '.join(f'0x{word:04x}' for word in row)
            lines.append(f'static void r{i}(m68k *c) {{ rr_insn w = {{ {{ {fixed} }}, 1, 1 }}; {names[row[0]]}(c, &w); }}')
            lines.append(f'static int c{i}(const m68k *c) {{ const rr_insn w = {{ {{ {fixed} }}, 1, 1 }}; return timing70(c, &w); }}')
            table.append(f'\t{{ r{i}, c{i}, {len(row)}, {{ {fixed} }} }},')
        lines += ['', f'const rr_cdi_step rr_cdi_steps{number}[] = {{', *table, '};', '']
        name = f'rr_cdi_forms{number}.c'
        write_if_changed(target / name, '\n'.join(lines).encode('ascii'))
        files.append((name, len(part)))
    index = ['/* Generated: the native steps of this game. */', '#include "cdi_steps.h"', '']
    index += [f'extern const rr_cdi_step rr_cdi_steps{n}[];' for n in range(len(files))]
    index += ['', 'const rr_cdi_group rr_cdi_groups[] = {', *[f'\t{{ rr_cdi_steps{n}, {count} }},' for n, (_, count) in enumerate(files)],
              '\t{ 0, 0 }', '};', '']
    write_if_changed(target / 'rr_cdi_index.c', '\n'.join(index).encode('ascii'))
    for old in target.glob('rr_cdi_forms*.c'):
        if old.name not in {name for name, _ in files}:
            write_if_changed(old, b'/* Generated: empty. */\n')
    return {'steps': len(rows), 'files': [name for name, _ in files]}
