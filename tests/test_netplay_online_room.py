"""A room published on the online list (M2): the room's side, with the lead's conditions of 7 December 2026.

* the ping probe of a Public room: the echo is never larger than the probe, carries only the nonce and the tag, is sent only
  while the room is published Public and at most 20 a second, and a probe of another size or version is dropped;
* the max ping at entry: REJECT_PING carries the figure (lobby 7 extended), the guest hears it, and a member that was there
  before the max was set is not measured;
* members admitted to watch: the lobby never seats them and ignores their « Ready » until the host invites them;
* the pass of an online ask (review B4): it names the member by the asking account, a watch pass watches only, and once a
  watch ask was answered without the host's click, a member with no pass watches only too."""
import os
import random
import socket
import time
import unittest

from retrorecomp.netplay import control, handshake, lan_transport, lobby as lobbies, ping_probe
from tests.test_netplay_lobby import game
from tests.test_netplay_transport import SECRET, Clock, fake_host, joined_guest


class ProbeCodecTests(unittest.TestCase):
    def test_the_echo_is_smaller_than_the_probe_and_carries_only_the_nonce(self):
        nonce = bytes(range(8))
        probe = ping_probe.probe(nonce)
        echo = ping_probe.echo_of(probe)
        self.assertEqual((len(probe), len(echo)), (32, 13))
        self.assertLess(len(echo), len(probe), 'no amplification')
        self.assertEqual(echo, b'RRP' + bytes((1, 1)) + nonce)
        self.assertTrue(ping_probe.is_echo(echo, nonce))
        self.assertFalse(ping_probe.is_echo(echo, bytes(8)))

    def test_anything_but_a_version_1_probe_of_32_bytes_with_zero_padding_is_dropped(self):
        probe = ping_probe.probe(bytes(8))
        for bad in (probe + b'\x00', probe[:-1], b'RRP' + bytes((2, 0)) + probe[5:], b'RRP' + bytes((1, 1)) + probe[5:],
                    probe[:-1] + b'\x01', b'RRNG' + probe[4:], bytes(32)):
            self.assertIsNone(ping_probe.echo_of(bad), bad)
        generator = random.Random(3)
        for _ in range(2000):
            data = bytes(generator.randrange(256) for _ in range(generator.choice((0, 13, 31, 32, 33, 40))))
            echo = ping_probe.echo_of(data)
            self.assertTrue(echo is None or len(echo) < len(data))

    def test_the_room_answers_at_most_20_in_any_second_in_all(self):
        responder = ping_probe.Responder(0.0)
        probe = ping_probe.probe(bytes(8))
        times = [n / 1000 for n in range(10000)]                 # a probe every millisecond for ten seconds
        answered = [at for at in times if responder.answer(probe, at) is not None]
        for start in range(0, 9000, 50):
            window = [at for at in answered if start / 1000 <= at < start / 1000 + 1.0]
            self.assertLessEqual(len(window), ping_probe.MAX_PER_SECOND, start)
        self.assertGreaterEqual(len(answered), 140, 'a steady 15 a second')


class ProbeLoopbackTests(unittest.TestCase):
    def test_a_public_room_echoes_a_probe_on_its_own_port_and_only_while_published(self):
        host = lan_transport.RoomHost('127.0.0.1', 0, SECRET, tests=True)
        port = host.open()
        self.addCleanup(host.close)
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.addCleanup(sock.close)
        sock.bind(('127.0.0.1', 0))
        sock.settimeout(0.6)
        nonce = os.urandom(8)

        def ask():
            sock.sendto(ping_probe.probe(nonce), ('127.0.0.1', port))
            try:
                return sock.recvfrom(64)[0]
            except (socket.timeout, OSError):
                return None
        self.assertIsNone(ask(), 'not published Public: no answer')
        host.answer_probes(True)
        echo = ask()
        self.assertTrue(ping_probe.is_echo(echo, nonce), echo)
        host.answer_probes(False)
        self.assertIsNone(ask())


class MaxPingTests(unittest.TestCase):
    def test_reject_ping_carries_its_figure_and_older_rejects_are_unchanged(self):
        for message in (control.Reject(control.REJECT_PING, 250), control.Reject(control.REJECT_FULL)):
            kind, payload = control.encode(message)
            self.assertEqual(control.decode(kind, payload), message)
        self.assertEqual(len(control.encode(control.Reject(control.REJECT_KICKED))[1]), 1, 'the four first ones stay one byte')
        for payload in (bytes((control.REJECT_FULL, 1, 0)), bytes((control.REJECT_PING,)), bytes((control.REJECT_PING, 0xff, 0xff))):
            with self.assertRaises(control.FrameError):
                control.decode(control.REJECT, payload)
        self.assertEqual(lan_transport.RoomError(lan_transport.REJECTIONS[control.REJECT_PING], 250).code, 'too_far')

    def measured(self, host, peer, clock, rtts):
        """The host's own PINGs, each answered `rtt` ms later."""
        for rtt in rtts:
            clock.now += 2.0
            peer.last_heard = clock.now
            host._timers(clock.now)
            asked = int(clock.now * 1000) & 0xffffffff
            clock.now += rtt / 1000
            host._pong(peer, control.Pong(asked), clock.now)

    def test_a_member_above_the_max_ping_is_turned_away_with_the_figure(self):
        clock = Clock()
        host = fake_host(clock)
        host.set_max_ping(80)
        clock.now += 1.0
        far = joined_guest(host, '10.0.0.5', clock.now)
        near = joined_guest(host, '10.0.0.6', clock.now)
        self.measured(host, far, clock, (140, 150, 160))
        self.measured(host, near, clock, (20, 300, 30))       # one slow answer: the median decides
        self.assertTrue(far.closing)
        self.assertFalse(near.closing)
        events = [item[1] for item in host._outbox if item[0] == 'event' and item[1].get('event') == 'ping_refused']
        self.assertEqual([(e['ping'], e['max']) for e in events], [(150, 80)])

    def test_a_member_is_measured_once_and_only_if_it_joined_after_the_max_was_set(self):
        clock = Clock()
        host = fake_host(clock)
        before = joined_guest(host, '10.0.0.7', clock.now)
        clock.now += 1.0
        host.set_max_ping(80)
        self.measured(host, before, clock, (500, 500, 500))
        self.assertFalse(before.closing, 'already in the room when the max was set')
        clock.now += 1.0
        after = joined_guest(host, '10.0.0.8', clock.now)
        self.measured(host, after, clock, (10, 10, 10, 900, 900, 900))
        self.assertFalse(after.closing, 'measured at entry, once')
        host.set_max_ping(5)                                    # out of the list's bounds: no max
        self.assertIsNone(host.max_ping_ms)

    def test_only_the_answer_to_a_ping_of_ours_counts_and_once(self):
        """N11: the time in a PONG is the guest's word; a far player answered with a time it made up and read as near."""
        clock = Clock()
        host = fake_host(clock)
        host.set_max_ping(80)
        clock.now = 5.0
        peer = joined_guest(host, '10.0.0.5', clock.now)
        for _ in range(20):
            host._pong(peer, control.Pong(int(clock.now * 1000) - 1), clock.now)
        self.assertEqual(host._counters.total['pong_refused'], 20)
        self.assertFalse(getattr(peer, 'ping_done', False))
        clock.now = peer.last_heard = 7.0
        host._timers(clock.now)
        for _ in range(3):
            host._pong(peer, control.Pong(7000), 7.01)
        self.assertEqual((peer.ping_samples, host._counters.total['pong_refused']), ([10], 22))
        self.measured(host, peer, clock, (200, 210))
        self.assertTrue(peer.closing)

    def test_the_guest_hears_the_figure(self):
        guest = lan_transport.RoomGuest.__new__(lan_transport.RoomGuest)
        guest._gone, guest._match, guest._outbox = False, None, []
        guest._host_gone(lan_transport.REJECTIONS[control.REJECT_PING], figure=150)
        (event,) = [item[1] for item in guest._outbox]
        self.assertEqual((event['code'], event['ping']), ('too_far', 150))


class WatchOnlyTests(unittest.TestCase):
    def lobby(self):
        room = lobbies.HostLobby('Arthur', 4)
        for guest, name in ((1, 'Lucas'), (2, 'Zoé')):
            room.joined(guest, name, 0.0)
        room.select(game(seats_max=4), 0.0)
        for guest in (1, 2):
            room.on_message(guest, control.Answer(room.ident, control.CHECK_SAME, 0, (1, 7, 9)), 10.0)
        return room

    def roles(self, room):
        return {player.guest: player.role for player in room.roster().players if player.guest}

    def test_a_watch_only_member_is_never_seated_and_its_ready_does_nothing_until_invited(self):
        room = self.lobby()
        self.assertTrue(room.set_watch_only(2, True))
        self.assertEqual(self.roles(room)[2], control.ROLE_WATCHING)
        room.on_message(2, control.Ready(True), 20.0)
        plan = room.plan_launch(need_ready=False)
        self.assertEqual(plan.guests, (1,))
        self.assertIn((2, 'Zoé', 'watches only (the host can invite them to play)'), plan.left_out)
        room.begin(plan.guests, 1)
        room.finished(1, 'quit')
        self.assertEqual(self.roles(room)[2], control.ROLE_WATCHING, 'still watching after the match')
        room.set_watch_only(2, False)
        self.assertEqual(self.roles(room)[2], control.ROLE_NONE)
        self.assertEqual(room.plan_launch().guests, (1, 2))
        room.left(2)
        self.assertNotIn(2, room.watch_only)
        self.assertFalse(room.set_watch_only(9, True))


class PassTests(unittest.TestCase):
    """Review B4 (the lead's call, 7 Dec 2026): a member let in by an online ask is bound to that ask by a pass sealed with
    the key; the room names it by the asking account's pseudonym, and one let in to watch is seated only by the host's
    explicit invite, never by a name typed at join or by the host's next launch."""

    PASS = bytes(range(16))

    def test_a_hello_carries_the_pass_and_older_hellos_are_unchanged(self):
        for message in (control.Hello((1, 15, 0), 'Lucas'), control.Hello((1, 15, 0), 'Lucas', self.PASS)):
            kind, payload = control.encode(message)
            self.assertEqual(control.decode(kind, payload), message)
        self.assertEqual(len(control.encode(control.Hello((1, 15, 0), 'Lucas'))[1]), 7 + 5, 'no pass, no byte more')
        for size in (1, 15, 17):
            with self.assertRaises(ValueError):
                control.encode(control.Hello((1, 15, 0), 'Lucas', bytes(size)))
        kind, payload = control.encode(control.Hello((1, 15, 0), 'Lucas', self.PASS))
        with self.assertRaises(control.FrameError):
            control.decode(kind, payload[:-1])

    def test_the_sealed_payload_carries_the_key_and_the_pass(self):
        from retrorecomp.netplay import internet_key, online_list
        key = internet_key.format_key(24611, bytes(16), ipv4='81.2.69.160', ipv6='2001:db8::1')
        payload = internet_key.online_payload(key, self.PASS)
        self.assertLessEqual(len(payload), online_list.SEALED_BYTES[1] - 48, 'fits the sealed answer (contract §4)')
        self.assertEqual(internet_key.online_from_payload(payload), (internet_key.parse_key(key), self.PASS))
        for bad in (b'', payload[:16], payload[:-1]):
            with self.assertRaises(Exception):
                internet_key.online_from_payload(bad)

    def hello(self, host, peer, name, passcode=b''):
        host._message(peer, control.Hello((1, 15, 0), name, passcode), 1.0)
        return peer.name

    def ready_room(self, host, *peers):
        host.lobby.select(game(seats_max=4), 1.0)
        for peer in peers:
            host.lobby.on_message(peer.guest_id, control.Answer(host.lobby.ident, control.CHECK_SAME, 0, (1, 15, 0)), 2.0)
            host.lobby.on_message(peer.guest_id, control.Ready(True), 3.0)

    def test_a_watch_admitted_guest_who_claims_another_name_and_then_a_seat_is_refused(self):
        clock = Clock()
        host = fake_host(clock)
        self.assertTrue(host.admit(self.PASS, 'Lucas', 'watch', 'ab' * 8, auto=True))
        friend = joined_guest(host, '10.0.0.5', clock.now)
        watcher = joined_guest(host, '10.0.0.6', clock.now)
        self.assertEqual(self.hello(host, watcher, 'Arthur', self.PASS), 'Lucas', "the account's pseudonym, not the typed name")
        self.assertIn(watcher.guest_id, host.lobby.watch_only)
        events = [item[1] for item in host._outbox if item[0] == 'event' and item[1].get('event') == 'listed']
        self.assertEqual(events, [{'event': 'listed', 'guest': watcher.guest_id, 'tag': 'ab' * 8, 'watch': True}])
        # the room's key was handed out without the host's click: a member with no pass watches only too
        self.hello(host, friend, 'Zoé')
        self.assertIn(friend.guest_id, host.lobby.watch_only)
        self.ready_room(host, friend, watcher)
        plan = host.lobby.plan_launch(need_ready=True)
        self.assertEqual(getattr(plan, 'guests', ()), (), 'Ready and the next launch seat nobody')
        host.lobby_watch_only(friend.guest_id, False)       # the host's explicit invite
        self.assertEqual(host.lobby.plan_launch().guests, (friend.guest_id,))

    def test_a_pass_is_used_once_and_a_play_pass_plays_under_the_pseudonym(self):
        clock = Clock()
        host = fake_host(clock)
        host.admit(self.PASS, 'Lucas', 'play', 'cd' * 8)
        first = joined_guest(host, '10.0.0.5', clock.now)
        again = joined_guest(host, '10.0.0.6', clock.now)
        self.assertEqual(self.hello(host, first, 'Mallory', self.PASS), 'Lucas')
        self.assertNotIn(first.guest_id, host.lobby.watch_only)
        self.assertEqual(self.hello(host, again, 'Lucas', self.PASS), 'Lucas (2)', 'the pass is spent: its own name, made unique')
        self.assertFalse(host.guarded, "no answer without the host's click: a member with no pass is a member")
        self.assertNotIn(again.guest_id, host.lobby.watch_only)

    def test_a_pass_expires_and_the_kept_passes_are_bounded(self):
        from retrorecomp.netplay import lan_online
        clock = Clock()
        host = fake_host(clock)
        host.admit(self.PASS, 'Lucas', 'watch', 'ab' * 8)
        clock.now += lan_online.PASS_LIFE + 1
        late = joined_guest(host, '10.0.0.5', clock.now)
        self.assertEqual(self.hello(host, late, 'Zoé', self.PASS), 'Zoé')
        for number in range(lan_online.PASSES_KEPT + 10):
            host.admit(number.to_bytes(16, 'big'), 'X', 'play', '')
        self.assertLessEqual(len(host._passes), lan_online.PASSES_KEPT)
        self.assertFalse(host.admit(bytes(15), 'X', 'play', ''))
        self.assertFalse(host.admit(self.PASS, 'X', 'seat', ''))

    def rejected(self, peer):
        """The reason of the REJECT the host sent that peer, or None (message 2 of the handshake, 48 bytes, came before it)."""
        reader = control.FrameReader(handshake.tcp_keys(peer.session.key)[1], control.FROM_HOST)
        messages = reader.feed(bytes(peer.sock.sent)[48:])
        return next((message.reason for message in messages if isinstance(message, control.Reject)), None)

    def test_a_kicked_member_does_not_come_back_while_the_room_is_open(self):
        """N7: the key cannot change while the room lives, so the address is refused until it closes, and told why."""
        clock = Clock()
        host = fake_host(clock)
        troll, friend = joined_guest(host, '10.0.0.5', clock.now), joined_guest(host, '10.0.0.6', clock.now)
        self.assertTrue(host.kick(troll.guest_id))
        host._close(troll, 'turned away', quiet=True)
        clock.now = 4000.0                              # far past every other refusal
        again = joined_guest(host, '10.0.0.5', clock.now)
        self.assertIsNone(again.guest_id)
        self.assertEqual(self.rejected(again), control.REJECT_KICKED)
        self.assertIsNotNone(friend.guest_id)
        self.assertIsNotNone(joined_guest(host, '10.0.0.7', clock.now).guest_id)
        self.assertIsNotNone(joined_guest(fake_host(clock), '10.0.0.5', clock.now).guest_id, 'another room is another room')

    def test_a_blocked_account_leaves_the_room_and_its_passes_go(self):
        clock = Clock()
        host = fake_host(clock)
        tag = 'ab' * 8
        host.admit(self.PASS, 'Lucas', 'watch', tag)
        host.admit(bytes(16), 'Lucas', 'play', tag)
        host.admit(b'z' * 16, 'Zoé', 'play', 'cd' * 8)
        lucas = joined_guest(host, '10.0.0.5', clock.now)
        self.hello(host, lucas, 'Lucas', self.PASS)
        host.block(tag)
        self.assertTrue(lucas.closing)
        self.assertEqual([entry[0] for entry in host._passes.values()], ['Zoé'])
        self.assertIsNone(joined_guest(host, '10.0.0.5', clock.now).guest_id)
        # blocked after it left: the address it had is refused all the same
        host.admit(self.PASS, 'Zoé', 'play', 'cd' * 8)
        zoe = joined_guest(host, '10.0.0.8', clock.now)
        self.hello(host, zoe, 'Zoé', self.PASS)
        host._close(zoe, 'left the room')
        host.block('cd' * 8)
        self.assertIsNone(joined_guest(host, '10.0.0.8', clock.now).guest_id)

    def test_the_controller_invites_through_the_worker(self):
        from types import SimpleNamespace
        from retrorecomp.netplay import lobby_client
        calls = []
        worker = SimpleNamespace(call=lambda name, **fields: calls.append((name, fields)))
        lobby_client.LobbyController.invite_to_play(SimpleNamespace(worker=worker), 3)
        self.assertEqual(calls, [('lobby_watch_only', {'guest': 3, 'on': False})])
        lobby_client.LobbyController.block(SimpleNamespace(worker=worker), 'ab' * 8)
        lobby_client.LobbyController.kick(SimpleNamespace(worker=worker), 3)
        self.assertEqual(calls[1:], [('online_block', {'tag': 'ab' * 8}), ('kick', {'guest': 3})])
        model = lobby_client.LobbyModel()
        model.apply({'event': 'listed', 'guest': 3, 'tag': 'ab' * 8, 'watch': True})
        model.apply({'event': 'listed', 'guest': True, 'tag': 'cd' * 8})
        self.assertEqual(model.listed, {3: 'ab' * 8})

    def test_the_worker_carries_the_pass_both_ways(self):
        """F3: the host's online_admit call reaches the room; a guest's room config carries its pass into RoomGuest."""
        from types import SimpleNamespace
        from unittest.mock import patch
        from retrorecomp.netplay import room_worker
        admitted = []
        worker = room_worker.RoomWorker.__new__(room_worker.RoomWorker)
        worker.role, worker.match = 'host', None
        worker.room = SimpleNamespace(admit=lambda *args: admitted.append(args))
        worker.call({'call': 'online_admit', 'pass': self.PASS.hex(), 'pseudonym': 'Lucas', 'role': 'watch', 'tag': 'ab' * 8,
                     'auto': True})
        worker.call({'call': 'online_admit', 'pass': 'zz', 'pseudonym': 'X', 'role': 'play'})
        self.assertEqual(admitted, [(self.PASS, 'Lucas', 'watch', 'ab' * 8, True)])
        made = []

        class Guest:
            def __init__(self, invited, name, **keywords):
                made.append(keywords.get('passcode'))

            def connect(self):
                pass
        from retrorecomp.netplay import internet_key
        key = internet_key.format_key(24611, bytes(16), ipv4='81.2.69.160')
        for room, expected in (({'pass': self.PASS.hex()}, self.PASS), ({}, b''), ({'pass': 'short'}, b'')):
            guest = room_worker.RoomWorker.__new__(room_worker.RoomWorker)
            guest.role, guest.tests, guest.emit = 'guest', False, lambda event: None
            guest.room_config = dict(role='guest', invitation=key, name='Mallory', version=[1, 15, 0], **room)
            with patch.object(room_worker, 'RoomGuest', Guest):
                self.assertTrue(guest.open_room())
            self.assertEqual(made[-1], expected)


    def test_let_in_during_a_match_is_the_hosts_invite(self):
        room = lobbies.HostLobby('Arthur', 4)
        room.joined(1, 'Lucas', 0.0, watch_only=True)
        self.assertEqual({p.guest: p.role for p in room.roster().players if p.guest}, {1: control.ROLE_WATCHING})
        room.letting_in(1)
        self.assertNotIn(1, room.watch_only)


if __name__ == '__main__':
    unittest.main()
