"""Writes the native runs of SH-2 code: straight sequences of instructions, each guarded by the bytes the CPU really fetches.

A run is entered at any of its instructions. Between two of them it does what the interpreter's loop does: the event check, the fetch through
the cache model with its states and its turn in the replacement order, the interrupt inhibition after a control instruction. Whole
cache lines are compared at once with the words the run was made from; when they differ, or when the CPU runs something no run knows,
the interpreter takes the instruction and counts it. So a wrong discovery cannot run. The body of each operation is the pinned core's own
text (`operation_cases.inc`), expanded with the instruction's fields as constants (`sh2_native_ops.h`).

Nothing here knows the 32X: the caller gives {address: word} and the addresses reached as instructions of their own.
"""
from __future__ import annotations

import re
from pathlib import Path

from . import sh2_core, sh2_decode

COND = {'BT': '', 'BF': '!', 'BT_S': '', 'BF_S': '!'}
SR_WRITERS = {'LDC_SR', 'LDC_L_SR'}
MAX_RUN = 256                           # instructions in one run at most
LONGEST_WAIT = 16                       # instructions of a loop that may be jumped
NEVER_WAITS = {'DT', 'MOV_B_POSTINC', 'MOV_W_POSTINC', 'MOV_L_POSTINC', 'DIV1', 'DIV0S', 'ADDC', 'SUBC', 'ROTCL', 'ROTCR'}      # a loop with one of these moves on


def waits(ops) -> str:
    """How the turns of a loop may be jumped, from its operations in order (its branch back among them, its slot last when it has one): the macro's name and arguments, or
    nothing. A loop that only counts a register down; or one that writes nothing: at run time it must give back every register (sh2c_idle)."""
    branch = next(op for op in ops if op.kind == 'branch')
    own = [op for op in ops if op is not branch and op.name != 'NOP']
    idle = len(ops) - 1 - len(own)
    if branch.name in ('BF', 'BF_S') and len(own) == 1 and own[0].name == 'DT' and (branch.name == 'BF' or ops[-1] is not own[0]):
        return f'COUNT({{0}}, {own[0].rm}, {len(ops)}, {idle + 1 + (2 if branch.delayed else 3)})'
    if branch.name == 'BF_S' and [op.name for op in own] == ['TST_REG', 'ADD_IMM'] and ops[-1] is own[1] and own[1].imm == -1 and own[0].rn == own[0].rm == own[1].rn:
        return f'COUNT({{0}}, {own[1].rn}, {len(ops)}, {idle + 4})'
    made: set[int] = set()
    for op in own:
        loads = op.kind == 'mem' and ('LOAD' in op.name or op.name in ('MOV_W_PC', 'MOV_L_PC'))
        if op.kind != 'plain' and not loads or op.name in NEVER_WAITS or op.name == 'ADD_IMM' and op.rn not in made:
            return ''
        if loads or op.name in ('MOV_REG', 'MOV_IMM'):
            made.add(0 if 'R0_DISP' in op.name or 'GBR' in op.name else op.rn)
    return 'IDLE({0})'


def operation_cases(text: str) -> dict[str, str]:
    """{operation: its C text} of the staged core's list."""
    return dict(re.findall(r'^SH2_OPERATION\((\w+), (.*)\)$', text, re.M))


def core_cases() -> dict[str, str]:
    """The same from the pinned files (fetched if they are not there yet)."""
    name = 'src/operation_cases.inc'
    return operation_cases(sh2_core.adapted(name, (sh2_core.fetch() / name).read_text(encoding='utf-8')))


def plan(words, plain):
    """Contiguous runs of plain instructions (a slot belongs to its branch), cut at MAX_RUN."""
    runs, current, last = [], [], None
    for pc in sorted(plain):
        op = sh2_decode.decode(words[pc])
        if op is None:
            continue
        if current and (pc > last + 4 or len(current) >= MAX_RUN):
            runs.append(current)
            current = []
        current.append(pc)
        last = pc
    return runs + ([current] if current else [])


class Run:
    def __init__(self, name, pcs, words, cases):
        self.cases = cases
        self.name, self.pcs, self.words, self.inside, self.out, self.lines, self.sites = name, pcs, words, set(pcs), [], {}, {}
        for pc in pcs:
            self.use(pc)
            op = sh2_decode.decode(words[pc])
            if op.delayed and self.slot_ok(pc + 2):
                self.use(pc + 2)
        self.index = {line: i for i, line in enumerate(sorted(self.lines))}

    def site(self, pc, slot):
        return self.sites.setdefault((pc, int(slot)), len(self.sites))

    def use(self, pc):
        self.lines.setdefault(pc & ~15, {})[pc & 15] = self.words[pc]

    def slot_ok(self, pc):
        op = sh2_decode.decode(self.words[pc]) if pc in self.words else None
        return bool(op) and op.kind not in ('branch', 'sys')

    def w(self, text):
        self.out.append(text)

    def fetch(self, macro, pc, slot):
        if macro == 'SAMELINE':
            if slot: self.w(f'    SAMESLOT(0x{pc:08x}u);')
        else:
            self.w(f'    {macro}(0x{pc:08x}u, &G_{self.name}[{self.index[pc & ~15]}], {slot});')

    def follow(self, previous, pc, slot=0):
        """The fetch of the instruction after `previous` in a straight line."""
        before = sh2_decode.decode(self.words[previous])
        mem = 'mem' in before.kind or before.name == 'RTE'
        self.fetch('FETCH' if pc & ~15 != previous & ~15 else 'REFETCH' if mem else 'SAMELINE', pc, slot)

    def back(self, target, pc):
        """The taken branch at `pc`: to the head of a loop whose turns may be jumped, or anywhere."""
        places = range(target, pc + 2, 2)
        if target <= pc and len(places) <= LONGEST_WAIT and all(at in self.inside for at in places):
            ops = [sh2_decode.decode(self.words[at]) for at in places]
            if not any(op.kind == 'branch' for op in ops[:-1]):
                if ops[-1].delayed:
                    ops.append(sh2_decode.decode(self.words[pc + 2]))
                if text := waits(ops):
                    self.w('    ' + text.format(f'0x{target:08x}u') + ';')
        self.go(target)

    def go(self, pc):
        self.w(f'    HEAD(0x{pc:08x}u); goto F_{pc:08x};' if pc in self.inside else f'    JUMP(0x{pc:08x}u);')

    def next(self, pc, following):
        if following == pc + 2:
            self.w(f'    HEAD(0x{pc + 2:08x}u);')
            self.follow(pc, pc + 2)
            self.w(f'    goto I_{pc + 2:08x};')
        elif 'ctl' in sh2_decode.decode(self.words[pc]).kind:
            self.w(f'    LEAVE(0x{pc + 2:08x}u);')          # interrupts are held for one instruction: sh2c_run counts it
        else:
            self.go(pc + 2)

    def body(self, pc, slot):
        op = sh2_decode.decode(self.words[pc])
        literal = 'dest + 2' if slot else f'0x{pc + 4:08x}u'
        self.w(f'    {{ enum {{ rn = {op.rn}, rm = {op.rm}, immediate = {op.imm}, displacement = {op.disp}, OP_SLOT = {int(slot)}, OP_WORD = 0x{self.words[pc]:04x}, OP_INDEX = {self.site(pc, slot)} }};'
               f' const uint32_t OP_PC = 0x{pc:08x}u, OP_LITERAL = {literal}; unsigned cost = 1; (void)OP_PC; (void)OP_LITERAL;')
        self.w(f'      {self.cases[op.name]};')
        if 'ctl' in op.kind:
            self.w('      state->irq_inhibit = true;')
        if op.name in SR_WRITERS:
            self.w('      c->deadline = 0;')
        self.w('      cyc += cost; ++n; }')
        return op

    def instruction(self, pc, following):
        op = sh2_decode.decode(self.words[pc])
        if pc - 2 in self.inside and 'ctl' in sh2_decode.decode(self.words[pc - 2]).kind:
            self.w('    state->irq_inhibit = false;')
        if op.name == 'SLEEP':
            self.w(f'    cyc += 3; ++n; state->sleeping = true; LEAVE(0x{pc + 2:08x}u);')
            return
        if op.name == 'TRAPA':
            self.w(f'    {{ enum {{ OP_SLOT = 0, OP_WORD = 0x{self.words[pc]:04x}, OP_INDEX = {self.site(pc, 0)} }}; const uint32_t OP_PC = 0x{pc:08x}u; SAVE(OP_PC); state->delay_pending = false;'
                   f' const Sh2StepResult r = sh2_op_trapa(CTX, {op.imm}); if (r == SH2_STEP_OK) {{ ++c->native; c->started = 0; return r; }} cyc = state->cycles; n = 0; STOP(r); }}')
            return
        if op.kind != 'branch':
            self.body(pc, False)
            self.next(pc, following)
            return
        target = pc + 4 + op.disp & 0xffffffff
        if op.name in ('BT', 'BF'):
            self.w(f'    ++n; if ({COND[op.name]}(state->sr & 1)) {{ cyc += 3;')
            self.back(target, pc)
            self.w('    } cyc += 1;')
            self.next(pc, following)
            return
        static = None
        if op.name in COND:
            self.w(f'    {{ const bool taken = {COND[op.name]}(state->sr & 1); dest = taken ? 0x{target:08x}u : 0x{pc + 4:08x}u; cyc += taken ? 2 : 1; ++n; }}')
        elif op.name in ('BRA', 'BSR'):
            static = target
            self.w(f'    dest = 0x{target:08x}u; cyc += 2; ++n;')
        elif op.name == 'RTE':
            self.w(f'    {{ enum {{ OP_SLOT = 0, OP_WORD = 0x002b, OP_INDEX = {self.site(pc, 0)} }}; const uint32_t OP_PC = 0x{pc:08x}u; uint32_t to, sr; RTE_PAIR(to, sr);'
                   ' state->r[15] += 8; state->sr = sr & SH2_SR_BITS; c->deadline = 0; dest = to; cyc += 4; ++n; }')
        else:
            value = {'RTS': 'state->pr', 'JMP': f'state->r[{op.rm}]', 'JSR': f'state->r[{op.rm}]'}.get(op.name, f'0x{pc + 4:08x}u + state->r[{op.rm}]')
            self.w(f'    dest = {value}; cyc += 2; ++n;')
        if op.name in ('BSR', 'JSR', 'BSRF'):
            self.w(f'    state->pr = 0x{pc + 4:08x}u;')
        if not self.slot_ok(pc + 2):
            self.w(f'    SAVE(0x{pc + 2:08x}u); state->delay_pending = true; state->delay_target = dest; c->started = 0; return SH2_STEP_OK;')
            return
        self.follow(pc, pc + 2, 1)
        self.w(f'S_{pc + 2:08x}:')
        slot = self.body(pc + 2, True)
        if 'ctl' in slot.kind:
            self.w('    LEAVE(dest);')
        elif static is not None:
            # a slot entered from outside may belong to a branch that was rewritten: its own target decides
            self.w(f'    if (__builtin_expect(dest != 0x{static:08x}u, 0)) JUMP(dest);')
            self.back(static, pc)
        elif op.name in COND:
            self.w(f'    if (dest == 0x{target:08x}u) {{')
            self.back(target, pc)
            self.w('    }')
            self.w(f'    if (__builtin_expect(dest != 0x{pc + 4:08x}u, 0)) JUMP(dest);')
            self.go(pc + 4)
        else:
            self.w('    JUMP(dest);')

    def text(self):
        base = self.pcs[0]
        slots = [pc + 2 for pc in self.pcs if sh2_decode.decode(self.words[pc]).delayed and self.slot_ok(pc + 2)]
        heads = []
        for pc, following in zip(self.pcs, [*self.pcs[1:], None]):
            mark = len(self.out)
            self.w(f'I_{pc:08x}:')
            heads.append((mark, pc))
            self.instruction(pc, following)

        def guard(line):
            data, mask = bytearray(16), bytearray(16)
            for offset, word in self.lines[line].items():
                data[offset:offset + 2] = word.to_bytes(2, 'big')
                mask[offset:offset + 2] = bytes((255, 255))
            cells = [int.from_bytes(x, 'little') for x in (data[:8], data[8:], mask[:8], mask[8:])]
            return f'{{0x{line:08x}u, 0, ' + ', '.join(f'0x{x:016x}ull' for x in cells) + '}'
        rows = ',\n  '.join(guard(line) for line in sorted(self.lines))
        targets = {pc for pc in self.pcs if any(f'goto F_{pc:08x};' in line for line in self.out)}
        for mark, pc in reversed(heads):
            if pc in targets:
                self.out[mark:mark] = [f'F_{pc:08x}: FETCH(0x{pc:08x}u, &G_{self.name}[{self.index[pc & ~15]}], 0);']
        cases = ''.join(f' case {pc - base}u: goto I_{pc:08x};' for pc in self.pcs) + ''.join(f' case {pc - base + 1}u: goto S_{pc:08x};' for pc in slots)
        sites = ', '.join(f'{{0x{pc:08x}u, 0x{self.words[pc]:04x}, {slot}}}' for pc, slot in self.sites) or '{0}'
        # the words of the run by offset (an entry finds its own), and the line of each offset
        last = max([*self.pcs, *slots])
        line_of = ', '.join(str(self.index.get(a & ~15, 0)) for a in range(base & ~15, last + 16, 16))
        data = ', '.join(f'0x{self.words.get(a, 0):04x}' for a in range(base, last + 2, 2))
        self.w(f'    EXITS(X_{self.name})')
        self.w(f'x_enter: xi = xpc - 0x{base:08x}u;')
        self.w(f'    if (xi > {last - base + 1}u) {{ state->delay_pending = xpc & 1; return SH2_STEP_NATIVE_MISS; }}')
        self.w(f'    {{ const uint32_t at = xpc & ~1u; const int got_ = unc ? sh2c_fetch_word(c, at, W_{self.name}[xi >> 1]) : sh2c_fetch_line(c, &G_{self.name}[L_{self.name}[(at >> 4) - 0x{base >> 4:x}u]], at);')
        self.w('      if (got_ < 0) { xr = (Sh2StepResult)got_; dest = xpc & 1 ? dest : 0; goto x_miss; } cyc += (unsigned)got_; }')
        self.w('x_start:')
        self.w(f'    switch (xi) {{{cases} default: SAVE(xpc & ~1u); state->delay_pending = xpc & 1; state->delay_target = dest; c->started = 3; return SH2_STEP_OK; }}')
        head = (f'static const Sh2Site X_{self.name}[] = {{{sites}}};\nstatic const uint16_t W_{self.name}[] = {{{data}}};\nstatic const uint16_t L_{self.name}[] = {{{line_of}}};\nstatic const Sh2Line G_{self.name}[] = {{\n  {rows}}};\n'
                f'static Sh2StepResult {self.name}(Sh7604 *c)\n{{\n    Sh2State *const state = &c->core.state;\n    uint64_t cyc = state->cycles;\n'
                f'    uint32_t n = 0, dest = state->delay_target, xpc = 0, xi = 0; Sh2StepResult xr = SH2_STEP_OK;\n    const bool unc = state->pc >> 29 ? state->pc >> 29 == 1 : !(c->sys.cache_control & 1);\n'
                f'    if (unc) c->deadline = 0;\n    xpc = state->pc | state->delay_pending;\n    (void)dest;\n'
                f'    if (c->started) {{ c->started = 0; xi = xpc - 0x{base:08x}u; goto x_start; }}\n    goto x_enter;\n')
        return head + '\n'.join(self.out) + '\n}\n', self.pcs, slots


def write(folder: Path, words: dict[int, int], plain, cases: dict[str, str], slices: int = 1, images=()) -> int:
    """runs<n>.c and install.c below `folder`; how many runs were written. `install.c` gives `sh2c_install`.

    `images`: other (words, plain), code that was loaded over the first or that it rewrote: at each of their addresses, and at all those of the cache's data
    array then, the runtime takes the run whose words are in the line."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    runs = [Run(f'r_{pcs[0]:08x}', pcs, words, cases) for pcs in plan(words, plain)]
    for number, (other, entered) in enumerate(images):
        runs += [Run(f'v{number}_{pcs[0]:08x}', pcs, other, cases) for pcs in plan(other, entered)]
    parts, size = [[] for _ in range(slices)], [0] * slices
    taken: set[int] = set()
    imaged = {pc & ~15 for other, _ in images for pc in other}

    def several(pc: int) -> bool:
        return bool(images) and (pc >> 12 == 0xC0000 or pc & ~15 in imaged)
    for run in runs:
        text, entries, slots = run.text()
        i = size.index(min(size))
        size[i] += len(text)
        rows = [pc for pc in (*entries, *(pc for pc in slots if pc not in run.inside)) if pc not in taken]
        taken.update(rows)
        own = [pc for pc in entries if several(pc)] + [pc | 1 for pc in slots if several(pc)]
        parts[i].append((text, run, rows, own))
    for i, part in enumerate(parts):
        rows = ''.join(f'  {{0x{pc:08x}u, {run.name}}},\n' for _, run, own, _ in part for pc in own)
        versions = ''.join(f'  {{0x{at:08x}u, {run.name}, &G_{run.name}[{run.index[at & ~15]}]}},\n' for _, run, _, own in part for at in own)
        (folder / f'runs{i}.c').write_text('#include "sh2_native_ops.h"\n' + ''.join(p[0] for p in part) +
                                           f'\ntypedef struct {{ uint32_t pc; Sh2Run run; }} Row;\nextern const Row sh2c_rows{i}[]; extern const unsigned sh2c_count{i};\n'
                                           f'const Row sh2c_rows{i}[] = {{\n{rows}  {{0, 0}}}};\nconst unsigned sh2c_count{i} = sizeof sh2c_rows{i} / sizeof *sh2c_rows{i} - 1;\n'
                                           f'extern const Sh2Version sh2c_versions{i}[]; extern const unsigned sh2c_version_count{i};\n'
                                           f'const Sh2Version sh2c_versions{i}[] = {{\n{versions}  {{0, 0, 0}}}};\nconst unsigned sh2c_version_count{i} = sizeof sh2c_versions{i} / sizeof *sh2c_versions{i} - 1;\n',
                                           newline='\n')
    decl = ''.join(f'extern const Row sh2c_rows{i}[]; extern const unsigned sh2c_count{i}; extern const Sh2Version sh2c_versions{i}[]; extern const unsigned sh2c_version_count{i};\n'
                   for i in range(slices))
    sets = ''.join(f'    add(c, sh2c_rows{i}, sh2c_count{i});\n' for i in range(slices))
    table = ', '.join(f'{{sh2c_versions{i}, &sh2c_version_count{i}}}' for i in range(slices))
    (folder / 'install.c').write_text('''#include "sh2_runtime.h"
#include <stdlib.h>
typedef struct { uint32_t pc; Sh2Run run; } Row;
''' + decl + '''void sh2c_install(Sh7604 *c);
static void add(Sh7604 *c, const Row *rows, unsigned count)
{
    for (unsigned i = 0; i < count; ++i) {
        if (rows[i].pc >= 0xc0000000u) {
            if (!c->array_runs) c->array_runs = calloc(2048, sizeof(Sh2Run));
            c->array_runs[(rows[i].pc & 0xfff) >> 1] = rows[i].run;
            continue;
        }
        Sh2Run **page = &c->runs[(rows[i].pc & 0x07ffffffu) >> 12 | (rows[i].pc >> 29) << 15];
        if (!*page) *page = calloc(2048, sizeof(Sh2Run));
        (*page)[(rows[i].pc & 0xfff) >> 1] = rows[i].run;
    }
}
/* The versions of the addresses that have some, one after the other; the same for every CPU. */
static const Sh2Versions *versions(void)
{
    static Sh2Versions all;
    static const struct { const Sh2Version *item; const unsigned *count; } part[] = {''' + table + '''};
    unsigned total = 0;
    for (unsigned k = 0; k < sizeof part / sizeof *part; ++k) total += *part[k].count;
    if (!total || all.item) return total ? &all : NULL;
    Sh2Version *item = calloc(total, sizeof *item);
    unsigned n = 0;
    for (unsigned at = 0; at < 4096; ++at) {
        all.first[at] = (uint16_t)n;
        for (unsigned k = 0; k < sizeof part / sizeof *part; ++k) for (unsigned i = 0; i < *part[k].count; ++i) if ((part[k].item[i].at & 0xfff) == at) item[n++] = part[k].item[i];
    }
    all.first[4096] = (uint16_t)n;
    all.item = item;
    return &all;
}
void sh2c_install(Sh7604 *c)
{
    if (!c->runs) c->runs = calloc(RUN_PAGES, sizeof *c->runs);
    c->versions = versions();
''' + sets + '}\n', newline='\n')
    return len(runs)
