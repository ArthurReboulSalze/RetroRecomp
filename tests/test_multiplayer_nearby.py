"""The converter's side of « Visible » (retrorecomp/multiplayer_nearby.py): what this PC says about its room, and to whom it hands
the room's invitation. No Tk window, no socket: the app, the room window and the transport are stand-ins."""
import threading
import types
import unittest
from unittest import mock

from retrorecomp import multiplayer_nearby
from retrorecomp.netplay import invitation, nearby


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

    # roles (Arthur, 7 December 2026)
    no_games = hosted = ()
    invitation = None
    waiting = True

    def no_game(self, call):
        self.no_games = (*self.no_games, call.call_id)
        return True

    def accept_host(self, call):
        self.hosted = (*self.hosted, call.call_id)
        return True

    def take_invitation(self, call):
        found, self.invitation = self.invitation, None
        return found

    def is_waiting(self, call):
        return self.waiting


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
        app = app_with(model(room='connecting'))                # the room is opening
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


    def test_a_room_that_failed_ends_the_pending_call(self):
        app = app_with(model(room='connecting'))
        app.multiplayer_window.role = None                      # it failed: back on its page
        service = multiplayer_nearby.NearbyService(app, addresses=lambda: [], transport=object())
        service.visible = FakeVisible()
        service.visible.ringing = service.pending = CALL
        service.hand_over()
        self.assertEqual((service.pending, service.visible.dropped), (None, [b'call']))


HOST_CALL = nearby.Call(b'host', bytes(32), 'Arthur', 'ARTHUR-PC', '192.168.1.5', nearby.HOST, 'Contra', 'nes')
FOUND = invitation.parse(invitation.format_invitation('192.168.1.5', 24611, bytes(range(16))))


class Status:
    def __init__(self):
        self.text = ''

    def configure(self, text='', fg=None):
        self.text = text

    cget = lambda self, key: self.text      # noqa: E731


class CalledWindow:
    """The called PC's Multiplayer window: what `NearbyService` asks of it."""

    def __init__(self, entry=None, opens=True):
        self.closing, self.role, self.loaded, self.entry, self.opens = False, None, True, entry, opens
        self.mode = types.SimpleNamespace(set=lambda value: None)
        self.game_choice, self.shown, self.joined, self.address = None, [], [], None
        self.host_status, self.join_status = Status(), Status()
        self.controller = None

    def chosen_entry(self, variable):
        return self.entry

    def show(self, page):
        self.shown.append(page)

    def choose_address(self, address):
        self.address = address
        return True

    def open_room(self):
        if self.opens:
            self.role = 'host'
            self.controller = types.SimpleNamespace(model=model(room='connecting'))

    def nearby_join(self, found):
        self.joined.append(found)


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


class CalledTests(unittest.TestCase):
    """The called PC, for the four cases: its question, its answer, and what opens by itself."""

    def service(self, window=None):
        app = types.SimpleNamespace(multiplayer_window=window, tr=lambda key, **values: key, app=None)
        app.show_multiplayer = lambda: app.multiplayer_window
        service = multiplayer_nearby.NearbyService(app, addresses=lambda: [], transport=object())
        service.visible = FakeVisible()
        return service

    def ask(self, service, call, yes=True):
        service.visible.ringing = call
        with mock.patch.object(multiplayer_nearby.messagebox, 'askyesno', return_value=yes) as asked, \
                mock.patch.object(multiplayer_nearby.messagebox, 'showinfo') as told:
            service.ask(call)
        return asked, told

    def test_case_1_an_invitation_to_host_is_asked_with_the_game_and_its_room_is_joined_by_itself(self):
        window = CalledWindow()
        service = self.service(window)
        asked, _told = self.ask(service, HOST_CALL)
        self.assertEqual(asked.call_args.args[1], 'mp_call_ask_host')
        self.assertEqual(asked.call_args.kwargs['default'], 'no')        # a key pressed by chance never says yes
        self.assertEqual((service.visible.hosted, service.joining), ((b'host',), HOST_CALL))
        self.assertEqual((window.shown, window.join_status.text), (['join'], 'mp_call_waiting_room'))
        service.take_room()                                              # the caller's room has not come yet
        self.assertEqual(window.joined, [])
        service.visible.invitation = FOUND
        service.take_room()
        self.assertEqual((window.joined, service.joining), ([FOUND], None))

    def test_an_invitation_whose_room_never_comes_ends_as_no_answer(self):
        window = CalledWindow()
        service = self.service(window)
        self.ask(service, HOST_CALL)
        service.visible.waiting = False
        service.take_room()
        self.assertEqual((window.joined, window.join_status.text, service.joining), ([], 'mp_call_none', None))

    def test_an_invitation_to_a_pc_already_in_a_room_is_not_asked(self):
        window = CalledWindow()
        window.role = 'guest'
        service = self.service(window)
        asked, _told = self.ask(service, HOST_CALL)
        asked.assert_not_called()
        self.assertEqual(service.visible.dropped, [b'host'])

    def test_case_2_a_join_with_a_game_chosen_opens_the_room_by_itself_and_hands_it_over(self):
        window = CalledWindow(entry=types.SimpleNamespace(title='Contra', system='nes'))
        service = self.service(window)
        asked, _told = self.ask(service, CALL)
        self.assertEqual(asked.call_args.args[1], 'mp_call_ask')
        self.assertEqual((window.role, window.address, window.shown), ('host', '192.168.1.20', ['host']))
        self.assertEqual((service.visible.prepared, service.pending), ([b'call'], CALL))
        window.controller.model = model()                                # open: handed over at the next tick
        service.hand_over()
        self.assertEqual((service.pending, service.visible.accepted), (None, [(b'call', model().invitation)]))

    def test_case_2_a_join_with_a_room_open_hands_it_over_at_once(self):
        window = CalledWindow()
        window.role, window.controller = 'host', types.SimpleNamespace(model=model())
        window.player_name = lambda: 'Lucas'
        service = self.service(window)
        self.ask(service, CALL)
        self.assertEqual(service.visible.accepted, [(b'call', model().invitation)])

    def test_case_3_a_join_with_no_game_ready_is_not_asked_and_both_players_are_told(self):
        for window in (None, CalledWindow(), CalledWindow(entry=types.SimpleNamespace(title='X', system='nes'))):
            if window is not None and window.entry is not None:
                window.loaded = False                               # its games are still being read
            service = self.service(window)
            asked, told = self.ask(service, CALL)
            asked.assert_not_called()
            self.assertEqual(told.call_args.args[1], 'mp_call_no_game_here')
            self.assertEqual(service.visible.no_games, (b'call',))

    def test_the_same_pc_calling_again_does_not_stack_the_none_ready_notice(self):
        service = self.service(None)
        _asked, told = self.ask(service, CALL)
        _asked, again = self.ask(service, CALL)
        self.assertEqual((told.call_count, again.call_count), (1, 0))
        self.assertEqual(service.visible.no_games, (b'call', b'call'))      # the caller is told each time

    def test_a_room_that_cannot_open_tells_the_caller_at_once(self):
        window = CalledWindow(entry=types.SimpleNamespace(title='Contra', system='nes'), opens=False)
        service = self.service(window)
        self.ask(service, CALL)
        self.assertEqual((service.visible.no_games, service.visible.prepared, service.pending), ((b'call',), [], None))

    def test_case_4_no_refuses_and_opens_nothing(self):
        for call in (CALL, HOST_CALL):
            window = CalledWindow(entry=types.SimpleNamespace(title='Contra', system='nes'))
            service = self.service(window)
            self.ask(service, call, yes=False)
            self.assertEqual(service.visible.refused, [call.call_id])
            self.assertEqual((window.role, window.shown, service.joining, service.pending), (None, [], None, None))


class CallingWindow(multiplayer_nearby.MultiplayerNearby):
    """The calling PC's window, for its side of a HOST call: no Tk, the room is a stand-in."""

    def __init__(self):
        self.closing, self.role, self.controller = False, None, None
        self.nearby_found, self.nearby_searching = None, False
        self.nearby_status, self.host_status = Status(), Status()
        self.window = None
        self.mode = types.SimpleNamespace(set=lambda value: None)
        self.console_choice = types.SimpleNamespace(set=lambda value: None)
        self.game_box = self.game_choice = None
        self.shown, self.left, self.address = [], 0, None
        self.nearby_calls, self.nearby_call_name = 1, 'Lucas'
        self.nearby_cancel = threading.Event()
        self.nearby_hosting = {'entry': types.SimpleNamespace(title='Contra', system='nes'), 'address': '192.168.1.20',
                               'opened': False, 'text': None}

    tr = staticmethod(lambda key, **values: key)
    console_name = staticmethod(lambda system: system)
    fill_games = draw_host_sharing = staticmethod(lambda *args: None)

    def choose_address(self, address):
        self.address = address

    def show(self, page):
        self.shown.append(page)

    def open_room(self):
        self.role = 'host'
        self.controller = types.SimpleNamespace(model=model(room='connecting', players=[{'seat': 0, 'guest': None}]))

    def leave_room(self):
        self.left += 1
        self.role = self.controller = None

    def poll(self, news):
        self.nearby_call_state = (1, *news)
        with mock.patch.object(multiplayer_nearby, 'tk_later'):
            self.nearby_poll()


class CallerTests(unittest.TestCase):
    """The calling PC: its room opens on the called PC's yes, is sent once open, and is closed when nobody came."""

    def test_case_1_a_yes_opens_the_room_on_the_calls_network_sends_it_and_a_guest_ends_the_call(self):
        window = CallingWindow()
        window.poll((nearby.RINGING,))
        self.assertIsNone(window.role)                                   # nothing opens before the yes
        window.poll((nearby.ACCEPTED,))
        self.assertEqual((window.role, window.address, window.nearby_status.text), ('host', '192.168.1.20', 'mp_call_opening'))
        self.assertIsNone(window.nearby_hosting['text'])                 # still opening: nothing to send
        window.controller.model = model(players=[{'seat': 0, 'guest': None}])
        window.poll((nearby.ACCEPTED,))
        self.assertEqual(window.nearby_hosting['text'], model().invitation)
        self.assertFalse(window.nearby_cancel.is_set())
        window.controller.model = model()                                # a guest came in
        window.poll((nearby.ACCEPTED,))
        self.assertTrue(window.nearby_cancel.is_set())
        self.assertIsNone(window.nearby_hosting)
        self.assertEqual(window.left, 0)                                 # the room stays: the match is there

    def test_a_room_on_another_network_is_never_sent(self):
        window = CallingWindow()
        window.poll((nearby.ACCEPTED,))
        window.controller.model = model(address=('10.0.0.4', 24611), players=[{'seat': 0, 'guest': None}])
        window.poll((nearby.ACCEPTED,))
        self.assertIsNone(window.nearby_hosting['text'])

    def test_a_room_nobody_came_into_is_closed_and_says_no_answer(self):
        window = CallingWindow()
        window.poll((nearby.ACCEPTED,))
        window.poll((None, None))                                        # the wait ran out
        self.assertEqual((window.left, window.shown[-1], window.nearby_status.text), (1, 'nearby', 'mp_call_none'))

    def test_cases_3_and_4_no_game_no_or_no_answer_open_nothing(self):
        for state, words in ((nearby.NO_GAME, 'mp_call_no_game'), (nearby.REFUSED, 'mp_call_refused'),
                             (None, 'mp_call_none')):
            window = CallingWindow()
            window.poll((nearby.RINGING,))
            window.poll((state, None))
            self.assertEqual((window.role, window.left, window.nearby_status.text), (None, 0, words))
            self.assertIsNone(window.nearby_hosting)

    def test_a_room_the_player_closed_ends_the_call(self):
        window = CallingWindow()
        window.poll((nearby.ACCEPTED,))
        window.leave_room()
        window.poll((nearby.ACCEPTED,))
        self.assertTrue(window.nearby_cancel.is_set())


if __name__ == '__main__':
    unittest.main()
