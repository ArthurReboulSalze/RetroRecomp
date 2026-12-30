"""touch_gun.py <folder> <game> (started by touch_pad.sh gun): a light-gun game under a finger. The finger that aims has no crosshair, while it is down nor after it; the
pad drawn on the screen has one as soon as its cross moves it, and so has a mouse (the proof that this test sees one)."""
import os, subprocess, sys, time
from touch_screen import S, end, finger, node, run, same, shot, up, wait, window
from PIL import Image
GAME = sys.argv[2]; ARM = 13


def crosshair(name):
    """Where a red cross stands in the picture just taken: its middle, None without one. Its arms are 16 pixels long on this screen."""
    shot(name); picture = Image.open(f'{S}/{name}.png').convert('RGB'); at = picture.load(); w, h = picture.size
    red = {(x, y) for y in range(h) for x in range(w) if at[x, y] == (255, 0, 0)}
    found = [(x, y) for x, y in red if all((x + i, y) in red and (x, y + i) in red for i in range(-ARM, ARM + 1))]
    return (sum(x for x, _ in found) // len(found), sum(y for _, y in found) // len(found)) if found else None


def near(at, x, y): return at is not None and abs(at[0] - x) < 8 and abs(at[1] - y) < 8
def tap(x, y, hold=.12): finger(0, x, y, True); time.sleep(hold); up(0); time.sleep(.2)


manette = run(S + '/manette', log='manette'); game = run(GAME, log='game', cwd=os.path.dirname(GAME))
assert wait(15, lambda: node('Retro-Recomp touch pad')), 'no pad'
time.sleep(5); name = os.path.basename(GAME); (left, top, w, h), _ = window(); X, Y = left + w // 2, top + h // 3
same('before any finger: the crosshair of the mouse a PC always has (the Android app begins with a finger)', True, crosshair(name + '-0-title') is not None)
if 'NES' in open(S + '/manette.log').read(): tap(1436, 652); time.sleep(8)          # Start, then the first round begins
else: tap(X, Y); time.sleep(4); tap(X, Y); time.sleep(4)
finger(0, X + 60, Y, True); time.sleep(.25); same('a finger aims and shoots: no crosshair', None, crosshair(name + '-1-finger-down'))
finger(0, X - 60, Y + 20); time.sleep(.2); same('it slides', None, crosshair(name + '-2-finger-slides')); up(0); time.sleep(.4)
same('it is lifted: none is left there', None, crosshair(name + '-3-finger-gone'))
finger(0, 164 + 90, 400, True); time.sleep(.35); up(0); time.sleep(.2); padded = crosshair(name + '-4-drawn-pad'); same('the cross of the drawn pad: its crosshair', True, padded is not None); print('  at', padded)
finger(0, 164 + 90, 400, True); time.sleep(.3); up(0); time.sleep(.2); moved = crosshair(name + '-5-drawn-pad-right'); same('it goes to the right', True, bool(padded and moved and moved[0] > padded[0] + 5))
tap(X, Y); same('a finger again: gone', None, crosshair(name + '-6-finger-again'))
subprocess.run(['xdotool', 'mousemove', str(X + 30), str(Y + 30), 'click', '1'], check=True); time.sleep(.4); same('a mouse: its crosshair, under it', True, near(crosshair(name + '-7-mouse'), X + 30, Y + 30))
tap(X, Y); same('and a finger after it: gone', None, crosshair(name + '-8-finger-last'))
same('the game still runs', None, game.poll()); game.terminate(); manette.terminate(); end()
