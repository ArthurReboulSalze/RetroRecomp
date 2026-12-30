"""The input delay of a match is chosen from half a second of round trips: what one pause in it may do, and what a bad link must still
get (retrorecomp/netplay/link_measure.py). Two real drivers, a host and a guest, up to the host's choice, on a clock, a network and
games that are simulated here: nothing waits, no socket, no thread. `Older` is the rule of 1.15.6, so that each row of the table is
played before and after, and so that a match between the two versions is played as well."""
import heapq
import random
import statistics
import struct
import types
import unittest
from unittest import mock

from retrorecomp.netplay import Settings, link_measure, lockstep, session_pipe as pipe
from retrorecomp.netplay.lockstep import LockstepDriver
from retrorecomp.netplay.rollback import RollbackDriver
from retrorecomp.netplay.room_log import RoomLog

HOST, GUEST = 0, 1
HZ_ROLLBACK, HZ_DELAY = 50, 60


class Older:
    """The measure of 1.15.6: twenty answers, whatever they say."""

    def _own_measure(self):
        if self.measured is None:
            enough = all(len(self._rtt[seat]) >= 5 for seat in self.peers)
            first = min((len(samples) for samples in self._rtt.values()), default=0)
            if enough and first * lockstep.PROBE_EVERY >= self.settings.probe_seconds:
                estimates = [lockstep.link_estimate(samples) for samples in self._rtt.values()]
                self.measured = (max(one for one, _jitter in estimates), max(jitter for _one, jitter in estimates))
        return self.measured


class OlderDelay(Older, LockstepDriver):
    pass


class OlderRollback(Older, RollbackDriver):
    pass


class Game:
    """The game's end of the pipe up to frame 0: its HELLO, then its boot digest once it has started."""
    broken = None

    def __init__(self, hz, caps, starts):
        name = b'FAKE'
        self.hello = struct.pack('<HBBIIB', pipe.ABI, 2, caps, 4096 if caps & pipe.CAP_SNAPSHOT else 0, hz * 1000, len(name)) + name
        self.starts, self.reader, self.asked = starts, pipe.MessageReader(), False

    def send(self, data):
        self.asked = self.asked or any(kind == pipe.MSG_DIGEST for kind, _payload in self.reader.feed(data))
        return True

    def close_pipe(self):
        pass


class Network:
    """Two seats and what is between them. `way(rnd, now)`: one way in ms, or None for a packet lost. `pauses`: (from, to) in seconds,
    a packet that would come in it comes at its end. `frozen`: (seat, from, to), that seat's PC stands still."""

    def __init__(self, drivers, way, pauses, frozen, seed):
        self.drivers, self.way, self.pauses, self.frozen = drivers, way, pauses, frozen
        self.random, self.now, self.queue, self.count = random.Random(seed), 100.0, [], 0

    def monotonic(self):
        return self.now

    def at(self, when, seat, what=None):
        for start, end in self.pauses if what is not None and what[0] == 'net' else ():
            if 100.0 + start <= when < 100.0 + end:
                when = 100.0 + end
        for frozen, start, end in self.frozen:
            if frozen == seat and 100.0 + start <= when < 100.0 + end:
                when = 100.0 + end
        self.count += 1
        heapq.heappush(self.queue, (when, self.count, seat, what))

    def endpoint(self, seat):
        def send(to, data):
            way = self.way(self.random, self.now - 100.0)
            if way is not None:
                self.at(self.now + way / 1000.0, to, ('net', seat, data))
        return types.SimpleNamespace(send=send, close=lambda: None)

    def play(self, games):
        for seat, driver in enumerate(self.drivers):
            driver._last_heard = {peer: self.now for peer in driver.peers}
            driver._deadline = self.now + lockstep.HELLO_WITHIN
            self.at(self.now + 0.001 * seat, seat, ('game', (pipe.MSG_HELLO, games[seat].hello)))
            self.at(self.now + games[seat].starts, seat, ('game', (pipe.MSG_DIGEST_OF, struct.pack('<IQ', 0, 7))))
            self.at(self.now + 0.003 * seat, seat)
        while any(driver.delay is None for driver in self.drivers):
            when, _count, seat, what = heapq.heappop(self.queue)
            self.now = max(self.now, when)
            if self.now > 120.0:
                raise AssertionError([driver.snapshot() for driver in self.drivers])
            driver, ready = self.drivers[seat], [what]
            while self.queue and self.queue[0][0] <= self.now and self.queue[0][2] == seat:      # one round takes all that is there
                ready.append(heapq.heappop(self.queue)[3])
            for item in ready:
                if item is None:
                    self.at(self.now + lockstep.TICK, seat)
                elif item[0] == 'net':
                    driver._net_in(item[1], item[2])
                    while not driver._events.empty():
                        driver._dispatch(driver._events.get_nowait())
                else:
                    driver._dispatch(item)
            driver._step(self.now)
            driver._timers(self.now)
        return self.now - 100.0


def play(way, *, rollback=True, pauses=(), frozen=(), older=(), seed=1, starts=(0.05, 0.1)):
    """The delay the host chose, when the last seat knew it (seconds), and the two drivers."""
    hz, caps = (HZ_ROLLBACK, pipe.CAP_DIGEST | pipe.CAP_SNAPSHOT) if rollback else (HZ_DELAY, pipe.CAP_DIGEST)
    network = Network([], way, pauses, frozen, seed)
    games = [Game(hz, caps, starts[seat]) for seat in (HOST, GUEST)]
    for seat in (HOST, GUEST):
        kind = (OlderRollback if rollback else OlderDelay) if seat in older else (RollbackDriver if rollback else LockstepDriver)
        network.drivers.append(kind(games[seat], network.endpoint(seat), Settings(seat=seat, seats=2, rollback=5 if rollback else 0)))
    with mock.patch.object(lockstep, 'time', types.SimpleNamespace(monotonic=network.monotonic)):
        seconds = network.play(games)
    host, guest = network.drivers
    if host.delay != guest.delay:
        raise AssertionError((host.delay, guest.delay))
    return host.delay, seconds, host, guest


def steady(one_way, spread=1.0, loss=0.0):
    return lambda rnd, _now: None if rnd.random() < loss else one_way + rnd.uniform(-spread, spread)


GOOD, FAR, SLOW, JITTERY, LOSSY = steady(3.5), steady(33.0, 4.0), steady(75.0), steady(60.0, 40.0), steady(10.0, 2.0, loss=0.05)


def bad_wifi(rnd, now):
    """A bad Wi-Fi: it stands still 80 ms in every 200, and its packets come 5 to 25 ms late in between."""
    into = now % 0.2
    return 5.0 + rnd.uniform(0.0, 20.0) + (1000.0 * (0.08 - into) if into < 0.08 else 0.0)


def stops(seed):
    """A Wi-Fi that stops about once a second: 200 to 600 ms each time, 0.5 to 1.5 s between two."""
    chance, found = random.Random(seed), []
    at = chance.uniform(0.0, 1.0)
    while at < 12.0:
        found.append((at, at + chance.uniform(0.2, 0.6)))
        at = found[-1][1] + chance.uniform(0.5, 1.5)
    return tuple(found)


def shortest_delays(older=()):
    """How many of 100 matches in delay mode on such a Wi-Fi start with two frames of delay or fewer."""
    return sum(play(GOOD, rollback=False, pauses=stops(seed), older=older, seed=seed)[0] <= 2 for seed in range(100))


def pauses(*lengths):
    """One pause of each length, half a second between two, the first at every moment of the measure in turn."""
    for step in range(12):
        start, found = 0.1 + 0.05 * step, []
        for length in lengths:
            found.append((start, start + length / 1000.0))
            start = found[-1][1] + 0.5
        yield tuple(found)


def row(way, lengths=(), *, rollback, older=()):
    """(the usual delay, the highest, the longest wait before the match in seconds) over the moments of the pause and the seeds."""
    seen = [play(way, rollback=rollback, pauses=found, older=older, seed=seed)[:2]
            for seed, found in enumerate(pauses(*lengths) if lengths else [()] * 12)]
    delays = [delay for delay, _seconds in seen]
    return round(statistics.median(delays)), max(delays), round(max(seconds for _delay, seconds in seen), 2)


ROWS = (('no pause, home network', GOOD, ()), ('no pause, 66 ms there and back', FAR, ()),
        *((f'one pause of {length} ms, home network', GOOD, (length,)) for length in (200, 400, 600, 1000)),
        *((f'one pause of {length} ms, 66 ms there and back', FAR, (length,)) for length in (200, 400, 600, 1000)),
        ('two pauses of 200 ms', GOOD, (200, 200)), ('two pauses of 400 ms', GOOD, (400, 400)), ('two pauses of 600 ms', GOOD, (600, 600)),
        ('steady 150 ms there and back', SLOW, ()), ('jittery, 40 to 200 ms', JITTERY, ()), ('5 % loss', LOSSY, ()),
        ('bad Wi-Fi, still 80 ms in 200', bad_wifi, ()))


def table():
    lines = [f'{"":44} rollback, 50 Hz: before, after   delay mode, 60 Hz: before, after   wait before, after (s)']
    for name, way, lengths in ROWS:
        found = [row(way, lengths, rollback=rollback, older=older) for rollback in (True, False) for older in ((HOST, GUEST), ())]
        cells = [f'{usual} (at most {most})' for usual, most, _wait in found]
        lines.append(f'{name:44} {cells[0]:>14} {cells[1]:>14}   {cells[2]:>16} {cells[3]:>16}   {max(found[0][2], found[2][2]):8} {max(found[1][2], found[3][2]):6}')
    return '\n'.join(lines)


# (rollback at 50 Hz, delay mode at 60 Hz): the usual delay after the change; `Older` gives the figures before (table()).
WANTED = {'no pause, home network': (1, 2), 'no pause, 66 ms there and back': (2, 4),
          **{f'one pause of {length} ms, home network': (1, 2) for length in (200, 400, 600, 1000)},
          **{f'one pause of {length} ms, 66 ms there and back': (2, 4) for length in (200, 400, 600, 1000)},
          'steady 150 ms there and back': (2, 6), 'jittery, 40 to 200 ms': (2, 7), '5 % loss': (2, 2)}


class DelayTests(unittest.TestCase):
    def test_one_pause_no_longer_fixes_the_delay_and_a_calm_link_gets_what_it_got(self):
        for name, way, lengths in ROWS:
            if name not in WANTED:
                continue
            for rollback, wanted in zip((True, False), WANTED[name]):
                with self.subTest(name, rollback=rollback):
                    usual, most, wait = row(way, lengths, rollback=rollback)
                    self.assertEqual((usual, most), (wanted, wanted))
                    if not lengths:                                 # the same delay as before the change
                        self.assertEqual(row(way, lengths, rollback=rollback, older=(HOST, GUEST))[:2], (wanted, wanted))
                    self.assertLess(wait, 4.0)

    def test_the_older_rule_fails_on_one_pause(self):               # the control: this simulation shows the fault
        self.assertEqual(row(FAR, (600,), rollback=True, older=(HOST, GUEST))[0], 10)
        self.assertEqual(row(FAR, (600,), rollback=False, older=(HOST, GUEST))[0], 15)

    def test_a_calm_link_starts_as_soon_as_before(self):
        for way in (GOOD, FAR, SLOW, LOSSY):
            for rollback in (True, False):
                for seed in range(4):
                    before, after = (play(way, rollback=rollback, older=older, seed=seed)[:2] for older in ((HOST, GUEST), ()))
                    self.assertEqual(before, after)

    def test_a_link_that_stands_still_again_and_again_keeps_the_delay_it_needs(self):
        # Every 0.2 to 1 s, for 80 to 300 ms: one pause of it is never taken for a calm link's. `needs`: what twenty seconds of it ask for.
        for every, still, needs in ((0.2, 0.08, 4), (0.5, 0.15, 5), (0.5, 0.25, 8), (0.7, 0.2, 6)):
            with self.subTest(every=every, still=still):
                for step in range(8):
                    def way(rnd, now, phase=every * step / 8):
                        into = (now + phase) % every
                        return 4.0 + rnd.uniform(0.0, 8.0) + (1000.0 * (still - into) if into < still else 0.0)
                    self.assertGreaterEqual(play(way, rollback=False, seed=step)[0], needs - 1)
        for lengths, least in (((200, 200), 3), ((400, 400), 9), ((600, 600), 14)):      # two in three seconds: what they take of them
            self.assertGreaterEqual(row(GOOD, lengths, rollback=False)[0], least)

    def test_a_wifi_that_stops_about_once_a_second_is_seen_to_come_again(self):
        # Review of 30 December 2026, B3: two seconds of measure saw one stop only too often, and left it out. What is left with three is
        # what 1.15.6 had too: the matches where no stop came in the first half second, a calm link for all anyone can say.
        with mock.patch.object(link_measure, 'MOST', 2.0):
            two_seconds = shortest_delays()
        before, after = shortest_delays(older=(HOST, GUEST)), shortest_delays()
        self.assertLessEqual(after, before + 3)
        self.assertGreater(two_seconds, before + 15)                # the control

    def test_a_pc_that_stands_still_is_a_pause_too(self):
        for seat in (HOST, GUEST):
            for step in range(6):
                start = 0.1 + 0.1 * step
                self.assertEqual(play(FAR, rollback=False, frozen=((seat, start, start + 0.6),), seed=step)[0], 4)

    def test_an_older_version_on_one_side(self):
        # The packets are the same. The host chooses: a new one is enough, and an old guest's own measure moves it by two frames at most
        # (`_worst_path` bounds what a guest says); with an old host the fault stays, never worse than before.
        for length in (400, 1000):
            for rollback, calm in ((True, 2), (False, 4)):
                self.assertLessEqual(row(FAR, (length,), rollback=rollback, older=(GUEST,))[1], calm + 2)
                both_old = row(FAR, (length,), rollback=rollback, older=(HOST, GUEST))
                self.assertLessEqual(row(FAR, (length,), rollback=rollback, older=(HOST,))[1], both_old[1])

    def test_a_pause_left_out_does_not_move_the_time_sync_either(self):
        _delay, _seconds, host, guest = play(FAR, pauses=((0.3, 1.1),))
        for driver, peer in ((host, GUEST), (guest, HOST)):
            self.assertLess(abs(driver._one_way_ms[peer] - 33.0), 4.0)

    def test_the_log_says_what_was_measured(self):
        _delay, _seconds, host, guest = play(FAR, rollback=False, pauses=((0.3, 0.9),))
        self.assertRegex(host.delay_note, r'^delay 4 frames of 16\.7 ms, chosen for 3\d ms one way and \d ms of jitter; seat 2: \d+ answers in '
                                          r'3\.\d s, half within \d+ ms, nine in ten within \d+ ms, slowest \d+ ms, 0 late; '
                                          r'one pause of \d{3} ms not counted \(\d+ answers held\); seat 2 measured 3\d ms one way')
        self.assertRegex(guest.delay_note, r'^delay 4 frames, chosen by the host; seat 1: \d+ answers')
        self.assertRegex(play(GOOD)[2].delay_note, r'^delay 1 frame of 20\.0 ms, .* \(up to 5 more frames are guessed\); seat 2: ')
        shaky = play(bad_wifi, rollback=False)[2].delay_note
        self.assertTrue('stood still' in shaky or 'irregular link' in shaky, shaky)


class LogTests(unittest.TestCase):
    def test_the_room_log_keeps_the_whole_line(self):
        log = RoomLog(None)
        note = play(FAR, pauses=((0.3, 0.9),))[2].delay_note
        self.assertGreater(len(note), 80)
        log.delay(3, note)
        self.assertTrue(log.lines[-1].endswith(f'match 3: {note}'), log.lines)

    def test_the_room_log_keeps_the_last_seat_of_four(self):
        host = play(FAR, pauses=((0.3, 0.9),))[2]
        four = RollbackDriver(Game(50, 0, 0), types.SimpleNamespace(), Settings(seat=HOST, seats=4, rollback=5))
        four._links, four._measures = dict.fromkeys((1, 2, 3), host._links[GUEST]), dict.fromkeys((1, 2, 3), (1000, 1000))
        note = host.delay_note.split(';')[0] + four._links_note()
        self.assertGreater(len(note), 600)                          # where the line was cut
        log = RoomLog(None)
        log.delay(3, note)
        self.assertTrue(log.lines[-1].endswith('seat 4 measured 1000 ms one way and 1000 ms of jitter'), log.lines)


class MeasureTests(unittest.TestCase):
    @staticmethod
    def answers(count, rtt=10.0, first=1.0):
        return [(first + at * link_measure.PROBE_EVERY + rtt / 1000.0, rtt) for at in range(count)]

    def test_enough_answers_and_no_more_on_a_calm_link(self):
        self.assertFalse(link_measure.measure([], 1.0, 0.5).settled)
        self.assertFalse(link_measure.measure(self.answers(19), 1.5, 0.5).settled)
        found = link_measure.measure(self.answers(20), 1.5, 0.5)
        self.assertEqual((found.settled, found.held, found.silences, len(found.kept)), (True, 0, 0, 20))

    def test_a_lone_late_answer_is_no_silence(self):
        answers = self.answers(20)
        answers[10] = (answers[10][0] + 0.3, 310.0)
        found = link_measure.measure(answers, 1.6, 0.5)
        self.assertEqual((found.settled, found.silences, max(found.kept)), (True, 0, 310.0))

    def test_a_silence_is_watched_to_the_end_then_left_out_when_it_stayed_alone(self):
        def held(answers, start, end):
            return [(max(came, end), rtt + max(0.0, end - came) * 1000.0) if came >= start else (came, rtt) for came, rtt in answers]
        once = held(self.answers(118), 1.2, 1.6)
        early = [answer for answer in once if answer[0] <= 3.2]
        self.assertFalse(link_measure.measure(early, 3.2, 0.5).settled)
        found = link_measure.measure(once, once[-1][0], 0.5)
        self.assertFalse(found.settled)                             # not yet three seconds
        found = link_measure.measure(self.answers(3, first=3.95) + once, 4.03, 0.5)
        self.assertEqual((found.settled, found.silences, max(found.kept)), (True, 1, 10.0))
        self.assertAlmostEqual(found.pause_ms, 400.0, delta=30.0)
        twice = held(once, 3.2, 3.6)          # the second one near the end of the three seconds
        found = link_measure.measure(self.answers(3, first=3.95) + twice, 4.03, 0.5)
        self.assertEqual((found.settled, found.silences, found.held, found.irregular), (True, 2, 0, True))
        self.assertGreater(max(found.kept), 350.0)

    def test_nothing_is_decided_while_the_link_stands_still(self):
        silent = link_measure.measure(self.answers(60)[:40] + [(2.2, 160.0)], 4.2, 0.5)      # its last answer came two seconds ago
        self.assertFalse(silent.settled)


if __name__ == '__main__':
    print(table())
