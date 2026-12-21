"""The multiplayer lobby through real sockets on 127.0.0.1 and through real worker processes (127.0.0.1 only, a port the system
chooses, never anything else).

Two layers. The first runs a `RoomHost` and three `RoomGuest` in this process, with no game: the roster, the chat (stamped by
the host, limited by the host whatever a guest does), the check (the test plays the converter and answers each pick), the ready
flags, a pick that changes, a launch that takes only the guests who have the game and a match end that brings everybody back, and
a guest that sends what only a host may send. The second starts three worker processes (`RetroRecomp.py _netplay-worker`) with
three fake games in three scratch libraries (`tools/hostkit_session/fake.c` is the only executable, copied once per game: no ROM):
chat, the check, a launch that leaves the player without the game in the lobby (he chats during the match), the match end back to
the lobby, a switch of game that takes another player, a reconverted game that is checked again, and the identical frames of every
match. Nothing is timed (waits are bounds); skipped, with the reason, without a C toolchain or where loopback is refused.
No firewall or system setting is touched; the converter's real library is never read."""
from dataclasses import replace
import hashlib
import importlib.util
import json
from pathlib import Path
import shutil
import struct
import socket
import tempfile
import threading
import time
import unittest

from unittest import mock

from retrorecomp.library import entry_lock
from retrorecomp.netplay import WorkerProcess, control, invitation, limits, lobby_check, lobby_client
from retrorecomp.netplay.lan_transport import RoomError, RoomGuest, RoomHost
from tests.test_netplay_lobby import ENGINE, Scratch, game, report

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('netplay_lockstep_selftest', ROOT / 'tools' / 'netplay_lockstep_selftest.py')
selftest = importlib.util.module_from_spec(spec)
spec.loader.exec_module(selftest)

FRAMES, DELAY = 120, 4
FAKE_BUILD = ROOT / '.build/netplay-lobby-loopback-fake'


def fake_game() -> Path:
    """The fake game, built in this module's own folder (not hostkit-session-selftest's, whose executable that self-test runs
    from its folder: a relink there while it starts it was « Text file busy »), under a lock: tools/run_tests.py runs this
    module's long tests side by side, each in its own process. Every test copies the executable into its own library."""
    with entry_lock(FAKE_BUILD, timeout=600):
        return selftest.fake.build(FAKE_BUILD)


def loopback_refused() -> str | None:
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


OPEN_TRIES, OPEN_PAUSE = 6, 2.0


def bind_refused_now(reason: str) -> bool:
    """Whether a room could not open for the one reason that is the system's and not the room's: the system refusing every
    exclusive bind of a loopback port for a moment (WSAEACCES, which was seen for about ten seconds on a PC where every test
    process in the middle of opening a room failed together, and where a plain bind and a later run were fine)."""
    return 'could not open a port' in reason


def open_room(test: unittest.TestCase, host: RoomHost) -> None:
    """Opens `host`, again a few times when the system refuses the bind (see `bind_refused_now`), and skips, with the reason, if it
    still does: a test of the lobby is not a test of what the system lets a program bind."""
    for attempt in range(OPEN_TRIES):
        try:
            host.open()
            return
        except RoomError as error:
            if not bind_refused_now(error.reason):
                raise
            if attempt + 1 < OPEN_TRIES:
                threading.Event().wait(OPEN_PAUSE)
            else:
                test.skipTest(f'the system refuses to bind a loopback port: {error.reason}')


class Collector:
    """The events of one room end, in order, and a way to sleep until something has happened (no polling)."""

    def __init__(self):
        self.events: list[dict] = []
        self.launches: list = []
        self.cond = threading.Condition()

    def on_event(self, event: dict) -> None:
        with self.cond:
            self.events.append(event)
            self.cond.notify_all()

    def on_launch(self, launch) -> None:
        with self.cond:
            self.launches.append(launch)
            self.cond.notify_all()

    def wait(self, predicate, timeout: float = 20.0) -> bool:
        with self.cond:
            return self.cond.wait_for(lambda: predicate(self), timeout)

    def named(self, name: str) -> list[dict]:
        with self.cond:
            return [event for event in self.events if event['event'] == name]

    def last_roster(self) -> dict | None:
        found = self.named('lobby_roster')
        return found[-1] if found else None


def names_of(roster: dict | None) -> list[str]:
    return [player['name'] for player in roster['players']] if roster else []


class RoomLobbyTests(unittest.TestCase):
    """A host and three guests in this process: the lobby over the real control stream, with no game."""

    def setUp(self):
        reason = loopback_refused()
        if reason:
            self.skipTest(reason)
        self.host_events = Collector()
        self.host = RoomHost('127.0.0.1', 0, capacity=4, name='Arthur', tests=True, on_event=self.host_events.on_event)
        self.addCleanup(self.host.close)
        open_room(self, self.host)
        self.text = self.host.invitation()
        self.guests: dict[str, tuple] = {}

    def join(self, name: str, **settings) -> tuple:
        collector = Collector()
        guest = RoomGuest(invitation.parse(self.text, tests=True), name, tests=True, on_event=collector.on_event,
                          on_launch=collector.on_launch, **settings)
        guest.connect(timeout=5.0)
        self.addCleanup(guest.close)
        self.guests[name] = (guest, collector)
        return guest, collector

    def everyone_sees(self, names: list[str]) -> None:
        self.assertTrue(self.host_events.wait(lambda c: names_of(c.last_roster()) == names), names_of(self.host_events.last_roster()))
        for name, (_guest, collector) in self.guests.items():
            if name in names:
                self.assertTrue(collector.wait(lambda c: names_of(c.last_roster()) == names), (name, names_of(collector.last_roster())))

    def test_the_lobby_over_the_real_control_stream(self):
        nadia, nadia_events = self.join('Nadia')
        karl, karl_events = self.join('Karl')
        self.everyone_sees(['Arthur', 'Nadia', 'Karl'])
        self.assertEqual(nadia_events.last_roster()['me'], 1)
        self.assertEqual((karl_events.last_roster()['me'], self.host_events.last_roster()['phase']), (2, 'lobby'))

        # chat: cleaned, stamped with the sender's name by the host, delivered to everybody, the sender included
        first_line_at = time.monotonic()
        nadia.lobby_say('  hello ​  all ')
        self.host.lobby_say('Bonjour Hélène')
        for collector in (self.host_events, nadia_events, karl_events):
            self.assertTrue(collector.wait(lambda c: len(c.named('lobby_chat')) == 2), collector.events)
            lines = {event['sender']: event for event in collector.named('lobby_chat')}       # the two lines may arrive in either order
            self.assertEqual((lines[1]['name'], lines[1]['text']), ('Nadia', 'hello all'))
            self.assertEqual((lines[0]['name'], lines[0]['text'], lines[0]['ascii']), ('Arthur', 'Bonjour Hélène', 'Bonjour Helene'))

        # the host's limit holds whatever a guest does: eight lines sent at once past the guest's own rule, and Nadia (who already said
        # one) has five lines in all, however many she sends
        with nadia._lock:
            for number in range(8):
                nadia._stream.send(control.Say(f'spam {number}'))
        self.assertTrue(nadia_events.wait(lambda c: any(event['code'] == 'chat_too_fast' for event in c.named('lobby_notice'))), nadia_events.events)
        # (the host's rule is five lines in any five seconds: Nadia's first line counts unless five seconds went by before the burst, which
        # a loaded PC may take; the burst itself is sent in one go, so it is never more than five either way)
        burst_at = time.monotonic()
        for collector in (self.host_events, karl_events):
            self.assertTrue(collector.wait(lambda c: len([e for e in c.named('lobby_chat') if e['name'] == 'Nadia']) >= 5), collector.events)
            delivered = len([e for e in collector.named('lobby_chat') if e['name'] == 'Nadia'])
            self.assertTrue(delivered == 5 or (delivered == 6 and burst_at - first_line_at > 4.0), (delivered, burst_at - first_line_at))

        # the pick: each guest is asked, the test plays the converter and answers
        first = game(title='Fake One')
        self.assertIsNone(self.host.lobby_select(first))
        for collector in (nadia_events, karl_events):
            self.assertTrue(collector.wait(lambda c: bool(c.named('lobby_check_request'))))
            self.assertEqual(collector.named('lobby_check_request')[-1]['game']['title'], 'Fake One')
        number = nadia_events.named('lobby_check_request')[-1]['selection']
        nadia.lobby_answer(number, control.CHECK_SAME, 0, (1, 7, 9))
        karl.lobby_answer(number, control.CHECK_MISSING)
        self.assertTrue(self.host_events.wait(lambda c: len(c.named('lobby_check')) == 2))
        self.assertEqual([(e['name'], e['status']) for e in self.host_events.named('lobby_check')], [('Nadia', 'same'), ('Karl', 'missing')])
        self.assertIn('not found (needs Fake One', self.host_events.named('lobby_check')[1]['text'])
        self.assertTrue(self.host_events.wait(lambda c: [p['check'] for p in c.last_roster()['players']] == ['same', 'same', 'missing']))

        # an answer to an old pick, and a guest that floods ready flags: ignored, bounded, nobody is cut off
        with karl._lock:
            karl._stream.send(control.Answer(number + 100, control.CHECK_SAME, 0, (1, 7, 9)))
        before = len(karl_events.named('lobby_roster'))
        with nadia._lock:
            for step in range(30):
                nadia._stream.send(control.Ready(step % 2 == 0))
        self.assertTrue(karl_events.wait(lambda c: len(c.named('lobby_roster')) > before))
        self.assertLessEqual(len(karl_events.named('lobby_roster')) - before, 6)
        self.assertEqual(names_of(self.host_events.last_roster()), ['Arthur', 'Nadia', 'Karl'])
        # The first roster may leave the host before it has read the whole flood. Nadia's own answer, sent after it on the same stream,
        # is handled after it: when the host reports it (a third check), every flag change of the flood has been taken or ignored.
        nadia.lobby_answer(number, control.CHECK_SAME, 0, (1, 7, 9))
        self.assertTrue(self.host_events.wait(lambda c: len(c.named('lobby_check')) == 3), self.host_events.events)
        self.assertGreaterEqual(self.host.lobby.ignored, 2)

        # another pick: everyone is asked again and the flags are clear
        second = game(title='Fake Two', machine='md')
        self.assertIsNone(self.host.lobby_select(second))
        self.assertTrue(nadia_events.wait(lambda c: len(c.named('lobby_check_request')) == 2))
        self.assertTrue(karl_events.wait(lambda c: len(c.named('lobby_check_request')) == 2))
        self.assertTrue(self.host_events.wait(lambda c: [p['check'] for p in c.last_roster()['players']] == ['same', 'asking', 'asking']))
        self.assertFalse(any(player['ready'] for player in self.host_events.last_roster()['players'][1:]))
        number = nadia_events.named('lobby_check_request')[-1]['selection']
        self.assertEqual(number, 2)
        nadia.lobby_answer(number, control.CHECK_SAME, 0, (1, 7, 9))
        karl.lobby_answer(number, control.CHECK_OTHER, lobby_check.R_CONVERTER, (1, 7, 3))
        self.assertTrue(self.host_events.wait(lambda c: [p['check'] for p in c.last_roster()['players']] == ['same', 'same', 'other']))
        self.assertTrue(self.host_events.wait(lambda c: c.named('lobby_check')[-1]['text'] == 'same game, other version (reconvert: converter version)'))

        # the launch takes the player who has the game; the other one stays in the lobby, and is told the match is over
        info = self.host.lobby_launch(delay=2)
        self.assertEqual((info.seats, info.names), (2, ('Arthur', 'Nadia')))
        self.assertTrue(nadia_events.wait(lambda c: bool(c.launches)))
        self.assertEqual((nadia_events.launches[0].machine, nadia_events.launches[0].stamp, nadia_events.launches[0].seat),
                         ('md', second.digest(), 1))
        nadia.launched(nadia_events.launches[0].match_id, control.LAUNCHED_READY)
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('all_launched'))))
        self.assertEqual(karl_events.launches, [])
        self.assertTrue(self.host_events.wait(lambda c: [p['in_match'] for p in c.last_roster()['players']] == [True, True, False]))
        self.assertEqual(self.host_events.last_roster()['phase'], 'playing')
        karl.lobby_say('still here')                                                  # chat goes on during a match, from the lobby
        self.assertTrue(nadia_events.wait(lambda c: any(e['text'] == 'still here' for e in c.named('lobby_chat'))))
        self.assertTrue(karl_events.wait(lambda c: any(e['text'] == 'still here' for e in c.named('lobby_chat'))))
        self.assertEqual(self.host.lobby_launch().reason, 'a match is already starting or running')      # a second launch is refused
        self.host.end_match('desync')
        for collector in (self.host_events, nadia_events, karl_events):
            self.assertTrue(collector.wait(lambda c: bool(c.named('lobby_back'))), collector.events)
            self.assertEqual(collector.named('lobby_back')[0]['reason'], 'desync')
        self.assertTrue(self.host_events.wait(lambda c: c.last_roster()['phase'] == 'lobby' and not any(p['in_match'] for p in c.last_roster()['players'])))

        # a guest that sends what only a host may send is cut off, and the room goes on
        mallory, mallory_events = self.join('Mallory')
        self.everyone_sees(['Arthur', 'Nadia', 'Karl', 'Mallory'])
        with mallory._lock:
            mallory._stream.send(control.Roster(1, 0, 0, 0, (control.Player(0, 'Arthur'),)))
        self.assertTrue(self.host_events.wait(lambda c: any(e['name'] == 'Mallory' for e in c.named('left'))))
        self.everyone_sees(['Arthur', 'Nadia', 'Karl'])

    def test_a_launch_with_nobody_who_has_the_game_is_refused_and_a_full_room_is_a_full_room(self):
        nadia, nadia_events = self.join('Nadia')
        self.everyone_sees(['Arthur', 'Nadia'])
        self.assertEqual(self.host.lobby_launch().reason, 'no game is chosen')
        self.host.lobby_select(game())
        self.assertEqual(self.host.lobby_launch().reason, 'nobody has the game')
        self.assertTrue(nadia_events.wait(lambda c: bool(c.named('lobby_check_request'))))
        nadia.lobby_answer(nadia_events.named('lobby_check_request')[-1]['selection'], control.CHECK_FAILED)
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('lobby_check'))))
        self.assertEqual(self.host_events.named('lobby_check')[0]['status'], 'failed')
        self.assertEqual(self.host.lobby_launch().reason, 'nobody has the game')
        self.assertEqual(self.host.lobby_move(1, 1), None)
        self.assertEqual(self.host.lobby_move(1, 3).reason, 'a seat the room does not have')
        # lobby 7: a room of four takes three players and MAX_WATCHERS more. Every one of them comes from 127.0.0.1 here, so the
        # joins-per-address limit (a real guest has its own address) is lifted for this test only.
        with mock.patch.object(limits, 'JOINS_PER_MINUTE', 100):
            self.join('Karl')
            self.join('Hélène')
            for number in range(control.MAX_WATCHERS):
                self.join(f'Watcher {number}')
            with self.assertRaises(RoomError) as full:
                RoomGuest(invitation.parse(self.text, tests=True), 'Late', tests=True).connect(timeout=5.0)
        self.assertIn('full', full.exception.reason)

    def test_the_hosts_save_goes_whole_before_the_launch_and_a_guest_plays_on_it(self):
        """The host's save (lobby version 4): announced, sent in chunks before the LAUNCH, checked whole by the guest, handed
        with the launch; a save of 300 KB is not cut off by the control frame rate."""
        nadia, nadia_events = self.join('Nadia')
        self.everyone_sees(['Arthur', 'Nadia'])
        pick = game(title='Fake Save')
        self.host.lobby_select(pick)
        self.assertTrue(nadia_events.wait(lambda c: bool(c.named('lobby_check_request'))))
        nadia.lobby_answer(nadia_events.named('lobby_check_request')[-1]['selection'], control.CHECK_SAME, 0, (1, 7, 9))
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('lobby_check'))))
        save = bytes((index * 37 + 11) & 0xff for index in range(300_000))
        info = self.host.lobby_launch(delay=2, save=save)
        self.assertEqual(info.seats, 2)
        self.assertTrue(nadia_events.wait(lambda c: bool(c.launches)), nadia_events.events)
        match_id = nadia_events.launches[0].match_id
        self.assertEqual(nadia.take_save(match_id), save)
        self.assertIsNone(nadia.take_save(match_id))                                  # given once
        self.assertEqual(nadia_events.named('host_gone'), [])
        nadia.launched(match_id, control.LAUNCHED_READY)
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('all_launched'))))
        self.host.end_match('ended')
        self.assertTrue(nadia_events.wait(lambda c: bool(c.named('lobby_back'))))

    def test_a_guest_that_was_not_asked_is_refused_a_launch_of_another_game(self):
        """A host that launches a game other than the pick it made gets a refusal from the guest, not a match."""
        nadia, nadia_events = self.join('Nadia')
        self.everyone_sees(['Arthur', 'Nadia'])
        self.host.lobby_select(game(title='Fake One'))
        self.assertTrue(nadia_events.wait(lambda c: bool(c.named('lobby_check_request'))))
        nadia.lobby_answer(1, control.CHECK_SAME, 0, (1, 7, 9))
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('lobby_check'))))
        info = self.host.launch(machine='nes', stamp=bytes(32), rom_sha=bytes(32), guests=[1])          # not the pick's identity
        self.assertEqual(info.seats, 2)
        self.assertTrue(nadia_events.wait(lambda c: bool(c.named('launch_refused'))))
        self.assertEqual(nadia_events.launches, [])
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('launch_failed'))))
        self.assertIn('another version', self.host_events.named('launch_failed')[0]['detail'])
        self.assertTrue(nadia_events.wait(lambda c: bool(c.named('lobby_back'))))
        self.assertEqual(nadia_events.named('lobby_back')[0]['reason'], 'launch_failed')


    def test_a_member_who_arrives_during_a_match_is_let_in_with_the_state_or_watches(self):
        """Lobby 7: a member arriving while a match runs waits; the host lets it in under a vacant seat or a spectator's id;
        the save, LAUNCH_LATE and the image come whole and checked; its datagrams are proven under that id. A wrong image is
        refused by the guest and never fails the match."""
        from unittest import mock
        from retrorecomp.netplay import late_join
        patcher = mock.patch.object(late_join, 'PROVEN_MACHINES', frozenset({'nes'}))     # the guests' own list: this test's machine
        patcher.start()
        self.addCleanup(patcher.stop)
        from retrorecomp.netplay import input_records as wire, session_pipe as pipe
        token = 0x5eed_0000_1234_abcd

        def image(frame, token_in=token):
            body = bytes(range(256)) * 8
            return (pipe.STATE_MAGIC + struct.pack('<HHIIIQIB', pipe.ABI, pipe.STATE_HEADER + 4, frame, 4096, len(body), token_in,
                                                   0, 4) + b'FAKE' + body)

        pick = game(title='Fake Late')
        nadia, nadia_events = self.join('Nadia')
        self.everyone_sees(['Arthur', 'Nadia'])
        self.host.lobby_select(pick)
        self.answer_same(nadia, nadia_events)
        info = self.host.launch(machine=pick.machine, stamp=pick.digest(), rom_sha=pick.rom, delay=2, guests=[1], vacant=1)
        self.assertEqual((info.seats, info.names[2]), (3, 'Player 3'))
        self.assertTrue(nadia_events.wait(lambda c: bool(c.launches)))
        nadia.launched(info.match_id, control.LAUNCHED_READY)
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('all_launched'))))
        heard, arrived = [], threading.Condition()

        def sink(seat, packet):
            with arrived:
                heard.append((seat, packet))
                arrived.notify_all()

        def heard_from(seat):
            with arrived:
                return arrived.wait_for(lambda: any(item[0] == seat for item in heard), 10.0)
        self.host.link().open(sink)

        karl, karl_events = self.join('Karl')                       # arrives while the match runs: no REJECT_BUSY
        self.answer_same(karl, karl_events)
        self.assertTrue(self.host_events.wait(lambda c: any(
            player['name'] == 'Karl' and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
        karl_id = karl.guest_id
        self.assertEqual(self.host.let_in(1, control.LaunchLate(
            control.Launch(info.match_id, 2, 3, 2, 60, 3, pick.machine, pick.digest(), pick.rom, info.names, '', 0, 0), 120, token,
            False, (0, 0, (0, 0, 0))), image(120)).reason, 'that member is not waiting or watching')        # Nadia plays
        late = control.LaunchLate(control.Launch(info.match_id, 2, 3, 2, 60, 3, pick.machine, pick.digest(), pick.rom, info.names,
                                                 '', 0, 0), 120, token, False, (0, 0, (0, 0, 0)))
        self.assertIsNone(self.host.let_in(karl_id, late, image(120)))
        self.assertTrue(karl_events.wait(lambda c: bool(c.launches)), karl_events.events)
        self.assertEqual(karl_events.launches[0], late)
        self.assertEqual(karl.take_state(info.match_id), image(120))
        self.assertIsNone(karl.take_state(info.match_id))                                     # given once
        karl.launched(info.match_id, control.LAUNCHED_READY)
        karl.link().send(0, wire.encode_ping(2, 77))                # its datagrams are proven as seat 2 (seat 3 on screen)
        self.assertTrue(heard_from(2), heard)
        self.assertEqual(wire.decode(next(packet for seat, packet in heard if seat == 2), 3).time, 77)
        self.host.late_settled(karl_id, 'joined')
        self.assertTrue(self.host_events.wait(lambda c: any(
            player['name'] == 'Karl' and player['in_match'] for player in (c.last_roster() or {}).get('players', []))))

        helene, helene_events = self.join('Hélène')                 # a spectator: the first id above the seats
        self.answer_same(helene, helene_events)
        self.assertTrue(self.host_events.wait(lambda c: any(
            player['name'] == 'Hélène' and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
        watch = control.LaunchLate(replace(late.launch, seat=3), 130, token + 1, True, (0, 0, (0, 0, 0)))
        self.assertIsNone(self.host.let_in(helene.guest_id, watch, image(130, token + 1)))
        self.assertTrue(helene_events.wait(lambda c: bool(c.launches)))
        helene.launched(info.match_id, control.LAUNCHED_READY)
        helene.link().send(0, wire.encode_ping(3, 78))
        self.assertTrue(heard_from(3), heard)

        zoe, zoe_events = self.join('Zoé')                          # an image that is not the one its launch names
        self.answer_same(zoe, zoe_events)
        self.assertTrue(self.host_events.wait(lambda c: any(
            player['name'] == 'Zoé' and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
        bad = control.LaunchLate(replace(late.launch, seat=4), 140, token, True, (0, 0, (0, 0, 0)))
        self.assertIsNone(self.host.let_in(zoe.guest_id, bad, image(140, token ^ 1)))
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('late_refused'))))
        self.assertEqual(zoe_events.launches, [])
        self.assertTrue(zoe_events.wait(lambda c: bool(c.named('launch_refused'))))
        self.assertEqual(self.host_events.named('launch_failed'), [])                      # the match goes on
        self.host.late_settled(zoe.guest_id, 'dropped')
        self.host.end_match('ended')
        self.assertTrue(karl_events.wait(lambda c: bool(c.named('lobby_back'))))

    def test_a_guest_refuses_a_late_state_its_own_lists_do_not_allow_and_stays_in_the_room(self):
        """Review B1 and S2: the gate is on the guest's side too (a hostile host does not run our window). A machine outside the
        guest's own PROVEN_MACHINES, then an image above its own MAX_IMAGE: LAUNCHED failed, the image read and dropped without
        counting against the frame rate (100 chunks), the guest still in the room, the match going on."""
        from unittest import mock
        from retrorecomp.netplay import late_join, session_pipe as pipe
        token = 0x0b0b

        def image(frame):
            body = bytes(range(256)) * 400              # 102 400 bytes: about a hundred STATE_DATA
            return (pipe.STATE_MAGIC + struct.pack('<HHIIIQIB', pipe.ABI, pipe.STATE_HEADER + 4, frame, len(body), len(body), token,
                                                   0, 4) + b'FAKE' + body)

        pick = game(title='Fake Gate')
        nadia, nadia_events = self.join('Nadia')
        self.everyone_sees(['Arthur', 'Nadia'])
        self.host.lobby_select(pick)
        self.answer_same(nadia, nadia_events)
        info = self.host.launch(machine=pick.machine, stamp=pick.digest(), rom_sha=pick.rom, delay=2, guests=[1], vacant=1)
        self.assertTrue(nadia_events.wait(lambda c: bool(c.launches)))
        nadia.launched(info.match_id, control.LAUNCHED_READY)
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('all_launched'))))
        karl, karl_events = self.join('Karl')
        self.answer_same(karl, karl_events)
        self.assertTrue(self.host_events.wait(lambda c: any(
            player['name'] == 'Karl' and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
        late = control.LaunchLate(control.Launch(info.match_id, 2, 3, 2, 60, 3, pick.machine, pick.digest(), pick.rom, info.names,
                                                 '', 0, 0), 120, token, False, (0, 0, (0, 0, 0)))
        with mock.patch.object(late_join, 'PROVEN_MACHINES', frozenset()):              # Karl's own list: not this machine
            self.assertIsNone(self.host.let_in(karl.guest_id, late, image(120)))
            self.assertTrue(self.host_events.wait(lambda c: len(c.named('late_refused')) == 1))
            self.assertTrue(karl_events.wait(lambda c: any(
                'does not take a player' in event['detail'] and event['code'] == 'late_machine'
                for event in c.named('launch_refused'))))
        self.host.late_settled(karl.guest_id, 'dropped', 2)
        with mock.patch.object(late_join, 'PROVEN_MACHINES', frozenset({pick.machine})), \
                mock.patch.object(late_join, 'MAX_IMAGE', 50_000):                      # proven, but the image is too large
            self.assertTrue(self.host_events.wait(lambda c: any(
                player['name'] == 'Karl' and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
            self.assertIsNone(self.host.let_in(karl.guest_id, late, image(130)))
            self.assertTrue(self.host_events.wait(lambda c: len(c.named('late_refused')) == 2))
            self.assertTrue(karl_events.wait(lambda c: any('larger' in event['detail'] for event in c.named('launch_refused'))))
        self.assertEqual(karl_events.launches, [])
        self.assertEqual(karl_events.named('host_gone'), [])                             # still in the room: nothing counted
        self.assertEqual(self.host_events.named('launch_failed'), [])                    # the match goes on
        karl.lobby_say('still here')
        self.assertTrue(self.host_events.wait(lambda c: any(line['text'] == 'still here' for line in c.named('lobby_chat'))))
        zoe, _zoe_events = self.join('Zoé')                         # review S2: no answer « same », no let-in, nothing sent
        self.assertTrue(self.host_events.wait(lambda c: any(
            player['name'] == 'Zoé' and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
        why = 'that member does not hold the game, in the same version'
        self.assertEqual(self.host.may_let_in(zoe.guest_id), why)
        self.assertEqual(self.host.let_in(zoe.guest_id, late, image(140)).reason, why)
        self.host.late_settled(karl.guest_id, 'dropped', 2)
        self.assertTrue(self.host_events.wait(lambda c: any(
            player['name'] == 'Karl' and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
        self.assertIsNone(self.host.may_let_in(karl.guest_id))                           # he holds the game: he may
        self.host.end_match('ended')

    def test_a_guest_from_the_online_list_takes_no_state_from_the_host_player_or_spectator(self):
        """A room the player did not choose by itself (an accepted ask of the online list): its host is a stranger, so this PC
        never hands one of its images to a game, to play or to watch. Nothing of it is kept, the guest stays in the room and
        its window hears why (`late_listed`)."""
        from retrorecomp.netplay import session_pipe as pipe
        token = 0x0d0d
        body = bytes(range(256)) * 400
        image = (pipe.STATE_MAGIC + struct.pack('<HHIIIQIB', pipe.ABI, pipe.STATE_HEADER + 4, 120, len(body), len(body), token,
                                                0, 4) + b'FAKE' + body)
        pick = game(title='Fake Listed')
        nadia, nadia_events = self.join('Nadia')
        self.everyone_sees(['Arthur', 'Nadia'])
        self.host.lobby_select(pick)
        self.answer_same(nadia, nadia_events)
        info = self.host.launch(machine=pick.machine, stamp=pick.digest(), rom_sha=pick.rom, delay=2, guests=[1], vacant=1)
        self.assertTrue(nadia_events.wait(lambda c: bool(c.launches)))
        nadia.launched(info.match_id, control.LAUNCHED_READY)
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('all_launched'))))
        for number, (seat, watch) in enumerate(((2, False), (3, True)), 1):
            name = f'Listed {number}'
            guest, events = self.join(name, listed=True)
            self.answer_same(guest, events)
            self.assertTrue(self.host_events.wait(lambda c: any(
                player['name'] == name and player['role'] == 'waiting' for player in (c.last_roster() or {}).get('players', []))))
            late = control.LaunchLate(control.Launch(info.match_id, seat, 3, 2, 60, 3, pick.machine, pick.digest(), pick.rom,
                                                     info.names, '', 0, 0), 120, token, watch, (0, 0, (0, 0, 0)))
            self.assertIsNone(self.host.let_in(guest.guest_id, late, image))
            self.assertTrue(self.host_events.wait(lambda c: len(c.named('late_refused')) == number))
            self.assertTrue(events.wait(lambda c: bool(c.named('launch_refused'))))
            self.assertEqual(events.named('launch_refused')[0]['code'], 'late_listed')
            guest.lobby_say(f'still here {number}')
            self.assertTrue(self.host_events.wait(lambda c: any(
                line['text'] == f'still here {number}' for line in c.named('lobby_chat'))))
            self.assertEqual((events.launches, events.named('host_gone'), guest.take_state(info.match_id)), ([], [], None))
            self.host.late_settled(guest.guest_id, 'dropped', seat)
        self.assertEqual(self.host_events.named('launch_failed'), [])                    # the match goes on
        self.host.end_match('ended')

    def test_a_late_launch_a_guest_ignores_has_its_image_read_and_dropped_and_the_guest_stays(self):
        """Review 2, the rest of S2: a LAUNCH_LATE the guest does not take (here: it plays in the match already) is followed by
        its image all the same; those chunks are read and dropped, not counted against the frame rate (a hundred of them pass
        the burst of 40 that would throw the guest out of the room)."""
        from retrorecomp.netplay import session_pipe as pipe
        token = 0x0c0c
        body = bytes(range(256)) * 400
        image = (pipe.STATE_MAGIC + struct.pack('<HHIIIQIB', pipe.ABI, pipe.STATE_HEADER + 4, 150, len(body), len(body), token,
                                                0, 4) + b'FAKE' + body)
        pick = game(title='Fake Ignored')
        nadia, nadia_events = self.join('Nadia')
        self.everyone_sees(['Arthur', 'Nadia'])
        self.host.lobby_select(pick)
        self.answer_same(nadia, nadia_events)
        info = self.host.launch(machine=pick.machine, stamp=pick.digest(), rom_sha=pick.rom, delay=2, guests=[1], vacant=1)
        self.assertTrue(nadia_events.wait(lambda c: bool(c.launches)))
        nadia.launched(info.match_id, control.LAUNCHED_READY)
        self.assertTrue(self.host_events.wait(lambda c: bool(c.named('all_launched'))))
        late = control.LaunchLate(control.Launch(info.match_id, 2, 3, 2, 60, 3, pick.machine, pick.digest(), pick.rom, info.names,
                                                 '', 0, 0), 150, token, False, (0, 0, (0, 0, 0)))
        host = self.host
        with host._lock:                        # what a host would send a member it believes waiting (a stale roster, a hostile host)
            peer = next(item for item in host._peers if item.guest_id == nadia.guest_id)
            with peer.lock:
                peer.limit += len(image) * 2
            peer.send(late)
            peer.send(control.StateHead(len(image), hashlib.sha256(image).digest()))
            for offset in range(0, len(image), control.STATE_CHUNK):
                peer.send(control.StateData(offset, image[offset:offset + control.STATE_CHUNK]))
        host._flush()
        nadia.lobby_say('still here')
        self.assertTrue(self.host_events.wait(lambda c: any(line['text'] == 'still here' for line in c.named('lobby_chat'))))
        self.assertEqual(nadia_events.named('host_gone'), [])
        self.assertEqual(len(nadia_events.launches), 1)                                  # her own match's launch only
        self.host.end_match('ended')

    def answer_same(self, guest, events) -> None:
        self.assertTrue(events.wait(lambda c: bool(c.named('lobby_check_request'))))
        guest.lobby_answer(events.named('lobby_check_request')[-1]['selection'], control.CHECK_SAME, 0, (1, 7, 9))


# ---- three worker processes and three fake games ----

IDENT = [('a1' * 32, 'Fake One'), ('b2' * 32, 'Fake Two'), ('c3' * 32, 'Fake Three')]


class FakeLibrary:
    """A scratch library whose executables are copies of the fake game: one per entry, so that each has a place of its own."""

    def __init__(self, test: unittest.TestCase, executable: Path):
        self.scratch = Scratch(test)
        self.executable = executable
        self.entries = {}
        self.envs = {}                  # the entry's executable -> the environment its copy of the fake game is started with

    def add(self, number: int, env: dict | None = None, **changes):
        rom, title = IDENT[number]
        entry = self.scratch.add(report(rom=rom, title=title, **changes), rom=rom, title=title, version=changes.get('version', '1.7.9'))
        shutil.copy(self.executable, entry.executable)                # the fake game stands in for every game (mode kept)
        self.entries[number] = entry
        self.envs[str(entry.executable)] = env or {}      # e.g. SESSION_FAKE_NO_SNAPSHOT=1: a machine that keeps no snapshot
        return entry

    def game_for(self, entry) -> dict:
        folder = Path(entry.executable).parent
        return {'exe': entry.executable, 'cwd': str(folder), 'env': dict(selftest.HIDDEN, SESSION_FAKE_HZ='60', **self.envs.get(str(entry.executable), {})),
                'stdout': str(folder / 'stdout.txt'), 'stderr': str(folder / 'stderr.txt')}


class Player:
    """One worker process with its controller and its library: what the Multiplayer window will be made of."""

    def __init__(self, name: str, library: FakeLibrary, config: dict, out: Path, test: unittest.TestCase, frames: dict,
                 guest_test: dict | None = None):
        self.name, self.library, self.cond, self.stopped = name, library, threading.Condition(), False
        self.controller = lobby_client.LobbyController(library.scratch.library(), game_for=library.game_for)
        self.frames = frames

        def resolve(event):
            reply = self.controller.resolve(event)
            if reply['call'] == 'launch':
                reply['test_settings'] = {'local_source': selftest.script(event['seat']), 'keep_history': True,
                                          'last_frame': self.frames['last'], **(guest_test or {})}
            return reply

        def on_event(event):
            self.controller.on_event(event)
            with self.cond:
                self.cond.notify_all()
        self.worker = WorkerProcess(config, log=out / f'{name}-worker.txt', resolve=resolve, on_event=on_event)
        self.controller.attach(self.worker)
        self.worker.start()
        test.addCleanup(self.stop)

    def until(self, predicate, timeout: float = 60.0) -> bool:
        with self.cond:
            return self.cond.wait_for(lambda: predicate(self.controller.model), timeout)

    def stop(self) -> None:
        if not self.stopped:
            self.stopped = True
            self.worker.call('close_room')
            self.worker.join(30)
            self.worker.cleanup()


class LobbyMatchTests(unittest.TestCase):
    def test_chat_check_launch_end_and_switch_with_three_players_and_three_fake_games(self):
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='lobby-', dir=ROOT / '.build'))
        secret = invitation.new_secret()
        frames = {'last': FRAMES}

        host_library, nadia_library, karl_library = (FakeLibrary(self, executable) for _ in range(3))
        for number in range(3):
            host_library.add(number)
        nadia_library.add(0, sources='99' * 32)                  # the same NES game with other learned paths: the same game
        nadia_old = nadia_library.add(1, version='1.7.8', sources='99' * 32)         # another version of the second game
        karl_library.add(1)

        host = Player('host', host_library, {'room': {'role': 'host', 'address': '127.0.0.1', 'port': 0, 'secret': secret.hex(), 'capacity': 3,
                                                       'name': 'Arthur', 'log': str(out / 'room.log')}, 'tests': True}, out, self, frames)
        opened = host.worker.wait_event('room_open', 30)
        if opened is None and any(bind_refused_now(event.get('detail', '')) for event in host.worker.events):
            self.skipTest('the system refuses to bind a loopback port right now')
        self.assertIsNotNone(opened, host.worker.events)
        text = invitation.format_invitation('127.0.0.1', opened['port'], secret, tests=True)
        nadia = Player('nadia', nadia_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Nadia'}, 'tests': True}, out, self, frames)
        # Seats follow the order of arrival, and two worker processes started together arrive in whatever order their start-up takes
        # (under load Karl was first, twice in twelve runs): Karl is started once the host has seated Nadia, so the order is the test's.
        self.assertTrue(host.until(lambda m: [p['name'] for p in m.players] == ['Arthur', 'Nadia']), host.controller.model.players)
        karl = Player('karl', karl_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Karl'}, 'tests': True}, out, self, frames)
        everyone = (host, nadia, karl)
        for player in everyone:
            self.assertTrue(player.until(lambda m: [p['name'] for p in m.players] == ['Arthur', 'Nadia', 'Karl']), player.controller.model.players)

        # chat, as the host stamps it
        nadia.controller.say('salut  à tous')
        karl.controller.say('hi')
        for player in everyone:
            self.assertTrue(player.until(lambda m: len(m.chat) == 2), player.name)
        self.assertEqual(sorted((line['name'], line['text'], line['ascii']) for line in karl.controller.model.chat),
                         [('Karl', 'hi', 'hi'), ('Nadia', 'salut à tous', 'salut a tous')])

        # the host picks a game nobody has: each says so, and the launch is refused
        self.assertEqual(host.controller.pick(host_library.entries[2], 'speed=1'), '')
        self.assertTrue(host.until(lambda m: [p['check'] for p in m.players] == ['same', 'missing', 'missing']), host.controller.model.players)
        self.assertEqual(nadia.controller.answers[-1]['text'], f'not found (needs Fake Three, SHA-256 {IDENT[2][0]})')
        mark = host.worker.event_count
        self.assertEqual(host.controller.launch({'delay': DELAY}), '')
        self.assertIsNotNone(host.worker.wait_event('launch_error', 30, after=mark))
        self.assertTrue(host.until(lambda m: any(error['detail'] == 'nobody has the game' for error in m.errors)))

        # the first match: Nadia has the game (other learned paths, same game), Karl does not and stays in the lobby with the chat
        self.assertEqual(host.controller.pick(host_library.entries[0]), '')
        self.assertTrue(host.until(lambda m: [p['check'] for p in m.players] == ['same', 'same', 'missing']), host.controller.model.players)
        self.assertEqual(nadia.controller.answers[-1]['text'], 'same game')
        settings = {'delay': DELAY, 'digest_every': 50, 'redundancy': 3, 'local_source': selftest.script(0), 'keep_history': True,
                    'last_frame': FRAMES}
        self.assertEqual(host.controller.launch(settings), '')
        self.assertTrue(host.until(lambda m: m.last_launch is not None and m.last_launch['match_id'] == 1))
        self.assertEqual(host.controller.model.last_launch['names'], ['Arthur', 'Nadia'])
        self.assertEqual(host.controller.model.last_launch['left_out'], [{'guest': 2, 'name': 'Karl', 'reason': 'missing'}])
        self.assertTrue(host.until(lambda m: m.phase == 'playing' and [p['in_match'] for p in m.players] == [True, True, False]))
        self.assertTrue(karl.until(lambda m: m.phase == 'playing'))
        self.assertEqual([e for e in karl.worker.events if e['event'] == 'launch_request'], [])          # nothing was asked of Karl
        karl.controller.say('watching')                                                     # from the lobby, during the match
        for player in (host, nadia):
            self.assertTrue(player.until(lambda m: any(line['text'] == 'watching' for line in m.chat)), player.name)
        for player in everyone:                                                               # the match ends: everybody is in the lobby
            self.assertTrue(player.until(lambda m: m.last_back is not None and m.last_back['match_id'] == 1), player.name)
            self.assertEqual(player.controller.model.last_back['reason'], 'ended')
        self.assertTrue(host.until(lambda m: m.phase == 'lobby' and not any(p['in_match'] for p in m.players)))
        self.assertTrue(nadia.worker.wait_for(lambda w: len(w.results) == 1, 60), nadia.worker.summary())
        self.assertTrue(host.worker.wait_for(lambda w: len(w.results) == 1, 60), host.worker.summary())
        wanted = selftest.expected(2, DELAY, FRAMES)
        for worker in (host.worker, nadia.worker):
            self.assertEqual((worker.results[0]['outcome'], worker.results[0]['history']), ('ended', [tuple(words) for words in wanted]), worker.summary())
        self.assertEqual(host.worker.results[0]['digests'], nadia.worker.results[0]['digests'])
        self.assertEqual(karl.worker.results, [])

        # the switch: the second game is another version for Nadia and the same for Karl: Karl plays, Nadia stays in the lobby
        self.assertEqual(host.controller.pick(host_library.entries[1]), '')
        self.assertTrue(host.until(lambda m: [p['check'] for p in m.players] == ['same', 'other', 'same']), host.controller.model.players)
        self.assertEqual(host.controller.model.checks[1]['text'], 'same game, other version (reconvert: converter version)')
        self.assertEqual(host.controller.model.checks[1]['version'], [1, 7, 8])
        self.assertEqual(nadia.controller.resolve({'machine': 'nes', 'rom': IDENT[1][0], 'stamp': '00' * 32, 'match_id': 2})['call'], 'launch_refused')
        self.assertEqual(host.controller.launch(settings), '')
        self.assertTrue(host.until(lambda m: m.last_launch['match_id'] == 2))
        self.assertEqual((host.controller.model.last_launch['names'], host.controller.model.last_launch['left_out']),
                         (['Arthur', 'Karl'], [{'guest': 1, 'name': 'Nadia', 'reason': 'other'}]))
        for player in everyone:
            self.assertTrue(player.until(lambda m: m.last_back['match_id'] == 2), player.name)
        self.assertTrue(karl.worker.wait_for(lambda w: len(w.results) == 1, 60), karl.worker.summary())
        self.assertTrue(host.worker.wait_for(lambda w: len(w.results) == 2, 60), host.worker.summary())
        self.assertEqual((karl.worker.results[0]['outcome'], karl.worker.results[0]['history']), ('ended', [tuple(words) for words in wanted]))
        self.assertEqual(host.worker.results[1]['digests'], karl.worker.results[0]['digests'])

        # Nadia reconverts the second game (here: adds an export of the right version) and checks again: she is the same now, in seat 1
        nadia_library.add(1)
        nadia.controller.recheck()
        self.assertTrue(host.until(lambda m: [p['check'] for p in m.players] == ['same', 'same', 'same']), host.controller.model.players)
        self.assertEqual(host.controller.launch(settings), '')
        self.assertTrue(host.until(lambda m: m.last_launch['match_id'] == 3))
        self.assertEqual(host.controller.model.last_launch['names'], ['Arthur', 'Nadia'])           # the first guest in the host's order takes the seat
        self.assertEqual(host.controller.model.last_launch['left_out'], [{'guest': 2, 'name': 'Karl', 'reason': 'not seated'}])
        for player in everyone:
            self.assertTrue(player.until(lambda m: m.last_back['match_id'] == 3), player.name)
        self.assertTrue(nadia.worker.wait_for(lambda w: len(w.results) == 2, 60), nadia.worker.summary())
        self.assertEqual(nadia.worker.results[1]['history'], [tuple(words) for words in wanted])
        ran = [(Path(entry.executable).parent / 'stdout.txt').exists() for entry in (nadia_old, nadia_library.entries[1])]
        self.assertEqual(ran, [False, True])                                                         # the new export is the one that ran

        self.assertEqual([len(player.controller.model.errors) > 0 for player in everyone], [True, False, False])    # the host's refused launch
        everything = json.dumps([player.worker.events for player in everyone], default=str)
        self.assertNotIn(secret.hex(), everything)
        self.assertNotIn(invitation.encode_secret(secret), everything.upper())
        for player in everyone:
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        shutil.rmtree(out, ignore_errors=True)         # kept only when something above failed


class LateJoinMatchTests(unittest.TestCase):
    """Lobby 7 and session ABI 11 end to end: three worker processes and three fake games. The host starts alone with a seat
    kept open; Nadia arrives, is let in and plays from the host's state; Karl arrives and watches. Everyone ends on the host's
    words and digests."""

    def test_the_host_starts_alone_a_friend_joins_from_its_state_and_another_watches(self):
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='lobby-late-', dir=ROOT / '.build'))
        secret = invitation.new_secret()
        frames = {'last': LATE_FRAMES}
        host_library, nadia_library, karl_library = (FakeLibrary(self, executable) for _ in range(3))
        for library in (host_library, nadia_library, karl_library):
            library.add(0)
        host = Player('host', host_library, {'room': {'role': 'host', 'address': '127.0.0.1', 'port': 0, 'secret': secret.hex(),
                                                       'capacity': 3, 'name': 'Arthur', 'log': str(out / 'room.log'),
                                                       'late_join_machines': ['nes']}, 'tests': True}, out, self, frames)
        opened = host.worker.wait_event('room_open', 30)
        if opened is None and any(bind_refused_now(event.get('detail', '')) for event in host.worker.events):
            self.skipTest('the system refuses to bind a loopback port right now')
        self.assertIsNotNone(opened, host.worker.events)
        text = invitation.format_invitation('127.0.0.1', opened['port'], secret, tests=True)
        self.assertEqual(host.controller.pick(host_library.entries[0]), '')
        settings = {'delay': DELAY, 'digest_every': 50, 'redundancy': 3, 'local_source': selftest.script(0), 'keep_history': True,
                    'last_frame': LATE_FRAMES}
        self.assertEqual(host.controller.launch(settings, keep_open=True), '')          # alone, a seat kept open
        self.assertTrue(host.until(lambda m: m.phase == 'playing' and m.vacant == 1), (host.controller.model.phase, host.worker.events))

        nadia = Player('nadia', nadia_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Nadia', 'late_join_machines': ['nes']}, 'tests': True}, out,
                       self, frames)
        waiting = lambda name: lambda m: any(p['name'] == name and p['role'] == 'waiting' and p['check'] == 'same' for p in m.players)
        self.assertTrue(host.until(waiting('Nadia')), host.controller.model.players)
        host.controller.let_in(1)
        self.assertTrue(host.until(lambda m: any(e['guest'] == 1 and e['what'] == 'joined' for e in m.late)),
                        (list(host.controller.model.late), nadia.worker.events[-10:]))
        karl = Player('karl', karl_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Karl', 'late_join_machines': ['nes']}, 'tests': True}, out,
                      self, frames)
        self.assertTrue(host.until(waiting('Karl')), host.controller.model.players)
        host.controller.watch(2)
        # Suite 45 (7 Dec 2026, heavy load): Karl was dropped, « the player left before playing », with nothing to say why. A
        # failure now says what Karl's own side saw (a game that did not say HELLO in time, a gate missed, an end).
        self.assertTrue(host.until(lambda m: any(e['guest'] == 2 and e['what'] == 'watching' for e in m.late)),
                        (list(host.controller.model.late), karl.worker.events[-12:], karl.worker.results,
                         host.worker.status.get('next_run')))

        for player in (host, nadia, karl):
            self.assertTrue(player.worker.wait_for(lambda w: len(w.results) == 1, 120), player.worker.summary())
        played = {player.name: player.worker.results[0] for player in (host, nadia, karl)}
        for name, result in played.items():
            self.assertEqual(result['outcome'], 'ended', (name, result.get('detail')))
        whole = played['host']['history']
        self.assertEqual(len(whole), LATE_FRAMES)
        for name in ('nadia', 'karl'):                  # from its image's frame on, the very words the host's game ran
            part = played[name]['history']
            self.assertTrue(0 < len(part) < LATE_FRAMES, (name, len(part)))
            self.assertEqual(part, whole[-len(part):], name)
            common = set(played[name]['digests']) & set(played['host']['digests'])
            self.assertTrue(common, name)
            self.assertEqual({frame: played[name]['digests'][frame] for frame in common},
                             {frame: played['host']['digests'][frame] for frame in common}, name)
        self.assertTrue(any(words[1] for words in whole[-100:]))         # Nadia's own controls reach the host's game
        self.assertTrue(all(len(words) == 2 for words in whole))          # Karl plays no port
        for player in (host, nadia, karl):
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        shutil.rmtree(out, ignore_errors=True)


    def test_a_spectator_invited_to_play_plays_and_the_match_goes_on_past_a_minute(self):
        """Review B2: « Invite to play ». Karl watches, then the host invites him: his spectator id leaves the driver at once,
        the seat he is given stays his (the old id's silence, 10 s later, takes nothing away), and the match runs on well past
        the 20 s it took the seat-silence rule to end it for everyone; Karl's controls reach the host's game."""
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='lobby-invite-', dir=ROOT / '.build'))
        secret = invitation.new_secret()
        frames = {'last': INVITE_FRAMES}
        host_library, karl_library = (FakeLibrary(self, executable) for _ in range(2))
        for library in (host_library, karl_library):
            library.add(0)
        host = Player('host', host_library, {'room': {'role': 'host', 'address': '127.0.0.1', 'port': 0, 'secret': secret.hex(),
                                                       'capacity': 2, 'name': 'Arthur', 'log': str(out / 'room.log'),
                                                       'late_join_machines': ['nes']}, 'tests': True}, out, self, frames)
        opened = host.worker.wait_event('room_open', 30)
        if opened is None and any(bind_refused_now(event.get('detail', '')) for event in host.worker.events):
            self.skipTest('the system refuses to bind a loopback port right now')
        self.assertIsNotNone(opened, host.worker.events)
        text = invitation.format_invitation('127.0.0.1', opened['port'], secret, tests=True)
        self.assertEqual(host.controller.pick(host_library.entries[0]), '')
        settings = {'delay': DELAY, 'digest_every': 50, 'redundancy': 3, 'local_source': selftest.script(0), 'keep_history': True,
                    'last_frame': INVITE_FRAMES}
        self.assertEqual(host.controller.launch(settings, keep_open=True), '')
        self.assertTrue(host.until(lambda m: m.phase == 'playing' and m.vacant == 1), (host.controller.model.phase, host.worker.events))
        karl = Player('karl', karl_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Karl',
                                                       'late_join_machines': ['nes']}, 'tests': True}, out, self, frames)
        self.assertTrue(host.until(lambda m: any(p['name'] == 'Karl' and p['role'] == 'waiting' and p['check'] == 'same'
                                                 for p in m.players)), host.controller.model.players)
        host.controller.watch(1)
        self.assertTrue(host.until(lambda m: any(e['guest'] == 1 and e['what'] == 'watching' for e in m.late)),
                        list(host.controller.model.late))
        host.controller.let_in(1)                                   # « Invite to play »
        self.assertTrue(host.until(lambda m: any(e['guest'] == 1 and e['what'] == 'joined' for e in m.late)),
                        (list(host.controller.model.late), karl.worker.events[-10:]))
        joined_at = time.monotonic()
        self.assertTrue(host.worker.wait_for(lambda w: len(w.results) == 1, INVITE_FRAMES / 60 * 4 + 120), host.worker.summary())
        self.assertGreater(time.monotonic() - joined_at, 60)        # the match outlived the old id's silence by far
        self.assertTrue(karl.worker.wait_for(lambda w: len(w.results) >= 2, 120), karl.worker.summary())   # watched, then played
        played = {player.name: player.worker.results[-1] for player in (host, karl)}
        for name, result in played.items():
            self.assertEqual(result['outcome'], 'ended', (name, result.get('detail')))
        self.assertFalse([e for e in host.controller.model.late if e['guest'] == 1 and e['what'] in ('left', 'dropped')],
                         list(host.controller.model.late))
        whole, part = played['host']['history'], played['karl']['history']
        self.assertEqual(len(whole), INVITE_FRAMES)
        self.assertTrue(0 < len(part) < INVITE_FRAMES, len(part))
        self.assertEqual(part, whole[-len(part):])
        self.assertTrue(any(words[1] for words in whole[-100:]))         # Karl's own controls reach the host's game
        for player in (host, karl):
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        shutil.rmtree(out, ignore_errors=True)


    def open_room(self, out, libraries, frames, capacity, names):
        """The host's worker (room config with this test's proven machine) and its guests, all in the room."""
        secret = invitation.new_secret()
        host = Player('host', libraries[0], {'room': {'role': 'host', 'address': '127.0.0.1', 'port': 0, 'secret': secret.hex(),
                                                      'capacity': capacity, 'name': 'Arthur', 'log': str(out / 'room.log'),
                                                      'late_join_machines': ['nes']}, 'tests': True}, out, self, frames)
        opened = host.worker.wait_event('room_open', 30)
        if opened is None and any(bind_refused_now(event.get('detail', '')) for event in host.worker.events):
            self.skipTest('the system refuses to bind a loopback port right now')
        self.assertIsNotNone(opened, host.worker.events)
        text = invitation.format_invitation('127.0.0.1', opened['port'], secret, tests=True)
        return host, lambda name, library: Player(name.lower(), library, {
            'room': {'role': 'guest', 'invitation': text, 'name': name, 'late_join_machines': ['nes']}, 'tests': True},
            out, self, frames)

    @staticmethod
    def member(model, name):
        return next((p for p in model.players if p['name'] == name), {})

    def test_a_spectator_watches_a_match_whose_seats_are_all_taken(self):
        """Review 2, S5 at the worker: both seats taken at the launch (no seat kept open); a member who arrives may watch."""
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='lobby-full-watch-', dir=ROOT / '.build'))
        frames = {'last': 1500}
        libraries = [FakeLibrary(self, executable) for _ in range(3)]
        for library in libraries:
            library.add(0)
        host, guest = self.open_room(out, libraries, frames, 3, ['Nadia', 'Karl'])
        nadia = guest('Nadia', libraries[1])
        self.assertTrue(host.until(lambda m: [p['name'] for p in m.players] == ['Arthur', 'Nadia']), host.controller.model.players)
        self.assertEqual(host.controller.pick(libraries[0].entries[0]), '')
        self.assertTrue(host.until(lambda m: m.checks.get(1, {}).get('status') == 'same'), host.controller.model.checks)
        settings = {'delay': DELAY, 'digest_every': 50, 'redundancy': 3, 'local_source': selftest.script(0), 'keep_history': True,
                    'last_frame': 1500}
        self.assertEqual(host.controller.launch(settings), '')                   # no seat kept open: a full match
        self.assertTrue(host.until(lambda m: m.phase == 'playing' and m.vacant == 0), host.worker.events[-5:])
        # the match runs (both games started, frames past the start), not only « playing » in the lobby
        self.assertTrue(host.worker.wait_for(lambda w: (w.status.get('next_run') or 0) > 120, 60), host.worker.status)
        karl = guest('Karl', libraries[2])
        self.assertTrue(host.until(lambda m: self.member(m, 'Karl').get('role') == 'waiting'
                                   and self.member(m, 'Karl').get('check') == 'same'), host.controller.model.players)
        karl_id = self.member(host.controller.model, 'Karl')['guest']
        host.controller.watch(karl_id)
        self.assertTrue(host.until(lambda m: any(e['guest'] == karl_id and e['what'] == 'watching' for e in m.late)),
                        list(host.controller.model.late))
        for player in (host, nadia, karl):
            self.assertTrue(player.worker.wait_for(lambda w: len(w.results) == 1, 120), player.worker.summary())
        whole, part = host.worker.results[0]['history'], karl.worker.results[0]['history']
        self.assertEqual(karl.worker.results[0]['outcome'], 'ended', karl.worker.results[0].get('detail'))
        self.assertTrue(0 < len(part) < len(whole))
        self.assertEqual(part, whole[-len(part):])
        for player in (host, nadia, karl):
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        shutil.rmtree(out, ignore_errors=True)

    def test_a_relaunch_seats_the_players_of_the_match_and_neither_who_waited_nor_who_watched(self):
        """Review 2, S4 at the worker: Karl arrives first and only waits, Nadia arrives and is let in, Zoé watches; the host's
        option change relaunches the match: Nadia is seated again (not Karl, though he is first in the room), Karl and Zoé
        wait."""
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='lobby-relaunch-seats-', dir=ROOT / '.build'))
        frames = {'last': 2400}
        libraries = [FakeLibrary(self, executable) for _ in range(4)]
        libraries[0].add(0, env={'SESSION_FAKE_OPTION_AT': '1500'})         # the host changes an option at frame 1500 (25 s)
        for library in libraries[1:]:
            library.add(0)
        host, guest = self.open_room(out, libraries, frames, 4, [])
        self.assertEqual(host.controller.pick(libraries[0].entries[0]), '')
        settings = {'delay': DELAY, 'digest_every': 50, 'redundancy': 3, 'local_source': selftest.script(0), 'keep_history': True,
                    'last_frame': 2400}
        self.assertEqual(host.controller.launch(settings, keep_open=True), '')    # alone, a seat kept open
        self.assertTrue(host.until(lambda m: m.phase == 'playing' and m.vacant == 1), host.worker.events[-5:])
        ready = lambda name: lambda m: self.member(m, name).get('role') == 'waiting' and self.member(m, name).get('check') == 'same'
        karl = guest('Karl', libraries[1])                                        # first in the room's order, never let in
        self.assertTrue(host.until(ready('Karl')), host.controller.model.players)
        nadia = guest('Nadia', libraries[2])
        self.assertTrue(host.until(ready('Nadia')), host.controller.model.players)
        nadia_id = self.member(host.controller.model, 'Nadia')['guest']
        host.controller.let_in(nadia_id)
        self.assertTrue(host.until(lambda m: any(e['guest'] == nadia_id and e['what'] == 'joined' for e in m.late)),
                        list(host.controller.model.late))
        zoe = guest('Zoé', libraries[3])
        self.assertTrue(host.until(ready('Zoé')), host.controller.model.players)
        zoe_id = self.member(host.controller.model, 'Zoé')['guest']
        host.controller.watch(zoe_id)
        self.assertTrue(host.until(lambda m: any(e['guest'] == zoe_id and e['what'] == 'watching' for e in m.late)),
                        list(host.controller.model.late))
        self.assertTrue(host.worker.wait_for(lambda w: len(w.results) == 2, 180), host.worker.summary())
        self.assertEqual(host.worker.results[0]['outcome'], 'relaunch', host.worker.results[0].get('detail'))
        launches = [event for event in host.worker.events if event['event'] == 'launching']
        self.assertEqual(len(launches), 2)
        self.assertEqual(launches[1]['names'], ['Arthur', 'Nadia'])               # the relaunch: the players of the match only
        self.assertTrue(nadia.worker.wait_for(lambda w: len(w.results) == 2, 120), nadia.worker.summary())
        self.assertEqual(nadia.worker.results[1]['outcome'], 'ended', nadia.worker.results[1].get('detail'))
        self.assertEqual(karl.worker.results, [])                                 # never seated
        for player in (host, karl, nadia, zoe):
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        shutil.rmtree(out, ignore_errors=True)


LATE_FRAMES = 900
INVITE_FRAMES = 5400            # 90 s at 60 Hz: the invite comes in the first seconds, the match runs on past a minute


class LobbyTierTests(unittest.TestCase):
    """The tier of a LAN match (127.0.0.1 only, two real worker processes, fake games, no ROM): the host decides it from its own
    game's HELLO and the LAUNCH carries it; each launch decides again, so a switch of game does too."""

    def test_the_host_chooses_the_tier_for_each_game_and_the_guest_applies_it_or_refuses(self):
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='tier-', dir=ROOT / '.build'))
        secret = invitation.new_secret()
        frames = {'last': FRAMES}
        no_snapshot = {'SESSION_FAKE_NO_SNAPSHOT': '1'}
        host_library, nadia_library = FakeLibrary(self, executable), FakeLibrary(self, executable)
        for number in range(3):                       # game 0: snapshots on both; game 1: none on the host's; game 2: none on Nadia's
            host_library.add(number, env=no_snapshot if number == 1 else None)
            nadia_library.add(number, env=no_snapshot if number == 2 else None)

        host = Player('host', host_library, {'room': {'role': 'host', 'address': '127.0.0.1', 'port': 0, 'secret': secret.hex(), 'capacity': 2,
                                                       'name': 'Arthur', 'log': str(out / 'room.log')}, 'tests': True}, out, self, frames)
        opened = host.worker.wait_event('room_open', 30)
        if opened is None and any(bind_refused_now(event.get('detail', '')) for event in host.worker.events):
            self.skipTest('the system refuses to bind a loopback port right now')
        self.assertIsNotNone(opened, host.worker.events)
        text = invitation.format_invitation('127.0.0.1', opened['port'], secret, tests=True)
        # Nadia's game runs 10 % fast with no time sync, so she gets ahead of the host's records and guesses (rollbacks are then certain)
        nadia = Player('nadia', nadia_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Nadia'}, 'tests': True}, out, self, frames,
                       guest_test={'clock_ppm': -100000, 'pace': False})
        self.assertTrue(host.until(lambda m: [p['name'] for p in m.players] == ['Arthur', 'Nadia']), host.controller.model.players)
        settings = {'delay': 1, 'digest_every': 50, 'redundancy': 3, 'local_source': selftest.script(0), 'keep_history': True,
                    'last_frame': FRAMES}

        def pick(number: int) -> None:
            before = host.controller.model.selection
            self.assertEqual(host.controller.pick(host_library.entries[number]), '')
            self.assertTrue(host.until(lambda m: m.selection > before and m.checks.get(1, {}).get('status') == 'same'),
                            (host.controller.model.selection, host.controller.model.checks))

        def tiers(worker, name: str, match_id: int) -> list:
            return [(event['tier'], event['prediction']) for event in worker.events if event['event'] == name and event['match_id'] == match_id]

        # 1. both games keep snapshots: the host chooses the rollback tier (the cap of 8 by default), the guest applies it
        pick(0)
        self.assertEqual(host.controller.launch(settings), '')
        for player in (host, nadia):
            self.assertTrue(player.until(lambda m: m.last_back is not None and m.last_back['match_id'] == 1), player.name)
        for worker in (host.worker, nadia.worker):
            self.assertTrue(worker.wait_for(lambda w: len(w.results) == 1, 60), worker.summary())
        self.assertEqual(tiers(host.worker, 'launching', 1), [('rollback', 5)])
        self.assertEqual(tiers(nadia.worker, 'launch_request', 1), [('rollback', 5)])
        wanted = [tuple(words) for words in selftest.expected(2, 1, FRAMES)]
        results = [host.worker.results[0], nadia.worker.results[0]]
        for result in results:
            self.assertEqual((result['outcome'], result['tier'], result['prediction_cap'], result['delay']), ('ended', 'rollback', 5, 1),
                             result['detail'])
            self.assertEqual(result['history'], wanted)                       # the confirmed history is the scripts shifted by the delay
            stats = result['stats']
            self.assertGreaterEqual(stats['rollback_frames'], stats['rollbacks'])
            self.assertLessEqual(stats['rollback_depth_max'], 5)
            self.assertEqual(stats['digests_skipped'], 0)
            self.assertTrue(result['digests'])
        self.assertEqual(results[0]['digests'], results[1]['digests'])        # equal across the two seats
        rollbacks = [result['stats']['rollbacks'] for result in results]
        self.assertGreater(sum(rollbacks), 0, results[1]['stats'])            # the fast guest guessed, was corrected, and ended in step
        counts = {name: [result['stats'][name] for result in results] for name in ('rollbacks', 'rollback_frames', 'predicted_frames')}

        # 2. the switch: the host's second game keeps no snapshot: the host chooses the delay tier again, for both
        pick(1)
        self.assertEqual(host.controller.launch({**settings, 'delay': DELAY}), '')
        for player in (host, nadia):
            self.assertTrue(player.until(lambda m: m.last_back['match_id'] == 2), player.name)
        for worker in (host.worker, nadia.worker):
            self.assertTrue(worker.wait_for(lambda w: len(w.results) == 2, 60), worker.summary())
        self.assertEqual(tiers(host.worker, 'launching', 2), [('delay', 0)])
        self.assertEqual(tiers(nadia.worker, 'launch_request', 2), [('delay', 0)])
        wanted = [tuple(words) for words in selftest.expected(2, DELAY, FRAMES)]
        for worker in (host.worker, nadia.worker):
            result = worker.results[1]
            self.assertEqual((result['outcome'], result['tier'], result['history']), ('ended', 'delay', wanted), result['detail'])
            self.assertNotIn('rollbacks', result['stats'])
        self.assertEqual(host.worker.results[1]['digests'], nadia.worker.results[1]['digests'])

        # 3. the host forces the rollback tier on a game that keeps no snapshot, then a cap out of bounds: refused with the reason
        mark = host.worker.event_count
        self.assertEqual(host.controller.launch({**settings, 'tier': 'rollback'}), '')
        error = host.worker.wait_event('launch_error', 60, after=mark)
        self.assertIsNotNone(error, host.worker.events)
        self.assertIn('snapshots', error['detail'])
        mark = host.worker.event_count
        self.assertEqual(host.controller.launch({**settings, 'tier': 'auto', 'rollback': 9}), '')
        error = host.worker.wait_event('launch_error', 60, after=mark)
        self.assertIsNotNone(error, host.worker.events)
        self.assertIn('prediction cap', error['detail'])

        # 4. the host's game keeps snapshots and Nadia's does not (it should not happen: the host decided from its own HELLO): she
        # refuses the rollback launch with the reason, and the match ends for both
        pick(2)
        self.assertEqual(host.controller.launch(settings), '')
        for player in (host, nadia):
            self.assertTrue(player.until(lambda m: m.last_back['match_id'] == 3), player.name)
        for worker in (host.worker, nadia.worker):
            self.assertTrue(worker.wait_for(lambda w: len(w.results) == 3, 60), worker.summary())
        refused = nadia.worker.results[2]
        self.assertEqual(refused['outcome'], 'refused')
        self.assertIn('keeps no snapshot', refused['detail'])
        self.assertNotEqual(host.worker.results[2]['outcome'], 'ended')

        for player in (host, nadia):
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        print('tier loopback counts per seat (rollbacks, frames run again, frames on a guess):', counts)
        shutil.rmtree(out, ignore_errors=True)         # kept only when something above failed


class RelaunchTests(unittest.TestCase):
    """Session ABI 9 (Arthur, 19 Nov 2026): the host changes a run-changing option in a match. Its game sends RELAUNCH, the match
    ends for both seats (outcome and lobby reason 'relaunch', no save written back) and the room launches it again at once with
    the new options, which both games then play with; that match ends normally (127.0.0.1, two worker processes, fake games)."""

    def test_the_hosts_option_change_starts_the_match_again_for_everyone_with_it(self):
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='relaunch-', dir=ROOT / '.build'))
        secret = invitation.new_secret()
        frames = {'last': FRAMES}
        host_library, nadia_library = FakeLibrary(self, executable), FakeLibrary(self, executable)
        host_library.add(0, env={'SESSION_FAKE_OPTION_AT': '40'})     # the host's option goes from speed=1 to speed=2 at frame 40
        nadia_library.add(0)
        host = Player('host', host_library, {'room': {'role': 'host', 'address': '127.0.0.1', 'port': 0, 'secret': secret.hex(),
                                                       'capacity': 2, 'name': 'Arthur', 'log': str(out / 'room.log')}, 'tests': True},
                      out, self, frames)
        opened = host.worker.wait_event('room_open', 30)
        if opened is None and any(bind_refused_now(event.get('detail', '')) for event in host.worker.events):
            self.skipTest('the system refuses to bind a loopback port right now')
        self.assertIsNotNone(opened, host.worker.events)
        text = invitation.format_invitation('127.0.0.1', opened['port'], secret, tests=True)
        nadia = Player('nadia', nadia_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Nadia'}, 'tests': True},
                       out, self, frames)
        self.assertTrue(host.until(lambda m: [p['name'] for p in m.players] == ['Arthur', 'Nadia']), host.controller.model.players)
        self.assertEqual(host.controller.pick(host_library.entries[0]), '')
        self.assertTrue(host.until(lambda m: m.checks.get(1, {}).get('status') == 'same'), host.controller.model.checks)
        settings = {'delay': 2, 'digest_every': 50, 'redundancy': 3, 'local_source': selftest.script(0), 'keep_history': True,
                    'last_frame': FRAMES}
        self.assertEqual(host.controller.launch(settings), '')
        for worker in (host.worker, nadia.worker):
            self.assertTrue(worker.wait_for(lambda w: len(w.results) == 2, 120), worker.summary())
        for worker in (host.worker, nadia.worker):
            first, second = worker.results
            self.assertEqual(first['outcome'], 'relaunch', first['detail'])
            self.assertEqual(second['outcome'], 'ended', second['detail'])
            self.assertLess(first['history_frames'], FRAMES)          # the first match stopped at the change, not at its end
        self.assertEqual(host.worker.results[1]['digests'], nadia.worker.results[1]['digests'])
        for worker in (host.worker, nadia.worker):        # the guests' lobby is told why: the host's link carries its outcome
            self.assertTrue(worker.wait_for(lambda w: sum(e['event'] == 'lobby_back' for e in w.events) >= 2, 60), worker.events)
            backs = [event['reason'] for event in worker.events if event['event'] == 'lobby_back']
            self.assertEqual(backs[:2], ['relaunch', 'ended'], worker.events)
        launches = [event for event in host.worker.events if event['event'] == 'launching']
        self.assertEqual(len(launches), 2)
        for player in (host, nadia):
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        shutil.rmtree(out, ignore_errors=True)         # kept only when something above failed


class TurnsTests(unittest.TestCase):
    """Session ABI 9 (Arthur, 20 Nov 2026): turns mode is usable from the game. The host's game passes the shared controls
    (rrhk_session_pass, F2's tile) at frame 30: the request rides its records, both seats map it at the same frame, the token goes
    to Nadia on both, and both games are told who holds them (TURNS, then the notices)."""

    def test_the_holders_pass_from_its_game_moves_the_token_on_every_seat(self):
        reason = selftest.fake.ready() or loopback_refused()
        if reason:
            self.skipTest(reason)
        executable = fake_game()
        out = Path(tempfile.mkdtemp(prefix='turns-', dir=ROOT / '.build'))
        secret = invitation.new_secret()
        frames = {'last': FRAMES}
        host_library, nadia_library = FakeLibrary(self, executable), FakeLibrary(self, executable)
        host_library.add(0, env={'SESSION_FAKE_PASS_AT': '30'})
        nadia_library.add(0)
        host = Player('host', host_library, {'room': {'role': 'host', 'address': '127.0.0.1', 'port': 0, 'secret': secret.hex(),
                                                       'capacity': 2, 'name': 'Arthur', 'log': str(out / 'room.log'),
                                                       'sharing': 'turns'}, 'tests': True},
                      out, self, frames)
        opened = host.worker.wait_event('room_open', 30)
        if opened is None and any(bind_refused_now(event.get('detail', '')) for event in host.worker.events):
            self.skipTest('the system refuses to bind a loopback port right now')
        self.assertIsNotNone(opened, host.worker.events)
        text = invitation.format_invitation('127.0.0.1', opened['port'], secret, tests=True)
        nadia = Player('nadia', nadia_library, {'room': {'role': 'guest', 'invitation': text, 'name': 'Nadia'}, 'tests': True},
                       out, self, frames)
        self.assertTrue(host.until(lambda m: [p['name'] for p in m.players] == ['Arthur', 'Nadia']), host.controller.model.players)
        self.assertEqual(host.controller.pick(host_library.entries[0]), '')
        self.assertTrue(host.until(lambda m: m.checks.get(1, {}).get('status') == 'same'), host.controller.model.checks)
        self.assertTrue(host.until(lambda m: m.sharing == 'turns'), host.controller.model.sharing)
        settings = {'delay': 2, 'digest_every': 50, 'redundancy': 3, 'local_source': {'kind': 'pad', 'seat': 0, 'system': 'game'},
                    'keep_history': True, 'last_frame': FRAMES}
        self.assertEqual(host.controller.launch(settings), '')
        for worker in (host.worker, nadia.worker):
            self.assertTrue(worker.wait_for(lambda w: len(w.results) == 1, 120), worker.summary())
        for worker in (host.worker, nadia.worker):
            result = worker.results[0]
            self.assertEqual(result['outcome'], 'ended', result['detail'])
            self.assertEqual((result['sharing'], result['token']), ('turns', 1), result)       # the pass reached both seats
        self.assertEqual(host.worker.results[0]['digests'], nadia.worker.results[0]['digests'])
        for player in (host, nadia):
            player.stop()
            self.assertEqual(player.worker.exit_code_of_process, 0, player.worker.summary())
        shutil.rmtree(out, ignore_errors=True)         # kept only when something above failed

if __name__ == '__main__':
    unittest.main()
