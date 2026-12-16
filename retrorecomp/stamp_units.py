"""Stamp units inside a machine (stamps after 1.15.0, P1): which units a machine has, and which unit each of its sets is.

An interface module: no stamp hashes it (stamp_inputs.INTERFACE_MODULES). The units are declared here and nowhere in the
machine's profile module, which is a code input of every unit of the machine: a board declared there would move every
unit's stamp (the second review's F1, 7 December 2026). Declaring a unit, or a set's unit, moves no other unit: each game's
request holds the stamps of its own unit, so a set given another unit is converted again, and it alone.

A file owned by 'machine/unit' in stamp_inputs.INPUTS is in that unit's stamps only (stamp_inputs.unit_owner); one owned by
the machine is in every unit's. A machine with units has no whole-machine stamp (compilation_inputs refuses one).

`UNITS`: {machine: (the field of a set's catalogue row that names its board, {that field's value: unit})}. A machine listed
here reads a catalogue (catalogue_record); a set whose value is not mapped has no unit and its request is refused.
A machine may instead be cut by its cores (retrorecomp/machine_cores.py): its primary core is the whole machine (unit ''),
each other core a unit of its own, chosen by the request's core and not by the set. Never both on one machine.
`BUILDS`: {machine: 'module:function'}, the function giving, for one unit, the native files its build stages or compiles
(manifest paths); tests/test_stamp_isolation.py checks that a unit's stamp covers them and that a unit's own files are used
by its build. Konami is cut at its model files (docs/KONAMI.md, section 8); System 16/18 (16A, 16B and System 18) may follow, by its
specialist with its build: docs/UPGRADES.md, « Arcade families: stamp units inside a machine ».
"""

UNITS: dict[str, tuple[str, dict[str, str]]] = {
    # The boards the converter refuses have a unit too, so that their sets are refused with the catalogue's reason. One that is modelled later in files of its own
    # takes a unit of its own here: its sets move, and they alone.
    'konami': ('board', {'mia': 'base', 'tmnt': 'base', 'cuebrick': 'base', 'tmntucbl': 'base',
                         'punkshot': 'tmnt2', 'lgtnfght': 'tmnt2', 'blswhstl': 'tmnt2', 'ssriders': 'tmnt2', 'tmnt2': 'tmnt2', 'thndrx2': 'tmnt2',
                         'sunsetbl': 'tmnt2', 'glfgreat': 'tmnt2', 'prmrsocr': 'tmnt2',
                         'xmen': 'xmen', 'xmen6p': 'xmen', 'xmenabl': 'xmen', 'rng': 'rungun', 'rng_dual': 'rungun'}),
}
BUILDS: dict[str, str] = {'konami': 'retrorecomp.konami_machine:unit_files'}


def units(system: str) -> tuple:
    """The stamp units of one machine; () for a machine that is one unit. A machine of several cores (machine_cores.py) has
    '' first, its primary core, which is the whole machine as before it declared cores, then one unit per other core."""
    entry = UNITS.get(system)
    if entry:
        return tuple(sorted(set(entry[1].values())))
    from .machine_cores import cores
    declared = cores(system)
    return ('',) + tuple(core.id for core in declared[1:]) if len(declared) > 1 else ()


def _row(system: str, set_name: str) -> dict:
    """The catalogue row of one set of a machine that reads a catalogue."""
    from .catalogue_record import module_for
    from .systems import get_profile
    return module_for(get_profile(system).catalogues.local_catalogue).by_set()[set_name]


def unit_of(system: str, named) -> str:
    """The unit of the set a request names (`named`: its `catalogue` value, the {'set', 'record'} catalogue_record writes);
    '' for a machine without units. Refused (ValueError) for a file that is none of the machine's sets, or a set whose board
    has no unit."""
    entry = UNITS.get(system)
    if not entry:
        return ''
    set_name = named.get('set') if isinstance(named, dict) else None
    if not set_name:
        raise ValueError(f'{system}: this file is none of its sets, so it has no stamp unit')
    field, mapping = entry
    value = _row(system, set_name).get(field)
    if value not in mapping:
        raise ValueError(f'{system}: set {set_name} ({field} {value}) has no stamp unit (retrorecomp/stamp_units.py)')
    return mapping[value]
