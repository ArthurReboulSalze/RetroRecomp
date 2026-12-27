"""compare.py [--corrupt <field>] <name...>: the witnesses of the two processors, field by field. Only the program file itself may differ (and,
on the PC Engine, the state's header, which names the processor). --corrupt changes one character of a field in the ARM64 copy: the
comparison must then say DIFFERENT, which shows that it sees one. Exit 1 when a field differs. TREE names another ARM64 tree than arm."""
import json
import os
import sys
from pathlib import Path

WORK, ARM = Path(os.environ['RR_ARM64_WORK']), os.environ.get('TREE', 'arm')


def flat(value, at=''):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from flat(inner, f'{at}/{key}')
    elif isinstance(value, list):
        for index, inner in enumerate(value):
            yield from flat(inner, f'{at}/{index}')
    else:
        yield at, value


def left_out(first, second):
    """The fields that name the program or the computer, by kind of witness."""
    if 'routes' not in first:
        return ('/elf', '/report')
    if first['system'] not in ('gb', 'gbc', 'nes', 'pce'):
        return ('/elf', '/cross_state', '/states/name')
    out = ('/elf', '/states/cross', '/converted_here') + (('/states/file',) if first['system'] == 'pce' else ())
    receipt = 'cycle/raw/generation.json'                                      # the NES translator's receipt: the digests of its own program and of its printed text
    if first['files'].get(receipt) != second['files'].get(receipt):
        print("  left out: the translator's receipt, which names its own program file")
        out += ('/files/' + receipt,)
    return out


def load(tree, name):
    found = json.loads((WORK / f'work-{tree}/witness/{name}.json').read_text())
    if found.get('system') in ('gb', 'gbc'):                                   # the interpreter in lockstep is its own step, of the same length on both
        for route in found['routes'].values():
            route['reference'] = {}
        lockstep = WORK / f'work-{tree}/witness/{name}-lockstep.json'
        found['lockstep'] = json.loads(lockstep.read_text()) if lockstep.is_file() else 'not run'
    return found


def describe(name, first, second):
    if 'routes' not in first:
        print(f"{name}: {first['frames']} frames, {first['delivered']['share']}; {second['hooked']['bench']}")
        return
    for route, run in first['routes'].items():
        pictures, sound = (value if isinstance(value, str) else value[0] for value in (run['pictures'], run['sound']))
        equal = run.get('rows_equal_reference', run.get('reference_rows_equal'))
        print(f"{name} {route}: {run['row_count']} frames, {run['distinct_pictures']} distinct pictures, {run['audible_frames']} with sound; "
              f"pictures {pictures[:16]}, sound {sound[:16]}; the interpreter's rows equal: {equal}")
    for counter in first.get('counters', ()):
        print(name, counter['name'], {key: counter[key] for key in ('native_steps', 'guarded_steps', 'interpreted_steps')})
    print(f"{name}: the x86-64 state on ARM64: {second['states'].get('cross', second.get('cross_state'))}")


def main(names):
    corrupt, total = None, 0
    if names[:1] == ['--corrupt']:
        corrupt, names = names[1], names[2:]
    for name in names:
        first, second = load('x64', name), load(ARM, name)
        out = left_out(first, second)
        ours, theirs = ({key: value for key, value in flat(found) if not key.startswith(out)} for found in (first, second))
        if corrupt:
            key = next(key for key, value in theirs.items() if corrupt in key and isinstance(value, str) and len(value) > 8)
            theirs[key] = theirs[key][:-1] + ('0' if theirs[key][-1] != '0' else '1')
            print('  one character changed in', key)
        bad = [key for key in sorted({*ours, *theirs}) if ours.get(key) != theirs.get(key)]
        total += len(bad)
        for key in bad[:25]:
            print('  DIFFERENT', key, str(ours.get(key))[:110], '|', str(theirs.get(key))[:110])
        describe(name, first, second)
        print(f"{name}: {'DIFFERENT' if bad else 'SAME'} ({len(ours)} fields, {len(bad)} differ); ARM64 program machine {second['elf']['machine']}")
    print(f'WITNESS-DIFFERENT {total}' if total else 'WITNESS-SAME')
    return 1 if total else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
