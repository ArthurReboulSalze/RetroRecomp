"""The converter's pictograms: our own drawings, in two layers. The polylines of ICONS (on the same 16 x 16 grid as the shared set of
branding.py, registered in ICON_PATHS when this module is imported) are the fallback and the names the older code looks up. The
pictures the window shows are pixel art (Arthur, 29 Nov 2026), drawn on the integer grid of their real size by `_Pixels`: whole-pixel
strokes, never a half-tone, no supersampling, no resampling, no image file. Convert, Add ROMs and the queue / Compiled Games switch
come first; every other pictogram of the toolbars (GLYPHS, 24 px, strokes of two pixels) follows the same route. Interface only:
branding.py, a compiler input, is not touched.

Each picture says what its button does without its text (the text stays set on the button, and the hover hint is translated): where
the queue / Compiled Games switch leads, a cartridge with a plus to add ROMs, all the rows against the selected rows to convert,
arrows going round to refresh or retry, arrows going out or in for the full screen."""
from __future__ import annotations

import math

from .branding import ICON_PATHS
from .paths import ASSETS


def _rectangle(x1, y1, x2, y2):
    return (x1, y1, x2, y1, x2, y2, x1, y2, x1, y1)


def _filled(x1, y1, x2, y2, step=0.5):
    """Horizontal lines a half pixel apart: a solid bar at any size."""
    return tuple((x1, y1 + index * step, x2, y1 + index * step) for index in range(int(round((y2 - y1) / step)) + 1))


def _cartridge(x, y, width, height, notch=2):
    """A cartridge's outline: the top right corner cut."""
    return (x, y, x + width - notch, y, x + width, y + notch, x + width, y + height, x, y + height, x, y)


# What the convert buttons start.
_RUN = (11, 4.5, 15, 8, 11, 11.5, 11, 4.5)


def _expand_arrows(inwards):
    """Four arrows in the corners of a frame, pointing out to the corners (or in, from them to the centre)."""
    arrows = []
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        corner = (8 - sx * 5, 8 - sy * 5)
        inner = (8 - sx * 2, 8 - sy * 2)
        tail, tip = (corner, inner) if inwards else (inner, corner)
        # The head: two short strokes back from the tip along the axes.
        back = -1 if inwards else 1
        arrows.append((*tail, *tip))
        arrows.append((tip[0] + back * sx * 2.5, tip[1], *tip, tip[0], tip[1] + back * sy * 2.5))
    return tuple(arrows)


ICONS = {
    # The switch, the polylines behind switch_picture's drawing (gui_icons.draw_switch), named by where a click leads and
    # showing where a click leads: in the queue a game ready to play, in Compiled Games a cartridge.
    'switch_compiled': (_cartridge(2.5, 1, 11, 14, 2.5), _rectangle(4.5, 3, 10.5, 8), (5, 12, 5, 13.5), (7, 12, 7, 13.5),
                        (9, 12, 9, 13.5), (11, 12, 11, 13.5)),
    'switch_queue': (_rectangle(1, 1, 15, 15), (6, 4.5, 11.5, 8, 6, 11.5, 6, 4.5)),
    # Add ROMs: a cartridge with a plus.
    'add_roms': (_cartridge(1, 4, 10, 11, 2), _rectangle(3, 6, 8, 9), (3, 12, 3, 14), (5, 12, 5, 14), (7, 12, 7, 14),
                 (9, 12, 9, 14), (13, 1, 13, 7), (10, 4, 16, 4)),
    # A box art to choose (a plus) and the automatic one (a spark).
    'cover_choose': (_rectangle(1, 1, 10, 12), (2, 10, 4.5, 6.5, 6, 8.5, 8, 5, 9, 7), (3, 3, 3, 3),
                     (13, 9, 13, 15), (10, 12, 16, 12)),
    'cover_auto': (_rectangle(1, 1, 10, 12), (2, 10, 4.5, 6.5, 6, 8.5, 8, 5, 9, 7), (3, 3, 3, 3),
                   (13, 9, 13, 15), (10, 12, 16, 12), (10.8, 9.8, 15.2, 14.2), (15.2, 9.8, 10.8, 14.2)),
    # Play the game: a cartridge with a play mark.
    'play_game': (_cartridge(3, 1, 9, 14, 2), (5.5, 5, 5.5, 11, 9.5, 8, 5.5, 5)),
    # The hollow play triangle of the hero Play button: this polyline is only the fallback, hero_picture draws it.
    'play_hollow_double': ((3, 1.5, 14.5, 8, 3, 14.5, 3, 1.5),),
    # Game memory: a memory chip.
    'memory_chip': (_rectangle(3.5, 3.5, 12.5, 12.5), _rectangle(6, 6, 10, 10),
                    (1, 5.5, 3.5, 5.5), (1, 8, 3.5, 8), (1, 10.5, 3.5, 10.5),
                    (12.5, 5.5, 15, 5.5), (12.5, 8, 15, 8), (12.5, 10.5, 15, 10.5),
                    (5.5, 1, 5.5, 3.5), (8, 1, 8, 3.5), (10.5, 1, 10.5, 3.5),
                    (5.5, 12.5, 5.5, 15), (8, 12.5, 8, 15), (10.5, 12.5, 10.5, 15)),
    # Convert / regenerate: every row, solid; Convert the selection: only the middle row solid, the others outlined.
    'convert_all': _filled(1, 1.5, 9, 4) + _filled(1, 6.5, 9, 9) + _filled(1, 11.5, 9, 14) + (_RUN,),
    'convert_selected': (_rectangle(1, 1.5, 9, 4),) + _filled(1, 6.5, 9, 9) + (_rectangle(1, 11.5, 9, 14), _RUN),
    # Retry the failures: the refresh arrows around an exclamation mark.
    'retry_failed': ((13, 5, 11, 2, 5, 2, 2, 5, 2, 8), (1, 5, 2, 8, 5, 7), (3, 11, 5, 14, 11, 14, 14, 11, 14, 8),
                     (11, 9, 14, 8, 15, 11), (8, 5.5, 8, 9), (8, 11, 8, 11)),
    # The video timing: a screen.
    'screen': (_rectangle(1, 2, 15, 11), (8, 11, 8, 14), (5, 14, 11, 14)),
    # The queue's counter: a stack of three cartridges (the front one whole, the two behind it showing their edges).
    'queue_stack': (_rectangle(1, 6, 11, 15), (3, 6, 3, 4, 13, 4, 13, 13, 11, 13), (5, 4, 5, 2, 15, 2, 15, 11, 13, 11)),
    # Full screen: arrows out to the corners of a frame, and in from them to restore the window.
    'fullscreen_enter': (_rectangle(1, 1, 15, 15),) + _expand_arrows(False),
    'fullscreen_exit': (_rectangle(1, 1, 15, 15),) + _expand_arrows(True),
}

for _name, _paths in ICONS.items():
    ICON_PATHS.setdefault(_name, _paths)



# ---- The pictures drawn as pixel art ----------------------------------------------------------------------------------------
# The hero buttons' pictures, the switch, the pictograms of the toolbars: all drawn on the integer grid of the real size (_Pixels),
# no Pillow supersampling and no resampling, no image file: they are rebuilt at start, for the scaling of the screen.
# The picture of the hero Play button of Compiled Games: a big hollow play triangle, an outer and a thin inner outline
# (Arthur's pick of 19 Nov 2026, « a, double trait »), in pixel art since 29 Nov 2026.
HERO_PLAY = 'play_hollow_double'
# The Convert / regenerate button: a cartridge and a gear (_convert; convert_all keeps its polylines as the fallback).
HERO_CONVERT = 'convert_all'
PIXEL_DRAWERS = {}


# ---- Pixel-perfect pictures ------------------------------------------------------------------------------------------
class _Pixels:
    """A picture drawn on the integer pixel grid, as the older pictograms are (gui_drawing.hero_icon, branding.make_icon): every
    edge falls on a pixel boundary, every stroke is a whole number of pixels, every pixel is the colour or transparent (never a
    half-tone). Coordinates are written in `design` pixels, the picture at its design size; `scale` (the picture's real size over
    its design size, 1.0 at 100 %) snaps each edge to the grid of the real size, so every scale is drawn at its own size and none
    is a resampled copy. Round shapes (discs, gears, rounded corners) are tested at the centre of each pixel, diagonals are the
    staircase that test gives; nothing is smoothed."""

    def __init__(self, size, colour, scale=1.0):
        from PIL import Image
        self.scale, self.size = scale, size
        self.rgb = tuple(int(colour[index:index + 2], 16) for index in (1, 3, 5))
        self.image = Image.new('RGBA', (size, size), self.rgb + (0,))
        self.pixels = self.image.load()

    def u(self, value):
        """A design coordinate on the real grid."""
        return math.floor(value * self.scale + 0.5)

    def thick(self, value):
        """A stroke or a length in whole pixels, at least one."""
        return max(1, self.u(value))

    def put(self, x, y, erase=False):
        if 0 <= x < self.size and 0 <= y < self.size:
            self.pixels[x, y] = self.rgb + (0 if erase else 255,)

    def rect(self, x1, y1, x2, y2, erase=False):
        """The pixels from x1 to x2 (excluded), y1 to y2 (excluded), design coordinates."""
        left, top = self.u(x1), self.u(y1)
        right, bottom = max(left + 1, self.u(x2)), max(top + 1, self.u(y2))
        for y in range(top, bottom):
            for x in range(left, right):
                self.put(x, y, erase)

    def frame(self, x1, y1, x2, y2, width, cut=0):
        """An outline `width` thick inside the rectangle; `cut` pixels (design) taken off each corner as a staircase."""
        left, top = self.u(x1), self.u(y1)
        right, bottom = max(left + 1, self.u(x2)), max(top + 1, self.u(y2))
        thick = self.thick(width)
        for y in range(top, bottom):
            for x in range(left, right):
                if y < top + thick or y >= bottom - thick or x < left + thick or x >= right - thick:
                    self.put(x, y)
        count = self.u(cut)
        for step in range(count):
            for index in range(count - step):
                for x, y in ((left + index, top + step), (right - 1 - index, top + step),
                             (left + index, bottom - 1 - step), (right - 1 - index, bottom - 1 - step)):
                    self.put(x, y, True)

    def round_corners(self, x1, y1, x2, y2, radius):
        """Erase what falls outside a circle of `radius` at each corner of the box (pixel centres): rounded corners."""
        left, top, right, bottom = self.u(x1), self.u(y1), self.u(x2), self.u(y2)
        r = radius * self.scale
        for y in range(top, bottom):
            for x in range(left, right):
                px, py = x + 0.5, y + 0.5
                cx = left + r if px < left + r else right - r if px > right - r else px
                cy = top + r if py < top + r else bottom - r if py > bottom - r else py
                if (px - cx) ** 2 + (py - cy) ** 2 > r * r:
                    self.put(x, y, True)

    def disc(self, cx, cy, radius, erase=False):
        centre_x, centre_y, r = self.u(cx), self.u(cy), radius * self.scale
        for y in range(self.size):
            for x in range(self.size):
                if (x + 0.5 - centre_x) ** 2 + (y + 0.5 - centre_y) ** 2 <= r * r:
                    self.put(x, y, erase)

    def polygon(self, points, erase=False, snap=True):
        """A convex polygon (design coordinates, any winding): the pixels whose centre is inside it."""
        corners = [(self.u(x), self.u(y)) if snap else (x * self.scale, y * self.scale) for x, y in points]
        pairs = list(zip(corners, corners[1:] + corners[:1]))
        sign = 1 if sum(a[0] * b[1] - b[0] * a[1] for a, b in pairs) > 0 else -1
        for y in range(self.size):
            for x in range(self.size):
                px, py = x + 0.5, y + 0.5
                if all(sign * ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) >= 0 for a, b in pairs):
                    self.put(x, y, erase)

    def gear(self, cx, cy, body, tip, half, hole, teeth=8):
        """A gear: a disc of radius `body`, `teeth` square teeth out to `tip`, `half` wide each side of their axis, a hole."""
        centre_x, centre_y = self.u(cx), self.u(cy)
        body, tip, half, hole = (value * self.scale for value in (body, tip, half, hole))
        for y in range(self.size):
            for x in range(self.size):
                dx, dy = x + 0.5 - centre_x, y + 0.5 - centre_y
                radius = math.hypot(dx, dy)
                if radius > tip + 1:
                    continue
                solid = radius <= body
                for index in range(teeth):
                    angle = index * 2 * math.pi / teeth
                    along = dx * math.cos(angle) + dy * math.sin(angle)
                    across = abs(-dx * math.sin(angle) + dy * math.cos(angle))
                    if 0 <= along <= tip and across <= half:
                        solid = True
                if radius <= hole:
                    solid = False
                if solid:
                    self.put(x, y)
                elif radius <= hole:
                    self.put(x, y, True)

    # ---- Shapes for the 24 px pictograms (every test is made at the centre of the pixel, in design units) ----------------
    def fill(self, inside, erase=False):
        """Every pixel whose centre `inside(x, y)` accepts, the point in design units (half pixels allowed)."""
        for y in range(self.size):
            for x in range(self.size):
                if inside((x + 0.5) / self.scale, (y + 0.5) / self.scale):
                    self.put(x, y, erase)

    def ellipse(self, cx, cy, rx, ry, erase=False, wall=None, keep=None):
        """A filled ellipse, or an outline `wall` wide; `keep(x, y)` restricts it (a half ellipse, an arc)."""
        def inside(x, y):
            if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 > 1:
                return False
            if wall is not None and ((x - cx) / (rx - wall)) ** 2 + ((y - cy) / (ry - wall)) ** 2 <= 1:
                return False
            return keep is None or keep(x, y)
        self.fill(inside, erase)

    def ring(self, cx, cy, outer, inner, arc=None, erase=False):
        """A ring of radii `outer` and `inner`; `arc` = (start, end) in degrees clockwise from east keeps that sweep only."""
        def inside(x, y):
            dx, dy = x - cx, y - cy
            if not inner * inner <= dx * dx + dy * dy <= outer * outer:
                return False
            return arc is None or (math.degrees(math.atan2(dy, dx)) - arc[0]) % 360 <= (arc[1] - arc[0]) % 360
        self.fill(inside, erase)

    def line(self, x1, y1, x2, y2, width=2):
        """A straight line of `width` whole pixels between two points (pixel corners), a square pen stepped along it."""
        (ax, ay), (bx, by), pen = (self.u(x1), self.u(y1)), (self.u(x2), self.u(y2)), self.thick(width)
        steps = max(abs(bx - ax), abs(by - ay), 1)
        for step in range(steps + 1):
            x, y = ax + round((bx - ax) * step / steps), ay + round((by - ay) * step / steps)
            for dy in range(pen):
                for dx in range(pen):
                    self.put(x - pen // 2 + dx, y - pen // 2 + dy)

    @staticmethod
    def inset(points, distance):
        """A triangle moved `distance` inwards on every side (the outer one scaled about its incentre)."""
        a, b, c = points
        sides = [math.dist(b, c), math.dist(a, c), math.dist(a, b)]
        total = sum(sides)
        centre = tuple(sum(side * vertex[axis] for side, vertex in zip(sides, points)) / total for axis in (0, 1))
        area = abs((b[0] - a[0]) * (c[1] - a[1]) - (c[0] - a[0]) * (b[1] - a[1])) / 2
        radius = 2 * area / total
        factor = (radius - distance) / radius
        return [(centre[0] + (x - centre[0]) * factor, centre[1] + (y - centre[1]) * factor) for x, y in points]

    def outline(self, points, width):
        """The outline of a triangle, `width` thick inside it."""
        self.polygon(points, snap=False)
        self.polygon(self.inset(points, width), erase=True, snap=False)

    def art(self, x, y, rows, erase=False):
        """Hand-placed pixels: `rows` of text, '#' a pixel, from the pixel corner (x, y)."""
        left, top = self.u(x), self.u(y)
        for row, text in enumerate(rows):
            for column, mark in enumerate(text):
                if mark == '#':
                    self.put(left + column, top + row, erase)

    def dot(self, cx, cy, radius, colour, ring=1):
        """The red notification dot: a disc of `colour` in a clear ring of `ring` pixels (never a half-tone)."""
        rgb = tuple(int(colour[index:index + 2], 16) for index in (1, 3, 5))
        self.fill(lambda x, y: (x - cx) ** 2 + (y - cy) ** 2 <= (radius + ring) ** 2, erase=True)
        for y in range(self.size):
            for x in range(self.size):
                if (x + 0.5 - cx * self.scale) ** 2 + (y + 0.5 - cy * self.scale) ** 2 <= (radius * self.scale) ** 2:
                    self.pixels[x, y] = rgb + (255,)


# Convert / regenerate: 32 px at 100 % (CONVERT_BASE; 25 % more than its neighbours' 24 px picture, so the button is about 25 %
# larger), a cartridge in outline with its label window and three contacts, one gear over its bottom right corner in a clear ring.
CONVERT_BASE = 32


def _convert(pixels):
    pixels.frame(3, 2, 22, 28, 2, cut=2)
    pixels.frame(7, 6, 18, 14, 2)
    for x in (6, 9, 12):
        pixels.rect(x, 19, x + 2, 24)
    pixels.disc(23, 23, 9.2, erase=True)                  # the ring between the gear and the outline it cuts
    pixels.gear(23, 23, 5.5, 8, 1.5, 2)


# Add ROMs: 24 px at 100 % (HERO_SIZE), the same cartridge with a plus in a clear ring at its top right corner.
ADD_ROMS_BASE = 24


def _add_roms(pixels):
    pixels.frame(2, 4, 16, 23, 2, cut=1)
    pixels.frame(5, 8, 13, 14, 1)
    for x in (5, 8, 11):
        pixels.rect(x, 17, x + 2, 20)
    pixels.disc(18, 6, 5.5, erase=True)
    pixels.rect(17, 2, 19, 10)
    pixels.rect(14, 5, 22, 7)


PIXEL_DRAWERS.update({HERO_CONVERT: (_convert, CONVERT_BASE), 'add_roms': (_add_roms, ADD_ROMS_BASE)})


# ---- The pictograms of the toolbars: one set, 24 px, the same pixel art as the three above ----------------------------------
# Arthur, 29 Nov 2026: every pictogram of the window drawn as Convert, Add ROMs and the switch are: the integer grid (_Pixels),
# strokes of two whole pixels (one pixel for a fine detail inside a shape), no antialiasing, no supersampling, no resampling,
# 24 px in the 36 x 34 button (Toolbar.TButton, padding 3 2), the colour of the theme. A picture is drawn once for the colour it
# is asked in; the greyed look is the same drawing in the disabled colour. Fixed at 24 px like Add ROMs, whatever the scaling.
GLYPH_BASE = 24
GLYPHS = {}


def glyph(name):
    def register(drawer):
        GLYPHS[name] = drawer
        return drawer
    return register


def _folder(p, tab=True):
    """A folder: the body in a 2 px outline and its tab at the top left."""
    p.rect(2, 8, 22, 22)
    p.rect(4, 10, 20, 20, erase=True)
    if tab:
        p.rect(2, 4, 10, 8)
        p.rect(4, 6, 8, 10, erase=True)


def _plus(p, cx, cy, arm=4):
    """A plus of two pixel strokes in a clear ring, centred on the pixel corner (cx, cy)."""
    p.disc(cx, cy, arm + 1.5, erase=True)
    p.rect(cx - 1, cy - arm, cx + 1, cy + arm)
    p.rect(cx - arm, cy - 1, cx + arm, cy + 1)


@glyph('folder')
def _g_folder(p):
    _folder(p)


@glyph('add_rom_folder')
def _g_add_rom_folder(p):
    """Add a folder of ROMs: a folder holding a cartridge, a plus at its top right corner."""
    _folder(p)
    p.rect(6, 13, 13, 19)
    p.rect(8, 15, 11, 17, erase=True)
    _plus(p, 18, 6)


@glyph('add_exe_folder')
def _g_add_exe_folder(p):
    """Add a folder of converted games: a folder holding a play mark, a plus at its top right corner."""
    _folder(p)
    p.polygon([(7, 12), (14, 16), (7, 20)])
    _plus(p, 18, 6)


@glyph('clear')
def _g_clear(p):
    """Empty the list: rows of text and a cross at the foot."""
    for y, end in ((3, 22), (8, 16), (13, 10), (18, 10)):
        p.rect(2, y, end, y + 2)
    p.disc(17, 17, 6.5, erase=True)
    p.line(14, 14, 20, 20)
    p.line(20, 14, 14, 20)


@glyph('new_paths')
def _g_new_paths(p):
    """New paths: a route that forks, one branch going up and one going right with their arrowheads, and a plus for what is
    new; the top right corner stays free for the red dot."""
    p.rect(7, 15, 9, 23)
    p.line(8, 15, 4, 11)
    p.rect(3, 6, 5, 12)
    p.polygon([(4, 1), (8, 6), (0, 6)])
    p.line(8, 15, 12, 11)
    p.rect(11, 11, 16, 13)
    p.polygon([(21, 12), (16, 8), (16, 16)])
    _plus(p, 19, 20, 3)


@glyph('network')
def _g_network(p):
    """The shared base: a brain seen from above, two hemispheres either side of the fissure, each with its folds."""
    for centre in (8.5, 15.5):
        p.ellipse(centre, 12, 7.5, 10)
    for centre in (8.5, 15.5):
        p.ellipse(centre, 12, 5.5, 8, erase=True)
    p.rect(11, 3, 13, 22)
    for x, y, rows in ((6, 6, ('###.', '..##')), (6, 11, ('.###', '##..')), (6, 16, ('###.', '..##'))):
        p.art(x, y, rows)
        p.art(24 - x - len(rows[0]), y, [row[::-1] for row in rows])


@glyph('options')
def _g_options(p):
    p.gear(12, 12, 7, 10.5, 2, 3.2)


@glyph('info')
def _g_info(p):
    p.ring(12, 12, 11, 9)
    p.rect(11, 10, 13, 17)
    p.rect(11, 6, 13, 8)


@glyph('help')
def _g_help(p):
    p.ring(12, 12, 11, 9)
    p.art(8, 6, ('..####..',
                 '.##..##.',
                 '.##..##.',
                 '.....##.',
                 '....##..',
                 '...##...',
                 '...##...',
                 '........',
                 '...##...',
                 '...##...'))


@glyph('download')
def _g_download(p):
    p.rect(11, 2, 13, 14)
    p.line(6, 10, 12, 16)
    p.line(18, 10, 12, 16)
    p.rect(3, 16, 5, 22)
    p.rect(19, 16, 21, 22)
    p.rect(3, 20, 21, 22)


@glyph('discord')
def _g_discord(p):
    """Discord's mark in the same pixels: the face with its two pointed corners up, two eyes, the curve of its mouth."""
    p.art(1, 3, ('..#####........#####..',
                 '.#########..#########.',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '######################',
                 '.####################.',
                 '.####################.',
                 '..##################..',
                 '...################...'))
    p.ellipse(12, 23.5, 7.5, 6, erase=True)
    p.ellipse(8, 11.5, 2.4, 3.6, erase=True)
    p.ellipse(16, 11.5, 2.4, 3.6, erase=True)


@glyph('report')
def _g_report(p):
    """Report a problem: a speech bubble with an exclamation mark."""
    p.frame(2, 3, 22, 17, 2)
    p.polygon([(4, 16), (4, 22), (11, 16)])
    p.rect(11, 6, 13, 11)
    p.rect(11, 13, 13, 15)


@glyph('stop')
def _g_stop(p):
    p.rect(5, 5, 19, 19)


@glyph('memory_chip')
def _g_memory_chip(p):
    """Game memory: a chip with its pins."""
    p.frame(6, 6, 18, 18, 2)
    p.rect(10, 10, 14, 14)
    for position in (7, 11, 15):
        p.rect(2, position, 6, position + 2)
        p.rect(18, position, 22, position + 2)
        p.rect(position, 2, position + 2, 6)
        p.rect(position, 18, position + 2, 22)


@glyph('convert_selected')
def _g_convert_selected(p):
    """Convert the selection: three rows, the middle one solid, and the play mark that starts them."""
    p.frame(2, 1, 14, 7, 2)
    p.rect(2, 9, 14, 15)
    p.frame(2, 17, 14, 23, 2)
    p.polygon([(16, 6), (23, 12), (16, 18)])


def _arrows(p, centre=12, outer=10, inner=8):
    """Two arrows going round, each most of a half turn, the head of the one where the other starts."""
    for start in (200, 20):
        end = start + 130
        p.ring(centre, centre, outer, inner, (start, end))
        middle = (outer + inner) / 2
        angle = math.radians(end)
        ahead = math.radians(end + 36)
        base = [(centre + radius * math.cos(angle), centre + radius * math.sin(angle)) for radius in (middle - 4.2, middle + 4.2)]
        tip = (centre + middle * math.cos(ahead), centre + middle * math.sin(ahead))
        p.polygon([base[0], tip, base[1]], snap=False)


@glyph('refresh')
def _g_refresh(p):
    _arrows(p)


@glyph('retry_failed')
def _g_retry_failed(p):
    """Retry the failures: the two arrows around an exclamation mark."""
    _arrows(p)
    p.rect(11, 7, 13, 13)
    p.rect(11, 15, 13, 17)


@glyph('cover_choose')
def _g_cover_choose(p):
    """Choose a box art: a picture, its mountain and sun, a plus."""
    p.frame(2, 2, 17, 19, 2)
    p.polygon([(4, 17), (9, 10), (14, 17)])
    p.rect(5, 5, 7, 7)
    _plus(p, 18, 18, 4)


@glyph('cover_auto')
def _g_cover_auto(p):
    """The automatic box art: the same picture and a spark."""
    p.frame(2, 2, 17, 19, 2)
    p.polygon([(4, 17), (9, 10), (14, 17)])
    p.rect(5, 5, 7, 7)
    p.disc(18, 18, 6.5, erase=True)
    p.polygon([(18, 12), (20, 18), (18, 24), (16, 18)])
    p.polygon([(12, 18), (18, 16), (24, 18), (18, 20)])


@glyph('play_game')
def _g_play_game(p):
    """Play the game: a cartridge, its play mark."""
    p.frame(4, 1, 20, 23, 2, cut=3)
    p.polygon([(9, 7), (16, 12), (9, 17)])
    p.rect(8, 19, 10, 21)
    p.rect(14, 19, 16, 21)


def _expand(p, outwards):
    """A frame and four arrows in its corners, going out to the corners (or in from them, to restore the window): the head's two
    strokes go back from the tip along the axes."""
    p.frame(1, 1, 23, 23, 2)
    for sx, sy in ((1, 1), (-1, 1), (1, -1), (-1, -1)):
        near, far = (12 + sx * 2, 12 + sy * 2), (12 + sx * 7, 12 + sy * 7)
        p.line(*near, *far)
        tip = far if outwards else near
        back = -1 if outwards else 1
        reach_x, reach_y = tip[0] + back * sx * 5, tip[1] + back * sy * 5
        p.rect(min(tip[0], reach_x) - (1 if back * sx < 0 else 0), tip[1] - 1, max(tip[0], reach_x) + (1 if back * sx > 0 else 0), tip[1] + 1)
        p.rect(tip[0] - 1, min(tip[1], reach_y) - (1 if back * sy < 0 else 0), tip[0] + 1, max(tip[1], reach_y) + (1 if back * sy > 0 else 0))


@glyph('fullscreen_enter')
def _g_fullscreen_enter(p):
    _expand(p, True)


@glyph('fullscreen_exit')
def _g_fullscreen_exit(p):
    _expand(p, False)


@glyph('front_end')
def _g_front_end(p):
    """Front-end: a screen of four box arts, the chosen one lit with its play mark, and a small pad under it."""
    p.frame(1, 1, 23, 16, 2)
    p.frame(4, 4, 11, 9, 1)
    p.rect(13, 4, 20, 9)
    p.polygon([(15, 5), (18, 6.5), (15, 8)], erase=True, snap=False)
    p.frame(4, 10, 11, 14, 1)
    p.frame(13, 10, 20, 14, 1)
    p.rect(6, 18, 18, 23)
    p.round_corners(6, 18, 18, 23, 2)
    p.rect(9, 19, 10, 22, erase=True)
    p.rect(8, 20, 11, 21, erase=True)
    p.rect(14, 20, 15, 21, erase=True)
    p.rect(16, 21, 17, 22, erase=True)


@glyph('players')
def _g_players(p):
    """Multiplayer: two players, the one in front on the left and solid, the one behind on the right in outline."""
    p.ellipse(18, 7.5, 4.5, 4.5, wall=2)
    p.ellipse(18, 23, 6, 9, wall=2, keep=lambda x, y: y <= 23)
    # a clear gap round the one in front, then the one in front
    p.ellipse(8, 8.5, 5.2, 5.2, erase=True)
    p.ellipse(8, 24, 9, 10.7, erase=True, keep=lambda x, y: y <= 24)
    p.ellipse(8, 8.5, 3.8, 3.8)
    p.ellipse(8, 24, 7.5, 9.5, keep=lambda x, y: y <= 24)


@glyph(HERO_PLAY)
def _g_play_hollow(p):
    """Play (Compiled Games): a big hollow play triangle, an outer outline and a thin inner one."""
    points = [(4, 2), (22, 12), (4, 22)]
    p.outline(points, 2)
    p.outline(p.inset(points, 3), 1)


def draw_glyph(name, colour, size=GLYPH_BASE, badge=None):
    """The pictogram `name` as a Pillow RGBA image of `size` px in `colour` (no half-tones: every pixel is the colour or
    transparent, except the notification dot, in `badge`, when given)."""
    pixels = _Pixels(size, colour, size / GLYPH_BASE)
    GLYPHS[name](pixels)
    if badge:
        pixels.dot(19, 5, 3.5, badge)
    return pixels.image


# ---- The switch between the queue and Compiled Games ------------------------------------------------------------------
# One picture, of where a click leads (Arthur, 29 Nov 2026, flipped back the same day): in the queue a game ready to play (a
# square with its play mark: it leads to Compiled Games), in Compiled Games a cartridge (it leads back to the queue). The caption
# and the hint name the same destination. Both fill the same box of a 30 x 30 px grid at 100 %, in the theme's accent on the dark
# button with its dashed border (gui_drawing: Compiled.Toolbar.TButton); their holes are transparent, so the button's face shows
# through them in every theme.


# The switch's pictures on a 30 x 30 design grid (its size at 100 %), both filling the same box, their holes transparent.
SWITCH_PIXELS = 30


def _switch_play(pixels):
    """A game ready to play: a rounded square with the play mark cut out of it."""
    pixels.rect(2, 2, 28, 28)
    pixels.round_corners(2, 2, 28, 28, 4)
    pixels.polygon([(11, 9), (23, 15), (11, 21)], erase=True)


def _switch_cartridge(pixels):
    """A cartridge: the top right corner cut at 45 degrees, its label and four contacts at its foot cut out."""
    pixels.polygon([(4, 2), (21, 2), (26, 7), (26, 28), (4, 28)])
    pixels.rect(8, 6, 22, 16, erase=True)
    for x in (8, 12, 16, 20):
        pixels.rect(x, 22, x + 2, 26, erase=True)


def draw_switch(variant, colour, scale=1.0):
    """The switch's picture for `variant`, named by where a click leads and showing it ('games': in the queue, it leads to
    Compiled Games: a game ready to play; 'queue': in Compiled Games, it leads back to the queue: a cartridge) as a Pillow RGBA
    image in `colour` (the theme's accent, or its greyed colour), `scale` times its 100 % size (30 x 30 px): pixel art drawn at
    that size (_Pixels)."""
    side = round(SWITCH_PIXELS * scale)
    pixels = _Pixels(side, colour, side / SWITCH_PIXELS)
    (_switch_play if variant == 'games' else _switch_cartridge)(pixels)
    return pixels.image



# ---- The pictures as Tk images ---------------------------------------------------------------------------------------------
def glyph_picture(master, symbol, colour, badge=None):
    """The pictogram `symbol` as a Tk image in `colour` (see draw_glyph); `badge` adds the red notification dot."""
    from PIL import ImageTk
    return ImageTk.PhotoImage(draw_glyph(symbol, colour, badge=badge), master=master)


def feature_picture(master, symbol, colour):
    """The picture of a button in the middle of the bar (Front-end, Multiplayer) as a Tk image: 24 px pixel art, FEATURE_SIZE."""
    return glyph_picture(master, symbol, colour)


def switch_picture(master, variant, greyed=False):
    """The switch's picture as a Tk image in the theme's accent (its greyed colour when greyed), sized for the screen's
    scaling up to 125 % (96 dpi: 30 x 30 px)."""
    from PIL import ImageTk
    from .themes import PALETTE
    from .ui_fonts import toolbar_scale
    return ImageTk.PhotoImage(draw_switch(variant, PALETTE['disabled' if greyed else 'gold'], toolbar_scale(master)),
                              master=master)


def draw_picture(name, colour, size=GLYPH_BASE):
    """The hero picture or pictogram `name` as a Pillow RGBA image of `size` px, drawn on the grid of `size` itself."""
    if name in PIXEL_DRAWERS:
        drawer, base = PIXEL_DRAWERS[name]
        pixels = _Pixels(size, colour, size / base)
        drawer(pixels)
        return pixels.image
    return draw_glyph(name, colour, size)


def hero_picture(master, symbol, colour):
    """The picture of `symbol` for a main button of a row (Add ROMs, Play game of Compiled Games, Convert / regenerate), as a
    Tk image: pixel art (draw_picture), else its polylines drawn larger and thicker (gui_drawing.hero_icon). HERO_SIZE (24 px),
    fixed like their neighbours' pictures; Convert / regenerate is CONVERT_BASE px (32) at 100 % and follows the toolbar's
    scale, each size drawn on its own grid."""
    from PIL import ImageTk
    if symbol not in PIXEL_DRAWERS and symbol not in GLYPHS:
        from .gui_drawing import hero_icon
        return hero_icon(master, symbol, colour)
    from .gui_drawing import HERO_SIZE
    size = HERO_SIZE
    if symbol == HERO_CONVERT:
        from .ui_fonts import toolbar_scale
        size = round(CONVERT_BASE * toolbar_scale(master))
    return ImageTk.PhotoImage(draw_picture(symbol, colour, size), master=master)


# The Discord button's picture (1.9.1): Discord's own symbol in white, as Discord's brand resources give it
# (discord.com/branding, « Discord-Symbol-White.png », unmodified; Arthur's choice of 21 Nov 2026 over a drawing of ours),
# only reduced to the toolbar's 18 px box with its proportions kept. It links to the Retro-Recomp server, as Discord's
# guidelines allow; the notice is in THIRD_PARTY_NOTICES.md.
DISCORD_SYMBOL = 'assets/discord-symbol-white.png'



def discord_picture(master, size=18, tint=None):
    """Discord's white symbol centred in a transparent `size` px square (the toolbar pictures' box), 16 px wide like
    their drawings; None when the file cannot be read."""
    from PIL import Image, ImageTk
    try:
        with Image.open(ASSETS / DISCORD_SYMBOL) as image:
            symbol = image.convert('RGBA')
    except (OSError, ValueError):
        return None
    width = size - 2
    height = max(1, round(width * symbol.height / symbol.width))
    symbol = symbol.resize((width, height), Image.Resampling.LANCZOS)
    if tint:     # a light button: the same shape in the text colour (the white symbol would vanish)
        solid = Image.new('RGBA', symbol.size, tint)
        solid.putalpha(symbol.getchannel('A'))
        symbol = solid
    square = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    square.alpha_composite(symbol, ((size - width) // 2, (size - height) // 2))
    return ImageTk.PhotoImage(square, master=master)
