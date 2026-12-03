"""The CD audio of a game's disc pack, encoded in FLAC (Retro-Recomp's own code, MIT; libFLAC is BSD-3-Clause).

A block of CD audio is eight sectors, 4,704 stereo samples: one FLAC frame, encoded on its own by `native/disc_pack_flac/disc_pack_flac.c`, which is built once with
the converter's toolchain around libFLAC at its pinned tag (the one the ScummVM runtime's decoder is built from), kept under `.deps` and run as child processes.
Nothing of it is in a game: a game decodes with dr_flac, from the pinned libchdr (`disc_pack.stage_decoder`).

libFLAC is built without its processor-specific code and without contracted floating-point operations, so that the frame does not depend on the PC's processor.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import queue
import struct
import subprocess
from typing import Callable

from .core import ASSETS, ROOT, ConversionError, follow_pin, run, serialized_setup, toolchain
from .platforms import build_executable, build_jobs, cmake_target_args

# The tag 1.4.3, the one the ScummVM runtime is built from (scummvm_build.FLAC_REV; tests/test_disc_flac.py keeps the two equal): written here so that neither machine's stamp follows the other's file.
FLAC_URL, FLAC_REV = 'https://github.com/xiph/flac.git', '28e4f0528c76b296c561e922ba67d43751990599'
SOURCE = Path('native/disc_pack_flac/disc_pack_flac.c')
FORMAT_LINE = 'RRFLAC 1'
BUILD_TIMEOUT = 1800


def _folder() -> Path:
    from .toolchain import suffix
    key = hashlib.sha256((ASSETS / SOURCE).read_bytes().replace(b'\r\n', b'\n') + b'\0' + FLAC_REV.encode()).hexdigest()[:12]
    return ROOT / '.deps' / f'disc-flac-{key}{suffix()}'


@serialized_setup
def ensure_tool(emit: Callable[[str], None] = print) -> Path:
    """The encoder, built when absent (libFLAC fetched at its pin)."""
    folder = _folder()
    exe = build_executable(folder / 'build', 'disc_pack_flac')
    if exe.is_file():
        return exe
    emit("CD audio: building the converter's FLAC encoder (first use)...")
    checkout = ROOT / '.deps/flac'
    folder.mkdir(parents=True, exist_ok=True)
    follow_pin(checkout, FLAC_URL, FLAC_REV, ROOT / '.deps/flac-setup.log', emit)
    (folder / 'disc_pack_flac.c').write_bytes((ASSETS / SOURCE).read_bytes())
    off = ('BUILD_PROGRAMS', 'BUILD_EXAMPLES', 'BUILD_TESTING', 'BUILD_DOCS', 'BUILD_CXXLIBS', 'BUILD_SHARED_LIBS', 'INSTALL_MANPAGES', 'WITH_OGG', 'WITH_ASM', 'WITH_STACK_PROTECTOR')
    lines = ['cmake_minimum_required(VERSION 3.16)', 'project(disc_pack_flac C)', *(f'set({name} OFF CACHE BOOL "" FORCE)' for name in off),
             'if(NOT MSVC)', '  add_compile_options(-ffp-contract=off)', 'endif()',
             f'add_subdirectory("{checkout.as_posix()}" flac EXCLUDE_FROM_ALL)', 'add_executable(disc_pack_flac disc_pack_flac.c)',
             'target_link_libraries(disc_pack_flac PRIVATE FLAC)']
    (folder / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    log, build = folder / 'build.log', folder / 'build'
    run([cmake, '-S', folder, '-B', build, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    run([cmake, '--build', build, '--config', 'Release', '--target', 'disc_pack_flac', '--parallel', build_jobs()], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    if not exe.is_file():
        raise ConversionError(f'The FLAC encoder was not built (see {log}).')
    return exe


class Encoder:
    """`encode(block)` from any thread, through at most `workers` processes: the frame of a block depends on the block alone."""

    def __init__(self, workers: int = 1, emit: Callable[[str], None] = print):
        exe = ensure_tool(emit)
        self._idle, self._all = queue.Queue(), []
        try:
            for _ in range(max(1, workers)):
                process = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                self._all.append(process)
                line = process.stdout.readline().decode('ascii', 'replace').strip()
                if not line.startswith(FORMAT_LINE):
                    raise ConversionError('The FLAC encoder does not answer.')
                self._idle.put(process)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def encode(self, block: bytes) -> bytes:
        process = self._idle.get()
        try:
            process.stdin.write(struct.pack('<I', len(block)) + block)
            process.stdin.flush()
            length = process.stdout.read(4)
            frame = process.stdout.read(struct.unpack('<I', length)[0]) if len(length) == 4 else b''
            if not frame or len(frame) != struct.unpack('<I', length)[0]:
                raise ConversionError('The FLAC encoder stopped.')
            return frame
        except OSError as error:
            raise ConversionError(f'The FLAC encoder stopped: {error}') from None
        finally:
            self._idle.put(process)

    def close(self) -> None:
        for process in self._all:
            for pipe in (process.stdin, process.stdout):
                try:
                    pipe.close()
                except OSError:
                    pass
            try:
                process.wait(5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()
        self._all = []
