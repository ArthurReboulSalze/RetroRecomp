/* The staged core's decoder over the 65,536 words, one line each, for tools/sh2_chain_selftest.py. Test only. */
#include "sh2_recomp/decode.h"
#include <stdio.h>

static const char *name_of(Sh2Opcode opcode)
{
    switch (opcode) {
#define SH2_OPERATION(name, operation) case SH2_OP_##name: return #name;
#include "operation_cases.inc"
#undef SH2_OPERATION
    default: return "UNSUPPORTED";
    }
}

int main(void)
{
    for (unsigned word = 0; word < 65536; ++word) {
        const Sh2Instruction i = sh2_decode((uint16_t)word);
        printf("%s %u %u %d %d %d\n", name_of(i.opcode), i.rn, i.rm, i.immediate, i.displacement, i.delayed);
    }
    return 0;
}
