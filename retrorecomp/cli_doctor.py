"""`RetroRecomp.py doctor`: one diagnostic bundle a player can attach to a bug report (docs/COMMAND_LINE.md).

It reads, and writes only the bundle: the converter's version and PC, the dependency check the window makes, the toolchain and
the `.deps` pins against their checkouts, the free disk and memory, the core budget's view, the last converter and game logs
and the last batch record. Everything that is written goes through `Redactor` first: the user name and the computer's name,
the home folder and every absolute path, e-mail addresses, the account token and IP addresses are replaced, and the report
says so. It never reads a ROM, a save, a cover or the account file, and it makes no network call (the player's public address
is not asked for; one that appears in a log is redacted). Interface module (no game reads it).
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import platform
import re
import shutil
import socket
import subprocess
import sys
import time
import zipfile

from . import cli_support as cli

SCHEMA = 2
KEEP_LOGS = 5                 # the newest logs of each folder
LOG_BYTES = 64 * 1024         # of each, from its end
REDACTS = ('user name and computer name', 'home folder and absolute paths (<app>, <games>, <datas>, <path>)',
           'e-mail addresses', 'account token', 'IP addresses')
_TOKEN = re.compile(r'\brr1_[A-Za-z0-9_\-]{6,}')
_IPV4 = re.compile(r'(?<![\w.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?![\w.]*\w)')
_IPV6 = re.compile(r'(?<![\w:])(?:[0-9A-Fa-f]{1,4}:){3,7}[0-9A-Fa-f]{0,4}(?![\w:])')


class Redactor:
    """What identifies the player, replaced in any text or JSON-like value: online.Scrubber (home folder, user name,
    absolute paths, e-mail), plus the computer's name, account tokens and IP addresses."""

    def __init__(self):
        from . import online
        from .paths import data_directory, games_root
        self.scrubber = online.Scrubber([('<games>', games_root()), ('<datas>', data_directory())])
        names = {name for name in {socket.gethostname(), os.environ.get('COMPUTERNAME', '')} if len(name) >= 3}
        self.host = (re.compile(r'(?<![\w])(?:' + '|'.join(map(re.escape, sorted(names, key=len, reverse=True))) + r')(?![\w])',
                                re.IGNORECASE) if names else None)

    def text(self, value) -> str:
        value = self.scrubber.text(value)
        value = _TOKEN.sub('<token>', value)
        value = _IPV4.sub('<ip>', value)
        value = _IPV6.sub('<ip>', value)
        return self.host.sub('<host>', value) if self.host else value

    def value(self, value):
        if isinstance(value, str):
            return self.text(value)
        if isinstance(value, list):
            return [self.value(item) for item in value]
        if isinstance(value, dict):
            return {self.text(str(key)): self.value(item) for key, item in value.items()}
        return value


# ---- what is read -----------------------------------------------------------------------------------------------------------

def _git_head(folder: Path) -> str | None:
    try:
        done = subprocess.run(['git', '-C', str(folder), 'rev-parse', 'HEAD'], capture_output=True, text=True,
                              encoding='utf-8', errors='replace', timeout=20, creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
        return done.stdout.strip() if done.returncode == 0 else None
    except (OSError, subprocess.SubprocessError):
        return None


def converter() -> dict:
    from . import __version__
    from .paths import ROOT, program
    frozen = bool(getattr(sys, 'frozen', False))
    found = {'version': __version__, 'packaged': frozen, 'program': str(program()) if frozen else str(ROOT / 'RetroRecomp.py')}
    if not frozen:
        found['python'] = platform.python_version()
    return found


def system() -> dict:
    found = {'platform': platform.platform(), 'machine': platform.machine(), 'os': os.name, 'cpus': os.cpu_count()}
    if sys.platform.startswith('linux'):
        from .updater import _os_release_values, linux_family
        found['distribution'] = _os_release_values() or {}
        found['family'] = linux_family()
        found['session'] = {key: os.environ.get(key, '') for key in ('XDG_SESSION_TYPE', 'DESKTOP_SESSION')}
    return found


def resources() -> dict:
    from . import core_budget
    from .paths import data_directory, games_root
    found = {'free_memory_mb': core_budget.free_memory_mb(), 'total_memory_mb': core_budget.total_memory_mb(),
             'budget': {'running': core_budget.running(), 'share': core_budget.share(),
                        'compile_jobs': core_budget.compile_jobs(), 'max_conversions': core_budget.max_conversions(),
                        'automatic_conversions': core_budget.automatic_conversions()}}
    for name, folder in (('games', games_root()), ('datas', data_directory())):
        probe = folder
        while not probe.exists() and probe.parent != probe:
            probe = probe.parent
        try:
            found[f'free_disk_mb_{name}'] = shutil.disk_usage(probe).free >> 20
        except OSError:
            found[f'free_disk_mb_{name}'] = None
    return found


def loose_files() -> list[str]:
    """The files of the data folder still at its root that have a place elsewhere: not moved yet, or a copy left there (data_places.py)."""
    from . import data_places
    from .paths import data_directory
    return data_places.loose(data_directory())


def shared_base() -> dict:
    """The local path base: which version, in which form, how much room it takes (knowledge_exchange.base_facts)."""
    from .knowledge_exchange import base_facts
    return base_facts()


def dependencies() -> dict:
    """The window's own check (core.dependencies_ready, updater.unready_dependencies), the toolchain it would use and each pin
    of the shared sources against the checkout in `.deps`."""
    from . import core
    from .paths import ROOT
    from .updater import unready_dependencies
    found = {'ready': bool(core.dependencies_ready()), 'unready': unready_dependencies(), 'toolchain': None,
             'toolchain_error': None, 'pins': []}
    try:
        cmake, generator = core.toolchain()
        found['toolchain'] = {'cmake': str(cmake), 'generator': generator, 'active': core.active_toolchain()}
    except core.ConversionError as error:
        found['toolchain_error'] = str(error)
    for name, pin in (('smsggrecomp', core.ENGINE_REV), ('SDL', core.SDL_REV)):
        folder = ROOT / '.deps' / name
        head = _git_head(folder) if folder.is_dir() else None
        found['pins'].append({'name': name, 'pinned': pin, 'checkout': head, 'present': folder.is_dir(),
                              'state': 'missing' if not folder.is_dir() else 'unknown' if head is None else
                              'current' if head == pin else 'other revision'})
    return found


def _tail(path: Path, limit: int = LOG_BYTES) -> str:
    try:
        with open(path, 'rb') as stream:
            stream.seek(0, 2)
            size = stream.tell()
            stream.seek(max(0, size - limit))
            text = stream.read().decode('utf-8', 'replace')
        return text if size <= limit else text.split('\n', 1)[-1]
    except OSError:
        return ''


def newest(folder: Path, pattern: str = '*.log', count: int = KEEP_LOGS) -> list[Path]:
    try:
        return sorted((p for p in folder.glob(pattern) if p.is_file()), key=lambda p: p.stat().st_mtime, reverse=True)[:count]
    except OSError:
        return []


def last_batch() -> Path | None:
    from .paths import games_root
    root = games_root()
    found = [*root.glob('datas/Retro-Recomp-batch.json'), *root.glob('*/datas/Retro-Recomp-batch.json')]
    try:
        return max(found, key=lambda p: p.stat().st_mtime) if found else None
    except OSError:
        return None


def gather(keep: int = KEEP_LOGS) -> tuple[dict, dict[str, str]]:
    """(the report, {name in the bundle: redacted text of each log and the last batch record}); nothing is written."""
    from .game_logs import logs_folder
    from .paths import ROOT
    redact = Redactor()
    report = {'schema': SCHEMA, 'created': time.strftime('%Y-%m-%dT%H:%M:%S'), 'converter': converter(), 'system': system(),
              'resources': resources(), 'dependencies': dependencies(), 'shared_base': shared_base(),
              'loose_files': loose_files(),
              'redacted': list(REDACTS), 'files': []}
    files: dict[str, str] = {}
    sources = [('logs/converter', logs_folder(), '*.log'), ('logs/games', logs_folder() / 'games', '*.log'),
               ('logs/conversions', logs_folder() / 'conversions', '*.log'),
               ('logs/deps', ROOT / '.deps', 'setup.log')]
    for label, folder, pattern in sources:
        for path in newest(folder, pattern, keep):
            files[f'{label}-{path.name}' if label == 'logs/deps' else f'{label}/{path.name}'] = redact.text(_tail(path))
    batch = last_batch()
    if batch is not None:
        try:
            files['last-batch.json'] = json.dumps(redact.value(json.loads(batch.read_text(encoding='utf-8'))),
                                                  indent=2, ensure_ascii=False)
        except (OSError, ValueError):
            pass
    report['files'] = sorted(files)
    return redact.value(report), files


BASE_STORES = {'copy': "the program's own copy, read in place", 'archive': 'a complete base kept as its archive', 'files': 'unpacked'}


def base_line(base: dict) -> str:
    if base['version'] is None:
        return 'Shared base: none'
    copy = f"; the program's copy is no. {base['copy_version']}" if base['copy_version'] is not None else ''
    missing = f"; incomplete, entries missing: {base['missing']}" if base['missing'] else ''
    return (f"Shared base: no. {base['version']} ({BASE_STORES[base['store']]}); datas/knowledge/base holds {base['files']} files, "
            f"{base['bytes'] >> 20} MB{copy}{missing}")


def text_report(report: dict) -> str:
    c, s, r, d = report['converter'], report['system'], report['resources'], report['dependencies']
    lines = [f"Retro-Recomp {c['version']} ({'packaged' if c['packaged'] else 'from source, Python ' + c.get('python', '?')})",
             f"System: {s['platform']} ({s['machine']}, {s['cpus']} CPUs)",
             f"Memory: {r.get('total_memory_mb')} MB total, {r['free_memory_mb']} MB free; disk free: games {r.get('free_disk_mb_games')} MB, datas {r.get('free_disk_mb_datas')} MB",
             f"Core budget: running {r['budget']['running']}, share {r['budget']['share']}, "
             f"compile jobs {r['budget']['compile_jobs']}; conversions at once: automatic "
             f"{r['budget'].get('automatic_conversions')}, at most {r['budget'].get('max_conversions')}",
             base_line(report['shared_base']),
             *([f"Still at the root of datas: {', '.join(report['loose_files'])}"] if report['loose_files'] else []),
             f"Dependencies ready: {d['ready']}" + (f" (missing: {', '.join(d['unready'])})" if d['unready'] else ''),
             f"Toolchain: {d['toolchain']['cmake'] if d['toolchain'] else d['toolchain_error']}"]
    lines += [f"Pin {pin['name']}: {pin['state']}" for pin in d['pins']]
    lines += [f"Included: {name}" for name in report['files']]
    lines.append('Redacted: ' + '; '.join(report['redacted']) + '.')
    return '\n'.join(lines)


def write_bundle(output: Path, report: dict, files: dict[str, str]) -> Path:
    """The bundle: `output` ending in .zip is one zip; anything else is a folder. Returns the path written."""
    contents = {'doctor.json': json.dumps(report, indent=2, ensure_ascii=False), 'doctor.txt': text_report(report) + '\n',
                **{name: text for name, text in files.items()}}
    if output.suffix.lower() == '.zip':
        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as archive:
            for name, text in contents.items():
                archive.writestr(name, text)
    else:
        for name, text in contents.items():
            target = output / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding='utf-8')
    return output


def cmd_doctor(args) -> int:
    from .paths import data_directory
    report, files = gather(args.logs)
    output = args.output or data_directory() / 'doctor' / time.strftime('retro-recomp-doctor-%Y%m%d-%H%M%S.zip')
    try:
        write_bundle(Path(output), report, files)
    except OSError as error:
        return cli.fail(args, 'doctor', cli.FAILED, f'the bundle cannot be written: {error}')
    result = {**report, 'bundle': str(Path(output).resolve())}
    ready = report['dependencies']['ready']
    return cli.emit(args, 'doctor', result, lambda r: text_report(report) + f"\nBundle: {r['bundle']}\n"
                    'Attach that file to your report; it holds no ROM, save or account file.',
                    cli.OK if ready else cli.MISSING_DEPENDENCY)
