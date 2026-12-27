"""touch_pad.py <folder> <game> (started by touch_pad.sh): fingers on the pad drawn by manette; what the made pad says and what the game shows."""
import fcntl, os, signal, subprocess, sys, time
from touch_screen import S, Read, device, end, finger, node, run, same, shot, turn, up, wait, window
GAME = sys.argv[2]
manette = run(S + '/manette', log='manette'); time.sleep(1); same('no game, no pad', None, node('Retro-Recomp touch pad'))
game = run(GAME, log='game', cwd=os.path.dirname(GAME)); assert wait(15, lambda: node('Retro-Recomp touch pad')), 'no pad'
time.sleep(3); read = Read(); told = open(S + '/manette.log').read().strip(); print(told)
# what the two round buttons send to the game: the Game Boys' B is the pad's lower button, as on the real machine
LEFT, RIGHT = 'AB' if any(name in told for name in ('Game Boy', 'Master', 'Gear', 'MSX', 'SG-', 'Coleco', 'Spectrum', 'CPC', 'PC Engine')) else 'BA'
room = (400, 0, 800, 720) if 'Game Boy,' in told or 'Color,' in told else (320, 0, 960, 720)
same('the picture beside the pad', (room, 'MAXIMIZED_HORZ'), window()); shot('lying')
def tap(name, x, y, wanted, hold=.12):
    finger(0, x, y, True); time.sleep(hold); down = read.said(); up(0); time.sleep(.12); same(name, wanted, (down, read.said()))
def buttons(where, cross, face, sides, home):
    (cx, cy), (fx, fy, k) = cross, face
    tap(where + ' up', cx, cy - 90, ('y-1', 'y0')); tap(where + ' right', cx + 90, cy, ('x1', 'x0')); tap(where + ' down-left', cx - 70, cy + 70, ('x-1 y1', 'x0 y0')); tap(where + ' middle of the cross', cx, cy, ('', ''))
    tap(where + ' left button', fx - 72 * k, fy + 20 * k, (LEFT + '+', LEFT + '-')); tap(where + ' right button', fx + 72 * k, fy - 20 * k, (RIGHT + '+', RIGHT + '-'))
    tap(where + ' select', *sides[0], ('BACK+', 'BACK-')); tap(where + ' start', *sides[1], ('START+', 'START-'))
    finger(0, cx + 90, cy, True); time.sleep(.1); finger(1, fx + 72 * k, fy - 20 * k, True); time.sleep(.1); two = read.said(); finger(0, cx - 90, cy); time.sleep(.1); slid = read.said()
    shot(where + '-pressed'); up(0, False); time.sleep(.1); up(1); time.sleep(.1); same(where + ' run, jump, turn', (f'x1 {RIGHT}+', 'x-1', f'x0 {RIGHT}-'), (two, slid, read.said()))
    shot(where + '-before-menu'); tap(where + ' menu', *home, ('HOME+', 'HOME-')); time.sleep(1); shot(where + '-menu'); tap(where + ' menu again', *home, ('HOME+', 'HOME-')); time.sleep(.6)
buttons('lying', (164, 400), (1436, 400, 1), ((160, 652), (1436, 652)), (1548, 58))
subprocess.run('xdotool key F11', shell=True); time.sleep(2.5); same('the game asks for the whole screen: it stays beside the pad', (room, 'MAXIMIZED_HORZ'), window()); tap('and it works', 1508, 380, (RIGHT + '+', RIGHT + '-'))
turn(720, 1600); same('turned: the picture over the pad', ((0, 0, 720, 800), 'MAXIMIZED_HORZ'), window()); shot('standing')
buttons('standing', (172, 1010), (544, 1010, 1.06), ((172, 1330), (544, 1330)), (360, 1330))
turn(1600, 720); same('turned back', (room, 'MAXIMIZED_HORZ'), window()); tap('after turning', 1508, 380, (RIGHT + '+', RIGHT + '-'))
pad = device('Someone\'s pad', False); time.sleep(3); same('a real pad: ours goes, the game has the whole screen', (None, ((0, 0, 1600, 720), 'MAXIMIZED_HORZ')), (node('Retro-Recomp touch pad'), window())); shot('real-pad')
fcntl.ioctl(pad, 0x5502); os.close(pad); ok = wait(5, lambda: node('Retro-Recomp touch pad')); time.sleep(2); same('the real pad gone: ours again', (True, (room, 'MAXIMIZED_HORZ')), (ok, window()))
read = Read(); tap('and it works', 1508, 380, (RIGHT + '+', RIGHT + '-'))
finger(0, 1508, 380, True); time.sleep(.1); game.send_signal(signal.SIGTERM); game.wait(10); time.sleep(2.5); same('the game closed with a finger down: no pad left', None, node('Retro-Recomp touch pad')); up(0); shot('closed')
load = open(f'/proc/{manette.pid}/stat').read().split(); print('processor time of the pad:', (int(load[13]) + int(load[14])) / 100, 's'); manette.terminate(); same('it ends', 0, manette.wait(5))
end()
