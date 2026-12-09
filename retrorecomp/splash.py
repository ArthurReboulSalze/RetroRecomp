"""The converter's start-up picture (Arthur's 04 quater A and his bounce, 6 December 2026), out of gui.py so that it opens before the
heavy imports (Arthur, 7 December 2026: the picture stood still a few seconds before it moved).

`early_start` is called by RetroRecomp.py before anything heavy when the window is what starts: it opens Tk and the picture with
only Tk, Pillow and a few light modules, then `EarlyStart.preload` imports the converter while the picture moves, from the beats
splash_tick gives at each module looked for, as the window's build (gui.launch) does after it. Measured on the maintainer's PC,
from source on a hidden desktop, three runs each (7 December 2026, development figures): the first moving frame came at 1.12 to
1.26 s, after every import; it comes at 0.39 to 0.51 s, and the imports then show 25 to 27 frames a second. Importing on a
worker thread while this one drew was tried and measured: 18 frames a second, the worker keeping the interpreter."""
from __future__ import annotations

import functools
import os
import time
import tkinter as tk

from . import __version__, tk_later
from .dialogs import work_area
from .i18n import tr
from .languages import language_code
from .paths import ASSETS

WINDOW_COMMANDS = ([], ['gui'])  # the command lines that open the window (RetroRecomp.py with nothing, or « gui »)


def close_splash():
    """The start-up picture shown by the packaged converter while it unpacks."""
    try:
        import pyi_splash
        if pyi_splash.is_alive():
            pyi_splash.close()
    except Exception:
        pass


SPLASH_STEPS = 4
# Every dimension of the start-up square at 1.5 times the size Arthur chose on 6 December 2026 (his ask of 8 December 2026): each
# one drawn at its own size (fonts, wordmark at 3 pixels per cell, the cartridge made at 132 pixels), never a picture enlarged.
SPLASH_SCALE = 1.5


def _s(value):
    """A dimension of the 6 December square at SPLASH_SCALE, in whole pixels (halves round up)."""
    return int(value * SPLASH_SCALE + 0.5)


SPLASH_SIZE = _s(200)   # the start-up square (Arthur's 04 quater A, 6 December 2026): 300
SPLASH_GOLD = (224, 177, 63)
SPLASH_BACK = (27, 27, 27)
# Where things sit on the square (pixels from its top): the cartridge at rest, the wordmark, the circle, the step's text.
# The block is centred on the square, the cartridge's whole bounce included (Arthur, 6 December 2026: the two lines of text a
# third smaller, then a tenth bigger again: his final splash).
SPLASH_CART_TOP, SPLASH_WORD_TOP, SPLASH_RING_TOP, SPLASH_TEXT_TOP, SPLASH_RING = (_s(value) for value in (31, 113, 139, 160, 16))
SPLASH_RAIN_CELL = _s(11)
SPLASH_RAIN_SPEEDS = tuple(_s(speed) for speed in (18, 30, 46))   # pixels a second of the three layers of falling 0 and 1
SPLASH_LINE = _s(3)                      # the gold top edge, the circle's ring and its turning arc
SPLASH_WORD_CELL = 3                     # the wordmark's pixels (2 on the 6 December square)
SPLASH_BOUNCE = 1.3                      # seconds of one bounce


def splash_bounce(seconds):
    """The cartridge's height above its rest at `seconds` (Arthur, 6 December 2026): it rises, falls, settles a pixel lower as it
    lands, makes a small second bounce, then rests; one loop every SPLASH_BOUNCE seconds. Whole pixels, so the art stays crisp:
    negative is up."""
    import math
    t = seconds % SPLASH_BOUNCE
    high, low, landing = _s(14), _s(4), _s(1)
    if t < 0.30:                                    # up, slowing
        return -round(high * math.sin(t / 0.30 * math.pi / 2))
    if t < 0.60:                                    # down, faster and faster
        return -round(high * math.cos((t - 0.30) / 0.30 * math.pi / 2))
    if t < 0.68:                                    # it lands: a little lower for a moment
        return landing
    if t < 0.86:                                    # the small second bounce
        return -round(low * math.sin((t - 0.68) / 0.18 * math.pi))
    return 0


_SPLASH_GLYPHS = {}


def _splash_glyph(glyph, bright, level):
    """A 0 or a 1 of the rain, in gold or bright gold, at one of 16 levels of opacity: drawn once, pasted many times (drawing every
    glyph cost about 0.14 s at each start, 6 December 2026)."""
    key = (glyph, bright, level)
    if key not in _SPLASH_GLYPHS:
        from PIL import Image, ImageDraw, ImageFont
        cell = SPLASH_RAIN_CELL
        sprite = Image.new('RGBA', (cell, cell), (0, 0, 0, 0))
        mono = ImageFont.truetype(str(ASSETS / 'assets/RetroRecomp-Mono.ttf'), _s(9))
        colour = (255, 213, 74) if bright else (212, 167, 55)
        ImageDraw.Draw(sprite).text((cell // 2, cell // 2), glyph, font=mono, fill=colour + (min(255, level * 8 + 8),), anchor='mm')
        _SPLASH_GLYPHS[key] = sprite
    return _SPLASH_GLYPHS[key]


@functools.lru_cache(maxsize=None)
def _splash_rain(column):
    """One column of the falling 0 and 1, opaque on the square's colour (a partly transparent picture costs Tk about 30 ms to
    take), twice the square's height so it scrolls without a seam: a bright head, a fading tail, the rest faint. Its speed is its
    layer's (every third column), SPLASH_RAIN_SPEEDS. Made once per run."""
    from PIL import Image
    size, cell = SPLASH_SIZE, SPLASH_RAIN_CELL
    rows = size // cell + 1
    strip = Image.new('RGBA', (cell, rows * cell), SPLASH_BACK + (255,))
    seed = (column * 2654435761) & 0xffffffff
    length, head = 5 + (seed >> 8) % 8, (seed >> 16) % rows
    for row in range(rows):
        back = (head - row) % rows
        alpha = 14 + (seed >> (row % 24)) % 10
        if back < length:
            alpha += int(100 * (1 - back / length))
        glyph = '1' if ((seed >> (row % 31)) ^ (row * 7)) & 1 else '0'
        strip.alpha_composite(_splash_glyph(glyph, back == 0, max(0, min(15, (alpha - 8) // 8))), (0, row * cell))
    image = Image.new('RGB', (cell, 2 * rows * cell))
    image.paste(strip.convert('RGB'), (0, 0))
    image.paste(strip.convert('RGB'), (0, rows * cell))
    return image


SPLASH_COLUMNS = SPLASH_SIZE // SPLASH_RAIN_CELL + 1
SPLASH_OUTLINE = (10, 10, 10)


def _splash_front(text, version, language):
    """What does not move, over the rain (Arthur, 6 December 2026: the 0 and 1 show everywhere, never a box around the content):
    the wordmark, the step's text and the version, each with a one-pixel dark outline so it reads over the rain, and the circle's
    grey ring. RGBA, the square's size, transparent elsewhere."""
    from PIL import Image, ImageDraw, ImageFont
    from .branding import wordmark_rectangles
    size = SPLASH_SIZE
    image = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    rectangles = list(wordmark_rectangles(0, 0, SPLASH_WORD_CELL))
    width = max(box[2] for box, _ in rectangles)
    x = (size - width) // 2
    outline = SPLASH_OUTLINE + (255,)
    edge = _s(1)
    for (x0, y0, x1, y1), _colour in rectangles:                      # the outline first, `edge` pixels around each block
        draw.rectangle((x + x0 - edge, SPLASH_WORD_TOP + y0 - edge, x + x1 - 1 + edge, SPLASH_WORD_TOP + y1 - 1 + edge),
                       fill=outline)
    for (x0, y0, x1, y1), colour in rectangles:
        draw.rectangle((x + x0, SPLASH_WORD_TOP + y0, x + x1 - 1, SPLASH_WORD_TOP + y1 - 1), fill=colour)
    face = 'SC' if language_code(language) == 'zh' else 'JP'
    font = ImageFont.truetype(str(ASSETS / f'assets/RetroRecomp-UI-{face}.otf'), _s(9))
    if text:
        draw.text((size // 2, SPLASH_TEXT_TOP + _s(7)), text, font=font, fill=(235, 235, 235, 255), anchor='mm',
                  stroke_width=edge, stroke_fill=outline)
    small = ImageFont.truetype(str(ASSETS / f'assets/RetroRecomp-UI-{face}.otf'), _s(8))
    draw.text((size // 2, SPLASH_TEXT_TOP + _s(19)), 'v' + version, font=small, fill=(196, 158, 62, 255), anchor='mm',
              stroke_width=edge, stroke_fill=outline)
    box = ((size - SPLASH_RING) // 2, SPLASH_RING_TOP, (size + SPLASH_RING) // 2, SPLASH_RING_TOP + SPLASH_RING)
    draw.ellipse(box, outline=(58, 58, 58, 255), width=SPLASH_LINE)
    return image


@functools.lru_cache(maxsize=None)
def _splash_cartridge():
    """The cartridge's own pixels (its edges are whole: shown or not), RGBA: nothing around it covers the rain."""
    from PIL import Image
    return Image.open(ASSETS / 'assets/Retro-Recomp-splash.png').convert('RGBA')


def _splash_frame(seconds, front):
    """One frame at `seconds`: the rain (opaque columns pasted, C), the still content (`front`, RGBA) and the cartridge at its
    height in the bounce composited over it, the gold edge and the turning arc. Opaque RGB: Tk takes it fast."""
    from PIL import Image, ImageDraw
    size, cell = SPLASH_SIZE, SPLASH_RAIN_CELL
    image = Image.new('RGBA', (size, size), SPLASH_BACK + (255,))
    for column in range(SPLASH_COLUMNS):
        rain = _splash_rain(column)
        period = rain.height // 2
        offset = int(seconds * SPLASH_RAIN_SPEEDS[column % 3]) % period
        image.paste(rain.crop((0, period - offset, cell, period - offset + size)), (column * cell, 0))
    image.alpha_composite(front)
    cartridge = _splash_cartridge()
    image.alpha_composite(cartridge, ((size - cartridge.width) // 2, SPLASH_CART_TOP + splash_bounce(seconds)))
    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, size - 1, SPLASH_LINE - 1), fill=SPLASH_GOLD)
    box = ((size - SPLASH_RING) // 2, SPLASH_RING_TOP, (size + SPLASH_RING) // 2, SPLASH_RING_TOP + SPLASH_RING)
    begin = int(seconds * 400) % 360
    draw.arc(box, begin - 90, begin, fill=SPLASH_GOLD, width=SPLASH_LINE)
    return image.convert('RGB')


def startup_picture(step, text, version, transparent=False, language='en', seconds=None):
    """The start-up picture (Arthur's 04 quater A, 6 December 2026, and his bounce of the same evening) at one moment: a square
    (SPLASH_SIZE) with a gold top edge, the falling 0 and 1 (the website's look) in three speeds and behind everything, the pixel-art RR
    cartridge (assets/Retro-Recomp-splash.png, tools/prepare_logo.py --splash) at its height in the bounce, the banner's wordmark,
    the loading circle, the step's text and the version. The same on Windows and Linux (`transparent` is kept for the callers and
    ignored). `seconds` is the moment (by default one per step, so each step differs): StartupSplash shows the same frames; the
    packaged converter's unpacking picture (tools/build_splash.py) is step 1."""
    seconds = step * 0.37 if seconds is None else seconds
    return _splash_frame(seconds, _splash_front(text, version, language)).convert('RGBA')


class StartupSplash:
    """The start-up window once Python runs: the frames of startup_picture, the cartridge bouncing, the rain falling and the circle
    turning, from the clock. Each frame is composed in PIL and given to Tk as one opaque picture (about a millisecond). While the
    window builds, the build gives the beats (splash_tick: each import, skin picture and icon); once Tk's loop runs, a timer does.
    A beat draws nothing while one of the window's own idle calls waits (update_idletasks would run it before the window is whole):
    the motion holds a moment, the window never changes."""
    def __init__(self, app, language):
        import time
        from PIL import ImageTk
        self.app, self.language = app, language
        self.transparent = False
        self.started = time.perf_counter()
        window = self.window = tk.Toplevel(app)
        window.overrideredirect(True)
        window.attributes('-topmost', True)
        back = '#%02x%02x%02x' % SPLASH_BACK
        window.configure(bg=back)
        size = SPLASH_SIZE
        canvas = self.canvas = tk.Canvas(window, width=size, height=size, bg=back, highlightthickness=0, borderwidth=0)
        canvas.pack()
        left, top, right, bottom = work_area(app)          # the screen it opens on, taskbar excluded
        # centred there; on a screen smaller than the square, its top left corner stays on the screen
        window.geometry(f'{size}x{size}+{max(left, (left + right - size) // 2)}+{max(top, (top + bottom - size) // 2)}')
        self.front = _splash_front('', __version__, language)
        self.photo = ImageTk.PhotoImage(_splash_frame(0.0, self.front), master=window)
        canvas.create_image(0, 0, image=self.photo, anchor='nw')
        self.closed = False

    def draw(self, seconds):
        """The frame at `seconds`, into the one picture Tk shows."""
        self.photo.paste(_splash_frame(seconds, self.front))

    # Idle calls a beat may run before the window is whole: they only place things and run again when it shows (<Configure>).
    IDLE_SAFE = ('layout_header',)

    def idle_calls_waiting(self):
        try:
            tcl = self.app.tk
            for job in tcl.splitlist(tcl.call('after', 'info')):
                script, kind = tcl.splitlist(tcl.call('after', 'info', job))[-2:]
                if kind == 'idle' and str(script).lstrip('0123456789') not in self.IDLE_SAFE:
                    return True
        except tk.TclError:
            return True
        return False

    def beat(self):
        """A beat from the build (splash_tick): the next frame, unless one of the window's idle calls waits."""
        import time
        if self.closed or self.idle_calls_waiting():
            return
        self.draw(time.perf_counter() - self.started)
        self.window.update_idletasks()

    def loop(self):
        """Once Tk's loop runs: a frame every 33 ms until the window shows."""
        import time
        if self.closed:
            return
        self.draw(time.perf_counter() - self.started)
        tk_later.later(self.window, 33, self.loop)

    def step(self, step, key):
        import time
        self.front = _splash_front(tr(key, self.language), __version__, self.language)
        self.draw(time.perf_counter() - self.started)
        self.window.update()

    def close(self):
        from . import splash_tick
        splash_tick.stop()
        self.closed = True
        try:
            self.window.destroy()
        except tk.TclError:
            pass


class EarlyStart:
    """Tk's root and the start-up picture, opened before the converter is imported; gui.launch takes them over."""

    def __init__(self, root, splash):
        self.root, self.splash = root, splash
        self.preloaded = 0.0

    def preload(self, names):
        """Import `names` while the picture moves (splash_tick's beats, from the clock). A module that fails to import is left:
        the import that follows in RetroRecomp.py raises it, with its own message, as without a picture."""
        import importlib
        from . import splash_tick
        started = time.perf_counter()
        splash_tick.start(self.splash.beat)
        try:
            for name in names:
                importlib.import_module(name)
        except Exception:
            pass
        finally:
            splash_tick.stop()
        self.preloaded = time.perf_counter() - started

    def close(self):
        """The window will not open (another converter answered): the picture and the root go."""
        self.splash.close()
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def early_start(argv, environment=None):
    """Open Tk and the moving picture now, when this command line opens the window; None otherwise (a command, a bridge, an
    update step, a test run: RETRO_RECOMP_TESTING, or a process without a display). Nothing it fails at stops the start."""
    environment = os.environ if environment is None else environment
    if list(argv[1:]) not in WINDOW_COMMANDS or environment.get('RETRO_RECOMP_TESTING') == '1':
        return None
    if os.name != 'nt' and not environment.get('DISPLAY') and not environment.get('WAYLAND_DISPLAY'):
        return None
    try:
        from .windows import set_converter_identity
        from .ui_fonts import load_fonts
        from .paths import load_preferences
        from . import tk_threads
        set_converter_identity()           # before the first window: the taskbar groups it with the converter's
        load_fonts()
        tk_threads.install()
        root = tk.Tk(className='Retro-Recomp')
        root.withdraw()
        tk_threads.keep_draining(root)
        splash = StartupSplash(root, load_preferences().get('language', 'en'))
        splash.step(2, 'splash_starting')
    except Exception:
        return None
    close_splash()                         # ours is up at the same place: the unpacking one can go
    return EarlyStart(root, splash)
