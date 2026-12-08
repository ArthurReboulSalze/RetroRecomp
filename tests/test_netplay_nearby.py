"""Finding the PCs nearby and calling one (retrorecomp/netplay/nearby.py): pure, no socket."""
import random
import unittest

from retrorecomp.netplay import invitation, nearby, sealing

HOST = '192.168.1.20'
CALLER = '192.168.1.5'
SECRET = bytes(range(16))
INVITE = invitation.format_invitation(HOST, 24611, SECRET)


def presence(**changes):
    values = dict(ident=b'\x4f\x2a\x00\x01', name='Lucas', state=nearby.ROOM, port=24611, machine='nes', seats_taken=1, seats=2)
    values.update(changes)
    return nearby.Presence(**values)


class QueryAndAnswerTests(unittest.TestCase):
    def test_an_answer_echoes_the_nonce_says_who_and_what_and_is_never_longer_than_the_query(self):
        responder = nearby.Responder(presence())
        packet = nearby.query(b'abcd')
        self.assertEqual(len(packet), nearby.QUERY_SIZE)
        out = responder.handle(packet, CALLER, 0.0)
        self.assertLessEqual(len(out), len(packet))
        self.assertEqual(nearby.parse_answer(out, b'abcd'), presence())
        self.assertIsNone(nearby.parse_answer(out, b'abce'))            # another query's answer

    def test_the_longest_names_still_fit_and_a_free_pc_shows_a_neutral_name(self):
        long = presence(name='N' * 80, machine='m' * 40)
        out = nearby.answer(b'abcd', long)
        self.assertLessEqual(len(out), nearby.QUERY_SIZE)
        found = nearby.parse_answer(out, b'abcd')
        self.assertEqual((len(found.name), len(found.machine)), (nearby.NAME_BYTES, nearby.MACHINE_BYTES))
        free = nearby.Presence(b'\x4f\x2a\x00\x01')
        self.assertEqual(nearby.parse_answer(nearby.answer(b'abcd', free), b'abcd').shown_name(), 'PC 4F2A')

    def test_names_are_folded_to_printable_ascii(self):
        self.assertEqual(nearby.clean('  Élodie\x00\n  la   joueuse  '), 'Elodie la joueuse')
        self.assertEqual(nearby.clean(None), '')

    def test_a_source_outside_the_local_ranges_gets_nothing(self):
        responder = nearby.Responder(presence())
        for source in ('8.8.8.8', '127.0.0.1', '2001:db8::1', 'not an address'):
            self.assertIsNone(responder.handle(nearby.query(b'abcd'), source, 0.0), source)
        self.assertIsNotNone(responder.handle(nearby.query(b'abcd'), '100.64.3.4', 0.0))     # a VPN between friends

    def test_a_short_or_padded_wrong_query_is_dropped(self):
        responder = nearby.Responder(presence())
        packet = nearby.query(b'abcd')
        for bad in (packet[:-1], packet + b'\x00', b'RRN\x02\x01' + packet[5:], b'XXX' + packet[3:]):
            self.assertIsNone(responder.handle(bad, CALLER, 0.0))

    def test_answers_are_limited_per_source_and_in_all(self):
        responder = nearby.Responder(presence())
        sent = sum(responder.handle(nearby.query(b'abcd'), CALLER, 0.0) is not None for _ in range(50))
        self.assertEqual(sent, nearby.ANSWER_BURST)
        self.assertIsNotNone(responder.handle(nearby.query(b'abcd'), CALLER, 1.0))      # the bucket refills
        responder = nearby.Responder(presence())
        sources = [f'10.0.{i // 250}.{i % 250 + 1}' for i in range(400)]
        sent = sum(responder.handle(nearby.query(b'abcd'), source, 0.0) is not None for source in sources)
        self.assertEqual(sent, nearby.ANSWERS_IN_ALL_BURST)

    def test_an_answer_that_lies_about_its_fields_is_refused(self):
        good = nearby.answer(b'abcd', presence())
        cases = {
            'more seats taken than seats': nearby.answer(b'abcd', presence(seats_taken=3, seats=2)),
            'a free pc with a port': nearby.answer(b'abcd', presence(state=nearby.FREE, port=24611, seats=0, seats_taken=0)),
            'a room on port 0': nearby.answer(b'abcd', presence(port=0)),
            'trailing bytes': good + b'\x00',
            'a control character': good.replace(b'Lucas', b'Lu\x07as'),
        }
        for label, packet in cases.items():
            self.assertIsNone(nearby.parse_answer(packet, b'abcd'), label)


class CallTests(unittest.TestCase):
    def setUp(self):
        self.responder = nearby.Responder(presence())
        self.caller = nearby.Caller(b'call', bytes([7]) * 32, 'Nadia', 'NADIA-PC', HOST)

    def test_a_call_rings_once_the_window_shows_who_calls_and_an_accept_hands_over_the_invitation(self):
        out = self.responder.handle(self.caller.packet, CALLER, 0.0)
        self.assertLessEqual(len(out), nearby.CALL_SIZE)
        self.assertEqual(self.caller.take(out, HOST), nearby.RINGING)
        shown = self.responder.ringing()
        self.assertEqual((shown.name, shown.pc_name, shown.source), ('Nadia', 'NADIA-PC', CALLER))
        self.assertEqual(self.responder.handle(self.caller.packet, CALLER, 1.0), out)   # a repeat: still ringing
        accepted = self.responder.accept(self.responder.ringing(), bytes([9]) * 32, INVITE, 2.0)
        self.assertNotIn(INVITE.encode(), accepted)                                       # sealed, never in clear
        self.assertNotIn(SECRET, accepted)
        self.assertEqual(self.caller.take(accepted, HOST), nearby.ACCEPTED)
        self.assertEqual(self.caller.found, invitation.parse(INVITE))
        self.assertEqual(self.responder.handle(self.caller.packet, CALLER, 3.0), accepted)  # the caller's repeat gets it again
        self.assertIsNone(self.responder.ringing())

    def test_a_reply_from_another_pc_or_for_another_call_is_ignored(self):
        out = self.responder.handle(self.caller.packet, CALLER, 0.0)
        self.assertIsNone(self.caller.take(out, '192.168.1.99'))
        other = nearby.Caller(b'othr', bytes([8]) * 32, 'X', 'X', HOST)
        self.assertIsNone(other.take(out, HOST))

    def test_an_invitation_for_another_address_is_refused_by_the_caller(self):
        self.responder.handle(self.caller.packet, CALLER, 0.0)
        elsewhere = invitation.format_invitation('192.168.1.77', 24611, SECRET)
        accepted = self.responder.accept(self.responder.ringing(), bytes([9]) * 32, elsewhere, 1.0)
        self.assertIsNone(self.caller.take(accepted, HOST))
        self.assertIsNone(self.caller.found)

    def test_a_listener_without_the_callers_key_cannot_open_it_and_a_changed_byte_breaks_it(self):
        self.responder.handle(self.caller.packet, CALLER, 0.0)
        accepted = self.responder.accept(self.responder.ringing(), bytes([9]) * 32, INVITE, 1.0)
        state, public, sealed = nearby.parse_reply(accepted, b'call')
        self.assertIsNone(nearby.open_invitation(bytes([1]) * 32, b'call', public, sealed, HOST))
        broken = sealed[:-1] + bytes([sealed[-1] ^ 1])
        self.assertIsNone(nearby.open_invitation(bytes([7]) * 32, b'call', public, broken, HOST))

    def test_a_second_caller_hears_busy_and_a_refusal_ends_the_call(self):
        self.responder.handle(self.caller.packet, CALLER, 0.0)
        other = nearby.Caller(b'two!', bytes([8]) * 32, 'Lea', 'LEA', HOST)
        self.assertEqual(other.take(self.responder.handle(other.packet, '192.168.1.6', 0.5), HOST), nearby.BUSY)
        refused = self.responder.refuse(self.responder.ringing(), 1.0)
        self.assertEqual(self.caller.take(refused, HOST), nearby.REFUSED)
        self.assertIsNone(self.caller.found)

    def test_three_refusals_silence_the_caller_for_five_minutes(self):
        now = 0.0
        for number in range(nearby.REFUSALS_BEFORE_SILENCE):
            caller = nearby.Caller(bytes([0, 0, 0, number]), bytes([7]) * 32, 'Nadia', 'NADIA-PC', HOST)
            self.assertIsNotNone(self.responder.handle(caller.packet, CALLER, now))
            self.responder.refuse(self.responder.ringing(), now)
            now += nearby.KEEP_ANSWER_SECONDS + 1
        again = nearby.Caller(b'agan', bytes([7]) * 32, 'Nadia', 'NADIA-PC', HOST)
        self.assertIsNone(self.responder.handle(again.packet, CALLER, now))
        self.assertIsNone(self.responder.handle(nearby.query(b'abcd'), CALLER, now))
        self.assertIsNotNone(self.responder.handle(again.packet, CALLER, now + nearby.SILENCE_SECONDS))

    def test_a_call_nobody_answers_stops_ringing_on_the_clock_and_counts_as_a_no(self):
        self.responder.handle(self.caller.packet, CALLER, 0.0)
        shown = self.responder.ringing()
        self.responder.expire(nearby.RING_SECONDS + 1)                      # no packet needed: the clock ends it
        self.assertIsNone(self.responder.ringing())
        self.assertIsNone(self.responder.accept(shown, bytes([9]) * 32, INVITE, nearby.RING_SECONDS + 2))
        now = nearby.RING_SECONDS + 2
        for number in range(1, nearby.REFUSALS_BEFORE_SILENCE):            # two more rings left to run out
            caller = nearby.Caller(bytes([1, 0, 0, number]), bytes([7]) * 32, 'Nadia', 'NADIA-PC', HOST)
            self.assertIsNotNone(self.responder.handle(caller.packet, CALLER, now))
            now += nearby.RING_SECONDS + 1
            self.responder.expire(now)
        again = nearby.Caller(b'agan', bytes([7]) * 32, 'Nadia', 'NADIA-PC', HOST)
        self.assertIsNone(self.responder.handle(again.packet, CALLER, now))  # silenced: a ring left to run out is a no

    def test_an_answer_goes_only_to_the_call_it_was_given_for_never_to_one_that_reused_its_id(self):
        self.responder.handle(self.caller.packet, CALLER, 0.0)
        shown = self.responder.ringing()
        self.responder.expire(nearby.RING_SECONDS + 1)
        thief = nearby.call(b'call', bytes([5]) * 32, 'Nadia', 'NADIA-PC')    # the same id, sniffed, from another PC
        self.responder.handle(thief, '192.168.1.66', nearby.RING_SECONDS + 2)
        self.assertIsNone(self.responder.accept(shown, bytes([9]) * 32, INVITE, nearby.RING_SECONDS + 3))
        self.assertEqual(self.responder.ringing().source, '192.168.1.66')

    def test_a_dropped_call_ends_without_counting_and_a_second_friend_can_call_at_once(self):
        for number in range(nearby.REFUSALS_BEFORE_SILENCE + 1):
            caller = nearby.Caller(bytes([2, 0, 0, number]), bytes([7]) * 32, 'Nadia', 'NADIA-PC', HOST)
            self.responder.handle(caller.packet, CALLER, float(number))
            out = self.responder.drop(self.responder.ringing(), float(number))
            self.assertEqual(caller.take(out, HOST), nearby.REFUSED)
        friend = nearby.Caller(b'frnd', bytes([8]) * 32, 'Lea', 'LEA', HOST)
        self.assertEqual(friend.take(self.responder.handle(friend.packet, '192.168.1.6', 10.0), HOST), nearby.RINGING)

    def test_a_pc_with_no_room_says_yes_first_then_hands_over_the_room_it_opened(self):
        self.responder.handle(self.caller.packet, CALLER, 0.0)
        waiting = self.responder.prepare(self.responder.ringing(), 5.0)
        self.assertEqual(self.caller.take(waiting, HOST), nearby.PREPARING)
        self.assertEqual(self.responder.handle(self.caller.packet, CALLER, 6.0), waiting)    # still opening its room
        self.assertIsNotNone(self.responder.ringing())                                          # the window still holds it
        later = 5.0 + nearby.PREPARE_SECONDS - 1
        accepted = self.responder.accept(self.responder.ringing(), bytes([9]) * 32, INVITE, later)
        self.assertEqual(self.caller.take(accepted, HOST), nearby.ACCEPTED)
        self.assertEqual(self.caller.found, invitation.parse(INVITE))

    def test_a_room_that_never_opens_ends_the_wait(self):
        self.responder.handle(self.caller.packet, CALLER, 0.0)
        self.responder.prepare(self.responder.ringing(), 1.0)
        self.responder.handle(nearby.query(b'abcd'), CALLER, 1.0 + nearby.PREPARE_SECONDS + 1)
        self.assertIsNone(self.responder.ringing())

    def test_a_caller_key_that_is_not_one_is_refused_not_accepted(self):
        bad = nearby.call(b'call', bytes(32), 'Nadia', 'NADIA-PC')       # the all-zero point gives no secret
        self.responder.handle(bad, CALLER, 0.0)
        out = self.responder.accept(self.responder.ringing(), bytes([9]) * 32, INVITE, 1.0)
        self.assertEqual(nearby.parse_reply(out, b'call')[0], nearby.REFUSED)


class RoleTests(unittest.TestCase):
    """The caller's role (Arthur, 7 December 2026): HOST invites the called PC to its game, JOIN asks to join the called PC."""

    def setUp(self):
        self.responder = nearby.Responder(presence())
        self.caller = nearby.Caller(b'host', bytes([7]) * 32, 'Arthur', 'ARTHUR-PC', HOST, role=nearby.HOST,
                                    game='Contra', machine='nes')
        self.invite_text = invitation.format_invitation(HOST, 24611, SECRET)

    def test_a_host_call_says_its_game_and_an_old_call_reads_as_join(self):
        shown = nearby.parse_call(self.caller.packet, CALLER)
        self.assertEqual((shown.role, shown.game, shown.machine), (nearby.HOST, 'Contra', 'nes'))
        self.assertEqual(len(self.caller.packet), nearby.CALL_SIZE)
        plain = nearby.parse_call(nearby.call(b'join', bytes([7]) * 32, 'Arthur', 'PC'), CALLER)
        self.assertEqual((plain.role, plain.game), (nearby.JOIN, ''))
        longest = nearby.call(b'long', bytes([7]) * 32, 'N' * 80, 'P' * 80, nearby.HOST, 'G' * 90, 'm' * 40)
        self.assertEqual(len(longest), nearby.CALL_SIZE)
        found = nearby.parse_call(longest, CALLER)
        self.assertEqual((len(found.game), len(found.machine)), (nearby.GAME_BYTES, nearby.MACHINE_BYTES))
        self.assertIsNone(nearby.parse_call(nearby.call(b'nogm', bytes([7]) * 32, 'A', 'B', nearby.HOST, '', 'nes'), CALLER))
        wrong_role = bytearray(nearby.call(b'join', bytes([7]) * 32, 'A', 'B'))
        wrong_role[wrong_role.index(b'B') + 2] = 7
        self.assertIsNone(nearby.parse_call(bytes(wrong_role), CALLER))

    def test_case_1_host_yes_the_caller_hands_its_room_in_a_sealed_invite_the_called_pc_opens(self):
        self.responder.handle(self.caller.packet, HOST, 0.0)          # the called PC is CALLER here; the host is HOST
        shown = self.responder.ringing()
        accepted = self.responder.accept_host(shown, bytes([9]) * 32, 1.0)
        self.assertEqual(self.caller.take(accepted, HOST), nearby.ACCEPTED)
        self.assertIsNone(self.caller.found)                          # nothing to join: this PC is the host
        packet = self.caller.invite(self.invite_text)
        self.assertLessEqual(len(packet), nearby.CALL_SIZE)
        self.assertNotIn(SECRET, packet)
        self.assertIsNone(self.responder.handle(packet, HOST, 2.0))  # nothing is sent back
        self.assertEqual(self.responder.invited[(HOST, b'host')], invitation.parse(self.invite_text))
        self.assertIsNone(self.caller.invite('another text'))        # counter 1 seals one text only
        self.assertEqual(self.caller.invite(self.invite_text), packet)  # a repeat is the same packet

    def test_an_invite_from_another_pc_or_for_another_room_or_changed_is_not_taken(self):
        self.responder.handle(self.caller.packet, HOST, 0.0)
        self.caller.take(self.responder.accept_host(self.responder.ringing(), bytes([9]) * 32, 1.0), HOST)
        packet = self.caller.invite(self.invite_text)
        self.responder.handle(packet, '192.168.1.99', 2.0)            # the same bytes from elsewhere
        broken = packet[:-1] + bytes([packet[-1] ^ 1])
        self.responder.handle(broken, HOST, 2.0)
        self.assertEqual(self.responder.invited, {})
        other = nearby.Caller(b'hos2', bytes([7]) * 32, 'A', 'B', HOST, role=nearby.HOST, game='X', machine='nes')
        self.responder.handle(other.packet, HOST, 40.0)
        self.responder.accept_host(self.responder.ringing(), bytes([9]) * 32, 41.0)
        self.assertEqual(other.take(self.responder.handle(other.packet, HOST, 42.0), HOST), nearby.ACCEPTED)  # its repeat
        elsewhere = invitation.format_invitation('192.168.1.77', 24611, SECRET)
        self.responder.handle(other.invite(elsewhere), HOST, 43.0)    # a room at another address: refused
        self.assertNotIn((HOST, b'hos2'), self.responder.invited)

    def test_an_invite_that_never_comes_is_forgotten(self):
        self.responder.handle(self.caller.packet, HOST, 0.0)
        self.caller.take(self.responder.accept_host(self.responder.ringing(), bytes([9]) * 32, 1.0), HOST)
        packet = self.caller.invite(self.invite_text)
        self.responder.handle(packet, HOST, 2.0 + nearby.INVITE_WAIT_SECONDS)
        self.assertEqual(self.responder.invited, {})

    def test_a_forged_ack_is_not_taken_for_a_yes(self):
        self.responder.handle(self.caller.packet, HOST, 0.0)
        accepted = self.responder.accept_host(self.responder.ringing(), bytes([9]) * 32, 1.0)
        state, public, sealed = nearby.parse_reply(accepted, b'host')
        forged = nearby.reply(b'host', nearby.ACCEPTED, public, sealed[:-1] + bytes([sealed[-1] ^ 1]))
        self.assertIsNone(self.caller.take(forged, HOST))
        self.assertIsNone(self.caller.invite(self.invite_text))
        join = nearby.Caller(b'join', bytes([7]) * 32, 'A', 'B', HOST)
        self.responder.handle(join.packet, CALLER, 50.0)
        self.assertIsNone(self.responder.accept_host(self.responder.ringing(), bytes([9]) * 32, 51.0))  # a JOIN call

    def test_case_2_join_yes_is_the_usual_sealed_invitation(self):
        join = nearby.Caller(b'join', bytes([7]) * 32, 'Arthur', 'ARTHUR-PC', HOST, role=nearby.JOIN)
        self.responder.handle(join.packet, CALLER, 0.0)
        self.assertEqual(self.responder.ringing().role, nearby.JOIN)
        accepted = self.responder.accept(self.responder.ringing(), bytes([9]) * 32, INVITE, 1.0)
        self.assertEqual(join.take(accepted, HOST), nearby.ACCEPTED)
        self.assertEqual(join.found, invitation.parse(INVITE))

    def test_case_3_join_with_no_game_ready_ends_at_once_and_the_caller_hears_it(self):
        join = nearby.Caller(b'join', bytes([7]) * 32, 'Arthur', 'ARTHUR-PC', HOST)
        self.responder.handle(join.packet, CALLER, 0.0)
        out = self.responder.no_game(self.responder.ringing(), 1.0)
        self.assertEqual(join.take(out, HOST), nearby.NO_GAME)
        self.assertIsNone(self.responder.ringing())
        self.assertEqual(self.responder.handle(join.packet, CALLER, 2.0), out)   # its repeat hears it again
        self.assertIsNone(self.caller.take(nearby.reply(b'host', nearby.NO_GAME), HOST))   # a host never hears it

    def test_case_4_no_or_no_answer_ends_the_host_call(self):
        self.responder.handle(self.caller.packet, HOST, 0.0)
        self.assertEqual(self.caller.take(self.responder.refuse(self.responder.ringing(), 1.0), HOST), nearby.REFUSED)
        self.assertIsNone(self.caller.invite(self.invite_text))
        late = nearby.Caller(b'late', bytes([7]) * 32, 'A', 'B', HOST, role=nearby.HOST, game='Contra', machine='nes')
        self.responder.handle(late.packet, HOST, 40.0)
        shown = self.responder.ringing()
        self.responder.expire(40.0 + nearby.RING_SECONDS + 1)
        self.assertIsNone(self.responder.accept_host(shown, bytes([9]) * 32, 40.0 + nearby.RING_SECONDS + 2))


class FuzzTests(unittest.TestCase):
    def test_random_and_cut_packets_never_raise_and_are_never_answered_wrongly(self):
        rng = random.Random(20261206)
        responder = nearby.Responder(presence())
        good = [nearby.query(b'abcd'), nearby.call(b'call', bytes([7]) * 32, 'N', 'P'),
                nearby.call(b'host', bytes([7]) * 32, 'N', 'P', nearby.HOST, 'Contra', 'nes'),
                nearby.invite(b'host', bytes([7]) * 32, bytes([9]) * 32, INVITE) or b'', nearby.reply(b'call', nearby.NO_GAME),
                nearby.answer(b'abcd', presence()), nearby.reply(b'call', nearby.RINGING)]
        for number in range(4000):
            base = rng.choice(good)
            data = bytearray(base)
            for _ in range(rng.randint(1, 4)):
                if data and rng.random() < 0.6:
                    data[rng.randrange(len(data))] = rng.randrange(256)
                elif rng.random() < 0.5:
                    del data[rng.randrange(len(data) + 1):]
                else:
                    data += bytes(rng.randrange(256) for _ in range(rng.randint(1, 40)))
            data = bytes(data) if number % 3 else bytes(rng.randrange(256) for _ in range(rng.randint(0, 200)))
            out = responder.handle(data, f'10.1.{number % 200}.{number % 250 + 1}', number * 10.0)
            if out is not None:
                self.assertLessEqual(len(out), len(data))
            nearby.parse_answer(data, b'abcd')
            nearby.parse_reply(data, b'call')
            nearby.parse_call(data, CALLER)
            nearby.parse_invite(data, b'host')
            self.assertIn(type(nearby.parse_query(data)), (bytes, type(None)))


if __name__ == '__main__':
    unittest.main()
