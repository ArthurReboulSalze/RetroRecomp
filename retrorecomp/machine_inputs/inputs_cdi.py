"""The stamp inputs that Philips CD-i alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The Philips CD-i (experimental, in development, docs/CDI.md): its disc and player ROM readers and its input module. The containers
    # are read by the common readers just below.
    ('cdi',): (
        'retrorecomp.cdi',
        'retrorecomp.cdi_build',
        'retrorecomp.cdi_codegen',
        'retrorecomp.cdi_conversion',
        'retrorecomp.cdi_disc',
        'retrorecomp.cdi_dvc',                  # the Digital Video cartridge, built only into games whose disc holds MPEG
        'retrorecomp.cdi_engine',
        'retrorecomp.cdi_rom',
        'retrorecomp.cdi_static',
        'retrorecomp.cdi_translate',
        'native/hostkit/words/cdi.inc',         # its adapter's own game-menu words (tools/build_languages.word_file)
        'native/cdi_machine/cdi_access.inc',
        'native/cdi_machine/cdi_disc.c',
        'native/cdi_machine/cdi_dvc_absent.c',
        'native/cdi_machine/cdi_dvc_audio_tables.inc',
        'native/cdi_machine/cdi_dvc_idct.inc',
        'native/cdi_machine/cdi_dvc_state.h',
        'native/cdi_machine/cdi_dvc_state.inc',
        'native/cdi_machine/cdi_dvc_state_audio.inc',
        'native/cdi_machine/cdi_dvc_state_video.inc',
        'native/cdi_machine/cdi_game.c',
        'native/cdi_machine/cdi_host.h',
        'native/cdi_machine/cdi_machine.c',
        'native/cdi_machine/cdi_machine.h',
        'native/cdi_machine/cdi_regions.h',
        'native/cdi_machine/cdi_regions.inc',
        'native/cdi_machine/cdi_steps.c',
        'native/cdi_machine/cdi_steps.h',
    ),
}
