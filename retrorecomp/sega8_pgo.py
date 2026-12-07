"""The Master System and Game Gear runtime built with a recorded profile.

What it is: the runtime's own C files (PROFILED: the bus and the step loop, the picture, the sound, the reference CPU and the banked
dispatch) are the same code in every game of a machine. clang lays them out and inlines them for the paths that run when it has seen
a run (`-fprofile-instr-use`). The profile is recorded once by `tools/sega8_pgo_profile.py` and shipped
(`native/sms_runtime.profdata`). The generated code of a game and the host kit are not profiled, and nothing is trained at
conversion time: the same inputs give the same executable.

What it changes: layout and inlining of the same C. It is a speed measure, not a fidelity measure (`tools/sega8_pgo_profile.py
check` compares the picture, sound and machine state of a kept build with and without it).

When it applies: only with the converter's own clang (llvm-mingw) of the version the profile was recorded with, and only when the
digest of what the profiled files are built from is one of the recorded ones (`native/sms_runtime.json`, one digest per variant of
the runtime: console, video standard, mapper). The digest covers the profiled files, every file they include (but the per-game
generated and feedback configuration headers), `native/CMakeLists.txt` and the list PROFILED; line endings do not count.
With another compiler (Visual Studio, a Linux distribution's) the measure does not exist and the conversion says nothing. With
another clang version, a damaged profile or a changed runtime, the build is the plain one and the conversion says so and why.
`SMSRECOMP_PGO=off` builds without it.
"""
from __future__ import annotations

import hashlib
import os
import shutil
from pathlib import Path

from . import pgo_guard
from .paths import ASSETS
from .pgo_guard import active_compiler

PROFILE_FILE = ASSETS / 'native' / 'sms_runtime.profdata'
RECORD_FILE = ASSETS / 'native' / 'sms_runtime.json'
PROJECT_PROFILE = 'runtime_pgo.profdata'        # the copy inside a game folder, so a kept build does not depend on ASSETS
# The same list as RR_PGO_FILES in native/CMakeLists.txt (tests/test_sega8_pgo.py compares them).
PROFILED = ('runtime_glue.c', 'runtime_video.c', 'runtime_audio.c', 'runtime_reference.c', 'banked_dispatch.c')
PER_GAME = ('game_banked.h', 'game_layout.h', 'runtime_feedback_config.h')
# Every runtime a conversion can build: console, video standard (the Game Gear has one), mapper.
VARIANTS = tuple((system, standard, mapper) for system, standards in (('sms', ('ntsc', 'pal')), ('gg', ('ntsc',)))
                 for standard in standards for mapper in ('sega', 'codemasters'))


def runtime_digest(game: Path, native: Path, engine: Path) -> str:
    """SHA-256 of what the profiled files of this build are made of: names (no folders) and contents with LF line endings."""
    runner = engine / 'runner'
    found = pgo_guard.include_closure(((game if (game / name).is_file() else native) / name for name in PROFILED),
                                      (game, native, runner, runner / 'include', runner / 'video', runner / 'audio'),
                                      skip=PER_GAME, resolve=True)
    entries = sorted((path.name, pgo_guard.lf(path.read_bytes())) for path in (*found, (native / 'CMakeLists.txt').resolve()))
    return pgo_guard.digest((*entries, ('profiled files', '\n'.join(PROFILED).encode())))


def record() -> dict:
    return pgo_guard.load_record(RECORD_FILE)


def install_profile(game: Path, native: Path, engine: Path, compiler: str | None = ..., *, banked: bool = True) -> tuple[Path | None, str]:
    """(the profile copied into the game folder, or None; the message for the conversion log, empty when there is nothing to say).

    A copy an earlier conversion left is removed when the profile no longer fits, and by a build that takes none: the "functions"
    backend (`banked=False`) was not profiled."""
    copy = game / PROJECT_PROFILE
    pgo_guard.place_profile(copy, None)
    if not banked:
        return None, ''
    if compiler is ...:
        compiler = active_compiler()
    if compiler is None:
        return None, ''
    if os.environ.get('SMSRECOMP_PGO', '').lower() in ('off', '0'):
        return None, 'Runtime profile switched off (SMSRECOMP_PGO): plain build.'
    reason = pgo_guard.why_refused(record(), PROFILE_FILE, compiler,
                                   lambda recorded: isinstance(recorded, dict) and runtime_digest(game, native, engine) in recorded.values(),
                                   'tools/sega8_pgo_profile.py')
    if reason:
        return None, f'Runtime profile NOT used, plain build (slower, same results): {reason}.'
    pgo_guard.place_profile(copy, PROFILE_FILE)
    return copy, 'Runtime built with its recorded profile.'


def variant_digests(work: Path, native: Path, engine: Path) -> dict:
    """The digest of every variant of the runtime, rendered from authored empty cartridges (no game is needed)."""
    import zlib

    from . import core, sega8_conversion
    digests = {}
    for system, standard, mapper in VARIANTS:
        data = bytearray(0x8000)
        if mapper == 'codemasters':                     # the two words codemasters_header reads: they add up to $10000
            data[0x7FE6:0x7FEA] = b'\x01\x00\xff\xff'
        game = work / f'{system}-{standard}-{mapper}'
        shutil.rmtree(game, ignore_errors=True)
        game.mkdir(parents=True)
        data = bytes(data)
        rom = core.Rom(game / f'rom.{system}', data, zlib.crc32(data), hashlib.sha256(data).hexdigest(), False, None, None, system)
        sega8_conversion.prepare_runtime(game, rom, 'variant', engine, standard)
        digests[f'{system}-{standard}-{mapper}'] = runtime_digest(game, native, engine)
    return digests
