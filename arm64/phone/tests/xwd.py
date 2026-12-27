"""xwd.py <out.png>: the X window dump on stdin as a PNG."""
import struct
import sys

from PIL import Image

dump = sys.stdin.buffer.read()
head = struct.unpack('>25I', dump[:100])          # header size, ..., width, height, ..., bytes per line, ..., colours
Image.frombuffer('RGB', (head[4], head[5]), dump[head[0] + head[19] * 12:], 'raw', 'BGRX', head[12], 1).save(sys.argv[1])
