"""Session ABI 10 (Arthur, 28 Nov 2026): the light guns and the computers' mice travel. A seat's pointer (i16 x, i16 y, u8 bits) is
in its LOCAL, in its input records (FLAG_POINTER, PROTO 4) and, mapped to the ports, in every seat's RUN; gun g is port g's
pointer. A one-gun game is played turn by turn (the holder's pointer is gun 1 on every PC) or, a gun-and-pad game, one
controller per player (seat 1 aims, seat 2 plays its pad); a two-gun game one controller per player (seat 1 aims gun 1, seat 2
gun 2). The pipe, the wire, the mapper and the rollback driver, without a game."""
from dataclasses import replace
from pathlib import Path
import struct
import unittest
from unittest.mock import patch

from retrorecomp.netplay import (control, gun_modes, input_records as wire, lobby, lobby_check, lockstep, rollback, seat_map,
                                 session_pipe as pipe)
from tests.test_netplay_rollback import Host, NO_ACKS, SteppedGame, own, settle

ROOT = Path(__file__).resolve().parents[1]
REST = pipe.NO_POINTER
AIM = (100, 80, pipe.PTR_FIRE)


class PipeTests(unittest.TestCase):
    def test_the_numbers_are_the_headers(self):
        header = (ROOT / 'native/hostkit/hostkit_session.h').read_text(encoding='utf-8')
        self.assertIn(f'RRHK_SESSION_ABI {pipe.ABI}', header)
        self.assertEqual(pipe.ABI, 11)
        self.assertIn(f'RRHK_POINTER_BYTES = {pipe.POINTER_BYTES}', header)
        self.assertIn(f'RRHK_RUN_POINTER = {pipe.RUN_POINTER}', header)
        self.assertIn(f'RRHK_CAP_GUN_PAD = {pipe.CAP_GUN_PAD}', header)
        self.assertEqual(wire.PROTO, 5)
        self.assertEqual((wire.POINTER_BYTES, wire.POINTER_LIMIT, wire.POINTER_BITS, wire.NO_POINTER),
                         (pipe.POINTER_BYTES, pipe.POINTER_LIMIT, pipe.PTR_BITS, pipe.NO_POINTER))
        self.assertEqual((seat_map.NO_POINTER, seat_map.POINTER_OFFSCREEN), (pipe.NO_POINTER, pipe.PTR_OFFSCREEN))
        self.assertEqual(seat_map.POINTER_BUTTONS, pipe.PTR_FIRE | pipe.PTR_AUX | pipe.PTR_SECONDARY | pipe.PTR_START)

    def test_a_local_carries_the_pointer_last_and_a_peers_is_cleaned(self):
        local = struct.pack('<IHH', 4, 1, 0) + pipe.pack_pointer(AIM)
        self.assertEqual(pipe.parse_local(local, pipe.CAP_DIGEST | pipe.CAP_POINTER), (4, 1, 0, None, None, AIM))
        both = struct.pack('<IHH4b', 4, 1, 0, 1, 2, 3, 4) + bytes(pipe.KEY_BYTES) + struct.pack('<hhB', -30000, 30000, 0xff)
        self.assertEqual(pipe.parse_local(both)[3:], ((1, 2, 3, 4), bytes(pipe.KEY_BYTES), (-1023, 1023, 127)))
        with self.assertRaises(pipe.Broken):         # the parts the game said in HELLO, no other
            pipe.parse_local(local, pipe.CAP_DIGEST)
        with self.assertRaises(pipe.Broken):
            pipe.parse_local(bytes(8 + pipe.POINTER_BYTES + 1))      # (one less is a LOCAL with sticks)

    def test_a_run_carries_every_ports_pointer_after_the_keys(self):
        payload = pipe.run(7, (1, 2), keys=bytes(pipe.KEY_BYTES), pointers=(AIM, REST))[4:]
        self.assertEqual(payload[4], pipe.RUN_KEYS | pipe.RUN_POINTER)
        at = 6 + 4 + pipe.KEY_BYTES
        self.assertEqual(len(payload), at + 2 * pipe.POINTER_BYTES)
        self.assertEqual((pipe.unpack_pointer(payload, at), pipe.unpack_pointer(payload, at + 5)), (AIM, REST))
        with self.assertRaises(ValueError):
            pipe.run(7, (1, 2), pointers=(AIM,))

    def test_the_hello_says_the_guns_and_a_mode_that_does_not_fit_them_is_refused(self):
        def hello(caps, *tail):
            return pipe.parse_hello(struct.pack('<HBBIIB', pipe.ABI, 2, caps, 0, 60000, 3) + b'SMS' + b''.join(tail))
        gun = pipe.CAP_DIGEST | pipe.CAP_POINTER
        self.assertEqual(hello(gun, struct.pack('<HIB', 0, 0, 2)).guns, 2)
        self.assertEqual(hello(pipe.CAP_DIGEST, struct.pack('<HIB', 0, 0, 0)).guns, 0)
        for wrong in ((pipe.CAP_DIGEST, 1), (gun, 3)):       # guns without a pointer; more guns than a session carries
            with self.assertRaises(pipe.Broken):
                hello(wrong[0], struct.pack('<HIB', 0, 0, wrong[1]))
        pipe.check_hello(hello(gun, struct.pack('<HIB', 0, 0, 1)), 2, shared=True, turns=True)
        # a gun and a pad, one controller per player: only where port 2's pad is read beside the gun (CAP_GUN_PAD)
        pipe.check_hello(hello(gun | pipe.CAP_GUN_PAD, struct.pack('<HIB', 0, 0, 1)), 2)
        with self.assertRaisesRegex(pipe.Refused, 'no pad beside it'):
            pipe.check_hello(hello(gun, struct.pack('<HIB', 0, 0, 1)), 2)   # the Mega Drive, the Super Nintendo
        with self.assertRaisesRegex(pipe.Refused, 'turn by turn'):
            pipe.check_hello(hello(gun, struct.pack('<HIB', 0, 0, 1)), 2, shared=True)
        pipe.check_hello(hello(gun, struct.pack('<HIB', 0, 0, 2)), 2)       # two guns, one controller per player
        with self.assertRaisesRegex(pipe.Refused, 'one controller per player'):
            pipe.check_hello(hello(gun, struct.pack('<HIB', 0, 0, 2)), 2, shared=True, turns=True)

    def test_the_shell_says_a_pad_beside_the_gun_from_the_machine(self):
        """CAP_GUN_PAD comes from the adapter's pointer_keeps_player2, for one gun only; the profiles' netplay_gun_pad (what the
        lobby offers before any game runs) says the same of every machine with a gun."""
        shell = (ROOT / 'native/hostkit/shell/rrhk_session.inc').read_text(encoding='utf-8')
        self.assertIn('m->pointer && m->pointer_players < 2 && m->pointer_keeps_player2 ? RRHK_CAP_GUN_PAD', shell)
        from retrorecomp.systems import find_profile
        adapters = {'sms': 'rrhk_sms.c', 'nes': 'rrhk_nes.c', 'psx': 'rrhk_psx.c', 'md': 'rrhk_md.c', 'snes': 'rrhk_snes.c'}
        for machine, name in adapters.items():
            source = (ROOT / 'native/hostkit/adapters' / name).read_text(encoding='utf-8')
            keeps = '.pointer_keeps_player2 = true' in source or '.pointer_keeps_player2 = !RR_PSX_GUN2' in source
            self.assertEqual(bool(find_profile(machine).netplay_gun_pad), keeps, machine)
            self.assertEqual(gun_modes.pad_beside(machine), keeps, machine)


class WireTests(unittest.TestCase):
    def test_records_with_a_pointer_round_trip_cleaned_and_a_full_packet_fits(self):
        records = [(5, 0, None, None, AIM), (6, 1, None, None, (2000, -2000, 0xff))]
        packet = wire.decode(wire.encode_input(1, 9, wire._NO_ACKS, [(1, 3, records)]), 2)
        self.assertEqual(packet.sections[0].records, ((5, 0, None, None, AIM), (6, 1, None, None, (1023, -1023, 127))))
        with_all = [(5, 0, (1, 2, 3, 4), bytes(wire.KEY_BYTES), AIM)]
        self.assertEqual(wire.decode(wire.encode_input(1, 9, wire._NO_ACKS, [(1, 3, with_all)]), 2).sections[0].records,
                         tuple(with_all))
        for sections in (1, 2, 3, 4):
            fit = wire.records_that_fit(sections, True, True, True)
            full = [(seat, 0, with_all * fit) for seat in range(sections)]
            self.assertLessEqual(len(wire.encode_input(0, 0, wire._NO_ACKS, full)), wire.MAX_SENT)
        data = bytearray(wire.encode_input(1, 9, wire._NO_ACKS, [(1, 3, records)]))
        data[7] |= 8                                    # a flag that has no meaning yet: the packet is dropped
        self.assertIsNone(wire.decode(bytes(data), 2))


class MapperTests(unittest.TestCase):
    def test_one_controller_per_player_gives_each_port_its_seats_pointer_and_turns_the_holders(self):
        theirs = (10, 20, pipe.PTR_AUX)
        records = [(0, 0, None, None, AIM), (0, 0, None, None, theirs)]
        per_player = seat_map.SeatState(seat_map.PER_PLAYER, 0, ())
        self.assertEqual(seat_map.pointers(per_player, records), (AIM, theirs))      # two guns: seat 1 gun 1, seat 2 gun 2
        self.assertEqual(seat_map.pointers(per_player, [(0, 0), (0, 0)]), (REST, REST))
        self.assertEqual(seat_map.pointers(seat_map.SeatState(seat_map.SHARED_TURNS, 1, ()), records), (theirs,))
        everyone = seat_map.SeatState(seat_map.SHARED_ALL, 0, ())
        self.assertEqual(seat_map.pointers(everyone, [(0, 0, None, None, (5, 5, 0)), (0, 0, None, None, theirs)]), (theirs,))
        self.assertEqual(seat_map.pointers(everyone, [(0, 0, None, None, REST), (0, 0, None, None, (5, 5, 0))]), ((5, 5, 0),))

    def test_a_guess_keeps_the_pointer_where_it_was(self):
        self.assertEqual(rollback.predicted([(5, seat_map.SYS_RESTART, None, None, AIM)]), (5, 0, None, None, AIM))


class ScriptedAimTests(unittest.TestCase):
    def test_a_scripted_seat_aims_along_its_path_or_at_random_and_its_pad_stays(self):
        from retrorecomp.netplay import scripted_inputs
        source = scripted_inputs.local_source({'kind': 'pad', 'seat': 1, 'aim': {'kind': 'path', 'rows': [[10, 5, 6, 1], [20, 7, 8, 0]]}})
        self.assertEqual(source(0, 0, 0)[4], REST)
        self.assertEqual(source(15, 0, 0)[4], (5, 6, 1))
        self.assertEqual(source(25, 0, 0)[4], (7, 8, 0))
        self.assertEqual(source(25, 0, 0)[:2], (scripted_inputs.pad(1, 25), 0))
        moving = scripted_inputs.local_source({'kind': 'random', 'seat': 0, 'aim': {'kind': 'random', 'width': 256, 'height': 192}})
        points = {moving(frame, 0, 0)[4] for frame in range(0, 400, 4)}
        self.assertGreater(len(points), 50)
        self.assertTrue(all(0 <= x < 256 and 0 <= y < 192 for x, y, _bits in points))
        self.assertEqual(moving(41, 0, 0), moving(41, 0, 0))                   # a pure function of the frame


class DriverTests(unittest.TestCase):
    def test_two_guns_a_wrong_guess_of_seat_2s_pointer_is_corrected_and_the_game_runs_the_true_one(self):
        game = SteppedGame(caps=pipe.CAP_DIGEST | pipe.CAP_SNAPSHOT | pipe.CAP_POINTER, guns=2)
        with Host(self, cap=4, game=game) as host:
            ran = []
            for frame in range(3):
                mark = len(game.commands)
                game.local(frame, pointer=AIM)
                settle(host.driver)
                ran += game.since(mark)
            self.assertEqual(ran[1], ('RUN', 0, (0, 0), (REST, REST)))        # frame 0: nobody's record before (the delay)
            self.assertEqual(ran[-1], ('RUN', 2, (own(2), 0), (AIM, REST)))   # seat 2 guessed at rest
            theirs = (30, 40, pipe.PTR_FIRE)
            host.link.sink(1, wire.encode_input(1, 0, NO_ACKS, [(1, 1, [(0, 0, None, None, theirs)] * 2)]))
            settle(host.driver)
            mark = len(game.commands)
            game.local(3, pointer=AIM)
            settle(host.driver)
            fixed = game.since(mark)
            self.assertEqual(fixed[0], ('LOAD', 1))
            self.assertIn(('SILENT', 1, (own(1), 0), (AIM, theirs)), fixed)
            self.assertEqual(fixed[-1], ('RUN', 3, (own(3), 0), (AIM, theirs)))     # frame 3 on seat 2's last pointer
            self.assertEqual(game.errors, [])

    def test_one_gun_turn_by_turn_the_run_carries_the_holders_pointer_only(self):
        game = SteppedGame(caps=pipe.CAP_DIGEST | pipe.CAP_SNAPSHOT | pipe.CAP_POINTER, guns=1)
        with Host(self, cap=4, game=game, sharing=seat_map.SHARED_TURNS) as host:
            host.link.sink(1, wire.encode_input(1, 0, NO_ACKS, [(1, 1, [(0, 0, None, None, (9, 9, pipe.PTR_FIRE))] * 4)]))
            settle(host.driver)
            ran = []
            for frame in range(4):
                mark = len(game.commands)
                game.local(frame, pointer=AIM)
                settle(host.driver)
                ran += game.since(mark)
            runs = [command for command in ran if command[0] == 'RUN']
            self.assertTrue(runs and all(len(command[3]) == 1 for command in runs), runs)
            self.assertEqual(runs[-1][3], (AIM,))                # the host holds the turn: its gun, never the guest's
            self.assertEqual(game.errors, [])

    def test_a_one_gun_game_with_everyone_on_the_controls_is_refused_with_its_reason(self):
        game = SteppedGame(caps=pipe.CAP_DIGEST | pipe.CAP_SNAPSHOT | pipe.CAP_POINTER, guns=1)
        host = Host(self, cap=4, game=game, sharing=seat_map.SHARED_ALL)
        # The stepped game never closes: the driver would wait the whole CLOSE_WITHIN (12 s) for it before it ends.
        closing = patch.object(lockstep, 'CLOSE_WITHIN', 0.5)
        closing.start()
        self.addCleanup(closing.stop)
        host.driver.start()
        try:
            self.assertTrue(host.driver.wait_for(lambda driver: driver.outcome is not None, 20), host.driver.snapshot())
            self.assertIn('turn by turn', host.driver.detail or '')
        finally:
            host.driver.stop()
            host.driver.join(30)



class LobbyTests(unittest.TestCase):
    """The lobby's side (lobby version 5): the report says a gun, the reviewed table by dump says modes b and c, the pick carries
    its gun mode, the mode in force follows it and the host may choose another for a game the table does not know."""

    SHA = 'ab' * 32

    def pick(self, gun_mode=gun_modes.TURNS):
        return control.Game(control.MODE_PORTABLE, 1, 2, 'sms', (1, 11, 0), bytes.fromhex(self.SHA), bytes(32), bytes(32),
                            bytes(32), bytes(32), 'Gangster Town', '', gun_mode)

    def test_the_report_says_the_gun_and_the_table_by_dump_the_mode(self):
        rom = {'sha256': self.SHA}
        for raw in ({'peripheral': {'type': 'light_phaser'}, 'rom': rom}, {'zapper': True, 'rom': rom},
                    {'peripheral': {'device': 'super_scope', 'port': 2}, 'rom': rom},
                    {'peripheral': {'pad': 'three_button', 'gun_device': 'menacer', 'device': 'menacer'}, 'rom': rom}):
            self.assertEqual(gun_modes.of_report(raw), gun_modes.TURNS, raw)
        two = {'light_guns': {'port1': 'GunCon', 'port2': 'GunCon', 'evidence': 'listed'}, 'rom': rom}     # Point Blank
        one = {'light_guns': {'port1': 'Justifier', 'port2': 'DualShock', 'evidence': 'tested'}, 'rom': rom}
        self.assertEqual((gun_modes.of_report(two), gun_modes.of_report(one)), (gun_modes.TWO_GUNS, gun_modes.TURNS))
        for raw in ({'peripheral': {'type': 'joypad'}, 'rom': rom}, {'zapper': False}, {'peripheral': None}, {}, None, [],
                    {'light_guns': None}, {'light_guns': {'port1': 'DualShock', 'port2': 'DualShock'}}):
            self.assertEqual(gun_modes.of_report(raw), gun_modes.NONE, raw)     # an older or another export: no gun mode
        saved = dict(gun_modes.REVIEWED)
        try:
            gun_modes.REVIEWED[self.SHA] = gun_modes.GUN_AND_PAD
            self.assertEqual(gun_modes.of_report({'zapper': True, 'rom': rom}, 'nes'), gun_modes.GUN_AND_PAD)
            self.assertEqual(gun_modes.of_report({'zapper': True, 'rom': {'sha256': 'AB' * 32}}, 'nes'), gun_modes.TURNS)
            # the table never gives a mode the machine cannot play: no pad beside the Mega Drive's gun
            menacer = {'peripheral': {'device': 'menacer', 'guns': 1}, 'rom': rom}
            self.assertEqual(gun_modes.of_report(menacer, 'md'), gun_modes.TURNS)
        finally:
            gun_modes.REVIEWED.clear()
            gun_modes.REVIEWED.update(saved)
        for sha, mode in gun_modes.REVIEWED.items():   # the reviewed data: SHA-256 in hex, mode b only (two guns: the report)
            self.assertRegex(sha, r'^[0-9a-f]{64}$')
            self.assertEqual(mode, gun_modes.GUN_AND_PAD)

    def test_the_guns_have_one_source_the_catalogue_its_report_and_its_adapter(self):
        """G3 of the 28 Nov review: a Mega Drive Justifier dump outside any table was offered « turns » (one gun by its report)
        while its game said two in HELLO, and the launch refused it. guns16 is the count for both consoles: RR16_GUNS for the
        adapters, the report's peripheral.guns for the lobby."""
        from retrorecomp import guns16
        for title, crc in (('Lethal Enforcers', 0xCA2BF99D), ('Lethal Enforcers II - Gun Fighters', 0x4BFE045C)):
            self.assertEqual(guns16.gun_game('md', crc, 'x.md').guns, 2, title)
            # another regional dump, known only by its name: the same count, so the same mode
            self.assertEqual(guns16.gun_game('md', 0, f'{title} (Europe).md').guns, 2, title)
        self.assertEqual(guns16.gun_game('md', 0xA1264F17, 'x.md').guns, 1)                           # T2, the Menacer
        for row in guns16.GAMES + tuple(guns16.SNES_JUSTIFIER.values()):
            self.assertIn(row.guns, (1, 2), row.title)
        md = (ROOT / 'native/hostkit/adapters/rrhk_md.c').read_text(encoding='utf-8')
        snes = (ROOT / 'native/hostkit/adapters/rrhk_snes.c').read_text(encoding='utf-8')
        self.assertIn('.pointer_players = RR16_GUNS', md)
        self.assertIn('.pointer_players = RR16_GUNS', snes)
        console16 = (ROOT / 'retrorecomp/console16.py').read_text(encoding='utf-8')
        self.assertEqual(console16.count("'guns': gun.guns"), 2)                    # the Mega Drive's and the SNES's reports
        europe = {'peripheral': {'pad': 'six_button', 'gun_device': 'justifier', 'device': 'justifier', 'port': 2, 'guns': 2},
                  'rom': {'sha256': self.SHA}}
        self.assertEqual(gun_modes.of_report(europe, 'md'), gun_modes.TWO_GUNS)
        self.assertEqual(gun_modes.guns_of_report({'peripheral': {'device': 'justifier'}}), 1)       # a report before guns
        # an arcade board's set says its guns; a match carries two of three, and the third player of such a game is told
        self.assertEqual([gun_modes.guns_of_report({'peripheral': {'device': 'cabinet_gun', 'guns': guns}}) for guns in (1, 2, 3)], [1, 2, 2])
        self.assertEqual([gun_modes.note(gun_modes.TWO_GUNS, 'sys18', seats) for seats in (0, 2, 3, 4)],
                         ['mp_gun_note_two_guns', 'mp_gun_note_two_guns', 'mp_gun_note_third', 'mp_gun_note_two_guns'])      # 4: an old report without its players
        for wrong in (0, -1, True, '2', None):
            self.assertEqual(gun_modes.guns_of_report({'peripheral': {'device': 'menacer', 'guns': wrong}}), 1, wrong)

    def test_only_the_modes_a_game_can_play_are_offered_and_the_others_refused_with_why(self):
        """G4 of the 28 Nov review: « two guns » on a one-gun game, or « a gun and a pad » where port 2 is the gun's, played with
        seat 2 doing nothing. The lobby offers only what can play and says why the rest is missing."""
        T, P, G = gun_modes.TURNS, gun_modes.GUN_AND_PAD, gun_modes.TWO_GUNS
        self.assertEqual(gun_modes.choices(T, 'nes'), (T, P))
        self.assertEqual(gun_modes.choices(P, 'sms'), (T, P))
        self.assertEqual(gun_modes.choices(T, 'psx'), (T, P))
        self.assertEqual(gun_modes.choices(T, 'md'), (T,))
        self.assertEqual(gun_modes.choices(T, 'snes'), (T,))
        self.assertEqual(gun_modes.choices(G, 'snes'), (G,))
        self.assertEqual(gun_modes.choices(G, 'psx'), (G,))
        self.assertEqual(gun_modes.choices(gun_modes.NONE, 'nes'), ())
        self.assertEqual(gun_modes.refusal(T, G, 'nes'), 'mp_gun_refused_one_gun')
        self.assertEqual(gun_modes.refusal(T, P, 'md'), 'mp_gun_refused_no_pad')
        self.assertEqual(gun_modes.refusal(G, T, 'snes'), 'mp_gun_refused_two_guns')
        self.assertIsNone(gun_modes.refusal(T, P, 'nes'))
        self.assertEqual((gun_modes.note(T, 'nes'), gun_modes.note(T, 'md'), gun_modes.note(G, 'md')),
                         ('mp_gun_note_one_gun', 'mp_gun_note_no_pad', 'mp_gun_note_two_guns'))
        from retrorecomp.i18n import STRINGS
        for key in ('mp_gun_refused_one_gun', 'mp_gun_refused_no_pad', 'mp_gun_refused_two_guns', 'mp_gun_note_one_gun',
                    'mp_gun_note_no_pad', 'mp_gun_note_two_guns'):
            self.assertIn(key, STRINGS)
        for machine, mode, gone in (('md', T, (P, G)), ('nes', T, (G,)), ('snes', G, (T, P))):
            room = lobby.HostLobby('Arthur', 4)
            room.select(replace(self.pick(mode), machine=machine), 0.0)
            shown = lobby.game_dict(room.game)
            self.assertEqual(shown['gun_choices'], [gun_modes.NAMES[m] for m in gun_modes.choices(mode, machine)])
            for refused in gone:
                actions, refusal = room.set_gun_mode(refused, 1.0)
                self.assertEqual(actions, [], (machine, refused))
                self.assertTrue(refusal.reason.startswith('mp_gun_refused_'), (machine, refused))
                self.assertEqual(room.game.gun_mode, mode)

    def test_a_gun_on_port_2_beside_a_pad_is_played_turn_by_turn_never_a_gun_and_a_pad(self):
        """The PlayStation's Die Hard Trilogy 2 and Gunfighter (3 Dec 2026): port 1 a DualShock, port 2 the gun, one player on the
        console. « A gun and a pad » would give seat 2 port 2's pad, which is the gun: seat 2 nothing. Offered as on a machine
        whose gun takes port 2: turns only, from the host's own report; nothing on the wire, the digest or a comparison."""
        from tests.test_netplay_lobby import report
        T, P = gun_modes.TURNS, gun_modes.GUN_AND_PAD
        port2 = {'light_guns': {'port1': 'DualShock', 'port2': 'GunCon', 'evidence': 'tested'}, 'rom': {'sha256': self.SHA}}
        self.assertTrue(gun_modes.gun_on_port2(port2))
        for raw in ({'light_guns': {'port1': 'Justifier', 'port2': 'DualShock'}},
                    {'light_guns': {'port1': 'GunCon', 'port2': 'GunCon'}}, {'light_guns': {'port1': 'DualShock', 'port2': 'DualShock'}},
                    {'light_guns': None}, {'zapper': True}, {}, None, []):
            self.assertFalse(gun_modes.gun_on_port2(raw), raw)
        self.assertEqual(gun_modes.of_report(port2, 'psx'), T)
        self.assertEqual(gun_modes.choices(T, 'psx', True), (T,))
        self.assertEqual(gun_modes.choices(P, 'psx', True), (T,))
        self.assertEqual(gun_modes.choices(gun_modes.TWO_GUNS, 'psx', True), (gun_modes.TWO_GUNS,))
        self.assertEqual(gun_modes.refusal(T, P, 'psx', True), 'mp_gun_refused_no_pad')
        self.assertEqual(gun_modes.note(T, 'psx', port2=True), 'mp_gun_note_no_pad')
        saved = dict(gun_modes.REVIEWED)
        try:                                            # the reviewed table never gives it either
            gun_modes.REVIEWED[self.SHA] = P
            self.assertEqual(gun_modes.of_report(port2, 'psx'), T)
            self.assertEqual(gun_modes.of_report(dict(port2, light_guns={'port1': 'Justifier', 'port2': 'DualShock'}), 'psx'), P)
        finally:
            gun_modes.REVIEWED.clear()
            gun_modes.REVIEWED.update(saved)
        # the host's pick, from its report, through the window and back to the worker
        raw = dict(report(machine='psx'), light_guns=port2['light_guns'])
        game = lobby_check.game_from_report(raw, 'Die Hard Trilogy 2').game
        self.assertEqual((game.gun_mode, game.gun_port2), (T, True))
        self.assertFalse(lobby_check.game_from_report(report(machine='psx')).game.gun_port2)
        shown = lobby.game_dict(game)
        self.assertEqual((shown['gun_choices'], shown['gun_note'], shown['gun_port2']), (['turns'], 'mp_gun_note_no_pad', True))
        self.assertTrue(lobby.game_from_dict(shown).gun_port2)
        older = dict(shown)
        del older['gun_port2']                          # a window before it: port 1's gun, as before
        self.assertFalse(lobby.game_from_dict(older).gun_port2)
        with self.assertRaises(ValueError):
            lobby.game_from_dict(dict(shown, gun_port2='yes'))
        room = lobby.HostLobby('Arthur', 4)
        room.select(game, 0.0)
        actions, refusal = room.set_gun_mode(P, 1.0)
        self.assertEqual((actions, refusal.reason, room.game.gun_mode), ([], 'mp_gun_refused_no_pad', T))
        self.assertEqual(room.sharing, seat_map.SHARED_TURNS)
        # not the wire's, not the identity's: a guest's copy says False and still is the same game
        guest = control.decode(*control.encode(control.Select(3, game))).game
        self.assertFalse(guest.gun_port2)
        self.assertEqual((guest, guest.digest()), (game, game.digest()))
        self.assertEqual(lobby_check.compare(game, guest), 0)

    def test_the_pick_carries_its_gun_mode_on_the_wire_and_in_the_window_dict(self):
        for mode in gun_modes.MODES:
            message = control.Select(3, self.pick(mode))
            self.assertEqual(control.decode(*control.encode(message)), message)
            self.assertEqual(lobby.game_from_dict(lobby.game_dict(self.pick(mode))), self.pick(mode))
        older = lobby.game_dict(self.pick())
        del older['gun_mode']                           # a window before lobby 5: no gun mode, never a crash
        self.assertEqual(lobby.game_from_dict(older).gun_mode, gun_modes.NONE)
        kind, payload = control.encode(control.Select(3, self.pick()))
        with self.assertRaises(control.FrameError):
            control.decode(kind, payload[:-1] + bytes([9]))
        self.assertEqual(self.pick(gun_modes.TURNS).digest(), self.pick(gun_modes.TWO_GUNS).digest())   # not the identity

    def test_the_mode_in_force_follows_the_gun_mode_and_the_host_may_choose_another(self):
        room = lobby.HostLobby('Arthur', 4)
        room.select(self.pick(gun_modes.TURNS), 0.0)          # the Master System reads a pad beside its gun
        self.assertEqual(room.sharing, seat_map.SHARED_TURNS)
        self.assertIsNotNone(room.set_sharing(seat_map.SHARED_ALL))       # a gun game plays in its gun mode
        actions, refusal = room.set_gun_mode(gun_modes.GUN_AND_PAD, 1.0)
        self.assertIsNone(refusal)
        self.assertEqual((room.game.gun_mode, room.sharing), (gun_modes.GUN_AND_PAD, seat_map.PER_PLAYER))
        self.assertTrue(any(isinstance(action, lobby.Send) and isinstance(action.message, control.Select) for action in actions))
        self.assertEqual(room.set_gun_mode(gun_modes.TURNS, 2.0)[0][0].message.game.gun_mode, gun_modes.TURNS)
        self.assertIsNotNone(room.set_gun_mode(gun_modes.TWO_GUNS, 2.5)[1])  # one gun: never « two guns »
        self.assertIsNotNone(room.set_gun_mode(gun_modes.NONE, 3.0)[1])
        room.select(self.pick(gun_modes.NONE), 4.0)
        self.assertIsNotNone(room.set_gun_mode(gun_modes.TURNS, 5.0)[1])  # no gun: nothing to choose
        self.assertIsNone(room.set_sharing(seat_map.SHARED_ALL))
        self.assertEqual(room.sharing, seat_map.SHARED_ALL)


if __name__ == '__main__':
    unittest.main()
