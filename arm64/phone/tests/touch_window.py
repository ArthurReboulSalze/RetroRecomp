"""touch_window.py <folder> <converter's source folder> (started by touch_pad.sh): the converter's real window under a finger, at the phone's size, lying then
standing. The finger's places are the drawn ones at 130 %."""
import os, subprocess, sys, time
from touch_screen import S, end, finger, run, same, shot, turn, up, wait, window
SOURCE = sys.argv[2]
os.environ.update(WINIT_X11_SCALE_FACTOR='1.3', RETRO_RECOMP_TURNING_SCREEN='1', RETRO_RECOMP_DATA_DIR=S + '/datas', RETRO_RECOMP_LIBRARY_DIR=S + '/library', https_proxy='http://127.0.0.1:9', http_proxy='http://127.0.0.1:9')
from PIL import Image, ImageChops


def changed(before, after): return ImageChops.difference(*(Image.open(f'{S}/{name}.png').convert('RGB') for name in (before, after))).getbbox()
def tap(x, y, hold=.1): finger(0, x, y, True); time.sleep(hold); up(0); time.sleep(.9)
def slide(x, y, x2, y2, steps=12):
    finger(0, x, y, True)
    for i in range(1, steps + 1): time.sleep(.02); finger(0, x + (x2 - x) * i / steps, y + (y2 - y) * i / steps)
    time.sleep(.05); up(0); time.sleep(.6)


gui = run('python3', '-B', 'RetroRecomp.py', 'gui', log='gui', cwd=SOURCE)
assert wait(25, lambda: 'Retro-Recomp' in subprocess.run('xdotool getwindowfocus getwindowname', shell=True, capture_output=True, text=True).stdout), 'no window'
time.sleep(4); shot('w-lying'); same('lying, the whole screen', (0, 0, 1600, 720), window()[0])
turn(720, 1600); time.sleep(1); shot('w-standing'); same('standing, the whole screen', (0, 0, 720, 1600), window()[0])
P = lambda x, y: (x * 1.3, y * 1.3)
tap(*P(128, 55)); shot('w-games'); same('a tap opens Compiled Games', True, bool(changed('w-standing', 'w-games')))
tap(*P(200, 55)); time.sleep(1); shot('w-front'); same('a tap opens the front-end', True, bool(changed('w-games', 'w-front')))
tap(*P(22, 22)); time.sleep(.5); shot('w-back'); same('its cross goes back', True, bool(changed('w-front', 'w-back')))
tap(*P(56, 55)); shot('w-convert'); tap(*P(455, 115)); time.sleep(.5); shot('w-help'); same('a tap opens the help', True, bool(changed('w-convert', 'w-help'))); slide(360, 1200, 360, 500); shot('w-help-slid'); same('a finger that slides scrolls the help', True, bool(changed('w-help', 'w-help-slid')))
slide(360, 500, 360, 1400); shot('w-help-top'); same('and back to its top', None, changed('w-help', 'w-help-top'))
subprocess.run('xdotool key Escape', shell=True); time.sleep(.8); shot('w-queue'); slide(*P(277, 957), *P(277, 700)); shot('w-log'); same('the handle of the log follows the finger', True, bool(changed('w-queue', 'w-log')))
turn(1600, 720); time.sleep(1); shot('w-lying-again'); same('turned back', (0, 0, 1600, 720), window()[0])
gui.terminate(); end()
