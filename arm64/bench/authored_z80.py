"""authored_z80.py <tree> <folder>: one small authored program per machine of the Z80 chain, no game data. Each draws and sounds."""
import hashlib, subprocess, sys
from pathlib import Path
tree, out = Path(sys.argv[1]).resolve(), Path(sys.argv[2]); out.mkdir(parents=True, exist_ok=True)
sys.path[:0] = [str(tree), str(tree / 'tools')]
def put(name, data):
    (out / name).write_bytes(data); print(name, len(data), hashlib.sha256(data).hexdigest()[:16])

here = Path(__file__).parent                                                     # Game Gear: the Master System program, region 6
subprocess.run([sys.executable, str(here / 'authored_sms.py'), str(out / 'authgg.gg')], check=True, stdout=subprocess.DEVNULL)
rom = bytearray((out / 'authgg.gg').read_bytes()); rom[0x7FFF] = 0x6C; put('authgg.gg', bytes(rom))

from tools import coleco_authored, sg1000_player_selftest, msx_fm_cart, zxs_tape_selftest as tape
put('authsg.sg', sg1000_player_selftest.authored_cartridge())
put('authcv.col', coleco_authored.authored_cartridge()); put('authcv-bios.rom', coleco_authored.authored_bios())
put('authmsx.rom', msx_fm_cart.image(True))
code = tape.spin().replace(b'\xE6\x07', b'\xE6\x17')                             # bit 4 too: the beeper turns with the border
put('authzx.tap', tape.basic_loader() + tape.header(3, 'game', len(code), tape.LOAD_AT, 0x8000) + tape.block(0xFF, code))

from tests.test_cpc_disk import image
basic = b'\r\n'.join((b'10 MODE 0:T=0', b'20 T=(T+1) MOD 600:X=(T*37) MOD 640:Y=(T*53) MOD 400', b'30 PLOT X,Y,T MOD 16:DRAW 639-X,Y,(T+JOY(0)) MOD 16',
    b'40 SOUND 1,100+(T MOD 200),10,12:SOUND 2,300-(T MOD 100),10,10,0,0,T MOD 8', b'50 INK T MOD 16,T MOD 27', b'60 GOTO 20', b'')) + b'\x1A'
disk, old = image((('DISC', 'BAS', None, False),)), b'10 PRINT "HI"\r\n'
assert disk.count(old) == 1 and len(basic) <= 512
put('authcpc.dsk', disk.replace(old + bytes(512 - len(old)), basic.ljust(512, b'\0')))
