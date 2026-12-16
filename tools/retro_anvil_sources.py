"""Write assets/anvil-sources.json: what Retro-Anvil's git (retrorecomp/anvil_git.py) accepts from a GitHub archive.

For every pinned upstream that a conversion checks out (`upstreams.all_upstreams()` with a checkout folder) and, inside it,
every submodule at the commit its tree records (recursively), the entry `<owner/name>@<commit>` holds the digest of the
commit's tree as `git archive` gives it (the same entries GitHub's archive of that commit holds) and the submodules
(path, URL, commit). ScummVM and FreeType, cloned by tag, also get their tag. Read from real git checkouts with local
git commands only (no network): `--deps` names a `.deps` whose checkouts are at their pins (the main checkout's).

Run after a pin moves; tests/test_anvil_git.py fails while a pin has no entry.

    python -B tools/retro_anvil_sources.py --deps <a .deps whose checkouts are at their pins> [--also <another .deps>] [--check]
"""
from __future__ import annotations

import argparse
import io
import json
import re
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import upstreams  # noqa: E402
from retrorecomp.anvil_git import SOURCES_SCHEMA, archive_digest, github_repo, resolve_url, sources_path  # noqa: E402

COMMIT = re.compile(r'[0-9a-f]{40}')


def git(folder: Path, *arguments: str, binary: bool = False):
    # No line-end conversion: GitHub makes its archives with git's defaults, and core.autocrlf (true on Windows) would turn
    # LF into CRLF in `git archive` (measured: every digest differed).
    result = subprocess.run(['git', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', '-C', str(folder), *arguments],
                            capture_output=True, check=True)
    return result.stdout if binary else result.stdout.decode('utf-8')


def submodules(folder: Path, repo: str, revision: str) -> list[dict]:
    """(path, url, commit) of the submodules the commit records."""
    recorded = {}
    for line in git(folder, 'ls-tree', '-r', revision).splitlines():
        meta, path = line.split('\t', 1)
        mode, kind, commit = meta.split()
        if mode == '160000':
            recorded[path] = commit
    if not recorded:
        return []
    try:
        text = git(folder, 'show', f'{revision}:.gitmodules')
    except subprocess.CalledProcessError:
        text = ''                     # a recorded commit with no .gitmodules entry: git itself cannot update it
    urls, current = {}, None
    for line in text.splitlines():
        line = line.strip()
        if line.startswith('path'):
            current = line.split('=', 1)[1].strip()
        elif line.startswith('url') and current is not None:
            urls[current] = line.split('=', 1)[1].strip()
    return [{'path': path, 'url': resolve_url(f'https://github.com/{repo}', urls[path]) if path in urls else '',
             'revision': commit} for path, commit in sorted(recorded.items())]


def describe(folder: Path, repo: str, revision: str, entries: dict, missing: list) -> None:
    key = f'{repo}@{revision}'
    if key in entries:
        return
    try:
        data = git(folder, 'archive', '--format=tar', '--prefix=t/', revision, binary=True)
    except subprocess.CalledProcessError:
        missing.append(f'{key}: not in {folder}')
        return
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
        digest, count = archive_digest(archive)
    modules = submodules(folder, repo, revision)
    # What `git describe --always --tags --long` says of the commit: SDL writes it into its library (SDL_REVISION).
    described = git(folder, 'describe', '--always', '--tags', '--long', revision).strip()
    entries[key] = {'digest': digest, 'files': count, 'describe': described, 'submodules': modules}
    for module in modules:
        if not module['url']:
            continue
        inner = github_repo(module['url'])
        if inner is None:
            missing.append(f'{key}: submodule {module["path"]} is not on GitHub ({module["url"]})')
            continue
        describe(folder / module['path'], inner, module['revision'], entries, missing)


def _at(folder: Path, revision: str) -> bool:
    try:
        git(folder, 'cat-file', '-e', revision + '^{commit}')
        return True
    except (subprocess.CalledProcessError, OSError):
        return False


def build(deps: Path, also: list[Path] = ()) -> tuple[dict, list[str]]:
    entries, missing, tags = {}, [], {}
    for upstream in upstreams.all_upstreams():
        revision = upstreams.read_pin(upstream.pin) or ''
        if not upstream.checkout or not COMMIT.fullmatch(revision):
            continue
        folders = [folder / upstream.checkout for folder in (deps, *also)]
        found = next((folder for folder in folders if _at(folder, revision)), folders[0])
        describe(found, upstream.repo, revision, entries, missing)
    from retrorecomp import scummvm_build as scummvm
    for url, tag, revision in ((scummvm.SCUMMVM_URL, scummvm.SCUMMVM_TAG, scummvm.SCUMMVM_REV),
                               (scummvm.FREETYPE_URL, scummvm.FREETYPE_TAG, scummvm.FREETYPE_REV)):
        tags[f'{github_repo(url)}@{tag}'] = revision
    return {'schema': SOURCES_SCHEMA, 'sources': dict(sorted(entries.items())), 'tags': dict(sorted(tags.items()))}, missing


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--deps', type=Path, required=True, help='a .deps folder whose checkouts are at their pins')
    parser.add_argument('--also', type=Path, action='append', default=[],
                        help='another .deps to read a checkout the first one lacks (read only)')
    parser.add_argument('--check', action='store_true', help='compare with the file instead of writing it')
    arguments = parser.parse_args()
    value, missing = build(arguments.deps, arguments.also)
    text = json.dumps(value, indent=1, sort_keys=False) + '\n'
    for line in missing:
        print('missing:', line, file=sys.stderr)
    if arguments.check:
        same = sources_path().read_text(encoding='utf-8') == text
        print('up to date' if same else 'differs')
        return 0 if same else 1
    sources_path().write_text(text, encoding='utf-8', newline='\n')
    print(f'{len(value["sources"])} sources, {len(missing)} submodules not read (not checked out in the given folders)')
    return 0


if __name__ == '__main__':
    sys.exit(main())
