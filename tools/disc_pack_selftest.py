"""ROM-free check of the disc pack's C reader (native/disc_pack.c) against the discs it was written from.

The authored discs of tests/test_disc_pack.py are packed (retrorecomp/disc_pack.py), then read back by native/disc_pack_checks.c, built with the project's
toolchain: the track table, every sector from before the disc to after its lead-out, the pack inside the program itself, and the refusal of damaged
packs. The expected bytes come from the authored dumps, not from the pack.

    python tools/disc_pack_selftest.py

Nothing is written outside .build/disc-pack-selftest and a temporary folder."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tests'))

WORK = ROOT / '.build/disc-pack-selftest'


def build() -> Path:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args
    from retrorecomp.toolchain import suffix
    project = WORK / ('p' + suffix())
    project.mkdir(parents=True, exist_ok=True)
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(
        'cmake_minimum_required(VERSION 3.16)\nproject(disc_pack_checks C)\nset(CMAKE_C_STANDARD 11)\n'
        f'add_executable(disc_pack_checks "{native}/disc_pack_checks.c" "{native}/disc_pack.c")\n', encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', project, '-B', project / 'build', '-G', generator, *cmake_target_args()], log=project / 'build.log')
    run([cmake, '--build', project / 'build', '--config', 'Release'], log=project / 'build.log')
    return build_executable(project / 'build', 'disc_pack_checks')


def fnv(data: bytes) -> int:
    value = 0xcbf29ce484222325
    for byte in data:
        value = ((value ^ byte) * 0x100000001b3) & 0xffffffffffffffff
    return value


def expected(disc, shift: int) -> list[str]:
    """What the reader must print of a disc, from the disc's own reader and dump."""
    rows = []
    last = disc.leadout + shift
    for number in range(-152, last + 2):
        track, data = 0, b''
        for t in disc.tracks:
            start, pregap = t.start + shift, t.pregap if t.number > 1 else t.stored_pregap
            if start - pregap <= number < start + t.length:
                track = t.number
                if number >= start - t.stored_pregap:
                    unit = 2048 if t.mode == 'MODE1/2048' else 2352
                    data = t.source.read(t.offset + (number - start) * t.source.stride, unit)
        rows.append(f'{number} {track} {len(data)} {fnv(data) if data else 0:016x}')
    return rows


def main() -> int:
    import test_disc_pack as authored
    from retrorecomp import disc_pack
    exe = build()

    def read(target, program=exe):
        return subprocess.run([str(program), str(target)], capture_output=True, text=True)
    checks = 0
    with tempfile.TemporaryDirectory() as name:
        folder = Path(name)
        discs = [authored.mixed(folder), authored.ready(folder), authored.ready(folder, 150, 'lead'), authored.ready(folder, 400, 'long'), authored.cooked(folder)]
        try:
            path = folder / 'all é.pack'                      # the paths are UTF-8
            pack = disc_pack.write(discs, path)
            lines = []
            for number, (disc, (tracks, leadout)) in enumerate(zip(discs, pack.discs)):
                lines.append(f'disc {number} tracks {len(tracks)} leadout {leadout}')
                lines += [f'track {t.number} {t.kind} {t.sector_bytes} {t.index0} {t.stored} {t.start} {t.length}' for t in tracks]
                lines += expected(disc, disc_pack.shift_of(disc))
            # Windows gives the program its arguments in the code page: the accented name is opened through the executable's own pack below.
            plain = folder / 'all.pack'
            shutil.copyfile(path, plain)
            done = read(plain)
            assert done.returncode == 0 and done.stdout.splitlines() == lines, done.stdout[:2000] + done.stderr
            checks += len(lines)
            game = folder / ('jeu é' + exe.suffix)
            disc_pack.write(discs, game, exe)
            done = read('-', game)
            assert done.returncode == 0 and done.stdout.splitlines() == lines, 'the pack inside the program'
            checks += len(lines)
            assert read('-').stdout.startswith('refused: this file holds no disc')
            good = plain.read_bytes()
            damaged = folder / 'damaged.pack'
            for at in (-64, -32, -24, -16, -12, -1, -70):      # digest, size, table place and size, version, mark, the table itself
                data = bytearray(good)
                data[at] ^= 1
                damaged.write_bytes(data)
                done = read(damaged)
                assert done.returncode == 3 and done.stdout.startswith('refused: '), (at, done.returncode, done.stdout[:200])
                checks += 1
            for size in (0, 10, 63, 64, len(good) // 2):
                damaged.write_bytes(good[:size])
                assert read(damaged).returncode == 3, size
                checks += 1
            # A table that is valid for its digest but names sectors outside the pack.
            import hashlib
            import struct
            table_at = pack.size - struct.unpack('<I', good[-16:-12])[0]
            table = bytearray(good[table_at:pack.size])
            struct.pack_into('<i', table, 8 + 8 + 24, 400000)                       # the first track's length
            trailer = bytearray(good[-64:])
            trailer[:32] = hashlib.sha256(table).digest()
            damaged.write_bytes(good[:table_at] + table + trailer)
            assert 'outside the disc pack' in read(damaged).stdout
            checks += 1
        finally:
            for disc in discs:
                disc.close()
    print(f'PASS: {checks} checks of the disc pack reader')
    return 0


if __name__ == '__main__':
    sys.exit(main())
