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


class RoleTests(unittest.TestCase):
    """The four cases of a call with roles (Arthur, 7 December 2026), over real sockets on 127.0.0.1."""

    setUp, tearDown, _on_call = VisibleTests.setUp, VisibleTests.tearDown, VisibleTests._on_call

    def host_call(self, room_text, cancel, states, result):
        def place():
            result['out'] = nearby_transport.call(LOOP, '127.0.0.1', 'Arthur', 'ARTHUR-PC', self.port, states.append,
                                                  cancel, tests=True, role=nearby.HOST, game='Contra', machine='nes',
                                                  room_text=room_text)
        thread = threading.Thread(target=place)
        thread.start()
        self.assertTrue(self.rang.wait(5.0))
        return thread

    def test_case_1_host_yes_sends_the_room_the_called_pc_takes_it_and_a_guest_ends_the_call(self):
        states, result, cancel, room = [], {}, threading.Event(), {}
        thread = self.host_call(lambda: room.get('text'), cancel, states, result)
        shown = self.calls[0]
        self.assertEqual((shown.role, shown.game, shown.machine), (nearby.HOST, 'Contra', 'nes'))
        self.assertTrue(self.visible.accept_host(shown))
        self.assertTrue(self.visible.is_waiting(shown))
        self.assertIsNone(self.visible.take_invitation(shown))     # the caller's room is not open yet
        time.sleep(0.3)
        room['text'] = INVITE                                       # its room opened
        found = None
        for _ in range(100):
            found = self.visible.take_invitation(shown)
            if found is not None:
                break
            time.sleep(0.05)
        self.assertEqual(found, invitation.parse(INVITE, tests=True))
        self.assertIsNone(self.visible.take_invitation(shown))     # given once
        self.assertTrue(thread.is_alive())                          # still sending until a guest comes in
        cancel.set()
        thread.join(5.0)
        self.assertFalse(thread.is_alive())
        self.assertEqual(states, [nearby.RINGING, nearby.ACCEPTED])
        self.assertEqual(result['out'], (nearby.ACCEPTED, None))

    def test_a_room_nobody_comes_to_ends_as_no_answer(self):
        states, result, cancel = [], {}, threading.Event()
        old = nearby.INVITE_WAIT_SECONDS
        nearby.INVITE_WAIT_SECONDS = 0.6
        try:
            thread = self.host_call(lambda: None, cancel, states, result)
            self.assertTrue(self.visible.accept_host(self.calls[0]))
            thread.join(10.0)
        finally:
            nearby.INVITE_WAIT_SECONDS = old
        self.assertEqual(result['out'], (None, None))

    def test_case_2_join_yes_gives_the_room(self):
        result = {}
        thread = threading.Thread(target=lambda: result.setdefault('out', nearby_transport.call(
            LOOP, '127.0.0.1', 'Arthur', 'ARTHUR-PC', self.port, tests=True, role=nearby.JOIN)))
        thread.start()
        self.assertTrue(self.rang.wait(5.0))
        self.assertEqual(self.calls[0].role, nearby.JOIN)
        self.assertTrue(self.visible.accept(self.calls[0], INVITE))
        thread.join(10.0)
        self.assertEqual(result['out'], (nearby.ACCEPTED, invitation.parse(INVITE, tests=True)))

    def test_case_3_join_with_no_game_ready_tells_the_caller(self):
        result = {}
        thread = threading.Thread(target=lambda: result.setdefault('out', nearby_transport.call(
            LOOP, '127.0.0.1', 'Arthur', 'ARTHUR-PC', self.port, tests=True)))
        thread.start()
        self.assertTrue(self.rang.wait(5.0))
        self.assertTrue(self.visible.no_game(self.calls[0]))
        thread.join(10.0)
        self.assertEqual(result['out'], (nearby.NO_GAME, None))

    def test_case_4_a_host_call_refused_sends_nothing(self):
        states, result, sent = [], {}, []
        thread = self.host_call(lambda: sent.append(1) or INVITE, threading.Event(), states, result)
        self.assertTrue(self.visible.refuse(self.calls[0]))
        thread.join(10.0)
        self.assertEqual(result['out'], (nearby.REFUSED, None))
        self.assertEqual(sent, [])                                   # its room was never asked for

    def test_the_address_a_room_names_is_this_pcs_on_the_called_network(self):
        self.assertEqual(nearby_transport.local_address(LOOP, '127.0.0.1', tests=True), '127.0.0.1')
        self.assertIsNone(nearby_transport.local_address(LOOP, '8.8.8.8', tests=True))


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
