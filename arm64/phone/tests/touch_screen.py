"""touch_screen.py: a hidden Xorg with a touch screen of ten fingers made by uinput (root; started by touch_pad.sh). Importing it starts both, and openbox."""
import fcntl, os, re, struct, subprocess, sys, time
S, OPENBOX = sys.argv[1], os.path.join(os.path.dirname(os.path.abspath(__file__)), '../openbox.xml'); H = os.path.dirname(os.path.abspath(__file__)); size = [1600, 720]
UI = lambda number, size=4: 0x40000000 | size << 16 | ord('U') << 8 | number
NAMES = {304: 'A', 305: 'B', 307: 'X', 308: 'Y', 310: 'L1', 311: 'R1', 314: 'BACK', 315: 'START', 316: 'HOME'}
failed = []


def node(name):
    for block in open('/proc/bus/input/devices').read().split('\n\n'):
        if f'Name="{name}"' in block: return '/dev/input/' + re.search(r'event\d+', block)[0]


def device(name, touch):
    """A touch screen with ten slots, or a pad."""
    f = os.open('/dev/uinput', os.O_WRONLY | os.O_NONBLOCK)
    for event in (1, 3): fcntl.ioctl(f, UI(100), event)
    fcntl.ioctl(f, UI(101), 330 if touch else 304)
    axes = {0: 32767, 1: 32767, 0x2f: 9, 0x35: 32767, 0x36: 32767, 0x39: 65535} if touch else {0: 255, 1: 255}
    for axis, high in axes.items(): fcntl.ioctl(f, UI(103), axis); fcntl.ioctl(f, UI(4, 28), struct.pack('Hxxiiiiii', axis, 0, 0, high, 0, 0, 0))
    if touch: fcntl.ioctl(f, UI(110), 1)
    fcntl.ioctl(f, UI(3, 92), struct.pack('HHHH80sI', 3, 1, 1, 1, name.encode(), 0)); fcntl.ioctl(f, 0x5501); return f


def send(f, *events):
    os.write(f, b''.join(struct.pack('qqHHi', 0, 0, *event) for event in (*events, (0, 0, 0))))


screen, track = device('Test touch screen', True), 0


def finger(slot, x, y, down=False):
    """x, y in the screen's pixels; the display maps the touch screen on the whole screen as it is now."""
    global track
    track += down; at = (int(x * 32767 / size[0]), int(y * 32767 / size[1]))
    send(screen, (3, 0x2f, slot), *([(3, 0x39, track)] if down else []), (3, 0x35, at[0]), (3, 0x36, at[1]), (1, 330, 1), (3, 0, at[0]), (3, 1, at[1]))


def up(slot, last=True): send(screen, (3, 0x2f, slot), (3, 0x39, -1), *([(1, 330, 0)] if last else []))


class Read:
    """What the made pad says, as « A+ » and « y-1 »."""
    def __init__(self): self.f = os.open(node('Retro-Recomp touch pad'), os.O_RDONLY | os.O_NONBLOCK)

    def said(self):
        out = []
        while True:
            try: data = os.read(self.f, 24 * 64)
            except BlockingIOError: return ' '.join(out)
            for *_, kind, code, value in struct.iter_unpack('qqHHi', data):
                if kind == 1: out.append(NAMES.get(code, str(code)) + '-+'[value])
                if kind == 3: out.append({16: 'x', 17: 'y'}.get(code, f'axis{code}') + str(value))


def shot(name): subprocess.run(f'xwd -root -silent | python3 -I {H}/xwd.py {S}/{name}.png', shell=True, check=True)
def same(name, wanted, got):
    if wanted != got: failed.append(name)
    print(f'{"ok  " if wanted == got else "BAD "} {name}: {got}' + ('' if wanted == got else f'   wanted {wanted}'), flush=True)


def turn(w, h): subprocess.run(['xrandr', '-s', f'{w}x{h}'], check=True); size[:] = w, h; time.sleep(2.5)
def end(): print(f'FAILED {failed}' if failed else 'ALL OK'); sys.exit(bool(failed))
def wait(seconds, test):
    for _ in range(int(seconds * 10)):
        if test(): return True
        time.sleep(.1)
    return False
def window():
    """The game's window: its place and size, and its states."""
    text = subprocess.run("w=$(xprop -root _NET_ACTIVE_WINDOW | grep -o '0x[0-9a-f]*'); xwininfo -id $w; xprop -id $w _NET_WM_STATE", shell=True, capture_output=True, text=True).stdout
    get = lambda word: int(re.search(word + r':\s+(-?\d+)', text)[1])
    return (get('Absolute upper-left X'), get('Absolute upper-left Y'), get('Width'), get('Height')), ' '.join(re.findall('MAXIMIZED_HORZ|FULLSCREEN', text))


open(S + '/xorg.conf', 'w').write(f'''Section "ServerFlags"\nOption "AutoAddDevices" "false"\nEndSection
Section "Device"\nIdentifier "d"\nDriver "dummy"\nVideoRam 64000\nEndSection
Section "Monitor"\nIdentifier "m"\nHorizSync 5-1000\nVertRefresh 5-200\nModeline "1600x720" 80 1600 1640 1680 1720 720 723 726 760\nModeline "720x1600" 80 720 740 760 800 1600 1603 1606 1660\nEndSection
Section "Screen"\nIdentifier "s"\nDevice "d"\nMonitor "m"\nDefaultDepth 24\nSubSection "Display"\nDepth 24\nModes "1600x720" "720x1600"\nVirtual 1600 1600\nEndSubSection\nEndSection
Section "InputDevice"\nIdentifier "t"\nDriver "evdev"\nOption "Device" "{node('Test touch screen')}"\nEndSection
Section "ServerLayout"\nIdentifier "l"\nScreen "s"\nInputDevice "t" "SendCoreEvents"\nEndSection\n''')
run = lambda *a, log, **k: subprocess.Popen(a, stdout=open(f'{S}/{log}.log', 'w'), stderr=subprocess.STDOUT, **k)
run('/usr/lib/xorg/Xorg', ':67', '-config', S + '/xorg.conf', '-logfile', S + '/xorg-server.log', '-noreset', '-ac', '-nolisten', 'tcp', '-novtswitch', '-sharevts', log='x')
assert wait(10, lambda: subprocess.run('xset q', shell=True, capture_output=True).returncode == 0), 'no Xorg: ' + S + '/xorg-server.log'
subprocess.run(['xrandr', '-s', '1600x720']); run('openbox', '--config-file', OPENBOX, log='openbox'); time.sleep(1)
