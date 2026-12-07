"""The converter's side of « Visible » (retrorecomp/multiplayer_nearby.py): what this PC says about its room, and to whom it hands
the room's invitation. No Tk window, no socket: the app, the room window and the transport are stand-ins."""
import types
import unittest

from retrorecomp import multiplayer_nearby
from retrorecomp.netplay import nearby


class FakeVisible:
    def __init__(self, address='192.168.1.20'):
        self.address, self.accepted, self.refused, self.prepared, self.dropped = address, [], [], [], []
        self.responder = types.SimpleNamespace(ringing=lambda: self.ringing)
        self.ringing = None

    def call_address(self, call):
        return self.address

    def is_ringing(self, call):
        return self.ringing == call

    def accept(self, call, text):
        self.accepted.append((call.call_id, text))
        return True

    def refuse(self, call):
        self.refused.append(call.call_id)
        return True

    def drop(self, call):
        self.dropped.append(call.call_id)
        return True

    def prepare(self, call):
        self.prepared.append(call.call_id)
        return True


def model(**changes):
    values = dict(room='open', internet=False, invitation='rr1:lan:192.168.1.20:24611:AAAA', address=('192.168.1.20', 24611),
                  game={'machine': 'nes', 'title': 'Contra'}, players=[{'seat': 0, 'guest': None}, {'seat': 1, 'guest': 3}],
                  seats_max=2, phase='lobby')
    values.update(changes)
    return types.SimpleNamespace(**values)


def app_with(room_model=None, role='host', name='Lucas'):
    window = None
    if room_model is not None:
        window = types.SimpleNamespace(closing=False, role=role, controller=types.SimpleNamespace(model=room_model),
                                       player_name=lambda: name)
    return types.SimpleNamespace(multiplayer_window=window, multiplayer_name=lambda: name, tr=lambda key, **values: key)


CALL = nearby.Call(b'call', bytes(32), 'Nadia', 'NADIA-PC', '192.168.1.5')


class PresenceTests(unittest.TestCase):
    def service(self, app):
        service = multiplayer_nearby.NearbyService(app, addresses=lambda: [], transport=object())
        service.ident = b'\x01\x02\x03\x04'
        return service

    def test_a_free_pc_says_no_name_so_the_accounts_pseudonym_never_travels_by_itself(self):
        presence = self.service(app_with()).presence()
        self.assertEqual(presence, nearby.Presence(b'\x01\x02\x03\x04'))
        self.assertEqual(self.service(app_with(model())).presence().name, 'Lucas')      # the name its room shows

    def test_a_host_with_a_local_room_says_its_port_machine_and_seats(self):
        presence = self.service(app_with(model())).presence()
        self.assertEqual((presence.state, presence.port, presence.machine, presence.seats_taken, presence.seats),
                         (nearby.ROOM, 24611, 'nes', 2, 2))
        self.assertEqual(self.service(app_with(model(phase='match'))).presence().state, nearby.MATCH)

    def test_a_guest_an_internet_room_or_a_room_still_opening_is_not_offered(self):
        for app in (app_with(model(), role='guest'), app_with(model(internet=True)), app_with(model(room='connecting')),
                    app_with(model(invitation=''))):
            self.assertEqual(self.service(app).presence().state, nearby.FREE)

    def test_the_title_of_the_game_never_travels(self):
        presence = self.service(app_with(model())).presence()
        self.assertNotIn('Contra', repr(presence))


class HandOverTests(unittest.TestCase):
    def test_the_room_goes_to_a_caller_on_the_rooms_network_only(self):
        service = multiplayer_nearby.NearbyService(app_with(model()), addresses=lambda: [], transport=object())
        service.visible = FakeVisible('192.168.1.20')
        self.assertTrue(service.give(CALL, model()))
        self.assertEqual(service.visible.accepted, [(b'call', 'rr1:lan:192.168.1.20:24611:AAAA')])
        service.visible = FakeVisible('10.0.0.4')               # the call came to another of this PC's networks
        self.assertFalse(service.give(CALL, model()))
        self.assertEqual((service.visible.dropped, service.visible.refused), ([b'call'], []))   # ended, not counted as a no

    def test_a_pending_call_gets_the_room_once_it_is_open_and_is_dropped_when_the_caller_gave_up(self):
        app = app_with()
        service = multiplayer_nearby.NearbyService(app, addresses=lambda: [], transport=object())
        service.visible = FakeVisible()
        service.visible.ringing = CALL
        service.pending = CALL
        service.hand_over()                                     # no room yet: still waiting
        self.assertEqual((service.pending, service.visible.accepted), (CALL, []))
        app.multiplayer_window = app_with(model()).multiplayer_window
        service.hand_over()
        self.assertIsNone(service.pending)
        self.assertEqual(len(service.visible.accepted), 1)
        service.pending, service.visible.ringing = CALL, None   # the caller stopped calling
        service.hand_over()
        self.assertIsNone(service.pending)



class ParentTests(unittest.TestCase):
    def test_a_call_shows_over_the_multiplayer_window_when_it_is_open_else_over_the_converter(self):
        root = object()
        app = types.SimpleNamespace(multiplayer_window=None, tr=lambda key, **values: key, app=root)
        service = multiplayer_nearby.NearbyService(app, addresses=lambda: [], transport=object())
        self.assertIs(service.parent(), root)
        shown = types.SimpleNamespace(winfo_exists=lambda: True)
        app.multiplayer_window = types.SimpleNamespace(closing=False, window=shown)
        self.assertIs(service.parent(), shown)
        app.multiplayer_window.closing = True
        self.assertIs(service.parent(), root)

if __name__ == '__main__':
    unittest.main()
