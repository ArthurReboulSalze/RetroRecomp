"""The stamp inputs that Nintendo 64 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Nintendo 64 (experimental): its converter modules, the machine on Mupen64Plus-Next (GPL-2.0-or-later core, MIT ParaLLEl,
    # adapted at build time by n64_core), our MIT glue in place of the unmarked upstream files, the VR4300 hooks, the session and
    # the player, and its host-kit adapter (host role: in HOST_NATIVE above).
    ('n64',): (
        'native/hostkit/adapters/rrhk_n64.inc',
        'native/hostkit/words/n64.inc',         # its adapter's own game-menu words (tools/build_languages.word_file)
        'native/n64_machine/CMakeLists.txt',
        'native/n64_machine/glue/GLideN64_libretro.h',
        'native/n64_machine/glue/libretro_memory.h',
        'native/n64_machine/glue/libretro_private.h',
        'native/n64_machine/glue/osal_export.h',
        'native/n64_machine/glue/parallel.h',
        'native/n64_machine/glue/parallel_glue.cpp',
        'native/n64_machine/n64_cpu.c',
        'native/n64_machine/n64_cpu.h',
        'native/n64_machine/n64_player.c',
        'native/n64_machine/n64_session.cpp',
        'native/n64_machine/n64_session.h',
        'native/n64_machine/n64_stubs.c',
        'retrorecomp.n64',
        'retrorecomp.n64_conversion',
        'retrorecomp.n64_core',
        'retrorecomp.n64_native',
    ),
}
