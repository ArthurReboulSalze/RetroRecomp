"""pad_window.py <case> <seconds> <folder> (started by pad_window.sh): the real window on a hidden screen; the virtual pad pressed as a phone does it, the button by
evdev and Android's double by a key. Prints what the window was told of each press and whether its picture changed."""
import ctypes as C, os, subprocess, sys, time
from PIL import Image, ImageChops
import virtual_pad as pad
case, S = sys.argv[1], sys.argv[3] + '/'; XWD = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'xwd.py')
x = C.CDLL('libX11.so.6'); t = C.CDLL('libXtst.so.6'); x.XOpenDisplay.restype = C.c_void_p; d = C.c_void_p(x.XOpenDisplay(b':66'))
def key(code, down): t.XTestFakeKeyEvent(d, code, down, 0); x.XFlush(d)
def shot(name):
    subprocess.run(f'xwd -root -silent -display :66 | python3 -I {XWD} {S}{case}-{name}.png', shell=True, check=True); return Image.open(f'{S}{case}-{name}.png').convert('RGB')
def press(events, back, double, hold=0.2):
    pad.report(*events)
    if double: time.sleep(0.01); key(double, 1)
    time.sleep(hold); pad.report(*back)
    if double: time.sleep(0.01); key(double, 0)
    time.sleep(1.2)
def focus(): return subprocess.run('xdotool getwindowfocus getwindowname', shell=True, capture_output=True, text=True).stdout.strip()
B = lambda c: ([(1, c, 1)], [(1, c, 0)])
time.sleep(float(sys.argv[2])); print(case, 'focus:', focus()); last = shot('0')
EVENTS = S + 'pad-events.txt'
def said():
    try: text = open(EVENTS).read()
    except OSError: text = ''
    open(EVENTS, 'w').close(); return text.split()
def turn(title, names=None):
    global last; print('--', title); said()
    for name, args in (('r2', ([(1, 313, 1), (3, pad.R2, 255)], [(1, 313, 0), (3, pad.R2, 0)], pad.R2_KEY)), ('hat up', ([(3, 17, -1)], [(3, 17, 0)], 111)), ('hat down', ([(3, 17, 1)], [(3, 17, 0)], 116)), ('stick down', ([(3, 1, 255)], [(3, 1, 128)], 116)),
                       ('l2', ([(1, 312, 1), (3, pad.L2, 255)], [(1, 312, 0), (3, pad.L2, 0)], pad.R2_KEY)), ('rb', (*B(311), 8)), ('lb', (*B(310), 8)), ('a', (*B(304), 8)), ('start', (*B(315), 8)), ('hat right', ([(3, 16, 1)], [(3, 16, 0)], 114)), ('b', (*B(305), 8)), ('start again', (*B(315), 8))):
        if names and name not in names: continue
        press(*args); now = shot(name.replace(' ', '-')); box = ImageChops.difference(last, now).getbbox(); print(f'{name:11} window got {said()}  changed {box}'); last = now
turn('pad there from the start')
pad.destroy(); time.sleep(4); print('-- no pad: the keyboard down arrow'); key(116, 1); time.sleep(.1); key(116, 0); time.sleep(1); now = shot('arrow'); print('changed', ImageChops.difference(last, now).getbbox()); last = now
pad.create(); time.sleep(5); turn('pad gone, then back', ('r2', 'hat up', 'rb', 'lb'))
xev = subprocess.Popen(f'stdbuf -oL xev -display :66 -event keyboard -event focus > {S}xev.txt', shell=True); time.sleep(3); print('-- another window in front (as a game):', focus())
at = len(open(S + 'xev.txt').read()); press(*B(311), 8); press([(3, 17, 1)], [(3, 17, 0)], 116); t2 = open(S + 'xev.txt').read()[at:]
print('\n'.join(l for l in t2.splitlines() if 'event' in l or 'keycode' in l or 'mode' in l)); print('window got', said())
