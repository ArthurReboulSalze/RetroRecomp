"""The stamp inputs that Adventure (ScummVM) alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The PC Engine (experimental, docs/PC_ENGINE.md): its reader, its report writer and the engine's notices.
    # Adventure (ScummVM): the GPL patch of the runtime and its notices are the game side of its exes (the runtime is the
    # machine, like native/x68000_machine); scummvm_build decides the runtime (build role, BUILD_MODULES).
    ('scummvm',): (
        'native/scummvm/LICENSE',
        'native/scummvm/README.md',
        'native/scummvm/patches/0001-retrorecomp-pack-launch-nodialog.patch',
        'native/scummvm/patches/0002-retrorecomp-options-page.patch', 'native/scummvm/patches/0003-retrorecomp-theme-colours.patch',
        'native/scummvm/patches/0004-retrorecomp-crt-looks.patch', 'native/scummvm/patches/0005-retrorecomp-game-profiles.patch',
                       'native/scummvm/patches/0006-retrorecomp-screen-effect-row.patch', 'native/scummvm/patches/0007-retrorecomp-crt-light.patch', 'native/scummvm/patches/0008-retrorecomp-settings-switch-row.patch', 'native/scummvm/patches/0009-retrorecomp-f3-looks.patch', 'native/scummvm/patches/0010-retrorecomp-style-order.patch', 'native/scummvm/patches/0011-retrorecomp-utf8-code-page.patch',
        'native/scummvm/libmad/md_size.diff', 'native/scummvm/libmad/length-check.patch',
        # (The CRT looks of patch 0004 are the host kit's own sources, put beside the patched ScummVM at build time
        # (scummvm_build.KIT_FILES): scanlines.h, scanline_sdl.h, rrhk_crts.inc and rrhk_crt_shader.inc are inputs of every machine.)
        'retrorecomp.scummvm_build',
        'retrorecomp.scummvm_disc',
        'retrorecomp.scummvm_export',
    ),
}
