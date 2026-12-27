"""DMS archives packed by the test itself, in each of the seven modes (no game, no ROM)."""
import random
import struct
import unittest

from retrorecomp import amiga_dms
from retrorecomp.amiga_disk import DiskError, read_disk
from retrorecomp.amiga_dms import DmsError, crc16, unpack

SIZE = amiga_dms.CYLINDER_BYTES


class BitWriter:
    def __init__(self):
        self.text = []

    def put(self, value, width):
        if width:
            self.text.append(format(value, '0%db' % width))

    def data(self):
        text = ''.join(self.text)
        text += '0' * (-len(text) % 8)
        return int(text, 2).to_bytes(len(text) // 8, 'big') if text else b''


def run_lengths(data):
    out, at = bytearray(), 0
    while at < len(data):
        end = at
        while end < len(data) and data[end] == data[at]:
            end += 1
        count = end - at
        if count >= 255:
            out += bytes((0x90, 0xFF, data[at])) + struct.pack('>H', count)
        elif count > 3:
            out += bytes((0x90, count, data[at]))
        else:
            out += (b'\x90\x00' if data[at] == 0x90 else data[at:at + 1]) * count
        at = end
    return bytes(out)


def pieces(data, window, longest, shortest):
    """(byte, None) or (distance - 1, length): a greedy packer that also uses the matches that overlap themselves."""
    at = 0
    while at < len(data):
        best = (0, 0)
        for distance in {1, 2, 3, 64, 100, 200, 1000, 4000, 7000}:
            if distance > min(at, window):
                continue
            length = 0
            while length < longest and at + length < len(data) and data[at + length] == data[at + length - distance]:
                length += 1
            best = max(best, (length, distance))
        if best[0] >= shortest:
            yield best[1] - 1, best[0]
            at += best[0]
        else:
            yield data[at], None
            at += 1


def upper_code(value):
    """The code of a value under the fixed table: its first eight-bit entry, and its own bits."""
    first = amiga_dms._UPPER.index(value)
    return first, amiga_dms._WIDTH[first]


def pack_quick(data, state):
    bits = BitWriter()
    for value, length in pieces(data, 250, 5, 2):
        bits.put(length is None, 1)
        if length is None:
            bits.put(value, 8)
        else:
            bits.put(length - 2, 2)
            bits.put(value, 8)
    return bits.data()


def pack_medium(data, state):
    bits = BitWriter()
    for value, length in pieces(data, 16000, 66, 3):
        bits.put(length is None, 1)
        if length is None:
            bits.put(value, 8)
            continue
        # The length's code, then the distance's: 6 upper bits by the fixed table, then the 8 lower ones.
        for code, rest, width in ((length - 3, None, 0), (value >> 8, value & 0xFF, 8)):
            first, own = upper_code(code)
            bits.put(first >> (8 - own), own)
            if rest is not None:
                bits.put(rest, width)
    return bits.data()


def pack_deep(data, state):
    bits = BitWriter()
    tree = state.setdefault('tree', amiga_dms._DeepTree())
    for value, length in pieces(data, 16000, 60, 3):
        symbol = value if length is None else length + 253
        path, node = [], symbol + tree.NODES
        while node != tree.ROOT:
            parent = tree.parent[node]
            if node < tree.NODES:
                path.append(node - tree.son[parent])
            node = parent
        code = path[::-1]
        for bit in code:
            bits.put(bit, 1)
        tree.used(symbol)
        if length is not None:
            first, own = upper_code(value >> 8)
            bits.put(first >> (8 - own), own)
            bits.put(value & 0xFF, 8)
    return bits.data()


def flat_code(count):
    """The lengths of a complete code of `count` symbols, all of two neighbouring lengths."""
    width = (count - 1).bit_length()
    short = (1 << width) - count
    return [width - 1] * short + [width] * (count - short)


def codes(lengths):
    value, out = 0, {}
    for length in range(1, 17):
        for symbol, own in enumerate(lengths):
            if own == length:
                out[symbol] = (value, length)
                value += 1
        value <<= 1
    return out


def pack_heavy(second, tables=True):
    def pack(data, state):
        bits = BitWriter()
        symbols, slots = flat_code(314), flat_code(15 if second else 14)
        if tables:
            bits.put(len(symbols), 9)
            for length in symbols:
                bits.put(length, 5)
            bits.put(len(slots), 5)
            for length in slots:
                bits.put(length, 4)
        symbols, last_slot, slots = codes(symbols), len(slots) - 1, codes(slots)
        for value, length in pieces(data, 7900 if second else 4000, 60, 3):
            bits.put(*symbols[value if length is None else length + 253])
            if length is None:
                continue
            if value == state.get('last'):
                bits.put(*slots[last_slot])
                continue
            state['last'] = value
            slot = value.bit_length()
            bits.put(*slots[slot])
            if slot:
                bits.put(value - (1 << (slot - 1)), slot - 1)
        return bits.data()
    return pack


def record(number, data, mode=0, flags=0, packed=None, middle=None):
    packed = data if packed is None else packed
    head = b'TR' + struct.pack('>HHHHHBBHH', number, 0, len(packed), len(data) if middle is None else middle, len(data), flags, mode,
                               sum(data) & 0xFFFF, crc16(packed))
    return head + struct.pack('>H', crc16(head)) + packed


def archive(records, info=0, kind=1):
    head = bytearray(52)
    struct.pack_into('>H', head, 6, info)
    struct.pack_into('>H', head, 46, kind)
    head = bytes(head[:50])
    return b'DMS!' + head + struct.pack('>H', crc16(head)) + b''.join(records)


def cylinder(number):
    """Text-like bytes with runs, repeats and $90, different on every cylinder."""
    chance = random.Random(number)
    words = [bytes(chance.randrange(256) for _ in range(chance.randrange(3, 40))) for _ in range(24)] + [b'\x90', b'\x00' * 300, b'A' * 9]
    out = b''
    while len(out) < SIZE:
        out += chance.choice(words)
    return out[:SIZE]


CYLINDERS = [cylinder(number) for number in range(3)]


class DmsTests(unittest.TestCase):
    def disk(self, packer, mode, flags=0, keep=False, runs=True):
        """An archive whose first cylinders are packed by `packer`, the others empty; and the image it must give."""
        records, state = [], {}
        for number, data in enumerate(CYLINDERS):
            middle = run_lengths(data) if runs else data
            if not keep:
                state = {}
            packed = packer(middle, state)
            records.append(record(number, data, mode, flags | (1 if keep else 0), packed, len(middle)))
        empty = run_lengths(bytes(SIZE))
        records += [record(number, bytes(SIZE), 1, 0, empty, len(empty)) for number in range(3, 80)]
        return archive(records), b''.join(CYLINDERS) + bytes(SIZE * 77)

    def test_the_crc(self):
        self.assertEqual(crc16(b'123456789'), 0xBB3D)

    def test_every_mode(self):
        for name, packer, mode, flags, runs in (('none', lambda data, state: data, 0, 0, False), ('SIMPLE', lambda data, state: data, 1, 0, True),
                                                ('QUICK', pack_quick, 2, 0, True), ('MEDIUM', pack_medium, 3, 0, True),
                                                ('DEEP', pack_deep, 4, 0, True), ('HEAVY1', pack_heavy(False), 5, 2, False),
                                                ('HEAVY1 + runs', pack_heavy(False), 5, 6, True), ('HEAVY2', pack_heavy(True), 6, 2, False),
                                                ('HEAVY2 + runs', pack_heavy(True), 6, 6, True)):
            with self.subTest(mode=name):
                blob, image = self.disk(packer, mode, flags, runs=runs)
                self.assertEqual(unpack(blob), image)

    def test_what_runs_on_from_one_track_to_the_next(self):
        blob, image = self.disk(pack_deep, 4, keep=True)
        self.assertEqual(unpack(blob), image)
        blob, image = self.disk(pack_heavy(True), 6, 6, keep=True)
        self.assertEqual(unpack(blob), image)

    def test_the_deep_tree_keeps_its_order_past_its_halving(self):
        tree, chance = amiga_dms._DeepTree(), random.Random(7)
        for _ in range(70000):
            tree.used(min(313, int(chance.expovariate(0.05))))
        self.assertLess(tree.freq[tree.ROOT], tree.FULL + 1)
        self.assertEqual(tree.freq[:-1], sorted(tree.freq[:-1]))
        for node, child in enumerate(tree.son):
            self.assertEqual(tree.parent[child], node)
            if child < tree.NODES:
                self.assertEqual(tree.freq[node], tree.freq[child] + tree.freq[child + 1])

    def plain(self, **changes):
        return [record(number, bytes(SIZE)) for number in range(80)]

    def refused(self, blob, reason):
        with self.assertRaises(DmsError) as caught:
            unpack(blob)
        self.assertIn(reason, str(caught.exception))

    def test_the_texts_beside_the_disk_are_left_out(self):
        records = [record(0xFFFF, b'A banner'), record(0, bytes(1024))] + self.plain() + [record(80, b'FILE_ID.DIZ')]
        self.assertEqual(unpack(archive(records)), bytes(SIZE * 80))

    def test_what_is_refused_by_name(self):
        self.refused(b'DMS', 'no DMS')
        self.refused(archive(self.plain(), info=2), 'encrypted')
        self.refused(archive(self.plain(), info=0x10), 'high-density')
        self.refused(archive(self.plain(), info=0x20), 'no Amiga floppy')
        self.refused(archive(self.plain(), kind=7), 'no Amiga floppy')
        self.refused(archive(self.plain()[:40]), 'only a part')
        self.refused(archive([record(0, bytes(SIZE), mode=9)]), 'unknown packing')
        self.refused(archive(self.plain() + [record(4, bytes(SIZE))]), 'twice')

    def test_a_changed_byte_is_refused_wherever_it_is(self):
        blob = archive(self.plain())
        for at, reason in ((20, 'header of the DMS'), (60, 'track header'), (200, 'track 0')):
            changed = bytearray(blob)
            changed[at] ^= 1
            self.refused(bytes(changed), reason)
        self.refused(blob[:-1], 'cut short')
        wrong = bytearray(record(0, bytes(SIZE)))                    # right CRCs around a wrong sum of the unpacked track
        wrong[14:16] = b'\x12\x34'
        wrong[18:20] = struct.pack('>H', crc16(bytes(wrong[:18])))
        self.refused(archive([bytes(wrong)]), 'once unpacked')

    def test_a_damaged_stream_is_refused_and_never_loops(self):
        chance = random.Random(1)
        for mode in range(1, 7):
            noise = bytes(chance.randrange(256) for _ in range(3000))
            self.refused(archive([record(0, bytes(range(256)) * 44, mode, 6, noise, 9000)]), 'track 0')

    def test_a_dms_is_a_disk_like_the_others(self):
        blob, image = self.disk(pack_quick, 2)
        disk = read_disk(blob, 'Game (Disk 1 of 2).dms')
        self.assertEqual((disk.format, disk.image, disk.density), ('dms', image, 'DD'))
        with self.assertRaisesRegex(DiskError, 'x.dms: .*only a part'):
            read_disk(archive(self.plain()[:3]), 'x.dms')


if __name__ == '__main__':
    unittest.main()
