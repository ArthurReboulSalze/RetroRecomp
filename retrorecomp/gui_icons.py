"""The toolbar's and the queue's pictures that need more detail than the shared set of branding.py: our own drawings, as
polylines on the same 16 x 16 grid (make_icon draws them at 18 px, one pixel wide), registered in ICON_PATHS when this
module is imported. Interface only: branding.py, a compiler input, is not touched.

Each picture says what its button does without its text (the text stays set on the button, and the hover hint is
translated): where the queue / Compiled Games switch leads, a cartridge with a plus to add ROMs, all the rows against
the selected rows to convert, a screen for the video timing, arrows going out or in for the full screen."""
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


def _gear(cx, cy, outer, inner, teeth):
    points = []
    for index in range(teeth * 2 + 1):
        radius = outer if index % 2 == 0 else inner
        angle = index * math.pi / teeth
        points += [round(cx + radius * math.cos(angle), 2), round(cy + radius * math.sin(angle), 2)]
    return tuple(points)


# "Go there" badge of the queue / Compiled Games switch, at the bottom right.
_GO = ((11, 13.5, 15.5, 13.5), (13, 11.5, 15.5, 13.5, 13, 15.5))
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


# ---- The hero buttons' pictures: drawn with Pillow, at the size of the screen --------------------------------------
# A polyline one pixel wide cannot carry a gear or a bevelled triangle at the size of the main buttons, so these are
# drawn from our own shapes on a 26 x 26 grid, four times larger, then reduced (smooth edges, transparent background:
# the button's gold or grey shows through). No image file: they are rebuilt at start, for the scaling of the screen.
HERO_GRID = 26
SUPERSAMPLE = 4
# The picture of the hero Play button of Compiled Games: a big hollow play triangle, an outer and a thin inner outline
# with rounded corners (Arthur's pick of 19 Nov 2026, « a, double trait »; the bevel and pixel takes were dropped).
HERO_PLAY = 'play_hollow_double'
# The Convert / regenerate button: a cartridge and a gear (_convert; convert_all keeps its polylines as the fallback).
HERO_CONVERT = 'convert_all'

_TRIANGLE = ((5.0, 2.5), (23.0, 13.0), (5.0, 23.5))      # top left, tip, bottom left of the play triangle


def _mix(colour, other, amount):
    """`colour` moved `amount` of the way to `other` (both '#rrggbb')."""
    a, b = (tuple(int(value[index:index + 2], 16) for index in (1, 3, 5)) for value in (colour, other))
    return '#%02x%02x%02x' % tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


def _scaled(points, factor, about=None):
    centre = about or (sum(x for x, _ in points) / len(points), sum(y for _, y in points) / len(points))
    return tuple((centre[0] + (x - centre[0]) * factor, centre[1] + (y - centre[1]) * factor) for x, y in points)


def _stroke(draw, points, width, colour, scale, closed=True):
    """A polyline of `width` grid units with round corners (a disc at each vertex)."""
    count = len(points)
    for index in range(count if closed else count - 1):
        a, b = points[index], points[(index + 1) % count]
        draw.line([(a[0] * scale, a[1] * scale), (b[0] * scale, b[1] * scale)], fill=colour, width=round(width * scale))
    radius = width * scale / 2
    for x, y in points:
        draw.ellipse([x * scale - radius, y * scale - radius, x * scale + radius, y * scale + radius], fill=colour)


def _gear(draw, centre, scale, colour, clear, body=5.2, tip=7.6, teeth=8, hole=2.1):
    import math
    cx, cy = centre
    draw.ellipse([(cx - body) * scale, (cy - body) * scale, (cx + body) * scale, (cy + body) * scale], fill=colour)
    for index in range(teeth):
        angle = index * 2 * math.pi / teeth
        ux, uy = math.cos(angle), math.sin(angle)
        vx, vy = -uy, ux
        inner, outer = body - 0.6, tip
        wide_in, wide_out = 1.8, 1.3
        corners = [(cx + ux * inner + vx * wide_in, cy + uy * inner + vy * wide_in),
                   (cx + ux * outer + vx * wide_out, cy + uy * outer + vy * wide_out),
                   (cx + ux * outer - vx * wide_out, cy + uy * outer - vy * wide_out),
                   (cx + ux * inner - vx * wide_in, cy + uy * inner - vy * wide_in)]
        draw.polygon([(x * scale, y * scale) for x, y in corners], fill=colour)
    draw.ellipse([(cx - hole) * scale, (cy - hole) * scale, (cx + hole) * scale, (cy + hole) * scale],
                 fill=clear)


def _play_double(draw, scale, colour, highlight, clear):
    outer = _TRIANGLE
    _stroke(draw, outer, 2.5, colour, scale)
    _stroke(draw, _scaled(outer, 0.56, (9.5, 13.0)), 1.1, colour, scale)


DRAWERS = {'play_hollow_double': _play_double}      # drawn at four times the size, then averaged (the older route)
# The pictures of 29 Nov 2026 are pixel art: integer pixels, whole-pixel strokes, nearest neighbour, no averaging (see _Pixels).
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

    def polygon(self, points, erase=False):
        """A convex polygon (design coordinates, any winding): the pixels whose centre is inside it."""
        corners = [(self.u(x), self.u(y)) for x, y in points]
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
DRAWERS.update({name: None for name in PIXEL_DRAWERS})


# ---- The switch between the queue and Compiled Games ------------------------------------------------------------------
# One picture, of where a click leads (Arthur, 29 Nov 2026, flipped back the same day): in the queue a game ready to play (a
# square with its play mark: it leads to Compiled Games), in Compiled Games a cartridge (it leads back to the queue). The caption
# and the hint name the same destination. Both fill the same box of a 30 x 30 px grid at 100 %, in the theme's accent on the dark
# button with its dashed border (gui_drawing: Compiled.Toolbar.TButton); their holes are transparent, so the button's face shows
# through them in every theme.
SWITCH_DARK = '#191919'                        # the dark details of Front-end's picture (_feature_front_end)


class _Pen:
    """Shapes on the switch's grid, in pixels of the supersampled image (`k` pixels a grid unit)."""

    def __init__(self, draw, k, clear=(0, 0, 0, 0)):
        self.draw, self.k, self.clear = draw, k, clear

    def p(self, points):
        return [(x * self.k, y * self.k) for x, y in points]

    def poly(self, points, colour):
        """A filled polygon; colour None cuts a hole (the transparent colour)."""
        self.draw.polygon(self.p(points), fill=self.clear if colour is None else colour)

    def line(self, points, colour, width):
        self.draw.line(self.p(points), fill=colour, width=max(1, round(width * self.k)))

    def box(self, x1, y1, x2, y2, radius, fill=None, outline=None, width=1.0, hole=False):
        if hole:
            fill = self.clear
        self.draw.rounded_rectangle(self.p([(x1, y1), (x2, y2)]), radius=radius * self.k, fill=fill, outline=outline,
                                    width=round(width * self.k) if outline else 0)

    def disc(self, cx, cy, r, colour):
        self.draw.ellipse(self.p([(cx - r, cy - r), (cx + r, cy + r)]), fill=colour)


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


# ---- The two buttons in the middle of the bar (FEATURE_SIZE, 24 px at 100 %): richer pictures (Arthur, 20 Nov 2026) ----

def _feature_front_end(pen, colour):
    """Front-end, Arthur's pick « F3 »: a frame of four covers, the chosen one lit with its play mark, a small pad under it
    (the front-end played from the sofa)."""
    pen.box(1, 0.8, 23, 16.8, 2.0, outline=colour, width=1.5)
    for row in range(2):
        for col in range(2):
            x, y = 4.0 + col * 8.4, 3.6 + row * 6.4
            if (row, col) == (0, 1):
                pen.box(x - 0.3, y - 0.3, x + 7.5, y + 5.5, 0.9, fill=colour)
                cx, cy, size = x + 3.7, y + 2.6, 3.4
                pen.poly([(cx - size * 0.45, cy - size * 0.6), (cx + size * 0.6, cy), (cx - size * 0.45, cy + size * 0.6)],
                         SWITCH_DARK)
            else:
                pen.box(x, y, x + 7.2, y + 5.2, 0.8, outline=colour, width=1.1)
    pen.box(6.5, 18.6, 17.5, 23.4, 2.4, fill=colour)
    pen.box(8.3, 20.6, 11.1, 21.4, 0, fill=SWITCH_DARK)
    pen.box(9.3, 19.6, 10.1, 22.4, 0, fill=SWITCH_DARK)
    pen.disc(14.6, 20.3, 0.75, SWITCH_DARK)
    pen.disc(15.9, 21.8, 0.75, SWITCH_DARK)


def _feature_player(draw, k, cx, top, size, colour, outline=None):
    """A player: a round head over rounded shoulders (the top half of an ellipse), solid or in outline."""
    head = 3.9 * size
    hy = top + head
    sy = hy + head + 1.0 * size
    sw, sh = 7.6 * size, 14.0 * size
    width = round(outline * k) if outline else 0
    body = [(cx - sw) * k, sy * k, (cx + sw) * k, (sy + sh) * k]
    disc = [(cx - head) * k, (hy - head) * k, (cx + head) * k, (hy + head) * k]
    if outline:
        draw.chord(body, 180, 360, outline=colour, width=width)
        draw.ellipse(disc, outline=colour, width=width)
    else:
        draw.chord(body, 180, 360, fill=colour)
        draw.ellipse(disc, fill=colour)
    return head, hy, sy, sw, sh


def _feature_players(image, k, colour):
    """Multiplayer, Arthur's pick of 20 Nov 2026 (« P2, inversé »): two players, the one in front on the left and solid, the
    one behind on the right in outline. A clear gap around the one in front (transparent: right on the button's grey, its
    hover and its greyed look), a lighter rim on it from the top left."""
    from PIL import Image, ImageChops, ImageDraw
    behind = Image.new('RGBA', image.size, (0, 0, 0, 0))
    _feature_player(ImageDraw.Draw(behind), k, 16.0, 1.2, 0.86, colour, outline=1.3)
    gap = Image.new('L', image.size, 0)
    gap_draw = ImageDraw.Draw(gap)
    cx, top, size = 9.0, 5.2, 0.92
    head = 3.9 * size
    hy = top + head
    sy = hy + head + 1.0 * size
    sw, sh = 7.6 * size, 14.0 * size
    gap_draw.ellipse([(cx - head - 1.4) * k, (hy - head - 1.4) * k, (cx + head + 1.4) * k, (hy + head + 1.4) * k], fill=255)
    gap_draw.chord([(cx - sw - 1.4) * k, (sy - 1.4) * k, (cx + sw + 1.4) * k, (sy + sh + 1.4) * k], 180, 360, fill=255)
    alpha = ImageChops.subtract(behind.getchannel('A'), gap)
    behind.putalpha(alpha)
    image.alpha_composite(behind)
    draw = ImageDraw.Draw(image)
    _feature_player(draw, k, cx, top, size, colour)
    rim = _mix(colour, '#ffffff', 0.45)
    draw.arc([(cx - head + 0.7) * k, (hy - head + 0.7) * k, (cx + head - 0.7) * k, (hy + head - 0.7) * k], 195, 285, fill=rim,
             width=round(0.9 * k))
    draw.arc([(cx - sw + 0.8) * k, (sy + 0.8) * k, (cx + sw - 0.8) * k, (sy + sh - 0.8) * k], 190, 245, fill=rim,
             width=round(0.9 * k))


# A drawer takes a _Pen and the colour, or (an `image` drawer, listed in FEATURE_IMAGE) the image itself, `k` and the colour.
FEATURE_DRAWERS = {'front_end': _feature_front_end, 'players': _feature_players}
FEATURE_IMAGE = {'players'}


def feature_picture(master, symbol, colour):
    """The picture of a button in the middle of the bar as a Tk image, at FEATURE_SIZE times the toolbar's scale: drawn with
    Pillow when it has a drawing here, else its polylines two pixels thick (gui_drawing.hero_icon)."""
    from .gui_drawing import FEATURE_SIZE, hero_icon
    from .ui_fonts import toolbar_scale
    size = round(FEATURE_SIZE * toolbar_scale(master))
    if symbol not in FEATURE_DRAWERS:
        return hero_icon(master, symbol, colour, size=size)
    from PIL import Image, ImageDraw, ImageTk
    k = size / FEATURE_SIZE * SUPERSAMPLE
    clear = tuple(int(colour[index:index + 2], 16) for index in (1, 3, 5)) + (0,)
    image = Image.new('RGBA', (size * SUPERSAMPLE, size * SUPERSAMPLE), clear)
    if symbol in FEATURE_IMAGE:
        FEATURE_DRAWERS[symbol](image, k, colour)
    else:
        FEATURE_DRAWERS[symbol](_Pen(ImageDraw.Draw(image), k), colour)
    return ImageTk.PhotoImage(image.resize((size, size), Image.Resampling.LANCZOS), master=master)


def switch_picture(master, variant, greyed=False):
    """The switch's picture as a Tk image in the theme's accent (its greyed colour when greyed), sized for the screen's
    scaling up to 125 % (96 dpi: 30 x 30 px)."""
    from PIL import ImageTk
    from .themes import PALETTE
    from .ui_fonts import toolbar_scale
    return ImageTk.PhotoImage(draw_switch(variant, PALETTE['disabled' if greyed else 'gold'], toolbar_scale(master)),
                              master=master)


def draw_picture(name, colour, size=HERO_GRID, highlight=None):
    """The hero picture `name` as a Pillow RGBA image of `size` px: `colour` for the drawing, `highlight` for the lighter
    edge of the bevelled take (a lighter shade of `colour` when not given). The pixel pictures (PIXEL_DRAWERS) are drawn on
    the grid of `size` itself; the others at four times the size, then averaged."""
    if name in PIXEL_DRAWERS:
        drawer, base = PIXEL_DRAWERS[name]
        pixels = _Pixels(size, colour, size / base)
        drawer(pixels)
        return pixels.image
    from PIL import Image, ImageDraw
    big = size * SUPERSAMPLE
    # Transparent, but in the drawing's own colour: reducing the picture then leaves no dark fringe round it.
    clear = tuple(int(colour[index:index + 2], 16) for index in (1, 3, 5)) + (0,)
    image = Image.new('RGBA', (big, big), clear)
    DRAWERS[name](ImageDraw.Draw(image), big / HERO_GRID, colour, highlight or _mix(colour, '#ffffff', 0.45), clear)
    return image.reduce(SUPERSAMPLE)                    # an exact average of 4 x 4 samples: no ringing


def hero_picture(master, symbol, colour, highlight=None):
    """The picture of `symbol` for a main button of a row (Add ROMs, Play game of Compiled Games, Convert / regenerate), as a
    Tk image: drawn with Pillow when it has a drawing here, else its polylines drawn larger and thicker (gui_drawing.hero_icon).
    HERO_SIZE (24 px), fixed like their neighbours' pictures; Convert / regenerate is CONVERT_BASE px (32) at 100 % and follows
    the toolbar's scale, each size drawn on its own grid."""
    from PIL import ImageTk
    if symbol not in DRAWERS:
        from .gui_drawing import hero_icon
        return hero_icon(master, symbol, colour)
    from .gui_drawing import HERO_SIZE
    size = HERO_SIZE
    if symbol == HERO_CONVERT:
        from .ui_fonts import toolbar_scale
        size = round(CONVERT_BASE * toolbar_scale(master))
    return ImageTk.PhotoImage(draw_picture(symbol, colour, size, highlight), master=master)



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
