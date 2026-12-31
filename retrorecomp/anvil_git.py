"""Retro-Anvil's `git`: the pinned upstream sources as archives, for a computer without git (SteamOS and its kin).

The kit puts a short `git` script on PATH (anvil.prepare_path) that hands every git command here
(`RetroRecomp.py _anvil-git ...`). It answers only the commands the converter's modules use to keep a pinned checkout
(clone, init, remote add, fetch, checkout, update-ref, rev-parse, status, cat-file, submodule update, ls-tree, clean, apply,
archive, describe) and serves each revision
from GitHub's archive of that commit (`codeload.github.com/<owner>/<repo>/tar.gz/<commit>`), with no history. Every
archive is checked against `assets/anvil-sources.json`: the digest of the files the commit holds (each path, whether it is
a link or an executable, and its bytes, from the archive's own entries) and its submodules, written by
`tools/retro_anvil_sources.py` from real git checkouts. An archive that does not give that tree is refused, so the files
a conversion compiles are the ones git would have checked out.

A checkout this front made carries `.git/retro-anvil.json` instead of a git repository. A checkout git made (an
existing `.deps`) is handed to the system's git (anvil.SYSTEM_GIT_VARIABLE) unchanged, `-c` options included. A revision the
sources file does not record (a pin moved before the file was written again) goes to the system's git when there is one:
the front's checkout becomes a git repository of the same remote (`git init`, `remote add`), the revision is fetched, and
the command runs there; without git it fails and says to install git. Any other command says it is not supported and
fails, so a future module that needs more fails clearly (tests/test_anvil_git.py lists the commands).

An interface module: it moves no stamp; the bytes it places are the pinned commit's, checked.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import re
import shutil
import sys
import tarfile
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

STATE = 'retro-anvil.json'
STATE_FORMAT = 1
SOURCES_SCHEMA = 1
ZERO = '0' * 40
ARCHIVE_URL = 'https://codeload.github.com/{repo}/tar.gz/{revision}'
DIGEST_LABEL = b'retro-anvil-tree-1\0'
_GITHUB = re.compile(r'^(?:https://|git@)github\.com[/:]([A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+?)(?:\.git)?/?$')


class GitFrontError(Exception):
    """A command this front cannot carry out; `code` is the exit status git would give."""

    def __init__(self, text: str, code: int = 128):
        super().__init__(text)
        self.code = code


class Unrecorded(GitFrontError):
    """A revision (or a tag) the sources file has no record of: the system's git takes it when there is one."""

    def __init__(self, text: str, revision: str = '', repo: str = ''):
        super().__init__(text)
        self.revision = revision
        self.repo = repo           # whose revision: the checkout's own, or a submodule's (update_submodules takes those)


# --------------------------------------------------------------------------- the tree digest (shared with the tool)

def member_kind(member: tarfile.TarInfo) -> str | None:
    """'l' (a link), 'x' (an executable file), 'f' (a file) or None (a folder, or anything git does not keep)."""
    if member.issym():
        return 'l'
    if member.isfile():
        return 'x' if member.mode & 0o111 else 'f'
    return None


def strip_top(name: str) -> str:
    """The path below an archive's single top folder (`<repo>-<commit>/` at GitHub, the tool's own prefix)."""
    return name.split('/', 1)[1] if '/' in name else ''


class TreeDigest:
    """SHA-256 of a tree given as (path, kind, bytes) entries in any order: sorted by path, then hashed."""

    def __init__(self):
        self.entries: dict[str, tuple[str, bytes]] = {}

    def add(self, path: str, kind: str, data: bytes) -> None:
        self.entries[path] = (kind, hashlib.sha256(data).digest())

    def hexdigest(self) -> str:
        digest = hashlib.sha256(DIGEST_LABEL)
        for path in sorted(self.entries):
            kind, data = self.entries[path]
            digest.update(path.encode('utf-8') + b'\0' + kind.encode('ascii') + b'\0' + data)
        return digest.hexdigest()


def archive_digest(archive: tarfile.TarFile) -> tuple[str, int]:
    """(digest, number of entries) of an archive of one commit, read from its entries, never from a disk."""
    tree = TreeDigest()
    for member in archive:
        kind, path = member_kind(member), strip_top(member.name)
        if kind is None or not path:
            continue
        if kind == 'l':
            tree.add(path, kind, member.linkname.encode('utf-8'))
        else:
            stream = archive.extractfile(member)
            tree.add(path, kind, stream.read() if stream else b'')
    return tree.hexdigest(), len(tree.entries)


# --------------------------------------------------------------------------- the pinned sources

def sources_path() -> Path:
    from .paths import ASSETS
    return ASSETS / 'assets' / 'anvil-sources.json'


def load_sources(path: Path | None = None) -> dict:
    try:
        value = json.loads((path or sources_path()).read_text(encoding='utf-8'))
    except (OSError, ValueError) as error:
        raise GitFrontError(f'Retro-Anvil: the list of pinned sources cannot be read ({error}).') from error
    if not isinstance(value, dict) or value.get('schema') != SOURCES_SCHEMA:
        raise GitFrontError('Retro-Anvil: the list of pinned sources has another format.')
    return value


def github_repo(url: str) -> str | None:
    """'owner/name' of a GitHub URL, else None."""
    found = _GITHUB.match(str(url).strip())
    return found.group(1) if found else None


def resolve_url(parent: str, url: str) -> str:
    """A submodule URL as git resolves it: a relative one (`../other.git`) is taken from the parent's URL."""
    if not url.startswith(('./', '../')):
        return url
    base = parent.rstrip('/')
    base = base[:-4] if base.endswith('.git') else base
    for part in url.split('/'):
        if part == '..':
            base = base.rsplit('/', 1)[0]
        elif part not in ('.', ''):
            base = f'{base}/{part}'
    return base


def source_entry(sources: dict, repo: str, revision: str) -> dict:
    entry = sources.get('sources', {}).get(f'{repo}@{revision}')
    if not isinstance(entry, dict):
        raise Unrecorded(f'Retro-Anvil has no record of {repo} at {revision[:12]}: only the pinned revisions are served. '
                         'Install git, or use the converter of the same release as this kit.', revision, repo)
    return entry


# --------------------------------------------------------------------------- one checkout

class Checkout:
    """A folder this front populated: its state lives in `.git/retro-anvil.json`."""

    def __init__(self, root: Path):
        self.root = root
        self.state_file = root / '.git' / STATE
        self.state = json.loads(self.state_file.read_text(encoding='utf-8')) if self.state_file.is_file() else {}

    @property
    def head(self) -> str:
        return self.state.get('head') or ''

    @property
    def repo(self) -> str:
        return self.state.get('repo', '')

    def save(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.state_file.with_suffix('.tmp')
        temporary.write_text(json.dumps({'format': STATE_FORMAT, **{k: v for k, v in self.state.items() if k != 'format'}},
                                        indent=1, sort_keys=True), encoding='utf-8')
        temporary.replace(self.state_file)

    @classmethod
    def create(cls, root: Path, url: str, repo: str) -> 'Checkout':
        (root / '.git').mkdir(parents=True, exist_ok=True)
        made = cls(root)
        made.state = {'url': url, 'repo': repo, 'head': '', 'fetched': [], 'files': {}}
        made.save()
        return made

    def archive_file(self) -> Path:
        return self.root / '.git' / 'retro-anvil-source.tar.gz'

    # -- populating -------------------------------------------------------------------------------------------------
    def checkout(self, revision: str, sources: dict, download=None) -> None:
        """Replace the tree with `revision`'s files, checked against its recorded digest."""
        entry = source_entry(sources, self.repo, revision)
        archive = self.archive_file()
        partial = archive.with_suffix('.partial')
        (download or fetch_archive)(ARCHIVE_URL.format(repo=self.repo, revision=revision), partial)
        try:
            with tarfile.open(partial, 'r:gz') as opened:
                digest, count = archive_digest(opened)
        except (tarfile.TarError, OSError, EOFError) as error:
            partial.unlink(missing_ok=True)
            raise GitFrontError(f'{self.repo}: the archive of {revision[:12]} cannot be read ({error}).') from error
        if digest != entry.get('digest') or count != entry.get('files'):
            partial.unlink(missing_ok=True)
            raise GitFrontError(f'{self.repo}: the archive of {revision[:12]} does not hold the pinned tree '
                                f'({count} files, digest {digest[:12]}; expected {entry.get("files")}, '
                                f'{str(entry.get("digest"))[:12]}). Nothing was changed.')
        partial.replace(archive)
        self.clear()
        self.state['files'] = self.extract(archive)
        self.state['head'] = revision
        self.state['submodules'] = entry.get('submodules', [])
        self.save()

    def clear(self) -> None:
        for item in self.root.iterdir():
            if item.name == '.git':
                continue
            if item.is_dir() and not item.is_symlink():
                shutil.rmtree(item, onexc=_writable)
            else:
                item.unlink()

    def extract(self, archive: Path, only: set | None = None) -> dict:
        """Unpack the archive below its top folder; the files it wrote, with their size and time, for `status`."""
        written = {}
        with tarfile.open(archive, 'r:gz') as opened:
            for member in opened:
                path = strip_top(member.name)
                if not path or member_kind(member) is None or (only is not None and path not in only):
                    continue
                member.name = path
                target = self.root / path
                if target.is_symlink() or target.is_file():
                    target.unlink()
                opened.extract(member, self.root, filter='data')
                info = os.lstat(target)
                written[path] = [info.st_size, info.st_mtime_ns]
        return written

    # -- reading ----------------------------------------------------------------------------------------------------
    def changed(self, includes=(), excludes=()) -> list[str]:
        """`status --porcelain --untracked-files=no` lines: tracked files edited or removed since they were placed."""
        lines = []
        for path, (size, mtime) in sorted(self.state.get('files', {}).items()):
            if includes and not any(_below(path, prefix) for prefix in includes):
                continue
            if any(_below(path, prefix) for prefix in excludes):
                continue
            try:
                info = os.lstat(self.root / path)
            except OSError:
                lines.append(f' D {path}')
                continue
            if info.st_size != size or info.st_mtime_ns != mtime:
                lines.append(f' M {path}')
        return lines


def _below(path: str, prefix: str) -> bool:
    prefix = prefix.strip('/')
    return prefix in ('', '.') or path == prefix or path.startswith(prefix + '/')


def _writable(function, path, _info):
    os.chmod(path, 0o700)
    function(path)


# The most an archive of one commit may weigh: far above any pinned source (VirtualC64, the largest measured, is 22 MB; ScummVM's
# tree a few hundred MB at most), so that a wrong answer or an endless stream never fills the disk.
MAX_ARCHIVE_BYTES = 1 << 30


def fetch_archive(url: str, destination: Path, attempts: int = 3, limit: int = MAX_ARCHIVE_BYTES) -> None:
    """Download `url` to `destination`; a refused or broken connection is tried again (a wrong tree never is). More than
    `limit` bytes (announced or received) is refused and nothing is kept."""
    from . import __version__, tls_roots
    # This process downloads by itself (the converter starts it for a conversion's git commands): it finds the system's
    # certificates as the converter does (tls_roots: SteamOS and other systems where OpenSSL cannot find its own).
    tls_roots.ensure()
    destination.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={'User-Agent': f'RetroRecomp/{__version__}'})
    for attempt in range(attempts):
        try:
            with urllib.request.urlopen(request, timeout=60) as response, destination.open('wb') as out:
                try:
                    announced = int(response.headers.get('Content-Length') or 0)
                except ValueError:
                    raise _TooLarge() from None             # a size that is no number: refused, as one too large
                if announced > limit:
                    raise _TooLarge()
                received = 0
                while block := response.read(1 << 20):
                    received += len(block)
                    if received > limit:
                        raise _TooLarge()
                    out.write(block)
            return
        except _TooLarge:
            destination.unlink(missing_ok=True)
            raise GitFrontError(f'Download refused: {url} is larger than {limit // 1048576} MB.') from None
        except (urllib.error.URLError, OSError) as error:
            if attempt == attempts - 1:
                destination.unlink(missing_ok=True)
                raise GitFrontError(f'Download failed: {url} ({getattr(error, "reason", error)}).') from error
            time.sleep(3 * (attempt + 1))


class _TooLarge(Exception):
    pass


# --------------------------------------------------------------------------- the commands

def find_root(start: Path) -> tuple[Path | None, str]:
    """(folder, 'anvil' | 'git') of the checkout holding `start`, or (None, '')."""
    for folder in (start, *start.parents):
        marker = folder / '.git'
        if (marker / STATE).is_file():
            return folder, 'anvil'
        if marker.is_file() or (marker / 'HEAD').is_file():
            return folder, 'git'
    return None, ''


def system_git() -> str:
    from .anvil import SYSTEM_GIT_VARIABLE
    return os.environ.get(SYSTEM_GIT_VARIABLE, '')


def hand_over(arguments: list[str], directory: Path, configs=()) -> int:
    """Run the system's git with the same command (a checkout git made, a clone of something not on GitHub), with the
    `-c name=value` options it was given (`configs`: the words after each -c)."""
    import subprocess
    program = system_git()
    if not program:
        raise GitFrontError('git is not installed, and Retro-Anvil serves only the pinned GitHub sources: '
                            + ' '.join(arguments[:3]))
    options = [word for value in configs for word in ('-c', value)]
    return subprocess.run([program, *options, *arguments], cwd=directory).returncode


def become_git(checkout: 'Checkout', revision: str, configs=()) -> None:
    """Make a front checkout a git repository of the same remote holding `revision` (fetched, not checked out), so that
    the system's git carries out the command the front could not (a revision the sources file does not record)."""
    url = checkout.state.get('url', '')
    if not url:
        raise GitFrontError('this checkout names no remote: nothing to fetch the revision from')
    for item in checkout.root.iterdir():
        if item.is_dir() and not item.is_symlink():
            shutil.rmtree(item, onexc=_writable)
        else:
            item.unlink()
    for arguments in (['init', '--quiet'], ['remote', 'add', 'origin', url], ['fetch', '--depth', '1', 'origin', revision]):
        if hand_over(arguments, checkout.root, configs):
            raise GitFrontError(f'git {arguments[0]} failed in {checkout.root} (the system git took over a revision '
                                f'Retro-Anvil has no record of: {revision[:12]})')


def _options(arguments: list[str], valued: tuple[str, ...]) -> tuple[dict, list[str]]:
    """Split git-style options from positional arguments; `valued` options take the next word."""
    options, positional, index = {}, [], 0
    while index < len(arguments):
        word = arguments[index]
        if word == '--':
            positional += ['--', *arguments[index + 1:]]
            break
        if word.startswith('--') and '=' in word:
            name, value = word.split('=', 1)
            options[name] = value
        elif word in valued:
            options[word] = arguments[index + 1] if index + 1 < len(arguments) else ''
            index += 1
        elif word.startswith('-') and len(word) > 1:
            options[word] = True
        else:
            positional.append(word)
        index += 1
    return options, positional


def command_clone(arguments: list[str], cwd: Path, sources: dict, out) -> int:
    options, positional = _options(arguments, ('--depth', '--branch', '-b', '--filter', '--origin', '-o'))
    positional = [word for word in positional if word != '--']
    if len(positional) != 2:
        raise GitFrontError('usage: git clone <url> <folder>')
    url, folder = positional
    target = Path(folder) if Path(folder).is_absolute() else cwd / folder
    repo = github_repo(url)
    if repo is None:
        return hand_over(['clone', *arguments], cwd)
    if target.exists() and any(target.iterdir()):
        raise GitFrontError(f"destination path '{folder}' already exists and is not an empty directory.")
    branch = options.get('--branch') or options.get('-b')
    if branch and f'{repo}@{branch}' not in sources.get('tags', {}):
        raise Unrecorded(f'Retro-Anvil has no record of {repo} {branch}.')
    target.mkdir(parents=True, exist_ok=True)
    made = Checkout.create(target, url, repo)
    if branch:
        made.checkout(sources['tags'][f'{repo}@{branch}'], sources)
    return 0


def command_checkout(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    options, positional = _options(arguments, ())
    if '--' in positional:
        paths = positional[positional.index('--') + 1:]
        if not checkout.archive_file().is_file():
            raise GitFrontError('nothing to restore: no revision is checked out')
        tracked = set(checkout.state.get('files', {}))
        wanted = {path for path in tracked if any(_below(path, prefix) for prefix in paths)}
        checkout.state['files'].update(checkout.extract(checkout.archive_file(), wanted))
        checkout.save()
        return 0
    revisions = [word for word in positional]
    if len(revisions) != 1:
        raise GitFrontError('usage: git checkout [--detach] <commit>')
    revision = revisions[0]
    if revision == checkout.head and checkout.state.get('files'):
        return 0
    if not re.fullmatch(r'[0-9a-f]{40}', revision):
        raise GitFrontError(f'Retro-Anvil checks out full commit ids only, not {revision!r}.')
    checkout.checkout(revision, sources)
    return 0


def command_fetch(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    _, positional = _options(arguments, ('--depth',))
    revisions = [word for word in positional[1:] if word != '--']
    for revision in revisions:
        source_entry(sources, checkout.repo, revision)          # a revision nobody pinned is refused here
        if revision not in checkout.state.setdefault('fetched', []):
            checkout.state['fetched'].append(revision)
    checkout.save()
    return 0


def command_rev_parse(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    for word in arguments:
        if word == '--is-shallow-repository':
            out.write('true\n')
        elif word == 'HEAD':
            out.write((checkout.head or ZERO) + '\n')
        elif word == '--show-toplevel':
            out.write(checkout.root.as_posix() + '\n')
        else:
            raise GitFrontError(f'rev-parse {word}: not supported by Retro-Anvil')
    return 0


def command_status(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    _, positional = _options(arguments, ())
    paths = positional[positional.index('--') + 1:] if '--' in positional else []
    excludes = [word[len(':(exclude)'):] for word in paths if word.startswith(':(exclude)')]
    includes = [word for word in paths if not word.startswith(':(')]
    for line in checkout.changed(includes, excludes):
        out.write(line + '\n')
    return 0


def command_cat_file(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    _, positional = _options(arguments, ())
    if not positional:
        raise GitFrontError('usage: git cat-file -e <commit>')
    revision = positional[0].split('^', 1)[0]
    return 0 if revision and (revision == checkout.head or revision in checkout.state.get('fetched', [])) else 1


def command_describe(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    """`describe --always --tags --long` of the checked-out commit, as git said it of that commit (recorded with its tree):
    SDL writes it into its library, so a library built from an archive is the one built from a clone."""
    options, positional = _options(arguments, ())
    if positional or set(options) != {'--always', '--tags', '--long'}:
        raise GitFrontError('describe: Retro-Anvil answers `describe --always --tags --long` only')
    entry = source_entry(sources, checkout.repo, checkout.head) if checkout.head else {}
    if not entry.get('describe'):
        raise GitFrontError('describe: no recorded description for this checkout', code=128)
    out.write(entry['describe'] + '\n')
    return 0


def command_ls_tree(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    """The commits a tree records for its submodules, all of them (`-r <commit>`) or those of the paths (`HEAD <path>`). The files
    are not listed: no module reads them there, and a tree of files needs their objects."""
    options, positional = _options(arguments, ())
    whole = set(options) == {'-r'} and len(positional) == 1
    if not (whole or not options and positional) or positional[0] not in ('HEAD', checkout.head):
        raise GitFrontError('ls-tree: Retro-Anvil answers `ls-tree HEAD <path>` and `ls-tree -r <the commit checked out>` only')
    paths = {path.strip('/') for path in positional[1:]}
    for module in sorted(checkout.state.get('submodules', []), key=lambda module: module['path']):
        if whole or module['path'] in paths:
            out.write(f"160000 commit {module['revision']}\t{module['path']}\n")
    return 0


def command_submodule(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    if not arguments or arguments[0] != 'update':
        raise GitFrontError('submodule: Retro-Anvil supports `submodule update --init` only')
    options, positional = _options(arguments[1:], ('--depth', '--jobs', '-j'))
    paths = [word.strip('/') for word in positional if word != '--']
    update_submodules(checkout, sources, paths, recursive=bool(options.get('--recursive')))
    return 0


def update_submodules(checkout: Checkout, sources: dict, paths=(), recursive=False) -> None:
    for module in checkout.state.get('submodules', []):
        if paths and module['path'] not in paths:
            continue
        if not module['url'] and not paths:
            continue                   # a commit recorded without a .gitmodules entry: git skips it as well
        repo = github_repo(module['url'])
        if repo is None:
            raise GitFrontError(f"submodule {module['path']}: {module['url']} is not on GitHub")
        root = checkout.root / module['path']
        if system_git() and (root / '.git' / 'HEAD').is_file():
            # A submodule git took over earlier (a revision the sources file did not record): git keeps it.
            for arguments in (['fetch', '--depth', '1', 'origin', module['revision']], ['checkout', '--detach', module['revision']],
                              *([['submodule', 'update', '--init', '--recursive']] if recursive else [])):
                if hand_over(arguments, root):
                    raise GitFrontError(f"git {' '.join(arguments[:2])} failed in {root}")
            continue
        inner = Checkout(root) if (root / '.git' / STATE).is_file() else None
        if inner is None or inner.head != module['revision'] or not inner.state.get('files'):
            root.mkdir(parents=True, exist_ok=True)
            inner = Checkout.create(root, module['url'], repo)
            try:
                inner.checkout(module['revision'], sources)
            except Unrecorded:
                if not system_git():
                    raise
                # The submodule's own checkout and remote become git's, never the parent's (it keeps its files).
                become_git(inner, module['revision'])
                for arguments in (['checkout', '--detach', module['revision']],
                                  *([['submodule', 'update', '--init', '--recursive']] if recursive else [])):
                    if hand_over(arguments, root):
                        raise GitFrontError(f"git {' '.join(arguments[:2])} failed in {root}")
                continue
        if recursive:
            update_submodules(inner, sources, (), recursive=True)


def command_clean(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    _, positional = _options(arguments, ())
    paths = positional[positional.index('--') + 1:] if '--' in positional else []
    tracked = set(checkout.state.get('files', {}))
    nested = {module['path'] for module in checkout.state.get('submodules', [])}
    for folder in [checkout.root / path for path in paths] if paths else [checkout.root]:
        if not folder.exists():
            continue
        for item in sorted(folder.rglob('*'), key=lambda entry: len(entry.parts), reverse=True):
            relative = item.relative_to(checkout.root).as_posix()
            if relative.split('/', 1)[0] == '.git' or any(_below(relative, path) for path in nested):
                continue
            if item.is_dir() and not item.is_symlink():
                if not any(item.iterdir()) and not any(_below(path, relative) for path in tracked):
                    item.rmdir()
            elif relative not in tracked:
                item.unlink()
    return 0


def command_apply(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    options, positional = _options(arguments, ('--whitespace', '--directory'))
    patches = [Path(word) for word in positional if word != '--']
    for patch in patches:
        apply_patch(checkout.root, (patch if patch.is_absolute() else Path.cwd() / patch).read_bytes(),
                    check=bool(options.get('--check')), directory=str(options.get('--directory') or ''))
    return 0


def command_init(directory: Path, arguments: list[str], out) -> int:
    """`init [--quiet]`: an empty checkout with no remote yet (the Commodore 64's VirtualC64, c64_core.source)."""
    _, positional = _options(arguments, ())
    target = directory / positional[0] if positional else directory
    if not (target / '.git' / STATE).is_file():
        target.mkdir(parents=True, exist_ok=True)
        Checkout.create(target, '', '')
    return 0


def command_remote(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    if len(arguments) != 3 or arguments[:2] != ['add', 'origin']:
        raise GitFrontError('remote: Retro-Anvil supports `remote add origin <url>` only')
    url = arguments[2]
    repo = github_repo(url)
    if checkout.state.get('url'):
        raise GitFrontError('error: remote origin already exists.', code=3)
    if repo is None:
        raise GitFrontError(f'remote: {url} is not on GitHub')
    checkout.state.update(url=url, repo=repo)
    checkout.save()
    return 0


def command_update_ref(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    """`update-ref [--no-deref] HEAD <commit>`: the commit's files are placed (checked), as the front keeps no objects."""
    _, positional = _options(arguments, ())
    if len(positional) != 2 or positional[0] != 'HEAD' or not re.fullmatch(r'[0-9a-f]{40}', positional[1]):
        raise GitFrontError('update-ref: Retro-Anvil supports `update-ref [--no-deref] HEAD <commit>` only')
    revision = positional[1]
    if revision != checkout.head or not checkout.archive_file().is_file():
        checkout.checkout(revision, sources)
    return 0


def command_archive(checkout: Checkout, arguments: list[str], sources: dict, out) -> int:
    """`archive --format=tar <commit> [<path>...]` of the checked-out commit, written to standard output: the files of
    the pinned archive below the paths, without the archive's top folder (as git gives them)."""
    options, positional = _options(arguments, ())
    if options.get('--format', 'tar') != 'tar' or set(options) - {'--format'} or not positional:
        raise GitFrontError('archive: Retro-Anvil supports `archive --format=tar <commit> [<path>...]` only')
    revision, paths = positional[0], [word for word in positional[1:] if word != '--']
    if revision not in (checkout.head, 'HEAD') or not checkout.archive_file().is_file():
        if re.fullmatch(r'[0-9a-f]{40}', revision):
            source_entry(sources, checkout.repo, revision)    # unrecorded: the system's git takes it
        raise GitFrontError(f'archive: {revision[:12]} is not the checked-out commit of this folder')
    buffer = io.BytesIO()
    with tarfile.open(checkout.archive_file(), 'r:gz') as source, tarfile.open(fileobj=buffer, mode='w', format=tarfile.PAX_FORMAT) as made:
        for member in source:
            path = strip_top(member.name)
            if not path or member_kind(member) is None or (paths and not any(_below(path, prefix) for prefix in paths)):
                continue
            member.name = path
            made.addfile(member, source.extractfile(member) if member.isfile() else None)
    target = getattr(out, 'buffer', out)
    target.write(buffer.getvalue())
    target.flush()
    return 0


COMMANDS = {'checkout': command_checkout, 'fetch': command_fetch, 'rev-parse': command_rev_parse,
            'status': command_status, 'cat-file': command_cat_file, 'ls-tree': command_ls_tree, 'describe': command_describe,
            'submodule': command_submodule, 'clean': command_clean, 'apply': command_apply, 'remote': command_remote,
            'update-ref': command_update_ref, 'archive': command_archive}
SUPPORTED = ('clone', 'init', *COMMANDS)


# --------------------------------------------------------------------------- git apply, for text patches

_HUNK = re.compile(rb'^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@')


def parse_patch(data: bytes) -> list[dict]:
    """The files of a `git diff` patch: {'old', 'new', 'hunks': [(old_start, [old lines], [new lines], trailing)]}, text only;
    `trailing`: the context lines after the hunk's last change (none: git makes the hunk match at the end of the file)."""
    files, current, hunk = [], None, None
    lines = data.splitlines(keepends=True)
    index = 0
    while index < len(lines):
        line = lines[index]
        if line.startswith(b'diff --git '):
            current = {'old': None, 'new': None, 'hunks': []}
            files.append(current)
            hunk = None
        elif current is not None and hunk is None and line.startswith(b'--- '):
            name = line[4:].rstrip(b'\r\n').split(b'\t')[0]
            current['old'] = None if name == b'/dev/null' else name.decode('utf-8').split('/', 1)[1]
        elif current is not None and hunk is None and line.startswith(b'+++ '):
            name = line[4:].rstrip(b'\r\n').split(b'\t')[0]
            current['new'] = None if name == b'/dev/null' else name.decode('utf-8').split('/', 1)[1]
        elif line.startswith((b'GIT binary patch', b'Binary files', b'rename ', b'copy ')):
            raise GitFrontError('apply: Retro-Anvil applies text patches only (no binary, rename or copy)')
        elif current is not None and (found := _HUNK.match(line)):
            hunk = [int(found.group(1)), [], [], 0]
            current['hunks'].append(hunk)
            old_left = int(found.group(2)) if found.group(2) is not None else 1
            new_left = int(found.group(4)) if found.group(4) is not None else 1
            index += 1
            sides = ()
            while index < len(lines) and (old_left > 0 or new_left > 0 or lines[index].startswith(b'\\')):
                body = lines[index]
                index += 1
                if body.startswith(b'\\'):                       # "\ No newline at end of file": the last line has none
                    for side in sides:                          # (only its \n goes: a \r before it is part of the line, as in git)
                        side[-1] = side[-1][:-1] if side[-1].endswith(b'\n') else side[-1]
                    continue
                text = body[1:] if body[:1] in (b' ', b'-', b'+') else body
                if body[:1] == b' ' or body in (b'\n', b'\r\n'):
                    sides = (hunk[1], hunk[2])
                    old_left -= 1
                    new_left -= 1
                    hunk[3] += 1
                elif body[:1] == b'-':
                    sides = (hunk[1],)
                    old_left -= 1
                    hunk[3] = 0
                elif body[:1] == b'+':
                    sides = (hunk[2],)
                    new_left -= 1
                    hunk[3] = 0
                else:
                    raise GitFrontError('apply: a damaged hunk')
                for side in sides:
                    side.append(text)
            continue
        index += 1
    return files


def apply_patch(root: Path, data: bytes, check: bool = False, directory: str = '') -> None:
    """Apply every file of the patch, or none: hunks must match exactly, line ends included, as git's default (at their line,
    or the nearest place). `directory`: git's --directory, put before every path of the patch."""
    results = {}
    prefix = directory.strip('/')
    for item in parse_patch(data):
        if prefix:
            item = {**item, **{side: f'{prefix}/{item[side]}' for side in ('old', 'new') if item[side] is not None}}
        name = item['new'] or item['old']
        if name is None:
            raise GitFrontError('apply: a patch entry names no file')
        inside = root.resolve()
        for side in ('old', 'new'):
            if item[side] is not None and not (root / item[side]).resolve().is_relative_to(inside):
                raise GitFrontError(f'apply: {item[side]} is outside the tree')
        target = root / name
        if item['old'] is None:
            if target.exists():
                raise GitFrontError(f'apply: {name} already exists')
            lines = []
        else:
            source = root / item['old']
            if not source.is_file():
                raise GitFrontError(f'apply: {item["old"]} does not exist')
            lines = source.read_bytes().splitlines(keepends=True)
        offset = 0
        for start, old, new, trailing in item['hunks']:
            expected = max(0, start - 1 + offset) if old else max(0, start + offset)
            # git's rule (apply.c, match_beginning / match_end): a hunk at line 1 (or 0) must match at the start of the file,
            # and one with no context after its last change at the end.
            position = _locate(lines, old, expected, beginning=start <= 1, end=trailing == 0)
            if position is None:
                raise GitFrontError(f'apply: patch does not apply to {name} (near line {start})')
            lines[position:position + len(old)] = new
            offset += len(new) - len(old)
        results[name] = (item['old'], None if item['new'] is None else b''.join(lines))
    if check:
        return
    for name, (old, content) in results.items():
        target = root / name
        if content is None:
            target.unlink()
            continue
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(content)


def _locate(lines: list[bytes], old: list[bytes], expected: int, beginning: bool = False, end: bool = False) -> int | None:
    if beginning or end:
        places = {0} if beginning else set(range(len(lines) + 1))
        if end:
            places &= {len(lines) - len(old)}
        return next((place for place in places if place >= 0 and lines[place:place + len(old)] == old), None)
    if not old:
        return min(expected, len(lines))
    for distance in range(0, len(lines) + 1):
        for position in (expected - distance, expected + distance) if distance else (expected,):
            if 0 <= position <= len(lines) - len(old) and lines[position:position + len(old)] == old:
                return position
    return None


# --------------------------------------------------------------------------- entry point

def run(argv: list[str], cwd: Path | None = None, out=None, sources: dict | None = None) -> int:
    out = out or sys.stdout
    cwd = Path(cwd or os.getcwd())
    arguments, configs = list(argv), []
    while arguments and arguments[0] in ('-C', '-c'):
        if arguments[0] == '-C':
            cwd = cwd / arguments[1] if not Path(arguments[1]).is_absolute() else Path(arguments[1])
        else:
            configs.append(arguments[1])
        arguments = arguments[2:]
    if not arguments:
        raise GitFrontError('usage: git <command>')
    name, rest = arguments[0], arguments[1:]
    if name == '--version':
        out.write('git version 2 (Retro-Anvil archive front)\n')
        return 0
    if name not in SUPPORTED:
        # A checkout of the front is never handed to the system's git: it would look for a repository in the folders above.
        if system_git() and find_root(cwd)[1] != 'anvil':
            return hand_over(arguments, cwd, configs)
        raise GitFrontError(f'git {name}: not supported by Retro-Anvil (install git for this command)')
    sources = sources if sources is not None else load_sources()
    if name == 'clone':
        target = [word for word in _options(rest, ('--depth', '--branch', '-b', '--filter', '--origin', '-o'))[1]
                  if word != '--']
        if target and github_repo(target[0]) is None:
            return hand_over(arguments, cwd, configs)
        try:
            return command_clone(rest, cwd, sources, out)
        except Unrecorded:
            if not system_git():
                raise
            return hand_over(arguments, cwd, configs)
    if name == 'init':
        # With git on the computer, a new repository is git's own (it may hold anything); without, the front's.
        return hand_over(arguments, cwd, configs) if system_git() else command_init(cwd, rest, out)
    root, kind = find_root(cwd)
    if kind == 'git' or (kind == '' and system_git()):
        return hand_over(arguments, cwd, configs)
    if root is None and name == 'apply':
        return command_apply(Checkout(cwd), rest, sources, out)         # a patch needs no repository, for git either: below the folder in use
    if root is None:
        raise GitFrontError('not a git repository (or any of the parent directories): .git')
    checkout = Checkout(root)
    try:
        return COMMANDS[name](checkout, rest, sources, out)
    except Unrecorded as error:
        if not system_git() or not error.revision or error.repo != checkout.repo:
            raise
        become_git(checkout, error.revision, configs)
        return hand_over(arguments, cwd, configs)


def main(argv: list[str]) -> int:
    try:
        return run(argv)
    except GitFrontError as error:
        sys.stderr.write(f'fatal: {error}\n')
        return error.code
