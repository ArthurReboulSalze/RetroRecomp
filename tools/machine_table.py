"""The coloured table of the machines, for README.md and for docs/MACHINES.md (Arthur, 28 December 2026).

GitHub shows no colour in a Markdown table, so the bars, the statuses and the multiplayer dots are small pictures in `MEDIAS/table/`,
drawn here. Everything else is text: a name links to the machine's page, and the percentage stands beside its bar. One table per family
(console_menu.FAMILIES), of the same column widths. The facts come from tools/qualification_gauges.py, which writes and checks both pages.
"""
from __future__ import annotations

import re
from html import escape
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FOLDER = 'MEDIAS/table'
PUBLIC_FILES = 'tools/public-files.txt'
PAGE = 'docs/MACHINES.md'
WIDTHS = (196, 112, 148, 200, 98, 84)       # with their margins: GitHub gives a README 838 points
TITLES = ('Machine', 'Status', 'Qualification', 'Multiplayer', 'Windows', 'Linux')
BAR = 72
HIGH, GOOD = 95, 90                         # from here on the bar is green, then light green; amber under
GREEN, LIGHT, AMBER, EMPTY = '#3fb950', '#7bc043', '#d4a72c', '#8b949e'


def colour(percent: int) -> str:
    return GREEN if percent >= HIGH else LIGHT if percent >= GOOD else AMBER


def _svg(width: int, height: int, body: str) -> str:
    return f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}">{body}</svg>\n'


def bar(percent: int) -> str:
    """The bar of a percentage. Its empty part is half clear, so that it reads on GitHub's light and dark pages."""
    full = max(10, round(BAR * percent / 100)) if percent else 0
    return _svg(BAR, 10, f'<rect width="{BAR}" height="10" rx="5" fill="{EMPTY}" fill-opacity=".35"/>'
                         + (f'<rect width="{full}" height="10" rx="5" fill="{colour(percent)}"/>' if full else ''))


def pill(word: str, back: str) -> str:
    return _svg(86, 20, f'<rect width="86" height="20" rx="10" fill="{back}"/><text x="43" y="14" text-anchor="middle" fill="#fff" '
                        f'font-family="-apple-system,Segoe UI,Helvetica,Arial,sans-serif" font-size="12" font-weight="600">{word}</text>')


def dot(fill: str) -> str:
    return _svg(10, 10, f'<circle cx="5" cy="5" r="4.5" fill="{fill}"/>')


def pictures(rows: list[dict]) -> dict[str, str]:
    """{file name: its SVG} of every picture the table shows."""
    found = {'supported.svg': pill('supported', '#238636'), 'experimental.svg': pill('experimental', '#9e6a03'),
             'advanced.svg': dot('#58a6ff'), 'standard.svg': dot(EMPTY)}
    found.update({f'bar-{row["percent"]}.svg': bar(row['percent']) for row in rows if row['status'] == 'supported' and not row['emulated']})
    return found


def _picture(name: str, alt: str, up: str) -> str:
    return f'<img src="{up}{FOLDER}/{name}" alt="{alt}">'


def _multiplayer(cell: str, advanced: str, up: str) -> str:
    if cell == 'not offered':
        return '–'
    kind = 'Advanced' if cell.startswith(advanced) else 'Standard'
    return _picture(f'{kind.lower()}.svg', '', up) + f'&nbsp;{kind}' + (' + link&nbsp;cable' if 'link cable' in cell else '')


def _times(cell: str) -> tuple[str, str]:
    """(Windows, Linux) from the « Win 0.29 ms (−13 %) · Linux 0.31 ms » of performance_facts; the changes stay in PERFORMANCE.md."""
    found = dict(re.findall(r'(Win|Linux) ([\d.]+) ms', cell))
    return tuple(f'{found[system]}&nbsp;ms' if system in found else '–' for system in ('Win', 'Linux'))


def tables(rows: list[dict], headings: list[str], advanced: str, up: str = '', docs: str = 'docs/', level: str = '###') -> str:
    """One table per family. `rows`: id, name, page, status, percent, family (a rank of `headings`), starred, emulated, multiplayer and cpu;
    `up` and `docs`: the way from the page to the repository's root and to docs/."""
    out = []
    for family, heading in enumerate(headings):
        mine = [row for row in rows if row['family'] == family]
        if not mine:
            continue
        out += [f'{level} {heading}', '', '<table>', '<tr>' + ''.join(
            f'<th width="{width}" align="{"right" if title in ("Windows", "Linux") else "left"}">{title}</th>' for title, width in zip(TITLES, WIDTHS)) + '</tr>']
        for row in mine:
            name = f'<a href="{docs}{row["page"]}">{escape(row["name"])}</a>' + ('&nbsp;*' if row['starred'] else '')
            if row['emulated']:
                progress = 'emulated, 0&nbsp;% native&nbsp;code'
            elif row['status'] != 'supported':
                progress = 'to come'
            else:
                progress = _picture(f'bar-{row["percent"]}.svg', '', up) + f'&nbsp;&nbsp;<b>{row["percent"]}&nbsp;%</b>'
            windows, linux = _times(row['cpu'])
            out.append(f'<tr><td>{name}</td><td>{_picture(row["status"] + ".svg", row["status"], up)}</td><td>{progress}</td>'
                       f'<td>{_multiplayer(row["multiplayer"], advanced, up)}</td><td align="right">{windows}</td><td align="right">{linux}</td></tr>')
        out += ['</table>', '']
    return '\n'.join(out).rstrip('\n')


def _list_as_public(names) -> None:
    """tools/public-files.txt with exactly these pictures of the table, in its one form."""
    from tools.prepare_publication import public_list_text
    path = REPO / PUBLIC_FILES
    others = [line for line in path.read_text(encoding='utf-8').splitlines() if not line.startswith(FOLDER + '/')]
    path.write_text('\n'.join([*others, *(f'{FOLDER}/{name}' for name in names)]) + '\n', encoding='utf-8', newline='\n')
    path.write_text(public_list_text(path), encoding='utf-8', newline='\n')


def stale_pictures(rows: list[dict]) -> list[str]:
    """The pictures that are missing, different or no longer used, and the public list when it does not name them."""
    wanted, folder = pictures(rows), REPO / FOLDER
    there = {path.name: path.read_text(encoding='utf-8') for path in folder.glob('*.svg')}
    bad = [f'{FOLDER}/{name}' for name in sorted({*wanted, *there}) if wanted.get(name) != there.get(name)]
    listed = {line for line in (REPO / PUBLIC_FILES).read_text(encoding='utf-8').splitlines() if line.startswith(FOLDER + '/')}
    return bad + ([PUBLIC_FILES] if listed != {f'{FOLDER}/{name}' for name in wanted} else [])


def write_pictures(rows: list[dict]) -> list[str]:
    """Draws them, takes away the ones no machine uses, and lists them as public. The names of what changed."""
    changed = stale_pictures(rows)
    wanted, folder = pictures(rows), REPO / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    for path in folder.glob('*.svg'):
        if path.name not in wanted:
            path.unlink()
    for name, svg in wanted.items():
        (folder / name).write_text(svg, encoding='utf-8', newline='\n')
    if PUBLIC_FILES in changed:
        _list_as_public(wanted)
    return changed
