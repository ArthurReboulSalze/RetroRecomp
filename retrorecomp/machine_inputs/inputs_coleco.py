"""The stamp inputs that ColecoVision alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The ColecoVision (experimental, developer only, in development): its converter modules, the cartridge reader, the BIOS check and
    # the conversion. Its profile module comes from the profile; the Z80 chain, the TMS9918A, the SN76489A and the gates from stamp_groups.
    ('coleco',): (
        'native/hostkit/words/coleco.inc',      # its adapter's own game-menu words (tools/build_languages.word_file)
        'native/coleco_machine/coleco_glue.inc',
        'native/coleco_machine/coleco_headless.inc',
        'native/coleco_machine/coleco_machine.c',
        'native/coleco_machine/coleco_machine.h',
        'native/coleco_machine/coleco_native_main.c',
        'native/coleco_machine/coleco_player.c',
        'native/coleco_machine/coleco_reference_main.c',
        'native/coleco_machine/coleco_state_file.inc',
        'retrorecomp.coleco_bios',
        'retrorecomp.coleco_build',
        'retrorecomp.coleco_conversion',
        'retrorecomp.coleco_rom',
        'retrorecomp.coleco_routes',
    ),
}
