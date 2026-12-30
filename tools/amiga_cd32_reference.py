"""Start the Amiga CD32 or the CDTV (`--machine cdtv`) without a window, from the player's own two ROMs, and take pictures of it.

    python -B tools/amiga_cd32_reference.py --roms FOLDER [--disc IMAGE] [--frames 600] [--shot 600] [--ntsc] [--nvram FILE] [--out FOLDER]
    python -B tools/amiga_cd32_reference.py --build-only

Builds native/amiga_cd32 (vAmiga with Akiko plugged in: retrorecomp/amiga_cd32_vamiga.py) and runs `cd32_reference` with the Kickstart 3.1
(40.60) and the extended ROM found among `--roms` (files or folders: retrorecomp/amiga_cd32_rom.py). `--disc` is the
player's CHD, CUE or ISO, packed as a game would hold it (retrorecomp/disc_pack.py); with none in the drive the console shows its animation.
The ROMs and the disc are read, given to the run in a temporary folder and deleted with it. A developer's tool, never part of a conversion.
"""
import argparse
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def build(work: Path, vamiga: Path | None = None, machine: str = 'cd32', core: str = 'vamiga') -> Path:
    """`core`: the chips, vAmiga's or RR-Chips (RR_CD_CORE)."""
    from retrorecomp import amiga_cd32_vamiga, amiga_vamiga, disc_pack
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args
    work.mkdir(parents=True, exist_ok=True)
    adapted = amiga_cd32_vamiga.adapt(vamiga or amiga_vamiga.source(), work / 'vamiga')
    decoder = work / 'decoder'
    decoder.mkdir(exist_ok=True)
    disc_pack.stage_decoder(decoder)
    name = '-'.join(('build', *([machine] if machine != 'cd32' else []), *([core] if core != 'vamiga' else [])))
    folder, log = work / name, work / f'{name}.log'
    cmake, generator = toolchain()
    run([cmake, '-S', ROOT / 'native' / 'amiga_cd32', '-B', folder, '-G', generator, *cmake_target_args(), '-DCMAKE_BUILD_TYPE=Release', f'-DRR_CD_MACHINE={machine}',
         f'-DRR_CD_CORE={core}', f'-DRR_VAMIGA_CORE={adapted.as_posix()}', f'-DRR_DISC_DECODER={decoder.as_posix()}'], log=log, cwd=work)
    run([cmake, '--build', folder, '--parallel', build_jobs(), '--target', 'cd32_reference'], log=log, timeout=7200, cwd=work)
    return build_executable(folder, 'cd32_reference')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--machine', choices=('cd32', 'cdtv'), default='cd32')
    parser.add_argument('--roms', type=Path, nargs='+', default=[])
    parser.add_argument('--disc', type=Path, help='a CHD, CUE or ISO of a disc of this machine')
    parser.add_argument('--frames', type=int, default=600)
    parser.add_argument('--shot', type=int, action='append', default=[], help='a frame to keep as a picture')
    parser.add_argument('--ntsc', action='store_true')
    parser.add_argument('--nvram', type=Path, help='the memory of the saves, made when missing')
    parser.add_argument('--out', type=Path, default=ROOT / '.build' / 'amiga-cd32' / 'pictures')
    parser.add_argument('--work', type=Path, default=ROOT / '.build' / 'amiga-cd32')
    parser.add_argument('--vamiga', type=Path, help='the pinned vAmiga checkout (default: the workspace .deps)')
    parser.add_argument('--build-only', action='store_true')
    args = parser.parse_args()
    from retrorecomp import amiga_cd32_disc, amiga_cd32_rom, disc_pack
    if not args.build_only:
        try:
            roms = amiga_cd32_rom.find(args.roms, args.machine)
        except amiga_cd32_rom.RomsMissing as missing:
            print(missing, file=sys.stderr)
            return 1
    program = build(args.work.resolve(), args.vamiga, args.machine)
    if args.build_only:
        print(program)
        return 0
    args.out.mkdir(parents=True, exist_ok=True)
    flags = subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0
    with tempfile.TemporaryDirectory() as folder:
        for name in ('kickstart', 'extended'):
            (Path(folder) / name).write_bytes(getattr(roms, name))
        command = [program, '--kickstart', Path(folder) / 'kickstart', '--extended', Path(folder) / 'extended', '--frames', args.frames, '--trace']
        for frame in args.shot or [args.frames]:
            command += ['--shot', frame, args.out / f'{args.machine}-{frame:05}.ppm']
        if args.disc:
            disc = amiga_cd32_disc.open_disc(args.disc)
            try:
                disc_pack.write([disc], Path(folder) / 'disc.pack')
            finally:
                disc.close()
            command += ['--disc', Path(folder) / 'disc.pack']
        command += ['--ntsc'] if args.ntsc else []
        command += ['--nvram', args.nvram] if args.nvram else []
        return subprocess.run([str(word) for word in command], creationflags=flags).returncode


if __name__ == '__main__':
    sys.exit(main())
