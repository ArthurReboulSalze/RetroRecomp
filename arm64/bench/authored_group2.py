"""authored_group2.py <tree> <folder>: small authored programs of the Game Boy, Game Boy Color, NES (MMC3 and VRC7), PC Engine and MSX2. No game data.
GB / GBC extend the program of native/gb_machine_checks.c; the NES one is the MMC3 interrupt program of native/nes_ppu_checks.c, taken from the file
and given tiles, colours, sound and battery RAM; the PC Engine's is tools/pce_snapshot_rom.py; the MSX2's is tools/msx_reference.py's V9938 one, kept moving."""
import hashlib, re, subprocess, sys, tempfile
from pathlib import Path
tree, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
sys.path[:0] = [str(tree), str(tree / 'tools')]
H = bytes.fromhex
def put(name, data):
    (out / name).write_bytes(data); print(name, len(data), hashlib.sha256(data).hexdigest())

def game_boy(colour, double=True, start=0x150):
    rom = bytearray(b'\xFF' * 0x10000); rom[0x38] = 0xC9; rom[0x104:0x150] = bytes(0x4C)        # not NOPs: the translator would make bodies of them
    def at(where, text): b = H(text); rom[where:where + len(b)] = b; return where + len(b)
    at(0x40, 'C30002'); at(0x50, 'C31002'); at(0x58, 'C32002'); at(0x100, f'00C3{start & 255:02X}{start >> 8:02X}')
    for where, low in ((0x200, '82'), (0x210, '83'), (0x220, '84')): at(where, f'F5F0{low}3CE0{low}F1D9')     # vertical blank, timer, serial: count
    rom[0x134:0x13E] = b'AUTHOREDGB'; rom[0x143] = 0x80 if colour else 0
    rom[0x147] = 0x1B if colour else 0x03; rom[0x148], rom[0x149] = 1, 2                                      # MBC5 / MBC1, RAM and battery; 64 KiB; 8 KiB
    p = at(start, 'F331FEFF' '3E0AEA0000' '3E80E0263E77E0243EFFE025' '3EF0E012E017E021' '3E00E040')            # stack, RAM on, sound on, screen off
    p = at(p, '210080' '7DAC0722CB6C28F8' '2100FE' '7D07227DFEA020F8' '3EE4E047E0483E1BE049')                   # tiles and map, sprites, greys
    if colour:
        for port in ('68', '6A'): p = at(p, f'3E80E0{port}0640' f'78E0{int(port, 16) + 1:02X}0520FA')           # both palette memories
        p = at(p, '3E01E04F' '210098' '7D227CFE9C20F9' 'AFE04F')                                                # attributes: palette, bank, flips
    p = at(p, '3E05E0073E07E0FF' '3E93E040AFE00F')
    if colour and double: p = at(p, '3E01E04D1000')                                                                       # double speed
    p = at(p, 'FB'); loop = p
    p = at(p, 'F08047878780C611E0804F' '26C0697126A06971' 'F082E60FF680676971')                                 # x = 5x+17; work, cartridge and video RAM
    p = at(p, '79E043' '3E10E000F0002FE60FE042' '79E013F680E01479E0223E80E023')                                 # scroll, the pad, two channels
    p = at(p, '79E60320013CEA0020CD0040' 'F3FB7600' f'C3{loop & 255:02X}{loop >> 8:02X}')                        # one of banks 1 to 3 called; HALT
    for bank in range(4): at(bank * 0x4000 + (0x4000 if not bank else 0) if bank else 0x0300, f'3E{bank * 37:02X}81E0183E87E019C9')
    rom[0x14D] = (-sum(rom[0x134:0x14D]) - 0x19) & 255
    return bytes(rom)
put('authgb.gb', game_boy(False)); put('authgbc.gbc', game_boy(True)); put('authgbc1.gbc', game_boy(True, False))      # the second one at single speed
# Those two run over their own interrupt handlers at 200h and end in memory that is no code: kept, as they make the interpreter work. The corrected one:
put('authgbc2.gbc', game_boy(True, True, 0x400))

source = (tree / 'native/nes_ppu_checks.c').read_text(encoding='utf-8')
text = source[source.index('static uint8_t *irq_bank;'):source.index('static uint64_t irq_history')]
def swap(old, new):
    global text
    assert text.count(old) == 1, (old, text.count(old)); text = text.replace(old, new)
swap('b3(0x8D,0x4015);', 'b2(0xA9,0x0F);b3(0x8D,0x4015);b2(0xA9,0x80);b3(0x8D,0xA001);')
fill = lambda high, low, y, more='': (f'b2(0xA9,{high});b3(0x8D,0x2006);b2(0xA9,{low});b3(0x8D,0x2006);b2(0xA2,0);b2(0xA0,{y});'
    '{const unsigned page=irq_at;b2(0x84,0x15);b3(0xBD,0xF000);b2(0x45,0x15);b3(0x8D,0x2007);b1(0xE8);back(0xD0,page+2);b1(0x88);back(0xD0,page);}')
swap('b2(0xA2,0);{const unsigned fill', fill(0, 0, 32) + fill(0x20, 0, 8) +
     'b2(0xA9,0x3F);b3(0x8D,0x2006);b2(0xA9,0);b3(0x8D,0x2006);b2(0xA2,0);{const unsigned c=irq_at;b3(0xBD,0xF040);b3(0x8D,0x2007);b1(0xE8);b2(0xE0,32);back(0xD0,c);}'
     'b2(0xA2,0);{const unsigned fill')
swap('irq_at=NEXT;', 'if(irq_at>NEXT)irq_at=0x10000;else irq_at=NEXT;')
swap('RR_ACTION(15)', 'RR_ACTION(15) b3(0x20,NEXT);b2(0x29,0x0F);b1(0xAA);b3(0x20,NEXT);b3(0x9D,0x4000);b3(0x20,NEXT);b1(0xAA);b3(0x20,NEXT);b3(0x9D,0x6000);')
with tempfile.TemporaryDirectory() as t:
    c = Path(t) / 'm.c'
    c.write_text('#include <stdint.h>\n#include <stdio.h>\n' + re.search(r'^static uint32_t next_value.*$', source, re.M)[0].replace('static uint32_t', 'static uint32_t seed=0x51f0a3c5u;static uint32_t', 1) + '\n' + text +
        'int main(void){static uint8_t rom[16+65536]={78,69,83,26,4,0,0x42};for(unsigned i=16;i<sizeof rom;i++)rom[i]=0xea;uint8_t*b=rom+16+7*8192;irq_program(b);'
        'if(irq_at>0xE800)return 1;for(unsigned i=0;i<2048;i++)b[0x1000+i]=(uint8_t)(next_value()>>13);fwrite(rom,1,sizeof rom,stdout);return 0;}')
    subprocess.run(['gcc', '-o', t + '/m', str(c)], check=True)
    put('authnes.nes', subprocess.run([t + '/m'], check=True, stdout=subprocess.PIPE).stdout)

def vrc7():
    """Mapper 85: six FM channels, the scanline interrupt; each interrupt writes one (register, value) pair, scrolls and changes a colour emphasis."""
    prg, code, marks, org = bytearray(b'\xEA' * 0x8000), bytearray(), {}, 0xE000
    def w(value, address): code.extend((0xA9, value, 0x8D, address & 255, address >> 8))
    code += H('78D8A2FF9A'); w(0, 0x2000); w(0, 0x2001); w(0, 0x4015); w(0x40, 0x4017); w(0x80, 0xE000)
    for _ in range(2): code += H('2C022010FB')
    for bank, address in ((0, 0xA000), (1, 0xA010), (2, 0xB000), (3, 0xB010), (4, 0xC000), (5, 0xC010), (6, 0xD000), (7, 0xD010)): w(bank, address)
    for high, pages in ((0x00, 32), (0x20, 8)):
        w(high, 0x2006); w(0, 0x2006); code += bytes((0xA2, 0, 0xA0, pages)) + H('8415BD00F045158D0720E8D0F588D0F0')
    w(0x3F, 0x2006); w(0, 0x2006); code += H('A200BD40F08D0720E8E020D0F5')
    w(0x1E, 0x2001); w(200, 0xE010); w(3, 0xF000); code += b'\x58'; here = org + len(code); code += bytes((0xE6, 0x31, 0x4C, here & 255, here >> 8))
    irq = org + len(code)
    code += H('488A48' 'E630A530297F0AAA' 'BD00F28D1090' 'EAEAEAEA' 'BD01F28D3090' '8D0520A5308D0520' 'A530290809 1E8D0120'.replace(' ', '') + '8D10F0' '68AA6840')
    prg[0x6000:0x6000 + len(code)] = code; assert len(code) < 0xF00
    seed = 0x51F0A3C5
    def noise():
        nonlocal seed
        seed ^= seed << 13 & 0xFFFFFFFF; seed ^= seed >> 17; seed ^= seed << 5 & 0xFFFFFFFF; return seed >> 13 & 255
    prg[0x7000:0x7100] = bytes(noise() for _ in range(256))
    pairs = [(r, noise()) for r in range(8)]                                         # the player's own instrument, then notes on the six channels
    while len(pairs) < 128:
        ch = noise() % 6; pairs += [(0x30 + ch, noise() & 0xF7), (0x10 + ch, noise()), (0x20 + ch, 0x10 | noise() & 0x2F)]
    prg[0x7200:0x7300] = bytes(v for pair in pairs[:128] for v in pair)
    rti = org + len(code) - 1
    prg[0x7FFA:0x8000] = bytes((rti & 255, rti >> 8, 0, 0xE0, irq & 255, irq >> 8))
    return b'NES\x1a' + bytes((2, 0, 0x50, 0x50)) + bytes(8) + bytes(prg)
put('authvrc7.nes', vrc7())

import pce_snapshot_rom, msx_reference as msx
put('authpce.pce', pce_snapshot_rom.build_rom())

image = bytearray(msx.cartridge_msx2_commands()); tail = H('7618FD'); start = image.index(H('3EA53230E0') + tail, 0x10) + 5
A = H('3A40E0')
body = H('3E07D3A03EB8D3A13E08D3A03E0FD3A1'); loop = msx.INIT + (start - 0x10) + len(body)
body += H('2140E034' '7ED3993E97D399') + msx._vdp_reg(17, 32)
for v in (0, 0, 0, 0, 'A', 0, 'A', 0, 40, 0, 30, 0, 'A', 0, 0x83): body += (A if v == 'A' else bytes((0x3E, v))) + H('D39B')       # LMMV XOR where the counter says
wait = msx._status(2) + H('1F38'); body += wait + bytes([-(len(wait) + 1) & 255])
body += H('3E00D3A0' '3A40E0D3A1' '3E0ED3A0DBA2E60FD3993E87D399')                      # a tone; the joystick on the backdrop colour
body += A + H('E60FD3993E90D399') + A + H('E677D39A') + A + H('0FE607D39A')            # one palette entry
body += msx._vdp_reg(15, 0) + H('060010FE10FE') + bytes((0xC3, loop & 255, loop >> 8))
image[start:start + len(body)] = body
put('authmsx2.rom', bytes(image))
