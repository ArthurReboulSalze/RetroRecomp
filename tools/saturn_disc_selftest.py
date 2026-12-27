"""ROM-free check of the disc a Sega Saturn game holds (native/saturn_machine/saturn_disc.c) against the engine's own disc reader.

The check program holds an authored disc after itself, as a game does, and opens the working copy the engine's build uses (saturn_build.write_disc) with
the pinned engine's reader: the same tracks, the same bytes for every sector, the same entries for every directory and the same refusals. A program with
no disc, and one whose disc is damaged, must say so.

    python tools/saturn_disc_selftest.py [a disc of yours ...]     more discs, read in place and never changed

It needs the engine's checkout (saturn_engine.fetch). Nothing is written outside .build/saturn-disc-selftest and a temporary folder."""
from pathlib import Path
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

WORK = ROOT / '.build/saturn-disc-selftest'


def build() -> Path:
    from retrorecomp import disc_pack, saturn_engine
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    from retrorecomp.toolchain import suffix
    project = WORK / ('p' + suffix())
    project.mkdir(parents=True, exist_ok=True)
    engine = saturn_engine.stage(WORK / 'engine').as_posix()
    disc_pack.stage_decoder(project)
    native = (ROOT / 'native').as_posix()
    cached = f'{engine}/external/shared-cores/recomp-image-core'
    (project / 'CMakeLists.txt').write_text('\n'.join((
        'cmake_minimum_required(VERSION 3.20)', 'project(saturn_disc_checks C CXX)', 'set(CMAKE_C_STANDARD 11)', 'set(CMAKE_CXX_STANDARD 17)',
        'find_package(SDL2 CONFIG REQUIRED)', disc_pack.DECODER_CMAKE,
        f'add_executable(saturn_disc_checks "{native}/saturn_machine/saturn_disc_checks.c" "{native}/saturn_machine/saturn_disc.c" "{native}/disc_pack.c"',
        f'  "{native}/disc_pack_sector.c" "{native}/disc_pack_sound.c" zstddeclib.c "{engine}/engine/disc.cpp" "{cached}/src/cached_cue.cpp")',
        f'target_include_directories(saturn_disc_checks PRIVATE "${{CMAKE_CURRENT_SOURCE_DIR}}" "{native}" "{native}/saturn_machine" "{engine}/include" "{cached}/include"',
        f'  "{engine}/external/sh2-recomp-core/include" "{engine}/external/m68k-recomp-core/runtime")',
        'target_compile_definitions(saturn_disc_checks PRIVATE SATURNLLR_DIRECT_DISC SDL_MAIN_HANDLED)',
        'target_link_libraries(saturn_disc_checks PRIVATE SDL2::SDL2-static)', '')), encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={Path(sdl_install()).as_posix()}',
         '-DCMAKE_BUILD_TYPE=Release'], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release'], log=project / 'build.log')
    return build_executable(project / 'build', 'saturn_disc_checks')


def check(exe: Path, disc_path: Path, folder: Path) -> str:
    from retrorecomp import disc_pack, saturn_build, saturn_disc
    folder.mkdir()
    cue = saturn_build.write_disc(disc_path, folder, 'selftest')
    disc = saturn_disc.open_disc(disc_path)
    try:
        disc_pack.write_for_game([disc], folder / 'disc.pack', lambda text: None)
    finally:
        disc.close()
    game = folder / f'game{exe.suffix}'
    disc_pack.attach(exe, folder / 'disc.pack', game)
    done = subprocess.run([str(game), str(cue)], capture_output=True, text=True)
    if done.returncode or not done.stdout.startswith('same: '):
        raise SystemExit(f'{disc_path.name}: {done.stdout}{done.stderr} (exit {done.returncode})')
    return done.stdout.strip()


def big_directory(authored, folder: Path) -> Path:
    """A disc whose root holds a folder of 300 files, more than one window of the drive's directory reader, and a pregap the dump leaves out."""
    sectors = authored.user_sectors(authored.header()) + [bytes(2048)] * 60
    record, size = authored._record, 8 * 2048
    sectors[16] = sectors[16][:128] + b'\0\x08\x08\0' + sectors[16][132:]        # blocks of 2,048 bytes, said both ways round
    pages, page = [], record(b'\0', 60, size, folder=True) + record(b'\1', 18, 2048, folder=True)
    for number in range(300):
        entry = record(b'FILE%04d.BIN;1' % number, 30, 100 + number)
        if number % 3 == 0:                       # the CD-ROM XA system use field: attributes and file number
            entry = bytes([len(entry) + 14]) + entry[1:] + b'\0\0\0\0' + (0x8d00 | number % 256).to_bytes(2, 'big') + b'XA' + bytes([number % 7]) + bytes(5)
        if len(page) + len(entry) > 2048:
            pages.append(page.ljust(2048, b'\0'))
            page = b''
        page += entry
    pages.append(page.ljust(2048, b'\0'))
    assert len(pages) <= 8, len(pages)
    sectors[60:60 + 8] = pages + [bytes(2048)] * (8 - len(pages))
    sectors[18] = (record(b'\0', 18, 2048, folder=True) + record(b'\1', 18, 2048, folder=True) + record(b'0BOOT.BIN;1', 24, 1500)
                   + record(b'MANY', 60, size, folder=True)).ljust(2048, b'\0')
    (folder / 'many.bin').write_bytes(b''.join(authored.raw_sector(n, s) for n, s in enumerate(sectors)))
    (folder / 'many2.bin').write_bytes((bytes(range(256)) * 184)[:2352 * 20])
    cue = folder / 'many.cue'
    cue.write_text('FILE "many.bin" BINARY\n  TRACK 01 MODE1/2352\n    INDEX 01 00:00:00\nFILE "many2.bin" BINARY\n  TRACK 02 AUDIO\n    PREGAP 00:02:00\n'
                   '    INDEX 01 00:00:00\n', encoding='ascii')
    return cue


def main() -> int:
    import test_saturn_disc as authored
    exe = build()
    with tempfile.TemporaryDirectory(dir=WORK) as name:
        folder = Path(name)
        plain = subprocess.run([str(exe), 'none.cue'], capture_output=True, text=True)
        assert plain.returncode == 2 and 'holds no disc' in plain.stdout, plain.stdout
        for layout in ('single', 'split'):
            print(layout, check(exe, authored.write_disc(folder, layout, authored.header(), layout), folder / f'work-{layout}'))
        many = check(exe, big_directory(authored, folder), folder / 'work-many')
        print('many', many)
        assert ' 499 entries' in many, many          # both windows of the 300 files, and each again from its middle
        game = folder / 'work-many' / f'game{exe.suffix}'
        data = bytearray(game.read_bytes())
        data[exe.stat().st_size + 40] ^= 1                    # a byte of the disc's first block
        damaged = folder / f'damaged{exe.suffix}'
        damaged.write_bytes(data)
        done = subprocess.run([str(damaged), str(folder / 'work-many/disc/disc.cue')], capture_output=True, text=True)
        assert done.returncode == 1 and done.stdout.startswith('different: a sector only one reader has'), done.stdout
        print('damaged: seen')
        for number, given in enumerate(sys.argv[1:]):
            work = folder / f'given-{number}'
            print(Path(given).name, check(exe, Path(given), work), flush=True)
            for path in sorted(work.rglob('*'), reverse=True):
                path.unlink() if path.is_file() else path.rmdir()
    print('Sega Saturn: the disc a game holds reads as the engine reads it.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
