"""`.tzx` tapes (the public format, version 1.20): read into the segments the reference machine plays (native/zxs_machine/
zxs_tape.inc), or into a plain `.tap` when the tape holds standard blocks only. MIT, our own code, written from the public
specification.

Played: standard (10h) and turbo (11h) data blocks, pure tones (12h), pulse sequences (13h), pure data (14h), pauses and « stop
the tape » (20h, 2Ah on a 48K), signal levels (2Bh) and loops (24h/25h, unrolled here). Information blocks are skipped. Refused,
with the reason: sound recordings (15h, 18h, 19h), jumps, calls and selection menus (23h, 26h-28h), C64 data, snapshots inside a
tape and blocks of unknown kind. A tape is never loaded partly: an unknown block is refused, not skipped.
"""
from __future__ import annotations

import struct

from .zxs_snapshot import Refused

MAGIC = b'ZXTape!\x1a'
MAX_SEGMENTS = 4096                       # as TAPE_MAX_SEGMENTS (zxs_tape.inc)
MAX_LOOPS = 4096
T_PER_MS = 3500
# The ROM's timing: pilot, syncs, the two bit pulses; 8,063 pilot pulses before a header, 3,223 before data.
STANDARD = (2168, 667, 735, 855, 1710)
# Block kinds that carry only information: the number of bytes to skip from the body's start (body = the bytes after the ID).
_RECORDING = {0x15: 'a direct recording', 0x18: 'a compressed recording (CSW)', 0x19: 'a generalized data block'}
_FLOW = {0x23: 'a jump to another block', 0x26: 'a call sequence', 0x27: 'a return from a call sequence',
         0x28: 'a menu of parts to choose from'}


def _damaged(name: str, what: str) -> Refused:
    return Refused('zxs_refused_damaged', f'{name}: {what}.')


class _Reader:
    def __init__(self, data: bytes, name: str):
        self.data, self.name, self.at = data, name, 10

    def take(self, count: int) -> bytes:
        if count < 0 or self.at + count > len(self.data):
            raise _damaged(self.name, f'the tape ends inside a block at byte {self.at}')
        found = self.data[self.at:self.at + count]
        self.at += count
        return found

    def number(self, count: int) -> int:
        return int.from_bytes(self.take(count), 'little')


def _data(pilot: int, pilots: int, sync1: int, sync2: int, zero: int, one: int, used: int, pause_ms: int, data: bytes,
          flash: bool, standard_block: bool) -> tuple:
    return ('data', flash, pilot, pilots, sync1, sync2, zero, one, used, pause_ms * T_PER_MS, data, standard_block)


def parse(data: bytes, model: str, name: str = 'tape') -> tuple:
    """The tape's segments, in order, loops unrolled. Raises Refused."""
    if len(data) < 10 or data[:8] != MAGIC:
        raise _damaged(name, 'not a .tzx tape (no « ZXTape! » header)')
    if data[8] != 1:
        raise _damaged(name, f'a .tzx of version {data[8]}.{data[9]}; version 1 is read')
    reader = _Reader(data, name)
    out: list = []
    loop: list | None = None                  # [first segment of the loop, repetitions]
    while reader.at < len(data):
        block = reader.number(1)
        if block == 0x10:
            pause, length = reader.number(2), reader.number(2)
            body = reader.take(length)
            if not body:
                raise _damaged(name, 'an empty standard block')
            pilots = 8063 if body[0] < 0x80 else 3223
            out.append(_data(STANDARD[0], pilots, *STANDARD[1:], 8, pause, body, True, True))
        elif block == 0x11:
            pilot, sync1, sync2, zero, one, pilots = (reader.number(2) for _ in range(6))
            used, pause, length = reader.number(1), reader.number(2), reader.number(3)
            body = reader.take(length)
            if not body:
                out += [('tone', pilot, pilots)] if pilot and pilots else []
                out += [('pulses', (sync1, sync2))] if sync1 and sync2 else []
                out += [('pause', pause * T_PER_MS)] if pause else []
                continue
            if not 1 <= used <= 8 or not zero or not one or (pilots and not pilot):
                raise _damaged(name, 'a turbo block with impossible timings')
            flash = (pilot, sync1, sync2, zero, one) == STANDARD and used == 8 and pilots >= 256
            out.append(_data(pilot, pilots, sync1, sync2, zero, one, used, pause, body, flash, False))
        elif block == 0x12:
            length, count = reader.number(2), reader.number(2)
            if length and count:
                out.append(('tone', length, count))
        elif block == 0x13:
            count = reader.number(1)
            pulses = tuple(reader.number(2) for _ in range(count))
            if pulses:
                if not all(pulses):
                    raise _damaged(name, 'a pulse of no length')
                out.append(('pulses', pulses))
        elif block == 0x14:
            zero, one, used = reader.number(2), reader.number(2), reader.number(1)
            pause, length = reader.number(2), reader.number(3)
            body = reader.take(length)
            if not body:
                out += [('pause', pause * T_PER_MS)] if pause else []
                continue
            if not 1 <= used <= 8 or not zero or not one:
                raise _damaged(name, 'a pure data block with impossible timings')
            out.append(_data(0, 0, 0, 0, zero, one, used, pause, body, False, False))
        elif block == 0x20:
            pause = reader.number(2)
            out.append(('pause', pause * T_PER_MS) if pause else ('stop',))
        elif block == 0x21:
            reader.take(reader.number(1))
        elif block == 0x22:
            pass
        elif block == 0x24:
            count = reader.number(2)
            if loop is not None or not 1 <= count <= MAX_LOOPS:
                raise _damaged(name, 'loops that nest or repeat too often')
            loop = [len(out), count]
        elif block == 0x25:
            if loop is None:
                raise _damaged(name, 'the end of a loop that was not opened')
            first, count = loop
            body = out[first:]
            if first + len(body) * count > MAX_SEGMENTS:
                raise _damaged(name, 'a loop longer than any tape')
            out[first:] = body * count
            loop = None
        elif block == 0x2A:
            reader.take(4)
            if model == '48k':
                out.append(('stop',))
        elif block == 0x2B:
            if reader.number(4) < 1:
                raise _damaged(name, 'a signal level block without a level')
            out.append(('level', reader.number(1) & 1))
        elif block == 0x30:
            reader.take(reader.number(1))
        elif block == 0x31:
            reader.take(1)
            reader.take(reader.number(1))
        elif block == 0x32:
            reader.take(reader.number(2))
        elif block == 0x33:
            reader.take(3 * reader.number(1))
        elif block == 0x34:
            reader.take(8)
        elif block == 0x35:
            reader.take(16)
            reader.take(reader.number(4))
        elif block == 0x5A:
            reader.take(9)
        elif block in _RECORDING:
            raise Refused('zxs_refused_recording', f'{name}: the tape holds {_RECORDING[block]}, which the converter does '
                                                   'not play.')
        elif block in _FLOW:
            raise Refused('zxs_refused_flow', f'{name}: the tape holds {_FLOW[block]}, which the converter does not follow.')
        else:
            raise Refused('zxs_refused_block', f'{name}: the tape holds a block of kind {block:02X}h, which the converter '
                                               'does not read.')
        if len(out) > MAX_SEGMENTS:
            raise _damaged(name, 'more blocks than any tape')
    if loop is not None:
        raise _damaged(name, 'a loop that is never closed')
    if not any(segment[0] == 'data' for segment in out):
        raise _damaged(name, 'a tape with no data block')
    return tuple(out)


def standard_tap(segments: tuple) -> bytes | None:
    """The `.tap` of a tape that holds standard blocks only (pauses and « stop » aside), or None: a `.tzx` of standard blocks is
    loaded exactly as its `.tap`."""
    blocks = []
    for segment in segments:
        if segment[0] in ('pause', 'stop'):
            continue
        if segment[0] != 'data' or not segment[11] or len(segment[10]) > 0xFFFF:
            return None
        blocks.append(len(segment[10]).to_bytes(2, 'little') + segment[10])
    return b''.join(blocks)


def program(segments: tuple) -> bytes:
    """The segments as the reference runner reads them (--tape-program; the layout is in zxs_tape.inc)."""
    out = bytearray(b'ZXTP' + struct.pack('<I', len(segments)))
    for segment in segments:
        kind = segment[0]
        if kind == 'data':
            _, flash, pilot, pilots, sync1, sync2, zero, one, used, pause, data, _standard = segment
            out += struct.pack('<B10I', 0, flash, pilot, pilots, sync1, sync2, zero, one, used, pause, len(data)) + data
        elif kind == 'tone':
            out += struct.pack('<B2I', 1, segment[1], segment[2])
        elif kind == 'pulses':
            out += struct.pack(f'<B{len(segment[1]) + 1}I', 2, len(segment[1]), *segment[1])
        elif kind == 'pause':
            out += struct.pack('<BI', 3, segment[1])
        elif kind == 'stop':
            out += struct.pack('<B', 4)
        else:
            out += struct.pack('<BI', 5, segment[1])
    return bytes(out)


def data_blocks(segments: tuple) -> tuple:
    return tuple(segment[10] for segment in segments if segment[0] == 'data')
