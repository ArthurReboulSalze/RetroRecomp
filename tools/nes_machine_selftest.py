"""Run authored NTSC/PAL clock, APU, Zapper and state regressions (no ROMs)."""
from pathlib import Path
import json
import sys
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from retrorecomp.core import run, toolchain
from retrorecomp.nes_machine import prepare_machine
from retrorecomp.platforms import cmake_target_args, build_executable, build_jobs

def travel(project):
    """A snapshot made in one process loads in another (a player who joins a match that runs takes it, session ABI 11).

    Process A plays, writes the raw snapshot and plays eight frames more; process B, fresh and with a disturbed heap (its
    cartridge memories are elsewhere), boots, loads the file and plays the same eight. Both must give the same digests, the same
    machine and the same sound; the file must hold no cartridge pointer of either process; and the two processes must not have
    had the same ones (else the test could not tell a kept address from a loaded one)."""
    rows = []
    folder = project / 'travel'
    folder.mkdir(exist_ok=True)
    for pal in (0, 1):
        for mapper in (0, 1, 4, 5, 85):
            exe = build_executable(project / 'build', f'checks{pal}')
            file = folder / f'snapshot-{pal}-{mapper}.bin'
            saved = json.loads(run([exe, str(mapper), 'snap-save', str(file)]))
            loaded = json.loads(run([exe, str(mapper), 'snap-load', str(file)]))
            image = file.read_bytes()
            for key in ('digests', 'hw', 'mem', 'audio'):
                if saved[key] != loaded[key]:
                    raise SystemExit(f'travel: mapper {mapper} PAL {pal}: the second process differs in {key}: {saved[key]} / {loaded[key]}')
            pointers = {int(saved[name], 16) for name in ('prg', 'chr')} | {int(loaded[name], 16) for name in ('prg', 'chr')}
            if saved['prg'] == loaded['prg'] or saved['chr'] == loaded['chr']:
                raise SystemExit(f'travel: mapper {mapper} PAL {pal}: both processes have the same cartridge memories ({saved["prg"]}): nothing proved')
            for pointer in pointers:
                if pointer.to_bytes(8, 'little') in image:
                    raise SystemExit(f'travel: mapper {mapper} PAL {pal}: the snapshot holds the address {pointer:x} of a process')
            rows.append({'travel': True, 'mapper': mapper, 'pal': pal, 'bytes': len(image), 'frames': len(saved['digests'])})
            print(json.dumps(rows[-1]), flush=True)
    return rows


def main():
    cmake, generator = toolchain()
    project = ROOT / '.build/nes-machine-selftest'
    machine = prepare_machine(project, ROOT / '.deps/nesrecomp')
    (project / 'retro_nes_config.h').write_text('#define RR_NES_ROM_SHA "' + '0' * 64 + '"\n')
    (project / 'CMakeLists.txt').write_text(f'''cmake_minimum_required(VERSION 3.20)
project(NesMachineChecks C)
include("{machine.as_posix()}/cyc.cmake")
list(REMOVE_ITEM NESRECOMP_CYC_SOURCES "${{NESRECOMP_CYC_DIR}}/cyc_host.c")
foreach(pal 0 1)
add_executable(checks${{pal}} ${{NESRECOMP_CYC_SOURCES}} "{ROOT.as_posix()}/native/nes_machine_checks.c" "{ROOT.as_posix()}/native/platform_io.c")
target_include_directories(checks${{pal}} PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} "{ROOT.as_posix()}/native" "{project.as_posix()}")
target_compile_definitions(checks${{pal}} PRIVATE _CRT_SECURE_NO_WARNINGS RR_NES_PAL=${{pal}} RR_NES_ZAPPER=1)
target_link_libraries(checks${{pal}} PRIVATE ${{NESRECOMP_CYC_LIBRARIES}})
# The same checks for a game that reads the Four Score (players 3 and 4): the four pads and the signature. The Zapper stays
# on in this fixture as in the one above (it holds the machine's PPU in its immediate mode, which the clock checks read).
add_executable(fourscore${{pal}} ${{NESRECOMP_CYC_SOURCES}} "{ROOT.as_posix()}/native/nes_machine_checks.c" "{ROOT.as_posix()}/native/platform_io.c")
target_include_directories(fourscore${{pal}} PRIVATE ${{NESRECOMP_CYC_INCLUDE_DIRS}} "{ROOT.as_posix()}/native" "{project.as_posix()}")
target_compile_definitions(fourscore${{pal}} PRIVATE _CRT_SECURE_NO_WARNINGS RR_NES_PAL=${{pal}} RR_NES_ZAPPER=1 RR_NES_FOUR_SCORE=1)
target_link_libraries(fourscore${{pal}} PRIVATE ${{NESRECOMP_CYC_LIBRARIES}})
endforeach()
''')
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release', '--parallel', build_jobs()], log=project / 'build.log')
    results = []
    for pal in (0, 1):
        for mapper in (0, 1, 2, 4, 5, 69, 85, 153):
            output = run([build_executable(project / 'build', f'checks{pal}'), str(mapper)])
            print(output, flush=True)
            results.append(json.loads(output))
        for mapper in (0, 4):
            output = run([build_executable(project / 'build', f'fourscore{pal}'), str(mapper)])
            print(output, flush=True)
            results.append(json.loads(output))
    results.extend(travel(project))
    (project / 'results.json').write_text(json.dumps(results, indent=2) + '\n')

if __name__ == '__main__':
    main()
