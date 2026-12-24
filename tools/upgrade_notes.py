"""The change notes of the release being prepared: one file each in docs/upgrades/, joined into docs/UPGRADES.md at release.

    python -B tools/upgrade_notes.py --new "Mega Drive: what changed (1.15.7)"    starts a note and prints its path
    python -B tools/upgrade_notes.py                                              lists the notes that wait (--text: the joined page)
    python -B tools/upgrade_notes.py --write                                      at release: joins them into the page, removes them

A note is one section of docs/UPGRADES.md: its first line is the `## ` title. Its links are written as on that page
(`GAME_STATES.md#...`, from docs/). Its file name is the day and the title, `2026-12-22-mega-drive-what-changed-1157.md`, so two
branches never choose the same one. The joined page has the notes at its marker line (MARKER), after the rules and above the sections of the
last release, the highest file name first (the newest first). Every check of the page (tools/check_doc_links.py, tests/test_upgrade_notes.py) reads the joined text.
"""
from __future__ import annotations

import argparse
import datetime
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PAGE = 'docs/UPGRADES.md'
FOLDER = 'docs/upgrades'
# Where the notes are joined: this line of the page, once, after its rules.
MARKER = '<!-- The change notes of docs/upgrades/ are joined below this line, the newest first (tools/upgrade_notes.py). -->'
NAME = re.compile(re.escape(FOLDER) + r'/\d{4}-\d{2}-\d{2}-[a-z0-9]+(?:-[a-z0-9]+)*\.md')
FENCE = re.compile(r'\s*(```|~~~)')


def is_fragment(name: str) -> bool:
    """True for the path of a note (its folder also holds README.md, which is not one)."""
    return NAME.fullmatch(name) is not None


def fragments(root: Path = ROOT) -> list[str]:
    """The notes that wait, in the order they are joined. A Markdown file of the folder that is not named as a note is an error."""
    names = sorted((f'{FOLDER}/{path.name}' for path in (root / FOLDER).glob('*.md') if path.name != 'README.md'), reverse=True)
    if wrong := [name for name in names if not is_fragment(name)]:
        raise ValueError(f'not named <year>-<month>-<day>-<title>.md: {", ".join(wrong)}')
    return names


def sections(text: str) -> list[int]:
    """Where each `## ` section of a page starts, outside the code blocks: at its title, or at the comment line just above it."""
    found, position, fenced, comment = [], 0, False, None
    for line in text.splitlines(keepends=True):
        if FENCE.match(line):
            fenced = not fenced
        elif not fenced and line.startswith('## '):
            found.append(position if comment is None else comment)
        comment = position if line.startswith('<!--') and line.rstrip().endswith('-->') else None
        position += len(line)
    return found


def read_note(root: Path, name: str) -> str:
    text = (root / name).read_text(encoding='utf-8')
    if sections(text) != [0] or not text.endswith('\n'):
        raise ValueError(f'{name}: a note is one section, from its « ## » title to a final newline')
    return text


def joined(root: Path = ROOT) -> str:
    """docs/UPGRADES.md with the notes that wait, as the release will have it."""
    page = (root / PAGE).read_text(encoding='utf-8')
    notes = ''.join(read_note(root, name) + '\n' for name in fragments(root))
    if not notes:
        return page
    before, line, after = page.partition(f'\n{MARKER}\n\n')
    if not line or MARKER in after:
        raise ValueError(f'{PAGE}: one line « {MARKER} », followed by an empty one, says where the notes are joined')
    return before + line + notes + after


def write(root: Path = ROOT) -> list[str]:
    """Join the notes into the page and remove their files; their names."""
    names, text = fragments(root), joined(root)
    if names:
        (root / PAGE).write_bytes(text.encode('utf-8'))
        for name in names:
            (root / name).unlink()
    return names


def slug(title: str) -> str:
    """A title as a file name: its ASCII words, cut at a whole one before 80 characters."""
    words, name = re.findall(r'[a-z0-9]+', re.sub(r"['’.]", '', title.lower())), ''
    for word in words:
        if name and len(name) + len(word) >= 80:
            break
        name += ('-' if name else '') + word
    return name


def new(title: str, root: Path = ROOT, day: datetime.date | None = None) -> Path:
    path = root / FOLDER / f'{day or datetime.date.today()}-{slug(title)}.md'
    if not slug(title) or path.exists():
        raise ValueError(f'{path.name}: ' + ('exists already' if path.exists() else 'the title has no word'))
    path.write_bytes(f'## {title}\n\n- **What moves:** no stamp.\n'.encode('utf-8'))
    return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    action = parser.add_mutually_exclusive_group()
    action.add_argument('--new', metavar='TITLE', help='start a note')
    action.add_argument('--text', action='store_true', help='print the joined page')
    action.add_argument('--write', action='store_true', help='at release: join the notes into the page and remove their files')
    options = parser.parse_args(argv)
    if options.new:
        print(new(options.new).relative_to(ROOT).as_posix())
    elif options.text:
        sys.stdout.buffer.write(joined().encode('utf-8'))
    elif options.write:
        print(f'{len(write())} notes joined into {PAGE}')
    else:
        joined()        # each note has its form
        print('\n'.join([*fragments(), f'{len(fragments())} notes wait for the release']))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
