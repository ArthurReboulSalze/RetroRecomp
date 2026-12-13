"""Multiplayer as the Rust window's bridge serves it: what a PC says to the PCs nearby, when a room may be published and what
the online list shows of it, and the answers to a call. No network: the transport, the site and the rooms are stand-ins."""
from __future__ import annotations

import threading
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, patch

from retrorecomp import multiplayer_services as services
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
        self.assertEqual(reason(public=True, reach='ipv6'), 'mp_publish_need_ipv4')
        self.assertIsNone(reason(reach='ipv6'), 'On request still works over IPv6')

    def test_a_local_room_or_an_unticked_card_shows_nothing_in_the_list(self):
        self.assertIsNone(services.publish_fields(room(), {'on': True, 'public': False}))
        self.assertIsNone(services.publish_fields(room(internet=True), {'on': False}))
        self.assertIsNone(services.publish_fields(room(internet=True), None))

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

    def test_a_room_on_another_network_is_never_sent(self):
        owner = self.host()
        owner.nearby_visible.call_address.return_value = '10.0.0.2'
        self.assertFalse(owner.nearby_give(Call(nearby.JOIN), room()))
        owner.nearby_visible.accept.assert_not_called()
        owner.nearby_visible.call_address.return_value = '192.168.1.2'
        owner.nearby_give(Call(nearby.JOIN), room())
        owner.nearby_visible.accept.assert_called_once()

    def test_an_address_typed_by_hand_must_be_on_a_private_network(self):
        owner = self.host()
        self.assertIn('error', owner.op_nearby_add('example.com'))
        self.assertIn('error', owner.op_nearby_add('8.8.8.8'))
        self.assertEqual(owner.op_nearby_add(' 192.168.1.9 '), {'friends': ['192.168.1.9']})


if __name__ == '__main__':
    unittest.main()
