"""The stamp inputs that Capcom CPS-2 alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # What only the CPS-2 adds: its catalogue, its romset reader and the key decryption of its program.
    ('cps2',): (
        'retrorecomp.cps2_knowledge',
    ),
}
