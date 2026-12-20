"""A match that runs takes a player (session ABI 11, step 2: the driver). No compiler, no socket, no ROM, no window.

Drivers of `retrorecomp.netplay` over the in-memory link, with a pure-Python game that speaks its end of the session pipe as
the kit does for a late player: it hands over its state (EXPORT, STATE_OUT, the kit's header), loads one (STATE_IN, SETUP_LATE
with the token), runs silent frames while it catches up and reports its controls for the frame it reached (the kit's
`local_sent` rule), keeps a ring for the rollback tier. Its state folds the port words of every frame, so a frame run on
another word, or a state loaded wrong, shows in its digest.
"""
import collections
from pathlib import Path
import re
import struct
import threading
import queue
import time
import unittest
from unittest import mock

from retrorecomp.netplay import (LinkSimulator, LockstepDriver, Settings, input_records as wire, late_join, rollback,
                                 scripted_inputs, seat_map, session_pipe as pipe)

MASK = 0xffffffffffffffff
TOKEN = 0x5eed_1234_abcd_0042


def fold(state, frame, words):
    value = sum(word << (16 * port) for port, word in enumerate(words))
    return ((state * 1000003) ^ value ^ (frame << 7)) & MASK


class LateGame:
    """The game's end of the pipe, free-running as a real one: it reports LOCAL for the frame it is at, runs a live RUN for
    it (a short sleep stands for the frame), answers DIGEST with its state and the last frame run."""

    NAME = b'LATEFAKE'

    def __init__(self, hz=500, refuse_export=False, never_export=False, refuse_first=0):
        self.hz, self.refuse_export, self.never_export = hz, refuse_export, never_export
        self.refuse_first = refuse_first        # exports refused before one is taken (a state not ready at every frame end)
        self.exports_asked = []
        self.broken = None
        self.state, self.live = 0x9e3779b97f4a7c15, 0
        self.depth, self.ring = 0, {}
        self.late = self.ready = self.local_sent = False
        self.image = bytearray()
        self.silent_runs = self.live_runs = self.catch_up_runs = 0     # silent: a catch-up's, or a correction's
        self.loaded_from = None
        self.locals = []                    # the frames it reported LOCAL for
        self.restarts = []                  # the frames it restarted before
        self.errors = []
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

    def _image(self, frame, token, state):
        body = struct.pack('<Q', state)
        head = pipe.STATE_HEADER + len(self.NAME)
        return (pipe.STATE_MAGIC + struct.pack('<HHIIIQIB', pipe.ABI, head, frame, 64, len(body), token, 0, len(self.NAME))
                + self.NAME + body)

    def _run(self):
        self._say(pipe.MSG_HELLO, struct.pack('<HBBIIB', pipe.ABI, 4, pipe.CAP_DIGEST | pipe.CAP_SNAPSHOT, 64, self.hz * 1000,
                                              len(self.NAME)) + self.NAME)
        reader = pipe.MessageReader()
        while True:
            try:
                chunk = self._inbox.get(timeout=0.002)
            except queue.Empty:
                chunk = b''
            if chunk is None:
                break
            for kind, payload in reader.feed(chunk):
                if not self._execute(kind, payload):
                    self._sink(None)
                    return
            if self.ready and not self.local_sent:
                self.locals.append(self.live)
                self._say(pipe.MSG_LOCAL, struct.pack('<IHH', self.live, 0, 0))
                self.local_sent = True
        self._sink(None)

    def _fail(self, text):
        self.errors.append(text)
        return False

    def _execute(self, kind, payload):
        if kind == pipe.MSG_STATE_IN:
            total, offset = struct.unpack_from('<II', payload)
            if offset != len(self.image):
                return self._fail('STATE_IN out of order')
            self.image += payload[8:]
        elif kind == pipe.MSG_SETUP:
            seat, _ports, depth, flags, length = struct.unpack_from('<BBBBH', payload)
            self.depth = depth
            if flags & pipe.SETUP_LATE:
                token = struct.unpack_from('<Q', payload, 6 + length)[0]
                header = pipe.state_header(bytes(self.image))
                if header is None or header['token'] != token or header['name'] != self.NAME.decode():
                    return self._fail('a state image the kit would refuse')
                self.state = struct.unpack_from('<Q', self.image, len(self.image) - 8)[0]
                self.live = self.loaded_from = header['frame']
                self.late = True
            self.ready = True
        elif kind == pipe.MSG_EXPORT:
            frame, token = struct.unpack('<IQ', payload)
            self.exports_asked.append(frame)
            if self.never_export:
                return True
            if self.refuse_export or len(self.exports_asked) <= self.refuse_first:
                text = b'export'
                self._say(pipe.MSG_REFUSED, struct.pack('<HB', pipe.REFUSED_SNAPSHOT, len(text)) + text)
                return True
            if frame == self.live:
                state = self.state
            elif self.depth and self.ring.get(frame % self.depth, (None,))[0] == frame:
                state = self.ring[frame % self.depth][1]
            else:
                return self._fail(f'EXPORT {frame}: no such state (live {self.live})')
            image = self._image(frame, token, state)
            for at in range(0, len(image), 20):              # small parts: the driver puts them together
                self._say(pipe.MSG_STATE_OUT, struct.pack('<II', len(image), at) + image[at:at + 20])
        elif kind == pipe.MSG_DIGEST:
            self._say(pipe.MSG_DIGEST_OF, struct.pack('<IQ', max(self.live - 1, 0), self.state))
        elif kind in (pipe.MSG_SAVE, pipe.MSG_LOAD):
            frame = struct.unpack('<I', payload)[0]
            if not self.depth:
                return self._fail('a snapshot without a ring')
            slot = frame % self.depth
            if kind == pipe.MSG_SAVE:
                self.ring[slot] = (frame, self.state)
            else:
                if self.ring.get(slot, (None,))[0] != frame:
                    return self._fail(f'LOAD {frame}: no such snapshot')
                self.state, self.live = self.ring[slot][1], frame
        elif kind == pipe.MSG_RUN:
            frame, flags, count = struct.unpack_from('<IBB', payload)
            words = struct.unpack_from(f'<{count}H', payload, 6)
            if frame != self.live:
                return self._fail(f'RUN {frame} when the game is at {self.live}')
            if flags & pipe.RUN_RESET:          # its hardware restarts: the same state on every seat, whatever it was
                self.state = fold(0x5ee7, frame, ())
                self.restarts.append(frame)
            if flags & pipe.RUN_SILENT:
                if not (self.depth or self.late):
                    return self._fail('a silent frame without snapshots')
                self.state = fold(self.state, frame, words)
                self.live = frame + 1
                self.silent_runs += 1
                if self.late:
                    self.catch_up_runs += 1
                    self.local_sent = False     # the kit: catching up, the frame to report moved on
                return True
            self.late = False
            self.state = fold(self.state, frame, words)
            time.sleep(1.0 / self.hz)
            self.live = frame + 1
            self.live_runs += 1
            self.local_sent = False
        elif kind == pipe.MSG_STOP:
            self._say(pipe.MSG_EXIT, struct.pack('<H', pipe.EXIT_STOPPED))
            return False
        return True


class Room:
    """A host whose other seats are vacant, and players let in through `let_in`: what the room will do with the image (carry it
    to the player's worker) is done here at once, on the same in-memory link."""

    def __init__(self, test, seats=2, vacant=(1,), present=(), rollback_cap=0, last_frame=600, link=None, watcher=None, **host):
        self.test, self.seats, self.last_frame = test, seats, last_frame
        self.watcher = watcher or {}            # a spectator's own settings (words_filter, drop_after)
        self.link = LinkSimulator(seats + 2, seed=5, **(link or {}))     # two ids above the seats for spectators
        self.rollback_cap = rollback_cap
        self.events = collections.defaultdict(list)
        self.joined = threading.Event()
        self.games, self.drivers = {}, {}
        host_source = host.pop('host_script', None)
        for seat in (0, *present):
            self.games[seat] = LateGame(**host.pop('game', {})) if seat == 0 else LateGame()
            self.drivers[seat] = self._driver(seat, self.games[seat], Settings(
                seat=seat, seats=seats, delay=2, digest_every=20, keep_history=True, last_frame=last_frame,
                rollback=rollback_cap, vacant=tuple(vacant) if seat == 0 else (), late_join=seat == 0,
                local_source=scripted_inputs.local_source(host_source if seat == 0 and host_source else {'kind': 'pad', 'seat': seat}),
                **(host if seat == 0 else {})))
        self.host = self.drivers[0]
        self.host.on_join = self._on_join

    def _driver(self, seat, game, settings):
        return rollback.driver_for(game, self.link.endpoint(seat), settings)

    def _on_join(self, seat, event, info):
        self.events[seat].append((event, info))
        if event == 'exported':
            watch = seat >= self.seats
            game = self.games[seat] = LateGame()
            driver = self.drivers[seat] = self._driver(seat, game, Settings(
                seat=seat, seats=self.seats, delay=info['delay'], digest_every=20, keep_history=True,
                last_frame=self.last_frame, rollback=self.rollback_cap, start_frame=info['frame'], state=info['image'],
                late_token=info['token'], start_seat_state=tuple(info['seat_state']), watch=watch,
                local_source=None if watch else scripted_inputs.local_source({'kind': 'pad', 'seat': seat}),
                **(self.watcher if watch else {})))
            if watch:       # its image takes a while to travel: the host is 100 frames further when its game starts
                threading.Thread(target=lambda: (self.host.reached(info['frame'] + 100, 30), driver.start()),
                                 daemon=True).start()
            else:
                driver.start()
        elif event in ('joined', 'dropped', 'refused', 'watching'):
            self.joined.set()

    def __enter__(self):
        for driver in self.drivers.values():
            driver.start()
        return self

    def __exit__(self, *_exc):
        try:
            for seat, driver in list(self.drivers.items()):
                if driver._thread is not None:
                    self.test.assertTrue(driver.join(60), f'seat {seat + 1} did not end: {driver.snapshot()}')
        finally:
            self.link.close()


def port_words(history, port):
    return [words[port] for words in history]


class VacantSeatTests(unittest.TestCase):
    def test_a_vacant_seat_is_never_waited_for_and_never_spoken_to(self):
        with Room(self, seats=3, vacant=(2,), present=(1,), last_frame=200, link=dict(latency_ms=2.0, jitter_ms=1.0,
                                                                                      loss=0.02)) as room:
            pass
        host, guest = room.drivers[0], room.drivers[1]
        for driver in (host, guest):
            self.assertEqual(driver.outcome, 'ended', driver.detail)
        self.assertEqual(host.history, guest.history)
        self.assertEqual(len(host.history), 200)
        self.assertEqual(host.digests, guest.digests)
        self.assertEqual(set(port_words(host.history, 2)), {0})                 # nobody on the seat: nothing pressed
        self.assertEqual(port_words(host.history, 1)[5], scripted_inputs.pad(1, 3))
        self.assertFalse(room.link.fates[(0, 2)])                               # the host never sends to a vacant seat
        self.assertEqual(host.snapshot()['vacant'], [2])

    def test_a_host_alone_with_its_seats_kept_open_starts_when_the_delay_is_measured(self):
        """Arthur, 7 Dec 2026: a published room, « Keep seats open », Contra launched alone to wait for players. With no
        other seat to probe the links were never « measured », and 20 s later the match ended (seat_silent) and closed his
        game: the window « disappeared »."""
        link = LinkSimulator(4, seed=5)
        host = rollback.driver_for(LateGame(), link.endpoint(0), Settings(
            seat=0, seats=2, vacant=(1,), digest_every=20, keep_history=True, last_frame=120, late_join=True,
            local_source=scripted_inputs.local_source({'kind': 'pad', 'seat': 0})))
        try:
            host.start()
            self.assertTrue(host.join(30), host.snapshot())
        finally:
            link.close()
        self.assertEqual(host.outcome, 'ended', host.snapshot())
        self.assertEqual(len(host.history), 120)

    def test_vacant_seats_are_the_hosts_in_a_star_and_never_its_own(self):
        game = LateGame()
        with self.assertRaises(ValueError):
            LockstepDriver(game, None, Settings(seat=0, seats=2, vacant=(0,)))
        with self.assertRaises(ValueError):
            LockstepDriver(game, None, Settings(seat=1, seats=2, vacant=(1,)))
        with self.assertRaises(ValueError):
            LockstepDriver(game, None, Settings(seat=0, seats=2, vacant=(1,), topology='mesh'))
        with self.assertRaises(ValueError):                 # a late player needs the delay, the state and a frame past 0
            LockstepDriver(game, None, Settings(seat=1, seats=2, start_frame=10))


class LateJoinTests(unittest.TestCase):
    def joined_match(self, rollback_cap=0, link=None, at=120):
        with Room(self, rollback_cap=rollback_cap, link=link) as room:
            self.assertTrue(room.host.reached(at, 30))
            room.host.let_in(1, TOKEN)
            self.assertTrue(room.joined.wait(30), room.host.snapshot())
        return room

    def check_joined(self, room):
        host, late = room.drivers[0], room.drivers[1]
        events = [event for event, _info in room.events[1]]
        self.assertEqual(events, ['exported', 'joined'], room.events[1])
        exported, joined = room.events[1][0][1], room.events[1][1][1]
        first, record = exported['frame'], joined['record']
        self.assertEqual(joined['first'], first)
        self.assertGreater(record, first)
        for driver in (host, late):
            self.assertEqual(driver.outcome, 'ended', (driver.seat, driver.detail, driver.snapshot()))
        self.assertEqual(host.stats['joins'], 1)
        self.assertEqual(late.settings.start_frame, first)
        # The late player ran from the image's frame on: the same words as the host, frame for frame, and the same games.
        self.assertEqual(late.history, host.history[first:])
        self.assertEqual(room.games[1].state, room.games[0].state)
        self.assertEqual(room.games[1].loaded_from, first)
        common = set(host.digests) & set(late.digests)
        self.assertTrue(common, (host.digests, late.digests))
        self.assertEqual({frame: host.digests[frame] for frame in common}, {frame: late.digests[frame] for frame in common})
        self.assertTrue(host.stats['final_compared'])
        # Seat 2 was neutral up to its first own record, then the player's own controls.
        live_from = record - host.delay
        words = port_words(host.history, 1)
        self.assertEqual(set(words[:record]), {0})
        self.assertEqual(words[record + 3], scripted_inputs.pad(1, record + 3 - host.delay))
        # It caught up silently, then played live from K - delay; its LOCAL of that frame made record K.
        self.assertEqual(late.stats['catch_up_frames'], live_from - first)
        self.assertEqual(room.games[1].catch_up_runs, live_from - first)
        self.assertIn(live_from, room.games[1].locals)
        self.assertEqual(host.snapshot()['vacant'], [])
        self.assertFalse(late.snapshot()['catching_up'])
        return first, record

    def test_a_player_let_in_on_the_delay_tier_plays_the_hosts_game_from_its_state(self):
        room = self.joined_match()
        first, record = self.check_joined(room)
        self.assertGreaterEqual(first, 120)

    def test_a_player_let_in_through_loss_and_jitter_still_ends_on_the_hosts_digests(self):
        room = self.joined_match(link=dict(latency_ms=3.0, jitter_ms=2.0, loss=0.05, duplicate=0.02, reorder=0.03))
        self.check_joined(room)

    def test_a_player_let_in_on_the_rollback_tier_starts_from_a_verified_frame(self):
        room = self.joined_match(rollback_cap=4, link=dict(latency_ms=3.0, jitter_ms=2.0, loss=0.03))
        host, late = room.drivers[0], room.drivers[1]
        self.assertTrue(host.rolling and late.rolling)
        first, _record = self.check_joined(room)
        self.assertEqual(room.games[1].errors, [])

    def test_the_join_packet_is_read_as_it_is_written_and_nothing_else_passes(self):
        data = wire.encode_join(0, 1, 120, 131)
        packet = wire.decode(data, 2)
        self.assertEqual((packet.kind, packet.seat, packet.who, packet.first_frame, packet.frame), (wire.JOIN, 0, 1, 120, 131))
        self.assertIsNone(wire.decode(wire.encode_join(0, 2, 120, 131), 2))     # a seat the room does not have
        self.assertIsNone(wire.decode(wire.encode_join(0, 1, 131, 131), 2))     # its first record before its image
        self.assertIsNone(wire.decode(data[:-1], 2))
        self.assertIsNone(wire.decode(data[:4] + bytes([4]) + data[5:], 2))      # protocol 4 (session ABI 10) and 5 never meet
        self.assertEqual(wire.PROTO, 5)


class RestartAfterLateJoinTests(unittest.TestCase):
    """A machine whose restart in a match goes back to a snapshot of its own first frame (the Atari ST, the Amiga, the GBA): a member
    let in late took that snapshot after its loaded image, so after a late join the host's restart relaunches the match. Any other
    machine restarts in place on every seat, the newcomer included, and the games stay in step."""

    def run_room(self, relaunches):
        script = {'kind': 'pad', 'seat': 0, 'system_at': {'400': seat_map.SYS_RESTART}}
        with Room(self, last_frame=700, host_script=script, restart_relaunches=relaunches) as room:
            self.assertTrue(room.host.reached(120, 30))
            room.host.let_in(1, TOKEN)
            self.assertTrue(room.joined.wait(30), room.host.snapshot())
        return room

    def test_a_restart_after_a_late_join_relaunches_the_match_where_restart_is_a_boot_snapshot(self):
        room = self.run_room(True)
        host, late = room.drivers[0], room.drivers[1]
        self.assertEqual((host.outcome, late.outcome), ('relaunch', 'relaunch'), (host.detail, late.detail))
        self.assertEqual(host.relaunch_options, host.settings.options)
        self.assertEqual(room.games[0].restarts, [])                 # nobody restarted in place

    def test_elsewhere_the_restart_happens_in_place_on_every_seat_the_newcomer_included(self):
        room = self.run_room(False)
        host, late = room.drivers[0], room.drivers[1]
        self.assertEqual((host.outcome, late.outcome), ('ended', 'ended'), (host.detail, late.detail))
        self.assertEqual(len(host.restarts), 1)
        self.assertEqual(room.games[0].restarts, room.games[1].restarts)
        self.assertEqual(room.games[0].state, room.games[1].state)
        common = set(host.digests) & set(late.digests)
        self.assertTrue(any(frame > host.restarts[0] for frame in common))
        self.assertEqual({f: host.digests[f] for f in common}, {f: late.digests[f] for f in common})


class RestartFromBootSourceTests(unittest.TestCase):
    """late_join.RESTART_FROM_BOOT must name every machine whose restart in a match goes back to a snapshot of its own first frame:
    a source check of the adapters (a reset function that, in a session, reloads a kept boot snapshot)."""
    FILES = {'rrhk_atarist.inc': 'atarist', 'rrhk_amiga.inc': 'amiga', 'gba_machine.cpp': 'gba'}

    @staticmethod
    def bodies(text):
        for match in re.finditer(r'\b\w*reset\w*\s*\(\s*void\s*\)\s*\{', text):
            depth, at = 1, match.end()
            while depth and at < len(text):
                depth += {'{': 1, '}': -1}.get(text[at], 0)
                at += 1
            yield text[match.end():at]

    def test_every_adapter_that_restarts_from_a_boot_snapshot_in_a_session_is_listed(self):
        root = Path(__file__).resolve().parents[1] / 'native'
        found = {}
        for path in sorted(list(root.rglob('*.c')) + list(root.rglob('*.cpp')) + list(root.rglob('*.inc'))):
            text = path.read_text(encoding='utf-8', errors='replace')
            for body in self.bodies(text):
                session = re.search(r'rrhk_session_active\s*\(\s*\)|\bg_session\b', body)
                boot = re.search(r'snap_load|snapshot_restart|boot_state|\ba_boot\b|sa\.boot', body)
                if session and boot:
                    found[path.name] = True
        self.assertEqual(set(found), set(self.FILES), 'an adapter restarts from a boot snapshot in a session: list its machine '
                                                       'in late_join.RESTART_FROM_BOOT and in FILES here')
        self.assertEqual({self.FILES[name] for name in found}, set(late_join.RESTART_FROM_BOOT))


class JoinLimitTests(unittest.TestCase):
    def test_a_join_is_refused_with_a_reason_when_it_cannot_be_made(self):
        with Room(self, seats=3, vacant=(2,), present=(1,), last_frame=300) as room:
            self.assertTrue(room.host.reached(60, 30))
            room.host.let_in(1, TOKEN)                  # a seat somebody holds
            room.host.let_in(0, TOKEN)
            self.assertTrue(room.host.settle(10))
        self.assertEqual([event for event, _ in room.events[1]], ['refused'])
        self.assertEqual(room.events[1][0][1]['reason'], 'this seat is not free')
        self.assertEqual(room.events[0][0][1]['reason'], 'this seat is not free')
        self.assertEqual(room.host.stats['joins_refused'], 2)

    def test_a_machine_without_the_proof_or_a_link_cable_match_takes_nobody(self):
        with Room(self, last_frame=200) as room:
            room.host.settings.late_join = False
            self.assertTrue(room.host.reached(40, 30))
            room.host.let_in(1, TOKEN)
            self.assertTrue(room.joined.wait(10))
        self.assertEqual(room.events[1][0][1]['reason'], 'this machine does not take a player in a match that runs')
        self.assertEqual(room.host.outcome, 'ended')

    def test_the_amiga_takes_no_state_from_another_pc_until_its_loader_is_fixed(self):
        for machine in ('amiga', 'a1200'):
            self.assertNotIn(machine, late_join.PROVEN_MACHINES)
            self.assertFalse(late_join.offers_late_join(machine, 0))

    def test_a_game_whose_state_passes_the_cap_never_starts_a_join(self):
        with mock.patch.object(late_join, 'MAX_IMAGE', 64):          # the fake game's bound is 64: with the header, above it
            with Room(self, last_frame=200) as room:
                self.assertTrue(room.host.reached(40, 30))
                room.host.let_in(1, TOKEN)
                self.assertTrue(room.joined.wait(10))
        self.assertEqual(room.events[1], [('refused', {'reason': "this game's state is too large to hand over"})])
        self.assertEqual(room.host.outcome, 'ended')

    def test_one_export_at_a_time_and_at_most_four_a_minute(self):
        with Room(self, seats=3, vacant=(1, 2), last_frame=300, game={'never_export': True}) as room:
            self.assertTrue(room.host.reached(40, 30))
            room.host.let_in(1, TOKEN)
            room.host.let_in(2, TOKEN)                  # the first is still waiting for its state
            self.assertTrue(room.host.settle(10))
            self.assertEqual(room.events[2][0][1]['reason'], 'another player is being let in')
            room.host._events.put(('call', lambda: room.host._drop_join(1, 'test')))
            room.host._events.put(('call', lambda: room.host._exports.extend([time.monotonic()] * 4)))
            room.host.let_in(2, TOKEN)
            self.assertTrue(room.host.settle(10))
        self.assertEqual(room.events[2][-1][1]['reason'], 'too many players let in this minute')
        self.assertEqual(room.host.outcome, 'ended')

    def test_a_game_that_cannot_hand_over_its_state_drops_the_join_and_the_match_goes_on(self):
        with Room(self, last_frame=300, game={'refuse_export': True}) as room:
            self.assertTrue(room.host.reached(40, 30))
            room.host.let_in(1, TOKEN)
            self.assertTrue(room.joined.wait(10))
        self.assertEqual([event for event, _ in room.events[1]], ['dropped'])
        self.assertEqual(room.host.outcome, 'ended')
        self.assertEqual(len(room.host.history), 300)
        self.assertEqual(set(port_words(room.host.history, 1)), {0})
        self.assertEqual(room.host.snapshot()['vacant'], [1])

    def test_an_export_refused_at_one_frame_is_asked_again_at_the_next_and_the_join_goes_through(self):
        with Room(self, last_frame=500, game={'refuse_first': 3}) as room:
            self.assertTrue(room.host.reached(60, 30))
            room.host.let_in(1, TOKEN)
            self.assertTrue(room.joined.wait(30), room.host.snapshot())
        self.assertEqual([event for event, _ in room.events[1]], ['exported', 'joined'])
        asked = room.games[0].exports_asked
        self.assertEqual(len(asked), 4)                                     # three refused, the fourth taken
        self.assertEqual(asked, sorted(set(asked)))                         # each at a later frame
        self.assertEqual(room.events[1][0][1]['frame'], asked[-1])
        self.assertEqual(room.drivers[1].history, room.drivers[0].history[asked[-1]:])

    def test_a_player_that_never_plays_is_dropped_and_the_seat_is_vacant_again(self):
        with mock.patch.object(late_join, 'JOIN_WITHIN', 0.5):
            with Room(self, last_frame=400) as room:
                room.host.on_join = lambda seat, event, info: (room.events[seat].append((event, info)),
                                                               event != 'exported' and room.joined.set())
                self.assertTrue(room.host.reached(40, 30))
                room.host.let_in(1, TOKEN)              # its image is never carried: nobody plays the seat
                self.assertTrue(room.joined.wait(10))
        self.assertEqual([event for event, _ in room.events[1]], ['exported', 'dropped'])
        self.assertEqual(room.host.outcome, 'ended')
        self.assertEqual(len(room.host.history), 400)
        self.assertEqual(room.host.stats['joins_dropped'], 1)
        self.assertNotIn(1, room.host.peers)


class Deaf:
    """A link end whose own packets go nowhere (what it hears still comes)."""

    def __init__(self, link):
        self._link = link

    def send(self, *_args, **_kwargs):
        return True

    def __getattr__(self, name):
        return getattr(self._link, name)


class JoinReviewTests(unittest.TestCase):
    """The review of dba06bb8: a newcomer out of step (S1), a pause (S8), a late REFUSED export (N1), a dropped newcomer told
    so (N3), a restart during a join (S3)."""

    def test_a_newcomer_out_of_step_ends_its_own_join_and_the_match_goes_on(self):
        with Room(self, last_frame=400, game={'never_export': True}) as room:
            host = room.host
            self.assertTrue(host.reached(40, 30))
            host.let_in(1, TOKEN)                       # its export never comes: seat 2 stays in its join
            self.assertTrue(host.settle(10))

            def differ():                               # the newcomer's digest of a frame the host has, not the host's
                frame = max(host.digests)
                host._peer_digests[1][frame] = host.digests[frame] ^ 1
                host._compare(frame)
            host._events.put(('call', differ))
            self.assertTrue(room.joined.wait(10))
        self.assertEqual([event for event, _ in room.events[1]], ['dropped'], room.events[1])
        self.assertIn('out of step', room.events[1][0][1]['reason'])
        self.assertEqual(host.outcome, 'ended', host.detail)                 # the match was not stopped for everyone
        self.assertEqual(len(host.history), 400)
        self.assertEqual(host.stats['joins_out_of_step'], 1)
        self.assertEqual(host.snapshot()['vacant'], [1])

    def test_a_dropped_newcomer_is_told_at_once(self):
        with mock.patch.object(late_join, 'JOIN_WITHIN', 1.0):
            with Room(self, last_frame=900) as room:
                endpoint = room._driver

                def mute(seat, game, settings):         # the newcomer's game starts and hears the host; the host never hears it
                    driver = endpoint(seat, game, settings)
                    driver.link = Deaf(driver.link)
                    return driver
                room._driver = mute
                self.assertTrue(room.host.reached(60, 30))
                room.host.let_in(1, TOKEN)
                self.assertTrue(room.joined.wait(30))
                late = room.drivers[1]
                self.assertTrue(late.join(8), late.snapshot())      # well before its own silence rule (drop_after, 10 s)
        self.assertEqual([event for event, _ in room.events[1]], ['exported', 'dropped'])
        self.assertEqual(late.outcome, 'ended', late.detail)
        self.assertEqual(room.host.outcome, 'ended', room.host.detail)

    def pause(self, host, on):
        """A pause nobody resumes until the test says so (a guest's that is not in this test's room)."""
        def call():
            if on:
                host.paused = (host.next_run, [])
                host.pauses.append((host.next_run, [], None))
            else:
                host.paused = None
        host._events.put(('call', call))
        self.assertTrue(host.settle(10))

    def test_a_let_in_while_paused_is_refused_and_a_pause_stops_a_joins_clock(self):
        with mock.patch.object(late_join, 'JOIN_WITHIN', 0.5):
            with Room(self, last_frame=400) as room:
                room.host.on_join = lambda seat, event, info: (room.events[seat].append((event, info)),
                                                               event != 'exported' and room.joined.set())
                self.assertTrue(room.host.reached(40, 30))
                self.pause(room.host, True)
                room.host.let_in(1, TOKEN)
                self.assertTrue(room.joined.wait(10))
                self.assertEqual(room.events[1], [('refused', {'reason': 'the match is paused'})])
                self.pause(room.host, False)
                room.joined.clear()
                room.host.let_in(1, TOKEN)                  # its image is never carried: only the clock can drop it
                self.assertTrue(room.host.settle(10))
                self.pause(room.host, True)
                time.sleep(1.5)                             # three times JOIN_WITHIN, paused: the join stays
                self.assertEqual([event for event, _ in room.events[1]], ['refused', 'exported'])
                self.pause(room.host, False)
                self.assertTrue(room.joined.wait(10))
        self.assertEqual([event for event, _ in room.events[1]], ['refused', 'exported', 'dropped'])
        self.assertEqual(room.host.outcome, 'ended', room.host.detail)

    def test_a_refused_export_that_comes_after_its_join_was_dropped_ends_nothing(self):
        with Room(self, last_frame=300, game={'never_export': True}) as room:
            self.assertTrue(room.host.reached(40, 30))
            text = b'export'
            room.host._events.put(('game', (pipe.MSG_REFUSED, struct.pack('<HB', pipe.REFUSED_SNAPSHOT, len(text)) + text)))
            self.assertTrue(room.host.settle(10))
        self.assertEqual(room.host.outcome, 'ended', room.host.detail)
        self.assertEqual(len(room.host.history), 300)

    def test_a_restart_during_a_join_relaunches_where_restart_is_a_boot_snapshot(self):
        with Room(self, last_frame=600, game={'never_export': True}, restart_relaunches=True) as room:
            self.assertTrue(room.host.reached(40, 30))
            room.host.let_in(1, TOKEN)                  # its export never comes: the join is under way
            self.assertTrue(room.host.settle(10))
            room.host._events.put(('call', lambda: setattr(room.host, '_request', room.host._request | seat_map.SYS_RESTART)))
        self.assertEqual(room.host.outcome, 'relaunch', room.host.detail)


class SpectatorTests(unittest.TestCase):
    WATCHER = 2                                # the first id above the seats of a two-seat match

    def watched_match(self, rollback_cap=0, **room):
        with Room(self, vacant=(), present=(1,), rollback_cap=rollback_cap, **room) as match:
            self.assertTrue(match.host.reached(120, 30))
            match.host.let_watch(self.WATCHER, TOKEN)
            self.assertTrue(match.joined.wait(30), match.host.snapshot())
            yield match

    def test_a_spectator_sees_every_frame_of_the_match_on_both_tiers_and_plays_no_port(self):
        for cap in (0, 4):
            for match in self.watched_match(rollback_cap=cap, link=dict(latency_ms=2.0, jitter_ms=1.0, loss=0.02)):
                pass
            host, guest, watcher = match.drivers[0], match.drivers[1], match.drivers[self.WATCHER]
            self.assertEqual([event for event, _ in match.events[self.WATCHER]], ['exported', 'watching'], cap)
            first = match.events[self.WATCHER][0][1]['frame']
            for driver in (host, guest, watcher):
                self.assertEqual(driver.outcome, 'ended', (cap, driver.seat, driver.detail))
            self.assertTrue(watcher.watching)
            self.assertFalse(getattr(watcher, 'rolling', False))         # a spectator never runs a frame on a guess
            self.assertEqual(watcher.history, host.history[first:])
            self.assertEqual(match.games[self.WATCHER].state, match.games[0].state)
            self.assertEqual(guest.history, host.history)
            self.assertEqual(host.snapshot()['watchers'], [self.WATCHER])
            self.assertEqual({len(words) for words in host.history}, {2})             # two ports: the seats', none for it
            self.assertEqual(port_words(host.history, 1)[200], scripted_inputs.pad(1, 198))
            self.assertGreater(watcher.stats['catch_up_frames'], 0)
            self.assertEqual(watcher.stats['joins'], 0)

    def test_a_spectator_cut_off_is_never_waited_for(self):
        for match in self.watched_match(watcher={'drop_after': 1.0}):
            match.link.silence(self.WATCHER, True)
        host, watcher = match.drivers[0], match.drivers[self.WATCHER]
        self.assertEqual(host.outcome, 'ended', host.detail)
        self.assertEqual(len(host.history), 600)
        self.assertEqual(host.stats['waits'], 0)
        self.assertEqual(watcher.outcome, 'seat_silent')

    def test_a_spectator_out_of_step_stops_watching_alone(self):
        tamper = scripted_inputs.words_filter({'kind': 'xor', 'frame': 300, 'port': 0, 'mask': 0x40})
        for match in self.watched_match(watcher={'words_filter': tamper}):
            pass
        host, guest, watcher = match.drivers[0], match.drivers[1], match.drivers[self.WATCHER]
        self.assertEqual(watcher.outcome, 'desync', watcher.detail)
        self.assertEqual((host.outcome, guest.outcome), ('ended', 'ended'), (host.detail, guest.detail))
        self.assertEqual(guest.history, host.history)
        self.assertIn(('left', {'reason': 'left'}), match.events[self.WATCHER])
        self.assertEqual(host.snapshot()['watchers'], [])

    def test_a_spectator_needs_an_id_above_the_seats_and_room_for_it(self):
        with Room(self, vacant=(), present=(1,), last_frame=200) as match:
            self.assertTrue(match.host.reached(40, 30))
            match.host.let_watch(1, TOKEN)
            match.host.let_watch(2 + lockstep_watchers(), TOKEN)
            self.assertTrue(match.host.settle(10))
        self.assertEqual(match.events[1][0][1]['reason'], 'no room for this spectator')
        self.assertEqual(match.events[2 + lockstep_watchers()][0][1]['reason'], 'no room for this spectator')
        with self.assertRaises(ValueError):
            LockstepDriver(LateGame(), None, Settings(seat=1, seats=2, delay=2, state=b'x', start_frame=5, watch=True))


def lockstep_watchers():
    return late_join.MAX_WATCHERS


class ImageBoundTests(unittest.TestCase):
    def test_hello_ends_with_the_image_bound_only_for_a_machine_with_the_hook(self):
        name = b'MD'
        head = struct.pack('<HBBIIB', pipe.ABI, 2, pipe.CAP_DIGEST | pipe.CAP_SNAPSHOT, 400_000, 60000, len(name)) + name
        options = struct.pack('<H', 0)
        plain = pipe.parse_hello(head + options + struct.pack('<IB', 0, 0))
        self.assertEqual((plain.image_bound, plain.image_size), (0, 400_000))         # no hook: the snapshot is the image
        hooked = pipe.parse_hello(head + options + struct.pack('<IBI', 0, 0, 250_000))
        self.assertEqual((hooked.image_bound, hooked.image_size), (250_000, 250_000))
        beyond = pipe.parse_hello(head + options + struct.pack('<IBI', 0, 0, pipe.MAX_STATE + 1))
        self.assertEqual(beyond.image_bound, pipe.MAX_STATE + 1)           # review N7: it plays; its joins are refused
        for bad in (struct.pack('<IBI', 0, 0, 0), struct.pack('<IBH', 0, 0, 1)):
            with self.assertRaises(pipe.Broken):
                pipe.parse_hello(head + options + bad)


class StateLoadTests(unittest.TestCase):
    def test_the_hosts_load_waits_for_a_save_every_player_let_in_has_run(self):
        host = LockstepDriver(LateGame(), None, Settings(seat=0, seats=2, vacant=(1,)))
        self.assertTrue(host._may_load())
        host._joined_floor = 100
        self.assertFalse(host._may_load())          # no F8 since: the late player's game has none
        host._last_save = 90
        self.assertFalse(host._may_load())
        host._last_save = 100
        self.assertTrue(host._may_load())
        host._joining[1] = {'first': 150, 'record': None, 'since': 0.0, 'told': 0.0}
        self.assertFalse(host._may_load())


class FakeLateDriver:
    def __init__(self, **state):
        self.state = {'paused': None, 'joining': {}, 'watchers': [], 'vacant': [1], **state}
        self.calls = []

    def snapshot(self):
        return dict(self.state)

    def cancel_join(self, seat, why):
        self.calls.append(('cancel', seat))

    def let_in(self, seat, token):
        self.calls.append(('let_in', seat))

    def let_watch(self, seat, token):
        self.calls.append(('let_watch', seat))


class FakeLateRoom:
    def __init__(self):
        self.calls = []

    def may_let_in(self, guest):
        return None

    def late_settled(self, guest, what, seat=None):
        self.calls.append((guest, what, seat))


class WorkerLetInTests(unittest.TestCase):
    """Review 2 of the late join: « Invite to play » refused leaves no ghost spectator (NEW-1); `late` is changed under its lock
    (NEW-2). The worker's own code, its driver and room faked (no process, no socket)."""
    KARL, WATCHER = 2, 2                        # Karl (guest 2) watches as spectator id 2 of a two-seat match

    def worker(self, **state):
        from retrorecomp.netplay import room_worker
        worker = room_worker.RoomWorker.__new__(room_worker.RoomWorker)
        worker.lock, worker.late_lock = threading.Lock(), threading.Lock()
        worker.events, worker.room = [], FakeLateRoom()
        worker.emit = worker.events.append
        driver = FakeLateDriver(**state)
        worker.match = type('Match', (), {'host': True, 'driver': driver})()
        worker.launched_with = {'info': type('Info', (), {'seats': 2})()}
        worker.late = {self.WATCHER: {'guest': self.KARL, 'token': 1, 'watch': True}}
        return worker, driver

    def test_an_invite_while_paused_is_refused_and_the_spectator_keeps_watching(self):
        worker, driver = self.worker(paused=[300, [0]])
        worker._let_in({'guest': self.KARL}, watch=False)
        self.assertEqual(worker.events, [{'event': 'late_join', 'guest': self.KARL, 'what': 'refused', 'reason': 'the match is paused'}])
        self.assertEqual((driver.calls, worker.room.calls), ([], []))
        self.assertIn(self.WATCHER, worker.late)                            # still its spectator id

    def test_an_invite_retires_the_spectator_id_in_the_driver_and_the_room_before_the_seat_is_asked(self):
        worker, driver = self.worker()
        worker._let_in({'guest': self.KARL}, watch=False)
        self.assertEqual(driver.calls, [('cancel', self.WATCHER), ('let_in', 1)])
        self.assertEqual(worker.room.calls, [(self.KARL, 'left', self.WATCHER)])        # the room: he waits until he plays
        self.assertEqual(set(worker.late), {1})
        # the driver refuses the seat (another export in flight, the rate limit): nothing is left behind, the id is free again
        worker._on_join(1, 'refused', {'reason': 'another player is being let in'})
        self.assertEqual(worker.late, {})
        worker._let_in({'guest': 3}, watch=True)                            # Zoé watches: she gets the id Karl had
        self.assertEqual(driver.calls[-1], ('let_watch', self.WATCHER))

    def test_the_lets_in_and_the_drivers_events_change_late_under_one_lock(self):
        worker, _driver = self.worker(vacant=[])
        stop = threading.Event()
        errors = []

        def events():
            while not stop.is_set():
                try:
                    with worker.late_lock:
                        worker.late[7] = {'guest': 5, 'token': 0, 'watch': True}
                    worker._on_join(7, 'left', {})
                except Exception as error:      # noqa: BLE001 - what the converter's thread would have swallowed
                    errors.append(error)
        thread = threading.Thread(target=events, daemon=True)
        thread.start()
        try:
            for _ in range(2000):
                worker._let_in({'guest': self.KARL}, watch=False)       # no seat: it walks `late` and stops there
        finally:
            stop.set()
            thread.join(10)
        self.assertEqual(errors, [])


if __name__ == '__main__':
    unittest.main()
