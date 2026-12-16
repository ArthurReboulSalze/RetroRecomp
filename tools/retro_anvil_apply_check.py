"""Check Retro-Anvil's own `git apply` (retrorecomp/anvil_git.py) against git's, and the pinned sources' export attributes.

The kit's git applies the patches the converter carries on a computer without git (SteamOS). This tool, run where git is
installed (Linux, WSL or Windows), applies every patch series with git and with the front, each on its own copy of the pinned
tree (`git archive` of the pin, as GitHub's archive gives it), and compares the two trees file by file (bytes and executable
bits). It then tries cases where the two could part (a CRLF file under an LF patch, a last line without its newline, a hunk
moved down the file) and checks that both refuse or both give the same bytes. Last, it lists the `export-ignore` and
`export-subst` attributes of the pinned upstreams: a GitHub archive leaves out the files of the first and rewrites the second,
so a checkout of the front can differ from a git checkout there.

    python -B tools/retro_anvil_apply_check.py --deps <a .deps whose checkouts are at their pins> [--saturn <saturnllr checkout>]

Exit 0 when everything agrees, 1 otherwise. Reads the checkouts only; writes in a temporary folder.
"""
from __future__ import annotations

import argparse
import io
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp import anvil_git, upstreams  # noqa: E402
from retrorecomp.anvil_git import GitFrontError  # noqa: E402


def git(folder: Path, *arguments: str, binary: bool = False):
    done = subprocess.run(['git', '-c', 'safe.directory=*', '-c', 'core.autocrlf=false', '-c', 'core.eol=lf', '-C', str(folder), *arguments],
                          capture_output=True, check=True)
    return done.stdout if binary else done.stdout.decode('utf-8', 'replace')


def export(repo: Path, revision: str, destination: Path, inside: str = '') -> None:
    """The files of `revision` as `git archive` gives them (GitHub's archive of a commit follows the same attributes)."""
    data = git(repo, 'archive', '--format=tar', revision, binary=True)
    with tarfile.open(fileobj=io.BytesIO(data), mode='r:') as archive:
        archive.extractall(destination / inside if inside else destination, filter='tar')


def tree(root: Path) -> dict[str, tuple[bytes, bool]]:
    found = {}
    for path in sorted(root.rglob('*')):
        if path.is_file() and not path.is_symlink():
            found[path.relative_to(root).as_posix()] = (path.read_bytes(), bool(path.stat().st_mode & 0o111))
    return found


def compare(left: Path, right: Path) -> list[str]:
    a, b = tree(left), tree(right)
    problems = [f'only with git: {name}' for name in sorted(set(a) - set(b))]
    problems += [f'only with the front: {name}' for name in sorted(set(b) - set(a))]
    problems += [f'differs: {name}' for name in sorted(set(a) & set(b)) if a[name][0] != b[name][0]]
    return problems


def apply_git(root: Path, patch: Path, directory: str = '') -> str | None:
    """None when git applies it, else git's message."""
    done = subprocess.run(['git', 'apply', '--whitespace=nowarn', *([f'--directory={directory}'] if directory else []), str(patch)],
                          cwd=root, capture_output=True, text=True)
    return None if done.returncode == 0 else (done.stderr.strip() or 'refused')


def apply_front(root: Path, patch: Path, directory: str = '') -> str | None:
    try:
        anvil_git.apply_patch(root, patch.read_bytes(), directory=directory)
        return None
    except GitFrontError as error:
        return str(error)


def check_series(name: str, make_tree, series: list[tuple[Path, str]], work: Path) -> list[str]:
    """Both appliers on two copies of the same pinned tree, patch after patch; the trees compared after each."""
    left, right = work / f'{name}-git', work / f'{name}-front'
    make_tree(left)
    make_tree(right)
    problems = []
    for patch, directory in series:
        by_git, by_front = apply_git(left, patch, directory), apply_front(right, patch, directory)
        if (by_git is None) != (by_front is None):
            problems.append(f'{name}: {patch.name}: git {"applies" if by_git is None else "refuses"}, the front '
                            f'{"applies" if by_front is None else "refuses (" + by_front + ")"}')
            break
        problems += [f'{name}: after {patch.name}: {line}' for line in compare(left, right)]
    print(f'{name}: {len(series)} patches, {"the same trees" if not problems else str(len(problems)) + " differences"}')
    return problems


# Cases where a lenient applier could part from git: (name, file bytes, patch bytes).
CASES = (
    ('a CRLF file under an LF patch', b'one\r\ntwo\r\nthree\r\n',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n three\n'),
    ('an LF file under a CRLF patch', b'one\ntwo\nthree\n',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -1,3 +1,3 @@\n one\r\n-two\r\n+TWO\r\n three\r\n'),
    ('a last line without its newline, the patch with one', b'one\ntwo\nthree',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n three\n'),
    ('a last line without its newline, said by the patch', b'one\ntwo\nthree',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -1,3 +1,3 @@\n one\n-two\n+TWO\n three\n'
     b'\\ No newline at end of file\n'),
    ('a CRLF file under a CRLF patch', b'one\r\ntwo\r\nthree\r\n',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -1,3 +1,3 @@\n one\r\n-two\r\n+TWO\r\n three\r\n'),
    ('a hunk moved down the file', b'x\ny\nz\none\ntwo\nthree\nfour\nfive\nsix\n',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -1,6 +1,6 @@\n one\n two\n three\n-four\n+FOUR\n five\n six\n'),
    ('a hunk moved down the file, not at line 1', b'x\ny\na\none\ntwo\nthree\nfour\nfive\nsix\nz\n',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -2,6 +2,6 @@\n one\n two\n three\n-four\n+FOUR\n five\n six\n'),
    ('a short context at the start of the file, the lines moved down', b'x\none\ntwo\nthree\nfour\n',
     b'diff --git a/f.txt b/f.txt\n--- a/f.txt\n+++ b/f.txt\n@@ -1,2 +1,2 @@\n-one\n+ONE\n two\n'),
)


def check_cases(work: Path) -> list[str]:
    problems = []
    for index, (name, content, patch_bytes) in enumerate(CASES):
        results = []
        for side, applier in (('git', apply_git), ('front', apply_front)):
            folder = work / f'case{index}-{side}'
            folder.mkdir()
            (folder / 'f.txt').write_bytes(content)
            patch = work / f'case{index}.patch'
            patch.write_bytes(patch_bytes)
            refused = applier(folder, patch)
            results.append(None if refused else (folder / 'f.txt').read_bytes())
        same = results[0] == results[1]
        print(f'case: {name}: git {"refuses" if results[0] is None else "applies"}, the front '
              f'{"refuses" if results[1] is None else "applies"}{"" if same else "  <-- DIFFERS"}')
        if not same:
            problems.append(f'case: {name}')
    return problems


def export_attributes(deps: Path, also: list[Path]) -> list[str]:
    """Every `export-ignore` / `export-subst` line of the pinned upstreams' .gitattributes, at their pins."""
    found = []
    for upstream in upstreams.all_upstreams():
        revision = upstreams.read_pin(upstream.pin) or ''
        if not upstream.checkout or len(revision) != 40:
            continue
        folder = next((base / upstream.checkout for base in (deps, *also) if (base / upstream.checkout).exists()), None)
        if folder is None:
            print(f'attributes: {upstream.repo}: no checkout here, not read')
            continue
        try:
            names = [name for name in git(folder, 'ls-tree', '-r', '--name-only', revision).splitlines()
                     if name.rsplit('/', 1)[-1] == '.gitattributes']
        except subprocess.CalledProcessError:
            print(f'attributes: {upstream.repo}: the pin is not in {folder}, not read')
            continue
        for name in names:
            for line in git(folder, 'show', f'{revision}:{name}').splitlines():
                if 'export-ignore' in line or 'export-subst' in line:
                    found.append(f'{upstream.repo}: {name}: {line.strip()}')
    for line in found:
        print('attributes:', line)
    print(f'attributes: {len(found)} export lines')
    return found


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--deps', type=Path, required=True, help='a .deps whose checkouts are at their pins (read only)')
    parser.add_argument('--also', type=Path, action='append', default=[], help='another .deps, for a checkout the first lacks')
    parser.add_argument('--saturn', type=Path, help='a saturnllr checkout holding its pin (its patches are checked too)')
    arguments = parser.parse_args()
    from retrorecomp import saturn_engine, scummvm_build
    problems = []
    with tempfile.TemporaryDirectory() as temp:
        work = Path(temp)
        scummvm = next((base / 'scummvm' for base in (arguments.deps, *arguments.also) if (base / 'scummvm').exists()), None)
        if scummvm is not None:
            series = [(patch, '') for patch in sorted(scummvm_build.PATCH_DIRECTORY.glob('*.patch'))]
            problems += check_series('ScummVM', lambda root: export(scummvm, scummvm_build.SCUMMVM_REV, root), series, work)
        else:
            print('ScummVM: no checkout here, not checked')
        if arguments.saturn is not None:
            def saturn_tree(root: Path) -> None:
                export(arguments.saturn, saturn_engine.ENGINE_COMMIT, root)
                for line in git(arguments.saturn, 'ls-tree', '-r', saturn_engine.ENGINE_COMMIT).splitlines():
                    meta, path = line.split('\t', 1)
                    if meta.split()[1] == 'commit':
                        export(arguments.saturn / path, meta.split()[2], root, path)
            series = [(saturn_engine.PATCHES / name, folder) for name, folder in saturn_engine.SERIES]
            problems += check_series('Saturn', saturn_tree, series, work)
        problems += check_cases(work)
        export_attributes(arguments.deps, arguments.also)
    for line in problems:
        print('PROBLEM:', line)
    print('all agree' if not problems else f'{len(problems)} problems')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())
