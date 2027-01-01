"""One game executable started in a session: its two anonymous pipes, a reader thread, its end.

The game inherits exactly two handles (Windows) or file descriptors (POSIX) and learns them from
RETRORECOMP_NETPLAY_PIPE="<in>,<out>" (`native/hostkit/hostkit_session.h`). Nothing has a name another program
could open, and nothing is a socket. The reader thread blocks in a read of the pipe and hands whole messages to
the driver's sink; None is handed once, when the game closed its end or broke the rules.

A game may be started before its driver exists (`hold`): its messages are kept, in order, until `attach` hands them all over, so
a host can read its game's HELLO (`wait_hello`) before it says which tier the match is on. The game itself waits for its SETUP.

Where a process cannot start the game itself (the Android app opens it), a subclass replaces `_start`, and `_connect` when its pipes open
late, and is given to the worker (`worker.run_worker`'s `game`).
"""
from __future__ import annotations

import os
from pathlib import Path
import subprocess
import threading
import time
from typing import Callable

from .. import run_priority
from . import session_pipe as pipe

# A hidden-window test run (the conversion's checks) is never a session: the kit ignores the pipes there. The others are the
# converter's own check switches that change what a game computes (the reference engine of the Master System, the interpreter of
# the Mega Drive and the Super Nintendo, the Game Boy Advance's fixed clock and self-healing recompiler): one left in a player's
# environment would make that seat differ from the others, so a match never passes them on (the GBA sets its clock from the
# session's itself).
# RETRO_RECOMP_SETTINGS (custom settings per game, game_profiles.py) is one of them: every seat keeps the machine's settings.
NEVER_IN_A_SESSION = ('RETRORECOMP_HOST_TEST_FRAMES', 'SMSRECOMP_REFERENCE', 'GENESIS_FORCE_INTERP', 'SNESRECOMP_LLE_BOUNCE',
                      'RR_SNES_FORCE_INTERP', 'GBARECOMP_RTC_GUEST_EPOCH', 'GBARECOMP_SELFHEAL_RECOMPILE',
                      'RETRO_RECOMP_SETTINGS')


def _allow_foreground() -> None:
    """Windows: lets the game about to start take the foreground (its window then has the keyboard and the pads, as a game
    the player opened does). A process may only pass on a right it has: from a background worker this does nothing, and it
    is never an error."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        ctypes.windll.user32.AllowSetForegroundWindow(-1)      # ASFW_ANY
    except (AttributeError, OSError):
        pass


class SessionGame:
    _closed = _finished = False         # `close_pipe` and `finish` were called: pipes that open after that are closed at once

    def __init__(self, executable: Path, cwd: Path | None = None, env: dict | None = None,
                 stdout: Path | None = None, stderr: Path | None = None, arguments: tuple = ()):
        """Starts the game. `env` is added to this process's environment; `stdout` and `stderr` are files the
        game's own lines go to (nowhere when None: the pipes of the session are the only link that matters); `arguments`
        its command line (`launch.game_arguments`: a guest started in the host's machine)."""
        environment = dict(os.environ)
        environment.pop(pipe.LINK_ENV, None)       # a link match is the worker's to say (its game config), never inherited
        environment.pop(pipe.HOST_ENV, None)       # so is which game is the host's
        environment.update(env or {})
        for name in NEVER_IN_A_SESSION:
            environment.pop(name, None)
        self.executable = Path(executable)
        self.log_path = Path(stderr) if stderr is not None else None      # the game's own lines (game_logs), or none
        self.broken: str | None = None
        self._lock = threading.Lock()
        self._sink: Callable | None = None
        self._held: list | None = None              # `hold`: the messages that came before a sink was attached
        self._first = threading.Event()             # the HELLO (or the end) is among the held messages
        self._reading = False
        self._deliver_lock = threading.Lock()
        self._start(arguments, Path(cwd) if cwd else self.executable.parent, environment, stdout, stderr)

    def _start(self, arguments: tuple, cwd: Path, environment: dict, stdout: Path | None, stderr: Path | None) -> None:
        """Opens the two pipes and starts the game: the one part a subclass may replace. It sets

        * `self._write` and `self._read`: this side's two file descriptors, both blocking; this class closes them. Where they open later
          than the game is asked for, it leaves them None and `_connect` gives them;
        * `self.process`: `poll()` (None while the game runs), `wait(timeout=seconds)` (the exit code, or subprocess.TimeoutExpired) and
          `kill()`, which may be called from several threads and on a game that has ended.

        `environment` is the game's whole environment, without the pipes' own variable (`pipe.ENV`), which is this method's to add; the
        other rules (`NEVER_IN_A_SESSION`) are already applied. `stdout` and `stderr` are paths, None for nowhere, the same path for one
        file. It returns without waiting for the game, and when it raises it leaves nothing open."""
        game_in, self._write = os.pipe()
        self._read, game_out = os.pipe()
        files = []
        try:
            outputs = {}
            for key, path in (('stdout', stdout), ('stderr', stderr)):
                if path is None:
                    outputs[key] = subprocess.DEVNULL
                elif key == 'stderr' and stdout is not None and Path(path) == Path(stdout):
                    outputs[key] = subprocess.STDOUT         # one file for both: opened once
                else:
                    files.append(open(path, 'wb'))
                    outputs[key] = files[-1]
            kwargs = dict(cwd=cwd, env=environment, stdin=subprocess.DEVNULL, **outputs)
            if os.name == 'nt':
                import msvcrt
                handles = [msvcrt.get_osfhandle(game_in), msvcrt.get_osfhandle(game_out)]
                for handle in handles:
                    os.set_handle_inheritable(handle, True)
                environment[pipe.ENV] = f'{handles[0]},{handles[1]}'
                info = subprocess.STARTUPINFO()
                info.lpAttributeList = {'handle_list': handles}      # these two and no other handle of the converter
                kwargs.update(startupinfo=info, close_fds=True,
                              creationflags=subprocess.CREATE_NO_WINDOW | run_priority.player_flags())
            else:
                environment[pipe.ENV] = f'{game_in},{game_out}'
                kwargs.update(pass_fds=(game_in, game_out))
            _allow_foreground()
            self.process = subprocess.Popen([str(self.executable), *map(str, arguments)], **kwargs)
        except BaseException:
            for descriptor in (self._write, self._read):
                os.close(descriptor)
            self._write = self._read = None
            raise
        finally:
            os.close(game_in)
            os.close(game_out)
            for handle in files:
                handle.close()

    def _connect(self) -> None:
        """Called once on the reader's thread before its first read, for a subclass whose pipes open late: it may wait there, and ends with
        `_connected`. Until then `send` answers False. When it raises, whatever it raises, the game has ended."""

    def _connected(self, write: int, read: int) -> None:
        """The two descriptors of a game that opened late. One that was told to stop meanwhile finds its input closed, as any game does."""
        with self._lock:
            if not self._finished:
                self._read = read
            if not self._closed:
                self._write = write
            unused = [fd for fd, late in ((write, self._closed), (read, self._finished)) if late]
        for descriptor in unused:
            os.close(descriptor)

    def attach(self, sink: Callable[[tuple[int, bytes] | None], None]) -> None:
        """Messages go to `sink` from now on, in order, from a thread of this game; None once, at the end."""
        with self._deliver_lock:
            held, self._held = self._held, None
            self._sink = sink
            for message in held or ():              # in order, before anything that comes next (the reader waits for this lock)
                sink(message)
            reading, self._reading = self._reading, True
        if not reading:
            threading.Thread(target=self._reader, name='netplay-game-pipe', daemon=True).start()

    def hold(self) -> None:
        """Starts reading the game's messages and keeps them for `attach` (once, before `attach`)."""
        with self._deliver_lock:
            if self._reading or self._sink is not None:
                raise RuntimeError('the game is already being read')
            self._held, self._reading = [], True
        threading.Thread(target=self._reader, name='netplay-game-pipe', daemon=True).start()

    def wait_hello(self, timeout: float) -> pipe.Hello | None:
        """The game's HELLO once it came (the game was started with `hold`), or None: too late, the game ended, or a HELLO that
        is not one. The message stays held for the driver, which judges it again."""
        if not self._first.wait(timeout):
            return None
        with self._deliver_lock:
            for message in self._held or ():
                if message is not None and message[0] == pipe.MSG_HELLO:
                    try:
                        return pipe.parse_hello(message[1])
                    except pipe.Broken:
                        return None
        return None

    def answered(self) -> bool:
        """Something came from the game (started with `hold`): a message, or the end of its pipe. Not `alive`: a game that stops closes its pipe
        a few milliseconds before its process counts as ended (every time on Windows)."""
        return self._first.is_set()

    def wait_save(self, size: int, timeout: float) -> bytes | None:
        """The game's save image (its SAVE_OUT messages after its HELLO, `size` bytes in all), or None: too late, broken, or
        another size. The messages stay held for the driver, which ignores them."""
        if size <= 0:
            return b''
        deadline = time.monotonic() + timeout
        while True:
            with self._deliver_lock:
                data, ended = bytearray(), False
                for message in self._held or ():
                    if message is None:
                        ended = True
                    elif message[0] == pipe.MSG_SAVE_OUT:
                        try:
                            offset, chunk = pipe.parse_save_out(message[1])
                        except pipe.Broken:
                            return None
                        if offset != len(data) or len(data) + len(chunk) > size:
                            return None
                        data += chunk
            if len(data) == size:
                return bytes(data)
            if ended or self._closed or time.monotonic() >= deadline:
                return None
            time.sleep(0.01)

    def _give(self, message) -> None:
        with self._deliver_lock:
            if self._held is not None:
                self._held.append(message)
                if message is None or message[0] == pipe.MSG_HELLO:
                    self._first.set()
                return
            sink = self._sink
        sink(message)

    def _reader(self):
        reader = pipe.MessageReader()
        try:
            self._connect()
        except Exception as error:          # a subclass's own code: its end is told as any other, or a room would wait for it
            self.broken = f'the game could not be reached: {error}'
            self._fault('reaching a game', error)
        while True:
            try:
                descriptor = self._read                 # None: never connected, or `finish` closed it
                chunk = os.read(descriptor, 4096) if descriptor is not None else b''       # blocks: no polling
            except OSError:
                chunk = b''
            if not chunk:
                break
            try:
                messages = reader.feed(chunk)
            except pipe.Broken as error:
                self.broken = str(error)
                break
            for message in messages:
                self._give(message)
        self._give(None)

    def send(self, data: bytes) -> bool:
        """False when the game is gone (its end of the pipe is closed)."""
        with self._lock:
            if self._write is None:
                return False
            try:
                os.write(self._write, data)
                return True
            except OSError:
                return False

    def alive(self) -> bool:
        return self.process.poll() is None

    def close_pipe(self) -> None:
        with self._lock:
            self._closed = True
            if self._write is not None:
                try:
                    os.close(self._write)
                except OSError:
                    pass
                self._write = None

    @staticmethod
    def _fault(where: str, error: BaseException, *expected) -> None:
        from ..game_logs import swallowed
        swallowed(where, error, *expected)

    def kill(self) -> None:
        """Ends the game, whatever state it is in. Never raises: `process` may be a subclass's own."""
        try:
            self.process.kill()
        except Exception as error:
            self._fault('ending a game', error)

    def give_up(self) -> None:
        """The launch this game was opened for is off: it is ended, and whoever waits for its first words waits no more. Any thread;
        `finish` is still to be called."""
        self.close_pipe()
        self.kill()
        self._first.set()

    def finish(self, timeout: float = 10.0) -> int | None:
        """Closes the worker's end and waits for the game; a game still there after `timeout` is ended. Its exit code, or
        None when even the ended game is not gone 5 s later (a loaded PC: suite 45, 7 Dec 2026). Never raises: a game slow to
        close must not turn a match that ended into a fault of its driver."""
        self.close_pipe()
        code = None                     # still None after both waits: killed, and the system takes it when it can
        for seconds in (timeout, 5):
            try:
                code = self.process.wait(timeout=seconds)
                break
            except Exception as error:
                self._fault('waiting for a game', error, subprocess.TimeoutExpired)
                self.kill()
        with self._lock:
            self._finished = True
            descriptor, self._read = self._read, None
        if descriptor is not None:
            try:
                os.close(descriptor)
            except OSError:
                pass
        return code
