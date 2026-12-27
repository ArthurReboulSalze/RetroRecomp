"""The offline 68000 decoder every generator of native 68000 steps runs: built once per folder from the pinned decoder and
native/md_decode_dump.c, with the clock estimate of the pinned interpreter."""
from __future__ import annotations
from pathlib import Path

from .core import run, serialized_setup, toolchain
from .m68000 import adapt_cycle_estimates
from .paths import ROOT, ASSETS
from .pinned_text import replace, write_changed
from .platforms import build_executable, cmake_target_args, build_jobs


@serialized_setup
def decoder_tool(engine: Path, *, md_rules: bool = False) -> Path:
    """The offline decoder; `md_rules` adds the Mega Drive's own clock rules to its cycle estimate (a build folder of its own, so
    the other 68000 machines keep the estimate they have)."""
    project = ROOT / ('.build/megadrive-step-decoder-rules' if md_rules else '.build/megadrive-step-decoder')
    project.mkdir(parents=True, exist_ok=True)
    from .library import entry_lock
    # The thread lock covers one batch process. Independent validation tools
    # and a second converter instance must not write the same MSVC objects.
    with entry_lock(project):
        return _decoder_tool_locked(engine,project,md_rules)


def _decoder_tool_locked(engine: Path,project: Path,md_rules: bool = False) -> Path:
    source = adapt_cycle_estimates((engine / 'runner/m68k_interp.c').read_text(encoding='utf-8'))
    if md_rules:
        from .megadrive_rules import adapt_estimate_rules
        source = adapt_estimate_rules(source)
    timing = source[source.index('static int interp_popcount16('):
                    source.index('static void interp_account_cycles(')]
    timing = timing[:timing.rfind('/* The emit_cycle_accounting')]
    write_changed(project/'md_cycle_estimate.h',timing)
    for name in ('md_decode_dump.c','md_exception_decode.h'):
        write_changed(project/name,(ASSETS/'native'/name).read_text(encoding='utf-8'))
    prefix = engine.as_posix()
    parser=replace((engine/'recompiler/src/rom_parser.c').read_text(encoding='utf-8'),
                   '#include "rom_parser.h"',
                   '#include "rom_parser.h"\n#undef GENESIS_ROM_MAX_SIZE\n#define GENESIS_ROM_MAX_SIZE 0x800000')
    if md_rules:
        # The converter has already identified a Mega Drive cartridge (megadrive_rom): some have no "SEGA" exactly at $100.
        # The other 68000 machines keep the upstream test.
        parser=replace(parser,'if (memcmp(out->rom_data + HDR_SYSTEM_TYPE, "SEGA", 4) != 0) {','if (0) {')
    write_changed(project/'md_rom_parser.c',parser)
    write_changed(project/'CMakeLists.txt',f'''cmake_minimum_required(VERSION 3.20)
project(RetroMdDecode LANGUAGES C)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
add_executable(md_decode md_decode_dump.c "{prefix}/recompiler/src/m68k_decoder.c"
  "{prefix}/recompiler/src/m68k_validator.c" md_rom_parser.c)
target_include_directories(md_decode PRIVATE . "{prefix}/recompiler/src")
if(MSVC)
  target_compile_options(md_decode PRIVATE /utf-8 /wd4996)
endif()
''')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()],
        log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()],
        log=project / 'build.log')
    return build_executable(project / 'build','md_decode')
