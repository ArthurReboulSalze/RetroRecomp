"""Write licenses/Rust-window.md: the notices of the Rust crates compiled into the window (gui/), for Windows and Linux.

The crates and their versions come from Cargo (`cargo tree`, normal dependencies of the two release targets, Cargo.lock as it is);
each crate's own licence files are read from Cargo's registry cache, so run `cargo fetch` in gui/ first. Identical texts are
written once, with the crates that carry them. Run again after a dependency changes: tests/test_window_notices.py checks the page
names every crate of Cargo.lock that the window links."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'licenses/Rust-window.md'
TARGETS = ('x86_64-pc-windows-gnu', 'x86_64-unknown-linux-gnu')
LICENSE_WORDS = ('license', 'licence', 'copying', 'notice', 'copyright', 'authors')


def linked_crates() -> dict[tuple[str, str], str]:
    """{(name, version): licence expression} of every crate the window links on the two targets, the window itself excluded."""
    found = {}
    for target in TARGETS:
        lines = subprocess.run(['cargo', 'tree', '--locked', '--target', target, '-e', 'normal', '--prefix', 'none',
                                '--format', '{p}|{l}'], cwd=ROOT / 'gui', check=True, capture_output=True, text=True).stdout
        for line in lines.splitlines():
            package, _, licence = line.partition('|')
            name, version = package.split()[:2]
            if name != 'retro-recomp-gui':
                found[(name, version.lstrip('v'))] = licence.replace('(*)', '').strip()
    return found


def manifests() -> dict[tuple[str, str], dict]:
    data = json.loads(subprocess.run(['cargo', 'metadata', '--format-version', '1', '--locked'], cwd=ROOT / 'gui', check=True,
                                     capture_output=True, text=True).stdout)
    return {(package['name'], package['version']): package for package in data['packages']}


def licence_files(manifest: dict) -> list[Path]:
    folder = Path(manifest['manifest_path']).parent
    named = [folder / manifest['license_file']] if manifest.get('license_file') else []
    return named + sorted(path for path in folder.iterdir() if path.is_file() and path not in named
                          and path.name.lower().startswith(LICENSE_WORDS))


def build() -> str:
    crates, known = linked_crates(), manifests()
    texts: dict[str, tuple[str, list[str]]] = {}
    rows = []
    for (name, version), licence in sorted(crates.items()):
        manifest = known[(name, version)]
        files = licence_files(manifest)
        if not files:
            raise SystemExit(f'{name} {version}: no licence file in its package')
        labels = []
        for path in files:
            text = path.read_text(encoding='utf-8', errors='replace').strip()
            digest = hashlib.sha256(text.encode('utf-8')).hexdigest()[:12]
            texts.setdefault(digest, (text, []))[1].append(f'{name} {version} ({path.name})')
            labels.append(f'[{path.name}](#text-{digest})')
        source = manifest.get('repository') or f'https://crates.io/crates/{name}'
        rows.append(f'| {name} | {version} | {licence} | {source} | {", ".join(labels)} |')
    parts = ['# The window\'s Rust crates', '',
             'The window (`RetroRecomp-gui`, the program in `gui/`) is compiled from Retro-Recomp\'s own code (MIT) and the crates',
             'below, linked statically into it on Windows and Linux. Where a crate offers a choice of licences, Retro-Recomp uses it',
             'under the MIT licence where one is offered. Written by `tools/build_window_notices.py` from Cargo.lock and each',
             'crate\'s own licence files.', '',
             '| Crate | Version | Licence | Source | Notice |', '| --- | --- | --- | --- | --- |', *rows, '']
    for digest, (text, carriers) in sorted(texts.items(), key=lambda item: item[1][1][0]):
        parts += [f'## <a id="text-{digest}"></a>{carriers[0]}', '', 'Carried by: ' + ', '.join(carriers) + '.', '', '```text',
                  text.replace('```', "'''"), '```', '']
    return '\n'.join(parts)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true', help='fail when licenses/Rust-window.md is not what this would write')
    arguments = parser.parse_args()
    page = build()
    if arguments.check:
        if OUTPUT.read_text(encoding='utf-8') != page:
            print(f'{OUTPUT.relative_to(ROOT)} is out of date: run tools/build_window_notices.py', file=sys.stderr)
            return 1
        return 0
    OUTPUT.write_text(page, encoding='utf-8', newline='\n')
    print(OUTPUT.relative_to(ROOT))
    return 0


if __name__ == '__main__':
    sys.exit(main())
