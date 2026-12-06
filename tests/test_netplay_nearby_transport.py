"""The sockets of « Visible » (retrorecomp/netplay/nearby_transport.py), on 127.0.0.1 only (`tests=True`): a visible PC answers a
search, a call rings, is accepted with the room's invitation or refused; nothing is ever bound to a wildcard address."""
import socket
import threading
import time
import unittest

from retrorecomp.netplay import adapters, invitation, nearby, nearby_transport

LOOP = [adapters.LocalAddress('127.0.0.1', 'loopback', prefix=32)]
INVITE = invitation.format_invitation('127.0.0.1', 24611, bytes(range(16)), tests=True)


def free_port() -> int:
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(('127.0.0.1', 0))
    port = sock.getsockname()[1]
    sock.close()
    return port


class VisibleTests(unittest.TestCase):
    def setUp(self):
        self.port = free_port()
        self.calls = []
        self.rang = threading.Event()
        self.presence = nearby.Presence(b'\x11\x22\x33\x44', 'Lucas', nearby.ROOM, 24611, 'nes', 1, 2)
        self.visible = nearby_transport.Visible(self.presence, self._on_call, self.port, tests=True)
        self.assertEqual(self.visible.open(LOOP), ['127.0.0.1'])

    def tearDown(self):
        self.visible.close()

    def _on_call(self, call):
        self.calls.append(call)
        self.rang.set()

    def test_a_search_hears_the_visible_pc_and_leaves_out_this_pcs_own_answer(self):
        heard = nearby_transport.search(LOOP, port=self.port, seconds=0.6, tests=True)
        self.assertEqual(heard, [('127.0.0.1', self.presence)])
        self.assertEqual(nearby_transport.search(LOOP, own=self.presence.ident, port=self.port, seconds=0.4, tests=True), [])
        self.visible.set_presence(nearby.Presence(b'\x11\x22\x33\x44'))
        heard = nearby_transport.search(LOOP, port=self.port, seconds=0.6, tests=True)
        self.assertEqual(heard[0][1].shown_name(), 'PC 1122')

    def test_a_call_rings_and_an_accept_gives_the_caller_the_room(self):
        states, result = [], {}

        def place():
            result['out'] = nearby_transport.call(LOOP, '127.0.0.1', 'Nadia', 'NADIA-PC', self.port, states.append, tests=True)

        thread = threading.Thread(target=place)
        thread.start()
        self.assertTrue(self.rang.wait(5.0))
        shown = self.calls[0]
        self.assertEqual((shown.name, shown.pc_name, shown.source), ('Nadia', 'NADIA-PC', '127.0.0.1'))
        self.assertTrue(self.visible.accept(shown, INVITE))
        thread.join(10.0)
        self.assertFalse(thread.is_alive())
        self.assertEqual(states, [nearby.RINGING, nearby.ACCEPTED])
        self.assertEqual(result['out'], (nearby.ACCEPTED, invitation.parse(INVITE, tests=True)))
        self.assertEqual(len(self.calls), 1)                 # the caller's repeats did not ring again

    def test_a_pc_that_opens_its_room_first_keeps_the_caller_waiting_then_lets_it_in(self):
        states, result = [], {}
        thread = threading.Thread(target=lambda: result.setdefault('out', nearby_transport.call(
            LOOP, '127.0.0.1', 'Nadia', 'NADIA-PC', self.port, states.append, tests=True)))
        thread.start()
        self.assertTrue(self.rang.wait(5.0))
        self.assertTrue(self.visible.prepare(self.calls[0]))
        time.sleep(0.3)
        self.assertTrue(self.visible.accept(self.calls[0], INVITE))
        thread.join(10.0)
        self.assertEqual(states, [nearby.RINGING, nearby.PREPARING, nearby.ACCEPTED])
        self.assertEqual(result['out'][0], nearby.ACCEPTED)

    def test_a_refusal_ends_the_call_without_an_invitation(self):
        result = {}
        thread = threading.Thread(target=lambda: result.setdefault(
            'out', nearby_transport.call(LOOP, '127.0.0.1', 'Nadia', 'NADIA-PC', self.port, tests=True)))
        thread.start()
        self.assertTrue(self.rang.wait(5.0))
        self.assertTrue(self.visible.refuse(self.calls[0]))
        thread.join(10.0)
        self.assertEqual(result['out'], (nearby.REFUSED, None))

    def test_a_cancelled_call_returns_at_once(self):
        cancel = threading.Event()
        cancel.set()
        started = time.monotonic()
        self.assertEqual(nearby_transport.call(LOOP, '127.0.0.1', 'N', 'P', self.port, cancel=cancel, tests=True), (None, None))
        self.assertLess(time.monotonic() - started, 1.0)

    def test_a_public_target_is_never_called(self):
        self.assertEqual(nearby_transport.call(LOOP, '8.8.8.8', 'N', 'P', self.port, tests=True), (None, None))


class SourceRuleTests(unittest.TestCase):
    def test_no_wildcard_address_is_ever_named(self):
        with open(nearby_transport.__file__, encoding='utf-8') as source:
            text = source.read()
        for wildcard in ("'0.0.0.0'", '"0.0.0.0"', "bind(('',", 'bind(("",', "'::'", 'INADDR_ANY', 'SO_REUSEPORT', 'SO_REUSEADDR'):
            self.assertNotIn(wildcard, text, wildcard)
        self.assertEqual(text.count('.bind('), 1)            # _udp, on an address `usable` or the caller chose
        self.assertIn('SO_EXCLUSIVEADDRUSE', text)

    def test_only_local_addresses_are_used_and_the_broadcast_address_comes_from_the_prefix(self):
        found = [adapters.LocalAddress('192.168.1.58', prefix=24), adapters.LocalAddress('8.8.8.8'),
                 adapters.LocalAddress('172.25.224.1', prefix=20), adapters.LocalAddress('100.101.102.103', prefix=32)]
        self.assertEqual([item.address for item in nearby_transport.usable(found)],
                         ['192.168.1.58', '172.25.224.1', '100.101.102.103'])
        self.assertEqual([item.broadcast() for item in nearby_transport.usable(found)],
                         ['192.168.1.255', '172.25.239.255', '100.101.102.103'])


if __name__ == '__main__':
    unittest.main()
