"""Internet rooms over IPv4 and IPv6 (December 2026): the key, the two listeners, the guest's choice of a family, the limits by /64,
the address a room takes and the opening of a box. Sockets on 127.0.0.1 and ::1 only; every box is made up. No ROM."""
import hashlib
import unittest

from retrorecomp.netplay import internet_key
from tests import internet_key_1_15_6 as older

SECRET = bytes(range(16))
FOUR, SIX = '86.214.33.17', '2a01:e0a:1:2::5'


class KeyTests(unittest.TestCase):
    def test_a_guest_of_1_15_6_joins_by_ipv4_with_a_key_of_two_addresses(self):
        for ipv6 in (None, SIX):
            key = internet_key.format_key(24611, SECRET, ipv4=FOUR, ipv6=ipv6)
            self.assertEqual(older.joins(key), (FOUR, 24611, SECRET), key)
        self.assertEqual(len(key), 85)

    def test_a_guest_of_1_15_6_is_told_to_update_by_a_key_of_ipv6_alone(self):
        key = internet_key.format_key(24611, SECRET, ipv6=SIX)
        with self.assertRaises(older.Refused) as refused:
            older.joins(key)
        self.assertEqual(refused.exception.args, ('other_version',))

    def test_a_key_says_both_addresses_and_survives_the_online_list(self):
        for ipv4, ipv6 in ((FOUR, None), (FOUR, SIX), (None, SIX)):
            key = internet_key.format_key(24611, SECRET, ipv4=ipv4, ipv6=ipv6)
            found = internet_key.parse_key(f' {key.lower()} ')
            self.assertEqual((found.addresses, found.port, found.secret), (tuple(a for a in (ipv4, ipv6) if a), 24611, SECRET))
            payload = internet_key.key_payload(key)
            self.assertLessEqual(len(payload), 42)              # what the online list's contract seals
            self.assertEqual(internet_key.key_from_payload(payload), found)

    def test_a_version_byte_that_does_not_go_with_its_addresses_is_not_a_key(self):
        def remade(key, version):
            body = bytearray(internet_key.key_payload(key)[:-2])
            body[0] = version
            return 'RR2' + internet_key._base32(bytes(body) + hashlib.blake2b(bytes(body), digest_size=2).digest())
        both, six = internet_key.format_key(24611, SECRET, ipv4=FOUR, ipv6=SIX), internet_key.format_key(24611, SECRET, ipv6=SIX)
        for key, version, code in ((both, 2, 'bad'), (both, 3, 'other_version'), (six, 3, 'other_version')):
            with self.assertRaises(internet_key.InvitationError) as refused:
                internet_key.parse_key(remade(key, version))
            self.assertEqual(refused.exception.code, code)
        self.assertEqual(internet_key.parse_key(remade(six, 1)).addresses, (SIX,))      # 1.15.6 itself could make one


if __name__ == '__main__':
    unittest.main()
