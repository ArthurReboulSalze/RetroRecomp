"""Stage the C64 core and build the stage 1a gate tool with the converter's portable toolchain (low priority, four jobs).

    python -B tools/c64_core/build.py --clone <clone> --work <folder> [--jobs 4]
"""
import argparse
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parents[1])]
import stage                                                        # noqa: E402
from retrorecomp import toolchain                                   # noqa: E402

LOW = getattr(subprocess, 'BELOW_NORMAL_PRIORITY_CLASS', 0) | getattr(subprocess, 'CREATE_NO_WINDOW', 0)


def build(clone: Path, work: Path, jobs: int = 4, tools: Path | None = None) -> Path:
    if tools:                                                       # a worktree reads the main checkout's tools, never a junction
        toolchain.tools_directory = lambda: tools
    core, out = work / 'core', work / 'build'
    print('core', stage.stage(clone, core))
    selected = toolchain.select()
    if selected.kind == toolchain.MSVC:
        raise SystemExit('the portable toolchain only')
    subprocess.run([str(selected.cmake), '-S', str(HERE), '-B', str(out), '-G', selected.generator, f'-DRR_C64_CORE={core.as_posix()}',
                    *toolchain.cmake_arguments()], check=True, creationflags=LOW, stdout=subprocess.DEVNULL)
    subprocess.run([str(selected.cmake), '--build', str(out), '--parallel', str(jobs), '--', '-k', '0'], check=True, creationflags=LOW,
                   stdout=sys.stdout, stderr=subprocess.STDOUT)
    return out / ('c64_gate.exe' if os.name == 'nt' else 'c64_gate')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--clone', type=Path, required=True)
    parser.add_argument('--work', type=Path, required=True)
    parser.add_argument('--jobs', type=int, default=4)
    parser.add_argument('--tools', type=Path, help='the toolchain folder to read (Export/datas/tools of the main checkout)')
    arguments = parser.parse_args()
    print(build(arguments.clone.resolve(), arguments.work.resolve(), arguments.jobs, arguments.tools))
