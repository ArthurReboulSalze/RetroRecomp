"""Multiplayer as the Rust window's bridge serves it: what a PC says to the PCs nearby, when a room may be published and what
the online list shows of it, and the answers to a call. No network: the transport, the site and the rooms are stand-ins."""
from __future__ import annotations

import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import multiplayer_services as services
from retrorecomp.i18n import tr
from retrorecomp.netplay import nearby, online_list
from tests.bridge_host import bridge, events

TAG = 'a1' * 8


def room(**changes):
    values = dict(lock=threading.Lock(), room='open', internet=False, invitation='text', address=('192.168.1.2', 6000),
                  game={'title': 'Secret Title', 'machine': 'sms', 'seats_max': 2}, players=[], seats_max=2, phase='lobby',
                  vacant=1, firewall='', reach='upnp', key='key', public='203.0.113.5')
    values.update(changes)
    return SimpleNamespace(**values)


class Said(unittest.TestCase):
    def test_a_free_pc_says_no_name_and_a_host_never_says_the_games_title(self):
        free = services.presence_of(b'abcd', None, 'Pseudonym')
        self.assertNotIn('Pseudonym', repr(free))
        host = services.presence_of(b'abcd', room(), 'Lucas')
        self.assertIn('Lucas', repr(host))
        self.assertNotIn('Secret Title', repr(host))
        self.assertEqual((host.state, host.port, host.machine, host.seats_taken, host.seats), (nearby.ROOM, 6000, 'sms', 1, 2))

    def test_only_an_open_local_room_is_given_to_a_pc_nearby(self):
        self.assertTrue(services.open_local_room(room()))
        for model in (None, room(internet=True), room(room='opening'), room(invitation=None), room(address=None)):
            self.assertFalse(services.open_local_room(model))


class Published(unittest.TestCase):
    def test_a_room_is_published_only_once_it_can_be_joined_from_outside(self):
        def reason(public=False, host=True, pseudonym='Arthur', **changes):
            return services.publish_reason(host, room(internet=True, **changes), public, pseudonym)
        self.assertIsNone(reason())
        self.assertIsNone(reason(public=True))
        self.assertEqual(reason(host=False), 'mp_publish_need_internet')
        self.assertEqual(reason(room='opening'), 'mp_publish_need_internet')
        self.assertEqual(reason(pseudonym=''), 'mp_publish_need_account')
        self.assertEqual(reason(firewall='blocked'), 'mp_publish_need_firewall')
        self.assertEqual(reason(reach='cgnat'), 'mp_publish_need_cgnat')
        self.assertEqual(reason(key=None), 'mp_publish_need_wait')
        for shut in ('site', 'forward_needed'):                 # N5: nothing says the port is open: not listed yet
            self.assertEqual(reason(reach=shut), 'mp_publish_need_port')
        for public in (False, True):
            self.assertIsNone(reason(public=public, reach='proven'), 'a player came in from the Internet')
        for reach6 in ('opened', 'proven'):                     # over IPv6: on request only, the site lists IPv4 addresses
            self.assertIsNone(reason(reach='cgnat', reach6=reach6))
            self.assertEqual(reason(public=True, reach='cgnat', reach6=reach6), 'mp_publish_need_ipv4')
        self.assertEqual(reason(reach='cgnat', reach6='needed'), 'mp_publish_need_port6')

    def test_a_local_room_or_an_unticked_card_shows_nothing_in_the_list(self):
        self.assertIsNone(services.publish_fields(room(), {'on': True, 'public': False}))
        self.assertIsNone(services.publish_fields(room(internet=True), {'on': False}))
        self.assertIsNone(services.publish_fields(room(internet=True), None))

    def test_a_published_room_offers_no_watching_whatever_the_card_says(self):
        """Since 1.20.0 (services.LIST_WATCHING): nobody is invited to watch from the list, on an older converter either. The
        card's choice is kept for the day the loaders of a running match are proven."""
        choices = {'on': True, 'public': True, 'watch': True, 'ping': None, 'late': False, 'blocked': (), 'pending': 1}
        lobby_room = room(internet=True)
        fields = services.publish_fields(lobby_room, choices)
        self.assertEqual((fields['kind'], fields['spectators'], fields['watching']), ('public', 0, 0))
        full = room(internet=True, phase='playing', vacant=0)
        self.assertIsNone(services.publish_fields(full, choices), 'a full match has nothing to offer')
        with patch.object(services, 'LIST_WATCHING', True):
            self.assertEqual(services.publish_fields(lobby_room, choices)['spectators'], 8)
            self.assertEqual(services.publish_fields(lobby_room, {**choices, 'watch': False})['spectators'], 0)

    def test_a_ping_figure_and_a_block_list_edited_by_hand_are_checked(self):
        self.assertEqual([services.ping_ms(text) for text in ('10', ' 250 ', '9', '1001', 'fast', None)], [10, 250, None, None, None, None])
        self.assertEqual(services.blocked_tags(['not a tag', TAG, 12]), (TAG,))
        self.assertIsNone(services.with_blocked([TAG], 'nope'))
        self.assertEqual(services.with_blocked([TAG, 'b2' * 8], TAG), ('b2' * 8, TAG))

    def test_a_refused_ask_is_answered_refused_and_gets_no_pass(self):
        listing = Mock()
        accepted = services.answer_ask(listing, Mock(), SimpleNamespace(ask=7), False, False, 'Arthur')
        self.assertFalse(accepted)
        listing.answer.assert_called_once_with(7, online_list.answer_body(accept=False, reason='refused'))

    def test_signing_out_and_closing_withdraw_the_published_room(self):
        for leave in ('sign_out', 'close'):
            service = services.OnlineService(site=SimpleNamespace(floor=0), public_site=SimpleNamespace(floor=0))
            listing = service.listing = Mock(room='r', publish=SimpleNamespace(busy=False))
            getattr(service, leave)()
            listing.withdraw_now.assert_called_once()


class Call:
    def __init__(self, role, source='192.168.1.9'):
        self.role, self.source, self.pc_name, self.game = role, source, 'PC B', 'Game'

    def shown_name(self):
        return 'Lucas'


class Calls(unittest.TestCase):
    def host(self, **attributes):
        visible = Mock()
        visible.is_ringing.return_value = True
        values = {'nearby_visible': visible, 'nearby_asked': {}, 'nearby_questions': 0, 'nearby_told': {}, 'nearby_joining': None,
                  'nearby_pending': None, 'mp_role': None, 'mp_window': True, 'mp_host_choice': None,
                  'mp_model': lambda: None, 'mp_entry': lambda key: SimpleNamespace(key=key)}
        return bridge(**{**values, **attributes})

    def test_an_invitation_to_host_is_asked_and_a_yes_waits_for_its_room(self):
        owner = self.host()
        call = Call(nearby.HOST)
        owner.nearby_ask(call)
        asked = events(owner, 'mp_call')[0]
        self.assertEqual((asked['kind'], asked['name'], asked['game']), ('host', 'Lucas', 'Game'))
        self.assertEqual(owner.op_mp_call_answer(asked['call'], True), {'wait': 'Lucas'})
        owner.nearby_visible.accept_host.assert_called_once_with(call)
        self.assertEqual(owner.op_mp_call_answer(asked['call'], True), {'gone': True}, 'answered once')

    def test_a_pc_already_in_a_room_is_not_asked(self):
        owner = self.host(mp_role='guest')
        owner.nearby_ask(Call(nearby.HOST))
        self.assertEqual(events(owner, 'mp_call'), [])
        owner.nearby_visible.drop.assert_called_once()

    def test_a_join_with_nothing_ready_is_not_asked_and_is_said_once_a_minute(self):
        owner = self.host()
        owner.nearby_ask(Call(nearby.JOIN))
        owner.nearby_ask(Call(nearby.JOIN))
        self.assertEqual(events(owner, 'mp_call'), [])
        self.assertEqual(owner.nearby_visible.no_game.call_count, 2, 'each caller is answered')
        self.assertEqual([note['key'] for note in events(owner, 'mp_call_notice')], ['mp_call_no_game_here'])

    def test_a_yes_to_a_guest_with_a_game_chosen_opens_the_room_and_a_no_opens_nothing(self):
        owner = self.host(mp_host_choice='k')
        owner.nearby_visible.call_address.return_value = '192.168.1.2'
        owner.nearby_ask(Call(nearby.JOIN))
        answer = owner.op_mp_call_answer(events(owner, 'mp_call')[0]['call'], True)
        self.assertEqual((answer['open'], answer['address']), ('k', '192.168.1.2'))
        owner.nearby_ask(Call(nearby.JOIN))
        self.assertEqual(owner.op_mp_call_answer(events(owner, 'mp_call')[-1]['call'], False), {})
        owner.nearby_visible.refuse.assert_called_once()

    def test_a_closed_pane_offers_its_game_no_more(self):
        owner = self.host(mp_host_choice='k', mp_lock=threading.RLock(), mp_leave_room=lambda: None, mp_online_close=lambda: None)
        owner.op_mp_close()
        self.assertIsNone(owner.mp_host_choice, 'opened again with nothing selected, it has no game to host')

    def test_a_room_on_another_network_is_never_sent(self):
        owner = self.host()
        owner.nearby_visible.call_address.return_value = '10.0.0.2'
        self.assertFalse(owner.nearby_give(Call(nearby.JOIN), room()))
        owner.nearby_visible.accept.assert_not_called()
        owner.nearby_visible.call_address.return_value = '192.168.1.2'
        owner.nearby_give(Call(nearby.JOIN), room())
        owner.nearby_visible.accept.assert_called_once()

    def test_a_pending_call_gets_the_room_once_open_and_ends_with_a_room_that_failed(self):
        call = Call(nearby.JOIN)
        owner = self.host(nearby_pending=call, mp_role='host')
        owner.nearby_visible.call_address.return_value = '192.168.1.2'
        owner.nearby_hand_over()                                   # still opening: nothing sent, the caller waits
        self.assertIs(owner.nearby_pending, call)
        owner.mp_model = room
        owner.nearby_hand_over()
        owner.nearby_visible.accept.assert_called_once_with(call, 'text')
        self.assertIsNone(owner.nearby_pending)
        owner = self.host(nearby_pending=call)                      # the room failed or was closed
        owner.nearby_hand_over()
        owner.nearby_visible.drop.assert_called_once_with(call)
        self.assertIsNone(owner.nearby_pending)

    def test_the_room_a_host_call_opened_is_sent_then_the_guest_or_its_closing_ends_the_call(self):
        model = room()
        owner = self.host(mp_role='host', mp_model=lambda: model, nearby_cancel=threading.Event(),
                          nearby_hosting={'address': '192.168.1.2', 'opened': True, 'text': None})
        owner.nearby_watch_room()
        self.assertEqual(owner.nearby_hosting['text'], 'text')
        model.players = [{'guest': 1}]
        owner.nearby_watch_room()
        self.assertTrue(owner.nearby_cancel.is_set())
        self.assertIsNone(owner.nearby_hosting)
        elsewhere = self.host(mp_role='host', mp_model=room, nearby_cancel=threading.Event(),
                              nearby_hosting={'address': '10.0.0.2', 'opened': True, 'text': None})
        elsewhere.nearby_watch_room()
        self.assertIsNone(elsewhere.nearby_hosting['text'], "another network's room is never sent")
        elsewhere.mp_model = lambda: None
        elsewhere.nearby_watch_room()
        self.assertTrue(elsewhere.nearby_cancel.is_set(), 'the player closed the room')

    def test_a_room_nobody_came_into_is_closed(self):
        for players, closed in (([], 1), ([{'guest': 1}], 0)):
            owner = self.host(mp_role='host', mp_model=lambda players=players: room(players=players), mp_leave_room=Mock(),
                              nearby_hosting={'opened': True})
            owner.nearby_end_hosting(close=True)
            self.assertEqual(owner.mp_leave_room.call_count, closed)
            self.assertEqual(len(events(owner, 'mp_nearby_closed')), closed)

    def test_an_address_typed_by_hand_must_be_on_a_private_network(self):
        owner = self.host()
        self.assertIn('error', owner.op_nearby_add('example.com'))
        self.assertIn('error', owner.op_nearby_add('8.8.8.8'))
        self.assertEqual(owner.op_nearby_add(' 192.168.1.9 '), {'friends': ['192.168.1.9']})


class Asks(unittest.TestCase):
    """The asks of the online list for this PC's published room, and the list itself."""

    def host(self, **attributes):
        self.answers = []
        patcher = patch.object(services, 'answer_ask', side_effect=lambda listing, controller, ask, accept, auto, name:
                               self.answers.append((ask.tag, accept, auto, name)) or accept)
        patcher.start()
        self.addCleanup(patcher.stop)
        model = room(internet=True, sharing='link', listed={5: TAG})
        values = {'mp_role': 'host', 'mp_controller': SimpleNamespace(model=model, worker=Mock()), 'mp_online_asks': {},
                  'mp_online': Mock(listing=Mock(room='r')), 'nearby_questions': 0, 'mp_online_pending_watch': (),
                  'mp_closing': threading.Event(), 'publish_snapshot': None, 'publish_sent': None,
                  'publish_choices': {'on': True, 'public': True, 'watch': True, 'ping': None}}
        return bridge(**{**values, **attributes})

    def ask(self, role='play', tag=TAG, name='Lucas'):
        return SimpleNamespace(ask=1, role=role, tag=tag, name=name)

    def test_a_play_ask_is_put_to_the_player_and_a_block_refuses_that_account_from_then_on(self):
        owner = self.host()
        owner.mp_online_heard(self.ask())
        question = events(owner, 'online_question')[0]
        self.assertEqual((question['name'], self.answers), ('Lucas', []))
        owner.op_online_answer(question['call'], 'block')
        owner.op_online_answer(question['call'], 'accept')           # answered once
        self.assertEqual(self.answers, [(TAG, False, False, 'Lucas')])
        self.assertEqual(owner.saved['online_blocked'], [TAG])
        owner.mp_online_heard(self.ask())
        self.assertEqual(len(events(owner, 'online_question')), 1, 'refused without a question')
        self.assertEqual(self.answers[-1][:3], (TAG, False, False))

    def test_an_unnamed_asker_is_named_in_words(self):
        owner = self.host()
        owner.mp_online_heard(self.ask(name=online_list.UNNAMED))
        question = events(owner, 'online_question')[0]
        self.assertEqual(question['name'], '')                        # the window says its own words
        owner.op_online_answer(question['call'], 'accept')
        self.assertEqual(self.answers, [(TAG, True, False, tr('mp_online_unnamed', 'en'))])

    def test_a_watch_ask_is_refused_since_the_list_offers_none(self):
        with patch.object(services, 'online_pseudonym', return_value='Arthur'):
            owner = self.host()
            owner.mp_online_heard(self.ask('watch'))            # a converter of 1.15.6 that read an older list
        self.assertEqual(self.answers.pop()[1:3], (False, True))
        self.assertEqual(events(owner, 'online_question'), [])

    def test_a_watch_ask_is_answered_alone_in_public_and_refused_on_request(self):
        with patch.object(services, 'online_pseudonym', return_value='Arthur'), patch.object(services, 'LIST_WATCHING', True):
            owner = self.host()
            owner.mp_online_heard(self.ask('watch'))
            self.assertEqual(self.answers.pop()[1:3], (True, True))
            owner.publish_choices['public'] = False
            owner.mp_online_heard(self.ask('watch'))
            self.assertEqual(self.answers.pop()[1:3], (False, True))
        self.assertEqual(events(owner, 'online_question'), [])

    def test_a_listed_member_can_be_blocked_from_the_room(self):
        owner = self.host()
        owner.op_online_block(6)
        self.assertNotIn('online_blocked', owner.saved)
        owner.mp_controller.block = Mock()
        owner.op_online_block(5)
        self.assertEqual(owner.saved['online_blocked'], [TAG])
        owner.mp_controller.block.assert_called_once_with(TAG)          # N7: and out of the room that is open

    def test_the_room_is_told_its_probes_and_ping_only_when_published(self):
        owner = self.host()
        with patch.object(services, 'online_pseudonym', return_value='Arthur'):
            owner.op_publish(on=True, public=True, ping='80')
            worker = owner.mp_controller.worker
            worker.call.assert_any_call('online_probes', on=True)
            worker.call.assert_any_call('online_max_ping', ms=80)
            owner.mp_online.publish.assert_called()
            owner.publish_left()
        owner.mp_online.unpublish.assert_called()
        self.assertFalse(owner.publish_choices['on'], 'the next room starts unpublished')

    def test_signing_in_again_with_the_box_ticked_publishes_again(self):
        owner = self.host()
        owner.mp_online.listing = None
        with patch.object(services, 'online_pseudonym', return_value='Arthur'):
            owner.publish_draw()
        owner.mp_online.publish.assert_called_once()

    def test_an_ask_for_a_room_that_left_the_list_is_gone(self):
        owner = self.host()
        owner.mp_online.reader.view = SimpleNamespace(rooms=[SimpleNamespace(room='here')])
        self.assertEqual(owner.op_online_ask('gone', 'play'), {'gone': True})
        self.assertEqual(owner.op_online_ask('here', 'other'), {'gone': True})
        self.assertEqual(owner.op_online_ask('here', 'watch'), {})
        owner.mp_online.ask.assert_called_once()

    def test_the_account_signs_out_after_its_room_is_withdrawn(self):
        order = []
        owner = self.host(knowledge_lock=threading.Lock(), player_view=lambda view: {})
        owner.mp_online.sign_out.side_effect = lambda: order.append('room')
        with patch('retrorecomp.ui_bridge_online.online.sign_out', side_effect=lambda: order.append('token')):
            owner.op_sign_out()
        self.assertEqual(order, ['room', 'token'])


class Rooms(unittest.TestCase):
    """Opening, joining and speaking in a room: what is refused starts nothing, and a stale export is rebuilt before it is played."""

    def setUp(self):
        self.started, self.controller = [], Mock()
        configs = services.room_configs()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        patcher = patch.object(services, 'room_configs', return_value=(configs[0], configs[1], Mock(), Mock()))
        patcher.start()
        self.addCleanup(patcher.stop)
        self.owner = bridge(mp_lock=threading.RLock(), mp_role=None, mp_games=[], mp_stale=set(), mp_controller=None, mp_invitation='',
                            mp_pending_pick=None, mp_joined_at=None, mp_reconverting=None, mp_stale_wait=None, converting=False,
                            looking_up=False, publish_left=Mock(), mp_log_dir=lambda: self.folder, mp_start=self.started.append)

    def test_a_bad_key_or_invitation_or_address_is_said_and_starts_nothing(self):
        from retrorecomp.netplay import invitation
        good = invitation.format_invitation('192.168.1.20', invitation.DEFAULT_PORT, bytes(range(16)))
        found = self.owner.op_mp_parse(f'  {good}\n')
        self.assertEqual((found['address'], found['port'], found['code']),
                         ('192.168.1.20', invitation.DEFAULT_PORT, invitation.encode_secret(bytes(range(16)))))
        self.assertEqual(self.owner.op_mp_parse('rr1:lan:not-an-invitation'), {'bad': True})
        for fields in ({'by': 'key', 'key': 'rr1:lan:not-an-invitation'}, {'by': 'key', 'key': ''}, {'by': 'key', 'key': 'RR2-nonsense'},
                       {'by': 'address', 'address': '192.168.1.20', 'port': '24611', 'code': 'wrong'},
                       {'by': 'address', 'address': '192.168.1.20', 'port': 'x', 'code': found['code']}):
            self.assertIn('error', self.owner.op_mp_join(name='Karl', **fields), fields)
        from retrorecomp.netplay import internet_key
        self.assertEqual((self.started, self.owner.mp_role), ([], None))
        self.assertEqual(self.owner.op_mp_join(by='address', address='192.168.1.20', port='24612', code=found['code'], name='Karl'), {'ok': True})
        self.assertIn(':24612:', self.started[0]['room']['invitation'], 'the fields typed over the invitation win')

    def test_three_wrong_keys_say_wait_five_minutes_until_the_host_listens_again(self):
        """N6: the host refuses an address for five minutes after three failed handshakes and says nothing, so the right key fails
        too; this PC counts its own tries and says it, for that host only."""
        from retrorecomp.netplay import internet_key
        def key(address):
            return internet_key.format_key(24611, bytes(range(16)), ipv4=address)

        def fail(address, now, code='wrong_key'):
            with patch('retrorecomp.ui_bridge_multiplayer.time', SimpleNamespace(monotonic=lambda: now, time=time.time)):
                self.assertEqual(self.owner.op_mp_join(by='key', key=key(address), name='Karl', internet=True), {'ok': True})
                self.owner.mp_failed('', code)
            return events(self.owner, 'mp_failed')[-1]['code']
        self.owner.mp_call = lambda *arguments: None
        self.assertEqual([fail('86.214.33.17', now) for now in (0, 10, 20, 100, 319)], ['wrong_key'] * 2 + ['too_many'] * 3)
        self.assertEqual(fail('86.214.33.18', 30), 'wrong_key')
        self.assertEqual(fail('86.214.33.17', 40, 'port_closed'), 'port_closed')
        self.assertEqual(fail('86.214.33.17', 321), 'wrong_key')

    def test_a_room_over_ipv6_is_joined_by_its_key_or_its_address(self):
        from retrorecomp.netplay import internet_key
        key = internet_key.format_key(24611, bytes(range(16)), ipv6='2a01:e0a::5')
        for fields in ({'by': 'key', 'key': key}, {'by': 'address', 'address': '2a01:e0a::5', 'port': '24611',
                                                   'code': internet_key.format_code(bytes(range(16)))}):
            self.assertEqual(self.owner.op_mp_join(name='Karl', internet=True, **fields), {'ok': True}, fields)
            self.assertEqual(internet_key.parse_any(self.started[-1]['room']['invitation']).addresses, ('2a01:e0a::5',))

    def test_a_player_the_host_removed_does_not_go_back_by_the_other_family(self):
        """The host refuses the address it saw; a PC with IPv4 and IPv6 has another one. This PC remembers the room itself."""
        from retrorecomp.netplay import internet_key
        both = internet_key.format_key(24611, bytes(range(16)), ipv4='86.214.33.17', ipv6='2a01:e0a::5')
        by_ipv4 = internet_key.format_key(24611, bytes(range(16)), ipv4='86.214.33.17')
        another = internet_key.format_key(24611, bytes(range(1, 17)), ipv4='86.214.33.17')
        self.owner.mp_call = lambda *arguments: None
        self.assertEqual(self.owner.op_mp_join(by='key', key=both, name='Karl', internet=True), {'ok': True})
        self.owner.mp_failed('', 'kicked', gone=True)
        self.assertEqual(self.owner.op_mp_join(by='key', key=by_ipv4, name='Karl', internet=True), {'error': 'mp_error_kicked'})
        self.assertEqual(self.owner.op_mp_join(by='key', key=another, name='Karl', internet=True), {'ok': True}, 'another room')
        # review F2: kept for a day across a restart of the converter, and nothing of the key in the preferences
        restarted = bridge(saved=dict(self.owner.saved), mp_lock=threading.RLock(), mp_role=None, mp_games=[], mp_stale=set(),
                           mp_controller=None, mp_invitation='', mp_pending_pick=None, mp_joined_at=None, mp_reconverting=None,
                           mp_stale_wait=None, converting=False, looking_up=False, publish_left=Mock(), mp_log_dir=lambda: self.folder,
                           mp_start=self.started.append)
        self.assertEqual(restarted.op_mp_join(by='key', key=by_ipv4, name='Karl', internet=True), {'error': 'mp_error_kicked'})
        self.assertNotIn(bytes(range(16)).hex(), repr(self.owner.saved))
        with patch('time.time', return_value=time.time() + 90000):
            self.assertEqual(restarted.op_mp_join(by='key', key=by_ipv4, name='Karl', internet=True), {'ok': True}, 'a day later')

    def test_a_room_of_the_online_list_is_told_to_the_worker_and_stays_one_when_its_key_is_used_again(self):
        """The guest's gate on a match in progress (lan_late) needs to know that the player did not choose this room: an accepted
        ask says so, and the same key pasted or joined again later says it still; a friend's key never does."""
        from retrorecomp.netplay import internet_key
        listed = internet_key.format_key(24611, bytes(range(16)), ipv4='86.214.33.17')
        friend = internet_key.format_key(24611, bytes(range(1, 17)), ipv4='86.214.33.17')
        self.owner.mp_accepted(listed, b'p' * internet_key.PASS_BYTES)
        rooms = []
        for key in (listed, listed, f' {listed.lower()} ', friend):
            self.assertEqual(self.owner.op_mp_join(by='key', key=key, name='Karl', internet=True), {'ok': True}, key)
            rooms.append(self.started[-1]['room'])
        self.assertEqual([room.get('listed') for room in rooms], [True, True, True, None])
        self.assertEqual([bool(room.get('pass')) for room in rooms], [True, False, False, False])

    def test_a_room_opens_with_a_listed_game_on_this_networks_address_only_and_once(self):
        entry = SimpleNamespace(key='game', title='Contra', system='nes', executable='x')
        self.assertEqual(self.owner.op_mp_host('game', '192.168.1.20', 24611, 'Arthur'), {'error': 'mp_games_none'})
        self.owner.mp_games = [(entry, None)]
        self.assertEqual(self.owner.op_mp_host('game', '8.8.8.8', 24611, 'Arthur'), {'error': 'mp_error_not_local'})
        self.assertEqual(self.owner.op_mp_host('game', '192.168.1.20', 24611, 'Arthur', internet=True, public='2a01:e0a::5'),
                         {'error': 'mp_error_ipv4_only'})
        self.assertEqual(self.started, [])
        self.assertEqual(self.owner.op_mp_host('game', '192.168.1.20', 24611, 'Arthur'), {'ok': True})
        self.assertEqual(self.owner.op_mp_host('game', '192.168.1.20', 24611, 'Arthur'), {'error': 'mp_opening'})
        self.assertEqual(len(self.started), 1)

    def test_the_form_tells_the_room_which_typed_address_is_this_pcs_own(self):
        from retrorecomp.netplay import adapters
        self.owner.mp_games = [(SimpleNamespace(key='game', title='Contra', system='nes', executable='x'), None)]
        here = [adapters.LocalAddress('192.168.1.20'), adapters.LocalAddress('100.101.102.103', kind=adapters.VPN)]
        with patch.object(adapters, 'system_addresses', return_value=here), patch.object(services, 'internet_ready', return_value=True):
            for typed, told in (('100.101.102.103', '100.101.102.103'), ('192.168.1.20', None), ('82.65.10.20', None), ('', None)):
                self.owner.mp_role = None
                self.assertEqual(self.owner.op_mp_host('game', '192.168.1.20', 24611, 'Arthur', internet=True, public=typed), {'ok': True})
                self.assertEqual(self.started[-1].get('typed_here'), told, typed)

    def test_a_chat_line_is_cleaned_and_cut_and_a_phrase_is_in_the_windows_language(self):
        self.owner.mp_controller = self.controller
        self.owner.op_mp_say('  On   y va  ')
        self.owner.op_mp_say('x' * 100)
        self.owner.op_mp_say('   ')
        self.assertEqual([call.args[0] for call in self.controller.say.call_args_list], ['On y va', 'x' * 80])
        english = self.owner.mp_phrase(3)
        self.owner.language = 'fr'
        self.assertNotEqual(self.owner.mp_phrase(3), english)

    def test_only_the_host_removes_a_member_and_the_one_it_was_asked_about(self):
        model = room(players=[{'guest': 0, 'name': 'Arthur'}, {'guest': 2, 'name': 'Lucas'}])
        self.owner.mp_controller = Mock(model=model)
        kick = self.owner.mp_controller.kick
        for role, guest, name in (('guest', 2, 'Lucas'), ('host', 0, 'Arthur'), ('host', 5, 'Lucas'),
                                  ('host', 2, 'Zoé')):              # Lucas left while the question was up: his number is hers
            self.owner.mp_role = role
            self.assertEqual(self.owner.op_mp_kick(guest, name), {})
        kick.assert_not_called()
        self.owner.op_mp_kick(2, 'Lucas')
        kick.assert_called_once_with(2)

    def test_an_export_of_an_earlier_version_is_rebuilt_with_the_room_open_then_picked_by_itself(self):
        report = self.folder / 'report.json'
        report.write_text('{}', encoding='utf-8')
        entry = SimpleNamespace(key='old', title='Bomberman II', system='nes', executable='old.exe', report=str(report), identity='b' * 64)
        self.owner.mp_games, self.owner.mp_stale, self.owner.mp_role = [(entry, None)], {'old.exe'}, 'host'
        self.owner.mp_controller = self.controller
        self.controller.pick.side_effect = ['older', '']
        self.owner.can_reconvert = lambda: True
        self.owner.op_reconvert = Mock(return_value={'started': True})
        self.assertEqual(self.owner.op_mp_pick('old'), {'refused': True, 'stale': True})
        self.assertEqual(self.owner.op_mp_reconvert(key='old'), {'started': True})
        self.owner.op_reconvert.assert_called_once_with(['old'])
        self.owner.mp_watch_reconvert()
        self.assertEqual(self.controller.pick.call_count, 1, 'not written again yet')
        stat = report.stat()
        os.utime(report, ns=(stat.st_atime_ns, stat.st_mtime_ns + 1_000_000_000))
        self.owner.line = Mock(state_of=lambda key: 'running' if key == ('id', 'nes', 'b' * 64) else '')
        self.owner.mp_watch_reconvert()
        self.assertEqual(self.controller.pick.call_count, 1, 'its conversion is not over')
        self.owner.line = Mock(state_of=lambda key: '')         # other games of the line still run: this one is done
        with patch.object(services, 'forced_standard', return_value=None):
            self.owner.mp_watch_reconvert()
        self.assertEqual(self.controller.pick.call_count, 2)
        self.assertEqual(self.owner.mp_stale, set())
        self.assertEqual(events(self.owner, 'mp_reconverted'), [{'key': 'old', 'stale': True}])

    def test_a_handheld_offers_one_console_each_once_its_link_is_proven(self):
        profiles = {'gb': SimpleNamespace(netplay_shared_only=True, netplay_link_seats=2), 'gg': SimpleNamespace(netplay_shared_only=True),
                    'nes': SimpleNamespace(netplay_shared_only=False, netplay_link_seats=0)}
        with patch('retrorecomp.systems.get_profile', lambda machine: profiles[machine]):
            self.assertEqual([services.handheld(machine) for machine in ('gb', 'gg', 'nes', 'none')],
                             [(True, True), (True, False), (False, False), (False, False)])

    def test_a_setting_a_game_refused_is_named(self):
        self.assertEqual(services.refused_setting('the game refused (1): region'), 'region')
        self.assertIsNone(services.refused_setting('the host left'))


if __name__ == '__main__':
    unittest.main()


class RoomGame(unittest.TestCase):
    """The picked game of an open room, converted again or moved on this PC by any way."""
    ROM = 'c' * 64

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder, self.rows = Path(folder.name), []
        self.model = room(game={'machine': 'sms', 'rom': self.ROM}, selection=1, me=1, players=[{'guest': 1, 'in_match': False}])
        self.controller = Mock(model=self.model)
        self.controller.repick.return_value = 'sent'
        self.owner = bridge(mp_lock=threading.RLock(), mp_role='guest', mp_controller=self.controller, mp_reconverting=None, mp_stale_wait=None,
                            mp_version=5, compiled_inventory=SimpleNamespace(snapshot=lambda: list(self.rows)), line=None)

    def copy(self, name, size=1):
        executable, report = self.folder / f'{name}.exe', self.folder / f'{name}.json'
        executable.write_bytes(b'x' * size)
        report.write_bytes(b'y' * size)
        return SimpleNamespace(key=name, executable=str(executable), report=str(report), system='sms', identity=self.ROM, modified=size)

    def looks(self, count=1):
        for _ in range(count):
            self.owner.mp_look_at = 0.0
            self.owner.mp_watch_games()

    def test_a_guest_s_game_is_looked_up_again_once_its_files_hold_still(self):
        self.rows.append(self.copy('game'))
        self.looks(2)
        self.controller.recheck.reset_mock()                    # the look that follows every pick
        self.looks(3)
        self.controller.recheck.assert_not_called()
        self.copy('game', 2)
        self.looks()
        self.controller.recheck.assert_not_called()
        self.looks()
        self.controller.recheck.assert_called_once_with(quiet=True)
        self.looks(3)
        self.assertEqual(self.controller.recheck.call_count, 1)
        self.rows[:] = [self.copy('another name')]              # renamed, moved, added: another row of the collection
        self.looks(2)
        self.assertEqual(self.controller.recheck.call_count, 2)
        self.rows.append(SimpleNamespace(**{**vars(self.copy('other game')), 'identity': 'd' * 64}))
        self.looks(3)
        self.assertEqual(self.controller.recheck.call_count, 2, 'another game is not the room\'s business')

    def test_a_change_during_this_pc_s_match_waits_for_its_end(self):
        self.rows.append(self.copy('game'))
        self.looks(2)
        self.controller.recheck.reset_mock()
        self.model.phase, self.model.players[0]['in_match'] = 'playing', True
        self.copy('game', 2)
        self.looks(4)
        self.controller.recheck.assert_not_called()
        self.model.phase = 'lobby'
        self.looks()
        self.controller.recheck.assert_called_once_with(quiet=True)

    def test_a_host_s_game_is_picked_again_by_itself_under_its_new_name_too(self):
        self.owner.mp_role = 'host'
        self.rows.append(self.copy('game'))
        self.controller.picked = self.rows[0]
        self.controller.repick.return_value = 'same'
        self.looks(2)
        self.assertEqual(events(self.owner, 'mp_picked'), [])
        self.controller.repick.return_value = 'unreadable'
        self.rows[:] = [self.copy('older', 1), self.copy('newer', 2)]
        self.looks(3)
        self.assertEqual(events(self.owner, 'mp_picked'), [], 'asked again until both files are there')
        self.controller.repick.return_value = 'sent'
        with patch.object(services, 'forced_standard', return_value='pal'):
            self.looks()
        self.assertEqual(self.controller.repick.call_args.args[0].key, 'newer')
        self.assertEqual(events(self.owner, 'mp_picked'), [{'key': 'newer', 'again': True, 'refused': False, 'forced': 'pal'}])
        calls = self.controller.repick.call_count
        self.model.selection = 2                                # the room's answer to that pick: nothing more to send
        self.looks(4)
        self.assertEqual(self.controller.repick.call_count, calls)

    def test_the_room_says_the_game_is_in_the_line_and_forgets_a_conversion_that_did_not_happen(self):
        entry = self.copy('game')
        self.rows.append(entry)
        report, stamp = services.report_stamp(entry)
        self.owner.mp_reconverting = (report, stamp, entry)
        states = ['waiting', 'running']
        self.owner.line = Mock(state_of=lambda key: states[0] if states else '')
        self.looks()
        self.assertEqual((self.owner.mp_game_state, self.owner.mp_version), ('waiting', -1))
        states.pop(0)
        self.looks()
        self.assertEqual(self.owner.mp_game_state, 'running')
        states.clear()                                          # stopped, or failed: its report is the one it had
        self.looks(2)
        self.assertEqual((self.owner.mp_game_state, self.owner.mp_reconverting), ('', None))

    def test_nothing_is_read_while_the_game_converts(self):
        """A converter writes a first report, without its identity, and a finished one before the executable is there (the review's B1)."""
        for role in ('guest', 'host'):
            with self.subTest(role=role):
                self.rows[:] = [self.copy('game')]
                self.controller.reset_mock()
                self.controller.picked, self.controller.repick.return_value = self.rows[0], 'same'
                self.owner.mp_role, self.owner.mp_copies, self.owner.line = role, None, None
                self.looks(3)
                self.controller.reset_mock()
                self.owner.line = Mock(state_of=lambda key: 'running')
                for size in (2, 3, 4):
                    self.copy('game', size)
                    self.looks(4)
                self.controller.repick.assert_not_called()
                self.controller.recheck.assert_not_called()
                self.assertEqual(self.owner.op_mp_launch(), {'refused': True})
                self.controller.launch.assert_not_called()
                self.owner.line = None
                self.looks(2)
                self.assertEqual((self.controller.repick if role == 'host' else self.controller.recheck).call_count, 1)

    def test_a_host_s_deleted_game_leaves_the_room_and_comes_back_with_its_files(self):
        self.owner.mp_role = 'host'
        entry = self.copy('game')
        self.rows.append(entry)
        self.controller.picked, self.controller.repick.return_value = entry, 'same'
        self.looks(3)
        os.unlink(entry.executable)
        self.looks(2)
        self.controller.clear_pick.assert_not_called()          # a drive that blinks
        self.looks(4)
        self.controller.clear_pick.assert_called_once_with()
        self.assertEqual(events(self.owner, 'mp_picked'), [{'key': 'game', 'again': True, 'refused': True, 'gone': True}])
        self.model.game, self.controller.picked = None, None
        self.rows.clear()                                       # its row leaves the collection too
        self.looks(4)
        self.controller.pick.assert_not_called()
        self.rows.append(self.copy('game', 2))
        self.controller.pick.return_value = ''
        with patch.object(services, 'forced_standard', return_value=None):
            self.looks(4)
        self.controller.pick.assert_called_once_with(self.rows[0])
        self.assertEqual(events(self.owner, 'mp_picked')[1:], [{'key': 'game', 'again': True, 'refused': False, 'forced': None}])

    def test_a_pick_taken_back_is_made_again_once_it_can_be(self):
        """A conversion this window does not run (the command line) publishes its first report: no game for a moment."""
        self.owner.mp_role = 'host'
        self.rows.append(self.copy('game'))
        self.controller.picked, self.controller.repick.return_value = self.rows[0], 'same'
        self.looks(3)
        self.controller.repick.return_value = 'refused'
        self.copy('game', 2)
        self.looks(2)
        self.model.game, self.controller.picked = None, None
        self.controller.pick.return_value = 'the export carries no simulation identity'
        self.looks(5)
        self.assertEqual(self.controller.pick.call_count, 1, 'not asked again before its files change')
        self.controller.pick.return_value = ''
        self.copy('game', 3)
        with patch.object(services, 'forced_standard', return_value=None):
            self.looks(3)
        self.assertEqual(self.controller.pick.call_count, 2)
        self.looks(3)
        self.assertEqual(self.controller.pick.call_count, 2)

    def test_the_host_s_own_choice_ends_the_wait_for_the_game_that_left(self):
        self.owner.mp_role, self.owner.mp_lost = 'host', ('sms', self.ROM)
        other = self.copy('other')
        self.owner.mp_games, self.owner.mp_stale = [(other, None)], set()
        self.controller.pick.return_value = ''
        with patch.object(services, 'forced_standard', return_value=None):
            self.owner.op_mp_pick('other')
        self.assertIsNone(self.owner.mp_lost)

    def test_a_pick_the_room_has_not_echoed_yet_is_left_alone(self):
        self.owner.mp_role = 'host'
        self.rows.append(self.copy('game'))
        self.controller.picked = SimpleNamespace(key='b', system='sms', identity='d' * 64, executable='b.exe')     # B picked; the room still says A
        self.copy('game', 2)
        self.looks(6)
        self.controller.repick.assert_not_called()
        self.controller.clear_pick.assert_not_called()

    def test_the_other_copy_is_taken_only_once_the_picked_one_is_really_away(self):
        self.owner.mp_role = 'host'
        self.rows[:] = [self.copy('picked'), self.copy('other', 2)]
        self.controller.picked, self.controller.repick.return_value = self.rows[0], 'same'
        self.looks(3)
        self.controller.repick.reset_mock()
        os.unlink(self.rows[0].executable)
        self.looks(3)
        self.copy('picked')
        self.looks(3)
        self.assertNotIn('other', [call.args[0].key for call in self.controller.repick.call_args_list])
        os.unlink(self.rows[0].executable)
        self.looks(8)
        self.assertEqual(self.controller.repick.call_args.args[0].key, 'other')

    def test_another_room_hears_nothing_of_the_last_one_s_conversion(self):
        self.rows.append(self.copy('game'))
        self.owner.line = Mock(state_of=lambda key: 'running')
        self.looks(2)
        self.assertEqual(self.controller.say.call_count, 1)
        self.owner.publish_left = Mock()
        with patch.object(services, 'room_configs', return_value=(None, None, Mock(), Mock())):
            self.owner.mp_leave_room()
            self.owner.mp_conversion_ended('sms', self.ROM, 'success')
            self.owner.line = None
            self.owner.mp_role, self.owner.mp_log_dir = 'guest', lambda: self.folder
            self.owner.mp_start({})
        self.controller.say.reset_mock()
        self.owner.mp_controller = self.controller
        self.looks(8)
        self.controller.say.assert_not_called()

    def test_the_chat_tells_a_conversion_once_and_how_it_ended(self):
        from retrorecomp.netplay import control
        from retrorecomp.ui_bridge_room_games import CONVERTING, FAILED, READY, STILL_OTHER
        said = lambda: [call.args[0] for call in self.controller.say.call_args_list]
        self.rows.append(self.copy('game'))
        state = ['']
        self.owner.line = Mock(state_of=lambda key: state[0])
        self.controller.answers = [{'selection': 1, 'status': control.CHECK_OTHER}]
        self.looks(3)
        state[0] = 'waiting'
        self.looks(2)
        self.assertEqual(said(), [], 'nothing runs yet')
        state[0] = 'running'
        self.looks(3)
        self.assertEqual(said(), [CONVERTING])
        self.copy('game', 2)
        self.owner.mp_conversion_ended('sms', 'd' * 64, 'error')        # another game of the line
        self.owner.mp_conversion_ended('sms', self.ROM, 'success')
        state[0], self.controller.answers = '', [{'selection': 1, 'status': control.CHECK_SAME}]
        self.looks(5)
        self.assertEqual(said(), [CONVERTING, READY])
        state[0] = 'running'
        self.looks()
        self.owner.mp_conversion_ended('sms', self.ROM, 'error')
        state[0] = ''
        self.looks(2)
        self.assertEqual(said()[2:], [CONVERTING, FAILED])
        state[0] = 'running'
        self.looks()
        state[0] = ''                                           # stopped: nothing says how it ended
        self.looks(5)
        self.assertEqual(said()[4:], [CONVERTING, FAILED])
        state[0], self.controller.answers = 'running', [{'selection': 1, 'status': control.CHECK_OTHER}]
        self.looks()
        self.owner.mp_conversion_ended('sms', self.ROM, 'success')
        state[0] = ''
        self.looks(4)
        self.assertEqual(said()[6:], [CONVERTING, STILL_OTHER])
        self.model.phase, self.model.players[0]['in_match'], state[0] = 'playing', True, 'running'
        self.looks(2)
        self.assertEqual(len(said()), 8, 'not from a match')

    def test_a_host_alone_tells_nobody(self):
        self.owner.mp_role, self.controller.picked = 'host', None
        self.owner.line = Mock(state_of=lambda key: 'running')
        self.looks(3)
        self.controller.say.assert_not_called()
        self.model.players.append({'guest': 2, 'in_match': False})
        self.looks(3)
        self.assertEqual(self.controller.say.call_count, 1)

    def test_who_makes_the_two_copies_the_same_version(self):
        from retrorecomp.netplay import control, lobby_check
        from retrorecomp.ui_bridge_room_games import core_wanted, mend
        here, old, new = (1, 21, 0), (1, 20, 0), (1, 22, 0)
        def who(mine, theirs, status=control.CHECK_OTHER, reasons=lobby_check.R_ENGINE, differs=(), entry='row', machine='sms'):
            return mend({'entry': entry, 'status': status, 'reasons': reasons, 'version': mine, 'differs': differs}, {'machine': machine, 'converter': theirs}, here)
        self.assertEqual([who(old, here), who(here, old), who(old, new), who(here, here), who(old, old), who((0, 0, 0), here)],
                         ['me', 'host', 'update', 'me', 'me', 'me'])
        self.assertEqual([who(old, here, control.CHECK_SAME, 0), who(old, here, control.CHECK_MISSING, 0), who(old, here, entry=None), mend(None, None),
                          who(here, here, reasons=lobby_check.R_FIRMWARE), who(here, here, differs=[('sound', 'a', 'b')])], [''] * 6)
        self.assertEqual(who(here, here, differs=[('sms_core', None, 'functions')]), 'me')
        self.assertEqual(core_wanted({'differs': [('sms_core', None, 'functions')]}, {'machine': 'sms'}), 'functions')
        self.assertIsNone(core_wanted({'differs': [('standard', None, 'pal')]}, {'machine': 'sms'}))
