#!/usr/bin/env python3
"""Write docs/TEST_ROMS.md and the test-ROM block of each machine page from docs/data/test_rom_results.json.

The data file is the one source of the scores of Retro-Recomp and of other emulators on recognised test ROMs (format 1, below).
This tool writes, between two markers,

* in docs/TEST_ROMS.md (scope ``all``): one table of every supported machine, one row per test ROM measured (« no row yet » for a
  machine that has none), then a section per measured machine with the test ROM, its method, the full table and the credit of the
  engine Retro-Recomp's rows come from;
* in a machine page (scope: the machine id, e.g. ``nes``): the full table of each test ROM of that machine. The page of a machine is
  the one of the « | Console | Page | » table of docs/QUALIFICATION.md, read through tools/qualification_gauges.py.

    <!-- test-rom-results:begin nes (written by tools/test_rom_results.py from docs/data/test_rom_results.json: edit the data, not this block) -->
    <!-- test-rom-results:end nes -->

A machine with rows needs these two markers in its page (the tool never places them); markers for a machine without rows are an error.
The tables give measured numbers only, each with its version and date, and « not measured yet » for a cell that was not measured. A
score counts how many of one test ROM's checks a program passes: it speaks of the CPU and the chips only, not of gameplay, physical
latency or the share of native code, and it is not a ranking.

Format 2 of the data file (5 December 2026: the frame cost gives its method, spread and PC): ``{"format": 2, "test_roms": {id: test ROM},
"results": [row]}``.

* test ROM: ``machine`` (a profile id), ``name``, ``url``, ``author``, ``licence``, ``version``, ``checks`` (how many it scores),
  ``measures``, ``method``; optional ``sha256``, ``detail`` (a link from docs/ to the machine page's full method) and ``credit``
  (one Markdown sentence on the engine behind Retro-Recomp's rows), ``frame_cost_reading`` (a few plain sentences on what the
  frame costs say, printed under the table).
* row: ``test_rom``, ``program`` (its name in the tables), ``short`` (its name in the summary), ``kind`` (``native`` or
  ``interpreter`` for Retro-Recomp's converted game, ``emulator`` for another program), ``version``, ``how``, ``score``, ``date``
  (YYYY-MM-DD), ``frame_cost``; optional ``note`` (a few words after the score, e.g. « 3 skipped »). Rows are added at the end: the summary shows the last row of
  each kind, or of each emulator.

* ``frame_cost``: null (not measured yet), ``{"not_timed": "why"}`` (a program that cannot be timed this way), or a measure on a
  quiet PC: ``cpu``, ``system``, ``date``, at least one of ``paced`` (``median_ms``, ``p99_ms``, ``low_ms``, ``high_ms``, ``runs``:
  the cost of each frame at the console's pace, the median and p99 of each run, then the median of the runs and their lowest and
  highest median) and ``net`` (``mean_ms``, ``low_ms``, ``high_ms``, ``runs``: the mean of an unthrottled run, start-up taken out),
  and optional ``options`` (the core options pinned for it, one text). The method is the one of docs/TEST_ROMS.md.

    python -B tools/test_rom_results.py --check    # exit 1 when a page differs from the data file, or the data file is wrong
    python -B tools/test_rom_results.py --write    # rewrite the blocks between the markers
"""
from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
DOCS = REPO / 'docs'
DATA = DOCS / 'data' / 'test_rom_results.json'
PAGE = DOCS / 'TEST_ROMS.md'
FORMAT = 2
ALL = 'all'
BEGIN = ('<!-- test-rom-results:begin {scope} (written by tools/test_rom_results.py from docs/data/test_rom_results.json: '
         'edit the data, not this block) -->')
END = '<!-- test-rom-results:end {scope} -->'
MARKER = re.compile(r'<!-- test-rom-results:begin (\S+) ')
KINDS = ('native', 'interpreter', 'emulator')
NOT_MEASURED = 'not measured yet'
NO_ROW = 'no row yet'
ROM_KEYS = ('machine', 'name', 'url', 'author', 'licence', 'version', 'checks', 'measures', 'method')
ROM_OPTIONAL = ('sha256', 'detail', 'credit', 'frame_cost_reading')
ROW_KEYS = ('test_rom', 'program', 'short', 'kind', 'version', 'how', 'score', 'date', 'frame_cost')
ROW_OPTIONAL = ('note',)
MONTHS = ('January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December')

sys.path.insert(0, str(REPO / 'tools'))
sys.path.insert(0, str(REPO))


class DataError(ValueError):
    """The data file is not a valid format-2 file, or a page's markers do not match it."""


def registry() -> dict[str, tuple[str, str, bool]]:
    """{machine id: (name, status, emulated)} from the profile registry."""
    from retrorecomp.systems import ALL_PROFILES
    return {profile.id: (profile.name, profile.status, bool(getattr(profile, 'emulated', ''))) for profile in ALL_PROFILES}


def machine_pages() -> dict[str, str]:
    """{machine id: file name of its page under docs/}, from the table below the matrix of docs/QUALIFICATION.md."""
    import qualification_gauges
    return qualification_gauges.read_pages(qualification_gauges.PAGE.read_text(encoding='utf-8'))


def anchor(title: str) -> str:
    """GitHub's anchor of a heading, as tools/check_doc_links.py computes it."""
    import check_doc_links
    return next(iter(check_doc_links.anchors(f'## {title}')))


def _date(value, where: str) -> datetime.date:
    try:
        return datetime.date.fromisoformat(value)
    except (TypeError, ValueError):
        raise DataError(f'{where}: the date {value!r} is not YYYY-MM-DD') from None


def _keys(entry, required: tuple, optional: tuple, where: str) -> None:
    if not isinstance(entry, dict):
        raise DataError(f'{where}: an object is expected')
    missing = [key for key in required if key not in entry]
    unknown = sorted(set(entry) - set(required) - set(optional))
    if missing or unknown:
        raise DataError(f'{where}: ' + '; '.join(filter(None, (missing and f"missing {', '.join(missing)}",
                                                               unknown and f"unknown {', '.join(unknown)}"))))


def validate(data, machines: dict) -> dict:
    """The data, checked against format 2 and the registry; DataError on the first fault."""
    if not isinstance(data, dict) or data.get('format') != FORMAT:
        raise DataError(f"format {data.get('format') if isinstance(data, dict) else None!r}: this tool reads format {FORMAT} only")
    _keys(data, ('format', 'test_roms', 'results'), ('about',), 'the file')
    if not isinstance(data['test_roms'], dict) or not isinstance(data['results'], list):
        raise DataError('the file: test_roms must be an object and results a list')
    for rom_id, rom in data['test_roms'].items():
        _keys(rom, ROM_KEYS, ROM_OPTIONAL, f'test ROM {rom_id}')
        if rom['machine'] not in machines:
            raise DataError(f"test ROM {rom_id}: {rom['machine']!r} is not a machine of the registry")
        if not isinstance(rom['checks'], int) or isinstance(rom['checks'], bool) or rom['checks'] < 1:
            raise DataError(f'test ROM {rom_id}: checks must be a positive whole number')
    for number, row in enumerate(data['results'], 1):
        where = f'result {number}'
        _keys(row, ROW_KEYS, ROW_OPTIONAL, where)
        rom = data['test_roms'].get(row['test_rom'])
        if rom is None:
            raise DataError(f"{where}: the test ROM {row['test_rom']!r} is not in test_roms")
        if row['kind'] not in KINDS:
            raise DataError(f"{where}: kind {row['kind']!r} is not one of {', '.join(KINDS)}")
        score = row['score']
        if not isinstance(score, int) or isinstance(score, bool) or not 0 <= score <= rom['checks']:
            raise DataError(f"{where}: the score must be a whole number from 0 to {rom['checks']}")
        _date(row['date'], where)
        _frame_cost_valid(row['frame_cost'], f'{where}, frame_cost')
        for key in ('program', 'short', 'version', 'how') + tuple(key for key in ROW_OPTIONAL if key in row):
            if not isinstance(row[key], str) or not row[key].strip() or '|' in row[key]:
                raise DataError(f'{where}: {key} must be a non-empty text without « | »')
    return data


COST_KEYS = ('cpu', 'system', 'date')
COST_PARTS = {'paced': ('median_ms', 'p99_ms', 'low_ms', 'high_ms', 'runs'), 'net': ('mean_ms', 'low_ms', 'high_ms', 'runs')}


def _text(value, where: str) -> None:
    if not isinstance(value, str) or not value.strip() or '|' in value:
        raise DataError(f'{where} must be a non-empty text without « | »')


def _frame_cost_valid(cost, where: str) -> None:
    if cost is None:
        return
    if isinstance(cost, dict) and set(cost) == {'not_timed'}:
        _text(cost['not_timed'], f'{where}: not_timed')
        return
    _keys(cost, COST_KEYS, ('paced', 'net', 'options'), where)
    if not set(COST_PARTS) & set(cost):
        raise DataError(f'{where}: paced or net is needed')
    for key in ('cpu', 'system') + (('options',) if 'options' in cost else ()):
        _text(cost[key], f'{where}: {key}')
    _date(cost['date'], where)
    for part, keys in COST_PARTS.items():
        if part in cost:
            _keys(cost[part], keys, (), f'{where}, {part}')
            for key in keys:
                value = cost[part][key]
                whole = key == 'runs'
                if isinstance(value, bool) or not isinstance(value, int if whole else (int, float)) or value <= 0:
                    raise DataError(f'{where}, {part}: {key} must be a positive {"whole number" if whole else "number"}')
            middle = cost[part]['median_ms' if part == 'paced' else 'mean_ms']
            if not cost[part]['low_ms'] <= cost[part]['high_ms']:
                raise DataError(f'{where}, {part}: low_ms is above high_ms')
            if part == 'paced' and not cost[part]['low_ms'] <= middle <= cost[part]['high_ms']:
                raise DataError(f'{where}, paced: median_ms is outside low_ms to high_ms')


def load(text: str | None = None, machines: dict | None = None) -> dict:
    if text is None:
        text = DATA.read_text(encoding='utf-8')
    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise DataError(f'docs/data/test_rom_results.json is not JSON: {error}') from None
    return validate(data, registry() if machines is None else machines)


def long_date(value: str) -> str:
    day = datetime.date.fromisoformat(value)
    return f'{day.day} {MONTHS[day.month - 1]} {day.year}'


def _dates(rows: list[dict]) -> str:
    days = sorted({row['date'] for row in rows})
    return long_date(days[0]) if len(days) == 1 else f'{long_date(days[0])} to {long_date(days[-1])}'


def _score(row: dict) -> str:
    return f"{row['score']} ({row['note']})" if row.get('note') else str(row['score'])


def _ms(value: float) -> str:
    return f'{value:.3f}' if value < 1 else f'{value:.2f}'


def _frame_cost(cost) -> str:
    if cost is None:
        return NOT_MEASURED
    if 'not_timed' in cost:
        return f"not timed: {cost['not_timed']}"
    if 'paced' in cost:                  # the main figure; a net mean beside it is printed under the table as the check
        paced = cost['paced']
        figure = (f"{_ms(paced['median_ms'])} ms median, p99 {_ms(paced['p99_ms'])} ({paced['runs']} runs, "
                  f"{_ms(paced['low_ms'])} to {_ms(paced['high_ms'])})")
    else:
        figure = f"net mean {_net(cost['net'])}, check method only"
    return f"{figure} · {cost['cpu']}, {cost['system']}, {long_date(cost['date'])}"


def _net(net: dict) -> str:
    return f"{_ms(net['mean_ms'])} ms ({net['runs']} rounds, {_ms(net['low_ms'])} to {_ms(net['high_ms'])})"


def _roms(data: dict, machine: str) -> list[tuple[str, dict, list[dict]]]:
    """[(test ROM id, test ROM, its rows)] of one machine, in the order of the file; a test ROM without rows is left out."""
    out = []
    for rom_id, rom in data['test_roms'].items():
        rows = [row for row in data['results'] if row['test_rom'] == rom_id]
        if rom['machine'] == machine and rows:
            out.append((rom_id, rom, rows))
    return out


def measured_machines(data: dict) -> list[str]:
    return list(dict.fromkeys(data['test_roms'][row['test_rom']]['machine'] for row in data['results']))


def rom_table(rom: dict, rows: list[dict]) -> list[str]:
    lines = [f"| Program | Version | How it was run | {rom['name']} score (of {rom['checks']}) | Frame cost, quiet PC | Measured |",
             '|---|---|---|---|---|---|']
    for row in rows:
        lines.append(f"| {row['program']} | {row['version']} | {row['how']} | {_score(row)} | {_frame_cost(row['frame_cost'])} "
                     f"| {long_date(row['date'])} |")
    costs = [(row['program'], row['frame_cost']) for row in rows if row['frame_cost'] and 'not_timed' not in row['frame_cost']]
    checks = [f"{program} {_net(cost['net'])}" for program, cost in costs if 'paced' in cost and 'net' in cost]
    if checks:
        lines += ['', 'Check figure, net mean per frame at full speed (the start taken off): ' + '; '.join(checks) + '.']
    pinned = [f"{program}: {cost['options']}" for program, cost in costs if cost.get('options')]
    if pinned:
        lines += ['', 'Options pinned for the frame cost: ' + '; '.join(pinned) + '.']
    if rom.get('frame_cost_reading') and costs:
        lines += ['', f"Reading: {rom['frame_cost_reading']}"]
    return lines


def machine_block(data: dict, machine: str, machines: dict) -> str:
    """The block of one machine page: the full table of each of its test ROMs, and the way to the page of every machine."""
    lines = []
    for _, rom, rows in _roms(data, machine):
        lines += rom_table(rom, rows) + ['']
    lines.append(f'The same rows, beside the other machines: [TEST_ROMS.md](TEST_ROMS.md#{anchor(machines[machine][0])}).')
    return '\n'.join(lines)


def _last(rows: list[dict], kind: str) -> str:
    mine = [row for row in rows if row['kind'] == kind]
    return _score(mine[-1]) if mine else NOT_MEASURED


def _others(rows: list[dict]) -> str:
    last = {}
    for row in rows:
        if row['kind'] == 'emulator':
            last.pop(row['short'], None)
            last[row['short']] = row
    return ' · '.join(f'{name} {_score(row)}' for name, row in last.items()) or NOT_MEASURED


def summary(data: dict, machines: dict, pages: dict) -> list[str]:
    """One table of every supported machine (an emulated category aside) and of any measured one, by name."""
    measured = measured_machines(data)
    listed = [machine for machine, (_, status, emulated) in machines.items() if status == 'supported' and not emulated]
    listed += [machine for machine in measured if machine not in listed]
    lines = ['| Machine | Test ROM | Retro-Recomp, native code | Retro-Recomp, interpreter only | Other emulators | Measured |',
             '|---|---|---|---|---|---|']
    for machine in sorted(listed, key=lambda machine: machines[machine][0].casefold()):
        name = machines[machine][0]
        link = f'[{name}]({pages[machine]})' if machine in pages else name
        roms = _roms(data, machine)
        if not roms:
            lines.append(f'| {link} | {NO_ROW} | — | — | — | — |')
        for _, rom, rows in roms:
            lines.append(f"| {link} | [{rom['name']}](#{anchor(name)}) {rom['version']}, {rom['checks']} checks "
                         f"| {_last(rows, 'native')} | {_last(rows, 'interpreter')} | {_others(rows)} | {_dates(rows)} |")
    return lines


def global_block(data: dict, machines: dict, pages: dict) -> str:
    lines = summary(data, machines, pages)
    for machine in sorted(measured_machines(data), key=lambda machine: machines[machine][0].casefold()):
        lines += ['', f'### {machines[machine][0]}']
        for _, rom, rows in _roms(data, machine):
            about = f"**[{rom['name']}]({rom['url']})** by {rom['author']} ({rom['licence']}), {rom['version']}"
            if rom.get('sha256'):
                about += f", SHA-256 `{rom['sha256']}`"
            about += f", {rom['checks']} checks: {rom['measures']}. Method: {rom['method']}."
            if rom.get('detail'):
                page = rom['detail'].split('#')[0]
                about += f" The full method and Retro-Recomp's detail: [{page}]({rom['detail']})."
            lines += ['', about, ''] + rom_table(rom, rows)
            if rom.get('credit'):
                lines += ['', rom['credit']]
    return '\n'.join(lines)


def blocks(text: str) -> list[str]:
    """The scopes of the blocks of a page, in order."""
    return MARKER.findall(text)


def _split(text: str, scope: str) -> tuple[str, str, str]:
    begin, end = BEGIN.format(scope=scope), END.format(scope=scope)
    if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
        raise DataError(f'the markers of the block {scope!r} are missing, repeated or in the wrong order')
    start, stop = text.index(begin) + len(begin), text.index(end)
    return text[:start], text[start:stop], text[stop:]


def rewritten(text: str, scope: str, body: str) -> str:
    before, _, after = _split(text, scope)
    return before + '\n\n' + body + '\n\n' + after


def expected_pages(data: dict, machines: dict, pages: dict) -> dict[Path, list[str]]:
    """{page: [scopes]} that must hold a block: TEST_ROMS.md, and each measured machine's page."""
    out = {PAGE: [ALL]}
    for machine in measured_machines(data):
        if machine not in pages:
            raise DataError(f'{machine}: no page in the « | Console | Page | » table of docs/QUALIFICATION.md')
        out.setdefault(DOCS / pages[machine], []).append(machine)
    return out


def plan(data: dict | None = None) -> list[tuple[Path, str, str]]:
    """[(page, current text, text with its blocks rebuilt)], after checking that the markers are where the data needs them."""
    machines = registry()
    data = load(machines=machines) if data is None else data
    pages = machine_pages()
    wanted = expected_pages(data, machines, pages)
    out = []
    for path in sorted(DOCS.glob('*.md')):
        text = path.read_text(encoding='utf-8')
        found, needed = blocks(text), wanted.get(path, [])
        if sorted(found) != sorted(needed):
            stray, missing = sorted(set(found) - set(needed)), sorted(set(needed) - set(found))
            raise DataError(f"docs/{path.name}: " + '; '.join(filter(None, (
                missing and f"add the test-rom-results markers for {', '.join(missing)} where the table goes",
                stray and f"markers for {', '.join(stray)}, which has no rows in the data file or belongs to another page"))))
        new = text
        for scope in found:
            body = global_block(data, machines, pages) if scope == ALL else machine_block(data, scope, machines)
            new = rewritten(new, scope, body)
        if found:
            out.append((path, text, new))
    missing = sorted(set(wanted) - {path for path, _, _ in out})
    if missing:
        raise DataError(f"{', '.join(path.name for path in missing)}: the page does not exist")
    return out


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--write', action='store_true')
    args = parser.parse_args(argv)
    try:
        pages = plan()
    except DataError as error:
        print(f'test ROM results: {error}')
        return 1
    if args.write:
        for path, old, new in pages:
            name = path.relative_to(REPO).as_posix()
            if new != old:
                path.write_text(new, encoding='utf-8', newline='')
                print(f'{name}: rewritten')
            else:
                print(f'{name}: already in agreement with the data file')
        return 0
    bad = [path.relative_to(REPO).as_posix() for path, old, new in pages if new != old]
    if bad:
        print(f"{', '.join(bad)}: the block between the test-rom-results markers does not match docs/data/test_rom_results.json; "
              'run python -B tools/test_rom_results.py --write')
        return 1
    print(f'{len(pages)} pages: the test-ROM tables match docs/data/test_rom_results.json')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
