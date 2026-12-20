"""Internet rooms over IPv4 and IPv6 (December 2026): the key, the two listeners, the guest's choice of a family, the limits by /64,
the address a room takes and the opening of a box. Sockets on 127.0.0.1 and ::1 only; every box is made up. No ROM."""
import errno
import hashlib
import socket
import struct
import threading
import time
import unittest
from unittest import mock

from retrorecomp.netplay import control, datagram, dual_stack, handshake, input_records as wire, internet_key, lan_transport, limits
from tests import internet_key_1_15_6 as older
from tests.test_netplay_transport import NONCE_G, NONCE_H, fake_host, joined_guest

SECRET = bytes(range(16))
FOUR, SIX = '86.214.33.17', '2a01:e0a:1:2::5'


class KeyTests(unittest.TestCase):
    def test_a_guest_of_1_15_6_joins_by_ipv4_with_a_key_of_two_addresses(self):
        for ipv6 in (None, SIX):
            key = internet_key.format_key(24611, SECRET, ipv4=FOUR, ipv6=ipv6)
            self.assertEqual(older.joins(key), (FOUR, 24611, SECRET), key)
        self.assertEqual(len(key), 85)

    def test_a_guest_of_1_15_6_is_told_to_update_by_a_key_of_ipv6_alone(self):
        key = internet_key.format_key(24611, SECRET, ipv6=SIX)
        with self.assertRaises(older.Refused) as refused:
            older.joins(key)
        self.assertEqual(refused.exception.args, ('other_version',))

    def test_a_key_says_both_addresses_and_survives_the_online_list(self):
        for ipv4, ipv6 in ((FOUR, None), (FOUR, SIX), (None, SIX)):
            key = internet_key.format_key(24611, SECRET, ipv4=ipv4, ipv6=ipv6)
            found = internet_key.parse_key(f' {key.lower()} ')
            self.assertEqual((found.addresses, found.port, found.secret), (tuple(a for a in (ipv4, ipv6) if a), 24611, SECRET))
            payload = internet_key.key_payload(key)
            self.assertLessEqual(len(payload), 42)              # what the online list's contract seals
            self.assertEqual(internet_key.key_from_payload(payload), found)

    def test_a_version_byte_that_does_not_go_with_its_addresses_is_not_a_key(self):
        def remade(key, version):
            body = bytearray(internet_key.key_payload(key)[:-2])
            body[0] = version
            return 'RR2' + internet_key._base32(bytes(body) + hashlib.blake2b(bytes(body), digest_size=2).digest())
        both, six = internet_key.format_key(24611, SECRET, ipv4=FOUR, ipv6=SIX), internet_key.format_key(24611, SECRET, ipv6=SIX)
        for key, version, code in ((both, 2, 'bad'), (both, 3, 'other_version'), (six, 3, 'other_version')):
            with self.assertRaises(internet_key.InvitationError) as refused:
                internet_key.parse_key(remade(key, version))
            self.assertEqual(refused.exception.code, code)
        self.assertEqual(internet_key.parse_key(remade(six, 1)).addresses, (SIX,))      # 1.15.6 itself could make one


class LimitTests(unittest.TestCase):
    """An IPv6 subscriber owns a whole /64: everything that counts by address counts it as one."""

    def test_an_address_is_counted_by_its_64(self):
        self.assertEqual([limits.source_of(a) for a in ('192.168.1.5', '2a01:e0a:1:2::5', '2a01:e0a:1:2:ffff:1:2:3', '2a01:e0a:1:3::5', '::1')],
                         ['192.168.1.5', '2a01:e0a:1:2::/64', '2a01:e0a:1:2::/64', '2a01:e0a:1:3::/64', '::/64'])

    def test_refusals_joins_and_bans_hold_across_a_64_and_not_beyond(self):
        host = fake_host()
        for number in range(3):                                         # three failures from three addresses of one network
            peer = lan_transport._Peer(mock.Mock(), f'2a01:e0a:1:2::{number + 1}', 5000, 0.0, mock.Mock())
            host._peers.append(peer)
            host._failed(peer, 'tag', 1.0)
        self.assertFalse(host._admission.may_accept(limits.source_of('2a01:e0a:1:2::99'), 2.0))
        self.assertTrue(host._admission.may_accept(limits.source_of('2a01:e0a:1:3::99'), 2.0))
        host = fake_host()
        troll, friend = joined_guest(host, '2a01:e0a:1:2::7'), joined_guest(host, '2a01:e0a:1:3::7')
        self.assertTrue(host.kick(troll.guest_id))
        self.assertIsNone(joined_guest(host, '2a01:e0a:1:2:aaaa::1').guest_id)
        self.assertIsNotNone(friend.guest_id)
        self.assertIsNotNone(joined_guest(host, '2a01:e0a:1:4::7').guest_id)
        host = fake_host()
        self.assertEqual([joined_guest(host, f'2a01:e0a:1:2::{number + 1}', now=float(number)).guest_id is not None for number in range(7)],
                         [True] * 6 + [False])

    def test_datagrams_of_one_64_share_a_bucket_and_the_answer_goes_to_the_address_itself(self):
        up, _down = handshake.udp_keys(handshake.session_key(SECRET, 3, NONCE_G, NONCE_H), 1, 1)
        receiver = datagram.HostReceiver(limits.Counters(), 0.0)
        receiver.begin_match(1, {1: ('2a01:e0a:1:2::5', up)}, 0.0, seat_count=2)
        body = struct.pack('<I', 9)
        accepted = receiver.receive(('2a01:e0a:1:2::77', 6000), datagram.seal(up, wire.PING, 1, 1, 1, body), 0.0)
        self.assertEqual(accepted.address, ('2a01:e0a:1:2::77', 6000))      # a temporary address that changed: the same seat, at once
        self.assertEqual((len(receiver.strangers), len(receiver._buckets)), (0, 1))
        forged = bytearray(datagram.seal(up, wire.PING, 1, 1, 2, body))
        forged[-1] ^= 1
        calls, real = [], datagram.sealing.open_
        with mock.patch.object(datagram.sealing, 'open_', lambda *args: (calls.append(1), real(*args))[1]):
            for number in range(200):                                       # a stranger who has a whole /64 is one stranger
                receiver.receive((f'2a01:e0a:9:9::{number:x}', 6000), bytes(forged), 0.0)
        self.assertEqual((len(calls), len(receiver.strangers)), (limits.STRANGER_BURST, 1))

    def test_a_room_listens_on_a_global_address_of_its_own_and_never_on_all_of_them(self):
        for address in ('::', 'fe80::1', 'fd7a:115c::1', '::ffff:1.2.3.4', '2001:db8::1', '2001:0:4136::1', '2002:5156::1', 'ff02::1', '10.0.0.1', '', None):
            with self.assertRaises(ValueError, msg=address):
                dual_stack.check_bind(address)
        self.assertEqual(dual_stack.check_bind('2A01:0E0A:0001:0002:0:0:0:5'), SIX)
        with self.assertRaises(ValueError):
            dual_stack.check_bind('::1')                                    # under `tests` only
        with self.assertRaises(ValueError):
            lan_transport.RoomHost('192.168.1.5', 24611, SECRET, address6=SIX)      # a local room is over IPv4


def no_loopback6() -> str:
    try:
        with socket.socket(socket.AF_INET6, socket.SOCK_STREAM) as probe:
            probe.bind(('::1', 0))
    except OSError as error:
        return f'no ::1 on this PC ({error})'
    return ''


@unittest.skipIf(no_loopback6(), no_loopback6())
class BothFamiliesTests(unittest.TestCase):
    """A real room on 127.0.0.1 and ::1 at once."""

    def room(self, **settings):
        self.events, self.changed = [], threading.Condition()

        def on_event(event):
            with self.changed:
                self.events.append(event)
                self.changed.notify_all()
        for _ in range(5):
            host = lan_transport.RoomHost('127.0.0.1', 0, SECRET, 4, name='Arthur', tests=True, internet=True, address6='::1', on_event=on_event, **settings)
            self.port = host.open()
            if host.address6:
                break
            host.close()                # that number is taken over IPv6: another
        self.addCleanup(host.close)
        self.assertEqual(host.address6, '::1')
        return host

    def heard(self, name, count=1):
        with self.changed:
            self.assertTrue(self.changed.wait_for(lambda: sum(e['event'] == name for e in self.events) >= count, 10), (name, self.events))
            return [e for e in self.events if e['event'] == name]

    def guest(self, name, ipv4='127.0.0.1', ipv6='::1', secret=SECRET, port=None, **settings):
        key = internet_key.format_key(port or self.port, secret, ipv4=ipv4, ipv6=ipv6, tests=True)
        events = []
        guest = lan_transport.RoomGuest(internet_key.parse_key(key, tests=True), name, tests=True, on_event=events.append, **settings)
        self.addCleanup(lambda: guest._thread and guest.close())
        guest.connect(timeout=5.0)
        return guest, events

    def test_ipv6_is_first_ipv4_is_there_and_the_two_meet_in_one_match(self):
        host = self.room()
        launches = []
        six, six_events = self.guest('Six', on_launch=launches.append)
        four, _events = self.guest('Four', ipv6=None, on_launch=launches.append)
        self.assertEqual((six._host[0], four._host[0]), ('::1', '127.0.0.1'))
        self.assertEqual(next(e for e in six_events if e['event'] == 'joined_room')['path'], 'ipv6')
        self.assertEqual({e['name']: e['address'] for e in self.heard('joined', 2)}, {'Six': '::1', 'Four': '127.0.0.1'})
        info = host.launch(machine='fake', stamp=bytes(32), rom_sha=bytes(32))
        arrived, at_host, at_guests = threading.Condition(), [], []

        def note(where, what):
            with arrived:
                where.append(what)
                arrived.notify_all()
        link = host.link()
        link.open(lambda seat, packet: note(at_host, (seat, wire.decode(packet, 3).time)))
        with arrived:
            arrived.wait_for(lambda: len(launches) == 2, 10)
        seats = {launch.seat: guest for guest in (six, four) for launch in [guest._match.launch]}
        for seat, guest in seats.items():
            guest.launched(info.match_id, control.LAUNCHED_READY)
            guest.link().open(lambda _seat, packet, seat=seat: note(at_guests, (seat, wire.decode(packet).time)))
            guest.link().send(0, wire.encode_ping(seat, 70 + seat))
        with arrived:
            self.assertTrue(arrived.wait_for(lambda: len(at_host) == 2, 10), at_host)
        for seat in seats:
            link.send(seat, wire.encode_ping(0, 80 + seat))
        with arrived:
            self.assertTrue(arrived.wait_for(lambda: len(at_guests) == 2, 10), at_guests)
        self.assertEqual((sorted(at_host), sorted(at_guests)), ([(1, 71), (2, 72)], [(1, 81), (2, 82)]))
        self.assertEqual(link.unheard(), [])

    def test_joining_by_one_family_leaves_no_failed_try_by_the_other(self):
        host = self.room()
        for number in range(5):
            guest, _events = self.guest(f'Karl {number}')
            guest.close()
        self.heard('left', 5)
        failed = {name: count for name, count in host.counters.items() if name.startswith('handshake')}
        self.assertEqual(failed, {}, 'the address not used said nothing to the room')

    def test_a_family_that_does_not_answer_leaves_the_other_one(self):
        self.room()
        real = socket.socket

        class Silent(real):
            """An IPv6 connection a firewall swallows: never made, never refused."""
            def connect_ex(self, address):
                self.bind(('::1', 0))
                self.listen()               # never writable
                return errno.EWOULDBLOCK

        class NoRoute(real):
            def connect_ex(self, address):
                return errno.ENETUNREACH

        def refused(family, kind=None):
            raise OSError(errno.EAFNOSUPPORT, 'no such family')
        for name, six in (('Silent', Silent), ('NoRoute', NoRoute), ('No family', refused)):
            with mock.patch.object(dual_stack, '_tcp', lambda family: (six if family == socket.AF_INET6 else real)(family, socket.SOCK_STREAM)):
                started = time.monotonic()
                guest, _events = self.guest(name)
                self.assertEqual(guest._host[0], '127.0.0.1', name)
                self.assertLess(time.monotonic() - started, 3.0, name)
                with self.assertRaises(lan_transport.RoomError) as told:
                    key = internet_key.format_key(self.port, SECRET, ipv6='::1', tests=True)
                    lan_transport.RoomGuest(internet_key.parse_key(key, tests=True), 'Lea', tests=True).connect(timeout=0.6)
                self.assertEqual(told.exception.code, 'port_closed' if six is Silent else 'no_ipv6', name)

    def test_an_address_refused_over_one_family_still_gets_in_by_the_other_with_the_right_key(self):
        host = self.room()
        with host._lock:
            host._admission._refuse(limits.source_of('::1'), host._clock())
        guest, _events = self.guest('Karl')
        self.assertEqual(guest._host[0], '127.0.0.1')
        with self.assertRaises(lan_transport.RoomError) as refused:
            self.guest('Mallory', secret=bytes(16))
        self.assertEqual(refused.exception.code, 'wrong_key', 'by neither')

    def test_the_room_follows_this_pcs_ipv6_address_and_goes_on_without_one(self):
        host = self.room()
        six, six_events = self.guest('Six', ipv4=None)
        host.move_ipv6(None)
        self.assertEqual(self.heard('room_ipv6')[-1]['address'], None)
        with self.assertRaises(lan_transport.RoomError):
            self.guest('Late', ipv4=None)
        self.guest('Four')                                                    # the key of both still lets in
        host.move_ipv6('::1')
        self.assertEqual(self.heard('room_ipv6', 2)[-1]['address'], '::1')
        again, _events = self.guest('Six again', ipv4=None)
        self.assertEqual(again._host[0], '::1')


if __name__ == '__main__':
    unittest.main()
