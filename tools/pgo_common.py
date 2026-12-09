"""What the recorders of the runtime profiles share (tools/gameboy_pgo_profile.py, tools/sega8_pgo_profile.py; the guard a
conversion applies is retrorecomp/pgo_guard.py). Each recorder keeps its builds, its routes and what it compares."""
from __future__ import annotations

import hashlib
import json
import os
import shutil
from pathlib import Path

from retrorecomp import pgo_guard, toolchain
from retrorecomp.core import run


def recording_compiler() -> str:
    """The compiler the record will name; a profile is recorded with the converter's own clang only."""
    compiler = pgo_guard.active_compiler()
    if compiler is None:
        raise SystemExit("a profile is recorded with the converter's own clang (llvm-mingw): the active toolchain is another one")
    return compiler


def fresh_raw_folder(work: Path) -> Path:
    """An empty work/raw: a profile merges only the runs of this recording, never the leftovers of an earlier one."""
    raw = work / 'raw'
    shutil.rmtree(raw, ignore_errors=True)
    raw.mkdir(parents=True)
    return raw


def counters_of(folder: Path, pattern: str, game: str) -> Path:
    """The counter file one training run left. A run that ended without writing it would narrow the profile without a word."""
    found = [path for path in folder.glob(pattern) if path.stat().st_size]
    if len(found) != 1:
        raise SystemExit(f'{game}: the training run left {len(found)} counter files, 1 expected: nothing is recorded')
    return found[0]


def merge(target: Path, raw_files: list[Path], log: Path, weights: list[int] | None = None) -> None:
    """`weights`, one per file, make a run count that many times (an integer, llvm-profdata's --weighted-input)."""
    profdata = toolchain.tools_directory() / 'llvm-mingw' / 'bin' / ('llvm-profdata.exe' if os.name == 'nt' else 'llvm-profdata')
    inputs = raw_files if weights is None else [f'--weighted-input={weight},{path}' for weight, path in zip(weights, raw_files, strict=True)]
    run([profdata, 'merge', '-o', target, *inputs], log=log, timeout=600)


def write_record(path: Path, profile: Path, compiler: str, runtime_sha256, trained_on: list[str], training_frames: int, **extra) -> None:
    """The record beside a profile (the fields retrorecomp/pgo_guard.py reads, and what it was trained on), LF on every system."""
    entry = {'compiler': compiler, 'runtime_sha256': runtime_sha256, 'profile_sha256': hashlib.sha256(profile.read_bytes()).hexdigest(),
             'trained_on': trained_on, 'training_frames': training_frames, **extra}
    path.write_bytes((json.dumps(entry, indent=1, sort_keys=True) + '\n').encode('utf-8'))


def not_applied(plain: Path, guided: Path) -> str:
    """The positive control of a check: two identical executables prove nothing. '' when they differ, else why nothing is proven."""
    if plain.read_bytes() != guided.read_bytes():
        return ''
    return f'the two executables are the same file ({hashlib.sha256(plain.read_bytes()).hexdigest()[:16]}): the profile was not applied, nothing is proven'
