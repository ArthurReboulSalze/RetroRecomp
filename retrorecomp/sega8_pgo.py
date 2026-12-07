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
import json
import os
import re
import shutil
from pathlib import Path

from .paths import ASSETS

PROFILE_FILE = ASSETS / 'native' / 'sms_runtime.profdata'
RECORD_FILE = ASSETS / 'native' / 'sms_runtime.json'
PROJECT_PROFILE = 'runtime_pgo.profdata'        # the copy inside a game folder, so a kept build does not depend on ASSETS
# The same list as RR_PGO_FILES in native/CMakeLists.txt (tests/test_sega8_pgo.py compares them).
PROFILED = ('runtime_glue.c', 'runtime_video.c', 'runtime_audio.c', 'runtime_reference.c', 'banked_dispatch.c')
PER_GAME = ('game_banked.h', 'game_layout.h', 'runtime_feedback_config.h')
VARIANTS = tuple((system, standard, mapper) for system in ('sms', 'gg') for standard in ('ntsc', 'pal') for mapper in ('sega', 'codemasters'))
_INCLUDE = re.compile(rb'^[ \t]*#[ \t]*include[ \t]+"([^"]+)"', re.MULTILINE)


def runtime_digest(game: Path, native: Path, engine: Path) -> str:
    """SHA-256 of what the profiled files of this build are made of: names (no folders) and contents with LF line endings."""
    runner = engine / 'runner'
    folders = (game, native, runner, runner / 'include', runner / 'video', runner / 'audio')
    found: dict[Path, None] = {}
    pending = [(game if (game / name).is_file() else native) / name for name in PROFILED]
    while pending:
        path = pending.pop().resolve()
        if path in found or not path.is_file():
            continue
        found[path] = None
        for raw in _INCLUDE.findall(path.read_bytes()):
            name = raw.decode('utf-8', 'replace')
            if Path(name).name in PER_GAME:
                continue
            for folder in (path.parent, *folders):
                if (folder / name).is_file():
                    pending.append(folder / name)
                    break
    digest = hashlib.sha256()
    entries = sorted((path.name, path.read_bytes().replace(b'\r\n', b'\n')) for path in (*found, (native / 'CMakeLists.txt').resolve()))
    for name, data in (*entries, ('profiled files', '\n'.join(PROFILED).encode())):
        digest.update(name.encode() + b'\0' + data + b'\0')
    return digest.hexdigest()


def active_compiler() -> str | None:
    """'llvm-mingw <version>' when the converter builds with its portable clang, else None."""
    from . import toolchain
    description = toolchain.describe()
    return description.get('compiler') if description.get('kind') == toolchain.LLVM else None


def record() -> dict:
    try:
        entry = json.loads(RECORD_FILE.read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return entry if isinstance(entry, dict) else {}


def install_profile(game: Path, native: Path, engine: Path, compiler: str | None = ...) -> tuple[Path | None, str]:
    """(the profile copied into the game folder, or None; the message for the conversion log, empty when there is nothing to say).

    A copy an earlier conversion left is removed when the profile no longer fits."""
    copy = game / PROJECT_PROFILE
    copy.unlink(missing_ok=True)
    if compiler is ...:
        compiler = active_compiler()
    if compiler is None:
        return None, ''
    if os.environ.get('SMSRECOMP_PGO', '').lower() in ('off', '0'):
        return None, 'Runtime profile switched off (SMSRECOMP_PGO): plain build.'
    entry = record()
    try:
        data = PROFILE_FILE.read_bytes()
    except OSError:
        data = b''
    refused = 'Runtime profile NOT used, plain build (slower, same results): '
    if not entry or not data:
        return None, refused + 'no recorded profile.'
    if hashlib.sha256(data).hexdigest() != entry.get('profile_sha256'):
        return None, refused + 'the profile file does not match its record.'
    if entry.get('compiler') != compiler:
        return None, refused + f'it was recorded with {entry.get("compiler")}, this build uses {compiler} (tools/sega8_pgo_profile.py record).'
    if runtime_digest(game, native, engine) not in (entry.get('runtime_sha256') or {}).values():
        return None, refused + 'the runtime changed since it was recorded (tools/sega8_pgo_profile.py record).'
    copy.write_bytes(data)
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
