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
        passcode = secrets.token_bytes(internet_key.PASS_BYTES)
        sealed = rules.seal_key(listing.room, ask.ask, ask.pubkey, internet_key.online_payload(key, passcode),
                                secrets.token_bytes(32))
        listing.answer(ask.ask, rules.answer_body(accept=True, sealed=sealed))
        self.run_for(5, listing.step, start=22.0)
        self.run_for(10, flow.step, start=27.0)
        self.assertEqual(flow.state, 'accepted')
        self.assertEqual(flow.invitation, internet_key.parse_key(key))
        self.assertEqual(flow.passcode, passcode, "the ask's own pass, which the HELLO shows (review B4)")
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

    def test_retry_after_is_obeyed_from_the_header_alone_or_from_the_detail_alone(self):
        """Review B2: the header is read (the contract's word); a body's `detail` only as a second source."""
        for answer, headers in (({'error': 'slow_down'}, {'Retry-After': '120'}),
                                ({'error': 'slow_down', 'detail': '120'}, {})):
            self.site.counts.clear()
            self.site.override['publish'] = (429, answer, headers)
            listing = online_rooms.HostListing(online_rooms.Site(token=lambda: 'rr1_host'), lambda: offer(), jitter=lambda: 0.0)
            listing.start()
            self.run_for(119, listing.step)
            self.assertEqual(self.site.counts['publish'], 1, headers)
            del self.site.override['publish']
            self.run_for(5, listing.step, start=119.0)
            self.assertEqual((self.site.counts['publish'], listing.state), (2, 'listed'), headers)
            listing.withdraw_now()

    def test_a_retry_after_that_is_not_ascii_digits_gets_the_default_back_off(self):
        """Review B3: « ² » passes str.isdigit and int() refuses it; it never raised out of the call."""
        for value in ('²', '١٢٠', '12a', '', '9' * 20):
            header = value if value.isascii() or value == '²' else None        # an HTTP header is Latin-1 at most
            self.site.override['publish'] = (429, {'error': 'slow_down', 'detail': value}, {'Retry-After': header})
            with self.assertRaises(online_rooms.SiteRefused) as caught:
                self.host.api('POST', 'netplay/rooms', rules.publish_body(**offer()))
            self.assertEqual(caught.exception.status, 429)
            self.assertIsNone(caught.exception.retry_after, repr(value)) if value != '9' * 20 else None
        self.assertEqual(rules.retry_after('99999'), rules.RETRY_AFTER_MAX, 'held at 600 (N6)')


class ReviewBackOffTests(Base):
    """Review B1 (7 Dec 2026): an event never cancels a back-off, and a Retry-After is a floor for every kind of request."""

    def published(self, **site):
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        listing.start()
        listing.step(0.0)
        self.assertEqual(listing.state, 'listed')
        with self.site.lock:                    # the inbox file goes (a room expired, or a slip of the site's)
            self.site.statics.pop(f'/netplay/inbox/{listing.inbox}.json')
        return listing

    def test_inbox_gone_and_beats_answered_429_retry_after_60(self):
        listing = self.published()
        self.site.override['beat'] = (429, {'error': 'slow_down'}, {'Retry-After': '60'})
        self.run_for(149, listing.step, start=1.0)
        self.assertLessEqual(self.site.counts['beat'], 3, 'one beat, then one per Retry-After at most')

    def test_inbox_gone_and_beats_accepted(self):
        listing = self.published()
        self.run_for(MINUTES * 60, listing.step, start=1.0)
        self.assertLessEqual(self.site.counts['beat'], MINUTES + 1, 'the 60-s keep-alive, plus one for the 404')
        self.assertLessEqual(self.site.counts['inbox'], MINUTES + 4, 'the inbox read backs off while the file is missing')

    def asking(self):
        listing = online_rooms.HostListing(self.host, lambda: offer())
        listing.start()
        listing.step(0.0)
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        flow = online_rooms.AskFlow(self.asker, reader.view.rooms[0], 'play', secrets.token_bytes(32), time.time,
                                    jitter=lambda: 0.5)
        flow.step(0.0)
        self.assertEqual(flow.state, 'waiting')
        # the watch file says « answered » at every read, always as a 200 (no Last-Modified, so never a 304)
        self.site.override['watch'] = (200, {'format': 'rr-watch', 'version': 1, 'state': 'answered'}, {})
        self.site.counts.clear()
        return flow

    def test_watch_answered_at_every_read_and_the_get_answers_429(self):
        flow = self.asking()
        self.site.override['fetch'] = (429, {'error': 'slow_down'}, {'Retry-After': '60'})
        self.run_for(60, flow.step, start=1.0)
        self.assertEqual(self.site.counts['fetch'], 1, 'one GET, then the floor')

    def test_watch_answered_at_every_read_and_the_get_says_waiting(self):
        flow = self.asking()
        self.run_for(60, flow.step, start=1.0)
        self.assertLessEqual(self.site.counts['fetch'], 60 // flow.FALLBACK_EVERY + 1, 'one GET per 10 s at most')
        self.assertGreaterEqual(self.site.counts['fetch'], 2)

    def test_a_retry_after_holds_every_kind_that_shares_the_floor(self):
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None, floor=self.host.floor), jitter=lambda: 0.5)
        self.site.override['publish'] = (429, {'error': 'slow_down'}, {'Retry-After': '90'})
        listing.start()
        listing.step(0.0)
        self.site.counts.clear()
        self.run_for(89, lambda now: reader.step(now, True), listing.step, start=1.0)
        self.assertEqual(sum(self.site.counts.values()), 0, 'nothing of any kind before the Retry-After expires')
        del self.site.override['publish']
        self.run_for(5, lambda now: reader.step(now, True), listing.step, start=90.0)
        self.assertEqual((self.site.counts['list'], self.site.counts['publish']), (1, 1))

    def test_the_one_republish_after_a_lost_room_ends_in_lost_when_it_fails(self):
        """Review N1: after a lost room, ONE republish; it failing ends in 'lost', not a publish every back-off."""
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        listing.start()
        listing.step(0.0)
        self.site.override['beat'] = (429, {'error': 'slow_down'}, {})          # busy, with no Retry-After: back-off only
        self.site.override['publish'] = (429, {'error': 'slow_down'}, {})
        self.run_for(MINUTES * 60, listing.step, start=1.0)
        self.assertEqual(listing.state, 'lost')
        self.assertLessEqual(self.site.counts['publish'], 2, 'the first publish and the one republish')
        pace = rules.Pace(rules.BEAT, rules.ROOM_BACKOFF, lambda: 0.5)
        pace.failures = 1500
        pace.failed(0.0)                        # 2^1500 overflowed math.pow before (N1)
        self.assertLessEqual(pace.next_at, rules.ROOM_BACKOFF * 1.25)


class SecondReviewTests(Base):
    """The second pass of 7 December 2026 (.build/reviews/m2-converter-security-review2.md)."""

    def test_public_then_on_request_withdraws_at_once_and_the_address_leaves_the_list(self):
        """F1: what only a publish says (the kind, the port, the watch slots, the max ping, the block list) changing
        withdraws the room and publishes it again; the address never stays in the list of a room now « On request »."""
        self.site.source = '81.2.69.160'
        kind = {'public': True}

        def describe():
            if kind['public']:
                return offer(kind='public', port=24611, spectators=8, watching=0)
            return offer()
        listing = online_rooms.HostListing(self.host, describe, jitter=lambda: 0.5)
        listing.start()
        listing.step(0.0)
        self.assertEqual([room.get('port') for room in self.site.rooms.values()], [24611])
        kind['public'] = False
        listing.step(1.0)
        self.assertEqual((self.site.counts['withdraw'], self.site.rooms), (1, {}), 'withdrawn at once')
        self.run_for(30, listing.step, start=2.0)
        self.assertEqual(self.site.counts['publish'], 2, 'published again at the publish pace')
        (room,) = self.site.rooms.values()
        self.assertEqual((room['kind'], room.get('port')), ('on_request', None))
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        self.assertEqual([(r.kind, r.address) for r in reader.view.rooms], [('on_request', None)])
        self.assertNotIn(b'81.2.69.160', self.site.statics['/netplay/rooms-v1.json'][0])
        self.run_for(MINUTES * 60, listing.step, start=32.0)
        self.assertEqual((self.site.counts['publish'], self.site.counts['withdraw']), (2, 1), 'nothing changed since')

    def test_a_new_block_or_max_ping_republishes_but_the_beat_fields_do_not(self):
        state = {'free': 1, 'blocked': (), 'ping': 80}
        listing = online_rooms.HostListing(self.host, lambda: offer(seats_total=4, seats_free=state['free'],
                                                                    blocked=state['blocked'], ping_max_ms=state['ping']))
        listing.start()
        listing.step(0.0)
        state['free'] = 2
        self.run_for(30, listing.step, start=1.0)
        self.assertEqual((self.site.counts['publish'], self.site.counts['withdraw']), (1, 0), 'a seat is a beat, not a publish')
        state['blocked'] = ('ab' * 8,)
        self.run_for(30, listing.step, start=31.0)
        self.assertEqual((self.site.counts['publish'], self.site.counts['withdraw']), (2, 1))
        self.assertEqual(next(iter(self.site.rooms.values()))['blocked'], ['ab' * 8], 'the site has the block at once')
        state['ping'] = 120
        self.run_for(30, listing.step, start=61.0)
        self.assertEqual((self.site.counts['publish'], self.site.counts['withdraw']), (3, 2))

    def test_an_ask_that_raises_ends_after_two_tries(self):
        """F2: an exception in the ask's own step never keeps it « asking » for ever."""
        listing = online_rooms.HostListing(self.host, lambda: offer())
        listing.start()
        listing.step(0.0)
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        flow = online_rooms.AskFlow(self.asker, reader.view.rooms[0], 'play', secrets.token_bytes(32), time.time,
                                    jitter=lambda: 0.5)
        from unittest.mock import patch
        self.site.counts.clear()
        with patch.object(rules, 'parse_ask_answer', side_effect=ValueError('a bug')):
            self.run_for(MINUTES * 60, flow.step, start=1.0)
        self.assertEqual((flow.state, flow.last), ('failed', 'refused'))
        self.assertEqual(self.site.counts['ask'], 2)
        self.assertIsNone(flow.key, 'the private half is forgotten')

    def test_an_ask_not_sent_waits_before_the_next_try_and_already_asked_ends_it(self):
        """S3: 5 s × 2^failures (10 s with no jitter's spread), never at once; `already_asked` ends the ask."""
        listing = online_rooms.HostListing(self.host, lambda: offer())
        listing.start()
        listing.step(0.0)
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
        reader.step(0.0, True)
        room = reader.view.rooms[0]
        self.site.override['ask'] = (429, {'error': 'slow_down'}, {})
        flow = online_rooms.AskFlow(self.asker, room, 'play', secrets.token_bytes(32), time.time, jitter=lambda: 0.5)
        self.site.counts.clear()
        self.run_for(10, flow.step, start=0.0)
        self.assertEqual(self.site.counts['ask'], 1, 'no second POST within 10 s')
        self.run_for(2, flow.step, start=10.0)
        self.assertEqual(self.site.counts['ask'], 2)
        self.site.override['ask'] = (409, {'error': 'already_asked'}, {})
        flow = online_rooms.AskFlow(self.asker, room, 'play', secrets.token_bytes(32), time.time)
        flow.step(100.0)
        self.assertEqual((flow.state, flow.last), ('failed', 'busy'))

    def test_a_bad_inbox_file_beats_once_until_a_good_read(self):
        """F4: a file that does not parse resyncs with ONE beat, not one per failed read. The keep-alive is the sparsest the
        contract allows (240 s), so that a beat per failed read (every 60 s at most, once backed off) cannot hide in it."""
        self.site.beat_seconds = 240
        listing = online_rooms.HostListing(self.host, lambda: offer(), jitter=lambda: 0.5)
        listing.start()
        listing.step(0.0)
        self.assertEqual(listing.beat.interval, 240)
        self.site.override['inbox'] = (200, b'not json', {})
        beats = self.site.counts['beat']
        self.run_for(MINUTES * 60, listing.step, start=1.0)
        bad = self.site.counts['inbox']
        self.assertGreaterEqual(bad, 8, 'the bad file was read again and again')
        self.assertLessEqual(self.site.counts['beat'] - beats, 1 + MINUTES * 60 // 240, 'one resync beat, then the keep-alive')
        del self.site.override['inbox']                 # a good read ends it; the next bad file resyncs once more
        self.run_for(120, listing.step, start=MINUTES * 60.0 + 1)
        self.assertFalse(listing.inbox_missing)
        self.site.override['inbox'] = (200, b'not json', {})
        beats = self.site.counts['beat']
        self.run_for(120, listing.step, start=MINUTES * 60.0 + 121)
        self.assertEqual(self.site.counts['beat'] - beats, 1)

    def test_a_publish_that_lands_with_a_withdraw_on_another_thread_leaves_no_room(self):
        """Third pass (a): withdraw_now on the sign-out's thread, between the publish's answer and the room being set."""
        listing = online_rooms.HostListing(self.host, lambda: offer())
        listing.start()
        real = listing.handover

        class Race:
            """The handover lock, with the other thread's withdraw_now run just before the publish takes it."""
            first = True

            def __enter__(self):
                if Race.first:
                    Race.first = False
                    listing.handover = real
                    listing.withdraw_now()
                    listing.handover = self
                return real.__enter__()

            def __exit__(self, *exc):
                return real.__exit__(*exc)
        listing.handover = Race()
        listing.step(0.0)
        self.assertIsNone(listing.room)
        self.assertEqual((self.site.counts['publish'], self.site.counts['withdraw'], self.site.rooms), (1, 1, {}))


class ReviewHostileRowTests(Base):
    """Review B3: one hostile room or answer never freezes the list; a step that raises ends its request as a failure."""

    def test_a_non_ascii_digit_in_a_port_drops_that_room_alone(self):
        good = dict(room='B' * 22, system='nes', identity=IDENTITY, game='Contra', host='Arthur', converter='1.15.0',
                    seats_total=2, seats_free=1, mode='auto', kind='public', late=False, state='lobby', age=3,
                    spectators=8, watching=0, address='81.2.69.160:24611')
        rooms = [good] + [dict(good, room=letter * 22, address=address) for letter, address in
                          (('C', '81.2.69.160:²²²²'), ('D', '[2001:db8::1]:²²²²'), ('E', '81.2.69.160:١٢٣٤'))]
        rooms.append(dict(good, room='F' * 22, converter='١.٢.٣'))
        data = {'format': 'rr-rooms', 'version': 1, 'generated_utc': 1_765_000_000, 'refresh': 20, 'beat': 60,
                'paused': False, 'rooms': rooms}
        import json
        view = rules.parse_list(json.dumps(data, ensure_ascii=False).encode('utf-8'), 1_765_000_010)
        self.assertEqual([room.room for room in view.rooms], ['B' * 22])
        self.assertEqual(view.dropped, 4)

    def test_a_step_that_raises_ends_its_request_and_the_list_is_read_again(self):
        reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None), jitter=lambda: 0.5)
        from unittest.mock import patch
        with patch.object(rules, 'parse_list', side_effect=ValueError('a bug')):
            self.assertTrue(reader.step(0.0, True))
        self.assertFalse(reader.pace.busy, 'the read is ended as a failure, its back-off runs')
        reader.step(100.0, True)
        self.assertIsNotNone(reader.view)
        reader.pace.busy = True                 # « Try again » frees a read that something left in flight
        reader.stopped = True
        reader.retry()
        self.assertTrue(reader.pace.due(1000.0))


class ReviewExitTests(Base):
    """Review S2: the room is withdrawn at sign-out (before the token goes) and at exit; a publish in flight then too."""

    def test_withdraw_at_sign_out_and_at_exit(self):
        token = {'value': 'rr1_host'}
        site = online_rooms.Site(token=lambda: token['value'])
        listing = online_rooms.HostListing(site, lambda: offer())
        listing.start()
        listing.step(0.0)
        self.assertEqual(len(self.site.rooms), 1)
        listing.withdraw_now()                  # sign-out: called while the token still exists
        token['value'] = None
        self.assertEqual((self.site.counts['withdraw'], self.site.rooms), (1, {}))
        self.assertFalse(listing.step(1.0), 'a withdrawn listing does nothing more')

    def test_a_publish_that_lands_after_the_withdraw_is_withdrawn_at_once(self):
        listing = online_rooms.HostListing(self.host, lambda: offer())
        listing.start()
        real = self.host.api

        def slow(method, route, payload=None, **keywords):
            answer = real(method, route, payload, **keywords)
            if method == 'POST' and route == 'netplay/rooms':
                listing.withdraw_now()          # the window closed while the publish was in flight
            return answer
        self.host.api = slow
        listing.step(0.0)
        self.assertEqual((self.site.counts['publish'], self.site.counts['withdraw'], self.site.rooms), (1, 1, {}))

    def test_the_service_waits_for_the_withdraw_when_it_closes(self):
        from retrorecomp.multiplayer_online import OnlineService
        service = OnlineService(site=self.host)
        service.publish(lambda: offer())
        service.listing.step(0.0)
        self.site.delay['withdraw'] = 0.8               # a slow line: without the wait, close would return before it lands
        service.close()
        self.assertEqual((self.site.counts['withdraw'], self.site.rooms), (1, {}), 'withdrawn before close returns')

    def test_sign_out_withdraws_through_the_service_and_the_converter_asks_for_it_first(self):
        from types import SimpleNamespace
        from retrorecomp.gui_multiplayer import MultiplayerMixin
        from retrorecomp.multiplayer_online import OnlineService
        service = OnlineService(site=self.host)
        service.publish(lambda: offer())
        service.listing.step(0.0)
        app = SimpleNamespace(multiplayer_window=SimpleNamespace(online=service))
        withdraw = MultiplayerMixin.multiplayer_signing_out(app)
        withdraw()
        self.assertEqual((self.site.counts['withdraw'], self.site.rooms, service.listing), (1, {}, None))
        self.assertIsNone(MultiplayerMixin.multiplayer_signing_out(SimpleNamespace(multiplayer_window=None)))
        service.close()

    def test_a_publish_in_flight_at_sign_out_is_withdrawn_with_the_token_read_then(self):
        """Second review F5: the token is gone when the publish lands; the withdraw uses the one withdraw_now read."""
        token = {'value': 'rr1_host'}
        site = online_rooms.Site(token=lambda: token['value'])
        listing = online_rooms.HostListing(site, lambda: offer())
        listing.start()
        real = site.api

        def landing(method, route, payload=None, **keywords):
            answer = real(method, route, payload, **keywords)
            if method == 'POST' and route == 'netplay/rooms':
                listing.withdraw_now()          # sign-out: while the token still exists
                token['value'] = None           # then the token goes, before the publish's answer is handled
            return answer
        site.api = landing
        listing.step(0.0)
        self.assertEqual((self.site.counts['publish'], self.site.counts['withdraw'], self.site.rooms), (1, 1, {}))

    def test_public_calls_go_over_ipv4_only(self):
        from unittest.mock import patch
        families = []
        real = online_link._call

        def spy(*args, family=None, **keywords):
            families.append(family)
            return real(*args, family=family, **keywords)
        self.site.source = '81.2.69.160'
        with patch.object(online_link, '_call', spy):
            listing = online_rooms.HostListing(self.host, lambda: offer(kind='public', port=24611, spectators=8, watching=0))
            listing.start()
            listing.step(0.0)
            listing.withdraw_now()
            on_request = online_rooms.HostListing(self.host, lambda: offer())
            on_request.start()
            on_request.step(1.0)
        from retrorecomp import service_link
        self.assertEqual(families, [service_link.IPV4, service_link.IPV4, None])


class LiveServiceGuardTests(unittest.TestCase):
    """Review S6: in a test process, the online list never reaches a service that is not on this PC's loopback."""

    def test_a_test_that_forgot_its_fake_site_reaches_nothing(self):
        from unittest.mock import patch
        with patch.dict('os.environ', {'RETRO_RECOMP_SERVICE': 'https://retro-recomp.com'}):
            self.assertEqual(online_rooms.service_base(), '')
            with patch.object(online_link, '_call', side_effect=AssertionError('the live site was called')), \
                    patch('retrorecomp.service_link.exchange', side_effect=AssertionError('the live site was read')):
                with self.assertRaises(online_rooms.SiteDown):
                    online_rooms.Site(token=lambda: 'rr1_host').api('GET', 'netplay/asks/' + 'A' * 22)
                with self.assertRaises(online_rooms.SiteDown):
                    online_rooms.Site(token=lambda: None).static(online_rooms.LIST_PATH, None, 1024)
                reader = online_rooms.ListReader(online_rooms.Site(token=lambda: None))
                reader.step(0.0, True)
                self.assertEqual(reader.last, 'network')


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
