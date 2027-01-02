#!/usr/bin/env python3
"""Draw the qualification progress and the readable matrix of docs/QUALIFICATION.md, and its short form in README.md, from the matrix in letters.

The matrix G1..G16 x nine consoles, written in letters (`Y` met, `P` partial, `N` no, `?` unknown, `-` not applicable), is
the one source of truth; test_machine_registry reads it too. This tool writes, between two markers of the same page,

* one gauge per console: its status (read from the profile registry, never typed), a ten-cell bar, a percentage and the
  count of each letter. The percentage is (Y + 0.5 x P) / the gates that apply to the console: `-` leaves the count,
  `?` and `N` count 0, the result is rounded half up to the unit. It says how far a console is through the qualification
  list. It is not a quality score, it mixes none of the five measures (native code, CPU fidelity, hardware fidelity,
  gameplay validation, physical latency) and it never decides a status: leaving the experimental status is the owner's
  decision (gate G14);
* the matrix with symbols, the console names and the short name of each gate (the third column of the "Gates" table);
* in README.md, between two markers of its own, the coloured table (tools/machine_table.py): one table per family, one line per machine
  with its status, its bar and percentage, its multiplayer and its CPU time per frame, an asterisk on the machines that run on an
  emulator core, and a line without a bar for an emulated category, which is outside the matrix; then a few lines of legend. The whole
  of docs/MACHINES.md is the same table with the full explanations. All come from the same matrix and the same `--check`, so they
  cannot drift from it. The times are read from the table of docs/PERFORMANCE.md (the host's CPU time per frame on one reference PC,
  never a latency), « – » for a machine without a row;
* the number of statically recompiled machines that README.md and a few pages give (COUNTED), from the registry.

    python tools/qualification_gauges.py --check    # exit 1 when the page differs from what the matrix says
    python tools/qualification_gauges.py --write    # rewrite the block between the markers
    python tools/qualification_gauges.py --short    # print the compact form (one line per console), for a README
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))
from tools import machine_table  # noqa: E402

PAGE = REPO / 'docs' / 'QUALIFICATION.md'
README = REPO / 'README.md'
MACHINES = REPO / 'docs' / 'MACHINES.md'
BEGIN = '<!-- qualification-gauges:begin (written by tools/qualification_gauges.py: edit the matrix in letters, not this block) -->'
END = '<!-- qualification-gauges:end -->'
README_BEGIN = '<!-- qualification-gauges:begin (written by tools/qualification_gauges.py from docs/QUALIFICATION.md: edit the matrix there, not this block) -->'
ANCHOR = 'docs/QUALIFICATION.md#progress-through-the-qualification-list'
PERFORMANCE = REPO / 'docs' / 'PERFORMANCE.md'
PERFORMANCE_ANCHOR = 'docs/PERFORMANCE.md#the-figures'
PERFORMANCE_HEADER = '| Machine id | Machine | System | Game | Median ms per frame | Spread | Runs x frames | Version | Date |'
PERFORMANCE_SYSTEMS = (('Windows', 'Win'), ('Linux', 'Linux'))
SYMBOLS = {'Y': '✅', 'P': '🟡', 'N': '❌', '?': '❔', '-': '➖'}
MEANING = {'Y': 'met', 'P': 'partial', 'N': 'no', '?': 'unknown', '-': 'not applicable'}
CELLS = 10
# The machines of the matrix whose game runs on a complete emulator core, marked with an asterisk in the README (docs/ARCHITECTURE.md).
EMULATOR_CORE = ('amiga', 'a1200', 'atarist', 'c64', 'cd32', 'cdtv', 'n64', 'psx')
EXPERIMENTAL_ON_CORE = ()      # the same, for machines not supported yet: marked, and in no count
EMULATOR_CORE_NOTE = (
    "\\* The PlayStation, the Nintendo 64, the Atari ST, the Commodore 64, the two Amigas, the Amiga CD32 and the Commodore CDTV are not fully recompiled systems: each game runs on a complete emulator core "
    "inside its executable, with native code for the main CPU only, so their native share is not comparable with the other machines' "
    "([how to read it](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core); detail on each machine's page). On the Commodore 64 the disk drive's processor is native too. On the Amiga 500 and the Amiga 1200 a new game gets "
    "RR-Chips: the chips are then our own, and the CPU is still that core's.")
# The README's legend, short; docs/MACHINES.md has the full words.
README_LEGEND = (
    "\\* Runs on a complete emulator core, with native code for the main CPU only: it is not fully recompiled, and its native share is not comparable with the others' "
    "([how to read it](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core)). On the Commodore 64 the disk drive's processor is native too. On the Amiga 500 and 1200, a new game gets RR-Chips: our own chips in the place of that core's. On the PlayStation, PSXRecomp (by mstan), an experimental choice on Windows, translates the game's program ahead of time.",
    '',
    '**Qualification**: how much of our own checklist is met; not a quality score. **Multiplayer**: Advanced predicts and corrects, Standard waits for every '
    "player's buttons. **Windows, Linux**: computing time for one frame, out of 16.7 ms at 60 Hz; not latency. "
    '[All the details, on the page of the table](docs/MACHINES.md#how-to-read-it).',
)
# The page of each emulated category (profile.emulated): these have no column in the matrix, so no entry in its table of pages.
EMULATED_PAGES = {'scummvm': 'SCUMMVM.md', 'gnw': 'GAME_AND_WATCH.md'}
# The two multiplayer modes, short (Arthur, 2 Dec 2026: « Advanced rollback », « Standard synchronised », no parentheses).
ADVANCED = 'Advanced rollback'
STANDARD = 'Standard synchronised'
MULTIPLAYER_NOTE = (
    "**Multiplayer**: every supported machine but the ScummVM adventures, the LCD handhelds, the Amiga CD32 and the Commodore CDTV plays with friends on a local network or over the Internet ([MULTIPLAYER.md](docs/MULTIPLAYER.md)). "
    "Advanced: the game does not wait for the other players' buttons, it predicts them and corrects itself when they arrive, so a "
    "far player does not slow it down. Standard: the game waits one or two frames for every player's buttons.")
# The number of machines the public pages give: the supported machines whose games are statically recompiled (Arthur, 4 December
# 2026). The machines on an emulator core (the asterisk) are in the table and not in the number; an emulated category never is.
# Written by --write and checked by --check from the registry, so that no page keeps a number of its own.
COUNT_SENTENCE = r'(\d+)( machines are statically recompiled)'
COUNTED = (
    ('README.md', r'(Static recompiler for )(\d+)( retro machines)'),
    ('README.md', r'(badge/recompiled_machines-)(\d+)(-)'),
    ('README.md', r'(alt=")(\d+)( statically recompiled machines")'),
    *((name, '()' + COUNT_SENTENCE) for name in ('README.md', 'docs/AGENTS_GUIDE.md', 'docs/FAQ.md', 'docs/INDEX.md', 'docs/STANDARDS.md')))


def recompiled_count() -> int:
    """How many supported machines are statically recompiled: neither on an emulator core nor an emulated category."""
    from retrorecomp.systems import ALL_PROFILES
    return sum(profile.status == 'supported' and not getattr(profile, 'emulated', '') and profile.id not in EMULATOR_CORE
               for profile in ALL_PROFILES)


def counted(name: str, text: str) -> str:
    """The text of one counted page with the registry's number; a page that lost one of its sentences is refused."""
    number = str(recompiled_count())
    for page, pattern in COUNTED:
        if page == name:
            text, found = re.subn(pattern, lambda match: match[1] + number + match[3], text)
            if not found:
                raise ValueError(f'{name}: no text matches {pattern} (tools/qualification_gauges.py, COUNTED)')
    return text


def _rows(text: str, header_start: str):
    """The rows of the first table whose header line starts with header_start: (header cells, [row cells])."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(header_start))
    split = lambda line: [cell.strip() for cell in line.strip().strip('|').split('|')]
    rows = []
    for line in lines[start + 2:]:
        if not line.startswith('| G'):
            break
        rows.append(split(line))
    return split(lines[start]), rows


def read_matrix(text: str) -> tuple[list[str], dict[str, dict[str, str]]]:
    """(console ids in column order, {gate: {console id: letter}}) from the matrix in letters."""
    header, rows = _rows(text, '| Gate |')
    ids = header[1:]
    return ids, {row[0]: dict(zip(ids, row[1:])) for row in rows}


def read_pages(text: str) -> dict[str, str]:
    """{machine id: file name of its page under docs/} from the "| Console | Page |" table below the matrix in letters (or
    "| Machine | Page |", "| System | Page |")."""
    lines = text.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith(('| Console | Page |', '| Machine | Page |', '| System | Page |')))
    pages = {}
    for line in lines[start + 2:]:
        if not line.startswith('| '):
            break
        console, link = (cell.strip() for cell in line.strip().strip('|').split('|'))
        pages[console] = link[link.index('](') + 2:link.rindex(')')]
    return pages


def read_short_names(text: str) -> dict[str, str]:
    """{gate: short name} from the third column of the "Gates" table."""
    header, rows = _rows(text, '| # | Gate |')
    column = header.index('Short name')
    return {row[0]: row[column] for row in rows}


def profile_facts() -> dict[str, tuple[str, str]]:
    """{console id: (name, status)} from the profile registry: the status is never written in the page by hand."""
    sys.path.insert(0, str(REPO))
    from retrorecomp.systems import ALL_PROFILES
    return {profile.id: (profile.name, profile.status) for profile in ALL_PROFILES}


def multiplayer_facts() -> dict[str, str]:
    """{console id: the README's Multiplayer cell} from the profile registry: the mode, in the site's words, and the handhelds' link
    cable. Every machine has multiplayer, so the cell names only the mode; « not offered » where there is none (Arthur, 1 Dec 2026:
    « Advanced rollback » and « Standard synchronised », short forms of the site's modes; « delay » alone read as lag)."""
    sys.path.insert(0, str(REPO))
    from retrorecomp.systems import ALL_PROFILES
    out = {}
    for profile in ALL_PROFILES:
        if not getattr(profile, 'netplay_session', False):
            out[profile.id] = 'not offered'
            continue
        cell = ADVANCED if getattr(profile, 'netplay_rollback', True) else STANDARD
        if getattr(profile, 'netplay_link_seats', 0):
            cell += ' · link cable'
        out[profile.id] = cell
    return out


def _version_key(version: str) -> tuple[int, ...]:
    return tuple(int(part) for part in version.split()[0].split('.'))


def performance_rows(text: str | None = None) -> list[dict]:
    """The rows of the table of docs/PERFORMANCE.md: one per machine, system and version."""
    if text is None:
        text = PERFORMANCE.read_text(encoding='utf-8')
    lines = text.splitlines()
    start = lines.index(PERFORMANCE_HEADER)
    rows = []
    for line in lines[start + 2:]:
        if not line.startswith('| '):
            break
        cells = [cell.strip() for cell in line.strip().strip('|').split('|')]
        rows.append({'id': cells[0], 'system': cells[2], 'game': cells[3], 'median': float(cells[4]), 'version': cells[7], 'date': cells[8]})
    return rows


def _change(new: float, old: float) -> str:
    percent = round((new - old) / old * 100)
    return '±0 %' if percent == 0 else f"{'+' if percent > 0 else '−'}{abs(percent)} %"


def performance_facts(text: str | None = None) -> tuple[dict[str, str], set[tuple[str, str]]]:
    """({console id: the README's « CPU per frame » cell}, {(newest version, previous version) compared}) from the table of
    docs/PERFORMANCE.md (Arthur, 20 Nov 2026): per system the newest median, and in parentheses its change against the
    previous version timed the same day with the same game for that machine on that system: two days differ by more than most
    versions do, and another game (or another BIOS, said in the game's cell) is other work, so a figure without such a
    previous version has no change. A machine without a row is not in the dict (« not measured »)."""
    rows = performance_rows(text)
    cells, pairs = {}, set()
    for console in dict.fromkeys(row['id'] for row in rows):
        parts = []
        for system, label in PERFORMANCE_SYSTEMS:
            mine = sorted((row for row in rows if row['id'] == console and row['system'] == system),
                          key=lambda row: _version_key(row['version']))
            if not mine:
                continue
            part = f"{label} {mine[-1]['median']:.2f} ms"
            same_day = [row for row in mine[:-1] if (row['date'], row['game']) == (mine[-1]['date'], mine[-1]['game'])]
            if same_day:
                part += f" ({_change(mine[-1]['median'], same_day[-1]['median'])})"
                pairs.add((mine[-1]['version'].split()[0], same_day[-1]['version'].split()[0]))
            parts.append(part)
        cells[console] = f"[{' · '.join(parts)}]({PERFORMANCE_ANCHOR})"
    return cells, pairs


# A figure that misleads without its reason: {(console id, version): the sentence}, said while that version is the newest figure.
PERFORMANCE_REMARKS = {
    ('psx', '1.15.0'): "The PlayStation's figure is a game on the free BIOS, 1.12.1's was on the console's own: no change is given.",
}


def performance_remarks(text: str | None = None) -> str:
    """The sentences of PERFORMANCE_REMARKS whose version is still the machine's newest figure on Windows, each after a space."""
    newest = {}
    for row in performance_rows(text):
        if row['system'] == 'Windows':
            version = row['version'].split()[0]
            newest[row['id']] = max(newest.get(row['id'], version), version, key=_version_key)
    return ''.join(f' {remark}' for (console, version), remark in PERFORMANCE_REMARKS.items() if newest.get(console) == version)


def performance_note() -> str:
    """What the two columns of times say (Arthur, 20 Nov 2026)."""
    return ("**Windows, Linux**: the host's computing time for one frame of a game in solo on the reference PC "
            "([PERFORMANCE.md](docs/PERFORMANCE.md#the-figures)), not latency. Windows is Windows 11, Linux is WSL2 on the same PC. "
            "A 60 Hz frame lasts 16.7 ms, and other PCs differ. A dash: not measured. The changes from one version to the next are on that page.")


# The README's heading row of each family (console_menu.FAMILIES).
FAMILY_HEADINGS = {'home': 'Home consoles', 'handheld': 'Handhelds', 'arcade': 'Arcade', 'computer': 'Computers', 'adventure': 'Emulated'}


def emulated_categories() -> list[tuple[str, str, str]]:
    """[(id, name, status)] of the profiles that are emulated outright, from the registry."""
    sys.path.insert(0, str(REPO))
    from retrorecomp.systems import ALL_PROFILES
    return [(profile.id, profile.name, profile.status) for profile in ALL_PROFILES if getattr(profile, 'emulated', '')]


def gauge(letters: list[str]) -> dict:
    """The progress of one console through the list: counts, applicable gates, percentage and bar."""
    counts = {key: letters.count(key) for key in SYMBOLS}
    applicable = len(letters) - counts['-']
    percent = int((counts['Y'] + 0.5 * counts['P']) / applicable * 100 + 0.5) if applicable else 0
    filled = int(percent / 100 * CELLS + 0.5)
    return {'counts': counts, 'applicable': applicable, 'percent': percent, 'bar': '█' * filled + '░' * (CELLS - filled)}


def _detail(counts: dict) -> str:
    parts = [f"{SYMBOLS['Y']} {counts['Y']}", f"{SYMBOLS['P']} {counts['P']}", f"{SYMBOLS['?']} {counts['?']}"]
    if counts['N']:
        parts.append(f"{SYMBOLS['N']} {counts['N']}")
    return ' · '.join(parts)


def gauges(text: str) -> list[dict]:
    ids, matrix = read_matrix(text)
    facts = profile_facts()
    out = []
    for console in ids:
        letters = [matrix[gate][console] for gate in matrix]
        out.append({'id': console, 'name': facts[console][0], 'status': facts[console][1], **gauge(letters)})
    return out


def render(text: str) -> str:
    """The block between the markers (markers excluded), built from the matrix in letters found in text."""
    ids, matrix = read_matrix(text)
    names = read_short_names(text)
    facts = profile_facts()
    rows = gauges(text)
    out = [
        'One line per machine: how many of the gates that apply to it are met (a half for a partial',
        'one). `unknown` and `no` count 0 and `not applicable` is left out. It is **approximate and not a quality score**: it does not mix the five',
        'measures (native code, CPU fidelity, hardware fidelity, gameplay validation, physical latency), which stay separate in every report, and a',
        'machine\'s status is never a threshold of this bar: leaving the experimental status is the owner\'s own decision (G14, see',
        '[Leaving the experimental status](#leaving-the-experimental-status)). The status column is read from the profile registry.',
        '',
        '| Machine | Status | Progress | Gates |',
        '| --- | --- | --- | --- |',
    ]
    for row in rows:
        out.append(f"| {row['name']} | {row['status']} | `{row['bar']}` {row['percent']} % | {_detail(row['counts'])} |")
    out += ['',
            '**The matrix, with symbols** (the letters below are its source): ' + ', '.join(f"{SYMBOLS[key]} {MEANING[key]}" for key in SYMBOLS) + '.',
            '',
            '| Gate (short name) | ' + ' | '.join(facts[console][0] for console in ids) + ' |',
            '| --- | ' + ' | '.join(':---:' for _ in ids) + ' |']
    for gate, cells in matrix.items():
        out.append(f"| {gate} {names[gate]} | " + ' | '.join(SYMBOLS[cells[console]] for console in ids) + ' |')
    return '\n'.join(out)


def table_rows(text: str) -> list[dict]:
    """The machines of the coloured table (machine_table.tables), by family then by name, the experimental ones after the supported
    ones (Arthur, 14 November and 15 December 2026); the emulated categories are a family of their own (Emulated), last. A machine no
    installation lists yet (SystemProfile.developer_only) is not in it."""
    from retrorecomp.console_menu import FAMILIES, FAMILY
    from retrorecomp.systems import ALL_PROFILES
    pages, multiplayer, cpu = read_pages(text), multiplayer_facts(), performance_facts()[0]
    unlisted = {profile.id for profile in ALL_PROFILES if profile.developer_only and profile.status == 'experimental'}
    rank = lambda machine: FAMILIES.index(FAMILY.get(machine, 'home'))
    found = [{'id': row['id'], 'name': row['name'], 'status': row['status'], 'percent': row['percent'], 'page': pages[row['id']], 'emulated': False}
             for row in gauges(text) if row['id'] not in unlisted]
    found += [{'id': console, 'name': name, 'status': status, 'percent': 0, 'page': EMULATED_PAGES[console], 'emulated': True}
              for console, name, status in emulated_categories() if console not in unlisted]
    for row in found:
        row.update(family=rank(row['id']), starred=row['id'] in EMULATOR_CORE + EXPERIMENTAL_ON_CORE,
                   multiplayer=multiplayer.get(row['id'], 'not offered'), cpu=cpu.get(row['id'], ''))
    return sorted(found, key=lambda row: (row['family'], row['status'] == 'experimental', row['name'].casefold()))


def _tables(text: str, **where) -> str:
    from retrorecomp.console_menu import FAMILIES
    return machine_table.tables(table_rows(text), [FAMILY_HEADINGS[name] for name in FAMILIES], ADVANCED, **where)


def short(text: str) -> str:
    """The README's block: the coloured table, then its legend in a few lines, each with its way to the full explanation."""
    return '\n'.join([_tables(text), '', *README_LEGEND])


def machines_page(text: str) -> str:
    """The whole of docs/MACHINES.md: the same table alone, then what each column says."""
    here = lambda note: note.replace('](docs/', '](')
    return '\n'.join([
        '# Every machine', '',
        '<!-- Written by tools/qualification_gauges.py --write from docs/QUALIFICATION.md, docs/PERFORMANCE.md and the profiles: edit those, not this page. -->', '',
        _tables(text, up='../', docs='', level='##'), '',
        '## How to read it', '',
        here(EMULATOR_CORE_NOTE), '',
        '**Status**: an experimental machine can be tried and is not accepted as supported yet.', '',
        '**Qualification**, approximate: the share of the gates that apply to a machine that are met (half a point for a partial one), drawn from the',
        f'matrix of [QUALIFICATION.md]({ANCHOR.removeprefix('docs/')}). It is not a quality score, it mixes none of the five measures (native code, CPU',
        "fidelity, hardware fidelity, gameplay validation, physical latency), and it never decides a status: leaving the experimental status is the owner's",
        'own decision.', '',
        here(MULTIPLAYER_NOTE), '',
        here(performance_note() + performance_remarks()), ''])


def _split_block(text: str, begin: str = BEGIN, end: str = END) -> tuple[str, str, str]:
    start, stop = text.index(begin), text.index(end)
    return text[:start + len(begin)], text[start + len(begin):stop], text[stop:]


def current_block(text: str, begin: str = BEGIN, end: str = END) -> str:
    return _split_block(text, begin, end)[1].strip('\n')


def rewritten(text: str, readme: bool = False, matrix_text: str | None = None) -> str:
    """The page with its block rebuilt. For the README, matrix_text is the text of QUALIFICATION.md."""
    if readme:
        before, _, after = _split_block(text, README_BEGIN, END)
        return before + '\n\n' + short(matrix_text) + '\n\n' + after
    before, _, after = _split_block(text)
    return before + '\n\n' + render(text) + '\n\n' + after


def readme_in_agreement(readme_text: str, matrix_text: str) -> bool:
    return current_block(readme_text, README_BEGIN, END) == short(matrix_text)


def _machines_text() -> str:
    return MACHINES.read_text(encoding='utf-8') if MACHINES.is_file() else ''


def _counted_pages() -> list[tuple[str, str]]:
    """(name, text) of the pages that give the number of machines, the README apart (its block is rewritten with it)."""
    return [(name, (REPO / name).read_text(encoding='utf-8')) for name in sorted({name for name, _ in COUNTED} - {'README.md'})]


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--check', action='store_true')
    mode.add_argument('--write', action='store_true')
    mode.add_argument('--short', action='store_true')
    args = parser.parse_args(argv)
    text = PAGE.read_text(encoding='utf-8')
    readme_text = README.read_text(encoding='utf-8')
    if args.short:
        print(short(text))
        return 0
    if args.write:
        for path, old, new in ((PAGE, text, rewritten(text)), (README, readme_text, counted('README.md', rewritten(readme_text, True, text))),
                               (MACHINES, _machines_text(), machines_page(text)),
                               *((REPO / name, page, counted(name, page)) for name, page in _counted_pages())):
            name = path.relative_to(REPO).as_posix()
            if new != old:
                path.write_text(new, encoding='utf-8', newline='')
                print(f'{name}: rewritten')
            else:
                print(f'{name}: already in agreement')
        for name in machine_table.write_pictures(table_rows(text)):
            print(f'{name}: rewritten')
        return 0
    bad = []
    if current_block(text) != render(text):
        bad.append('docs/QUALIFICATION.md')
    if not readme_in_agreement(readme_text, text):
        bad.append('README.md')
    if _machines_text() != machines_page(text):
        bad.append(machine_table.PAGE)
    bad += machine_table.stale_pictures(table_rows(text))
    if bad:
        print(f"{', '.join(bad)}: what the tool writes there does not match the matrix; "
              'run python tools/qualification_gauges.py --write')
        return 1
    stale = [name for name, page in (('README.md', readme_text), *_counted_pages()) if counted(name, page) != page]
    if stale:
        print(f"{', '.join(stale)}: the number of recompiled machines is not the registry's ({recompiled_count()}); "
              'run python tools/qualification_gauges.py --write')
        return 1
    print('docs/QUALIFICATION.md, README.md and docs/MACHINES.md: the gauges match the matrix in letters')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
