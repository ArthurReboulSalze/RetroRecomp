"""The stamp inputs one machine owns alone, a module per machine (docs/STANDARDS.md, rule 5).

`inputs_<machine>.INPUTS` lists the converter modules and the files that enter the stamps of that machine and of no other, as
`stamp_inputs.SHARED_INPUTS` lists the shared ones: {(machine,): (names...)}, or {('machine/unit',): ...} for its stamp units
(stamp_units.py). `stamp_inputs.INPUTS` is the two together. A file that a second machine starts to use moves to the shared table.
Every registered machine has its module, even with nothing of its own: the names come from the registration, nothing is discovered on
disk, and a machine without its module is an error when the converter starts.

Interface modules (stamp_inputs.INTERFACE_MODULES): no stamp hashes them, they say what a stamp covers.
"""
from importlib import import_module

from ..systems import ALL_PROFILES

# The converter's own machines; a profile a test registers has no module.
MACHINES = tuple(profile.id for profile in ALL_PROFILES if type(profile).__module__.startswith('retrorecomp.'))
MODULES = tuple('inputs_' + machine for machine in MACHINES)


def alone(owners) -> str:
    """The machine a group's owners are, whole or stamp units, when it is one alone; '' for a shared group, a family or a named group."""
    if isinstance(owners, str) or any(':' in owner for owner in owners):
        return ''
    machines = {owner.partition('/')[0] for owner in owners}
    return machines.pop() if len(machines) == 1 else ''


def entries() -> dict:
    """The groups of every machine's module; a group that is not the machine's own is an error."""
    found = {}
    for machine, module in zip(MACHINES, MODULES):
        own = import_module(f'{__name__}.{module}').INPUTS
        for owners in own:
            if alone(owners) != machine:
                raise ValueError(f'{module}: {owners!r} is not {machine} alone: list it in stamp_inputs.SHARED_INPUTS')
        found |= own
    return found


def manifest(shared: dict) -> dict:
    """The shared groups and every machine's own. A group of one machine among the shared ones is an error: one of the two would win
    over the other, and its files leave the stamps without a word."""
    for owners in shared:
        if machine := alone(owners):
            raise ValueError(f'stamp_inputs.SHARED_INPUTS: {owners!r} is {machine} alone: list it in machine_inputs/inputs_{machine}.py')
    return {**shared, **entries()}
