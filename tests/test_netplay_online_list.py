"""The online games list (M2), its pure half: netplay/online_list against .build/next-version/M2-contract.md (draft 5).

Every field's bounds both ways, the list, inbox and watch files, the answers of the five calls, sealing the room's key for one
asker, and `Pace` (the site's interval, never faster, the back-off). Everything the site sends is untrusted: random bytes,
hostile values and oversized files must give None or a dropped room, never an exception or a shown text."""
import json
import random
import unittest

from retrorecomp.netplay import internet_key, online_list as rules

ROOM = 'A' * 22
ASK = 'B' * 22
IDENTITY = 'ab' * 32
NOW = 1_765_100_000


def room(**changes):
    row = dict(room=ROOM, system='nes', identity=IDENTITY, game='Contra', host='Lucas', converter='1.15.0', seats_total=2,
               seats_free=1, mode='auto', kind='on_request', late=True, state='lobby', ping_max_ms=80, spectators=None,
               watching=None, age=12)
    row.update(changes)
    return row


def public(**changes):
    values = dict(kind='public', spectators=8, watching=3, ping_max_ms=None, address='81.2.69.160:24611')
    values.update(changes)
    return room(**values)


def listing(rows, **changes):
    data = dict(format='rr-rooms', version=1, generated_utc=NOW, refresh=20, beat=60, paused=False, rooms=rows)
    data.update(changes)
    return json.dumps(data).encode('utf-8')


class RoomTests(unittest.TestCase):
    def test_a_room_of_each_kind_reads_with_every_field(self):
        found = rules.parse_room(room())
        self.assertEqual((found.room, found.game, found.host, found.seats_free, found.address), (ROOM, 'Contra', 'Lucas', 1, None))
        found = rules.parse_room(public())
        self.assertEqual((found.address, found.spectators, found.watching), (('81.2.69.160', 24611), 8, 3))
        self.assertTrue(found.offers('watch'))

    def test_an_on_request_room_never_carries_an_address_or_watch_slots(self):
        for bad in (dict(address='81.2.69.160:24611'), dict(spectators=2), dict(watching=0)):
            self.assertIsNone(rules.parse_room(room(**bad)), bad)

    def test_a_public_room_needs_a_global_ipv4_address_and_ignores_an_ipv6_one(self):
        for bad in ('10.0.0.2:24611', '127.0.0.1:24611', '100.64.0.1:24611', '224.0.0.1:24611', '203.0.113.7:24611',
                    '81.2.69.160:80', '81.2.69.160', 'host.example:24611', '81.2.69.160:99999', '[nonsense]:24611'):
            self.assertIsNone(rules.parse_room(public(address=bad)), bad)
        self.assertIsNone(rules.parse_room(public(address='[2001:db8::1]:24611')).address)

    def test_each_bound_of_the_contract_is_held(self):
        bad = [dict(room='A' * 21), dict(room='A' * 21 + '/'), dict(system='NES'), dict(system='a' * 17),
               dict(identity='ab' * 31), dict(identity='AB' * 32), dict(game=''), dict(game='x' * 81),
               dict(host='Lu'), dict(host='x' * 33), dict(converter='1.15'), dict(seats_total=5), dict(seats_total=1),
               dict(seats_free=3), dict(seats_free=-1), dict(mode='fast'), dict(kind='open'), dict(late=1),
               dict(state='done'), dict(ping_max_ms=9), dict(ping_max_ms=1001), dict(ping_max_ms=True), dict(age=601),
               dict(seats_total=True), dict(room=None)]
        for change in bad:
            self.assertIsNone(rules.parse_room(room(**change)), change)

    def test_names_and_titles_with_control_bidi_or_markup_characters_are_refused_not_repaired(self):
        for text in ('Con‮tra', 'Con\x00tra', 'Con\ntra', '<b>Contra</b>', 'Contra', 'Con tra'):
            self.assertIsNone(rules.parse_room(room(game=text)), repr(text))
            self.assertIsNone(rules.parse_room(room(host=text)), repr(text))
        self.assertEqual(rules.parse_room(room(game='  Pokémon Rouge ')).game, 'Pokémon Rouge')
        self.assertEqual(rules.parse_room(room(host='Zoé')).host, 'Zoé')


class ListTests(unittest.TestCase):
    def test_a_room_that_breaks_the_contract_is_dropped_on_its_own(self):
        view = rules.parse_list(listing([room(), room(room='C' * 22, seats_total=9), public(room='D' * 22)]), NOW)
        self.assertEqual([r.room for r in view.rooms], [ROOM, 'D' * 22])
        self.assertEqual(view.dropped, 1)

    def test_a_repeated_room_is_kept_once_and_at_most_200_are_read(self):
        view = rules.parse_list(listing([room(), room()]), NOW)
        self.assertEqual(len(view.rooms), 1)
        many = [room(room=f'{n:022d}') for n in range(260)]
        self.assertEqual(len(rules.parse_list(listing(many), NOW).rooms), rules.ROOMS_KEPT)

    def test_freshness_is_three_beats_from_the_answers_date(self):
        rows = [room(age=100), room(room='C' * 22, age=170)]
        self.assertEqual(len(rules.parse_list(listing(rows), NOW).rooms), 2)
        self.assertEqual(len(rules.parse_list(listing(rows), NOW + 30).rooms), 1, 'file 30 s old: 170 + 30 > 180')
        stale = rules.parse_list(listing(rows), NOW + 181)
        self.assertTrue(stale.stale)
        self.assertEqual(stale.rooms, ())
        slower = rules.parse_list(listing(rows, beat=240), NOW + 300)
        self.assertEqual(len(slower.rooms), 2, 'the largest beat given to a live room scales the drop (3 x 240)')

    def test_paused_newer_and_broken_files(self):
        self.assertTrue(rules.parse_list(listing([room()], paused=True), NOW).paused)
        self.assertEqual(rules.parse_list(listing([room()], paused=True), NOW).rooms, ())
        self.assertTrue(rules.parse_list(listing([room()], version=2), NOW).newer)
        for data in (b'', b'[]', b'{"format":"rr-rooms"}', listing([], format='rooms'), listing([], paused='no'),
                     listing([], refresh='x', rooms='x'), b'\xff' * 10, b'{' * 100000, b'x' * (rules.LIST_LIMIT + 1)):
            self.assertIsNone(rules.parse_list(data, NOW))

    def test_the_paces_the_file_gives_are_held_in_the_contracts_range(self):
        view = rules.parse_list(listing([], refresh=1, beat=10000), NOW)
        self.assertEqual((view.refresh, view.beat), (10, 240))
        view = rules.parse_list(listing([], refresh=None, beat='x'), NOW)
        self.assertEqual((view.refresh, view.beat), (20, 60))

    def test_random_bytes_never_raise(self):
        generator = random.Random(7)
        for _ in range(300):
            data = bytes(generator.randrange(256) for _ in range(generator.randrange(200)))
            rules.parse_list(data, NOW)
            rules.parse_inbox(data)
            rules.parse_watch(data)
        for _ in range(300):
            row = room(**{key: generator.choice([None, 1, -1, 'x', [], {}, True, 'A' * 22, 10 ** 12])
                          for key in generator.sample(sorted(room()), 3)})
            rules.parse_room(row)
        # review B3: digits of other scripts and superscripts pass str.isdigit and int() refuses some of them
        strange = ['²²²²', '١٢٣٤', '२४६११', '８０', '①', '𝟗', '٠', '81.2.69.160:²²²²', '[2001:db8::1]:²²²²',
                   '81.2.69.160:١٢٣٤', '١.٢.٣', '1.15.٣', 'Ⅻ']
        for _ in range(300):
            row = room(**{key: generator.choice(strange) for key in generator.sample(sorted(room()), 2)})
            rules.parse_room(row)
            rules.retry_after(generator.choice(strange))
        for text in strange:
            self.assertIsNone(rules.digits(text, 8), text)
            self.assertIsNone(rules._match(text, rules.CONVERTER), text)

    def test_a_pseudonym_draws_something_and_carries_no_pile_of_marks(self):
        """Review N2: names of blank letters only, and a pile of combining marks, show as UNNAMED; accents do not."""
        for name in ('\u3164\u3164\u3164', '\u2800\u2800\u2800', 'a' + '\u0301' * 20, '\u115f\u1160 \u3164'):
            # an old pseudonym (the site refuses them for new ones since 7 Dec): listed, shown as « no visible name »
            self.assertEqual(rules.clean_name(name), rules.UNNAMED, repr(name))
            self.assertEqual(rules.parse_room(room(host=name)).host, rules.UNNAMED, repr(name))
        self.assertIsNone(rules.clean_name('<b>'), 'what clean_text refuses is still refused')
        for name in ('Zoé', 'Ngọc Ánh', 'ルーカス', 'Lucas\u3164X'):
            self.assertEqual(rules.clean_name(name), name)


class FilesAndAnswersTests(unittest.TestCase):
    def test_inbox_and_watch_files(self):
        self.assertEqual(rules.parse_inbox(b'{"format":"rr-inbox","version":1,"n":3,"paused":false}'), (3, False))
        self.assertEqual(rules.parse_watch(b'{"format":"rr-watch","version":1,"state":"answered"}'), 'answered')
        for bad in (b'{"format":"rr-inbox","version":2,"n":3,"paused":false}', b'{"format":"rr-inbox","version":1,"n":-1,'
                    b'"paused":false}', b'{"format":"rr-watch","version":1,"state":"accepted"}', b'x' * 2000):
            self.assertIsNone(rules.parse_inbox(bad) or rules.parse_watch(bad), bad[:40])

    def test_a_beat_keeps_only_well_formed_asks_and_at_most_ten(self):
        key = rules.b64url(bytes(32))
        good = dict(ask=ASK, tag='0123456789abcdef', name='Lucas', role='play', pubkey=key, age=3)
        asks = [good, dict(good, ask='C' * 22, name='<x>'), dict(good, ask='D' * 22, pubkey='short')]
        asks += [dict(good, ask=f'{n:022d}') for n in range(20)]
        answer = rules.parse_beat_answer(dict(expires_utc=NOW, beat_seconds=60, look=10, asks=asks))
        self.assertEqual(answer['asks'][0], rules.Ask(ASK, '0123456789abcdef', 'Lucas', 'play', bytes(32), 3))
        self.assertEqual(len(answer['asks']), 8, 'the first ten read, two of them refused')

    def test_the_ask_state_hands_sealed_bytes_only_when_accepted(self):
        sealed = rules.b64url(bytes(74))
        self.assertEqual(rules.parse_ask_state(dict(state='accepted', sealed=sealed))['sealed'], bytes(74))
        self.assertIsNone(rules.parse_ask_state(dict(state='accepted', sealed=rules.b64url(bytes(40)))))
        self.assertIsNone(rules.parse_ask_state(dict(state='accepted', sealed=rules.b64url(bytes(200)))))
        self.assertIsNone(rules.parse_ask_state(dict(state='accepted', sealed=sealed + '=')))
        self.assertEqual(rules.parse_ask_state(dict(state='refused', reason='nope'))['reason'], 'refused')
        self.assertIsNone(rules.parse_ask_state(dict(state='open')))


class BodyTests(unittest.TestCase):
    def fields(self, **changes):
        values = dict(system='nes', identity=IDENTITY, game='Contra', converter='1.15.0', seats_total=2, seats_free=1,
                      mode='auto', kind='on_request', late=True, state='lobby', ping_max_ms=80)
        values.update(changes)
        return values

    def test_what_this_converter_sends_is_refused_before_it_leaves_when_out_of_bounds(self):
        self.assertEqual(rules.publish_body(**self.fields())['v'], 1)
        for change in (dict(seats_total=5), dict(seats_free=3), dict(mode='x'), dict(ping_max_ms=5), dict(identity='x'),
                       dict(port=24611), dict(kind='public'), dict(game='\x00')):
            with self.assertRaises(ValueError, msg=change):
                rules.publish_body(**self.fields(**change))
        body = rules.publish_body(**self.fields(kind='public', port=24611, spectators=8, watching=0))
        self.assertEqual((body['port'], body['spectators']), (24611, 8))

    def test_the_title_sent_is_cleaned_and_cut_and_the_block_list_fits_the_body(self):
        body = rules.publish_body(**self.fields(game='Super  <Mario>‮ Bros. ' + 'x' * 100))
        self.assertEqual(len(body['game']), rules.GAME_CHARS)
        self.assertNotIn('<', body['game'])
        tags = [f'{n:016x}' for n in range(400)]
        body = rules.publish_body(**self.fields(blocked=tags))
        self.assertEqual(body['blocked'], tags[-150:], 'the most recent 150')
        self.assertLessEqual(len(json.dumps(body, separators=(',', ':')).encode()), rules.PUBLISH_BODY)

    def test_answers_and_asks(self):
        self.assertEqual(rules.ask_body(role='watch', pubkey=bytes(32))['pubkey'], 'A' * 43)
        with self.assertRaises(ValueError):
            rules.ask_body(role='play', pubkey=bytes(31))
        with self.assertRaises(ValueError):
            rules.answer_body(accept=True, sealed=bytes(10))
        self.assertEqual(rules.answer_body(accept=False, reason='full'), dict(v=1, accept=False, reason='full'))


class SealingTests(unittest.TestCase):
    def key(self, **addresses):
        return internet_key.key_payload(internet_key.format_key(24611, bytes(range(16)), tests=True, **addresses), tests=True)

    def test_the_room_key_opens_only_for_this_ask_and_this_asker(self):
        payload = self.key(ipv4='81.2.69.160')
        private, public = rules.ask_keys(bytes([1]) * 32)
        sealed = rules.seal_key(ROOM, ASK, public, payload, bytes([2]) * 32)
        self.assertTrue(rules.SEALED_BYTES[0] <= len(sealed) <= rules.SEALED_BYTES[1])
        self.assertEqual(rules.open_key(ROOM, ASK, private, public, sealed), payload)
        self.assertEqual(internet_key.key_from_payload(payload).addresses, ('81.2.69.160',))
        other, other_public = rules.ask_keys(bytes([3]) * 32)
        self.assertIsNone(rules.open_key(ROOM, ASK, other, other_public, sealed), 'another key pair')
        self.assertIsNone(rules.open_key(ROOM, 'C' * 22, private, public, sealed), 'another ask')
        self.assertIsNone(rules.open_key('D' * 22, ASK, private, public, sealed), 'another room')
        broken = bytearray(sealed)
        broken[-1] ^= 1
        self.assertIsNone(rules.open_key(ROOM, ASK, private, public, bytes(broken)))

    def test_every_key_shape_fits_the_sealed_bound(self):
        for addresses in (dict(ipv4='81.2.69.160'), dict(ipv6='2a00:1450::1'), dict(ipv4='81.2.69.160', ipv6='2a00:1450::1')):
            payload = self.key(**addresses)
            self.assertLessEqual(len(payload), 42)
            _private, public = rules.ask_keys(bytes([1]) * 32)
            sealed = rules.seal_key(ROOM, ASK, public, payload, bytes([2]) * 32)
            self.assertTrue(rules.SEALED_BYTES[0] <= len(sealed) <= rules.SEALED_BYTES[1], addresses)

    def test_a_low_order_key_is_refused(self):
        self.assertIsNone(rules.seal_key(ROOM, ASK, bytes(32), self.key(ipv4='81.2.69.160'), bytes([2]) * 32))


class PaceTests(unittest.TestCase):
    def test_never_faster_than_the_site_says_and_never_below_the_floor(self):
        pace = rules.Pace(rules.REFRESH, rules.LIST_BACKOFF, jitter=lambda: 0.5)
        pace.ok(0.0, 1)
        self.assertEqual(pace.interval, 10)
        self.assertFalse(pace.due(9.9))
        self.assertTrue(pace.due(10.0))

    def test_back_off_doubles_with_jitter_and_retry_after_is_a_floor(self):
        pace = rules.Pace(rules.BEAT, rules.ROOM_BACKOFF, jitter=lambda: 0.5)
        pace.ok(0.0, 30)
        pace.failed(0.0)
        self.assertEqual(pace.next_at, 60)               # 30 x 2, capped at 60
        pace = rules.Pace(rules.REFRESH, rules.LIST_BACKOFF, jitter=lambda: 0.5)
        waits = []
        for _ in range(4):
            pace.failed(0.0)
            waits.append(pace.next_at)
        self.assertEqual(waits, [40, 80, 160, 320])
        pace.failed(0.0, retry_after=600)
        self.assertEqual(pace.next_at, 600)
        low = rules.Pace(rules.REFRESH, rules.LIST_BACKOFF, jitter=lambda: 0.0)
        low.failed(0.0)
        self.assertEqual(low.next_at, 30, '-25 %')

    def test_one_request_of_a_kind_in_flight(self):
        pace = rules.Pace(rules.REFRESH, rules.LIST_BACKOFF)
        pace.start()
        self.assertFalse(pace.due(10 ** 6))


if __name__ == '__main__':
    unittest.main()
