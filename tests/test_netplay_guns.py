"""Session ABI 10 (Arthur, 28 Nov 2026): the light guns and the computers' mice travel. A seat's pointer (i16 x, i16 y, u8 bits) is
in its LOCAL, in its input records (FLAG_POINTER, PROTO 4) and, mapped to the ports, in every seat's RUN; gun g is port g's
pointer. A one-gun game is played turn by turn (the holder's pointer is gun 1 on every PC) or, a gun-and-pad game, one
controller per player (seat 1 aims, seat 2 plays its pad); a two-gun game one controller per player (seat 1 aims gun 1, seat 2
gun 2). The pipe, the wire, the mapper and the rollback driver, without a game."""
from pathlib import Path
import struct
import unittest

from retrorecomp.netplay import control, gun_modes, input_records as wire, lobby, rollback, seat_map, session_pipe as pipe
from tests.test_netplay_rollback import Host, NO_ACKS, SteppedGame, own, settle

ROOT = Path(__file__).resolve().parents[1]
REST = pipe.NO_POINTER
AIM = (100, 80, pipe.PTR_FIRE)


class PipeTests(unittest.TestCase):
    def test_the_numbers_are_the_headers(self):
        header = (ROOT / 'native/hostkit/hostkit_session.h').read_text(encoding='utf-8')
        self.assertIn(f'RRHK_SESSION_ABI {pipe.ABI}', header)
        self.assertEqual(pipe.ABI, 10)
        self.assertIn(f'RRHK_POINTER_BYTES = {pipe.POINTER_BYTES}', header)
        self.assertIn(f'RRHK_RUN_POINTER = {pipe.RUN_POINTER}', header)
        self.assertEqual(wire.PROTO, 4)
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
        pipe.check_hello(hello(gun, struct.pack('<HIB', 0, 0, 1)), 2)       # a gun and a pad: one controller per player
        with self.assertRaisesRegex(pipe.Refused, 'turn by turn'):
            pipe.check_hello(hello(gun, struct.pack('<HIB', 0, 0, 1)), 2, shared=True)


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
            gun_modes.REVIEWED[self.SHA] = gun_modes.TWO_GUNS
            self.assertEqual(gun_modes.of_report({'zapper': True, 'rom': rom}), gun_modes.TWO_GUNS)
            self.assertEqual(gun_modes.of_report({'zapper': True, 'rom': {'sha256': 'AB' * 32}}), gun_modes.TURNS)
        finally:
            gun_modes.REVIEWED.clear()
            gun_modes.REVIEWED.update(saved)
        for sha, mode in gun_modes.REVIEWED.items():   # the reviewed data: SHA-256 in hex, modes b and c only
            self.assertRegex(sha, r'^[0-9a-f]{64}$')
            self.assertIn(mode, (gun_modes.GUN_AND_PAD, gun_modes.TWO_GUNS))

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
        room.select(self.pick(gun_modes.TURNS), 0.0)
        self.assertEqual(room.sharing, seat_map.SHARED_TURNS)
        self.assertIsNotNone(room.set_sharing(seat_map.SHARED_ALL))       # a gun game plays in its gun mode
        actions, refusal = room.set_gun_mode(gun_modes.GUN_AND_PAD, 1.0)
        self.assertIsNone(refusal)
        self.assertEqual((room.game.gun_mode, room.sharing), (gun_modes.GUN_AND_PAD, seat_map.PER_PLAYER))
        self.assertTrue(any(isinstance(action, lobby.Send) and isinstance(action.message, control.Select) for action in actions))
        self.assertEqual(room.set_gun_mode(gun_modes.TWO_GUNS, 2.0)[0][0].message.game.gun_mode, gun_modes.TWO_GUNS)
        self.assertIsNotNone(room.set_gun_mode(gun_modes.NONE, 3.0)[1])
        room.select(self.pick(gun_modes.NONE), 4.0)
        self.assertIsNotNone(room.set_gun_mode(gun_modes.TURNS, 5.0)[1])  # no gun: nothing to choose
        self.assertIsNone(room.set_sharing(seat_map.SHARED_ALL))
        self.assertEqual(room.sharing, seat_map.SHARED_ALL)


if __name__ == '__main__':
    unittest.main()
