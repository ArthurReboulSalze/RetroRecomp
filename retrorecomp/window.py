"""Open the interface: the Rust window (gui/, the RetroRecomp-gui program), which asks the converter for its services over
`RetroRecomp.py _bridge` (ui_bridge.py). One converter per installation folder: a second start asks the first to come to the
front and leaves (the bridge listens, ui_bridge.op_hello).

The packaged converter is one file: the window itself, the converter appended to it and unpacked once
(tools/runtime_payload.py, gui/src/runtime.rs). From source the window is found in the installation folder or where Cargo
builds it (gui/target/release), and a missing one is built once with Cargo when Cargo is installed; RETRO_RECOMP_GUI names
another. The window is told where the converter and its assets are (RETRO_RECOMP_ROOT, RETRO_RECOMP_CONVERTER, RETRO_RECOMP_ASSETS)."""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import threading

from .paths import ASSETS, LAUNCHER_VARIABLE, ROOT, program

WINDOW_NAME = 'RetroRecomp-gui.exe' if os.name == 'nt' else 'RetroRecomp-gui'
# The message the window shows when an update could not finish (updater.finish_update), handed over in its environment.
UPDATE_ERROR_VARIABLE = 'RETRO_RECOMP_UPDATE_ERROR'


def instance_token():
    """One converter per installation folder; two installations may run."""
    digest = hashlib.sha256(str(ROOT.resolve()).lower().encode('utf-8')).hexdigest()
    return digest[:16], 49152 + int(digest[:4], 16) % 16000


def _listener():
    """A socket for the port of `instance_token`. Linux keeps a port for a minute after the program that listened on it closed: asked to,
    it gives it back at once, and still refuses one that is listened on. Never on Windows, where the same option takes a port in use."""
    server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    if os.name != 'nt':
        server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    return server


def claim_instance():
    """The first converter of an installation listens on a local port; a later start finds it, asks it to come to the front,
    and leaves. Returns the listening socket, None when another converter answered, or False when the port belongs to
    something else (then both run)."""
    token, port = instance_token()
    server = _listener()
    try:
        server.bind(('127.0.0.1', port))
        server.listen(2)
        return server
    except OSError:
        server.close()
    try:
        with socket.create_connection(('127.0.0.1', port), timeout=1) as peer:
            peer.settimeout(1)
            peer.sendall(token.encode('ascii') + b'\n')
            if peer.recv(32).startswith(b'RR ' + token.encode('ascii')):
                return None
    except OSError:
        pass
    return False


def another_open() -> bool:
    """Whether something listens where a converter of this installation does, or may (no answer). Its window is not asked to come to the
    front: a connection that says nothing is dropped, by every version."""
    place = ('127.0.0.1', instance_token()[1])
    with _listener() as server:
        try:
            server.bind(place)
            return False
        except OSError:
            pass                    # taken, or one of the ports Windows keeps for itself (Hyper-V, WSL): only the first answers
    try:
        with socket.create_connection(place, timeout=3):        # Windows takes two seconds to say that nobody listens
            return True
    except ConnectionRefusedError:
        return False
    except OSError:
        return True


def serve_instance(server, raise_window):
    """Answer later starts: the token proves it is Retro-Recomp; `raise_window()` brings the window to the front."""
    token, _ = instance_token()

    def listen():
        while True:
            try:
                peer, _ = server.accept()
            except OSError:
                return
            with peer:
                try:
                    peer.settimeout(1)
                    if peer.recv(64).strip() == token.encode('ascii'):
                        peer.sendall(b'RR ' + token.encode('ascii'))
                        raise_window()
                except OSError:
                    pass
    threading.Thread(target=listen, daemon=True, name='retro-recomp-instance').start()


def window_candidates() -> list[Path]:
    """Where the window may be, first found wins."""
    places = []
    named = os.environ.get('RETRO_RECOMP_GUI')
    if named:
        places.append(Path(named))
    if getattr(sys, 'frozen', False):
        places.append(ASSETS / WINDOW_NAME)                       # the unpack folder (sys._MEIPASS)
        places.append(Path(sys.executable).resolve().parent / WINDOW_NAME)
    places.append(ROOT / WINDOW_NAME)
    target = Path(os.environ.get('CARGO_TARGET_DIR') or ROOT / 'gui/target')
    places += [target / 'release' / WINDOW_NAME, target / 'debug' / WINDOW_NAME]
    return places


def find_window() -> Path | None:
    return next((path for path in window_candidates() if path.is_file()), None)


def build_window() -> Path | None:
    """From source, with no window built yet: `cargo build --release` in gui/ (a few minutes, once). None without Cargo."""
    cargo = shutil.which('cargo')
    if getattr(sys, 'frozen', False) or cargo is None or not (ROOT / 'gui/Cargo.toml').is_file():
        return None
    print('Retro-Recomp: building the window once (cargo build --release in gui/)…', file=sys.stderr)
    if subprocess.call([cargo, 'build', '--release'], cwd=ROOT / 'gui') != 0:
        return None
    return find_window()


def launch(update_error: str | None = None) -> int:
    """Start the window. On Linux and macOS this process becomes the window (exec); on Windows it waits for it, hidden, so a
    packaged converter's unpack folder, which holds the window, stays until the window closes. Returns 0 once the window
    closed or when another converter of this installation was raised instead, 1 when there is no window to start."""
    server = claim_instance()
    if server is None:
        return 0
    if server:
        server.close()          # the window's bridge listens from now on
    if one_file() is not None:
        # unpacked from the one file, which is the window (gui/src/runtime.rs): started again with no argument, it opens
        environment = {key: value for key, value in os.environ.items() if key != LAUNCHER_VARIABLE}
        if update_error:
            environment[UPDATE_ERROR_VARIABLE] = update_error
        return _start(one_file(), environment)
    executable = find_window() or build_window()
    if executable is None:
        print('Retro-Recomp: the window (RetroRecomp-gui) was not found. Build it with « cargo build --release » in the gui '
              'folder (docs/BUILDING.md), or set RETRO_RECOMP_GUI to its path. The command line works without it '
              '(« RetroRecomp.py --help »).', file=sys.stderr)
        return 1
    environment = dict(os.environ, RETRO_RECOMP_ROOT=str(ROOT), RETRO_RECOMP_ASSETS=str(ASSETS / 'assets'))
    if getattr(sys, 'frozen', False):
        environment['RETRO_RECOMP_CONVERTER'] = sys.executable     # the window starts `<converter> _bridge`
    else:
        environment['RETRO_RECOMP_PYTHON'] = sys.executable
    if update_error:
        environment[UPDATE_ERROR_VARIABLE] = update_error
    return _start(executable, environment)


def one_file() -> Path | None:
    """The one file this packaged converter was unpacked from (tools/runtime_payload.py), or None."""
    if getattr(sys, 'frozen', False) and os.environ.get(LAUNCHER_VARIABLE):
        found = program()
        return found if Path(sys.executable).resolve() != found.resolve() else None
    return None


def _start(executable: Path, environment: dict) -> int:
    if os.name == 'nt':
        if one_file() is not None:
            # the one file unpacks nothing at each start: nothing of this process need outlive its window
            subprocess.Popen([str(executable)], env=environment, cwd=str(ROOT), close_fds=True)
            return 0
        return subprocess.call([str(executable)], env=environment, cwd=str(ROOT), close_fds=True)
    os.chdir(ROOT)
    os.execve(str(executable), [str(executable)], environment)
    return 0                    # not reached
