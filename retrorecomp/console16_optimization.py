"""Optimize the hardware code of 16-bit consoles without changing guest execution or checks.

Retro-Anvil's clang (llvm-mingw on Windows, Zig on Linux since 1.15.2): the Super Nintendo and the Mega Drive (the 32X
through it), ThinLTO and a clang instrumentation profile, `clang_profile()`; RETRO_RECOMP_PGO=0 turns it off.
The system's gcc (Linux without Retro-Anvil, the offline fallback): LTO and a gcc profile, every console of this module.
"""
from pathlib import Path
import json
import re
import os
import shutil
import tempfile
import time

from . import timings
from .core import ConversionError, run
from .platforms import build_executable, build_jobs, cmake_target_args

# Frames of the private training run. The Windows Super Nintendo run is longer: a 600-frame
# boot of the Super FX games has not yet started the code that dominates their frames (Doom
# reaches its first level near frame 1,500); measured, 600 frames give half the gain of 1,800.
TRAINING_FRAMES = 600
CLANG_TRAINING_FRAMES = 1800
# The consoles whose clang build (Retro-Anvil, Windows and Linux) uses the clang profile. It changes how fast the same C runs, never what it does.
CLANG_PROFILE_CONSOLES = ('snes', 'md')
_PLATFORM = 'Windows' if os.name == 'nt' else 'Linux'      # in the conversion's messages

CMAKE = r'''
# Keep large cartridge translations in ordinary objects. Cross-file
# optimization and profiles belong to the hot hardware helpers only.
set(RR16_PGO_AVAILABLE FALSE CACHE INTERNAL "Hardware profile support" FORCE)
set(RR16_PROFILE_MODE "" CACHE STRING "Private hardware profile mode")
set(RR16_PROFILE_DIR "" CACHE PATH "Private hardware profile directory")
set(RR16_PROFILE_DATA "" CACHE FILEPATH "Merged clang profile of this project")
option(RR16_CLANG_PGO "ThinLTO and clang instrumentation profiles (Windows llvm-mingw)" OFF)
if(UNIX AND CMAKE_C_COMPILER_ID STREQUAL "GNU" AND CMAKE_CXX_COMPILER_ID STREQUAL "GNU")
  include(CheckIPOSupported)
  check_ipo_supported(RESULT _rr16_ipo LANGUAGES C CXX)
  if(_rr16_ipo)
    set(RR16_PGO_AVAILABLE TRUE CACHE INTERNAL "Hardware profile support" FORCE)
    get_target_property(RR16_SOURCES game SOURCES)
    foreach(RR16_SOURCE IN LISTS RR16_SOURCES)
      if(RR16_SOURCE MATCHES "\\.(c|cpp)$" AND NOT RR16_SOURCE MATCHES "(^|/)(generated|steps)/" AND NOT RR16_SOURCE MATCHES "md_z80_generated\\.c$")
        set_property(SOURCE "${RR16_SOURCE}" APPEND PROPERTY COMPILE_OPTIONS -flto=2)
        if(RR16_PROFILE_MODE STREQUAL "generate" OR RR16_PROFILE_MODE STREQUAL "use")
          set_property(SOURCE "${RR16_SOURCE}" APPEND PROPERTY COMPILE_OPTIONS "-fprofile-${RR16_PROFILE_MODE}=${RR16_PROFILE_DIR}")
        endif()
        if(RR16_PROFILE_MODE STREQUAL "use")
          set_property(SOURCE "${RR16_SOURCE}" APPEND PROPERTY COMPILE_OPTIONS -fprofile-partial-training -Werror=coverage-mismatch)
        endif()
      endif()
    endforeach()
    target_link_options(game PRIVATE -flto=2)
    if(RR16_PROFILE_MODE STREQUAL "generate" OR RR16_PROFILE_MODE STREQUAL "use")
      target_link_options(game PRIVATE "-fprofile-${RR16_PROFILE_MODE}=${RR16_PROFILE_DIR}")
    endif()
  endif()
elseif(RR16_CLANG_PGO AND CMAKE_C_COMPILER_ID STREQUAL "Clang")
  # Same split as above: the cartridge translation stays in ordinary objects, the hardware
  # code (the engine's sources) gets ThinLTO and the profile. A function the training run
  # never reached, or whose body differs, is compiled without profile data (a warning, never
  # an error): the profile only chooses code layout and inlining, not semantics.
  set(RR16_PGO_AVAILABLE TRUE CACHE INTERNAL "Hardware profile support" FORCE)
  get_target_property(RR16_SOURCES game SOURCES)
  foreach(RR16_SOURCE IN LISTS RR16_SOURCES)
    if(RR16_SOURCE MATCHES "\\.(c|cpp)$" AND NOT RR16_SOURCE MATCHES "(^|/)(generated|steps)/" AND NOT RR16_SOURCE MATCHES "md_z80_generated\\.c$")
      set_property(SOURCE "${RR16_SOURCE}" APPEND PROPERTY COMPILE_OPTIONS -flto=thin)
      if(RR16_PROFILE_MODE STREQUAL "generate")
        set_property(SOURCE "${RR16_SOURCE}" APPEND PROPERTY COMPILE_OPTIONS "-fprofile-instr-generate=${RR16_PROFILE_DIR}/rr-%p.profraw")
      endif()
      if(RR16_PROFILE_MODE STREQUAL "use")
        set_property(SOURCE "${RR16_SOURCE}" APPEND PROPERTY COMPILE_OPTIONS "-fprofile-instr-use=${RR16_PROFILE_DATA}"
                     -Wno-profile-instr-unprofiled -Wno-profile-instr-out-of-date)
      endif()
    endif()
  endforeach()
  target_link_options(game PRIVATE -flto=thin)
  if(RR16_PROFILE_MODE STREQUAL "generate")
    target_link_options(game PRIVATE "-fprofile-instr-generate=${RR16_PROFILE_DIR}/rr-%p.profraw")
  endif()
  # Same inputs, same bytes. lld's call-graph ordering (fed by the profile's call counts) placed
  # the functions in another order from one link to the next, with the same objects; without it
  # the functions stay grouped by the profile's hot and unlikely sections. Ordinary objects (the
  # translation) carry no compile time in their COFF header.
  if(WIN32)
    target_link_options(game PRIVATE -Wl,--Xlink=/call-graph-profile-sort:no)
    target_compile_options(game PRIVATE -mno-incremental-linker-compatible)
  endif()
endif()
'''


def clang_profile(system_id=None):
    """llvm-profdata of Retro-Anvil when this conversion uses ThinLTO and a clang profile (the Super Nintendo and the Mega
    Drive; llvm-mingw's on Windows, the kit's own on Linux), else None."""
    if system_id not in CLANG_PROFILE_CONSOLES or os.environ.get('RETRO_RECOMP_PGO', '1').strip() == '0':
        return None
    from . import toolchain
    if os.name != 'nt':
        from . import anvil
        return anvil.llvm_profdata() if toolchain.active() == toolchain.ANVIL else None
    if toolchain.active() != toolchain.LLVM:
        return None
    tool = toolchain.tools_directory() / 'llvm-mingw' / 'bin' / 'llvm-profdata.exe'
    return tool if tool.is_file() else None


# What a recorded clang profile depends on (profile_key): the game-side files of the project that its build compiles or
# embeds. The host's files are left out on purpose: a profile only chooses code layout and inlining, clang compiles a function
# the profile does not describe (or describes another body of) without profile data, and so a game whose host alone changed
# (an upgrade) builds with the profile its game code was measured with instead of training again.
PROFILE_KEY_LABEL = 'rr16-clang-profile-v1'
PROFILE_KEY_SUFFIXES = ('.c', '.cpp', '.h', '.hpp', '.inc', '.s', '.sfc', '.smc', '.bin', '.cmake')
# CMake lines that do not change what the profile measures: the version label and title (presentation), the job count.
PROFILE_KEY_DROPPED = re.compile(r'^.*(RR_RECOMP_VERSION|RR_GAME_TITLE).*$|/MP\d+', re.MULTILINE)


def _host_names() -> tuple[frozenset, tuple]:
    """The project paths of host files: the copies of the host inputs below native/ (stamp_inputs.HOST_NATIVE) that a
    project keeps at its top (retro_menu.c, the filters, fonts and audio output), and the host kit's folder."""
    from .stamp_inputs import HOST_NATIVE
    return frozenset(name for name in HOST_NATIVE if '/' not in name), ('hostkit/',)


def profile_key(project: Path, system_id: str, frames: int) -> str:
    """The key a clang profile of this project is recorded under (object_store): the label, the machine, the training
    length, the pinned toolchain, and every game-side source, header, cartridge and CMake file of the project by its
    relative path and bytes (CMakeLists.txt without PROFILE_KEY_DROPPED). The build folder, the checks and the earlier
    profile are not sources."""
    from . import toolchain
    from .object_store import file_key
    top_level, prefixes = _host_names()
    parts = [PROFILE_KEY_LABEL, system_id, frames, json.dumps(toolchain.describe(), sort_keys=True)]
    for folder, folders, names in os.walk(project):
        relative_folder = Path(folder).relative_to(project).as_posix()
        if relative_folder == '.':
            folders[:] = [name for name in folders if name not in ('build', 'checks') and not name.startswith('hardware-profile')]
        folders.sort()
        for name in sorted(names):
            path = Path(folder) / name
            relative = path.relative_to(project).as_posix()
            if name != 'CMakeLists.txt' and path.suffix.lower() not in PROFILE_KEY_SUFFIXES:
                continue
            if relative.startswith(prefixes) or (relative_folder == '.' and name in top_level):
                continue
            data = path.read_bytes()
            if name == 'CMakeLists.txt':
                data = PROFILE_KEY_DROPPED.sub('', data.decode('utf-8')).encode('utf-8')
            parts += [relative, data]
    return file_key(*parts)


def build_game(project: Path, cmake: Path, generator: str, sdl: Path, emit, system_id=None) -> None:
    clang = clang_profile(system_id)
    frames = CLANG_TRAINING_FRAMES if clang else TRAINING_FRAMES
    # A profile this game code was measured with before (object_store): the build uses it and does not train.
    from . import object_store
    key = profile_key(project, system_id, frames) if clang else None
    recorded = object_store.recorded_profile(key) if key else None
    # Outside the temporary folder: later rebuilds in this build folder (the checks tools edit and
    # recompile a source) must still find it, and clang refuses a missing profile.
    profile_data = project / 'hardware-profile.profdata'
    with tempfile.TemporaryDirectory(prefix='hardware-profile-', dir=project) as temporary:
        profile = Path(temporary)

        def build(mode):
            with timings.phase('compile'):
                run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(),
                     f'-DCMAKE_PREFIX_PATH={sdl.as_posix()}', f'-DRR16_PROFILE_MODE={mode}',
                     f'-DRR16_PROFILE_DIR={profile.as_posix()}', f'-DRR16_CLANG_PGO={"ON" if clang else "OFF"}',
                     f'-DRR16_PROFILE_DATA={profile_data.as_posix()}'],
                    log=project / 'build.log', timeout=600)
                run([cmake, '--build', project / 'build', '--config', 'Release', '--target', 'game',
                     '--parallel', build_jobs()], log=project / 'build.log', timeout=1800)

        def train():
            """The private training run; returns its counters. Any shortfall raises."""
            training = profile / 'training'
            training.mkdir()
            private_game = training / 'game'
            shutil.copy2(build_executable(project / 'build', 'game'), private_game)
            # No UI, host audio, or ordinary saves. Compiler counters are
            # private temporary data, never shared compilation knowledge.
            report = training / 'report.json'
            run([private_game, '--frames', str(frames), '--play', '--report', report], cwd=training,
                log=project / 'build.log', timeout=1200)
            result = json.loads(report.read_text(encoding='utf-8'))
            counters = list(profile.rglob('*.profraw' if clang else '*.gcda'))
            if result.get('frames') != frames or not counters:
                raise ConversionError('Hardware profiling did not complete. The training executable will not be exported.')
            if clang:
                profile_data.unlink(missing_ok=True)
                run([clang, 'merge', f'-output={profile_data.as_posix()}', *counters],
                    log=project / 'build.log', timeout=600)
                if not profile_data.is_file():
                    raise ConversionError('Hardware profiling produced no profile. The training executable will not be exported.')

        seconds = 0.0
        source = 'trained'
        if recorded:
            # A fresh build folder: Ninja does not follow the profile's content, only its path, and a later pass of the same
            # conversion brings another profile to the same path; objects of two profiles do not link under ThinLTO
            # (« ProfileSummary: IDs have conflicting values »). The objects come back from the cache (object_store).
            shutil.rmtree(project / 'build', ignore_errors=True)
            shutil.copyfile(recorded, profile_data)
            build('use')
            cache = (project / 'build/CMakeCache.txt').read_text(encoding='utf-8')
            enabled = 'RR16_PGO_AVAILABLE:INTERNAL=TRUE' in cache
            if not enabled or 'RR16_PROFILE_MODE:STRING=use' not in cache:
                raise ConversionError('The recorded hardware profile could not be used by this build.')
            source = 'recorded'
            emit(f'{_PLATFORM}: the hardware code is optimized with the profile measured on this same game code before; '
                 'no training run. The route checks follow.')
        else:
            build('generate')
            cache = (project / 'build/CMakeCache.txt').read_text(encoding='utf-8')
            enabled = 'RR16_PGO_AVAILABLE:INTERNAL=TRUE' in cache
        if enabled and not recorded:
            emit((f'{_PLATFORM}: optimizing the hardware code on a short native run; the route checks follow.' if clang else
                  'Linux: optimizing hardware helpers on a short native run; the route checks follow.'))
            start = time.perf_counter()
            try:
                with timings.phase('profile_training'):
                    train()
            except ConversionError as error:
                if not clang:
                    raise
                # The profile only chooses code layout and inlining. Where the training run fails (a
                # game that stops before the training frames, a missing tool) the export is built
                # without it; the validation that follows judges the game as it always did.
                emit(f'{_PLATFORM}: no hardware profile (' + str(error).splitlines()[0] + ') - ordinary build.')
                profile_data.unlink(missing_ok=True)
                clang = None
                enabled = False
                build('')
            else:
                seconds = time.perf_counter() - start
                build('use')
                cache = (project / 'build/CMakeCache.txt').read_text(encoding='utf-8')
                if 'RR16_PROFILE_MODE:STRING=use' not in cache:
                    raise ConversionError('Refusing to export an instrumented training executable.')
                if clang and key:
                    try:
                        object_store.record_profile(key, profile_data)
                    except OSError:
                        pass                 # a full disk or a removed cache: the next conversion trains again
        (project / 'hardware-optimization.json').write_text(json.dumps({
            'profile_guided': enabled, 'training_frames': frames if enabled and source == 'trained' else 0,
            'training_seconds': seconds, **({'compiler_profile': 'clang-thinlto'} if enabled and clang else {}),
            **({'profile_source': source, 'profile_key': key} if enabled and clang else {}),
        }, indent=2), encoding='utf-8')
