"""The disc drive of PSXRecomp as our games have it, driven by its registers: no ROM, no disc, no window.

    python -B tools/psxr_drive_selftest.py [--output DIR]

tools/psxr_drive/drive.c takes the engine's cdrom.c with our corrections (psxr_engine.FIXES, native/psxr_machine/clean/psxr_drive.h), sends it the suites of commands games use, and
looks at the sectors it gives. Built again without the correction that keeps a Setloc sent during a seek, then without each line of the one that shows an answer with its interrupt and not before,
the check has to see each. The engine is read from its checkout."""
from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FILE = 'runtime/src/cdrom.c'
PARTS = ('response-bit', 'busy-bit', 'response', 'flags', 'acknowledge')      # psxr_engine.TOLD_TOGETHER after its first entry, the test they share
WAYS = ('drive', 'drive-spoiled', *(f'without-{part}' for part in PARTS))


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    from retrorecomp import psxr_engine
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    return None if (psxr_engine.checkout() / FILE).is_file() else f'no checkout of the engine ({psxr_engine.CHECKOUT})'


def build(out: Path) -> dict[str, Path]:
    from retrorecomp import psxr_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    engine = psxr_engine.checkout()
    text = (engine / FILE).read_bytes().decode('utf-8').replace('\r\n', '\n')
    right = psxr_engine.corrected(FILE, text)
    if right.count(psxr_engine.KEPT_SETLOC) != 1:
        raise RuntimeError('the correction this check spoils is not there')
    spoiled = [right.replace(psxr_engine.KEPT_SETLOC, '')]
    for _, added in psxr_engine.TOLD_TOGETHER[1:]:
        if right.count(added) != 1:
            raise RuntimeError('the correction this check spoils is not there')
        spoiled.append(right.replace(added, ''))
    lines = ['cmake_minimum_required(VERSION 3.24)', 'project(PsxrDrive C)', 'set(CMAKE_C_STANDARD 11)', 'add_compile_options(-w)']
    shared = ' '.join(f'"{folder.as_posix()}"' for folder in sorted((engine / psxr_engine.SUBMODULES).glob('*/include')))
    for name, source in zip(WAYS, (right, *spoiled), strict=True):
        for folder in ('src', 'test'):
            (out / name / folder).mkdir(parents=True)
        (out / name / 'src' / 'cdrom.c').write_text(source, encoding='utf-8', newline='\n')
        for header, ours in psxr_engine.OURS.items():
            (out / name / 'src' / Path(header).name).write_bytes((ROOT / ours).read_bytes())
        (out / name / 'test' / 'drive.c').write_bytes((ROOT / 'tools/psxr_drive/drive.c').read_bytes())      # it includes ../src/cdrom.c
        lines += [f'add_executable({name} {name}/test/drive.c)',
                  f'target_include_directories({name} PRIVATE {name}/src "{(engine / "runtime/include").as_posix()}" "{(engine / "runtime/src").as_posix()}" {shared})']
    (out / 'CMakeLists.txt').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=out / 'build.log')
    run([cmake, '--build', out / 'build', '--config', 'Release'], log=out / 'build.log')
    return {name: build_executable(out / 'build', name) for name in WAYS}


def check(programs: dict[str, Path]) -> dict:
    """The whole check on the drive as it is and on the one that loses a Setloc; on the others, the part about the answers."""
    said = {name: subprocess.run([str(program), *(['answers'] if name.startswith('without-') else [])], capture_output=True, text=True, timeout=300) for name, program in programs.items()}
    unseen = [name for name in WAYS[2:] if said[name].returncode != 1 or 'BAD  ' not in said[name].stdout]
    if said['drive-spoiled'].returncode != 1 or 'BAD  @1000 15 @5000 wait 06' not in said['drive-spoiled'].stdout:
        unseen.append('drive-spoiled')
    return {'passed': said['drive'].returncode == 0, 'sees_the_fault': not unseen, 'not_seen': unseen, 'said': {name: done.stdout for name, done in said.items()}}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--output', type=Path, help='keep the build here')
    given = parser.parse_args()
    why = ready()
    if why:
        print(why)
        return 0
    import tempfile
    with tempfile.TemporaryDirectory(prefix='psxr-drive-', ignore_cleanup_errors=True) as folder:
        out = Path(given.output or folder).resolve()
        out.mkdir(parents=True, exist_ok=True)
        found = check(build(out))
    print(found['said']['drive'])
    for name in WAYS[1:]:
        print(f'{name}:\n' + '\n'.join(line for line in found['said'][name].splitlines() if line.startswith('BAD')))
    return 0 if found['passed'] and found['sees_the_fault'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
