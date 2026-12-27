"""read_pad.py <libretro_gamepad.so> (started by read_pad.sh): each button, axis and hat of the copy, as rr_player_pads_poll then GridPad give them."""
import sys, time, os
H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [H, os.path.join(H, '../../..')]
sys.dont_write_bytecode = True
from unittest.mock import MagicMock
for m in ('PIL', 'PIL.Image'): sys.modules.setdefault(m, MagicMock())
import virtual_pad as pad
from retrorecomp.player_gamepad import Controller
from retrorecomp.front_end import GridPad
time.sleep(0.5)
print(os.popen('ls -la /dev/input; grep -A9 test.pad /proc/bus/input/devices').read())
c = Controller(sys.argv[1]); g = GridPad(); t = 0.0
def turn(n=6):
    global t; seen = []; mask = None
    for _ in range(n):
        time.sleep(0.02); t += 0.05; p = c.poll(); mask = p; seen += g.update(p, t)
    return mask[0], seen
print('rest', c.poll()); print('rest', turn())
names = dict(a=304, b=305, x=307, y=308, lb=310, rb=311, l2=312, r2=313, select=314, start=315, l3=317, r3=318)
for name, code in names.items():
    extra = {'l2': [(3, 10, 255)], 'r2': [(3, 9, 255)]}.get(name, [])
    pad.report((4, 4, 0x90000 + code), (1, code, 1), *extra); down = turn(); pad.report((1, code, 0), *[(a, b, 0) for a, b, _ in extra]); up = turn()
    print(f'{name:7} down {down[0][0]:#x} {down[1]}   up {up[0][0]:#x} {up[1]}')
for name, axis, v, rest in (('left', 0, 0, 128), ('right', 0, 255, 128), ('up', 1, 0, 128), ('down', 1, 255, 128), ('hat left', 16, -1, 0), ('hat right', 16, 1, 0), ('hat up', 17, -1, 0), ('hat down', 17, 1, 0)):
    pad.report((3, axis, v)); down = turn(); pad.report((3, axis, rest)); up = turn()
    print(f'{name:9} {down}   {up}')
