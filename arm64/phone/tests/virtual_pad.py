"""virtual_pad.py: a pad made by the kernel's uinput (root) that is also a whole keyboard and a mouse, as some Bluetooth pads declare themselves (one was read on
a phone on 23 December 2026). RR_PAD_KIND=ds4: a DualShock 4 instead, as Linux shows one. Importing it creates the pad; report((type, code, value), ...) sends one report."""
import fcntl
import os
import struct

UI = lambda number, size=4: 0x40000000 | size << 16 | ord('U') << 8 | number
PAD = [304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 317, 318]
KEYS = [key for key in range(1, 249) if key not in (84, 195, 196, 197, 198, 199)] + [256, 272, 273, 274, 275, 276] + list(range(0x161, 0x1ba)) + list(range(0x240, 0x252)) + list(range(0x260, 0x266))
# axis: (rest, lowest, highest, flat); 9 and 10 the triggers, 16 and 17 the direction hat
AXES = {0: (128, 0, 255, 15), 1: (128, 0, 255, 15), 2: (128, 0, 255, 15), 5: (128, 0, 255, 15), 9: (0, 0, 255, 15), 10: (0, 0, 255, 15),
        16: (0, -1, 1, 0), 17: (0, -1, 1, 0), 32: (0, 0, 896, 0)}
IDENTITY, R2, L2, R2_KEY = (5, 0xffff, 0, 0, b'Retro-Recomp test pad', 0), 9, 10, 0      # R2_KEY: Android's double of the triggers, none on the first pad
if os.environ.get('RR_PAD_KIND') == 'ds4':
    KEYS, PAD, IDENTITY, R2, L2, R2_KEY = [], [304, 305, 307, 308, 310, 311, 312, 313, 314, 315, 316, 317, 318], (5, 0x054c, 0x09cc, 0x8100, b'Wireless Controller', 0), 5, 2, 8
    AXES = {**{axis: (128, 0, 255, 0) for axis in (0, 1, 3, 4)}, 2: (0, 0, 255, 0), 5: (0, 0, 255, 0), 16: (0, -1, 1, 0), 17: (0, -1, 1, 0)}
file = None


def create():
    global file
    file = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
    for event in (0, 1, 2, 3, 4, 20):
        fcntl.ioctl(file, UI(100), event)
    for key in KEYS + PAD:
        fcntl.ioctl(file, UI(101), key)
    for wheel in (0, 1, 6, 8):
        fcntl.ioctl(file, UI(102), wheel)
    fcntl.ioctl(file, UI(104), 4)
    for axis, (rest, low, high, flat) in AXES.items():
        fcntl.ioctl(file, UI(103), axis)
        fcntl.ioctl(file, UI(4, 28), struct.pack('Hxxiiiiii', axis, rest, low, high, 0, flat, 0))
    fcntl.ioctl(file, UI(3, 92), struct.pack('HHHH80sI', *IDENTITY))
    fcntl.ioctl(file, 0x5501)


def destroy():
    fcntl.ioctl(file, 0x5502)
    os.close(file)


def report(*events):
    for kind, code, value in events:
        os.write(file, struct.pack('qqHHi', 0, 0, kind, code, value))
    os.write(file, struct.pack('qqHHi', 0, 0, 0, 0, 0))


create()
