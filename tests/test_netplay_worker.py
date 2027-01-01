"""The netplay worker's parts that need no compiler (retrorecomp/netplay, multiplayer stage 1b).

The channel between the converter and a worker process (framing, bounds), the scripted controls, the time sync
controller on made-up time (noise, a hitch, a real drift in a closed loop), the star and the boot digest with lockstep
drivers over a pure-Python game that speaks the pipe's protocol (three seats through the host with loss and jitter, a
launch refused for another boot state), and a real worker process started the way the converter starts it (a bad
config is reported and exits 2; the channel closing before the config is not a hang). The matches with the C fake game
and real worker processes are in tests/test_netplay_lockstep.py. No ROM, no visible window, no socket."""
import io
import json
from pathlib import Path
import os
import queue
import random
import struct
import subprocess
import sys
import threading
import time
from types import SimpleNamespace
import unittest
from unittest import mock

from retrorecomp.netplay import (LinkSimulator, LockstepDriver, PaceController, Settings, WorkerProcess, control,
                                 input_records as wire, scripted_inputs, session_pipe as pipe, worker_channel as channel)
from retrorecomp.netplay.session_game import SessionGame

ROOT = Path(__file__).resolve().parents[1]


class ChannelTests(unittest.TestCase):
    def test_messages_are_framed_one_byte_at_a_time_and_bounded(self):
        reader = channel.Reader()
        data = channel.frame(channel.CONFIG, b'{}') + channel.frame(channel.NET_IN, b'\x01abc') + channel.frame(channel.CALL, b'')
        got = []
        for index in range(len(data)):
            got += reader.feed(data[index:index + 1])
        self.assertEqual(got, [(channel.CONFIG, b'{}'), (channel.NET_IN, b'\x01abc'), (channel.CALL, b'')])
        with self.assertRaises(channel.Broken):
            channel.Reader().feed(struct.pack('<BI', 99, 0))                    # an unknown kind
        with self.assertRaises(channel.Broken):
            channel.Reader().feed(struct.pack('<BI', channel.CALL, channel.MAX_PAYLOAD + 1))
        with self.assertRaises(ValueError):
            channel.frame(channel.STATUS, b'\0' * (channel.MAX_PAYLOAD + 1))

    def test_a_writer_survives_the_other_end_going_away(self):
        read, write = os.pipe()
        writer = channel.Writer(write)
        self.assertTrue(writer.send(channel.STATUS, b'{}'))
        self.assertEqual(os.read(read, 100), channel.frame(channel.STATUS, b'{}'))
        os.close(read)
        self.assertFalse(writer.send(channel.STATUS, b'{}'))
        self.assertTrue(writer.closed)
        self.assertFalse(writer.send(channel.STATUS, b'{}'))
        os.close(write)


class ScriptedInputsTests(unittest.TestCase):
    def test_a_script_is_a_function_of_the_frame_and_ignores_the_games_system_bits(self):
        source = scripted_inputs.local_source({'kind': 'pad', 'seat': 1})
        self.assertEqual(source(7, 0xffff, pipe.SYS_PAUSE), (scripted_inputs.pad(1, 7), 0))
        self.assertEqual(source(7, 0, 0), source(7, 0xaaaa, 0))
        self.assertNotEqual(source(7, 0, 0)[0], source(8, 0, 0)[0])
        paused = scripted_inputs.local_source({'kind': 'pad', 'seat': 2, 'pause_from': 60})
        self.assertEqual((paused(59, 0, 0)[1], paused(60, 0, 0)[1]), (0, pipe.SYS_PAUSE))
        menu = scripted_inputs.local_source({'kind': 'pad', 'seat': 0, 'system': 'game'})
        self.assertEqual(menu(3, 0, pipe.SYS_PAUSE)[1], pipe.SYS_PAUSE)
        random_pad = scripted_inputs.local_source({'kind': 'random', 'seat': 0})
        self.assertEqual(random_pad(5, 0, 0), random_pad(11, 0, 0))             # held 12 frames
        self.assertIsNone(scripted_inputs.local_source(None))
        with self.assertRaises(ValueError):
            scripted_inputs.local_source({'kind': 'nothing'})

    def test_the_words_filter_changes_one_word_of_one_frame(self):
        tamper = scripted_inputs.words_filter({'kind': 'xor', 'frame': 77, 'port': 1, 'mask': 0x40})
        self.assertEqual(tamper(76, (1, 2, 3)), (1, 2, 3))
        self.assertEqual(tamper(77, (1, 2, 3)), (1, 2 ^ 0x40, 3))
        self.assertIsNone(scripted_inputs.words_filter(None))


class TimeSyncTests(unittest.TestCase):
    """The controller on time the test makes up: samples arrive 60 times a second, updates four times a second."""

    @staticmethod
    def run_loop(seconds, advantage_at, noise=0.0, deadband=0.5, seed=3, drift_ppm=None):
        """`advantage_at(t)`: the true advantage in frames; with `drift_ppm`, instead a plant: the advantage grows by
        what the seat's clock gains on the other and shrinks by the pace the controller asked for."""
        chance = random.Random(seed)
        controller = PaceController(deadband=deadband)
        advantage, history, peak = 0.0, [], 0.0
        for step in range(int(seconds * 60)):
            now = step / 60.0
            if drift_ppm is not None:
                advantage += (drift_ppm - controller.ppm) * 1e-6 * 60 / 60.0      # frames gained in 1/60 s
                advantage = min(advantage, 20.0)
                seen = advantage
            else:
                seen = advantage_at(now)
            peak = max(peak, seen)
            controller.observe(0, now, seen + chance.uniform(-noise, noise))
            if step % 15 == 14:
                new = controller.update(now)
                if new is not None:
                    history.append((round(now, 2), new))
        return controller, history, peak

    def test_noise_around_a_steady_advantage_changes_nothing(self):
        for steady in (0.0, 0.2, -2.0):
            controller, history, _ = self.run_loop(600, lambda _t, steady=steady: steady, noise=1.3)
            self.assertEqual(history, [], steady)
            self.assertEqual(controller.ppm, 0)

    def test_a_steady_lead_steps_the_pace_up_one_step_per_hold_and_back_down(self):
        controller = PaceController()
        times = []
        for step in range(60 * 30):
            now = step / 60.0
            controller.observe(0, now, 1.5)             # a seat that stays 1.5 frames ahead
            if step % 15 == 14 and (new := controller.update(now)) is not None:
                times.append((round(now, 2), new))
        self.assertEqual([ppm for _t, ppm in times], [2500, 5000])      # pace_for(1.5 - 0.15) = 5000, one step each
        gaps = [b[0] - a[0] for a, b in zip(times, times[1:])]
        self.assertTrue(all(gap >= controller.hold for gap in gaps), gaps)
        for step in range(60 * 30, 60 * 60):            # then level with the other seat
            now = step / 60.0
            controller.observe(0, now, 0.0)
            if step % 15 == 14 and (new := controller.update(now)) is not None:
                times.append((round(now, 2), new))
        self.assertEqual([ppm for _t, ppm in times[2:]], [2500, 0])
        self.assertEqual(controller.ppm, 0)
        self.assertTrue(all(0 <= ppm <= pipe.PACE_LIMIT for _t, ppm in times))

    def test_a_lead_of_a_frame_that_goes_away_is_answered_once_and_released(self):
        # A game that hitches ahead by nine tenths of a frame for half a minute is really ahead: the pace answers in one step and comes
        # back when the lead is gone, in two changes, not one for every noisy sample.
        controller, history, _ = self.run_loop(120, lambda t: 0.9 if 40 <= t < 70 else 0.0, noise=1.2)
        self.assertEqual([ppm for _when, ppm in history], [2500, 0])
        self.assertTrue(40 <= history[0][0] <= 46 and 70 <= history[1][0] <= 76, history)

    def test_real_drift_of_half_a_per_cent_is_followed_and_the_gap_stays_bounded(self):
        # A closed loop: the seat's clock gains 0.5 % on the other, the pace it asks for takes that much back, the
        # samples are noisy by +-1.2 frames. The pace finds the drift (5000 ppm) in two steps; a quantised pace on a
        # plant that holds whatever gap it has cannot sit still for ever, so a step up and back now and then is
        # allowed, never a run away (a few changes in two minutes, the gap within a frame and a bit of the dead band).
        for deadband in (0.5, 1.0):
            for seed in (1, 2, 3):
                controller, history, peak = self.run_loop(120, None, noise=1.2, deadband=deadband, drift_ppm=5000, seed=seed)
                self.assertEqual(controller.ppm, 5000, (deadband, seed, history))
                self.assertEqual([ppm for _when, ppm in history[:2]], [2500, 5000], (deadband, seed, history))
                self.assertLessEqual(len(history), 10, (deadband, seed, history))
                self.assertLess(peak, deadband + 1.5, (deadband, seed, peak))

    def test_a_pause_forgets_what_was_seen(self):
        controller = PaceController()
        for step in range(120):
            controller.observe(0, step / 60.0, 3.0)
        controller.forget()
        self.assertIsNone(controller.update(2.0))


class FakeGame:
    """A game that speaks its end of the session pipe in Python: HELLO, one LOCAL per frame, RUN, DIGEST, STOP. Its state
    folds the port words of every frame, so a frame run on another word shows in its digest (as tools/hostkit_session)."""

    def __init__(self, hz=500, salt=0):
        self.broken = None
        self.hz, self.acc = hz, 0x9e3779b97f4a7c15 ^ salt
        self.frames = 0
        self.live = 0
        self.history = []
        self._inbox: queue.Queue = queue.Queue()
        self._sink = None
        self._thread = threading.Thread(target=self._run, daemon=True)

    def attach(self, sink):
        self._sink = sink
        self._thread.start()

    def send(self, data):
        self._inbox.put(data)
        return True

    def close_pipe(self):
        self._inbox.put(None)

    def finish(self, timeout=10.0):
        self._inbox.put(None)
        self._thread.join(timeout)
        return 0

    def _say(self, kind, payload=b''):
        self._sink((kind, payload))

    def _run(self):
        name = b'FAKE'
        self._say(pipe.MSG_HELLO, struct.pack('<HBBIIB', pipe.ABI, 4, pipe.CAP_DIGEST, 0, self.hz * 1000, len(name)) + name)
        reader = pipe.MessageReader()
        ready = False
        while True:
            chunk = self._inbox.get()
            if chunk is None:
                break
            for kind, payload in reader.feed(chunk):
                if kind == pipe.MSG_SETUP:
                    ready = True
                    self._say(pipe.MSG_LOCAL, struct.pack('<IHH', 0, 0, 0))
                elif kind == pipe.MSG_DIGEST:
                    self._say(pipe.MSG_DIGEST_OF, struct.pack('<IQ', self.live, self.acc ^ self.frames))
                elif kind == pipe.MSG_RUN and ready:
                    frame, _flags, count = struct.unpack_from('<IBB', payload)
                    words = struct.unpack_from(f'<{count}H', payload, 6)
                    self.history.append(tuple(words))
                    value = sum(word << (16 * port) for port, word in enumerate(words))
                    self.acc = ((self.acc * 1000003) ^ value ^ (frame << 7)) & 0xffffffffffffffff
                    self.frames += 1
                    self.live = frame
                    time.sleep(1.0 / self.hz)
                    self._say(pipe.MSG_LOCAL, struct.pack('<IHH', frame + 1, 0, 0))
                elif kind == pipe.MSG_STOP:
                    self._say(pipe.MSG_EXIT, struct.pack('<H', pipe.EXIT_STOPPED))
                    self._sink(None)
                    return
        self._sink(None)


class StarTests(unittest.TestCase):
    def match(self, seats, *, link=None, salts=None, **settings):
        simulator = LinkSimulator(seats, seed=2, **(link or {}))
        games = [FakeGame(salt=(salts or {}).get(seat, 0)) for seat in range(seats)]
        drivers = [LockstepDriver(games[seat], simulator.endpoint(seat), Settings(
            seat=seat, seats=seats, delay=2, digest_every=25, keep_history=True, local_source=scripted_inputs.local_source(
                {'kind': 'pad', 'seat': seat}), **settings)) for seat in range(seats)]
        for driver in drivers:
            driver.start()
        try:
            for driver in drivers:
                self.assertTrue(driver.join(60), f'seat {driver.seat + 1} did not end: {driver.snapshot()}')
        finally:
            simulator.close()
        return simulator, games, drivers

    def test_three_and_four_seats_stay_in_step_through_the_host_with_loss_and_jitter(self):
        for seats in (3, 4):
            simulator, games, drivers = self.match(
                seats, link=dict(latency_ms=4.0, jitter_ms=3.0, loss=0.03, duplicate=0.02, reorder=0.02), last_frame=200)
            for driver in drivers:
                self.assertEqual(driver.outcome, 'ended', (seats, driver.seat, driver.detail))
                self.assertEqual(driver.history, drivers[0].history)
                self.assertEqual(len(driver.history), 200)
                self.assertEqual(driver.digests, drivers[0].digests)
                self.assertTrue(driver.stats['final_compared'])
            self.assertEqual(len({game.acc ^ game.frames for game in games}), 1)
            self.assertEqual(len({driver.boot_digest for driver in drivers}), 1)
            for a in range(1, seats):                       # a guest never speaks to another guest
                for b in range(1, seats):
                    self.assertTrue(a == b or not simulator.fates[(a, b)], (a, b))
            self.assertGreater(drivers[0].stats['records_forwarded'], 0)
            self.assertEqual(drivers[0].history[5], tuple(scripted_inputs.pad(seat, 3) for seat in range(seats)))
            self.assertTrue(simulator.counts['lost'] > 0)

    def test_a_match_stopped_while_its_game_starts_ends_when_the_hello_comes_after(self):
        """The HELLO began the match again over its end: the driver never finished, and its room said « playing » for ever."""
        from retrorecomp.netplay import lockstep
        for seat, outcome in ((0, 'ended'), (1, 'left')):
            with self.subTest(seat=seat), mock.patch.object(lockstep, 'CLOSE_WITHIN', 0.5):
                game, said = FakeGame(), []
                game.attach = lambda sink: said.append(sink)            # started, and silent for now
                driver = LockstepDriver(game, mock.Mock(), Settings(seat=seat, seats=2))
                driver.start()
                driver.stop()
                while driver.outcome is None:
                    time.sleep(0.005)
                FakeGame.attach(game, said[0])
                self.assertTrue(driver.join(10), driver.snapshot())
                self.assertEqual((driver.outcome, game.frames), (outcome, 0))

    def test_a_boot_state_that_differs_refuses_the_launch_before_frame_0(self):
        simulator, games, drivers = self.match(3, link=dict(latency_ms=2.0, loss=0.2), salts={1: 5}, last_frame=100)
        for driver in drivers:
            self.assertEqual(driver.outcome, 'boot_mismatch', (driver.seat, driver.detail))
            self.assertEqual((driver.next_run, driver.history), (0, []))
        for game in games:
            self.assertEqual(game.frames, 0)
        self.assertIn('Player 2', drivers[0].detail)
        self.assertIn('boot digest', drivers[0].detail)
        self.assertIn('Player 2', drivers[2].detail)

    def test_a_guest_leaving_is_told_to_the_other_guests_by_the_host(self):
        simulator = LinkSimulator(3, seed=2)
        games = [FakeGame() for _ in range(3)]
        drivers = [LockstepDriver(games[seat], simulator.endpoint(seat), Settings(
            seat=seat, seats=3, delay=2, local_source=scripted_inputs.local_source({'kind': 'pad', 'seat': seat})))
            for seat in range(3)]
        for driver in drivers:
            driver.start()
        try:
            self.assertTrue(drivers[1].reached(40, 20))
            drivers[1].stop()
            for driver in drivers:
                self.assertTrue(driver.join(30), driver.snapshot())
        finally:
            simulator.close()
        self.assertEqual([driver.outcome for driver in drivers], ['seat_left', 'left', 'seat_left'])
        self.assertIn('Player 2', drivers[2].detail)


class RoomWorkerTests(unittest.TestCase):
    """The room worker's own code, no process and no socket."""

    def worker(self, role):
        from retrorecomp.netplay import room_worker
        sent = []
        writer = SimpleNamespace(send=lambda kind, payload=b'': sent.append(json.loads(payload)) or True)
        worker = room_worker.RoomWorker({'room': {'role': role}}, channel.Reader(), writer, 0)
        worker.room = mock.Mock()
        return worker, sent

    def test_a_guest_never_starts_the_game_of_a_launch_called_off(self):
        """N9: its converter answers after the host's BACK."""
        worker, sent = self.worker('guest')
        worker.pending = {'match_id': 4, 'settings': Settings(seat=1, seats=2), 'machine': 'nes'}
        worker._on_event({'event': 'lobby_back', 'match_id': 3, 'reason': 'ended'})
        self.assertIsNotNone(worker.pending, 'another match')
        worker._on_event({'event': 'lobby_back', 'match_id': 4, 'reason': 'launch_failed'})
        self.assertIsNone(worker.pending)
        worker.call({'call': 'launch', 'match_id': 4, 'game': {'exe': 'never.exe'}})
        worker.room.link.assert_not_called()
        worker.room.launched.assert_not_called()


    def test_a_fault_in_one_call_or_one_event_is_logged_and_the_room_goes_on(self):
        """N10: the window closes the room on « room_error », and the worker ended on any exception of a call."""
        from retrorecomp.netplay import lobby_client
        worker, sent = self.worker('host')
        said = io.StringIO()
        with mock.patch('sys.stderr', said), mock.patch('retrorecomp.game_logs._SWALLOWED', set()):
            for message in ({'call': 'kick', 'guest': 'nobody'}, {'call': 'online_admit', 'pass': 'zz' * 16}, {'call': 'kick', 'guest': 2}):
                worker._channel_message(channel.CALL, json.dumps(message).encode())
            worker.room.kick.assert_called_once_with(2)                         # the next call is heard
            worker._on_event = mock.Mock(side_effect=[OSError('a file'), None])
            for event in ({'event': 'joined'}, {'event': 'left'}):
                worker.inbox.put(('event', event))
            worker.inbox.put(('stop', None))
            worker.handle_inbox()
        self.assertEqual(worker._on_event.call_count, 2)
        self.assertEqual([event['event'] for event in sent], ['room_trouble'] * 3)
        self.assertEqual(said.getvalue().count('[room worker]'), 3, said.getvalue())
        self.assertFalse(worker.finished.is_set())
        model = lobby_client.LobbyModel()
        model.apply({'event': 'room_open', 'address': '127.0.0.1', 'port': 24611})
        for event in sent:
            model.apply(event)
        self.assertEqual(model.room, 'open')
        # a guest whose launch broke here tells the host, who does not wait thirty seconds for it
        guest, _sent = self.worker('guest')
        guest._on_launch = mock.Mock(side_effect=ValueError('x'))
        guest.inbox.put(('launch', SimpleNamespace(match_id=6)))
        guest.inbox.put(('stop', None))
        with mock.patch('sys.stderr', io.StringIO()):
            guest.handle_inbox()
        guest.room.launched.assert_called_once_with(6, control.LAUNCHED_FAILED)

    def client(self, frames, config=None, **hooks):
        """A WorkerProcess reading `frames` from a process that is not one."""
        worker = WorkerProcess(config or {'room': {'role': 'guest'}}, command=['never started'], **hooks)
        chunks = [b''.join(channel.frame(channel.EVENT, json.dumps(event).encode()) for event in frames), b'']
        worker.process = SimpleNamespace(stdout=SimpleNamespace(read1=lambda size: chunks.pop(0)), wait=lambda: 0, stdin=io.BytesIO(),
                                         poll=lambda: 0, kill=lambda: None)
        return worker

    def test_a_fault_in_the_window_on_one_event_does_not_stop_the_next_ones(self):
        """N10: the thread that reads the worker ran the window's handlers and ended in silence on the first fault."""
        heard = []

        def on_event(event):
            heard.append(event['event'])
            if event['event'] == 'joined':
                raise ValueError('a bug in the window')
            if event['event'] == 'left':
                raise OSError('a file it could not write')
        said = io.StringIO()
        calls = []
        worker = self.client([{'event': 'joined'}, {'event': 'left'}, {'event': 'launch_request', 'match_id': 3}, {'event': 'room_closed'}],
                             on_event=on_event, resolve=mock.Mock(side_effect=KeyError('y')))
        worker.call = lambda name, **fields: calls.append((name, fields))
        with mock.patch('sys.stderr', said), mock.patch('retrorecomp.game_logs._SWALLOWED', set()):
            worker._reader()
        self.assertEqual(heard, ['joined', 'left', 'launch_request', 'room_closed'])
        self.assertEqual(said.getvalue().count('[room window]'), 3, said.getvalue())
        self.assertEqual(calls, [('launch_refused', {'match_id': 3, 'status': 3})])     # the host is told

    def test_a_room_whose_worker_goes_without_a_word_is_said_lost(self):
        heard = []
        self.client([{'event': 'joined'}], on_event=heard.append)._reader()
        self.assertEqual((heard[-1]['event'], heard[-1]['code']), ('room_error', 'lost'))
        for last in ('room_closed', 'room_error', 'host_gone'):
            heard.clear()
            self.client([{'event': last}], on_event=heard.append)._reader()
            self.assertEqual([event['event'] for event in heard], [last])
        heard.clear()
        self.client([{'event': 'joined'}], config={'settings': {'seat': 0}}, on_event=heard.append)._reader()
        self.assertEqual([event['event'] for event in heard], ['joined'], 'a seat without a room')


class OpenedElsewhere(SessionGame):
    """A game this process does not start (the Android app opens it): a thread at the other end of two pipes says HELLO, waits for
    STOP or the end of its input, and closes. Only `_start` is replaced."""
    started: list = []

    def _start(self, arguments, cwd, environment, stdout, stderr):
        game_in, self._write = os.pipe()
        self._read, game_out = os.pipe()
        ended = threading.Event()

        def play():
            name = b'elsewhere'
            os.write(game_out, pipe.frame(pipe.MSG_HELLO, struct.pack('<HBBIIB', pipe.ABI, 2, pipe.CAP_DIGEST, 0, 60000, len(name)) + name))
            reader, stopped = pipe.MessageReader(), False
            while not stopped and (chunk := os.read(game_in, 4096)):
                stopped = any(kind == pipe.MSG_STOP for kind, _payload in reader.feed(chunk))
            os.close(game_in)
            os.close(game_out)
            ended.set()

        def wait(timeout=None):
            if not ended.wait(timeout):
                raise subprocess.TimeoutExpired('elsewhere', timeout)
            return 0
        self.process = SimpleNamespace(poll=lambda: 0 if ended.is_set() else None, wait=wait, kill=lambda: None)
        self.started.append((arguments, cwd, environment, stdout, stderr))
        threading.Thread(target=play, daemon=True).start()


class OpenedElsewhereTests(unittest.TestCase):
    """A subclass that opens the game its own way is used wherever the worker starts one, with everything else unchanged."""

    def setUp(self):
        OpenedElsewhere.started = []

    def test_the_rest_of_the_class_works_over_its_pipes(self):
        with mock.patch.dict(os.environ, {'RETRO_RECOMP_SETTINGS': 'Mine.ini', pipe.HOST_ENV: '1'}):
            game = OpenedElsewhere(Path('games/Elsewhere.so'), env={'OTHER': '1', 'SMSRECOMP_REFERENCE': '1'}, arguments=('--pal',))
        arguments, cwd, environment, stdout, stderr = OpenedElsewhere.started[0]
        self.assertEqual((arguments, cwd, stdout, stderr), (('--pal',), Path('games'), None, None))
        self.assertEqual(environment['OTHER'], '1')
        for name in ('RETRO_RECOMP_SETTINGS', 'SMSRECOMP_REFERENCE', pipe.HOST_ENV, pipe.ENV):     # the common rules, already applied
            self.assertNotIn(name, environment)
        game.hold()
        self.assertEqual(game.wait_hello(10).name, 'elsewhere')
        self.assertTrue(game.alive())
        self.assertEqual(game.finish(10), 0)
        self.assertFalse(game.alive())

    def test_the_room_opens_its_games_with_the_class_it_was_given(self):
        from retrorecomp.netplay import room_worker
        config = {'room': {'role': 'guest'}}
        with mock.patch.object(room_worker, 'SessionGame', side_effect=AssertionError('the class of every PC')):
            room = room_worker.RoomWorker(config, channel.Reader(), mock.Mock(), 0, OpenedElsewhere)
            game = room._open_game({'exe': 'games/Elsewhere.so'}, ('--pal',))
        self.assertIsInstance(game, OpenedElsewhere)
        self.assertEqual(game.finish(10), 0)

    def late(self):
        """A game whose pipes open when `opened` is set (the app takes its time): `_start` left them None."""
        opened, seen = threading.Event(), []

        class Late(OpenedElsewhere):
            def _start(self, *args):
                super()._start(*args)
                seen.append((self._write, self._read))
                self._write = self._read = None

            def _connect(self):
                if not opened.wait(20):
                    raise OSError('nobody came')
                self._connected(*seen[0])
        return Late(Path('games/Elsewhere.so')), opened

    def test_pipes_that_open_late_carry_the_match_from_then_on(self):
        game, opened = self.late()
        game.hold()
        self.assertFalse(game.send(pipe.stop(pipe.STOP_ENDED)))
        self.assertIsNone(game.wait_hello(0.05))
        self.assertFalse(game.answered())
        opened.set()
        self.assertEqual(game.wait_hello(10).name, 'elsewhere')
        self.assertTrue(game.send(pipe.stop(pipe.STOP_ENDED)))
        self.assertEqual(game.finish(10), 0)

    def test_a_game_told_to_stop_before_its_pipes_open_ends_when_they_do(self):
        game, opened = self.late()
        game.hold()
        game.close_pipe()
        opened.set()
        self.assertEqual(game.finish(10), 0)                # its input was closed on arrival: it ended by itself
        self.assertIsNone(game._write)

    def test_pipes_that_never_open_end_the_game_with_a_word(self):
        game, opened = self.late()
        said = []
        with mock.patch.object(game, '_connect', side_effect=OSError('nobody came')):
            game.attach(said.append)
            deadline = time.monotonic() + 10
            while not said and time.monotonic() < deadline:
                time.sleep(0.005)
        self.assertEqual((said, game.broken), ([None], 'the game could not be reached: nobody came'))

    def test_a_fault_of_the_app_s_own_code_ends_the_game_and_leaves_its_trace(self):
        """What is not an OSError (a Java exception) killed the reader: the host waited 45 s and read « did not start in time »."""
        game, opened = self.late()
        game.process = SimpleNamespace(wait=mock.Mock(side_effect=RuntimeError('wait')), kill=mock.Mock(side_effect=RuntimeError('kill')))
        with mock.patch('retrorecomp.game_logs.record_failure') as kept:
            with mock.patch.object(game, '_connect', side_effect=RuntimeError('a Java one')):
                game.hold()
                self.assertTrue(game._first.wait(5))
            self.assertIsNone(game.wait_hello(0))
            self.assertEqual(game.broken, 'the game could not be reached: a Java one')
            self.assertIsNone(game.finish(0))                       # neither its wait nor its end stops the worker
            self.assertIsNone(game.kill())
        self.assertGreaterEqual(kept.call_count, 4)

    def room_that_launches(self, *games, **plan):
        """A host's worker on a real channel whose room takes every launch: (worker, what it said, send a call). Its game says nothing,
        or as `plan` has it."""
        from retrorecomp.netplay import room_worker
        said = []

        class Silent(OpenedElsewhere):
            def _start(self, *args):
                super()._start(*args)
                games_opened.append(self)
                ended = self.process.kill

                def kill():
                    ended()
                    self._killed.set()
                    if plan.get('kill_raises'):
                        raise RuntimeError('a Java one')
                self._killed = threading.Event()
                self.process.kill = kill
                self.process.wait = lambda timeout=None: 1 if self._killed.wait(timeout) else (_ for _ in ()).throw(
                    subprocess.TimeoutExpired('silent', timeout))

            def _connect(self):
                with self._lock:
                    self._mine, self._read = self._read, None           # its first words never come: what it says is not read
                if not self._killed.wait(20):
                    raise OSError('never ended')
                self._connected(os.open(os.devnull, os.O_WRONLY), self._mine)
        games_opened = []
        writer = SimpleNamespace(send=lambda kind, payload=b'': said.append(json.loads(payload)) or True)
        fd_in, to_worker = os.pipe()
        worker = room_worker.RoomWorker({'room': {'role': 'host'}}, channel.Reader(), writer, fd_in, Silent)
        worker.room = mock.MagicMock()
        worker.room.lobby_can_launch.return_value = worker.room.lobby.game = None
        worker.room.lobby.sharing, worker.room.lobby.seat_limit.return_value = 0, 2
        worker.open_room = lambda: True
        running = threading.Thread(target=worker.run, daemon=True)
        running.start()
        gone = []

        def leave():
            """The converter goes: first, since a descriptor that is being read is not closed on Windows."""
            if not gone:
                gone.append(True)
                os.close(to_worker)
                running.join(10)
                os.close(fd_in)
        self.addCleanup(leave)
        return worker, said, running, games_opened, lambda **call: os.write(to_worker, channel.frame(channel.CALL, json.dumps(call).encode())), leave

    def test_a_room_closed_while_the_host_s_game_starts_closes_at_once(self):
        """The launch held the thread that reads the converter's calls: in the app, the room and its port stayed up to 45 s."""
        for way in ('close_room', 'the converter goes'):
            with self.subTest(way=way):
                worker, said, running, games, call, leave = self.room_that_launches()
                call(call='lobby_launch', game={'exe': 'games/Slow.so'})
                deadline = time.monotonic() + 10
                while worker.opening is None and time.monotonic() < deadline:
                    time.sleep(0.005)
                self.assertTrue(running.is_alive())
                began = time.monotonic()
                if way == 'close_room':
                    call(call='close_room')
                else:
                    leave()
                running.join(10)
                self.assertFalse(running.is_alive())
                self.assertLess(time.monotonic() - began, 5)
                self.assertEqual([event['event'] for event in said], ['host_starting', 'launch_error', 'room_closed'])
                self.assertEqual((said[1]['detail'], worker.opening, worker.pending), ('the room is closing', None, None))
                self.assertTrue(games[0]._killed.is_set())
                worker.room.lobby_launch.assert_not_called()
                worker.room.close.assert_called_once_with()

    def test_the_calls_stay_in_order_behind_a_launch(self):
        worker, said, running, games, call, leave = self.room_that_launches()
        call(call='lobby_launch', game={'exe': 'games/Slow.so'})
        call(call='lobby_chat', text='hello')
        deadline = time.monotonic() + 10
        while worker.opening is None and time.monotonic() < deadline:
            time.sleep(0.005)
        time.sleep(0.05)
        worker.room.lobby_say.assert_not_called()
        games[0].give_up()                                          # its game stops: the launch goes on as for any game that stopped
        while not worker.room.lobby_say.called and time.monotonic() < deadline:
            time.sleep(0.005)
        worker.room.lobby_say.assert_called_once_with('hello')
        leave()
        self.assertFalse(running.is_alive())

    def test_a_launch_that_does_not_happen_says_so_and_gives_everything_back(self):
        """The app's kill may raise anything: no launch_error came, and the host's button waited. And the reading end stayed open."""
        from retrorecomp.netplay.launch import Refusal
        worker, said, running, games, call, leave = self.room_that_launches(kill_raises=True)
        worker.room.lobby_launch.return_value = Refusal('nobody has the game')
        with mock.patch('retrorecomp.game_logs.record_failure'):
            call(call='lobby_launch', game={'exe': 'games/Slow.so'})
            deadline = time.monotonic() + 10
            while worker.opening is None and time.monotonic() < deadline:
                time.sleep(0.005)
            games[0].give_up()
            while (len(said) < 2 or not games[0]._finished) and time.monotonic() < deadline:
                time.sleep(0.005)
            self.assertEqual([event['event'] for event in said], ['host_starting', 'launch_error'])
            self.assertEqual(said[1]['detail'], 'nobody has the game')
            while games[0]._read is not None and time.monotonic() < deadline:
                time.sleep(0.005)
            with self.assertRaises(OSError):
                os.fstat(games[0]._mine)                            # closed
            leave()

    def test_a_game_finished_before_its_pipes_open_leaves_none_open(self):
        game, opened = self.late()
        game.process = SimpleNamespace(wait=lambda timeout=None: 1, kill=lambda: None, poll=lambda: 1)
        game.hold()
        self.assertEqual(game.finish(1), 1)
        with mock.patch('retrorecomp.netplay.session_game.os.close', side_effect=os.close) as closed:
            opened.set()
            self.assertTrue(game._first.wait(10))           # the end is told all the same
        self.assertEqual((game._write, game._read, closed.call_count >= 2), (None, None, True))

    def test_the_lobby_starts_the_worker_it_is_told_to(self):
        from retrorecomp.netplay import lobby_client
        mine = mock.Mock()
        with mock.patch.object(lobby_client, 'WorkerProcess', side_effect=AssertionError('the worker of every PC')):
            controller = type('Phone', (lobby_client.LobbyController,), {'worker_class': mine})(mock.Mock())
            config = {'room': {'role': 'guest', 'invitation': 'RR2-X'}}
            self.assertIs(controller.start(config), mine.return_value.start.return_value)
        self.assertEqual(mine.call_args, mock.call(config, log=None, on_event=controller.on_event, resolve=controller.resolve))
        self.assertIs(controller.worker, mine.return_value)
        self.assertTrue(controller.model.internet)

    def run_worker(self, config):
        """run_worker on two pipes of this process; (exit code, the messages it sent)."""
        from retrorecomp.netplay import worker
        fd_in, to_worker = os.pipe()
        from_worker, fd_out = os.pipe()
        os.write(to_worker, channel.frame(channel.CONFIG, json.dumps(config).encode()) + channel.frame(channel.CALL, b'{"call": "stop"}'))
        said = []                       # read while it runs: a RESULT is longer than what a pipe holds

        def read():
            with os.fdopen(from_worker, 'rb') as stream:
                said.append(stream.read())
        reading = threading.Thread(target=read, daemon=True)
        reading.start()
        try:
            code = worker.run_worker(fd_in, fd_out, OpenedElsewhere)
        finally:
            os.close(to_worker)
            os.close(fd_out)
            reading.join(10)
        return code, channel.Reader().feed(said[0])

    def test_the_worker_passes_it_on_to_a_match_and_to_a_room(self):
        code, sent = self.run_worker({'game': {'exe': 'games/Elsewhere.so'}, 'settings': {'seat': 0, 'seats': 2}})
        self.assertEqual((code, len(OpenedElsewhere.started)), (0, 1))
        self.assertEqual(sent[-1][0], channel.RESULT)
        self.assertEqual(json.loads(sent[-1][1])['exit_code'], 0)
        with mock.patch('retrorecomp.netplay.room_worker.RoomWorker') as room:
            room.return_value.run.return_value = 7
            self.assertEqual(self.run_worker({'room': {'role': 'guest'}})[0], 7)
        self.assertIs(room.call_args.args[-1], OpenedElsewhere)


class WorkerProcessTests(unittest.TestCase):
    def test_a_bad_config_is_reported_and_the_worker_exits_with_2(self):
        worker = WorkerProcess({'game': {'exe': str(ROOT / 'no-such-game.exe')}, 'settings': {'seat': 0, 'seats': 2}},
                               carry=lambda to, data: None)
        worker.start()
        try:
            self.assertTrue(worker.join(60), worker.summary())
        finally:
            worker.cleanup()
        self.assertEqual(worker.exit_code_of_process, 2)
        self.assertEqual(worker.outcome, 'error')
        self.assertIn('could not start', worker.detail)
        self.assertEqual(worker.history, [])

    def test_the_channel_closing_before_the_config_ends_the_worker_at_once(self):
        from retrorecomp.netplay.worker_client import worker_command
        process = subprocess.Popen(worker_command(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW if sys.platform == 'win32' else 0)
        try:
            process.stdin.close()
            self.assertEqual(process.wait(timeout=60), 2)
            reader = channel.Reader()
            kinds = [kind for kind, _payload in reader.feed(process.stdout.read())]
            self.assertEqual(kinds, [channel.RESULT])           # it said why, on the channel, and nothing else
        finally:
            process.kill()
            process.stdout.close()

    def test_the_worker_is_the_converters_own_entry(self):
        from retrorecomp.netplay.worker_client import COMMAND, worker_command
        command = worker_command()
        self.assertEqual(command[-1], COMMAND)
        self.assertEqual(COMMAND, '_netplay-worker')
        self.assertTrue(Path(command[-2]).name == 'RetroRecomp.py' or getattr(sys, 'frozen', False))
        text = (ROOT / 'RetroRecomp.py').read_text(encoding='utf-8')
        self.assertIn("sys.argv[1:] == ['_netplay-worker']", text)
        self.assertLess(text.index("'_netplay-worker'"), text.index('from retrorecomp.core import'))     # before the heavy imports


if __name__ == '__main__':
    unittest.main()
