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
* in README.md, between two markers of its own, the short form: one line per console with its bar, its percentage and its status,
  an asterisk on the machines that run on an emulator core with its explanation under the table, and a line without a bar for an
  emulated category, which is outside the matrix. Both blocks come from the same matrix and the same `--check`, so the README cannot
  drift from it. Its « CPU per frame » column is read from the table of docs/PERFORMANCE.md (the host's CPU time per frame on one
  reference PC, never a latency), « not measured » for a machine without a row;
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
PAGE = REPO / 'docs' / 'QUALIFICATION.md'
README = REPO / 'README.md'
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
README_CELLS = 5     # the README's shorter bar, next to its Multiplayer column (Arthur, 20 Nov 2026: « cette case un peu moins large »)
# The machines of the matrix whose game runs on a complete emulator core, marked with an asterisk in the README (docs/ARCHITECTURE.md).
EMULATOR_CORE = ('amiga', 'a1200', 'atarist', 'n64', 'psx')
EXPERIMENTAL_ON_CORE = ('cd32', 'cdtv')      # the same, for machines not supported yet: marked, and in no count
EMULATOR_CORE_NOTE = (
    "\\* The PlayStation, the Nintendo 64, the Atari ST, the two Amigas, the Amiga CD32 and the Commodore CDTV are not fully recompiled systems: each game runs on a complete emulator core "
    "inside its executable, with native code for the main CPU only, so their native share is not comparable with the other machines' "
    "([how to read it](docs/ARCHITECTURE.md#machines-that-run-on-an-emulator-core); detail on each machine's page).")
# The page of each emulated category (profile.emulated): these have no column in the matrix, so no entry in its table of pages.
EMULATED_PAGES = {'scummvm': 'SCUMMVM.md'}
# The two multiplayer modes, short (Arthur, 2 Dec 2026: « Advanced rollback », « Standard synchronised », no parentheses).
ADVANCED = 'Advanced rollback'
STANDARD = 'Standard synchronised'
MULTIPLAYER_NOTE = (
    "**Multiplayer**: every supported machine but the ScummVM adventures plays with friends on a local network or over the Internet ([MULTIPLAYER.md](docs/MULTIPLAYER.md)). "
    "Advanced: the game does not wait for the other players' buttons, it predicts them and corrects itself when they arrive, so a "
    "far player does not slow it down. Standard: the game waits one or two frames for every player's buttons.")
# The machines on the list that are not yet machines of the converter (no profile, no column in the matrix), in the owner's order
# of 1 December 2026 (docs/ROADMAP.md, « Next machines »). The README lists them after the others with their status: no gauge, no
# multiplayer, no figure. A machine leaves this list when its experimental profile joins the registry. The Saturn is in
# development (Arthur, 6 December 2026: work started in December, a first game runs in private tests, it is in no installation).
# The Commodore 64 left it on 13 December 2026, when its profile joined the registry. Nothing is on the list now; the rows stay for the next machine that is only studied.
COMING_MACHINES: dict[str, str] = {}
# How far a machine in development is, as the maintainer judges it (Arthur, 14 December 2026): a rough figure, never a count of the gates.
COMING_PROGRESS = {'Sega Saturn': 60}
# In development and not judged yet: its row says « no figure yet ». It leaves this list with its first figure, or when it opens.
WITHOUT_FIGURE: frozenset[str] = frozenset()
COMING_PROGRESS_NOTE = '† A rough estimate of the way to a first public version, by the maintainer: not a count of the qualification gates.'
COMING_ANCHOR = 'docs/ROADMAP.md#next-machines-order-of-1-december-2026'
# What each status of COMING_MACHINES means, under the table; only the statuses a row uses are explained.
COMING_LEGEND = {
    'in development': (f'**In development**: a machine being worked on, in the order of the [roadmap]({COMING_ANCHOR}). It is not a '
                       'machine of the converter yet: nothing of it can be converted, no installation offers it, and no date is promised.'),
    'waiting': '**Waiting**: on the list, with no work under way.',
    'studied': '**Studied**: the feasibility study is done, and the machine is not in the converter yet.',
}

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


def performance_note(pairs: set[tuple[str, str]]) -> str:
    """The legend under the README's table (Arthur, 20 Nov 2026)."""
    versions = ''
    if len(pairs) == 1:
        new, old = next(iter(pairs))
        versions = f' ({new} against {old} here)'
    return ("**CPU per frame**: the host's computing time for one frame of a game in solo on the reference PC "
            f"([PERFORMANCE.md]({PERFORMANCE_ANCHOR})), not latency. « Win » is Windows 11, « Linux » is WSL2 on the same PC. In "
            f"parentheses, the change from the previous version timed the same day{versions}; a minus sign means faster. A 60 Hz frame lasts "
            "16.7 ms, and other PCs differ.")


# The README's heading row of each family (console_menu.FAMILIES).
FAMILY_HEADINGS = {'home': 'Home consoles', 'handheld': 'Handhelds', 'arcade': 'Arcade', 'computer': 'Computers', 'adventure': 'Adventure'}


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


def short(text: str) -> str:
    """The short form for the README: one line per machine (linked to its page), its status and its bar, by family (home consoles,
    handhelds, arcade, computers, adventure: console_menu.FAMILIES, Arthur, 15 December 2026) each under its heading row, the
    machines still in development last, then the notes."""
    pages = read_pages(text)
    multiplayer = multiplayer_facts()
    cpu, compared = performance_facts()
    lines = ['| System | Status | Qualification | Multiplayer | CPU per frame |', '| --- | --- | --- | --- | --- |']
    from retrorecomp.console_menu import FAMILIES, FAMILY
    rank = lambda machine: FAMILIES.index(FAMILY.get(machine, 'home'))
    # By family, then by name, the experimental machines after the supported ones (Arthur, 14 Nov 2026); an emulated category is
    # a family of its own (Adventure), last.
    ordered = sorted(gauges(text), key=lambda row: (rank(row['id']), row['status'] == 'experimental', row['name'].casefold()))
    # A machine no installation lists yet (SystemProfile.developer_only) is in development for the README's reader: nothing is offered.
    from retrorecomp.systems import ALL_PROFILES
    unlisted = {profile.id for profile in ALL_PROFILES if profile.developer_only and profile.status == 'experimental'}
    def rough(name: str) -> str:
        percent = COMING_PROGRESS.get(name)
        if percent is None:
            return 'no figure yet' if name in WITHOUT_FIGURE else 'not started'
        filled = int(percent / 100 * README_CELLS + 0.5)
        return f"`{'█' * filled}{'░' * (README_CELLS - filled)}` ~{percent} % †"

    coming = [row['name'] for row in ordered if row['id'] in unlisted]
    shown = [(rank(row['id']), row) for row in ordered if row['id'] not in unlisted]
    shown += [(rank(console), (console, name, status)) for console, name, status in emulated_categories()]
    heading = None
    for family, row in shown:
        if family != heading:
            heading = family
            lines.append(f"| **{FAMILY_HEADINGS[FAMILIES[family]]}** | | | | |")
        if isinstance(row, tuple):
            console, name, status = row
            lines.append(f"| **[{name}](docs/{EMULATED_PAGES[console]})** | {status} | outside this list: emulated, 0 % native code "
                         f"| {multiplayer.get(console, 'not offered')} | {cpu.get(console, 'not measured')} |")
            continue
        mark = '\\*' if row['id'] in EMULATOR_CORE + EXPERIMENTAL_ON_CORE else ''
        status = row['status']
        filled = int(row['percent'] / 100 * README_CELLS + 0.5)
        bar = '█' * filled + '░' * (README_CELLS - filled)
        lines.append(f"| [{row['name']}](docs/{pages[row['id']]}){mark} | {status} | `{bar}` {row['percent']} % "
                     f"| {multiplayer.get(row['id'], 'not offered')} | {cpu.get(row['id'], 'not measured')} |")
    waiting = {**dict.fromkeys(coming, 'in development'), **COMING_MACHINES}
    if waiting:
        lines.append('| **In development** | | | | |')
    for name, status in waiting.items():
        lines.append(f"| [{name}]({COMING_ANCHOR}) | {status} | {rough(name)} | — | — |")
    lines += ['',
              EMULATOR_CORE_NOTE,
              '',
              MULTIPLAYER_NOTE,
              '',
              *(legend for status, legend in COMING_LEGEND.items() if status in waiting.values()),
              *(['', COMING_PROGRESS_NOTE] if any(name in COMING_PROGRESS for name in waiting) else []),
              '',
              '**Qualification**, approximate: the share of the gates that apply to a machine that are met (half a point for a',
              f'partial one), drawn from the matrix of [QUALIFICATION.md]({ANCHOR}). It is not a quality score, it mixes none of the five',
              "measures, and it never decides a status: leaving the experimental status is the owner's own decision.",
              '',
              performance_note(compared) + performance_remarks()]
    return '\n'.join(lines)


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
                               *((REPO / name, page, counted(name, page)) for name, page in _counted_pages())):
            name = path.relative_to(REPO).as_posix()
            if new != old:
                path.write_text(new, encoding='utf-8', newline='')
                print(f'{name}: rewritten')
            else:
                print(f'{name}: already in agreement')
        return 0
    bad = []
    if current_block(text) != render(text):
        bad.append('docs/QUALIFICATION.md')
    if not readme_in_agreement(readme_text, text):
        bad.append('README.md')
    if bad:
        print(f"{', '.join(bad)}: the block between the qualification-gauges markers does not match the matrix; "
              'run python tools/qualification_gauges.py --write')
        return 1
    stale = [name for name, page in (('README.md', readme_text), *_counted_pages()) if counted(name, page) != page]
    if stale:
        print(f"{', '.join(stale)}: the number of recompiled machines is not the registry's ({recompiled_count()}); "
              'run python tools/qualification_gauges.py --write')
        return 1
    print('docs/QUALIFICATION.md and README.md: the gauges match the matrix in letters')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
