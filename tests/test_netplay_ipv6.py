"""Internet rooms over IPv4 and IPv6 (December 2026): the key, the two listeners, the guest's choice of a family, the limits by /64,
the address a room takes and the opening of a box. Sockets on 127.0.0.1 and ::1 only; every box is made up. No ROM."""
import errno
import hashlib
import socket
import struct
import tempfile
import threading
import time
import unittest
from unittest import mock

from retrorecomp.netplay import (WorkerProcess, adapters, control, datagram, dual_stack, handshake, input_records as wire, internet_key, ipv6_address,
                                 lan_transport, limits, lobby_client, reach, reach6, room_ipv6)
from retrorecomp.netplay.ipv6_address import Address6
from tests import internet_key_1_15_6 as older
from tests.test_netplay_reach import BOX, FAULT, LOCAL, SOAP_HEAD, SOAP_TAIL, FakeClock, FakeNetwork, FakeOpener, ssdp_answer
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
                         ['192.168.1.5', '2a01:e0a:1:2::/64', '2a01:e0a:1:2::/64', '2a01:e0a:1:3::/64', '0:0:0:0::/64'])
        import ipaddress
        for address in ('2A01:0E0A:0001:0002::5', '2a01:e0a::1:2:3', '2a01:e0a:1:2:3:4:5:6', 'fe80::1%12', '::', '2a01::',
                        '2001:db8:0:0:1::1', '1::2:3:4:5:6:7'):
            expected = ipaddress.IPv6Network((ipaddress.IPv6Address(address.split('%')[0]), 64), strict=False).network_address
            self.assertEqual(limits.source_of(address), ':'.join(f'{part:x}' for part in struct.unpack('>4H', expected.packed[:8])) + '::/64', address)
        self.assertEqual([limits.source_of(a) for a in ('::ffff:1.2.3.4', 'nonsense:1', '1:2:3:4:5:6:7:8:9')],
                         ['::ffff:1.2.3.4', 'nonsense:1', '1:2:3:4:5:6:7:8:9'], 'not what a socket gives: themselves, never a /64 shared')

    def test_a_strangers_datagram_costs_little_before_it_is_checked_whatever_its_family(self):
        """Review F1: each IPv6 datagram was parsed whole before its size was looked at (about 40 µs against 1 µs)."""
        up, _down = handshake.udp_keys(handshake.session_key(SECRET, 3, NONCE_G, NONCE_H), 1, 1)
        receiver = datagram.HostReceiver(limits.Counters(), 0.0)
        receiver.begin_match(1, {1: ('2a01:e0a:1:2::5', up)}, 0.0, seat_count=2)
        good = bytearray(datagram.seal(up, wire.PING, 1, 1, 1, struct.pack('<I', 9)))
        good[-1] ^= 1
        sources = {family: [((f'10.{n >> 8 & 255}.{n & 255}.1' if family == 4 else f'2a02:{n:x}:1:1::{n:x}%7'), 6000) for n in range(4000)]
                   for family in (4, 6)}
        with mock.patch.object(datagram.sealing, 'open_', return_value=None):
            costs = {}
            for family, addresses in sources.items():
                started = time.perf_counter()
                for source in addresses:
                    receiver.receive(dual_stack.clean(source), b'x' * 12, 0.0)
                    receiver.receive(dual_stack.clean(source), bytes(good), 0.0)
                costs[family] = time.perf_counter() - started
        self.assertLess(costs[6], 3 * costs[4] + 0.02, costs)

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
                self.assertEqual(told.exception.code, 'ipv6_silent' if six is Silent else 'no_ipv6', name)       # review F9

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


@unittest.skipIf(no_loopback6(), no_loopback6())
class WorkerTests(unittest.TestCase):
    def test_two_worker_processes_meet_over_ipv6_and_the_room_moves(self):
        """The converter's own way: a config, a process each, the events back."""
        with tempfile.TemporaryDirectory() as folder:
            config, _key = lobby_client.host_config('127.0.0.1', 0, 'Arthur', 'per_player', folder, tests=True, internet=True, address6='::1')
            host = WorkerProcess(config).start()
            guest = None
            try:
                opened = host.wait_event('room_open', 30)
                self.assertIsNotNone(opened, host.events)
                if opened['address6'] is None:
                    self.skipTest('that port number is taken over IPv6')
                self.assertEqual(opened['address6'], '::1')
                key = internet_key.format_key(opened['port'], bytes.fromhex(config['room']['secret']), ipv6='::1', tests=True)
                guest = WorkerProcess(lobby_client.guest_config(key, 'Nadia', folder, tests=True)).start()
                self.assertEqual((guest.wait_event('joined_room', 30) or {}).get('path'), 'ipv6', guest.events)
                self.assertEqual(host.wait_event('joined', 30)['address'], '::1')
                host.call('room_ipv6', address='')
                moved = host.wait_event('room_ipv6', 10)
                self.assertEqual(moved['address'], None)
                host.call('room_ipv6', address='10.0.0.1')              # never an address that is not one: said, the room goes on
                self.assertIsNotNone(host.wait_event('room_trouble', 10))
            finally:
                for worker in (guest, host):
                    if worker is not None:
                        worker.call('close_room')
                        worker.join(30)
                        worker.cleanup()


class AddressTests(unittest.TestCase):
    """Which address of this PC a room takes. The system's answers are made up."""

    def test_stable_before_temporary_and_not_the_network_cards_own(self):
        card, stable = '2a01:e0a:1:2:21a:2bff:fe3c:4d5e', '2a01:e0a:1:2:9c3:1:2:3'
        found = [Address6('fe80::1', 'Ethernet'), Address6('2a01:e0a:1:2:aaaa::1', 'Ethernet', temporary=True), Address6(card, 'Ethernet'),
                 Address6('2a01:e0a:1:2::9', 'Ethernet', ready=False), Address6(stable, 'Ethernet'), Address6('2a01:e0a:7:7::1', 'Wi-Fi'),
                 Address6('fd00::5', 'Ethernet'), Address6('2002:5156::1', 'Ethernet')]
        self.assertEqual(ipv6_address.pick(found, 'Ethernet').address, stable)
        self.assertEqual(ipv6_address.pick([item for item in found if item.address != stable], 'Ethernet').address, card)
        self.assertIsNone(ipv6_address.pick(found[:2], 'Ethernet'), 'a temporary address alone: the key would not last the evening')
        here = lambda: [adapters.LocalAddress('192.168.1.5', 'Wi-Fi'), adapters.LocalAddress('192.168.1.6', 'Ethernet')]
        self.assertEqual(ipv6_address.for_room('192.168.1.5', None, here, lambda: found).address, '2a01:e0a:7:7::1', "the room's own adapter")
        self.assertIsNone(ipv6_address.for_room('10.0.0.9', None, here, lambda: found))

    def test_linuxs_two_tables(self):
        inet6 = ('00000000000000000000000000000001 01 80 10 80       lo\n'
                 '2a010e0a0001000200000000000000aa 02 40 00 00     eth0\n'
                 '2a010e0a00010002deadbeefdeadbeef 02 40 00 01     eth0\n'
                 '2a010e0a00010002000000000000dddd 02 40 00 20     eth0\n'
                 'fe80000000000000021a2bfffe3c4d5e 02 40 20 80     eth0\nnot a line\n')
        none = '0' * 32
        routes = (f'2a010e0a000100020000000000000000 40 {none} 00 {none} 00000100 00000001 00000000 00000001     eth0\n'
                  f'{none} 00 {none} 00 fe800000000000000000000000000001 00000400 00000001 00000000 00000003     eth0\n'
                  f'{none} 00 {none} 00 {none} ffffffff 00000001 00000000 00200200       lo\n')
        found = ipv6_address.linux_addresses(inet6, routes)
        self.assertEqual([(item.address, item.temporary, item.ready) for item in found[1:4]],
                         [('2a01:e0a:1:2::aa', False, True), ('2a01:e0a:1:2:dead:beef:dead:beef', True, True), ('2a01:e0a:1:2::dddd', False, False)])
        self.assertEqual(ipv6_address.pick(found, 'eth0'), Address6('2a01:e0a:1:2::aa', 'eth0', gateway='fe80::1', scope=2))

    def test_this_pc_is_read_without_an_error(self):
        for item in ipv6_address.system_addresses6():
            self.assertIn(':', item.address)

    def test_android_says_what_the_app_gives(self):
        phone = [Address6('2a01:e0a:1:2:dead:beef:dead:beef', 'wlan0', True), Address6('2a01:e0a:1:2::aa', 'wlan0', gateway='fe80::1', scope=3)]
        wifi = adapters.LocalAddress('192.168.1.27', 'wlan0', gateway=True)
        with mock.patch.object(ipv6_address.sys, 'platform', 'android'):
            self.assertEqual(ipv6_address.system_addresses6(), [])
            with mock.patch.object(adapters, 'given', lambda: [wifi]), mock.patch.object(ipv6_address, 'given', lambda: phone):
                self.assertEqual(ipv6_address.for_room('192.168.1.27'), phone[1])


DESCRIPTION = f"""<root><device><serviceList><service><serviceType>{reach6.SERVICE}</serviceType><controlURL>/ctl/IP6FCtl</controlURL></service>
</serviceList></device></root>""".encode()


def answer(action, **values):
    return SOAP_HEAD + (f'<u:{action}Response xmlns:u="{reach6.SERVICE}">' + ''.join(f'<{k}>{v}</{k}>' for k, v in values.items())
                        + f'</u:{action}Response>').encode() + SOAP_TAIL


class BoxTests(unittest.TestCase):
    """The box's IPv6 firewall, every box made up."""

    def upnp(self, enabled=1, allowed=1, refuse=()):
        numbers = iter((7, 8))

        def handler(request):
            if request.data is None:
                return DESCRIPTION
            action = request.get_header('Soapaction').strip('"').split('#')[1]
            if action == 'GetFirewallStatus':
                return answer(action, FirewallEnabled=enabled, InboundPinholeAllowed=allowed)
            if action == 'AddPinhole':
                protocol = 6 if b'<Protocol>6</Protocol>' in request.data else 17
                return FAULT if protocol in refuse else answer(action, UniqueID=next(numbers))
            return answer(action)
        return FakeOpener(handler)

    def opened(self, opener, gateway='', make_socket=None):
        network = FakeNetwork(lambda data, address: [(ssdp_answer(), (BOX, 1900))] if address == reach.SSDP_ADDRESS else [])
        return reach6.open_hole(SIX, 24611, LOCAL, gateway, 3, socket_factory=network, opener=opener, clock=network.clock,
                                make_socket=make_socket or mock.Mock(side_effect=OSError), rng=lambda size: b'n' * size)

    def test_upnp_lets_tcp_and_udp_in_towards_this_pc_only_renews_and_takes_it_back(self):
        opener = self.upnp()
        hole = self.opened(opener)
        self.assertEqual((hole.state, hole.via, hole.ids, hole.lease), ('opened', 'upnp', (7, 8), reach6.LEASE_SECONDS))
        self.assertEqual(opener.actions(), ['GetFirewallStatus', 'AddPinhole', 'AddPinhole'])
        for request, protocol in zip(opener.requests[-2:], (6, 17)):
            for part in (f'<InternalClient>{SIX}</InternalClient>', '<InternalPort>24611</InternalPort>', f'<Protocol>{protocol}</Protocol>'):
                self.assertIn(part.encode(), request.data)
        self.assertEqual(reach6.renew(hole, opener=opener), reach6.LEASE_SECONDS)
        reach6.close_hole(hole, opener=opener)
        self.assertEqual(opener.actions()[3:], ['UpdatePinhole'] * 2 + ['DeletePinhole'] * 2)
        self.assertEqual(reach6.renew(hole, opener=FakeOpener(lambda request: FAULT)), 0)

    def test_a_box_without_a_firewall_one_that_refuses_and_half_an_opening(self):
        self.assertEqual(self.opened(self.upnp(enabled=0)).lease, 0)
        self.assertEqual(self.opened(self.upnp(enabled=0)).state, 'off', 'review F8: nothing was opened, it said its firewall is off')
        self.assertEqual(self.opened(self.upnp(allowed=0)).state, 'needed')
        half = self.upnp(refuse=(17,))
        self.assertEqual(self.opened(half).state, 'needed')
        self.assertEqual(half.actions()[-1], 'DeletePinhole', 'TCP alone is not kept: the match is UDP')
        self.assertIn(b'<UniqueID>7</UniqueID>', half.requests[-1].data)
        self.assertEqual(self.opened(FakeOpener(lambda request: FAULT)).state, 'needed')

    def pcp(self, change=lambda data: data, source='fe80::1', refuse=()):
        """A router that speaks PCP, as a socket factory; `asked`: (protocol, lifetime, where it was sent)."""
        self.asked = []
        test = self

        class Socket:
            def __init__(self, address):
                self.answers = []

            def sendto(self, request, to):
                protocol, lifetime = request[36], struct.unpack_from('>I', request, 4)[0]
                test.asked.append((protocol, lifetime, to))
                body = struct.pack('>BBBBII12x', 2, 0x81, 0, 2 if protocol in refuse else 0, min(lifetime, 900), 5) + request[24:60]
                self.answers.append((change(body), (source, 5351, 0, 3)))

            def settimeout(self, seconds):
                pass

            def recvfrom(self, size):
                if not self.answers:
                    raise TimeoutError
                return self.answers.pop(0)

            def close(self):
                pass
        return Socket

    def test_pcp_is_asked_of_the_router_of_this_link_when_upnp_has_nothing(self):
        silent = FakeOpener(lambda request: FAULT)
        make = self.pcp()
        hole = self.opened(silent, 'fe80::1', make)
        self.assertEqual((hole.state, hole.via, hole.lease), ('opened', 'pcp', 900))
        self.assertEqual(self.asked, [(6, 7200, ('fe80::1', 5351, 0, 3)), (17, 7200, ('fe80::1', 5351, 0, 3))])
        self.assertEqual(reach6.renew(hole, make_socket=make, clock=FakeClock()), 900)
        reach6.close_hole(hole, make_socket=make, clock=FakeClock())
        self.assertEqual([item[:2] for item in self.asked[-2:]], [(6, 0), (17, 0)])
        for gateway in ('', '2a01:e0a::1', '8.8.8.8', 'box'):                    # never anyone but the router of this link
            self.assertEqual(self.opened(silent, gateway, self.pcp()).state, 'needed')
            self.assertEqual(self.asked, [])

    def test_a_pcp_answer_that_is_not_ours_or_gives_something_else_opens_nothing(self):
        silent = FakeOpener(lambda request: FAULT)
        other_port = lambda data: data[:42] + struct.pack('>H', 4000) + data[44:]
        for name, settings in {'refused': {'refuse': (6, 17)}, 'UDP refused': {'refuse': (17,)}, 'another nonce': {'change': lambda data: data[:24] + b'x' * 12 + data[36:]},
                               'another port': {'change': other_port}, 'another address': {'change': lambda data: data[:44] + bytes(16)},
                               'short': {'change': lambda data: data[:30]}, 'a request': {'change': lambda data: data[:1] + b'\x01' + data[2:]},
                               'another machine': {'source': 'fe80::2'}}.items():
            self.assertEqual(self.opened(silent, 'fe80::1', self.pcp(**settings)).state, 'needed', name)
            if name == 'UDP refused':
                self.assertEqual(self.asked[-1][:2], (6, 0), 'what was given is taken back')


class ModelTests(unittest.TestCase):
    def model(self, address6=SIX):
        model = lobby_client.LobbyModel()
        model.secret, model.internet, model.reach = SECRET, True, 'probing'
        model.apply({'event': 'room_open', 'address': '192.168.1.58', 'address6': address6, 'port': 24611})
        return model

    def addresses(self, model):
        return internet_key.parse_key(model.key).addresses if model.key else ()

    def test_the_key_carries_what_leads_to_the_room(self):
        model = self.model()
        self.assertEqual((model.key, model.public6, model.reach6), ('', SIX, 'probing'), 'no key of IPv6 alone while IPv4 is looked for')
        for public, state, expected in ((FOUR, 'upnp', (FOUR, SIX)), (FOUR, 'forward_needed', (FOUR, SIX)), ('100.64.1.2', 'cgnat', (SIX,)),
                                        (None, 'waiting', (SIX,))):
            model.set_public(public, state)
            self.assertEqual(self.addresses(model), expected, state)
        alone = self.model(None)
        alone.set_public('100.64.1.2', 'cgnat')
        self.assertEqual((self.addresses(alone), alone.reach6), (('100.64.1.2',), None), 'as before without an IPv6 one')

    def test_another_address_is_another_key_said_once(self):
        model = self.model()
        model.set_public(FOUR, 'upnp')
        for address, state in ((SIX, 'opened'), ('2a01:e0a:1:3::5', 'probing'), ('2a01:e0a:1:3::5', 'needed')):
            model.set_ipv6(address, state)
        self.assertEqual((self.addresses(model), model.reach6), ((FOUR, '2a01:e0a:1:3::5'), 'needed'))
        self.assertEqual([notice['code'] for notice in model.notices], ['ipv6_changed'])
        model.set_ipv6(None, None)
        self.assertEqual((self.addresses(model), model.notices[-1]['code']), ((FOUR,), 'ipv6_lost'))

    def test_a_guest_of_this_network_proves_nothing_one_from_outside_does(self):
        model = self.model()
        model.set_public('100.64.1.2', 'cgnat')
        model.set_ipv6(SIX, 'needed')
        model.apply({'event': 'joined', 'guest': 1, 'name': 'Karl', 'address': '2a01:e0a:1:2::77'})      # the same /64: not through the box
        self.assertEqual(model.reach6, 'needed')
        model.apply({'event': 'joined', 'guest': 2, 'name': 'Zoe', 'address': '2a02:8400::9'})
        self.assertEqual((model.reach, model.reach6), ('cgnat', 'proven'))
        model.set_ipv6(SIX, 'needed')                                       # the box still says no
        self.assertEqual(model.reach6, 'proven')
        model.apply({'event': 'launching', 'tier': 'delay'})
        self.assertEqual(model.link['path'], 'ipv6')
        model.apply({'event': 'joined', 'guest': 3, 'name': 'Lea', 'address': '90.1.2.3'})
        model.apply({'event': 'launching', 'tier': 'delay'})
        self.assertEqual(model.link['path'], 'ipv4')

    def test_the_config_of_a_room_names_its_ipv6_address_and_a_local_one_never(self):
        with tempfile.TemporaryDirectory() as folder:
            config, _key = lobby_client.host_config('192.168.1.58', 24611, 'Arthur', 'per_player', folder, internet=True, address6=SIX)
            self.assertEqual(config['room']['address6'], SIX)
            config, _text = lobby_client.host_config('192.168.1.58', 24611, 'Arthur', 'per_player', folder, address6=SIX)
            self.assertNotIn('address6', config['room'])


class WatchTests(unittest.TestCase):
    """room_ipv6: one thread per room, its box and its clock made up."""

    def run_watch(self, here, opening=None, renewing=None, start=SIX):
        self.said, self.calls, changed = [], [], threading.Condition()
        self.here = here

        def note(where, what):
            with changed:
                where.append(what)
                changed.notify_all()
        self.until = lambda test: changed.acquire() and (changed.wait_for(test, 10), changed.release())[0]
        watch = room_ipv6.RoomIPv6(lambda address, state: note(self.said, (address, state)), lambda address: note(self.calls, ('move', address)),
                                   lambda current: Address6(self.here, gateway='fe80::1', scope=3) if self.here else None,
                                   opening=opening or (lambda address, *rest: (note(self.calls, ('open', address, *rest)), reach6.Hole('opened', address))[1]),
                                   renewing=renewing, closing=lambda hole: note(self.calls, ('close', hole.address)))
        self.addCleanup(watch.stop)
        with mock.patch.object(room_ipv6, 'WATCH', 0.02), mock.patch.object(room_ipv6, 'RETRY', 0.02), \
                mock.patch.object(room_ipv6, 'RENEW_FLOOR', getattr(self, 'floor', 0.0)):
            watch.start(start, LOCAL, 24611)
            yield watch

    def test_the_address_changes_goes_and_the_box_follows_until_the_room_closes(self):
        other = '2a01:e0a:1:3::5'
        for watch in self.run_watch(SIX):
            self.assertTrue(self.until(lambda: (SIX, 'opened') in self.said))
            self.here = other
            self.assertTrue(self.until(lambda: ('move', other) in self.calls))
            watch.moved(other)
            self.assertTrue(self.until(lambda: (other, 'opened') in self.said))
            self.here = None
            self.assertTrue(self.until(lambda: ('move', None) in self.calls))
            watch.moved(None)
            self.assertTrue(self.until(lambda: self.said[-1] == (None, None)))
            self.here = SIX
            self.assertTrue(self.until(lambda: self.calls[-1] == ('move', SIX)))
            watch.moved(SIX)
            self.assertTrue(self.until(lambda: self.said[-1] == (SIX, 'opened')))
            watch.stop()
        steps = [call for call in self.calls if call[0] != 'move']
        self.assertEqual(steps, [('open', SIX, 24611, LOCAL, 'fe80::1', 3), ('close', SIX), ('open', other, 24611, LOCAL, 'fe80::1', 3), ('close', other),
                                 ('open', SIX, 24611, LOCAL, 'fe80::1', 3), ('close', SIX)])

    def test_an_address_the_room_cannot_listen_on_is_asked_for_once(self):
        """Its port number is taken over IPv6: the room stays over IPv4, it is not asked again every minute all evening."""
        for watch in self.run_watch(SIX, start=None):
            self.assertTrue(self.until(lambda: ('move', SIX) in self.calls))
            watch.moved(None)                               # the worker could not
            time.sleep(0.3)
            self.assertEqual(self.calls.count(('move', SIX)), 1)
            self.here = '2a01:e0a:1:3::5'                   # another address is another chance
            self.assertTrue(self.until(lambda: ('move', '2a01:e0a:1:3::5') in self.calls))

    def test_a_box_that_grants_a_second_is_not_asked_every_half_second(self):
        """Review F5: the box's lease is its word; the renewals have a floor."""
        renewals = []
        opening = lambda address, *rest: reach6.Hole('opened', address, lease=1)
        with mock.patch.object(room_ipv6, 'RENEW_FLOOR', 0.2):
            for _watch in self.run_watch(SIX, opening, lambda hole: renewals.append(time.monotonic()) or 1):
                time.sleep(0.9)
        self.assertLessEqual(len(renewals), 5, renewals)
        self.assertTrue(all(b - a >= 0.18 for a, b in zip(renewals, renewals[1:])), renewals)

    def test_the_address_it_has_is_kept_while_it_is_good(self):
        """Review F7: a second stable address that appears does not move the room."""
        first, second = Address6('2a01:e0a:1:2::bbbb', 'eth0'), Address6('2a01:e0a:1:2:21a:2bff:fe3c:4d5e', 'eth0')
        self.assertEqual(ipv6_address.pick([second, first], 'eth0').address, first.address, 'the card number last')
        self.assertEqual(ipv6_address.pick([second, first], 'eth0', current=second.address).address, second.address)
        self.assertEqual(ipv6_address.pick([first], 'eth0', current=second.address).address, first.address, 'gone: another one')

    def test_a_room_that_could_not_listen_on_the_new_address_says_so_not_that_ipv6_is_gone(self):
        """Review F6."""
        for watch in self.run_watch(SIX, start=None):
            self.assertTrue(self.until(lambda: ('move', SIX) in self.calls))
            watch.moved(None, refused=True)
            self.assertTrue(self.until(lambda: (None, 'refused') in self.said))
        model = ModelTests.model(self)
        model.set_public(FOUR, 'upnp')
        model.set_ipv6(None, 'refused')
        self.assertEqual(([notice['code'] for notice in model.notices], model.reach6), (['ipv6_refused'], None))

    def test_the_opening_is_renewed_and_a_box_that_stops_is_said(self):
        answers = [0.05, 0, 0, 0, 0, 0, 0]
        opening = lambda address, *rest: reach6.Hole('opened', address, lease=0.05)
        for _watch in self.run_watch(SIX, opening, lambda hole: answers.pop(0) if answers else 0.05):
            self.assertTrue(self.until(lambda: (SIX, 'needed') in self.said), self.said)
            self.assertTrue(self.until(lambda: self.said[-1] == (SIX, 'opened')), self.said)

    def test_the_controller_starts_it_with_the_room_and_ends_it_with_it(self):
        model = lobby_client.LobbyModel()
        model.secret, model.internet, model.reach = SECRET, True, 'probing'
        controller = lobby_client.LobbyController(library=None, model=model)
        controller.search = lambda address, port: reach.Reach(reach.WAITING)
        controller.firewall = None
        controller.read6 = lambda address, current=None: Address6(SIX)
        closed = []
        controller.ipv6_hooks = {'opening': lambda address, *rest: reach6.Hole('opened', address), 'closing': closed.append}
        controller.on_event({'event': 'room_open', 'address': '192.168.1.58', 'address6': SIX, 'port': 24611})
        deadline = time.monotonic() + 10
        while (model.reach6 != 'opened' or not model.key) and time.monotonic() < deadline:
            time.sleep(0.01)
        self.assertEqual((model.reach6, internet_key.parse_key(model.key).addresses), ('opened', (SIX,)))
        controller.close()
        self.assertEqual([hole.address for hole in closed], [SIX], 'taken back before close() returns')

    def test_a_room_that_closes_waits_for_the_box_a_while_at_most(self):
        """The rule is taken back before the converter may exit; a box that does not answer holds the closing STOP_WAIT at most."""
        for delay, wait, taken_back in ((0.3, 5.0, True), (5.0, 0.3, False)):
            model = lobby_client.LobbyModel()
            model.secret, model.internet, model.reach = SECRET, True, 'probing'
            controller = lobby_client.LobbyController(library=None, model=model)
            controller.search, controller.firewall = (lambda address, port: reach.Reach(reach.WAITING)), None
            controller.read6 = lambda address, current=None: Address6(SIX)
            closed, unmapped = [], []
            controller.unmap = lambda found: unmapped.append(time.monotonic())
            controller.ipv6_hooks = {'opening': lambda address, *rest: reach6.Hole('opened', address),
                                     'closing': lambda hole: (time.sleep(delay), closed.append(hole.address))}
            controller.on_event({'event': 'room_open', 'address': '192.168.1.58', 'address6': SIX, 'port': 24611})
            deadline = time.monotonic() + 10
            while (model.reach6 != 'opened' or model.reach != 'waiting') and time.monotonic() < deadline:
                time.sleep(0.01)
            controller._reach_found = reach.Reach(reach.UPNP, ipv4=FOUR, mapped=True)     # an IPv4 rule to take back as well
            with mock.patch.object(room_ipv6, 'STOP_WAIT', wait):
                started = time.monotonic()
                controller.close()
                took = time.monotonic() - started
            self.assertEqual((bool(closed), len(unmapped)), (taken_back, 1), (delay, wait))
            self.assertLess(took, min(delay, wait) + 2.0, (delay, wait, took))
            self.assertLessEqual(unmapped[0], started + 1.0, 'the IPv4 rule first')


if __name__ == '__main__':
    unittest.main()
