"""The Atari ST's pace against the player's screen: `python -B tools/atarist_display_rate_check.py [--native DIR] [--seconds N]`. No ROM, no window, no sound.

The windowed player (the adapter, the host kit, the session on the adapted Hatari) runs an authored 68000 program in place of the TOS. The program turns the background white and
starts a tone of the PSG in the same instant, a quarter of a second every second and a quarter, and sets the video to 50 or 60 Hz itself. The screen and the sound device are stand-ins
(tools/hostkit_screen_stand_in.c): a screen whose presents wait when the kit asks for vsync, a device that plays exactly 44,100 samples a second, and a made-up
clock, so that a run gives the same figures however busy the PC is.

Four runs. On a screen of 59.95 Hz: a program at 50 Hz; one at 60 Hz; one that starts at 50 Hz, goes to 60 Hz for a third of the run, then back. On a screen of 50 Hz: the program at 50 Hz. For each: the frames a second the game ran at, whether Sync to display
locked it, the sound waiting in the player's queue, and how long after the white picture its tone leaves that queue. The last two are figures of our own queue, not a latency: what
the screen and the sound device add on a real PC is not measured.

Before 1.15.7 the adapter read the machine's rate once, before its first frame, when Hatari is still at the 60 Hz of its reset: the 50 Hz program fails this check with that adapter
(`--native DIR` builds the player from another copy of native/).
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / 'tools'))

import atarist_hardware_check as hardware   # noqa: E402

WORK = ROOT / '.build' / 'atarist-display-rate-check'
STAND_IN = ROOT / 'tools' / 'hostkit_screen_stand_in.c'
WRAPPED = ('SDL_OpenAudioDevice', 'SDL_PauseAudioDevice', 'SDL_ClearQueuedAudio', 'SDL_GetQueuedAudioSize', 'SDL_QueueAudio',
           'SDL_RenderSetVSync', 'SDL_RenderPresent', 'SDL_GetPerformanceFrequency', 'SDL_GetPerformanceCounter', 'SDL_GetTicks64', 'SDL_GetTicks', 'SDL_Delay')
AUDIO_RATE = 44100
QUEUE_BOUND_MS = 150            # a frame, a device period and the kit's largest reserve (60 ms) are 92 ms; the block just queued adds 20
SETTLE = 1.0                    # seconds after a change of rate before the pace is judged
# Only SDL's own devices: a pad plugged into the PC is neither read nor lit by the run.
REAL_PADS_OFF = {name: '0' for name in ('SDL_JOYSTICK_HIDAPI', 'SDL_JOYSTICK_RAWINPUT', 'SDL_XINPUT_ENABLED', 'SDL_JOYSTICK_WGI', 'SDL_DIRECTINPUT_ENABLED')}
LIT, DARK = 100_000, 400_000    # turns of a 20-clock loop: 0.25 s and 1 s of the machine's time
FLASH_SECONDS = (LIT + DARK) * 20 / 8_021_247


def flash_program(parts: list[tuple[int, int]]) -> bytes:
    """`parts`: (50 or 60, how many flashes), one after the other, from the first again after the last."""
    def psg(register: int, value: int) -> str:
        return f'        move.b  #{register},$ff8800\n        move.b  #{value},$ff8802\n'
    source = hardware.PROLOGUE + '        move.w  #0,$ff8240\n' + psg(7, 0xFE) + psg(8, 0) + psg(9, 0) + psg(10, 0) + psg(0, 127) + psg(1, 0) + 'again:\n'
    for number, (hertz, flashes) in enumerate(parts):
        source += f'        move.b  #{2 if hertz == 50 else 0},$ff820a\n        move.w  #{flashes - 1},d3\nflash{number}:\n        bsr     flash\n        dbra    d3,flash{number}\n'
    source += ('        bra     again\nflash:  move.w  #$777,$ff8240\n' + psg(8, 15) + f'        move.l  #{LIT},d0\nlit:    subq.l  #1,d0\n        bne.s   lit\n'
               '        move.w  #0,$ff8240\n' + psg(8, 0) + f'        move.l  #{DARK},d0\ndark:   subq.l  #1,d0\n        bne.s   dark\n        rts\n')
    return hardware.assemble(source + hardware.TRAP)


def read_log(text: str) -> dict:
    """The stand-in's events, in seconds: blocks (time, samples waiting before, samples, onset), whites, vsync changes."""
    out = {'blocks': [], 'whites': [], 'vsync': []}
    for line in text.splitlines():
        kind, *values = line.split()
        numbers = [int(value) for value in values]
        time = numbers[0] / 1e6
        if kind == 'Q':
            out['blocks'].append((time, *numbers[1:]))
        elif kind == 'W':
            out['whites'].append(time)
        elif kind == 'V':
            out['vsync'].append((time, bool(numbers[1])))
    return out


def stretches(blocks: list) -> list[tuple[int, float, float]]:
    """(50 or 60, begin, end) of each stretch the machine ran at one rate, by the samples each of its frames made (882 or 735), of a second or more.
    The three frames of the reset are too short for one. The kit's resampler moves a block's length by 1 % at most, never from one rate to the other."""
    found: list[list] = []
    for time, _, samples, _ in blocks:
        hertz = 50 if samples > 808 else 60
        if found and found[-1][0] == hertz:
            found[-1][2] = time
        else:
            found.append([hertz, time, time])
    return [tuple(part) for part in found if part[2] - part[1] >= 1.0]


def measure(log: dict) -> dict:
    blocks = log['blocks']
    parts = []
    for hertz, begin, end in stretches(blocks):
        times = [block[0] for block in blocks if begin + SETTLE <= block[0] <= end]
        locked = [on for time, on in log['vsync'] if time <= end]
        parts.append({'machine_hz': hertz, 'seconds': round(end - begin, 1), 'frames_per_second': round((len(times) - 1) / (times[-1] - times[0]), 2) if len(times) > 1 else 0.0,
                      'locked': bool(locked and locked[-1])})
    waiting = [1000 * (block[1] + block[2]) / AUDIO_RATE for block in blocks]
    heard = [block[0] + (block[1] + block[3]) / AUDIO_RATE for block in blocks if block[3] >= 0]
    late = [1000 * (sound - picture) for sound, picture in zip(heard, log['whites'])]
    return {'parts': parts, 'seconds': round(blocks[-1][0] - blocks[0][0], 1) if blocks else 0.0, 'flashes': len(late),
            'queue_ms_largest': round(max(waiting, default=0.0)), 'queue_ms_last': round(waiting[-1]) if waiting else 0,
            'tone_after_white_ms_largest': round(max(late, default=0.0)), 'tone_after_white_ms_last': round(late[-1]) if late else 0}


def problems(name: str, screen: float, expected: list[int], result: dict) -> list[str]:
    """`screen`: its refresh in Hz; a game within 1 % of it is locked (the kit's Auto), any other runs free at its own rate."""
    found = []
    rates = [part['machine_hz'] for part in result['parts']]
    if rates != expected:
        found.append(f'{name}: the machine ran at {rates}, not at {expected}')
    for part in result['parts']:
        near = abs(part['machine_hz'] / screen - 1) <= 0.01
        wanted = screen if near else float(part['machine_hz'])
        if part['locked'] != near:
            found.append(f"{name}: at {part['machine_hz']} Hz the game is {'locked to' if part['locked'] else 'not locked to'} the {screen} Hz screen")
        if abs(part['frames_per_second'] / wanted - 1) > 0.02:
            found.append(f"{name}: {part['frames_per_second']} frames a second at {part['machine_hz']} Hz, {wanted} expected")
    if result['flashes'] < 3:
        found.append(f"{name}: only {result['flashes']} flashes seen and heard")
    for key, what in (('queue_ms_largest', 'of sound waited in the queue'), ('tone_after_white_ms_largest', 'between a white picture and its tone')):
        if result[key] > QUEUE_BOUND_MS:
            found.append(f'{name}: up to {result[key]} ms {what}, more than {QUEUE_BOUND_MS}')
    return found


def build_player(native: Path) -> Path:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import sdl_install
    from retrorecomp.platforms import build_executable, build_jobs, cmake_target_args
    tree, core = hardware.ensure_hatari()
    folder = WORK / 'player'
    folder.mkdir(parents=True, exist_ok=True)
    machine = (native / 'atarist_machine').as_posix()
    # The player's own project, with the stand-in added to its program: nothing in it knows of the check.
    (folder / 'CMakeLists.txt').write_text(f"""cmake_minimum_required(VERSION 3.20)
project(RetroAtariSTDisplayRate C)
add_subdirectory("{machine}" player)
target_sources(atarist_player PRIVATE "{STAND_IN.as_posix()}")
target_link_options(atarist_player PRIVATE {' '.join(f'-Wl,--wrap={name}' for name in WRAPPED)})
""", encoding='utf-8', newline='\n')
    cmake, generator = toolchain()
    run([cmake, '-S', folder, '-B', folder / 'build', '-G', generator, *cmake_target_args(), f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}',
         f'-DRR_HATARI_TREE={tree.as_posix()}', f'-DRR_HATARI_BUILD={core.as_posix()}', '-DCMAKE_BUILD_TYPE=Release'], log=folder / 'build.log')
    run([cmake, '--build', folder / 'build', '--parallel', build_jobs(), '--target', 'atarist_player'], log=folder / 'build.log', timeout=1800)
    return build_executable(folder / 'build' / 'player', 'RetroRecomp-AtariST')


def start(player: Path, name: str, screen: float, program: bytes, frames: int) -> tuple[subprocess.Popen, Path]:
    folder = WORK / 'runs' / name
    shutil.rmtree(folder, ignore_errors=True)
    folder.mkdir(parents=True)
    executable = Path(shutil.copy2(player, folder))         # its settings and its disk writes go beside it
    (folder / 'program.tos').write_bytes(program)
    (folder / 'blank.st').write_bytes(bytes(737280))
    (folder / 'script.txt').write_text(f'{frames} quit\n', encoding='ascii', newline='\n')
    environment = {key: value for key, value in os.environ.items() if not key.startswith(('RETRORECOMP_', 'SDL_'))}
    environment.update(REAL_PADS_OFF, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', RR_SCREEN_LOG=str(folder / 'events.txt'), RR_SCREEN_MILLIHERTZ=str(round(1000 * screen)),
                       RETRORECOMP_ST_TEST_SCRIPT=str(folder / 'script.txt'), RETRORECOMP_ST_TEST_LOG=str(folder / 'machine.txt'))
    with (folder / 'player.log').open('wb') as log:
        process = subprocess.Popen([str(executable), '--tos', str(folder / 'program.tos'), '--disk', str(folder / 'blank.st')], cwd=folder, env=environment, stdout=log, stderr=log)
    return process, folder


def main(arguments=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--native', type=Path, default=ROOT / 'native', help='the native/ folder the player is built from')
    parser.add_argument('--seconds', type=int, default=30, help='how long each program runs')
    options = parser.parse_args(arguments)
    third = max(2, round(options.seconds / 3 / FLASH_SECONDS))
    programs = {'50': (59.95, [(50, 1000)], [50], 50 * options.seconds), '60': (59.95, [(60, 1000)], [60], 60 * options.seconds),
                'switching': (59.95, [(50, third), (60, third), (50, 1000)], [50, 60, 50], round(options.seconds * (50 + 60 + 50) / 3)),
                '50-on-50': (50.0, [(50, 1000)], [50], 50 * options.seconds)}
    player = build_player(options.native.resolve())
    runs = {name: start(player, name, screen, flash_program(parts), frames) for name, (screen, parts, _, frames) in programs.items()}
    failed = []
    for name, (process, folder) in runs.items():
        try:
            code = process.wait(timeout=options.seconds * 3 + 60)
        except subprocess.TimeoutExpired:
            process.kill()
            code = 'too long'
        if code != 0:
            failed.append(f'{name}: the player stopped with {code} ({folder / "player.log"})')
            continue
        result = measure(read_log((folder / 'events.txt').read_text(encoding='ascii')))
        for part in result['parts']:
            print(f"{name:10} machine at {part['machine_hz']} Hz for {part['seconds']} s: {part['frames_per_second']} frames a second, {'locked to the screen' if part['locked'] else 'free'}")
        print(f"{name:10} sound waiting in our queue: {result['queue_ms_last']} ms at the end ({result['seconds']} s), {result['queue_ms_largest']} at most; a tone after its white picture: "
              f"{result['tone_after_white_ms_last']} ms at the last of {result['flashes']} flashes, {result['tone_after_white_ms_largest']} at most")
        failed += problems(name, programs[name][0], programs[name][2], result)
    for text in failed:
        print('PROBLEM', text)
    print('FAILED' if failed else 'OK')
    return 1 if failed else 0


if __name__ == '__main__':
    sys.exit(main())
