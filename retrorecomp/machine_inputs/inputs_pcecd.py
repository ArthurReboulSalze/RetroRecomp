"""The stamp inputs that PC Engine CD / TurboGrafx-CD alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The PC Engine CD (docs/PC_ENGINE_CD.md): its disc and System Card readers, the CHD reader, its input module and
    # its report writer. The disc reader of the CUE and ISO containers is the PlayStation's (shared below).
    ('pcecd',): (
        'native/pcecd_disc.cpp',
        'native/pcecd_disc.h',
        'native/pcecd_pack.c',
        'native/pcecd_pack.h',
        'retrorecomp.pcecd',
        'retrorecomp.pcecd_card',
        'retrorecomp.pcecd_conversion',
        'retrorecomp.pcecd_disc',
        'retrorecomp.pcecd_routes',
    ),
}
