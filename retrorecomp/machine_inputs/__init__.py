"""The stamp inputs one machine owns alone, a module per machine (docs/STANDARDS.md, rule 5).

`inputs_<machine>.INPUTS` lists the converter modules and the files that enter the stamps of that machine and of no other, as
`stamp_inputs.SHARED_INPUTS` lists the shared ones: {(machine,): (names...)}, or {('machine/unit',): ...} for its stamp units
(stamp_units.py). `stamp_inputs.INPUTS` is the two together. A file that a second machine starts to use moves to the shared table.
Every registered machine has its module and its place in MACHINES, even with nothing of its own: nothing is discovered on disk, and
one that is missing is an error.

Interface modules (stamp_inputs.INTERFACE_MODULES): no stamp hashes them, they say what a stamp covers.
"""
from importlib import import_module

MACHINES = (
    'sms', 'gg', 'gb', 'nes', 'md', 'snes', 'ng', 'x68', 'cps1', 'cps2', 'pce', 'gba', 'amiga', 'a1200', 'atarist',
    'n64', 'scummvm', 'psx', 'msx', 'msx2', 'msx2plus', 'zxs', 'pcecd', 'sg1000', 'gbc', 'coleco', 'cpc', 'konami',
    'cdi', 'sys16', 'sys18', 'sys32', 'megacd', 's32x', 'xboard', 'yboard', 'sys24', 'gx400', 'saturn', 'c64',
)
MODULES = tuple('inputs_' + machine for machine in MACHINES)


def entries() -> dict:
    """The groups of every machine's module; a group that is not the machine's own is an error."""
    found = {}
    for machine, module in zip(MACHINES, MODULES):
        own = import_module(f'{__name__}.{module}').INPUTS
        for owners in own:
            if not owners or {owner.partition('/')[0] for owner in owners} != {machine}:
                raise ValueError(f'{module}: {owners!r} is not {machine} alone: list it in stamp_inputs.SHARED_INPUTS')
        found |= own
    return found
