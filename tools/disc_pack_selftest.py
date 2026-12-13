"""ROM-free check of the disc pack's C reader (native/disc_pack.c) against the discs it was written from.

The authored discs of tests/test_disc_pack.py are packed (retrorecomp/disc_pack.py), then read back by native/disc_pack_checks.c, built with the project's
toolchain: the track table, every sector from before the disc to after its lead-out, the pack inside the program itself, and the refusal of damaged
packs. The expected bytes come from the authored dumps, not from the pack.

    python tools/disc_pack_selftest.py

Nothing is written outside .build/disc-pack-selftest and a temporary folder."""
import hashlib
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
    from retrorecomp import disc_pack
    disc_pack.stage_decoder(project)
    native = (ROOT / 'native').as_posix()
    (project / 'CMakeLists.txt').write_text(
        'cmake_minimum_required(VERSION 3.16)\nproject(disc_pack_checks C)\nset(CMAKE_C_STANDARD 11)\n'
        f'add_executable(disc_pack_checks "{native}/disc_pack_checks.c" "{native}/disc_pack.c" "{native}/disc_pack_sector.c" "{native}/disc_pack_sound.c" zstddeclib.c)\n'
        'target_include_directories(disc_pack_checks PRIVATE "${CMAKE_CURRENT_SOURCE_DIR}")\n', encoding='utf-8', newline='\n')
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
        discs = [authored.mixed(folder), authored.ready(folder), authored.ready(folder, 150, 'lead'), authored.ready(folder, 400, 'long'), authored.cooked(folder), authored.noise(folder), authored.mode1(folder)]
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
            assert read('-').stdout.startswith('refused: this file holds no disc, or it was cut short')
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
            # Version 2: the same lines from the compressed pack, alone and inside the program.
            small = folder / 'small.pack'
            packed = disc_pack.write_for_game(discs, small)
            assert {codec for codec, _, _ in packed.blocks} == {disc_pack.STORED, disc_pack.ZSTD, disc_pack.FLAC, disc_pack.DATA}, 'every codec'
            assert packed.version == disc_pack.COMPRESSED and packed.discs == pack.discs, 'this Python does not compress'
            # A frame of CD audio is the same from every system: an authored block of integers (two saw waves and a generator's noise) against its pinned hash.
            from retrorecomp.disc_encoder import Encoder
            seed, block = 1, bytearray()
            for n in range(8 * 2352 // 4):
                seed = (seed * 1103515245 + 12345) & 0x7fffffff
                for value in ((n * 97 % 20000) - 10000 + (seed >> 20), (n * 331 % 14000) - 7000 - (seed >> 21)):
                    block += (value & 0xffff).to_bytes(2, 'little')
            with Encoder(1) as encoder:
                frame = encoder.sound(bytes(block))
            assert hashlib.sha256(frame).hexdigest() == '54bd6afb7d709e640f4b409e21c8b701a53b667edba296bb4cedcae00397808e', (len(frame), hashlib.sha256(frame).hexdigest())
            checks += 1
            # The converter's take-back helper (disc_unpack): the sectors of a game's one disc, track by track, as the dump holds them.
            from retrorecomp import disc_unpack
            one = folder / 'one.pack'
            disc_pack.write_for_game(discs[:1], one)
            alone = folder / ('seul é' + exe.suffix)
            disc_pack.attach(exe, one, alone)
            taken = folder / 'taken'
            taken.mkdir()
            disc_unpack.unpack(alone, taken)
            for number, track in enumerate(discs[0].tracks, 1):
                unit = 2048 if track.mode == 'MODE1/2048' else 2352
                held = b''.join(track.source.read(track.offset + sector * track.source.stride, unit) for sector in range(-track.stored_pregap, track.length))
                assert (taken / f'{number}.bin').read_bytes() == held, ('take-back', number)
                checks += 1
            disc_pack.attach(exe, small, game)
            for done in (read(small), read('-', game)):
                assert done.returncode == 0 and done.stdout.splitlines() == lines, 'version 2: ' + done.stdout[-400:]
                checks += len(lines)
            # One byte changed in each block: its sectors are refused, every other one reads, and the reader says why.
            tiny, start = small.read_bytes(), 0
            for number, (_, held, _) in enumerate(packed.blocks):
                data = bytearray(tiny)
                data[start + held // 2] ^= 0x10
                start += held
                damaged.write_bytes(data)
                done = read(damaged)
                rows = done.stdout.splitlines()
                wrong = [(a, b) for a, b in zip(rows, lines) if a != b]
                assert done.returncode == 0 and rows[-1] == 'fault: the disc in this file is damaged' and len(rows) == len(lines) + 1, (number, rows[-1:])
                assert 1 <= len(wrong) <= disc_pack.BLOCK_SECTORS and all(a.split()[2:] == ['-1', '0' * 16] for a, _ in wrong), (number, wrong[:2])
                checks += 1
            for at in (-70, -64 - 8 * len(packed.blocks) - 4, -12):                  # the index, its head, the version
                data = bytearray(tiny)
                data[at] ^= 1
                damaged.write_bytes(data)
                assert read(damaged).returncode == 3, at
                checks += 1
            for size in (0, 63, len(tiny) // 2, len(tiny) - 1):
                damaged.write_bytes(tiny[:size])
                assert read(damaged).returncode == 3, size
                checks += 1
            # The blocks cut short, with the end of the pack put back: the index does not add up.
            damaged.write_bytes(tiny[100:])
            assert read(damaged).returncode == 3
            checks += 1
            # A table that is valid for its digest but names sectors outside the pack.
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
