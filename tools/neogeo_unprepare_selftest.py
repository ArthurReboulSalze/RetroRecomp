"""The files of a Neo Geo romset cut back out of its cartridge image (native/neogeo_unprepare.c), on made-up files (needs a C compiler, no ROM).

    python -B tools/neogeo_unprepare_selftest.py            one set for each kind of board of the pinned loader
    python -B tools/neogeo_unprepare_selftest.py SET...     these sets
    python -B tools/neogeo_unprepare_selftest.py --all      every set of the loader (most of an hour)

The loader prepares the made-up files as it prepares a player's; the helper reads the image; every byte it calls known must be the file's. A file
it cannot know whole is counted: the parts of a ROM no image holds. A bootleg whose bytes the loader mixes or patches may have a wrong byte, which
the converter refuses by the file's CRC-32 (and keeps that file beside a new game): counted, and no failure.
"""
from __future__ import annotations

from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import neogeo_unprepare
from retrorecomp.neogeo_catalogue import catalogue


def boards() -> list[str]:
    """The first set of each kind of board."""
    first = {}
    for row in catalogue():
        first.setdefault(row['board'], row['set'])
    return list(first.values())


def check(helper: Path, checks: Path, name: str) -> tuple[int, int, int]:
    """(files found whole, files partly known, files with a wrong byte) of one set."""
    with tempfile.TemporaryDirectory(prefix='rr-neo-check-') as folder:
        for command in ((checks, 'make', name), (helper, name, 'cartridge.neo')):
            subprocess.run([str(part) for part in command], cwd=folder, check=True, stdout=subprocess.DEVNULL)
        done = subprocess.run([str(checks), 'compare', name], cwd=folder, check=True, capture_output=True, text=True)
    return tuple(int(number) for number in done.stdout.split())


def main(arguments: list[str]) -> int:
    helper, checks = neogeo_unprepare.ensure_tool(), neogeo_unprepare.ensure_tool(checks=True)
    names = [row['set'] for row in catalogue()] if arguments == ['--all'] else arguments or boards()
    kinds = {row['set']: row['board'] for row in catalogue()}
    failed = 0
    for name in names:
        whole, partly, wrong = check(helper, checks, name)
        failed += bool(wrong) and not kinds.get(name, '').startswith('boot_')
        print(f'{name} ({kinds.get(name)}): {whole} whole, {partly} partly known, {wrong} wrong', flush=True)
    print(f'{len(names)} sets, {failed} failed')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main(sys.argv[1:]))
