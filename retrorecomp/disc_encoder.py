"""What the converter's Python cannot do fast enough for a game's disc pack: the FLAC frames of CD audio, and raw Mode 1 sectors reduced to their data
(Retro-Recomp's own code, MIT; libFLAC is BSD-3-Clause).

A block of CD audio is eight sectors, 4,704 stereo samples: one FLAC frame, encoded on its own by `native/disc_pack_encoder/disc_pack_encoder.c`, which is built once with
the converter's toolchain around libFLAC at its pinned tag (the one the ScummVM runtime's decoder is built from), kept under `.deps` and run as child processes.
Nothing of it is in a game: a game decodes with dr_flac, from the pinned libchdr (`disc_pack.stage_decoder`).

A raw Mode 1 sector holds 304 bytes that follow from its 2,048 bytes of data and its place (native/disc_pack_sector.c). When all the sectors of a block are exactly so, the pack
keeps their data alone, compressed, and the game makes the rest again as it reads.

libFLAC is built without its processor-specific code and with strict floating point, and the encoder gives it its own cosf and log, so that the frame depends
neither on the PC's processor, nor on the compiler, nor on the system: libFLAC's own build lets the compiler reorder the sums (`-fassociative-math`,
`/fp:fast`), and Windows' cosf and log differ from glibc's in the last bit, so Windows and Linux made different frames.
"""
from __future__ import annotations

import hashlib
import os
from pathlib import Path
import queue
import struct
import subprocess
from typing import Callable

from . import disc_pack
from .core import ASSETS, ROOT, ConversionError, core_process, follow_pin, run, serialized_setup, toolchain
from .platforms import build_executable, build_jobs, cmake_target_args

# The tag 1.4.3, the one the ScummVM runtime is built from (scummvm_build.FLAC_REV; tests/test_disc_encoder.py keeps the two equal): written here so that neither machine's stamp follows the other's file.
FLAC_URL, FLAC_REV = 'https://github.com/xiph/flac.git', '28e4f0528c76b296c561e922ba67d43751990599'
SOURCE = Path('native/disc_pack_encoder/disc_pack_encoder.c')
FORMAT_LINE = 'RRFLAC 1'
SOURCES = ('native/disc_pack_sector.c', 'native/disc_pack.h')       # beside it
BUILD_TIMEOUT = 1800
# Set on the targets once libFLAC has set its own, so these come last and are the ones that hold.
FLOATING = ('-ffp-contract=off', '-fno-associative-math', '-fsigned-zeros', '-ftrapping-math', '-fno-reciprocal-math', '-fno-builtin')


def _folder() -> Path:
    from .toolchain import suffix
    built_from = b''.join((ASSETS / name).read_bytes().replace(b'\r\n', b'\n') + b'\0' for name in (SOURCE, *SOURCES))
    key = hashlib.sha256(built_from + FLAC_REV.encode() + ' '.join(FLOATING).encode()).hexdigest()[:12]
    return ROOT / '.deps' / f'disc-flac-{key}{suffix()}'


@serialized_setup
def ensure_tool(emit: Callable[[str], None] = print) -> Path:
    """The encoder, built when absent (libFLAC fetched at its pin)."""
    folder = _folder()
    exe = build_executable(folder / 'build', 'disc_pack_encoder')
    if exe.is_file():
        return exe
    emit("Disc: building the converter's disc encoder (first use)...")
    checkout = ROOT / '.deps/flac'
    folder.mkdir(parents=True, exist_ok=True)
    follow_pin(checkout, FLAC_URL, FLAC_REV, ROOT / '.deps/flac-setup.log', emit)
    for name in (SOURCE, *SOURCES):
        (folder / Path(name).name).write_bytes((ASSETS / name).read_bytes())
    off = ('BUILD_PROGRAMS', 'BUILD_EXAMPLES', 'BUILD_TESTING', 'BUILD_DOCS', 'BUILD_CXXLIBS', 'BUILD_SHARED_LIBS', 'INSTALL_MANPAGES', 'WITH_OGG', 'WITH_ASM', 'WITH_STACK_PROTECTOR')
    lines = ['cmake_minimum_required(VERSION 3.16)', 'project(disc_pack_encoder C)', *(f'set({name} OFF CACHE BOOL "" FORCE)' for name in off),
             f'add_subdirectory("{checkout.as_posix()}" flac EXCLUDE_FROM_ALL)',
             'add_executable(disc_pack_encoder disc_pack_encoder.c disc_pack_sector.c)',
             'target_link_libraries(disc_pack_encoder PRIVATE FLAC)',
             'foreach(target FLAC disc_pack_encoder)', '  if(MSVC)', '    target_compile_options(${target} PRIVATE /fp:precise /Oi-)', '  else()',
             f'    target_compile_options(${{target}} PRIVATE {" ".join(FLOATING)})', '  endif()', 'endforeach()']
    (folder / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    log, build = folder / 'build.log', folder / 'build'
    run([cmake, '-S', folder, '-B', build, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    run([cmake, '--build', build, '--config', 'Release', '--target', 'disc_pack_encoder', '--parallel', build_jobs()], log=log, emit=emit, timeout=BUILD_TIMEOUT)
    if not exe.is_file():
        raise ConversionError(f'The disc encoder was not built (see {log}).')
    return exe


class Encoder:
    """`sound(block)` and `data(block, sector)` from any thread, through at most `workers` processes: an answer depends on the block alone."""

    def __init__(self, workers: int = 1, emit: Callable[[str], None] = print):
        exe = ensure_tool(emit)
        self._idle, self._all = queue.Queue(), []
        try:
            for _ in range(max(1, workers)):
                process = subprocess.Popen([str(exe)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                           creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
                self._all.append(process)
                core_process(process)         # the window's Pause and Stop reach it (U13)
                line = process.stdout.readline().decode('ascii', 'replace').strip()
                if not line.startswith(FORMAT_LINE):
                    raise ConversionError('The disc encoder does not answer.')
                self._idle.put(process)
        except BaseException:
            self.close()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def sound(self, block: bytes) -> bytes:
        """The FLAC frame of a block of CD audio."""
        return self._ask(struct.pack('<I', len(block)) + block)

    def data(self, block: bytes, sector: int) -> bytes:
        """The data of a block of raw Mode 1 sectors from `sector`, empty when one of them is not what its data gives."""
        return self._ask(struct.pack('<Ii', 1 << 31 | len(block), sector) + block)

    def _ask(self, request: bytes) -> bytes:
        from .core_budget import parked
        process = self._idle.get()
        try:
            with parked():                  # the window's Pause suspends the worker: this conversion is held meanwhile
                process.stdin.write(request)
                process.stdin.flush()
                length = process.stdout.read(4)
                answer = process.stdout.read(struct.unpack('<I', length)[0]) if len(length) == 4 else b''
            if len(length) != 4 or len(answer) != struct.unpack('<I', length)[0]:
                raise ConversionError('The disc encoder stopped.')
            return answer
        except OSError as error:
            raise ConversionError(f'The disc encoder stopped: {error}') from None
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
            core_process(process, False)
        self._all = []
