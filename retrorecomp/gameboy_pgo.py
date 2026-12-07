"""The Game Boy runtime built with a recorded profile.

What it is: the C runtime of a Game Boy game (the library `gbrt`: the picture chip, the clock, the sound unit) is the same code in every game of a
machine, and where its time goes does not depend on the game: the picture chip's per-pixel and per-dot work. clang can lay that code out and inline it
for the paths that run, when it has seen a run (`-fprofile-instr-use`). The profile of one run of the runtime is recorded once, by
`tools/gameboy_pgo_profile.py`, and shipped (`native/gb_pgo_<machine>.profdata`, one per machine because the Color runtime has
its own picture and sound code). The generated program code of a game is NOT profiled and nothing is trained at conversion time: the profile is a file, the
build reads it, and the same inputs give the same executable.

What it changes: the layout and inlining of the same C. The machine computes the same results (checked on every kept change by the fingerprints of
`tools/gameboy_pgo_profile.py check`: picture, sound and machine state of fixed routes, identical with and without the profile). It is a speed measure, not a
fidelity measure: it says nothing about hardware fidelity or gameplay.

When it applies: the compiler is clang, and the SHA-256 of the adapted runtime sources of the project (all of `runtime/src` and `runtime/include`
except `platform_sdl.cpp`, which carries the title) is the one the profile was recorded on (`native/gb_pgo_<machine>.json`). Otherwise the build is the plain one and
the conversion says so: a profile that no longer matches the code would be partly ignored by the compiler without a word, which is the failure to avoid.
Two link options keep the bytes of two builds of the same inputs equal (lld's call-graph ordering follows the profile and is not repeatable otherwise).
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .paths import ASSETS

NATIVE = ASSETS / 'native'
# One profile and one record per machine, named gb_pgo_<dmg|cgb>.<profdata|json>: the names are built here, not written out, because each file is
# owned (stamped) by its own machine only and a module shared by both must not seem to run the other's.
PROFILE_FILES = {model: f'gb_pgo_{model}.profdata' for model in ('dmg', 'cgb')}
RECORD_FILES = {model: f'gb_pgo_{model}.json' for model in ('dmg', 'cgb')}
UNPROFILED = {'platform_sdl.cpp'}      # the platform layer: it carries the game's title, and its time is the window's


def runtime_digest(project: Path) -> str:
    """SHA-256 of the adapted runtime sources of a generated project, by relative path, without the per-game platform file."""
    digest = hashlib.sha256()
    runtime = project / 'runtime'
    for folder in ('src', 'include'):
        for path in sorted((runtime / folder).rglob('*')):
            if path.is_file() and path.name not in UNPROFILED:
                digest.update(path.relative_to(runtime).as_posix().encode() + b'\0' + path.read_bytes() + b'\0')
    return digest.hexdigest()


def record_of(model: str) -> dict:
    try:
        return json.loads((NATIVE / RECORD_FILES[model]).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}


def profile_for(project: Path, model: str) -> tuple[Path | None, str]:
    """(profile file, reason): the file when it exists and was recorded on exactly this runtime, else None and why."""
    model = 'cgb' if model == 'cgb' else 'dmg'
    entry = record_of(model)
    path = NATIVE / PROFILE_FILES[model]
    if not entry or not path.is_file():
        return None, 'no recorded profile for this machine'
    if hashlib.sha256(path.read_bytes()).hexdigest() != entry.get('profile_sha256'):
        return None, 'the recorded profile file does not match its record'
    if runtime_digest(project) != entry.get('runtime_sha256'):
        return None, 'the runtime changed since the profile was recorded (run tools/gameboy_pgo_profile.py record)'
    return path, 'recorded profile applied'


PROFILE_OPTION = 'RR_GB_PGO_PROFILE'
CMAKE = '''
# The runtime library built with its recorded profile (retrorecomp/gameboy_pgo.py): only when the converter passes a profile that matches this runtime.
set(RR_GB_PGO_PROFILE "" CACHE FILEPATH "Recorded clang profile of the runtime library")
if(RR_GB_PGO_PROFILE AND CMAKE_C_COMPILER_ID STREQUAL "Clang")
    target_compile_options(gbrt PRIVATE "-fprofile-instr-use=${RR_GB_PGO_PROFILE}" -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date)
    if(WIN32)
        target_link_options(game PRIVATE -Wl,--Xlink=/call-graph-profile-sort:no)
    endif()
endif()
'''


def adapt_cmake(source: str) -> str:
    """The project's CMakeLists with the profile option (inert while RR_GB_PGO_PROFILE is empty)."""
    return source + CMAKE
