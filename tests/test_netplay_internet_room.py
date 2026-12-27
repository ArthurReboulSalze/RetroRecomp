"""The Internet room's side of the converter (the window's contract of 19 November 2026): the host's config and key, the
guest's key or typed form, the model's fields, and one real room on loopback joined with a key. 127.0.0.1 only, under
`tests`; nothing reaches a router or the Internet. No ROM."""
import socket
import tempfile
import threading
import time
import unittest
from unittest import mock

from retrorecomp.netplay import internet_key, invitation, lan_transport, lobby_client
from retrorecomp.netplay.invitation import InvitationError

SECRET = bytes(range(16))


class ConfigTests(unittest.TestCase):
    def test_the_host_config_of_an_internet_room_and_its_key(self):
        with tempfile.TemporaryDirectory() as folder:
            config, key = lobby_client.host_config('192.168.1.58', 24611, 'Arthur', 'per_player', folder, internet=True,
                                                   public_address='82.65.10.20')
            self.assertTrue(config['room']['internet'])
            room = internet_key.parse_key(key)
            self.assertEqual((room.address, room.port, room.secret.hex()), ('82.65.10.20', 24611, config['room']['secret']))
            config, key = lobby_client.host_config('192.168.1.58', 24611, 'Arthur', 'per_player', folder, internet=True)
            self.assertEqual(key, '')                                 # no public address yet: no key to show
            config, text = lobby_client.host_config('192.168.1.58', 24611, 'Arthur', 'per_player', folder)
            self.assertFalse(config['room']['internet'])
            self.assertTrue(text.startswith('rr1:lan:192.168.1.58:24611:'))
            self.assertTrue(lobby_client.INTERNET)                    # the window offers Internet (Arthur's two-PC test, 19 Nov 2026)

    def test_the_guest_takes_a_key_an_invitation_or_the_typed_form_and_says_what_is_wrong(self):
        key = internet_key.format_key(24611, SECRET, '82.65.10.20')
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(lobby_client.guest_config(key, 'Nadia', folder)['room']['invitation'], key)
            lan = invitation.format_invitation('192.168.1.20', 24611, SECRET)
            self.assertEqual(lobby_client.guest_config(lan, 'Nadia', folder)['room']['invitation'], lan)
            typed = lobby_client.guest_config_manual('82.65.10.20', '', internet_key.format_code(SECRET), 'Nadia', folder)
            self.assertEqual(internet_key.parse_key(typed['room']['invitation']).secret, SECRET)
            for text, code in ((key[:-2] + ('A' if key[-2] != 'A' else 'B') + key[-1], 'typo'), ('RR3-' + key[4:], 'other_version'),
                               ('hello', 'bad'), ('rr1:lan:8.8.8.8:24611:' + invitation.encode_secret(SECRET), 'bad')):
                with self.assertRaises(InvitationError) as raised:
                    lobby_client.guest_config(text, 'Nadia', folder)
                self.assertEqual(raised.exception.code, code, text[:12])
            with self.assertRaises(InvitationError) as raised:
                code = internet_key.format_code(SECRET)
                lobby_client.guest_config_manual('82.65.10.20', '24611', code[:-1] + ('7' if code[-1] != '7' else '8'), 'Nadia', folder)
            self.assertEqual(raised.exception.code, 'typo')

    def test_the_model_makes_the_key_when_the_room_opens_and_follows_the_public_address(self):
        model = lobby_client.LobbyModel()
        model.secret, model.internet, model.reach = SECRET, True, 'probing'
        model.apply({'event': 'room_open', 'address': '192.168.1.58', 'port': 24611})
        self.assertEqual((model.key, internet_key.parse_code(model.code)), ('', SECRET))
        model.set_public('82.65.10.20', 'upnp')
        self.assertEqual((model.reach, model.public, internet_key.parse_key(model.key).address), ('upnp', '82.65.10.20', '82.65.10.20'))
        self.assertEqual(model.invitation, model.key)
        controller = lobby_client.LobbyController(library=None, model=model)
        key = model.key
        for typed in (' 2a01:e0a::5 ', '0.0.0.0', 'my-host.example'):           # N4: no guest could join any of them
            controller.set_public_address(typed)
            self.assertEqual((model.reach, model.key, model.notices[-1]['code']), ('upnp', key, 'ipv4_only'))
        controller.set_public_address(' 82.65.10.21 ')
        self.assertEqual((model.reach, internet_key.parse_key(model.key).addresses), ('typed', ('82.65.10.21',)))
        model.apply({'event': 'launching', 'tier': 'rollback', 'prediction': 5})
        self.assertEqual(model.link['path'], 'ipv4')
        local = lobby_client.LobbyModel()
        local.apply({'event': 'launching', 'tier': 'delay'})
        self.assertEqual(local.link['path'], 'lan')
        self.assertEqual(lan_transport.room_code(lan_transport.PORT_CLOSED), 'port_closed')


    def test_the_first_guest_from_outside_proves_the_port_and_nothing_else_does(self):
        """N5: an address asked of the site says nothing about the port; a player who came in from the Internet does."""
        def model_in(reach, internet=True):
            model = lobby_client.LobbyModel()
            model.secret, model.internet = SECRET, internet
            model.apply({'event': 'room_open', 'address': '192.168.1.58', 'port': 24611})
            model.set_public('82.65.10.20', reach)
            return model
        for before in ('site', 'forward_needed', 'cgnat'):
            model = model_in(before)
            for inside in ('192.168.1.60', '100.64.1.2'):
                model.apply({'event': 'joined', 'guest': 1, 'name': 'Karl', 'address': inside})
            self.assertEqual(model.reach, before)
            model.apply({'event': 'joined', 'guest': 2, 'name': 'Zoe', 'address': '90.1.2.3'})
            self.assertEqual((model.reach, model.public), ('proven', '82.65.10.20'))
        for before in ('upnp', 'typed'):                                        # said better already
            model = model_in(before)
            model.apply({'event': 'joined', 'guest': 2, 'name': 'Zoe', 'address': '90.1.2.3'})
            self.assertEqual(model.reach, before)


class SearchTests(unittest.TestCase):
    """The host's search for its public address when the room opens, and the box's port released when it closes (a fake
    search: nothing reaches a router)."""

    def controller(self, found):
        from retrorecomp.netplay import reach
        model = lobby_client.LobbyModel()
        model.secret, model.internet, model.reach = SECRET, True, 'probing'
        controller = lobby_client.LobbyController(library=None, model=model)
        calls = {'search': [], 'unmap': []}
        controller.search = lambda address, port: (calls['search'].append((address, port)), found)[1]
        controller.unmap = lambda result: (calls['unmap'].append(result), True)[1]
        return controller, model, calls, reach

    def wait(self, condition, timeout=20.0):
        """The controller's search runs on a thread of its own: up to `timeout` seconds of the wall clock (200 polls of 10 ms
        were 2 s at best on an idle PC, less on a busy one)."""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if condition():
                return True
            threading.Event().wait(0.01)
        return condition()

    def test_the_box_maps_the_port_the_key_follows_and_the_port_goes_with_the_room(self):
        from retrorecomp.netplay import reach
        found = reach.Reach(reach.UPNP, ipv4='82.65.10.20', mapped=True, via='upnp', port=24700)
        controller, model, calls, _ = self.controller(found)
        controller.on_event({'event': 'room_open', 'address': '192.168.1.58', 'port': 24700})
        self.assertTrue(self.wait(lambda: model.reach == 'upnp'))
        self.assertEqual(calls['search'], [('192.168.1.58', 24700)])            # the port the room really bound
        self.assertEqual(internet_key.parse_key(model.key).address, '82.65.10.20')
        controller.close()
        self.assertEqual(calls['unmap'], [found])

    def test_the_boxs_mapping_is_renewed_while_the_room_is_open_and_its_end_is_said(self):
        """N3: a box that honours the lease closes the port two hours after the room opened; the room said « opened » for ever."""
        from retrorecomp.netplay import reach
        found = reach.Reach(reach.UPNP, ipv4='82.65.10.20', mapped=True, via='upnp', port=24611, lease=0.2)
        controller, model, calls, _ = self.controller(found)
        granted, asked = [0.2, 0.2, 0, 0, 0], []

        def extend(held, address):
            asked.append((held, address))
            return granted.pop(0) if granted else 0.2
        controller.extend = extend
        seen = []
        with mock.patch.object(lobby_client, 'RENEW_RETRY', 0.15), mock.patch.object(lobby_client, 'RENEW_FLOOR', 0.0):
            controller.on_event({'event': 'room_open', 'address': '192.168.1.58', 'port': 24611})
            self.assertTrue(self.wait(lambda: len(asked) >= 2))
            self.assertEqual((asked[0], model.reach), ((found, '192.168.1.58'), 'upnp'))
            self.assertTrue(self.wait(lambda: (seen.append(model.reach), model.reach == 'forward_needed')[1]))     # refused until the lease ended
            self.assertEqual(model.public, '82.65.10.20')
            self.assertTrue(self.wait(lambda: model.reach == 'upnp'))            # the box took it again
        controller.close()
        count = len(asked)
        self.assertEqual(calls['unmap'], [found])
        threading.Event().wait(0.4)
        self.assertLessEqual(len(asked), count + 1)                              # over with the room

    def test_a_permanent_mapping_is_not_renewed_and_still_goes_with_the_room(self):
        from retrorecomp.netplay import reach
        found = reach.Reach(reach.UPNP, ipv4='82.65.10.20', mapped=True, via='upnp', port=24611, lease=0)
        controller, model, calls, _ = self.controller(found)
        controller.extend = mock.Mock()
        controller.on_event({'event': 'room_open', 'address': '192.168.1.58', 'port': 24611})
        self.assertTrue(self.wait(lambda: model.reach == 'upnp'))
        threading.Event().wait(0.1)
        controller.close()
        controller.extend.assert_not_called()
        self.assertEqual(calls['unmap'], [found])

    def test_a_typed_address_is_kept_and_nothing_is_searched_for_a_local_room(self):
        from retrorecomp.netplay import reach
        controller, model, calls, _ = self.controller(reach.Reach(reach.FORWARD_NEEDED, ipv4='82.65.10.21'))
        controller.set_public_address('82.65.10.99')
        controller.on_event({'event': 'room_open', 'address': '192.168.1.58', 'port': 24611})
        threading.Event().wait(0.1)
        self.assertEqual((calls['search'], model.reach, model.public), ([], 'typed', '82.65.10.99'))
        local, local_model, local_calls, _ = self.controller(None)
        local_model.internet = False
        local.on_event({'event': 'room_open', 'address': '192.168.1.58', 'port': 24611})
        threading.Event().wait(0.1)
        self.assertEqual(local_calls['search'], [])

    def test_a_search_that_fails_leaves_the_host_able_to_type(self):
        controller, model, calls, reach = self.controller(None)
        controller.search = lambda address, port: (_ for _ in ()).throw(OSError('no network'))
        controller.on_event({'event': 'room_open', 'address': '192.168.1.58', 'port': 24611})
        self.assertTrue(self.wait(lambda: model.reach == 'waiting'))
        self.assertEqual(model.key, '')
        controller.set_public_address('82.65.10.20')
        self.assertTrue(internet_key.parse_key(model.key).address == '82.65.10.20')


def loopback_refused():
    try:
        probe = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        try:
            probe.bind(('127.0.0.1', 0))
            probe.listen(1)
        finally:
            probe.close()
    except OSError as error:
        return f'loopback sockets are refused here ({error})'
    return None


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(('127.0.0.1', 0))
        return probe.getsockname()[1]


@unittest.skipIf(loopback_refused(), loopback_refused() or '')
class LoopbackInternetRoomTests(unittest.TestCase):
    def test_a_guest_joins_an_internet_room_with_its_key_and_a_wrong_key_gets_port_silence(self):
        events = []
        host = lan_transport.RoomHost('127.0.0.1', 0, SECRET, 4, name='Arthur', tests=True, internet=True, on_event=events.append)
        port = host.open()
        try:
            key = internet_key.format_key(port, SECRET, '127.0.0.1', tests=True)
            guest = lan_transport.RoomGuest(internet_key.parse_key(key, tests=True), 'Nadia', tests=True)
            guest.connect()
            self.assertTrue(guest.internet)
            deadline = time.monotonic() + 20.0          # the room's thread says it: the wall clock, not a count of polls
            while not any(event.get('event') == 'joined' for event in list(events)) and time.monotonic() < deadline:
                threading.Event().wait(0.05)
            self.assertTrue(any(event.get('event') == 'joined' for event in list(events)), events)
            guest.close()
            wrong = internet_key.format_key(port, bytes(16), '127.0.0.1', tests=True)
            with self.assertRaises(lan_transport.RoomError) as refused:
                lan_transport.RoomGuest(internet_key.parse_key(wrong, tests=True), 'Mallory', tests=True).connect(timeout=2.0)
            self.assertEqual(refused.exception.code, 'wrong_key')         # N6: the port is open, the key is not this room's
            with self.assertRaises(lan_transport.RoomError) as refused:
                closed = internet_key.format_key(free_port(), SECRET, '127.0.0.1', tests=True)
                lan_transport.RoomGuest(internet_key.parse_key(closed, tests=True), 'Nadia', tests=True).connect(timeout=2.0)
            self.assertEqual(refused.exception.code, 'port_closed')
        finally:
            host.close()

    def test_an_online_watch_pass_names_the_member_and_keeps_it_watching_over_a_real_link(self):
        """Review B4 end to end: the guest types « Mallory » and shows the pass of Lucas's watch ask."""
        events = []
        host = lan_transport.RoomHost('127.0.0.1', 0, SECRET, 4, name='Arthur', tests=True, internet=True, on_event=events.append)
        port = host.open()
        try:
            passcode = bytes(range(16))
            host.admit(passcode, 'Lucas', 'watch', 'ab' * 8, auto=True)
            key = internet_key.format_key(port, SECRET, '127.0.0.1', tests=True)
            guest = lan_transport.RoomGuest(internet_key.parse_key(key, tests=True), 'Mallory', tests=True, passcode=passcode)
            guest.connect()
            deadline = time.monotonic() + 20.0
            while not any(event.get('event') == 'listed' for event in list(events)) and time.monotonic() < deadline:
                threading.Event().wait(0.05)
            joined = [event for event in list(events) if event.get('event') == 'joined']
            self.assertEqual([event['name'] for event in joined], ['Lucas'], events)
            self.assertIn(joined[0]['guest'], host.lobby.watch_only)
            guest.close()
        finally:
            host.close()


if __name__ == '__main__':
    unittest.main()
