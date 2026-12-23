"""authored_sms.py <out.sms>: a small authored Master System program that draws and sounds (no game data).

VRAM is filled by a 16-bit linear generator (tiles, map and sprites are all noise), the picture then scrolls with the frame count,
the colours turn and the PSG's three tones, noise and volumes follow the frame count and both controllers."""
import hashlib, sys
rom = bytearray([0] * 0x8000)
def put(a, *parts):
    b = b''.join(bytes.fromhex(p) for p in parts); rom[a:a + len(b)] = b; return a + len(b)
put(0x0000, 'F3 ED56 C30001')
put(0x0038, 'F5 DBBF 3A00C0 3C 32 00C0 F1 FB ED4D')          # frame interrupt: ack, (C000)++
put(0x0066, 'ED45')
put(0x0100,
    '31F0DF', 'AF 3200C0',
    '210002 0616 0EBF EDB3',                               # 11 VDP registers from the table (OTIR, 22 bytes)
    'AF D3BF 3EC0 D3BF',                                   # colour RAM at 0
    '0620 78 07 A8 E63F D3BE 10F8',                        # 32 colours: B -> (B rot) xor B, 6 bits
    'AF D3BF 3E40 D3BF',                                   # VRAM write at 0
    '21E1AC 010040',                                       # HL = seed, BC = 16384
    '29 3004 7D EE2D 6F 7C AD D3BE 0B 78 B1 20F1',         # HL <<= 1 (xor 2D on carry); out H xor L; until BC = 0
    '3EE0 D3BF 3E81 D3BF FB',                              # register 1: display, frame interrupt
    )
main = 0x0100
while rom[main:main + 5] != bytes.fromhex('3E81D3BFFB'): main += 1
main += 5
end = put(main,
    '76 3A00C0 47',                                        # HALT; B = frame
    'D3BF 3E88 D3BF', '78 0F D3BF 3E89 D3BF',              # scroll X = frame, Y = frame rotated right
    '78 E61F D3BF 3EC0 D3BF 78 D3BE',                      # one colour a frame
    'DBDC 4F DBDD A9 4F 3201C0',                           # both controllers into C
    '78 E60F F680 D37F 79 A8 E63F D37F',                   # tone 0 = frame, pads xor frame
    '78 0F E60F F6A0 D37F 78 2F E63F D37F',                # tone 1
    '79 E60F F6C0 D37F 78 E63F D37F',                      # tone 2
    '78 E607 F6E0 D37F',                                   # noise mode
    '3E92 D37F 78 E607 F6B0 D37F 3ED4 D37F 79 E603 F6F4 D37F')   # four volumes
back = main - (end + 2)
assert -128 <= back < 0
put(end, '18', f'{back & 0xFF:02X}')
put(0x0200, '2680 A081 FF82 FF83 FF84 FF85 FB86 0087 0088 0089 FF8A')
rom[0x7FF0:0x7FF8] = b'TMR SEGA'
total = sum(rom[:0x7FF0]) & 0xFFFF
rom[0x7FFA:0x8000] = bytes([total & 255, total >> 8, 1, 0, 0, 0x4C])
open(sys.argv[1], 'wb').write(rom); print(len(rom), hashlib.sha256(rom).hexdigest())
