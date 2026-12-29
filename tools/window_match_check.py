"""A real match between two windows on this PC, played through the Play view's multiplayer pane, with nothing shown and nothing heard.

    python -B tools/window_match_check.py EXPORT [--output DIR]

EXPORT is the folder of one converted game a player made (its executable and its `datas/reports`; never in the repository). Each side
gets a copy of it, a data folder of its own and the converter's real services. The window's program runs its own event loop without
ever creating a window (gui/src/match_rig.rs, a test of the crate): it presses what the pane draws, where it draws it. The host opens
the pane with the tile, hosts the game selected in the list, folds the pane and brings it back, talks, launches and leaves; the guest
joins by the invitation typed in, answers and is ready.

The room stays on 127.0.0.1, as the network's own tests (`tests=True`): no port is opened on the network, and no firewall asks
anything. The games run with SDL's dummy drivers. Not part of the test suite: it needs a game. Exit 0: both sides did it all.
"""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from retrorecomp.hidden_runs import REAL_PADS_OFF   # noqa: E402

QUIET = {'SDL_VIDEODRIVER': 'dummy', 'SDL_AUDIODRIVER': 'dummy', 'SDL_RENDER_VSYNC': '0', **REAL_PADS_OFF}
# The converter each window starts: the repository's, its rooms allowed on this PC's own address as in the network's tests.
CONVERTER = '''"""The converter of tools/window_match_check.py: the repository's, its rooms on 127.0.0.1."""
import runpy, sys
sys.path.insert(0, {root!r})
from retrorecomp import multiplayer_services
from retrorecomp.netplay import invitation, lobby_client
real = multiplayer_services.room_configs
def room_configs():
    host, guest, start, close = real()
    return (lambda *a, **k: host(*a, tests=True, **k)), (lambda *a, **k: guest(*a, tests=True, **k)), start, close
multiplayer_services.room_configs = room_configs
# what the window itself reads and writes of an invitation, with the same leave
for name in ('parse', 'format_invitation', 'check_bind_address'):
    def allowed(*arguments, _real=getattr(invitation, name), **named):
        return _real(*arguments, **{{**named, 'tests': True}}) if len(arguments) < _real.__code__.co_argcount else _real(*arguments)
    setattr(invitation, name, allowed)
sys.argv[0] = {script!r}
runpy.run_path({script!r}, run_name='__main__')
'''


def side(name: str, export: Path, out: Path) -> tuple[subprocess.Popen, Path]:
    home = out / name
    data, games, converter = home / 'data', home / 'games', home / 'converter'
    shutil.copytree(export, games / export.name)
    data.mkdir()
    converter.mkdir()
    (converter / 'RetroRecomp.py').write_text(CONVERTER.format(root=str(ROOT), script=str(ROOT / 'RetroRecomp.py')), encoding='utf-8')
    (data / 'settings').mkdir(exist_ok=True)
    (data / 'settings' / 'Retro-Recomp.json').write_text(json.dumps({'output': str(games), 'custom_output': True, 'language': 'fr', 'startup_update_check': False}), encoding='utf-8')
    environment = {**os.environ, **QUIET, 'RETRO_RECOMP_DATA_DIR': str(data), 'RETRO_RECOMP_SINGLE_INSTANCE': '0', 'RETRO_RECOMP_TESTING': '1',
                   'RETRO_RECOMP_ROOT': str(converter), 'RETRO_RECOMP_ASSETS': str(ROOT / 'assets'), 'RETRO_RECOMP_PYTHON': sys.executable,
                   'RETRO_RECOMP_LIBRARY_DIR': str(home / 'library'), 'RETRO_RECOMP_MATCH': name, 'RETRO_RECOMP_MATCH_DIR': str(out), 'RUST_BACKTRACE': '0'}
    log = out / f'{name}.log'
    flags = {'creationflags': subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS} if os.name == 'nt' else {}
    with log.open('w', encoding='utf-8') as file:
        process = subprocess.Popen([str(program()), 'match_rig', '--ignored', '--nocapture', '--test-threads=1'], cwd=home, env=environment,
                                   stdin=subprocess.DEVNULL, stdout=file, stderr=subprocess.STDOUT, **flags)
    return process, log


def program() -> Path:
    """The window's test program, built by `cargo test --no-run` (the newest one)."""
    target = Path(os.environ.get('CARGO_TARGET_DIR') or ROOT / 'gui/target')
    pattern = 'RetroRecomp_gui-*.exe' if os.name == 'nt' else 'RetroRecomp_gui-*'
    found = [path for path in (target / 'debug/deps').glob(pattern) if path.suffix in ('', '.exe')]
    if not found:
        raise SystemExit('build the window\'s tests first: (cd gui && cargo test --no-run)')
    return max(found, key=lambda path: path.stat().st_mtime)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('export', type=Path)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/window-match')
    parser.add_argument('--limit', type=float, default=400.0)
    arguments = parser.parse_args()
    out = arguments.output.resolve()
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    sides = [side(name, arguments.export.resolve(), out) for name in ('host', 'guest')]
    failed = 0
    for (process, log), name in zip(sides, ('host', 'guest')):
        try:
            code = process.wait(arguments.limit)
        except subprocess.TimeoutExpired:
            process.kill()
            code = 'stopped: no end'
        print(f'--- {name}: {"ok" if code == 0 else code}')
        print(log.read_text(encoding='utf-8', errors='replace').strip())
        failed += code != 0
    print('FAIL' if failed else 'PASS: a match hosted, joined, talked over and launched through the pane')
    return 1 if failed else 0


if __name__ == '__main__':
    raise SystemExit(main())
