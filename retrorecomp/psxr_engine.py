"""PSXRecomp, the engine of the PlayStation's second core (in development, developer only): its pin, its tools, a player's BIOS as C.

PSXRecomp (RetroPortingToolKit, mstan) translates a disc's boot program and a BIOS to C ahead of time and links them with a PlayStation
runtime of its own (GPU, SPU, CD-ROM, MDEC, GTE). It is under the PolyForm Noncommercial License 1.0.0 with the additional permissions of
its PERMISSIONS.md (licenses/psxrecomp.md). **No part of Beetle PSX (GPL-2.0), the machine's other core, is ever linked with it**: a game
is made by one core, and `check_link_inputs` refuses a build that names a GPL source.

The engine is a git checkout at the pin, used as it is: nothing of it is copied into this repository and nothing of it is changed. What our
portable tools need besides is given from outside: the C++ standard headers it takes through others (`STD_HEADERS`, libc++ is stricter), two
SDL2 names (`SDL2_NAMES`), our static SDL2 and a static zlib. Its own dependencies (libchdr in its tree; libwebp's decoder) are fetched by
its build from the addresses and SHA-256 of its `third_party/deps.manifest`.

The core is offered nowhere: `offered` is true only where a developer names a checkout (RETRO_RECOMP_PSXRECOMP).
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path

from .core import ConversionError
from .paths import ROOT

PSXRECOMP_REV = '76458d969881cbfa5ca11c48be95687dfda04289'
PSXRECOMP_URL = 'https://github.com/RetroPortingToolKit/psxrecomp.git'
CHECKOUT = 'RETRO_RECOMP_PSXRECOMP'
# The submodules a game's build reads. The netplay ones (lib/recomp-net, lib/retcomm-rbengine) are switched off and never fetched.
SUBMODULES = 'external/shared-cores'
ZLIB = 'psx_zlib'                       # its row in the engine's own list of archives

# The engine's BIOS profile for each BIOS it knows, by the SHA-256 the profile pins: the 3.0 BIOS of each region, which are also this
# machine's preferred ones (psx_bios.PREFERRED). Another BIOS has no profile, so this core refuses it. The free OpenBIOS is `OPEN_BIOS`.
BIOS_PROFILES = {'9c0421858e217805f4abe18698afea8d5aa36ff0727eb8484944e00eb5e7eadb': 'SCPH5500',      # Japan
                 '11052b6499e466bbf0a709b1f9cb6834a9418e66680387912451e971cf8a1fef': 'SCPH5501',      # North America
                 '1faaa18fa820a0225e488d9f086296b8e6c46df739666093987ff7d8fd352c09': 'SCPH5552'}      # Europe (the SCPH-5502's image)
OPEN_BIOS = 'OpenBIOS'

STD_HEADERS = ('algorithm', 'array', 'atomic', 'cmath', 'condition_variable', 'cstdarg', 'cstdint', 'cstdio', 'cstdlib', 'cstring',
               'exception', 'functional', 'iomanip', 'iterator', 'limits', 'memory', 'mutex', 'optional', 'sstream', 'stdexcept',
               'string', 'system_error', 'thread', 'utility', 'vector')
SDL2_NAMES = {'SDL_LockSpinlock': 'SDL_AtomicLock', 'SDL_UnlockSpinlock': 'SDL_AtomicUnlock'}     # gl_postfx.inc says SDL3's names


def checkout() -> Path:
    """The engine's checkout: the one RETRO_RECOMP_PSXRECOMP names (used as it is, never fetched), else `.deps/psxrecomp`."""
    return Path(os.environ.get(CHECKOUT) or ROOT / '.deps' / 'psxrecomp')


def offered() -> bool:
    """Whether this installation may show the core: a developer names a checkout of the engine that holds its runtime."""
    named = os.environ.get(CHECKOUT)
    return bool(named) and (Path(named) / 'runtime' / 'runtime.cmake').is_file()


def fetch(emit=print) -> Path:
    """The checkout at the pin with the submodules a game needs; one that RETRO_RECOMP_PSXRECOMP names must be at the pin already."""
    from .core import follow_pin, run, serialized_setup
    path = checkout()
    if os.environ.get(CHECKOUT):
        if not (path / 'runtime' / 'runtime.cmake').is_file():
            raise ConversionError(f'{path} ({CHECKOUT}) holds no PSXRecomp checkout.')
        head = run(['git', '-C', path, 'rev-parse', 'HEAD']).strip()
        if head != PSXRECOMP_REV:
            raise ConversionError(f'The PSXRecomp checkout {path} is at {head[:8]}, not at the pinned {PSXRECOMP_REV[:8]}.')
        return path

    def get():
        (ROOT / '.deps').mkdir(exist_ok=True)
        log = ROOT / '.deps' / 'setup.log'
        follow_pin(path, PSXRECOMP_URL, PSXRECOMP_REV, log, emit)
        run(['git', '-C', path, 'submodule', 'update', '--init', '--depth', '1', SUBMODULES], log=log)
    serialized_setup(get)()
    return path


def archives(engine: Path) -> dict[str, tuple[str, str, str]]:
    """The engine's own list of the archives it may fetch: name -> (file, SHA-256, address)."""
    rows = {}
    for line in (engine / 'third_party' / 'deps.manifest').read_text(encoding='utf-8').splitlines():
        if line.strip() and not line.startswith('#'):
            name, file, digest, url = line.split()
            rows[name] = (file, digest, url)
    return rows


def cache() -> Path:
    """What every game of this core shares: the engine's tools, zlib, the BIOS as C, the archives its build fetches."""
    from . import toolchain
    return ROOT / '.build' / 'psxr' / f'engine-{PSXRECOMP_REV[:12]}{toolchain.suffix()}'


def headers_file(folder: Path) -> Path:
    """The forced C++ include of our builds."""
    from .conversion_common import write_if_changed
    target = folder / 'rr_std.h'
    folder.mkdir(parents=True, exist_ok=True)
    write_if_changed(target, ('#pragma once\n/* The standard headers PSXRecomp takes through others; libc++ does not include them there. */\n'
                              + ''.join(f'#include <{name}>\n' for name in STD_HEADERS)).encode('ascii'))
    return target


def cmake_values(folder: Path) -> list[str]:
    """What each of our builds of the engine is configured with: our compiler, the forced headers, the static zlib, the shared archives."""
    from .platforms import cmake_target_args
    held = cache()
    return [*cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release', '-DBUILD_TESTING=OFF',
            f'-DCMAKE_CXX_FLAGS=-include "{headers_file(folder).as_posix()}"',
            f'-DZLIB_INCLUDE_DIR={(held / "zlib" / "include").as_posix()}', f'-DZLIB_LIBRARY={(held / "zlib" / "lib" / "libz.a").as_posix()}',
            f'-DZLIB_ROOT={(held / "zlib").as_posix()}']


def _built(marker: Path, key: str) -> bool:
    try:
        return marker.read_text(encoding='ascii').strip() == key
    except OSError:
        return False


def zlib(engine: Path, emit=print) -> Path:
    """The static zlib of the engine's own pin, built once from its archive (SHA-256 checked)."""
    import shutil
    import urllib.request
    import tarfile
    from .core import run, toolchain
    from .platforms import build_jobs, cmake_target_args
    held = cache()
    target = held / 'zlib'
    file, digest, url = archives(engine)[ZLIB]
    if _built(target / 'rr-built.txt', digest):
        return target
    archive = engine / 'third_party' / file
    if not archive.is_file():
        archive = held / file
    held.mkdir(parents=True, exist_ok=True)
    if not archive.is_file():
        emit(f'PlayStation (PSXRecomp): fetching {file}.')
        with urllib.request.urlopen(url, timeout=120) as response:
            archive.write_bytes(response.read())
    if hashlib.sha256(archive.read_bytes()).hexdigest() != digest:
        raise ConversionError(f'{archive.name} is not the archive PSXRecomp pins.')
    source, build = held / 'zlib-source', held / 'zlib-build'
    for folder in (source, build, target):
        shutil.rmtree(folder, ignore_errors=True)
    with tarfile.open(archive) as packed:
        packed.extractall(source, filter='data')
    cmake, generator = toolchain()
    log = held / 'zlib.log'
    run([cmake, '-S', next(source.iterdir()), '-B', build, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release',
         f'-DCMAKE_INSTALL_PREFIX={target.as_posix()}'], log=log)
    run([cmake, '--build', build, '--target', 'install', '--parallel', build_jobs()], log=log)
    static = next((path for path in (target / 'lib' / 'libzlibstatic.a', target / 'lib' / 'libz.a') if path.is_file()), None)
    if static is None:
        raise ConversionError('zlib was built without its static library.')
    if static.name != 'libz.a':
        shutil.copyfile(static, target / 'lib' / 'libz.a')
    (target / 'rr-built.txt').write_text(digest + '\n', encoding='ascii')
    return target


def tools(emit=print) -> tuple[Path, Path]:
    """(the engine, the build folder of its two translators, psxrecomp-game and psxrecomp-bios), built once for the pin and the compiler."""
    from .core import run, toolchain
    from .library import entry_lock
    from .platforms import build_jobs
    engine = fetch(emit)
    held = cache()
    build, key = held / 'tools', PSXRECOMP_REV
    with entry_lock(held, timeout=3600):
        zlib(engine, emit)
        if not _built(build / 'rr-built.txt', key):
            emit('PlayStation (PSXRecomp): building the translators of the engine, once.')
            cmake, generator = toolchain()
            log = held / 'tools.log'
            run([cmake, '-S', engine / 'recompiler', '-B', build, '-G', generator, *cmake_values(held)], log=log, timeout=1200)
            run([cmake, '--build', build, '--target', 'psxrecomp-game', 'psxrecomp-bios', '--parallel', build_jobs()], log=log, timeout=3600)
            (build / 'rr-built.txt').write_text(key + '\n', encoding='ascii')
    return engine, build


def tool(build: Path, name: str) -> Path:
    from .platforms import build_executable
    return build_executable(build, name)


def bios_profile(bios) -> str:
    """The engine's profile of the player's BIOS (`psx_bios.Bios`, None for the free one). A BIOS without a profile is refused by name."""
    if bios is None or bios.free:
        return OPEN_BIOS
    name = BIOS_PROFILES.get(bios.sha256)
    if name is None:
        raise ConversionError(f'PSXRecomp has no profile for the BIOS {bios.model} v{bios.version}: it knows SCPH-5500, SCPH-5501 and '
                              'SCPH-5502 (version 3.0), and the free OpenBIOS (no BIOS option).')
    return name


def bios_code(engine: Path, build: Path, bios, emit=print) -> Path:
    """The folder of the BIOS translated to C, with the free one beside it (the engine's runtime names it first), made once per BIOS. The
    player's file is read where it is. The engine's own fingerprint is written beside, so that its build takes the files as they are."""
    from .core import run, toolchain
    from .library import entry_lock
    held = cache()
    name = bios_profile(bios)
    folder = held / f'bios-{name}'
    stems = [OPEN_BIOS] if name == OPEN_BIOS else [OPEN_BIOS, name]
    with entry_lock(held / 'bios', timeout=1200):
        if _built(folder / 'rr-built.txt', PSXRECOMP_REV):
            return folder
        folder.mkdir(parents=True, exist_ok=True)
        cmake, _ = toolchain()
        log = held / 'bios.log'
        for stem in stems:
            profile = engine / 'bios' / f'{stem}.toml'
            image = engine / 'bios' / 'openbios.bin' if stem == OPEN_BIOS else bios.path
            emit(f'PlayStation (PSXRecomp): translating the BIOS ({"OpenBIOS" if stem == OPEN_BIOS else bios.model}) to C.')
            run([tool(build, 'psxrecomp-bios'), '--config', profile, '--rom', image, '--out-dir', folder], cwd=engine, log=log)
            stamp = run([cmake, f'-DROOT={engine.as_posix()}', f'-DPROFILE={profile.as_posix()}',
                         f'-DRECOMP_SHARED_CORE_ROOT={(engine / SUBMODULES).as_posix()}', '-P',
                         engine / 'tools' / 'bios_emitter_fingerprint.cmake'], cwd=engine, log=log)
            (folder / f'{stem}.emitter.sha').write_text(stamp.strip() + '\n', encoding='ascii', newline='\n')
        (folder / 'rr-built.txt').write_text(PSXRECOMP_REV + '\n', encoding='ascii')
    return folder


def check_link_inputs(ninja: Path) -> None:
    """Refuse a build whose objects come from an emulator of another licence: the engine carries Beetle PSX's and DuckStation's front ends as
    comparison tools of its authors, which must never reach a game (GPL and noncommercial code never meet in one executable)."""
    import re
    objects = set(re.findall(r'[\w.-]*(?:beetle|mednafen|duckstation)[\w.-]*\.(?:c|cc|cpp)\.o(?:bj)?\b',
                             ninja.read_text(encoding='utf-8', errors='replace')))
    foreign = sorted(name for name in objects if not name.startswith('duckstation_texture_pack.'))      # its own reader of a file format
    if foreign:
        raise ConversionError('PSXRecomp: a comparison emulator is among the sources of the game: ' + ', '.join(foreign))


def licence_texts(engine: Path) -> list[tuple[str, str]]:
    """The engine's own terms, for a game's notices: (title, text)."""
    return [(name, (engine / name).read_text(encoding='utf-8')) for name in ('LICENSE', 'PERMISSIONS.md', 'THIRD_PARTY_ATTRIBUTION.md')]
