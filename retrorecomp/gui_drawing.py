"""Drawing helpers of the interface: portraits, styled names, pins, badges, header themes and icons."""
from __future__ import annotations

import functools
import math
import os
import time
import tkinter as tk

from . import online
from .rounded_skin import skin_of
from .branding import make_icon, icon_paths, ICON_PATHS
from .themes import PALETTE as COLORS, mix as _tint   # one blend for the window (themes.mix)
from . import tk_later


HATCH_SPACING = 4
# The header artwork is drawn smaller than its 600 x 132 source.
HEADER_SCALE = 0.6
HEADER_HEIGHT = round(132 * HEADER_SCALE)
PORTRAIT_SIZE = 44


# Thousands separator and decimal mark of each interface language.
NUMBER_MARKS = {'en': (',', '.'), 'fr': ('\u00a0', ','), 'it': ('.', ','), 'es': ('.', ','),
                'de': ('.', ','), 'ru': ('\u00a0', ','), 'ja': (',', '.'), 'zh': (',', '.')}


def compact_number(value, language='en', threshold=100_000):
    """A score for the header and the board: grouped digits below 100,000 (12,345),
    then thousands (110.9K) and millions (1.2M) with one decimal, cut rather
    than rounded so a figure is never shown above what it is. A tight place
    can lower the threshold."""
    try:
        number = int(value)
    except (TypeError, ValueError):
        return str(value)
    group, mark = NUMBER_MARKS.get(language, NUMBER_MARKS['en'])
    sign, number = ('-' if number < 0 else ''), abs(number)
    if number < threshold:
        return sign + f'{number:,}'.replace(',', group)
    unit, divisor = ('K', 1_000) if number < 1_000_000 else ('M', 1_000_000)
    tenths = number * 10 // divisor
    whole, tenth = divmod(tenths, 10)
    return f"{sign}{whole}{mark + str(tenth) if tenth else ''}{unit}"


def _scaled_photo(path, master, scale=HEADER_SCALE, accent=None):
    """Header artwork at its displayed size, resampled smoothly. With an `accent` ('#rrggbb'), the picture's lights and darks are
    re-coloured in that hue (its transparency kept): the trophy follows a theme's accent instead of staying gold."""
    from PIL import Image, ImageOps, ImageTk
    with Image.open(path) as image:
        size = (round(image.width * scale), round(image.height * scale))
        picture = image.convert('RGBA').resize(size, Image.Resampling.LANCZOS)
    if accent:
        alpha = picture.getchannel('A')
        picture = ImageOps.colorize(ImageOps.grayscale(picture), black=_tint(accent, '#000000', 0.6), mid=accent,
                                    white=_tint(accent, '#ffffff', 0.45)).convert('RGBA')
        picture.putalpha(alpha)
    return ImageTk.PhotoImage(picture, master=master)


def _portrait_photo(master, raw=None, initial='', frame=None):
    """The header's portrait as a Tk picture (see _portrait_picture)."""
    from PIL import ImageTk
    return ImageTk.PhotoImage(_portrait_picture(raw, initial, frame), master=master)


def frame_side(hole, portrait=PORTRAIT_SIZE):
    """The side of a shop frame drawn around a `portrait` px portrait: the
    portrait covers the frame's hole and a little of its inner rim, so the
    frame is portrait / (hole x 1.04), rounded down to the portrait's parity
    (both stay centred on whole pixels). None for an unusable hole."""
    try:
        hole = float(hole)
    except (TypeError, ValueError):
        return None
    if not 0.2 <= hole <= 1.0:
        return None
    side = int(portrait / (hole * 1.04))
    if (side - portrait) % 2:
        side -= 1
    return max(side, portrait)


def _framed(picture, frame, portrait=PORTRAIT_SIZE):
    """The frame image (bytes, hole) at its larger size with the round
    portrait (a PIL picture drawn at 4x) composited ON TOP, centred; None
    when the frame cannot be drawn."""
    from PIL import Image
    import io
    raw, hole = frame
    side = frame_side(hole, portrait)
    if not raw or side is None:
        return None
    scale = picture.width // portrait
    try:
        with Image.open(io.BytesIO(raw)) as image:
            if max(image.size) > 4096:
                return None
            ring = image.convert('RGBA').resize((side * scale, side * scale), Image.Resampling.LANCZOS)
    except (OSError, ValueError, Image.DecompressionBombError):
        return None
    offset = (side - portrait) * scale // 2
    ring.alpha_composite(picture, (offset, offset))
    return ring.resize((side, side), Image.Resampling.LANCZOS)


def _portrait_picture(raw=None, initial='', frame=None):
    """A round player portrait: the server's WebP when there is one, else a
    quiet disc with the player's initial, ringed in gold. With an equipped
    shop `frame` (image bytes, hole ratio) the portrait keeps its 44 px and
    the frame is drawn larger behind it, in one picture."""
    from PIL import Image, ImageDraw
    import io
    size = PORTRAIT_SIZE * 4
    if raw:
        try:
            with Image.open(io.BytesIO(raw)) as image:
                picture = image.convert('RGBA').resize((size, size), Image.Resampling.LANCZOS)
        except (OSError, ValueError):
            raw = None
    if not raw:
        picture = Image.new('RGBA', (size, size), COLORS['button'])
        if not initial:
            # Nobody signed in: a pixel-art question mark in gold.
            mark = ('.XXXXX.', 'XX...XX', '.....XX', '....XX.', '...XX..', '...XX..', '.......', '...XX..')
            # Blocks of 3 display pixels, aligned to the 4x drawing grid so
            # the final downscale keeps them sharp.
            cell = 12
            left = (size - cell * len(mark[0])) // 8 * 4
            top = (size - cell * len(mark)) // 8 * 4
            draw = ImageDraw.Draw(picture)
            for y, row in enumerate(mark):
                for x, pixel in enumerate(row):
                    if pixel == 'X':
                        draw.rectangle((left + x * cell, top + y * cell, left + (x + 1) * cell - 1,
                                        top + (y + 1) * cell - 1), fill=COLORS['gold'])
        if initial:
            from PIL import ImageFont
            try:
                font = ImageFont.truetype('segoeuib.ttf' if os.name == 'nt' else 'DejaVuSans-Bold.ttf', size // 2)
            except OSError:
                font = ImageFont.load_default()
            ImageDraw.Draw(picture).text((size / 2, size / 2), initial.upper(), fill=COLORS['gold'],
                                         font=font, anchor='mm')
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    picture.putalpha(mask)
    framed = _framed(picture, frame) if frame else None
    if framed is not None:
        return framed
    ImageDraw.Draw(picture).ellipse((2, 2, size - 3, size - 3), outline=COLORS['gold'], width=6)
    return picture.resize((PORTRAIT_SIZE, PORTRAIT_SIZE), Image.Resampling.LANCZOS)


def _podium_picture(raw, diameter, ring, disc, figure, frame=None):
    """A podium player's round portrait, `diameter` px, ringed in their medal's colour (`ring`): their site picture
    (WebP or PNG bytes), or, without one or when it cannot be read, a quiet head-and-shoulders on a `disc`, in `figure`.
    With the shop `frame` the player equips (image bytes, hole), the frame is drawn around it instead of the ring, as on
    the site (`_framed`: larger than the portrait, the portrait on top); the ring again when the frame cannot be drawn.
    Drawn at 4x then reduced, so the circle and the ring stay smooth."""
    from PIL import Image, ImageDraw
    import io
    scale = 4
    size = max(8, diameter) * scale
    picture = None
    if raw:
        try:
            with Image.open(io.BytesIO(raw)) as image:
                if max(image.size) <= 4096:
                    picture = image.convert('RGBA').resize((size, size), Image.Resampling.LANCZOS)
        except (OSError, ValueError, Image.DecompressionBombError):
            picture = None
    if picture is None:
        picture = Image.new('RGBA', (size, size), disc)
        draw = ImageDraw.Draw(picture)
        head = size * 0.19
        centre, head_y = size / 2, size * 0.39
        draw.ellipse((centre - head, head_y - head, centre + head, head_y + head), fill=figure)
        draw.chord((centre - size * 0.33, size * 0.62, centre + size * 0.33, size * 1.12), 180, 360, fill=figure)
    mask = Image.new('L', (size, size), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
    picture.putalpha(mask)
    framed = _framed(picture, frame, max(8, diameter)) if frame else None
    if framed is not None:
        return framed
    width = max(2, round(size / 22))
    ImageDraw.Draw(picture).ellipse((width // 2, width // 2, size - 1 - width // 2, size - 1 - width // 2),
                                    outline=ring, width=width)
    return picture.resize((size // scale, size // scale), Image.Resampling.LANCZOS)


# The portrait animations of the site's shop (the `hover` slot, played while the pointer is on the player, as on the
# site's podium): « shine », a light band that sweeps once across the portrait in 0.9 s, and « spin », a gold ring that
# turns around it, one turn in 1.4 s. Their pictures are overlays drawn over the portrait (transparent elsewhere).
HOVER_EFFECTS = {'shine': (0.9, 14), 'spin': (1.4, 24)}      # effect: (seconds, pictures) of one sweep or one turn


def hover_effect_picture(effect, diameter, index):
    """Picture `index` of a portrait animation (HOVER_EFFECTS) over a round portrait `diameter` px wide: for « shine »
    the size of the portrait, for « spin » 8 px wider (the ring stands just outside it, 3 px thick, as on the site).
    None for an unknown effect."""
    from PIL import Image, ImageChops, ImageDraw
    if effect not in HOVER_EFFECTS:
        return None
    scale = 4
    count = HOVER_EFFECTS[effect][1]
    if effect == 'shine':
        size = max(8, diameter) * scale
        band = Image.new('L', (size, size), 0)
        draw = ImageDraw.Draw(band)
        # The site's band: 45 % of the portrait wide, skewed by 20 degrees, from -70 % to 130 % of its width.
        left = (-0.7 + 2.0 * index / max(1, count - 1)) * size
        width, skew = 0.45 * size, math.tan(math.radians(20)) * size
        steps = 12
        for step in range(steps):
            # light in the middle of the band, clear at its edges (a gradient in bands)
            middle = abs(step + 0.5 - steps / 2) / (steps / 2)
            alpha = round(153 * (1 - middle))
            x0 = left + width * step / steps
            x1 = left + width * (step + 1) / steps
            draw.polygon(((x0 + skew / 2, 0), (x1 + skew / 2, 0), (x1 - skew / 2, size), (x0 - skew / 2, size)),
                         fill=alpha)
        mask = Image.new('L', (size, size), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, size - 1, size - 1), fill=255)
        picture = Image.new('RGBA', (size, size), (255, 255, 255, 0))
        picture.putalpha(ImageChops.multiply(band, mask))
        return picture.resize((size // scale, size // scale), Image.Resampling.LANCZOS)
    ring = _spin_ring(max(8, diameter), scale).rotate(-360 * index / count, resample=Image.Resampling.BICUBIC)
    return ring.resize((ring.width // scale, ring.height // scale), Image.Resampling.LANCZOS)


@functools.lru_cache(maxsize=8)
def _spin_ring(diameter, scale):
    """The « spin » ring at `scale` times its size, unturned: the site's conic gradient (gold, fading out by 28 %, amber
    at half, fading out by 78 %, gold again) on a ring 3 px thick, 8 px wider than the portrait. Turned per picture."""
    from PIL import Image, ImageChops, ImageDraw
    side = (diameter + 8) * scale
    ring = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(ring)
    stops = ((0.0, (255, 210, 74, 255)), (0.28, (255, 210, 74, 0)), (0.5, (255, 154, 31, 255)),
             (0.78, (255, 154, 31, 0)), (1.0, (255, 210, 74, 255)))
    for degree in range(360):
        at = degree / 360
        for (a, first), (b, second) in zip(stops, stops[1:]):
            if a <= at <= b:
                mix = (at - a) / (b - a)
                colour = tuple(round(first[c] + (second[c] - first[c]) * mix) for c in range(4))
                break
        draw.pieslice((0, 0, side - 1, side - 1), degree - 90, degree - 88, fill=colour)
    hole = Image.new('L', (side, side), 255)
    ImageDraw.Draw(hole).ellipse((3 * scale, 3 * scale, side - 1 - 3 * scale, side - 1 - 3 * scale), fill=0)
    ring.putalpha(ImageChops.multiply(ring.getchannel('A'), hole))
    return ring


# --- RR coin shop: what the converter draws of the equipped items -----------
# (bought and equipped on the site; the catalog's `data` says how to draw.)
def _colour(value, fallback):
    """A '#rrggbb' colour from the catalog, else the fallback."""
    if isinstance(value, str) and len(value) == 7 and value[0] == '#':
        try:
            int(value[1:], 16)
            return value.lower()
        except ValueError:
            pass
    return fallback


NAME_GOLD, NAME_AMBER, NAME_LIGHT = '#ffd24a', '#ff9a1f', '#fff4c2'
# The sparkling name: a light band sweeps slowly across the gold, a few
# frames a second, and only while the window is shown.
SPARKLE_PERIOD = 3.2
SPARKLE_FRAME = 150


def name_colours(style, count, phase=None):
    """Per-character colours of a pseudonym in its shop style (gold, gold to
    amber gradient, sparkling gold at `phase` in [0, 1)); None when the name
    keeps the interface colour."""
    data = style.get('data') if isinstance(style, dict) else None
    kind = data.get('style') if isinstance(data, dict) else None
    if kind not in ('gold', 'gradient', 'sparkle') or count <= 0:
        return None
    colours = data.get('colors') if isinstance(data.get('colors'), list) else []
    first = _colour(colours[0] if colours else None, NAME_GOLD)
    second = _colour(colours[1] if len(colours) > 1 else None, NAME_AMBER if kind == 'gradient' else NAME_LIGHT)
    if kind == 'gold':
        return [first] * count
    if kind == 'gradient':
        return [_tint(first, second, index / (count - 1) if count > 1 else 0.0) for index in range(count)]
    if phase is None:
        return [first] * count
    # The band crosses the name in the first part of the period, then rests.
    centre = -0.3 + 2.2 * (phase % 1.0)
    return [_tint(first, second, 0.85 * max(0.0, 1 - abs((index + 0.5) / count - centre) / 0.3))
            for index in range(count)]


def _glyphs(text):
    """Characters as drawn, combining marks kept with their letter."""
    import unicodedata
    glyphs = []
    for character in text:
        if glyphs and (unicodedata.combining(character) or character in '‍︎️'):
            glyphs[-1] += character
        else:
            glyphs.append(character)
    return glyphs


def _font(canvas, spec):
    """A measurable Tk font for a font tuple, kept on the canvas."""
    from tkinter import font as tkfont
    fonts = canvas.__dict__.setdefault('_shop_fonts', {})
    key = tuple(spec)
    if key not in fonts:
        family_name, size, *rest = spec
        fonts[key] = tkfont.Font(canvas, family=family_name, size=size,
                                 weight='bold' if 'bold' in rest else 'normal')
    return fonts[key]


def elide(font, text, width):
    """`text` shortened with an ellipsis to fit `width` pixels."""
    if width <= 0 or font.measure(text) <= width:
        return text
    while text and font.measure(text + '…') > width:
        text = text[:-1]
    return text + '…' if text else ''


def draw_styled_text(canvas, x, y, text, font, style, anchor='nw', tags=(), fill=None):
    """Draw a pseudonym on a canvas in its shop style: one item per character
    for a coloured style (a sparkling one is animated by start_sparkle), one
    plain item otherwise. `anchor`: 'nw', 'ne', 'n' (y = top) or 'w', 'e',
    'center' (y = middle). Returns (items, width)."""
    measure = _font(canvas, font)
    width = measure.measure(text)
    glyphs = _glyphs(text)
    colours = name_colours(style, len(glyphs))
    if not colours:
        item = canvas.create_text(x, y, text=text, anchor=anchor, font=font, tags=tags,
                                  fill=fill or COLORS['text'])
        return [item], width
    left = x if anchor in ('nw', 'w') else x - width if anchor in ('ne', 'e') else x - width / 2
    vertical = 'nw' if anchor in ('n', 'nw', 'ne') else 'w'
    items, done = [], ''
    sparkle = (style.get('data') or {}).get('style') == 'sparkle'
    entries = canvas.__dict__.setdefault('_sparkle', [])
    for index, glyph in enumerate(glyphs):
        item = canvas.create_text(left + measure.measure(done), y, text=glyph, anchor=vertical, font=font,
                                  fill=colours[index], tags=tags)
        items.append(item)
        done += glyph
        if sparkle:
            entries.append((item, index, len(glyphs), style))
    if sparkle:
        start_sparkle(canvas)
    return items, width


def sparkle_frame(canvas, now=None):
    """Recolour the sparkling names of a canvas once; False when nothing is
    left to animate or the window is hidden (the animation then stops)."""
    entries = [entry for entry in getattr(canvas, '_sparkle', ()) if canvas.type(entry[0])]
    canvas._sparkle = entries
    if not entries or not canvas.winfo_viewable():
        return False
    phase = ((time.monotonic() if now is None else now) % SPARKLE_PERIOD) / SPARKLE_PERIOD
    palettes = {}
    for item, index, count, style in entries:
        key = (id(style), count)
        if key not in palettes:
            palettes[key] = name_colours(style, count, phase)
        canvas.itemconfigure(item, fill=palettes[key][index])
    return True


def start_sparkle(canvas):
    """Animate the canvas's sparkling names at a few frames a second; hidden
    (minimised or withdrawn), the animation stops and resumes once shown."""
    if getattr(canvas, '_sparkle_job', None):
        return
    top = canvas.winfo_toplevel()
    if not getattr(canvas, '_sparkle_resume', False):
        canvas._sparkle_resume = True
        top.bind('<Map>', lambda event: start_sparkle(canvas)
                 if event.widget is top and canvas.winfo_exists() else None, add='+')
    def tick():
        canvas._sparkle_job = None
        try:
            if canvas.winfo_exists() and sparkle_frame(canvas):
                canvas._sparkle_job = tk_later.later(canvas, SPARKLE_FRAME, tick)
        except tk.TclError:
            pass
    canvas._sparkle_job = tk_later.later(canvas, SPARKLE_FRAME, tick)


# The site's pin: a small pixel trophy in its tier's colour.
# The medal pins (bronze, silver, gold: no pixel art of their own) are this glyph in their tier's colour.
PIN = ('X.XXX.X', 'X.XXX.X', '.XXXXX.', '..XXX..', '...X...', '..XXX..', '.XXXXX.')
PIN_CELL = 2
# The pin's box: the shop's pixel art fits it at a whole number of pixels per cell (a 16 x 16 pin at 1, an 8 x 8 one at 2), never
# resampled, so it stays crisp; a smaller one is centred in it (Arthur, 8 Dec 2026: his circuit pin was drawn as this glyph).
PIN_SIZE = 16
PIN_GRID_LIMIT = 32
PIN_COLOURS = {'bronze': '#cd7f32', 'silver': '#c0c7d1', 'gold': '#ffd24a'}


def pin_pixels(data):
    """The pin's own pixel art from the shop (`pixels`: rows of palette letters, '.' clear; `palette`: letter -> '#rrggbb'),
    as (rows, cell); None for a pin without one (the medal pins) or with a malformed one."""
    pixels, palette = data.get('pixels'), data.get('palette')
    if (not isinstance(pixels, list) or not pixels or not isinstance(palette, dict) or len(pixels) > PIN_GRID_LIMIT
            or not all(isinstance(row, str) and len(row) <= PIN_GRID_LIMIT for row in pixels)):
        return None
    colours = {letter: _colour(value, None) for letter, value in palette.items() if isinstance(letter, str)}
    rows = [[colours.get(letter) for letter in row] for row in pixels]
    if not any(any(row) for row in rows):
        return None
    return rows, max(1, PIN_SIZE // max(len(rows), max(len(row) for row in rows)))


def draw_pin(canvas, x, y, pin, tags=()):
    """The equipped pin in its PIN_SIZE box, top-left corner at (x, y); its width. The shop's pixel art when the pin has one,
    else the medal glyph in the tier's colour."""
    data = pin.get('data') if isinstance(pin, dict) else None
    if not isinstance(data, dict):
        return 0
    art = pin_pixels(data)
    if art is not None:
        rows, cell = art
        width, height = max(len(row) for row in rows) * cell, len(rows) * cell
        left, top = x + (PIN_SIZE - width) // 2, y + (PIN_SIZE - height) // 2
        for row, line in enumerate(rows):
            for column, colour in enumerate(line):
                if colour:
                    canvas.create_rectangle(left + column * cell, top + row * cell, left + (column + 1) * cell,
                                            top + (row + 1) * cell, fill=colour, outline='', tags=tags)
        return PIN_SIZE
    colour = _colour(data.get('color'), PIN_COLOURS.get(data.get('tier'), COLORS['gold']))
    offset = (PIN_SIZE - len(PIN) * PIN_CELL) // 2
    for row, line in enumerate(PIN):
        for column, cell in enumerate(line):
            if cell == 'X':
                canvas.create_rectangle(x + offset + column * PIN_CELL, y + offset + row * PIN_CELL,
                                        x + offset + (column + 1) * PIN_CELL, y + offset + (row + 1) * PIN_CELL,
                                        fill=colour, outline='', tags=tags)
    return PIN_SIZE


def _rounded(canvas, x0, y0, x1, y1, radius, **options):
    skin = skin_of(canvas)
    if skin is not None and skin.plain:              # rounded corners off (Options): a plain rectangle
        options.pop('smooth', None)
        return canvas.create_rectangle(x0, y0, x1, y1, **options)
    points = (x0 + radius, y0, x1 - radius, y0, x1, y0, x1, y0 + radius, x1, y1 - radius, x1, y1,
              x1 - radius, y1, x0 + radius, y1, x0, y1, x0, y1 - radius, x0, y0 + radius, x0, y0)
    return canvas.create_polygon(points, smooth=True, **options)


BADGE_HEIGHT = 14


def badges_width(canvas, badges, font):
    measure = _font(canvas, font)
    pad = max(8, round(max(BADGE_HEIGHT, measure.metrics('linespace') + 2) * 0.57))      # as draw_badges
    labels = [_badge_label(badge) for badge in badges[:online.SHOP_BADGES]]
    return sum(measure.measure(label) + pad for label in labels) + 3 * max(0, len(labels) - 1)


def _badge_label(badge):
    data = badge.get('data') or {}
    label = data.get('label') if isinstance(data.get('label'), str) else data.get('console')
    return str(label or badge.get('id', ''))[:6].upper()


def draw_badges(canvas, x, middle, badges, font, tags=(), top=()):
    """The console badge shown (online.SHOP_BADGES, one since 26 October
    2026), a small rounded label in the console's colour, from x at the height
    `middle`; their total width. A badge whose id is in `top` (online.top_badges:
    the player is first on that console's all-time board) gets a gold rim and a
    small "1", the same mark in the header, the ranking and the podium."""
    measure = _font(canvas, font)
    # The badge follows its font: at 125 % its text grew while the badge kept 14 px (20 Nov 2026).
    height = max(BADGE_HEIGHT, measure.metrics('linespace') + 2)
    pad = max(8, round(height * 0.57))
    start = x
    for badge in badges[:online.SHOP_BADGES]:
        label = _badge_label(badge)
        width = measure.measure(label) + pad
        colour = _colour((badge.get('data') or {}).get('color'), COLORS['button'])
        _rounded(canvas, x, middle - height / 2, x + width, middle + height / 2, 4,
                 fill=colour, outline=_tint(colour, '#ffffff', 0.25), tags=tags)
        canvas.create_text(x + width / 2, middle, text=label, fill='#ffffff', font=font, tags=tags)
        if badge.get('id') in top:
            _rounded(canvas, x - 1, middle - height / 2 - 1, x + width + 1, middle + height / 2 + 1, 5,
                     fill='', outline=COLORS['gold'], width=1, tags=tags)
            canvas.create_text(x + width + 1, middle - height / 2 - 1, text='1', fill=COLORS['gold_hover'],
                               font=(font[0], 6, 'bold'), anchor='center', tags=tags)
        x += width + 3
    return max(0, x - 3 - start)


# Header band variants of the shop (classic is the interface's own): top
# and bottom of a vertical gradient, and an accent for the raster.
HEADER_THEMES = {'neon': ('#1a0b33', '#3a0f5c', '#ff3fd2'), 'night': ('#0a1022', '#18213d', '#7aa2ff'),
                 'gold': ('#3a2a06', '#6b4c0c', '#ffd24a')}


def header_theme(item):
    """(theme, top, bottom, accent) of an equipped header theme; None for the
    classic band (or without one)."""
    data = item.get('data') if isinstance(item, dict) else None
    kind = data.get('theme') if isinstance(data, dict) else None
    if not isinstance(kind, str) or kind == 'classic':
        return None
    known = HEADER_THEMES.get(kind)
    colours = data.get('colors') if isinstance(data.get('colors'), list) else []
    if len(colours) < 3 and not known:
        return None
    known = known or (COLORS['header'], COLORS['header'], COLORS['gold'])
    return (kind, *(_colour(colours[index] if index < len(colours) else None, known[index]) for index in range(3)))


# Pixel trophy of the knowledge 'achievement' card ('o': highlight).
TROPHY = ('..XXXXXXXX..', 'XXXoXXXXXXXX', 'X.XoXXXXXX.X', 'X.XoXXXXXX.X',
          '.XXXXXXXXXX.', '..XXXXXXXX..', '...XXXXXX...', '.....XX.....',
          '.....XX.....', '....XXXX....', '...XXXXXX...', '...XXXXXX...')


BADGE_COLOR = '#e5484d'

# Play game of Compiled Games is the main button of its row: gold, as large as the gold Add ROMs of the queue (Arthur, 29 Nov 2026:
# back to the size of the other toolbar buttons, it had grown to 46 x 44), with a larger picture than its neighbours' 18 px:
# 24 px, the size of the toolbar's pictograms (Add ROMs and Play game are plain Toolbar buttons since 3 Dec 2026). Fixed like the
# neighbours' pictures, so it stays their size at any scaling. Convert / regenerate has its own wide picture (gui_icons).
HERO_SIZE = 24
# Front-end and Multiplayer, the two buttons in the middle of the bar: a bit larger than their neighbours, not as large as
# the hero (Arthur, 20 Nov 2026): a 24 px picture in a 40 x 38 button (Centre.Feature.Toolbar.TButton).
FEATURE_SIZE = 24


def hero_icon(master, symbol, color, size=HERO_SIZE, weight=2):
    """The picture of `symbol` at `size` px with strokes `weight` pixels thick (make_icon draws one pixel wide at 18 px,
    thin on a larger button)."""
    image = tk.PhotoImage(master=master, width=size, height=size)
    scale = (size - 2 - weight) / 16
    limit = size - weight
    for path in icon_paths(symbol):
        for at in range(0, len(path) - 2, 2):
            x1, y1, x2, y2 = ((path[at] + 1) * scale, (path[at + 1] + 1) * scale,
                              (path[at + 2] + 1) * scale, (path[at + 3] + 1) * scale)
            steps = max(1, round(max(abs(x2 - x1), abs(y2 - y1)) * 2))
            for step in range(steps + 1):
                x = min(round(x1 + (x2 - x1) * step / steps), limit)
                y = min(round(y1 + (y2 - y1) * step / steps), limit)
                image.put(color, to=(x, y, x + weight, y + weight))
    return image


# The closing card: a cartridge sends its discoveries to the shared base.
CARTRIDGE = ('XXXXXXX.', 'X.....XX', 'X.ooo..X', 'X.ooo..X', 'X.ooo..X',
             'X......X', 'XXXXXXXX', 'X.X.X.XX')
CLOUD = ('....XXX.....', '..XXoooXX...', '.XooooooXXX.', 'XoooooooooXX',
         'XooooooooooX', '.XXXXXXXXXX.')


# Interface-only icons: branding.py is a shared compiler input.
ICON_PATHS.setdefault('download', ((8, 1, 8, 10), (4, 6, 8, 10, 12, 6), (1, 10, 1, 14, 15, 14, 15, 10)))
# Adding a folder of ROMs (a cartridge) or of converted games (a play sign),
# and New paths (a rising route, distinct from the refresh arrows).
_FOLDER_PLUS = ((1, 4, 6, 4, 8, 6, 15, 6, 15, 15, 1, 15, 1, 4), (11, 0, 11, 4), (9, 2, 13, 2))
ICON_PATHS.setdefault('add_rom_folder', _FOLDER_PLUS + ((5, 8, 11, 8, 11, 13, 5, 13, 5, 8), (6, 10, 10, 10),
                                                        (7, 13, 7, 14), (9, 13, 9, 14)))
ICON_PATHS.setdefault('add_exe_folder', _FOLDER_PLUS + ((6, 8, 11, 11, 6, 14, 6, 8),))
# New paths found for your games: a route that forks (a trunk, a branch turning up and one going right, both with their
# arrowhead) and a plus for what is new. The top right corner stays free for the red dot.
ICON_PATHS.setdefault('new_paths', ((6, 15, 6, 9.5), (6, 9.5, 2.5, 6.5, 2.5, 2.5), (0.7, 4.3, 2.5, 2.3, 4.3, 4.3),
                                    (6, 9.5, 9.3, 7), (9.3, 5, 9.3, 7, 11.3, 7),
                                    (12.5, 10.5, 12.5, 15.5), (9.8, 13, 15.2, 13)))
# Report a problem: a speech bubble with an exclamation mark.
ICON_PATHS.setdefault('report', ((2, 2, 14, 2, 14, 11, 9, 11, 5, 14.5, 5, 11, 2, 11, 2, 2), (8, 4.5, 8, 7), (8, 9, 8, 9)))
def _brain():
    """Knowledge: a brain seen from above, two hemispheres either side of the fissure, each with a few folds. The left
    half is drawn, the right one is its mirror."""
    left = ((8, 2.5, 6.5, 1, 4.5, 1.3, 3.5, 2.8, 2, 3.2, 1, 5, 1.2, 7, 1, 8.5, 1.8, 10.5, 2.5, 12.5, 4.5, 14,
             6.5, 14.8, 8, 14.2),
            (8, 6, 6, 5.8, 5, 4), (8, 9.5, 5.5, 9.2, 4, 7.5), (4.5, 11.5, 6.5, 12))
    right = tuple(tuple(16 - value if index % 2 == 0 else value for index, value in enumerate(path)) for path in left)
    return left + right + ((8, 2.5, 8, 14.2),)


ICON_PATHS.setdefault('network', _brain())
# Front-end: a wall of four boxes.
ICON_PATHS.setdefault('front_end', ((1, 1, 7, 1, 7, 7, 1, 7, 1, 1), (9, 1, 15, 1, 15, 7, 9, 7, 9, 1),
                                    (1, 9, 7, 9, 7, 15, 1, 15, 1, 9), (9, 9, 15, 9, 15, 15, 9, 15, 9, 9)))
# Full screen: the four corners of a screen.
ICON_PATHS.setdefault('fullscreen', ((1, 5, 1, 1, 5, 1), (11, 1, 15, 1, 15, 5), (15, 11, 15, 15, 11, 15),
                                     (5, 15, 1, 15, 1, 11)))
# Multiplayer: two players side by side (heads and shoulders).
ICON_PATHS.setdefault('players', ((3, 2, 6, 2, 6, 5, 3, 5, 3, 2), (1, 13, 1, 9, 2, 7, 7, 7, 8, 9, 8, 13),
                                  (10, 2, 13, 2, 13, 5, 10, 5, 10, 2), (8, 7, 14, 7, 15, 9, 15, 13, 10, 13)))


def _toolbar_styles(style):
    """Collection navigation stays within interface-only compiler inputs."""
    c = COLORS
    # Toolbar buttons take their natural width instead of the theme's
    # eleven-character minimum, so the bar fits every language.
    for name in ('Toolbar.TButton', 'Toolbar.Primary.TButton'):
        style.configure(name, width=-1)
    # The toolbar's pictograms are 24 px (Arthur, 29 Nov 2026, as Add ROMs): the padding of the 18 px ones (6 5) cut by
    # 3 px a side, so the button stays 36 x 34.
    style.configure('Toolbar.TButton', padding=(3, 2))
    # The header's small controls: selectors and the account's two buttons.
    style.configure('Header.TButton', width=-1, padding=(7, 2))
    style.configure('Header.TCombobox', padding=(4, 1))
    # The tick boxes of the New paths list, on the list's own dark field.
    style.configure('NewPaths.TCheckbutton', background=c['field'])
    style.map('NewPaths.TCheckbutton', background=[('active', c['field'])])
    # The two buttons that stand in the middle of the bar, Multiplayer and Front-end: a gold border (and a gold
    # picture, drawn by decorate_button), brighter under the pointer. There is one dark theme, so there is one set.
    style.configure('Feature.Toolbar.TButton', bordercolor=c['gold'], lightcolor=c['button'], darkcolor=c['button'])
    style.configure('Centre.Feature.Toolbar.TButton', padding=(5, 4))
    # Convert / regenerate (Arthur's pick of 29 Nov 2026): the face of its neighbours (Toolbar.TButton), about 25 % larger (44 x 42
    # at 100 % against their 36 x 34: its 32 px pixel picture, gui_icons.CONVERT_BASE, with the padding cut by 3 px a side), set
    # apart by its solid accent outline, two pixels thick where the rounded skin draws `rrline` (one pixel, the theme's border
    # width, with square corners). Brighter under the pointer, the theme's border when greyed. A light focus ring: the accent one
    # would not show on it. Its word stands at the right of the picture: more room on that side, so that it does not touch the outline.
    style.configure('Convert.Toolbar.TButton', bordercolor=c['gold'], focuscolor=c['text'], rrline=2, padding=(3, 2, 8, 2))
    style.map('Convert.Toolbar.TButton',
              bordercolor=[('disabled', c['border']), ('pressed', c['gold_hover']), ('active', c['gold_hover']),
                           ('!disabled', c['gold'])])
    # Report a problem (Arthur, 6 Dec 2026, U2): a plain pictogram with no frame, the window's own background, and no yellow even
    # under the pointer: a light highlight there, nothing else.
    style.configure('Plain.Toolbar.TButton', background=c['background'], bordercolor=c['background'],
                    lightcolor=c['background'], darkcolor=c['background'], focuscolor=c['text'], relief='flat',
                    padding=(0, 2))       # no side padding: its picture's own margin is the gap a framed neighbour shows (7 Dec)
    style.map('Plain.Toolbar.TButton',
              background=[('disabled', c['background']), ('pressed', c['selected']), ('active', c['hover'])],
              bordercolor=[('disabled', c['background']), ('pressed', c['selected']), ('active', c['hover'])],
              lightcolor=[('pressed', c['selected']), ('active', c['hover'])],
              darkcolor=[('pressed', c['selected']), ('active', c['hover'])])
    style.map('Feature.Toolbar.TButton',
              bordercolor=[('disabled', c['border']), ('pressed', c['gold_hover']), ('active', c['gold_hover']),
                           ('!disabled', c['gold'])],
              lightcolor=[('pressed', c['selected']), ('active', c['hover'])],
              darkcolor=[('pressed', c['selected']), ('active', c['hover'])])
    # The switch between the queue and Compiled Games is a toggle, not an action (Arthur, 19 Nov 2026): a dark button with
    # a gold dashed border (rounded_skin draws `rrdash`) and a gold picture, unlike the gold action buttons beside it.
    style.configure('Compiled.Toolbar.TButton', background=c['button'], foreground=c['gold'],
                    bordercolor=c['gold'], lightcolor=c['button'], darkcolor=c['button'],
                    focuscolor=c['gold'], relief='flat', rrdash=1, padding=(5, 3))
    style.map('Compiled.Toolbar.TButton',
              background=[('disabled', c['panel']), ('pressed', c['selected']), ('active', c['hover'])],
              foreground=[('disabled', c['disabled']), ('!disabled', c['gold'])],
              bordercolor=[('disabled', c['border']), ('pressed', c['gold_hover']), ('active', c['gold_hover']),
                           ('!disabled', c['gold'])],
              lightcolor=[('pressed', c['selected']), ('active', c['hover'])],
              darkcolor=[('pressed', c['selected']), ('active', c['hover'])])
