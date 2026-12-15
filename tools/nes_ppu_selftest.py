"""Compare optimized and original PPU/APU clocks on authored activity, no ROMs.

The optimized machine is run twice against the original: as built, and with its run-time switch `rr_nes_exact` set (the host's
`--exact`, here the environment variable RR_NES_CHECK_EXACT): the fast paths then give way to the engine's own code, and the traces
must still be the original's."""
from pathlib import Path
import json
import os
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.nes_machine import prepare_machine
from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args


def traces_for(project, config, mapper, args, timeout, stem):
    """The traces of the original machine, of the optimized one, and of the optimized one with its run-time switch (--exact) set."""
    traces = []
    for variant, exact in (('baseline', False), ('optimized', False), ('optimized', True)):
        if exact:
            os.environ['RR_NES_CHECK_EXACT'] = '1'
        try:
            text = run([build_executable(project / 'build', f'{variant}{config}'), str(mapper), *args], timeout=timeout)
        finally:
            os.environ.pop('RR_NES_CHECK_EXACT', None)
        (project / f'{variant}{"-exact" if exact else ""}-{stem}.txt').write_text(text, encoding='ascii')
        traces.append(text.splitlines())
    return traces


def mcacc_counter(project, config):
    """MC-ACC (`4 acc`): falls of A12 through the divide-by-8 counter, on the reference and on the fast machine."""
    for name in ('baseline', 'optimized'):
        said = run([build_executable(project / 'build', f'{name}{config}'), '4', 'acc'], timeout=300).strip()
        if said != 'acc ok':
            raise AssertionError(f'MC-ACC counter, {name}{config}: {said}')
    return dict(config=config, mapper=4, submapper=3, counter='falls of A12, one clock per eight')


def mapper4_boards(project, config):
    """MMC6 (`4 mmc6`: the two halves of its 1 KiB behind $8000 bit 5 and $A001) and the wired mirroring (`4 wired`), on the
    reference and on the fast machine."""
    for name in ('baseline', 'optimized'):
        for mode in ('mmc6', 'wired'):
            said = run([build_executable(project / 'build', f'{name}{config}'), '4', mode], timeout=300).strip()
            if said != f'{mode} ok':
                raise AssertionError(f'mapper 4 {mode}, {name}{config}: {said}')
    return dict(config=config, mapper=4, submappers=[1, 2], checks='MMC6 RAM window, mirroring wired on the board')


def mmc3_irq(project, config):
    """The authored MMC3 program (`4 irq`): the original, the deferred clock and --exact raise every interrupt on the same CPU
    cycle with the same CPU trace; a deadline one cycle late is told apart by the traces, and stops the debug check."""
    traces = traces_for(project, config, 4, ('irq',), 900, f'{config}-4-irq')
    lines = traces[0]
    if any(trace != lines for trace in traces):
        first = next((i for i, group in enumerate(zip(*traces)) if len(set(group)) > 1), -1)
        raise RuntimeError(f'MMC3 IRQ mismatch: config={config}, line={first}; traces in {project}')
    counts = [int(value) for value in lines[-1].split()[1:]] if lines and lines[-1].startswith('C ') else []
    if len(counts) != 7 or not all(counts):
        raise RuntimeError(f'MMC3 IRQ: a scenario was not reached: {lines[-1:]}')
    late = run([build_executable(project / 'build', f'late{config}'), '4', 'irq'], timeout=900).splitlines()
    rises, late_rises = ([line for line in text if line.startswith('R ')] for text in (lines, late))
    if rises == late_rises:
        raise RuntimeError('MMC3 IRQ: a deadline one cycle late raised every interrupt on the same cycle: the test cannot tell')
    stopped = subprocess.run([str(build_executable(project / 'build', f'latecheck{config}')), '4', 'irq'], capture_output=True,
                             timeout=900, creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0)
    if stopped.returncode != 70 or b'MMC3 deadline broken' not in stopped.stderr:
        raise RuntimeError(f'MMC3 IRQ: the debug check did not stop a deadline one cycle late ({stopped.returncode})')
    names = ('rises', 'sprites_8x16', 'background_1000', 'rendering_off', 'latch_0', 'after_2006', 'after_e001')
    return dict(config=config, mapper=4, irq_program=dict(zip(names, counts)), same_as_original=True,
                late_deadline_first_moved_rise=next((i for i, (a, b) in enumerate(zip(rises, late_rises)) if a != b), min(len(rises), len(late_rises))),
                debug_check_stops_it=True)


def main():
    cmake, generator = toolchain()
    project = ROOT / '.build/nes-ppu-selftest'
    machines = {}
    for variant, optimized in (('baseline', False), ('optimized', True)):
        folder = project / variant
        folder.mkdir(parents=True, exist_ok=True)
        machines[variant] = prepare_machine(folder, ROOT / '.deps/nesrecomp',
                                            fast_ppu=optimized, fast_audio=optimized, fast_apu=optimized)
        (folder / 'retro_nes_config.h').write_text('#define RR_NES_ROM_SHA "' + '0' * 64 + '"\n')
    baseline = machines['baseline']
    source = f'''cmake_minimum_required(VERSION 3.20)
project(NesPpuChecks C)
set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")
include("{baseline.as_posix()}/cyc.cmake")
list(REMOVE_ITEM NESRECOMP_CYC_SOURCES "${{NESRECOMP_CYC_DIR}}/cyc_host.c" "${{NESRECOMP_CYC_DIR}}/hw_machine.c" "${{NESRECOMP_CYC_DIR}}/hw_ppu.c" "${{NESRECOMP_CYC_DIR}}/hw_apu.c" "${{NESRECOMP_CYC_DIR}}/hw_mapper.c")
'''
    # The Zapper keeps the eager PPU clock; without it, mappers 0, 1, 2 and 4 also
    # exercise the deferred clock (nes_ppu_lazy.inc), in NTSC and PAL. Every source
    # the converter patches is built from its own variant, the mapper included: the
    # MMC3's A12 filter reads the deferred dot's cycle.
    configs = ((0, 1), (1, 1), (0, 0), (1, 0))
    for pal, zapper in configs:
        config = f'{pal}{zapper}'
        source += f'''add_library(common{config} OBJECT ${{NESRECOMP_CYC_SOURCES}} "{ROOT.as_posix()}/native/platform_io.c")
target_include_directories(common{config} PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} "{ROOT.as_posix()}/native" "{project.as_posix()}/baseline")
target_compile_definitions(common{config} PRIVATE _CRT_SECURE_NO_WARNINGS RR_NES_PAL={pal} RR_NES_ZAPPER={zapper})
'''
        for variant, machine in machines.items():
            name = f'{variant}{config}'
            source += f'''add_executable({name} "{machine.as_posix()}/hw_machine.c" "{machine.as_posix()}/hw_ppu.c" "{machine.as_posix()}/hw_apu.c" "{machine.as_posix()}/hw_mapper.c" "{ROOT.as_posix()}/native/nes_ppu_checks.c" $<TARGET_OBJECTS:common{config}>)
target_include_directories({name} PRIVATE "{machine.as_posix()}" "{ROOT.as_posix()}/native" "{project.as_posix()}/{variant}")
target_compile_definitions({name} PRIVATE _CRT_SECURE_NO_WARNINGS RR_NES_PAL={pal} RR_NES_ZAPPER={zapper} RR_NES_FAST_PPU={int(variant == 'optimized')})
target_link_libraries({name} PRIVATE ${{NESRECOMP_CYC_LIBRARIES}})
'''
        # The deferred build also runs the MMC3's debug checks; two more builds carry a deadline one cycle late.
        source += f'''target_compile_definitions(optimized{config} PRIVATE RR_NES_MMC3_CHECKS=1)
'''
        for name, checks in (('late', ''), ('latecheck', ' RR_NES_MMC3_CHECKS=1')) if not zapper else ():
            machine = machines['optimized']
            source += f'''add_executable({name}{config} "{machine.as_posix()}/hw_machine.c" "{machine.as_posix()}/hw_ppu.c" "{machine.as_posix()}/hw_apu.c" "{machine.as_posix()}/hw_mapper.c" "{ROOT.as_posix()}/native/nes_ppu_checks.c" $<TARGET_OBJECTS:common{config}>)
target_include_directories({name}{config} PRIVATE "{machine.as_posix()}" "{ROOT.as_posix()}/native" "{project.as_posix()}/optimized")
target_compile_definitions({name}{config} PRIVATE _CRT_SECURE_NO_WARNINGS RR_NES_PAL={pal} RR_NES_ZAPPER={zapper} RR_NES_FAST_PPU=1 RR_NES_MMC3_DEADLINE_SLACK=1u{checks})
target_link_libraries({name}{config} PRIVATE ${{NESRECOMP_CYC_LIBRARIES}})
'''
    (project / 'CMakeLists.txt').write_text(source, encoding='utf-8')
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()],
        log=project / 'build.log')
    only_irq = '--irq' in sys.argv[1:]   # the MMC3 interrupt checks alone
    targets = ['--target', *(f'{name}{pal}0' for pal in (0, 1) for name in ('baseline', 'optimized', 'late', 'latecheck'))]
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs(), *(targets if only_irq else [])],
        log=project / 'build.log')
    if only_irq:
        for pal in (0, 1):
            print(json.dumps(mmc3_irq(project, f'{pal}0')), flush=True)
            print(json.dumps(mcacc_counter(project, f'{pal}0')), flush=True)
            print(json.dumps(mapper4_boards(project, f'{pal}0')), flush=True)
        return
    results = []
    for pal, zapper in configs:
        config = f'{pal}{zapper}'
        for mapper in (0, 1, 2, 4, 5, 69, 85, 153):
            traces = traces_for(project, config, mapper, (), 240, f'{config}-{mapper}')
            # 2,800 checkpoints, then 24 cycles around each of four vblanks from each of four alignments
            expected = 2800 + 4 * 4 * 24
            if len(traces[0]) != expected or any(trace != traces[0] for trace in traces):
                first = next((i for i, group in enumerate(zip(*traces)) if len(set(group)) > 1), -1)
                raise RuntimeError(f'PPU mismatch: PAL={pal}, Zapper={zapper}, mapper={mapper}, checkpoint={first}; traces in {project}')
            result = dict(pal=pal, zapper=zapper, mapper=mapper, alignments=4, checkpoints=2800, vblank_cycles=expected - 2800,
                          hidden_ppu_apu_frame_bus_pcm_match=True)
            print(json.dumps(result), flush=True)
            results.append(result)
        # The APU alone over long runs (the deferred cycles of nes_apu_batch.inc): interrupt lines and cycle count on every
        # cycle, the APU state, the sound and the machine at the end of each run; boards with expansion sound included.
        for mapper in (0, 1, 4, 5, 69, 85):
            traces = traces_for(project, config, mapper, ('apu',), 600, f'{config}-{mapper}-apu')
            expected = 28 * 14
            if len(traces[0]) != expected or any(trace != traces[0] for trace in traces):
                first = next((i for i, group in enumerate(zip(*traces)) if len(set(group)) > 1), -1)
                raise RuntimeError(f'APU mismatch: PAL={pal}, Zapper={zapper}, mapper={mapper}, run={first}; traces in {project}')
            result = dict(pal=pal, zapper=zapper, mapper=mapper, apu_scenarios=28, runs=expected, cycles_hashed_each=True)
            print(json.dumps(result), flush=True)
            results.append(result)
        # Sprites on every line (the random activity above almost never has one in range), uninterrupted runs, the hidden PPU,
        # the picture and the machine hashed every 331 cycles; the boards that run the deferred clock and one that does not.
        for mapper in (0, 1, 2, 4):
            traces = traces_for(project, config, mapper, ('sprites',), 900, f'{config}-{mapper}-sprites')
            expected = 4 * 12 * 420
            if len(traces[0]) != expected or any(trace != traces[0] for trace in traces):
                first = next((i for i, group in enumerate(zip(*traces)) if len(set(group)) > 1), -1)
                raise RuntimeError(f'Sprite mismatch: PAL={pal}, Zapper={zapper}, mapper={mapper}, checkpoint={first}; traces in {project}')
            result = dict(pal=pal, zapper=zapper, mapper=mapper, sprite_runs=48, checkpoints=expected)
            print(json.dumps(result), flush=True)
            results.append(result)
        # Which boards run the deferred clock: mappers 0, 1, 2 and 4 without the Zapper, in NTSC and PAL; the others
        # (other watchers of the PPU address, a CPU-clocked device, MMC5) and every Zapper build keep the eager one.
        for mapper in (0, 1, 2, 4, 5, 69, 85, 153):
            text = run([build_executable(project / 'build', f'optimized{config}'), str(mapper), 'engaged'], timeout=240).strip()
            expected = 'deferred' if mapper in (0, 1, 2, 4) and not zapper else 'eager'
            if text != expected:
                raise RuntimeError(f'Clock mode: PAL={pal}, Zapper={zapper}, mapper={mapper}: {text}, expected {expected}')
            # With the run-time switch set (--exact) no board runs the deferred clock.
            os.environ['RR_NES_CHECK_EXACT'] = '1'
            try:
                text = run([build_executable(project / 'build', f'optimized{config}'), str(mapper), 'engaged'], timeout=240).strip()
            finally:
                os.environ.pop('RR_NES_CHECK_EXACT', None)
            if text != 'eager':
                raise RuntimeError(f'Clock mode under --exact: PAL={pal}, Zapper={zapper}, mapper={mapper}: {text}, expected eager')
        print(json.dumps(dict(pal=pal, zapper=zapper, deferred_mappers=[0, 1, 2, 4] if not zapper else [])), flush=True)
        if not zapper:
            results.append(mmc3_irq(project, config))
            results.append(mcacc_counter(project, config))
            print(json.dumps(results[-1]), flush=True)
            results.append(mapper4_boards(project, config))
            print(json.dumps(results[-1]), flush=True)
        # Host-only extra sprites (F5): deferred (Zapper off) and eager clocks.
        text = run([build_executable(project / 'build', f'optimized{config}'), '0', 'extra'], timeout=240)
        if 'PASS' not in text:
            raise RuntimeError(f'Extra sprite check failed: PAL={pal}, Zapper={zapper}: {text}')
        results.append(dict(pal=pal, zapper=zapper, extra_sprites=True, passed=True))
        print(json.dumps(results[-1]), flush=True)
    (project / 'results.json').write_text(json.dumps(results, indent=2) + '\n', encoding='ascii')


if __name__ == '__main__':
    main()
