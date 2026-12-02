"""The Mega-CD's builds: the probe a conversion runs without a window, and the native steps of a game (docs/MEGACD.md).

A project folder holds the patched engine (`engine/`, megacd_engine.stage), our machine files, the steps when there are some, and a CMakeLists.txt written
here. The zone's video standard is compiled in. Nothing of the engine's own player, disc archive or BIOS services is compiled.

A native step is the pinned interpreter's own text for one instruction, with the decoded instruction as a constant (`step_body`): the compiler folds the
operand decoding away and the registers, flags, bus accesses and clocks stay the interpreter's. It proves nothing about the hardware. The step runs only
when the words in memory are still the ones observed; anything else is interpreted and counted.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Callable

from . import megacd_engine
from .conversion_common import write_if_changed
from .core import ASSETS, ConversionError, run, toolchain
from .platforms import build_executable, build_jobs, cmake_target_args

MACHINE = ('megacd_machine.c', 'megacd_disc.c', 'megacd_format.c')
MACHINE_HEADERS = ('megacd_machine.h', 'megacd_disc.h', 'megacd_backup.h')
PROBE = ('megacd_probe.c', 'megacd_steps.c', 'megacd_no_steps.c')
PACK = ('disc_pack.c', 'disc_pack.h')
STEPS_PER_FILE = 1500
BUILD_TIMEOUT = 3600
VERSIONS = {'us': 'ntsc', 'jp': 'ntsc', 'eu': 'pal'}


def step_body(floor: str) -> str:
    """The interpreter's text (`runner/cd/m68k_floor.c` of the staged engine) without its decoder: the body of a native step."""
    def cut(text: str, begin: str, end: str) -> str:
        if text.count(begin) != 1 or text.count(end) != 1 or text.index(begin) > text.index(end):
            raise ConversionError(f'The pinned Mega-CD engine moved: m68k_floor.c, {begin.strip()[:60]!r}.')
        return text[:text.index(begin)] + text[text.index(end):]
    text = cut(floor, 'typedef struct {M68kStepContext *cpu;uint32_t address;uint16_t word;int have;} Fetch;', 'static void divide(')
    head, tail = text.split('static void execute(M68kStepContext *ctx)\n{\n')
    start = tail.index('    uint32_t next=(ins.addr+ins.byte_length)')
    body = tail[start:tail.index('M68kStepResult segacd_m68k_floor_step')]
    charge = '    ctx->charge=m68k_68000_nominal_cycles(&ins);\n'
    if body.count(charge) != 1:
        raise ConversionError('The pinned Mega-CD engine moved: m68k_floor.c, the clocks of an instruction.')
    return ('#pragma once\n#if defined(__GNUC__)\n#pragma GCC diagnostic ignored "-Wunused-function"\n#define RR_STEP static inline __attribute__((always_inline))\n'
            '#else\n#define RR_STEP static __forceinline\n#endif\n' + head +
            'RR_STEP void run_decoded(M68kStepContext *ctx,const M68kInstr *decoded,unsigned nominal)\n{\n    const M68KInstr ins=*decoded;\n'.replace('M68kInstr', 'M68KInstr') +
            body.replace(charge, '    ctx->charge=nominal;\n'))


def cmake(pal: bool, steps: list[str]) -> str:
    """The probe's project. `steps`: the generated files, empty for a machine that interprets everything (which also builds their generator)."""
    engine = [f'engine/{name}' for name in megacd_engine.COMPILED]
    m68k = f'engine/{megacd_engine.M68K}'
    lines = ['cmake_minimum_required(VERSION 3.16)', 'project(megacd C)', 'set(CMAKE_C_STANDARD 11)',
             'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
             'add_library(machine OBJECT ' + '\n  '.join([*MACHINE, 'disc_pack.c', *engine]) + ')',
             'target_include_directories(machine PUBLIC . ' + ' '.join(f'engine/{name}' for name in megacd_engine.INCLUDES) + ')',
             f'target_compile_definitions(machine PUBLIC RR_MEGACD_PAL={int(pal)})',
             'add_executable(megacd_probe megacd_probe.c ' + ' '.join(steps or ['megacd_no_steps.c']) + ' $<TARGET_OBJECTS:machine>)',
             'target_link_libraries(megacd_probe PRIVATE machine)']
    if steps:
        lines.append('if(NOT MSVC)\n  set_source_files_properties(' + ' '.join(steps) + ' PROPERTIES COMPILE_OPTIONS "-O1")\nendif()')
    else:
        lines += [f'add_executable(megacd_steps megacd_steps.c engine/{megacd_engine.GENESIS}/recompiler/src/rom_parser.c '
                  f'{m68k}/common/m68k_decoder.c {m68k}/common/m68k_validator.c {m68k}/common/m68k_timing.c)',
                  f'target_include_directories(megacd_steps PRIVATE {m68k}/common engine/{megacd_engine.GENESIS}/recompiler/src)']
    lines.append('if(MINGW)\n  target_link_options(megacd_probe PRIVATE -static)\nendif()')
    return '\n'.join(lines) + '\n'


def stage(engine: Path, project: Path, video: str, steps: list[str] = ()) -> Path:
    """Everything a probe is built from, in `project`."""
    megacd_engine.stage(engine, project / 'engine')
    for name in (*MACHINE, *MACHINE_HEADERS, *PROBE):
        write_if_changed(project / name, (ASSETS / 'native/megacd_machine' / name).read_bytes().replace(b'\r\n', b'\n'))
    for name in PACK:
        write_if_changed(project / name, (ASSETS / 'native' / name).read_bytes().replace(b'\r\n', b'\n'))
    body = step_body((project / 'engine/runner/cd/m68k_floor.c').read_text(encoding='utf-8'))
    write_if_changed(project / 'megacd_step_body.h', body.encode('utf-8'))
    write_if_changed(project / 'CMakeLists.txt', cmake(video == 'pal', list(steps)).encode('utf-8'))
    return project


def build(project: Path, targets: tuple[str, ...], emit: Callable[[str], None] = print) -> list[Path]:
    program, generator = toolchain()
    folder = project / 'build'
    run([program, '-S', project, '-B', folder, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=project / 'build.log', emit=emit, timeout=BUILD_TIMEOUT)
    run([program, '--build', folder, '--config', 'Release', '--parallel', build_jobs(), '--target', *targets], log=project / 'build.log', emit=emit, timeout=BUILD_TIMEOUT)
    built = [build_executable(folder, name) for name in targets]
    for path in built:
        if not path.is_file():
            raise ConversionError(f'{path.name} was not built (see {project / "build.log"}).')
    return built


def reference(engine: Path, project: Path, video: str, emit: Callable[[str], None] = print) -> tuple[Path, Path]:
    """The machine that interprets everything, and the generator of the steps."""
    probe, steps = build(stage(engine, project, video), ('megacd_probe', 'megacd_steps'), emit)
    return probe, steps


def native(engine: Path, project: Path, video: str, generator: Path, observed: Path, emit: Callable[[str], None] = print) -> tuple[Path, dict]:
    """The same machine with the steps of the instructions recorded in `observed`; what the generator counted."""
    folder = project / 'steps'
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob('steps_*.c'):
        old.unlink()
    parts = observed.stat().st_size // 28 // STEPS_PER_FILE + 1
    counted = json.loads(run([generator, observed, folder, str(parts)], timeout=600).strip().splitlines()[-1])
    names = [f'steps/{path.name}' for path in sorted(folder.glob('steps_*.c'))]
    probe, = build(stage(engine, project, video, names), ('megacd_probe',), emit)
    return probe, counted
