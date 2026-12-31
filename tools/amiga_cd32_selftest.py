"""The whole conversion of an Amiga CD32 disc, or a CDTV one, without a ROM: an authored program in place of the console's, and an authored disc.

    python -B tools/amiga_cd32_selftest.py [--work FOLDER] [--machine cdtv] [--core chips]

The program changes the background colour, reads the pad's port and the mouse's, and plays a sample, in chip RAM. What is checked is the conversion's own: the native build and the
interpreted one agree on every frame, a CD32 program reads each of the seven buttons of both pads in the delivered game (one by one, as lowlevel.library does, and
red and blue as a joystick's two buttons), the window follows a display window open from line 0, the delivered file holds its disc, quick states and saves survive a fresh process, damaged ones are refused, a last session never goes over a newer save and brings back one that could not be written. It needs a
compiler and builds vAmiga's Core the first time (about ten minutes). Nothing is written outside `--work` and .build/cd32 (and .build/cdtv).
"""
import argparse
from contextlib import contextmanager
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
for place in (ROOT, ROOT / 'tools'):
    if str(place) not in sys.path:
        sys.path.insert(0, str(place))

from amiga_cd32_pad_selftest import CIAA_PRA, CUSTOM, RESULT, read_serial  # noqa: E402
from amiga_rollback_selftest import Program  # noqa: E402

PROGRAM_AT = 0x40000
PROGRAM = bytes.fromhex('5240'            # again: addq.w #1,d0
                        '33c000dff180'    #        move.w d0,COLOR00
                        '123900bfe001'    #        move.b CIAAPRA,d1
                        '33c100050000'    #        move.w d1,$50000
                        '33f900dff00a00050002'   # move.w JOY0DAT,$50002
                        '60e0')           #        bra again


# The bits of the script's pads (RR_AMIGA_JOY_*) in the order a CD32 pad sends its buttons.
BUTTONS = {'blue': 32, 'red': 16, 'yellow': 64, 'green': 128, 'forward': 256, 'reverse': 512, 'play': 1024}


def pad_program() -> bytes:
    """The CD32's: the same, and both pads read over and over (tools/amiga_cd32_pad_selftest.py)."""
    code = Program(PROGRAM_AT)
    code.lea_abs(CIAA_PRA, 0)
    code.lea_abs(CUSTOM, 1)
    loop = code.here
    code.w(0x5244, 0x33C4)                                  # addq.w #1,d4 ; move.w d4,COLOR00
    code.l(CUSTOM + 0x180)
    for port, at in ((2, 4), (1, 6)):
        read_serial(code, port)
        code.move_w_d_abs(1, RESULT + at)
    code.w(0x13D0)
    code.l(RESULT + 8)                                      # move.b (a0),RESULT+8: red, pin 6 of each port
    code.w(0x33E9, 0x0016)
    code.l(RESULT + 10)                                     # move.w POTGOR,RESULT+10: blue, pin 9 of each port
    code.bra_w(loop)
    return code.data()


def check_pads(game: Path, folder: Path) -> list[str]:
    """What the delivered game reads with each button held, then all, on each pad: the faults found."""
    from retrorecomp import amiga_cd32_conversion
    faults, holds = [], {**{name: {name} for name in BUTTONS}, 'none': set(), 'all': set(BUTTONS)}
    folder.mkdir(parents=True, exist_ok=True)
    for port, (red, blue) in {2: (7, 14), 1: (6, 10)}.items():
        for name, held in holds.items():
            bits, memory = sum(BUTTONS[button] for button in held), folder / 'memory.bin'
            script = folder / 'pads.txt'
            # The second pad is there from its first press: another button first.
            script.write_text(f'10 0 16\n20 {bits} 0\n' if port == 2 else f'10 0 16\n20 0 {bits}\n', encoding='ascii')
            done = amiga_cd32_conversion.spawn_game(game, folder, 60, '--script', script, '--memory', memory)
            if done.returncode:
                return [*faults, f'port {port}, {name}: {done.stderr.strip()}']
            data = memory.read_bytes()[8:]
            serial = int.from_bytes(data[RESULT + (4 if port == 2 else 6):][:2], 'big')
            read = {button for at, button in enumerate(BUTTONS) if not serial >> at & 1}
            plain = {button for button, high in (('red', data[RESULT + 8] >> red & 1),
                                                 ('blue', int.from_bytes(data[RESULT + 10:][:2], 'big') >> blue & 1)) if not high}
            if read != held or serial >> 7 != 1 or plain != held & {'red', 'blue'}:
                faults.append(f'port {port}, {name} held: {sorted(read)} read one by one ({serial:03x}), {sorted(plain)} as a joystick')
    return faults


def check_window(game: Path, folder: Path) -> list[str]:
    """The delivered game shows a display window open from line 0 whole: every line of the picture, a standard screen wide."""
    from retrorecomp import amiga_cd32_conversion
    folder.mkdir(parents=True, exist_ok=True)
    report = folder / 'window.json'
    done = amiga_cd32_conversion.spawn_game(game, folder, 60, '--report', report)
    if done.returncode:
        return ['window: ' + done.stderr.strip()]
    shown = json.loads(report.read_text(encoding='ascii'))['shown']
    return [] if shown == [80, 0, 640, 284] else [f'the window shows {shown} of the picture (left, top, width, lines), not all its lines']


@contextmanager
def held(path: Path):
    """The file as another program holds it: nobody else can read it."""
    if sys.platform != 'win32':
        path.chmod(0)
        try:
            yield
        finally:
            path.chmod(0o600)
        return
    import ctypes
    kernel = ctypes.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.restype = ctypes.c_void_p
    handle = kernel.CreateFileW(str(path), 0x80000000, 0, None, 3, 0, None)          # GENERIC_READ, shared with nobody, OPEN_EXISTING
    if handle in (None, ctypes.c_void_p(-1).value):
        raise OSError(ctypes.get_last_error(), 'cannot hold the save')
    try:
        yield
    finally:
        kernel.CloseHandle(ctypes.c_void_p(handle))


@contextmanager
def kept_from_writing(path: Path):
    """The file as another program reads it: the game reads it too, and cannot put another in its place."""
    if sys.platform == 'win32':
        with path.open('rb'):               # shared for reading and writing, not for a replacement
            yield
        return
    mode = path.parent.stat().st_mode
    path.parent.chmod(0o500)
    try:
        yield
    finally:
        path.parent.chmod(mode)


def fnv(data: bytes) -> int:
    value = 14695981039346656037
    for byte in data:
        value = (value ^ byte) * 1099511628211 % 2 ** 64
    return value


def check_last_session(game: Path, folder: Path, system: str, sha256: str, core: str) -> list[str]:
    """« Resume last session » never goes over a newer save: one written by the same disc's game on the other core, which leaves no trace beside the session,
    one written by a run that does not resume, and one that another program holds at a start. A save that could not be written at the close comes back with
    the session that holds it. The two cores keep their states in files of their own.
    The game runs as a player's, its window never shown and its sound never heard."""
    from retrorecomp.amiga_cd32_build import CONSOLES
    from retrorecomp.conversion_gates import cart_save_file
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    program = Path(shutil.copy2(game, folder / game.name))

    def start(frames: int, **more) -> subprocess.Popen:
        env = {key: value for key, value in os.environ.items() if not key.startswith(('RETRO_RECOMP', 'RETRORECOMP'))}
        env.update(SDL_VIDEODRIVER='offscreen', SDL_AUDIODRIVER='dummy', RETRORECOMP_HOST_RESUME_QUIT=str(frames), **more)
        return subprocess.Popen([str(program)], cwd=folder, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE,
                                creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)

    def played(frames: int) -> str:
        process = start(frames)
        try:
            return process.communicate(timeout=90)[1].decode('utf-8', 'replace')
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise

    row = re.search(r'last session: \[Resume\] (\S+) \w+ in ([^\r\n]+)', played(60))
    if not row:
        return ['last session: the row is not offered']
    settings = folder / row[2].strip()
    settings.write_text((settings.read_text('utf-8-sig') if settings.exists() else '') + f'\n[Resume]\n{row[1]}=1\n', 'utf-8')
    played(200)
    last = next(iter(folder.rglob('*.last')), None)
    if last is None:
        return ['last session: none was kept at the close']
    mine = '.rrstate.last' if core == 'vamiga' else '-rr-chips.rrstate.last'
    if not last.name.endswith(mine) or (core == 'vamiga' and last.name.endswith('-rr-chips' + mine)):
        return [f'last session: {last.name} is not the file of this core']
    faults = []
    save = folder / 'datas/saves' / (last.name.removesuffix(mine) + '.rrsram')
    save.parent.mkdir(parents=True, exist_ok=True)
    others = cart_save_file(CONSOLES[system].saves_magic, bytes(range(255, -1, -1)) * (CONSOLES[system].saves_bytes // 256), sha256)
    save.write_bytes(others)
    played(300)
    if save.read_bytes() != others:
        faults.append('last session: it went over the save of the other core')
    last = next(iter(folder.rglob('*.last')), None)
    if last is None:
        return [*faults, 'last session: none was kept after the save of the other core']
    # A run that does not resume (`play --headless`) leaves the mark of the save it found: it is ended once the mark is there.
    other, until = start(0, RETRORECOMP_NO_RESUME='1'), time.monotonic() + 20
    while time.monotonic() < until and other.poll() is None and not last.with_name(last.name + '.save').exists():
        time.sleep(0.1)
    other.kill()
    other.communicate()
    newer = cart_save_file(CONSOLES[system].saves_magic, bytes(range(256)) * (CONSOLES[system].saves_bytes // 256), sha256)
    save.write_bytes(newer)
    played(300)
    if save.read_bytes() != newer:
        faults.append('last session: it went over a save written since by a run that does not resume')
        save.write_bytes(newer)
    last.unlink(missing_ok=True)
    with held(save):
        played(200)
    if last.exists():
        faults.append('last session: one was kept by a run that could not read the save')
    played(300)
    if save.read_bytes() != newer:
        faults.append('last session: it went over a save that another program held')
    # The session has `newer` in it. The file is given an older save, the one its mark names: as after a close at which the file refused the newer one.
    last, mark = next(iter(folder.rglob('*.last')), None), next(iter(folder.rglob('*.last.save')), None)
    if last is None or mark is None:
        return [*faults, 'last session: none was kept once the save was free']
    save.write_bytes(others)
    older = 'RRSAVE2 %016x' % fnv(bytes(range(255, -1, -1)) * (CONSOLES[system].saves_bytes // 256))
    mark.write_text(older, 'ascii')
    with kept_from_writing(save):
        said = played(300)
    if save.read_bytes() != others or 'could not be written' not in said:
        faults.append('last session: the save that refuses to be written was not told')
    if not last.exists() or mark.read_text('ascii') != older:
        faults.append('last session: it does not go with the save its file holds')
    played(300)
    if save.read_bytes() != newer:
        faults.append('last session: the save that could not be written was lost')
    return faults


def console(size: int, program: bytes = PROGRAM) -> bytes:
    """The `size` bytes that end at $FFFFFF: the overlay off, the program copied to chip RAM, a sound started, the program."""
    def long(value: int, address: int) -> bytes:
        return struct.pack('>HII', 0x23FC, value, address)

    def word(value: int, address: int) -> bytes:
        return struct.pack('>HHI', 0x33FC, value, address)
    code = struct.pack('>HHIHHI', 0x13FC, 3, 0xBFE201, 0x13FC, 2, 0xBFE001)
    program = program.ljust(-(-len(program) // 4) * 4, b'\0')
    for at in range(0, len(program), 4):
        code += long(int.from_bytes(program[at:at + 4], 'big'), PROGRAM_AT + at)
    code += long(PROGRAM_AT, 0xDFF0A0) + word(12, 0xDFF0A4) + word(200, 0xDFF0A6) + word(64, 0xDFF0A8) + word(0x8201, 0xDFF096)
    # A display window from line 0 to past the last one, as Super Skidmarks leaves it.
    code += word(0x0091, 0xDFF08E) + word(0x70C1, 0xDFF090)
    code += struct.pack('>HI', 0x4EF9, PROGRAM_AT)
    return (struct.pack('>IIQ', 0x100000, 0x1000000 - size + 16, 0) + code).ljust(size, b'\0')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument('--work', type=Path)
    parser.add_argument('--machine', choices=('cd32', 'cdtv'), default='cd32')
    parser.add_argument('--core', choices=('vamiga', 'chips'), default='vamiga', help='whose chips the console has: vAmiga\'s, or RR-Chips (retrorecomp/amiga_cd32_chips.py)')
    args = parser.parse_args()
    from retrorecomp import amiga_cd32_chips, amiga_cd32_conversion, amiga_cd32_rom
    from tests.test_amiga_cd32_disc import user_sectors
    work = (args.work or ROOT / '.build' / f'amiga-{args.machine}-selftest{"" if args.core == "vamiga" else "-" + args.core}').resolve()
    convert = (amiga_cd32_conversion if args.core == 'vamiga' else amiga_cd32_chips).convert
    work.mkdir(parents=True, exist_ok=True)
    disc = work / 'Authored.iso'
    disc.write_bytes(b''.join(user_sectors(root=(b'CDTV.TM;1',)) if args.machine == 'cdtv' else user_sectors()).ljust(2048 * 400, b'\0'))
    size = 256 * 1024 if args.machine == 'cdtv' else 512 * 1024
    roms = amiga_cd32_rom.Roms(console(size, PROGRAM if args.machine == 'cdtv' else pad_program()), bytes(size))
    # Long enough for the walk to move before the quick state is taken.
    with mock.patch.object(amiga_cd32_rom, 'find', lambda paths, system: roms), mock.patch.object(amiga_cd32_conversion, 'PLAY_FRAMES', 3600):
        game = convert(disc, system=args.machine, output=work / 'report', use_cover=False, online_cover=False, frames=1500)
    report = json.loads((work / 'report/conversion-report.json').read_text(encoding='utf-8'))
    for row in report['final_checks']:
        print(f"{row['name']}: {row['native_entries']} native and {row['interpreted_opcodes']} interpreted instructions, {row['liveness']}")
        if row['interpreted_opcodes'] or not row['liveness']['audible_frames'] or row['liveness']['distinct_pictures'] < 100:
            print('The authored program did not run natively, seen and heard.', file=sys.stderr)
            return 1
    if (compared := report.get('vamiga_comparison')) and not compared['same']:
        print(f'RR-Chips and vAmiga do not agree: {compared["routes"]}', file=sys.stderr)
        return 1
    if faults := check_window(Path(game), work / 'window'):
        print('\n'.join(faults), file=sys.stderr)
        return 1
    from retrorecomp import amiga_cd32
    if faults := check_last_session(Path(game), work / 'last', args.machine, amiga_cd32.read_input(disc, args.machine).sha256, args.core):
        print('\n'.join(faults), file=sys.stderr)
        return 1
    print('A last session never goes over a newer save, and brings back one that could not be written.')
    if args.machine == 'cd32':
        faults = check_pads(Path(game), work / 'pads')
        print('\n'.join(faults) or 'The seven buttons of both pads are read, one by one and as a joystick.')
        if faults:
            return 1
    print(f'{game}: every check passed.')
    return 0


if __name__ == '__main__':
    sys.exit(main())
