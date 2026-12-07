"""The online games list (M2), the converter's side of the site: netplay/online_rooms against a fake site on 127.0.0.1
(tests/online_fake_site.py). No test here touches the live site: `setUp` fails when the service is anything else.

Arthur's word of 7 December (through the lead): the list must not load the OVH hosting. The budget tests drive each state of
contract §7 through 10 simulated minutes, one step per simulated second, and count what reached the site."""
import secrets
import time
import unittest

from retrorecomp import online_link
from retrorecomp.netplay import internet_key, online_list as rules, online_rooms
from tests.online_fake_site import FakeSite

IDENTITY = 'ab' * 32
MINUTES = 10


def offer(**changes):
    values = dict(system='nes', identity=IDENTITY, game='Contra', converter='1.15.0', seats_total=2, seats_free=1, mode='auto',
                  kind='on_request', late=True, state='lobby', ping_max_ms=80)
    values.update(changes)
    return values


class Base(unittest.TestCase):
    def setUp(self):
        self.site = FakeSite()
        self.addCleanup(self.site.close)
        environment = self.site.environment()
        environment.start()
        self.addCleanup(environment.stop)
        # The guard: these tests only ever talk to the fake site on this PC.
        self.assertTrue(online_link.service_url().startswith('http://127.0.0.1:'), online_link.service_url())
        self.host = online_rooms.Site(token=lambda: 'rr1_host')
        self.asker = online_rooms.Site(token=lambda: 'rr1_asker')

    def run_for(self, seconds, *steps, start=0.0):
        """Every step at each simulated second from `start`."""
        for tick in range(int(seconds)):
            for step in steps:
                step(start + tick)
        return start + seconds

    def api_calls(self):
        return sum(self.site.counts[kind] for kind in ('publish', 'beat', 'withdraw', 'ask', 'fetch', 'answer', 'other'))


class FlowTests(Base):
    def test_a_player_asks_the_host_accepts_by_name_and_the_room_key_arrives_sealed(self):
        key = internet_key.format_key(24611, secrets.token_bytes(16), ipv4='81.2.69.160')
        asks = []
        listing = online_rooms.HostListing(self.host, lambda: offer(), asks.append, jitter=lambda: 0.5)
        listing.start()
        self.assertTrue(listing.step(0.0))
        self.assertEqual(listing.state, 'listed')
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None), jitter=lambda: 0.5)
        reader.step(0.0, True)
        (room,) = reader.view.rooms
        self.assertEqual((room.host, room.game, room.address), ('Arthur', 'Contra', None), 'no address in On request')
        flow = online_rooms.AskFlow(self.asker, room, 'play', secrets.token_bytes(32), time.time, jitter=lambda: 0.5)
        flow.step(1.0)
        self.assertEqual(flow.state, 'waiting')
        self.run_for(20, listing.step, start=2.0)
        (ask,) = asks
        self.assertEqual((ask.name, ask.role), ('Lucas', 'play'), 'the host is shown the asker by pseudonym')
        sealed = rules.seal_key(listing.room, ask.ask, ask.pubkey, internet_key.key_payload(key), secrets.token_bytes(32))
        listing.answer(ask.ask, rules.answer_body(accept=True, sealed=sealed))
        self.run_for(5, listing.step, start=22.0)
        self.run_for(10, flow.step, start=27.0)
        self.assertEqual(flow.state, 'accepted')
        self.assertEqual(flow.invitation, internet_key.parse_key(key))
        self.assertIsNone(flow.key, 'the private half is forgotten when the ask ends')
        self.assertEqual(self.site.counts['fetch'], 1, 'one GET, when the watch file said answered')

    def test_a_refusal_and_a_public_room_seen_with_its_address(self):
        self.site.source = '81.2.69.160'
        asks = []
        listing = online_rooms.HostListing(self.host, lambda: offer(kind='public', port=24611, spectators=8, watching=0,
                                                                    ping_max_ms=None), asks.append, jitter=lambda: 0.5)
        listing.start()
        listing.step(0.0)
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        (room,) = reader.view.rooms
        self.assertEqual(room.address, ('81.2.69.160', 24611))
        flow = online_rooms.AskFlow(self.asker, room, 'watch', secrets.token_bytes(32), time.time)
        flow.step(1.0)
        self.run_for(20, listing.step, start=2.0)
        listing.answer(asks[0].ask, rules.answer_body(accept=False, reason='full'))
        self.run_for(5, listing.step, start=22.0)
        self.run_for(10, flow.step, start=27.0)
        self.assertEqual((flow.state, flow.reason), ('refused', 'full'))

    def test_a_sealed_answer_that_does_not_open_connects_nothing(self):
        asks = []
        listing = online_rooms.HostListing(self.host, lambda: offer(), asks.append)
        listing.start()
        listing.step(0.0)
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        flow = online_rooms.AskFlow(self.asker, reader.view.rooms[0], 'play', secrets.token_bytes(32), time.time)
        flow.step(1.0)
        self.run_for(20, listing.step, start=2.0)
        listing.answer(asks[0].ask, rules.answer_body(accept=True, sealed=secrets.token_bytes(80)))
        self.run_for(5, listing.step, start=22.0)
        self.run_for(10, flow.step, start=27.0)
        self.assertEqual((flow.state, flow.last, flow.invitation), ('failed', 'unreadable', None))

    def test_a_room_with_nothing_left_to_offer_is_withdrawn_and_reads_nothing_more(self):
        free = {'seats': 1}
        listing = online_rooms.HostListing(self.host, lambda: offer(seats_free=1) if free['seats'] else None)
        listing.start()
        self.run_for(30, listing.step)
        free['seats'] = 0
        before = sum(self.site.counts.values())
        self.run_for(MINUTES * 60, listing.step, start=30.0)
        self.assertEqual(self.site.counts['withdraw'], 1)
        self.assertEqual(sum(self.site.counts.values()) - before, 1, 'the withdraw, then nothing')
        self.assertEqual(self.site.rooms, {})


class InboxMarkerTests(Base):
    def test_any_change_of_the_inbox_marker_is_a_move_even_backwards(self):
        """Contract draft 7: `n` is the room's sequence on the site, a change marker; file writes may land out of order."""
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        listing.start()
        self.run_for(15, listing.step)
        (room,) = self.site.rooms.values()
        beats = self.site.counts['beat']
        with self.site.lock:
            room['n'] = 5
            self.site._write_inbox(room)
        self.run_for(20, listing.step, start=15.0)
        self.assertEqual(self.site.counts['beat'], beats + 1, 'a move: one beat')
        with self.site.lock:
            room['n'] = 3                       # an older write landed last
            self.site._write_inbox(room)
        self.run_for(20, listing.step, start=35.0)
        self.assertEqual(self.site.counts['beat'], beats + 2, 'backwards is a move too, never a failure')
        self.assertEqual(listing.look.failures, 0)


class BudgetTests(Base):
    """Contract §7: the request budget per state, counted at the site over 10 simulated minutes."""

    def test_page_not_shown_or_minimised_makes_no_request(self):
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        self.run_for(MINUTES * 60, lambda now: reader.step(now, False))
        self.assertEqual(sum(self.site.counts.values()), 0)

    def test_page_shown_reads_the_list_at_its_refresh_and_an_unchanged_list_is_a_304(self):
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None), jitter=lambda: 0.5)
        self.run_for(MINUTES * 60, lambda now: reader.step(now, True))
        reads = self.site.counts['list']
        self.assertLessEqual(reads, MINUTES * 60 // 20 + 1)
        self.assertGreaterEqual(reads, MINUTES * 60 // 20 - 1)
        self.assertEqual(self.site.counts['list_304'], reads - 1, 'only the first read carries a body')
        self.assertEqual(self.site.counts['list_gzip'], 1, 'the body came gzipped (contract draft 6)')
        self.assertIsNotNone(reader.view)
        self.assertEqual(self.api_calls(), 0)
        self.site.refresh = 1                       # the site can't make it go below the floor of 10 s
        self.site.resume()
        self.site.counts.clear()
        self.run_for(MINUTES * 60, lambda now: reader.step(now, True), start=MINUTES * 60.0)
        self.assertLessEqual(self.site.counts['list'], MINUTES * 6 + 1)

    def test_a_published_room_reads_its_inbox_and_beats_at_the_sites_pace(self):
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        listing.start()
        self.run_for(MINUTES * 60, listing.step)
        counts = self.site.counts
        self.assertEqual(counts['publish'], 1)
        self.assertLessEqual(counts['beat'], MINUTES + 1, 'the 60-s keep-alive')
        self.assertLessEqual(counts['inbox'], MINUTES * 6 + 1, 'the inbox every 10 s')
        self.assertGreaterEqual(counts['inbox_304'], counts['inbox'] - 2)
        self.assertEqual(self.api_calls(), counts['publish'] + counts['beat'])

    def test_the_switch_slows_every_interval(self):
        self.site.switch = 'slower'
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        listing.start()
        self.run_for(MINUTES * 60, listing.step)
        self.assertLessEqual(self.site.counts['beat'], MINUTES // 4 + 1)
        self.assertLessEqual(self.site.counts['inbox'], MINUTES * 60 // 40 + 1)

    def test_seat_changes_beat_at_once_but_never_more_than_once_per_8_seconds(self):
        seats = {'free': 1}
        listing = online_rooms.HostListing(self.host, lambda: offer(seats_total=4, seats_free=seats['free']))
        listing.start()
        listing.step(0.0)
        for tick in range(1, 61):
            seats['free'] = 1 + tick % 3            # a change every second
            listing.step(float(tick))
        self.assertLessEqual(self.site.counts['beat'], 60 // 8 + 1)

    def test_asking_reads_the_watch_file_and_makes_two_calls(self):
        listing = online_rooms.HostListing(self.host, lambda: offer())
        listing.start()
        listing.step(0.0)
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        flow = online_rooms.AskFlow(self.asker, reader.view.rooms[0], 'play', secrets.token_bytes(32), time.time,
                                    jitter=lambda: 0.5)
        self.site.counts.clear()
        self.run_for(MINUTES * 60, flow.step)
        self.assertEqual(self.site.counts['ask'], 1)
        self.assertLessEqual(self.site.counts['watch'], 60 // 5 + 2, 'every 5 s until the ask expires (60 s)')
        self.assertEqual(flow.state, 'expired')
        self.assertLessEqual(self.site.counts['fetch'], 1)

    def test_paused_makes_no_api_call_and_the_room_comes_back_after(self):
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        listing.start()
        self.run_for(30, listing.step)
        self.site.pause()
        self.run_for(30, listing.step, start=30.0)
        self.assertEqual(listing.state, 'paused')
        self.site.counts.clear()
        self.run_for(MINUTES * 60, listing.step, start=60.0)
        self.assertEqual(self.api_calls(), 0, 'paused: no PHP call at all')
        self.assertLessEqual(self.site.counts['list'], MINUTES * 60 // 300 + 1)
        self.site.resume()
        self.run_for(400, listing.step, start=MINUTES * 60.0 + 60)
        self.assertEqual(listing.state, 'listed')

    def test_a_closed_list_and_a_failing_one(self):
        self.site.closed = True
        self.site.statics.clear()
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None), jitter=lambda: 0.5)
        reader.step(0.0, True)
        self.assertTrue(reader.closed)
        self.site.closed = False
        self.site.override['list'] = (500, b'oops', {})
        self.site.counts.clear()
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None), jitter=lambda: 0.5)
        self.run_for(2 * MINUTES * 60, lambda now: reader.step(now, True))     # waits of 40, 80, 160 and 320 s
        self.assertEqual(self.site.counts['list'], rules.LIST_FAILURES, 'doubling waits, then it stops')
        self.assertTrue(reader.stopped)
        self.assertEqual(self.api_calls(), 0)
        reader.retry()
        reader.step(2 * MINUTES * 60.0, True)
        self.assertEqual(self.site.counts['list'], rules.LIST_FAILURES + 1, '« Try again » is one request')

    def test_retry_after_is_obeyed(self):
        self.site.override['publish'] = (429, {'error': 'slow_down', 'detail': '120'}, {'Retry-After': '120'})
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.0)
        listing.start()
        self.run_for(119, listing.step)
        self.assertEqual(self.site.counts['publish'], 1)
        del self.site.override['publish']
        self.run_for(5, listing.step, start=119.0)
        self.assertEqual((self.site.counts['publish'], listing.state), (2, 'listed'))


class HostileSiteTests(Base):
    def test_bad_answers_are_failures_never_shown_text(self):
        for body in (b'<html>404</html>', b'{"room":"x"}', b'{"room":"' + b'A' * 22 + b'","inbox":"../../etc","expires_utc":1765100000}'):
            self.site.override['publish'] = (200, body, {})
            listing = online_rooms.HostListing(self.host, lambda: offer())
            listing.start()
            listing.step(0.0)
            self.assertIsNone(listing.room, body)
        self.site.override['list'] = (200, b'{"format":"rr-rooms"' + b' ' * (rules.LIST_LIMIT + 10) + b'}', {})
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        self.assertIsNone(reader.view)

    def test_failure_meanings_are_fixed_codes(self):
        refused = online_rooms.SiteRefused
        cases = {(401, 'whatever'): 'sign_in', (429, 'slow_down'): 'busy', (503, 'list_full'): 'full',
                 (503, 'maintenance'): 'paused', (404, 'room_gone'): 'room_gone', (404, '<b>'): 'closed',
                 (409, 'room_full'): 'room_full', (400, 'ipv4_needed'): 'ipv4_needed', (418, 'teapot'): 'refused'}
        for (status, code), meaning in cases.items():
            self.assertEqual(online_rooms.failure(refused(status, code)), meaning)
        self.assertEqual(online_rooms.failure(online_rooms.SiteDown()), 'network')

    def test_signed_out_publishes_nothing(self):
        listing = online_rooms.HostListing(online_rooms.Site(token=lambda: None), lambda: offer())
        listing.start()
        listing.step(0.0)
        self.assertEqual((listing.state, self.api_calls()), ('sign_in', 0))


if __name__ == '__main__':
    unittest.main()
