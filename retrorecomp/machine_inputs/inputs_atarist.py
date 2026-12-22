"""The stamp inputs that Atari ST alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Atari ST (supported since 1.7.5, open as experimental in 1.7.1): its converter modules, the machine session on Hatari (GPL-2.0 engine, patched at
    # build time by atarist_hatari), the libretro API header (MIT, vendored) and its host-kit adapter (host role: in HOST_NATIVE
    # above). The profile module comes from the profile; the computer adapter and the gates it shares come from stamp_groups.
    ('atarist',): (
        'native/atarist_machine/CMakeLists.txt',
        'native/atarist_machine/atarist_player.c',
        'native/atarist_machine/atarist_session.c',
        'native/atarist_machine/atarist_session.h',
        'native/atarist_machine/atarist_snapshot.h',
        'native/atarist_machine/libretro/libretro.h',
        'native/hostkit/adapters/rrhk_atarist.inc',
        'native/hostkit/words/atarist.inc',     # its adapter's own game-menu words (tools/build_languages.word_file)
        'retrorecomp.atarist',
        'retrorecomp.atarist_codegen',
        'retrorecomp.atarist_conversion',
        'retrorecomp.atarist_disk',
        'retrorecomp.atarist_emutos',
        'retrorecomp.atarist_hatari',
        'retrorecomp.atarist_hatari_rollback',
        'retrorecomp.atarist_knowledge',
        'retrorecomp.atarist_notes',
        'retrorecomp.atarist_tos',
    ),
}
