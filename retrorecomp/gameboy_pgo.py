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

Where it applies: the profile is given to the C files of `runtime/src` listed in PROFILED_SOURCES, and to no other file of the library (the host kit shell,
the feedback and platform layers are not profiled: they change often and belong to other work). The digest of a project covers what those files are built from:
the files themselves and every file they include (a menu or a font the profiled code does not include does not move it), the library's CMake file (its sources)
and the compile flags, definitions and include folders the project's CMake file gives the library (a statement over several lines included), and the list
PROFILED_SOURCES itself. Line endings do not count (Windows writes CRLF, Linux LF).

When it applies: the compiler is the converter's own clang (llvm-mingw) of the version the profile was recorded with, and the digest of the project is the
recorded one (`native/gb_pgo_<machine>.json`). With another compiler (Visual Studio, the GCC of a Linux distribution) the measure does not exist and the
conversion says nothing about it. With the clang of another version, or with a runtime that changed, the build is the plain one and the conversion says why: a
profile that no longer matches the code would be partly ignored by the compiler without a word, which is the failure to avoid.
The profile is copied into the project (`gb_pgo.profdata`) so that a kept build does not depend on where the converter keeps its files. The one warning left off is
`-Wno-profile-instr-unprofiled` (a function the training route never ran has no counters: normal); a counter set that no longer matches its function
(`-Wprofile-instr-out-of-date`) stays visible in the build log and, with `RR_GB_PGO_STRICT=ON` (the recorder's check), stops the build.
The Windows link option `--Xlink=/call-graph-profile-sort:no` keeps the bytes of two builds of the same inputs equal (lld's call-graph ordering follows the
profile and is not repeatable otherwise).
"""
from __future__ import annotations

import hashlib
import json
import re
import shutil
from pathlib import Path

from .paths import ASSETS

NATIVE = ASSETS / 'native'
PROFILE_FILES = {'dmg': 'gb_pgo_dmg.profdata', 'cgb': 'gb_pgo_cgb.profdata'}
RECORD_FILES = {'dmg': 'gb_pgo_dmg.json', 'cgb': 'gb_pgo_cgb.json'}
PROJECT_PROFILE = 'gb_pgo.profdata'         # the copy inside a generated project
# The C files of runtime/ that gbrt compiles with the profile: those of runtime/CMakeLists.txt (the host kit shell, the feedback and platform layers and the
# vendored Dear ImGui are not profiled).
PROFILED_SOURCES = ('src/gbrt.c', 'src/gbrt_data_mod.c', 'src/gbrt_hash.c', 'src/gbrt_host_configuration.c', 'src/gbrt_port.c',
                    'src/gbrt_presentation.c', 'src/gbrt_semantic.c', 'src/differential.c', 'src/interpreter.c', 'src/ppu.c', 'src/audio.c',
                    'src/audio_stats.c')


def _lines(data: bytes) -> bytes:
    return data.replace(b'\r\n', b'\n')


_INCLUDE = re.compile(rb'^[ \t]*#[ \t]*include[ \t]+"([^"]+)"', re.MULTILINE)


def built_from(project: Path) -> list[Path]:
    """The profiled sources and every file they include (quoted includes, found where the compiler looks: beside the file, runtime/include,
    runtime/src, the project folder), sorted. A file of the host kit shell or of the platform layer that the profiled sources do not include is not here."""
    runtime = project / 'runtime'
    found: dict[Path, None] = {}
    pending = [runtime / name for name in PROFILED_SOURCES]
    while pending:
        path = pending.pop()
        if path in found or not path.is_file():
            continue
        found[path] = None
        for name in _INCLUDE.findall(path.read_bytes()):
            for folder in (path.parent, runtime / 'include', runtime / 'src', project):
                candidate = folder / name.decode('utf-8', 'replace')
                if candidate.is_file():
                    pending.append(candidate)
                    break
    return sorted(found)


# The statements of the project's CMake file that decide how the profiled sources are compiled: the optimisation and section flags for every target, and what
# the project gives the library `gbrt` (definitions, options, include folders). The per-game parts (its sources, icon, resources) are not here: they do not move
# the code of the runtime.
_FLAG_STATEMENT = re.compile(
    r'^[ \t]*(?:add_compile_options|add_compile_definitions|add_definitions|target_compile_definitions\(gbrt|target_compile_options\(gbrt'
    r'|target_include_directories\(gbrt|set\((?:CMAKE_BUILD_TYPE|CMAKE_C_FLAGS))', re.IGNORECASE)


def flag_statements(text: str) -> list[str]:
    """Those statements of a CMake file, in file order, each on one line with its spaces collapsed (a statement may run over several lines). The converter's
    version number (used by the menu only, not profiled) is left out."""
    found: list[str] = []
    current: list[str] | None = None
    depth = 0
    for raw in text.split('\n'):
        line = raw if '[[' in raw else raw.split('#', 1)[0]      # a bracket argument may hold a '#'; a comment is not part of a statement
        if current is None:
            if not _FLAG_STATEMENT.match(line):
                continue
            current, depth = [], 0
        current.append(line.strip())
        depth += line.count('(') - line.count(')')
        if depth <= 0:
            statement = ' '.join(' '.join(current).split())
            if 'RR_RECOMP_VERSION' not in statement:
                found.append(statement)
            current = None
    return found


def runtime_digest(project: Path) -> str:
    """SHA-256 of what the profiled sources are built from (see the module's docstring), by relative path and with LF line endings."""
    digest = hashlib.sha256()

    def add(name: str, data: bytes) -> None:
        digest.update(name.encode() + b'\0' + _lines(data) + b'\0')

    for path in built_from(project):
        add(path.relative_to(project).as_posix(), path.read_bytes())
    cmake = project / 'runtime' / 'CMakeLists.txt'
    if cmake.is_file():
        add('runtime/CMakeLists.txt', cmake.read_bytes())
    root = project / 'CMakeLists.txt'
    if root.is_file():      # the flags, definitions and include folders the project gives the library (see flag_statements)
        add('flags', '\n'.join(flag_statements(_lines(root.read_bytes()).decode('utf-8', 'replace'))).encode())
    add('profiled sources', '\n'.join(PROFILED_SOURCES).encode())
    return digest.hexdigest()


def record_of(model: str) -> dict:
    try:
        entry = json.loads((NATIVE / RECORD_FILES[model]).read_text(encoding='utf-8'))
    except (OSError, ValueError):
        return {}
    return entry if isinstance(entry, dict) else {}


def active_compiler() -> str | None:
    """'llvm-mingw <version>' when the converter builds with its portable clang, else None (Visual Studio, a Linux distribution's compiler)."""
    from . import toolchain
    description = toolchain.describe()
    return description.get('compiler') if description.get('kind') == toolchain.LLVM else None


def profile_for(project: Path, model: str, compiler: str | None = ...) -> tuple[Path | None, str]:
    """(profile file, reason): the file when it exists and was recorded on exactly this runtime with this compiler, else None and why.

    The reason is empty when the measure does not exist for the build (another compiler): the conversion then says nothing about it."""
    model = 'cgb' if model == 'cgb' else 'dmg'
    if compiler is ...:
        compiler = active_compiler()
    if compiler is None:
        return None, ''
    entry = record_of(model)
    path = NATIVE / PROFILE_FILES[model]
    try:
        profile_bytes = path.read_bytes() if entry else b''
    except OSError:
        profile_bytes = b''
    if not entry or not profile_bytes:
        return None, 'no recorded profile for this machine'
    if hashlib.sha256(profile_bytes).hexdigest() != entry.get('profile_sha256'):
        return None, 'the recorded profile file does not match its record'
    if entry.get('compiler') != compiler:
        return None, (f'the profile was recorded with {entry.get("compiler") or "an unknown compiler"}, this build uses {compiler} '
                      '(run tools/gameboy_pgo_profile.py record)')
    if runtime_digest(project) != entry.get('runtime_sha256'):
        return None, 'the runtime changed since the profile was recorded (run tools/gameboy_pgo_profile.py record)'
    return path, 'recorded profile applied'


def install_profile(project: Path, model: str, compiler: str | None = ...) -> tuple[bool, str]:
    """Copies the profile that fits into the project (gb_pgo.profdata): (used, reason). Removes a copy an earlier conversion left when it does not fit."""
    file, reason = profile_for(project, model, compiler)
    copy = project / PROJECT_PROFILE
    if file is None:
        copy.unlink(missing_ok=True)
        return False, reason
    shutil.copyfile(file, copy)
    return True, reason


PROFILE_OPTION = 'RR_GB_PGO'
_SOURCES = ' '.join(PROFILED_SOURCES)
CMAKE = f'''
# The runtime library's own C files built with their recorded profile (retrorecomp/gameboy_pgo.py): only when the converter switches it on, with the profile it
# copied here, and only with clang. No other file of the library gets it. -Wno-profile-instr-unprofiled: a function the training route never ran has no counters.
set(RR_GB_PGO OFF CACHE BOOL "Build the runtime library's C files with the recorded clang profile (gb_pgo.profdata)")
set(RR_GB_PGO_STRICT OFF CACHE BOOL "A profile that no longer matches its function stops the build")
set(RR_GB_PGO_SOURCES {_SOURCES})
if(RR_GB_PGO AND CMAKE_C_COMPILER_ID STREQUAL "Clang" AND EXISTS "${{CMAKE_CURRENT_SOURCE_DIR}}/gb_pgo.profdata")
    set(RR_GB_PGO_FILES "")
    foreach(RR_GB_PGO_NAME IN LISTS RR_GB_PGO_SOURCES)
        list(APPEND RR_GB_PGO_FILES "${{CMAKE_CURRENT_SOURCE_DIR}}/runtime/${{RR_GB_PGO_NAME}}")
    endforeach()
    set(RR_GB_PGO_OPTIONS "-fprofile-instr-use=${{CMAKE_CURRENT_SOURCE_DIR}}/gb_pgo.profdata" -Wno-profile-instr-unprofiled)
    if(RR_GB_PGO_STRICT)
        list(APPEND RR_GB_PGO_OPTIONS -Werror=profile-instr-out-of-date)
    endif()
    set_source_files_properties(${{RR_GB_PGO_FILES}} TARGET_DIRECTORY gbrt PROPERTIES
        COMPILE_OPTIONS "${{RR_GB_PGO_OPTIONS}}" OBJECT_DEPENDS "${{CMAKE_CURRENT_SOURCE_DIR}}/gb_pgo.profdata")
    if(WIN32)
        target_link_options(game PRIVATE -Wl,--Xlink=/call-graph-profile-sort:no)
    endif()
endif()
'''

# The recorder's instrumented build: the same files, and no others (tools/gameboy_pgo_profile.py).
CMAKE_INSTRUMENT = f'''
set(RR_GB_PGO_SOURCES {_SOURCES})
set(RR_GB_PGO_FILES "")
foreach(RR_GB_PGO_NAME IN LISTS RR_GB_PGO_SOURCES)
    list(APPEND RR_GB_PGO_FILES "${{CMAKE_CURRENT_SOURCE_DIR}}/runtime/${{RR_GB_PGO_NAME}}")
endforeach()
set_source_files_properties(${{RR_GB_PGO_FILES}} TARGET_DIRECTORY gbrt PROPERTIES COMPILE_OPTIONS "-fprofile-instr-generate")
target_link_options(game PRIVATE -fprofile-instr-generate)
'''


def adapt_cmake(source: str) -> str:
    """The project's CMakeLists with the profile option (inert while RR_GB_PGO is OFF)."""
    return source + CMAKE
