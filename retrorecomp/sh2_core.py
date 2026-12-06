"""The SH-2 core the Sega 32X compiles: mstan/sh2-recomp-core (MIT), fetched file by file at a pinned revision, checked by size and
SHA-256, and staged with our anchored edits (licenses/sh2-recomp-core.md).

It gives the decoder, the operations of each instruction, the interpreter and the models of the SH7604's cache and on-chip registers. Its DMA transfers are not
used (`native/sh2_chain/sh2_onchip.c` has ours, with the 16-byte units), nor its two code generators: the native runs are written by
`sh2_chain`. Each edit adds what the pinned revision leaves out or follows the Hitachi SH-1/SH-2 Programming Manual (3 September 1996) and the SH7604 Hardware Manual (revision 4.0):

* the five instructions it does not decode (CMP/STR, ADDV, SUBV, NEGC, TRAPA) and the entry of an exception;
* MAC.W with the S bit: an overflow also sets the lowest bit of MACH (Programming Manual, 6.31). MAC.L is left as it is: the manual
  enables only the lower 48 bits of the accumulator, which is what the core does;
* RTE keeps its first long over a second one that has to wait, as MAC does;
* TAS.B reads around the cache and refuses what is not memory (Hardware Manual, 8.4.4 and table 4.6): a semaphore shared by two CPUs needs it.

An edit whose text moved refuses the source.
"""
from __future__ import annotations

import hashlib
from pathlib import Path

from .conversion_common import replace_counted, write_if_changed

REVISION = '2b2c7f9e3fe54989bad02cefe4d2115bb7b59df9'
SOURCE_URL = f'https://raw.githubusercontent.com/mstan/sh2-recomp-core/{REVISION}/'
# path upstream -> (bytes, SHA-256)
FILES = {
    'LICENSE': (1093, 'f3c52fc52e49c3d0618c115b99927ae880b2e9e9d2a08a06b949b9b4be898894'),
    'LICENSE-SCOPE.md': (1138, '1b248c3b97339ad0ee4de56ea8cc73b123601fb7a1845d87fb89ed5751995630'),
    'include/sh2_recomp/decode.h': (3533, 'c0c2d16af2d18ffc50890ab24760a2b7472cfa73de2837e75a65df0e76c2587f'),
    'src/decode.c': (11160, '2ca87c986d2c876df3ee24bdcd88733f2d026765cf1b9fcce1db08acbb23e425'),
    'src/operation_cases.inc': (10833, '61dd1023b8954fc854e85d7a48d216117d53dceac313cd40ebc87d2d8d66dfbc'),
    'include/sh2_recomp/operations.h': (12418, 'd1e55873ea33f556c338727b0da9ad054ac554f0c291851652069bb0795e2ed8'),
    'include/sh2_recomp/step.h': (2377, 'b9305807ba558cfeccddc8df1745befd8608f7505b97f332437fa9e5e78d2e7a'),
    'src/step.c': (12855, '83e9ce3c86d94e58dd98d4f1ce35f40debe959a958e2a2cd68fdd1af45458919'),
    'include/sh2_recomp/function_operations.h': (3376, 'f757133eafb9ae81018d12e9ddc90e67f589be37d854348a1d3e5e457d6ff785'),
    'include/sh2_recomp/interpreter.h': (471, 'afb99c853ebc280094ef4e33f0b86a8217c94bd9e39bf71621dd15e897e4c75b'),
    'include/sh2_recomp/sh7604_cache.h': (2139, '0d8e446f31a7c067d9166705251a21a8027e392e70daa5cc89d160665cdfaa0d'),
    'include/sh2_recomp/sh7604_system.h': (2438, 'b51fd3f50b701785116944fe27258da32e609293c0bd5ae0f555cea715b05a99'),
    'include/sh2_recomp/sh7604_divu.h': (999, '53006952e275e6408a53bc00d6e5c7b1fc919398b3cd270ab1f6648be218ca54'),
    'include/sh2_recomp/sh7604_frt.h': (907, '2f53860d66e7277062b1b69e2f243c19b090fdbb5ac0dfc26a7877cda19d0023'),
    'include/sh2_recomp/sh7604_bsc.h': (1266, '5f2e0e43d5fa62c21d512c610ad268743ca913fa6221b9079b122f48570e089f'),
    'include/sh2_recomp/sh7604_dmac.h': (1211, '1edc683407ea4a0019c0b9e15934fb215c08d56464464db7a874b6b4d15fe36f'),
    'src/interpreter.c': (1128, '076583398ac74753e977eb5dbaba8b1370c5fa226551669f7ddc190c1f494774'),
    'src/sh7604_cache.c': (5980, '12af1cd00414251c3ec10ef6a57fee8bbe09117351db7abadc1870a848cacc7b'),
    'src/sh7604_divu.c': (5687, '5c362609eedc5c087e97281c3b5cac71f55fff7938cbb3e1d2f711395b1b28fe'),
    'src/sh7604_system.c': (10656, '2ac21d7e57e7783732da71b5de1c114c0d65ca4dfbd2592a0c66b215ebdfaf77'),
    'src/sh7604_frt.c': (4125, 'f3ef6c5cdb2d0e8a15b26e7d99b8033f4f2ee9a3d8a7c418513d044e5d9daa3a'),
    'src/sh7604_bsc.c': (4284, '8f60ac13743a26dfebdce045a4f0b3acb7793a677d8f9117f8d5d0006005fb35'),
    'src/sh7604_dmac.c': (6200, 'd7051320bdeb2eed4018eab837011a286a4f5ff9a50d94fb06a647dd44622097'),
}

# file -> ((text, its replacement), ...), each text once in the pinned file
EDITS = {
    'include/sh2_recomp/decode.h': (
        ('    SH2_OP_SLEEP\n',
         '    SH2_OP_SLEEP,\n'
         '    SH2_OP_CMP_STR,\n'
         '    SH2_OP_ADDV,\n'
         '    SH2_OP_SUBV,\n'
         '    SH2_OP_NEGC,\n'
         '    SH2_OP_TRAPA\n'),
    ),
    'src/decode.c': (
        ('    {0xFF00, 0x8800, SH2_OP_CMP_EQ_IMM, IMM8_SIGNED, false}\n',
         '    {0xFF00, 0x8800, SH2_OP_CMP_EQ_IMM, IMM8_SIGNED, false},\n'
         '    {0xF00F, 0x200C, SH2_OP_CMP_STR,    RM_RN, false},\n'
         '    {0xF00F, 0x300F, SH2_OP_ADDV,       RM_RN, false},\n'
         '    {0xF00F, 0x300B, SH2_OP_SUBV,       RM_RN, false},\n'
         '    {0xF00F, 0x600A, SH2_OP_NEGC,       RM_RN, false},\n'
         '    {0xFF00, 0xC300, SH2_OP_TRAPA,      IMM8_UNSIGNED, false}\n'),
    ),
    'src/operation_cases.inc': (
        ('SH2_OPERATION(SUB_REG,',
         'SH2_OPERATION(CMP_STR, sh2_op_t(context, sh2_equal_byte(state->r[rn], state->r[rm])))\n'
         'SH2_OPERATION(ADDV, sh2_op_addv(context, rn, rm))\n'
         'SH2_OPERATION(SUBV, sh2_op_subv(context, rn, rm))\n'
         'SH2_OPERATION(NEGC, sh2_op_negc(context, rn, rm))\n'
         'SH2_OPERATION(TRAPA, sh2_op_trapa(context, (uint8_t)immediate))\n'
         'SH2_OPERATION(SUB_REG,'),
    ),
    'include/sh2_recomp/operations.h': (
        ('static inline Sh2StepResult sh2_op_addc(',
         '/* Written from the SH-1/SH-2 software manual: the forms the pinned decoder leaves out. */\n'
         'static inline bool sh2_equal_byte(uint32_t left, uint32_t right)\n'
         '{\n'
         '    const uint32_t x = left ^ right;\n'
         '    return !(x & 0xff000000u) || !(x & 0xff0000u) || !(x & 0xff00u) || !(x & 0xffu);\n'
         '}\n'
         '\n'
         'static inline bool sh2_add_overflow(uint32_t *destination, uint32_t operand)\n'
         '{\n'
         '    const uint32_t left = *destination, sum = left + operand;\n'
         '    *destination = sum;\n'
         '    return ((~(left ^ operand) & (left ^ sum)) >> 31) != 0;\n'
         '}\n'
         '\n'
         'static inline bool sh2_subtract_overflow(uint32_t *destination, uint32_t operand)\n'
         '{\n'
         '    const uint32_t left = *destination, difference = left - operand;\n'
         '    *destination = difference;\n'
         '    return (((left ^ operand) & (left ^ difference)) >> 31) != 0;\n'
         '}\n'
         '\n'
         'static inline bool sh2_negate_with_borrow(uint32_t *destination, uint32_t operand, bool borrow)\n'
         '{\n'
         '    const uint64_t value = (uint64_t)operand + borrow;\n'
         '    *destination = (uint32_t)(0u - value);\n'
         '    return value != 0;\n'
         '}\n'
         '\n'
         'static inline Sh2StepResult sh2_op_addv(Sh2Context *context, unsigned rn, unsigned rm)\n'
         '{\n'
         '    return sh2_op_t(context, sh2_add_overflow(&context->state.r[rn], context->state.r[rm]));\n'
         '}\n'
         '\n'
         'static inline Sh2StepResult sh2_op_subv(Sh2Context *context, unsigned rn, unsigned rm)\n'
         '{\n'
         '    return sh2_op_t(context, sh2_subtract_overflow(&context->state.r[rn], context->state.r[rm]));\n'
         '}\n'
         '\n'
         'static inline Sh2StepResult sh2_op_negc(Sh2Context *context, unsigned rn, unsigned rm)\n'
         '{\n'
         '    Sh2State *state = &context->state;\n'
         '    return sh2_op_t(context, sh2_negate_with_borrow(&state->r[rn], state->r[rm], state->sr & SH2_SR_T));\n'
         '}\n'
         '\n'
         'Sh2StepResult sh2_op_trapa(Sh2Context *context, uint8_t vector);\n'
         '\n'
         'static inline Sh2StepResult sh2_op_addc('),
        ('        if (sum > INT32_MAX)\n'
         '            sum = INT32_MAX;\n'
         '        else if (sum < INT32_MIN)\n'
         '            sum = INT32_MIN;\n'
         '        *macl = (uint32_t)sum;\n',
         '        /* Programming Manual, MAC.W: an overflow with S set also sets the lowest bit of MACH. */\n'
         '        if (sum > INT32_MAX) {\n'
         '            sum = INT32_MAX;\n'
         '            *mach |= 1;\n'
         '        } else if (sum < INT32_MIN) {\n'
         '            sum = INT32_MIN;\n'
         '            *mach |= 1;\n'
         '        }\n'
         '        *macl = (uint32_t)sum;\n'),
    ),
    'include/sh2_recomp/step.h': (
        ('    uint8_t byte_write_value; /* Original byte saved for the pending write. */\n',
         '    uint8_t byte_write_value; /* Original byte saved for the pending write. */\n'
         '    /* A staged exception entry (TRAPA, illegal, address error): 0 none, 1 SR, 2 PC, 3 vector. */\n'
         '    uint8_t exception_stage, exception_vector;\n'
         '    uint32_t exception_pc;\n'),
        ('Sh2StepResult sh2_fetch16(Sh2Context *context, uint16_t *word);',
         'Sh2StepResult sh2_exception(Sh2Context *context, uint8_t vector, uint32_t saved_pc);\n'
         'Sh2StepResult sh2_fetch16(Sh2Context *context, uint16_t *word);'),
    ),
    'src/step.c': (
        ('Sh2StepResult sh2_op_rte(Sh2Context *context)\n',
         '/* Exception entry: SR then PC pushed, PC from the vector, SR unchanged (software manual, exception processing). Staged like\n'
         '   the interrupt entry, so that a waiting access is retried alone. */\n'
         'Sh2StepResult sh2_exception(Sh2Context *context, uint8_t vector, uint32_t saved_pc)\n'
         '{\n'
         '    Sh2State *state = &context->state;\n'
         '    if (!context->exception_stage) {\n'
         '        context->exception_stage = 1;\n'
         '        context->exception_vector = vector;\n'
         '        context->exception_pc = saved_pc;\n'
         '    }\n'
         '    while (context->exception_stage <= 2) {\n'
         '        const uint32_t stack = state->r[15] - 4;\n'
         '        const Sh2StepResult result = write_data(context, stack, 4, context->exception_stage == 1 ? state->sr\n'
         '                                                                                                : context->exception_pc);\n'
         '        if (result != SH2_STEP_OK)\n'
         '            return result;\n'
         '        state->r[15] = stack;\n'
         '        ++context->exception_stage;\n'
         '    }\n'
         '    uint32_t target;\n'
         '    const Sh2StepResult result = read_data(context, state->vbr + 4u * context->exception_vector, 4, &target);\n'
         '    if (result != SH2_STEP_OK)\n'
         '        return result;\n'
         '    context->exception_stage = 0;\n'
         '    state->pc = target;\n'
         '    state->delay_pending = false;\n'
         '    state->delay_target = 0;\n'
         '    state->irq_inhibit = false;\n'
         '    state->cycles += 8;\n'
         '    return SH2_STEP_OK;\n'
         '}\n'
         '\n'
         'Sh2StepResult sh2_op_trapa(Sh2Context *context, uint8_t vector)\n'
         '{\n'
         '    if (context->state.delay_pending)\n'
         '        return SH2_STEP_SLOT_ILLEGAL;\n'
         '    return sh2_exception(context, vector, context->state.pc + 2);\n'
         '}\n'
         '\n'
         'Sh2StepResult sh2_op_rte(Sh2Context *context)\n'),
        ('        const Sh2StepResult result = read_data(context, address, 1, &input);\n',
         '        /* Hardware Manual, 8.4.4 and table 4.6: TAS.B reads around the cache, and only memory. */\n'
         '        if (test_and_set && address >> 30)\n'
         '            return SH2_STEP_ADDRESS_ERROR;\n'
         '        const Sh2StepResult result = read_data(context, test_and_set ? address | 0x20000000u : address, 1, &input);\n'),
        ('    context->interrupt_stage = 0;\n'
         '    context->mac_opcode = 0;\n',
         '    context->interrupt_stage = 0;\n'
         '    context->exception_stage = 0;\n'
         '    context->mac_opcode = 0;\n'),
        ('    result = read_data(context, state->r[15] + 4, 4, &sr);\n'
         '    if (result != SH2_STEP_OK)\n'
         '        return result;\n'
         '    state->r[15] += 8;\n'
         '    state->sr = sr & SH2_SR_BITS;',
         '    result = read_data(context, state->r[15] + 4, 4, &sr);\n'
         '    if (result == SH2_STEP_WAIT) {\n'
         '        context->mac_pc = state->pc;\n'
         '        context->mac_opcode = 0x002b;\n'
         '        context->mac_first_operand = target;\n'
         '    }\n'
         '    if (result != SH2_STEP_OK)\n'
         '        return result;\n'
         '    context->mac_opcode = 0;\n'
         '    state->r[15] += 8;\n'
         '    state->sr = sr & SH2_SR_BITS;'),
        ('    Sh2StepResult result = read_data(context, state->r[15], 4, &target);\n'
         '    if (result != SH2_STEP_OK)\n'
         '        return result;\n'
         '    result = read_data(',
         '    Sh2StepResult result = SH2_STEP_OK;\n'
         '    if (context->mac_opcode == 0x002b && context->mac_pc == state->pc)\n'
         '        target = context->mac_first_operand;\n'
         '    else\n'
         '        result = read_data(context, state->r[15], 4, &target);\n'
         '    if (result != SH2_STEP_OK)\n'
         '        return result;\n'
         '    result = read_data('),
    ),
}


def directory() -> Path:
    from .paths import ROOT
    return ROOT / '.deps' / f'sh2-recomp-core-{REVISION[:12]}'


def _good(path: Path, size: int, digest: str) -> bool:
    try:
        return path.stat().st_size == size and hashlib.sha256(path.read_bytes()).hexdigest() == digest
    except OSError:
        return False


def present() -> bool:
    return all(_good(directory() / name, size, digest) for name, (size, digest) in FILES.items())


def fetch(emit=print) -> Path:
    """The folder holding the pinned files under their upstream paths, fetched and checked on first use (conversions wait on one lock)."""
    from .library import entry_lock
    folder = directory()
    with entry_lock(folder, timeout=900):
        missing = [name for name, (size, digest) in FILES.items() if not _good(folder / name, size, digest)]
        if missing:
            from .updater import download_pinned
            emit('Sega 32X: fetching the SH-2 core (mstan/sh2-recomp-core, MIT) at its pinned revision.')
            for name in missing:
                size, digest = FILES[name]
                target = folder / name
                target.parent.mkdir(parents=True, exist_ok=True)
                partial = target.with_name(target.name + '.partial')
                partial.unlink(missing_ok=True)
                download_pinned(SOURCE_URL + name, partial, size, digest, size, f'{name}: not the pinned SH-2 core.')
                partial.replace(target)
    return folder


def adapted(name: str, text: str) -> str:
    """One staged file of the core with its anchored edits."""
    for old, new in EDITS.get(name, ()):
        text = replace_counted(text, old, new, count=1, error=lambda old: ValueError(f'The pinned SH-2 core changed ({name}): {old[:80]!r}'))
    return text


def stage(target: Path, emit=print) -> list[Path]:
    """Writes the adapted core below `target` (include/ and src/) and returns its C sources; unchanged files are not rewritten."""
    folder, sources = fetch(emit), []
    for name in FILES:
        if not name.startswith(('include/', 'src/')):
            continue
        path = target / name
        path.parent.mkdir(parents=True, exist_ok=True)
        write_if_changed(path, adapted(name, (folder / name).read_text(encoding='utf-8')).encode())
        if name.endswith('.c'):
            sources.append(path)
    return sources
