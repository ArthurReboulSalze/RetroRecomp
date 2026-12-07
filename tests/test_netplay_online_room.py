"""A room published on the online list (M2): the room's side, with the lead's conditions of 7 December 2026.

* the ping probe of a Public room: the echo is never larger than the probe, carries only the nonce and the tag, is sent only
  while the room is published Public and at most 20 a second, and a probe of another size or version is dropped;
* the max ping at entry: REJECT_PING carries the figure (lobby 7 extended), the guest hears it, and a member that was there
  before the max was set is not measured;
* members admitted to watch: the lobby never seats them and ignores their « Ready » until the host invites them."""
import os
import random
import socket
import time
import unittest

from retrorecomp.netplay import control, lan_transport, lobby as lobbies, ping_probe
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
        for rtt in rtts:
            clock.now += 2.0
            host._pong(peer, control.Pong((int(clock.now * 1000) - rtt) & 0xffffffff), clock.now)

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


if __name__ == '__main__':
    unittest.main()
