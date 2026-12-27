"""The stamp inputs that Commodore 64 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Commodore 64: its converter modules, the machine session and player on VirtualC64's core (staged and adapted by
    # c64_core from its own file list) and its host-kit adapter (host role, from the profile).
    ('c64',): (
        'native/hostkit/words/c64.inc',         # its adapter's own game-menu words (tools/build_languages.word_file)
        'native/c64_machine/CMakeLists.txt',
        'native/c64_machine/c64_player.c',
        'native/c64_machine/c64_session.cpp',
        'native/c64_machine/c64_session.h',
        'native/c64_machine/c64_start.h',
        'native/c64_machine/core/CMakeLists.txt',
        'native/c64_machine/core/core_files.txt',
        'native/c64_machine/core/folders.cmake',
        'native/c64_machine/core/stubs/RemoteManager.h',
        'native/c64_machine/core/stubs/RetroShell.h',
        'retrorecomp.c64_build',
        'retrorecomp.c64_conversion',
        'retrorecomp.c64_core',
        'retrorecomp.c64_cpu_forms',
        'retrorecomp.c64_drive_forms',
        'retrorecomp.c64_shapes',
        'retrorecomp.c64_disk',
        'retrorecomp.c64_firmware',
        'retrorecomp.c64_routes',
    ),
}
