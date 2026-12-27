"""Convert several Amiga CD32 or CDTV discs in one go, without the window, for a developer (docs/AMIGA_CD32.md, docs/AMIGA_CDTV.md).

    python -B tools/amiga_cd32_convert.py --roms FOLDER --out FOLDER IMAGE [IMAGE ...] [--frames 3000] [--level standard] [--ntsc] [--covers] [--machine cdtv]

IMAGE is the player's CHD, CUE or ISO; `--roms` a folder, or a file, with the player's Kickstart 3.1 (40.60) and extended ROM (40.60), or the CDTV's
Kickstart 1.3 and extended ROM 1.0. Each game goes to
`--out`, its report beside it in `reports/`. The game holds the player's own ROMs and disc: it is theirs alone, never to be given to anybody. One disc that
does not convert stops nothing: the reasons are said at the end, and the exit code is 1.
"""
import argparse
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('images', type=Path, nargs='+')
    parser.add_argument('--machine', choices=('cd32', 'cdtv'), default='cd32')
    parser.add_argument('--roms', type=Path, required=True)
    parser.add_argument('--out', type=Path, required=True)
    parser.add_argument('--frames', type=int, default=3000)
    parser.add_argument('--level', default='standard', help='scan level: quick, standard, extended or thorough')
    parser.add_argument('--ntsc', action='store_true')
    parser.add_argument('--covers', action='store_true', help='look for a cover to draw the icon with')
    args = parser.parse_args()
    from retrorecomp.amiga_cd32_conversion import convert
    from retrorecomp.core import ConversionError, executable_name
    args.out.mkdir(parents=True, exist_ok=True)
    failed = []
    for image in args.images:
        name = executable_name(image.stem)
        try:
            built = convert(image, system=args.machine, title=image.stem, output=args.out / 'reports' / image.stem, frames=args.frames, scan_level=args.level,
                            standard_override='ntsc' if args.ntsc else 'pal', amiga_kickstart=args.roms, use_cover=args.covers, online_cover=args.covers)
        except (ConversionError, OSError, ValueError) as error:
            failed.append(f'{image.name}: {error}')
            print(failed[-1], file=sys.stderr, flush=True)
            continue
        target = args.out / name
        shutil.copy2(built, target.with_name(name + '.partial'))
        os.replace(target.with_name(name + '.partial'), target)
        print(f'{target} ({target.stat().st_size / 1e6:.0f} MB)', flush=True)
    for line in failed:
        print('Not converted: ' + line, file=sys.stderr)
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
