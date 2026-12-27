"""The stamp inputs that Game Boy alone owns (machine_inputs/__init__.py)."""

INPUTS = {
    # The recorded clang profile of the runtime, one per machine (retrorecomp/gameboy_pgo.py): a new profile moves only its own stamp.
    ('gb',): (
        'native/gb_pgo_dmg.json',
        'native/gb_pgo_dmg.profdata',
    ),
}
