"""Damaged copies of a quick state (native/console16_state.c), for the check that a game refuses every one. Retro-Recomp's own code, MIT.

The PC Engine and the CD-i carry the same list in their conversions; they take this one when their files change for another reason, so that no
export of theirs is upgraded for a move of code.
"""
from __future__ import annotations

FIELDS = {'magic': 0, 'version': 8, 'system': 12, 'size': 20, 'checksum': 24, 'rom': 32, 'abi': 96}


def damaged_states(state: bytes) -> dict[str, bytes]:
    """By what is wrong with them: cut files, a file that is no state, then one flipped byte in each field of the header and in the payload."""
    def flipped(offset: int) -> bytes:
        data = bytearray(state)
        data[offset] ^= 0x80
        return bytes(data)
    return {'empty': b'', 'header-cut': state[:40], 'one-byte-short': state[:-1], 'body-cut': state[:len(state) // 2], 'not-a-state': b'not a state.' * 4096,
            **{label: flipped(offset) for label, offset in FIELDS.items()}, 'payload': flipped(len(state) - 1)}
