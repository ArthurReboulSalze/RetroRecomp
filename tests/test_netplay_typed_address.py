"""The public address a host types is another address of its own PC (a VPN's): the room listens there too (lan_also). 127.0.0.1 stands
for the address chosen for the room and 127.0.0.2 for the VPN's; nothing leaves this PC. No ROM."""
import socket
import tempfile
import threading
import unittest
from unittest import mock

from retrorecomp.netplay import (WorkerProcess, adapters, control, dual_stack, input_records as wire, internet_key, invitation, lan_also,
                                 lan_transport, lobby_client, reach)
from tests import test_netplay_ipv6 as families

SECRET = bytes(range(16))
CHOSEN, TYPED = '127.0.0.1', '127.0.0.2'


def no_second_loopback():
    """macOS gives 127.0.0.1 alone; Windows and Linux the whole 127.0.0.0/8."""
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
            probe.bind((TYPED, 0))
    except OSError as error:
        return f'no second loopback address ({error})'
    return None


@unittest.skipIf(no_second_loopback(), no_second_loopback())
class RoomTests(unittest.TestCase):
    heard, guest = families.BothFamiliesTests.heard, families.BothFamiliesTests.guest

    def setUp(self):
        # a test room is bound to 127.0.0.1 alone (test_netplay_transport): its second address is let through here only
        real = invitation.check_bind_address
        patched = mock.patch.object(invitation, 'check_bind_address', lambda address, tests=False: address if address == TYPED else real(address, tests))
        patched.start()
        self.addCleanup(patched.stop)

    def room(self, internet=True):
        self.events, self.changed = [], threading.Condition()

        def on_event(event):
            with self.changed:
                self.events.append(event)
                self.changed.notify_all()
        host = lan_transport.RoomHost(CHOSEN, 0, SECRET, 4, name='Arthur', tests=True, internet=internet, on_event=on_event)
        self.port = host.open()
        self.addCleanup(host.close)
        return host

    def test_a_key_that_names_the_typed_address_joins_once_the_room_listens_there(self):
        host = self.room()
        with self.assertRaises(lan_transport.RoomError) as refused:
            self.guest('Early', ipv4=TYPED, ipv6=None)
        self.assertEqual(refused.exception.code, 'port_closed')             # what a player of 1.15.6 was told, whatever he did
        host.listen_also(TYPED)
        self.assertEqual(self.heard('room_also'), [{'event': 'room_also', 'address': TYPED, 'refused': False}])
        guest, _events = self.guest('Lea', ipv4=TYPED, ipv6=None)
        self.assertEqual(guest._host, (TYPED, self.port))
        self.guest('Karl', ipv6=None)                                       # the address chosen for the room still lets in
        host.listen_also(TYPED)                                             # typed again: nothing more is opened
        self.assertEqual([event['refused'] for event in self.heard('room_also', 2)], [False, False])
        self.assertEqual(len(host._also), 1)

    def test_a_match_goes_through_both_addresses_and_who_is_in_stays_in(self):
        host, launches = self.room(), []
        chosen, _events = self.guest('Karl', ipv6=None, on_launch=launches.append)
        host.listen_also(TYPED)
        self.heard('room_also')
        typed, _events = self.guest('Lea', ipv4=TYPED, ipv6=None, on_launch=launches.append)
        info = host.launch(machine='fake', stamp=bytes(32), rom_sha=bytes(32))
        arrived, at_host, at_guests = threading.Condition(), [], []

        def note(where, what):
            with arrived:
                where.append(what)
                arrived.notify_all()
        link = host.link()
        link.open(lambda seat, packet: note(at_host, (seat, wire.decode(packet, 3).time)))
        with self.changed:
            self.changed.wait_for(lambda: len(launches) == 2, 10)
        seats = {guest._match.launch.seat: guest for guest in (chosen, typed)}
        for seat, guest in seats.items():
            guest.launched(info.match_id, control.LAUNCHED_READY)
            guest.link().open(lambda _seat, packet, seat=seat: note(at_guests, (seat, wire.decode(packet).time)))
            guest.link().send(0, wire.encode_ping(seat, 70 + seat))
        with arrived:
            self.assertTrue(arrived.wait_for(lambda: len(at_host) == 2, 10), at_host)
        came_from, clean = set(), dual_stack.clean
        with mock.patch.object(dual_stack, 'clean', lambda source: (came_from.add(source[:2]), clean(source))[1]):
            for seat in seats:
                link.send(seat, wire.encode_ping(0, 80 + seat))
            with arrived:
                self.assertTrue(arrived.wait_for(lambda: len(at_guests) == 2, 10), at_guests)
        self.assertEqual(sorted(at_guests), [(1, 81), (2, 82)])
        # each is answered from the address it wrote to: from another one, a VPN or a box drops the answer
        self.assertEqual({source for source in came_from if source[1] == self.port}, {(CHOSEN, self.port), (TYPED, self.port)})

    def test_a_port_that_is_taken_there_is_said_and_the_room_goes_on(self):
        host = self.room()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as other:
            if hasattr(socket, 'SO_EXCLUSIVEADDRUSE'):
                other.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            other.bind((TYPED, self.port))
            other.listen(1)
            host.listen_also(TYPED)
            self.assertEqual(self.heard('room_also')[0]['refused'], True)
        self.assertEqual(host._also, {})
        self.guest('Karl', ipv6=None)

    def test_a_probe_of_the_online_list_is_answered_on_the_rooms_own_address_only(self):
        host = self.room()
        host.listen_also(TYPED)
        self.heard('room_also')
        with mock.patch.object(host, '_probe') as probed, mock.patch.object(lan_transport.ping_probe, 'looks_like_probe', return_value=True), \
                socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as player:
            player.sendto(b'to the typed one', (TYPED, self.port))
            player.sendto(b'to the chosen one', (CHOSEN, self.port))
            deadline = threading.Event()
            for _ in range(200):
                if probed.called:
                    break
                deadline.wait(0.02)
            self.assertEqual([call.args[0] for call in probed.call_args_list], [b'to the chosen one'])

    def test_the_sockets_go_with_the_room_and_a_local_room_has_one_address(self):
        host = self.room()
        host.listen_also(TYPED)
        self.heard('room_also')
        host.close()
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as again:
            again.bind((TYPED, self.port))
        local = self.room(internet=False)
        local.listen_also(TYPED)
        self.guest('Karl', ipv6=None)                                       # the room's thread has turned since
        self.assertEqual((local._also, [e for e in self.events if e['event'] == 'room_also']), ({}, []))

    def test_no_more_than_a_few(self):
        host = self.room()
        with mock.patch.object(lan_also, 'ALSO_KEPT', 0), host._lock:
            self.assertFalse(host._open_also(TYPED))


class BoundTests(unittest.TestCase):
    def test_a_room_listens_on_no_address_that_is_public_or_every_one(self):
        host = lan_transport.RoomHost(CHOSEN, 0, SECRET, 4, tests=True, internet=True)
        for address in ('0.0.0.0', '82.65.10.20', '', None, '::', 'my-host.example', TYPED):
            with self.assertRaises(ValueError, msg=address):
                host.listen_also(address)
        self.assertEqual(host._asked_also, [])

    def test_which_typed_addresses_are_this_pcs_own(self):
        here = [adapters.LocalAddress(address, kind=kind) for address, kind in (
            ('192.168.1.58', adapters.LAN), ('100.101.102.103', adapters.VPN), ('26.10.20.30', adapters.VPN), ('10.255.255.254', adapters.LOOPBACK))]
        with mock.patch.object(adapters, 'system_addresses', return_value=here):
            for typed, own in ((' 100.101.102.103 ', '100.101.102.103'), ('192.168.1.58', '192.168.1.58'), ('100.101.102.104', None),
                               ('26.10.20.30', '26.10.20.30'), ('10.255.255.254', None),
                               ('82.65.10.20', None), ('', None), (None, None), ('my-pc', None), ('2a01:e0a::5', None)):
                self.assertEqual(lobby_client.own_address(typed), own, typed)
        with mock.patch.object(adapters, 'system_addresses', return_value=[]), \
                mock.patch.object(lan_transport, 'local_addresses', return_value=['192.168.1.58']):
            self.assertEqual(lobby_client.own_address('192.168.1.58'), '192.168.1.58', 'the probes, when the system tells nothing')


class ControllerTests(unittest.TestCase):
    OPEN = {'event': 'room_open', 'address': '192.168.1.58', 'port': 24611}

    def controller(self, config=None):
        controller = lobby_client.LobbyController(library=None)
        self.searched, self.read = [], []
        found = reach.Reach(reach.FORWARD_NEEDED, ipv4='82.65.10.20')
        controller.search = lambda address, port: (self.searched.append((address, port)), found)[1]
        controller.own_address = lambda typed: typed.strip() if typed.strip().startswith(('100.', '26.', '192.168.1.58')) else None
        self.verdicts = {}
        controller.firewall = lambda program, address, port, internet: (self.read.append(address), self.verdicts.get(address, ('open', '', '', '')))[1]
        controller.read6 = lambda address, current=None: None
        with mock.patch.object(lobby_client, 'WorkerProcess'), tempfile.TemporaryDirectory() as folder:
            config, self.text = lobby_client.host_config('192.168.1.58', 24611, 'Arthur', 'per_player', folder, internet=True, **(config or {}))
            controller.start(config)
        self.addCleanup(controller.close)
        return controller, controller.model

    def wait(self, condition):
        for _ in range(1000):
            if condition():
                return True
            threading.Event().wait(0.01)
        return False

    def asked(self, controller):
        return [call.kwargs['address'] for call in controller.worker.call.call_args_list if call.args == ('room_also',)]

    def test_typed_before_the_room_opens(self):
        controller, model = self.controller({'public_address': '100.101.102.103', 'typed_here': '100.101.102.103'})
        self.assertEqual(self.text, '', 'no key is shown that leads to a closed port')
        controller.on_event(self.OPEN)
        self.assertEqual((self.asked(controller), model.key, self.searched), (['100.101.102.103'], '', []))
        controller.on_event({'event': 'room_also', 'address': '100.101.102.103', 'refused': False})
        self.assertEqual((model.reach, internet_key.parse_key(model.key).addresses), ('typed', ('100.101.102.103',)))
        self.assertTrue(self.wait(lambda: '100.101.102.103' in self.read), self.read)
        self.assertEqual(self.searched, [])

    def test_typed_before_the_room_opens_and_the_room_cannot_listen_there(self):
        controller, model = self.controller({'public_address': '100.101.102.103', 'typed_here': '100.101.102.103'})
        controller.on_event(self.OPEN)
        controller.on_event({'event': 'room_also', 'address': '100.101.102.103', 'refused': True})
        self.assertEqual([(note['code'], note['words']) for note in model.notices], [('typed_refused', {'address': '100.101.102.103'})])
        self.assertTrue(self.wait(lambda: model.key))
        self.assertEqual((self.searched, internet_key.parse_key(model.key).addresses), ([('192.168.1.58', 24611)], ('82.65.10.20',)))

    def test_typed_while_the_room_is_open(self):
        controller, model = self.controller()
        controller.on_event(self.OPEN)
        self.assertTrue(self.wait(lambda: model.key))
        key = model.key
        controller.set_public_address(' 100.101.102.103 ')
        self.assertEqual((self.asked(controller), model.key), (['100.101.102.103'], key), 'the key does not change before the room listens')
        controller.on_event({'event': 'room_also', 'address': '100.101.102.103', 'refused': True})
        self.assertEqual((model.key, model.notices[-1]['code'], len(self.searched)), (key, 'typed_refused', 1))
        controller.set_public_address('100.101.102.103')
        controller.on_event({'event': 'room_also', 'address': '100.101.102.103', 'refused': False})
        self.assertEqual(internet_key.parse_key(model.key).addresses, ('100.101.102.103',))

    def test_the_address_of_a_box_is_taken_as_before(self):
        controller, model = self.controller()
        controller.on_event(self.OPEN)
        controller.set_public_address('100.101.102.103')
        controller.set_public_address('82.65.10.99')                        # typed after it: the later one counts
        self.assertEqual(internet_key.parse_key(model.key).addresses, ('82.65.10.99',))
        controller.on_event({'event': 'room_also', 'address': '100.101.102.103', 'refused': False})
        self.assertEqual((model.reach, internet_key.parse_key(model.key).addresses), ('typed', ('82.65.10.99',)))
        self.assertEqual(self.asked(controller), ['100.101.102.103'])

    def addresses(self, model):
        return internet_key.parse_key(model.key).addresses

    def searching(self):
        return len([thread for thread in threading.enumerate() if thread.name == 'room-reach'])

    def also(self, controller, refused=False, address='100.101.102.103'):
        controller.on_event({'event': 'room_also', 'address': address, 'refused': refused})

    def test_the_rooms_own_address_typed_in_the_form_does_not_stop_the_search(self):
        controller, model = self.controller({'public_address': '192.168.1.58', 'typed_here': '192.168.1.58'})
        controller.on_event(self.OPEN)
        self.assertTrue(self.wait(lambda: model.reach == 'forward_needed'), model.reach)
        self.assertEqual((self.asked(controller), self.searched, self.addresses(model)), ([], [('192.168.1.58', 24611)], ('82.65.10.20',)))
        controller.set_public_address('192.168.1.58')                       # typed in the open room: taken as it was, and nothing to open
        self.assertEqual((self.asked(controller), model.reach, self.addresses(model)), ([], 'typed', ('192.168.1.58',)))

    def test_a_boxs_address_typed_after_a_vpns_in_the_form_has_its_port_asked_for(self):
        controller, model = self.controller({'public_address': '100.101.102.103', 'typed_here': '100.101.102.103'})
        controller.on_event(self.OPEN)
        self.also(controller)
        self.assertEqual(self.searched, [])
        controller.set_public_address('82.65.10.99')
        self.assertTrue(self.wait(lambda: controller._reach_found is not None))
        self.assertEqual((self.searched, model.reach, self.addresses(model)), ([('192.168.1.58', 24611)], 'typed', ('82.65.10.99',)))
        controller.set_public_address('82.65.10.98')
        self.assertTrue(self.wait(lambda: not self.searching()))
        self.assertEqual(len(self.searched), 1)

    def test_a_vpns_address_out_of_the_rooms_ranges_is_refused_and_the_public_one_searched(self):
        controller, model = self.controller({'public_address': '26.10.20.30', 'typed_here': '26.10.20.30'})
        self.assertEqual(self.text, '')
        controller.on_event(self.OPEN)
        self.assertEqual(self.asked(controller), ['26.10.20.30'], 'the room is the one that says no')
        self.also(controller, True, '26.10.20.30')
        self.assertTrue(self.wait(lambda: model.key))
        self.assertEqual((model.notices[-1]['code'], self.addresses(model)), ('typed_refused', ('82.65.10.20',)))

    def test_the_firewall_is_read_for_the_address_the_key_names(self):
        controller, model = self.controller()
        self.verdicts['192.168.1.58'] = ('blocked', '', 'no_rule', '')
        controller.on_event(self.OPEN)
        self.assertTrue(self.wait(lambda: model.firewall == 'blocked'))
        controller.set_public_address('100.101.102.103')
        self.also(controller)
        self.assertTrue(self.wait(lambda: model.firewall == 'open'))
        controller.set_public_address('82.65.10.99')                        # the box leads to the room's own address again
        self.assertTrue(self.wait(lambda: model.firewall == 'blocked'), self.read)
        controller.set_public_address('82.65.10.98')
        self.assertEqual((self.read, controller._firewall_where), (['192.168.1.58', '100.101.102.103', '192.168.1.58'], ('192.168.1.58', 24611)))

    def test_a_late_answer_of_the_firewall_about_the_former_address_is_dropped(self):
        controller, model = self.controller()
        controller._firewall_where = ('100.101.102.103', 24611)
        self.verdicts['192.168.1.58'] = ('blocked', '', 'no_rule', '')
        controller._firewall('192.168.1.58', 24611)
        self.assertNotEqual(model.firewall, 'blocked')
        controller._firewall('100.101.102.103', 24611)
        self.assertEqual(model.firewall, 'open')

    def test_an_address_refused_while_the_search_runs_starts_no_second_one(self):
        controller, model = self.controller()
        self.assertTrue(self.wait(lambda: not self.searching()))            # another test's
        going, real = threading.Event(), controller.search
        self.addCleanup(going.set)
        controller.search = lambda address, port: (real(address, port), going.wait(20))[0]
        controller.on_event(self.OPEN)
        self.assertTrue(self.wait(lambda: self.searched))
        controller.set_public_address('100.101.102.103')
        self.also(controller, True)
        self.assertEqual(self.searching(), 1)
        going.set()
        self.assertTrue(self.wait(lambda: model.key))
        self.assertEqual((len(self.searched), self.addresses(model)), (1, ('82.65.10.20',)))

    def test_a_vpns_address_typed_after_a_public_one_before_the_room_opens_is_not_dropped(self):
        for refused, kept in ((False, '100.101.102.103'), (True, '82.65.10.99')):
            controller, model = self.controller()
            controller.set_public_address('82.65.10.99')
            controller.set_public_address('100.101.102.103')
            controller.on_event(self.OPEN)
            self.assertEqual((self.asked(controller), self.addresses(model)), (['100.101.102.103'], ('82.65.10.99',)))
            self.also(controller, refused)
            self.assertEqual((self.addresses(model), [note['code'] for note in model.notices]), ((kept,), ['typed_refused'] if refused else []))
            self.assertTrue(self.wait(lambda: len(self.searched) == refused), 'the public one needs its port')


class WorkerTests(unittest.TestCase):
    def test_the_rooms_worker_is_told_and_answers(self):
        with tempfile.TemporaryDirectory() as folder:
            config, _key = lobby_client.host_config(CHOSEN, 0, 'Arthur', 'per_player', folder, tests=True, internet=True)
            host = WorkerProcess(config).start()
            try:
                self.assertIsNotNone(host.wait_event('room_open', 30), host.events)
                host.call('room_also', address=CHOSEN)
                self.assertEqual(host.wait_event('room_also', 10)['refused'], False)
                for number, address in enumerate(('0.0.0.0', '26.10.20.30', None), 2):      # said, and the room goes on
                    host.call('room_also', address=address)
                    self.assertTrue(host.wait_for(lambda worker: len([e for e in worker.events if e['event'] == 'room_also']) == number, 10))
                    last = [e for e in host.events if e['event'] == 'room_also'][-1]
                    self.assertEqual((last['address'], last['refused']), (address, True))
                self.assertFalse([e for e in host.events if e['event'] == 'room_trouble'])
            finally:
                host.call('close_room')
                host.join(30)
                host.cleanup()


if __name__ == '__main__':
    unittest.main()
