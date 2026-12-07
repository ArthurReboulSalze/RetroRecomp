"""The converter's pictograms: our own drawings, in two layers. The polylines of ICONS (on the same 16 x 16 grid as the shared set of
branding.py, registered in ICON_PATHS when this module is imported) are the fallback and the names the older code looks up. The
pictures the window shows are drawn by one helper, `_Canvas` (Arthur, 29 Nov 2026: the designs of the hand-placed pixel set, made
smooth): shapes snapped to the grid of their real size, filled eight times larger and reduced with a box filter, so curves and
diagonals are antialiased while straight strokes stay knife-sharp; no image file, each size its own drawing. Convert, Add ROMs
and the queue / Compiled Games switch follow the toolbar's scale; every other pictogram of the toolbars (GLYPHS, 24 px, strokes
of two pixels), the Front-end's round buttons and pad buttons, the queue's counter, the video timing's screen and the empty
queue's gamepad (PICTURES) go through the same helper. Discord's button keeps Discord's own symbol (a brand, never redrawn).
Interface only: branding.py, a compiler input, is not touched.

Each picture says what its button does without its text (the text stays set on the button, and the hover hint is translated): where
the queue / Compiled Games switch leads, a cartridge with a plus to add ROMs, all the rows against the selected rows to convert,
arrows going round to refresh or retry, arrows going out or in for the full screen."""
from __future__ import annotations

import functools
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


# ---- The smooth pictures ----------------------------------------------------------------------------------------------------
# Every picture of the window is drawn by one helper, `_Canvas` (Arthur, 29 Nov 2026: « smooth, not blurry »): the shapes are
# written in design pixels, each picture is drawn SUPERSAMPLE times larger at its real size (never a resample of another size)
# and reduced with a box filter, so curves and diagonals get antialiased edges while every straight horizontal or vertical
# edge, snapped to the real pixel grid, stays sharp (a pixel fully covered or fully clear, never a half-tone along it).
# The picture of the hero Play button of Compiled Games: a big hollow play triangle, an outer and a thin inner outline
# (Arthur's pick of 19 Nov 2026, « a, double trait »).
HERO_PLAY = 'play_hollow_double'
# The Convert / regenerate button: a cartridge and a gear (_convert; convert_all keeps its polylines as the fallback).
HERO_CONVERT = 'convert_all'
HERO_DRAWERS = {}
SUPERSAMPLE = 8
_DEGREE = math.pi / 180


def _rgb(colour):
    return tuple(int(colour[index:index + 2], 16) for index in (1, 3, 5))


def _circle(cx, cy, rx, ry=None, start=0.0, end=360.0):
    """Points of a circle (or an ellipse, or an arc from `start` to `end` degrees, clockwise from the right as y goes down),
    in real pixels, close enough that the supersampled grid never sees a facet."""
    ry = rx if ry is None else ry
    steps = max(8, math.ceil(abs(end - start) * _DEGREE * max(rx, ry) * SUPERSAMPLE / 2))
    return [(cx + rx * math.cos((start + (end - start) * index / steps) * _DEGREE),
             cy + ry * math.sin((start + (end - start) * index / steps) * _DEGREE)) for index in range(steps + 1)]


def _orientation(points):
    return 1 if sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(points, points[1:] + points[:1])) > 0 else -1


def _directions(points):
    result = []
    for a, b in zip(points, points[1:] + points[:1]):
        length = math.hypot(b[0] - a[0], b[1] - a[1]) or 1.0
        result.append(((b[0] - a[0]) / length, (b[1] - a[1]) / length))
    return result


def _convex(points):
    """For each corner of the polygon: True when it turns the way the polygon goes round (an outer corner)."""
    sign, edges = _orientation(points), _directions(points)
    return [sign * (edges[index - 1][0] * edges[index][1] - edges[index - 1][1] * edges[index][0]) > 0
            for index in range(len(points))]


def _inset(points, distance):
    """The polygon moved `distance` inwards, edge by edge (mitred corners)."""
    sign, edges = _orientation(points), _directions(points)
    lines = [((p[0] + sign * -d[1] * distance, p[1] + sign * d[0] * distance), d) for p, d in zip(points, edges)]
    result = []
    for index in range(len(points)):
        (p1, d1), (p2, d2) = lines[index - 1], lines[index]
        cross = d1[0] * d2[1] - d1[1] * d2[0]
        if abs(cross) < 1e-9:
            result.append(p2)
            continue
        t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / cross
        result.append((p1[0] + d1[0] * t, p1[1] + d1[1] * t))
    return result


def _fillet(points, radii):
    """The polygon with each corner rounded by an arc of its radius (real pixels), tangent to both of its edges."""
    result = []
    count = len(points)
    for index in range(count):
        radius = radii[index]
        vx, vy = points[index]
        if radius <= 0:
            result.append((vx, vy))
            continue
        (px, py), (nx, ny) = points[index - 1], points[(index + 1) % count]
        lu, lw = math.hypot(px - vx, py - vy), math.hypot(nx - vx, ny - vy)
        ux, uy, wx, wy = (px - vx) / lu, (py - vy) / lu, (nx - vx) / lw, (ny - vy) / lw
        angle = math.acos(max(-1.0, min(1.0, ux * wx + uy * wy)))
        if angle < 1e-6 or math.pi - angle < 1e-6:
            result.append((vx, vy))
            continue
        tangent = radius / math.tan(angle / 2)
        if tangent > min(lu, lw) / 2 + 1e-9:            # never past the middle of an edge: a smaller arc
            tangent = min(lu, lw) / 2
            radius = tangent * math.tan(angle / 2)
        bx, by = ux + wx, uy + wy
        length = math.hypot(bx, by)
        reach = radius / math.sin(angle / 2)
        cx, cy = vx + bx / length * reach, vy + by / length * reach
        first = math.atan2(vy + uy * tangent - cy, vx + ux * tangent - cx)
        sweep = math.atan2(vy + wy * tangent - cy, vx + wx * tangent - cx) - first
        sweep = (sweep + math.pi) % (2 * math.pi) - math.pi
        steps = max(2, math.ceil(abs(sweep) * radius * SUPERSAMPLE / 2))
        result += [(cx + radius * math.cos(first + sweep * step / steps), cy + radius * math.sin(first + sweep * step / steps))
                   for step in range(steps + 1)]
    return result


def _clip(points, box):
    """The polygon cut to the box (x1, y1, x2, y2): Sutherland and Hodgman, one side after the other."""
    x1, y1, x2, y2 = box
    for inside, cross in ((lambda p: p[0] >= x1, lambda a, b: (x1, a[1] + (b[1] - a[1]) * (x1 - a[0]) / (b[0] - a[0]))),
                          (lambda p: p[0] <= x2, lambda a, b: (x2, a[1] + (b[1] - a[1]) * (x2 - a[0]) / (b[0] - a[0]))),
                          (lambda p: p[1] >= y1, lambda a, b: (a[0] + (b[0] - a[0]) * (y1 - a[1]) / (b[1] - a[1]), y1)),
                          (lambda p: p[1] <= y2, lambda a, b: (a[0] + (b[0] - a[0]) * (y2 - a[1]) / (b[1] - a[1]), y2))):
        source, points = points, []
        for index, current in enumerate(source):
            previous = source[index - 1]
            if inside(current):
                if not inside(previous):
                    points.append(cross(previous, current))
                points.append(current)
            elif inside(previous):
                points.append(cross(previous, current))
        if not points:
            break
    return points


class _Canvas:
    """The one helper every picture of the window is drawn with: shapes written in design pixels (`scale` = real size over
    design size, 1.0 at 100 %), filled SUPERSAMPLE times larger at the picture's real size, then reduced with a box filter.

    The geometry is snapped to the real pixel grid: a whole design coordinate falls on a whole real pixel and a whole stroke
    width is a whole number of real pixels, so a straight horizontal or vertical edge covers whole pixels exactly and stays
    sharp after the reduction; only curves and diagonals get antialiased edges. Circles and rings take a size whose edges land
    on the grid around a centre on a pixel edge or a pixel centre, so they come out symmetric. A picture in one colour is that
    colour everywhere with its coverage as alpha; a picture in several colours is reduced premultiplied: no dark fringe on any
    button, light or dark."""

    def __init__(self, width, colour, scale=1.0, height=None):
        self.width, self.height, self.scale = width, height or width, scale
        self.stroke_scale = scale            # a stroke's width: the drawing's scale, or 1 to keep its design width (convert_face)
        self.rgb = _rgb(colour)
        self.colours = set()
        self.ink = self.rgb                  # a second colour some drawings use (the pad letters)
        self.origin = (0, 0)
        self.box = None                      # a clip box in real pixels (the pad letters)
        self.big = (self.width * SUPERSAMPLE, self.height * SUPERSAMPLE)
        self.buffer = bytearray(self.big[0] * self.big[1] * 4)

    # The grid -------------------------------------------------------------------------------------------------------------
    def u(self, value):
        """A design edge on the real grid (a whole real pixel)."""
        return math.floor(value * self.scale + 0.5)

    def at(self, value, axis=0):
        """A design coordinate in real pixels: on the grid when it is a whole design pixel, as it is otherwise."""
        value = round(value + self.origin[axis], 6)
        return self.u(value) if float(value).is_integer() else value * self.scale

    def point(self, x, y):
        return self.at(x, 0), self.at(y, 1)

    def thick(self, width):
        """A stroke width: whole design pixels give whole real pixels (at least one); a fraction stays as it is."""
        if float(width).is_integer():
            return max(1, math.floor(width * self.stroke_scale + 0.5))
        return width * self.stroke_scale

    def round_box(self, cx, cy, rx, ry):
        """The real centre and radii of a circle or an ellipse whose extremes fall on the grid: each diameter a whole number of
        pixels, centred on a pixel edge or a pixel centre as the diameter's parity requires."""
        result = []
        for centre, radius, axis in ((cx, rx, 0), (cy, ry, 1)):
            middle = round((centre + self.origin[axis]) * self.scale * 2) / 2
            span = 2 * radius * self.scale
            diameter = max(1, math.floor(span + 0.5))
            if (round(middle * 2) - diameter) % 2:
                diameter += 1 if span > diameter or diameter == 1 else -1
            result.append((middle, diameter / 2))
        return result[0][0], result[1][0], result[0][1], result[1][1]

    # Filling --------------------------------------------------------------------------------------------------------------
    def fill(self, contours, erase=False, rgb=None):
        """Fill `contours` (lists of points in real pixels, even-odd: a contour inside another is a hole) at the supersampled
        size: a pixel of the large grid is filled when its centre is inside or on a side (the same rule on the left and the
        right, so mirrored shapes come out mirrored). `erase` clears it; `rgb` another colour."""
        scale, (width, height) = SUPERSAMPLE, self.big
        rows = {}
        for contour in contours:
            if self.box is not None:
                contour = _clip(contour, self.box)
            points = [(x * scale, y * scale) for x, y in contour]
            for (x0, y0), (x1, y1) in zip(points, points[1:] + points[:1]):
                if y0 == y1:
                    continue
                if y0 > y1:
                    x0, y0, x1, y1 = x1, y1, x0, y0
                slope = (x1 - x0) / (y1 - y0)
                for row in range(max(0, math.ceil(y0 - 0.5)), min(height, math.ceil(y1 - 0.5))):
                    rows.setdefault(row, []).append(x0 + (row + 0.5 - y0) * slope)
        if erase:
            value = bytes(4)
        else:
            colour = rgb or self.rgb
            self.colours.add(colour)
            value = bytes(colour) + b'\xff'
        buffer = self.buffer
        for row, crossings in rows.items():
            crossings.sort()
            base = row * width
            for left, right in zip(crossings[0::2], crossings[1::2]):
                first, last = max(0, math.ceil(left - 0.5)), min(width, math.floor(right - 0.5) + 1)
                if last > first:
                    buffer[(base + first) * 4:(base + last) * 4] = value * (last - first)

    def image(self):
        """The picture at its real size: the supersampled one reduced with a box filter (premultiplied)."""
        from PIL import Image
        large = Image.frombuffer('RGBa', self.big, bytes(self.buffer), 'raw', 'RGBa', 0, 1)
        small = large.reduce(SUPERSAMPLE)
        if len(self.colours) <= 1:            # one colour: that colour everywhere, its coverage as alpha (exact, no fringe)
            picture = Image.new('RGBA', (self.width, self.height), (next(iter(self.colours), self.rgb)) + (0,))
            picture.putalpha(small.split()[3])
            return picture
        return small.convert('RGBA')

    # Shapes, in design pixels ---------------------------------------------------------------------------------------------
    def polygon(self, points, r=0, erase=False, rgb=None):
        """A filled polygon, each corner rounded by `r` design pixels (one radius, or one per corner)."""
        corners = [self.point(x, y) for x, y in points]
        radii = r if isinstance(r, (tuple, list)) else [r] * len(points)
        self.fill([_fillet(corners, [radius * self.scale for radius in radii])], erase, rgb)

    def outline(self, points, width, r=0, erase=False, rgb=None):
        """The polygon's outline `width` thick inside it, its outer corners rounded by `r` (the inner ones follow)."""
        corners = [self.point(x, y) for x, y in points]
        thick = self.thick(width)
        radii = [radius * self.scale for radius in (r if isinstance(r, (tuple, list)) else [r] * len(points))]
        inner = [max(0.0, radius - thick) if convex else (radius + thick if radius > 0 else 0.0)
                 for radius, convex in zip(radii, _convex(corners))]
        self.fill([_fillet(corners, radii), _fillet(_inset(corners, thick), inner)], erase, rgb)

    def rect(self, x1, y1, x2, y2, r=0, erase=False, rgb=None):
        self.polygon([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], r, erase, rgb)

    def frame(self, x1, y1, x2, y2, width, r=0, erase=False, rgb=None):
        self.outline([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], width, r, erase, rgb)

    def stadium(self, x1, y1, x2, y2, erase=False, rgb=None):
        """A pill: a rectangle whose short ends are half circles (a circle when it is square)."""
        self.fill([self.stadium_points(x1, y1, x2, y2)], erase, rgb)

    def stadium_points(self, x1, y1, x2, y2):
        corners = [self.point(x1, y1), self.point(x2, y1), self.point(x2, y2), self.point(x1, y2)]
        radius = min(corners[1][0] - corners[0][0], corners[2][1] - corners[1][1]) / 2
        return _fillet(corners, [radius] * 4)

    def disc(self, cx, cy, radius, erase=False, rgb=None):
        x, y, rx, ry = self.round_box(cx, cy, radius, radius)
        self.fill([_circle(x, y, rx, ry)], erase, rgb)

    def ring(self, cx, cy, radius, width, ry=None, erase=False, rgb=None):
        """A ring (an elliptic one with `ry`) `width` thick inside its outer edge."""
        x, y, rx, ry = self.round_box(cx, cy, radius, radius if ry is None else ry)
        thick = self.thick(width)
        self.fill([_circle(x, y, rx, ry), _circle(x, y, rx - thick, ry - thick)], erase, rgb)

    def arc(self, cx, cy, radius, width, start, end, erase=False, rgb=None):
        """A piece of a ring from `start` to `end` degrees (clockwise from the right), cut square to the circle."""
        x, y, outer, _ = self.round_box(cx, cy, radius, radius)
        inner = outer - self.thick(width)
        self.fill([_circle(x, y, outer, outer, start, end) + _circle(x, y, inner, inner, end, start)], erase, rgb)

    def path(self, points, width, cap='butt', join='round', erase=False, rgb=None):
        """A stroke `width` thick along `points`. Straight horizontal and vertical pieces are snapped so that their edges fall
        on the grid; `join` 'round' rounds each bend, 'miter' squares a right angle; `cap` 'round' rounds both ends."""
        thick, half = self.thick(width), self.thick(width) / 2

        def centre(value, axis):
            value = round(value + self.origin[axis], 6)
            if float(value * 2).is_integer():
                return math.floor(value * self.scale - half + 0.5) + half
            return value * self.scale

        line = [(centre(x, 0), centre(y, 1)) for x, y in points]
        last = len(line) - 1
        for index, ((x0, y0), (x1, y1)) in enumerate(zip(line, line[1:])):
            length = math.hypot(x1 - x0, y1 - y0) or 1.0
            dx, dy = (x1 - x0) / length, (y1 - y0) / length
            grow0 = half if (index > 0 and join == 'miter') or (index == 0 and cap == 'square') else 0
            grow1 = half if (index + 1 < last and join == 'miter') or (index + 1 == last and cap == 'square') else 0
            ax, ay, bx, by = x0 - dx * grow0, y0 - dy * grow0, x1 + dx * grow1, y1 + dy * grow1
            nx, ny = -dy * half, dx * half
            self.fill([[(ax + nx, ay + ny), (bx + nx, by + ny), (bx - nx, by - ny), (ax - nx, ay - ny)]], erase, rgb)
        for index, (x, y) in enumerate(line):
            if (0 < index < last and join == 'round') or (index in (0, last) and cap == 'round'):
                self.fill([_circle(x, y, half)], erase, rgb)

    def line(self, x1, y1, x2, y2, width, cap='butt', erase=False, rgb=None):
        self.path([(x1, y1), (x2, y2)], width, cap, erase=erase, rgb=rgb)


# The outer corner radius of the set's frames (two pixels thick: the inner corner keeps half a pixel of roundness).
CORNER = 2.5


# Convert / regenerate: 32 px at 100 % (CONVERT_BASE; 25 % more than its neighbours' 24 px picture, so the button is about 25 %
# larger), a cartridge in outline with its label window and three contacts, one gear over its bottom right corner in a clear ring.
CONVERT_BASE = 32
# The size it is shown at, 100 %: 40 px since Arthur's choice of 3 December 2026 (form B: a larger picture, the word under it).
CONVERT_SIZE = 40


def _gear(p, cx, cy, body, tip, half, hole, teeth=8):
    """A gear: a disc of radius `body`, `teeth` square teeth out to `tip`, `half` wide each side of their axis, a hole."""
    p.disc(cx, cy, body)
    for index in range(teeth):
        angle = index * 2 * math.pi / teeth
        along, across = (math.cos(angle), math.sin(angle)), (-math.sin(angle), math.cos(angle))
        p.polygon([(round(cx + along[0] * reach + across[0] * side, 6), round(cy + along[1] * reach + across[1] * side, 6))
                   for reach, side in ((body - 1, -half), (tip, -half), (tip, half), (body - 1, half))])
    p.disc(cx, cy, hole, erase=True)


def _convert(p):
    p.frame(3, 2, 22, 28, 2, r=3)
    p.frame(7, 6, 18, 14, 2, r=1)
    for x in (6, 9, 12):
        p.rect(x, 19, x + 2, 24)
    p.disc(23, 23, 9, erase=True)                         # the ring between the gear and the outline it cuts
    _gear(p, 23, 23, 6, 8, 2, 3)


# Add ROMs: 24 px at 100 % (HERO_SIZE), the same cartridge with a plus in a clear ring at its top right corner.
ADD_ROMS_BASE = 24


def _add_roms(p):
    p.frame(2, 4, 16, 23, 2, r=2)
    p.frame(5, 8, 13, 14, 1)
    for x in (5, 8, 11):
        p.rect(x, 17, x + 2, 20)
    p.disc(18, 6, 6, erase=True)
    p.rect(17, 2, 19, 10)
    p.rect(14, 5, 22, 7)




def _turned(points, centre, degrees):
    """`points` turned by `degrees` about `centre` (a shape of the fan below, drawn straight and then tilted)."""
    cosine, sine = math.cos(degrees * _DEGREE), math.sin(degrees * _DEGREE)
    return [(round(centre[0] + (x - centre[0]) * cosine - (y - centre[1]) * sine, 4),
             round(centre[1] + (x - centre[0]) * sine + (y - centre[1]) * cosine, 4)) for x, y in points]


def _cartridge_at(p, left, top, right, bottom, centre=None, degrees=0, window=True):
    """One cartridge in outline: the body, its label window and three contacts, tilted about `centre`. It first clears what
    lies behind it, so that cartridges in front of each other stay readable."""
    centre = centre or (0, 0)

    def shape(x1, y1, x2, y2):
        return _turned([(x1, y1), (x2, y1), (x2, y2), (x1, y2)], centre, degrees)

    p.polygon(shape(left - 1, top - 1, right + 1, bottom + 1), r=3, erase=True)
    p.outline(shape(left, top, right, bottom), 2, r=3)
    if window:
        p.outline(shape(left + 3.5, top + 4, right - 3.5, top + 10), 2, r=1)
    for x in (left + 3, left + 6.5):
        p.polygon(shape(x, bottom - 8, x + 2, bottom - 3))


def _convert_all_picture(p):
    """Convert all (Arthur's sheet 01, 6 December 2026): three cartridges fanned out from their lower end."""
    pivot = (16, 34)
    _cartridge_at(p, 9.5, 8, 21.5, 29, pivot, -26, window=False)
    _cartridge_at(p, 9.5, 8, 21.5, 29, pivot, 26, window=False)
    _cartridge_at(p, 9.5, 5, 21.5, 29, pivot, 0)


def _convert_one_picture(p):
    """Convert (the selected rows): one cartridge, as the one of Convert all."""
    _cartridge_at(p, 8, 2, 24, 29)


HERO_DRAWERS.update({HERO_CONVERT: (_convert, CONVERT_BASE), 'add_roms': (_add_roms, ADD_ROMS_BASE),
                     'convert_fan': (_convert_all_picture, CONVERT_BASE), 'convert_one': (_convert_one_picture, CONVERT_BASE)})

# ---- The pictograms of the toolbars: one set, 24 px --------------------------------------------------------------------------
# The designs of the hand-placed pixel set (29 Nov 2026) redrawn as shapes (same day, « smooth »): a 24 px box, a live area of
# about 20 px (round shapes 20 across, square ones 18 or less), strokes of two pixels, symmetric shapes on the box's own axis
# (x = 12), frames with softly rounded corners. A picture is drawn once for the colour it is asked in; the greyed look is the
# same drawing in the disabled colour. A larger box draws the same design at its own size (each size its own render).
GLYPH_BASE = 24
GLYPHS = {}            # name -> drawer of the 24 px design
PICTURES = {}          # the other pictures, at their own size: name -> (drawer, width, height)


def _glyph(name):
    def register(drawer):
        GLYPHS[name] = drawer
        return drawer
    return register


_FOLDER = [(2, 4), (9, 4), (11, 6), (22, 6), (22, 22), (2, 22)]
_FOLDER_RADII = (CORNER, 1, 1, CORNER, CORNER, CORNER)


@_glyph('folder')
def _folder(p):
    p.outline(_FOLDER, 2, _FOLDER_RADII)


def _folder_with_plus(p):
    """The folder with a plus at its top right corner, in a clear corner."""
    _folder(p)
    p.rect(14, 0, 24, 10, erase=True)
    p.rect(18, 1, 20, 9)
    p.rect(15, 4, 23, 6)


@_glyph('add_rom_folder')
def _add_rom_folder(p):
    _folder_with_plus(p)
    p.polygon([(7, 10), (13, 10), (15, 12), (15, 17), (7, 17)], r=0.5)     # a small cartridge, its label window open
    p.rect(9, 13, 13, 15, erase=True)


@_glyph('add_exe_folder')
def _add_exe_folder(p):
    _folder_with_plus(p)
    p.polygon([(9, 10), (15, 13), (9, 16)], r=0.5)


@_glyph('clear')
def _clear(p):
    p.rect(2, 3, 22, 5)
    p.rect(2, 8, 17, 10)
    p.rect(2, 13, 12, 15)
    p.rect(2, 18, 12, 20)
    p.line(14.75, 13.25, 21.25, 19.75, 2, cap='round')
    p.line(21.25, 13.25, 14.75, 19.75, 2, cap='round')


@_glyph('new_paths')
def _new_paths(p):
    p.polygon([(5, 1.5), (8.5, 5), (1.5, 5)])
    p.path([(5, 5), (5, 12), (9, 16), (9, 22)], 2)
    p.path([(9, 16), (13, 12), (18, 12)], 2)
    p.polygon([(18, 8.5), (21.5, 12), (18, 15.5)])
    p.rect(18, 16, 20, 22)
    p.rect(16, 18, 22, 20)


@_glyph('network')
def _network(p):
    """The shared base: a brain, two lobes with notches top and bottom, the fissure and three folds a side."""
    p.ring(12, 11.5, 11, 2, ry=8.5)
    p.rect(11, 3, 13, 4, erase=True)
    p.rect(11, 19, 13, 20, erase=True)
    p.rect(11, 5, 13, 18)
    for fold in (((6, 7), (8, 7), (10, 9), (8, 9)), ((4, 10), (7, 10), (9, 12), (6, 12)),
                 ((5.5, 14), (8.5, 14), (10.5, 16), (7.5, 16))):          # slanted folds, flat on the grid top and bottom
        p.polygon(fold)
        p.polygon([(24 - x, y) for x, y in fold])


@_glyph('visible')
def _visible(p):
    """« Visible » (Arthur, 7 December 2026): this PC seen on the network, a dot sending two waves to each side."""
    p.ring(12, 12, 2.5, 2.5)
    for radius in (6.5, 10.5):
        p.arc(12, 12, radius, 2, -42, 42)
        p.arc(12, 12, radius, 2, 138, 222)


@_glyph('options')
def _options(p):
    """A light gear: a two-pixel ring, eight square teeth, a small hub ring."""
    p.ring(12, 12, 8, 2)
    for index in range(8):
        angle = index * math.pi / 4
        along, across = (math.cos(angle), math.sin(angle)), (-math.sin(angle), math.cos(angle))
        p.polygon([(round(12 + along[0] * reach + across[0] * side, 6), round(12 + along[1] * reach + across[1] * side, 6))
                   for reach, side in ((7, -2), (10, -2), (10, 2), (7, 2))])
    p.ring(12, 12, 3, 2)


@_glyph('info')
def _info(p):
    p.ring(12, 12, 10, 2)
    p.rect(11, 6, 13, 8, r=0.5)
    p.rect(11, 10, 13, 18)


@_glyph('help')
def _help(p):
    p.ring(12, 12, 10, 2)
    p.arc(12, 10, 3, 2, 180, 390)
    p.path([(12 + 2 * math.cos(30 * _DEGREE), 10 + 2 * math.sin(30 * _DEGREE)), (12, 12.25), (12, 14)], 2)
    p.rect(11, 15, 13, 17, r=0.5)


@_glyph('download')
def _download(p):
    p.rect(11, 3, 13, 15)
    p.path([(6, 9), (12, 15), (18, 9)], 2, cap='round')
    p.path([(4, 16), (4, 20), (20, 20), (20, 16)], 2)


@_glyph('report')
def _report(p):
    p.frame(2, 3, 22, 17, 2, r=CORNER)
    p.polygon([(5, 16), (9, 16), (5, 21)], r=(0, 0, 0.5))
    p.rect(11, 6, 13, 11)
    p.rect(11, 12, 13, 14, r=0.5)


@_glyph('book_in')
def _book_in(p):
    """Knowledge (Arthur's drawing B of sheet 02, 6 December 2026): a closed book with an arrow going in through its spine, white
    like the other pictograms."""
    p.frame(9, 2, 22, 22, 2, r=CORNER)
    p.rect(9, 16, 22, 18)
    p.rect(8, 7, 11, 13, erase=True)           # the gap the arrow goes through
    p.rect(2, 9, 13, 11)
    p.path([(9, 5), (13, 10), (9, 15)], 2, cap='round')


@_glyph('stop')
def _stop(p):
    p.rect(5, 5, 19, 19, r=2)


@_glyph('pause')
def _pause(p):
    """Pause the running conversions (U13, 7 December 2026): two bars, as on a player."""
    p.rect(5, 4, 10, 20, r=1)
    p.rect(14, 4, 19, 20, r=1)


@_glyph('resume')
def _resume(p):
    """Resume them: the triangle of a player."""
    p.polygon([(6, 3), (20, 12), (6, 21)], r=0.5)


@_glyph('memory_chip')
def _memory_chip(p):
    p.frame(6, 6, 18, 18, 2, r=1.5)
    for at in (7, 11, 15):
        p.rect(at, 2, at + 2, 6)
        p.rect(at, 18, at + 2, 22)
        p.rect(2, at, 6, at + 2)
        p.rect(18, at, 22, at + 2)
    p.rect(10, 10, 14, 14, r=0.5)


@_glyph('convert_selected')
def _convert_selected(p):
    p.frame(2, 1, 14, 7, 2, r=1)
    p.rect(2, 9, 14, 15, r=1)
    p.frame(2, 17, 14, 23, 2, r=1)
    p.polygon([(16, 6), (22, 12), (16, 18)], r=0.5)


def _round_arrows(p, centre, radius, head, base, depth):
    """Two arrows going round a ring (refresh): the upper arc ends in a head pointing down on the right, the lower one is the
    same turned half a turn. `head` is the half width of a head, `base` where its flat side crosses (from the centre)."""
    middle = radius - 1
    turn = math.degrees(math.asin(base / middle))
    p.arc(centre, centre, radius, 2, 213, 362 + turn)
    p.arc(centre, centre, radius, 2, 33, 182 + turn)
    p.polygon([(centre + middle - head, centre + base), (centre + middle + head, centre + base),
               (centre + middle, centre + base + depth)])
    p.polygon([(centre - middle + head, centre - base), (centre - middle - head, centre - base),
               (centre - middle, centre - base - depth)])


@_glyph('refresh')
def _refresh(p):
    _round_arrows(p, 12, 9, 3, -2, 3)


@_glyph('retry_failed')
def _retry_failed(p):
    _round_arrows(p, 12, 9, 3, -2, 3)
    p.rect(11, 7, 13, 13)
    p.rect(11, 15, 13, 17, r=0.5)


def _picture_frame(p):
    """A picture (a cover): a frame, two mountains and a sun, a clear corner at the bottom right for its badge."""
    p.frame(2, 2, 18, 18, 2, r=CORNER)
    p.polygon([(4, 12.5), (8, 8.5), (11.5, 12), (13, 10.5), (16, 13.5), (16, 16.5), (4, 16.5)])
    p.disc(13, 7, 1)
    p.disc(19, 19, 5.5, erase=True)


@_glyph('cover_choose')
def _cover_choose(p):
    _picture_frame(p)
    p.rect(18, 15, 20, 23)
    p.rect(15, 18, 23, 20)


@_glyph('cover_auto')
def _cover_auto(p):
    _picture_frame(p)
    p.polygon([(19, 14.5), (20.4, 17.6), (23.5, 19), (20.4, 20.4), (19, 23.5), (17.6, 20.4), (14.5, 19), (17.6, 17.6)])


@_glyph('play_game')
def _play_game(p):
    p.frame(4, 1, 20, 23, 2, r=CORNER)
    p.polygon([(8, 8), (16, 12), (8, 16)], r=0.5)


_BRACKETS = {'fullscreen_enter': (((4, 10), (4, 4), (10, 4)), ((14, 4), (20, 4), (20, 10)),
                                  ((4, 14), (4, 20), (10, 20)), ((14, 20), (20, 20), (20, 14))),
             'fullscreen_exit': (((8, 3), (8, 8), (3, 8)), ((16, 3), (16, 8), (21, 8)),
                                 ((3, 16), (8, 16), (8, 21)), ((21, 16), (16, 16), (16, 21)))}


def _brackets(name):
    def draw(p):
        for bracket in _BRACKETS[name]:
            p.path(bracket, 2, join='miter')
    return draw


for _name in _BRACKETS:
    GLYPHS[_name] = _brackets(_name)


@_glyph('front_end')
def _front_end(p):
    """A screen of three covers, the middle one lit with its play mark, on a stand."""
    p.frame(1, 2, 23, 18, 2, r=CORNER)
    p.frame(4, 5, 9, 15, 1)
    p.rect(10, 5, 15, 15)
    p.polygon([(11, 7), (14, 10), (11, 13)], erase=True)
    p.frame(16, 5, 21, 15, 1)
    p.rect(9, 19, 15, 21)
    p.rect(7, 20, 17, 22, r=1)


@_glyph('players')
def _players(p):
    """Two players: the one in front solid on the left, the one behind in outline."""
    p.ring(17, 6, 4, 2)
    p.outline([(12, 11), (23, 11), (23, 22), (12, 22)], 2, r=(5, 5, 0, 0))
    p.polygon([(0, 13), (16, 13), (16, 24), (0, 24)], r=(5, 5, 0, 0), erase=True)
    p.disc(8, 9, 5, erase=True)
    p.disc(8, 9, 4)
    p.polygon([(1, 14), (15, 14), (15, 22), (1, 22)], r=(4, 4, 0, 0))


@_glyph('play_hollow_double')
def _play_hollow_double(p):
    p.outline([(3, 2), (23, 12), (3, 22)], 2, r=1)
    # the thin inner line: one pixel on its upright side (on the grid), a little more across its slopes so they still read
    p.fill([[p.point(8, 8), p.point(16, 12), p.point(8, 16)], [p.point(9, 9.9), p.point(13.2, 12), p.point(9, 14.1)]])


# The red notification dot of the update and New paths buttons: a 6 px disc centred on the corner (19, 5) of the 24 px box,
# in a clear ring one pixel wide (8 px), so that it never touches the drawing.
def _badge(p, colour):
    p.disc(19, 5, 4, erase=True)
    p.disc(19, 5, 3, rgb=_rgb(colour))


@functools.lru_cache(maxsize=1024)
def _glyph_image(name, colour, size, badge):
    p = _Canvas(size, colour, size / GLYPH_BASE)
    GLYPHS[name](p)
    if badge:
        _badge(p, badge)
    return p.image()


def draw_glyph(name, colour, size=GLYPH_BASE, badge=None):
    """The pictogram `name` as a Pillow RGBA image of `size` px in `colour` (smooth, see _Canvas), with the notification dot
    in `badge` when given. The 24 px design drawn at `size` itself."""
    return _glyph_image(name, colour, size, badge).copy()


# ---- The other pictures, each at its own size ------------------------------------------------------------------------------
# The Front-end's round buttons (favourites, search, scan): a solid star (the favourites shown) and its outline, a loupe and two
# arrows going round, one drawing for the window's size and one for full screen; the queue's counter (a stack of three
# cartridges, 14 px), the video timing's small screen (18 px) and the empty queue's gamepad (50 x 32).
def _star_points(p):
    """A five-pointed star filling the picture, its shoulders (the flat line across) on the pixel grid."""
    outer = min(p.height / (1 + math.cos(36 * _DEGREE)), p.width / (2 * math.sin(72 * _DEGREE)))
    inner = outer * math.sin(18 * _DEGREE) / math.sin(54 * _DEGREE)
    top = (p.height - outer * (1 + math.cos(36 * _DEGREE))) / 2
    centre = top + outer
    centre += round(centre - outer * math.sin(18 * _DEGREE)) - (centre - outer * math.sin(18 * _DEGREE))
    points = []
    for index in range(10):
        reach = outer if index % 2 == 0 else inner
        angle = (-90 + 36 * index) * _DEGREE
        points.append((round(p.width / 2 + reach * math.cos(angle), 6), round(centre + reach * math.sin(angle), 6)))
    return points


def _star(p):
    p.polygon(_star_points(p))


def _star_outline(p):
    p.outline(_star_points(p), 1.25 if p.width < 16 else 1.5)


def _refresh_small(p):
    centre = p.width // 2
    _round_arrows(p, centre, centre - 2, 3, -1, 3)


def _loupe(p):
    radius = 5 if p.width < 17 else 6
    centre = radius + 1
    p.ring(centre, centre, radius, 2)
    reach = radius * math.sqrt(0.5)
    end = p.width - 2 + (0.3 if p.width > 16 else 0)
    p.line(round(centre + reach - 0.3, 6), round(centre + reach - 0.3, 6), end, end, 2, cap='round')


def _queue_stack(p):
    p.frame(1, 5, 10, 14, 1)
    p.path([(3.5, 5), (3.5, 3.5), (11.5, 3.5), (11.5, 11.5), (10, 11.5)], 1, join='miter')
    p.path([(5.5, 3), (5.5, 1.5), (13.5, 1.5), (13.5, 9.5), (12, 9.5)], 1, join='miter')


def _screen(p):
    p.frame(1, 2, 17, 13, 2, r=2)
    p.rect(8, 13, 10, 15)
    p.rect(5, 15, 13, 16)


def _gamepad(p):
    """The outline of a controller (strokes of three pixels), its cross on the left and two round buttons on the right."""
    p.outline([(0, 0), (50, 0), (50, 32), (34, 32), (34, 20), (16, 20), (16, 32), (0, 32)], 3, r=(7, 7, 6, 6, 3, 3, 6, 6))
    p.rect(11, 5, 14, 15)
    p.rect(8, 9, 17, 12)
    p.disc(35, 8, 3)
    p.disc(42, 13, 3)


for _size in (13, 15, 17):
    PICTURES[f'star{_size}'] = (_star, _size, _size)
    PICTURES[f'star_outline{_size}'] = (_star_outline, _size, _size)
for _size in (16, 18):
    PICTURES[f'refresh{_size}'] = (_refresh_small, _size, _size)
    PICTURES[f'loupe{_size}'] = (_loupe, _size, _size)
PICTURES.update({'queue_stack': (_queue_stack, 14, 14), 'screen': (_screen, 18, 18), 'gamepad': (_gamepad, 50, 32)})


@functools.lru_cache(maxsize=256)
def _picture_image(name, colour):
    drawer, width, height = PICTURES[name]
    p = _Canvas(width, colour, height=height)
    drawer(p)
    return p.image()


def pixel_image(name, colour):
    """The picture `name` of PICTURES as a Pillow RGBA image of its own size, in `colour` (smooth, see _Canvas)."""
    return _picture_image(name, colour).copy()


def pixel_picture(master, name, colour):
    """The picture `name` as a Tk image (see pixel_image)."""
    from PIL import ImageTk
    return ImageTk.PhotoImage(pixel_image(name, colour), master=master)


def sized(kind, size):
    """The name of the picture of `kind` ('star', 'star_outline', 'refresh', 'loupe') drawn for the size nearest `size` (each
    size is its own drawing: the front-end's window and full-screen sizes)."""
    sizes = sorted(int(name[len(kind):]) for name in PICTURES if name[len(kind):].isdigit() and name.startswith(kind))
    return kind + str(min(sizes, key=lambda drawn: (abs(drawn - size), drawn)))


# ---- The Front-end's pad buttons (its footer and its strip) --------------------------------------------------------------
# The buttons of a gamepad as small pictures (Arthur's list, 29 Nov 2026): A green, B red, X blue, Y yellow as round buttons, the
# shoulders and triggers (LB, RB, L2, R2), View and Menu as pills. Smooth (_Canvas): a round face, the letters drawn as shapes
# (two-pixel strokes, ten pixels tall, their straight strokes on the grid, in the middle of the button), a lighter line just
# inside the top edge and a darker bottom edge, so that it reads as a button and stays outlined on a light footer as on a dark one.
PAD_FACES = {'A': '#3c7d4a', 'B': '#8a3b3b', 'X': '#365f8f', 'Y': '#84742a'}   # Y a shade darker: white reads at 4.5:1
PAD_INK = '#ffffff'
LETTER_HEIGHT = 10


def _letter_a(p):
    p.fill([[p.point(x, y) for x, y in ((3, 0), (5, 0), (8, 10), (6, 10), (5.4, 8), (2.6, 8), (2, 10), (0, 10))],
            [p.point(x, y) for x, y in ((4, 10 / 3), (4.8, 6), (3.2, 6))]], rgb=p.ink)


def _letter_b(p):
    p.rect(0, 0, 2, 10, rgb=p.ink)
    p.frame(0, 0, 7, 6, 2, r=(0, 2.5, 2.5, 0), rgb=p.ink)
    p.frame(0, 4, 8, 10, 2, r=(0, 3, 3, 0), rgb=p.ink)


def _letter_x(p):
    p.polygon([(0, 0), (2.3, 0), (8, 10), (5.7, 10)], rgb=p.ink)
    p.polygon([(5.7, 0), (8, 0), (2.3, 10), (0, 10)], rgb=p.ink)


def _letter_y(p):
    p.polygon([(0, 0), (2.3, 0), (5, 4.75), (5, 6), (3, 6), (3, 5.25)], rgb=p.ink)
    p.polygon([(5.7, 0), (8, 0), (5, 5.25), (5, 6), (3, 6), (3, 4.75)], rgb=p.ink)
    p.rect(3, 5, 5, 10, rgb=p.ink)


def _letter_l(p):
    p.rect(0, 0, 2, 10, rgb=p.ink)
    p.rect(0, 8, 8, 10, rgb=p.ink)


def _letter_r(p):
    p.rect(0, 0, 2, 10, rgb=p.ink)
    p.frame(0, 0, 8, 6, 2, r=(0, 3, 3, 0), rgb=p.ink)
    p.polygon([(3, 5), (5.4, 5), (8, 10), (5.6, 10)], rgb=p.ink)


def _letter_2(p):
    p.arc(4, 4, 4, 2, 165, 385, rgb=p.ink)
    p.polygon([(5.8, 4.85), (7.65, 5.7), (2.9, 8.5), (0, 8.5)], rgb=p.ink)
    p.rect(0, 8, 8, 10, rgb=p.ink)


def _letter_menu(p):
    for y in (0, 4, 8):
        p.rect(0, y, 10, y + 2, rgb=p.ink)


def _letter_view(p):
    p.frame(0, 3, 7, 10, 1, rgb=p.ink)
    p.path([(3.5, 3), (3.5, 0.5), (9.5, 0.5), (9.5, 6.5), (7, 6.5)], 1, join='miter', rgb=p.ink)


# Each letter: its width and its drawing on a 10 px tall box. Menu (Start): three bars; View (Back): two overlapping screens.
LETTERS = {'A': (8, _letter_a), 'B': (8, _letter_b), 'X': (8, _letter_x), 'Y': (8, _letter_y), 'L': (8, _letter_l),
           'R': (8, _letter_r), '2': (8, _letter_2), 'MENU': (10, _letter_menu), 'VIEW': (10, _letter_view)}


def pad_label(text):
    """The letters of `text` that have a drawing (one name, as MENU, or one per character), or None when one has none (the
    keyboard's keys: their names are translated, so they stay text)."""
    if text in LETTERS:
        return (text,)
    if not text or any(char not in LETTERS for char in text):
        return None
    return tuple(text)


def _label_width(label):
    return sum(LETTERS[letter][0] for letter in label) + 2 * (len(label) - 1)


def pad_button_width(text, height, text_width=0):
    """The width of the button for `text` at `height`: round for one letter (A, B, X, Y), a pill around the letters or the
    measured text (`text_width`, the keyboard's keys) otherwise. Always even, like the height, so it is centred on the grid."""
    label = pad_label(text)
    if label is not None and len(text) == 1:
        return height
    inner = _label_width(label) if label is not None else text_width
    return max(height, inner + height // 2 + 2) + (max(height, inner + height // 2 + 2) % 2)


def _shade(colour, towards, amount):
    rgb, target = _rgb(colour), _rgb(towards)
    return '#%02x%02x%02x' % tuple(round(a + (b - a) * amount) for a, b in zip(rgb, target))


@functools.lru_cache(maxsize=256)
def _pad_image(text, fill, ink, height, width):
    p = _Canvas(width, fill, height=height)
    p.stadium(0, 0, width, height, rgb=_rgb(_shade(fill, '#000000', 0.32)))     # the darker bottom edge...
    p.stadium(0, 0, width, height - 1)                                          # ...under the face
    middle = (0, 0, width, height / 2)                                          # the highlight: a crescent inside the top edge
    p.fill([_clip(p.stadium_points(1, 1, width - 1, height - 1), middle), _clip(p.stadium_points(1, 2, width - 1, height), middle)],
           rgb=_rgb(_shade(fill, '#ffffff', 0.38)))
    label = pad_label(text)
    if label is not None:
        p.ink = _rgb(ink)
        left, top = (width - _label_width(label)) // 2, (height - LETTER_HEIGHT) // 2
        for letter in label:
            letter_width, drawer = LETTERS[letter]
            p.origin = (left, top)
            p.box = (left, top, left + letter_width, top + LETTER_HEIGHT)
            drawer(p)
            left += letter_width + 2
        p.origin, p.box = (0, 0), None
    return p.image()


def pad_button(text, fill, ink, height, width=None):
    """The pad button `text` as a Pillow RGBA image `width` x `height` (even): its face in `fill`, its letters in `ink` (none
    for a keyboard key: the caller writes its name over it), a lighter line inside its top edge and a darker bottom edge."""
    height -= height % 2
    return _pad_image(text, fill, ink, height, width or pad_button_width(text, height)).copy()


def pad_picture(master, text, fill, ink, height, width=None):
    """The pad button as a Tk image (see pad_button)."""
    from PIL import ImageTk
    return ImageTk.PhotoImage(pad_button(text, fill, ink, height, width), master=master)


# ---- The switch between the queue and Compiled Games ------------------------------------------------------------------
# One picture, of where a click leads (Arthur, 29 Nov 2026, flipped back the same day): in the queue a game ready to play (a
# square with its play mark: it leads to Compiled Games), in Compiled Games a cartridge (it leads back to the queue). The caption
# and the hint name the same destination. Both fill the same box of a 30 x 30 px grid at 100 %, in the theme's accent on the dark
# button with its dashed border (gui_drawing: Compiled.Toolbar.TButton); their holes are transparent, so the button's face shows
# through them in every theme.
SWITCH_PIXELS = 30


def _switch_play(p):
    """A game ready to play: a rounded square with the play mark cut out of it."""
    p.rect(2, 2, 28, 28, r=4)
    p.polygon([(11, 9), (23, 15), (11, 21)], r=1, erase=True)


def _switch_cartridge(p):
    """A cartridge: the top right corner cut at 45 degrees, its label and four contacts at its foot cut out."""
    p.polygon([(4, 2), (21, 2), (26, 7), (26, 28), (4, 28)], r=(1.5, 1, 1, 1.5, 1.5))
    p.rect(8, 6, 22, 16, r=0.5, erase=True)
    for x in (8, 12, 16, 20):
        p.rect(x, 22, x + 2, 26, erase=True)


@functools.lru_cache(maxsize=64)
def _switch_image(variant, colour, scale):
    side = round(SWITCH_PIXELS * scale)
    p = _Canvas(side, colour, side / SWITCH_PIXELS)
    (_switch_play if variant == 'games' else _switch_cartridge)(p)
    return p.image()


def draw_switch(variant, colour, scale=1.0):
    """The switch's picture for `variant`, named by where a click leads and showing it ('games': in the queue, it leads to
    Compiled Games: a game ready to play; 'queue': in Compiled Games, it leads back to the queue: a cartridge) as a Pillow RGBA
    image in `colour` (the theme's accent, or its greyed colour), `scale` times its 100 % size (30 x 30 px), drawn at that size."""
    return _switch_image(variant, colour, scale).copy()


# ---- The pictures as Tk images ---------------------------------------------------------------------------------------------
def glyph_picture(master, symbol, colour, badge=None):
    from . import splash_tick
    splash_tick.tick()                      # the start-up cartridge's beat while the window builds
    """The pictogram `symbol` as a Tk image in `colour` (see draw_glyph); `badge` adds the red notification dot."""
    from PIL import ImageTk
    return ImageTk.PhotoImage(draw_glyph(symbol, colour, badge=badge), master=master)


def feature_picture(master, symbol, colour):
    """The picture of a button in the middle of the bar (Front-end, Multiplayer) as a Tk image: 24 px, FEATURE_SIZE."""
    return glyph_picture(master, symbol, colour)


def switch_picture(master, variant, greyed=False):
    """The switch's picture as a Tk image in the theme's accent (its greyed colour when greyed), sized for the screen's
    scaling up to 125 % (96 dpi: 30 x 30 px)."""
    from PIL import ImageTk
    from .themes import PALETTE
    from .ui_fonts import toolbar_scale
    return ImageTk.PhotoImage(draw_switch(variant, PALETTE['disabled' if greyed else 'gold'], toolbar_scale(master)),
                              master=master)


@functools.lru_cache(maxsize=128)
def _hero_image(name, colour, size, design_strokes=False):
    drawer, base = HERO_DRAWERS[name]
    p = _Canvas(size, colour, size / base)
    if design_strokes:
        p.stroke_scale = 1.0
    drawer(p)
    return p.image()


def draw_picture(name, colour, size=GLYPH_BASE, design_strokes=False):
    """The hero picture or pictogram `name` as a Pillow RGBA image of `size` px, drawn at `size` itself; `design_strokes`
    keeps a hero picture's outlines at their design width (2 px) however large it is drawn."""
    if name in HERO_DRAWERS:
        return _hero_image(name, colour, size, design_strokes).copy()
    return draw_glyph(name, colour, size)


def convert_face(word, icon_colour, text_colour, font_path, font_pixels, size, name=HERO_CONVERT):
    """Convert's picture with its word under it, as one Pillow RGBA image (Arthur's form B, 3 December 2026, and « rapproche le
    mot »): the `size` px picture, then the word, its ink CONVERT_WORD_GAP px under the picture's, centred. Tk puts some 9 px
    between a picture and its text and has no setting for it, so the word is drawn here, in the interface's face
    (ui_fonts.font_file) at `font_pixels`. Without a font file the picture alone."""
    from PIL import Image, ImageDraw, ImageFont
    # Arthur, 3 December 2026: the picture keeps the weight it had at 32 px, its outlines 2 px, only its shapes grow
    icon = draw_picture(name, icon_colour, size, design_strokes=True)
    if not word or font_path is None:
        return icon
    font = ImageFont.truetype(str(font_path), font_pixels)
    left, top, right, bottom = font.getbbox(word)
    icon_bottom = icon.getchannel('A').getbbox()[3]
    width = max(size, right - left + 2)
    height = icon_bottom + CONVERT_WORD_GAP + (bottom - top) + 1
    face = Image.new('RGBA', (width, height), (0, 0, 0, 0))
    face.alpha_composite(icon, ((width - size) // 2, 0))
    ImageDraw.Draw(face).text(((width - (right - left)) // 2 - left, icon_bottom + CONVERT_WORD_GAP - top), word,
                              font=font, fill=text_colour)
    return face


CONVERT_WORD_GAP = 3


def hero_picture(master, symbol, colour):
    """The picture of `symbol` for a main button of a row (Add ROMs, Play game of Compiled Games, Convert / regenerate), as a
    Tk image: drawn by _Canvas (draw_picture), else its polylines drawn larger and thicker (gui_drawing.hero_icon). HERO_SIZE
    (24 px), fixed like their neighbours' pictures; Convert / regenerate is CONVERT_BASE px (32) at 100 % and follows the
    toolbar's scale, each size drawn at its own size."""
    from PIL import ImageTk
    if symbol not in HERO_DRAWERS and symbol not in GLYPHS:
        from .gui_drawing import hero_icon
        return hero_icon(master, symbol, colour)
    from .gui_drawing import HERO_SIZE
    size = HERO_SIZE
    if symbol == HERO_CONVERT:
        from .ui_fonts import toolbar_scale
        size = round(CONVERT_SIZE * toolbar_scale(master))
    return ImageTk.PhotoImage(draw_picture(symbol, colour, size), master=master)


# The Discord button's picture (1.9.1): Discord's own symbol in white, as Discord's brand resources give it
# (discord.com/branding, « Discord-Symbol-White.png », unmodified; Arthur's choice of 21 Nov 2026 over a drawing of ours),
# only reduced with its proportions kept. It links to the Retro-Recomp server, as Discord's guidelines allow; the notice is in
# THIRD_PARTY_NOTICES.md. A third-party brand: it is never redrawn, not even in pixels (29 Nov 2026), it is the one picture of
# the row that keeps its smooth edges. In the toolbar it is DISCORD_WIDTH px wide in the 24 px box of the pixel pictograms, the
# width their round shapes have, so it looks the same size as its neighbours.
DISCORD_SYMBOL = 'assets/discord-symbol-white.png'
DISCORD_WIDTH = 20


def discord_picture(master, size=18, tint=None, width=None):
    """Discord's white symbol centred in a transparent `size` px square, `width` px wide (two pixels less than the box when
    not given, as in the 18 px box of 1.9.1); None when the file cannot be read."""
    from PIL import Image, ImageTk
    try:
        with Image.open(ASSETS / DISCORD_SYMBOL) as image:
            symbol = image.convert('RGBA')
    except (OSError, ValueError):
        return None
    width = width or size - 2
    height = max(1, round(width * symbol.height / symbol.width))
    symbol = symbol.resize((width, height), Image.Resampling.LANCZOS)
    if tint:     # a light button: the same shape in the text colour (the white symbol would vanish)
        solid = Image.new('RGBA', symbol.size, tint)
        solid.putalpha(symbol.getchannel('A'))
        symbol = solid
    square = Image.new('RGBA', (size, size), (0, 0, 0, 0))
    square.alpha_composite(symbol, ((size - width) // 2, (size - height) // 2))
    return ImageTk.PhotoImage(square, master=master)
