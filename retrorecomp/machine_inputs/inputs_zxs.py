"""The stamp inputs that ZX Spectrum alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The ZX Spectrum (in development, stage 2): its converter modules (the snapshot reader, the ROM pin, the build, the routes, the
    # conversion), the machine (ULA, beeper, paging: our own C), the glue of the banked Z80 chain, the headless route, the player,
    # the native and reference runners the conversion builds to learn and compare, and the host-kit adapter (host role: in
    # HOST_NATIVE above, from the profile's host_adapter). The profile module comes from the profile, the ROMs' notice from its
    # notice_files; the Z80 chain, the AY-3-8910 and the computer adapter come from stamp_groups.
    ('zxs',): (
        'native/hostkit/adapters/rrhk_zxs.inc',
        'native/zxs_machine/zxs_cpu_start.inc',
        'native/zxs_machine/zxs_glue.inc',
        'native/zxs_machine/zxs_headless.inc',
        'native/zxs_machine/zxs_machine.c',
        'native/zxs_machine/zxs_machine.h',
        'native/zxs_machine/zxs_native_main.c',
        'native/zxs_machine/zxs_player.c',
        'native/zxs_machine/zxs_reference_main.c',
        'native/zxs_machine/zxs_tape.inc',
        'retrorecomp.zxs_build',
        'retrorecomp.zxs_conversion',
        'retrorecomp.zxs_roms',
        'retrorecomp.zxs_routes',
        'retrorecomp.zxs_snapshot',
        'retrorecomp.zxs_starts',
        'retrorecomp.zxs_tape',
        'retrorecomp.zxs_tzx',
    ),
}
