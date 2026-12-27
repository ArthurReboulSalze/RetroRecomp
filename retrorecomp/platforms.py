"""Local build target and tool invocation; no cross compilation."""
import os
import platform
import subprocess
import json
import sys
from pathlib import Path
from contextlib import contextmanager
from contextvars import ContextVar

_BUILD_BUDGET = ContextVar('retro_recomp_build_budget', default=None)


def restore_system_library_path() -> None:
    """Do not pass PyInstaller's private libraries to GCC, SDL games or xdg-open.

    The ELF loader has already consumed its search path for this process. A
    frozen child bootloader installs its own path again when it starts.
    """
    if getattr(sys, 'frozen', False) and platform.system() == 'Linux':
        original = os.environ.get('LD_LIBRARY_PATH_ORIG')
        if original is None:
            os.environ.pop('LD_LIBRARY_PATH', None)
        else:
            os.environ['LD_LIBRARY_PATH'] = original


def target_id() -> str:
    machine = platform.machine().lower()
    arch = {'amd64': 'x86_64', 'x86_64': 'x86_64', 'aarch64': 'arm64', 'arm64': 'arm64'}.get(machine)
    if not arch or (os.name != 'nt' and platform.system() != 'Linux'):
        raise RuntimeError(f'Unsupported local build target: {platform.system()} {machine}')
    return f"{'windows' if os.name == 'nt' else 'linux'}-{arch}"


def cmake_target_args() -> list[str]:
    from . import toolchain
    return toolchain.cmake_arguments()


def build_executable(build: Path, name: str) -> Path:
    """Where a CMake build leaves a program: Visual Studio builds keep one
    folder per configuration, Ninja builds (portable tools, Linux) do not."""
    from . import toolchain
    if os.name == 'nt' and toolchain.active() == toolchain.MSVC:
        return build / 'Release' / (name + '.exe')
    return build / (name + '.exe' if os.name == 'nt' else name)


def recompiler_build() -> Path:
    """Where the Master System / Game Gear translator is built."""
    from . import toolchain
    from .paths import ROOT
    return ROOT / ('.deps/recompiler-build' + toolchain.suffix())


# How the static SDL2 of a game is built, besides its revision (1.6.7). The install and the build folder are named after a
# key of these settings, so a library built another way is a different folder: it is never overwritten, never deleted, and a
# tree that still wants the old settings keeps its own library (no half-written libSDL2.a under a game being linked, no
# ping-pong between two branches that share a .deps). Change SDL_BUILD_FLAGS when the way SDL is configured changes.
#   path-map-1: -ffile-prefix-map writes the player's SDL folder as `SDL` in the strings the library keeps (SDL_render_gl.c,
#   SDL_render_gles2.c and SDL_render_sw.c keep their file name for assertions), so that the same game built in two folders is
#   the same file and no folder of the player's computer is in it.
SDL_BUILD_FLAGS = "path-map-1"
SDL_INSTALL_MARKER = "retro-recomp-sdl.txt"      # written last in an install: a folder without it is unfinished
SDL_PATH_NAME = "SDL"


def sdl_install_key() -> str:
    """What the static SDL2 is built with: revision (core.SDL_REV), build flags and toolchain."""
    from . import toolchain
    from .core import SDL_REV
    kind = toolchain.active()
    if kind == toolchain.ANVIL:
        # Retro-Anvil's prebuilt SDL2 comes with its kit: a new kit brings its own (other back ends, another compiler), so the
        # SDL2 a previous kit put in place is never taken for it. The Windows and gcc keys are unchanged.
        from .anvil import KIT
        kind = f'{kind}-{KIT}'
    # ARM64's own flags travel outside the CMake arguments (toolchain._prepare_architecture): an SDL2 built without them is another one.
    flags = ' '.join((SDL_BUILD_FLAGS, *toolchain.architecture_flags()))
    return f"sdl={SDL_REV};flags={flags};toolchain={kind}"


# Where the SDL2 installs live (1.15.2): beside the SDL source checkout (.deps/SDL), never inside it. A prebuilt SDL2 put in place
# before any checkout (Retro-Anvil) made `.deps/SDL` a folder that is not a git checkout, and core.follow_pin then refused to
# clone SDL there: a new installation could not convert a game of the Z80 chain. The build folders stay in the checkout, where
# core.ensure_sdl builds (it needs the sources there anyway).
SDL_INSTALLS = 'SDL-installs'


def _sdl_folder(kind: str) -> Path:
    import hashlib
    from . import toolchain
    from .paths import ROOT
    digest = hashlib.sha256(sdl_install_key().encode()).hexdigest()[:8]
    return ROOT / '.deps' / (SDL_INSTALLS if kind == 'install' else 'SDL') / f'{kind}{toolchain.suffix()}-{digest}'


def _move_earlier_install(prefix: Path) -> None:
    """An install of the same settings a release before 1.15.2 made inside the checkout (.deps/SDL/<same name>) is moved
    to `prefix` rather than built again. Nothing happens when it is incomplete, or when a move fails (it is then built).

    Across processes, the earlier install is claimed first by one atomic rename to a folder of this process beside `prefix`:
    only the process whose rename succeeds goes on, so a process that loses touches nothing. The winner then replaces an
    unfinished folder at `prefix` (a build that stopped, a move an antivirus held) and puts its claim in place (anvil.place_folder,
    under its lock across processes); when a complete install appeared at `prefix` meanwhile, the claim is removed (the same
    settings are there already). Under anvil._SDL_LOCK too (the threads of one process)."""
    import os
    import shutil
    from .anvil import _SDL_LOCK
    earlier = prefix.parent.parent / 'SDL' / prefix.name
    with _SDL_LOCK:
        _settle_claims(prefix)
        if sdl_install_current(prefix) or not sdl_install_current(earlier):
            return
        claim = prefix.with_name(f'{prefix.name}.claim-{os.getpid()}')
        try:
            prefix.parent.mkdir(parents=True, exist_ok=True)
            earlier.rename(claim)
        except OSError:
            return                                    # another process took it, or it cannot be moved: built if needed
        from .anvil import place_folder
        try:
            place_folder(claim, prefix, sdl_install_current)     # another one complete: the claim is removed
        except OSError:
            try:
                claim.rename(earlier)                 # it could not be put in place: the earlier install goes back
            except OSError:
                pass


def _process_running(pid: int) -> bool:
    """Whether process `pid` still runs (True when it cannot be told: its claim is then left alone)."""
    import os
    if pid == os.getpid():
        return True
    if os.name == 'nt':
        import ctypes
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
        kernel.OpenProcess.restype = ctypes.c_void_p
        kernel.GetExitCodeProcess.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_uint32)]
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        handle = kernel.OpenProcess(0x1000, False, pid)          # PROCESS_QUERY_LIMITED_INFORMATION (never os.kill there)
        if not handle:
            return ctypes.get_last_error() == 5                    # access denied: it exists
        try:
            code = ctypes.c_uint32()
            return not kernel.GetExitCodeProcess(handle, ctypes.byref(code)) or code.value == 259    # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except OSError:
        return True
    return True


def _settle_claims(prefix: Path) -> None:
    """A claim left by a process that stopped between its two renames (_move_earlier_install): adopted when it is a complete
    install and `prefix` is not, else removed. A claim whose process still runs is left to it."""
    import shutil
    for claim in prefix.parent.glob(f'{prefix.name}.claim-*'):
        try:
            pid = int(claim.name.rsplit('-', 1)[1])
        except ValueError:
            continue
        if _process_running(pid):
            continue
        try:
            if sdl_install_current(claim):
                from .anvil import place_folder
                place_folder(claim, prefix, sdl_install_current)   # the one placing rule: a complete prefix is never deleted
            else:
                shutil.rmtree(claim)
        except OSError:
            pass


def sdl_install(fetch: bool = True, progress=None, step=None) -> Path:
    """The pinned SDL2 static build for the active toolchain and the current build settings (sdl_install_key).

    When it is missing and Retro-Anvil holds a prebuilt one made for exactly this key, that one is put in place first
    (anvil.place_prebuilt_sdl): every machine reaches SDL through here, so none configures and compiles it then. A
    prebuilt one made for other settings is left aside, and the converter builds SDL itself as before; so does
    RETRO_RECOMP_PREBUILT_SDL=0. `fetch=False` (a status query) never downloads the Windows one; `progress` and `step` show
    that download and the placing in the window (the tools install)."""
    prefix = _sdl_folder('install')
    if not sdl_install_current(prefix):
        _move_earlier_install(prefix)
    if not sdl_install_current(prefix):
        from . import anvil, toolchain
        anvil.place_prebuilt_sdl(prefix, sdl_install_key(), toolchain.active(), fetch=fetch, progress=progress, step=step)
    return prefix


def sdl_build_folder() -> Path:
    """Where that SDL2 is compiled: one folder per key too, kept when a build stops so that the next one goes on."""
    return _sdl_folder('build')


def sdl_install_current(prefix: Path | None = None) -> bool:
    """Whether the static SDL2 of the current key is installed completely (its library and its marker)."""
    prefix = sdl_install() if prefix is None else prefix
    try:
        return ((prefix / sdl_library()).exists()
                and (prefix / SDL_INSTALL_MARKER).read_text(encoding="utf-8").strip() == sdl_install_key())
    except OSError:
        return False


def sdl_compiler_flags(source: Path) -> list[str]:
    """The CMake argument that maps the SDL source folder to `SDL` in the compiled library (quoted when the path has a space)."""
    from . import toolchain
    if toolchain.active() == toolchain.MSVC:
        return []           # cl.exe has no such option; the Visual Studio fallback keeps its folder in the library
    flag = f"-ffile-prefix-map={Path(source).as_posix()}={SDL_PATH_NAME}"
    return [f'-DCMAKE_C_FLAGS="{flag}"' if " " in flag else f"-DCMAKE_C_FLAGS={flag}"]


def sdl_library() -> str:
    from . import toolchain
    return 'lib/SDL2-static.lib' if os.name == 'nt' and toolchain.active() == toolchain.MSVC else 'lib/libSDL2.a'


def build_jobs() -> str:
    """The -j of a compiler build starting now: core_budget's (the share of the conversions running now, within the free
    memory; RETRO_RECOMP_BUILD_JOBS wins within that share). The rule lives there, outside the stamps."""
    from . import core_budget
    return str(core_budget.compile_jobs())


def game_cpu_share() -> int:
    """Host CPUs one game may keep busy now with its own replays (core_budget.share)."""
    from . import core_budget
    return core_budget.share()


@contextmanager
def compilation_budget(parallel_games):
    """Share host compiler workers across games, without changing validation."""
    budget = max(1, available_cpus() // max(1, parallel_games))
    previous = _BUILD_BUDGET.get()
    token = _BUILD_BUDGET.set(min(previous, budget) if previous is not None else budget)
    try:
        yield
    finally:
        _BUILD_BUDGET.reset(token)


def available_cpus():
    return (os.process_cpu_count() if hasattr(os,'process_cpu_count') else os.cpu_count()) or 1


def open_local(path: Path) -> None:
    if os.name == 'nt':
        os.startfile(path)
    else:
        path = path.resolve()
        subprocess.Popen(['xdg-open', str(path)] if path.is_dir() else [str(path)],
                         cwd=path.parent, start_new_session=True)


def require_backend(system: str) -> None:
    if os.name == 'nt':
        return
    from .systems import ALL_PROFILES
    if system not in {profile.id for profile in ALL_PROFILES if profile.linux == 'witnessed'}:
        from .core import ConversionError
        raise ConversionError(f'{system}: Linux integration is still pending for this console profile.')


def claim_cache(root: Path) -> None:
    """A workspace belongs to one local target; copied foreign caches fail closed."""
    from .library import atomic_json
    from .core import ConversionError
    marker = root / 'local-target.json'
    identity = target_id()
    if marker.exists():
        if json.loads(marker.read_text(encoding='utf-8')).get('target') != identity:
            raise ConversionError('This compiler cache belongs to another OS/architecture. Use a separate workspace for ' + identity + '.')
    elif os.name != 'nt' and (root/'recompiler-build/Release/SmsRecomp.exe').exists():
        raise ConversionError('Windows compiler cache found. Start Linux from a source-only workspace.')
    else:
        root.mkdir(parents=True, exist_ok=True)
        atomic_json(marker, {'schema': 1, 'target': identity})
