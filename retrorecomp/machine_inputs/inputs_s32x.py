"""The stamp inputs that Sega 32X alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Sega 32X (docs/SEGA_32X.md): its cartridge reader and the
    # SH-2 chain (the pinned core, the generator of native runs, the runtime), which knows no machine, the adapter's board and its join
    # to the staged Mega Drive. Nothing is offered yet.
    ('s32x',): (
        'native/s32x_machine/s32x_board.c',
        'native/s32x_machine/s32x_board.h',
        'native/s32x_machine/s32x_md.c',
        'native/s32x_machine/s32x_md.h',
        'native/s32x_machine/s32x_wait68.inc',
        'native/sh2_chain/sh2_native_ops.h',
        'native/sh2_chain/sh2_onchip.c',
        'native/sh2_chain/sh2_runtime.c',
        'native/sh2_chain/sh2_runtime.h',
        'retrorecomp.s32x',
        'retrorecomp.s32x_board',
        'retrorecomp.s32x_build',
        'retrorecomp.s32x_conversion',
        'retrorecomp.s32x_patch',
        'retrorecomp.s32x_sh2',
        'retrorecomp.sh2_chain',
        'retrorecomp.sh2_core',
        'retrorecomp.sh2_decode',
    ),
}
