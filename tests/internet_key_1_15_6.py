"""How the converter of 1.15.6 reads an Internet room's key, frozen (tag v1.15.6: retrorecomp/netplay/internet_key.parse_key, and the
address RoomGuest took from it). Not a test and not used by the converter: tests/test_netplay_ipv6.py gives it the keys made today.
Never corrected or brought up to date: it is the other player, who has not updated."""
import hashlib
import ipaddress

ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
READ = {**{c: i for i, c in enumerate(ALPHABET)}, 'O': 0, 'I': 1, 'L': 1}
SIZES = ((1, 24), (2, 36), (3, 40))                     # flags, then the bytes before the check (2)


class Refused(Exception):
    """`args[0]`: what its window said (the last part of mp_error_key_... or mp_error_...)."""


def joins(text: str) -> tuple:
    """(the IPv4 address 1.15.6 connects to, port, secret), or `Refused`."""
    if not text.isascii() or len(text) > 120:
        raise Refused('bad')
    cleaned = ''.join(c for c in text.upper() if c not in ' -\t\r\n')
    if not cleaned.startswith('RR2'):
        raise Refused('bad')
    body = cleaned[3:]
    flags, size = next(((flags, size + 2) for flags, size in SIZES if len(body) == -(-(size + 2) * 8 // 5)), (0, 0))
    if not size or any(c not in READ for c in body):
        raise Refused('typo')
    number = 0
    for c in body:
        number = number << 5 | READ[c]
    pad = len(body) * 5 - size * 8
    if number & ((1 << pad) - 1):
        raise Refused('typo')
    data = (number >> pad).to_bytes(size, 'big')
    payload, check = data[:-2], data[-2:]
    if hashlib.blake2b(payload, digest_size=2).digest() != check:
        raise Refused('typo')
    if payload[0] != 1:
        raise Refused('other_version')                  # « This key is from another version: update Retro-Recomp. »
    if payload[1] != flags:
        raise Refused('bad')
    addresses, offset = [], 2
    if flags & 1:
        addresses.append(str(ipaddress.IPv4Address(payload[2:6])))
        offset = 6
    port, secret = int.from_bytes(payload[offset:offset + 2], 'big'), payload[offset + 2:offset + 18]
    if flags & 2:
        addresses.append(str(ipaddress.IPv6Address(payload[offset + 18:offset + 34])))
    four = next((address for address in addresses if ':' not in address), None)
    if four is None:
        raise Refused('other')                          # « an unexpected error »
    return four, port, secret
