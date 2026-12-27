"""Local Linux launchers with cover icons; the ELF stays independently runnable and visible.

A launcher holds absolute paths (the Desktop Entry format has no path relative to the launcher that every
desktop honours: GLib leaves %k empty). A moved game folder is healed by the game itself: at start a Linux game
rewrites its own launcher (the one carrying its identity) when the paths no longer match, so the game file is
kept visible to be double-clicked once after a move."""
from contextlib import contextmanager
import os
from pathlib import Path
import platform
import re
import tempfile

from .paths import ASSETS, program

MARKER = 'X-RetroRecomp-Identity='


def publish_converter_launcher(executable: Path | None = None) -> Path:
    """Install a local, relocatable-on-request desktop entry beside the converter."""
    executable = (executable or program()).resolve()
    folder = executable.parent
    icon = folder/'datas/launchers/Retro-Recomp.png'
    launcher = folder/'Retro-Recomp.desktop'
    marker = 'X-RetroRecomp-Converter=true'
    if launcher.exists() and marker not in launcher.read_text(encoding='utf-8').splitlines():
        raise FileExistsError('An unrelated Retro-Recomp.desktop already exists.')
    icon.parent.mkdir(parents=True, exist_ok=True)
    _write(icon, (ASSETS/'assets/Retro-Recomp-icon-256.png').read_bytes())
    text = '\n'.join(('[Desktop Entry]', 'Type=Application', 'Version=1.0',
        'Name=Retro-Recomp', 'Exec='+_argument(executable), 'Path='+_value(folder),
        'Icon='+_value(icon), 'Terminal=false', 'Categories=Game;Utility;',
        'StartupNotify=true', 'StartupWMClass=Retro-Recomp', marker, ''))
    _write(launcher, text.encode('utf-8'), 0o755)
    return launcher


def _value(text):
    return str(text).replace('\\', '\\\\').replace('\n', '\\n').replace('\r', '\\r').replace('\t', '\\t')


def _argument(text):
    # Desktop Entry escaping is followed by Exec argument parsing. No shell.
    text = str(text).replace('%', '%%')
    text = ''.join('\\' + c if c in '\\"$`' else c for c in text)
    return _value('"' + text + '"')


def _unhide(folder, name):
    """Remove our game's line from the folder's .hidden, as bytes: the player's other lines stay as written, whatever
    their encoding."""
    hidden = folder / '.hidden'
    if not hidden.is_file():
        return
    ours = os.fsencode(name)
    lines = hidden.read_bytes().splitlines()
    if ours in lines:
        kept = [line for line in lines if line != ours]
        if kept:
            _write(hidden, b'\n'.join(kept) + b'\n')
        else:
            hidden.unlink()


def _write(path, data, mode=None):
    if path.is_file() and path.read_bytes() == data:
        if mode is not None:
            path.chmod(mode)
        return
    fd, temporary = tempfile.mkstemp(prefix='.' + path.name + '.', dir=path.parent)
    try:
        with os.fdopen(fd, 'wb') as file:
            file.write(data)
            file.flush()
            os.fsync(file.fileno())
        if mode is not None:
            os.chmod(temporary, mode)
        os.replace(temporary, path)
    finally:
        Path(temporary).unlink(missing_ok=True)


@contextmanager
def _lock(path):
    if os.name == 'nt':  # Allows pure launcher tests on Windows.
        yield
        return
    import fcntl
    with path.open('ab') as file:
        fcntl.flock(file, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(file, fcntl.LOCK_UN)


def _carries(launcher, identity=''):
    """Whether `launcher` is a game's own launcher (of this identity)."""
    lines = launcher.read_text(encoding='utf-8', errors='replace').splitlines()
    return any(line == MARKER + identity if identity else line.startswith(MARKER) for line in lines)


def launcher_files(executable: Path, identity: str) -> list[Path]:
    """The launcher of this game and its icon, for « Delete game »; none when the launcher is not its own."""
    launcher = executable.with_name(executable.name + '.desktop')
    if not launcher.is_file() or not _carries(launcher, identity):
        return []
    icon = executable.parent / 'datas/launchers' / (identity + '.png')
    return [launcher, *([icon] if icon.is_file() else [])]


def publish_launcher(executable: Path, report_path: Path, report: dict) -> Path | None:
    if platform.system() != 'Linux':
        return None
    executable = executable.resolve()
    if not executable.is_file():
        raise OSError('Cannot create a launcher before publishing its game.')
    identity = report.get('rom', {}).get('sha256', '')
    if not re.fullmatch('[0-9a-f]{64}', identity):
        raise ValueError('A Linux launcher requires an exact ROM identity.')
    folder = executable.parent
    icons = folder / 'datas/launchers'
    icons.mkdir(parents=True, exist_ok=True)
    launcher = executable.with_name(executable.name + '.desktop')
    marker = MARKER + identity
    with _lock(icons / '.lock'):
        # A game's launcher of another identity is stale: the executable it starts has just been replaced by this one.
        if launcher.exists() and not _carries(launcher):
            raise FileExistsError('An unrelated launcher already uses ' + str(launcher))
        candidates = sorted((report_path.parent / 'artwork').glob('*-icon.png'))
        icon = icons / (identity + '.png')
        project = Path(report.get('build_directory', report_path.parent))
        candidates += [project / 'game-icon.png', icon]
        source = (next((p for p in candidates if p.is_file()), None)
                  if report.get('artwork', {}).get('embedded') else None)
        source = source or ASSETS / 'assets/Retro-Recomp-cartridge-256.png'
        _write(icon, source.read_bytes())
        text = '\n'.join((
            '[Desktop Entry]', 'Type=Application', 'Version=1.0',
            'Name=' + _value(executable.name), 'Exec=' + _argument(executable),
            'Path=' + _value(folder), 'Icon=' + _value(icon),
            'Terminal=false', 'Categories=Game;', 'StartupNotify=false', marker, '',
        ))
        _write(launcher, text.encode('utf-8'), 0o755)
        # The game file stays visible: GNOME Files does not start a .desktop file outside the menus, so a hidden
        # game left nothing to double-click there (1.7.6). Undo the hiding older versions wrote; other entries stay.
        _unhide(folder, executable.name)
    return launcher


def retire_launcher(executable: Path, identity: str) -> bool:
    """Retire only our matching old starter after a successful game rename."""
    if platform.system() != 'Linux':
        return False
    icons = executable.parent/'datas/launchers'
    if not icons.is_dir():
        return False
    launcher = executable.with_name(executable.name+'.desktop')
    with _lock(icons/'.lock'):
        if not launcher.is_file() or not _carries(launcher, identity):
            return False
        launcher.unlink()
        _unhide(executable.parent, executable.name)
        return True
