"""Build of the ScummVM runtime behind the adventure exes (docs/SCUMMVM.md).

This module is Retro-Recomp's own build script (MIT). It drives the build of a separate GPL program: the pinned ScummVM
release with the patch series of native/scummvm (GPL-3.0-or-later). Nothing of ScummVM is imported, copied or linked here;
ScummVM and FreeType are fetched into .deps at build time like the other upstreams (docs/UPSTREAMS.md).

One runtime is built per engine family; the family of a game comes from the engine ScummVM's own detection reports, through
`FAMILY_OF_ENGINE` (an engine missing from the table is its own family). No game is named here. The runtime carries only the
five game-menu languages (en, fr, it, es, de) and no CJK font. A separate "detect" runtime holds the detection tables of every
engine and is used only to ask which game a folder holds.
"""
from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import subprocess
import tarfile
import time
import urllib.request
import zipfile
from pathlib import Path
from typing import Callable

# Never from this file's location: a packaged exe runs its modules from a temporary folder removed when it closes. ROOT is where .deps
# lives (the exe's folder, or the project when the exe is in Export); the patches travel inside the exe (ASSETS).
from .paths import ASSETS, ROOT

PATCH_DIRECTORY = ASSETS / 'native' / 'scummvm' / 'patches'

# The CRT looks of patch 0004 are the host kit's own code (MIT, and CRTS, public domain): one source for every machine, so the
# patch does not carry a copy of it. These files of native/ are put beside the patched sources at build time (never into the
# repository), where the patch's rr-crt.c includes them. The folders hold what the patches add: removed before the patches are
# applied again, so that a patch that creates a file there can be applied to a tree that was patched before.
KIT_FILES = ('native/scanlines.h', 'native/scanline_sdl.h', 'native/hostkit/shell/rrhk_crts.inc', 'native/hostkit/shell/rrhk_crt_shader.inc')
KIT_FOLDER = 'backends/graphics/surfacesdl/rr-crt/kit'
PATCH_ADDED_FOLDERS = ('backends/fs/packed', 'backends/graphics/surfacesdl/rr-crt')
# Patch 0005 (custom settings per game) uses the host kit's own test of a profile's name: that one function is cut out of the
# kit's source at build time, so there is no copy of it to keep in step (docs/HOST_KIT.md D36).
KIT_EXCERPT_SOURCE = 'native/hostkit/shell/rrhk_input.c'
KIT_EXCERPT_START = 'bool rrhk_profile_name_ok('
KIT_EXCERPT_TARGET = 'backends/fs/packed/kit/rr_profile_name.inc'
# The same patch makes a profile from the base file when the player switches to the game's own settings (3 December 2026): the
# kit's first copy (the helpers and profile_bytes of rrhk_profile_switch.inc), cut out the same way, one copy for every machine.
KIT_COPY_SOURCE = 'native/hostkit/shell/rrhk_profile_switch.inc'
KIT_COPY_START = 'static unsigned unit_lower('
KIT_COPY_END = '/* Make `target` from the base file'
KIT_COPY_TARGET = 'backends/fs/packed/kit/rr_profile_copy.inc'

SCUMMVM_URL = 'https://github.com/scummvm/scummvm.git'
SCUMMVM_TAG = 'v2026.4.0'
SCUMMVM_REV = '7d2709da5136866589f7602f5f5a7b17de03420e'
FREETYPE_URL = 'https://github.com/freetype/freetype.git'
FREETYPE_TAG = 'VER-2-13-3'
FREETYPE_REV = '42608f77f20749dd6ddc9e0536788eaad70ea4b5'

# The audio decoders (Arthur's yes of 27 November 2026): Ogg Vorbis and FLAC (the Xiph libraries, BSD-3-Clause) and MP3 (libmad,
# GPL-2.0-or-later: fine inside the GPL-3 runtime, never in the MIT code). Static, built here before the runtime, in one prefix.
# The three Xiph libraries are git tags like FreeType; libmad is a tarball (no git, no CMake), pinned by its size and SHA-256.
OGG_URL = 'https://github.com/xiph/ogg.git'
OGG_TAG = 'v1.3.5'
OGG_REV = 'e1774cd77f471443541596e09078e78fdc342e4f'
VORBIS_URL = 'https://github.com/xiph/vorbis.git'
VORBIS_TAG = 'v1.3.7'
VORBIS_REV = '0657aee69dec8508a0011f47f3b69d7538e9d262'
FLAC_URL = 'https://github.com/xiph/flac.git'
FLAC_TAG = '1.4.3'
FLAC_REV = '28e4f0528c76b296c561e922ba67d43751990599'
LIBMAD_VERSION = '0.15.1b'
LIBMAD_URL = f'https://downloads.sourceforge.net/project/mad/libmad/{LIBMAD_VERSION}/libmad-{LIBMAD_VERSION}.tar.gz'
LIBMAD_SIZE = 502379
LIBMAD_SHA256 = 'bbfac3ed6bfbc2823d3775ebb931087371e142bb0e9bb1bee51a76a6e0078690'
LIBMAD_FOLDER = f'libmad-{LIBMAD_VERSION}'
# Debian's two security fixes of libmad (DSA-4192-1 / DLA-1380-1, package 0.15.1b-8+deb9u1, by Kurt Roeckx; Arthur's yes of 28 November
# 2026), carried byte for byte as Debian ships them and applied in this order to a copy of the tarball's sources: the size of the
# main data (CVE-2017-8372, CVE-2017-8373) and the size checked before every read (CVE-2017-8374). GPL-2.0-or-later, like libmad.
LIBMAD_PATCH_DIRECTORY = ASSETS / 'native' / 'scummvm' / 'libmad'
LIBMAD_PATCH_SOURCE = 'https://sources.debian.org/data/main/libm/libmad/0.15.1b-8%2Bdeb9u1/debian/patches/'
LIBMAD_PATCHES = (('md_size.diff', 2295, '6bb89c1b244912e6a863b451743e4c19145f0b75b8ac502eedc5f8b9bf998fdd'),
                  ('length-check.patch', 24629, '388f2fde37cb6bce2f58324880095efc41e490f41ef06bbac8ca850f7ac58728'))

# The GUI translations kept in the runtime: with English (the source language), the five game-menu languages.
GUI_TRANSLATIONS = ('fr_FR', 'de_DE', 'es_ES', 'it_IT')
# The fonts of dists/engine-data/fonts.dat kept for the menus of those languages (prefixes of the member names).
KEPT_FONTS = ('Liberation', 'GoMono', 'SourceCodeVariable', 'ms_sans_serif', 'system', 'README', 'version')

DISABLED_LIBRARIES = ('zlib', 'fribidi', 'png', 'mpeg2', 'theoradec', 'jpeg', 'fluidsynth', 'libcurl', 'sdlnet')
# The decoders of the game families (not of the detection runtime, which never plays a sound).
DECODER_LIBRARIES = ('ogg', 'vorbis', 'flac', 'mad')
DECODER_LINK = ('vorbisfile', 'vorbis', 'ogg', 'FLAC', 'mad')      # in this order after everything (a static link needs it)
DISABLED_FEATURES = ('opengl', 'opengl_game_classic', 'opengl_game_shaders', 'tinygl', '3d', 'http', 'basic-net', 'cloud',
                     'enet', 'taskbar', 'printing', 'dialogs', 'tts', 'nasm', 'updates')

# Engine reported by ScummVM's detection -> build family; an engine missing here is a family of its own.
FAMILY_OF_ENGINE: dict[str, str] = {}
# Family -> the create_project engines it enables (the sub-engines a detected engine may need).
FAMILY_ENGINES: dict[str, tuple[str, ...]] = {
    'scumm': ('scumm', 'scumm_7_8'),
    'sci': ('sci', 'sci32'),
    'kyra': ('kyra', 'lol', 'eob'),
    'agos': ('agos', 'agos2'),
}
# The detection runtime: the detection tables of all engines (--enable-detection-full), plus the engines whose fallback
# detection (unknown variants of known games) needs the engine itself: those whose MetaEngine implements
# fallbackDetectExtern, read from the ScummVM tree (`fallback_engines`), and a small engine when there is none.
DETECT_FAMILY = 'detect'
DETECT_ENGINES = ('lure',)

NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def _run_registered(*args, **kwargs):
    """core.conversion_run (the tests stand in for it here)."""
    from .core import conversion_run
    return conversion_run(*args, **kwargs)



# What the player reads when a build stops. The window shows them in its language: i18n.log_text finds each one by its English
# text, which is the 'scummvm_download_failed' and 'scummvm_build_failed' of its catalogue. The raw output stays in the log.
DOWNLOAD_FAILED = "ScummVM's files could not be downloaded. Check the internet connection, then try again. Details: {log}"
BUILD_FAILED = "ScummVM could not be built on this computer, so nothing was converted. Try again; the details are in {log}"


class ScummvmBuildError(RuntimeError):
    """`key`: the interface sentence of a folder scan that this stopped (the conversion of one game shows the text itself)."""
    key = 'scummvm_detect_failed'


class ScummvmToolsMissing(ScummvmBuildError):
    """The build tools are not installed: nothing was started (discovery and the interface answer with a sentence)."""
    key = 'scummvm_tools_missing'


class ScummvmDownloadFailed(ScummvmBuildError):
    """A pinned source could not be fetched: no network, most of the time."""
    key = 'scummvm_detect_offline'


def family_for(engine: str) -> str:
    """The build family of an engine id reported by ScummVM's detection."""
    return FAMILY_OF_ENGINE.get(engine, engine)


def fallback_engines(tree: Path | None = None) -> tuple[str, ...]:
    """The engines of the ScummVM tree whose fallback detection needs the engine (fallbackDetectExtern in its sources)."""
    tree = tree or scummvm_checkout()
    found = set()
    for source in (tree / 'engines').glob('*/*.cpp'):
        try:
            if 'fallbackDetectExtern' in source.read_text(encoding='utf-8', errors='replace'):
                found.add(source.parent.name)
        except OSError:
            continue
    return tuple(sorted(found))


def engines_for(family: str) -> tuple[str, ...]:
    if family == DETECT_FAMILY:
        return fallback_engines() or DETECT_ENGINES
    return FAMILY_ENGINES.get(family, (family,))


def deps_directory() -> Path:
    return ROOT / '.deps'


def scummvm_checkout() -> Path:
    return deps_directory() / 'scummvm'


def freetype_checkout() -> Path:
    return deps_directory() / 'freetype'


def codecs_install() -> Path:
    """The prefix the audio decoders are installed in (include/, lib/)."""
    return build_root() / 'codecs-install'


def codec_identity() -> dict:
    return {'ogg': OGG_REV, 'vorbis': VORBIS_REV, 'flac': FLAC_REV, 'libmad': LIBMAD_VERSION, 'libmad_sha256': LIBMAD_SHA256,
            'libmad_patches': [digest for _, _, digest in LIBMAD_PATCHES]}


def build_root() -> Path:
    return deps_directory() / 'scummvm-build'


def runtime_path(family: str) -> Path:
    """The stripped runtime of a family (Windows: .exe)."""
    return build_root() / family / ('scummvm-runtime' + ('.exe' if os.name == 'nt' else ''))


def data_path(family: str) -> Path:
    """Where a runtime's data files are collected when the platform has no embedded resources (Linux): the engine data
    (`lure.dat`...), the GUI themes and fonts, packed into every exe as `.rr/data`. Windows embeds them in the runtime."""
    return build_root() / family / 'data'


# The theme of every ScummVM menu, recoloured by the patch series, and the files of its zip (as gui/themes/scummtheme.py builds it).
THEME = 'scummremastered'
THEME_FILES = ('.stx', '.bmp', '.fcc', '.ttf', '.png', '.svg')
# The GUI files the Windows resource script embeds and a pack must carry elsewhere (shaders need OpenGL: not carried).
GUI_DATA = ('scummclassic.zip', 'scummmodern.zip', 'scummremastered.zip', 'gui-icons.dat', 'translations.dat')
_LIST_ENTRY = re.compile(r'^DIST_FILES_LIST\s*\+=\s*(\S+)', re.M)
_LIST_BLOCK = re.compile(r'^ifdef\s+(\w+)\n(.*?)^endif', re.M | re.S)


def data_files(tree: Path, engines: tuple) -> list:
    """The data files ScummVM's own make lists (`dists/engine-data/engine_data*.mk`) name for these engines: the core files,
    the engine data of the enabled engines, and fonts.dat (FreeType is linked). Same content as what the Windows build embeds
    through its resource lists; the CJK fonts list (engine_data_big.mk) is left out."""
    folder = tree / 'dists' / 'engine-data'
    enabled = {f'ENABLE_{engine.upper()}' for engine in engines} | {'USE_FREETYPE2'}
    found = _LIST_ENTRY.findall((folder / 'engine_data_core.mk').read_text(encoding='utf-8'))
    text = (folder / 'engine_data.mk').read_text(encoding='utf-8')
    for condition, body in _LIST_BLOCK.findall(text):
        if condition in enabled:
            found += _LIST_ENTRY.findall(body)
    return [tree / relative for relative in dict.fromkeys(found)]


def collect_data(tree: Path, family_dir: Path, engines: tuple) -> list:
    """Copy the runtime's data files (data_files and GUI_DATA) to <family>/data; returns their names."""
    target = family_dir / 'data'
    shutil.rmtree(target, ignore_errors=True)
    target.mkdir(parents=True)
    for source in [*(tree / 'gui' / 'themes' / name for name in GUI_DATA), *data_files(tree, engines)]:
        if source.is_file():
            shutil.copy2(source, target / source.name)
    return sorted(path.name for path in target.iterdir())


def patch_digest() -> str:
    """SHA-256 of the patch series, in file-name order: part of the identity of every runtime."""
    digest = hashlib.sha256()
    for patch in sorted(PATCH_DIRECTORY.glob('*.patch')):
        digest.update(patch.name.encode('utf-8') + b'\0' + patch.read_bytes())
    return digest.hexdigest()


def kit_digest() -> str:
    """SHA-256 of the host kit's files the CRT looks are built from (KIT_FILES): part of the identity of every runtime."""
    digest = hashlib.sha256()
    for name in KIT_FILES:
        digest.update(name.encode('utf-8') + b'\0' + (ASSETS / name).read_bytes())
    digest.update(KIT_EXCERPT_TARGET.encode('utf-8') + b'\0' + kit_excerpt())
    digest.update(KIT_COPY_TARGET.encode('utf-8') + b'\0' + kit_copy_excerpt())
    return digest.hexdigest()


def kit_excerpt() -> bytes:
    """The kit's profile-name test, from its first line to the brace that closes it."""
    text = (ASSETS / KIT_EXCERPT_SOURCE).read_bytes().replace(b'\r\n', b'\n')
    start = text.find(KIT_EXCERPT_START.encode('ascii'))
    end = text.find(b'\n}\n', start)
    if start < 0 or end < 0:
        raise ScummvmBuildError(f'{KIT_EXCERPT_SOURCE} no longer holds {KIT_EXCERPT_START}')
    return b'/* Cut from the host kit (MIT) by scummvm_build; do not edit. */\n' + text[start:end + 3]


def kit_copy_excerpt() -> bytes:
    """The kit's first copy of a profile (profile_bytes and the helpers it reads with), up to the function that writes the file."""
    text = (ASSETS / KIT_COPY_SOURCE).read_bytes().replace(b'\r\n', b'\n')
    start = text.find(KIT_COPY_START.encode('ascii'))
    end = text.find(KIT_COPY_END.encode('ascii'), start)
    if start < 0 or end < 0:
        raise ScummvmBuildError(f'{KIT_COPY_SOURCE} no longer holds the first copy of a profile')
    return b'/* Cut from the host kit (MIT) by scummvm_build; do not edit. */\n' + text[start:end].rstrip(b'\n') + b'\n'


def copy_kit(tree: Path) -> None:
    """The host kit's CRT sources into the patched tree (the bytes as they are in native/; a file already the same is left alone)."""
    target = tree / KIT_FOLDER
    wanted_files = [(target / Path(name).name, (ASSETS / name).read_bytes()) for name in KIT_FILES]
    wanted_files.append((tree / KIT_EXCERPT_TARGET, kit_excerpt()))
    wanted_files.append((tree / KIT_COPY_TARGET, kit_copy_excerpt()))
    for path, wanted in wanted_files:
        path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if path.read_bytes() == wanted:
                continue
        except OSError:
            pass
        path.write_bytes(wanted)


def decoders_for(family: str) -> bool:
    """Whether the runtime of a family has the audio decoders (the detection runtime has none: it plays nothing)."""
    return family != DETECT_FAMILY


def runtime_identity(family: str) -> dict:
    return {'scummvm_tag': SCUMMVM_TAG, 'scummvm_commit': SCUMMVM_REV, 'freetype_commit': FREETYPE_REV,
            'patch_sha256': patch_digest(), 'kit_sha256': kit_digest(), 'family': family, 'engines': list(engines_for(family)),
            'gui_languages': ['en', *(code.split('_')[0] for code in GUI_TRANSLATIONS)],
            'data': 'resources' if os.name == 'nt' else 'pack',
            'decoders': codec_identity() if decoders_for(family) else {}}


# --- running ---------------------------------------------------------------------------------------------------------

def _environment() -> dict:
    """Windows: only the converter's own tools (the portable Git and llvm-mingw, CMake and Ninja of datas/tools) come first
    on PATH; nothing the player installed (Visual Studio, MSYS2, GNU make) is needed or used. Linux: the system's GCC,
    CMake, Ninja and Git (the packages the converter asks for)."""
    env = dict(os.environ)
    if os.name == 'nt':
        from .toolchain import portable_path_entries, tools_directory
        git = tools_directory() / 'mingit' / 'cmd'
        env['PATH'] = os.pathsep.join([*([str(git)] if (git / 'git.exe').is_file() else []),
                                       *(str(path) for path in portable_path_entries()), env.get('PATH', '')])
    return env


def _require_portable_tools() -> None:
    """Windows builds of the runtime use the portable llvm-mingw toolchain only (Visual Studio is never used for it)."""
    if os.name != 'nt':
        from .core import ConversionError, toolchain
        try:
            toolchain()
        except ConversionError as exc:
            raise ScummvmToolsMissing(f"The ScummVM runtime is built with the system's build tools: {exc}") from exc
        return
    from .toolchain import LLVM, ToolchainError, portable_installed, select
    try:
        kind = select().kind
    except ToolchainError:
        kind = ''
    if kind != LLVM or not portable_installed() or not shutil.which('git', path=_environment()['PATH']):
        raise ScummvmToolsMissing('The ScummVM runtime is built with the portable tools Retro-Recomp installs '
                                  '(Git, llvm-mingw, CMake, Ninja): install them from the converter, Visual Studio is not used.')


def _run(command: list, cwd: Path, log: Path, timeout: int = 3600) -> str:
    with open(log, 'a', encoding='utf-8', errors='replace') as out:
        out.write('\n$ ' + ' '.join(str(part) for part in command) + '\n')
    env = _environment()
    program = str(command[0])
    if not os.path.dirname(program):
        # Windows resolves a bare program name with the PATH of this process, not the one given to the child.
        program = shutil.which(program, path=env['PATH']) or program
    try:
        result = _run_registered([program, *(str(part) for part in command[1:])], cwd=cwd, env=env, stdout=subprocess.PIPE,
                                stderr=subprocess.STDOUT, encoding='utf-8', errors='replace', timeout=timeout,
                                creationflags=NO_WINDOW)
    except FileNotFoundError as exc:
        raise ScummvmToolsMissing(f"{Path(program).name} is missing. Retro-Recomp's build tools install it: start a "
                                  'conversion from the window, or use the ScummVM pack button in its options.') from exc
    except (OSError, subprocess.SubprocessError) as exc:
        with open(log, 'a', encoding='utf-8', errors='replace') as out:
            out.write(f'{exc}\n')
        raise ScummvmBuildError(BUILD_FAILED.format(log=log)) from exc
    with open(log, 'a', encoding='utf-8', errors='replace') as out:
        out.write(result.stdout)
    if result.returncode != 0:
        with open(log, 'a', encoding='utf-8', errors='replace') as out:
            out.write(f'{Path(program).name} failed ({result.returncode})\n')
        raise ScummvmBuildError(BUILD_FAILED.format(log=log))
    return result.stdout


def _configure(cmake, source: Path, build: Path, generator: str, flags: list, cwd: Path, log: Path) -> None:
    """Configure `build`, in a folder that this same command made with these same compilers, or in a new one.

    A CMake cache belongs to the folders and the compiler it was made with. When the compiler name now resolves to another
    folder (the converter moved, or another copy of it made the build), CMake deletes the cache and goes on without the -D values
    of its command line: SDL2_DIR and CMAKE_PREFIX_PATH are lost and find_package(SDL2) fails. When the source moved, it refuses.
    Another command's folder is removed, objects included: they came from the other compiler."""
    command = [cmake, '-S', source, '-B', build, '-G', generator, *flags]
    path = _environment()['PATH']
    wanted = _json({'command': [str(part) for part in command],
                    'compilers': [shutil.which(name, path=path) for name in (('clang', 'clang++') if os.name == 'nt'
                                                                             else ('cc', 'c++'))]})
    marker = build / '.retrorecomp-configure'
    try:
        same = marker.read_text(encoding='utf-8') == wanted
    except OSError:
        same = False
    if same:
        marker.unlink()          # a configure that fails here leaves a cache nothing should go on from
    elif build.exists():
        shutil.rmtree(build, onexc=_make_writable)
    _run(command, cwd, log)
    build.mkdir(parents=True, exist_ok=True)
    marker.write_text(wanted, encoding='utf-8')


def _anvil_arguments() -> list[str]:
    """Linux with Retro-Anvil: the kit's CMake arguments (compilers, archiver, strip), without its linker flags, which
    _linux_linker_flags joins to the decoders' folder. Nothing with the system's tools."""
    from . import anvil, toolchain
    if toolchain.active() != toolchain.ANVIL:
        return []
    return [word for word in anvil.cmake_arguments() if not word.startswith('-DCMAKE_EXE_LINKER_FLAGS=')]


def _linux_linker_flags(linker: str) -> str:
    from . import anvil, toolchain
    kit = anvil.LINKER_FLAGS if toolchain.active() == toolchain.ANVIL else ''
    return ' '.join(part for part in (kit, linker) if part)


def _make_writable(function, path, _error) -> None:
    os.chmod(path, 0o666)       # the read-only pack files of a git checkout
    function(path)


def _rename_retrying(source: Path, target: Path, attempts: int = 10) -> None:
    """Windows refuses to move a folder while an antivirus or the indexer still reads a file just written in it."""
    for attempt in range(attempts):
        try:
            source.rename(target)
            return
        except PermissionError:
            if attempt == attempts - 1:
                raise
            time.sleep(1)


def _checkout(path: Path, url: str, tag: str, revision: str, log: Path, emit: Callable[[str], None]) -> None:
    """A clean checkout of `revision` (shallow clone of `tag`); a checkout at another revision is refused, not replaced."""
    if not (path / '.git').exists():
        emit(f'Téléchargement de {path.name} {tag}…')
        path.parent.mkdir(parents=True, exist_ok=True)
        # Cloned beside its place, then moved: a window closed during the download leaves nothing that looks like a checkout.
        partial = path.with_name(path.name + '.partial')
        try:
            if partial.exists():
                shutil.rmtree(partial, onexc=_make_writable)
            try:
                _run(['git', 'clone', '--depth', '1', '--branch', tag, url, partial], deps_directory(), log)
            except ScummvmToolsMissing:
                raise
            except ScummvmBuildError as exc:
                raise ScummvmDownloadFailed(DOWNLOAD_FAILED.format(log=log)) from exc
            if path.is_dir() and not any(path.iterdir()):
                path.rmdir()
            _rename_retrying(partial, path)
        except OSError as exc:
            raise ScummvmBuildError(f'{path.name} could not be placed in {path.parent}: {exc}') from exc
    head = _run(['git', '-C', path, 'rev-parse', 'HEAD'], deps_directory(), log).strip()
    if head != revision:
        raise ScummvmBuildError(f'{path} is at {head[:12]}, not the pinned {revision[:12]}; remove the folder to fetch it again')


def prepare_sources(log: Path, emit: Callable[[str], None] = print) -> Path:
    """The pinned ScummVM tree with the patch series applied once (a marker records the patch digest)."""
    tree = scummvm_checkout()
    _checkout(tree, SCUMMVM_URL, SCUMMVM_TAG, SCUMMVM_REV, log, emit)
    _checkout(freetype_checkout(), FREETYPE_URL, FREETYPE_TAG, FREETYPE_REV, log, emit)
    marker = tree / '.retrorecomp-patch'
    wanted = patch_digest()
    if marker.exists() and marker.read_text(encoding='utf-8').strip() == wanted:
        copy_kit(tree)
        return tree
    emit('Application du correctif Retro-Recomp à ScummVM…')
    _run(['git', '-C', tree, 'checkout', '--', '.'], deps_directory(), log)
    _run(['git', '-C', tree, 'clean', '-fdq', '--', *PATCH_ADDED_FOLDERS], deps_directory(), log)
    for patch in sorted(PATCH_DIRECTORY.glob('*.patch')):
        _run(['git', '-C', tree, 'apply', '--whitespace=nowarn', patch], deps_directory(), log)
    copy_kit(tree)
    _trim_resources(tree, log)
    marker.write_text(wanted + '\n', encoding='utf-8')
    return tree


def _host_tool(name: str, sources: list[Path], log: Path) -> Path:
    out = build_root() / 'tools' / (name + ('.exe' if os.name == 'nt' else ''))
    if out.exists():
        return out
    out.parent.mkdir(parents=True, exist_ok=True)
    compiler = 'clang++' if os.name == 'nt' else 'c++'
    _run([compiler, '-std=c++17', '-O1', *(['-static'] if os.name == 'nt' else []), '-o', out, *sources], build_root(), log)
    return out


def _trim_resources(tree: Path, log: Path) -> None:
    """Five GUI languages only and no font outside KEPT_FONTS (build files of the .deps tree, never the repository)."""
    tool = _host_tool('create_translations', sorted((tree / 'devtools/create_translations').glob('*.cpp')), log)
    _run([tool, tree / 'gui/themes/translations.dat', *(tree / 'po' / f'{code}.po' for code in GUI_TRANSLATIONS)], tree, log)
    fonts = tree / 'dists/engine-data/fonts.dat'
    trimmed = fonts.with_suffix('.trim')
    with zipfile.ZipFile(fonts) as source, zipfile.ZipFile(trimmed, 'w', zipfile.ZIP_DEFLATED) as target:
        for item in source.infolist():
            if item.filename.startswith(KEPT_FONTS):
                target.writestr(item, source.read(item.filename))
    trimmed.replace(fonts)
    _pack_theme(tree)


def _pack_theme(tree: Path) -> None:
    """ScummVM reads a theme from its zip, which the sources carry already built: the default theme's is made again from its
    patched folder. Its own files first, then the folders its THEMERC names with %using."""
    folder = tree / 'gui' / 'themes' / THEME
    places = [folder]
    for line in (folder / 'THEMERC').read_text(encoding='utf-8').splitlines():
        if line.startswith('%using '):
            places.append(folder / line[len('%using '):].strip())
    members = {'THEMERC': folder / 'THEMERC'}
    for place in places:
        for path in sorted(place.iterdir()):
            if path.is_file() and not path.name.startswith('.') and path.name.endswith(THEME_FILES):
                members.setdefault(path.name, path)
    with zipfile.ZipFile(folder.with_suffix('.zip'), 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as out:
        for name, path in members.items():
            info = zipfile.ZipInfo(name, (1980, 1, 1, 0, 0, 0))      # the same bytes at every build
            info.compress_type = zipfile.ZIP_DEFLATED
            out.writestr(info, path.read_bytes())


def _build_freetype(log: Path, emit: Callable[[str], None] = print) -> Path:
    prefix = build_root() / 'freetype-install'
    if (prefix / 'lib' / 'libfreetype.a').exists():
        return prefix
    emit('Compilation de FreeType…')
    build = build_root() / 'freetype-build'
    from .core import toolchain
    cmake, generator = toolchain()
    _configure(cmake, freetype_checkout(), build, generator,
               ['-DCMAKE_BUILD_TYPE=Release', *(['-DCMAKE_C_COMPILER=clang'] if os.name == 'nt' else []),
                f'-DCMAKE_INSTALL_PREFIX={prefix.as_posix()}', '-DCMAKE_INSTALL_LIBDIR=lib',
                '-DBUILD_SHARED_LIBS=OFF', '-DFT_DISABLE_ZLIB=ON',
                '-DFT_DISABLE_BZIP2=ON', '-DFT_DISABLE_PNG=ON', '-DFT_DISABLE_HARFBUZZ=ON', '-DFT_DISABLE_BROTLI=ON'],
               build_root(), log)
    _run([cmake, '--build', build, '--config', 'Release'], build_root(), log)
    _run([cmake, '--install', build, '--config', 'Release'], build_root(), log)
    return prefix


def _remove(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path, onexc=_make_writable)


def _build_xiph(name: str, source: Path, prefix: Path, extra: list, log: Path) -> None:
    """One Xiph library, static, into the decoders' prefix (libogg first: libvorbis finds it there)."""
    from .core import toolchain
    cmake, generator = toolchain()
    build = build_root() / f'{name}-build'
    _configure(cmake, source, build, generator,
               ['-DCMAKE_BUILD_TYPE=Release', *(['-DCMAKE_C_COMPILER=clang'] if os.name == 'nt' else []),
                f'-DCMAKE_INSTALL_PREFIX={prefix.as_posix()}', f'-DCMAKE_PREFIX_PATH={prefix.as_posix()}', '-DCMAKE_INSTALL_LIBDIR=lib',
                '-DBUILD_SHARED_LIBS=OFF', '-DCMAKE_POLICY_VERSION_MINIMUM=3.5', *extra], build_root(), log)
    _run([cmake, '--build', build, '--config', 'Release'], build_root(), log)
    _run([cmake, '--install', build, '--config', 'Release'], build_root(), log)


def _fetch_libmad(log: Path, emit: Callable[[str], None]) -> Path:
    """libmad's tarball at its pinned size and SHA-256, unpacked once (a file that is not that one is refused, whatever served it)."""
    folder = deps_directory() / LIBMAD_FOLDER
    marker = folder / '.retrorecomp-sha256'
    try:
        if marker.read_text(encoding='utf-8').strip() == LIBMAD_SHA256:
            return folder
    except OSError:
        pass
    emit(f'Téléchargement de {LIBMAD_FOLDER}…')
    deps_directory().mkdir(parents=True, exist_ok=True)
    archive = deps_directory() / (LIBMAD_FOLDER + '.tar.gz.partial')
    try:
        request = urllib.request.Request(LIBMAD_URL, headers={'User-Agent': 'retro-recomp-build'})
        with urllib.request.urlopen(request, timeout=120) as response, open(archive, 'wb') as out:
            shutil.copyfileobj(response, out)
    except OSError as exc:
        archive.unlink(missing_ok=True)
        with open(log, 'a', encoding='utf-8', errors='replace') as out:
            out.write(f'{LIBMAD_URL}: {exc}\n')
        raise ScummvmDownloadFailed(DOWNLOAD_FAILED.format(log=log)) from exc
    data = archive.read_bytes()
    if len(data) != LIBMAD_SIZE or hashlib.sha256(data).hexdigest() != LIBMAD_SHA256:
        archive.unlink(missing_ok=True)
        raise ScummvmBuildError(f'The libmad archive is not the pinned one ({len(data)} bytes, SHA-256 {hashlib.sha256(data).hexdigest()[:12]}).')
    _remove(folder)
    with tarfile.open(archive) as source:
        source.extractall(deps_directory(), filter='data')
    archive.unlink(missing_ok=True)
    if not (folder / 'decoder.c').is_file():
        raise ScummvmBuildError(f'{LIBMAD_FOLDER} was not unpacked as expected.')
    marker.write_text(LIBMAD_SHA256 + '\n', encoding='utf-8')
    return folder


# libmad is built by this script (its autotools and its configure-made header are not run): the shipped mad.h names the 32-bit
# Intel multiplication, which is replaced by the compiler's own word sizes and the 64-bit one on a 64-bit CPU.
_MAD_SOURCES = ('version', 'fixed', 'bit', 'timer', 'stream', 'frame', 'synth', 'decoder', 'layer12', 'layer3', 'huffman')
_MAD_CONFIG = """/* Retro-Recomp: the configuration of libmad, written by scummvm_build.py in place of configure's. */
#define HAVE_ASSERT_H 1
#define HAVE_LIMITS_H 1
#define HAVE_FCNTL_H 1
#define STDC_HEADERS 1
#define ASO_ZEROCHECK 1
#define VERSION "0.15.1b"
#define PACKAGE "libmad"
#define SIZEOF_INT __SIZEOF_INT__
#define SIZEOF_LONG __SIZEOF_LONG__
#define SIZEOF_LONG_LONG __SIZEOF_LONG_LONG__
"""
_MAD_FPM = """# if defined(__x86_64__) || defined(__aarch64__)
#  define FPM_64BIT
# else
#  define FPM_DEFAULT
# endif
"""


def _rewrite_mad_header(text: str) -> str:
    """libmad's shipped mad.h with its two fixed choices replaced: the 32-bit Intel multiplication by the 64-bit one on a 64-bit CPU
    (the portable one elsewhere), and the sizes of int, long and long long by the compiler's own."""
    text = text.replace('# define FPM_INTEL\n', _MAD_FPM, 1)
    text = re.sub(r'# define SIZEOF_INT 4\n# define SIZEOF_LONG \d\n# define SIZEOF_LONG_LONG 8\n',
                  '# define SIZEOF_INT __SIZEOF_INT__\n# define SIZEOF_LONG __SIZEOF_LONG__\n# define SIZEOF_LONG_LONG __SIZEOF_LONG_LONG__\n', text)
    if '# define FPM_INTEL' in text or '__SIZEOF_LONG__' not in text:
        raise ScummvmBuildError('libmad: the shipped mad.h is not the one this build script rewrites.')
    return text


def _find_block(lines: list[str], block: list[str], wanted: int, start: int) -> int:
    """Where a hunk's old lines are, exactly: at the line its header names, else the nearest place after the previous hunk."""
    for distance in range(len(lines) + 1):
        for at in (wanted - distance, wanted + distance):
            if start <= at <= len(lines) - len(block) and lines[at:at + len(block)] == block:
                return at
    raise ScummvmBuildError('libmad: a carried patch does not apply to the pinned sources.')


def apply_unified_diff(folder: Path, diff: bytes) -> list[str]:
    """A unified diff applied to the files of `folder` (first path component dropped, as `patch -p1`), every line exactly:
    no fuzz, nothing created or removed. Returns the names of the files changed."""
    lines = diff.decode('latin-1').split('\n')
    changed = []
    i = 0
    while i < len(lines):
        if not (lines[i].startswith('--- ') and i + 1 < len(lines) and lines[i + 1].startswith('+++ ')):
            i += 1
            continue
        name = lines[i + 1][4:].split('\t')[0].strip().split('/', 1)[1]
        path = folder / name
        original = path.read_bytes().decode('latin-1').split('\n')
        result, at = [], 0
        i += 2
        while i < len(lines) and lines[i].startswith('@@'):
            header = re.match(r'@@ -(\d+)(?:,(\d+))? \+\d+(?:,(\d+))? @@', lines[i])
            if not header:
                raise ScummvmBuildError('libmad: a carried patch has a hunk this build cannot read.')
            old_left, new_left = int(header[2] or 1), int(header[3] or 1)
            i += 1
            old, new = [], []
            while old_left or new_left:
                if i >= len(lines):
                    raise ScummvmBuildError('libmad: a carried patch ends inside a hunk.')
                line = lines[i]
                i += 1
                tag, body = (line[:1], line[1:]) if line else (' ', '')
                if tag == '\\':
                    continue
                if tag in ' -':
                    old.append(body)
                    old_left -= 1
                if tag in ' +':
                    new.append(body)
                    new_left -= 1
                if tag not in ' -+' or old_left < 0 or new_left < 0:
                    raise ScummvmBuildError('libmad: a carried patch has a hunk this build cannot read.')
            position = _find_block(original, old, int(header[1]) - (1 if old else 0), at)
            result += original[at:position] + new
            at = position + len(old)
        result += original[at:]
        path.write_bytes('\n'.join(result).encode('latin-1'))
        changed.append(name)
    return changed


def patched_libmad(source: Path, work: Path) -> Path:
    """A copy of the tarball's sources with the carried patches applied (each checked against its pinned size and SHA-256); the
    unpacked tarball itself is never changed."""
    target = work / 'src'
    _remove(target)
    target.mkdir(parents=True)
    for path in source.iterdir():
        if path.is_file() and path.suffix in ('.c', '.h', '.dat'):
            shutil.copy2(path, target / path.name)
    for name, size, digest in LIBMAD_PATCHES:
        data = (LIBMAD_PATCH_DIRECTORY / name).read_bytes()
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ScummvmBuildError(f'libmad: the carried patch {name} is not the pinned one.')
        apply_unified_diff(target, data)
    return target


def _build_libmad(prefix: Path, log: Path, emit: Callable[[str], None]) -> None:
    work = build_root() / 'libmad-build'
    _remove(work)
    work.mkdir(parents=True)
    source = patched_libmad(_fetch_libmad(log, emit), work)
    header = _rewrite_mad_header((source / 'mad.h').read_text(encoding='utf-8'))
    (work / 'mad.h').write_text(header, encoding='utf-8', newline='\n')
    (work / 'config.h').write_text(_MAD_CONFIG, encoding='utf-8', newline='\n')
    from .toolchain import architecture_flags
    compiler = 'clang' if os.name == 'nt' else 'cc'
    archiver = 'llvm-ar' if os.name == 'nt' else 'ar'
    # the same choice as mad.h's: the 64-bit multiplication on a 64-bit Intel or ARM CPU, the portable one elsewhere
    fpm = '-DFPM_64BIT' if platform.machine().lower() in ('amd64', 'x86_64', 'arm64', 'aarch64') else '-DFPM_DEFAULT'
    objects = []
    for name in _MAD_SOURCES:
        obj = work / (name + '.o')
        _run([compiler, *architecture_flags(), '-O2', '-DHAVE_CONFIG_H', '-DNDEBUG', fpm, '-w', '-I', work, '-I', source, '-c', source / (name + '.c'), '-o', obj], work, log)
        objects.append(obj)
    library = work / 'libmad.a'
    _run([archiver, 'rcs', library, *objects], work, log)
    (prefix / 'lib').mkdir(parents=True, exist_ok=True)
    (prefix / 'include').mkdir(parents=True, exist_ok=True)
    shutil.copy2(library, prefix / 'lib' / 'libmad.a')
    shutil.copy2(work / 'mad.h', prefix / 'include' / 'mad.h')


def codecs_current() -> bool:
    prefix = codecs_install()
    try:
        return all((prefix / 'lib' / name).is_file() for name in ('libogg.a', 'libvorbis.a', 'libvorbisfile.a', 'libFLAC.a', 'libmad.a')) \
            and (prefix / '.retrorecomp-codecs').read_text(encoding='utf-8') == _json(codec_identity())
    except OSError:
        return False


def _build_codecs(log: Path, emit: Callable[[str], None] = print) -> Path:
    """Ogg Vorbis, FLAC and MP3 decoders, static, in one prefix (docs/SCUMMVM.md): the Xiph libraries from their pinned tags, libmad
    from its pinned tarball. Made once; the marker records the pins they were made from."""
    prefix = codecs_install()
    if codecs_current():
        return prefix
    for url, tag, rev, name in ((OGG_URL, OGG_TAG, OGG_REV, 'ogg'), (VORBIS_URL, VORBIS_TAG, VORBIS_REV, 'vorbis'), (FLAC_URL, FLAC_TAG, FLAC_REV, 'flac')):
        _checkout(deps_directory() / name, url, tag, rev, log, emit)
    emit('Compilation des décodeurs audio…')
    _remove(prefix)
    prefix.mkdir(parents=True)
    _build_xiph('ogg', deps_directory() / 'ogg', prefix, ['-DINSTALL_DOCS=OFF', '-DBUILD_TESTING=OFF'], log)
    _build_xiph('vorbis', deps_directory() / 'vorbis', prefix, ['-DBUILD_TESTING=OFF'], log)
    # libFLAC only: no programs, no C++ library, no examples, no Ogg container, no manual pages
    _build_xiph('flac', deps_directory() / 'flac', prefix,
                ['-DBUILD_PROGRAMS=OFF', '-DBUILD_EXAMPLES=OFF', '-DBUILD_CXXLIBS=OFF', '-DBUILD_TESTING=OFF', '-DBUILD_DOCS=OFF',
                 '-DWITH_OGG=OFF', '-DINSTALL_MANPAGES=OFF', '-DINSTALL_PKGCONFIG_MODULES=OFF', '-DINSTALL_CMAKE_CONFIG_MODULE=OFF',
                 '-DWITH_STACK_PROTECTOR=OFF', '-DWITH_FORTIFY_SOURCE=OFF'], log)
    _build_libmad(prefix, log, emit)
    (prefix / '.retrorecomp-codecs').write_text(_json(codec_identity()), encoding='utf-8')
    return prefix


def static_system_libraries(prefix: Path) -> list:
    """The system libraries a static SDL2 needs on Linux: the `Libs.private` of its own pkg-config file (m, dl, pthread, rt...),
    so the link line follows the SDL the converter built; m, dl and pthread when the file is absent."""
    for folder in ('lib', 'lib64'):
        try:
            text = (prefix / folder / 'pkgconfig' / 'sdl2.pc').read_text(encoding='utf-8')
        except OSError:
            continue
        for line in text.splitlines():
            if line.startswith('Libs.private:'):
                found = [flag[2:] for flag in line.split(':', 1)[1].split() if flag.startswith('-l') and len(flag) > 2]
                if found:
                    return list(dict.fromkeys(found))
    return ['m', 'dl', 'pthread']


def _sdl_shim(folder: Path) -> Path:
    """A CMake package file pointing at the converter's own static SDL2 (core.SDL_REV), so no second SDL is built."""
    from .platforms import sdl_install
    prefix = sdl_install()
    folder.mkdir(parents=True, exist_ok=True)
    libs = ('mingw32 "${p}/lib/libSDL2main.a" "${p}/lib/libSDL2.a" m kernel32 user32 gdi32 winmm imm32 ole32 oleaut32 '
            'version uuid advapi32 setupapi shell32 dinput8 -mwindows') if os.name == 'nt' else \
        '"${p}/lib/libSDL2main.a" "${p}/lib/libSDL2.a" ' + ' '.join(static_system_libraries(prefix))
    (folder / 'SDL2Config.cmake').write_text(
        '# Generated by retrorecomp/scummvm_build.py: the converter\'s own static SDL2.\n'
        f'set(p "{prefix.as_posix()}")\nset(SDL2_FOUND TRUE)\n'
        # The include folders SDL's own SDL2Config.cmake gives (every other machine's build reads that one): include/SDL2 and
        # include, where Retro-Anvil's prebuilt SDL2 carries the X11 headers SDL_syswm.h includes (no system X11 package needed).
        'set(SDL2_INCLUDE_DIRS "${p}/include;${p}/include/SDL2")\n'
        f'set(SDL2_LIBRARIES {libs})\n', encoding='utf-8')
    return folder


def _ensure_sdl(log: Path, emit: Callable[[str], None]) -> None:
    """The converter's own static SDL2 at its pin (core.SDL_REV), built by the converter's own code if needed."""
    from . import core
    from .platforms import sdl_install
    cmake, generator = core.toolchain()
    sdl = deps_directory() / 'SDL'
    try:
        core.follow_pin(sdl, 'https://github.com/libsdl-org/SDL.git', core.SDL_REV, log, emit)
    except core.StopRequested:
        raise
    except core.ConversionError as exc:
        # A failed git command, or a fetch that says so. A folder it refuses to touch keeps its own sentence (what to do with it).
        if str(exc).startswith(('Commande interrompue', 'Impossible de récupérer')):
            raise ScummvmDownloadFailed(DOWNLOAD_FAILED.format(log=log)) from exc
        raise ScummvmBuildError(str(exc)) from exc
    try:
        core.ensure_sdl(cmake, generator, sdl, sdl_install(), log, emit)
    except core.StopRequested:
        raise
    except core.ConversionError as exc:
        raise ScummvmBuildError(BUILD_FAILED.format(log=log)) from exc


def runtime_current(family: str) -> bool:
    """Whether the runtime of a family is built, from these sources and these patches."""
    out = runtime_path(family)
    stamp = out.with_suffix('.json')
    return out.exists() and stamp.exists() and stamp.read_text(encoding='utf-8') == _json(runtime_identity(family))


def prepare_pack(emit: Callable[[str], None] = print) -> bool:
    """The ScummVM pack: what adventure games need before their first conversion, made ahead of time. The pinned sources of
    ScummVM, FreeType and SDL, FreeType and SDL built, and the detection runtime, which is what a folder scan waits for. False
    when it is already there. The runtime of an engine family is still built by the first conversion that needs it."""
    detection, decoders = runtime_current(DETECT_FAMILY), codecs_current()
    if detection and decoders:
        return False
    if not detection:
        build_runtime(DETECT_FAMILY, emit)
    if not decoders:
        build_codecs(emit)
    return True


def build_runtime(family: str, emit: Callable[[str], None] = print, started: Callable[[], None] | None = None) -> Path:
    """Build (once) the stripped runtime of an engine family and return its path (one build at a time: create_project
    rewrites shared files of the ScummVM tree). `started` is called only when a build really begins."""
    from .core import serialized_setup
    return serialized_setup(_build_runtime)(family, emit, started)


def build_codecs(emit: Callable[[str], None] = print) -> Path:
    """The audio decoders alone (the pack button): the same, one build at a time."""
    from .core import serialized_setup

    def build(emit_: Callable[[str], None]) -> Path:
        _require_portable_tools()
        root = build_root()
        root.mkdir(parents=True, exist_ok=True)
        log = root / 'codecs.log'
        log.write_text('', encoding='utf-8')
        return _build_codecs(log, emit_)
    return serialized_setup(build)(emit)


def _build_runtime(family: str, emit: Callable[[str], None], started: Callable[[], None] | None = None) -> Path:
    out = runtime_path(family)
    stamp = out.with_suffix('.json')
    if runtime_current(family):
        return out
    _require_portable_tools()
    if started is not None:
        started()
    root = build_root()
    root.mkdir(parents=True, exist_ok=True)
    log = root / f'{family}.log'
    log.write_text('', encoding='utf-8')
    tree = prepare_sources(log, emit)
    freetype = _build_freetype(log, emit)
    codecs = _build_codecs(log, emit) if decoders_for(family) else None
    _ensure_sdl(log, emit)
    create_project = _host_tool('create_project', sorted((tree / 'devtools/create_project').glob('*.cpp')), log)
    family_dir = root / family
    config = family_dir / 'cfg'
    config.mkdir(parents=True, exist_ok=True)
    emit(f'Préparation de ScummVM ({family})…')
    # create_project rewrites dists/*.rh of the shared tree: families are built one at a time (serialized_setup).
    _run([create_project, tree, '--cmake', '--sdl2', '--file-prefix', os.path.relpath(tree, config).replace('\\', '/'),
          '--output-dir', config, '--disable-all-engines', '--enable-engine=' + ','.join(engines_for(family)),
          *(['--enable-detection-full'] if family == DETECT_FAMILY else []),
          *(f'--disable-{name}' for name in (*DISABLED_LIBRARIES, *DISABLED_FEATURES,
                                           *(() if decoders_for(family) else DECODER_LIBRARIES)))], root, log)
    (tree / 'dists/scummvm_rc_engine_data_big.rh').write_text('// Retro-Recomp: no CJK fonts in the exes\n',
                                                                encoding='utf-8')
    (tree / 'dists/scummvm.rc').touch()
    if os.name != 'nt':
        emit(f'Données de ScummVM ({family}) : {len(collect_data(tree, family_dir, engines_for(family)))} fichiers.')
    from .core import toolchain
    cmake, generator = toolchain()
    build = family_dir / 'build'
    emit(f'Compilation de ScummVM ({family})…')
    # The decoders are plain names in the generated link line (no pkg-config here): their headers and folder are given as flags,
    # and the libraries once more after everything, in the order a static link needs (vorbisfile, vorbis, ogg).
    decoder_flags = ([f'-DCMAKE_C_FLAGS=-I{codecs.as_posix()}/include', f'-DCMAKE_CXX_FLAGS=-I{codecs.as_posix()}/include -DFLAC__NO_DLL',
                      # (Windows: lld takes archives in any order, and this variable replaces the system libraries MinGW names there)
                      *(['-DCMAKE_CXX_STANDARD_LIBRARIES=' + ' '.join(f'-l{name}' for name in DECODER_LINK)] if os.name != 'nt' else [])]
                     if codecs else [])
    linker = f'-L{codecs.as_posix()}/lib' if codecs else ''
    _configure(cmake, config, build, generator,
               ['-DCMAKE_BUILD_TYPE=Release',
                *([f'-DCMAKE_C_COMPILER=clang', '-DCMAKE_CXX_COMPILER=clang++', f'-DCMAKE_EXE_LINKER_FLAGS=-static {linker}'.rstrip()]
                  if os.name == 'nt'
                  # Linux: the generated CMake asks pkg-config for SDL (a hard REQUIRED) before find_package; the converter's own
                  # SDL and FreeType are reached through the shim and the prefix, as on Windows (which has no pkg-config).
                  # With Retro-Anvil, its compilers, archiver and linker flags (--strip-all), as every machine's games.
                  else [*_anvil_arguments(), '-DCMAKE_DISABLE_FIND_PACKAGE_PkgConfig=TRUE',
                        *([f'-DCMAKE_EXE_LINKER_FLAGS={_linux_linker_flags(linker)}'] if _linux_linker_flags(linker) else [])]),
                *decoder_flags,
                f'-DCMAKE_PREFIX_PATH={freetype.as_posix()}', f'-DSDL2_DIR={_sdl_shim(family_dir / "sdl2").as_posix()}'],
               root, log)
    _run([cmake, '--build', build, '--config', 'Release'], root, log, timeout=7200)
    built = build / ('scummvm' + ('.exe' if os.name == 'nt' else ''))
    strip = 'llvm-strip' if os.name == 'nt' else 'strip'
    _run([strip, '-o', out, built], root, log)
    # Read again now the tree exists: on a first build the detection family's engines come from the sources just fetched, and
    # the identity read before them would call this runtime stale at once (a second full build).
    stamp.write_text(_json(runtime_identity(family)), encoding='utf-8')
    return out


def _json(data: dict) -> str:
    import json
    return json.dumps(data, indent=2, sort_keys=True) + '\n'
