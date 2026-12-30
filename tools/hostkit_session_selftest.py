"""The host kit's multiplayer session through its real loop, ROM-free (native/hostkit/hostkit_session.h).

    python -B tools/hostkit_session_selftest.py [--output DIR]

The kit's shell is compiled as an export compiles it, around the fake machine of tools/hostkit_session/fake.c (its state folds
the four ports' words of every frame), and driven through two anonymous pipes by a scripted worker written here, which folds the
same words in Python and compares digests. Scenarios: alone (no session: the game plays as before, F8 still saves); delay
(four ports, players 3 and 4 included); rollback (snapshots, loads, silent frames, then the live frame); a guest (no side
effects); pause for everyone; an option the machine cannot honour; the pipe lost; the converter
gone, so that nobody reads either (SIGPIPE on Linux); the restart (alone at once as before; in a
session the host's Shift+F1 is a request in its LOCAL and the machine restarts only on the worker's RUN, live or silent; a
guest's is refused); the match's state (the host's F8 / F9: requests in its LOCALs, saved and loaded only on the worker's
RUN, again after a correction; a guest's refused; a load with nothing saved ends the session). Runs under SDL's
dummy video and audio drivers (no window, no sound device). Needs the C toolchain and the pinned static SDL2 of `.deps`;
nothing is written outside DIR (default .build/hostkit-session-selftest). About 35 s on a quiet PC (build included, the ending
message short: ENDING_MS); 490 s with every core at 100 % before that (20 Nov 2026).
"""
from __future__ import annotations

import argparse
import os
from pathlib import Path
import queue
import re
import struct
import subprocess
import sys
import threading
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

# hostkit_session.h, read as the specification of the wire
HEADER = (ROOT / 'native/hostkit/hostkit_session.h').read_text(encoding='utf-8')
CONSTANTS = {name: int(value) for name, value in re.findall(r'\b(RRHK_\w+) = (\d+)', HEADER)}
ABI = int(re.search(r'#define RRHK_SESSION_ABI (\d+)', HEADER).group(1))
ENV = re.search(r'#define RRHK_SESSION_ENV "(\w+)"', HEADER).group(1)
M = (1 << 64) - 1
# Every wait for a message or for the game to close is a hang bound, not a speed: the games are paced at 60 Hz and, with every
# core busy with conversions, a paced run starves for CPU and stretches several times over (the capabilities self-test went
# from 22 s to 70 s, 20 Nov 2026). Silences (Game.quiet) stay short: a load can only make them pass more easily.
WAIT_SECONDS = 120
# The whole run (build and 29 scenarios, one game start each, a frame-by-frame exchange through the pipes): 490 s with every
# core at 100 % (20 Nov 2026), so 600 s was too near; a hang bound, not a speed.
HANG_SECONDS = 1200
# A player reads why the match ended for 3.5 s before the game closes (rrhk_session.inc). The fake is built with a short one:
# every scenario ends a game, and waiting the full message out each time was most of this check's time (250 s of 270).
ENDING_MS = 200


def ready() -> str | None:
    """Why the check cannot run here (no compiler, no SDL build), or None."""
    try:
        from retrorecomp.core import toolchain
        toolchain()
    except Exception as error:      # no compiler in this installation
        return f'no C toolchain: {error}'
    from retrorecomp.platforms import sdl_install_current
    if not sdl_install_current():
        return 'the pinned static SDL2 is not built (.deps/SDL)'
    return None


def cmake_text() -> str:
    from retrorecomp import hostkit
    native = (ROOT / 'native').as_posix()
    shell = ' '.join(f'"{native}/hostkit/{name}"' for name in hostkit.SHELL)
    return '\n'.join([
        'cmake_minimum_required(VERSION 3.21)', 'project(HostkitSession C)', 'set(CMAKE_C_STANDARD 11)',
        'set(CMAKE_MSVC_RUNTIME_LIBRARY "MultiThreaded$<$<CONFIG:Debug>:Debug>")',
        'find_package(SDL2 CONFIG REQUIRED)',
        f'add_executable(session_fake "{(ROOT / "tools/hostkit_session/fake.c").as_posix()}" {shell} '
        f'"{native}/platform_io.c" "{native}/retro_menu.c")',
        f'target_include_directories(session_fake PRIVATE "{native}")',
        f'target_compile_definitions(session_fake PRIVATE _CRT_SECURE_NO_WARNINGS RRHK_SESSION_ENDING_MS={ENDING_MS})',
        'target_link_libraries(session_fake PRIVATE SDL2::SDL2-static)',
        'if(NOT MSVC)\n  target_link_libraries(session_fake PRIVATE m)\nendif()']) + '\n'


def build(out: Path) -> Path:
    from retrorecomp.core import run, toolchain
    from retrorecomp.platforms import build_executable, cmake_target_args, sdl_install
    out.mkdir(parents=True, exist_ok=True)
    (out / 'CMakeLists.txt').write_text(cmake_text(), encoding='utf-8')
    cmake, generator = toolchain()
    log = out / 'build.log'
    run([cmake, '-S', out, '-B', out / 'build', '-G', generator, *cmake_target_args(),
         f'-DCMAKE_PREFIX_PATH={sdl_install().as_posix()}'], log=log)
    run([cmake, '--build', out / 'build', '--config', 'Release', '--parallel', '4'], log=log)
    return build_executable(out / 'build', 'session_fake')


# ---- the fake machine's fold, as fake.c computes it ----

def mix(x: int) -> int:
    x = (x + 0x9e3779b97f4a7c15) & M
    x = ((x ^ (x >> 30)) * 0xbf58476d1ce4e5b9) & M
    x = ((x ^ (x >> 27)) * 0x94d049bb133111eb) & M
    return x ^ (x >> 31)


def clean(word: int) -> int:
    """The word as the game's session keeps it (rrhk_session.inc clean_word): the fake's eight action bits only, and
    opposite directions held together cancel (Up 8 / Down 4, Left 2 / Right 1)."""
    word &= 0xFF
    if word & 3 == 3:
        word &= ~3
    if word & 12 == 12:
        word &= ~12
    return word


RESTART = 0x5245534554       # what the fake's restart mixes into its accumulator (fake.c reset)


def battery(seed: int) -> bytes:
    """The fake's 64-byte battery of SESSION_FAKE_SAVE=seed."""
    return bytes((seed * 31 + i * 7) & 0xff for i in range(64))


def battery_start(data: bytes) -> int:
    """The fake's accumulator at power-on with that battery (its 8-byte words folded in)."""
    acc = 0x9e3779b97f4a7c15
    for i in range(0, len(data), 8):
        acc = mix(acc ^ int.from_bytes(data[i:i + 8], 'little'))
    return acc


def digest_of(history: list[tuple[int, int, int, int]], restarts=(), states=None, sticks=None, start=None, guns=None) -> int:
    """The fake's digest after `history`; `restarts`: the frames the machine restarted before (the frame count goes on);
    `states`: {frame: 'save' | 'load'}, the match's state saved or loaded before that frame (its whole state: the fake's own
    frame count comes back with a load); `sticks`: per frame, every port's four int8 sticks (a machine with sticks: each
    port's values times 258 fold in after the words, as the fake reads them)."""
    acc, frames = (0x9e3779b97f4a7c15 if start is None else start), 0
    restarts, states, slot = set(restarts), states or {}, None
    for index, (p1, p2, p3, p4) in enumerate(history):
        if index in restarts:
            acc = mix(acc ^ RESTART)
        if states.get(index) == 'save':
            slot = (acc, frames)
        elif states.get(index) == 'load':
            acc, frames = slot
        p1, p2, p3, p4 = clean(p1), clean(p2), clean(p3), clean(p4)
        words = p1 | p2 << 16 | p3 << 32 | p4 << 48
        acc = mix(acc ^ words ^ ((frames << 7) & M))
        if sticks is not None:
            for port in sticks[index]:
                values = [(value * 258) & 0xffff for value in port]
                acc = mix(acc ^ (values[0] | values[1] << 16 | values[2] << 32 | values[3] << 48))
        if guns is not None:     # per frame, every gun's (x, y, bits) as the machine got it (session ABI 10)
            for gun, (x, y, bits) in enumerate(guns[index]):
                acc = mix(acc ^ ((x & 0xffff) | (y & 0xffff) << 16 | bits << 32 | (gun + 1) << 40))
        frames += 1
    return acc ^ frames


# ---- the worker side of the pipes ----

class Game:
    """The fake game started in a session (or alone): its pipes, a reader thread, its exit."""

    def __init__(self, executable: Path, out: Path, session: bool = True, frames: int | None = None, menu_at: int = 0,
                 restart_at: int = 0, chat_at: int = 0, load_at: int = 0, driven: bool = False, sticks: bool = False,
                 save: int | None = None, option_at: int = 0, keys: bool = False, pass_at: int = 0, pass_tile: bool = False,
                 link: bool = False, look: int = 0, guns: int = 0, gun_menu: bool = False, gun_pad: bool = False, pad_held: bool = False, pad_keys: Path | None = None, own_option: bool = False,
                 image: bool = False, precision: int | None = None, precision_at: int = 0, hub_at: int = 0, hub_shot: Path | None = None,
                 late_path: bool = False, save_notice: int = 0):
        # A session is never a hidden-window test run (the kit ignores the pipes there): session runs set no frame count and
        # end by STOP or a closed pipe; SDL's dummy drivers keep every window and sound device away.
        # The PC's own pads stay out of every scenario (the sticks one reads « centred: no pad here »): a pad switched on
        # beside the suite gave scenario 21 its sticks (4 December 2026).
        from retrorecomp.hidden_runs import REAL_PADS_OFF
        env = dict(os.environ, SDL_VIDEODRIVER='dummy', SDL_AUDIODRIVER='dummy', SDL_RENDER_VSYNC='0', **REAL_PADS_OFF)
        for name in (ENV, 'RETRORECOMP_TIMING_REPORT', 'RETRORECOMP_HOST_TEST_NO_AUDIO', 'RETRORECOMP_HOST_TEST_FILTER',
                     'RETRORECOMP_HOST_TEST_FRAMES'):
            env.pop(name, None)
        if frames:
            env['RETRORECOMP_HOST_TEST_FRAMES'] = str(frames)
        env.pop('SESSION_FAKE_MENU_AT', None)
        env.pop('SESSION_FAKE_RESTART_AT', None)
        env.pop('SESSION_FAKE_CHAT_AT', None)
        env.pop('SESSION_FAKE_LOAD_AT', None)
        env.pop('SESSION_FAKE_DRIVEN', None)
        env.pop('SESSION_FAKE_STICKS', None)
        env.pop('SESSION_FAKE_GUNS', None)
        env.pop('SESSION_FAKE_GUN_MENU', None)
        if guns:
            env['SESSION_FAKE_GUNS'] = str(guns)
        if gun_menu:
            env['SESSION_FAKE_GUN_MENU'] = '1'
        env.pop('SESSION_FAKE_PAD_HELD', None)
        if pad_held:
            env['SESSION_FAKE_PAD_HELD'] = '1'
        env.pop('SESSION_FAKE_GUN_PAD', None)
        env.pop('SESSION_FAKE_PADKEYS', None)
        env.pop('SESSION_FAKE_PADKEYS_OPTION', None)
        if own_option:
            env['SESSION_FAKE_PADKEYS_OPTION'] = '1'
        if pad_keys:
            env['SESSION_FAKE_PADKEYS'] = str(pad_keys)
        if gun_pad:
            env['SESSION_FAKE_GUN_PAD'] = '1'
        env.pop('SESSION_FAKE_SAVE', None)
        env.pop('SESSION_FAKE_SAVE_NOTICE', None)
        if save_notice:
            env['SESSION_FAKE_SAVE_NOTICE'] = str(save_notice)
        env.pop('SESSION_FAKE_OPTION_AT', None)
        env.pop('SESSION_FAKE_KEYS', None)
        env.pop('SESSION_FAKE_PASS_AT', None)
        env.pop('SESSION_FAKE_PASS_TILE', None)
        env.pop('SESSION_FAKE_LINK', None)
        env.pop('SESSION_FAKE_FILTER', None)
        env.pop('SESSION_FAKE_CRT_STYLE', None)
        if look:
            env['SESSION_FAKE_FILTER'] = str(look)
            env['SESSION_FAKE_CRT_STYLE'] = str(ARCADE_STYLE)   # the strongest style (D35): presentation only all the same
        if link:
            env['SESSION_FAKE_LINK'] = '1'
        if pass_tile:
            env['SESSION_FAKE_PASS_TILE'] = '1'
        if pass_at:
            env['SESSION_FAKE_PASS_AT'] = str(pass_at)
        if option_at:
            env['SESSION_FAKE_OPTION_AT'] = str(option_at)
        if keys:
            env['SESSION_FAKE_KEYS'] = '1'
        if save is not None:
            env['SESSION_FAKE_SAVE'] = str(save)
        if sticks:
            env['SESSION_FAKE_STICKS'] = '1'
        env.pop('SESSION_FAKE_PRECISION', None)
        env.pop('SESSION_FAKE_PRECISION_AT', None)
        if precision is not None:                       # a machine with a Precision row (G10), its saved choice
            env['SESSION_FAKE_PRECISION'] = str(precision)
        if precision_at:
            env['SESSION_FAKE_PRECISION_AT'] = str(precision_at)
        env.pop('SESSION_FAKE_IMAGE', None)
        env.pop('SESSION_FAKE_LATE_PATH', None)
        if late_path:
            env['SESSION_FAKE_LATE_PATH'] = '1'
        for name in ('SESSION_FAKE_HUB_AT', 'SESSION_FAKE_HUB_PAGES', 'SESSION_FAKE_HUB_SHOT'):
            env.pop(name, None)
        if hub_at:                                      # F2's tiles at their fullest (D67), a machine with two pages of its own
            env['SESSION_FAKE_HUB_AT'] = str(hub_at)
            env['SESSION_FAKE_HUB_PAGES'] = '1'
        if hub_shot:
            env['SESSION_FAKE_HUB_SHOT'] = str(hub_shot)
        if image:                                       # a machine whose late-join state is not its snapshot (image_*)
            env['SESSION_FAKE_IMAGE'] = '1'
        if driven:
            env['SESSION_FAKE_DRIVEN'] = '1'
        if load_at:
            env['SESSION_FAKE_LOAD_AT'] = str(load_at)
        if chat_at:
            env['SESSION_FAKE_CHAT_AT'] = str(chat_at)
        if menu_at:
            env['SESSION_FAKE_MENU_AT'] = str(menu_at)
        if restart_at:
            env['SESSION_FAKE_RESTART_AT'] = str(restart_at)
        self.messages: queue.Queue = queue.Queue()
        self.pending: list = []
        self.write = None
        self.leave_at: int | None = None        # the reader closes its end once the game reported this frame (`leave`)
        kwargs = dict(cwd=out, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        if session:
            game_in, self.write = os.pipe()
            self.read, game_out = os.pipe()
            if os.name == 'nt':
                import msvcrt
                handles = [msvcrt.get_osfhandle(game_in), msvcrt.get_osfhandle(game_out)]
                for handle in handles:
                    os.set_handle_inheritable(handle, True)
                env[ENV] = f'{handles[0]},{handles[1]}'
                info = subprocess.STARTUPINFO()
                info.lpAttributeList = {'handle_list': handles}
                kwargs.update(startupinfo=info, close_fds=True, creationflags=subprocess.CREATE_NO_WINDOW)
            else:
                env[ENV] = f'{game_in},{game_out}'
                kwargs.update(pass_fds=(game_in, game_out))
            self.process = subprocess.Popen([str(executable)], **kwargs)
            os.close(game_in)
            os.close(game_out)
            self.reader = threading.Thread(target=self._reader, daemon=True)
            self.reader.start()
        else:
            if os.name == 'nt':
                kwargs.update(creationflags=subprocess.CREATE_NO_WINDOW)
            self.process = subprocess.Popen([str(executable)], **kwargs)

    def _reader(self):
        buffer = b''
        while True:
            try:
                chunk = os.read(self.read, 4096)
            except OSError:
                chunk = b''
            if not chunk:
                self.messages.put(None)
                return
            buffer += chunk
            while len(buffer) >= 4:
                kind, size = struct.unpack_from('<HH', buffer)
                if len(buffer) < 4 + size:
                    break
                message = buffer[4:4 + size]
                self.messages.put((kind, message))
                buffer = buffer[4 + size:]
                if self.leave_at is not None and kind == CONSTANTS['RRHK_MSG_LOCAL'] and struct.unpack_from('<I', message)[0] == self.leave_at:
                    os.close(self.read)                 # the game's next write meets a pipe nobody reads
                    return

    def send(self, kind: str, payload: bytes = b''):
        os.write(self.write, struct.pack('<HH', CONSTANTS[kind], len(payload)) + payload)

    def leave(self, last: bytes):
        """The converter goes away between two frames, both its ends closed at once (killed, crashed): `last` is the RUN it had
        sent, so the game's next word is a write to a pipe nobody reads (SIGPIPE on Linux)."""
        self.reader.join(WAIT_SECONDS)
        assert not self.reader.is_alive(), 'the reader still waits: the game never reported the frame'
        self.send('RRHK_MSG_RUN', last)
        os.close(self.write)
        self.write = None

    def receive(self, timeout: float = WAIT_SECONDS):
        """The next message as (name, payload), or None when the game closed its pipe."""
        item = self.messages.get(timeout=timeout)
        if item is None:
            return None
        names = {value: name for name, value in CONSTANTS.items() if name.startswith('RRHK_MSG_')}
        return names.get(item[0], str(item[0])), item[1]

    def expect(self, kind: str, timeout: float = WAIT_SECONDS) -> bytes:
        # The game reports the next frame's LOCAL as soon as a frame is done, so a LOCAL may come before the answer to a
        # command sent meanwhile (DIGEST): it is kept for the next expect('RRHK_MSG_LOCAL').
        for index, (name, payload) in enumerate(self.pending):
            if name == kind:
                del self.pending[index]
                return payload
        while True:
            got = self.receive(timeout)
            if got is not None and got[0] == 'RRHK_MSG_LOCAL' and kind != 'RRHK_MSG_LOCAL':
                self.pending.append(got)
                continue
            if got is None or got[0] != kind:
                raise AssertionError(f'expected {kind}, got {got and got[0]}')
            return got[1]

    def quiet(self, seconds: float) -> bool:
        try:
            return self.messages.get(timeout=seconds) is None
        except queue.Empty:
            return True

    def finish(self, timeout: float = WAIT_SECONDS) -> tuple[int, dict, str]:
        if self.write is not None:
            try:
                os.close(self.write)
            except OSError:
                pass
            self.write = None
        stdout, stderr = self.process.communicate(timeout=timeout)
        match = re.search(r'RESULT (.*)', stdout)
        result = dict(item.split('=') for item in match.group(1).split()) if match else {}
        return self.process.returncode, result, stdout + stderr


def setup(game: Game, *, seat: int = 0, ports: int = 4, depth: int = 0, guest: bool = False, options: str = 'speed=1'):
    hello = game.expect('RRHK_MSG_HELLO')     # a game starting on a busy PC (other builds running) may be slow
    abi, players, caps = struct.unpack_from('<HBB', hello)
    assert abi == ABI, abi
    assert players == 4, players
    assert caps & CONSTANTS['RRHK_CAP_SNAPSHOT'] and caps & CONSTANTS['RRHK_CAP_DIGEST'], caps
    text = options.encode('ascii')
    game.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', seat, ports, depth, CONSTANTS['RRHK_SETUP_GUEST'] if guest else 0,
                                            len(text)) + text)


def run_payload(frame: int, words, silent: bool = False, reset: bool = False, flags: int = 0, sticks=None,
                pointers=None) -> bytes:
    flags |= (CONSTANTS['RRHK_RUN_SILENT'] if silent else 0) | (CONSTANTS['RRHK_RUN_RESET'] if reset else 0)
    if sticks is not None:
        flags |= CONSTANTS['RRHK_RUN_AXES']
    if pointers is not None:
        flags |= CONSTANTS['RRHK_RUN_POINTER']
    payload = struct.pack('<IBB', frame, flags, len(words)) + struct.pack(f'<{len(words)}H', *words)
    if sticks is not None:
        payload += struct.pack(f'<{4 * len(words)}b', *(value for port in sticks for value in port))
    if pointers is not None:     # raw: a test may send what a forged peer would (the kit cleans it)
        payload += b''.join(struct.pack('<hhB', x, y, bits) for x, y, bits in pointers)
    return payload


def remote(frame: int, salt: int = 0) -> tuple[int, int, int]:
    return ((frame * 7 + salt) & 0xff, (frame * 13 + salt) & 0xff, (frame * 29 + salt) & 0xff)


def live_frame(game: Game, frame: int, words, history: list, *, save: bool = False, reset: bool = False, flags: int = 0) -> int:
    """Runs `frame` live; returns the system bits of its LOCAL."""
    local = game.expect('RRHK_MSG_LOCAL')
    got_frame, word, system = struct.unpack('<IHH', local)
    assert got_frame == frame, (got_frame, frame)
    assert word == 0, word                    # no key, no pad in a test run
    if save:
        game.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
    game.send('RRHK_MSG_RUN', run_payload(frame, words, reset=reset, flags=flags))
    done = game.expect('RRHK_MSG_DONE')
    assert struct.unpack_from('<I', done)[0] == frame
    history.append(tuple(words))
    return system


def check_digest(game: Game, history: list, restarts=(), states=None) -> None:
    game.send('RRHK_MSG_DIGEST')
    frame, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
    assert frame == len(history) - 1, (frame, len(history))
    assert (low | high << 32) == digest_of(history, restarts, states), 'digest differs from the fold'


def stop(game: Game) -> None:
    game.send('RRHK_MSG_STOP', struct.pack('<H', CONSTANTS['RRHK_STOP_ENDED']))
    exit_payload = game.expect('RRHK_MSG_EXIT')
    assert struct.unpack('<H', exit_payload)[0] == CONSTANTS['RRHK_EXIT_STOPPED']     # not the player closing the window


def rollback_match(executable: Path, out: Path, look: int) -> int:
    """Scenario 3: a snapshot before every frame; every 25 frames, back 6 frames, 6 silent frames with other words, live. look: the
    filter the game shows its picture with (0 plain). Returns the number of corrections."""
    game = Game(executable, out, look=look)
    setup(game, depth=16)

    history = []
    corrections = 0
    for frame in range(300):
        if frame >= 12 and frame % 25 == 0:
            local = game.expect('RRHK_MSG_LOCAL')
            assert struct.unpack('<IHH', local)[0] == frame
            back = frame - 6
            game.send('RRHK_MSG_LOAD', struct.pack('<I', back))
            del history[back:]
            for again in range(back, frame):
                words = (0, *remote(again, salt=0x55))
                game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
                game.send('RRHK_MSG_RUN', run_payload(again, words, silent=True))
                history.append(words)
            game.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
            game.send('RRHK_MSG_RUN', run_payload(frame, (0, *remote(frame))))
            assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
            history.append((0, *remote(frame)))
            corrections += 1
            check_digest(game, history)
            continue
        live_frame(game, frame, (0, *remote(frame)), history, save=True)
    stop(game)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['live']) == 300 and int(result['silent']) == 6 * corrections, (result, corrections)
    # Side effects off on every frame of the match, the host's live ones too: nobody writes a save during a match, the host
    # writes its own back at the end (session_save_commit; Arthur, 19 Nov 2026).
    assert int(result['effects_off']) == 300 + 6 * corrections, result
    assert int(result['digest'], 16) == digest_of(history), result
    return corrections


CURVED_CRT = 5     # native/display_settings.h RR_FILTER_CRT_CURVED (HOST_KIT D35)
ARCADE_STYLE = 2   # native/scanlines.h RR_CRT_ARCADE: the look is shown in the arcade style


def scenarios(executable: Path, out: Path) -> list[str]:
    passed = []

    # 1. Alone: no session, the game reads its own (absent) controls, F8 still reaches the quick-state file.
    game = Game(executable, out, session=False, frames=200)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['frames']) == 200 and int(result['quick']) == 1, result
    assert int(result['digest'], 16) == digest_of([(0, 0, 0, 0)] * 200), result
    passed.append('alone: as before (200 frames, F8 saves, digest of all-zero pads)')

    # 2. Delay: four ports, every word from the worker, players 3 and 4 included; digests every 50 frames; F8 refused.
    game = Game(executable, out)
    setup(game)
    history = []
    for frame in range(300):
        live_frame(game, frame, (0, *remote(frame)), history)
        if frame % 50 == 49:
            check_digest(game, history)
    stop(game)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['frames']) == 300 and int(result['live']) == 300 and int(result['silent']) == 0, result
    assert int(result['quick']) == 0, result               # F8 at frame 10: never the player's own quick-state file
    assert int(result['options']) == 1, result
    assert int(result['digest'], 16) == digest_of(history), result
    passed.append('delay: 300 frames, 4 ports, digests equal, F8 never the player\'s own quick state')

    # 3. Rollback: a snapshot before every frame; every 25 frames, back 6 frames, 6 silent frames with other words, live.
    # Run twice: plain, then with the curved CRT look on (HOST_KIT D35: presentation only, the same digests).
    for look in (0, CURVED_CRT):
        corrections = rollback_match(executable, out, look)
        passed.append(f'rollback: {corrections} corrections of 6 frames, no frame of the match with side effects, digests equal'
                      + (' (with the curved CRT look on, arcade style: the same)' if look else ''))

    # 4. A guest: no side effects at all (its cartridge save is never written).
    game = Game(executable, out)
    setup(game, seat=1, guest=True)
    history = []
    for frame in range(40):
        live_frame(game, frame, (*remote(frame)[:1], 0, 0, 0), history)
    stop(game)
    code, result, _text = game.finish()
    assert code == 0 and int(result['effects_off']) == 40, result
    passed.append('guest: 40 frames, side effects off throughout')

    # 5. Pause for everyone: nothing runs and nothing is reported while paused; the frame runs once resumed.
    game = Game(executable, out)
    setup(game)
    history = []
    for frame in range(31):
        live_frame(game, frame, (0, *remote(frame)), history)
    assert struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))[0] == 31
    name = 'Nadia'.encode()
    game.send('RRHK_MSG_PAUSE', bytes([1, len(name)]) + name)
    assert game.quiet(0.3), 'the game reported something while paused'
    game.send('RRHK_MSG_PAUSE', bytes([0, 0]))
    game.send('RRHK_MSG_RUN', run_payload(31, (0, *remote(31))))
    assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 31
    history.append((0, *remote(31)))
    check_digest(game, history)
    stop(game)
    code, result, _text = game.finish()
    assert code == 0 and int(result['frames']) == 32, result
    passed.append('pause: nothing runs while paused, frame 31 after resume')

    # 6. An option the machine cannot honour: refused with its key, the session ends before frame 0.
    game = Game(executable, out)
    setup(game, options='bogus=1')
    refused = game.expect('RRHK_MSG_REFUSED')
    code_refused, length = struct.unpack_from('<HB', refused)
    assert code_refused == CONSTANTS['RRHK_REFUSED_OPTION'] and refused[3:3 + length] == b'bogus', refused
    code, result, _text = game.finish()
    assert int(result['frames']) == 0, (code, result)
    passed.append('option refused: key named, nothing run')

    # 7. The pipe lost: the game stops by itself, it does not hang.
    game = Game(executable, out)
    setup(game)
    history = []
    for frame in range(20):
        live_frame(game, frame, (0, *remote(frame)), history)
    started = time.perf_counter()
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 20, (code, result, text)
    assert 'pipe is closed' in text, text
    seconds = time.perf_counter() - started
    # The message stays ENDING_MS on SDL's clock (3.5 s in a game), then the game closes by itself (finish() holds the hang
    # bound): about that long on a quiet PC, more under load (a starved frame, a slow exit), never less.
    assert ENDING_MS / 1000 <= seconds, seconds
    passed.append(f'pipe lost: message shown, closed by itself in {seconds:.1f} s')

    # 7b. The converter gone altogether, nobody left to read either: the same end. On Linux the first write then raises SIGPIPE,
    # which killed the game (exit -13: no message, no close, so no save and no report); Python starts a child with the signal's
    # default action, as the converter's own start does.
    game = Game(executable, out)
    game.leave_at = 20
    setup(game)
    history = []
    for frame in range(20):
        live_frame(game, frame, (0, *remote(frame)), history)
    started = time.perf_counter()
    game.leave(run_payload(20, (0, *remote(20))))
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 21, (code, result, text)
    assert 'pipe is closed' in text, text
    seconds = time.perf_counter() - started
    assert ENDING_MS / 1000 <= seconds, seconds
    passed.append(f'converter gone: message shown, closed by itself in {seconds:.1f} s')

    # 7c. A match removes a waiting last session (HOST_KIT D38: the host's save is written at the end), on a machine that names its
    # state file at open and on one that names it once its game runs (the Game Boy).
    for late_path in (False, True):
        waiting = out / 'session-fake.state.last'
        waiting.write_bytes(b'a last session')
        game = Game(executable, out, late_path=late_path)
        setup(game)
        history = []
        for frame in range(8):
            live_frame(game, frame, (0, *remote(frame)), history)
        stop(game)
        code, result, text = game.finish()
        assert code == 0 and int(result['frames']) == 8, (code, result, text)
        assert 'last session removed: a network match' in text and not waiting.exists(), text
    passed.append('a match removes a waiting last session, its file named at open or late')

    # 8b. A menu opened by the player asks everyone to pause; closing it while paused is reported, and the game resumes. The menu is the
    # F1 page (D66), drawn during the pause: it names what this player may press, the host or a guest.
    for guest in (False, True):
        game = Game(executable, out, menu_at=31)
        setup(game, seat=1 if guest else 0, guest=guest)
        history = []
        for frame in range(31):
            live_frame(game, frame, (0, *remote(frame)), history)
        frame, word, system = struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))
        assert (frame, word, system) == (31, 0, CONSTANTS['RRHK_SYS_PAUSE']), (frame, word, system)
        name = b'Arthur'
        game.send('RRHK_MSG_PAUSE', bytes([1, len(name)]) + name)
        frame, word, system = struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))
        assert (frame, word, system) == (31, 0, 0), (frame, word, system)        # Help closed: the same frame, no pause asked
        game.send('RRHK_MSG_PAUSE', bytes([0, 0]))
        game.send('RRHK_MSG_RUN', run_payload(31, (0, *remote(31))))
        assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 31
        history.append((0, *remote(31)))
        check_digest(game, history)
        stop(game)
        code, result, _text = game.finish()
        assert code == 0 and int(result['frames']) == 32, result
        named = set(result['f1'].split(','))
        assert {'F1', 'F2', 'F3', 'F4', 'F6', 'F7', 'M', 'Y', 'Escape'} <= named, named
        assert not named & {'Tab', '`', 'R2', 'L2'}, named                       # the pace is nobody's in a match
        assert ({'F5', 'Shift+F1', 'Select_+_Start'} <= named) if not guest else not named & {'F5', 'F8', 'F9', 'Shift+F1', 'Select_+_Start'}, named
        passed.append(f"menu: pause asked by opening Help, resumed by closing it, its page as the {'guest' if guest else 'host'}'s")

    # 8. A hidden-window test run (the conversion's checks) is never a session, even with the pipes handed to it.
    game = Game(executable, out, frames=50)
    assert game.quiet(1.0), 'a test run spoke to the worker'
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 50 and int(result['quick']) == 1, (code, result, text)
    passed.append('test run: no session, plays alone (50 frames)')
    passed.extend(restart_scenarios(executable, out))
    passed.extend(chat_scenarios(executable, out))
    passed.extend(state_scenarios(executable, out))
    passed.extend(driven_scenarios(executable, out))
    passed.extend(stick_scenarios(executable, out))
    passed.extend(gun_scenarios(executable, out))
    passed.extend(save_scenarios(executable, out))
    passed.extend(abi9_scenarios(executable, out))
    passed.extend(precision_scenarios(executable, out))
    passed.extend(late_scenarios(executable, out))
    return passed


def restart_scenarios(executable: Path, out: Path) -> list[str]:
    passed = []
    restart_bit = CONSTANTS['RRHK_SYS_RESTART']

    # 9. Alone, Shift+F1 restarts at once, as before the session existed: the machine restarts before frame 50, nothing
    # else changes (the session's restart is inert without the pipes).
    game = Game(executable, out, session=False, frames=200, restart_at=50)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['frames']) == 200 and int(result['resets']) == 1, result
    assert int(result['digest'], 16) == digest_of([(0, 0, 0, 0)] * 200, {50}), result
    passed.append('restart alone: Shift+F1 restarts at once before frame 50, as before')

    # 10. The host's Shift+F1 in a session: no restart on this PC alone; the request is in the LOCALs of one frame, and the
    # machine restarts when the worker's RUN says so (here 3 frames later, as the input delay would put it), live; then a
    # correction runs the restart again in a silent frame after a LOAD, and the digests follow the fold.
    game = Game(executable, out, restart_at=20)
    setup(game, depth=16)
    history, restarts, asked = [], [], []
    for frame in range(30):
        reset = frame == 23
        if reset:
            restarts.append(frame)
        if live_frame(game, frame, (0, *remote(frame)), history, save=True, reset=reset) & restart_bit:
            asked.append(frame)
    assert asked == [20], asked                 # pressed during frame 19: in the LOCAL of frame 20 only
    check_digest(game, history, restarts)
    local = game.expect('RRHK_MSG_LOCAL')
    assert struct.unpack('<IHH', local)[0] == 30
    game.send('RRHK_MSG_LOAD', struct.pack('<I', 22))       # back before the restart: frames 22..29 again, silent
    del history[22:]
    for again in range(22, 30):
        words = (0, *remote(again, salt=0x33))
        game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
        game.send('RRHK_MSG_RUN', run_payload(again, words, silent=True, reset=again == 23))
        history.append(words)
    game.send('RRHK_MSG_RUN', run_payload(30, (0, *remote(30))))
    assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 30
    history.append((0, *remote(30)))
    check_digest(game, history, restarts)
    stop(game)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['resets']) == 2 and int(result['silent']) == 8, result      # live once, silent once
    assert int(result['digest'], 16) == digest_of(history, restarts), result
    passed.append('restart, host: Shift+F1 asked in the LOCAL of frame 20 only, restarted on the RUN of frame 23 (live, then '
                  'again silent after a LOAD), digests equal')

    # 11. A guest's Shift+F1 is refused ("Only the host can restart"): nothing in its LOCALs, no restart; the host's RUN
    # still restarts it.
    game = Game(executable, out, restart_at=10)
    setup(game, seat=1, guest=True)
    history, restarts = [], []
    for frame in range(30):
        reset = frame == 25
        if reset:
            restarts.append(frame)
        assert not live_frame(game, frame, (*remote(frame)[:1], 0, 0, 0), history, reset=reset) & restart_bit, frame
    check_digest(game, history, restarts)
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and int(result['resets']) == 1, result
    passed.append('restart, guest: Shift+F1 refused, nothing asked; the host\'s RUN restarts it at frame 25')

    # 12. A RUN with a flag the kit does not know ends the session (never a guess at its meaning).
    game = Game(executable, out)
    setup(game)
    history = []
    for frame in range(5):
        live_frame(game, frame, (0, 0, 0, 0), history)
    game.expect('RRHK_MSG_LOCAL')
    game.send('RRHK_MSG_RUN', run_payload(5, (0, 0, 0, 0), flags=0x80))
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 5 and 'unknown flags' in text, (code, result, text)
    passed.append('a RUN with an unknown flag: the session ends, nothing run')
    return passed


def state_scenarios(executable: Path, out: Path) -> list[str]:
    """The match's state (session ABI 4): the host's F8 / F9 are requests in its LOCALs; every seat saves or loads its own
    in-memory slot only when the worker's RUN says so (live, or silent after a correction); a guest's are refused; a load with
    nothing saved ends the session; the player's own quick-state file is never touched."""
    passed = []
    save_bit, load_bit = CONSTANTS['RRHK_SYS_STATE_SAVE'], CONSTANTS['RRHK_SYS_STATE_LOAD']
    save_flag, load_flag = CONSTANTS['RRHK_RUN_STATE_SAVE'], CONSTANTS['RRHK_RUN_STATE_LOAD']

    # 16. The host: F8 during frame 9 and F9 during frame 19 are asked in the LOCALs of frames 10 and 20 only; the worker's RUN
    # saves before frame 13 and loads before frame 25 (live), then a correction from frame 24 loads again (silent); digests
    # follow the fold (the load brings back the whole state).
    game = Game(executable, out, load_at=20)
    setup(game, depth=16)
    history, states, asked = [], {13: 'save', 25: 'load'}, {}
    for frame in range(40):
        flags = save_flag if frame == 13 else load_flag if frame == 25 else 0
        system = live_frame(game, frame, (0, *remote(frame)), history, save=True, flags=flags)
        if system & (save_bit | load_bit):
            asked[frame] = system & (save_bit | load_bit)
    assert asked == {10: save_bit, 20: load_bit}, asked
    check_digest(game, history, (), states)
    assert struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))[0] == 40
    game.send('RRHK_MSG_LOAD', struct.pack('<I', 24))
    del history[24:]
    for again in range(24, 40):
        words = (0, *remote(again, salt=0x21))
        game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
        game.send('RRHK_MSG_RUN', run_payload(again, words, silent=True, flags=load_flag if again == 25 else 0))
        history.append(words)
    game.send('RRHK_MSG_RUN', run_payload(40, (0, *remote(40))))
    assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 40
    history.append((0, *remote(40)))
    check_digest(game, history, (), states)
    stop(game)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['quick']) == 0, result                # the player's own quick-state file is never touched
    assert int(result['digest'], 16) == digest_of(history, (), states), result
    passed.append('match state, host: F8 / F9 asked in the LOCALs of frames 10 and 20 only, saved before frame 13 and loaded '
                  'before frame 25 on the RUN (live, then again silent after a correction), digests equal, own quick state '
                  'untouched')

    # 17. A guest: its F8 and F9 are refused (nothing in its LOCALs); the host's RUN saves and loads it all the same.
    game = Game(executable, out, load_at=20)
    setup(game, seat=1, guest=True)
    history, states = [], {12: 'save', 22: 'load'}
    for frame in range(30):
        flags = save_flag if frame == 12 else load_flag if frame == 22 else 0
        system = live_frame(game, frame, (*remote(frame)[:1], 0, 0, 0), history, flags=flags)
        assert not system & (save_bit | load_bit), (frame, system)
    check_digest(game, history, (), states)
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and int(result['quick']) == 0, result
    assert int(result['digest'], 16) == digest_of(history, (), states), result
    passed.append('match state, guest: F8 / F9 refused, nothing asked; the host\'s RUN saves before frame 12 and loads before 22')

    # 18. A load with nothing saved in this match ends the session (never a guess, never the player's own file).
    game = Game(executable, out)
    setup(game)
    history = []
    for frame in range(5):
        live_frame(game, frame, (0, 0, 0, 0), history)
    game.expect('RRHK_MSG_LOCAL')
    game.send('RRHK_MSG_RUN', run_payload(5, (0, 0, 0, 0), flags=load_flag))
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 5 and int(result['quick']) == 0, (code, result, text)
    assert "match's state could not be saved or loaded" in text, text
    passed.append('match state: a load with nothing saved ends the session, nothing run')
    return passed


def save_scenarios(executable: Path, out: Path) -> list[str]:
    """The host's save travels (session ABI 8): a game with a save says its size in HELLO and gives its bytes (SAVE_OUT); a
    guest is handed the host's (SAVE_IN) before SETUP and plays on them in memory; a host keeps its own."""
    passed = []

    def opened(game: Game) -> tuple[bytes, bytes]:
        hello = game.expect('RRHK_MSG_HELLO')
        name_length = hello[12]
        options_length = struct.unpack_from('<H', hello, 13 + name_length)[0]
        size = struct.unpack_from('<I', hello, 15 + name_length + options_length)[0]
        data = b''
        while len(data) < size:
            chunk = game.expect('RRHK_MSG_SAVE_OUT')
            assert struct.unpack_from('<I', chunk)[0] == len(data)
            data += chunk[4:]
        return hello, data

    # 22. A guest whose own battery differs plays on the host's: its HELLO says 64 bytes and gives its own; SAVE_IN hands it the
    # host's before SETUP; the boot digest and every frame follow the host's battery.
    game = Game(executable, out, save=2)
    hello, own = opened(game)
    assert own == battery(2), own
    host = battery(1)
    for offset in range(0, len(host), 40):           # in two parts, as a larger save would come
        game.send('RRHK_MSG_SAVE_IN', struct.pack('<II', len(host), offset) + host[offset:offset + 40])
    game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
    setup(game, seat=1, guest=True)
    game.send('RRHK_MSG_DIGEST')
    _frame, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
    assert (low | high << 32) == digest_of([], start=battery_start(host)), 'the boot digest is not the host battery\'s'
    history = []
    for frame in range(20):
        live_frame(game, frame, (*remote(frame)[:1], 0, 0, 0), history)
    check_digest_start = digest_of(history, start=battery_start(host))
    game.send('RRHK_MSG_DIGEST')
    _frame, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
    assert (low | high << 32) == check_digest_start, 'the frames do not follow the host battery'
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and int(result['digest'], 16) == check_digest_start, (code, result, text)
    passed.append('save, guest: its own battery said in HELLO and SAVE_OUT, the host\'s handed in SAVE_IN before SETUP, boot '
                  'digest and 20 frames on the host\'s battery')

    # 23. A SAVE_IN out of order ends the session (never a guess at the host's bytes).
    game = Game(executable, out, save=2)
    hello, _own = opened(game)
    game.send('RRHK_MSG_SAVE_IN', struct.pack('<II', 64, 8) + bytes(8))
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 0 and 'SAVE_IN' in text, (code, result, text)
    passed.append('save: a SAVE_IN out of order ends the session, nothing run')

    # 24. The host writes its save back once when the match ends cleanly, and no frame of the match had its side effects on
    # (Arthur, 19 Nov 2026: « réécris la carte de l'hôte à la fin »); after a desync it writes nothing; a guest never.
    def ended(reason: str, seat: int, guest: bool) -> str:
        game = Game(executable, out, save=1)
        hello, _own = opened(game)
        if guest:
            host = battery(1)
            game.send('RRHK_MSG_SAVE_IN', struct.pack('<II', len(host), 0) + host)
        game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
        setup(game, seat=seat, guest=guest)
        history = []
        for frame in range(10):
            live_frame(game, frame, (*remote(frame)[:1], 0, 0, 0), history)
        game.send('RRHK_MSG_STOP', struct.pack('<H', CONSTANTS[reason]))
        game.expect('RRHK_MSG_EXIT')
        _code, _result, text = game.finish()
        return text
    text = ended('RRHK_STOP_ENDED', 0, False)
    assert text.count('[fake] commit ') == 1 and 'effects-on-frames 0' in text and 'written back' in text, text[-600:]
    text = ended('RRHK_STOP_DESYNC', 0, False)
    assert '[fake] commit' not in text, text[-600:]
    text = ended('RRHK_STOP_ENDED', 1, True)
    assert '[fake] commit' not in text, text[-600:]
    # A match stopped before its frame 0 (a refused boot: the worker's neutral "ended"): the host's file stays as it was.
    game = Game(executable, out, save=1)
    hello, _own = opened(game)
    game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
    setup(game, seat=0, guest=False)
    game.send('RRHK_MSG_STOP', struct.pack('<H', CONSTANTS['RRHK_STOP_ENDED']))
    game.expect('RRHK_MSG_EXIT')
    _code, _result, text = game.finish()
    assert '[fake] commit' not in text, text[-600:]
    passed.append('save, end: the host writes its save back once at a clean end (no frame wrote during the match), nothing after '
                  'a desync or before frame 0, a guest never')

    # 25. This PC's own save is held by another program. Frames run before SETUP says who sits here: a guest, who plays on the host's save,
    # reads nothing about its own at any time; the host reads it once the match began.
    for guest in (True, False):
        game = Game(executable, out, save=1, save_notice=3)
        hello, _own = opened(game)
        time.sleep(0.5)                      # as many frames before SETUP as a slow lobby gives
        if guest:
            host = battery(1)
            game.send('RRHK_MSG_SAVE_IN', struct.pack('<II', len(host), 0) + host)
        game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
        setup(game, seat=int(guest), guest=guest)
        history = []
        for frame in range(20):
            live_frame(game, frame, (*remote(frame)[:1], 0, 0, 0), history)
        stop(game)
        code, result, text = game.finish()
        assert code == 0 and result['save_said'] == ('0' if guest else '1'), (guest, code, result, text)
    passed.append('save held elsewhere: a guest reads nothing about its own, not even before SETUP; the host reads it')
    return passed


def abi9_scenarios(executable: Path, out: Path) -> list[str]:
    """Session ABI 9: the host changes a run-changing option in a match (RELAUNCH, then the worker's STOP_RELAUNCH: no frame
    with the new value, no save written back), a guest's change is never asked; the host types on a computer (its LOCAL carries
    its keys with SYS_KEYBOARD, a guest's carries none, a RUN with RUN_KEYS gives the host's keys to the machine)."""
    passed = []
    key_bytes = 16

    # 25. The host's option changes at frame 12: a RELAUNCH with the new options, no LOCAL nor frame after it; STOP_RELAUNCH
    # ends the game (EXIT stopped), and its save is not written back.
    game = Game(executable, out, option_at=12, save=3)
    hello = game.expect('RRHK_MSG_HELLO')
    game.expect('RRHK_MSG_SAVE_OUT')                 # its 64-byte battery, one chunk
    game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
    setup(game)
    history = []
    for frame in range(12):
        live_frame(game, frame, (0, *remote(frame)), history)
    payload = game.expect('RRHK_MSG_RELAUNCH')
    length = struct.unpack_from('<H', payload)[0]
    assert payload[2:2 + length] == b'speed=2', payload
    game.send('RRHK_MSG_RUN', run_payload(12, (0, *remote(12))))      # a RUN already on its way is never run
    assert game.quiet(0.5), 'the host ran on after its RELAUNCH'
    game.send('RRHK_MSG_STOP', struct.pack('<H', CONSTANTS['RRHK_STOP_RELAUNCH']))
    exit_payload = game.expect('RRHK_MSG_EXIT')
    assert struct.unpack('<H', exit_payload)[0] == CONSTANTS['RRHK_EXIT_STOPPED']
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 12 and '[fake] commit' not in text, (code, result, text)
    passed.append('relaunch, host: its option changed at frame 12, RELAUNCH "speed=2", the RUN on its way not run, '
                  'STOP_RELAUNCH ends it, no save written back')

    # 26. A guest whose option changes asks nothing (the host's options are the match's): it plays on.
    game = Game(executable, out, option_at=5)
    setup(game, seat=1, guest=True)
    history = []
    for frame in range(12):
        live_frame(game, frame, (0, *remote(frame)), history)
    check_digest(game, history)
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and 'RELAUNCH' not in text, (code, result, text)
    passed.append('relaunch, guest: its own option change asks nothing, the match goes on')

    # 27. A computer: the host types (CAP_KEYBOARD, LOCALs of 24 bytes with SYS_KEYBOARD and its keys), a guest's LOCAL carries
    # none; a RUN with RUN_KEYS gives the host's keys to the machine (two copies fed the same RUNs agree).
    digests = []
    for guest in (False, True):     # the guest shows the curved CRT look, the host sharp pixels (D35): still equal
        game = Game(executable, out, keys=True, look=CURVED_CRT if guest else 0)
        hello = game.expect('RRHK_MSG_HELLO')
        assert struct.unpack_from('<HBB', hello)[2] & CONSTANTS['RRHK_CAP_KEYBOARD'], 'no CAP_KEYBOARD in the HELLO'
        game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
        setup(game, seat=1 if guest else 0, guest=guest)
        for frame in range(20):
            local = game.expect('RRHK_MSG_LOCAL')
            assert len(local) == 8 + key_bytes, len(local)
            got, _word, system = struct.unpack_from('<IHH', local)
            typed = local[8:]
            assert got == frame, (got, frame)
            if guest:
                assert not system & CONSTANTS['RRHK_SYS_KEYBOARD'] and typed == bytes(key_bytes), (system, typed)
            else:
                assert system & CONSTANTS['RRHK_SYS_KEYBOARD'] and typed != bytes(key_bytes), (system, typed)
            host_keys = bytes([1 << (frame % 8)]) + bytes(key_bytes - 1)
            payload = run_payload(frame, (0, *remote(frame)), flags=CONSTANTS['RRHK_RUN_KEYS']) + host_keys
            game.send('RRHK_MSG_RUN', payload)
            assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
        game.send('RRHK_MSG_DIGEST')
        _last, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
        digests.append(low | high << 32)
        stop(game)
        code, result, text = game.finish()
        assert code == 0, (code, result, text)
    assert digests[0] == digests[1], 'the host and a guest fed the same RUNs differ'
    passed.append('keyboard: CAP_KEYBOARD, the host\'s LOCALs carry its keys (SYS_KEYBOARD), a guest\'s none, RUN_KEYS read by '
                  'the machine, host and guest equal (the guest with the curved CRT look on)')

    # 28. Turns: TURNS says the mode, the holder and the names; the holder's pass (rrhk_session_pass) rides one frame's LOCALs
    # as SYS_PASS; a guest who does not hold the controls asks nothing; a TURNS that breaks its rules ends the session.
    def turns_payload(holder: int) -> bytes:
        names = [b'Arthur', b'Nadia']
        return bytes([CONSTANTS['RRHK_SHARING_TURNS'], holder, len(names)]) + b''.join(bytes([len(n)]) + n for n in names)
    for holder, asks in ((1, True), (0, False)):
        game = Game(executable, out, pass_at=6)
        setup(game, seat=1, guest=True, ports=1)
        game.send('RRHK_MSG_TURNS', turns_payload(holder))
        history, passes = [], []
        for frame in range(10):
            local = game.expect('RRHK_MSG_LOCAL')
            got, _word, system = struct.unpack_from('<IHH', local)
            assert got == frame, (got, frame)
            passes.append(bool(system & CONSTANTS['RRHK_SYS_PASS']))
            game.send('RRHK_MSG_RUN', run_payload(frame, (0,)))
            assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
        assert passes == [False] * 6 + [asks] + [False] * 3, passes
        stop(game)
        code, result, text = game.finish()
        assert code == 0 and int(result['holder']) == holder, (code, result, text)
    # The same pass through F2's tile, with the keys (F2, Left, Left, Enter on a guest holder's row: Chat, Pass, Quit): one
    # frame's LOCALs carry SYS_PASS, a few frames after the press (the menu takes the keys one per iteration).
    game = Game(executable, out, pass_at=6, pass_tile=True)
    setup(game, seat=1, guest=True, ports=1)
    game.send('RRHK_MSG_TURNS', turns_payload(1))
    passes = []
    for frame in range(30):
        local = game.expect('RRHK_MSG_LOCAL')
        passes.append(bool(struct.unpack_from('<IHH', local)[2] & CONSTANTS['RRHK_SYS_PASS']))
        game.send('RRHK_MSG_RUN', run_payload(frame, (0,)))
        assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
    assert sum(passes) == 1 and passes.index(True) >= 6, passes
    stop(game)
    code, result, text = game.finish()
    assert code == 0, (code, result, text)
    game = Game(executable, out)
    setup(game, seat=1, guest=True, ports=1)
    game.send('RRHK_MSG_TURNS', bytes([CONSTANTS['RRHK_SHARING_TURNS'], 3, 2, 1]) + b'A' + bytes([1]) + b'B')   # holder 3 of 2
    while game.receive() is not None:      # the game ends the session itself (its pipe closes)
        pass
    code, result, text = game.finish()
    assert code == 0 and 'TURNS broke the rules' in text, (code, result, text)
    passed.append('turns: TURNS read (mode, holder, names), the holder\'s pass in one frame\'s LOCALs (by the call and by F2\'s '
                  'Pass tile), a guest not holding asks nothing, a broken TURNS ends the session')

    # 29. The link cable (the contract of 20 Nov 2026): a game that runs linked consoles says CAP_LINK; SETUP_LINK with two
    # ports makes it a link session, known before its first frame (the adapter sees the consoles and its own seat); a game
    # without a link is refused one.
    game = Game(executable, out, link=True)
    hello = game.expect('RRHK_MSG_HELLO')
    assert struct.unpack_from('<HBB', hello)[2] & CONSTANTS['RRHK_CAP_LINK'], 'no CAP_LINK in the HELLO'
    text = b'speed=1'
    game.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', 1, 2, 0, CONSTANTS['RRHK_SETUP_GUEST'] | CONSTANTS['RRHK_SETUP_LINK'],
                                            len(text)) + text)
    history = []
    for frame in range(10):
        live_frame(game, frame, (*remote(frame)[:2], 0, 0), history)
    stop(game)
    code, result, text_out = game.finish()
    assert code == 0 and result.get('link') == '2' and result.get('seat') == '1', (code, result, text_out)
    game = Game(executable, out)
    hello = game.expect('RRHK_MSG_HELLO')
    assert not struct.unpack_from('<HBB', hello)[2] & CONSTANTS['RRHK_CAP_LINK']
    game.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', 1, 2, 0, CONSTANTS['RRHK_SETUP_GUEST'] | CONSTANTS['RRHK_SETUP_LINK'],
                                            len(text)) + text)
    while game.receive() is not None:
        pass
    code, result, text_out = game.finish()
    assert code == 0 and int(result['frames']) == 0, (code, result, text_out)
    passed.append('link: CAP_LINK in HELLO, SETUP_LINK known before frame 0 (two consoles, this seat), a game without a link '
                  'refuses one')
    return passed


def stick_scenarios(executable: Path, out: Path) -> list[str]:
    """The sticks travel (session ABI 7): a game with sticks says CAP_AXES, its LOCAL carries this PC's four int8 sticks, and a
    RUN with RRHK_RUN_AXES gives every port's sticks to the machine (rrhk_pad_axes), live and again after a correction."""
    passed = []

    def sticks_of(frame: int, salt: int = 0) -> tuple:
        return tuple(tuple(((frame * (port + 3) + axis * 17 + salt) % 255) - 127 for axis in range(4)) for port in range(4))

    # 21. A machine with sticks: LOCALs of 12 bytes (centred: no pad here), RUNs with the sticks, a correction from frame 30.
    game = Game(executable, out, sticks=True)
    hello = game.expect('RRHK_MSG_HELLO')
    assert struct.unpack_from('<HBB', hello)[2] & CONSTANTS['RRHK_CAP_AXES'], 'no CAP_AXES in the HELLO'
    game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
    setup(game, depth=16)
    history, sticks = [], []
    for frame in range(40):
        local = game.expect('RRHK_MSG_LOCAL')
        assert len(local) == 12, len(local)
        got, word, system, *axes = struct.unpack('<IHH4b', local)
        assert got == frame and axes == [0, 0, 0, 0], (got, axes)
        game.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
        words = (0, *remote(frame))
        game.send('RRHK_MSG_RUN', run_payload(frame, words, sticks=sticks_of(frame)))
        assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
        history.append(words)
        sticks.append(sticks_of(frame))
    game.send('RRHK_MSG_DIGEST')
    last, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
    assert last == 39 and (low | high << 32) == digest_of(history, sticks=sticks), 'digest differs from the fold (sticks)'
    assert struct.unpack('<IHH4b', game.expect('RRHK_MSG_LOCAL'))[0] == 40
    game.send('RRHK_MSG_LOAD', struct.pack('<I', 30))
    del history[30:], sticks[30:]
    for again in range(30, 40):
        words = (0, *remote(again, salt=0x44))
        game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
        game.send('RRHK_MSG_RUN', run_payload(again, words, silent=True, sticks=sticks_of(again, salt=9)))
        history.append(words)
        sticks.append(sticks_of(again, salt=9))
    game.send('RRHK_MSG_RUN', run_payload(40, (0, *remote(40)), sticks=sticks_of(40)))
    assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 40
    history.append((0, *remote(40)))
    sticks.append(sticks_of(40))
    game.send('RRHK_MSG_DIGEST')
    last, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
    assert last == 40 and (low | high << 32) == digest_of(history, sticks=sticks), 'digest differs after the correction (sticks)'
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and int(result['digest'], 16) == digest_of(history, sticks=sticks), (code, result, text)
    passed.append('sticks: CAP_AXES, LOCALs of 12 bytes, every port\'s sticks in the RUN read by the machine, again after a '
                  'correction, digests equal')
    return passed


def gun_scenarios(executable: Path, out: Path) -> list[str]:
    """The light guns travel (session ABI 10): a gun game says CAP_POINTER and how many guns in HELLO, its LOCAL carries this
    PC's pointer, and a RUN with RRHK_RUN_POINTER gives gun 1 port 0's pointer and
    gun 2 port 1's, cleaned (a forged value clamped, unknown bits dropped), live and again after a correction; never this PC's
    mouse. A one-gun game run in turns gets one port; a two-gun game every port."""
    passed = []
    limit = CONSTANTS['RRHK_POINTER_LIMIT']

    def pointers_of(frame: int, ports: int, salt: int = 0) -> tuple:
        return tuple(((frame * (port + 2) + salt) % 16, (frame * 3 + port * 5 + salt) % 16, (frame + port + salt) % 4)
                     for port in range(ports))

    def given(sent: tuple, guns: int) -> tuple:
        cleaned = [(max(-limit, min(limit, x)), max(-limit, min(limit, y)), bits & CONSTANTS['RRHK_PTR_BITS'])
                   for x, y, bits in sent]
        rest = (-1, -1, CONSTANTS['RRHK_PTR_OFFSCREEN'])
        return tuple(cleaned[gun] if gun < len(cleaned) else rest for gun in range(guns))

    # A gun game does not read port 2's word (the gun is plugged there): live and run again after a correction alike, so a
    # second seat's pad, sent here as a word, never reaches the machine. history keeps what the machine must have got.
    def gun_words(frame: int, ports: int) -> tuple:
        return (frame & 0xff, (frame * 5 + 3) & 0xff) if ports == 2 else (frame & 0xff,)

    for guns, ports in ((1, 1), (2, 2)):
        # one gun on a machine that reads port 2's pad beside it (the Zapper's pointer_keeps_player2); two guns on one that does
        # not (the Justifier): the shell's bit is for the first only
        game = Game(executable, out, guns=guns, gun_pad=guns == 1)
        hello = game.expect('RRHK_MSG_HELLO')
        caps = struct.unpack_from('<HBB', hello)[2]
        assert caps & CONSTANTS['RRHK_CAP_POINTER'], 'no CAP_POINTER in the HELLO'
        assert hello[-1] == guns, ('the HELLO does not say the guns', hello[-1], guns)
        # « a gun and a pad » can play (session_pipe.check_hello refuses it without this bit)
        assert bool(caps & CONSTANTS['RRHK_CAP_GUN_PAD']) == (guns == 1), ('CAP_GUN_PAD', caps, guns)
        game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
        setup(game, depth=16, ports=ports)
        history, aimed = [], []
        for frame in range(40):
            local = game.expect('RRHK_MSG_LOCAL')
            assert len(local) == 13, len(local)
            # This PC's pointer: whatever the dummy video's mouse says (it may hold the focus at 0, 0); never what the machine got.
            got, _word, _system, x, y, bits = struct.unpack('<IHHhhB', local)
            assert got == frame and -limit <= x <= limit and -limit <= y <= limit and not bits & ~CONSTANTS['RRHK_PTR_BITS'],                 (got, x, y, bits)
            game.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
            words = gun_words(frame, ports)
            sent = pointers_of(frame, ports)
            if frame == 7:           # a forged peer: out of range, every bit set; the kit gives the machine a clean pointer
                sent = ((30000, -30000, 0xff),) + sent[1:]
            game.send('RRHK_MSG_RUN', run_payload(frame, words, pointers=sent))
            assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
            history.append((words[0], 0, 0, 0))
            aimed.append(given(sent, guns))
        game.send('RRHK_MSG_DIGEST')
        last, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
        assert last == 39 and (low | high << 32) == digest_of(history, guns=aimed), f'digest differs from the fold ({guns} guns)'
        assert struct.unpack('<IHHhhB', game.expect('RRHK_MSG_LOCAL'))[0] == 40
        game.send('RRHK_MSG_LOAD', struct.pack('<I', 30))
        del history[30:], aimed[30:]
        for again in range(30, 40):
            words = gun_words(again, ports)
            sent = pointers_of(again, ports, salt=5)
            game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
            game.send('RRHK_MSG_RUN', run_payload(again, words, silent=True, pointers=sent))
            history.append((words[0], 0, 0, 0))
            aimed.append(given(sent, guns))
        words = gun_words(40, ports)
        game.send('RRHK_MSG_RUN', run_payload(40, words, pointers=pointers_of(40, ports)))
        assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 40
        history.append((words[0], 0, 0, 0))
        aimed.append(given(pointers_of(40, ports), guns))
        game.send('RRHK_MSG_DIGEST')
        last, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
        assert last == 40 and (low | high << 32) == digest_of(history, guns=aimed), \
            f'digest differs after the correction ({guns} guns)'
        stop(game)
        code, result, text = game.finish()
        assert code == 0 and int(result['digest'], 16) == digest_of(history, guns=aimed), (code, result, text)
    passed.append('guns: CAP_POINTER and the guns in HELLO, LOCALs of 13 bytes, gun 1 from port 0 (one gun in turns) and gun 2 '
                  'from port 1 (two guns), a forged pointer cleaned, the word of port 2 never given, again after a correction, digests equal')

    # One controller per player: the pad of a seat that has a gun is that gun's (its stick and A never reach the word, A is the trigger); the pad
    # of a seat that has none plays (the second player of « a gun and a pad », the third of a game with three guns, two of which a match carries).
    for guns, seat, own in ((1, 0, True), (1, 1, False), (2, 1, True), (3, 1, True), (3, 2, False)):
        game = Game(executable, out, guns=guns, gun_pad=guns == 1, pad_held=True)
        hello = game.expect('RRHK_MSG_HELLO')
        assert hello[-1] == min(guns, 2), ('the HELLO says more guns than a match carries', hello[-1], guns)
        game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
        setup(game, seat=seat, guest=seat > 0, ports=3)
        game.send('RRHK_MSG_TURNS', bytes([CONSTANTS['RRHK_SHARING_PER_PLAYER'], 0xff, 3]) + b''.join(bytes([1]) + name for name in (b'A', b'B', b'C')))
        for frame in range(12):
            _frame, word, _system, _x, _y, bits = struct.unpack('<IHHhhB', game.expect('RRHK_MSG_LOCAL'))
            game.send('RRHK_MSG_RUN', run_payload(frame, (0, 0, 0), pointers=((-1, -1, CONSTANTS['RRHK_PTR_OFFSCREEN']),) * 3))
            game.expect('RRHK_MSG_DONE')
        assert (word == 0) == own and bool(bits & CONSTANTS['RRHK_PTR_FIRE']) == own, ('the pad of a seat', guns, seat, word, bits)
        stop(game)
        assert game.finish()[0] == 0
    passed.append("guns: the pad of a seat without a gun plays, a seat's gun takes its own; three guns are two in a match")

    # This PC's menu is local state: open, the seat sends its gun at rest (what it sends is blanked, not what it applies), and a
    # correction run while it is open still gives the machine every frame's pointer. The positive control (the adapters' rule
    # before ABI 10: the menu always wins) keeps the old pointer through the correction and its digest differs.
    def menu_match(always: bool) -> tuple[bool, int, int]:
        game = Game(executable, out, guns=1, menu_at=31, gun_menu=always)
        setup(game, depth=16, ports=1)
        history, aimed = [], []
        for frame in range(31):
            local = game.expect('RRHK_MSG_LOCAL')
            assert struct.unpack_from('<I', local)[0] == frame, local
            game.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
            sent = pointers_of(frame, 1)
            game.send('RRHK_MSG_RUN', run_payload(frame, (frame & 0xff,), pointers=sent))
            assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
            history.append((frame & 0xff, 0, 0, 0))
            aimed.append(given(sent, 1))
        got, _word, system, x, y, bits = struct.unpack('<IHHhhB', game.expect('RRHK_MSG_LOCAL'))
        assert got == 31 and system & CONSTANTS['RRHK_SYS_PAUSE'], (got, system)
        at_rest = (x, y, bits) == (-1, -1, CONSTANTS['RRHK_PTR_OFFSCREEN'])
        game.send('RRHK_MSG_LOAD', struct.pack('<I', 25))      # a correction comes while the menu is open
        del history[25:], aimed[25:]
        for again in range(25, 31):
            sent = pointers_of(again, 1, salt=11)
            game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
            game.send('RRHK_MSG_RUN', run_payload(again, (again & 0xff,), silent=True, pointers=sent))
            history.append((again & 0xff, 0, 0, 0))
            aimed.append(given(sent, 1))
        game.send('RRHK_MSG_DIGEST')
        last, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
        assert last == 30, last
        stop(game)
        game.finish()
        return at_rest, low | high << 32, digest_of(history, guns=aimed)

    at_rest, digest, fold = menu_match(always=False)
    assert at_rest, 'the gun was sent while this PC\'s menu was open'
    assert digest == fold, 'a menu open during a correction changed what the machine got'
    _at_rest, control_digest, control_fold = menu_match(always=True)
    assert control_digest != control_fold, 'the positive control (the menu always wins) was not caught'
    passed.append('guns and the menu: the gun sent at rest while this PC\'s menu is open, a correction during it gives the machine '
                  'every frame\'s pointer (digests equal); the old rule (menu always wins) is caught (digests differ)')
    return passed


def driven_scenarios(executable: Path, out: Path) -> list[str]:
    """A driven machine (its guest owns the loop: Master System, Game Boy, MSX) rolls back too (session ABI 5): its guest runs
    the silent frames, which the kit neither shows nor paces; the match's state and the restart (an unwinding and a new shell,
    the session kept) are run again after a correction as on a machine the kit drives."""
    passed = []
    load_flag, save_flag = CONSTANTS['RRHK_RUN_STATE_LOAD'], CONSTANTS['RRHK_RUN_STATE_SAVE']

    # 19. Rollback: a snapshot before every frame; every 25 frames back 6, 6 silent frames run by the guest, then live.
    game = Game(executable, out, driven=True)
    setup(game, depth=16)
    history = []
    for frame in range(200):
        if frame >= 12 and frame % 25 == 0:
            assert struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))[0] == frame
            back = frame - 6
            game.send('RRHK_MSG_LOAD', struct.pack('<I', back))
            del history[back:]
            for again in range(back, frame):
                words = (0, *remote(again, salt=0x55))
                game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
                game.send('RRHK_MSG_RUN', run_payload(again, words, silent=True))
                history.append(words)
            game.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
            game.send('RRHK_MSG_RUN', run_payload(frame, (0, *remote(frame))))
            assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == frame
            history.append((0, *remote(frame)))
            check_digest(game, history)
            continue
        live_frame(game, frame, (0, *remote(frame)), history, save=True)
    check_digest(game, history)
    stop(game)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['silent']) == 7 * 6 and int(result['live']) == 200, result
    assert int(result['digest'], 16) == digest_of(history), result
    passed.append('driven: rollback, 7 corrections of 6 frames run silently by the guest, digests equal')

    # 20. The match's state and the restart, run again by the guest after a correction: save before 13, load before 25,
    # restart before 31 (the shell closes and opens again, the session goes on), then back to 24 and all of it again.
    game = Game(executable, out, driven=True, load_at=20, restart_at=28)
    setup(game, depth=16)
    history, states, restarts = [], {13: 'save', 25: 'load'}, [31]
    for frame in range(40):
        flags = save_flag if frame == 13 else load_flag if frame == 25 else 0
        live_frame(game, frame, (0, *remote(frame)), history, save=True, flags=flags, reset=frame == 31)
    check_digest(game, history, restarts, states)
    assert struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))[0] == 40
    game.send('RRHK_MSG_LOAD', struct.pack('<I', 24))
    del history[24:]
    for again in range(24, 40):
        words = (0, *remote(again, salt=0x21))
        game.send('RRHK_MSG_SAVE', struct.pack('<I', again))
        game.send('RRHK_MSG_RUN', run_payload(again, words, silent=True, reset=again == 31,
                                              flags=load_flag if again == 25 else 0))
        history.append(words)
    game.send('RRHK_MSG_RUN', run_payload(40, (0, *remote(40))))
    assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 40
    history.append((0, *remote(40)))
    check_digest(game, history, restarts, states)
    stop(game)
    code, result, text = game.finish()
    assert code == 0, text
    assert int(result['resets']) == 2 and int(result['silent']) == 16, result
    assert int(result['digest'], 16) == digest_of(history, restarts, states), result
    passed.append('driven: the match\'s state and a restart (a new shell, the session kept) run again by the guest after a '
                  'correction, digests equal')
    return passed


def chat_scenarios(executable: Path, out: Path) -> list[str]:
    passed = []

    def frames(game: Game, count: int, history: list, chats: list, systems: list, first: int = 0) -> None:
        """Runs frames live as a guest's worker would, keeping the CHAT_OUT lines that come between them."""
        for frame in range(first, first + count):
            while True:
                name, payload = game.receive()
                if name != 'RRHK_MSG_CHAT_OUT':
                    break
                chats.append(payload)
            assert name == 'RRHK_MSG_LOCAL', name
            got, word, system = struct.unpack('<IHH', payload)
            assert (got, word) == (frame, 0), (got, word, frame)
            systems.append(system)
            words = (*remote(frame)[:1], 0, 0, 0)
            game.send('RRHK_MSG_RUN', run_payload(frame, words))
            while True:
                name, payload = game.receive()
                if name != 'RRHK_MSG_CHAT_OUT':
                    break
                chats.append(payload)
            assert name == 'RRHK_MSG_DONE' and struct.unpack_from('<I', payload)[0] == frame, name
            history.append(words)

    # 13. A guest opens the chat with Y during frame 19 and sends a line twenty iterations later: the frames go on meanwhile
    # (no pause asked), Y's own text is not typed, the line is one CHAT_OUT; lines, phrases and the turn notices from the
    # worker are shown and the session goes on, digests equal.
    game = Game(executable, out, chat_at=20)
    setup(game, seat=1, guest=True)
    history, chats, systems = [], [], []
    frames(game, 60, history, chats, systems)
    assert systems == [0] * 60, systems
    assert chats == [bytes([0, 11]) + b'Hello there'], chats
    name = b'Alessandra Rossi'
    game.send('RRHK_MSG_CHAT_SHOW', bytes([0, len(name)]) + name + bytes([11]) + b'Hello there')
    game.send('RRHK_MSG_CHAT_SHOW', bytes([CONSTANTS['RRHK_PHRASE_AGAIN'], len(name)]) + name + bytes([0]))
    game.send('RRHK_MSG_NOTICE', struct.pack('<HB', CONSTANTS['RRHK_NOTICE_TURN'], len(name)) + name)
    game.send('RRHK_MSG_NOTICE', struct.pack('<HB', CONSTANTS['RRHK_NOTICE_YOUR_TURN'], 0))
    game.send('RRHK_MSG_NOTICE', struct.pack('<HB', CONSTANTS['RRHK_NOTICE_CHAT_SLOW'], 0))
    frames(game, 10, history, chats, systems, first=60)
    check_digest(game, history)
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and int(result['frames']) == 70, (code, result, text)
    passed.append('chat: Y opens the entry of a guest, the frames go on with no pause asked, one CHAT_OUT "Hello there"; '
                  'lines, a phrase and the turn notices shown, the session goes on, digests equal')

    # 14. A CHAT_SHOW that breaks its rules (a phrase that also carries text) ends the session, as any message would.
    game = Game(executable, out)
    setup(game)
    history = []
    for frame in range(5):
        live_frame(game, frame, (0, 0, 0, 0), history)
    game.send('RRHK_MSG_CHAT_SHOW', bytes([CONSTANTS['RRHK_PHRASE_GG'], 1]) + b'A' + bytes([1]) + b'x')
    code, result, text = game.finish()
    assert code == 0 and 'CHAT_SHOW broke the rules' in text, (code, result, text)
    passed.append('chat: a CHAT_SHOW that breaks its rules ends the session')
    return passed


def pad_key_scenarios(executable: Path, out: Path) -> list[str]:
    """A key of the machine on a control of the pad (HOST_KIT D48) in a session: the host's map, port by port, on every seat."""
    passed = []
    head = b'Retro-Recomp pad keys 1\n'
    files = {'host': head + b'p1_0=4\np2_6=224\n', 'guest': head + b'p1_0=5\np1_1=4\n', 'none': head}
    for name, data in files.items():
        (out / f'pad-keys-{name}.cfg').write_bytes(data)
    file_of = lambda name: out / f'pad-keys-{name}.cfg'
    host_lines = 'padkeys1=04\npadkeys2=000000000000e0\npadkeys3=\npadkeys4='

    def hello_options(game: Game) -> str:
        hello = game.expect('RRHK_MSG_HELLO')
        at = 13 + hello[12]
        length = struct.unpack_from('<H', hello, at)[0]
        game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
        return hello[at + 2:at + 2 + length].decode('ascii')

    def match(name: str, guest: bool, options: str, restart: bool = False, driven: bool = False) -> tuple[str, str, str]:
        game = Game(executable, out, pad_keys=file_of(name), driven=driven)
        said = hello_options(game)
        setup(game, seat=1 if guest else 0, guest=guest, options=options, depth=8)
        history: list = []
        for frame in range(60):
            # frame 40 is run again from the snapshot before it, as a correction does: a key held across it is the word's
            if frame == 40:
                game.send('RRHK_MSG_LOAD', struct.pack('<I', 38))
                for again in (38, 39):
                    game.send('RRHK_MSG_RUN', run_payload(again, history[again], silent=True))
            live_frame(game, frame, (0x80 if frame % 9 < 6 else 0, 0x42 if frame % 7 < 4 else 0, 0, 0), history, save=frame >= 30,
                       reset=restart and frame == 25)
        game.send('RRHK_MSG_DIGEST')
        digest = game.expect('RRHK_MSG_DIGEST_OF')
        assert game.quiet(0.1), 'the match did not go on'          # no RELAUNCH: the lines never differ from the baseline
        stop(game)
        code, result, text = game.finish()
        assert code == 0 and 'RELAUNCH' not in text, (code, text)
        return said, result['keys'], digest.hex()

    in_force = host_lines.replace('\n', ',').replace('=', ':')
    host = match('host', False, host_lines)
    assert host[0] == host_lines and host[1] == in_force, host
    guest = match('guest', True, host_lines)
    assert guest[0] == 'padkeys1=0504\npadkeys2=\npadkeys3=\npadkeys4=' and guest[1:] == host[1:], (guest, host)
    passed.append('pad keys: HELLO says this game\'s, the guest with other keys plays the host\'s, equal digests over a correction')
    for options in ('', 'padkeys1=\npadkeys2=\npadkeys3=\npadkeys4='):
        bare = match('guest', True, options)
        empty = match('none', False, options)
        assert bare[1] == 'padkeys1:,padkeys2:,padkeys3:,padkeys4:' and bare[1:] == empty[1:] and bare[2] != host[2], (bare, empty, host)
    passed.append('pad keys: no line or empty lines, a guest holds no key (never its own file\'s), as a host without any')
    lost = match('host', False, '')
    assert lost[1:] == empty[1:], (lost, empty)
    passed.append('pad keys: a host whose lines do not come back holds no key either, as its guests')
    for driven in (False, True):
        pair = [match('host', False, host_lines, True, driven), match('guest', True, host_lines, True, driven)]
        assert pair[0][1:] == pair[1][1:] and pair[0][1] == in_force, pair
    passed.append('pad keys: the same map after a restart for everyone, a driven machine\'s included')
    for value in ('4', '0g', '04' * 17, 'FF', '07', '0000000000000004'+'04'):
        game = Game(executable, out, pad_keys=file_of('none'))
        setup(game, seat=1, guest=True, options=f'padkeys1={value}')
        refused = game.expect('RRHK_MSG_REFUSED')
        code_refused, length = struct.unpack_from('<HB', refused)
        assert code_refused == CONSTANTS['RRHK_REFUSED_OPTION'] and refused[3:3 + length] == b'padkeys1', (value, refused)
        code, result, _text = game.finish()
        assert int(result['frames']) == 0, (code, result)
    game = Game(executable, out)      # a console: it knows no such line
    setup(game, options='padkeys1=')
    assert game.expect('RRHK_MSG_REFUSED')[3:] == b'padkeys1'
    game.finish()
    # A computer with an option of its own too (the Amiga's « cpu »): one text, each reader its lines; the match's map is not the host's file's.
    mine, room = 'padkeys1=0504\npadkeys2=\npadkeys3=\npadkeys4=', 'padkeys1=e0\npadkeys2=04\npadkeys3=\npadkeys4='
    room_result = room.replace('\n', ',').replace('=', ':')
    game = Game(executable, out, pad_keys=file_of('guest'), own_option=True, option_at=12)
    said = hello_options(game)
    assert said == mine + '\nspeed=1', said
    setup(game, options=room + '\nspeed=1')
    history = []
    for frame in range(12):
        live_frame(game, frame, (0x80, 0x80, 0, 0), history)
    payload = game.expect('RRHK_MSG_RELAUNCH')
    length = struct.unpack_from('<H', payload)[0]
    assert payload[2:2 + length].decode('ascii') == room + '\nspeed=2', payload
    assert game.quiet(0.3), 'a second RELAUNCH, or a frame after it'
    game.send('RRHK_MSG_STOP', struct.pack('<H', CONSTANTS['RRHK_STOP_RELAUNCH']))
    game.expect('RRHK_MSG_EXIT')
    code, result, text = game.finish()
    assert code == 0 and int(result['options']) == 1 and result['keys'] == room_result, (code, result, text)
    # The next launch: SETUP has the relaunch's text, whatever the order of its lines; the host plays it and asks nothing more.
    game = Game(executable, out, pad_keys=file_of('guest'), own_option=True)
    setup(game, options='speed=2\n' + room)
    history = []
    for frame in range(20):
        live_frame(game, frame, (0x80, 0x80, 0, 0), history)
    stop(game)                                                        # expects the EXIT next: a RELAUNCH before it fails here
    code, result, text = game.finish()
    assert code == 0 and 'RELAUNCH' not in text and result['keys'] == room_result, (code, result, text)
    passed.append("pad keys beside a machine's own option: one text in HELLO, each reader its lines, the host's change sends one RELAUNCH with the new "
                  "option and the match's map, the next launch asks nothing")
    for name, data in files.items():
        assert file_of(name).read_bytes() == data, name           # nobody writes it during a match
    passed.append('pad keys: an odd, long, non-hexadecimal value, a key or a control the machine has not and a console refuse the line by its name; the files are untouched')
    return passed


def precision_scenarios(executable: Path, out: Path) -> list[str]:
    """Precision mode in a match (G10, the lead's rule of 7 December 2026): the kit's own line « precision=0|1 » among the
    run-changing options. The host's value is every seat's, applied for the match only (a guest's saved choice is the same
    after it); a guest's press is refused; the host's press is kept and asks for the relaunch."""
    passed = []

    def hello_options(game: Game) -> str:
        hello = game.expect('RRHK_MSG_HELLO')
        at = 13 + hello[12]
        length = struct.unpack_from('<H', hello, at)[0]
        game.pending.insert(0, ('RRHK_MSG_HELLO', hello))
        return hello[at + 2:at + 2 + length].decode('ascii')

    # A guest whose own saved choice is OFF plays the host's ON, presses the row at frame 5 (refused, no RELAUNCH), and still has
    # OFF saved after the match: precision() was never called to keep anything.
    game = Game(executable, out, precision=0, precision_at=5)
    assert hello_options(game) == 'speed=1\nprecision=0'
    setup(game, seat=1, guest=True, options='speed=1\nprecision=1')
    history: list = []
    for frame in range(12):
        live_frame(game, frame, (0, *remote(frame)), history)
    check_digest(game, history)
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and 'RELAUNCH' not in text, (code, result, text)
    assert (result['precision'], result['saved'], result['saves'], result['refused']) == ('1', '0', '0', '1'), result
    passed.append("precision, guest: the host's ON for the match, its own press refused, its saved OFF unchanged after it")

    # The host presses the row at frame 6: its choice is kept (as alone) and the match asks to start again with it.
    game = Game(executable, out, precision=0, precision_at=6)
    setup(game, options=hello_options(game))
    history = []
    for frame in range(6):
        live_frame(game, frame, (0, *remote(frame)), history)
    payload = game.expect('RRHK_MSG_RELAUNCH')
    length = struct.unpack_from('<H', payload)[0]
    assert payload[2:2 + length] == b'speed=1\nprecision=1', payload
    game.send('RRHK_MSG_STOP', struct.pack('<H', CONSTANTS['RRHK_STOP_RELAUNCH']))
    game.expect('RRHK_MSG_EXIT')
    code, result, text = game.finish()
    assert code == 0 and (result['precision'], result['saved'], result['saves']) == ('1', '1', '1'), (code, result, text)
    # A value the kit does not know, or a precision line for a machine without the row, is refused as any option.
    for options, precise in (('speed=1\nprecision=2', 0), ('speed=1\nprecision=1', None)):
        game = Game(executable, out, precision=precise)
        setup(game, options=options)
        refused = game.expect('RRHK_MSG_REFUSED')
        assert struct.unpack_from('<H', refused)[0] == CONSTANTS['RRHK_REFUSED_OPTION'], refused
        assert refused[3:3 + refused[2]] == b'precision', refused
        game.finish()
    passed.append("precision, host: its press kept and a RELAUNCH with « precision=1 »; a bad value or no row refused")
    return passed


def late_scenarios(executable: Path, out: Path) -> list[str]:
    """Joining a match that runs, and watching one (session ABI 11): the host's game exports its state (EXPORT -> STATE_OUT,
    behind the kit's header); a late player's game takes it before SETUP (STATE_IN, RRHK_SETUP_LATE with the match token),
    checks every field before loading, catches up with silent RUNs and ends on the host's digests. A crafted image is refused
    with the machine untouched; a spectator (RRHK_SETUP_WATCH) runs the match and can be given a port."""
    from retrorecomp.netplay import session_pipe as wire
    passed = []
    token = 0x1122334455667788

    def take_image(game: Game) -> bytes:
        image, total = b'', None
        while total is None or len(image) < total:
            chunk = game.expect('RRHK_MSG_STATE_OUT')
            whole, offset, data = wire.parse_state_out(chunk)
            assert offset == len(image) and (total is None or whole == total), (offset, len(image), whole, total)
            total = whole
            image += data
        return image

    def late_game(image: bytes, setup_token: int, *, truncate: int = 0, portable: bool = False) -> Game:
        game = Game(executable, out, image=portable)
        hello = game.expect('RRHK_MSG_HELLO')
        assert struct.unpack_from('<H', hello)[0] == ABI
        frames = wire.state_in(image)
        if truncate:                                     # the image's chunks stop early: its total is never reached
            frames = frames[:-truncate]
        for item in frames:
            kind, size = struct.unpack_from('<HH', item)
            game.send('RRHK_MSG_STATE_IN', item[4:4 + size])
        text = b'speed=1'
        flags = CONSTANTS['RRHK_SETUP_GUEST'] | CONSTANTS['RRHK_SETUP_LATE']
        game.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', 1, 4, 0, flags, len(text)) + text + struct.pack('<Q', setup_token))
        return game

    # 1. The host runs 20 frames, exports the state before frame 20, plays on to 30; the late player loads it, runs 20..29
    # silently from the same words, and frame 30 live: both digests are the fold of the 31 frames.
    host = Game(executable, out)
    setup(host)
    history = []
    for frame in range(20):
        live_frame(host, frame, (0, *remote(frame)), history)
    host.send('RRHK_MSG_EXPORT', struct.pack('<IQ', 20, token))
    image = take_image(host)
    header = wire.state_header(image)
    assert header and header['frame'] == 20 and header['token'] == token and header['abi'] == ABI, header
    for frame in range(20, 30):
        live_frame(host, frame, (0, *remote(frame)), history)
    late = late_game(image, token)
    for frame in range(20, 30):
        late.send('RRHK_MSG_RUN', run_payload(frame, history[frame], silent=True))
    # Caught up, the late game reports its controls for frame 30, the first it runs live (its first own record): the LOCAL
    # it sent for frame 20 before the catch-up does not count.
    reported = None
    while reported != 30:
        reported = struct.unpack_from('<I', late.expect('RRHK_MSG_LOCAL'))[0]
        assert reported <= 30, reported
    for game in (host, late):
        game.send('RRHK_MSG_RUN', run_payload(30, (0, *remote(30))))
        assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 30
    history.append((0, *remote(30)))
    for game in (host, late):
        game.send('RRHK_MSG_DIGEST')
        frame, low, high = struct.unpack('<III', game.expect('RRHK_MSG_DIGEST_OF'))
        assert frame == 30 and (low | high << 32) == digest_of(history), (frame, 'digest differs from the fold')
    for game in (host, late):
        stop(game)
        code, result, text = game.finish()
        assert code == 0 and int(result['digest'], 16) == digest_of(history), (code, result, text)
    passed.append('late join: the host exports the state before frame 20 (header: ABI, frame, token), the late player loads '
                  'it, catches up 20..29 silently and ends on the host\'s digests at frame 30')

    # 1b. A late join, then the host's restart for everyone (RUN_RESET before frame 31 on both seats): the late player restarts
    # in place as the host does, and both end on the same digests (a machine whose restart goes back to a snapshot of its own
    # first frame relaunches the match instead: the worker's late_join.RESTART_FROM_BOOT).
    host = Game(executable, out)
    setup(host)
    history = []
    for frame in range(20):
        live_frame(host, frame, (0, *remote(frame)), history)
    host.send('RRHK_MSG_EXPORT', struct.pack('<IQ', 20, token))
    image = take_image(host)
    for frame in range(20, 31):
        live_frame(host, frame, (0, *remote(frame)), history)
    late = late_game(image, token)
    for frame in range(20, 31):
        late.send('RRHK_MSG_RUN', run_payload(frame, history[frame], silent=frame < 30))
    assert struct.unpack_from('<I', late.expect('RRHK_MSG_DONE'))[0] == 30
    for game in (host, late):
        game.send('RRHK_MSG_RUN', run_payload(31, (0, *remote(31)), reset=True))
        assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 31
    history.append((0, *remote(31)))
    for game in (host, late):
        check_digest(game, history, restarts=(31,))
        stop(game)
        code, result, _text = game.finish()
        assert code == 0 and int(result['digest'], 16) == digest_of(history, restarts=(31,)), (code, result)
    passed.append('late join then restart: the host restarts everyone before frame 31, the late player restarts in place too, '
                  'both end on the same digests')

    # 2. Crafted images: a wrong token, a changed byte, a truncated image, random bytes, another machine's name, a length
    # beyond its bound: every one is refused at SETUP (REFUSED_SNAPSHOT « late »), no frame runs.
    head = wire.STATE_HEADER + image[32]
    other = bytearray(image)
    other[33] ^= 0x20                                   # the machine's name, one letter changed
    beyond = bytearray(image)
    struct.pack_into('<I', beyond, 16, struct.unpack_from('<I', image, 12)[0] + 1)
    flipped = bytearray(image)
    flipped[head + 3] ^= 0x01
    cases = {'wrong token': (image, token + 1, 0), 'a changed byte': (bytes(flipped), token, 0),
             'truncated': (image, token, 1), 'random bytes': (bytes((i * 151 + 7) & 0xff for i in range(len(image))), token, 0),
             'another machine': (bytes(other), token, 0), 'beyond its bound': (bytes(beyond), token, 0)}
    for label, (data, setup_token, truncate) in cases.items():
        if truncate and len(wire.state_in(data)) < 2:
            data = data + bytes(wire.SAVE_CHUNK)        # long enough to be cut: still a broken image
        game = late_game(data, setup_token, truncate=truncate)
        refused = game.expect('RRHK_MSG_REFUSED')
        assert struct.unpack_from('<H', refused)[0] == CONSTANTS['RRHK_REFUSED_SNAPSHOT'], (label, refused)
        code, result, text = game.finish()
        assert int(result.get('frames', 0)) == 0 and 'the setup was refused' in text, (label, code, result, text)
    passed.append('late join: a wrong token, a changed byte, a truncated image, random bytes, another machine and a length '
                  'beyond the bound are all refused at SETUP, the machine untouched')

    # 3. A late SETUP with no image, and an image with no late SETUP: refused.
    game = Game(executable, out)
    game.expect('RRHK_MSG_HELLO')
    flags = CONSTANTS['RRHK_SETUP_GUEST'] | CONSTANTS['RRHK_SETUP_LATE']
    game.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', 1, 4, 0, flags, 0) + struct.pack('<Q', token))
    assert struct.unpack_from('<H', game.expect('RRHK_MSG_REFUSED'))[0] == CONSTANTS['RRHK_REFUSED_COMMAND']
    game.finish()
    game = Game(executable, out)
    game.expect('RRHK_MSG_HELLO')
    for item in wire.state_in(image):
        game.send('RRHK_MSG_STATE_IN', item[4:])
    game.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', 1, 4, 0, CONSTANTS['RRHK_SETUP_GUEST'], 0))
    assert struct.unpack_from('<H', game.expect('RRHK_MSG_REFUSED'))[0] == CONSTANTS['RRHK_REFUSED_COMMAND']
    game.finish()
    passed.append('late join: a late SETUP without an image, and an image without a late SETUP, are refused')

    # 4. EXPORT of a frame the game holds no snapshot of: refused, the match goes on. A guest asked to export: the session ends.
    game = Game(executable, out)
    setup(game, depth=8)
    history = []
    for frame in range(12):
        game_words = (0, *remote(frame))
        if frame >= 4:
            game.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
        live_frame(game, frame, game_words, history)
    game.send('RRHK_MSG_EXPORT', struct.pack('<IQ', 2, token))          # before the ring's first snapshot
    assert struct.unpack_from('<H', game.expect('RRHK_MSG_REFUSED'))[0] == CONSTANTS['RRHK_REFUSED_SNAPSHOT']
    game.send('RRHK_MSG_EXPORT', struct.pack('<IQ', 9, token))          # the ring's snapshot of frame 9
    ring_image = take_image(game)
    assert wire.state_header(ring_image)['frame'] == 9
    live_frame(game, 12, (0, *remote(12)), history)
    stop(game)
    code, result, _text = game.finish()
    assert code == 0 and int(result['frames']) == 13, result
    game = Game(executable, out)
    setup(game, seat=1, guest=True)
    live_frame(game, 0, (0, 0, 0, 0), [])
    game.send('RRHK_MSG_EXPORT', struct.pack('<IQ', 1, token))
    assert struct.unpack_from('<H', game.expect('RRHK_MSG_REFUSED'))[0] == CONSTANTS['RRHK_REFUSED_SNAPSHOT']
    code, result, text = game.finish()
    assert 'the state could not be sent' in text, text
    passed.append('export: a frame with no snapshot is refused and the match goes on; the ring\'s snapshot of frame 9 is '
                  'sent; a guest asked to export ends its session')

    # 5. A spectator: SETUP_WATCH on seat 0xff runs the match from the RUNs (its LOCALs count for nothing), and NOTICE_SEAT
    # gives it a port: the digests follow the fold all along.
    game = Game(executable, out)
    game.expect('RRHK_MSG_HELLO')
    flags = CONSTANTS['RRHK_SETUP_GUEST'] | CONSTANTS['RRHK_SETUP_WATCH']
    game.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', 0xff, 4, 0, flags, 0))
    history = []
    for frame in range(10):
        live_frame(game, frame, (0, *remote(frame)), history)
    game.send('RRHK_MSG_NOTICE', struct.pack('<HB', CONSTANTS['RRHK_NOTICE_SEAT'], 1) + b'2')
    for frame in range(10, 16):
        live_frame(game, frame, (0, *remote(frame)), history)
    check_digest(game, history)
    stop(game)
    code, result, _text = game.finish()
    assert code == 0 and int(result['digest'], 16) == digest_of(history), result
    passed.append('watching: a spectator\'s game runs the match from the RUNs, is given port 2 by NOTICE_SEAT, digests equal')

    # 6. A machine whose late-join state is not its snapshot (image_*, SESSION_FAKE_IMAGE: "IMG1" and the state, which snap_load
    # refuses). HELLO says the image's bound; the live export and the late load go through image_save / image_load and end on
    # the host's digests; the six damaged images are refused on this path too; the export of an old ring frame brings the live
    # state back exactly (its digest before and after), and that image loads as the ring frame's state.
    host = Game(executable, out, image=True)
    hello = host.expect('RRHK_MSG_HELLO')
    name_length = hello[12]
    options_length = struct.unpack_from('<H', hello, 13 + name_length)[0]
    tail = hello[15 + name_length + options_length:]
    assert len(tail) == 9 and struct.unpack_from('<I', tail, 5)[0] > struct.unpack_from('<I', hello, 4)[0], tail.hex()
    host.send('RRHK_MSG_SETUP', struct.pack('<BBBBH', 0, 4, 8, 0, 7) + b'speed=1')
    history = []
    for frame in range(20):
        if frame >= 10:
            host.send('RRHK_MSG_SAVE', struct.pack('<I', frame))
        live_frame(host, frame, (0, *remote(frame)), history)
    host.send('RRHK_MSG_DIGEST')
    before = struct.unpack('<IQ', host.expect('RRHK_MSG_DIGEST_OF'))
    host.send('RRHK_MSG_EXPORT', struct.pack('<IQ', 15, token))          # an old ring frame, through image_save
    old = take_image(host)
    host.send('RRHK_MSG_DIGEST')
    after = struct.unpack('<IQ', host.expect('RRHK_MSG_DIGEST_OF'))
    assert before == after, (before, after)                              # the live state came back exactly
    assert wire.state_header(old)['frame'] == 15 and old[wire.STATE_HEADER + old[32]:][:4] == b'IMG1'
    host.send('RRHK_MSG_EXPORT', struct.pack('<IQ', 20, token))          # the live frame, through image_save
    image = take_image(host)
    for frame in range(20, 30):
        live_frame(host, frame, (0, *remote(frame)), history)
    late = late_game(image, token, portable=True)
    for frame in range(20, 30):
        late.send('RRHK_MSG_RUN', run_payload(frame, history[frame], silent=True))
    for game in (host, late):
        game.send('RRHK_MSG_RUN', run_payload(30, (0, *remote(30))))
        assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 30
    history.append((0, *remote(30)))
    for game in (host, late):
        check_digest(game, history)
        stop(game)
        code, result, _text = game.finish()
        assert code == 0 and int(result['digest'], 16) == digest_of(history), (code, result)
    # the ring frame's image loads as that frame's state: its first silent frames are the host's from frame 15
    replay = late_game(old, token, portable=True)
    for frame in range(15, 30):
        replay.send('RRHK_MSG_RUN', run_payload(frame, history[frame], silent=True))
    replay.send('RRHK_MSG_RUN', run_payload(30, history[30]))
    assert struct.unpack_from('<I', replay.expect('RRHK_MSG_DONE'))[0] == 30
    check_digest(replay, history)
    stop(replay)
    replay.finish()
    # an image only image_load takes is refused by a machine without the hook (its snap_load): the paths never mix
    plain = late_game(image, token)
    assert struct.unpack_from('<H', plain.expect('RRHK_MSG_REFUSED'))[0] == CONSTANTS['RRHK_REFUSED_SNAPSHOT']
    plain.finish()
    head = wire.STATE_HEADER + image[32]
    other = bytearray(image)
    other[33] ^= 0x20
    beyond = bytearray(image)
    struct.pack_into('<I', beyond, 16, struct.unpack_from('<I', image, 12)[0] + 1)
    flipped = bytearray(image)
    flipped[head + 3] ^= 0x01
    for label, (data, setup_token, truncate) in {
            'wrong token': (image, token + 1, 0), 'a changed byte': (bytes(flipped), token, 0),
            'truncated': (image + bytes(wire.SAVE_CHUNK), token, 1),
            'random bytes': (bytes((i * 151 + 7) & 0xff for i in range(len(image))), token, 0),
            'another machine': (bytes(other), token, 0), 'beyond its bound': (bytes(beyond), token, 0)}.items():
        game = late_game(data, setup_token, truncate=truncate, portable=True)
        refused = game.expect('RRHK_MSG_REFUSED')
        assert struct.unpack_from('<H', refused)[0] == CONSTANTS['RRHK_REFUSED_SNAPSHOT'], (label, refused)
        code, result, text = game.finish()
        assert int(result.get('frames', 0)) == 0 and 'the setup was refused' in text, (label, code, result, text)
    passed.append('image hook: HELLO says the image\'s bound; the live export and the late load go through image_*, ending on '
                  'the host\'s digests; an old ring frame\'s export brings the live state back exactly and loads as that frame; '
                  'a machine without the hook refuses that image; the six damaged images are refused on this path too')
    return passed


def hub_scenarios(executable: Path, out: Path) -> list[str]:
    """D67 (15 December 2026): F2's tiles at their fullest, the host of a match in turns on a machine with two pages of its own: Controls,
    Display, Options, the two pages, Chat, Pass, Give, Everyone at once, Restart, Help, Quit. Two lines are shown, the rest scrolls; the
    pictures of the first and the last tile are saved in <output>/hub for a look by eye (nothing is read from them)."""
    shots = out / 'hub'
    shots.mkdir(parents=True, exist_ok=True)
    for old in shots.glob('*.bmp'):
        old.unlink()
    game = Game(executable, out, hub_at=6, hub_shot=shots)
    setup(game, seat=0)
    names = [b'Arthur', b'Nadia']
    game.send('RRHK_MSG_TURNS', bytes([CONSTANTS['RRHK_SHARING_TURNS'], 0, len(names)]) + b''.join(bytes([len(n)]) + n for n in names))
    history = []
    for frame in range(6):
        live_frame(game, frame, (0, *remote(frame)), history)
    frame, _word, system = struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))
    assert (frame, system) == (6, CONSTANTS['RRHK_SYS_PAUSE']), (frame, system)      # the tiles open: a pause for everyone
    game.send('RRHK_MSG_PAUSE', bytes([1, len(names[0])]) + names[0])
    frame, _word, system = struct.unpack('<IHH', game.expect('RRHK_MSG_LOCAL'))
    assert (frame, system) == (6, 0), (frame, system)                                   # closed again
    game.send('RRHK_MSG_PAUSE', bytes([0, 0]))
    game.send('RRHK_MSG_RUN', run_payload(6, (0, *remote(6))))
    assert struct.unpack_from('<I', game.expect('RRHK_MSG_DONE'))[0] == 6
    stop(game)
    code, result, text = game.finish()
    assert code == 0 and result['hub'] == '4+4+4', (code, result.get('hub'), text[-600:])
    # D68 (Arthur, 15 December 2026: framing in a match too, on each PC for itself, display only): the line under the Display tile is
    # there and Ctrl+F4 frames as out of a match (the fake's picture fills the screen: nothing to frame); the match goes on as before
    said = result['frame_said'].replace('_', ' ')
    assert result['frame_note'] == '1' and (said.startswith('Framed') or said == 'Nothing to frame on this screen'), (result.get('frame_note'), said)
    assert result['fast_refused'] == '1', text[-600:]
    assert (shots / 'hub-first.bmp').is_file() and (shots / 'hub-last.bmp').is_file(), sorted(p.name for p in shots.iterdir())
    return ['F2 tiles at their fullest (the host of a match in turns, two pages of its own): 12 tiles, two lines shown of 4 + 4 + 4, '
            'the last reached from the first; pictures in ' + shots.name]


def run_checks(out: Path) -> tuple[int, str, float]:
    started = time.perf_counter()
    try:
        executable = build(out)
        lines = scenarios(executable, out) + pad_key_scenarios(executable, out) + hub_scenarios(executable, out)
    except Exception as error:   # report, do not hide
        import traceback
        return 1, f'FAIL: {error}\n{traceback.format_exc()}', time.perf_counter() - started
    return 0, '\n'.join(lines) + f'\nPASS: {len(lines)} scenarios', time.perf_counter() - started


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--output', type=Path, default=ROOT / '.build/hostkit-session-selftest')
    args = parser.parse_args()
    reason = ready()
    if reason:
        print('skipped:', reason)
        return 0
    code, output, seconds = run_checks(args.output.resolve())
    print(f'exit {code}, {seconds:.1f} s\n{output.strip()}')
    return code


if __name__ == '__main__':
    sys.exit(main())
