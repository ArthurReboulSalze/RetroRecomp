"""Quick states of a converted arcade game, checked without a window: what gate G6 asks beyond the conversion's own check.

    python -B tools/arcade_states_check.py <game.exe> [<game.exe> ...]

Each game (the shared arcade player) is copied to a scratch folder. A state saved at a frame loads in a fresh process; a missing state is refused and
creates neither the file nor its folder; fifteen damaged copies (cut, lengthened, one bit flipped in each field of the header and in the payload) are
refused and left as they were. The conversion itself checks that a loaded state continues the saved timeline.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

HEADER = 160                                  # native/console16_state.c: magic, version, system, standard, size, checksum, ROM identity, ABI
FIELDS = {'magic': 0, 'version': 8, 'system': 12, 'standard': 16, 'size': 20, 'checksum': 24, 'rom identity': 32, 'abi': 96}
REFUSED = 4                                   # the player's exit code for a state it does not take
SAVE_AT, AFTER = 600, 60


def damaged(state: bytes) -> dict[str, bytes]:
    """Name -> a damaged copy of `state`, a file the player wrote."""
    def flipped(at: int) -> bytes:
        return state[:at] + bytes((state[at] ^ 0x01,)) + state[at + 1:]
    copies = {'empty': b'', 'text': b'not a state\n' * 40, 'header cut': state[:HEADER // 2], 'one byte short': state[:-1],
              'half': state[:len(state) // 2], 'one byte more': state + b'\x00'}
    copies.update({f'{name} flipped': flipped(at) for name, at in FIELDS.items()})
    copies['payload flipped'] = flipped(HEADER + (len(state) - HEADER) // 2)
    return copies


def run(executable: Path, folder: Path, *options: str) -> subprocess.CompletedProcess:
    env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy')
    priority = {'creationflags': subprocess.BELOW_NORMAL_PRIORITY_CLASS | subprocess.CREATE_NO_WINDOW} if os.name == 'nt' else {}
    return subprocess.run([str(executable), '--headless', *options], cwd=folder, env=env, capture_output=True, timeout=600, **priority)


def check(game: Path, folder: Path) -> list[str]:
    """The failures of one game (empty when every check holds)."""
    executable = folder / ('game.exe' if os.name == 'nt' else 'game')
    shutil.copy2(game, executable)
    state, failures = folder / 'quick.rrstate', []
    saved = run(executable, folder, '--frames', str(SAVE_AT + 1), '--save-state', str(state), '--save-at', str(SAVE_AT))
    if saved.returncode or not state.is_file():
        return [f'no state was saved (exit {saved.returncode})']
    good, report = state.read_bytes(), folder / 'load.json'
    loaded = run(executable, folder, '--frames', str(AFTER), '--load-state', str(state), '--report', str(report))
    if loaded.returncode or not json.loads(report.read_text(encoding='utf-8'))['state_loaded']:
        failures.append(f'the saved state did not load (exit {loaded.returncode})')
    missing = folder / 'nowhere' / 'missing.rrstate'
    refused = run(executable, folder, '--frames', str(AFTER), '--load-state', str(missing))
    if refused.returncode != REFUSED or missing.exists() or missing.parent.exists():
        failures.append(f'a missing state: exit {refused.returncode}, created {missing.parent.exists()}')
    for name, content in damaged(good).items():
        path = folder / 'damaged.rrstate'
        path.write_bytes(content)
        before = sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*'))
        refused = run(executable, folder, '--frames', str(AFTER), '--load-state', str(path))
        after = sorted(p.relative_to(folder).as_posix() for p in folder.rglob('*'))
        if refused.returncode != REFUSED or path.read_bytes() != content or before != after:
            failures.append(f'a damaged state ({name}): exit {refused.returncode}, unchanged {path.read_bytes() == content}, same files {before == after}')
    return failures


def main(games: list[str]) -> int:
    if not games:
        print(__doc__)
        return 2
    failed = 0
    for game in map(Path, games):
        with tempfile.TemporaryDirectory(prefix='rr-states-') as scratch:
            failures = check(game.resolve(), Path(scratch))
        copies = len(damaged(bytes(HEADER + 2)))
        print(f'{game.name}: ' + ('; '.join(failures) if failures else f'state loaded, missing state refused, {copies} damaged states refused and unchanged'))
        failed += bool(failures)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main(sys.argv[1:]))
