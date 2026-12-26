"""The discs of a game on PSXRecomp, read out of the game's own file: no ROM, no engine, no window.

    python -B tools/psxr_pack_selftest.py [--output DIR]

An authored disc of three files and an authored EBOOT of two discs are packed after a program as a conversion packs them (psx_pack.write_embedded).
A check compiled with the game's own reader (native/psxr_machine/psxr_pack.cpp) must read of each image what the image holds as a file, and must refuse a game whose file is cut short.
What an earlier file of the game left in that folder and this one no longer has (the record of a protection, .sbi) must go, and nothing else."""
from __future__ import annotations

import argparse
import random
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))


LEFT, KEPT = ('disc1.sbi', 'disc9-1.bin', 'disc9.cue'), ('bios.bin', 'disc.txt', 'disc1 - mine.sbi', 'other.sbi')          # an earlier file's; not a name of ours


def ready() -> str | None:
    """Why the check cannot run here, or None."""
    from retrorecomp import psxr_engine
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    return None if (psxr_engine.cache() / 'zlib' / 'lib' / 'libz.a').is_file() else 'the zlib of this core is not built (a first conversion builds it)'


def build(out: Path) -> Path:
    from retrorecomp import psxr_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    machine, zlib = ROOT / 'native' / 'psxr_machine', psxr_engine.cache() / 'zlib'
    (out / 'CMakeLists.txt').write_text('\n'.join((
        'cmake_minimum_required(VERSION 3.24)', 'project(PsxrPack CXX)', 'set(CMAKE_CXX_STANDARD 17)',
        f'add_compile_options(-Wall -Wextra "SHELL:-include \\"{(machine / "psxr_pack.hpp").as_posix()}\\"")',
        f'add_executable(check "{(ROOT / "tools/psxr_pack/check.cpp").as_posix()}" "{(machine / "psxr_pack.cpp").as_posix()}")',
        f'target_include_directories(check PRIVATE "{machine.as_posix()}" "{(zlib / "include").as_posix()}")',
        f'target_link_libraries(check PRIVATE "{(zlib / "lib" / "libz.a").as_posix()}")', '')), encoding='utf-8')
    cmake, generator = toolchain()
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release'], log=out / 'build.log')
    run([cmake, '--build', out / 'build', '--config', 'Release'], log=out / 'build.log')
    return build_executable(out / 'build', 'check')


def authored(folder: Path) -> list[Path]:
    """A sheet of a data track and two audio tracks, each in its file, and an EBOOT of two discs."""
    import importlib
    sys.path.insert(0, str(ROOT / 'tests'))
    try:
        case = importlib.import_module('test_psx_disc').DiscReaders('test_pbp_single_and_multi_disc')
    finally:
        sys.path.pop(0)
    case.setUp()
    try:
        made = [folder / 'three.cue', folder / 'two.pbp']
        made[1].write_bytes(case.pbp_image(2))
        data = case.raw
    finally:
        case.tearDown()
    noise = random.Random(1)
    lines = []
    for number, held in enumerate((data, noise.randbytes(17 * 2352), noise.randbytes(16 * 2352)), start=1):        # 16 sectors: a block of the reader's, to the byte
        (folder / f'{number}.bin').write_bytes(held)
        lines += [f'FILE "{number}.bin" BINARY', f'  TRACK {number:02d} {"MODE2/2352" if number == 1 else "AUDIO"}', '    INDEX 01 00:00:00']
    made[0].write_text('\n'.join(lines) + '\n', encoding='ascii')
    return made


def check(out: Path) -> dict:
    """By disc file, what the check says of each image; `cut`: what it says of a game cut short."""
    from retrorecomp import psx_pack, psxr_conversion
    program, answer = build(out), {}
    def said(game, images):
        return subprocess.run([str(program), str(game), str(out / 'names'), str(images)], capture_output=True, text=True, timeout=120).stdout.split('\n')[:-1]
    for disc in authored(out):
        images = out / f'{disc.stem}-images'
        psxr_conversion.write_discs(disc, images)
        shutil.rmtree(out / 'names', ignore_errors=True)
        (out / 'names').mkdir()
        for left in LEFT + KEPT:
            (out / 'names' / left).write_bytes(b'left')
        game = psx_pack.write_embedded(disc, program, out / f'{disc.stem}-game')
        answer[disc.name] = sorted(said(game, images))
        answer[disc.name + ' names'] = sorted(path.name for path in (out / 'names').iterdir())
    whole = game.read_bytes()
    game.write_bytes(whole[:-1])
    return {**answer, 'cut': said(game, images)}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/psxr-pack-selftest')
    out = parser.parse_args().output.resolve()
    reason = ready()
    if reason:
        print(f'SKIP: {reason}')
        return 0
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    answer = check(out)
    print('\n'.join(f'{name}: {said}' for name, said in answer.items()))
    names = [name for key, held in answer.items() if key.endswith(' names') for name in held]
    read = [line for key, held in answer.items() if key in ('three.cue', 'two.pbp') for line in held]
    return 0 if answer['cut'] == ['refused'] and len(read) == 5 and not set(LEFT) & set(names) and all(names.count(name) == 2 for name in KEPT) and not any('OTHER' in line for said in answer.values() for line in said) else 1


if __name__ == '__main__':
    raise SystemExit(main())
