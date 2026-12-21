"""The quick-state envelope of native/console16_state.c (« RR16ST1 ») seen from the converter: the damaged copies of a state that a game
must refuse. MIT, Retro-Recomp.

The envelope (160 bytes, then the machine's payload): magic at 0, version at 8, system at 12, region at 16, the payload's length at
20, its FNV-1a 64 at 24, the disc or ROM identity (64 characters) at 32, the runtime ABI (64 characters) at 96. A game refuses a state
whose header, length, checksum, identity or ABI is not its own, or which has a byte more or less, and keeps playing as it was.

The one list of the machines on this envelope that a conversion checks from the converter: the PlayStation since 1.15.7. The PC Engine,
the Mega-CD and the CD-i carry copies of the same list in their own conversions (identity labelled `rom` or `disc`); they join this
module when their game stamps may move (STANDARDS rule 1). Game role, owned by the machines that import it (retrorecomp/stamp_inputs.py).
"""
from __future__ import annotations

HEADER = 160
OFFSETS = {'magic': 0, 'version': 8, 'system': 12, 'region': 16, 'size': 20, 'checksum': 24, 'identity': 32, 'abi': 96}
FNV_OFFSET = 14695981039346656037
FNV_PRIME = 1099511628211


def fnv64(data: bytes) -> int:
    """console16_state.c's checksum of a payload: FNV-1a, 64 bits."""
    value = FNV_OFFSET
    for byte in data:
        value = ((value ^ byte) * FNV_PRIME) & 0xFFFFFFFFFFFFFFFF
    return value


def rewrap(state: bytes, payload: bytes) -> bytes:
    """`state`'s header around another payload, its length and checksum made right: a state the envelope accepts, so that the
    machine's own check of what is inside is the one that has to refuse it."""
    header = bytearray(state[:HEADER])
    header[20:24] = len(payload).to_bytes(4, 'little')
    header[24:32] = fnv64(payload).to_bytes(8, 'little')
    return bytes(header) + payload


def damaged_states(state: bytes) -> dict[str, bytes]:
    """Damaged copies of a quick state, by what is wrong with them: the game must refuse every one (its exit code 4) and leave the
    file as it was. Each field of the header with one bit flipped, the last byte of the payload flipped, the state cut at several
    places or one byte too long, an empty file and a file that is not a state."""
    def flipped(offset: int) -> bytes:
        data = bytearray(state)
        data[offset] ^= 0x80
        return bytes(data)
    variants = {'empty': b'', 'header-cut': state[:40], 'one-byte-short': state[:-1], 'one-byte-long': state + b'\0',
                'body-cut': state[:len(state) // 2]}
    variants.update({label: flipped(offset) for label, offset in OFFSETS.items() if offset < len(state)})
    variants.update({'payload': flipped(len(state) - 1), 'not-a-state': b'not a state.' * 4096})
    return variants
