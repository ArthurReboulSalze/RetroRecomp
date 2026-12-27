"""Work RAM decoding in private copies of the pinned Mega Drive runtime.

The 64 KiB RAM is mirrored across $E00000-$FFFFFF. Bus addresses select the
same bytes, but CPU PCs/address registers must retain their original value.
"""
from .core import ConversionError

RAM_START = 0xe00000


# The lines of the pinned interpreter and glue that the Mega Drive's adaptation rewrites with plain replacements (megadrive_codegen.adapt_interpreter
# and adapt_irq_glue, console16), and how often each stands there: a pin that moves one is refused here, before a part of the adaptation (the count
# of the interpreted instructions first) can vanish without a word. They are checked in this module because the generator's file is an input of the
# Super Nintendo and the System 32 too. `(start, end, line, count)`: the text between two marks, or the whole ('').
ANCHORS = {
    'interpreter': (
        ('', '', 'static void cov_mark(uint32_t pc) {', 1),                    # rr16_note_interpreted
        ('', '', '    int cyc = -1;', 1),                                       # rr16_note_rom_fallback, rr16_note_ram_instruction
        ('', '', 'static void interp_account_cycles(const M68KInstr *ins)', 1),
        ('', '', 'interp_account_cycles(&ins);', 5),
        ('', '', 'g_rte_pending = 1;\n            interp_account_cycles(&ins);', 1),
        ('', '', '    g_native_insn_count++;', 2),
        ('', '', '#include "m68k_interp.h"', 1),
        ('', '', 'static int s_illegal_ea = 0;', 1),
        ('', '', '/* A PC is fetchable', 1),
        ('', '', 'static M68kiStatus exec_one(', 1),
        ('', '', 'M68kiStatus st = exec_one(&ins, &next);', 4),
        ('', '', 'm68k_decode(busview(), pc, &ins)', 4),
        ('', '', 'if (pc >= ROM_SIZE)', 1),
        ('', '', 'M68kiStatus m68k_interp_step(void) {', 1),
        ('M68kiStatus m68k_interp_run_handler(', 'M68kiStatus m68k_interp_run_ram_handler(', '    int depth = 0;', 1),
        ('M68kiStatus m68k_interp_run_handler(', 'M68kiStatus m68k_interp_run_ram_handler(', '        interp_account_cycles(&ins);', 1),
        ('M68kiStatus m68k_interp_step(void) {', '/* Run until PC', 'M68KInstr ins;', 1),
        ('M68kiStatus m68k_interp_step(void) {', '/* Run until PC', 'if (!m68k_decode(busview(), pc, &ins))', 1),
    ),
    'glue': (
        ('', '', 'static void own_deliver_vint(GVDP *vdp)\n{', 1),
        ('', '', '} else if (level == 4 && imask < 4) {', 1),
    ),
}


def check_anchors(source: str, kind: str) -> None:
    for start, end, line, count in ANCHORS.get(kind, ()):
        begin = source.find(start)
        stop = source.find(end, begin) if end else len(source)
        if begin < 0 or stop < 0 or source.count(line, begin, stop) != count:
            raise ConversionError(f'Pinned Mega Drive {kind} changed; its adaptation is refused ({line.strip().splitlines()[0][:60]}).')


def runtime_source(source: str, kind: str) -> str:
    check_anchors(source, kind)
    counts = {'bus': 4, 'interpreter': 2, 'glue': 2}
    old = '>= 0xFF0000u'
    if source.count(old) != counts[kind]:
        raise ConversionError(f'Pinned Mega Drive {kind} RAM decoding changed; adaptation refused.')
    source = source.replace(old, '>= 0xE00000u')
    if kind == 'glue':
        # RAM_BASE in the pinned header describes its preferred alias. These
        # six dispatch comparisons must accept every alias instead. Absolute
        # short address sign extension ($FF0000 | word) remains untouched.
        if source.count('RAM_BASE') != 6:
            raise ConversionError('Pinned Mega Drive RAM dispatch changed; adaptation refused.')
        source = source.replace('RAM_BASE', '0xE00000u')
    if kind == 'interpreter':
        # Not a RAM change: the one Mega Drive-only pass over the private interpreter, where the rollback reaches its
        # instruction-local statics (megadrive_rollback.py).
        from .megadrive_rollback import interpreter
        source = interpreter(source)
    return source
